import re
from datetime import datetime

import scrapy
from city_scrapers_core.items import Meeting
from city_scrapers_core.spiders import CityScrapersSpider
from dateutil.relativedelta import relativedelta
from icalendar import Calendar
from scrapy import signals
from twisted.python.failure import Failure

COUNCIL_CHAMBERS = {
    "name": "White Salmon Council Chambers",
    "address": "119 NE Church Street, White Salmon, WA 98672",
}
CITY_HALL = {
    "name": "White Salmon City Hall",
    "address": "100 N. Main Avenue, White Salmon, WA 98672",
}
VIRTUAL = {"name": "Virtual", "address": ""}
CIVICPLUS_USER_AGENT = "City Scrapers (https://citybureau.org/city-scrapers)"

# "White Salmon City Hall - 100 N. Main Avenue  White Salmon WA 98672"
CIVICPLUS_LOCATION_RE = re.compile(
    r"^(?P<name>.*?)\s+-\s*(?P<street>.*?)\s{2,}(?P<city>.+?)\s+"
    r"(?P<state>[A-Z]{2})\s+(?P<zip>\d{5})$"
)


class WhiteSalmonSourceError(Exception):
    """The White Salmon calendars could not be read, so meetings would be missed."""


class WhiteSalmonMixin(CityScrapersSpider):
    """
    Past meetings, agendas and cancellations come from the legacy Drupal calendar,
    which the city's Agendas & Minutes page still embeds. Upcoming meetings come
    from the CivicPlus calendar on www.whitesalmonwa.gov, which only lists
    meetings from today on and has no documents. A meeting on both is taken from
    the legacy site, with its location from CivicPlus.
    """

    name = None
    agency = None
    meeting_keyword = None
    civicplus_keyword = None
    classification = None
    default_title = None
    location = None

    _required_vars = [
        "agency",
        "name",
        "meeting_keyword",
        "civicplus_keyword",
        "classification",
        "default_title",
        "location",
    ]

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        missing_vars = [
            var
            for var in cls._required_vars
            if getattr(cls, var, None) is None
            or (var != "meeting_keyword" and not getattr(cls, var))
        ]
        if missing_vars:
            raise NotImplementedError(
                f"{cls.__name__} must define the following static variable(s): "
                f"{', '.join(missing_vars)}."
            )

    timezone = "America/Los_Angeles"
    calendar_url = (
        "https://legacywhitesalmonwa.teammunicode.com/calendar/month/{month}"
        "?field_microsite_tid=All&field_microsite_tid_1=All"
    )
    civicplus_ical_url = (
        "https://www.whitesalmonwa.gov/common/modules/iCalendar/iCalendar.aspx"
        "?catID=23&feed=calendar"
    )
    civicplus_event_url = "https://www.whitesalmonwa.gov/Calendar.aspx?EID={}"

    custom_settings = {
        "ROBOTSTXT_OBEY": False,
        "DOWNLOAD_DELAY": 2,
        "RANDOMIZE_DOWNLOAD_DELAY": True,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 1,
    }

    default_description = ""
    years_back = 1
    months_ahead = 12
    # Bodies that may have no meetings on either calendar: warn instead of error
    allow_no_meetings = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._calendar_requested = 0
        self._calendar_done = 0
        self._calendar_ok = 0
        self._failed_requests = 0
        self._calendar_events = 0
        self._meetings_matched = 0
        self._meetings_parsed = 0
        self._seen_dates = set()
        self._legacy_starts = set()
        self._civicplus_ok = False
        self._civicplus_events = 0
        self._civicplus = {}
        self._date_conflicts = 0

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        spider = super().from_crawler(crawler, *args, **kwargs)
        crawler.signals.connect(spider._on_spider_closed, signal=signals.spider_closed)
        return spider

    def start_requests(self):
        yield scrapy.Request(
            self.civicplus_ical_url,
            callback=self.parse_civicplus,
            errback=self._civicplus_failed,
            dont_filter=True,
            # CivicPlus answers 404 to the project's full user agent string
            headers={"User-Agent": CIVICPLUS_USER_AGENT},
        )

    def parse_civicplus(self, response):
        try:
            calendar = Calendar.from_ical(response.body)
        except ValueError as exc:
            self._failed_requests += 1
            self.logger.warning("CivicPlus calendar is not iCalendar: %r", exc)
        else:
            self._civicplus_ok = True
            for event in calendar.walk("VEVENT"):
                self._civicplus_events += 1
                summary = " ".join(str(event.get("SUMMARY", "")).split())
                if self.civicplus_keyword.lower() not in summary.lower():
                    continue
                start = self._ical_datetime(event, "DTSTART")
                if start:
                    self._civicplus[start] = {
                        "summary": summary,
                        "end": self._ical_datetime(event, "DTEND"),
                        "location": self._parse_civicplus_location(
                            str(event.get("LOCATION", ""))
                        ),
                        "source": self.civicplus_event_url.format(event.get("UID")),
                    }
        yield from self._legacy_calendar_requests()

    def _civicplus_failed(self, failure):
        self._failed_requests += 1
        self.logger.warning("CivicPlus calendar request failed: %r", failure.value)
        return list(self._legacy_calendar_requests())

    def _ical_datetime(self, event, key):
        try:
            value = event.decoded(key)
        except (KeyError, ValueError) as exc:
            self.logger.warning("CivicPlus event without a valid %s: %r", key, exc)
            return None
        if not isinstance(value, datetime):
            return None
        return value.replace(tzinfo=None)

    def _parse_civicplus_location(self, text):
        match = CIVICPLUS_LOCATION_RE.match(text.strip())
        if not match:
            return dict(self.location)
        street = match["street"].strip()
        city = f"{match['city']}, {match['state']} {match['zip']}"
        return {
            "name": match["name"].strip(),
            "address": f"{street}, {city}" if street else "",
        }

    def _legacy_calendar_requests(self):
        start_date = datetime.now() - relativedelta(years=self.years_back)
        total_months = self.years_back * 12 + 1 + self.months_ahead
        for i in range(total_months):
            month = (start_date + relativedelta(months=i)).strftime("%Y-%m")
            self._calendar_requested += 1
            yield scrapy.Request(
                url=self.calendar_url.format(month=month),
                callback=self.parse,
                errback=self._calendar_failed,
            )

    def parse(self, response):
        """
        Follow this spider's meeting links. The calendar can list one meeting
        more than once (with and without the agenda, or on two month pages), so
        links are grouped by start time and each start time is requested once.
        """
        self._calendar_ok += 1
        groups = {}
        for item in response.css(".view-item-calendar"):
            link = item.css(".views-field-title a::attr(href)").get()
            if not link:
                continue
            self._calendar_events += 1
            if self.meeting_keyword and self.meeting_keyword not in link:
                continue
            self._meetings_matched += 1

            calendar_dt = item.css(
                ".views-field-field-calendar-date .date-display-single::attr(content)"
            ).get()
            start = self._parse_iso_datetime(calendar_dt) if calendar_dt else None
            if start:
                self._legacy_starts.add(start)
            full_url = response.urljoin(link)
            urls = groups.setdefault((calendar_dt, calendar_dt or full_url), [])
            if full_url not in urls:
                urls.append(full_url)

        for (calendar_dt, date_key), urls in groups.items():
            if date_key in self._seen_dates:
                continue
            self._seen_dates.add(date_key)
            yield self._meeting_request(urls, calendar_dt)
        yield from self._calendar_page_done()

    def _calendar_failed(self, failure):
        self._request_failed(failure)
        return list(self._calendar_page_done())

    def _calendar_page_done(self):
        """Once every legacy calendar page is in, yield the CivicPlus-only meetings."""
        self._calendar_done += 1
        if self._calendar_done < self._calendar_requested:
            return
        legacy_dates = {start.date() for start in self._legacy_starts}
        for start, event in sorted(self._civicplus.items()):
            if start in self._legacy_starts:
                continue
            if start.date() in legacy_dates:
                self._date_conflicts += 1
                self.crawler.stats.inc_value("white_salmon/date_conflicts", spider=self)
                self.logger.warning(
                    "CivicPlus lists %s at %s, the legacy calendar has a different "
                    "time that day; keeping the legacy meeting",
                    event["summary"],
                    start,
                )
                continue
            yield self._civicplus_meeting(start, event)

    def _civicplus_meeting(self, start, event):
        summary = event["summary"]
        lowered = summary.lower()
        title = (
            summary.replace("&", "and")
            if "special" in lowered or "workshop" in lowered
            else self.default_title
        )
        meeting = Meeting(
            title=title,
            description=self.default_description,
            classification=self.classification,
            start=start,
            end=event["end"],
            all_day=False,
            time_notes="",
            location=event["location"],
            links=[],
            source=event["source"],
        )
        meeting["status"] = self._get_status(meeting, text=summary)
        meeting["id"] = self._get_id(meeting)
        self._meetings_parsed += 1
        return meeting

    def _meeting_request(self, urls, calendar_start, best=None):
        """Request the first of a meeting's pages; parse_meeting requests the rest."""
        meta = {"pending_urls": urls[1:], "best_meeting": best}
        if calendar_start:
            meta["calendar_start"] = calendar_start
        return scrapy.Request(
            url=urls[0],
            callback=self.parse_meeting,
            errback=self._request_failed,
            meta=meta,
            dont_filter=True,
        )

    def parse_meeting(self, response):
        yield from self._next_or_best(response.meta, self._parse_meeting(response))

    def _parse_meeting(self, response):
        title = " ".join(
            (response.css("#page-title::text").get() or "").replace("–", "").split()
        )
        start = self._parse_start(response)
        if not start:
            self.logger.warning("Skipping meeting with no start time: %s", response.url)
            return None

        civicplus = self._civicplus.get(start, {})
        meeting = Meeting(
            title=title or self.agency,
            description=self.default_description,
            classification=self.classification,
            start=start,
            end=civicplus.get("end"),
            all_day=False,
            time_notes="",
            location=civicplus.get("location") or dict(self.location),
            links=self._parse_links(response),
            source=response.url,
        )
        meeting["status"] = self._get_status(meeting, text=meeting["title"])
        meeting["id"] = self._get_id(meeting)
        return meeting

    def _next_or_best(self, meta, meeting):
        """Keep the page with the most links; on a tie, the first in calendar order."""
        best = meta.get("best_meeting")
        if meeting and (best is None or len(meeting["links"]) > len(best["links"])):
            best = meeting
        pending = meta.get("pending_urls")
        if pending:
            yield self._meeting_request(pending, meta.get("calendar_start"), best)
        elif best:
            self._meetings_parsed += 1
            yield best

    def _request_failed(self, failure):
        self._failed_requests += 1
        request = getattr(failure, "request", None)
        self.logger.warning(
            "Request failed: %s %r", getattr(request, "url", ""), failure.value
        )
        meta = getattr(request, "meta", None)
        if not isinstance(meta, dict) or "pending_urls" not in meta:
            return []
        return list(self._next_or_best(meta, None))

    def _on_spider_closed(self, spider, reason):
        """
        Send one WhiteSalmonSourceError to Sentry when the run looks broken:
        a request failed, either calendar listed no events at all, or no
        meeting was parsed although meeting pages were followed or the body is
        not allow_no_meetings.
        """
        problems = []
        if self._failed_requests:
            problems.append(f"{self._failed_requests} failed request(s)")
        if self._civicplus_ok and not self._civicplus_events:
            problems.append("CivicPlus calendar listed no events")
        if self._calendar_ok and not self._calendar_events:
            problems.append("legacy calendar listed no events")
        no_meetings = reason == "finished" and self._meetings_parsed == 0
        if no_meetings and self._meetings_matched:
            problems.append(
                f"0 meetings parsed from {self._meetings_matched} meeting page(s)"
            )
        elif no_meetings and (self._failed_requests or not self.allow_no_meetings):
            problems.append("0 meetings parsed: no calendar events matched")

        summary = (
            f"(finish_reason={reason}, "
            f"legacy pages ok={self._calendar_ok}/{self._calendar_requested}, "
            f"legacy events={self._calendar_events}, "
            f"matched={self._meetings_matched}, "
            f"civicplus events={self._civicplus_events}, "
            f"civicplus matched={len(self._civicplus)}, "
            f"date conflicts={self._date_conflicts}, "
            f"meetings={self._meetings_parsed})"
        )
        if problems:
            self._report_error(
                WhiteSalmonSourceError(f"{self.name}: {'; '.join(problems)} {summary}")
            )
        elif no_meetings:
            self.logger.warning(
                "%s: no meetings on either calendar %s", self.name, summary
            )
            self.crawler.stats.inc_value(
                "white_salmon/no_matching_meetings", spider=self
            )

    def _report_error(self, exc):
        """
        Send exc to Sentry through the spider_error signal. It is logged as a
        warning: Sentry's logging integration turns ERROR records into events
        too, which would report it twice.
        """
        self.logger.warning(str(exc))
        self.crawler.stats.inc_value(
            f"spider_exceptions/{exc.__class__.__name__}", spider=self
        )
        self.crawler.signals.send_catch_log(
            signal=signals.spider_error,
            failure=Failure(exc),
            response=None,
            spider=self,
        )

    def _parse_start(self, response):
        for dt_str in [
            response.meta.get("calendar_start"),
            response.css(
                ".calendar-date span.date-display-single::attr(content)"
            ).get(),
        ]:
            parsed = self._parse_iso_datetime(dt_str) if dt_str else None
            if parsed:
                return parsed
        return None

    def _parse_iso_datetime(self, dt_str):
        try:
            return datetime.fromisoformat(dt_str.replace("Z", "+00:00")).replace(
                tzinfo=None
            )
        except ValueError as exc:
            self.logger.warning("Could not parse datetime %r: %r", dt_str, exc)
            return None

    def _parse_links(self, response):
        links = []
        for selector, title in [
            (".field-name-field-agenda-link a::attr(href)", "Agenda"),
            (".field-name-field-packets-link a::attr(href)", "Agenda Packet"),
            (".field-name-field-video-link a::attr(href)", "Video"),
        ]:
            href = response.css(selector).get()
            if href:
                links.append({"href": response.urljoin(href), "title": title})
        for doc in response.css(".other_attachments .filefield-file a"):
            href = doc.css("::attr(href)").get()
            title = doc.css("::text").get()
            if href and title:
                links.append({"href": response.urljoin(href), "title": title.strip()})
        return links
