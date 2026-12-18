"""The guards for a benefit's headline and description (docs/procedures/wording.md)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import wording_guards as guards  # noqa: E402

KNOWN = guards.load_known()
ENTRY = (
    "Aparecida de Goiânia, in Goiás, Brazil, runs video monitoring with artificial "
    "intelligence under the state's IA Contra o Crime program. The city said that on "
    "2026-11-05 a camera identified a man with an open arrest warrant. Nerima Ward cut "
    "asset investigations from about 30 minutes to about 3 minutes, and three people "
    "were arrested."
)


def test_peters_model_headline_passes() -> None:
    headline = (
        "A Tokyo ward’s AI cuts asset searches on tax debtors from 30 minutes to 3"
    )
    faults, _ = guards.headline_verdict(headline, ENTRY, KNOWN)
    assert faults == []


def test_ai_must_come_in_the_first_half() -> None:
    late = "A Brazilian city arrests a fugitive within an hour of an AI camera alert"
    faults, _ = guards.headline_verdict(late, ENTRY, KNOWN)
    assert any("after the middle" in f for f in faults)
    none = "A Brazilian city arrests a fugitive within an hour of a camera alert"
    faults, _ = guards.headline_verdict(none, ENTRY, KNOWN)
    assert any("no “AI”" in f for f in faults)
    faults, checks = guards.headline_verdict(
        none, ENTRY, KNOWN, note="No source calls it AI.", grounds=False
    )
    assert not any("no “AI”" in f for f in faults)
    assert any("no “AI”" in c for c in checks)
    faults, _ = guards.headline_verdict(
        none, ENTRY, KNOWN, note="No source calls it AI.", grounds=True
    )
    assert any("gives a ground" in f for f in faults)


def test_the_two_grounds_for_ai() -> None:
    assert guards.ai_grounds(
        {"learns_from_data": {"value": "shown"}, "summary": "A watch."}
    )
    assert guards.ai_grounds(
        {"summary": "Reports call the system artificial intelligence."}
    )
    assert not guards.ai_grounds(
        {
            "learns_from_data": {"value": "not shown"},
            "summary": "An adaptive math program.",
        }
    )


def test_an_unknown_name_in_a_headline_is_a_fault() -> None:
    old = "IA Contra o Crime alert leads to a fugitive’s arrest in an hour"
    faults, _ = guards.headline_verdict(old, ENTRY, KNOWN)
    assert any("Contra" in f for f in faults)
    known = "An AI camera alert in Brazil leads to a fugitive’s arrest within an hour"
    faults, _ = guards.headline_verdict(known, ENTRY, KNOWN)
    assert faults == []


def test_the_headlines_form() -> None:
    for bad in (
        "A city’s AI camera alert leads to an arrest.",
        "AI alert: a city arrests a fugitive",
        "A city’s *AI* camera alert leads to an arrest",
        "A city’s AI camera alert (in Brazil) leads to an arrest",
    ):
        faults, _ = guards.headline_verdict(bad, ENTRY, KNOWN)
        assert faults, bad
    faults, checks = guards.headline_verdict(
        "An AI call taker answers 5,000 calls a month", ENTRY + " 5,000", KNOWN
    )
    assert faults == []
    assert not any("comma" in c for c in checks)


def test_a_figure_must_come_from_the_entry() -> None:
    assert guards.unsupported_numbers("3 arrests in 30 minutes", ENTRY) == []
    assert guards.unsupported_numbers("on November 5, 2026", ENTRY) == []
    assert guards.unsupported_numbers("7 arrests", ENTRY) == ["7"]


def test_a_name_in_a_description_must_come_from_the_entry_or_the_known_list() -> None:
    good = (
        "The Brazilian city of Aparecida de Goiânia says that its municipal guard arrested "
        "a man on November 5, 2026, after an alert from the camera system that the state of "
        "Goiás calls IA Contra o Crime (“AI Against Crime”)."
    )
    faults, _ = guards.summary_verdict(good, ENTRY, KNOWN)
    assert faults == []
    invented = good.replace("the state of Goiás", "Governor Caiado")
    faults, _ = guards.summary_verdict(invented, ENTRY, KNOWN)
    assert any("Caiado" in f for f in faults)


def test_a_date_in_another_order_is_a_fault() -> None:
    faults, _ = guards.summary_verdict(
        "The city said so on 5 November 2026.", ENTRY, KNOWN
    )
    assert any("American" in f for f in faults)


def test_the_prose_candidates() -> None:
    found = guards.prose_checks(
        "Aparecida de Goiânia, a city in Brazil, says it arrested a man."
    )
    assert any("comma and its explanation" in c for c in found)
    assert any("without “that”" in c for c in found)
    assert any("semicolon" in c for c in guards.prose_checks("It rained; it stopped."))
    assert any(
        "British" in c for c in guards.prose_checks("The programme was organised.")
    )
    assert guards.prose_checks("The city says that its guard arrested a man.") == []


def test_repeated_openings_in_a_batch() -> None:
    batch = [
        {"id": f"AIBD-000{i}", "headline": "A Brazilian city’s AI does a thing"}
        for i in range(5)
    ]
    assert guards.repeated_openings(batch)
    assert guards.repeated_openings(batch[:2]) == []
