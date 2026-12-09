from os.path import dirname, join
from unittest.mock import MagicMock

from city_scrapers_core.utils import file_response
from freezegun import freeze_time
from scrapy import signals
from scrapy.http import HtmlResponse

from city_scrapers.mixins.colgo_white_salmon import WhiteSalmonSourceError
from city_scrapers.spiders.colgo_white_salmon import (
    ColgoWhiteSalmonCityCouncilSpider,
    ColgoWhiteSalmonCivilServiceSpider,
)

LEGACY_HOST = "https://legacywhitesalmonwa.teammunicode.com"
CALENDAR_URL = (
    f"{LEGACY_HOST}/calendar/month/2026-10"
    "?field_microsite_tid=All&field_microsite_tid_1=All"
)
ALL_CALENDAR = "colgo_white_salmon_all_calendar_2026_10.html"


def _spider(spider_class=ColgoWhiteSalmonCityCouncilSpider):
    spider = spider_class()
    spider.crawler = MagicMock()
    return spider


def _calendar(filename, url=CALENDAR_URL):
    return file_response(join(dirname(__file__), "files", filename), url=url)


def _warned(spider):
    return [
        c.args[0]
        for c in spider.crawler.stats.inc_value.call_args_list
        if c.args[0].startswith("white_salmon/")
    ]


def _reported(spider):
    return [
        c.kwargs["failure"].value
        for c in spider.crawler.signals.send_catch_log.call_args_list
        if c.kwargs.get("signal") is signals.spider_error
    ]


def test_start_requests_fetch_civicplus_then_legacy():
    spider = _spider()
    (civicplus,) = spider.start_requests()
    assert civicplus.url == spider.civicplus_ical_url
    assert civicplus.errback is not None
    assert b"[" not in civicplus.headers["User-Agent"]

    with freeze_time("2026-10-19"):
        requests = list(spider._civicplus_failed(MagicMock(value=Exception("404"))))
    assert len(requests) == 25
    assert all(r.url.startswith(f"{LEGACY_HOST}/calendar/month/") for r in requests)
    assert all(r.url.endswith("field_microsite_tid_1=All") for r in requests)
    assert all(r.errback is not None for r in requests)
    assert CALENDAR_URL in [r.url for r in requests]
    assert spider._failed_requests == 1


def test_live_legacy_calendar_yields_council_meetings():
    spider = _spider()
    response = file_response(
        join(
            dirname(__file__),
            "files",
            "colgo_white_salmon_legacy_calendar_2026_10.html",
        ),
        url=CALENDAR_URL,
    )
    requests = list(spider.parse(response))
    assert [r.url for r in requests] == [
        f"{LEGACY_HOST}/citycouncil/page/city-council-meeting-146",
        f"{LEGACY_HOST}/citycouncil/page/city-council-workshop-1",
        f"{LEGACY_HOST}/citycouncil/page/city-council-meeting-157",
    ]
    assert all(r.errback is not None for r in requests)
    assert all("calendar_start" in r.meta for r in requests)


def test_all_requests_failing_reports_error():
    spider = _spider()
    for _ in range(3):
        spider._request_failed(MagicMock(value=Exception("HTTP 404")))
    spider._on_spider_closed(spider, "finished")
    errors = _reported(spider)
    assert len(errors) == 1
    assert isinstance(errors[0], WhiteSalmonSourceError)
    assert "3 failed request(s)" in str(errors[0])
    assert "0 meetings parsed" in str(errors[0])


def test_good_run_reports_nothing():
    spider = _spider()
    spider._meetings_parsed = 5
    spider._on_spider_closed(spider, "finished")
    assert _reported(spider) == []
    assert _warned(spider) == []


def test_no_matching_meetings_is_only_a_warning():
    """The calendar lists events, but none for this spider."""
    spider = _spider(ColgoWhiteSalmonCivilServiceSpider)
    assert list(spider.parse(_calendar(ALL_CALENDAR))) == []
    spider._on_spider_closed(spider, "finished")
    assert _reported(spider) == []
    assert _warned(spider) == ["white_salmon/no_matching_meetings"]


def test_calendar_without_events_reports_error():
    """Calendar pages loaded but listed nothing: the layout or URL changed."""
    spider = _spider()
    empty = HtmlResponse(url=CALENDAR_URL, body=b"<html><body></body></html>")
    assert list(spider.parse(empty)) == []
    spider._on_spider_closed(spider, "finished")
    errors = _reported(spider)
    assert len(errors) == 1
    assert "legacy calendar listed no events" in str(errors[0])
    assert _warned(spider) == []


def test_unparsed_meeting_pages_report_error():
    """Meeting links were followed but no meeting could be parsed."""
    spider = _spider()
    assert len(list(spider.parse(_calendar(ALL_CALENDAR)))) == 3
    spider._on_spider_closed(spider, "finished")
    errors = _reported(spider)
    assert len(errors) == 1
    assert "0 meetings parsed from 3 meeting page(s)" in str(errors[0])
    assert _warned(spider) == []


def test_failed_request_with_no_matching_meetings_reports_error():
    """A failed page might have held this spider's meetings."""
    spider = _spider(ColgoWhiteSalmonCivilServiceSpider)
    list(spider.parse(_calendar(ALL_CALENDAR)))
    spider._request_failed(MagicMock(value=Exception("HTTP 500")))
    spider._on_spider_closed(spider, "finished")
    errors = _reported(spider)
    assert len(errors) == 1
    assert "1 failed request(s)" in str(errors[0])
    assert "0 meetings parsed" in str(errors[0])
    assert _warned(spider) == []


def test_empty_legacy_calendar_reports_error_even_with_civicplus_meetings():
    spider = _spider()
    empty = HtmlResponse(url=CALENDAR_URL, body=b"<html><body></body></html>")
    list(spider.parse(empty))
    spider._meetings_parsed = 12
    spider._on_spider_closed(spider, "finished")
    (error,) = _reported(spider)
    assert "legacy calendar listed no events" in str(error)


def test_empty_civicplus_calendar_reports_error():
    spider = _spider()
    empty = HtmlResponse(
        url=spider.civicplus_ical_url,
        body=b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n",
    )
    with freeze_time("2026-10-19"):
        assert len(list(spider.parse_civicplus(empty))) == 25
    spider._meetings_parsed = 5
    spider._on_spider_closed(spider, "finished")
    (error,) = _reported(spider)
    assert "CivicPlus calendar listed no events" in str(error)


def test_civicplus_page_that_is_not_icalendar_is_a_failed_request():
    spider = _spider()
    page = HtmlResponse(url=spider.civicplus_ical_url, body=b"<html>404</html>")
    with freeze_time("2026-10-19"):
        assert len(list(spider.parse_civicplus(page))) == 25
    assert spider._failed_requests == 1


def test_sentry_report_is_logged_as_warning(caplog):
    spider = _spider()
    spider._request_failed(MagicMock(value=Exception("HTTP 404")))
    spider._on_spider_closed(spider, "finished")
    assert len(_reported(spider)) == 1
    assert caplog.records
    assert all(r.levelname == "WARNING" for r in caplog.records)
