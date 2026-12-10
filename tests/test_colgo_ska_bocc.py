from datetime import datetime
from os.path import dirname, join

import pytest
from city_scrapers_core.constants import BOARD
from city_scrapers_core.utils import file_response
from freezegun import freeze_time

from city_scrapers.spiders import colgo_skamania

SkamaniaBoccSpider = colgo_skamania.SkamaniaBoccSpider
SkamaniaCountyMixin = colgo_skamania.SkamaniaCountyMixin

test_response = file_response(
    join(dirname(__file__), "files", "skamania_county_bocc.html"),
    url="https://www.skamaniacounty.gov/departments-offices/commissioners/agendas-minutes-meeting-audio/-folder-746#docfold_2924_1241_328_746",  # noqa
)
spider = SkamaniaBoccSpider()

freezer = freeze_time("2026-01-10")
freezer.start()

parsed_items = [item for item in spider.parse(test_response)]

freezer.stop()


def test_timeouts_are_retried_4_times():
    """A curl timeout from scrapy_impersonate is an OSError, which Scrapy's
    RetryMiddleware retries: 4 times for this site instead of the default 2"""
    from curl_cffi.requests.exceptions import Timeout
    from scrapy.downloadermiddlewares.retry import RetryMiddleware
    from scrapy.utils.test import get_crawler

    # The spider's other custom settings install the asyncio reactor, which
    # the test reactor doesn't allow, so only RETRY_TIMES is applied
    retry_times = SkamaniaCountyMixin.custom_settings["RETRY_TIMES"]
    crawler = get_crawler(settings_dict={"RETRY_TIMES": retry_times})
    crawler.spider = SkamaniaBoccSpider()
    crawler.spider.crawler = crawler
    middleware = RetryMiddleware.from_crawler(crawler)
    request = next(iter(crawler.spider.start_requests()))
    error = Timeout("curl: (28) Operation timed out after 30001 milliseconds")

    retries = 0
    while True:
        retry = middleware.process_exception(request, error, crawler.spider)
        if retry is None:
            break
        retries += 1
        request = retry
    assert retries == 4


def test_start_requests_impersonate():
    spider = SkamaniaBoccSpider()
    requests = list(spider.start_requests())
    assert len(requests) == 1
    req = requests[0]
    assert req.meta.get("impersonate") == "chrome131"
    assert req.url == f"{spider.main_url}/{spider.agenda_param}"
    assert (
        SkamaniaCountyMixin.custom_settings["DOWNLOAD_HANDLERS"]["http"]
        == "scrapy_impersonate.ImpersonateDownloadHandler"
    )
    assert (
        SkamaniaCountyMixin.custom_settings["DOWNLOAD_HANDLERS"]["https"]
        == "scrapy_impersonate.ImpersonateDownloadHandler"
    )
    assert (
        SkamaniaCountyMixin.custom_settings["TWISTED_REACTOR"]
        == "twisted.internet.asyncioreactor.AsyncioSelectorReactor"
    )


def test_title():
    assert parsed_items[0]["title"] == "Board of County Commissioners"


def test_description():
    assert parsed_items[0]["description"] == ""


def test_start():
    assert parsed_items[0]["start"] == datetime(2026, 1, 27, 9, 30)


def test_end():
    assert parsed_items[0]["end"] is None


def test_time_notes():
    assert parsed_items[0]["time_notes"] == (
        "Please refer to the meeting agenda for more accurate meeting "
        "start time. The public is invited to attend the Skamania County "
        "Board of Commissioners (BOCC) meetings in person or remotely "
        "via Zoom. The Board holds its regular business meeting every "
        "Tuesday beginning at 9:30 a.m. in the boardroom on the lower "
        "level of the Skamania County Courthouse."
    )


def test_id():
    assert (
        parsed_items[0]["id"]
        == "colgo_ska_bocc/202601270930/x/board_of_county_commissioners"
    )


def test_status():
    assert parsed_items[0]["status"] == "tentative"


def test_location():
    assert parsed_items[0]["location"] == {
        "name": "Skamania County Courthouse",
        "address": "240 NW Vancouver Ave., Stevenson, WA 98648",
    }


def test_source():
    assert (
        parsed_items[0]["source"]
        == "https://www.skamaniacounty.gov/departments-offices/commissioners"
    )


def test_links():
    assert parsed_items[0]["links"] == [
        {
            "href": "https://www.skamaniacounty.gov/home/showpublisheddocument/17452/639050307619370000",  # noqa
            "title": "Agenda",
        }
    ]


def test_classification():
    assert parsed_items[0]["classification"] == BOARD


@pytest.mark.parametrize("item", parsed_items)
def test_all_day(item):
    assert item["all_day"] is False
