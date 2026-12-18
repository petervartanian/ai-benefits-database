"""Make the front page's painting and typefaces.

    uv run --with pillow --with fonttools --with brotli scripts/front_assets.py <painting> <folder of Source fonts>
    uv run --with pillow --with fonttools --with brotli scripts/front_assets.py --domains <folder of paintings>

The second form cuts the painting of each domain: the folder holds one file for each key of
data/domain-paintings.json (H.jpg, S.jpg and so on), and that file names where each band lies.

Since December 14, 2026 the band shows the Database's own paintings, which the page draws
itself; scripts/banner_stills.py makes their still pictures, and the two forms above serve a
found painting only.

The painting is cut to the band that the page shows and saved at two widths. The faces are
Source Serif 4 and Source Sans 3 (SIL Open Font License 1.1), reduced to the Latin letters,
the accents and the signs that the benefits use.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "aibd" / "static"
# The share of the painting's height at which the band is centered, and the band's shape.
CENTER = 0.42
SHAPE = 1440 / 430
FACES = {
    "SourceSerif4-Regular": "FrontSerif-Regular",
    "SourceSerif4-It": "FrontSerif-Italic",
    "SourceSerif4-Semibold": "FrontSerif-Semibold",
    "SourceSerif4-SemiboldIt": "FrontSerif-SemiboldItalic",
    "SourceSans3-Regular": "FrontSans-Regular",
    "SourceSans3-It": "FrontSans-Italic",
    "SourceSans3-Semibold": "FrontSans-Semibold",
}
RANGES = "U+20-7E,U+A0-24F,U+2BB-2BC,U+2C6-2DD,U+300-32F,U+1E00-1EFF,U+2010-2027,U+2030,U+2039-203A,U+20A0-20BF,U+2116,U+2122,U+2212,U+2264-2265"


# How far the painting's brightness is lifted. The curve leaves black and white in place.
LIFT = 1.18


def brighten(picture: Image.Image) -> Image.Image:
    """Lift the brightness and leave every hue and every saturation as the painter set them."""
    hue, saturation, value = picture.convert("HSV").split()
    curve = [round(255 * (level / 255) ** (1 / LIFT)) for level in range(256)]
    return Image.merge("HSV", (hue, saturation, value.point(curve))).convert("RGB")


def painting(source: Path) -> None:
    picture = Image.open(source).convert("RGB")
    width, height = picture.size
    band = round(width / SHAPE)
    top = max(0, min(height - band, round(height * CENTER - band / 2)))
    cut = brighten(picture.crop((0, top, width, top + band)))
    target = STATIC / "front"
    target.mkdir(exist_ok=True)
    for across in (2880, 1440):
        sized = cut.resize((across, round(across / SHAPE)), Image.LANCZOS)
        sized.save(target / f"painting-{across}.webp", "WEBP", quality=82, method=6)
        sized.save(
            target / f"painting-{across}.jpg",
            "JPEG",
            quality=84,
            optimize=True,
            progressive=True,
        )
        print(
            f"painting-{across}",
            (target / f"painting-{across}.webp").stat().st_size // 1024,
            "KB as WebP",
        )


def domain_paintings(folder: Path) -> None:
    """Cut the band of each domain's painting. The painters' colors stay as they are."""
    facts = json.loads(
        (ROOT / "data" / "domain-paintings.json").read_text(encoding="utf-8")
    )
    target = STATIC / "front"
    target.mkdir(exist_ok=True)
    for key, painting_facts in facts.items():
        picture = Image.open(folder / f"{key}.jpg").convert("RGB")
        width, height = picture.size
        left = round(width * painting_facts.get("band_left", 0.0))
        right = round(width * painting_facts.get("band_right", 1.0))
        band = round((right - left) / SHAPE)
        center = painting_facts.get("band_center", 0.5)
        top = max(0, min(height - band, round(height * center - band / 2)))
        cut = picture.crop((left, top, right, top + band))
        for across in (2880, 1440):
            sized = cut.resize((across, round(across / SHAPE)), Image.LANCZOS)
            sized.save(
                target / f"domain-{key}-{across}.webp",
                "WEBP",
                # A band at twice the width is shown at half its size, where a lower quality looks the same.
                quality=58 if across == 2880 else 76,
                method=6,
            )
            if across == 1440:
                sized.save(
                    target / f"domain-{key}-1440.jpg",
                    "JPEG",
                    quality=78,
                    optimize=True,
                    progressive=True,
                )
        print(
            f"domain-{key}",
            right - left,
            "pixels across in the source,",
            (target / f"domain-{key}-2880.webp").stat().st_size // 1024,
            "KB as WebP",
        )


def faces(folder: Path) -> None:
    target = STATIC / "fonts"
    for source, name in FACES.items():
        options = subset.Options()
        options.flavor = "woff2"
        options.layout_features = [
            "kern",
            "liga",
            "lnum",
            "tnum",
            "locl",
            "ccmp",
            "mark",
            "mkmk",
        ]
        options.unicodes = subset.parse_unicodes(RANGES)
        font = TTFont(folder / f"{source}.otf")
        cutter = subset.Subsetter(options)
        cutter.populate(unicodes=options.unicodes)
        cutter.subset(font)
        font.flavor = "woff2"
        font.save(target / f"{name}.woff2")
        print(name, (target / f"{name}.woff2").stat().st_size // 1024, "KB")
    license_text = folder / "LICENSE.md"
    if license_text.exists():
        (target / "OFL-Source.txt").write_text(
            license_text.read_text(encoding="utf-8"), encoding="utf-8"
        )


if __name__ == "__main__":
    if sys.argv[1] == "--domains":
        domain_paintings(Path(sys.argv[2]).expanduser())
    else:
        painting(Path(sys.argv[1]).expanduser())
        faces(Path(sys.argv[2]).expanduser())
