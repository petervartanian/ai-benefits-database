"""How far a benefit's reported gain can be relied on, beside who supports it.

The design of the lead measurement sets the starting level, as GRADE sets it: a randomized
trial starts high and other designs start lower. A benefit still being tested and a benefit
that a later report challenged each lose a level. The editor can move a level further, for one
of GRADE's reasons, with a quotation from the benefit. The authors of the sources never enter
the rule: the grade of the evidence already says who supports the benefit.
"""

from __future__ import annotations

import json
from pathlib import Path

DESIGNS_PATH = Path(__file__).resolve().parents[1] / "data" / "designs.json"

# The design of the measurement that gives a benefit its figures, with its definition.
DESIGNS = {
    "randomized trial": (
        "People, places or items were assigned by chance to use the AI or not, "
        "and the two groups were compared."
    ),
    "controlled comparison": (
        "The result was compared with another group, or with the same people or items "
        "handled without the AI, and chance did not decide which was which."
    ),
    "tested against a standard": (
        "The output was checked against a known answer, an expert panel, a published "
        "standard or other systems on the same material, and nobody was assigned to use it."
    ),
    "before and after": (
        "The same place or people were measured before and after the AI came in, "
        "with no group that went without it."
    ),
    "no comparison": "Figures or an account from use, with no measured comparison.",
    "no method given": (
        "The source says that it worked and gives neither a method nor figures."
    ),
}
LEVELS = ["very low", "low", "moderate", "high"]
START = {
    "randomized trial": 3,
    "controlled comparison": 1,
    "tested against a standard": 1,
    "before and after": 0,
    "no comparison": 0,
    "no method given": 0,
}
START_REASON = {
    "randomized trial": "Starts high because chance decided who used the AI.",
    "controlled comparison": "Starts low because chance did not decide who used the AI.",
    "tested against a standard": (
        "Starts low because the AI’s output was checked against a known answer outside real use."
    ),
    "before and after": (
        "Starts very low because nothing shows what would have happened without the AI."
    ),
    "no comparison": "Starts very low because no comparison was measured.",
    "no method given": "Starts very low because the source gives no method.",
}
# GRADE's reasons for moving a level, in plain words.
CHANGE_REASON = {
    "risk of bias": "the way the study was run",
    "inconsistency": "results that disagree",
    "indirectness": "a test that differed from real use",
    "imprecision": "the small size of the study",
    "publication bias": "the chance that only favourable results were published",
    "large effect": "the size of the effect",
    "dose-response": "an effect that grew with the dose",
    "opposing confounding": "other factors that would have hidden the gain",
}
# Kinds of source that can report a measurement, and kinds that only make a statement.
STUDY_KINDS = {
    "peer-reviewed study",
    "preprint",
    "report",
    "evaluation report",
    "assessment report",
    "audit report",
    "inquiry report",
    "regulatory document",
    "court document",
    "dataset",
}
STATEMENT_KINDS = {"press release", "registry label"}
NOT_SHOWN = {"intended", "unclear"}
COUNT_WORDS = {1: "one level", 2: "two levels"}


def load_designs(path: Path = DESIGNS_PATH) -> dict[str, dict]:
    """The editor's confirmed designs, by benefit."""
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))["designs"]


def settled_design(record) -> str | None:
    """The design that the benefit's own fields settle, without an editor."""
    supporting = [e for e in record.evidence if e.supports_benefit]
    kinds = {e.kind for e in supporting}
    if not supporting or kinds <= STATEMENT_KINDS:
        return "no method given"
    if not kinds & STUDY_KINDS:
        return "no comparison"
    comparator = record.comparator
    if comparator is None or comparator.basis == "assumed":
        return "no comparison"
    return None


def design_of(record, designs: dict[str, dict]) -> str | None:
    """The design that the benefit shows, or None while it awaits the editor."""
    if record.benefit_status in NOT_SHOWN:
        return None
    confirmed = designs.get(record.id)
    if confirmed:
        return confirmed["design"]
    return settled_design(record)


def certainty_of(record, designs: dict[str, dict]) -> dict:
    """The level, its reasons and the design behind it."""
    if record.benefit_status in NOT_SHOWN:
        # A benefit that is only intended, or whose status is unclear, stands at the lowest level.
        return {
            "level": "very low",
            "design": None,
            "reasons": ["Starts very low because the benefit is not shown to have happened."],
        }
    design = design_of(record, designs)
    if design is None:
        # A study stands behind the benefit and nobody has yet confirmed its design: the lowest level until then.
        return {
            "level": "very low",
            "design": None,
            "reasons": ["Starts very low because the design of the measurement is not yet confirmed."],
        }
    level = START[design]
    reasons = [START_REASON[design]]
    if record.benefit_status == "tested":
        level -= 1
        reasons.append("Lowered one level because the benefit has only been tested.")
    later = record.later.status if record.later else None
    if later in ("challenged", "reversed"):
        level -= 1
        reasons.append(f"Lowered one level because a later report {later} it.")
    for change in (designs.get(record.id) or {}).get("changes", []):
        steps = int(change["levels"])
        if not steps or change["domain"] not in CHANGE_REASON:
            continue
        level += steps
        direction = "Raised" if steps > 0 else "Lowered"
        reasons.append(
            f"{direction} {COUNT_WORDS.get(abs(steps), f'{abs(steps)} levels')} "
            f"for {CHANGE_REASON[change['domain']]}."
        )
    return {
        "level": LEVELS[min(len(LEVELS) - 1, max(0, level))],
        "design": design,
        "reasons": reasons,
    }
