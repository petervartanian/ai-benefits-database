"""The countries of the regions that a benefit's place can name, for the small maps in the rows."""

from __future__ import annotations

import re

from .world import PATHS

NORTH_AFRICA = {"Algeria", "Egypt", "Libya", "Morocco", "Sudan", "Tunisia", "Western Sahara"}
SOUTHERN_AFRICA = {"Botswana", "Eswatini", "Lesotho", "Namibia", "South Africa"}
EAST_AFRICA = {
    "Burundi", "Djibouti", "Eritrea", "Ethiopia", "Kenya", "Madagascar", "Malawi", "Mozambique", "Rwanda",
    "Somalia", "Somaliland", "South Sudan", "Tanzania", "Uganda", "Zambia", "Zimbabwe",
}
WEST_AFRICA = {
    "Benin", "Burkina Faso", "Gambia", "Ghana", "Guinea", "Guinea-Bissau", "Ivory Coast", "Liberia", "Mali",
    "Mauritania", "Niger", "Nigeria", "Senegal", "Sierra Leone", "Togo",
}
CENTRAL_AFRICA = {
    "Angola", "Cameroon", "Central African Republic", "Chad", "Democratic Republic of the Congo",
    "Equatorial Guinea", "Gabon", "Republic of the Congo",
}
AFRICA = NORTH_AFRICA | SOUTHERN_AFRICA | EAST_AFRICA | WEST_AFRICA | CENTRAL_AFRICA
MIDDLE_EAST = {
    "Iran", "Iraq", "Israel", "Jordan", "Kuwait", "Lebanon", "Oman", "Palestine", "Qatar", "Saudi Arabia",
    "Syria", "United Arab Emirates", "Yemen",
}
CENTRAL_ASIA = {"Kazakhstan", "Kyrgyzstan", "Tajikistan", "Turkmenistan", "Uzbekistan"}
SOUTH_ASIA = {"Afghanistan", "Bangladesh", "Bhutan", "India", "Nepal", "Pakistan", "Sri Lanka"}
SOUTHEAST_ASIA = {
    "Brunei", "Cambodia", "Indonesia", "Laos", "Malaysia", "Myanmar", "Philippines", "Thailand", "Timor-Leste",
    "Vietnam",
}
EAST_ASIA = {"China", "Japan", "Mongolia", "North Korea", "South Korea", "Taiwan"}
PACIFIC = {"Australia", "Fiji", "New Caledonia", "New Zealand", "Papua New Guinea", "Solomon Islands", "Vanuatu"}
CAUCASUS = {"Armenia", "Azerbaijan", "Georgia", "Turkey", "Cyprus", "Northern Cyprus"}
ASIA = MIDDLE_EAST | CENTRAL_ASIA | SOUTH_ASIA | SOUTHEAST_ASIA | EAST_ASIA | CAUCASUS
EUROPE = {
    "Albania", "Austria", "Belarus", "Belgium", "Bosnia and Herzegovina", "Bulgaria", "Croatia", "Czech Republic",
    "Denmark", "Estonia", "Finland", "France", "Germany", "Greece", "Hungary", "Iceland", "Ireland", "Italy",
    "Kosovo", "Latvia", "Lithuania", "Luxembourg", "Moldova", "Montenegro", "Netherlands", "North Macedonia",
    "Norway", "Poland", "Portugal", "Romania", "Russia", "Serbia", "Slovakia", "Slovenia", "Spain", "Sweden",
    "Switzerland", "Ukraine", "United Kingdom",
}
NORTH_AMERICA = {"Canada", "Greenland", "United States"}
SOUTH_AMERICA = {
    "Argentina", "Bolivia", "Brazil", "Chile", "Colombia", "Ecuador", "Falkland Islands", "Guyana", "Paraguay",
    "Peru", "Suriname", "Uruguay", "Venezuela",
}
LATIN_AMERICA = SOUTH_AMERICA | {
    "Bahamas", "Belize", "Costa Rica", "Cuba", "Dominican Republic", "El Salvador", "Guatemala", "Haiti",
    "Honduras", "Jamaica", "Mexico", "Nicaragua", "Panama", "Puerto Rico", "Trinidad and Tobago",
}

# The names of which a region's label is made, the longest first: each is taken out of the label once found.
REGION_PARTS: tuple[tuple[str, set[str]], ...] = (
    (r"worldwide", set(PATHS)),
    (r"middle east and north africa", MIDDLE_EAST | NORTH_AFRICA),
    (r"americas and the caribbean", NORTH_AMERICA | LATIN_AMERICA),
    (r"latin america and the caribbean", LATIN_AMERICA),
    (r"sub-saharan africa", AFRICA - NORTH_AFRICA),
    (r"west and central africa", WEST_AFRICA | CENTRAL_AFRICA),
    (r"east(?:ern)? and southern africa", EAST_AFRICA | SOUTHERN_AFRICA),
    (r"europe and central asia", EUROPE | CENTRAL_ASIA | CAUCASUS),
    (r"east asia and the pacific|asia and the pacific", EAST_ASIA | SOUTHEAST_ASIA | PACIFIC),
    (r"north africa", NORTH_AFRICA),
    (r"southern africa", SOUTHERN_AFRICA),
    (r"southeast asia", SOUTHEAST_ASIA),
    (r"south asia", SOUTH_ASIA),
    (r"latin america", LATIN_AMERICA),
    (r"south america", SOUTH_AMERICA),
    (r"north america", NORTH_AMERICA),
    (r"americas", NORTH_AMERICA | LATIN_AMERICA),
    (r"africa", AFRICA),
    (r"europe", EUROPE),
    (r"asia", ASIA),
)


def region_countries(label: str) -> set[str]:
    """The countries that a region's label covers, among those that the map can draw."""
    rest, found = label.lower(), set()
    for pattern, countries in REGION_PARTS:
        if re.search(pattern, rest):
            found |= countries
            rest = re.sub(pattern, " ", rest)
    return found & set(PATHS)
