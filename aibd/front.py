"""The front page: a painting, the purpose, the domains of the taxonomy, and the benefits as a table."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from markupsafe import Markup
from pydantic import BaseModel

from .tones import tones

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = Path(__file__).resolve().parent

# The rows that the page carries in its own markup. The others load when a reader asks for them.
FIRST_ROWS = 25
WHO = {
    "personal": "A person",
    "organizational": "An organization",
    "societal": "Society",
}
# The keys of one benefit in front.json, in order.
KEYS = [
    "id",
    "headline",
    "summary",
    "unit",
    "day",
    "shown",
    "place",
    "flag",
    "evidence",
    "depth",
    "who",
]


class Unit(BaseModel):
    code: str
    number: str
    name: str
    color: str


class Domain(BaseModel):
    key: str
    number: str
    name: str
    icon: str
    color: str
    units: list[Unit]


class Painting(BaseModel):
    """A painting of the front page.

    The Database's own paintings (`own`) are drawn by the page itself and have no credit; a still
    picture of each stands in the band first. A found painting has the parts of its credit in the
    order of a Chicago note.
    """

    own: bool = False
    artist: str = ""
    title: str = ""
    # The language of the title as the holder gives it, for the page's markup.
    title_language: str = "fr"
    title_in_english: str = ""
    date: str = ""
    medium: str = ""
    dimensions: str = ""
    collection: str = ""
    city: str = ""
    accession: str = ""
    url: str = ""
    part: str = ""
    image_source: str = ""
    license: str = ""
    # What the band shows, for a reader who cannot see it.
    alt: str = ""
    # Where scripts/front_assets.py cuts the band: its center as a share of the height, and the
    # shares of the width at which it begins and ends.
    band_center: float = 0.5
    band_left: float = 0.0
    band_right: float = 1.0


class FrontText(BaseModel):
    """The lines at the head of the front page: the question, its answer, and the ground for the answer."""

    title: str
    subtitle: str
    # The ground is folded where its sense turns: what the Database documents, then who vouches for it.
    ground: list[str]


class Taxonomy(BaseModel):
    as_of: str
    domains: list[Domain]
    codes: dict[str, str]

    def unit_of(self, benefit_id: str) -> Unit | None:
        code = self.codes.get(benefit_id)
        for domain in self.domains:
            for unit in domain.units:
                if unit.code == code:
                    return unit
        return None

    def domain_of(self, code: str | None) -> Domain | None:
        for domain in self.domains:
            if any(unit.code == code for unit in domain.units):
                return domain
        return None


def load_outcome_taxonomy(path: Path | None = None) -> Taxonomy:
    source = path or ROOT / "data" / "outcome-taxonomy.json"
    return Taxonomy.model_validate_json(source.read_text(encoding="utf-8"))


def load_painting(path: Path | None = None) -> Painting:
    source = path or ROOT / "data" / "front-painting.json"
    return Painting.model_validate_json(source.read_text(encoding="utf-8"))


def load_domain_paintings(path: Path | None = None) -> dict[str, Painting]:
    """One painting for each domain of the taxonomy, by the domain's key."""
    source = path or ROOT / "data" / "domain-paintings.json"
    return {
        key: Painting.model_validate(facts)
        for key, facts in json.loads(source.read_text(encoding="utf-8")).items()
    }


def _facts(painting: Painting) -> list[str]:
    """The parts of the credit after the title, without any part that the holder does not give."""
    parts = [painting.date, painting.medium, painting.dimensions]
    parts += [painting.collection, painting.city, painting.accession]
    return [part for part in parts if part]


def painting_note(painting: Painting) -> str:
    """The painting's credit as plain text: the browser shows it as the painting's tooltip."""
    if painting.own:
        return ""
    title = painting.title
    if painting.title_in_english:
        title += f" [{painting.title_in_english}]"
    if painting.part:
        title += f" ({painting.part})"
    parts = [painting.artist, title, *_facts(painting)]
    if painting.url:
        parts.append(painting.url)
    return ", ".join(parts) + "."


def painting_caption(painting: Painting) -> Markup:
    """The same credit as markup, for a screen without a pointer: the title is the link."""
    if painting.own:
        return Markup("")
    title = Markup('<cite lang="{}">{}</cite>').format(
        painting.title_language, painting.title
    )
    if painting.url:
        title = Markup('<a href="{}">{}</a>').format(painting.url, title)
    if painting.title_in_english:
        title += Markup(" [{}]").format(painting.title_in_english)
    if painting.part:
        title += Markup(" ({})").format(painting.part)
    address = (
        Markup('<span class="credit-address">, {}</span>').format(painting.url)
        if painting.url
        else Markup("")
    )
    return Markup("{}, {}, {}{}.").format(
        painting.artist, title, ", ".join(_facts(painting)), address
    )


def load_front_text(path: Path | None = None) -> FrontText:
    source = path or ROOT / "data" / "front-text.json"
    return FrontText.model_validate_json(source.read_text(encoding="utf-8"))


def icon_svg(name: str) -> Markup:
    """The icon's own drawing, set into the page so that it takes the text's color."""
    text = (PACKAGE / "static" / "icons" / f"{name}.svg").read_text(encoding="utf-8")
    return Markup(
        text.replace("<svg ", '<svg aria-hidden="true" focusable="false" ', 1).strip()
    )


def outcome_of(benefit_id: str, taxonomy: Taxonomy) -> dict[str, Any] | None:
    """A benefit's domain and unit, with their numbers, names and colors, for its own page."""
    unit = taxonomy.unit_of(benefit_id)
    domain = taxonomy.domain_of(unit.code) if unit else None
    if not unit or not domain:
        return None
    return {
        "domain": {
            "key": domain.key,
            "number": domain.number,
            "name": domain.name,
            "icon": icon_svg(domain.icon),
            "color": domain.color,
        },
        "unit": {
            "code": unit.code,
            "number": unit.number,
            "name": unit.name,
            "color": unit.color,
        },
    }


def front_rows(
    ranked: list[Any],
    taxonomy: Taxonomy,
    *,
    headline: Callable[[str], str],
    summary: Callable[[str], str],
    reported: Callable[[Any], dict | None],
    place: Callable[[Any], dict],
    flag: Callable[[str | None], str | None],
) -> list[dict[str, Any]]:
    """One row for each shown benefit, in the order of the list: newest first."""
    rows = []
    for record in ranked:
        unit = taxonomy.unit_of(record.id)
        day = reported(record) or {}
        where = place(record)
        if where["kind"] == "countries" and len(where["countries"]) == 1:
            label, file = where["countries"][0], flag(where["countries"][0])
        elif where["kind"] == "countries":
            label, file = f"Multiple countries ({len(where['countries'])})", None
        elif where["kind"] == "region":
            label, file = where["label"], None
        else:
            label, file = "Place not stated", None
        group = record.deepest_group
        rows.append(
            {
                "id": record.id,
                "headline": str(headline(record.headline or record.title)),
                "summary": str(summary(record.summary)) if record.summary else "",
                "unit": unit.code if unit else "",
                "day": day.get("iso", ""),
                "shown": day.get("display", ""),
                "place": label,
                "flag": file or "",
                "evidence": record.evidence_word.capitalize(),
                "depth": record.deepest or 0,
                "who": WHO.get(group, "") if record.deepest else "",
            }
        )
    return rows


def front_domains(
    rows: list[dict[str, Any]], taxonomy: Taxonomy
) -> list[dict[str, Any]]:
    """The domains with the count of shown benefits in each and in each of their units."""
    tally: dict[str, int] = {}
    for row in rows:
        tally[row["unit"]] = tally.get(row["unit"], 0) + 1
    domains = []
    for domain in taxonomy.domains:
        units = [
            {
                "code": unit.code,
                "number": unit.number,
                "name": unit.name,
                "color": unit.color,
                "count": tally.get(unit.code, 0),
            }
            for unit in domain.units
            if tally.get(unit.code)
        ]
        total = sum(unit["count"] for unit in units)
        if total:
            domains.append(
                {
                    "key": domain.key,
                    "number": domain.number,
                    "name": domain.name,
                    "icon": icon_svg(domain.icon),
                    "color": domain.color,
                    "units": units,
                    "count": total,
                }
            )
    widest = max((domain["count"] for domain in domains), default=1)
    for domain in domains:
        # The bar's length as a share of the longest bar, to one decimal.
        domain["share"] = round(100 * domain["count"] / widest, 1)
    return domains


def theme_of(color: str) -> dict[str, str]:
    """The tones of a page that shows one domain or one unit, with the color itself as the accent."""
    return {"accent": color, **tones(color)}


def benefit_theme(benefit_id: str, taxonomy: Taxonomy) -> dict[str, str] | None:
    """A benefit's page takes the tones of its domain."""
    unit = taxonomy.unit_of(benefit_id)
    domain = taxonomy.domain_of(unit.code) if unit else None
    return theme_of(domain.color) if domain else None


def front_facts(
    domains: list[dict[str, Any]], paintings: dict[str, dict[str, str]]
) -> str:
    """Each domain's tones and painting and each unit's tones, as JSON that the page carries itself.

    The numbers of a domain and of a unit name their paintings to the band's script.

    The script reads them without waiting for front.json, so that a press changes the page at once.
    """
    facts = {
        "domains": {
            domain["key"]: {
                "number": domain["number"],
                "theme": theme_of(domain["color"]),
                "painting": paintings.get(domain["key"]),
            }
            for domain in domains
        },
        "units": {
            unit["code"]: {
                "domain": domain["key"],
                "number": unit["number"],
                "theme": theme_of(unit["color"]),
            }
            for domain in domains
            for unit in domain["units"]
        },
    }
    text = json.dumps(facts, ensure_ascii=False, separators=(",", ":"))
    # Inside a script element the text must not end the element or open a comment.
    return text.replace("</", "<\\/").replace("<!--", "<\\!--")


def front_json(rows: list[dict[str, Any]], domains: list[dict[str, Any]]) -> str:
    """Every row and the names of the units, for the page's script."""
    units = {
        unit["code"]: [unit["number"], unit["name"], domain["key"], unit["color"]]
        for domain in domains
        for unit in domain["units"]
    }
    data = {
        "keys": KEYS,
        "rows": [[row[key] for key in KEYS] for row in rows],
        "units": units,
    }
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
