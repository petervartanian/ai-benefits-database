"""Render the site from one records file.

python -m aibd.build --records data/records.json --out site
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import math
import logging
import re
import shutil
import sys
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, urljoin, urlsplit

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

from .data import (
    DatasetError,
    load_records,
    load_rejections,
    load_site,
    load_taxonomy,
    load_work_activities,
)
from .benefits import Benefit, benefits_from_profile
from .front import (
    FIRST_ROWS,
    front_domains,
    front_json,
    front_rows,
    benefit_theme,
    front_facts,
    load_domain_paintings,
    load_front_text,
    outcome_of,
    painting_caption,
    painting_note,
    load_outcome_taxonomy,
    load_painting,
)
from .currency import convert_amount, load_fx, load_jurisdictions, normalize_amount_display, unavailable_fx_view
from .curated_collections import build_curated_collections, case_jurisdictions
from .curation_metadata import (
    bind_record_derived_fields,
    bind_record_classifications,
    bind_collection_membership,
    collection_documentation,
)
from .export import (
    write_exports,
    write_curated_collection_exports,
    compact_generated_json,
)
from .geography import countries_of, country_values
from .modes import (
    BEGAN,
    CERTAINTY_LABELS,
    CERTAINTY_ORDER,
    FUNCTIONS,
    LANGUAGE_NAMES,
    MODE_GROUP,
    MODE_GROUPS,
    certainty_fields,
    language_of,
    mode_letter,
    recent,
    week_key,
    week_label,
    GROUP_LABELS,
    MODE_NAV,
    MODE_PROMPT,
    NAMED_LABELS,
    SAY_LABELS,
    SAY_ORDER,
    SENSE_LABELS,
    SHARE_LABELS,
    SIDE_LABELS,
    SIDE_ORDER,
    SOON_LABELS,
    UNRATED_LABELS,
    CHANGE_LABELS,
    COST_LABELS,
    GAP_LABELS,
    change_key,
    cost_values,
    depth_group_key,
    gap_values,
    impact_key,
    lasting_key,
    likelihood_key,
    mode_fields,
    mode_lens,
    mode_widgets,
    often_key,
    reach_key,
    say_key,
    sense_key,
    tablet_place,
    share_key,
    side_key,
    soon_key,
    unrated_key,
)
from .certainty import certainty_of, load_designs
from .policy import TOPICS, policy_counts, policy_name, policy_of
from .record_view import record_view
from .releases import (
    bind_public_versions,
    current_edition,
    load_editions,
    record_citation,
    write_package,
    write_release_index,
)
from .discovery import (
    ARCHIVE_ZIP,
    dataset_metadata,
    landing_links,
    record_links,
    record_metadata,
    site_downloads,
    write_citation_files,
    write_dataset_citations,
    write_linked_data,
    write_linkset,
    write_metadata_jsonld,
    write_opensearch,
    write_llms,
    write_site_downloads,
    write_sitemap,
)
from .requirements import (
    CoverageError,
    CaseProfile,
    CollectionsFile,
    load_requirement_catalog,
    load_profiles,
    public_profile,
    public_assignment_coverage,
    public_review_coverage,
    bind_monetary_profiles,
    assert_publication_safe,
)
from .monetary import (
    DATASET_NAME,
    EXPORT_STEM,
    load_monetary,
    monetary_view,
    write_monetary_exports,
)
from .field_views import (
    COLLECTION_LABELS,
    assessment_states,
    catalog_groups,
    note_generic_follow_ups,
    profile_groups,
    strip_process_text,
)
from . import world
from .models import CATEGORY_NAMES, Echo, Rating, Record, StakeholderGroup, Taxonomy
from aibd import profile_store  # noqa: E402

log = logging.getLogger("aibd.build")

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent
DEPTHS: tuple[int, ...] = (1, 2, 3, 4, 5)
GROUPS: tuple[str, ...] = tuple(group.value for group in StakeholderGroup)
EVIDENCE_PHRASE = {
    "found": "found by a body with authority",
    "studied": "independently studied",
    "reported": "independently reported",
    "claimed": "claimed by the parties",
}
EVIDENCE_ORDER = ["found", "studied", "reported", "claimed"]
# The three levels that the four grades fall into.
EVIDENCE_LEVEL_NAMES = {
    "high": "A body with authority",
    "medium": "Independent",
    "low": "The parties",
}
CLAIM_ORDER = [
    "Found by a court",
    "Found by a regulator",
    "Found by an auditor",
    "Found by an inquiry",
    "Found by an assessment body",
    "Found by an evaluation office",
    "Independently studied",
    "Independently reported",
    "The beneficiary's account",
    "The deployer's account",
    "The makers' claim",
    "Listed, not verified",
]

GROUP_WORDS = {
    "personal": "a person",
    "organizational": "an organization",
    "societal": "society",
}

LINE_START = 90.0
LINE_END = 920.0
MIN_GAP = 80.0


URL_PATTERN = re.compile(r"https?://[^\s<>\"]+[^\s<>\".,;:)\]]")


def linked_urls(text: str) -> Markup:
    """Link each bare address by its host, so that a long address cannot overrun its column."""
    parts, last = [], 0
    for match in URL_PATTERN.finditer(text):
        url = match.group(0)
        host = urlsplit(url).netloc.removeprefix("www.")
        parts.append(str(escape(text[last : match.start()])))
        parts.append(f'<a href="{escape(url)}" rel="noopener">{escape(host)}</a>')
        last = match.end()
    parts.append(str(escape(text[last:])))
    return Markup("".join(parts))


def exact_magnitude(value: float) -> str:
    """A benefit's magnitude in full. It is a multiple of 0.005, so three decimals at most."""
    text = f"{value:.3f}"
    return text[:-1] if text.endswith("0") else text


def two_places(value: Fraction | float) -> str:
    """A magnitude to two decimals, rounded half up once from its exact value."""
    exact = value if isinstance(value, Fraction) else Fraction(repr(value))
    hundredths = math.floor(exact * 100 + Fraction(1, 2))
    return f"{hundredths // 100}.{hundredths % 100:02d}"


def fmt_date(value: dt.date | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        value = dt.date.fromisoformat(value)
    return f"{value.strftime('%B')} {value.day}, {value.year}"


def case_date_review(profile: CaseProfile) -> dt.date | None:
    """A documented review of the case date, distinct from record revision."""
    resolution = profile.fields["record_dates"]
    provenance = resolution.provenance
    if (
        resolution.review_state == "reviewed"
        and provenance is not None
        and provenance.kind == "source_review"
        and {"date_observed", "date_basis"}.issubset(provenance.record_fields)
    ):
        return provenance.reviewed_on
    return None


def depth_class(depth: int | None) -> str:
    return "unassessed" if depth is None else f"d{depth}"


TOOLS = [
    ("map", "Gazetteer", "globe2", "The map, the jurisdictions and their parties"),
    (
        "lists",
        "Filters",
        "list-ul",
        "Narrow the records by sector, benefit, beneficiary, depth, confidence, claim, country",
    ),
    ("timeline", "Timeline", "activity", "Depth of benefit by date"),
    ("matrix", "Matrix", "grid-3x3", "Benefit type by depth"),
    ("table", "Table", "table", "The records as a sortable table"),
    ("shelf", "Compare", "bookmark", "Kept records side by side"),
    (
        "roles",
        "Roles",
        "person",
        "The records as a buyer, a regulator, an insurer or a reporter reads them",
    ),
    ("method", "Method", "book", "How a record is made"),
    ("data", "Data", "database", "Download and fields"),
    ("latest", "Latest", "clock", "The newest records, with their sources"),
    ("briefs", "Briefs", "pen", "Briefs on the benefits"),
    ("random", "Random record", "shuffle", "One record, chosen by chance"),
    ("submit", "Submit a benefit", "send", "Send a benefit with its source"),
]

SECTOR_ICONS = {
    "Health": "heart-pulse",
    "Safety and rescue": "life-preserver",
    "Environment": "tree",
    "Public sector": "bank",
    "Science": "lightbulb",
    "Accessibility": "universal-access",
    "Finance": "cash-coin",
    "Agriculture and food": "flower1",
    "Energy and infrastructure": "lightning-charge",
    "Humanitarian": "globe2",
    "Culture and history": "book",
    "Education": "mortarboard",
    "Defense": "shield",
    "Social care": "people",
    "Work and industry": "briefcase",
    "Everyday technology": "phone",
}


# One icon for each broad benefit (Bootstrap Icons, MIT; the paw is drawn for this site).
BROAD_ICONS = {
    "physical_health": "heart-pulse",
    "operational_improvement": "gear",
    "environmental_impact": "tree",
    "knowledge_discovery": "lightbulb",
    "accessibility": "universal-access",
    "incentivization": "award",
    "opportunity_access": "door-open",
    "privacy_protection": "shield-lock",
    "social_improvement": "people",
    "economic_access": "cash-coin",
    "emotional_health": "emoji-smile",
    "culture": "palette",
    "liberty_protection": "unlock",
    "animal_health": "paw",
}


def roman(n: int) -> str:
    """1 -> I, 23 -> XXIII."""
    out = ""
    for value, sym in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out += sym
            n -= value
    return out


ROMAN = tuple(roman(i) for i in range(1, 40))


def glyph(name: str) -> Markup:
    """An icon by file name (Bootstrap Icons, MIT), inlined."""
    path = PACKAGE / "static" / "icons" / f"{name}.svg"
    if not path.exists():
        return Markup("")
    return Markup(
        path.read_text().replace("<svg ", '<svg class="ic" aria-hidden="true" ', 1)
    )


def icon(sector: str) -> Markup:
    """The sector's icon, inlined (Bootstrap Icons, MIT)."""
    name = SECTOR_ICONS.get(sector)
    if not name:
        return Markup("")
    svg = (PACKAGE / "static" / "icons" / f"{name}.svg").read_text()
    svg = svg.replace("<svg ", '<svg class="ic" aria-hidden="true" ', 1)
    return Markup(svg)


# Toolbar glyphs drawn for the browse page: a sort key on the left, the
# direction on the right, so that every sort order has its own icon.
SORT_GLYPHS = {
    "depth": '<circle cx="6.5" cy="8" r="5.2" fill="none"/><circle cx="6.5" cy="8" r="2.3" fill="currentColor" stroke="none"/>',
    "date": '<rect x="1.5" y="3.2" width="10" height="10.3" rx="1.6" fill="none"/><path d="M1.5 6.8h10M4.5 1.6v3M8.5 1.6v3"/>',
    "evidence": '<circle cx="6.5" cy="8" r="5.2" fill="none"/><path d="M4.1 8.2l1.7 1.7 3.1-3.5"/>',
    "match": '<circle cx="5.8" cy="6.8" r="4.2" fill="none"/><path d="M8.9 9.9l3.2 3.2"/>',
    "magnitude": '<path d="M2 13.5V9.5M6.5 13.5V6M11 13.5V2.5"/>',
}
SORT_ARROWS = {
    "desc": '<path d="M17 2.5v10.5M14.7 10.8l2.3 2.3 2.3-2.3"/>',
    "asc": '<path d="M17 13.5V3M14.7 5.2L17 2.9l2.3 2.3"/>',
}


# The symbols of a row's facts beside the flags: a place wider than a country, no place, the date.
ROW_ICONS = ("globe2", "dash-circle-dotted", "calendar3")


def icon_sprite() -> Markup:
    """Symbols for the sector icons and the browse toolbar, defined once per page."""
    symbols = []
    for name in sorted(set(SECTOR_ICONS.values()) | set(BROAD_ICONS.values()) | set(ROW_ICONS)):
        svg = (PACKAGE / "static" / "icons" / f"{name}.svg").read_text()
        inner = re.sub(r"^.*?<svg[^>]*>|</svg>\s*$", "", svg, flags=re.S)
        symbols.append(f'<symbol id="i-{name}" viewBox="0 0 16 16">{inner}</symbol>')
    for key, glyph in SORT_GLYPHS.items():
        for direction, arrow in SORT_ARROWS.items():
            if key == "match" and direction == "asc":
                continue
            symbols.append(
                f'<symbol id="sort-{key}-{direction}" viewBox="0 0 20 16">{glyph}{arrow if key != "match" else ""}</symbol>'
            )
    symbols.append(
        '<symbol id="i-info" viewBox="0 0 16 16"><circle cx="8" cy="8" r="6.7" fill="none"/>'
        '<path d="M8 7.1v4.6"/><circle cx="8" cy="4.8" r="0.9" fill="currentColor" stroke="none"/></symbol>'
    )
    return Markup(
        '<svg class="icon-sprite" width="0" height="0" aria-hidden="true" focusable="false">'
        + "".join(symbols)
        + "</svg>"
    )


STATUS_WORDS = {"intended": "Intended", "tested": "Tested", "mixed": "Partly realized", "unclear": "Status unclear"}


def mark_words(record: Record) -> str:
    """The mark in words, for a hover: each depth, the evidence grade, and the status unless realized."""
    parts = [
        (
            f"Depth {rt.depth} for {GROUP_WORDS[rt.group.value]}"
            if rt.depth is not None
            else f"Not rated for {GROUP_WORDS[rt.group.value]}"
        )
        for rt in record.ratings
    ]
    status = STATUS_WORDS.get(record.benefit_status or "")
    return ". ".join(parts + [record.claim_status] + ([status] if status else [])) + "."


def broad_icon(category: str) -> Markup:
    """A reference to the broad benefit's icon in the page's sprite."""
    name = BROAD_ICONS.get(category)
    if not name:
        return Markup("")
    return Markup(
        f'<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-{name}"/></svg>'
    )


# A region's name -> its small map of the world with the region inked (scripts/generate_region_maps.py).
REGION_MAPS: dict[str, str] = (
    json.loads((ROOT / "data" / "region-maps.json").read_text(encoding="utf-8"))
    if (ROOT / "data" / "region-maps.json").exists()
    else {}
)

# A place of use that is wider than a country, as the row names it. The first match wins.
PLACE_REGIONS = (
    (r"worldwide|\bglobal(?:ly)?\b|across UN countries", "Worldwide"),
    (r"sub-saharan africa", "Sub-Saharan Africa"),
    (r"middle east and north africa", "Middle East and North Africa"),
    (r"north africa", "North Africa"),
    (r"southern africa", "Southern Africa"),
    (r"\bafrican?\b", "Africa"),
    (r"southeast asia", "Southeast Asia"),
    (r"south asia", "South Asia"),
    (r"asia and the pacific|asia-pacific", "Asia and the Pacific"),
    (r"latin america and the caribbean", "Latin America and the Caribbean"),
    (r"latin america", "Latin America"),
    (r"\beuropean?\b", "Europe"),
)
# The words of which a region's name is made. A place of these words alone is shown as the source gives it.
REGION_WORDS = set(
    "and the of West East Central North South Northern Southern Eastern Western Sub-Saharan Middle "
    "Latin America Caribbean Asia Africa Europe Pacific Oceania Eurasia Americas Southeast".split()
)
# A place of use that names its country by an adjective.
PLACE_ADJECTIVES = {"Tanzanian": "Tanzania", "South Korean": "South Korea", "Austrian": "Austria"}


def row_place(record: Record, countries: list[str]) -> dict:
    """The place that a row shows.

    The countries of use come first, then a region of use, then the country in which the
    user, the maker or the authors sit. A row with none of these says that no place is stated.
    """
    where = (record.location or "").split(" (")[0]
    used = [country for country in countries if country != "Unstated"] or [
        country
        for word, country in PLACE_ADJECTIVES.items()
        if re.search(rf"\b{word}\b", where)
    ]
    if not used and where in FLAGS:
        used = [where]
    if used:
        return {"kind": "countries", "countries": used, "title": ""}
    counted = re.search(r"(?<!than )(?<!over )(?<!least )(?<!almost )(?<!about )(?<!nearly )(?<!around )\b(\d+) countries\b", where, re.I)
    if counted:
        return {"kind": "region", "label": f"Multiple countries ({counted.group(1)})"}
    if re.search(PLACE_REGIONS[0][0], where, re.I):
        return {"kind": "region", "label": "Worldwide"}
    # A place that is nothing but the names of regions keeps the source's own words.
    if where and all(word in REGION_WORDS for word in re.findall(r"[A-Za-z-]+", where)):
        return {"kind": "region", "label": where}
    named = []
    rest = where
    for pattern, name in PLACE_REGIONS[1:]:
        if re.search(pattern, rest, re.I):
            named.append(name)
            rest = re.sub(pattern, " ", rest, flags=re.I)
    if re.search(r"\b(?:asia|oceania|americas?|eurasia|pacific)\b", rest, re.I):
        named.append("another region")
    if len(named) == 1:
        return {"kind": "region", "label": named[0]}
    if named or re.search(r"\bcountries\b", where, re.I):
        return {"kind": "region", "label": "Multiple countries"}
    for seat, who in (
        (record.deployer_country, "organization that used the system"),
        (record.developer_country, "maker"),
    ):
        seated = case_jurisdictions(seat) or ([seat] if seat in FLAGS else [])
        if seated:
            title = f"Where the {who} is seated. The sources name no place of use."
            return {"kind": "countries", "countries": seated, "title": title, "seat": True}
    if re.search(r"author|corresponding|institution", record.location or "", re.I):
        seated = case_jurisdictions(where)
        if seated:
            title = "Where the authors work. The sources name no place of use."
            return {"kind": "countries", "countries": seated, "title": title, "seat": True}
    return {"kind": "none"}


def reported(record: Record) -> dict | None:
    """The day a benefit was reported: its source's date, or for a dated event the first source after it."""
    if record.date_basis in ("source publication", "source information"):
        day = record.date_observed
        if record.date_precision in ("year", "month"):
            return {"iso": day.isoformat()[: {"year": 4, "month": 7}[record.date_precision]], "display": record.date_display, "date": day}
        return {"iso": day.isoformat(), "display": fmt_date(day), "date": day}
    days = sorted(e.date for e in record.evidence if e.date)
    if record.date_basis == "event":
        days = [d for d in days if d >= record.date_observed] or [record.date_observed]
    if not days:
        # A source without a date of its own: the day on which it was read stands in.
        days = [record.date_observed]
    return {"iso": days[0].isoformat(), "display": fmt_date(days[0]), "date": days[0]}


def happened_key(record: Record) -> str:
    """The day the benefit happened, for the order of the Mode that lists those days: the event's date, or the year in which it began."""
    if record.date_basis == "event":
        return record.date_observed.isoformat()
    began = BEGAN.get(record.id)
    return str(began["year"]) if began else ""


def sector_icon(sector: str) -> Markup:
    """A reference to the sector's icon in the page's sprite."""
    name = SECTOR_ICONS.get(sector)
    if not name:
        return Markup("")
    return Markup(
        f'<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-{name}"/></svg>'
    )


SHAPES = {
    "personal": (
        "circle",
        "M8,1.5 A6.5,6.5 0 1 1 7.99,1.5 Z",
        "M8,1.5 A6.5,6.5 0 0 0 8,14.5 Z",
    ),
    "organizational": (
        "square",
        "M2.3,2.3 H13.7 V13.7 H2.3 Z",
        "M2.3,2.3 H8 V13.7 H2.3 Z",
    ),
    "societal": (
        "triangle",
        "M8,1.8 L14.6,14.2 L1.4,14.2 Z",
        "M8,1.8 L8,14.2 L1.4,14.2 Z",
    ),
}


# The depth-5 halo repeats the mark's own shape, 0.9 and about 3 units outside it.
HALOS = {
    "personal": (
        '<circle class="halo" cx="8" cy="8" r="7.4"/>'
        '<circle class="halo far" cx="8" cy="8" r="9.6"/>'
    ),
    "organizational": (
        '<path class="halo" d="M1.4,1.4 H14.6 V14.6 H1.4 Z"/>'
        '<path class="halo far" d="M-0.8,-0.8 H16.8 V16.8 H-0.8 Z"/>'
    ),
    "societal": (
        '<path class="halo" d="M8,-0.12 L16.1,15.1 L-0.1,15.1 Z"/>'
        '<path class="halo far" d="M8,-2.88 L18.26,16.4 L-2.26,16.4 Z"/>'
    ),
}


def depth_halo(group: str | None) -> Markup:
    """The outline that marks the deepest benefits, in the shape of the mark."""
    return Markup(HALOS.get(group or "personal", HALOS["personal"]))


# The evidence draws the line, as geological maps draw certainty: a solid mark
# for found, then a plain outline for studied, a dashed one for reported and a
# dotted one for claimed. Older callers pass three levels, which map to a grade each.
EVIDENCE_OF_LEVEL = {"high": "found", "medium": "reported", "low": "claimed"}
LEVEL_OF_EVIDENCE = {
    "found": "high",
    "studied": "medium",
    "reported": "medium",
    "claimed": "low",
}
EVIDENCE_LINES = {
    "studied": "line-solid",
    "reported": "line-solid",
    "claimed": "line-dotted",
}


def _hatch(polygon: list[tuple[float, float]], gap: float = 2.3) -> str:
    """Diagonal lines across a convex shape, rising to the right, for a studied benefit."""
    step = gap * 2**0.5
    sums = [x + y for x, y in polygon]
    segments = []
    k = 16.0 - step * int((16.0 - min(sums)) / step)
    while k < max(sums):
        points = []
        for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
            f1, f2 = x1 + y1 - k, x2 + y2 - k
            if f1 == f2 or f1 * f2 > 0:
                continue
            t = f1 / (f1 - f2)
            points.append((x1 + t * (x2 - x1), y1 + t * (y2 - y1)))
        if len(points) >= 2:
            (ax, ay), (bx, by) = min(points), max(points)
            # A piece shorter than 2 units reads as a blot, not a line, so it is left out.
            if (bx - ax) ** 2 + (by - ay) ** 2 > 4.0:
                segments.append(f"M{ax:.2f},{ay:.2f}L{bx:.2f},{by:.2f}")
        k += step
    return "".join(segments)


def _inset_triangle(points, inset):
    """Shrink a triangle toward its incenter so that each side moves in by the inset."""
    (ax, ay), (bx, by), (cx, cy) = points
    a = ((bx - cx) ** 2 + (by - cy) ** 2) ** 0.5
    b = ((ax - cx) ** 2 + (ay - cy) ** 2) ** 0.5
    c = ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5
    ix, iy = (a * ax + b * bx + c * cx) / (a + b + c), (a * ay + b * by + c * cy) / (
        a + b + c
    )
    area = abs((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)) / 2
    scale = (2 * area / (a + b + c) - inset) / (2 * area / (a + b + c))
    return [(ix + (x - ix) * scale, iy + (y - iy) * scale) for x, y in points]


# The lines stay inside the outline, so that the outline reads as one line.
_HATCH_INSET = 0.95
HATCHES = {
    "personal": _hatch(
        [
            (
                8 + (6.5 - _HATCH_INSET) * math.cos(2 * math.pi * i / 48),
                8 + (6.5 - _HATCH_INSET) * math.sin(2 * math.pi * i / 48),
            )
            for i in range(48)
        ]
    ),
    "organizational": _hatch(
        [
            (2.3 + _HATCH_INSET, 2.3 + _HATCH_INSET),
            (13.7 - _HATCH_INSET, 2.3 + _HATCH_INSET),
            (13.7 - _HATCH_INSET, 13.7 - _HATCH_INSET),
            (2.3 + _HATCH_INSET, 13.7 - _HATCH_INSET),
        ]
    ),
    "societal": _hatch(
        _inset_triangle([(8, 1.8), (14.6, 14.2), (1.4, 14.2)], _HATCH_INSET)
    ),
}


# A claimed benefit's outline is a ring of dots, placed one by one rather than dashed along
# the outline, so that a dot sits on every corner and none crowd where the outline starts.
# The dots stand about 2.6 to 2.9 units apart, 14 round the circle.
_DOT_RADIUS = 0.95


def _dots(points: list[tuple[float, float]]) -> str:
    """One small filled circle at each point, as a single path."""
    r = _DOT_RADIUS
    return "".join(
        f"M{x - r:.2f},{y:.2f}a{r},{r} 0 1,0 {2 * r:.2f},0a{r},{r} 0 1,0 {-2 * r:.2f},0"
        for x, y in points
    )


def _along(
    corners: list[tuple[float, float]], intervals: list[int]
) -> list[tuple[float, float]]:
    """Each corner, and points evenly spaced along the side that follows it."""
    points = []
    for (x1, y1), (x2, y2), k in zip(corners, corners[1:] + corners[:1], intervals):
        points += [(x1 + i / k * (x2 - x1), y1 + i / k * (y2 - y1)) for i in range(k)]
    return points


DOTS = {
    "personal": _dots(
        [
            (
                8 + 6.5 * math.sin(2 * math.pi * i / 14),
                8 - 6.5 * math.cos(2 * math.pi * i / 14),
            )
            for i in range(14)
        ]
    ),
    "organizational": _dots(
        _along([(2.3, 2.3), (13.7, 2.3), (13.7, 13.7), (2.3, 13.7)], [4, 4, 4, 4])
    ),
    "societal": _dots(_along([(8, 1.8), (14.6, 14.2), (1.4, 14.2)], [5, 5, 5])),
}


def mark_shape(group: str | None, evidence: str) -> Markup:
    """The beneficiary's shape in the depth's color: full when found, lined when studied,
    a plain outline when reported and a dotted one when claimed."""
    group = group if group in SHAPES else "personal"
    _, full, _ = SHAPES[group]
    evidence = EVIDENCE_OF_LEVEL.get(evidence, evidence)
    line = EVIDENCE_LINES.get(evidence)
    if line is None:
        return Markup('<path class="full" d="{}"/>').format(full)
    if evidence == "claimed":
        return Markup(
            '<path class="mk-ground" d="{}"/><path class="evidence-line {}" d="{}"/>'
        ).format(full, line, DOTS[group])
    hatch = (
        Markup('<path class="evidence-hatch" d="{}"/>').format(HATCHES[group])
        if evidence == "studied"
        else ""
    )
    return Markup(
        '<path class="mk-ground" d="{}"/>{}<path class="evidence-line {}" d="{}" pathLength="48"/>'
    ).format(full, hatch, line, full)


def bundled_mobile(record: Record, benefits: list[Benefit]) -> Markup:
    """Branch distinct benefits beneath their shared beneficiary group."""
    children = {}
    for benefit in benefits:
        for rating in benefit.ratings:
            children.setdefault(rating.group, []).append(
                (
                    rating,
                    benefit.confidence,
                    benefit.title,
                    benefit.id,
                    benefit.evidence_word,
                )
            )
    branches = []
    seen = set()
    for rating in record.ratings:
        entries = children.get(rating.group) or [
            (rating, record.confidence, "", None, record.evidence_word)
        ]
        branches.append((rating.group, entries))
        seen.add(rating.group)
    branches.extend(
        (group, entries) for group, entries in children.items() if group not in seen
    )

    cursor = 12
    positions = []
    for group, entries in branches:
        # Leave room for the first twin's number outside the diagonal fork.
        label_inset = 10 if not positions and len(entries) > 1 else 0
        xs = [cursor + label_inset + 26 * index for index in range(len(entries))]
        positions.append((group, entries, xs, (xs[0] + xs[-1]) / 2))
        cursor = xs[-1] + 38
    width = positions[-1][2][-1] + 22
    top_y = 2
    parts = [
        f'<line class="string mobile-top" x1="{positions[0][3]:g}" y1="{top_y}" '
        f'x2="{positions[-1][3]:g}" y2="{top_y}"/>'
    ]
    labels = []
    lowest = 22
    for group, entries, xs, center in positions:
        parts.append(f'<g class="mobile-beneficiary" data-beneficiary="{group.value}">')
        forked = len(entries) > 1
        for x, (rating, confidence, title, benefit_id, evidence) in zip(xs, entries):
            depth = rating.depth
            y = 22 + (5 - depth) * 7 if depth is not None else 53
            lowest = max(lowest, y)
            anchor_x = center if forked else x
            dx, dy = x - anchor_x, y - top_y
            if group.value == "personal":
                edge_fraction = 6.5 / math.hypot(dx, dy)
            elif group.value == "organizational":
                edge_fraction = 5.7 / max(abs(dx), abs(dy))
            else:
                edge_fraction = 6.2 / (dy + (12.4 / 6.6) * abs(dx))
            edge_x, edge_y = x - dx * edge_fraction, y - dy * edge_fraction
            fork_class = " mobile-fork" if forked else ""
            parts.append(
                f'<line class="string mobile-stem{fork_class}" x1="{anchor_x:g}" y1="{top_y}" x2="{edge_x:.5f}" y2="{edge_y:.5f}"/>'
            )
            label = (
                f"depth {depth} for {GROUP_WORDS[group.value]}"
                if depth is not None
                else f"not rated for {GROUP_WORDS[group.value]}"
            )
            if title:
                phrase = EVIDENCE_PHRASE[evidence]
                label = f"{title}: {label}. {phrase[0].upper()}{phrase[1:]}"
            else:
                label = label[0].upper() + label[1:]
            labels.append(label)
            tooltip = f"{label}. {rating.reason}"
            child_attribute = (
                f' data-benefit-id="{escape(benefit_id)}"' if benefit_id else ""
            )
            halo = depth_halo(group.value) if depth == 5 else ""
            parts.append(
                f'<g class="mobile-leaf {depth_class(depth)} conf-{confidence}" data-group="{group.value}" '
                f'data-depth="{depth if depth is not None else "unassessed"}"{child_attribute} transform="translate({x - 8},{y - 8})">'
                f"<title>{escape(tooltip)}</title>{halo}{mark_shape(group.value, evidence)}</g>"
            )
            if depth is not None:
                outside_fork = forked and x == positions[0][2][0]
                number_x = x - 13 if outside_fork else x + 11
                anchor = ' text-anchor="end"' if outside_fork else ""
                parts.append(
                    f'<text class="num" x="{number_x}" y="{y + 4}"{anchor}>{depth}</text>'
                )
        parts.append("</g>")
    label = escape(". ".join(labels) + ".")
    height = lowest + 12
    return Markup(
        f'<svg class="mobile mobile-bundled" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-label="{label}">' + "".join(parts) + "</svg>"
    )


def mobile(
    record: Record | Benefit,
    ratings: list[Rating] | None = None,
    benefits: list[Benefit] | None = None,
) -> Markup:
    """Connect explicit benefit bundles; preserve the existing marks elsewhere."""
    if benefits and ratings is None:
        return bundled_mobile(record, benefits)
    ratings = list(record.ratings if ratings is None else ratings)
    words = []
    for rt in ratings:
        words.append(
            f"Depth {rt.depth} for {GROUP_WORDS[rt.group.value]}"
            if rt.depth is not None
            else f"Not rated for {GROUP_WORDS[rt.group.value]}"
        )
    evidence_label = EVIDENCE_PHRASE[record.evidence_word]
    label = ". ".join(words + [evidence_label[0].upper() + evidence_label[1:]]) + "."
    n = len(ratings)
    step = 34
    width = 16 + step * n
    xs = [14 + i * step for i in range(n)]
    ys = [10 + (5 - rt.depth) * 7 if rt.depth is not None else 41 for rt in ratings]
    height = max(ys, default=10) + 12
    parts = []
    for x, y, rt in zip(xs, ys, ratings):
        depth = rt.depth
        # Meet the upper edge without showing a stem through transparent hatching.
        top = (
            y
            - {"personal": 6.5, "organizational": 5.7, "societal": 6.2}[rt.group.value]
        )
        if depth != 5:
            parts.append(
                f'<line class="string" x1="{x}" y1="2" x2="{x}" y2="{top:g}"/>'
            )
        halo = depth_halo(rt.group.value) if depth == 5 else ""
        parts.append(
            f'<g class="{depth_class(depth)} conf-{record.confidence}" transform="translate({x - 8},{y - 8})">{halo}{mark_shape(rt.group.value, record.evidence_word)}</g>'
        )
        if depth is not None:
            parts.append(f'<text class="num" x="{x + 11}" y="{y + 4}">{depth}</text>')
    return Markup(
        f'<svg class="mobile" viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="--w:{width};--h:{height}" role="img" aria-label="{label}">'
        + "".join(parts)
        + "</svg>"
    )


def mark(
    group: str | None, depth: int | None, confidence: str, size: int = 16
) -> Markup:
    """One mark: shape for the beneficiary, color for the depth, fill for the evidence."""
    name, _, _ = SHAPES.get(group or "personal", SHAPES["personal"])
    evidence = EVIDENCE_OF_LEVEL.get(confidence, confidence)
    level = LEVEL_OF_EVIDENCE.get(evidence, "high")
    cls = f"mk {depth_class(depth)} conf-{level} ev-{evidence}"
    parts = [mark_shape(group, evidence)]
    if depth == 5:
        parts.insert(0, depth_halo(group))
    beneficiary = {
        "personal": "Person",
        "organizational": "Organization",
        "societal": "Society",
    }.get(group, "Beneficiary unassessed")
    title = f"{beneficiary}, {name}"
    if depth is not None:
        title += f", depth {depth}"
    title += f", {EVIDENCE_PHRASE.get(evidence, 'evidence unassessed')}"
    return Markup(
        f'<svg class="{cls}" viewBox="0 0 16 16" width="{size}" height="{size}" role="img" aria-label="{title}">'
        + "".join(parts)
        + "</svg>"
    )


def sorted_echoes(record: Record) -> list[Echo]:
    return sorted(
        record.replication.echoes,
        key=lambda echo: (echo.date is None, echo.date or dt.date.min),
    )


def timeline_marks(record: Record) -> list[dict]:
    """Positions along the line of time: the event, then each echo."""
    marks: list[dict] = [
        {
            "x": LINE_START,
            "kind": "event",
            "label": (
                "event" if record.date_basis == "event" else record.date_label.lower()
            ),
            "date": record.date_observed,
            "date_display": record.date_display,
        }
    ]
    echoes = sorted_echoes(record)
    if not echoes:
        return marks
    dated = all(echo.date is not None for echo in echoes)
    span = (echoes[-1].date - record.date_observed).days if dated else 0
    for index, echo in enumerate(echoes):
        if dated and span > 0:
            fraction = max(0.0, (echo.date - record.date_observed).days / span)
        else:
            fraction = (index + 1) / len(echoes)
        marks.append(
            {
                "x": LINE_START + (LINE_END - LINE_START) * fraction,
                "kind": echo.outcome,
                "label": echo.outcome,
                "date": echo.date,
                "date_display": fmt_date(echo.date),
            }
        )
    for index in range(1, len(marks)):
        marks[index]["x"] = max(marks[index]["x"], marks[index - 1]["x"] + MIN_GAP)
    if marks[-1]["x"] > LINE_END:
        scale = (LINE_END - LINE_START) / (marks[-1]["x"] - LINE_START)
        for mark in marks[1:]:
            mark["x"] = LINE_START + (mark["x"] - LINE_START) * scale
    for mark in marks:
        mark["x"] = round(mark["x"], 1)
    return marks


def matrix(records: list[Record], taxonomy: Taxonomy) -> dict:
    """Benefit type by depth, the mirror of the harm category by severity matrix."""
    on_scale = list(records)
    rows = []
    peak = 1
    for benefit in taxonomy.benefits:
        counts = Counter()
        unassessed = 0
        for record in on_scale:
            if record.benefit_type != benefit.name:
                continue
            if record.deepest is None:
                unassessed += 1
            else:
                counts[record.deepest] += 1
        peak = max(peak, *counts.values()) if counts else peak
        rows.append(
            {
                "name": benefit.name,
                "group": benefit.group.value,
                "cells": [{"depth": d, "count": counts.get(d, 0)} for d in DEPTHS],
                "unassessed": unassessed,
                "total": sum(counts.values()) + unassessed,
            }
        )
    peak = max([peak] + [row["unassessed"] for row in rows])
    for row in rows:
        for cell in row["cells"]:
            cell["intensity"] = round(cell["count"] / peak, 2) if cell["count"] else 0
        row["unassessed_intensity"] = (
            round(row["unassessed"] / peak, 2) if row["unassessed"] else 0
        )
    totals = [sum(row["cells"][i]["count"] for row in rows) for i in range(len(DEPTHS))]
    return {
        "rows": rows,
        "depths": DEPTHS,
        "totals": totals,
        "unassessed_total": sum(row["unassessed"] for row in rows),
        "peak": peak,
    }


def stats(records: list[Record]) -> dict:
    on_scale = [r for r in records if r.on_scale]
    years = sorted({r.date_observed.year for r in records})
    return {
        "span": (
            f"{years[0]} to {years[-1]}"
            if len(years) > 1
            else (str(years[0]) if years else "")
        ),
        "records": len(on_scale),
        "evidence_base": sum(1 for r in records if not r.on_scale),
        "sources": sum(r.source_count for r in records),
        "echoes": sum(len(r.replication.echoes) for r in records),
        "recurred": sum(
            1 for r in records for e in r.replication.echoes if e.outcome == "recurred"
        ),
        "systems": len({r.system for r in records}),
        "independent_sources": sum(
            len({e.source_identity for e in r.evidence if e.independent})
            for r in records
        ),
        "countries": len(
            {r.location.split(",")[-1].strip() for r in records if r.location}
        ),
    }


def bar_chart(
    items: list[tuple[str, int]], css_class: str = "", label_w: int = 150
) -> Markup:
    """A single-series horizontal bar chart as inline SVG with hover titles."""
    if not items:
        return Markup("")
    peak = max(value for _, value in items) or 1
    row_h, width = 30, 520
    height = row_h * len(items) + 8
    parts = [
        f'<svg class="chart {css_class}" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="Bar chart">'
    ]
    for index, (label, value) in enumerate(items):
        y = index * row_h + 4
        bar_w = round((width - label_w - 60) * value / peak, 1)
        parts.append(
            f'<g class="bar"><title>{html.escape(label)}: {value}</title>'
            f'<text class="bar-label" x="{label_w - 10}" y="{y + 18}">{html.escape(label)}</text>'
            f'<rect x="{label_w}" y="{y + 5}" width="{max(bar_w, 2)}" height="16" rx="3"/>'
            f'<text class="bar-value" x="{label_w + max(bar_w, 2) + 8}" y="{y + 18}">{value}</text></g>'
        )
    parts.append("</svg>")
    return Markup("".join(parts))


def column_chart(items: list[tuple[str, int]], css_class: str = "") -> Markup:
    """A single-series column chart as inline SVG with hover titles."""
    if not items:
        return Markup("")
    peak = max(value for _, value in items) or 1
    width, height, pad_b, pad_t = 520, 190, 28, 20
    slot = (width - 20) / len(items)
    bar_w = max(6.0, min(36.0, slot * 0.6))
    parts = [
        f'<svg class="chart {css_class}" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="Column chart">'
    ]
    parts.append(
        f'<line class="baseline" x1="10" y1="{height - pad_b}" x2="{width - 10}" y2="{height - pad_b}"/>'
    )
    for index, (label, value) in enumerate(items):
        x = 10 + slot * index + (slot - bar_w) / 2
        bar_h = round((height - pad_b - pad_t) * value / peak, 1)
        y = height - pad_b - bar_h
        parts.append(
            f'<g class="bar"><title>{html.escape(label)}: {value}</title>'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{max(bar_h, 2):.1f}" rx="3"/>'
            f'<text class="bar-value" x="{x + bar_w / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle">{value}</text>'
            f'<text class="bar-label" x="{x + bar_w / 2:.1f}" y="{height - 9}" text-anchor="middle">{html.escape(label)}</text></g>'
        )
    parts.append("</svg>")
    return Markup("".join(parts))


SOUND_W, SOUND_H = 1200, 600
SOUND_X0, SOUND_X1 = 70, 1150
SOUND_STEP = 78
SOUND_ZERO_Y = 44 + SOUND_STEP * 5
SOUND_UNASSESSED_Y = SOUND_ZERO_Y + 86
SOUND_UNA_HALF = 48
SOUND_R = 5


def soundings(
    records: list[Record], profiles: dict[str, CaseProfile] | None = None
) -> dict:
    """Plot supported chronology, preserving partial dates and publication labels."""
    profiles = profiles or {}
    chronology = {
        r.id: item
        for r in records
        if (item := latest_item(r, profiles.get(r.id))) is not None
    }
    on_scale = [r for r in records if r.id in chronology]
    built = dt.date.today()
    base = {
        "marks": [],
        "years": [],
        "harms": [],
        "zero_y": SOUND_ZERO_Y,
        "step": SOUND_STEP,
        "una_y": SOUND_UNASSESSED_Y,
        "width": SOUND_W,
        "height": SOUND_H,
        "built": {"x": SOUND_X1, "label": fmt_date(built)},
        "unassessed_count": 0,
        "dated_count": len(on_scale),
        "undated_count": len(records) - len(on_scale),
        "has_unassessed": False,
        "first": None,
        "last": None,
    }
    if not on_scale:
        return base
    dates = [chronology[r.id]["date"] for r in on_scale]
    lo = dt.date(min(dates).year, 1, 1)
    hi = max(max(dates), built)
    span = max((hi - lo).days, 1)

    def x_of(day: dt.date) -> float:
        return SOUND_X0 + (SOUND_X1 - SOUND_X0) * (day - lo).days / span

    gap = 2 * SOUND_R + 2
    placed: dict = {}

    def settle(row_key, x0: float, base_y: float, half: float) -> tuple[float, float]:
        """The nearest free row in the band at the exact date; when the band is full, the least crowded row."""
        taken = placed.setdefault(row_key, [])
        best, best_hits = base_y, None
        for k in sorted(range(-8, 9), key=lambda k: (abs(k), -k)):
            if abs(k * gap) > half:
                continue
            y = base_y + k * gap
            hits = sum(
                1 for px, py in taken if (x0 - px) ** 2 + (y - py) ** 2 < gap * gap
            )
            if hits == 0:
                taken.append((x0, y))
                return x0, y
            if best_hits is None or hits < best_hits:
                best, best_hits = y, hits
        taken.append((x0, best))
        return x0, best

    marks = []
    for r in sorted(on_scale, key=lambda r: chronology[r.id]["date"]):
        date_info = chronology[r.id]
        depth = r.deepest
        if depth is None:
            base_y, half = SOUND_UNASSESSED_Y, SOUND_UNA_HALF
        else:
            base_y, half = SOUND_ZERO_Y - SOUND_STEP * depth, SOUND_STEP / 2 - 3
        x, y = settle(depth, x_of(date_info["date"]), base_y, half)
        group = r.deepest_group or "personal"
        marks.append(
            {
                "id": r.id,
                "title": plain(r.headline) if r.headline else r.title,
                "x": round(x, 1),
                "y": round(y, 1),
                "r": SOUND_R,
                "cls": depth_class(depth),
                "conf": r.confidence,
                "evidence": r.evidence_word,
                "word": EVIDENCE_PHRASE[r.evidence_word],
                "group": group,
                "group_word": GROUP_WORDS[group],
                "sector": sector_of(r),
                "echoes": len(r.replication.echoes),
                "date": date_info["date_display"]
                + (
                    f" ({date_info['date_label'].lower()})"
                    if date_info["date_label"] != "Observed"
                    else ""
                ),
                "depth": depth,
                "system": r.system,
            }
        )
    years = [
        {"label": str(year), "x": round(x_of(dt.date(year, 1, 1)), 1)}
        for year in range(lo.year, hi.year + 1)
        if dt.date(year, 1, 1) <= hi
    ]
    return {
        **base,
        "marks": marks,
        "years": years,
        "built": {"x": round(x_of(built), 1), "label": fmt_date(built)},
        "unassessed_count": sum(1 for m in marks if m["depth"] is None),
        "has_unassessed": any(m["depth"] is None for m in marks),
        "first": fmt_date(min(dates)),
        "last": fmt_date(max(dates)),
    }


COUNTRY_ALIASES = {
    "United States": [
        "United States",
        "USA",
        "U.S.",
        "US",
        "America",
        "California",
        "Texas",
        "New York",
        "Florida",
        "Arizona",
        "Colorado",
        "Wyoming",
        "Massachusetts",
        "Washington, DC",
        "Washington DC",
    ],
    "United Kingdom": [
        "United Kingdom",
        "UK",
        "U.K.",
        "Britain",
        "England",
        "Scotland",
        "Wales",
        "Northern Ireland",
    ],
    "Netherlands": ["Netherlands", "the Netherlands"],
    "Turkey": ["Turkey", "Türkiye", "Turkiye"],
    "China": ["China", "Hong Kong"],
    "South Korea": ["South Korea", "Republic of Korea", "Korea"],
    "Czech Republic": ["Czech Republic", "Czechia"],
    "Democratic Republic of the Congo": ["Democratic Republic of the Congo", "DRC"],
    "Ivory Coast": ["Ivory Coast", "Côte d'Ivoire"],
    "United Arab Emirates": ["United Arab Emirates", "UAE", "Abu Dhabi", "Dubai"],
    "Russia": ["Russia", "Russian Federation"],
    "Iran": ["Iran"],
    "Vietnam": ["Vietnam", "Viet Nam"],
    "France": ["France", "Crozet", "Île de la Possession"],
}
COUNTRY_NAMES = [
    "Afghanistan",
    "Albania",
    "Algeria",
    "Argentina",
    "Armenia",
    "Australia",
    "Austria",
    "Azerbaijan",
    "Bangladesh",
    "Belgium",
    "Benin",
    "Bolivia",
    "Botswana",
    "Brazil",
    "Bulgaria",
    "Burkina Faso",
    "Cambodia",
    "Cameroon",
    "Canada",
    "Chile",
    "Colombia",
    "Costa Rica",
    "Croatia",
    "Cuba",
    "Cyprus",
    "Denmark",
    "Ecuador",
    "Egypt",
    "Estonia",
    "Ethiopia",
    "Finland",
    "France",
    "Georgia",
    "Germany",
    "Ghana",
    "Greece",
    "Guatemala",
    "Haiti",
    "Honduras",
    "Hungary",
    "Iceland",
    "India",
    "Indonesia",
    "Iraq",
    "Ireland",
    "Israel",
    "Italy",
    "Jamaica",
    "Japan",
    "Jordan",
    "Kazakhstan",
    "Kenya",
    "Kiribati",
    "Kuwait",
    "Kyrgyzstan",
    "Laos",
    "Latvia",
    "Lebanon",
    "Liberia",
    "Libya",
    "Lithuania",
    "Luxembourg",
    "Madagascar",
    "Malawi",
    "Malaysia",
    "Mali",
    "Malta",
    "Mexico",
    "Moldova",
    "Mongolia",
    "Morocco",
    "Mozambique",
    "Myanmar",
    "Namibia",
    "Nepal",
    "New Zealand",
    "Nicaragua",
    "Niger",
    "Nigeria",
    "Norway",
    "Oman",
    "Pakistan",
    "Panama",
    "Papua New Guinea",
    "Paraguay",
    "Peru",
    "Philippines",
    "Poland",
    "Portugal",
    "Qatar",
    "Romania",
    "Rwanda",
    "Saudi Arabia",
    "Senegal",
    "Serbia",
    "Sierra Leone",
    "Singapore",
    "Slovakia",
    "Slovenia",
    "Somalia",
    "South Africa",
    "Spain",
    "Sri Lanka",
    "Sudan",
    "Sweden",
    "Switzerland",
    "Syria",
    "Taiwan",
    "Tajikistan",
    "Tanzania",
    "Thailand",
    "Togo",
    "Tunisia",
    "Turkmenistan",
    "Uganda",
    "Ukraine",
    "Uruguay",
    "Uzbekistan",
    "Venezuela",
    "Yemen",
    "Zambia",
    "Zimbabwe",
]
_COUNTRY_LOOKUP: list[tuple[str, str]] = sorted(
    [(alias, canon) for canon, aliases in COUNTRY_ALIASES.items() for alias in aliases]
    + [(name, name) for name in COUNTRY_NAMES],
    key=lambda pair: -len(pair[0]),
)


def country_of(record: Record) -> str:
    """Compatibility label for callers that need one jurisdiction."""
    return country_values(record)[0]


SECTOR_GROUPS = [
    (
        "Agriculture and food",
        r"agricultur|\bfood\b|crop|livestock|aquacultur|horticultur|fisher|\bpest\b|locust|\bfarm|greenhouse|cassava|swine|\bpig\b|goose|salmon",
    ),
    (
        "Finance",
        r"fraud|credit|laundering|\bscam|payment|customs|revenue|insurance|\bbank|lending|fintech|investment|^financ|^public finance",
    ),
    (
        "Defense",
        r"^defence|^defense|military|naval|warfare|air defence|air defense",
    ),
    (
        "Energy and infrastructure",
        r"energy|\bgrid\b|electric|utility|water infrastructure|infrastructure|\bwind\b|solar|fusion|tokamak|pipeline|leak|^telecommunications(?! relay)",
    ),
    (
        "Environment",
        r"conservation|biodiversity|wildlife|earth observation|weather|hydrolog|climate|ocean|marine|forest|methane|environment",
    ),
    (
        "Humanitarian",
        r"humanitarian|social protection|cash transfer|disaster risk|forecast-based|^earthquake early warning",
    ),
    (
        "Public sector",
        r"public administration|government|court|tax administration|audit|judicia|municipal|welfare|council|\btax\b|justice|election|electoral|urban governance|city operations",
    ),
    (
        "Accessibility",
        r"accessib|low-vision|assistive|disabilit|neurotechnolog|speech-language|prosthe|brain-computer|language technology|indigenous language|translation|transcription",
    ),
    (
        "Culture and history",
        r"archaeolog|\bart\b|music|cultural heritage|histor|archive|humanities|linguistic|ancient|manuscript|epigraph|^culture",
    ),
    ("Education", r"education|tutor|exam|admission"),
    (
        "Safety and rescue",
        r"police|policing|law enforcement|security|explosive|narcotic|border|customs|crime|robbery|counter-terror|parking|traffic|noise|retail|theft|loss prevention|aviation|aircraft|railway|\brail\b|platform|micromobility|scooter|maritime|vessel|collision|transport",
    ),
    (
        "Safety and rescue",
        r"search and rescue|rescue|wildfire|crash avoidance|road vehicle|policing|suicide|\bfire\b|robotaxi|occupational safety|road safety|^public safety|online safety|elder safety",
    ),
    (
        "Science",
        r"mathematic|astronom|astrophys|physics|biolog|chemistr|enzyme|pharmaceut|antiviral|structural|biomedicine|drug|protein|materials|research|(?<!e-)discovery|software|cybersecurity|vulnerab|seismolog|^science",
    ),
    (
        "Health",
        r"health|medic|clinical|hospital|cardiol|neurolog|oncolog|radiolog|neonat|rheumat|genomic|rehabilitation|autism|dispatch|maternal|biologic|surgery|diagnos|veterinar|dermatolog|patient",
    ),
    # The groups below read only the domains that none of the groups above claims, so that
    # few benefits are left under "Other".
    (
        "Health",
        r"colonoscop|retinopath|endoscop|dental|ophthalm|sepsis|polyp|falls prevention|stroke|asthma|cardiac|echocardiograph|heart failure|diabetes|cancer care|chronic pain|exercise prescription|orthopedic|pediatric|nutrition|smoking",
    ),
    ("Work and industry", r"^productivity|^manufactur|housing advertising"),
    (
        "Public sector",
        r"planning administration|planning and public|planning consultation|public employment|employment services|asylum|immigration|passport|identity documents|pension|social benefits|social contributions|labor inspection|labour inspection|prison|competition enforcement|procurement|intellectual property|public advice|public consultation|political campaign|visitor information|public services|official statistics|public data|development statistics|development cooperation|postal|emergency services|ai governance|human rights",
    ),
    (
        "Social care",
        r"social care|social-care|social services|elder care|residential care|child protection|family services|homeless|children’s|children's|probation|housing|domestic violence|child well-being|animal shelter",
    ),
    ("Accessibility", r"closed captions|subtitles|deaf|hard-of-hearing|digital inclusion"),
    ("Environment", r"air emissions|air quality|flood|waste management|natural hazards|landslide"),
    ("Safety and rescue", r"driver fatigue|workplace safety|catastrophe prevention|safeguarding|information integrity"),
    (
        "Energy and infrastructure",
        r"road maintenance|\broads\b|smart home|smart cit|mining|civil engineering|internet video",
    ),
    (
        "Work and industry",
        r"manufactur|customer service|consult|professional writing|e-commerce|\btrade\b|product development|real estate|recruit|legal services|legal information|office work|consumer goods|evidence synthesis|workplace|logistics|supply chain|retail|human resources|marketing|advertis|journalis|broadcast|software engineering|construction|employment|workforce|small business|business|grocery|restaurant|tourism|\bindustry\b|philanthropy|crisis communication|\bmedia\b",
    ),
    ("Everyday technology", r"consumer technology|consumer devices|personal style|photo|smartphone|consumer|online recommendations|privacy|bias detection|sport"),
]


CONFIDENCE_ORDER = {"high": 0, "medium": 1, "low": 2}


def subsector_of(record: Record) -> str:
    return re.split(r"[/(;,:]| [-–] ", record.domain)[0].strip()


def sector_of(record: Record) -> str:
    """A handful of sectors, so that the facet fits one screen."""
    text = f"{record.domain} {record.segment or ''}".lower()
    for label, pattern in SECTOR_GROUPS:
        if re.search(pattern, text):
            return label
    return "Other"


def sources_reviewed(record: Record, profile: CaseProfile | None) -> bool:
    """Use reviewed source order even when some underlying material is unavailable."""
    if profile is None or profile.case_id != record.id:
        return False
    review = profile.fields["sources[].upstream_sources"]
    reviewed = (
        review.state == "value_present"
        and review.review_state == "reviewed"
        and review.provenance is not None
        and review.provenance.kind == "source_review"
        and review.provenance.reviewed_on is not None
    )
    if not reviewed:
        return False
    if review.coverage == "complete":
        return True
    value = review.value
    return bool(
        value is not None
        and value.kind == "structured"
        and profile.source_ids
        and value.data.get("lead_source_ref") == profile.source_ids[0]
        and value.data.get("retained_source_order") == profile.source_ids
    )


def source_groups(record: Record, profile: CaseProfile | None = None) -> list[dict]:
    """Distinct sources, preserving their explicitly reviewed order."""
    names = {}
    origin_notes = {}
    matching_profile = (
        profile is not None
        and profile.case_id == record.id
        and len(profile.source_ids) == len(record.evidence)
    )
    reviewed = sources_reviewed(record, profile)
    if reviewed:
        value = public_profile(profile)["fields"]["sources[].upstream_sources"].get(
            "value", {}
        )
        if value.get("kind") == "structured":
            for origin in value["data"].get("origins", []):
                name = origin.get("display_name") or origin.get("publisher")
                if isinstance(name, str) and name.strip():
                    for source_id in origin.get("source_refs", []):
                        names.setdefault(source_id, name.strip())
                note = {
                    key: origin.get(key) if isinstance(origin.get(key), str) else None
                    for key in (
                        "url",
                        "access_url",
                        "contribution",
                        "locator",
                        "relationship",
                    )
                }
                for link in ("url", "access_url"):
                    if note[link] and not note[link].startswith(
                        ("https://", "http://")
                    ):
                        note[link] = None
                # Relationship labels are bookkeeping; a link names its work or its site.
                note["title"] = (
                    origin.get("title")
                    or name
                    or (
                        urlsplit(note["url"]).netloc.removeprefix("www.")
                        if note["url"]
                        else ""
                    )
                    or "Supporting material"
                )
                for key in ("contribution", "locator", "relationship"):
                    note[key] = strip_process_text(note[key]) or None
                    if note[key] in {"None", "none", "N/A", "n/a"}:
                        note[key] = None
                if note["contribution"] or note["locator"] or note["relationship"]:
                    for source_id in origin.get("source_refs", []):
                        notes = origin_notes.setdefault(source_id, [])
                        if note not in notes:
                            notes.append(note)
    groups: dict[str, dict] = {}
    for index, e in enumerate(record.evidence):
        source_ref = profile.source_ids[index] if matching_profile else None
        key = e.source_identity
        g = groups.get(key)
        if g is None:
            g = {
                "kind": e.kind,
                "title": e.title,
                "citation": e.citation,
                "url": str(e.url) if e.url else None,
                "date": e.date,
                "written_by": e.written_by,
                "quotes": [],
                "translations": {},
                "source_refs": [],
                "display_name": names.get(source_ref) or e.title or e.citation,
                "origin_notes": [],
                "supports_benefit": False,
                "authorship_label": (
                    {
                        "makers": "Based on the makers' account",
                        "deployer": "Based on the account of the organization that used it",
                        "beneficiary": "Based on the beneficiary's account",
                        "evaluator": "Based on a commissioned evaluation",
                    }.get(e.written_by)
                    if e.kind in ("news report", "descriptive report")
                    else None
                )
                or {
                    "makers": "By the makers",
                    "deployer": "By the organization that used it",
                    "beneficiary": "By the beneficiary",
                    "evaluator": "By a commissioned evaluator",
                    "independent": "By authors with no tie to the system",
                }.get(e.written_by, "By authors whose tie to the system is unknown"),
            }
            groups[key] = g
        g["supports_benefit"] = g["supports_benefit"] or e.supports_benefit
        if source_ref:
            g["source_refs"].append(source_ref)
            for note in origin_notes.get(source_ref, []):
                if note not in g["origin_notes"]:
                    g["origin_notes"].append(note)
        if e.quote:
            g["quotes"].append(e.quote)
            if e.quote_translation:
                g["translations"][e.quote] = e.quote_translation
    if reviewed:
        return list(groups.values())
    rank = {
        "peer-reviewed study": 0,
        "case report": 1,
        "regulatory document": 2,
        "audit report": 2,
        "inquiry report": 2,
        "assessment report": 2,
        "evaluation report": 2,
        "court document": 3,
        "report": 4,
        "descriptive report": 7,
        "preprint": 5,
        "dataset": 6,
        "news report": 7,
        "press release": 8,
        "other": 9,
        "registry label": 10,
    }
    return sorted(groups.values(), key=lambda g: rank.get(g["kind"], 9))


def home_sources(
    record: Record,
    profile: CaseProfile | None = None,
    lead_source: dict | None = None,
) -> list[dict]:
    """Show the lead source and any explicitly reviewed supporting works."""
    sources = source_groups(record, profile)
    selected = [lead_source] if lead_source is not None else sources[:1]
    if not sources_reviewed(record, profile):
        return selected
    value = profile.fields["sources[].upstream_sources"].value
    refs = (
        value.data.get("homepage_source_refs")
        if value is not None and value.kind == "structured"
        else None
    )
    if refs is None:
        return selected
    if not isinstance(refs, list) or any(not isinstance(ref, str) for ref in refs):
        raise ValueError(
            f"{record.id}: homepage_source_refs must be a list of source IDs"
        )
    by_ref = {ref: source for source in sources for ref in source["source_refs"]}
    unknown = [ref for ref in refs if ref not in by_ref]
    if unknown:
        raise ValueError(f"{record.id}: unknown homepage source references: {unknown}")
    for ref in refs:
        source = by_ref[ref]
        if source not in selected:
            selected.append(source)
    return selected


def system_short(record: Record) -> str:
    name = re.split(r"\s*[(:;]| with | on | for ", record.system)[0].strip()
    return name if len(name) <= 44 else name[:42].rstrip() + "…"


# Organizations whose own name contains "and": never split them there.
KEEP_AND = sorted(
    [
        "U.S. Customs and Border Protection",
        "Fire and Rescue NSW",
        "California Department of Forestry and Fire Protection",
        "Centers for Medicare and Medicaid Services",
        "U.S. Food and Drug Administration",
        "Ministry of Agriculture and Farmers Welfare",
        "Center for Bionics and Pain Research",
        "International Center of Insect Physiology and Ecology",
        "Reykjavik University Language and Voice Lab",
        "City of Chicago Department of Innovation and Technology",
        "Hellenic Ministry of Infrastructure and Transport",
        "Queensland Department of Transport and Main Roads",
        "Gyeonggi-do Agricultural Research and Extension Services",
        "Sutton and East Surrey",
        "Shallue and Vanderburg",
        "Massachusetts General Hospital Center for Neurotechnology and Neurorecovery",
        # Campuses are distinct organizations; the comma is part of the name.
        "University of California, Berkeley",
        "University of California, San Francisco",
        "University of California, Los Angeles",
        "University of California, San Diego",
        "University of California, Davis",
        "University of California, Irvine",
        "University of California, Santa Barbara",
        "University of California, Santa Cruz",
        "University of California, Riverside",
    ],
    key=len,
    reverse=True,
)


def organization_of(text: str | None, split: str) -> str:
    """The first organization named in a developer or deployer field."""
    if not text:
        return "Unstated"
    for name in KEEP_AND:
        if text.startswith(name):
            return name
    return re.split(split, text)[0].strip()


def developer_of(record: Record) -> str:
    return organization_of(record.developer, r"\s*[(,;]| with | and | for the ")


def deployer_of(record: Record) -> str:
    return organization_of(record.deployer, r"\s*[(,;]| per | with | and | for the ")


def without_parens(text: str | None) -> str:
    return re.sub(r"\s*\([^)]*\)", "", text or "").strip()


def ditto_tail(record: Record) -> str | None:
    """When the deployer is the developer, what the deployer field adds beyond their shared name, to follow a
    ditto mark (empty when it adds nothing); None when the two parties differ."""
    dev, dep = record.developer or "", record.deployer or ""
    org = developer_of(record)
    if not dev or not dep or org == "Unstated" or is_placeholder(org):
        return None
    if deployer_of(record) != org:
        return None
    i = 0
    while i < min(len(dev), len(dep)) and dev[i] == dep[i]:
        i += 1
    # the tail starts at a boundary, never inside a word, and keeps its own punctuation
    while len(org) < i < len(dep) and dep[i] not in " ,;(" and dep[i - 1] not in " ,;(":
        i -= 1
    while len(org) < i and dep[i - 1] in " ,;(":
        i -= 1
    i = max(i, len(org))
    tail = dep[i:]
    for par in re.findall(r"\([^)]*\)", dev):
        tail = tail.replace(par, "")
    return re.sub(r"\s{2,}", " ", tail).rstrip()


def names_country(text: str | None, country: str | None) -> bool:
    """Whether a party field already names its country, so the page need not add it again."""
    return bool(text and country and country in text)


def load_logos() -> dict[str, dict]:
    """Organization name -> {file, aspect}, from data/logos.json (sources are listed there)."""
    path = ROOT / "data" / "logos.json"
    if not path.exists():
        return {}
    return {
        k: {"file": v["file"], "aspect": float(v.get("aspect") or 1.0)}
        for k, v in json.loads(path.read_text(encoding="utf-8")).items()
    }


LOGOS = load_logos()


def logo_entry(name: str | None) -> dict | None:
    if not name:
        return None
    return LOGOS.get(name) or LOGOS.get(
        re.split(r"\s*[(,;]| per | with | and | for the ", name)[0].strip()
    )


def logo_box(name: str | None, size: int, cap: int) -> tuple[int, int] | None:
    """Width and height for a mark shown at a given height, wide marks taking up to the cap."""
    e = logo_entry(name)
    if not e:
        return None
    w = min(cap, round(size * e["aspect"]))
    h = round(w / e["aspect"]) if e["aspect"] > 1 else size
    return (max(1, w), max(1, h))


def load_flags() -> dict[str, str]:
    """Country -> flag file, from data/flags.json (sources are listed there)."""
    path = ROOT / "data" / "flags.json"
    if not path.exists():
        return {}
    return {
        k: v["file"] for k, v in json.loads(path.read_text(encoding="utf-8")).items()
    }


FLAGS = load_flags()


def flag_of(country: str | None) -> str | None:
    return FLAGS.get(country) if country else None


def logo_of(name: str | None) -> str | None:
    e = logo_entry(name)
    return e["file"] if e else None


def logo_thumb(name: str | None) -> str | None:
    """Use a display-sized logo when available, retaining the original fallback."""
    original = logo_of(name)
    if not original:
        return None
    thumbnail = Path("thumbs") / Path(original).with_suffix(".webp").name
    if (PACKAGE / "static" / "logos" / thumbnail).is_file():
        return thumbnail.as_posix()
    return original


PLACEHOLDER = re.compile(
    r"^(not stated|not named|none|unknown|unnamed|undisclosed|various|several|multiple|a |an |the sources"
    r"|about \d|participating|visually impaired|community forest|skilled nursing|sixteen|nine public"
    r"|schools\b|study clinics|ukrainian engineering team)",
    re.I,
)


def is_placeholder(name: str) -> bool:
    """A developer or deployer field that names no organization."""
    return bool(PLACEHOLDER.match(name)) or " not named" in name.lower()


def entities(records: list[Record]) -> list[dict]:
    """Developers and deployers with their country, their cases and their logo."""
    out: dict[str, dict] = {}
    for r in records:
        for role, name, country in (
            ("developer", developer_of(r), r.developer_country),
            ("deployer", deployer_of(r), r.deployer_country),
        ):
            if name == "Unstated" or is_placeholder(name):
                continue
            e = out.setdefault(
                name,
                {
                    "name": name,
                    "country": None,
                    "developer": 0,
                    "deployer": 0,
                    "logo": logo_of(name),
                },
            )
            e[role] += 1
            if country and not e["country"]:
                e["country"] = country
    for e in out.values():
        e["n"] = e["developer"] + e["deployer"]
        # Marks grow with the square root of the count, so their area follows it.
        e["size"] = round(16 * math.sqrt(e["n"]))
    return sorted(out.values(), key=lambda e: (-e["n"], e["name"].lower()))


def latest_item(record: Record, profile: CaseProfile | None = None) -> dict | None:
    """Use case chronology, with a matching publication when its basis is unassessed.

    A later source may describe background, a follow-up, or a page check. It
    must not make the original case newer. Access and revision dates never
    supply the chronology, and partial dates keep their stated precision.
    """
    if record.date_basis == "source access":
        return None
    sources = source_groups(record, profile)
    matching = next(
        (source for source in sources if source["date"] == record.date_observed),
        None,
    )
    if matching is None and sources_reviewed(record, profile):
        value = profile.fields["sources[].upstream_sources"].value
        original = (
            value.data.get("chronology_source")
            if value is not None and value.kind == "structured"
            else None
        )
        if (
            isinstance(original, dict)
            and original.get("date") == record.date_observed.isoformat()
            and isinstance(original.get("url"), str)
            and original["url"].startswith(("https://", "http://"))
        ):
            matching = {**original, "date": record.date_observed}
    if record.date_basis == "unassessed" or record.date_precision == "unassessed":
        if matching is None:
            return None
        date_display = fmt_date(matching["date"])
        date_label = "Source published"
        date_iso = matching["date"].isoformat()
    else:
        date_display = record.date_display
        date_label = record.date_label
        date_iso = record.date_observed.isoformat()[
            : {"year": 4, "month": 7, "day": 10}[record.date_precision]
        ]
    return {
        "r": record,
        "source": (
            sources[0]
            if sources and sources_reviewed(record, profile)
            else matching or (sources[0] if sources else None)
        ),
        "date_source": matching,
        "date": record.date_observed,
        "date_display": date_display,
        "date_iso": date_iso,
        "date_label": date_label,
    }


def latest(
    records: list[Record], n: int = 24, profiles: dict[str, CaseProfile] | None = None
) -> list[dict]:
    """The most recent dated cases, grouped by year, regardless of entry date."""
    profiles = profiles or {}
    rows = [
        item
        for record in records
        if (item := latest_item(record, profiles.get(record.id))) is not None
    ]
    rows.sort(key=lambda item: (item["date"], item["r"].id), reverse=True)
    groups: list[dict] = []
    for item in rows[:n]:
        year = item["date"].year
        if not groups or groups[-1]["year"] != year:
            groups.append({"year": year, "items": []})
        groups[-1]["items"].append(item)
    return groups


def home_metadata(record: Record, profile: CaseProfile | None = None) -> dict:
    """Compact chronology and two geographic roles, without inventing missing places."""
    chronology = latest_item(record, profile)
    places = {}
    if profile is not None and profile.case_id == record.id:
        review = profile.fields["places[]"]
        if (
            review.state == "value_present"
            and review.review_state == "reviewed"
            and review.provenance is not None
            and review.provenance.kind == "source_review"
            and review.provenance.reviewed_on is not None
            and review.provenance.source_refs
            and review.value is not None
            and review.value.kind == "structured"
        ):
            places = review.value.data

    def jurisdictions(key: str, fallback: str | None) -> list[str]:
        if key not in places:
            return case_jurisdictions(fallback)
        names = places[key]
        if not isinstance(names, list) or not all(
            isinstance(name, str) and name in FLAGS for name in names
        ):
            raise ValueError(f"{record.id}: invalid reviewed {key}")
        return list(dict.fromkeys(names))

    return {
        "chronology": chronology,
        "date_label": (
            {
                "Observed": "",
                "Source published": "≤",
                "Source information as of": "As of",
            }.get(chronology["date_label"], chronology["date_label"])
            if chronology
            else "Date unknown"
        ),
        "places": [
            {
                "key": "developer",
                "label": "Developer",
                "countries": jurisdictions(
                    "developer_jurisdictions", record.developer_country
                ),
            },
            {
                "key": "location",
                "label": places.get("location_label", "Location"),
                "countries": jurisdictions("case_jurisdictions", record.location),
            },
        ],
    }


def highlight_eligible(record: Record, profile: CaseProfile | None) -> bool:
    """Honor a reviewed decision without removing the case from the database."""
    if profile is None or profile.case_id != record.id:
        return True
    decision = profile.fields["editorial.inclusion_decision"]
    reviewed = (
        decision.state == "value_present"
        and decision.review_state == "reviewed"
        and decision.provenance is not None
        and decision.provenance.kind == "source_review"
        and decision.provenance.reviewed_on is not None
    )
    return not (
        reviewed
        and decision.value is not None
        and decision.value.kind == "structured"
        and decision.value.data.get("highlight_eligible") is False
    )


def door_features(
    records: list[Record], profiles: dict[str, CaseProfile] | None = None
) -> tuple[list[Record], list[dict]]:
    """Feature the deepest eligible benefits, with distinct recent cases."""
    profiles = profiles or {}
    eligible = [r for r in records if highlight_eligible(r, profiles.get(r.id))]
    deep = sorted(
        (r for r in eligible if r.deepest is not None),
        key=lambda r: (
            -r.deepest,
            EVIDENCE_ORDER.index(r.evidence_word),
            -r.date_observed.toordinal(),
            r.id,
        ),
    )[:5]
    featured = {r.id for r in deep}
    newest_groups = latest(
        [r for r in eligible if r.id not in featured], n=3, profiles=profiles
    )
    recent = [item for group in newest_groups for item in group["items"]]
    return deep, recent


def rail_rows(
    records: list[Record], taxonomy, orgs: list[dict], profiles=None
) -> list[dict]:
    """The database's inventory, one line per way in: a number and the words it counts."""
    countries = {
        c for r in records for c in countries_of(r, (profiles or {}).get(r.id))
    }
    sources = sum(r.source_count for r in records)
    briefs = sum(1 for r in records if r.brief)
    rows = [
        ("lists", f"{len(records):,}", "cases"),
        ("matrix", str(len(taxonomy.benefits)), "kinds of good"),
        ("map", str(len(orgs)), f"entities in {len(countries)} countries"),
        ("data", f"{sources:,}", "sources"),
        ("roles", "4", "roles"),
        ("latest", "", "Newest"),
        ("briefs", str(briefs), "brief" if briefs == 1 else "briefs"),
        ("random", "", "One at random"),
        ("submit", "", "Send a benefit"),
    ]
    return [
        {
            "key": k,
            "number": n,
            "words": w,
            "to": "orgs" if w.startswith("entities") else "",
        }
        for k, n, w in rows
        if (n != "0")
    ]


EVIDENCE_RANK = [
    ("peer-reviewed", {"peer-reviewed study", "case report"}),
    (
        "official report",
        {
            "regulatory document",
            "court document",
            "audit report",
            "inquiry report",
            "assessment report",
            "evaluation report",
            "report",
            "dataset",
        },
    ),
    ("descriptive report", {"descriptive report"}),
    ("preprint", {"preprint"}),
    ("news report", {"news report"}),
]


def evidence_of(record: Record) -> str:
    """The strongest kind of source written independently of the system."""
    kinds = {e.kind for e in record.evidence if e.independent}
    for label, members in EVIDENCE_RANK:
        if kinds & members:
            return label
    return "other"


def independent_of(record: Record) -> int:
    return sum(1 for g in source_groups(record) if g["written_by"] == "independent")


STAGES = (
    ("proposed", "Proposed"),
    ("simulated", "Tested in a simulation"),
    ("laboratory test", "Tested in a laboratory"),
    ("pilot", "In a pilot"),
    ("routine use", "In routine use"),
    ("scaling", "Expanding"),
    ("retired", "Retired"),
    ("not established", "Not established"),
)
STAGE_ALIASES = {
    "operational use": "routine use",
    "operational clinical use": "routine use",
    "individual use": "routine use",
    "validation and reported deployment": "routine use",
    "research use": "laboratory test",
    "retrospective test": "simulated",
    "clinical trials": "pilot",
    "pilot and scaling": "scaling",
    "pilot and planned rollout": "pilot",
    "pilot and announced operation": "pilot",
    "pilot, later withdrawn": "retired",
    "unknown": "not established",
}


def stage_of(profile) -> str:
    """The stage of use recorded in a case profile, in the published vocabulary."""
    if profile is None:
        return "not established"
    fields = profile.fields if hasattr(profile, "fields") else profile.get("fields", {})
    resolution = fields.get("deployment_stage")
    if resolution is None:
        return "not established"
    data = (
        resolution.model_dump(mode="json")
        if hasattr(resolution, "model_dump")
        else resolution
    )
    value = data.get("value") or {}
    if data.get("state") != "value_present" or value.get("kind") != "structured":
        return "not established"
    stage = str((value.get("data") or {}).get("classification") or "").strip().lower()
    stage = STAGE_ALIASES.get(stage, stage)
    return stage if stage in dict(STAGES) else "not established"


KIND_LABELS = {
    "benefit created": "Benefit created",
    "harm prevented": "Harm prevented",
    "protective response": "Protective response",
    "aggregate result": "Aggregate result",
    "program": "Program",
}


# One Bootstrap icon for each of O*NET's four categories of work activity.
ACTIVITY_CATEGORY_ICONS = {
    "Information Input": "eye",
    "Mental Processes": "puzzle",
    "Work Output": "tools",
    "Interacting With Others": "people",
}


# The broad benefits. Ten category names come from the Special Competitive Studies Project
# and Johns Hopkins APL's "Framework for Identifying Highly Consequential AI Use Cases"
# (2023), Appendix 1, each with the harm that SCSP pairs with it. The definitions are the
# database's own. The last four categories are the database's additions.

CATEGORIES = [
    (
        "physical_health",
        "Physical health",
        "People’s physical well-being protected.",
        "Physical injury",
    ),
    (
        "emotional_health",
        "Emotional or psychological health",
        "Better mental health.",
        "Emotional or psychological injury",
    ),
    (
        "opportunity_access",
        "Opportunity access",
        "Better access to opportunity.",
        "Opportunity loss",
    ),
    (
        "economic_access",
        "Economic access",
        "Fairer access to money for people who had less.",
        "Economic loss",
    ),
    (
        "liberty_protection",
        "Liberty protection",
        "Rights defended.",
        "Liberty loss",
    ),
    (
        "privacy_protection",
        "Privacy protection",
        "Personal information kept from misuse.",
        "Privacy loss",
    ),
    (
        "environmental_impact",
        "Positive environmental impact",
        "The environment protected. A forecast of natural disaster is placed here.",
        "Negative environmental impact",
    ),
    (
        "incentivization",
        "Incentivization",
        "People encouraged toward choices that serve them.",
        "Manipulation",
    ),
    (
        "social_improvement",
        "Social improvement",
        "Public life strengthened through accountability.",
        "Social detriment",
    ),
    (
        "operational_improvement",
        "Operational improvement",
        "An organization’s work made more productive.",
        "Operational degradation",
    ),
    (
        "knowledge_discovery",
        "Knowledge discovery",
        "Something new found through research.",
        None,
    ),
    (
        "culture",
        "Culture",
        "A gain to culture.",
        None,
    ),
    (
        "accessibility",
        "Accessibility",
        "Barriers to taking part removed.",
        None,
    ),
    ("animal_health", "Animal health", "Animals kept healthy.", None),
]
CATEGORY_NAMES = {key: name for key, name, _, _ in CATEGORIES}
SCSP_REPORT_URL = "https://www.scsp.ai/reports/hcai/"


def _lens_rows(records: list[Record], entries: list[dict], members) -> list[dict]:
    """Count the benefits under each entry of a scheme, with SCSP's mean magnitude where documented."""
    rows = []
    for entry in entries:
        linked = [r for r in records if entry["key"] in members(r)]
        points = [r.magnitude_points for r in linked if r.magnitude_points is not None]
        rows.append(
            {
                **entry,
                "count": len(linked),
                "independent": sum(r.evidence_word != "claimed" for r in linked),
                "high": sum(r.evidence_word == "found" for r in linked),
                # SCSP's aggregate: the plain mean of the category's magnitudes, exact.
                "magnitude": (
                    Fraction(sum(points), 200 * len(points)) if points else None
                ),
                "magnitude_n": len(points),
            }
        )
    # Highest magnitude first. Entries with none follow, the largest first.
    return sorted(
        rows,
        key=lambda row: (
            row["magnitude"] is None,
            -(row["magnitude"] or 0),
            -row["count"],
        ),
    )


def broad_benefits(
    records: list[Record], activities: dict, taxonomy: Taxonomy
) -> list[dict]:
    """The broad benefits of SCSP and APL, with the categories that the editor added."""
    scsp = _lens_rows(
        records,
        [
            {
                "key": key,
                "name": name,
                "description": description,
                "harm": harm,
                "added": harm is None,
            }
            for key, name, description, harm in CATEGORIES
        ],
        lambda r: r.benefit_categories,
    )
    unplaced = sum(1 for r in records if not r.benefit_categories)
    return [
        {
            "key": "scsp",
            "label": "SCSP and APL",
            "param": "broad",
            "rows": scsp,
            "unplaced": unplaced,
        },
    ]


def policy_areas(records: list[Record]) -> list[dict]:
    """The policy areas with their benefits, each with its subtopics that have benefits."""
    if not policy_counts([r.id for r in records]):
        return []
    subtopics = Counter(policy_of(r.id)["code"] for r in records)
    entries = []
    for topic in TOPICS:
        named = [
            f"{sub['name']} {subtopics[sub['code']]:,}"
            for sub in sorted(topic["subtopics"], key=lambda sub: -subtopics[sub["code"]])
            if subtopics[sub["code"]] and sub["name"] not in ("General", "Other", topic["name"])
        ]
        entries.append(
            {
                "key": topic["name"],
                "name": topic["name"],
                "description": "; ".join(named),
                "harm": None,
                "added": False,
            }
        )
    # The areas stand in the codebook's own order.
    order = [topic["name"] for topic in TOPICS]
    rows = sorted(
        _lens_rows(records, entries, lambda r: [policy_name(r.id)]),
        key=lambda row: order.index(row["key"]),
    )
    return [{"key": "cap", "label": "Policy areas", "param": "policy", "head": "Policy area", "rows": rows, "unplaced": 0}]


PURPOSE_STOP = set(
    "the a an and or of to in for on with by at from as that this its their it is was were be been are so "
    "which who whom whose what when where how into onto over under than then also not no nor but if while "
    "built build builds made make makes using use used uses system systems ai model models tool tools "
    "service services software platform application app apps company team project program programme "
    "help helps helped support supports new one two three each every any all more most other such can could "
    "would should may might will shall do does did done being have has had about across after before between "
    "through within without out up down off per via among against during until since because "
    "them they him her his hers data give gives gave real also well very much many some only into".split()
)


def purpose_tally(records: list[Record], limit: int = 24) -> list[tuple[str, int]]:
    """The commonest words in the makers' stated purposes, counted once per benefit."""
    import re as _re

    counter: Counter = Counter()
    for r in records:
        words = {w for w in _re.findall(r"[a-z][a-z-]{3,}", (r.purpose or "").lower()) if w not in PURPOSE_STOP}
        counter.update(words)
    return counter.most_common(limit)


def purpose_word_values(record: Record, chosen: list[str]) -> list[str]:
    """The concordance's words that stand in this benefit's purpose, counted as the tally counts them."""
    import re as _re

    words = set(_re.findall(r"[a-z][a-z-]{3,}", (record.purpose or "").lower()))
    return [word for word in chosen if word in words]


def purpose_concordance(records: list[Record], words: list[tuple[str, int]], lines: int = 3, reach: int = 46) -> list[dict]:
    """Each of the commonest words of purpose in the middle of a few purposes, as a concordance sets it."""
    import re as _re

    out = []
    used: set[str] = set()
    stems: set[str] = set()
    for word, n in words:
        # A second form of a word already set (wants, wanted) adds nothing to the concordance.
        if word[:4] in stems or len(out) == 10:
            continue
        stems.add(word[:4])
        found = []
        for r in records:
            text = " ".join((r.purpose or "").split())
            hit = _re.search(rf"\b{_re.escape(word)}\b", text, flags=_re.I)
            if not hit or r.id in used:
                continue
            left, right = text[: hit.start()], text[hit.end():]
            if len(left) > reach:
                left = "… " + left[-reach:].split(" ", 1)[-1]
            if len(right) > reach:
                right = right[:reach].rsplit(" ", 1)[0] + " …"
            if len(left) < 12 or len(right) < 12:
                continue
            found.append({"id": r.id, "left": left, "mid": text[hit.start(): hit.end()], "right": right})
            used.add(r.id)
            if len(found) == lines:
                break
        if found:
            out.append({"word": word, "n": n, "lines": found})
    return out


def brief_points(records: list[Record], limit: int = 10) -> list[dict]:
    """The benefits that a body with authority found, deepest first, for the policymakers' brief."""
    from .modes import _found_body

    found = [r for r in records if r.evidence_word == "found" and r.deepest and _found_body(r)]
    found.sort(key=lambda r: (-r.deepest, -(r.magnitude or 0), -r.date_observed.toordinal(), r.id))
    def later(r: Record) -> str:
        # What became of the finding, in the words of the benefit's page.
        status = r.later.status if r.later else "unknown"
        return "" if status == "unknown" else LATER_LABELS[status].lower()

    return [
        {"id": r.id, "title": (r.headline or r.title), "body": _found_body(r), "year": r.date_observed.year, "depth": r.deepest, "later": later(r)}
        for r in found[:limit]
    ]


def remedy_key(record: Record) -> str:
    """Whether the benefit's own sources name the harm it answers, or the harm is a comparable one."""
    pair = record.paired_incident
    if not pair:
        return "none"
    return "named" if (pair.basis or "").strip().lower().startswith(("named by", "direct", "partly direct")) else "comparable"


def language_key(record: Record) -> str:
    """The language of the first quotation in another language, or none."""
    for e in record.evidence:
        if e.quote and e.quote_translation:
            return language_of(e.quote, str(e.url or ""))
    return "none"


def certainty_key(record: Record) -> str:
    level = certainty_fields(record).get("level")
    return level if level in CERTAINTY_ORDER else "none"


def design_key(record: Record) -> str:
    sure = certainty_fields(record)
    return (sure.get("design") or "none") if sure.get("level") in CERTAINTY_ORDER else "none"


def week_key_of(record: Record, profile=None) -> str:
    """The week of a benefit dated within the last half year, by the date its sources give."""
    item = latest_item(record, profile)
    when = item.get("date") if item else None
    return week_key(when) if when and recent(when) else "none"



def facets(
    records: list[Record], taxonomy: Taxonomy, profiles=None, activities=None
) -> list[dict]:
    """Facet values with counts over the whole dataset; the page recounts them live."""
    by_count = lambda counter: sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    depth_counter = Counter(
        "n/a" if r.deepest is None else str(r.deepest) for r in records
    )
    stage_counter = Counter(stage_of((profiles or {}).get(r.id)) for r in records)
    kind_counter = Counter(r.category for r in records)
    out = [
        {
            "key": "kind",
            "label": "Kind",
            "values": [
                {"value": v, "label": label, "count": kind_counter[v]}
                for v, label in KIND_LABELS.items()
                if kind_counter[v]
            ],
        },
        {
            "key": "stage",
            "label": "Stage of use",
            "values": [
                {"value": v, "label": label, "count": stage_counter.get(v, 0)}
                for v, label in STAGES
                if stage_counter.get(v, 0)
            ],
        },
        {
            "key": "depth",
            "label": "Depth",
            "values": [
                {
                    "value": v,
                    "label": "Not rated" if v == "n/a" else v,
                    "count": depth_counter.get(v, 0),
                    "cls": "unassessed" if v == "n/a" else f"d{v}",
                }
                for v in ("5", "4", "3", "2", "1", "n/a")
            ],
        },
        {
            "key": "group",
            "label": "Beneficiary",
            "values": [
                {"value": g, "label": GROUP_WORDS[g][0].upper() + GROUP_WORDS[g][1:], "count": n}
                for g, n in by_count(
                    Counter(rt.group.value for r in records for rt in r.ratings)
                )
            ],
        },
        {
            "key": "broad",
            "label": "Broad benefit",
            "values": [
                {"value": key, "label": name, "count": n}
                for key, name, _, _ in CATEGORIES
                if (n := sum(1 for r in records if key in r.benefit_categories))
            ],
        },
        {
            "key": "policy",
            "label": "Policy area",
            "values": [
                {"value": name, "label": name, "count": n}
                for name, n in policy_counts([r.id for r in records])
                if n
            ],
        },
        {
            "key": "sector",
            "label": "Sector",
            "values": [
                {"value": v, "label": v, "count": n}
                for v, n in by_count(Counter(sector_of(r) for r in records))
            ],
        },
        {
            "key": "country",
            "label": "Country",
            "values": [
                {"value": v, "label": v, "count": n}
                for v, n in sorted(
                    Counter(
                        c
                        for r in records
                        for c in country_values(r, (profiles or {}).get(r.id))
                    ).items(),
                    key=lambda kv: (kv[0] == "Unstated", -kv[1], kv[0]),
                )
            ],
        },
        {
            "key": "unexpected",
            "label": "Planned or not",
            "values": [
                {"value": v, "label": {"yes": "No one planned it", "no": "Planned by the makers", "unknown": "Not stated"}.get(v, v), "count": n}
                for v, n in sorted(
                    Counter(
                        (
                            "unknown"
                            if r.unexpected is None
                            else "yes" if r.unexpected else "no"
                        )
                        for r in records
                    ).items(),
                    reverse=True,
                )
            ],
        },
    ]
    out.append(
        {
            "key": "evidence",
            "label": "Confidence",
            "values": [
                {
                    "value": v,
                    "label": v,
                    "count": n,
                    "level": EVIDENCE_LEVEL_NAMES[LEVEL_OF_EVIDENCE[v]],
                }
                for v, n in sorted(
                    Counter(r.evidence_word for r in records).items(),
                    key=lambda kv: EVIDENCE_ORDER.index(kv[0]),
                )
            ],
        }
    )
    out.append(
        {
            "key": "claim",
            "label": "Claim",
            "values": [
                {"value": v, "label": v, "count": n}
                for v, n in sorted(
                    Counter(r.claim_status for r in records).items(),
                    key=lambda kv: (
                        CLAIM_ORDER.index(kv[0]) if kv[0] in CLAIM_ORDER else 99
                    ),
                )
            ],
        }
    )
    out.append(
        {
            "key": "developer",
            "label": "Developer",
            "values": [
                {"value": v, "label": v, "count": n}
                for v, n in by_count(Counter(developer_of(r) for r in records))
            ],
        }
    )
    comparison_counter = Counter(comparison_key(r) for r in records)
    later_counter = Counter(later_key(r) for r in records)
    origin_counter = Counter(
        origin_key(r, country_values(r, (profiles or {}).get(r.id))) for r in records
    )
    region_counter = Counter(
        region
        for r in records
        for region in region_values(country_values(r, (profiles or {}).get(r.id)))
    )
    made_region_counter = Counter(made_region(r) for r in records)
    since_counter = Counter(since_key(r) for r in records)
    soon_counter = Counter(soon_key(r.id) for r in records)
    tries_counter = Counter(tries_key(r) for r in records)
    lag_counter = Counter(lag_key(r) for r in records)
    year_counter = Counter(year_key(r) for r in records)
    party_counter = Counter(v for r in records for v in party_values(r))
    age_counter = Counter(age_key(r) for r in records)
    sense_counter = Counter(sense_key(r.id) for r in records)
    independent_counter = Counter(independent_key(r) for r in records)
    learns_counter = Counter(learns_key(r) for r in records)
    say_counter = Counter(say_key(r.id) for r in records)
    share_counter = Counter(share_key(r) for r in records)
    named_counter = Counter(v for r in records for v in named_values(r))
    maker_named_counter = Counter(maker_named_key(r) for r in records)
    depth_group_counters = {
        g: Counter(depth_group_key(r, g) for r in records) for g in GROUP_LABELS
    }
    input_counters = {
        "reach": Counter(reach_key(r) for r in records),
        "lasting": Counter(lasting_key(r) for r in records),
        "often": Counter(often_key(r) for r in records),
    }
    unrated_counter = Counter(unrated_key(r) for r in records)
    language_counter = Counter(language_key(r) for r in records)
    remedy_counter = Counter(remedy_key(r) for r in records)
    certainty_counter = Counter(certainty_key(r) for r in records)
    design_counter = Counter(design_key(r) for r in records)
    week_counter = Counter(week_key_of(r, (profiles or {}).get(r.id)) for r in records)
    side_counter = Counter(side_key(r.id) for r in records)
    change_counter = Counter(change_key(r) for r in records)
    cost_counter = Counter(v for r in records for v in cost_values(r, (profiles or {}).get(r.id)))
    gap_counter = Counter(
        v
        for r in records
        for v in gap_values(
            r, (profiles or {}).get(r.id), independent_key(r), learns_key(r), share_key(r), comparison_key(r), later_key(r),
            bool(r.system) and not is_placeholder(r.system),
        )
    )
    depth_words = {"1": "1", "2": "2", "3": "3", "4": "4", "5": "5", "n/a": "Not rated"}
    # The bands in the Guide's words, so that no chart says "Band 3".
    band_words = {
        "reach": {"1": "One person or organization", "2": "Up to 99 people or 9 organizations", "3": "Up to 9,999 people or 99 organizations", "4": "Up to 999,999 people or 999 organizations", "5": "A million people or more", "none": "No band"},
        "lasting": {"1": "One occasion", "2": "Days to weeks", "3": "Months", "4": "At least a year", "5": "Permanent", "none": "No band"},
        "often": {"1": "Once", "2": "A few times a year", "3": "Monthly", "4": "Weekly", "5": "At least daily", "none": "No band"},
    }
    out.extend(
        [
            {
                "key": "say",
                "label": "Who had the final say",
                "values": [
                    {"value": v, "label": SAY_LABELS[v], "count": say_counter[v]}
                    for v in SAY_ORDER
                ],
            },
            {
                "key": "share",
                "label": "Who got a share",
                "values": [
                    {"value": v, "label": label, "count": share_counter[v]}
                    for v, label in SHARE_LABELS.items()
                ],
            },
            {
                "key": "named",
                "label": "What the sources name",
                "values": [
                    {"value": v, "label": label, "count": named_counter[v]}
                    for v, label in NAMED_LABELS.items()
                ],
            },
            {
                "key": "makerNamed",
                "label": "Maker named",
                "values": [
                    {"value": v, "label": label, "count": maker_named_counter[v]}
                    for v, label in (("yes", "Maker named"), ("no", "Maker not named"))
                ],
            },
            *[
                {
                    "key": key,
                    "label": f"Depth for {GROUP_LABELS[g].lower()}",
                    "values": [
                        {"value": v, "label": label, "count": depth_group_counters[g][v]}
                        for v, label in depth_words.items()
                    ],
                }
                for g, key in (("personal", "depthPersonal"), ("organizational", "depthOrganizational"), ("societal", "depthSocietal"))
            ],
            *[
                {
                    "key": key,
                    "label": label,
                    "values": [
                        {"value": v, "label": word, "count": input_counters[key][v]}
                        for v, word in band_words[key].items()
                    ],
                }
                for key, label in (("reach", "Reach"), ("lasting", "Duration"), ("often", "Frequency"))
            ],
            {
                "key": "unrated",
                "label": "Why there is no magnitude",
                "values": [
                    {"value": v, "label": label, "count": unrated_counter[v]}
                    for v, label in list(UNRATED_LABELS.items()) + [("none", "Has a magnitude")]
                ],
            },
            {
                "key": "side",
                "label": "Whom it helps in the justice system",
                "values": [
                    {"value": v, "label": SIDE_LABELS[v], "count": side_counter[v]}
                    for v in SIDE_ORDER
                ],
            },
            {
                "key": "change",
                "label": "How much the figure changed",
                "values": [
                    {"value": v, "label": label, "count": change_counter[v]}
                    for v, label in CHANGE_LABELS.items()
                ],
            },
            {
                "key": "cost",
                "label": "Kind of cost",
                "values": [
                    {"value": v, "label": label, "count": cost_counter[v]}
                    for v, label in COST_LABELS.items()
                ],
            },
            {
                "key": "gap",
                "label": "What the sources leave out",
                "values": [
                    {"value": v, "label": label, "count": gap_counter[v]}
                    for v, label in GAP_LABELS.items()
                ],
            },
            {
                "key": "remedy",
                "label": "The harm answered",
                "values": [
                    {"value": v, "label": label, "count": remedy_counter[v]}
                    for v, label in (("named", "Named by the benefit’s sources"), ("comparable", "A comparable harm"))
                    if remedy_counter[v]
                ],
            },
            {
                "key": "language",
                "label": "Language of the source",
                "values": [
                    {"value": v, "label": LANGUAGE_NAMES.get(v, v), "count": n}
                    for v, n in sorted(language_counter.items(), key=lambda kv: (-kv[1], kv[0]))
                    if v != "none"
                ],
            },
            {
                "key": "certainty",
                "label": "Certainty",
                "values": [
                    {"value": v, "label": CERTAINTY_LABELS[v], "count": certainty_counter[v]}
                    for v in CERTAINTY_ORDER
                    if certainty_counter[v]
                ],
            },
            {
                "key": "design",
                "label": "How the benefit was tested",
                "values": [
                    {"value": v, "label": v[0].upper() + v[1:], "count": n}
                    for v, n in sorted(design_counter.items(), key=lambda kv: (-kv[1], kv[0]))
                    if v != "none"
                ],
            },
            {
                "key": "week",
                "label": "Week of the benefit",
                "values": [
                    {"value": v, "label": week_label(v), "count": n}
                    for v, n in sorted(week_counter.items(), key=lambda kv: kv[0], reverse=True)
                    if v != "none"
                ],
            },
            {
                "key": "comparison",
                "label": "Comparison",
                "values": [
                    {"value": v, "label": label, "count": comparison_counter[v]}
                    for v, label in COMPARISON_LABELS.items()
                    if comparison_counter[v]
                ],
            },
            {
                "key": "later",
                "label": "Later outcome",
                "values": [
                    {"value": v, "label": label, "count": later_counter[v]}
                    for v, label in LATER_LABELS.items()
                    if later_counter[v] and v != "none"
                ],
            },
            {
                "key": "learns",
                "label": "Learns from data",
                "values": [
                    {"value": v, "label": label, "count": learns_counter[v]}
                    for v, label in LEARNS_LABELS.items()
                    if learns_counter[v] and v != "none"
                ],
            },
            {
                "key": "independent",
                "label": "Independent evidence",
                "values": [
                    {"value": v, "label": label, "count": independent_counter[v]}
                    for v, label in INDEPENDENT_LABELS.items()
                    if independent_counter[v]
                ],
            },
            {
                "key": "origin",
                "label": "Where it was made",
                "values": [
                    {"value": v, "label": label, "count": origin_counter[v]}
                    for v, label in ORIGIN_LABELS.items()
                ],
            },
            {
                "key": "region",
                "label": "Region where the system was used",
                "values": [
                    {"value": v, "label": v, "count": region_counter[v]}
                    for v in REGION_ORDER
                ],
            },
            {
                "key": "madeRegion",
                "label": "Region where its maker is based",
                "values": [
                    {"value": v, "label": v, "count": made_region_counter[v]}
                    for v in REGION_ORDER
                ],
            },
            {
                "key": "since",
                "label": "Years to the latest report",
                "values": [
                    {"value": v, "label": label, "count": since_counter[v]}
                    for v, label in SINCE_LABELS.items()
                ],
            },
            {
                "key": "soon",
                "label": "How soon the alarm came",
                "values": [
                    {"value": v, "label": label, "count": soon_counter[v]}
                    for v, label in SOON_LABELS.items()
                ],
            },
            {
                "key": "sense",
                "label": "Which way the time runs",
                "values": [
                    {"value": v, "label": label, "count": sense_counter[v]}
                    for v, label in SENSE_LABELS.items()
                ],
            },
            {
                "key": "tries",
                "label": "Other settings it was tried in",
                "values": [
                    {"value": v, "label": label, "count": tries_counter[v]}
                    for v, label in TRIES_LABELS.items()
                ],
            },
            {
                "key": "lag",
                "label": "From the makers\u2019 claim to the first independent source",
                "values": [
                    {"value": v, "label": label, "count": lag_counter[v]}
                    for v, label in LAG_LABELS.items()
                ],
            },
            {
                "key": "year",
                "label": "Year of the benefit",
                "values": [
                    {"value": v, "label": label, "count": year_counter[v]}
                    for v, label in YEAR_LABELS.items()
                ],
            },
            {
                "key": "party",
                "label": "Sources by the parties",
                "values": [
                    {"value": v, "label": label, "count": party_counter[v]}
                    for v, label in PARTY_LABELS.items()
                ],
            },
            {
                "key": "age",
                "label": "Years since the latest report",
                "values": [
                    {"value": v, "label": label, "count": age_counter[v]}
                    for v, label in AGE_LABELS.items()
                ],
            },
        ]
    )
    return out


COMPARISON_LABELS = {
    "measured": "Measured comparison",
    "assumed": "Assumed comparison",
    "none": "No comparison recorded",
}
LATER_LABELS = {
    "persisted": "Persisted",
    "scaled": "Expanded",
    "challenged": "Challenged",
    "litigated": "Taken to court",
    "reversed": "Reversed",
    "withdrawn": "Withdrawn",
    "declined": "Declined after a pilot",
    "undelivered": "Promised, not delivered",
    "unknown": "Nothing later known",
    "none": "Not yet checked",
}
LEARNS_LABELS = {
    "shown": "Shown by a source",
    "not shown": "Not shown",
    "none": "Not yet checked",
}
INDEPENDENT_LABELS = {
    "yes": "Independent evidence",
    "no": "Only the parties' claims",
}


def comparison_key(record: Record) -> str:
    return record.comparator.basis if record.comparator else "none"


def later_key(record: Record) -> str:
    return record.later.status if record.later else "none"


def metric_adds(record: Record) -> bool:
    """A row shows its figure line only when the line holds a number that the summary lacks."""
    if not record.metric:
        return False
    numbers = [n.rstrip(".,") for n in re.findall(r"\d[\d,.]*", record.metric)]
    return any(n and n not in (record.summary or "") for n in numbers)


def learns_key(record: Record) -> str:
    return record.learns_from_data.value if record.learns_from_data else "none"


def independent_key(record: Record) -> str:
    """A court, regulator, study or report with no tie to the system supports the benefit."""
    return "no" if record.evidence_word == "claimed" else "yes"


def search_blob(record: Record) -> str:
    bits = [
        record.id,
        record.title,
        record.summary,
        record.system,
        record.domain,
        record.segment or "",
        record.benefit_type,
        record.developer or "",
        record.deployer or "",
        record.location or "",
        plain(record.headline or ""),
        record.metric or "",
        record.benefit_status or "",
        *record.registry_ids.keys(),
        *record.registry_ids.values(),
    ]
    return " ".join(bits).lower()


SEARCH_SKIP_LABELS = {"Strength of the evidence"}


def search_fields(record: Record, public_groups: list[dict]) -> list[tuple[str, str]]:
    """Index only the answers and notes that a reader can see on the record.

    Public groups must come from ``public_profile``. Raw profile values can
    contain withheld material and editorial provenance, so they never enter
    search. Labels remain separate from answers so that a query for an actual
    model does not match a record merely because it has a Model field.
    """
    fields = [
        ("Title", plain(record.headline or record.title)),
        ("Identifier", record.id),
        ("Summary", plain(record.summary)),
    ]
    # The account is printed on the benefit's page, and it is often the only place
    # that names a city or a regulator's mark.
    if record.account:
        fields.append(("Account", plain(record.account)))
    for group in public_groups:
        for field in group["fields"]:
            label = field["display_label"]
            # The grade sentence is generated for every record ("no finding by a
            # regulator or court"), so indexing it would match words that the
            # record does not concern.
            if label in SEARCH_SKIP_LABELS:
                continue
            fields.append((label, plain(field["answer"])))
            if field["editor_note"]:
                fields.append((f"{label}, editor’s note", plain(field["editor_note"])))
            for link in field.get("links", []):
                fields.append((label, link["title"]))
    for evidence in record.evidence:
        fields.extend(
            (label, plain(value))
            for label, value in (
                ("Source", evidence.title or evidence.citation),
                (
                    "Source",
                    (
                        evidence.citation
                        if evidence.title and evidence.citation != evidence.title
                        else None
                    ),
                ),
                ("Passage from a source", evidence.quote),
                ("Passage from a source, translated", evidence.quote_translation),
            )
            if value
        )
    # The identifiers appear on the public record but need not be repeated in
    # its embedded field answers.
    identifiers = " ".join(record.registry_ids.values())
    if identifiers:
        fields.append(("Identifier", identifiers))
    return list(dict.fromkeys((label, value) for label, value in fields if value))


def search_index(fields_by_id: dict[str, list[tuple[str, str]]]) -> dict:
    """Pool repeated public answers in the index that loads on the first search."""
    labels: dict[str, int] = {}
    values: dict[str, int] = {}
    records = {}
    for case_id, fields in fields_by_id.items():
        records[case_id] = [
            [
                labels.setdefault(label, len(labels)),
                values.setdefault(value, len(values)),
            ]
            for label, value in fields
        ]
    return {
        "version": 2,
        "labels": list(labels),
        "values": list(values),
        "records": records,
    }


# The order of the values in each row of browse.json.
BROWSE_KEYS = [
    "id",
    "group",
    "depth",
    "sector",
    "country",
    "kind",
    "status",
    "stage",
    "date",
    "dateBasis",
    "unexpected",
    "evidence",
    "claim",
    "made",
    "developer",
    "deployer",
    "broad",
    "magnitude",
    "sources",
    "headline",
    "comparison",
    "later",
    "independent",
    "learns",
    "result",
    "dateShown",
    "modes",
    "lens",
    "origin",
    "region",
    "madeRegion",
    "since",
    "soon",
    "sense",
    "tries",
    "lag",
    "year",
    "party",
    "age",
    "say",
    "share",
    "named",
    "makerNamed",
    "depthPersonal",
    "depthOrganizational",
    "depthSocietal",
    "reach",
    "lasting",
    "often",
    "unrated",
    "side",
    "change",
    "cost",
    "gap",
    "language",
    "certainty",
    "design",
    "week",
    "remedy",
    "impact",
    "likelihood",
    "word",
    "reported",
    "happened",
    "policy",
]

# Key fields rank first in search. Other public answers are the details.
SEARCH_MAIN_LABELS = {
    "Title",
    "Identifier",
    "Summary",
    "System",
    "Model",
    "Provider",
    "Developer of the application",
    "Participants",
    "Sector",
    "Jurisdictions",
    "Beneficiaries",
    "Kinds of beneficiary",
    "Category",
    "Benefit",
    "Benefits",
    "Other identifiers",
}
# Generated bookkeeping, never what a reader searches for.
SEARCH_DROP_LABELS = {
    "Rubric",
    "Assessor",
    "Alternative assessments",
    "Fill",
    "Number",
    "Scope",
    "Revisions",
    "Mappings to other schemes",
    "Language",
    "Status of the outcome",
    "Citable summary",
    "Access",
    "Links to the evidence",
    "Version",
    "Stage",
    "Dates",
    "Expected?",
    "Numbers of the sources",
    "Citations",
    "Ties to the system",
    "Identifiers of outcomes",
    "Related entries",
}
# Answers repeated across many benefits are stock sentences ("The study design is
# unclear."), except in fields whose repeated values are real names and places.
SEARCH_REPEATABLE_LABELS = {
    "Sector",
    "Category",
    "System",
    "Model",
    "Provider",
    "Developer of the application",
    "Participants",
    "Jurisdictions",
    "Kinds of beneficiary",
    "Collection of origin",
    "Entry in that collection",
    "Source",
}
STOCK_ANSWER = re.compile(
    r"^(?:Unresolved|Yes|No|Unknown|Independent|Not applicable)\.?$"
    r"|\b(?:is|are) (?:unclear|unknown|not established|not identified|not stated|not reported)\b"
    r"|\bha(?:s|ve) not been (?:established|identified|recorded)\b"
    r"|no longer states this information|explicit unresolved assignment",
    re.I,
)
# An editorial request for documentation, of any length, is not an answer.
STOCK_REQUEST = re.compile(
    r"Documentation identifying the organization responsible", re.I
)


def search_tiers(
    fields_by_id: dict[str, list[tuple[str, str]]],
) -> tuple[dict, dict]:
    """Split the public answers into the key fields and the details, without stock text."""
    counts = Counter(
        value for fields in fields_by_id.values() for value in {v for _, v in fields}
    )
    main: dict[str, list[tuple[str, str]]] = {}
    more: dict[str, list[tuple[str, str]]] = {}
    for case_id, fields in fields_by_id.items():
        main[case_id], more[case_id] = [], []
        for label, value in fields:
            base = label.removesuffix(", editor’s note")
            if base in SEARCH_DROP_LABELS:
                continue
            if STOCK_REQUEST.search(value) or (
                len(value) < 160 and STOCK_ANSWER.search(value)
            ):
                continue
            if counts[value] >= 15 and base not in SEARCH_REPEATABLE_LABELS:
                continue
            tier = main if label in SEARCH_MAIN_LABELS else more
            tier[case_id].append((label, value))
    return search_index(main), search_index(more)


ITALIC = re.compile(r"\*([^*]+)\*")

# Reviewed product, model, and feature names used in public case text. Keep these
# separate from the records so that exports retain their original plain text.
HOME_SYSTEM_NAMES = (
    "IDx-DR",
    "LumineticsCore",
    "Stentrode",
    "Utrecht NeuroProsthesis",
    "Intelligent Anti-Microbial System",
    "i.A.M.S",
    "Mindspark",
    "Cognitive Tutor Algebra I",
    "Pounce",
    "PROMPTS",
    "TRIM-AI",
    "XLM-RoBERTa",
    "STIMO-BSI",
    "REW-MSLM",
    "ARC-BCI",
    "FunSearch",
    "Codey",
    "PaLM 2",
    "ResNet50",
    "IBM PAIRS",
    "PS2 Pal",
    "TeachGPT",
    "GPT-4-0613",
    "Tutor CoPilot",
    "ECGSurvNet",
    "COMPOSER",
    "GEM",
    "AlphaFold-Multimer",
    "AlphaFold",
    "RoseTTAfold",
    "RoseTTAFold",
    "ColabFold",
    "Assembline",
    "AlphaProof",
    "AlphaGeometry 2",
    "AlphaEvolve",
    "Chemprop",
    "Ithaca",
    "MutCompute",
    "RFdiffusion",
    "BioPatRec",
    "BiNet",
    "TimeSformer",
    "iWare-E",
    "cnn-trad-fpool3",
    "DeepSeek-R1-0528",
    "DeepSeek-R1-Distill-Qwen-14B",
    "DeepSeek",
    "GraphCast",
    "LightGBM",
    "XGBoost",
    "GPT-5 mini",
    "GPT-5",
    "GPT-4o",
    "GPT-4",
    "ChatGPT",
    "Microsoft Copilot",
    "Gemini 2.5 Pro",
    "Claude Sonnet 4",
    "Claude Code",
    "Grok 2",
    "Grok",
    "o3",
    "AIFS Single v1",
    "PVNet",
    "Maxent",
    "Med-Gemini-3D",
    "EchoNext",
    "AresGW",
    "HEART-SAFE",
    "REACH VET",
    "CA-GPT",
    "YOLOv8",
    "YOLOv4",
    "STAR",
    "Skylight",
    "AI Door God",
    "thynC",
    "YES-TECH",
    "Lunit INSIGHT CXR",
    "ALERTCalifornia",
    "Android Earthquake Alerts",
    "Full Self-Driving",
    "SVO",
    "Benevolent Platform",
    "Apple Watch Series 10",
    "Apple Watch",
    "Fall Detection",
    "Lynxight",
    "Every Cure’s early drug-repurposing system",
    "MATRIX",
    "Viz.ai",
    "ADDWS",
    "Samsung Health Monitor",
    "Galaxy Watch4 Classic",
    "MADGRAV-2D",
    "MADGRAV",
)
HOME_SYSTEM_NAME = re.compile(
    r"(?<!\w)(?:"
    + "|".join(
        re.escape(name) for name in sorted(HOME_SYSTEM_NAMES, key=len, reverse=True)
    )
    + r")(?!\w)"
)


# An apostrophe inside or at the end of a word is set as a typographic one on the page. The
# data keeps the plain character, so that search and downloads match what sources print.
APOSTROPHE = re.compile(r"(?<=[^\W_])'(?=[^\W\d_])|(?<=s)'(?=[\s,.:)]|$)")


def typeset(text: str) -> str:
    """Google's becomes Google’s and users' becomes users’ for display."""
    return APOSTROPHE.sub("\u2019", text or "")


def title_shown(citation: str, title: str | None) -> bool:
    """Whether a citation already carries the source's title in any casing or punctuation."""
    if not title:
        return True
    squash = lambda t: re.sub(r"[^a-z0-9]+", "", t.lower())
    return squash(title) in squash(citation)


def headline_html(text: str) -> Markup:
    """A headline with its *asterisked* names set in italics."""
    return Markup(ITALIC.sub(r"<em>\1</em>", str(escape(typeset(text)))))


def home_text_html(text: str) -> Markup:
    """Italicize reviewed system names while escaping all source text."""
    text = typeset(text)
    text = re.sub(
        r"(\((?:\d+|[ivxlcdm]+)\)) (?=that\b)", lambda m: m.group(1) + "\u00a0", text
    )
    parts = []
    for index, segment in enumerate(ITALIC.split(text)):
        if index % 2:
            parts.append(Markup("<em>{}</em>").format(segment))
            continue
        start = 0
        for match in HOME_SYSTEM_NAME.finditer(segment):
            parts.append(escape(segment[start : match.start()]))
            parts.append(Markup('<i class="ai-system">{}</i>').format(match.group()))
            start = match.end()
        parts.append(escape(segment[start:]))
    return Markup("").join(parts)


FIELD_NAMES = {
    "organizations": re.compile(
        r"(?<!\w)(?:"
        + "|".join(re.escape(name) for name in sorted(LOGOS, key=len, reverse=True))
        + r")(?!\w)"
    ),
    "countries": re.compile(
        r"(?<!\w)(?:"
        + "|".join(re.escape(name) for name in sorted(FLAGS, key=len, reverse=True))
        + r")(?!\w)"
    ),
}


def field_answer_html(text: str, key: str) -> Markup:
    """Keep the answer's wording and add existing identity marks beside names."""
    if key == "places[]":
        names = FIELD_NAMES["countries"]
    elif key in {"actors[]", "systems[].provider"}:
        names = FIELD_NAMES["organizations"]
    else:
        return home_text_html(text)
    parts = []
    start = 0
    for match in names.finditer(text):
        parts.append(home_text_html(text[start : match.start()]))
        name = match.group()
        if key == "places[]":
            image = Markup(
                '<img src="../flags/{}" alt="" width="20" height="14" '
                'loading="lazy" decoding="async">'
            ).format(flag_of(name))
        else:
            width, height = logo_box(name, 20, 50)
            image = Markup(
                '<img src="../logos/{}" alt="" width="{}" height="{}" '
                'loading="lazy" decoding="async">'
            ).format(logo_thumb(name), width, height)
        parts.append(
            Markup('<span class="field-identity">{}<span>{}</span></span>').format(
                image, name
            )
        )
        start = match.end()
    parts.append(home_text_html(text[start:]))
    return Markup("").join(parts)


def plain(text: str) -> str:
    """A headline without its italics markers, for titles, metadata and search."""
    return ITALIC.sub(r"\1", text)


MARKERS = {"Singapore": (1.35, 103.82), "Kiribati": (1.45, 173.0), "Hong Kong": (22.3, 114.2)}

# The regions of the world's countries, following the United Nations M49 geographic regions,
# with the Americas split into Northern America and Latin America and the Caribbean.
REGIONS = json.loads((ROOT / "data" / "regions.json").read_text(encoding="utf-8"))
REGION_ORDER = [
    "Northern America",
    "Europe",
    "Asia",
    "Africa",
    "Latin America and the Caribbean",
    "Oceania",
    "Not stated",
]
ORIGIN_LABELS = {
    "home": "Made at home",
    "abroad": "Made abroad",
    "unstated": "Maker\u2019s country not stated",
}
SINCE_LABELS = {
    "same": "Same year or earlier",
    "1": "A year later",
    "2": "Two years later",
    "3to5": "Three to five years later",
    "over5": "More than five years later",
    "none": "No later date",
}


def made_country(record: Record) -> str:
    """The maker's country as one name on the map, or Unstated for compound and missing values."""
    value = (record.developer_country or "").strip()
    return value if value in REGIONS else "Unstated"


def origin_key(record: Record, countries: list[str]) -> str:
    """Whether the benefit was used in the maker's own country, elsewhere, or no one can say."""
    made = made_country(record)
    if made == "Unstated":
        return "unstated"
    return "home" if made in countries else "abroad"


def region_values(countries: list[str]) -> list[str]:
    """The regions of the countries where the benefit happened, in the fixed order."""
    found = {REGIONS.get(c, "Not stated") for c in countries if c and c != "Unstated"}
    regions = [r for r in REGION_ORDER if r in found]
    return regions or ["Not stated"]


def made_region(record: Record) -> str:
    return REGIONS.get(made_country(record), "Not stated")


YEAR_LABELS = {
    "le2019": "2019 or earlier",
    "2020": "2020 to 2021",
    "2022": "2022 to 2023",
    "2024": "2024",
    "2025": "2025",
    "2026": "2026",
}
PARTY_LABELS = {
    "makers": "The makers\u2019 claim",
    "deployer": "The deployer\u2019s account",
    "evaluator": "The evaluator\u2019s account",
    "beneficiary": "The beneficiary\u2019s account",
    "none": "No source by the parties",
}
AGE_LABELS = {
    "under1": "Under a year",
    "1to2": "One to two years",
    "2to5": "Two to five years",
    "5to10": "Five to ten years",
    "over10": "Ten years or more",
}


def year_key(record: Record) -> str:
    """The year of the benefit, in bands."""
    y = record.date_observed.year
    return "le2019" if y <= 2019 else "2020" if y <= 2021 else "2022" if y <= 2023 else "2024" if y == 2024 else "2025" if y == 2025 else "2026"


def party_values(record: Record) -> list[str]:
    """Which of the parties to the benefit wrote a source that supports it."""
    found = []
    for e in record.evidence:
        if e.written_by in ("makers", "deployer", "evaluator", "beneficiary") and e.supports_benefit is not False and e.written_by not in found:
            found.append(e.written_by)
    return found or ["none"]


def sentence_start(text: str) -> str:
    """A phrase with its first letter raised, unless the word is a name written in lower case."""
    if len(text) > 1 and text[0].islower() and text[1].islower():
        return text[0].upper() + text[1:]
    return text


# Votum's tablets name a place in a word or two. This file corrects the places that the rule
# for short places reads badly (data/votum-places.json).
_VOTUM_PLACES = ROOT / "data" / "votum-places.json"
VOTUM_PLACES = (
    {k: v for k, v in json.loads(_VOTUM_PLACES.read_text(encoding="utf-8")).items() if not k.startswith("_")}
    if _VOTUM_PLACES.exists()
    else {}
)


def units_per_dollar(fx) -> dict[str, str]:
    """Each currency's units to one US dollar at the month's InforEuro rates, for Fructus's board."""
    if not fx or "USD" not in fx.units_per_eur:
        return {}
    out = {"_label": fx.label}
    for code, rate in fx.units_per_eur.items():
        value = float(rate / fx.units_per_eur["USD"])
        out[code] = f"{value:,.0f}" if value >= 100 else f"{value:.1f}" if value >= 10 else f"{value:.2f}"
    return out


def usd_words(total: float) -> str:
    """A dollar total in words a reader can hold: US$ 1.2 billion, US$ 340 million, US$ 52,000."""
    value = float(total)
    if value >= 1e9:
        return f"US$ {value / 1e9:.1f} billion"
    if value >= 1e6:
        return f"US$ {value / 1e6:.0f} million"
    return f"US$ {value:,.0f}"


def viator_marks(records: list[Record], profiles) -> dict[str, dict]:
    """One point per benefit for Viator's marks: its first geocoded place, else the centre of the
    first country where it was used, in the map's own coordinates."""
    points: dict[str, dict] = {}
    for r in records:
        geo = GEOCODES.get(r.id) or []
        if geo and geo[0].get("lat") is not None:
            x, y = project(float(geo[0]["lat"]), float(geo[0]["lon"]))
            points[r.id] = {"x": round(x, 1), "y": round(y, 1), "place": place_label(geo[0]), "level": "place"}
            continue
        for country in country_values(r, (profiles or {}).get(r.id)):
            centre = country_centroid(country)
            if centre:
                points[r.id] = {"x": round(centre[0], 1), "y": round(centre[1], 1), "place": country, "level": "country"}
                break
    return points


def makers_for_faber(records: list[Record]) -> dict:
    """Each named maker's systems, for Faber's table, and the placeholders that name none."""
    from .modes import _short_system

    systems: dict[str, Counter] = {}
    placeholders = set()
    for r in records:
        maker = developer_of(r)
        if maker == "Unstated" or is_placeholder(maker):
            placeholders.add(maker)
            continue
        name = _short_system(r.system) if r.system and not is_placeholder(r.system) else ""
        if name:
            systems.setdefault(maker, Counter())[name] += 1
    joined = {}
    for maker, counter in systems.items():
        names = [n for n, _ in counter.most_common(3)]
        more = len(counter) - len(names)
        joined[maker] = ", ".join(names) + (f" and {more} more" if more > 0 else "")
    return {"systems": joined, "placeholders": placeholders}


def named_values(record: Record) -> list[str]:
    """Which of the maker, the system and the model version the sources name."""
    out = []
    maker = developer_of(record)
    if maker != "Unstated" and not is_placeholder(maker):
        out.append("maker")
    if record.system and not is_placeholder(record.system):
        out.append("system")
    if record.model_version:
        out.append("version")
    return out


def maker_named_key(record: Record) -> str:
    return "yes" if "maker" in named_values(record) else "no"


def age_key(record: Record, today: dt.date | None = None) -> str:
    """Years from the latest dated source, follow-up or attempt to the day of the build."""
    today = today or dt.date.today()
    dates = [record.date_observed] + [e.date for e in record.evidence if e.date]
    if record.later and record.later.date:
        dates.append(record.later.date)
    if record.replication:
        dates += [getattr(echo, "date", None) for echo in record.replication.echoes if getattr(echo, "date", None)]
    years = (today - max(dates)).days / 365.25
    return "under1" if years < 1 else "1to2" if years < 2 else "2to5" if years < 5 else "5to10" if years < 10 else "over10"


TRIES_LABELS = {
    "one": "One other setting",
    "two": "Two",
    "three": "Three",
    "four": "Four or more",
}
LAG_LABELS = {
    "first": "An independent source came first",
    "same": "The same day",
    "month": "Within a month",
    "year": "Within a year",
    "3years": "One to three years later",
    "over3": "More than three years later",
}


def tries_key(record: Record) -> str:
    """How many other settings the benefit was tried in, for Talea."""
    n = len(record.replication.echoes) if record.replication else 0
    return "" if n == 0 else "one" if n == 1 else "two" if n == 2 else "three" if n == 3 else "four"


def lag_key(record: Record) -> str:
    """Days from the earliest dated makers' or deployer's source to the earliest dated independent source that supports the benefit."""
    claims = [e.date for e in record.evidence if e.date and e.written_by in ("makers", "deployer")]
    checks = [e.date for e in record.evidence if e.date and e.written_by == "independent" and e.supports_benefit is not False]
    if not claims or not checks:
        return ""
    days = (min(checks) - min(claims)).days
    if days < 0:
        return "first"
    if days == 0:
        return "same"
    if days <= 31:
        return "month"
    if days <= 365:
        return "year"
    if days <= 3 * 365:
        return "3years"
    return "over3"


def since_key(record: Record) -> str:
    """Calendar years from the first report to the latest report found."""
    later = record.later
    if not later or later.status == "unknown":
        return ""
    if not later.date:
        return "none"
    years = later.date.year - record.date_observed.year
    if years <= 0:
        return "same"
    if years == 1:
        return "1"
    if years == 2:
        return "2"
    return "3to5" if years <= 5 else "over5"


def country_centroid(name: str) -> tuple[float, float] | None:
    """The center of a country's largest outline on the map, or its marker for the smallest states."""
    d = world.PATHS.get(name)
    if d:
        best = None
        for sub in d.split("M")[1:]:
            pts = [
                tuple(map(float, p.split(",")))
                for p in sub.replace("Z", " ").split()
                if "," in p
            ]
            if len(pts) < 3:
                continue
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            area = (max(xs) - min(xs)) * (max(ys) - min(ys))
            if best is None or area > best[0]:
                best = (area, (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        if best is not None:
            return (best[1], best[2])
    if name in MARKERS:
        lat, lon = MARKERS[name]
        return ((lon + 180) * world.WIDTH / 360, (84.0 - lat) * world.HEIGHT / 142.1)
    return None


def load_points() -> tuple[dict, dict]:
    """Geocoded places per record id and headquarters per developer name, from data/geocodes.json and data/hq.json."""
    geo = ROOT / "data" / "geocodes.json"
    hq = ROOT / "data" / "hq.json"
    return (
        json.loads(geo.read_text(encoding="utf-8")) if geo.exists() else {},
        json.loads(hq.read_text(encoding="utf-8")) if hq.exists() else {},
    )


GEOCODES, HEADQUARTERS = load_points()


def project(lat: float, lon: float) -> tuple[float, float]:
    return ((lon + 180) * world.WIDTH / 360, (84.0 - lat) * world.HEIGHT / 142.1)


def short_place(name: str) -> str:
    return name.split(",")[0].strip() if name else ""


def place_label(g: dict) -> str:
    """The place as the record states it; the geocoder's name only when the record gave coordinates."""
    stated = short_place(g.get("query", ""))
    if stated and not stated[0].isdigit():
        return stated
    return short_place(g.get("name", ""))


HOLLOW = {"country", "state"}
CITY_LEVEL = {
    "Delhi",
    "Chongqing",
    "Shanghai",
    "Beijing",
    "Tianjin",
    "Hong Kong",
    "Tokyo",
}


def is_region(g: dict) -> bool:
    """A geocode that names only a country or a first-level region, not a town; city-states and municipalities count as towns."""
    return (
        g.get("addresstype", "") in HOLLOW
        and short_place(g.get("query", "")) not in CITY_LEVEL
    )


def places_of(record: Record, profile=None) -> list[dict]:
    """Where the case happened, as points: each geocoded place, else the country's center (marked as such)."""
    countries = countries_of(record, profile)
    places = []
    for g in GEOCODES.get(record.id, []):
        named = case_jurisdictions(g.get("country", ""))
        country = next((name for name in named if name in countries), None)
        if country is None:
            # A geocoder must not put a case into an unrelated jurisdiction.
            continue
        x, y = project(g["lat"], g["lon"])
        exact = not is_region(g)
        if g.get("addresstype") == "country":
            center = country_centroid(country)
            if center is None:
                continue
            x, y = center
        places.append(
            {
                "key": (
                    f"country:{country}"
                    if g.get("addresstype") == "country"
                    else f"{round(g['lat'], 1)},{round(g['lon'], 1)}"
                ),
                "x": x,
                "y": y,
                "label": (
                    country
                    if g.get("addresstype") == "country"
                    else place_label(g) or country
                ),
                "country": country,
                "where": country,
                "exact": exact,
                "level": (
                    "country"
                    if g.get("addresstype") == "country"
                    else "region" if is_region(g) else "place"
                ),
            }
        )
    represented = {p["country"] for p in places}
    for country in countries:
        if country in represented:
            continue
        center = country_centroid(country)
        if center is not None:
            places.append(
                {
                    "key": f"country:{country}",
                    "x": center[0],
                    "y": center[1],
                    "label": country,
                    "country": country,
                    "where": country,
                    "exact": False,
                    "level": "country",
                }
            )
    # Multiple source locations can resolve to the same plotted point.
    return list({(place["key"], place["country"]): place for place in places}.values())


def origin_of(record: Record) -> dict | None:
    """Where the system was made, as a point: the developer's headquarters, else the developer country's center."""
    name = developer_of(record)
    hq = HEADQUARTERS.get(name)
    country = record.developer_country
    if hq:
        x, y = project(hq["lat"], hq["lon"])
        return {
            "key": f"{round(hq['lat'], 1)},{round(hq['lon'], 1)}",
            "x": x,
            "y": y,
            "label": hq.get("place") or name,
            "country": country or hq.get("country", ""),
            "where": hq.get("country") or country,
            "exact": True,
        }
    if not country:
        return None
    c = country_centroid(country)
    if c is None:
        return None
    return {
        "key": f"country:{country}",
        "x": c[0],
        "y": c[1],
        "label": country,
        "country": country,
        "where": country,
        "exact": False,
        "level": "country",
    }


def atlas_points(records: list[Record], which: str, profiles=None) -> list[dict]:
    """Dots for a layer, one per place, sized by the cases there; hollow where only the country is known."""
    groups: dict[str, dict] = {}
    for r in records:
        pts = (
            places_of(r, (profiles or {}).get(r.id))
            if which == "where"
            else [origin_of(r)]
        )
        for pt in pts:
            if pt is None:
                continue
            g = groups.setdefault(pt["key"], {**pt, "n": 0})
            g["n"] += 1
    out = []
    for g in sorted(groups.values(), key=lambda g: -g["n"]):
        out.append(
            {
                **g,
                "cx": round(g["x"], 1),
                "cy": round(g["y"], 1),
                "r": round(1.8 + 1.5 * (g["n"] ** 0.5), 1),
            }
        )
    return out


def atlas_flows(records: list[Record], profiles=None) -> dict:
    """Routes from where a system was made to where the case happened, between places, with the organizations on each."""
    routes: dict[tuple[str, str], dict] = {}
    by_country: dict[tuple[str, str], int] = {}
    for r in records:
        o = origin_of(r)
        if o is None:
            continue
        for pair in {
            (o["country"], d["country"])
            for d in places_of(r, (profiles or {}).get(r.id))
        }:
            by_country[pair] = by_country.get(pair, 0) + 1
        for d in places_of(r, (profiles or {}).get(r.id)):
            route = routes.setdefault(
                (o["key"], d["key"]),
                {
                    "o": o,
                    "d": d,
                    "n": 0,
                    "developers": Counter(),
                    "deployers": Counter(),
                },
            )
            route["n"] += 1
            if developer_of(r) != "Unstated" and not is_placeholder(developer_of(r)):
                route["developers"][developer_of(r)] += 1
            if deployer_of(r) != "Unstated" and not is_placeholder(deployer_of(r)):
                route["deployers"][deployer_of(r)] += 1
    arcs, rings = [], []
    for (ok, dk), route in sorted(routes.items(), key=lambda kv: -kv[1]["n"]):
        o, d = route["o"], route["d"]
        who = {
            "developers": [n for n, _ in route["developers"].most_common(3)],
            "deployers": [n for n, _ in route["deployers"].most_common(3)],
        }
        base = {
            "origin": o["label"],
            "dest": d["label"],
            "origin_country": o["country"],
            "dest_country": d["country"],
            "keys": f"{ok}|{dk}",
            "n": route["n"],
            "exact": o["exact"] and d["exact"],
            **who,
        }
        if ok == dk:
            rings.append(
                {
                    **base,
                    "cx": round(o["x"], 1),
                    "cy": round(o["y"], 1),
                    "r": round(1.8 + 1.5 * (route["n"] ** 0.5), 1),
                }
            )
            continue
        dx, dy = d["x"] - o["x"], d["y"] - o["y"]
        dist = math.hypot(dx, dy) or 1.0
        cx = (o["x"] + d["x"]) / 2 - dy / dist * dist * 0.22
        cy = (o["y"] + d["y"]) / 2 + dx / dist * dist * 0.22
        arcs.append(
            {
                **base,
                "d": f"M{o['x']:.1f},{o['y']:.1f} Q{cx:.1f},{cy:.1f} {d['x']:.1f},{d['y']:.1f}",
                "w": round(0.6 + 0.35 * math.sqrt(route["n"]), 2),
            }
        )
    # country pairs keep the gazetteer's routes
    pair_arcs = [
        {"origin": a, "dest": b, "n": n} for (a, b), n in by_country.items() if a != b
    ]
    pair_rings = [{"country": a, "n": n} for (a, b), n in by_country.items() if a == b]
    return {
        "arcs": arcs,
        "rings": rings,
        "pairs": pair_arcs,
        "pair_rings": pair_rings,
        "cases": sum(by_country.values()),
        "abroad": sum(a["n"] for a in pair_arcs),
    }


def gazetteer(
    records: list[Record], ents: list[dict], flows: dict, profiles=None
) -> list[dict]:
    """Jurisdictions with their parties and their routes: who is based there, where its systems went, where its systems came from."""
    cases = Counter(
        c for r in records for c in country_values(r, (profiles or {}).get(r.id))
    )
    made = Counter(r.developer_country for r in records if r.developer_country)
    to: dict[str, list] = {}
    frm: dict[str, list] = {}
    for a in flows["pairs"]:
        to.setdefault(a["origin"], []).append((a["dest"], a["n"]))
        frm.setdefault(a["dest"], []).append((a["origin"], a["n"]))
    home = {r["country"]: r["n"] for r in flows["pair_rings"]}
    parties: dict[str, list] = {}
    for e in ents:
        parties.setdefault(e["country"] or "", []).append(e)
    names = {c for c in cases if c != "Unstated"} | set(made) | set(parties) - {""}
    out = []
    for c in sorted(names, key=lambda c: (-(cases.get(c, 0) + made.get(c, 0)), c)):
        out.append(
            {
                "country": c,
                "flag": flag_of(c),
                "cases": cases.get(c, 0),
                "made": made.get(c, 0),
                "home": home.get(c, 0),
                "parties": sorted(
                    parties.get(c, []), key=lambda e: (-e["n"], e["name"].lower())
                ),
                "to": sorted(to.get(c, []), key=lambda t: (-t[1], t[0])),
                "from": sorted(frm.get(c, []), key=lambda t: (-t[1], t[0])),
            }
        )
    if parties.get(""):
        out.append(
            {
                "country": "",
                "flag": None,
                "cases": 0,
                "made": 0,
                "home": 0,
                "parties": sorted(
                    parties[""], key=lambda e: (-e["n"], e["name"].lower())
                ),
                "to": [],
                "from": [],
            }
        )
    return out


def atlas_circles(country_counts: dict) -> list[dict]:
    """One circle per country with cases, at the centroid of its largest outline, sized by the square root of the count."""
    out = []
    for name in world.PATHS:
        n = country_counts.get(name, 0)
        if not n:
            continue
        c = country_centroid(name)
        if c is None:
            continue
        out.append(
            {
                "name": name,
                "n": n,
                "cx": round(c[0], 1),
                "cy": round(c[1], 1),
                "r": round(2.2 + 2.6 * (n**0.5), 1),
            }
        )
    for name, (lat, lon) in MARKERS.items():
        n = country_counts.get(name, 0)
        if n and name not in world.PATHS:
            out.append(
                {
                    "name": name,
                    "n": n,
                    "cx": round((lon + 180) * world.WIDTH / 360, 1),
                    "cy": round((84.0 - lat) * world.HEIGHT / 142.1, 1),
                    "r": round(2.2 + 2.6 * (n**0.5), 1),
                }
            )
    return sorted(out, key=lambda c: -c["n"])


def _centre_attributes(name: str) -> str:
    """The centre of a country's largest outline, for the routes drawn on the map."""
    centre = country_centroid(name)
    if not centre:
        return ""
    return f' data-cx="{centre[0]:.1f}" data-cy="{centre[1]:.1f}"'


def write_world_map(out: Path) -> str:
    """The basemap as its own file, each country outlined and named, with dots for those too small to draw."""
    shapes = [
        f'<path d="{d}" data-country="{html.escape(name, quote=True)}"{_centre_attributes(name)}><title>{html.escape(name)}</title></path>'
        for name, d in world.PATHS.items()
    ] + [
        f'<circle cx="{m["cx"]}" cy="{m["cy"]}" r="4" data-country="{html.escape(m["name"], quote=True)}"><title>{html.escape(m["name"])}</title></circle>'
        for m in atlas_markers({name: 1 for name in MARKERS})
    ]
    text = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {world.WIDTH} {world.HEIGHT}">'
        + "".join(shapes)
        + "</svg>"
    )
    (out / "world-map.svg").write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode()).hexdigest()[:10]


def atlas_markers(country_counts: dict) -> list[dict]:
    """Countries with records that the basemap has no outline for, as dots."""
    out = []
    for name, (lat, lon) in MARKERS.items():
        n = country_counts.get(name, 0)
        if not n or name in world.PATHS:
            continue
        cls = "c1" if n <= 2 else "c2" if n <= 9 else "c3"
        out.append(
            {
                "name": name,
                "n": n,
                "cls": cls,
                "cx": round((lon + 180) * world.WIDTH / 360, 1),
                "cy": round((84.0 - lat) * world.HEIGHT / 142.1, 1),
            }
        )
    return out


def compare_fields(record: Record, profile=None, certainty=None) -> dict:
    """The fields the Shelf compares side by side."""
    c, l, v = record.comparator, record.later, record.value
    certainty = certainty or {}
    depths = {rt.group.value: rt.depth for rt in record.ratings}
    later = None
    if l:
        later = (
            "Nothing later found"
            if l.status == "unknown"
            else f"{l.status.capitalize()}{' on ' + fmt_date(l.date) if l.date else ''}: {l.note}"
        )
    return {
        "h": plain(record.headline or record.title),
        "d": record.date_display
        + (f" ({record.date_label.lower()})" if record.date_basis != "event" else ""),
        "sec": sector_of(record),
        "c": ", ".join(country_values(record, profile)),
        "countries": countries_of(record, profile),
        "dep": depths,
        "conf": EVIDENCE_PHRASE[record.evidence_word],
        "claim": record.claim_status,
        "status": {
            "reported": "Realized",
            "intended": "Intended",
            "tested": "Tested",
            "mixed": "Partly realized",
            "unclear": "Unclear",
        }.get(record.benefit_status, "Category not assigned"),
        "sys": system_short(record),
        "sysf": plain(record.system),
        "cert": certainty.get("level"),
        "design": certainty.get("design"),
        "dev": developer_of(record),
        "devc": record.developer_country,
        "cmp": (c.against if c else None),
        "before": (c.before if c else None),
        "after": (c.after if c else None),
        "basis": (c.basis if c else None),
        "later": later,
        "lstatus": (l.status if l else None),
        "ldate": (fmt_date(l.date) if l and l.date else None),
        "val": (
            f"{v.amount}, {v.what}{', an estimate' if v.estimate else ''}"
            if v
            else None
        ),
        "sum": record.summary,
        "cb": record.claim_basis,
        "cat": record.category_name,
        "dep_name": (record.deployer[:70] if record.deployer else None),
        "depf": (plain(record.deployer) if record.deployer else None),
    }


def atlas_legend(records: list[Record], profiles=None) -> dict:
    """How many countries fall in each shade of the atlas, and how many records state no country."""
    counts = Counter(
        c for r in records for c in country_values(r, (profiles or {}).get(r.id))
    )
    classes = Counter()
    for name in world.PATHS:
        n = counts.get(name, 0)
        classes["none" if n == 0 else "c1" if n <= 2 else "c2" if n <= 9 else "c3"] += 1
    stated = sum(bool(countries_of(r, (profiles or {}).get(r.id))) for r in records)
    return {
        "c1": classes["c1"],
        "c2": classes["c2"],
        "c3": classes["c3"],
        "none": classes["none"],
        "max": max((n for name, n in counts.items() if name != "Unstated"), default=0),
        "stated": stated,
        "unstated": counts.get("Unstated", 0),
    }


ABBREVIATIONS = re.compile(
    r"\b(?:Gen|Dr|Mr|Mrs|Ms|Prof|St|No|Sgt|Lt|Col|Capt|Maj|Adm|Rev|Jr|Sr|Inc|Ltd|Co|vs|etc|approx|Fig|Vol|Dept|Univ|Hon)\.$"
)


def sentences(text: str) -> list[str]:
    """The sentences of a text, with abbreviations kept whole."""
    pieces = re.split(r"(?<=[.!?])\s+(?=[A-Z\u00c0-\u024f'\"(])", text.strip())
    out: list[str] = []
    for piece in pieces:
        if out and ABBREVIATIONS.search(out[-1]):
            out[-1] = f"{out[-1]} {piece}"
        else:
            out.append(piece)
    return out


def opening(text: str, n: int = 2) -> str:
    """The first sentences of a text."""
    return " ".join(sentences(text or "")[:n])


def paragraphs(text: str, limit: int = 900) -> list[str]:
    """Preserve authored paragraphs and split long ones at sentence ends."""
    out: list[str] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        current = ""
        for s in sentences(block):
            if current and len(current) + len(s) + 1 > limit:
                out.append(current)
                current = s
            else:
                current = f"{current} {s}".strip()
        if current:
            out.append(current)
    return out


def short_citation(citation: str, title: str | None) -> str:
    """The citation without the title it repeats; outlet, author and date remain."""
    if not title or len(title) < 12:
        return citation
    i = citation.find(title[:24])
    if i <= 0:
        return citation
    head = citation[:i].rstrip(" ,'\"\u2018\u201c")
    rest = (
        citation[i + len(title) :].lstrip("'\"\u2019\u201d").strip()
        if citation[i : i + len(title)] == title
        else ""
    )
    note = ""
    if rest.startswith("("):
        note = " " + rest[: rest.find(")") + 1] if ")" in rest else ""
    return f"{head.rstrip('. ')}{note}."


def like_links(
    record: Record, records: list[Record], facts: dict[str, tuple]
) -> list[dict]:
    """Cases like this one, counted, as links into the explorer."""
    sector, country, developer = facts[record.id]
    others = [r for r in records if r.id != record.id]
    out: list[dict] = []
    n = sum(1 for r in others if facts[r.id][0] == sector)
    if n:
        out.append(
            {
                "label": f"{n} more in {sector}",
                "href": f"../benefits.html?sector={quote(sector)}&open=lists",
            }
        )
    if record.deepest is not None and record.deepest >= 4:
        n = sum(1 for r in others if (r.deepest or 0) >= 4)
        if n:
            out.append(
                {
                    "label": f"{n} more at depth 4 or 5",
                    "href": "../benefits.html?depth=4%7C5&open=lists",
                }
            )
    elif record.deepest is not None:
        n = sum(1 for r in others if r.deepest == record.deepest)
        if n:
            out.append(
                {
                    "label": f"{n} more at depth {record.deepest}",
                    "href": f"../benefits.html?depth={record.deepest}&open=lists",
                }
            )
    n = sum(1 for r in others if r.benefit_type == record.benefit_type)
    if n:
        out.append(
            {
                "label": f"{n} more under {record.benefit_type}",
                "href": f"../benefits.html?type={quote(record.benefit_type)}&open=lists",
            }
        )
    if country != "Unstated":
        n = sum(1 for r in others if facts[r.id][1] == country)
        if n:
            out.append(
                {
                    "label": f"{n} more in {country}",
                    "href": f"../benefits.html?country={quote(country)}",
                }
            )
    if developer != "Unstated":
        n = sum(1 for r in others if facts[r.id][2] == developer)
        if n:
            out.append(
                {
                    "label": f"{n} more by {developer}",
                    "href": f"../benefits.html?developer={quote(developer)}&open=lists",
                }
            )
    return out


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build(
    records_path: Path,
    out: Path,
    taxonomy_path: Path,
    site_path: Path,
    *,
    profiles_path: Path | None = None,
    collections_path: Path | None = None,
    requirements_path: Path | None = None,
    monetary_path: Path | None = None,
    fx_path: Path | None = None,
    jurisdictions_path: Path | None = None,
    editions_path: Path | None = None,
    package_dir: Path | None = None,
) -> list[Record]:
    site = load_site(site_path)
    taxonomy = load_taxonomy(taxonomy_path)
    records = load_records(records_path, taxonomy)
    activities = load_work_activities(
        records_path.with_name("work-activities.json")
        if records_path.with_name("work-activities.json").exists()
        else ROOT / "data" / "work-activities.json"
    )
    for record in records:
        unknown = [a for a in record.work_activities if a not in activities["by_id"]]
        if unknown:
            raise DatasetError(
                f"{record.id}: unknown work activity {', '.join(unknown)}"
            )
    catalog = load_requirement_catalog(
        requirements_path or ROOT / "data" / "requirements.json"
    )
    profiles_path = profiles_path or records_path.with_name("profiles.json")
    collections_path = collections_path or profiles_path.with_name("collections.json")
    try:
        if records or profile_store.exists(profiles_path):
            profiles = load_profiles(profiles_path, records, catalog, collections_path)
            note_generic_follow_ups(profiles.values())
            collections = CollectionsFile.model_validate_json(
                collections_path.read_text()
            )
        else:
            profiles = {}
            collections = CollectionsFile(
                schema_version="1.0", catalog_version=catalog.version, collections=[]
            )
    except CoverageError as exc:
        raise DatasetError(str(exc)) from exc
    production = records_path.resolve() == (ROOT / "data" / "records.json").resolve()
    # For now the site shows only the benefits whose grade is not hidden. The data files keep every benefit,
    # and a hidden benefit keeps its address with a page that says so.
    every = records
    # The setting applies to the database itself; a build from other files shows every benefit.
    hidden_grades = set(site.hidden_grades) if production else set()
    records = [r for r in every if r.evidence_word not in hidden_grades]
    hidden_records = [r for r in every if r.evidence_word in hidden_grades]
    money_source = monetary_path or (
        ROOT / "data" / "dividend.json"
        if production
        else records_path.with_name("dividend.json")
    )
    if production or monetary_path is not None or money_source.exists():
        claims = load_monetary(money_source, every)
        shown_ids = {r.id for r in records}
        claims = [claim for claim in claims if claim.case_id in shown_ids]
    else:
        claims = []
    profiles = bind_record_derived_fields(profiles, records)
    profiles = bind_monetary_profiles(profiles, claims)
    profiles = bind_record_classifications(profiles, records)
    assert_publication_safe(records, profiles)
    by_id = {r.id: r for r in records}
    rate_source = fx_path or money_source.with_name("currency-rates.json")
    jurisdiction_source = jurisdictions_path or money_source.with_name(
        "fructus-jurisdictions.json"
    )
    fx = load_fx(rate_source) if rate_source.exists() or fx_path is not None else None
    jurisdictions = (
        load_jurisdictions(jurisdiction_source)
        if jurisdiction_source.exists() or jurisdictions_path is not None
        else {}
    )
    monetary_views = [
        monetary_view(claim, by_id, fx=fx, jurisdiction=jurisdictions.get(claim.id))
        for claim in claims
    ]
    for claim in monetary_views:
        claim["case_url"] = f"benefit/{claim['case_id']}.html"
    dividend = {
        "published": [c for c in monetary_views if c["eligible"]],
        "pending": [
            c
            for c in monetary_views
            if not c["eligible"] and c["curation_status"] != "context_only"
        ],
        "context": [
            c for c in monetary_views if c["curation_status"] == "context_only"
        ],
    }
    dividend["counts"] = {key: len(value) for key, value in dividend.items()}
    dividend["counts"]["total"] = len(monetary_views)
    dividend["fx"] = fx.view() if fx is not None else unavailable_fx_view()
    dividend["types"] = sorted({c["financial_type"] for c in dividend["published"]})
    dividend["statuses"] = sorted({c["realization"] for c in dividend["published"]})
    rejections = load_rejections(ROOT / "data" / "not_admitted.json")

    env = Environment(
        loader=FileSystemLoader(PACKAGE / "templates"),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["fmt_date"] = fmt_date
    env.filters["two_places"] = two_places
    env.filters["exact_magnitude"] = exact_magnitude
    env.filters["depth_class"] = depth_class
    env.filters["opening"] = opening
    env.filters["logo"] = logo_of
    env.filters["logo_thumb"] = logo_thumb
    env.filters["logo_box"] = logo_box
    env.filters["flag"] = flag_of
    # The comparison draws its cues in the page: a country's flag and a maker's mark, by name.
    env.globals["cue_maps"] = {
        "flags": FLAGS,
        "logos": {name: logo_thumb(name) for name in LOGOS},
    }
    env.filters["case_jurisdictions"] = case_jurisdictions
    env.filters["ditto"] = ditto_tail
    env.filters["names_country"] = names_country
    env.filters["blob"] = search_blob
    env.filters["country"] = lambda r: ", ".join(country_values(r, profiles.get(r.id)))
    env.filters["countries"] = lambda r: country_values(r, profiles.get(r.id))
    env.filters["row_place"] = lambda r: row_place(r, country_values(r, profiles.get(r.id)))
    env.filters["region_map"] = lambda label: REGION_MAPS.get(label)
    env.filters["sector"] = sector_of
    env.filters["policy_name"] = lambda record: policy_name(record.id)
    env.filters["policy_of"] = lambda record: policy_of(record.id)
    env.globals["stage_by_id"] = {r.id: stage_of(profiles.get(r.id)) for r in records}
    env.filters["developer"] = developer_of
    env.filters["deployer_short"] = deployer_of
    env.filters["system_short"] = system_short
    env.filters["evidence"] = lambda r: r.evidence_word
    env.filters["evidence_phrase"] = lambda w: EVIDENCE_PHRASE.get(w, w)
    env.filters["conf_class"] = lambda c: f"conf-{c}"
    env.filters["headline_html"] = headline_html
    env.filters["title_shown"] = title_shown
    env.filters["typeset"] = typeset
    env.filters["home_text_html"] = home_text_html
    env.filters["field_answer_html"] = field_answer_html
    env.filters["plain"] = plain
    env.filters["short_citation"] = short_citation
    env.filters["paragraphs"] = paragraphs
    env.filters["has_number"] = lambda text: bool(re.search(r"\d", text or ""))
    env.filters["format_count"] = lambda value: format(value, ",d")
    env.globals["mark"] = mark
    # Certainty is drawn as four signal bars on each row and in the legend.
    # A build with AIBD_CERTAINTY=0 leaves it in the downloads only.
    confirmed_designs = load_designs()
    env.globals["show_certainty"] = os.environ.get("AIBD_CERTAINTY", "1") != "0"
    env.globals["certainty"] = lambda r: certainty_of(r, confirmed_designs)
    env.globals["mark_shape"] = mark_shape
    env.globals["depth_halo"] = depth_halo
    # On wide screens the list's text faces load before the first paint, so its rows do not rewrap
    # when they arrive. Phones skip it: there the fonts would hold up the list on a slow connection.
    env.globals["font_preloads"] = sorted(
        set(
            re.findall(
                r'url\("(fonts/optimized/AIBDSans-(?:Regular|Italic)-Latin\.woff2\?v=[0-9a-f]+)"\)',
                (PACKAGE / "static" / "style.css").read_text(encoding="utf-8"),
            )
        )
    )
    env.globals["asset_versions"] = {
        name: hashlib.sha256((PACKAGE / "static" / name).read_bytes()).hexdigest()[:10]
        for name in (
            "style.css",
            "signature.png",
            "wordmark.svg",
            "share.png",
            "fruition-mark.png",
            "fruition-mark-negative.png",
            "scsp-mark.png",
            "apl-mark.svg",
            "search-worker.js",
            "front.css",
            "front.js",
            "shell.js",
            "benefit.css",
            "list.css",
            "front/painting-1440.webp",
            "front/painting-2880.webp",
            "front/painting-1440.jpg",
            "front/painting-2880.jpg",
            "front/banner-paintings.js",
            "front/banner.js",
            "mode.js",
            "browse-start.js",
            "awaiting.js",
            "about.js",
            "redirect.js",
            "favicon.ico",
            "favicon.svg",
            "favicon-16.png",
            "favicon-32.png",
            "apple-touch-icon.png",
            "safari-pinned-tab.svg",
            "icon-192.png",
            "icon-512.png",
            "icon-maskable-512.png",
            "app.js",
            "search.js",
            "explorer.css",
            "explorer-core.js",
            "record.js",
            "evidence.js",
            "evidence.css",
            "contribute.js",
            "requirements.css",
            "datasets.css",
            "dividend.css",
            "dividend.js",
            "collections.css",
            "collection-art.css",
            "mode-art.css",
            "collections.js",
        )
    }
    env.globals["mobile"] = lambda record, ratings=None: mobile(
        record, ratings, benefits=benefit_bundles.get(record.id, [])
    )
    env.globals["icon"] = icon
    env.globals["icon_sprite"] = icon_sprite
    env.globals["sector_icon"] = sector_icon
    env.globals["broad_icon"] = broad_icon
    env.filters["reported"] = reported
    env.filters["happened_key"] = happened_key
    env.globals["mark_words"] = mark_words
    env.globals["glyph"] = glyph
    env.globals["tools"] = TOOLS
    env.globals["group_words"] = GROUP_WORDS
    env.filters["linked_urls"] = linked_urls
    env.filters["sidenoted"] = lambda text: Markup(
        re.sub(r"\[(\d+)\]", r'<sup class="sn-mark">\1</sup>', str(escape(text)))
    )
    env.filters["sentences"] = lambda items: " ".join(
        i.rstrip(". ") + "." for i in items if i
    )
    numerals = {bt.name: ROMAN[i] for i, bt in enumerate(taxonomy.benefits)}
    env.filters["numeral"] = lambda name: numerals.get(name, "")
    env.globals["shapes"] = SHAPES
    env.filters["independent"] = independent_of
    env.filters["sources"] = lambda record: source_groups(
        record, profiles.get(record.id)
    )
    env.filters["home_sources"] = lambda record, lead_source=None: home_sources(
        record, profiles.get(record.id), lead_source
    )
    env.filters["home_metadata"] = lambda record: home_metadata(
        record, profiles.get(record.id)
    )
    env.filters["chronology"] = lambda record: latest_item(
        record, profiles.get(record.id)
    )
    env.filters["subsector"] = subsector_of
    env.globals["activity_names"] = {
        a["id"]: a["name"] for a in activities["activities"]
    }
    env.globals["activity_icons"] = {
        a["id"]: glyph(ACTIVITY_CATEGORY_ICONS.get(a["category"], ""))
        for a in activities["activities"]
    }
    env.globals["category_names"] = CATEGORY_NAMES
    env.globals["scsp_report_url"] = SCSP_REPORT_URL
    # The data files are published on the site, beside the pages. A file larger than
    # Cloudflare's limit of 25 MiB is published compressed with gzip.
    archive = {"files": urljoin(str(site.url), "data/"), "compressed": set()}
    env.globals["archive_url"] = urljoin(str(site.url), "benefits.html?open=data")
    env.globals["archive_zip"] = archive["files"] + ARCHIVE_ZIP
    env.globals["archive_name"] = lambda name: (
        name + ".gz" if name in archive["compressed"] else name
    )
    env.globals["archive_file"] = lambda name: archive["files"] + quote(
        env.globals["archive_name"](name)
    )
    env.globals["category_names"] = CATEGORY_NAMES
    env.globals["kind_labels"] = KIND_LABELS
    env.globals["comparison_labels"] = COMPARISON_LABELS
    env.globals["later_labels"] = LATER_LABELS
    env.filters["comparison_key"] = comparison_key
    env.filters["later_key"] = later_key
    env.filters["origin_key"] = lambda r: origin_key(r, country_values(r, profiles.get(r.id)))
    env.filters["region_values"] = lambda r: region_values(country_values(r, profiles.get(r.id)))
    env.filters["made_region"] = made_region
    env.filters["since_key"] = since_key
    env.filters["soon_key"] = soon_key
    env.filters["tries_key"] = tries_key
    env.filters["year_key"] = year_key
    env.filters["party_values"] = party_values
    env.filters["age_key"] = age_key
    env.filters["say_key"] = say_key
    env.filters["share_key"] = share_key
    env.filters["named_values"] = named_values
    env.filters["maker_named_key"] = maker_named_key
    env.filters["depth_group_key"] = depth_group_key
    env.filters["reach_key"] = reach_key
    env.filters["lasting_key"] = lasting_key
    env.filters["often_key"] = often_key
    env.filters["impact_key"] = impact_key
    env.filters["likelihood_key"] = likelihood_key
    env.filters["unrated_key"] = unrated_key
    env.filters["language_key"] = language_key
    env.filters["remedy_key"] = remedy_key
    env.filters["certainty_key"] = certainty_key
    env.filters["design_key"] = design_key
    env.filters["week_key_of"] = lambda record: week_key_of(record, profiles.get(record.id))
    env.filters["side_key"] = side_key
    env.filters["change_key"] = change_key
    env.globals["cost_by_id"] = {r.id: cost_values(r, profiles.get(r.id)) for r in records}
    chosen_words = [row["word"] for row in purpose_concordance(records, purpose_tally(records))]
    env.globals["word_by_id"] = {r.id: purpose_word_values(r, chosen_words) for r in records}
    env.globals["gap_by_id"] = {
        r.id: gap_values(
            r, profiles.get(r.id), independent_key(r), learns_key(r), share_key(r), comparison_key(r), later_key(r),
            bool(r.system) and not is_placeholder(r.system),
        )
        for r in records
    }
    env.filters["lag_key"] = lag_key
    env.filters["sense_key"] = sense_key
    env.filters["independent_key"] = independent_key
    env.filters["learns_key"] = learns_key
    env.filters["metric_adds"] = metric_adds

    out.mkdir(parents=True, exist_ok=True)
    # The registry of editions. Editions published before the site held the data carry Harvard DOIs.
    editions = load_editions(
        editions_path
        or (
            ROOT / "data" / "editions.json"
            if production
            else records_path.with_name("editions.json")
        )
    )
    for asset in (
        "style.css",
        "app.js",
        "search.js",
        "search-worker.js",
        "explorer.css",
        "explorer-core.js",
        "record.js",
        "evidence.js",
        "mode.js",
        "browse-start.js",
        "awaiting.js",
        "about.js",
        "redirect.js",
        "evidence.css",
        "contribute.js",
        "requirements.css",
        "datasets.css",
        "dividend.css",
        "dividend.js",
        "collections.css",
        "collection-art.css",
        "mode-art.css",
        "collections.js",
        "signature.png",
        "calibration-border.svg",
        "registration-pattern.svg",
        "share.png",
        "share.svg",
        "wordmark.svg",
        "logo.png",
        "fruition-mark.png",
        "fruition-mark-negative.png",
        "scsp-mark.png",
        "apl-mark.svg",
        "favicon.ico",
        "favicon.svg",
        "favicon-16.png",
        "favicon-32.png",
        "apple-touch-icon.png",
        "safari-pinned-tab.svg",
        "icon-192.png",
        "icon-512.png",
        "icon-maskable-512.png",
        "guilloche.svg",
        "pleading.svg",
        "annalist-stamps.svg",
        "obelus-signs-44.svg",
        "obelus-signs-20.svg",
        "talea-stem-44.svg",
        "talea-stem-20.svg",
        "nilometer-column-44.svg",
        "nilometer-column-20.svg",
        "fructus-fibres.svg",
        "fructus-rope.svg",
        "querist-strokes-44.svg",
        "querist-ticks-44.svg",
        "querist-strokes-20.svg",
        "querist-ticks-20.svg",
    ):
        shutil.copy(PACKAGE / "static" / asset, out / asset)
    # Retire obsolete public backgrounds when rebuilding an existing output.
    # Fructus's original painting remains in static/ for derivative generation.
    for retired_asset in (
        "marble.svg",
        "marble.jpg",
        "marble.webp",
        "marble-fructus.jpg",
        "marble-fructus.webp",
        "trustible-logo.png",
        "onet-in-it.svg",
        "lacuna-edge.svg",
        "obelus-edge.svg",
    ):
        (out / retired_asset).unlink(missing_ok=True)
    brand_icons = []
    for filename, size, purpose in (
        ("icon-192.png", 192, "any"),
        ("icon-512.png", 512, "any"),
        ("icon-maskable-512.png", 512, "maskable"),
    ):
        brand_icons.append(
            {
                "src": f"{filename}?v={env.globals['asset_versions'][filename]}",
                "sizes": f"{size}x{size}",
                "type": "image/png",
                "purpose": purpose,
            }
        )
    (out / "site.webmanifest").write_text(
        json.dumps(
            {
                "id": site.url,
                "name": site.name,
                "short_name": "AIBD",
                "description": site.description,
                "lang": "en-US",
                "start_url": "./",
                "scope": "./",
                "display": "standalone",
                "background_color": "#ffffff",
                "theme_color": "#ffffff",
                "icons": brand_icons,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (out / "logos").mkdir(exist_ok=True)
    thumbs = PACKAGE / "static" / "logos" / "thumbs"
    for logo in (PACKAGE / "static" / "logos").glob("*.png"):
        # Pages show the display-sized thumbnail; the original ships only as a fallback.
        if (thumbs / logo.with_suffix(".webp").name).is_file():
            (out / "logos" / logo.name).unlink(missing_ok=True)
            continue
        shutil.copy(logo, out / "logos" / logo.name)
    for asset in ("front.css", "front.js", "shell.js", "benefit.css", "list.css"):
        shutil.copy(PACKAGE / "static" / asset, out / asset)
    for directory in ("optimized", "logos/thumbs", "fonts/optimized", "front"):
        source = PACKAGE / "static" / directory
        if source.is_dir():
            shutil.copytree(source, out / directory, dirs_exist_ok=True)
    if (ROOT / "data" / "logos.json").exists():
        (out / "data").mkdir(exist_ok=True)
        shutil.copy(ROOT / "data" / "logos.json", out / "data" / "logos.json")
    # Fructus's mockups of banknotes, drawn for the site. The specimens of real notes are retired.
    notes = PACKAGE / "static" / "notes"
    if notes.is_dir():
        (out / "notes").mkdir(exist_ok=True)
        for retired in (out / "notes").iterdir():
            retired.unlink()
        for note in notes.glob("*.svg"):
            shutil.copy(note, out / "notes" / note.name)
    (out / "flags").mkdir(exist_ok=True)
    for flag in (PACKAGE / "static" / "flags").glob("*.png"):
        shutil.copy(flag, out / "flags" / flag.name)
    (out / "regions").mkdir(exist_ok=True)
    for region in (PACKAGE / "static" / "regions").glob("*.png"):
        shutil.copy(region, out / "regions" / region.name)
    if (ROOT / "data" / "flags.json").exists():
        (out / "data").mkdir(exist_ok=True)
        shutil.copy(ROOT / "data" / "flags.json", out / "data" / "flags.json")
    fonts = PACKAGE / "static" / "fonts"
    if fonts.exists():
        (out / "fonts").mkdir(exist_ok=True)
        for font in fonts.glob("*.woff2"):
            shutil.copy(font, out / "fonts" / font.name)
        for license_file in fonts.glob("OFL-*.txt"):
            shutil.copy(license_file, out / "fonts" / license_file.name)

    on_scale = [r for r in records if r.on_scale]
    evidence_base = [r for r in records if not r.on_scale]
    newest = sorted(records, key=lambda r: (r.date_observed, r.id), reverse=True)
    case_dates = {
        r.id: item["date"]
        for r in records
        if (item := latest_item(r, profiles.get(r.id))) is not None
    }
    # The list opens with the benefits reported last. Ties go to the stronger evidence, then to the deeper benefit.
    report_days = {r.id: (reported(r) or {}).get("date") or dt.date.min for r in records}
    ranked = sorted(
        records,
        key=lambda r: (
            -report_days[r.id].toordinal(),
            EVIDENCE_ORDER.index(r.evidence_word),
            r.deepest is None,
            -(r.deepest or 0),
            r.id,
        ),
    )
    facet_values = facets(records, taxonomy, profiles, activities)
    by_year = sorted(Counter(r.date_observed.year for r in records).items())
    group_counts = [
        (
            group.capitalize(),
            sum(
                1
                for r in on_scale
                if r.depth_for(StakeholderGroup(group)) is not None
                or any(x.group.value == group for x in r.ratings)
            ),
        )
        for group in GROUPS
    ]
    category_counts = [
        (name, sum(1 for r in records if r.category == code))
        for code, name in CATEGORY_NAMES.items()
    ]
    taxonomy_counts = {
        b.name: sum(1 for r in records if r.benefit_type == b.name)
        for b in taxonomy.benefits
    }
    domains = sorted({sector_of(r) for r in records})

    newest_groups = latest(records, profiles=profiles)
    door_deep, door_cases = door_features(records, profiles=profiles)
    built = dt.date.today()
    curated_collections = build_curated_collections(records)
    collection_nav = [
        {
            "slug": EXPORT_STEM,
            "name": DATASET_NAME,
            "subtitle": "Monetary outcomes",
            "count": len(dividend["published"]),
            "unit": "claims",
        }
    ] + [
        {
            "slug": collection["slug"],
            "name": collection["name"],
            "subtitle": collection["subtitle"],
            "count": len(collection["records"]),
            "unit": "cases",
        }
        for collection in curated_collections
    ]
    # Each collection is now one Mode's view; a benefit's page names it by the Mode's task.
    picks = {mode["slug"]: mode["pick"] for mode in MODE_NAV}
    for nav in collection_nav:
        nav["letter"] = mode_letter(nav["slug"])
        nav["pick"] = picks.get(nav["slug"], nav["subtitle"].lower())
    case_collections = {r.id: [] for r in records}
    for claim in monetary_views:
        if (
            claim["eligible"]
            and collection_nav[0] not in case_collections[claim["case_id"]]
        ):
            case_collections[claim["case_id"]].append(collection_nav[0])
    for collection, nav in zip(curated_collections, collection_nav[1:]):
        for record in collection["records"]:
            case_collections[record.id].append(nav)
    membership = {r.id: [] for r in records}
    for claim in monetary_views:
        if claim["eligible"]:
            membership[claim["case_id"]].append(EXPORT_STEM)
    for collection in curated_collections:
        for record in collection["records"]:
            membership[record.id].append(collection["slug"])
    profiles = bind_collection_membership(profiles, collections, membership)
    profiles = bind_public_versions(profiles, records)
    benefit_bundles = {
        case_id: benefits
        for case_id, profile in profiles.items()
        if (benefits := benefits_from_profile(public_profile(profile)))
    }
    collection_labels = {
        f.label: COLLECTION_LABELS.get(f.key, f.label)
        for f in catalog.fields
        if f.level == "collection"
    }
    mode_rows = {
        r.id: mode_fields(
            r,
            latest_item(r, profiles.get(r.id)),
            {c["slug"]: c["entries"] for c in curated_collections},
            countries_of(r, profiles.get(r.id)),
            profiles.get(r.id),
            stage=stage_of(profiles.get(r.id)),
            maker=developer_of(r),
            system_named=bool(r.system) and not is_placeholder(r.system),
            sector=sector_of(r),
        )
        for r in records
    }
    # Fructus can show each band in US dollars, from the monetary claim behind it and the
    # InforEuro rates that the downloads use. A band gets a dollar figure only when its claim
    # states the same amount, so that the two never describe different sums.
    for claim in monetary_views:
        band = (mode_rows.get(claim["case_id"]) or {}).get("fructus")
        if not band or band.get("usd") or normalize_amount_display(band["amount"]) != claim["amount_display"]:
            continue
        primary = next((row for row in claim["amounts"] if row.get("usd_primary") and row.get("usd_display")), None)
        if primary and primary.get("usd_status") != "original_usd":
            band["usd"] = primary["usd_display"]
        if primary and primary.get("usd_display"):
            # The ledger's dollar column reads the same for every row, so a stated dollar
            # amount repeats there in the ledger's form while the band itself stays unrepeated.
            band["usd_ledger"] = primary["usd_display"]
        if primary:
            figure = primary.get("usd_value") if primary.get("usd_value") is not None else primary.get("usd_lower")
            if figure is not None:
                band["usd_value"] = float(figure)
    # Bands without a matching claim use the amount that the editor read from the band itself.
    amounts_path = money_source.with_name("fructus-amounts.json")
    read_amounts = json.loads(amounts_path.read_text()) if amounts_path.exists() else {}
    for record_id, stated in read_amounts.items():
        band = (mode_rows.get(record_id) or {}).get("fructus")
        if record_id.startswith("_") or not band or band.get("usd") or band.get("code") in (None, "USD"):
            continue
        amount = SimpleNamespace(
            currency=band["code"],
            qualifier=stated.get("qualifier", "exact"),
            source_text=band["amount"],
            **{key: Decimal(stated[key]) if key in stated else None for key in ("value", "lower", "upper")},
        )
        converted = convert_amount(amount, "USD", fx)
        if converted["display"]:
            band["usd"] = converted["display"] + (f" {stated['per']}" if stated.get("per") else "")
            figure = converted.get("value") if converted.get("value") is not None else converted.get("lower")
            if figure is not None:
                band["usd_value"] = float(figure)
    usd_label = fx.label if fx else None
    # Fructus's tally: the bands whose amount is in dollars or converts, added up once each,
    # a range at its lower bound, a yearly figure once. The view says what the sum mixes.
    fructus_bands = [f["fructus"] for f in mode_rows.values() if f and f.get("fructus")]
    fructus_tally = {
        "bands": len(fructus_bands),
        "n": sum(1 for b in fructus_bands if b.get("usd_value") is not None),
        "usd": usd_words(sum(b["usd_value"] for b in fructus_bands if b.get("usd_value") is not None)),
    }
    common = {
        "benefit_bundles": benefit_bundles,
        "assignment_coverage": public_assignment_coverage(profiles.values()),
        "review_coverage": public_review_coverage(profiles.values()),
        "depth_rating_count": sum(
            any(rating.depth is not None for rating in record.ratings)
            for record in records
        ),
        "depth_review_count": sum(
            profile.fields["assessments[].depth"].review_state == "reviewed"
            for profile in profiles.values()
        ),
        "site": site,
        "dataset_metadata": dataset_metadata(
            site,
            records,
            curated_collections,
            DATASET_NAME,
            EXPORT_STEM,
            concept_doi=editions.get("concept_doi"),
        ),
        "collection_nav": collection_nav,
        "mode_nav": MODE_NAV,
        "mode_prompt": MODE_PROMPT,
        "readers": json.loads(
            (ROOT / "data" / "readers.json").read_text(encoding="utf-8")
        ),
        "mode_rows": mode_rows,
        "mode_lens": mode_lens(records, mode_rows, curated_collections),
        "broad_total": len(CATEGORIES),
        # How many benefits the data hold, and how many of them the site does not show for now.
        "every_total": len(every),
        "hidden_total": len(hidden_records),
        # The door's third way in: every policy area, in the codebook's order.
        "door_areas": policy_counts([r.id for r in records]),
        "collection_artwork": json.loads(
            (ROOT / "data" / "collection-artwork.json").read_text(encoding="utf-8")
        ),
        "collection_map_markers": atlas_markers({name: 1 for name in MARKERS}),
        "case_collections": case_collections,
        "case_date_reviews": {
            case_id: case_date_review(profile) for case_id, profile in profiles.items()
        },
        "dividend": dividend,
        "monetary_name": DATASET_NAME,
        "monetary_slug": EXPORT_STEM,
        "monetary_letter": mode_letter(EXPORT_STEM),
        "mode_serves": {mode["slug"]: [name for name, slugs in FUNCTIONS.items() if mode["slug"] in slugs] for mode in MODE_NAV},
        "mode_groups": MODE_GROUPS,
        "mode_group": MODE_GROUP,
        "catalog_groups": catalog_groups(catalog),
        "field_descriptions": (
            json.loads((ROOT / "data" / "field-descriptions.json").read_text())
            if (ROOT / "data" / "field-descriptions.json").exists()
            else {}
        ),
        "collection_definitions": [
            {
                **f.model_dump(mode="json"),
                "display_label": COLLECTION_LABELS.get(f.key, f.label),
            }
            for f in catalog.fields
            if f.level == "collection"
        ],
        # The rows carry the catalog's labels; the page shows the site's own.
        "collection_profiles": [
            {
                **profile,
                "rows": [
                    {**row, "label": collection_labels.get(row["label"], row["label"])}
                    for row in profile["rows"]
                ],
            }
            for profile in collection_documentation(
                collections,
                catalog,
                {
                    "aibd": "AI Benefits Database",
                    **{c["slug"]: c["subtitle"] for c in collection_nav},
                },
            )
        ],
        "assessment_states": assessment_states(catalog),
        "taxonomy": taxonomy,
        "built": built,
        "records": records,
        "records_by_id": by_id,
        "on_scale": on_scale,
        "evidence_base": evidence_base,
        "newest": newest,
        "depths": DEPTHS,
        "groups": GROUPS,
        "stats": stats(records),
        "matrix": matrix(records, taxonomy),
        "chart_groups": bar_chart(group_counts, "chart-groups"),
        "chart_years": column_chart([(str(y), n) for y, n in by_year], "chart-years"),
        "chart_categories": bar_chart(category_counts, "chart-categories", label_w=250),
        "taxonomy_counts": taxonomy_counts,
        "domains": domains,
        "rejections": rejections,
        "not_admitted": len(rejections),
        "facets": facet_values,
        "facets_by_key": {f["key"]: f for f in facet_values},
        "world": world,
        "latest": newest_groups,
        "ranked": ranked,
        "briefs": [r for r in ranked if r.brief],
        "door_case": newest_groups[0]["items"][0] if newest_groups else None,
        "door_cases": door_cases,
        "door_deep": door_deep,
    }

    for stale in (
        "atlas.html",
        "colophon.html",
        "data.html",
        "entities.html",
        "evidence.html",
        "method.html",
        "rejected.html",
        "releases.html",
        "taxonomy.html",
        "timeline.html",
        "benefit/index.html",
    ):
        (out / stale).unlink(missing_ok=True)
    (out / "compare.json").write_text(
        json.dumps(
            {
                r.id: compare_fields(
                    r, profiles.get(r.id), certainty_of(r, confirmed_designs)
                )
                for r in records
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    write_exports(
        every,
        out,
        profiles,
        catalog,
        collections,
        {a["id"]: a["name"] for a in activities["activities"]},
    )
    write_curated_collection_exports(curated_collections, out, profiles)
    from .readers import write_reader_exports

    write_reader_exports(records, out, profiles, common["mode_rows"], str(site.url))
    write_monetary_exports(claims, out)
    from .research import write_research_exports

    write_research_exports(records, profiles, out)
    compact_generated_json(out)
    # The folder of data files describes itself in three more formats. They are written
    # before the edition is identified, because they are files of the edition.
    from .packages import write_bundle_descriptions, write_site_descriptions

    write_bundle_descriptions(
        out,
        site,
        editions.get("concept_doi"),
        max(r.updated for r in records).isoformat() if records else None,
    )
    # The manifest counts every benefit that the data files hold, shown on the site or not.
    edition = current_edition(every, profiles, out, site, built, editions)
    archive["compressed"] = write_site_downloads(out, edition)
    write_linked_data(out, site, records, lambda r: plain(r.headline or r.title))
    downloads = site_downloads(out, env.globals["archive_file"])
    common["dataset_metadata"] = dataset_metadata(
        site,
        records,
        curated_collections,
        DATASET_NAME,
        EXPORT_STEM,
        concept_doi=editions.get("concept_doi"),
        link=env.globals["archive_file"],
        downloads=downloads,
        based_on=SCSP_REPORT_URL,
    )
    write_metadata_jsonld(out, common["dataset_metadata"]["main"])
    write_site_descriptions(
        out, site, downloads, records, editions.get("concept_doi"), built.isoformat()
    )
    from .field_views import BENEFIT_STATUSES
    from .vocabulary import write_vocabulary

    write_vocabulary(out, site, CATEGORIES, BENEFIT_STATUSES, GROUP_WORDS)
    # Typed links for harvesters: on the landing page, in one Link Set, on each benefit.
    env.globals["landing_links"] = landing_links(site, downloads, editions.get("concept_doi"))
    write_linkset(out, site, env.globals["landing_links"])
    write_llms(out, site, downloads)
    env.globals["record_links"] = lambda r: record_links(site, r)
    env.globals["record_metadata"] = lambda r: record_metadata(
        site,
        r,
        plain(r.headline or r.title),
        [CATEGORY_NAMES.get(key, key) for key in r.benefit_categories] + [sector_of(r)],
    )
    _write(
        out / "all-benefits.html",
        env.get_template("all-benefits.html").render(
            root="", path="all-benefits.html", **common
        ),
    )
    outcome_taxonomy = load_outcome_taxonomy()
    front = front_rows(
        ranked,
        outcome_taxonomy,
        headline=headline_html,
        summary=home_text_html,
        reported=reported,
        place=env.filters["row_place"],
        flag=flag_of,
    )
    domains_shown = front_domains(front, outcome_taxonomy)
    # Each domain that the page shows has its own painting, which takes the band when the domain is chosen.
    domain_paintings = load_domain_paintings()
    painting_files = {}
    for key in domain_paintings:
        for name in (f"domain-{key}-1440.webp", f"domain-{key}-2880.webp", f"domain-{key}-1440.jpg"):
            blob = (PACKAGE / "static" / "front" / name).read_bytes()
            painting_files[name] = f"front/{name}?v={hashlib.sha256(blob).hexdigest()[:10]}"
    front_paintings = {
        domain["key"]: {
            "webp": f"{painting_files[f'domain-{domain['key']}-1440.webp']} 1440w, "
            f"{painting_files[f'domain-{domain['key']}-2880.webp']} 2880w",
            "jpg": painting_files[f"domain-{domain['key']}-1440.jpg"],
            "alt": domain_paintings[domain["key"]].alt,
            "note": painting_note(domain_paintings[domain["key"]]),
            "caption": str(painting_caption(domain_paintings[domain["key"]])),
        }
        for domain in domains_shown
        if domain["key"] in domain_paintings
    }
    front_text = front_json(front, domains_shown)
    front_facts_text = front_facts(domains_shown, front_paintings)
    (out / "front.json").write_text(front_text, encoding="utf-8")
    front_by_id = {row["id"]: row for row in front}
    record_template = env.get_template("record.html")
    assessment_template = env.get_template("record-assessment.html")
    facts = {r.id: (sector_of(r), country_of(r), developer_of(r)) for r in records}
    searchable = {}
    for record in records:
        case_profile = public_profile(profiles[record.id])
        public_groups = profile_groups(catalog, case_profile, record)
        searchable[record.id] = search_fields(record, public_groups)
        lineage = case_profile["fields"]["sources[].upstream_sources"].get("value", {})
        metadata_sources = lineage.get("data", {}).get("metadata_sources", [])
        _write(
            out / "benefit" / f"{record.id}.html",
            record_template.render(
                root="../",
                path=f"benefit/{record.id}.html",
                r=record,
                fact=front_by_id.get(record.id),
                outcome=outcome_of(record.id, outcome_taxonomy),
                theme=benefit_theme(record.id, outcome_taxonomy),
                case_profile=case_profile,
                profile_groups=public_groups,
                record_view=record_view(
                    record,
                    case_profile,
                    public_groups,
                    source_groups(record, profiles.get(record.id)),
                    benefit_bundles.get(record.id, []),
                    fmt_date,
                ),
                metadata_sources=metadata_sources,
                record_citation=record_citation(
                    record, profiles[record.id], site, edition
                ),
                monetary_claims=[
                    c for c in monetary_views if c["case_id"] == record.id
                ],
                marks=timeline_marks(record),
                echoes=sorted_echoes(record),
                like=like_links(record, records, facts),
                **common,
            ),
        )
        _write(
            out / "benefit" / f"{record.id}.bib",
            record_citation(record, profiles[record.id], site, edition)["bibtex"],
        )
        _write(
            out / "benefit" / f"{record.id}.assessment.html",
            assessment_template.render(
                root="../",
                path=f"benefit/{record.id}.assessment.html",
                r=record,
                case_profile=case_profile,
                profile_groups=public_groups,
                **common,
            ),
        )
    # A removed benefit keeps its address, which says why it left the database.
    removed_path = records_path.with_name("removed.json")
    if removed_path.exists():
        removed_template = env.get_template("removed.html")
        kept_ids = {r.id for r in records}
        for entry in json.loads(removed_path.read_text()):
            if entry["id"] in kept_ids:
                raise DatasetError(
                    f"{entry['id']} is listed as removed but is still in the data"
                )
            _write(
                out / "benefit" / f"{entry['id']}.html",
                removed_template.render(
                    root="../",
                    path=f"benefit/{entry['id']}.html",
                    removed=entry,
                    **common,
                ),
            )
    # A benefit that the site does not show for now keeps its address too.
    if hidden_records:
        hidden_template = env.get_template("hidden.html")
        for record in hidden_records:
            _write(
                out / "benefit" / f"{record.id}.html",
                hidden_template.render(
                    root="../",
                    path=f"benefit/{record.id}.html",
                    hidden=record,
                    **common,
                ),
            )
    # A merged record keeps its address as a pointer to the record that absorbed it.
    merged_path = records_path.with_name("merged.json")
    if merged_path.exists():
        merged_template = env.get_template("merged.html")
        kept = {r.id: r for r in every}
        for entry in json.loads(merged_path.read_text()):
            target = kept.get(entry["into"])
            if target is None:
                raise DatasetError(
                    f"{entry['id']} is merged into missing {entry['into']}"
                )
            _write(
                out / "benefit" / f"{entry['id']}.html",
                merged_template.render(
                    root="../",
                    path=f"benefit/{entry['id']}.html",
                    merged=entry,
                    target=target,
                    **common,
                ),
            )
    # Keep the previous index available for tabs that loaded the older script.
    (out / "search.json").write_text(
        json.dumps({r.id: search_blob(r) for r in records}, ensure_ascii=False),
        encoding="utf-8",
    )
    # Search loads in two parts: the key fields at once, the details on demand.
    (out / "search-fields.json").unlink(missing_ok=True)
    data_versions = {}
    for name, index in zip(
        ("search-main.json", "search-more.json"), search_tiers(searchable)
    ):
        text = json.dumps(index, ensure_ascii=False, separators=(",", ":"))
        (out / name).write_text(text, encoding="utf-8")
        data_versions[name] = hashlib.sha256(text.encode()).hexdigest()[:10]
    # The browse page ships its first rows. The others, with every filter value,
    # load as data and become rows only when a reader reaches them.
    row_template = env.get_template("_case_row.html")
    data_template = env.get_template("_case_data.html")
    browse = {
        "keys": BROWSE_KEYS,
        "rows": [json.loads(data_template.render(r=r, **common)) for r in ranked],
        "html": [
            " ".join(row_template.render(r=r, page="cases", root="", **common).split())
            for r in ranked
        ],
    }
    text = json.dumps(browse, ensure_ascii=False, separators=(",", ":"))
    (out / "browse.json").write_text(text, encoding="utf-8")
    data_versions["browse.json"] = hashlib.sha256(text.encode()).hexdigest()[:10]
    # A Mode lists only its own benefits, so a page opened in a Mode loads only
    # their rows, with their places in the full list. A Mode that every benefit
    # carries uses the full list.
    at_modes = BROWSE_KEYS.index("modes")
    mode_versions = {}
    for mode in MODE_NAV:
        ranks = [
            rank
            for rank, row in enumerate(browse["rows"])
            if mode["slug"] in (row[at_modes] or "").split()
        ]
        if len(ranks) == len(browse["rows"]):
            continue
        part = {
            "keys": BROWSE_KEYS,
            "rows": [browse["rows"][rank] for rank in ranks],
            "html": [browse["html"][rank] for rank in ranks],
            "ranks": ranks,
        }
        text = json.dumps(part, ensure_ascii=False, separators=(",", ":"))
        (out / f"browse-{mode['slug']}.json").write_text(text, encoding="utf-8")
        mode_versions[mode["slug"]] = hashlib.sha256(text.encode()).hexdigest()[:10]
    data_versions["browse-modes"] = json.dumps(mode_versions, separators=(",", ":"))
    # The map in the views of Viator and Amicus loads only when one of them is on screen.
    data_versions["world-map.svg"] = write_world_map(out)
    # The front page: a painting, the purpose, the taxonomy's domains and the benefits as a table.
    _write(
        out / "index.html",
        env.get_template("front.html").render(
            root="",
            path="",
            painting=load_painting(),
            painting_note=painting_note(load_painting()),
            painting_caption=painting_caption(load_painting()),
            front_facts=front_facts_text,
            # The menu of Modes opens the list at the Mode's letter (?m=A).
            mode_letters={mode["slug"]: mode_letter(mode["slug"]) for mode in MODE_NAV},
            front_rows=front,
            front_first=FIRST_ROWS,
            front_total=len(front),
            front_domains=domains_shown,
            front_units={
                unit["code"]: (unit["number"], unit["name"], unit["color"])
                for domain in domains_shown
                for unit in domain["units"]
            },
            front_text=load_front_text(),
            front_version=hashlib.sha256(front_text.encode()).hexdigest()[:10],
            data_versions=data_versions,
            **common,
        ),
    )
    _write(
        out / "benefits.html",
        env.get_template("benefits.html").render(
            root="",
            path="benefits.html",
            data_versions=data_versions,
            mode_widgets=mode_widgets(
                browse, facet_values, as_of=fmt_date(max(r.updated for r in records)) if records else "",
                makers=makers_for_faber(records), atlas=viator_marks(records, profiles),
                ledger=[
                    {"id": r.id, "title": (r.headline or r.title), "amount": f["fructus"]["amount"], "usd": f["fructus"].get("usd") or f["fructus"].get("usd_ledger", ""), "what": sentence_start(f["fructus"]["what"]), "code": f["fructus"].get("code") or ""}
                    for r in ranked if (f := mode_rows.get(r.id)) and f.get("fructus")
                ],
                ratios={r.id: f["adyt"]["ratio"] for r in records if (f := mode_rows.get(r.id)) and f.get("adyt") and f["adyt"].get("ratio") is not None},
                tally=purpose_tally(records),
                wall={
                    r.id: {"place": VOTUM_PLACES.get(r.id) or tablet_place(r.location, r.deployer_country), "year": r.date_observed.year}
                    for r in records if (mode_rows.get(r.id) or {}).get("votum")
                },
                sizes={r.id: {"points": r.magnitude_points} for r in records},
                per_dollar=units_per_dollar(fx),
                concordance=purpose_concordance(records, purpose_tally(records)),
                brief=brief_points(records),
            ),
            usd_label=usd_label,
            fructus_tally=fructus_tally,
            **common,
        ),
    )
    _write(
        out / "broad-benefits.html",
        env.get_template("broad-benefits.html").render(
            root="",
            path="broad-benefits.html",
            broad=broad_benefits(records, activities, taxonomy),
            activity_source=activities["source"],
            **common,
        ),
    )
    areas = policy_areas(records)
    if areas:
        _write(
            out / "policy-areas.html",
            env.get_template("broad-benefits.html").render(
                root="",
                path="policy-areas.html",
                broad=areas,
                page_key="policy",
                page_heading="Policy areas",
                page_lede="The fields of public policy in which AI did good.",
                page_words="The fields of public policy in which AI did good, with the number of benefits in each.",
                **common,
            ),
        )
    for page in ("about", "guide", "privacy"):
        _write(
            out / f"{page}.html",
            env.get_template(f"{page}.html").render(
                root="", path=f"{page}.html", **common
            ),
        )

    _write(
        out / "fields.html",
        env.get_template("fields.html").render(root="", path="fields.html", **common),
    )
    # Each collection is one Mode's view of the benefits page. Its old pages, and the
    # money page, send a reader there with any filters that the address carried.
    picks = {mode["slug"]: mode["pick"] for mode in MODE_NAV}
    for slug in [EXPORT_STEM] + [c["slug"] for c in curated_collections]:
        for prefix in ("", "all-"):
            _write(
                out / f"{prefix}{slug}.html",
                env.get_template("mode-redirect.html").render(
                    slug=slug, letter=mode_letter(slug), title=picks[slug][0].upper() + picks[slug][1:], **common
                ),
            )
    write_citation_files(
        out, site, records, edition, editions, env.globals["archive_file"]
    )
    write_dataset_citations(out, site, edition)
    write_opensearch(out, site)
    write_release_index(out, editions, edition)
    log.info(
        "edition %s (%s)",
        edition["id"],
        "deposited" if edition["deposited"] else "not yet deposited",
    )
    write_sitemap(out, site, records, curated_collections, EXPORT_STEM)
    # Preserve the URLs published before the collection received its final name.
    _write(
        out / "pecunia.html",
        env.get_template("monetary-redirect.html").render(**common),
    )
    for suffix in (
        ".json",
        ".csv",
        "-candidates.json",
        "-candidates.csv",
        "-schema.json",
    ):
        shutil.copyfile(
            out / "data" / f"{EXPORT_STEM}{suffix}",
            out / "data" / f"pecunia{suffix}",
        )
    # The archive takes every file of the finished site, so it is written last.
    if package_dir is not None:
        for path in write_package(out, package_dir, edition):
            log.info("package file %s (%d bytes)", path, path.stat().st_size)
    log.info("site built out=%s records=%d", out, len(records))
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render the AIBD site.")
    parser.add_argument("--records", type=Path, default=ROOT / "data" / "records.json")
    parser.add_argument("--out", type=Path, default=ROOT / "site")
    parser.add_argument(
        "--taxonomy", type=Path, default=ROOT / "data" / "taxonomy.json"
    )
    parser.add_argument("--site", type=Path, default=ROOT / "data" / "site.json")
    parser.add_argument("--profiles", type=Path)
    parser.add_argument("--collections", type=Path)
    parser.add_argument("--requirements", type=Path)
    parser.add_argument("--monetary", type=Path)
    parser.add_argument(
        "--editions",
        type=Path,
        help="The registry of archived editions (default: data/editions.json).",
    )
    parser.add_argument(
        "--package",
        type=Path,
        help="Write the edition's archive files (manifest and the whole site in ZIPs) here.",
    )
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    try:
        build(
            args.records,
            args.out,
            args.taxonomy,
            args.site,
            profiles_path=args.profiles,
            collections_path=args.collections,
            requirements_path=args.requirements,
            monetary_path=args.monetary,
            editions_path=args.editions,
            package_dir=args.package,
        )
    except (DatasetError, CoverageError, ValueError) as err:
        log.error("build stopped: %s", err)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
