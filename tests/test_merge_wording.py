"""The key figure stays word for word with the description when a rewrite merges."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import merge_wording as merge  # noqa: E402


def test_a_range_in_the_key_figure_follows_the_description() -> None:
    raw = {"metric": "lowered pain scores by 30-33%", "account": "An account."}
    summary = merge.tidy("Dosing by the index lowered pain scores by 30-33%.")
    metric, fault = merge.settle_metric(raw, {}, summary)
    assert fault is None
    assert metric == "lowered pain scores by 30–33%"
    assert metric in summary


def test_an_apostrophe_cannot_part_the_key_figure_from_the_description() -> None:
    raw = {"metric": "an old figure of 5%", "account": "An account with 5%."}
    patch = {"metric": "cut drivers’ cruising time by 5%"}
    summary = merge.tidy("The app cut drivers’ cruising time by 5% on average.")
    metric, fault = merge.settle_metric(raw, patch, summary)
    assert fault is None
    assert metric == "cut drivers' cruising time by 5%"


def test_a_numeral_is_supported_by_the_same_number_as_a_word() -> None:
    raw = {
        "metric": "arrested two men the same afternoon",
        "account": "Police arrested two men the same afternoon.",
    }
    patch = {"metric": "arrested 2 men the same afternoon"}
    summary = merge.tidy(
        "Police intercepted the car and arrested 2 men the same afternoon."
    )
    metric, fault = merge.settle_metric(raw, patch, summary)
    assert fault is None
    assert metric == "arrested 2 men the same afternoon"


def test_a_new_number_in_the_key_figure_is_held() -> None:
    raw = {"metric": "arrested two men", "account": "Police arrested two men."}
    patch = {"metric": "arrested 3 men"}
    metric, fault = merge.settle_metric(raw, patch, "Police arrested 3 men.")
    assert metric is None
    assert fault == "the new key figure has a number that the entry lacks"


def test_a_key_figure_that_left_the_description_is_held() -> None:
    raw = {"metric": "saved 266,667 hours", "account": "An account."}
    metric, fault = merge.settle_metric(raw, {}, "The tool saved many hours.")
    assert metric is None
    assert fault is not None and "no longer word for word" in fault
