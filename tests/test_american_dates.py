"""Dates of record prose in the American order; quotations stay verbatim."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import american_dates as dates  # noqa: E402


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (
            "On 2 January 2015 the district began a controlled experiment.",
            "On January 2, 2015, the district began a controlled experiment.",
        ),
        (
            "The agency cleared the device on 26 January 2018.",
            "The agency cleared the device on January 26, 2018.",
        ),
        (
            "Levante-EMV (12 February 2026) says so.",
            "Levante-EMV (February 12, 2026) says so.",
        ),
        (
            "Trial at Copenhagen EMS, 1 September 2018 to 31 December 2019: the model ran.",
            "Trial at Copenhagen EMS, September 1, 2018, to December 31, 2019: the model ran.",
        ),
        (
            "Operation Sindoor, 7-10 May 2025",
            "Operation Sindoor, May 7–10, 2025",
        ),
        (
            "The visit took place from 9 to 11 February 2026.",
            "The visit took place from February 9 to 11, 2026.",
        ),
        (
            "Floods peaked on 21 October and receded.",
            "Floods peaked on October 21 and receded.",
        ),
        (
            "The rollout ran to 17th July 2026 in full.",
            "The rollout ran to July 17, 2026, in full.",
        ),
        (
            "The 5 November 2026 raid followed.",
            "The November 5, 2026, raid followed.",
        ),
        (
            "By 1 January 2025, 690 headquarters had it.",
            "By January 1, 2025, 690 headquarters had it.",
        ),
        (
            "On Tuesday 29 June the rescue service found him.",
            "On Tuesday, June 29, the rescue service found him.",
        ),
        (
            "On Friday 31 July 2026 the minister spoke, as of Monday 4 October.",
            "On Friday, July 31, 2026, the minister spoke, as of Monday, October 4.",
        ),
        (
            "Between 2 January and 31 March 2015 the district ran it.",
            "Between January 2 and March 31, 2015, the district ran it.",
        ),
        (
            "Vans returned on 8, 9 and 10 September 2026, with 16 alerts.",
            "Vans returned on September 8, 9, and 10, 2026, with 16 alerts.",
        ),
        (
            "The court ruled on 22 January 2019—a year later.",
            "The court ruled on January 22, 2019—a year later.",
        ),
    ],
)
def test_a_date_takes_the_american_order(before: str, after: str) -> None:
    assert dates.convert(before) == after


@pytest.mark.parametrize(
    "text",
    [
        "The model went live in March 2015.",
        "On November 5, 2026, police arrested a man.",
        "In 2024 May was the wettest month.",
        "It scored 12 of 30 points in May.",
    ],
)
def test_other_text_stays_as_it_is(text: str) -> None:
    assert dates.convert(text) == text


def test_a_quotation_stays_verbatim() -> None:
    text = "The firm wrote “we began on 5 May 2020” in a post of 6 May 2020."
    assert (
        dates.convert(text)
        == "The firm wrote “we began on 5 May 2020” in a post of May 6, 2020."
    )
    single = "The paper says it 'opened on 3 March 2021' (4 March 2021)."
    assert dates.convert(single) == (
        "The paper says it 'opened on 3 March 2021' (March 4, 2021)."
    )


def test_a_second_pass_changes_nothing() -> None:
    once = dates.convert("From 1 June 2020 to 3 July 2021 the 5 May 2022 rule held.")
    assert dates.convert(once) == once


def test_only_the_databases_own_prose_is_converted() -> None:
    record = {
        "id": "AIBD-0000",
        "account": "On 2 January 2015 the trial began.",
        "summary": "A trial began.",
        "evidence": [
            {"citation": "Pain, 5 September 2024.", "quote": "on 5 September 2024"}
        ],
        "brief_notes": ["IEEE Spectrum, 6 February 2018."],
        "revisions": [{"date": "2026-11-01", "change": "Dated to 31 March 2015."}],
        "later": {"note": "Reported on 30 March 2025.", "quote": "on 30 March 2025"},
        "paired_incident": {
            "title": "Fines of 10 May 2024",
            "basis": "On 10 May 2024.",
        },
        "size": {
            "duration": {"fact": "Until 21 October 2024.", "quote": "21 October 2024"}
        },
    }
    dates.convert_record(record)
    assert record["account"] == "On January 2, 2015, the trial began."
    assert record["later"] == {
        "note": "Reported on March 30, 2025.",
        "quote": "on 30 March 2025",
    }
    assert record["paired_incident"] == {
        "title": "Fines of 10 May 2024",
        "basis": "On May 10, 2024.",
    }
    assert record["size"]["duration"] == {
        "fact": "Until October 21, 2024.",
        "quote": "21 October 2024",
    }
    assert record["evidence"][0]["citation"] == "Pain, 5 September 2024."
    assert record["brief_notes"] == ["IEEE Spectrum, 6 February 2018."]
    assert record["revisions"][0]["change"] == "Dated to 31 March 2015."


def test_a_profile_takes_the_new_text_into_its_copies() -> None:
    before = {"later": {"note": "Reported on 30 March 2025."}, "account": "Old."}
    after = {"later": {"note": "Reported on March 30, 2025."}, "account": "Old."}
    profile = {
        "fields": {
            "follow_up[]": {
                "review_state": "reviewed",
                "value": {
                    "kind": "record_fields",
                    "fields": {"later": {"note": "Reported on 30 March 2025."}},
                },
                "display": {"answer": "Reported on 30 March 2025."},
            },
            "other": {
                "review_state": "reviewed",
                "value": {"kind": "record_fields", "fields": {"account": "Older."}},
            },
        }
    }
    dates.sync_profile(profile, before, after)
    follow_up = profile["fields"]["follow_up[]"]
    assert follow_up["value"]["fields"] == {
        "later": {"note": "Reported on March 30, 2025."}
    }
    assert follow_up["display"] == {"answer": "Reported on March 30, 2025."}
    assert follow_up["review_state"] == "reviewed"
    # A copy that already differed from the record is not touched.
    assert profile["fields"]["other"]["value"]["fields"] == {"account": "Older."}
    assert dates.reviewed(profile) == 2


def test_a_key_figure_must_stay_word_for_word() -> None:
    kept = {"summary": "Paid by October 15, 2021.", "metric": "by October 15, 2021"}
    lost = {"summary": "Paid by October 15, 2021.", "metric": "by 15 October 2021"}
    assert dates.fits(kept)
    assert not dates.fits(lost)
