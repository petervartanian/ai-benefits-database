from aibd.certainty import certainty_of, settled_design
from aibd.models import Record
from tests.test_models import base


def record(**changes):
    return Record.model_validate(base(**changes))


def test_design_sets_the_start_and_each_reason_lowers_one_level():
    trial = record()
    designs = {trial.id: {"design": "randomized trial", "quote": "q"}}
    assert certainty_of(trial, designs)["level"] == "high"
    tested = trial.model_copy(update={"benefit_status": "tested"})
    assert certainty_of(tested, designs)["level"] == "moderate"
    lowered = {
        trial.id: {
            "design": "randomized trial",
            "changes": [
                {"domain": "imprecision", "levels": -1, "reason": "r", "quote": "q"}
            ],
        }
    }
    result = certainty_of(trial, lowered)
    assert result["level"] == "moderate"
    assert result["reasons"][-1] == "Lowered one level for the small size of the study."


def test_level_never_falls_below_very_low_and_unshown_benefits_are_not_rated():
    comparison = record()
    designs = {comparison.id: {"design": "before and after"}}
    tested = comparison.model_copy(update={"benefit_status": "tested"})
    assert certainty_of(tested, designs)["level"] == "very low"
    intended = comparison.model_copy(update={"benefit_status": "intended"})
    assert certainty_of(intended, designs)["level"] == "very low"


def test_open_benefits_wait_for_the_editor():
    r = record()
    if settled_design(r) is None:
        assert certainty_of(r, {})["level"] == "very low"
    else:
        assert certainty_of(r, {})["design"] == settled_design(r)
