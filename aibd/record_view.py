"""The opening of a record page, in the order in which a reader decides.

A record page opens with its findings, one line for each beneficiary, then the
evidence grade with its reason, the comparison, the system's part, the limits,
the costs and harms, and what happened later. The facts follow, then the
account and the sources. Every other field appears further down only when it
holds an answer, and one line names the questions that remain open.
"""

from __future__ import annotations

import re
from typing import Any

from .models import AUTHOR_NOUN, NUMBER_WORDS, Record

GROUP_WORDS = {
    "personal": "a person",
    "organizational": "an organization",
    "societal": "society",
}

STATUS_WORDS = {
    "reported": "Realized benefit",
    "intended": "Intended benefit",
    "tested": "Tested benefit",
    "mixed": "Partly realized benefit",
    "unclear": "Unclear",
}

STAGE_WORDS = {
    "proposed": "Proposed",
    "simulated": "Tested in a simulation",
    "laboratory test": "Tested in a laboratory",
    "pilot": "In a pilot",
    "routine use": "In routine use",
    "scaling": "Expanding",
    "retired": "Retired",
}

LATER_WORDS = {
    "persisted": "Persisted",
    "scaled": "Expanded",
    "challenged": "Challenged",
    "reversed": "Reversed",
    "withdrawn": "Withdrawn",
    "declined": "Declined after a pilot",
    "undelivered": "Promised, not delivered",
    "litigated": "Taken to court",
    "unknown": "Nothing later is known",
}

DATE_BASIS = {
    "event": "",
    "source publication": "when the source was published",
    "source information": "the date of the source's information",
    "source access": "when the source was checked",
    "unassessed": "",
}

GRADES = ("found", "studied", "reported", "claimed")
GRADE_WORDS = {
    "found": "found by a body with authority",
    "studied": "independently studied",
    "reported": "independently reported",
    "claimed": "claimed by the parties",
}

# The kinds of independent source that set each grade, strongest first.
GRADE_KINDS = {
    "found": (
        "court document",
        "regulatory document",
        "audit report",
        "inquiry report",
        "assessment report",
        "evaluation report",
    ),
    "studied": ("peer-reviewed study", "case report", "report"),
    "reported": ("descriptive report", "news report", "preprint", "dataset"),
}
KIND_NOUNS = {
    "court document": ("court document", "court documents"),
    "regulatory document": ("regulatory document", "regulatory documents"),
    "audit report": ("audit report", "audit reports"),
    "inquiry report": ("inquiry report", "inquiry reports"),
    "assessment report": ("assessment report", "assessment reports"),
    "evaluation report": ("evaluation report", "evaluation reports"),
    "peer-reviewed study": ("peer-reviewed study", "peer-reviewed studies"),
    "case report": ("clinical case report", "clinical case reports"),
    "report": ("research report", "research reports"),
    "descriptive report": ("descriptive report", "descriptive reports"),
    "news report": ("news report", "news reports"),
    "preprint": ("preprint", "preprints"),
    "dataset": ("dataset", "datasets"),
}

DESIGN_WORDS = {
    "randomized.": "A randomized trial.",
    "controlled observational.": "A controlled observational study.",
    "before/after.": "A comparison with the time before the AI.",
    "case study.": "A case study.",
    "quasi-experimental.": "A quasi-experimental study.",
    "simulation.": "A simulation.",
    "qualitative evaluation.": "A qualitative evaluation.",
    "other.": "",
}

# Answers written once for many records say nothing about this one.
STOCK = re.compile(
    r"^(?:The record attributes \d+ retained quotations"
    r"|Exact release not established\.$"
    r"|The benefit falls under Trustible’s “[^”]+” category\.$"
    r"|Numbered references below\.$"
    r"|Not isolated\.$"
    r"|The conditions needed to reproduce the benefit are unspecified\.$"
    r"|(?:Reported|Realized|Intended|Reported and intended|Partly reported|Partly realized) benefits?\.?$"
    r"|Yes\.?$"
    r"|The existing registry, collection, incident, or study references are retained)"
)

# Fields that the opening, the facts or the account already show.
SHOWN_ABOVE = {
    "id",
    "title",
    "summary",
    "brief",
    "case_kind",
    "record_dates",
    "deployment_stage",
    "outcomes[].claim",
    "outcomes[].benefit_type",
    "outcomes[].stakeholder_group",
    "outcomes[].tradeoffs",
    "outcomes[].status",
    "claims[].missingness",
    "claims[].evidence_strength",
    "claims[].proposition",
    "evaluations[].design",
    "evaluations[].comparator",
    "follow_up[]",
    "systems[].product_name",
    "places[]",
    "revision_history[]",
}

# Bookkeeping that a reader of the page does not need; the data keep it.
NOT_SHOWN = {
    "version",
    "outcomes[].id",
    "evaluations[].id",
    "sources[].id",
    "assessments[].target",
    "assessments[].rubric_version",
    "assessments[].assessor_date",
    "assessments[].display_confidence",
    "assessments[].depth",
    "assessments[].rationale",
    "sources[].citation_locator",
    "sources[].relationship",
    "sources[].access_version",
}


def _sentence(text: str | None) -> str:
    """Capitalize a fragment and end it with a full stop."""
    text = (text or "").strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "!", "?", ".”", '."')) else text + "."


def _resolution(profile: dict, key: str) -> dict:
    field = profile["fields"].get(key) or {}
    if field.get("family"):
        family = profile["families"][field["family"]]
        return {**family, "display": field.get("display") or family.get("display")}
    return field


def _answer(profile: dict, key: str) -> str:
    """A field's answer when its sources give one; inferences stay in the data."""
    resolution = _resolution(profile, key)
    if resolution.get("state") != "value_present":
        return ""
    display = resolution.get("display") or {}
    if display.get("inferred"):
        return ""
    return (display.get("answer") or "").strip()


def _note(profile: dict, key: str) -> str:
    """The editor's note in a field's slot, for the fields shown above the details."""
    return (
        (_resolution(profile, key).get("display") or {}).get("editor_note") or ""
    ).strip()


def _open_slot(profile: dict, key: str) -> str:
    """Words for a fixed slot that holds no answer."""
    resolution = _resolution(profile, key)
    if resolution.get("review_state") == "reviewed":
        return "Not settled by the sources."
    return "Not yet checked."


def _distinct_sources(record: Record) -> list[dict]:
    seen: dict[str, dict] = {}
    for evidence in record.evidence:
        entry = seen.setdefault(
            evidence.source_identity, {"evidence": evidence, "supports": False}
        )
        entry["supports"] = entry["supports"] or evidence.supports_benefit
    return list(seen.values())


def evidence_reason(record: Record) -> str:
    """One sentence on the sources that set the grade."""
    supporting = [s["evidence"] for s in _distinct_sources(record) if s["supports"]]
    grade = record.evidence_word
    for kind in GRADE_KINDS.get(grade, ()):
        count = sum(1 for e in supporting if e.independent and e.kind == kind)
        if not count:
            continue
        singular, plural = KIND_NOUNS[kind]
        if count == 1:
            return f"An independent {singular} supports the benefit."
        number = NUMBER_WORDS.get(count, str(count)).capitalize()
        return f"{number} independent {plural} support the benefit."
    parties = [
        party
        for party in ("makers", "deployer", "beneficiary", "evaluator")
        if any(e.written_by == party for e in supporting)
    ]
    if not parties:
        return "No source with a known tie to the system supports the benefit."
    if len(parties) > 1:
        return "Only parties to the benefit support it."
    verb = "supports" if parties[0] in {"deployer", "beneficiary"} else "support"
    return f"Only {AUTHOR_NOUN[parties[0]]} {verb} the benefit."


def study_words(answer: str) -> str:
    """Study designs stored as short classes, one or several, read as words."""
    if not answer:
        return ""
    parts = re.findall(r"Study \d+: ([a-z/ -]+)\.", answer)
    if parts and re.fullmatch(r"(?:Study \d+: [a-z/ -]+\.\s*)+", answer.strip()):
        words = [DESIGN_WORDS.get(part + ".", "").rstrip(".") for part in parts]
        words = [w for w in words if w]
        if not words:
            return ""
        # Several designs read as separate sentences, not as one joined list.
        return " ".join(f"{word}." for word in words)
    return DESIGN_WORDS.get(answer.lower(), answer)


def status_basis(profile: dict) -> str:
    """The reason for the status, unless it only repeats the status."""
    answer = _answer(profile, "outcomes[].status")
    if (
        not answer
        or STOCK.match(answer)
        or re.match(r"^(Reported|Intended)\.?$", answer)
    ):
        return ""
    return _sentence(answer)


def comparison(record: Record, profile: dict) -> dict | None:
    """What the benefit is measured against, and whether anyone measured it."""
    comparator = record.comparator
    if comparator is None:
        answer = _answer(profile, "evaluations[].comparator")
        return {"against": answer, "figures": [], "basis": ""} if answer else None
    figures = []
    # Show the two sides only when both are figures; otherwise they repeat the baseline.
    if (
        comparator.before
        and comparator.after
        and re.search(r"\d", comparator.before)
        and re.search(r"\d", comparator.after)
    ):
        figures = [
            ("Without the system", comparator.before.rstrip(".")),
            ("With it", comparator.after.rstrip(".")),
        ]
    basis = (
        "Measured."
        if comparator.basis == "measured"
        else "Assumed. No one measured it."
    )
    return {
        "against": _sentence(comparator.against),
        "figures": figures,
        "basis": basis,
    }


def later(record: Record, profile: dict, fmt_date) -> str:
    if record.later is not None:
        word = LATER_WORDS[record.later.status]
        when = (
            f", {fmt_date(record.later.date)}"
            if record.later.date and record.later.status != "unknown"
            else ""
        )
        return f"{word}{when}. {_sentence(record.later.note)}"
    answer = _answer(profile, "follow_up[]")
    return _sentence(answer) if answer else _open_slot(profile, "follow_up[]")


def findings(record: Record, benefits: list, numbers: dict[str, int]) -> list[dict]:
    """One row for each benefit, or for each beneficiary when benefits are not split."""
    rows = []
    if benefits:
        for benefit in benefits:
            rows.append(
                {
                    "marks": [
                        {
                            "group": rating.group.value,
                            "depth": rating.depth,
                            "word": GROUP_WORDS[rating.group.value],
                        }
                        for rating in benefit.ratings
                    ],
                    "confidence": benefit.confidence,
                    "evidence": benefit.evidence_word,
                    "title": benefit.title,
                    "text": benefit.statement,
                    "sources": sorted(
                        {numbers[ref] for ref in benefit.source_refs if ref in numbers}
                    ),
                    "id": benefit.id,
                }
            )
        # Groups that no single benefit covers keep their own rating and reason.
        covered = {rating.group for benefit in benefits for rating in benefit.ratings}
        ratings = [rating for rating in record.ratings if rating.group not in covered]
    else:
        ratings = record.ratings
    for rating in ratings:
        rows.append(
            {
                "marks": [
                    {
                        "group": rating.group.value,
                        "depth": rating.depth,
                        "word": GROUP_WORDS[rating.group.value],
                    }
                ],
                "confidence": record.confidence,
                "evidence": record.evidence_word,
                "title": "",
                "text": rating.reason,
                "sources": [],
                "id": "",
            }
        )
    return rows


def _label(field: dict) -> str:
    label = field.get("display_label") or field.get("label") or field["key"]
    first = label.split()[0]
    return label if first.isupper() and len(first) > 1 else label[0].lower() + label[1:]


# Labels of states and review steps are never answers; a field that holds only one stays off the page.
PLACEHOLDERS = {
    "Awaiting review",
    "Fully reviewed",
    "Partly reviewed",
    "Not reviewed",
    "Recorded value",
    "Not assessed",
    "Unresolved",
    "Not reported",
}


def details(groups: list[dict], shown: set[str]) -> dict:
    """Fields that hold an answer, and the open questions named in two lines."""
    seen = {text.strip() for text in shown if text}
    sections, absent, unchecked, withheld = [], [], [], []
    for group in groups:
        fields, open_fields, group_unchecked = [], 0, []
        for field in group["fields"]:
            key = field["key"]
            if key in SHOWN_ABOVE or key in NOT_SHOWN:
                continue
            resolution = field.get("resolution") or {}
            state = resolution.get("state")
            if state == "withheld":
                withheld.append(_label(field))
                continue
            if state == "not_applicable":
                continue
            open_fields += 1
            display = resolution.get("display") or {}
            # An open question that carries the editor's inference is shown with it.
            if (state != "value_present" or display.get("inferred")) and field.get(
                "editor_note"
            ):
                fields.append(
                    {
                        **field,
                        "answer": field.get("answer") or display.get("answer") or "",
                    }
                )
                continue
            if state != "value_present" or display.get("inferred"):
                if state == "not_reported" or (
                    state == "unresolved"
                    and resolution.get("review_state") == "reviewed"
                ):
                    absent.append(_label(field))
                else:
                    group_unchecked.append(_label(field))
                continue
            answer = (field.get("answer") or "").strip()
            # Participants repeat the makers and users unless a review added others.
            if key == "actors[]" and not display:
                continue
            if (
                not answer
                or answer in PLACEHOLDERS
                or answer in seen
                or STOCK.match(answer)
            ) and not field.get("editor_note"):
                continue
            seen.add(answer)
            fields.append(field)
        if fields:
            sections.append({**group, "fields": fields})
        name = (group.get("display_name") or group["name"]).lower()
        if group_unchecked and len(group_unchecked) == open_fields and open_fields > 2:
            unchecked.append(f"every {name} question")
        else:
            unchecked.extend(group_unchecked)
    return {
        "sections": sections,
        "absent": list(dict.fromkeys(absent)),
        "unchecked": list(dict.fromkeys(unchecked)),
        "withheld": list(dict.fromkeys(withheld)),
    }


def record_view(
    record: Record,
    profile: dict,
    groups: list[dict],
    sources: list[dict],
    benefits: list,
    fmt_date,
) -> dict[str, Any]:
    """Everything that the record page shows above its sources, in order."""
    numbers = {
        ref: index
        for index, source in enumerate(sources, 1)
        for ref in source["source_refs"]
    }
    stage_field = _resolution(profile, "deployment_stage")
    stage = ((stage_field.get("value") or {}).get("data") or {}).get("classification")
    compared = comparison(record, profile)
    limits = _answer(profile, "claims[].missingness")
    harms = _answer(profile, "outcomes[].tradeoffs")
    study = _answer(profile, "evaluations[].design")
    study = study_words(study)
    view = {
        "status": STATUS_WORDS.get(record.benefit_status or "", "Not assigned"),
        "status_basis": status_basis(profile),
        "findings": findings(record, benefits, numbers),
        "grade": record.evidence_word,
        "grades": [
            {
                "word": word,
                "label": GRADE_WORDS[word],
                "current": word == record.evidence_word,
            }
            for word in GRADES
        ],
        "evidence_reason": evidence_reason(record),
        "study": study,
        "comparison": compared,
        "system_part": (
            _sentence(record.ai_role.statement)
            if record.ai_role.status == "assessed"
            else "Not isolated. " + _sentence(record.ai_role.statement)
        ),
        "limits": (
            _sentence(limits) if limits else _open_slot(profile, "claims[].missingness")
        ),
        "harms": (
            _sentence(harms) if harms else _open_slot(profile, "outcomes[].tradeoffs")
        ),
        "later": later(record, profile, fmt_date),
        "learns": (
            {
                "word": (
                    "Shown" if record.learns_from_data.value == "shown" else "Not shown"
                ),
                "note": _sentence(record.learns_from_data.note),
                "quote": record.learns_from_data.quote,
                "url": record.learns_from_data.url,
            }
            if record.learns_from_data
            else None
        ),
        "notes": {
            "status": _note(profile, "outcomes[].status"),
            "evidence": _note(profile, "claims[].evidence_strength"),
            "study": _note(profile, "evaluations[].design"),
            "comparison": _note(profile, "evaluations[].comparator"),
            "limits": _note(profile, "claims[].missingness"),
            "harms": _note(profile, "outcomes[].tradeoffs"),
            "stage": _note(profile, "deployment_stage"),
        },
        # What a fixed slot says when its sources leave it open, shown with the editor's note.
        "open": {
            "study": (
                (_resolution(profile, "evaluations[].design").get("display") or {}).get(
                    "answer"
                )
                or ""
            ).strip(),
            "comparison": (
                (
                    _resolution(profile, "evaluations[].comparator").get("display")
                    or {}
                ).get("answer")
                or ""
            ).strip(),
        },
        "stage": STAGE_WORDS.get(stage or "", ""),
        "date_basis": DATE_BASIS.get(record.date_basis, ""),
    }
    shown = {
        record.summary,
        record.account,
        record.system,
        record.developer or "",
        record.deployer or "",
        record.location or "",
        record.ai_role.statement,
        limits,
        harms,
        study,
        (compared or {}).get("against", ""),
        *(row["text"] for row in view["findings"]),
    }
    view["details"] = details(groups, shown)
    return view
