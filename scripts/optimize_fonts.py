# /// script
# requires-python = ">=3.13"
# dependencies = ["fonttools[woff]==4.67.0", "brotli==1.2.1"]
# ///
"""Split the original typefaces into complementary, on-demand webfont subsets.

Run with ``uv run scripts/optimize_fonts.py``. Original fonts and their licenses
remain intact. Outlines, hinting, variation axes, and layout features are kept.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import re
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "aibd/static"
FONTS = STATIC / "fonts"
OUTPUT = FONTS / "optimized"
RANGES = (
    (0x0000, 0x00FF),
    (0x0131, 0x0131),
    (0x0152, 0x0153),
    (0x02BB, 0x02BC),
    (0x02C6, 0x02C6),
    (0x02DA, 0x02DA),
    (0x02DC, 0x02DC),
    (0x0300, 0x036F),
    (0x2000, 0x206F),
    (0x20A0, 0x20CF),
    (0x2113, 0x2113),
    (0x2122, 0x2122),
    (0x2190, 0x2199),
    (0x2212, 0x2212),
    (0x2215, 0x2215),
    (0x2264, 0x2265),
    (0xFEFF, 0xFEFF),
    (0xFFFD, 0xFFFD),
)
LATIN = {cp for first, last in RANGES for cp in range(first, last + 1)}
FACES = (
    ("Newsreader", "AIBD Serif", "400 700", "normal"),
    ("Newsreader-Italic", "AIBD Serif", "400 700", "italic"),
    ("PublicSans", "AIBD Sans", "400 900", "normal"),
    ("PublicSans-Italic", "AIBD Sans", "400 900", "italic"),
    ("IBMPlexMono-Regular", "AIBD Mono", "400", "normal"),
    ("IBMPlexMono-Medium", "AIBD Mono", "500", "normal"),
)


def unicode_range(points: set[int]) -> str:
    spans: list[str] = []
    start = previous = -1
    for cp in sorted(points):
        if cp == previous + 1 and start >= 0:
            previous = cp
            continue
        if start >= 0:
            spans.append(
                f"U+{start:X}" if start == previous else f"U+{start:X}-{previous:X}"
            )
        start = previous = cp
    if start >= 0:
        spans.append(
            f"U+{start:X}" if start == previous else f"U+{start:X}-{previous:X}"
        )
    return ",".join(spans)


def build(check: bool = False) -> None:
    if not check:
        OUTPUT.mkdir(exist_ok=True)
    rules: list[str] = []
    for filename, family, weight, style in FACES:
        original = FONTS / f"{filename}.woff2"
        source = TTFont(original)
        source_points = set(source.getBestCmap())
        coverage: set[int] = set()
        for label, points in (
            ("Latin", source_points & LATIN),
            ("Extended", source_points - LATIN),
        ):
            if not points:
                continue
            font = TTFont(original, recalcTimestamp=False)
            options = subset.Options()
            options.layout_features = ["*"]
            options.recalc_timestamp = False
            options.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14, 16, 17, 25]
            subsetter = subset.Subsetter(options=options)
            subsetter.populate(unicodes=points)
            subsetter.subset(font)
            for cp, glyph in font.getBestCmap().items():
                original_glyph = source.getBestCmap()[cp]
                if font["hmtx"][glyph] != source["hmtx"][original_glyph]:
                    raise ValueError(f"Changed glyph spacing in {filename}: U+{cp:X}")
            if "fvar" in source:
                axes = lambda f: [
                    (a.axisTag, a.minValue, a.defaultValue, a.maxValue)
                    for a in f["fvar"].axes
                ]
                if axes(font) != axes(source):
                    raise ValueError(f"Changed variation axes in {filename}")
            # Modified font names avoid the original reserved font name.
            style_name = (
                "Medium"
                if weight == "500"
                else "Italic" if style == "italic" else "Regular"
            )
            face = family.replace(" ", "") + "-" + style_name
            identities = {
                1: family,
                3: face + "-" + label,
                4: face,
                6: face,
                16: family,
                25: family.replace(" ", ""),
            }
            for record in font["name"].names:
                if record.nameID in identities:
                    record.string = identities[record.nameID].encode(
                        record.getEncoding()
                    )
            data = io.BytesIO()
            font.flavor = "woff2"
            font.save(data)
            content = data.getvalue()
            name = f"{face}-{label}.woff2"
            target = OUTPUT / name
            if check:
                if not target.exists() or target.read_bytes() != content:
                    raise ValueError(f"Stale font subset: {target}")
            else:
                target.write_bytes(content)
            token = hashlib.sha256(content).hexdigest()[:10]
            rules.append(
                f'@font-face {{ font-family: "{family}"; '
                f'src: url("fonts/optimized/{name}?v={token}") format("woff2"); '
                f"font-weight: {weight}; font-style: {style}; font-display: swap; "
                f"unicode-range: {unicode_range(points)}; }}"
            )
            coverage |= set(font.getBestCmap())
            print(f"{name}: {len(content):,} bytes")
        if coverage != source_points:
            raise ValueError(f"Incomplete glyph coverage for {filename}")
    css_file = STATIC / "style.css"
    css = css_file.read_text()
    # Only the rules of these subsets are replaced, where they stand. Every other typeface keeps its rule.
    own = re.compile(
        r'(?:@font-face \{ font-family: "AIBD (?:Serif|Sans|Mono)"; src: url\("fonts/optimized/[^\n]*\n)+'
    )
    block = "\n".join(rules) + "\n"
    if len(own.findall(css)) > 1:
        raise ValueError("The subsets' font rules must stand in one block in style.css")
    if own.search(css):
        css = own.sub(lambda match: block, css, count=1)
    else:
        css = css.replace(":root {", block + "\n:root {", 1)
    if check:
        if css_file.read_text() != css:
            raise ValueError("Stale font CSS: rerun scripts/optimize_fonts.py")
    else:
        css_file.write_text(css)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    build(parser.parse_args().check)
