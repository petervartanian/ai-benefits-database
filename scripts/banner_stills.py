"""Paint the still pictures of the front page's band: one for each domain, and the page's first.

    uv run --with playwright==1.58.0 --with pillow scripts/banner_stills.py

The band's own script draws the paintings in the reader's browser. A still picture of each
painting loads first and stays when a browser cannot draw. This script opens the sheet of
paintings (scripts/build_banner.py --sheet) in Chromium, paints each domain at both widths of
the band, and writes aibd/static/front/domain-KEY-1440.webp, -2880.webp, -1440.jpg, and the
four files of the page's first painting, which is the painting of the whole Database.
"""

from __future__ import annotations

import base64
import io
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "aibd" / "static" / "front"
KEYS = ["H", "S", "C", "J", "D", "W", "E", "R", "K", "I", "F", "N"]
FIRST = "0"
MOMENT = 30.0
SIZES = {1440: (1440, 430), 2880: (2880, 860)}


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "build_banner.py"),
                "--sheet",
                folder,
            ],
            check=True,
        )
        # The sheet asks for the typefaces at the site's address; a still holds no text.
        with sync_playwright() as play:
            browser = play.chromium.launch(
                args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"]
            )
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto((Path(folder) / "index.html").as_uri())
            page.wait_for_timeout(1200)

            def paint(number: str, w: int, h: int) -> Image.Image:
                data = page.evaluate(
                    """([number, w, h, t]) => {
                      const b = window.sketch.live.find(x => x.node.number === number);
                      b.canvas.width = w; b.canvas.height = h; b.draw(t);
                      return b.canvas.toDataURL('image/png');
                    }""",
                    [number, w, h, MOMENT],
                )
                return Image.open(
                    io.BytesIO(base64.b64decode(data.split(",", 1)[1]))
                ).convert("RGB")

            def save(image: Image.Image, name: str, width: int, jpg: bool) -> None:
                image.save(OUT / f"{name}-{width}.webp", "WEBP", quality=80, method=6)
                if jpg:
                    image.save(
                        OUT / f"{name}-{width}.jpg",
                        "JPEG",
                        quality=82,
                        progressive=True,
                        optimize=True,
                    )

            for width, (w, h) in SIZES.items():
                save(paint(FIRST, w, h), "painting", width, jpg=True)
            print("painted the whole Database")
            for place, key in enumerate(KEYS, 1):
                for width, (w, h) in SIZES.items():
                    save(
                        paint(str(place), w, h),
                        f"domain-{key}",
                        width,
                        jpg=width == 1440,
                    )
                print("painted", key)
            browser.close()


if __name__ == "__main__":
    main()
