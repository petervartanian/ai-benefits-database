# /// script
# requires-python = ">=3.13"
# dependencies = ["fonttools[woff]==4.68.0", "uharfbuzz==0.57.0"]
# ///
"""Take the outlines of the wordmark's four words from the font files.

The wordmark sets each word in the heavier cut of its own typeface:

    Artificial    Didot Bold              macOS, Supplemental/Didot.ttc, face 2
    Benefits      Optima Bold Italic      macOS, Optima.ttc, face 3, without its fi ligature
    Intelligence  Futura Medium           macOS, Supplemental/Futura.ttc, face 0
    Database      IBM Plex Mono SemiBold  IBMPlexMono-SemiBold.ttf (SIL Open Font License)

Futura's next cut, Bold, is 72 percent thicker than Medium and a fifth wider.
Medium beside IBM Plex Mono agrees with it in width within one unit, so
neither word on the right needs spacing out, and Medium stays.

Each word is shaped as a typesetter would set it, with the ligatures and
kerning of the font's own tables, at 48 units to the em. The y axis runs
down, and the baseline lies at 0 for the top words and at 66 for the bottom
words. The capital height of each cut is measured on its H, whose top and
foot are flat.

Run on a Mac:

    uv run scripts/brand/extract_wordmark_letters.py PATH/IBMPlexMono-SemiBold.ttf

It rewrites scripts/brand/wordmark-letters.json. Then run
scripts/generate_brand_assets.py, which draws every brand file from it.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTCollection, TTFont

OUT = Path(__file__).resolve().parent / "wordmark-letters.json"
SYSTEM = Path("/System/Library/Fonts")
BASELINE = {"Artificial": 0.0, "Benefits": 66.0, "Intelligence": 0.0, "Database": 66.0}
SIZE = 48.0


def number(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".")


def shape(word: str, path: Path, face_index: int, features: dict[str, bool]) -> dict:
    """One word's glyphs, each with its box and its outline in the word's own coordinates."""
    if path.suffix.lower() == ".ttc":
        font = TTCollection(str(path)).fonts[face_index]
    else:
        font = TTFont(str(path))
    face = hb.Face(path.read_bytes(), face_index)
    shaper = hb.Font(face)
    shaper.scale = (face.upem, face.upem)
    buffer = hb.Buffer()
    buffer.add_str(word)
    buffer.guess_segment_properties()
    hb.shape(shaper, buffer, features)
    glyphs = font.getGlyphSet()
    order = font.getGlyphOrder()
    scale = SIZE / face.upem
    base = BASELINE[word]
    pen_x = 0.0
    letters = []
    for info, position in zip(buffer.glyph_infos, buffer.glyph_positions):
        name = order[info.codepoint]
        x, y = pen_x + position.x_offset, position.y_offset
        box = BoundsPen(glyphs)
        glyphs[name].draw(box)
        if box.bounds is not None:
            outline = SVGPathPen(glyphs, ntos=number)
            glyphs[name].draw(TransformPen(outline, (scale, 0, 0, -scale, x * scale, base - y * scale)))
            x0, y0, x1, y1 = box.bounds
            letters.append(
                {
                    "glyph": name,
                    "x0": round((x + x0) * scale, 3),
                    "x1": round((x + x1) * scale, 3),
                    "y0": round(base - (y + y1) * scale, 3),
                    "y1": round(base - (y + y0) * scale, 3),
                    "contours": [outline.getCommands()],
                }
            )
        pen_x += position.x_advance
    flat = BoundsPen(glyphs)
    glyphs[font.getBestCmap()[ord("H")]].draw(flat)
    capital = round((flat.bounds[3] - flat.bounds[1]) * scale, 3)
    return {"font": font["name"].getDebugName(4), "capital": capital, "dx": 0, "dy": 0, "letters": letters}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plex_mono_semibold", type=Path, help="IBMPlexMono-SemiBold.ttf")
    args = parser.parse_args()
    plan = {
        "Artificial": (SYSTEM / "Supplemental" / "Didot.ttc", 2, {}),
        "Benefits": (SYSTEM / "Optima.ttc", 3, {"liga": False}),
        "Intelligence": (SYSTEM / "Supplemental" / "Futura.ttc", 0, {}),
        "Database": (args.plex_mono_semibold, 0, {}),
    }
    words = {word: shape(word, *entry) for word, entry in plan.items()}
    OUT.write_text(json.dumps(words, indent=1) + "\n")
    for word, data in words.items():
        letters = data["letters"]
        print(f"{word}: {data['font']}, {len(letters)} glyphs, {letters[-1]['x1'] - letters[0]['x0']:.2f} wide, capital {data['capital']:.2f}")


if __name__ == "__main__":
    main()
