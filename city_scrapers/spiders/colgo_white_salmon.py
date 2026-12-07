from city_scrapers_core.constants import BOARD, CITY_COUNCIL, COMMISSION, COMMITTEE

from city_scrapers.mixins.colgo_white_salmon import (
    CITY_HALL,
    COUNCIL_CHAMBERS,
    VIRTUAL,
    WhiteSalmonMixin,
)

spider_configs = [
    {
        "class_name": "ColgoWhiteSalmonCityCouncilSpider",
        "name": "colgo_white_salmon_city_council",
        "agency": "City Council of White Salmon",
        "meeting_keyword": "city-council",
        "civicplus_keyword": "City Council",
        "default_title": "City Council Meeting",
        "classification": CITY_COUNCIL,
        "location": COUNCIL_CHAMBERS,
        "default_description": (
            "The City Council of White Salmon is comprised of five elected council "
            "members. All positions are part-time, with each council member serving "
            "a four-year term and receiving a modest stipend for their service. "
            "The City Council meets twice monthly, on the first and third Wednesday "
            "evenings. Public meetings begin at 6:00 p.m. and are held in the City "
            "Council Chambers at the White Salmon Fire Hall, located at 119 NE "
            "Church Street, White Salmon, Washington. "
            "The City Council is responsible for adopting city ordinances and "
            "resolutions and for providing policy direction and approval for the "
            "actions of the Mayor and City staff. Each council member also serves "
            "as the City's representative on one or more standing committees and "
            "is responsible for reporting relevant information and recommendations "
            "back to the full Council. "
            "The City Council contracts with a part-time City Attorney, who "
            "provides legal guidance to ensure compliance with applicable laws "
            "and regulations in all City discussions, decisions, and actions."
        ),
    },
    {
        "class_name": "ColgoWhiteSalmonCivilServiceSpider",
        "name": "colgo_white_salmon_civil_service",
        "agency": "White Salmon Civil Service Commission",
        "meeting_keyword": "civil-service-commission",
        "civicplus_keyword": "Civil Service",
        "default_title": "Civil Service Commission Meeting",
        "classification": COMMISSION,
        "location": CITY_HALL,
        "allow_no_meetings": True,
    },
    {
        "class_name": "ColgoWhiteSalmonPlanningSpider",
        "name": "colgo_white_salmon_planning",
        "agency": "White Salmon Planning Commission",
        "meeting_keyword": "planning-commission",
        "civicplus_keyword": "Planning Commission",
        "default_title": "Planning Commission Meeting",
        "classification": COMMISSION,
        "location": COUNCIL_CHAMBERS,
    },
    {
        "class_name": "ColgoWhiteSalmonPersonnelFinanceSpider",
        "name": "colgo_white_salmon_personnel_finance",
        "agency": "White Salmon Personnel and Finance Committee",
        "meeting_keyword": "personnel-and-finance-committee",
        "civicplus_keyword": "Personnel & Finance",
        "default_title": "Personnel and Finance Committee",
        "classification": COMMITTEE,
        "location": VIRTUAL,
    },
    {
        "class_name": "ColgoWhiteSalmonCityOperationsSpider",
        "name": "colgo_white_salmon_city_operations",
        "agency": "White Salmon City Operations Committee",
        "meeting_keyword": "city-operations-committee",
        "civicplus_keyword": "City Operations",
        "default_title": "City Operations Committee Meeting",
        "classification": COMMITTEE,
        "location": CITY_HALL,
    },
    {
        "class_name": "ColgoWhiteSalmonCommunityDevelopmentSpider",
        "name": "colgo_white_salmon_community_development",
        "agency": "White Salmon Community Development Committee",
        "meeting_keyword": "community-development-committee",
        "civicplus_keyword": "Community Development",
        "default_title": "Community Development Committee Meeting",
        "classification": COMMITTEE,
        "location": CITY_HALL,
    },
    {
        "class_name": "ColgoWhiteSalmonLodgingTaxSpider",
        "name": "colgo_white_salmon_lodging_tax",
        "agency": "White Salmon Lodging Tax Committee",
        "meeting_keyword": "lodging-tax-committee",
        "civicplus_keyword": "Lodging Tax",
        "default_title": "Lodging Tax Committee Meeting",
        "classification": COMMITTEE,
        "location": CITY_HALL,
        "allow_no_meetings": True,
    },
    {
        "class_name": "ColgoWhiteSalmonTreeBoardSpider",
        "name": "colgo_white_salmon_tree_board",
        "agency": "White Salmon Tree Board",
        "meeting_keyword": "tree-board",
        "civicplus_keyword": "Tree Board",
        "default_title": "Tree Board Meeting",
        "classification": BOARD,
        "location": CITY_HALL,
    },
    {
        "class_name": "ColgoWhiteSalmonCityLABBoardSpider",
        "name": "colgo_white_salmon_citylab_board",
        "agency": "White Salmon CityLAB Board",
        "meeting_keyword": "citylab-board",
        "civicplus_keyword": "CityLAB",
        "default_title": "CityLAB Board",
        "classification": BOARD,
        "location": CITY_HALL,
    },
    {
        "class_name": "ColgoWhiteSalmonWildfireEmergencyPreparednessSpider",
        "name": "colgo_white_salmon_wildfire_emergency_preparedness",
        "agency": "White Salmon Wildfire and Emergency Preparedness Committee",
        "meeting_keyword": "wildfire-emergency-preparedness-committee",
        "civicplus_keyword": "Wildfire",
        "default_title": "Wildfire and Emergency Preparedness Committee Meeting",
        "classification": COMMITTEE,
        "location": CITY_HALL,
    },
]


def _create_spiders():
    """
    Dynamically create spider classes using the spider_configs list
    and register them in the global namespace.
    """
    for config in spider_configs:
        class_name = config["class_name"]

        if class_name not in globals():
            attrs = {k: v for k, v in config.items() if k != "class_name"}

            spider_class = type(
                class_name,
                (WhiteSalmonMixin,),
                attrs,
            )

            globals()[class_name] = spider_class


_create_spiders()
