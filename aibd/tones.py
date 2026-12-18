"""The tones of a domain's or a unit's color: a light ground, a surface, a rule and a dark ink of one hue.

A page that shows one domain takes that domain's color in light versions, and its text takes a dark
version of the same hue. The tones are made in OKLCH, where a step in lightness looks like the same
step in every hue, and each is brought back into the colors that a screen can show. The ink stands
at 7 to 1 or more against the ground and the surface (WCAG 2.2, success criterion 1.4.6).
"""

from __future__ import annotations

import math

# The lightness and the share of the color's own chroma that each tone takes.
GROUND = (0.968, 0.20, 0.032)
SURFACE = (0.905, 0.48, 0.078)
RULE = (0.80, 0.50, 0.085)
INK = (0.30, 0.90, 0.105)
# The least contrast of the ink against the ground and the surface.
CONTRAST = 7.0


def _linear(level: float) -> float:
    return level / 12.92 if level <= 0.04045 else ((level + 0.055) / 1.055) ** 2.4


def _gamma(level: float) -> float:
    return 12.92 * level if level <= 0.0031308 else 1.055 * level ** (1 / 2.4) - 0.055


def _rgb(color: str) -> tuple[float, float, float]:
    return tuple(_linear(int(color[at : at + 2], 16) / 255) for at in (1, 3, 5))


def oklch(color: str) -> tuple[float, float, float]:
    """Lightness, chroma and hue (in radians) of a color written as #rrggbb."""
    r, g, b = _rgb(color)
    long = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    medium = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    short = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    lightness = 0.2104542553 * long + 0.7936177850 * medium - 0.0040720468 * short
    a = 1.9779984951 * long - 2.4285922050 * medium + 0.4505937099 * short
    b2 = 0.0259040371 * long + 0.7827717662 * medium - 0.8086757660 * short
    return lightness, math.hypot(a, b2), math.atan2(b2, a)


def _linear_rgb(
    lightness: float, chroma: float, hue: float
) -> tuple[float, float, float]:
    a, b = chroma * math.cos(hue), chroma * math.sin(hue)
    long = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    medium = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (
        4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short,
        -1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short,
        -0.0041960863 * long - 0.7034186147 * medium + 1.7076147010 * short,
    )


def from_oklch(lightness: float, chroma: float, hue: float) -> str:
    """The color as #rrggbb. A chroma that no screen can show is lowered until one can."""
    low, high = 0.0, chroma
    for _ in range(24):
        if all(
            -0.0005 <= level <= 1.0005 for level in _linear_rgb(lightness, high, hue)
        ):
            break
        middle = (low + high) / 2
        if all(
            -0.0005 <= level <= 1.0005 for level in _linear_rgb(lightness, middle, hue)
        ):
            low = middle
        else:
            high = middle
        if high - low < 0.0005:
            high = low
    levels = [min(1.0, max(0.0, level)) for level in _linear_rgb(lightness, high, hue)]
    return "#" + "".join(f"{round(255 * _gamma(level)):02x}" for level in levels)


def luminance(color: str) -> float:
    r, g, b = _rgb(color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one: str, other: str) -> float:
    """The contrast ratio of two colors as WCAG 2.2 defines it."""
    light, dark = sorted((luminance(one), luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def tones(color: str) -> dict[str, str]:
    """The ground, the surface, the rule and the ink of one color."""
    _, chroma, hue = oklch(color)
    made = {
        name: from_oklch(lightness, min(chroma * share, most), hue)
        for name, (lightness, share, most) in (
            ("ground", GROUND),
            ("surface", SURFACE),
            ("rule", RULE),
        )
    }
    lightness, share, most = INK
    ink = from_oklch(lightness, min(chroma * share, most), hue)
    while (
        lightness > 0.1
        and min(contrast(ink, made["ground"]), contrast(ink, made["surface"]))
        < CONTRAST
    ):
        lightness -= 0.01
        ink = from_oklch(lightness, min(chroma * share, most), hue)
    made["ink"] = ink
    return made
