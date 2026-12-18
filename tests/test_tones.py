"""The tones of a color: a light ground, a surface, a rule and a dark ink of one hue."""

import math

from aibd.front import load_outcome_taxonomy
from aibd.tones import contrast, from_oklch, luminance, oklch, tones


def _colors() -> list[str]:
    taxonomy = load_outcome_taxonomy()
    return [domain.color for domain in taxonomy.domains] + [
        unit.color for domain in taxonomy.domains for unit in domain.units
    ]


def test_the_ink_stands_out_from_the_ground_and_the_surface_of_every_color() -> None:
    colors = _colors()
    assert len(colors) == 75
    for color in colors:
        made = tones(color)
        assert set(made) == {"ground", "surface", "rule", "ink"}
        # WCAG 2.2, success criterion 1.4.6: 7 to 1 for text.
        assert contrast(made["ink"], made["ground"]) >= 7, color
        assert contrast(made["ink"], made["surface"]) >= 7, color
        assert luminance(made["ground"]) > luminance(made["surface"]) > luminance(made["rule"]) > luminance(made["ink"])
        assert luminance(made["ground"]) > 0.85, color


def test_the_tones_keep_the_hue_of_a_color() -> None:
    for color in _colors():
        _, chroma, hue = oklch(color)
        if chroma < 0.05:
            continue
        _, _, ink_hue = oklch(tones(color)["ink"])
        turn = abs(math.atan2(math.sin(hue - ink_hue), math.cos(hue - ink_hue)))
        assert turn < math.radians(12), color


def test_a_color_survives_the_way_to_oklch_and_back() -> None:
    for color in ("#ec4060", "#172554", "#f0bc24", "#000000", "#ffffff", "#6ec6ff"):
        assert from_oklch(*oklch(color)) == color


def test_the_tones_of_health() -> None:
    assert tones("#ec4060") == {
        "ground": "#fff0f1",
        "surface": "#ffd3d5",
        "rule": "#efa8ac",
        "ink": "#570c1c",
    }
