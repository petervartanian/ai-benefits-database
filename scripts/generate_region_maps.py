# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""Draw the small maps that stand where a flag would when a benefit's place is a region.

Each map is a flag-sized picture of the world (Natural Earth outlines from aibd/world.py)
with the region's countries inked. Run: uv run scripts/generate_region_maps.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aibd.places import REGION_PARTS, region_countries  # noqa: E402
from aibd.world import HEIGHT, PATHS, WIDTH  # noqa: E402

# The map's own proportions: 960 by 440.
SIZE = (120, 55)
SCALE = 8
LAND, INK, GROUND = (206, 206, 206, 255), (0, 0, 0, 255), (255, 255, 255, 255)


def rings(path: str) -> list[list[tuple[float, float]]]:
    """The closed outlines of one country's path."""
    out = []
    for part in path.split("M")[1:]:
        points = re.findall(r"(-?[\d.]+),(-?[\d.]+)", part)
        out.append([(float(x), float(y)) for x, y in points])
    return out


def draw(names: set[str]) -> Image.Image:
    """The world with the named countries inked."""
    width, height = SIZE[0] * SCALE, SIZE[1] * SCALE
    image = Image.new("RGBA", (width, height), GROUND)
    pen = ImageDraw.Draw(image)
    factor = width / WIDTH
    drop = 0
    for inked in (False, True):
        for country, path in PATHS.items():
            if (country in names) != inked:
                continue
            for ring in rings(path):
                if len(ring) > 2:
                    pen.polygon([(x * factor, y * factor + drop) for x, y in ring], fill=INK if inked else LAND)
    return image.resize(SIZE, Image.Resampling.LANCZOS)


def main() -> None:
    folder = ROOT / "aibd" / "static" / "regions"
    folder.mkdir(exist_ok=True)
    labels = json.loads((ROOT / "data" / "region-labels.json").read_text(encoding="utf-8"))
    files = {}
    for label in labels:
        names = region_countries(label)
        if not names:
            print("no countries for", label)
            continue
        name = re.sub(r"[^a-z]+", "-", label.lower()).strip("-") + ".png"
        draw(names).convert("RGB").quantize(colors=16).save(folder / name, optimize=True)
        files[label] = name
    (ROOT / "data" / "region-maps.json").write_text(json.dumps(files, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(files), "maps;", len(REGION_PARTS), "parts")


if __name__ == "__main__":
    main()
