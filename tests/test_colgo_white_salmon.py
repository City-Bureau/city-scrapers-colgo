from datetime import datetime
from os.path import dirname, join
from unittest.mock import MagicMock

import pytest
from city_scrapers_core.constants import (
    BOARD,
    CANCELLED,
    CITY_COUNCIL,
    COMMISSION,
    COMMITTEE,
    PASSED,
    TENTATIVE,
)
from city_scrapers_core.utils import file_response
from freezegun import freeze_time

from city_scrapers.mixins.colgo_white_salmon import CITY_HALL, COUNCIL_CHAMBERS, VIRTUAL
from city_scrapers.spiders import colgo_white_salmon
from city_scrapers.spiders.colgo_white_salmon import spider_configs

LEGACY_HOST = "https://legacywhitesalmonwa.teammunicode.com"

CIVICPLUS_ICAL = "colgo_white_salmon_civicplus_calendar.ics"


def _path(filename):
    return join(dirname(__file__), "files", filename)


def _calendar_url(month):
    return (
        f"{LEGACY_HOST}/calendar/month/{month}"
        "?field_microsite_tid=All&field_microsite_tid_1=All"
    )


def _spider(class_name):
    return getattr(colgo_white_salmon, class_name)()


# Legacy calendar months; all_* use field_microsite_tid_1=All like the spiders,
# council_* the City Council filter (27), planning_2025_01 is hand-written.
# The civicplus .ics is the CivicPlus Meetings feed fetched on 2026-12-07.
CALENDARS = {
    "all_2026_10": ("colgo_white_salmon_all_calendar_2026_10.html", "2026-10"),
    "council_2026_10": ("colgo_white_salmon_legacy_calendar_2026_10.html", "2026-10"),
    "council_2025_01": ("colgo_white_salmon_city_council_calendar.html", "2025-01"),
    "planning_2025_01": ("colgo_white_salmon_planning_calendar.html", "2025-01"),
}


def _calendar(key):
    filename, month = CALENDARS[key]
    return file_response(_path(filename), url=_calendar_url(month))


def _followed(class_name, calendar_key):
    return [r.url for r in _spider(class_name).parse(_calendar(calendar_key))]


# ============================================================================
# Spider configuration
# ============================================================================
CLASSIFICATIONS = {
    "ColgoWhiteSalmonCityCouncilSpider": CITY_COUNCIL,
    "ColgoWhiteSalmonCivilServiceSpider": COMMISSION,
    "ColgoWhiteSalmonPlanningSpider": COMMISSION,
    "ColgoWhiteSalmonPersonnelFinanceSpider": COMMITTEE,
    "ColgoWhiteSalmonCityOperationsSpider": COMMITTEE,
    "ColgoWhiteSalmonCommunityDevelopmentSpider": COMMITTEE,
    "ColgoWhiteSalmonLodgingTaxSpider": COMMITTEE,
    "ColgoWhiteSalmonTreeBoardSpider": BOARD,
    "ColgoWhiteSalmonCityLABBoardSpider": BOARD,
    "ColgoWhiteSalmonWildfireEmergencyPreparednessSpider": COMMITTEE,
}


# Bodies with no meetings on either calendar; every other spider reports
# an error to Sentry when a run finds 0 meetings
ALLOW_NO_MEETINGS = {
    "ColgoWhiteSalmonCivilServiceSpider",
    "ColgoWhiteSalmonLodgingTaxSpider",
}


def test_every_configured_spider_is_tested():
    assert set(CLASSIFICATIONS) == {c["class_name"] for c in spider_configs}


@pytest.mark.parametrize("class_name", sorted(CLASSIFICATIONS))
def test_spider_attributes(class_name):
    spider = _spider(class_name)
    assert spider.name.startswith("colgo_white_salmon_")
    assert spider.classification == CLASSIFICATIONS[class_name]
    assert spider.meeting_keyword
    assert spider.civicplus_keyword
    assert spider.default_title
    assert spider.location in (COUNCIL_CHAMBERS, CITY_HALL, VIRTUAL)
    assert not hasattr(spider, "agency_id")
    assert spider.allow_no_meetings is (class_name in ALLOW_NO_MEETINGS)


# ============================================================================
# Calendar filtering by meeting_keyword
# ============================================================================
# Meeting detail paths each spider follows, per calendar fixture
FOLLOWED = {
    "ColgoWhiteSalmonCityCouncilSpider": {
        "all_2026_10": [
            "/citycouncil/page/city-council-meeting-146",
            "/citycouncil/page/city-council-workshop-1",
            "/citycouncil/page/city-council-meeting-157",
        ],
        "council_2026_10": [
            "/citycouncil/page/city-council-meeting-146",
            "/citycouncil/page/city-council-workshop-1",
            "/citycouncil/page/city-council-meeting-157",
        ],
        "council_2025_01": [
            "/citycouncil/page/city-council-meeting-121",
            "/citycouncil/page/special-city-council-meeting-10",
            "/citycouncil/page/city-council-meeting-122",
        ],
    },
    "ColgoWhiteSalmonCivilServiceSpider": {},
    "ColgoWhiteSalmonPlanningSpider": {
        "all_2026_10": [
            "/bc-pc/page/planning-commission-meeting-97",
            "/bc-pc/page/planning-commission-meeting-106",
        ],
        "planning_2025_01": ["/planning/page/planning-commission-meeting-1"],
    },
    "ColgoWhiteSalmonPersonnelFinanceSpider": {
        "all_2026_10": ["/citycouncil/page/personnel-and-finance-committee-34"],
        "council_2026_10": ["/citycouncil/page/personnel-and-finance-committee-34"],
        "council_2025_01": [
            "/citycouncil/page/personnel-and-finance-committee-cancelled-2",
            "/citycouncil/page/personnel-and-finance-committee-29",
        ],
    },
    "ColgoWhiteSalmonCityOperationsSpider": {
        "all_2026_10": ["/citycouncil/page/city-operations-committee-meeting-39"],
        "council_2026_10": ["/citycouncil/page/city-operations-committee-meeting-39"],
    },
    "ColgoWhiteSalmonCommunityDevelopmentSpider": {
        "all_2026_10": ["/citycouncil/page/community-development-committee-meeting-49"],
        "council_2026_10": [
            "/citycouncil/page/community-development-committee-meeting-49"
        ],
        "council_2025_01": [
            "/citycouncil/page/community-development-committee-meeting-38"
        ],
    },
    "ColgoWhiteSalmonLodgingTaxSpider": {},
    "ColgoWhiteSalmonTreeBoardSpider": {
        "all_2026_10": ["/citycouncil/page/tree-board-meeting-56"],
        "council_2026_10": ["/citycouncil/page/tree-board-meeting-56"],
        "council_2025_01": ["/citycouncil/page/tree-board-meeting-canceled-15"],
    },
    "ColgoWhiteSalmonCityLABBoardSpider": {
        "all_2026_10": ["/citycouncil/page/citylab-board-15"],
        "council_2026_10": ["/citycouncil/page/citylab-board-15"],
        "council_2025_01": ["/citycouncil/page/citylab-board-meeting-20"],
    },
    "ColgoWhiteSalmonWildfireEmergencyPreparednessSpider": {},
}


@pytest.mark.parametrize("class_name", sorted(FOLLOWED))
@pytest.mark.parametrize("calendar_key", sorted(CALENDARS))
def test_calendar_filtering(class_name, calendar_key):
    expected = FOLLOWED[class_name].get(calendar_key, [])
    assert _followed(class_name, calendar_key) == [
        f"{LEGACY_HOST}{path}" for path in expected
    ]


@pytest.mark.parametrize("calendar_key", sorted(CALENDARS))
def test_every_meeting_is_followed_by_exactly_one_spider(calendar_key):
    response = _calendar(calendar_key)
    on_calendar = [
        response.urljoin(href)
        for href in response.css(
            ".view-item-calendar .views-field-title a::attr(href)"
        ).getall()
    ]
    followed = [url for name in FOLLOWED for url in _followed(name, calendar_key)]
    assert sorted(followed) == sorted(on_calendar)


def test_calendar_requests_carry_calendar_start():
    spider = _spider("ColgoWhiteSalmonCityCouncilSpider")
    requests = list(spider.parse(_calendar("all_2026_10")))
    assert [r.meta["calendar_start"] for r in requests] == [
        "2026-10-07T18:00:00-07:00",
        "2026-10-21T17:00:00-07:00",
        "2026-10-21T18:00:00-07:00",
    ]
    assert all(r.errback is not None for r in requests)


# ============================================================================
# Civil Service Commission: no meetings on the calendar
# ============================================================================
def test_civil_service_has_no_meetings():
    spider = _spider("ColgoWhiteSalmonCivilServiceSpider")
    response = _calendar("all_2026_10")
    assert len(response.css(".view-item-calendar")) == 10
    # The commission is only a filter option
    assert response.css('option[value="231"]::text').get() == (
        "-Civil Service Commission"
    )
    assert list(spider.parse(response)) == []
    assert spider.meeting_keyword == "civil-service-commission"
    assert spider.default_description == ""


# ============================================================================
# Meeting detail pages
# ============================================================================
DETAILS = {
    "ColgoWhiteSalmonCityCouncilSpider": {
        "file": "colgo_white_salmon_city_council_detail.html",
        "url": f"{LEGACY_HOST}/citycouncil/page/city-council-meeting-152",
        "title": "City Council Meeting",
        "start": datetime(2025, 12, 17, 18, 0),
        "id": "colgo_white_salmon_city_council/202512171800/x/city_council_meeting",
        "description": ["City Council of White Salmon", "part-time City Attorney"],
        "links": ["Agenda", "Agenda Packet"],
    },
    "ColgoWhiteSalmonPlanningSpider": {
        "file": "colgo_white_salmon_planning_detail.html",
        "url": f"{LEGACY_HOST}/planning/page/planning-commission-meeting-1",
        "title": "Planning Commission Meeting",
        "start": datetime(2025, 1, 20, 18, 0),
        "id": "colgo_white_salmon_planning/202501201800/x/planning_commission_meeting",
        "description": [],
        "links": ["Agenda", "Agenda Packet"],
    },
}


def _parse_detail(class_name, calendar_start=None):
    case = DETAILS[class_name]
    response = file_response(_path(case["file"]), url=case["url"])
    if calendar_start:
        response.meta["calendar_start"] = calendar_start
    with freeze_time("2025-12-22"):
        return list(_spider(class_name).parse_meeting(response))


@pytest.mark.parametrize("class_name", sorted(DETAILS))
def test_meeting_detail(class_name):
    case = DETAILS[class_name]
    items = _parse_detail(class_name)
    assert len(items) == 1
    item = items[0]

    assert item["title"] == case["title"]
    assert item["classification"] == CLASSIFICATIONS[class_name]
    assert item["start"] == case["start"]
    assert item["end"] is None
    assert item["all_day"] is False
    assert item["time_notes"] == ""
    assert item["id"] == case["id"]
    assert item["status"] == PASSED
    assert item["location"] == COUNCIL_CHAMBERS
    assert item["source"] == case["url"]
    for title in case["links"]:
        assert any(link["title"] == title for link in item["links"])
    if case["description"]:
        for text in case["description"]:
            assert text in item["description"]
    else:
        assert item["description"] == ""


def test_start_prefers_calendar_start_over_detail_page():
    items = _parse_detail(
        "ColgoWhiteSalmonCityCouncilSpider",
        calendar_start="2026-03-04T18:00:00-08:00",
    )
    assert items[0]["start"] == datetime(2026, 3, 4, 18, 0)


# ============================================================================
# Duplicate meetings
# ============================================================================
COMMUNITY_DEV = "ColgoWhiteSalmonCommunityDevelopmentSpider"
COMMUNITY_DEV_PAGE = f"{LEGACY_HOST}/citycouncil/page/community-development-committee-"
DUPLICATE_START = "2025-06-30T17:30:00-07:00"


def _calendar_2025_06():
    return file_response(
        _path("colgo_white_salmon_all_calendar_2025_06.html"),
        url=_calendar_url("2025-06"),
    )


def _community_dev_detail(number, meta):
    response = file_response(
        _path(f"colgo_white_salmon_community_development_detail_{number}.html"),
        url=f"{COMMUNITY_DEV_PAGE}meeting-{number}",
    )
    response.meta.update(meta)
    return response


def test_same_start_time_is_requested_once():
    spider = _spider(COMMUNITY_DEV)
    requests = list(spider.parse(_calendar_2025_06()))
    assert [r.url for r in requests] == [
        f"{COMMUNITY_DEV_PAGE}meeting-canceled-4",
        f"{COMMUNITY_DEV_PAGE}meeting-42",
    ]
    assert requests[1].meta["calendar_start"] == DUPLICATE_START
    assert requests[1].meta["pending_urls"] == [f"{COMMUNITY_DEV_PAGE}meeting-44"]
    assert requests[0].meta["pending_urls"] == []


def test_start_time_on_a_second_calendar_page_is_skipped():
    """A meeting listed on two month pages is requested once."""
    spider = _spider(COMMUNITY_DEV)
    assert len(list(spider.parse(_calendar_2025_06()))) == 2
    assert list(spider.parse(_calendar_2025_06())) == []


@pytest.mark.parametrize("first,second", [(42, 44), (44, 42)])
def test_duplicate_keeps_page_with_agenda(first, second):
    spider = _spider(COMMUNITY_DEV)
    urls = [f"{COMMUNITY_DEV_PAGE}meeting-{n}" for n in (first, second)]
    request = spider._meeting_request(urls, DUPLICATE_START)
    with freeze_time("2025-07-01"):
        # The first page only leads to the second
        output = list(spider.parse_meeting(_community_dev_detail(first, request.meta)))
        assert [r.url for r in output] == [f"{COMMUNITY_DEV_PAGE}meeting-{second}"]
        items = list(
            spider.parse_meeting(_community_dev_detail(second, output[0].meta))
        )

    assert len(items) == 1
    assert items[0]["source"] == f"{COMMUNITY_DEV_PAGE}meeting-44"
    assert [link["title"] for link in items[0]["links"]] == ["Agenda"]
    assert items[0]["start"] == datetime(2025, 6, 30, 17, 30)
    assert items[0]["title"] == "Community Development Committee Meeting"
    assert spider._meetings_parsed == 1


def test_failed_duplicate_page_yields_page_already_parsed():
    spider = _spider(COMMUNITY_DEV)
    request = spider._meeting_request(
        [f"{COMMUNITY_DEV_PAGE}meeting-44", f"{COMMUNITY_DEV_PAGE}meeting-42"],
        DUPLICATE_START,
    )
    with freeze_time("2025-07-01"):
        output = list(spider.parse_meeting(_community_dev_detail(44, request.meta)))
    failure = MagicMock(value=Exception("HTTP 500"))
    failure.request = output[0]

    items = spider._request_failed(failure)

    assert [item["source"] for item in items] == [f"{COMMUNITY_DEV_PAGE}meeting-44"]
    assert spider._failed_requests == 1


# ============================================================================
# Title cleaning
# ============================================================================
def test_title_en_dash_is_removed():
    spider = _spider("ColgoWhiteSalmonCityLABBoardSpider")
    response = file_response(
        _path("colgo_white_salmon_citylab_board_canceled_detail.html"),
        url=f"{LEGACY_HOST}/citycouncil/page/citylab-board-meeting-%E2%80%93-canceled",
    )
    with freeze_time("2026-11-09"):
        items = list(spider.parse_meeting(response))
    assert items[0]["title"] == "CityLab Board Meeting Canceled"
    assert items[0]["start"] == datetime(2025, 9, 15, 18, 0)
    assert items[0]["status"] == CANCELLED


# ============================================================================
# CivicPlus calendar
# ============================================================================
CIVICPLUS_URL = (
    "https://www.whitesalmonwa.gov/common/modules/iCalendar/iCalendar.aspx"
    "?catID=23&feed=calendar"
)
CIVICPLUS_COUNTS = {
    "ColgoWhiteSalmonCityCouncilSpider": 25,
    "ColgoWhiteSalmonCivilServiceSpider": 0,
    "ColgoWhiteSalmonPlanningSpider": 25,
    "ColgoWhiteSalmonPersonnelFinanceSpider": 13,
    "ColgoWhiteSalmonCityOperationsSpider": 13,
    "ColgoWhiteSalmonCommunityDevelopmentSpider": 13,
    "ColgoWhiteSalmonLodgingTaxSpider": 0,
    "ColgoWhiteSalmonTreeBoardSpider": 13,
    "ColgoWhiteSalmonCityLABBoardSpider": 13,
    "ColgoWhiteSalmonWildfireEmergencyPreparednessSpider": 12,
}


def _civicplus_spider(class_name):
    spider = _spider(class_name)
    spider.crawler = MagicMock()
    response = file_response(_path(CIVICPLUS_ICAL), url=CIVICPLUS_URL)
    with freeze_time("2026-12-07"):
        requests = list(spider.parse_civicplus(response))
    return spider, requests


def _finish_calendar(spider, legacy_starts=()):
    spider._calendar_requested = 1
    spider._legacy_starts = set(legacy_starts)
    with freeze_time("2026-12-07"):
        return list(spider._calendar_page_done())


def test_every_civicplus_event_belongs_to_one_spider():
    assert sum(CIVICPLUS_COUNTS.values()) == 127


@pytest.mark.parametrize("class_name", sorted(CIVICPLUS_COUNTS))
def test_civicplus_events_matched(class_name):
    spider, requests = _civicplus_spider(class_name)
    assert spider._civicplus_events == 127
    assert len(spider._civicplus) == CIVICPLUS_COUNTS[class_name]
    assert len(requests) == 25
    assert all("teammunicode.com/calendar/month/" in r.url for r in requests)


@pytest.mark.parametrize(
    "class_name,location",
    [
        ("ColgoWhiteSalmonCityCouncilSpider", COUNCIL_CHAMBERS),
        ("ColgoWhiteSalmonPlanningSpider", COUNCIL_CHAMBERS),
        ("ColgoWhiteSalmonTreeBoardSpider", CITY_HALL),
        ("ColgoWhiteSalmonPersonnelFinanceSpider", VIRTUAL),
    ],
)
def test_civicplus_location_matches_default(class_name, location):
    spider, _ = _civicplus_spider(class_name)
    assert {e["location"]["address"] for e in spider._civicplus.values()} == {
        location["address"]
    }
    assert spider.location == location


def test_civicplus_only_meeting():
    spider, _ = _civicplus_spider("ColgoWhiteSalmonCityCouncilSpider")
    items = _finish_calendar(spider, [datetime(2026, 12, 16, 18, 0)])

    assert len(items) == 24
    item = items[0]
    assert item["title"] == "City Council Meeting"
    assert item["start"] == datetime(2027, 1, 6, 18, 0)
    assert item["end"] == datetime(2027, 1, 6, 20, 0)
    assert item["location"] == COUNCIL_CHAMBERS
    assert item["source"].startswith("https://www.whitesalmonwa.gov/Calendar.aspx?EID=")
    assert item["links"] == []
    assert item["status"] == TENTATIVE
    assert item["id"] == (
        "colgo_white_salmon_city_council/202701061800/x/city_council_meeting"
    )
    assert "City Council of White Salmon" in item["description"]
    assert spider._meetings_parsed == 24


def test_civicplus_meeting_on_legacy_date_with_other_time_is_skipped():
    spider, _ = _civicplus_spider("ColgoWhiteSalmonCityCouncilSpider")
    items = _finish_calendar(spider, [datetime(2026, 12, 16, 17, 0)])
    assert datetime(2026, 12, 16, 18, 0) not in [i["start"] for i in items]
    assert spider._date_conflicts == 1
    spider.crawler.stats.inc_value.assert_any_call(
        "white_salmon/date_conflicts", spider=spider
    )


def test_civicplus_meetings_wait_for_every_legacy_calendar_page():
    spider, _ = _civicplus_spider("ColgoWhiteSalmonTreeBoardSpider")
    spider._calendar_requested = 2
    assert list(spider._calendar_page_done()) == []
    with freeze_time("2026-12-07"):
        assert len(list(spider._calendar_failed(MagicMock(value=Exception())))) == 13


def test_legacy_meeting_takes_civicplus_location():
    spider, _ = _civicplus_spider("ColgoWhiteSalmonPersonnelFinanceSpider")
    start = datetime(2026, 12, 28, 16, 0)
    assert start in spider._civicplus
    spider._civicplus[start]["location"] = CITY_HALL
    response = file_response(
        _path("colgo_white_salmon_city_council_detail.html"),
        url=f"{LEGACY_HOST}/citycouncil/page/personnel-and-finance-committee-36",
    )
    response.meta["calendar_start"] = "2026-12-28T16:00:00-08:00"
    with freeze_time("2026-12-07"):
        (item,) = spider.parse_meeting(response)
    assert item["location"] == CITY_HALL
    assert item["end"] == datetime(2026, 12, 28, 17, 0)
    assert item["source"].startswith(LEGACY_HOST)


def test_civicplus_special_meeting_keeps_its_title():
    spider = _spider("ColgoWhiteSalmonCityCouncilSpider")
    event = {
        "summary": "City Council Special Meeting",
        "end": None,
        "location": COUNCIL_CHAMBERS,
        "source": "https://www.whitesalmonwa.gov/Calendar.aspx?EID=1",
    }
    with freeze_time("2026-12-07"):
        item = spider._civicplus_meeting(datetime(2027, 1, 2, 12, 0), event)
    assert item["title"] == "City Council Special Meeting"


def test_civicplus_location_parsing():
    spider = _spider("ColgoWhiteSalmonTreeBoardSpider")
    parse = spider._parse_civicplus_location
    assert parse("Virtual -   White Salmon WA 98672") == VIRTUAL
    assert parse("Somewhere odd") == CITY_HALL
