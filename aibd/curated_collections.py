"""Specialized views of the existing cases, without changing their assessments."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .models import FOUND_KINDS, Evidence, Record
from .world import PATHS

_EVIDENCE_ORDER = {"found": 0, "studied": 1, "reported": 2, "claimed": 3}
_QUERIST_ORDER = [
    "Challenges",
    "Withdrawals",
    "Legal proceedings",
    "Official documents",
]
_COMPARISON_LABELS = {
    "measured": "Measured comparison",
    "assumed": "Assumed comparison",
    "undocumented": "No documented comparison",
}
_BENEFIT_LABELS = {
    "reported": "Realized benefit",
    "intended": "Intended benefit",
    "tested": "Tested benefit",
    "mixed": "Partly realized benefit",
    "unclear": "Unclear",
    "not_assessed": "Benefit not assessed",
}

# These documents are useful sources, but do not establish substantive scrutiny
# by a court or regulator: three trial registrations, a catalog, and a repost.
_QUERIST_CONTEXT_ONLY = {
    "AIBD-0006",
    "AIBD-0118",
    "AIBD-0123",
    "AIBD-0146",
    "AIBD-0324",
}

# A reviewed announcement can document a decision without being the legal
# instrument itself or a regulatory finding about the AI system.
_QUERIST_DECISION_ANNOUNCEMENTS = {
    "https://www.fda.gov/news-events/press-announcements/"
    "coronavirus-covid-19-update-fda-authorizes-drug-combination-treatment-covid-19",
}

# Membership was reviewed against the case's domain, purpose, and account.
# Explicit IDs prevent an incidental mention of a threat from admitting a case.
_CHANTICLEER_GROUPS = {
    "Cybersecurity": "0124 0236 0225 0238 0237 0206 0469 0535",
    "Defense": "0223 0122 0315 0326 0383 0316 0327 0328 0374 0209",
    "Utilities": (
        "0168 0166 0167 0172 0171 0169 0161 0162 0170 0091 0163 0342 0343 "
        "0205 0340 0344 0345 0413 0421 0426 0472 0474 0476"
    ),
    "Natural hazards": (
        "0354 0111 0031 0098 0346 0120 0313 0341 0007 0095 0090 0143 0349 "
        "0130 0131 0088 0312 0089 0329 0092 0555 0416 0418 0425 "
        "0427 0428 0434"
    ),
    "Public safety": (
        "0196 0231 0314 0029 0230 0347 0032 0356 0369 0112 0113 0228 0367 "
        "0368 0233 0224 0318 0379 0227 0229 0232 0371 0380 0357 0350 0125 "
        "0382 0126 0129 0132 0147 0373 0384 0207 0148 0149 0152 0154 0160 "
        "0159 0235 0226 0260 0234 0010 0362 0375 0239 0376 0240 0420 "
        "0459 0460"
    ),
    "Financial security": (
        "0186 0177 0174 0365 0317 0179 0335 0336 0145 0187 0178 0184 0180 "
        "0185 0181 0210"
    ),
    "Infrastructure": (
        "0424 0442 0448 0450 0451 0480 0483 0308 0307 0250 0248 0247 0009 "
        "0253 0153 0258 0309 0249 0255 0251 0257 0254 0246 0549"
    ),
}
_CHANTICLEER_TOPICS = {
    f"AIBD-{number}": topic
    for topic, numbers in _CHANTICLEER_GROUPS.items()
    for number in numbers.split()
}
_TOPIC_REASONS = {
    "Cybersecurity": "The protection of computer systems.",
    "Defense": "The defense of a country.",
    "Utilities": "The safe running of utilities.",
    "Natural hazards": "Protection from natural hazards.",
    "Public safety": "The protection of the public.",
    "Financial security": "The prevention of financial crime.",
    "Infrastructure": "The detection of faults in infrastructure.",
}

_COUNTRY_ALIASES = {
    "United States of America": "United States",
    "USA": "United States",
    "US": "United States",
    "U.S.": "United States",
    "UK": "United Kingdom",
    "U.K.": "United Kingdom",
    "England": "United Kingdom",
    "Scotland": "United Kingdom",
    "Wales": "United Kingdom",
    "Northern Ireland": "United Kingdom",
    "Britain": "United Kingdom",
    "Türkiye": "Turkey",
    "Turkiye": "Turkey",
    "UAE": "United Arab Emirates",
    "Côte d'Ivoire": "Ivory Coast",
    "Côte d’Ivoire": "Ivory Coast",
    "Cote d'Ivoire": "Ivory Coast",
    "Republic of Korea": "South Korea",
    "Czechia": "Czech Republic",
    "Viet Nam": "Vietnam",
    "New South Wales": "Australia",
    "Benin City": "Nigeria",
}
_COUNTRIES = set(PATHS) | {
    "United States",
    "United Kingdom",
    "Singapore",
    "Hong Kong",
    "Bahrain",
    "Malta",
    "Luxembourg",
    "Mauritius",
    "Seychelles",
    "Kiribati",
    "Maldives",
}
_COUNTRY_LOOKUP = {name: name for name in _COUNTRIES} | _COUNTRY_ALIASES
_COUNTRY_PATTERN = re.compile(
    r"(?<![A-Za-z])(?:"
    + "|".join(
        re.escape(name) for name in sorted(_COUNTRY_LOOKUP, key=len, reverse=True)
    )
    + r")(?![A-Za-z])"
)
_UNCERTAIN_LOCATION = re.compile(
    r"not stated|not confirmed|unconfirmed|apparent location|unverified|inferred|"
    r"author[s']|affiliation|case locations not",
    re.I,
)
_NON_JURISDICTION_PLACE_NAMES = re.compile(
    r"\bGulf of Mexico\b|\bInner Mongolia\b", re.I
)


def _order(record: Record) -> tuple[int, int, int, str]:
    return (
        _EVIDENCE_ORDER[record.evidence_word],
        -(record.deepest or 0),
        -record.date_observed.toordinal(),
        record.id,
    )


def case_jurisdictions(location: str | None) -> list[str]:
    """Read named jurisdictions, preserving multiple countries and uncertainty."""
    if not location or _UNCERTAIN_LOCATION.search(location):
        return []
    # A sea's name, or a region's, does not establish the country whose name it contains.
    named_places = _NON_JURISDICTION_PLACE_NAMES.sub("", location)
    names = list(
        dict.fromkeys(
            _COUNTRY_LOOKUP[m.group()] for m in _COUNTRY_PATTERN.finditer(named_places)
        )
    )
    # A named U.S. state does not establish a second country.
    if "United States" in names and "Georgia" in names:
        names.remove("Georgia")
    return names


def _detail(label: str, value: str, url: str | None = None) -> dict[str, str]:
    result = {"label": label, "value": value}
    if url:
        result["url"] = url
    return result


def _document_views(evidence: list[Evidence]) -> list[dict[str, Any]]:
    """Keep a cited document once, even when separate excerpts cite it twice."""
    documents = []
    seen = set()
    for source in evidence:
        url = str(source.url) if source.url else None
        title = source.title or source.citation
        identity = (source.kind, url or title)
        if identity in seen:
            continue
        seen.add(identity)
        documents.append(
            {
                "kind": source.kind,
                "title": title,
                "url": url,
                "written_by": source.written_by,
            }
        )
    return documents


def _querist(record: Record) -> dict[str, Any] | None:
    official = (
        [
            evidence
            for evidence in record.evidence
            # FDA's database entries record only a decision date, not a finding.
            if (
                evidence.kind in FOUND_KINDS
                and "/cfdocs/cfp" not in str(evidence.url or "")
            )
            or str(evidence.url) in _QUERIST_DECISION_ANNOUNCEMENTS
        ]
        if record.id not in _QUERIST_CONTEXT_ONLY
        else []
    )
    follow_up = (
        record.later
        if record.later
        and record.later.status in {"challenged", "reversed", "withdrawn", "litigated"}
        else None
    )
    if not official and not follow_up:
        return None
    details = [
        _detail(
            evidence.kind.capitalize(),
            evidence.citation,
            str(evidence.url) if evidence.url else None,
        )
        for evidence in official
    ]
    if follow_up:
        details.append(_detail("Follow-up", follow_up.note, follow_up.url))
        kind = {
            "challenged": "Challenges",
            "reversed": "Challenges",
            "withdrawn": "Withdrawals",
            "litigated": "Legal proceedings",
        }[follow_up.status]
        reason = {
            "challenged": "The benefit was later disputed.",
            "reversed": "The benefit was later reversed.",
            "withdrawn": "The system was later withdrawn.",
            "litigated": "The use of the system was taken to court.",
        }[follow_up.status]
    else:
        kind = "Official documents"
        reason = "The sources include an official document about the benefit."
    documents = _document_views(official)
    if follow_up:
        summary_label = {
            "challenged": "Challenge",
            "reversed": "Reversal",
            "withdrawn": "Withdrawal",
            "litigated": "Legal proceedings",
        }[follow_up.status]
        summary = follow_up.note
        summary_url = follow_up.url
    else:
        summary_label = (
            "Regulatory announcement"
            if all(document["kind"] == "press release" for document in documents)
            else (
                "Official document"
                if all(
                    document["kind"]
                    in {"court document", "regulatory document", "press release"}
                    for document in documents
                )
                else "Found by a body with authority"
            )
        )
        # One document is a sentence; several are listed one per line.
        summary = documents[0]["title"] if len(documents) == 1 else ""
        summary_url = documents[0]["url"] if len(documents) == 1 else None
    return {
        "reason": reason,
        "details": details,
        "filters": {"kind": kind},
        "presentation": {
            "kind": kind,
            "claim": record.summary,
            "summary": summary,
            "summary_label": summary_label,
            "summary_url": summary_url,
            "summary_titles": (
                [document["title"] for document in documents]
                if not follow_up and len(documents) > 1
                else []
            ),
            "documents": documents,
            "document_count": len(documents),
            "follow_up_status": follow_up.status if follow_up else None,
        },
    }


def _viator(record: Record) -> dict[str, Any] | None:
    origin = _COUNTRY_ALIASES.get(
        record.developer_country or "", record.developer_country
    )
    destinations = case_jurisdictions(record.location)
    foreign = [country for country in destinations if country != origin]
    if not origin or origin not in _COUNTRIES or not foreign:
        return None
    return {
        "reason": f"The developer has its headquarters in {origin}. The benefit took place in {', '.join(foreign)}.",
        "details": [
            _detail("Headquarters of the developer", origin),
            _detail("Jurisdictions", ", ".join(destinations)),
            _detail("Location", record.location or ""),
        ],
        "filters": {"origin": origin, "destination": destinations},
        "presentation": {
            "origin": origin,
            "jurisdictions": destinations,
            "foreign_jurisdictions": foreign,
            "developer": record.developer,
            "system": record.system,
            "location": record.location,
        },
    }


def _adyt(record: Record) -> dict[str, Any] | None:
    if record.category not in {"harm prevented", "protective response"}:
        return None
    details = [
        _detail("Contribution of the AI", record.ai_role.statement),
    ]
    if record.comparator:
        details.append(
            _detail("Comparison", record.comparator.against, record.comparator.url)
        )
        if record.comparator.before:
            details.append(_detail("Before", record.comparator.before))
        if record.comparator.after:
            details.append(_detail("After", record.comparator.after))
        details.append(
            _detail("Basis of the comparison", record.comparator.basis.capitalize())
        )
    comparison = record.comparator
    comparison_key = comparison.basis if comparison else "undocumented"
    return {
        "reason": record.category_name + ".",
        "details": details,
        "filters": {
            "category": record.category_name,
            "comparison": comparison_key,
        },
        "presentation": {
            "outcome": record.category_name,
            "category": record.category,
            "ai_contribution": record.ai_role.statement,
            "system": record.system,
            "comparison": {
                "available": comparison is not None,
                "against": comparison.against if comparison else None,
                "before": comparison.before if comparison else None,
                "after": comparison.after if comparison else None,
                "basis": comparison.basis if comparison else None,
                "label": _COMPARISON_LABELS[comparison_key],
                "url": comparison.url if comparison else None,
            },
        },
    }


def _chanticleer(record: Record) -> dict[str, Any] | None:
    topic = _CHANTICLEER_TOPICS.get(record.id)
    if not topic:
        return None
    jurisdictions = case_jurisdictions(record.location)
    benefit = (
        record.benefit_status if record.benefit_status is not None else "not_assessed"
    )
    return {
        "reason": _TOPIC_REASONS[topic],
        "details": [
            _detail("Focus", topic),
            _detail("Purpose", record.purpose),
            _detail("Contribution of the AI", record.ai_role.statement),
        ],
        "filters": {
            "topic": topic,
            "benefit": benefit,
            "jurisdiction": jurisdictions or ["Unstated"],
        },
        "presentation": {
            "topic": topic,
            "purpose": record.purpose,
            "ai_contribution": record.ai_role.statement,
            "system": record.system,
            "jurisdictions": jurisdictions,
            "benefit": benefit,
            "benefit_label": _BENEFIT_LABELS[benefit],
            "date_label": record.date_label,
            "date_display": record.date_display,
            "date_iso": record.date_observed.isoformat(),
            "date_basis": record.date_basis,
        },
    }


def _filters(entries: dict[str, dict], fields: list[tuple[str, str]]) -> list[dict]:
    result = []
    for key, label in fields:
        counts: Counter[str] = Counter()
        for entry in entries.values():
            value = entry["filters"].get(key)
            counts.update(
                value if isinstance(value, list) else [value] if value else []
            )
        result.append(
            {
                "key": key,
                "label": label,
                "options": [
                    {
                        "value": value,
                        "label": {
                            "comparison": _COMPARISON_LABELS,
                            "benefit": _BENEFIT_LABELS,
                            "jurisdiction": {"Unstated": "Not established"},
                        }
                        .get(key, {})
                        .get(value, value),
                        "count": count,
                    }
                    for value, count in sorted(counts.items())
                ],
            }
        )
    return result


def _groups(
    entries: dict[str, dict],
    field: str,
    order: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Partition cases without changing the collection's evidence ordering."""
    grouped: dict[str, list[str]] = {}
    for record_id, entry in entries.items():
        value = entry["filters"][field]
        grouped.setdefault(value, []).append(record_id)
    values = (
        [value for value in order if value in grouped]
        if order is not None
        else sorted(grouped, key=lambda value: (-len(grouped[value]), value))
    )
    result = []
    for value in values:
        key = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
        record_ids = grouped[value]
        result.append(
            {
                "key": key,
                "label": value,
                "filter_key": field,
                "filter_value": value,
                "count": len(record_ids),
                "record_ids": record_ids,
            }
        )
        for record_id in record_ids:
            entries[record_id]["presentation"]["group_key"] = key
    return result


def _presentation(slug: str, records: list[Record], entries: dict[str, dict]) -> dict:
    if slug == "querist":
        documents = {
            (document["kind"], document["url"] or document["title"])
            for entry in entries.values()
            for document in entry["presentation"]["documents"]
        }
        return {
            "groups": _groups(entries, "kind", _QUERIST_ORDER),
            "document_count": len(documents),
            "document_case_count": sum(
                entry["presentation"]["document_count"] > 0
                for entry in entries.values()
            ),
            "follow_up_count": sum(
                entry["presentation"]["follow_up_status"] is not None
                for entry in entries.values()
            ),
        }
    if slug == "viator":
        pairs: dict[tuple[str, str], list[str]] = {}
        for record_id, entry in entries.items():
            view = entry["presentation"]
            for jurisdiction in view["foreign_jurisdictions"]:
                pairs.setdefault((view["origin"], jurisdiction), []).append(record_id)
        return {
            "groups": _groups(entries, "origin"),
            "pairs": [
                {
                    "origin": origin,
                    "jurisdiction": jurisdiction,
                    "count": len(record_ids),
                    "record_ids": record_ids,
                }
                for (origin, jurisdiction), record_ids in sorted(
                    pairs.items(), key=lambda item: (-len(item[1]), item[0])
                )
            ],
            "origin_count": len(
                {entry["filters"]["origin"] for entry in entries.values()}
            ),
            "jurisdiction_count": len(
                {
                    jurisdiction
                    for entry in entries.values()
                    for jurisdiction in entry["presentation"]["jurisdictions"]
                }
            ),
            "foreign_jurisdiction_count": len(
                {jurisdiction for _, jurisdiction in pairs}
            ),
            "pair_count": len(pairs),
        }
    if slug == "adyt":
        counts = Counter(entry["filters"]["comparison"] for entry in entries.values())
        categories = Counter(record.category for record in records)
        return {
            "groups": _groups(
                entries,
                "category",
                [
                    "Specific harm prevented",
                    "Protective response, prevention unproven",
                ],
            ),
            "comparison_count": counts["measured"] + counts["assumed"],
            "comparison_counts": {key: counts[key] for key in _COMPARISON_LABELS},
            "comparisons": [
                {"key": key, "label": label, "count": counts[key]}
                for key, label in _COMPARISON_LABELS.items()
            ],
            "harm_prevented_count": categories["harm prevented"],
            "protective_response_count": categories["protective response"],
        }
    benefits = Counter(entry["filters"]["benefit"] for entry in entries.values())
    date_bases = Counter(record.date_basis for record in records)
    return {
        "groups": _groups(entries, "topic", list(_CHANTICLEER_GROUPS)),
        "topic_count": len({entry["filters"]["topic"] for entry in entries.values()}),
        "benefit_counts": {key: benefits[key] for key in _BENEFIT_LABELS},
        "jurisdiction_count": len(
            {
                jurisdiction
                for entry in entries.values()
                for jurisdiction in entry["presentation"]["jurisdictions"]
            }
        ),
        "event_date_count": date_bases["event"],
        "source_date_count": sum(
            count for basis, count in date_bases.items() if basis.startswith("source ")
        ),
        "unassessed_date_count": date_bases["unassessed"],
    }


def build_curated_collections(records: list[Record]) -> list[dict[str, Any]]:
    """Build four overlapping collections from the preserved case assessments."""
    definitions = [
        (
            "querist",
            "Querist",
            "Claims under scrutiny",
            "Benefits that face scrutiny.",
            "A document can report any step of the scrutiny. Its presence does not show that a body with authority verified the benefit.",
            _querist,
            [("kind", "Scrutiny")],
        ),
        (
            "viator",
            "Viator",
            "Cross-border benefits",
            "Benefits in a jurisdiction other than the one where the developer has its headquarters.",
            "A headquarters shows only where an organization is based. It does not show where a model was trained. It does not show whether data crossed a border either.",
            _viator,
            [
                ("origin", "Headquarters of the developer"),
                ("destination", "Jurisdiction"),
            ],
        ),
        (
            "adyt",
            "Adyt",
            "Safeguards",
            "Benefits in which AI helped to protect people from harm.",
            "In a protective response, prevention remains unproven. It is a separate category from a specific harm prevented.",
            _adyt,
            [("category", "Outcome"), ("comparison", "Comparison")],
        ),
        (
            "chanticleer",
            "Chanticleer",
            "Security",
            "Benefits of AI for security.",
            "The benefits fall into seven groups. Each benefit keeps its assessment from the database.",
            _chanticleer,
            [
                ("topic", "Focus"),
                ("benefit", "Benefit"),
                ("jurisdiction", "Jurisdiction"),
            ],
        ),
    ]
    collections = []
    for slug, name, subtitle, description, note, select, filter_fields in definitions:
        entries = {}
        selected = []
        for record in sorted(records, key=_order):
            entry = select(record)
            if entry is not None:
                selected.append(record)
                entries[record.id] = entry
        collections.append(
            {
                "slug": slug,
                "name": name,
                "subtitle": subtitle,
                "description": description,
                "note": note,
                "records": selected,
                "entries": entries,
                "count": len(selected),
                "filters": _filters(entries, filter_fields),
                "presentation": _presentation(slug, selected, entries),
            }
        )
    return collections
