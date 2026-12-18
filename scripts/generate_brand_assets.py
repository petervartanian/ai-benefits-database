# /// script
# requires-python = ">=3.13"
# dependencies = ["pillow==12.3.0", "resvg-py==0.5.0"]
# ///
"""Generate the wordmark, the icons and the link preview of the AIBD.

Run ``uv run scripts/generate_brand_assets.py`` to regenerate the checked-in
assets, or append ``--check`` to verify them.

The wordmark is the four words of the name around a thick plus. The plus's
level bar runs the full width of the words and its upright bar their full
height, and the place where the bars would cross stays empty. The mark is
black. Black leans toward neither of the page's two pillars: it has no hue, as
the color patches on the left have, and it is no step of the gray scale on the
right. Every word stands
the same distance from the upright bar, both words on a side take the width of
the longer one, and all four share one capital height. The words' letters are
outlines (scripts/brand/wordmark-letters.json) of the heavier cut of each
word's typeface: Didot Bold, Optima Bold Italic, Futura Medium and IBM Plex
Mono SemiBold. scripts/brand/extract_wordmark_letters.py takes them from the
font files, so rendering needs no fonts or browser. The icons are the plus
alone, and the link preview is the wordmark between the page's two pillars. The
cornucopia belongs to Fruition and stands at the foot of each page.
"""

from __future__ import annotations

import argparse
import copy
import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image
from resvg_py import svg_to_bytes

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "aibd" / "static"
LETTERS = json.loads((ROOT / "scripts" / "brand" / "wordmark-letters.json").read_text())
SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)

# The default tones are those of the two pillars (aibd/static/calibration-border.svg). On the left
# stand the chromatic patches of the KODAK Color Control Patches: blue, cyan, green, yellow, red and
# magenta. On the right stands the KODAK Gray Scale: twenty neutral steps, 0.10 apart in density,
# from 0.05 to 1.95 (Kodak Publication Q-13). A gray here has equal red, green and blue.
CHROMATIC = ("#4b416d", "#00a4c5", "#387b43", "#ffcc27", "#df2826", "#ce3154")
GRAY_STEPS = ("A", "1", "2", "3", "4", "5", "6", "M", "8", "9", "10", "11", "12", "13", "14", "15", "B", "17", "18", "19")


def gray(step: str) -> str:
    """The neutral gray of one step of the scale: its reflectance is ten to the power of minus its density."""
    reflectance = 10 ** -(0.05 + 0.10 * GRAY_STEPS.index(step))
    value = 12.92 * reflectance if reflectance <= 0.0031308 else 1.055 * reflectance ** (1 / 2.4) - 0.055
    return "#" + f"{round(255 * value):02x}" * 3


# The three-color patch of the card: cyan, magenta and yellow printed over one another in equal values.
THREE_COLOR = "#51332b"
# The wordmark and the icons carry a medley: the six hues of the card, muted and darkened, in turn with six
# grays, so that it leans toward neither pillar. It runs from left to right. Text on the site is black.
MEDLEY = ('#4a4466', '#2e2e2e', '#2c6474', '#454545', '#3a6642', '#5a5a5a', '#6e5d1c', '#383838', '#8a3a36', '#4f4f4f', '#84405a', '#626262')


def medley(x0: float, x1: float) -> str:
    """The medley as a run from left to right, for a drawing that spans x0 to x1."""
    stops = "".join(
        f'<stop offset="{n(100 * index / (len(MEDLEY) - 1))}%" stop-color="{tone}"/>' for index, tone in enumerate(MEDLEY)
    )
    return f'<defs><linearGradient id="medley" gradientUnits="userSpaceOnUse" x1="{n(x0)}" x2="{n(x1)}" y1="0" y2="0">{stops}</linearGradient></defs>'
# The left pillar is the nine patches in the card's own order. After the six chromatic ones come white (the
# bare stock), the three-color patch (cyan, magenta and yellow together) and the single-color black. White
# and black are neutral, and they take the first and the last step of the gray scale.
PATCHES = (*CHROMATIC, gray("A"), THREE_COLOR, gray("19"))


NAME = "Artificial Intelligence Benefits Database"
# The words' own measures in the units of their outlines: the baseline of each word, its capital
# height (measured on the H of its cut) and how far its tallest letter rises above the baseline.
BASELINE = {"Artificial": 0.0, "Benefits": 66.0, "Intelligence": 0.0, "Database": 66.0}
CAPITAL = {name: data["capital"] for name, data in LETTERS.items()}
RISE = {name: BASELINE[name] - min(letter["y0"] for letter in data["letters"]) for name, data in LETTERS.items()}
DROP = {name: max(letter["y1"] for letter in data["letters"]) - BASELINE[name] for name, data in LETTERS.items()}
# The lockup, in the same units. The masthead shows one unit as 288/459 px.
BAR = 16.0  # the thickness of both bars, and so the side of the empty crossing
SIDE = 14.0  # from the upright bar to the words beside it
ABOVE = 16.0  # from the top words' baseline to the level bar: the g's tail clears it
BELOW = 12.0  # from the level bar to the capitals of the bottom words
HEIGHT = 35.6  # the capital height that all four words share


def n(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".")


def svg_document(width: float, height: float, title: str, body: str) -> str:
    return (
        f'<svg xmlns="{SVG}" width="{n(width)}" height="{n(height)}" '
        f'viewBox="0 0 {n(width)} {n(height)}" role="img" aria-labelledby="title">\n'
        f'<title id="title">{title}</title>\n{body}\n</svg>\n'
    )


def word_width(name: str) -> float:
    letters = LETTERS[name]["letters"]
    return (letters[-1]["x1"] - letters[0]["x0"]) * HEIGHT / CAPITAL[name]


def word(name: str, edge: float, side: str, baseline: float, width: float) -> str:
    """One word, its letters spaced out to `width`. On the left it ends at `edge`, on the right it begins there."""
    data = LETTERS[name]
    letters = data["letters"]
    size = HEIGHT / CAPITAL[name]
    natural = word_width(name)
    track = max(0.0, (width - natural) / (len(letters) - 1))
    left = edge - width if side == "left" else edge
    first = (letters[0]["x0"] + data["dx"]) * size
    lift = baseline - (BASELINE[name] + data["dy"]) * size
    parts = []
    for index, letter in enumerate(letters):
        tx, key = left + index * track - first, f"m-{name.lower()}-{index}"
        # Each letter is drawn in its own scale. Its run of the medley is the wordmark's one run, carried
        # into that scale, so that the letters are filled outlines and stay sharp.
        parts.append(
            f'<linearGradient id="{key}" href="#medley" gradientTransform="translate({n(-data["dx"])} {n(-data["dy"])}) '
            f'scale({1 / size:.6f}) translate({n(-tx)} {n(-lift)})"/>'
            f'<path fill="url(#{key})" transform="translate({n(tx)} {n(lift)}) scale({n(size)}) '
            f'translate({n(data["dx"])} {n(data["dy"])})" d="{"".join(letter["contours"])}"/>'
        )
    return "".join(parts)


def lockup() -> dict:
    """The wordmark's drawing with its top left corner at 0 0, and its measures in units."""
    half = BAR / 2
    left_width = max(word_width("Artificial"), word_width("Benefits"))
    right_width = max(word_width("Intelligence"), word_width("Database"))
    x0 = -half - SIDE - left_width
    x1 = half + SIDE + right_width
    top_base = -half - ABOVE
    bottom_base = half + BELOW + HEIGHT
    # The upright bar rises as far as the tallest letter of the top row.
    y0 = top_base - max(RISE[name] * HEIGHT / CAPITAL[name] for name in ("Artificial", "Intelligence"))
    # Round letters dip a hair below their baseline, and the bar ends where they do.
    y1 = bottom_base + max(DROP[name] * HEIGHT / CAPITAL[name] for name in ("Benefits", "Database"))
    left_words = word("Artificial", -half - SIDE, "left", top_base, left_width) + word(
        "Benefits", -half - SIDE, "left", bottom_base, left_width
    )
    right_words = word("Intelligence", half + SIDE, "right", top_base, right_width) + word(
        "Database", half + SIDE, "right", bottom_base, right_width
    )
    bars = (
        f'<rect x="{n(x0)}" y="{n(-half)}" width="{n(-half - x0)}" height="{n(BAR)}"/>'
        f'<rect x="{n(half)}" y="{n(-half)}" width="{n(x1 - half)}" height="{n(BAR)}"/>'
        f'<rect x="{n(-half)}" y="{n(y0)}" width="{n(BAR)}" height="{n(-half - y0)}"/>'
        f'<rect x="{n(-half)}" y="{n(half)}" width="{n(BAR)}" height="{n(y1 - half)}"/>'
    )
    body = (
        f'{medley(x0, x1)}<g transform="translate({n(-x0)} {n(-y0)})" fill="url(#medley)">'
        f"{left_words}{right_words}{bars}</g>"
    )
    return {"width": x1 - x0, "height": y1 - y0, "cross_x": -x0, "cross_y": -y0, "body": body}


def wordmark_svg() -> str:
    mark = lockup()
    return svg_document(mark["width"], mark["height"], NAME, mark["body"])


def plus(size: float, bar: float, inset: float, color: str) -> str:
    """The plus alone in a square of `size`: four arms around the empty crossing."""
    half, mid = bar / 2, size / 2
    arm = mid - half - inset
    return (
        f'<g fill="{color}">'
        f'<rect x="{n(inset)}" y="{n(mid - half)}" width="{n(arm)}" height="{n(bar)}"/>'
        f'<rect x="{n(mid + half)}" y="{n(mid - half)}" width="{n(arm)}" height="{n(bar)}"/>'
        f'<rect x="{n(mid - half)}" y="{n(inset)}" width="{n(bar)}" height="{n(arm)}"/>'
        f'<rect x="{n(mid - half)}" y="{n(mid + half)}" width="{n(bar)}" height="{n(arm)}"/>'
        "</g>"
    )


def icon_svg(*, maskable: bool = False, small: bool = False, monochrome: bool = False) -> str:
    """The site's icon. Small sizes take heavier bars; a maskable icon keeps to the middle of its square."""
    body = [] if monochrome else ['<rect width="128" height="128" fill="#ffffff"/>', medley(8, 120)]
    color = "#000000" if monochrome else "url(#medley)"
    if maskable:
        body.append(f'<g transform="translate(26 26) scale(.59375)">{plus(128, 28, 8, color)}</g>')
    elif small:
        body.append(plus(128, 34, 10, color))
    else:
        body.append(plus(128, 28, 14, color))
    return svg_document(128, 128, "AIBD", "\n".join(body))


def pillars_svg() -> str:
    """The page's two pillars in one drawing: the color patches in the left half, the gray scale in the right."""
    rows = [
        f'<svg xmlns="{SVG}" viewBox="0 0 40 900" preserveAspectRatio="none" shape-rendering="crispEdges">',
        "<title>Color and grayscale calibration border</title>",
    ]
    patch = 900 // len(PATCHES)
    rows += [f'<path fill="{color}" d="M0 {index * patch}h20v{patch}H0z"/>' for index, color in enumerate(PATCHES)]
    step = 900 // len(GRAY_STEPS)
    rows += [f'<path fill="{gray(name)}" d="M20 {index * step}h20v{step}H20z"/>' for index, name in enumerate(GRAY_STEPS)]
    return "\n".join(rows) + "\n</svg>\n"


def calibration_bands() -> str:
    root = ET.fromstring(pillars_svg())
    result = []
    for side, x in (("left", 32), ("right", 1136)):
        band = copy.deepcopy(root)
        band.set("x", str(x))
        band.set("y", "32")
        band.set("width", "32")
        band.set("height", "566")
        band.set("viewBox", "0 0 20 900" if side == "left" else "20 0 20 900")
        result.append(ET.tostring(band, encoding="unicode"))
    return "\n".join(result)


def sharing_svg() -> str:
    """The picture that a link to the site shows in a message: the wordmark between the two pillars."""
    mark = lockup()
    width = 860
    scale = width / mark["width"]
    x, y = (1200 - width) / 2, (630 - mark["height"] * scale) / 2
    body = [
        '<rect width="1200" height="630" fill="#ffffff"/>',
        calibration_bands(),
        f'<g transform="translate({n(x)} {n(y)}) scale({n(scale)})">{mark["body"]}</g>',
    ]
    return svg_document(1200, 630, NAME, "\n".join(body))


def png(svg: str, width: int, height: int | None = None) -> bytes:
    # Rasterize at 4x resolution so that small icons retain smooth edges.
    height = height if height is not None else width
    raw = svg_to_bytes(
        svg_string=svg, width=width * 4, height=height * 4, skip_system_fonts=True
    )
    with Image.open(io.BytesIO(raw)) as image:
        image = image.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        image.save(out, format="PNG", optimize=True)
        return out.getvalue()


def generate() -> dict[str, bytes]:
    mark = lockup()
    wordmark = wordmark_svg()
    share = sharing_svg()
    icon = icon_svg()
    small_icon = icon_svg(small=True)
    logo_width = 944
    outputs = {
        "calibration-border.svg": pillars_svg().encode(),
        "wordmark.svg": wordmark.encode(),
        "share.svg": share.encode(),
        "share.png": png(share, 1200, 630),
        "favicon.svg": small_icon.encode(),
        "favicon-16.png": png(small_icon, 16),
        "favicon-32.png": png(small_icon, 32),
        "apple-touch-icon.png": png(icon, 180),
        "icon-192.png": png(icon, 192),
        "icon-512.png": png(icon, 512),
        "icon-maskable-512.png": png(icon_svg(maskable=True), 512),
        "safari-pinned-tab.svg": icon_svg(small=True, monochrome=True).encode(),
        "logo.png": png(wordmark, logo_width, round(logo_width * mark["height"] / mark["width"])),
    }
    # Use separately rendered 16px and 32px images in the ICO container.
    images = [
        Image.open(io.BytesIO(outputs[f"favicon-{size}.png"])) for size in (16, 32)
    ]
    images.append(Image.open(io.BytesIO(png(small_icon, 48))))
    ico = io.BytesIO()
    images[-1].save(
        ico,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48)],
        append_images=images[:-1],
    )
    outputs["favicon.ico"] = ico.getvalue()
    return outputs


def page_measures(mark: dict) -> list[str]:
    """The places where the pages repeat the wordmark's measures and no longer agree with the drawing."""
    width, height = f"{mark['width']:.2f}", f"{mark['height']:.2f}"
    styles = (STATIC / "style.css").read_text()
    masthead = (ROOT / "aibd" / "templates" / "_dataset_nav.html").read_text()
    expected = [
        (styles, f"--wordmark-width: calc(var(--wm-unit) * {width})", 1, "style.css: --wordmark-width"),
        (styles, f"width: calc(var(--wm-unit) * {width}); height: calc(var(--wm-unit) * {height})", 1, "style.css: .wordmark-full"),
        (styles, f"calc((100vw - 96px) / {width})", 2, "style.css: the phone's --wm-unit"),
        (masthead, f'width="{round(mark["width"])}" height="{round(mark["height"])}"', 1, "_dataset_nav.html: the image's width and height"),
    ]
    return [label for text, piece, count, label in expected if text.count(piece) != count]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the checked-in assets")
    args = parser.parse_args()
    outputs = generate()
    mark = lockup()
    print(
        f"wordmark: {mark['width']:.2f} by {mark['height']:.2f} units; "
        f"the bars cross at {mark['cross_x']:.2f}, {mark['cross_y']:.2f}"
    )
    stale = [name for name, data in outputs.items() if not (STATIC / name).is_file() or (STATIC / name).read_bytes() != data]
    adrift = page_measures(mark)
    if args.check:
        if stale:
            raise SystemExit("stale brand assets: " + ", ".join(sorted(stale)))
        if adrift:
            raise SystemExit("the pages carry other measures than the wordmark: " + "; ".join(adrift))
        print("brand assets are current")
        return
    for name in stale:
        (STATIC / name).write_bytes(outputs[name])
    print("wrote", ", ".join(sorted(stale)) or "nothing: all current")
    if adrift:
        print("update the wordmark's measures in: " + "; ".join(adrift))


if __name__ == "__main__":
    main()
