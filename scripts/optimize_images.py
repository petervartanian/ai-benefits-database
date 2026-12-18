# /// script
# requires-python = ">=3.13"
# dependencies = ["pillow==12.3.0"]
# ///
"""Create display derivatives without modifying the original artwork or logos.

Run ``uv run scripts/optimize_images.py`` to regenerate the files. Run the same
command with ``--check`` to verify that the sources, derivatives, and recipe
still match the manifest. Pillow and the encoder versions are recorded so that
an intentional toolchain change is visible. No network access is used after
the declared dependency is available.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, features

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "aibd" / "static"
MANIFEST = STATIC / "optimized" / "image-manifest.json"
CSS = STATIC / "dividend.css"
CSS_START = "/* BEGIN GENERATED IMAGE VARIANTS - scripts/optimize_images.py */"
CSS_END = "/* END GENERATED IMAGE VARIANTS */"
RECIPE = {
    "version": 1,
    "painting_widths": [960, 1600, 2500],
    "painting_formats": {
        "avif": {
            "quality": 50,
            "speed": 6,
            "max_threads": 1,
            "codec": "aom",
            "subsampling": "4:2:0",
        },
        "webp": {"quality": 80, "method": 6},
        "jpg": {"quality": 82, "optimize": True, "progressive": True},
    },
    "logo_max_dimension": 192,
    "logo_webp_candidates": {
        "lossless": {"lossless": True, "method": 6, "exact": True},
        "quality90": {"quality": 90, "method": 6, "alpha_quality": 100, "exact": True},
    },
    "resampling": "LANCZOS",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_entry(path: Path) -> dict:
    with Image.open(path) as original:
        return {
            "file": path.relative_to(STATIC).as_posix(),
            "sha256": digest(path),
            "bytes": path.stat().st_size,
            "width": original.width,
            "height": original.height,
        }


def write_image(
    image: Image.Image,
    target: Path,
    fmt: str,
    options: dict,
    *,
    encoded_data: bytes | None = None,
) -> dict:
    target.parent.mkdir(parents=True, exist_ok=True)
    if encoded_data is None:
        buffer = BytesIO()
        image.save(buffer, format=fmt, **options)
        data = buffer.getvalue()
    else:
        data = encoded_data
    # Identical regeneration does not alter the derivative modification time.
    if not target.exists() or target.read_bytes() != data:
        target.write_bytes(data)
    with Image.open(target) as encoded:
        assert encoded.size == image.size, f"Incorrect dimensions: {target}"
    return {
        "file": target.relative_to(STATIC).as_posix(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "width": image.width,
        "height": image.height,
    }


def responsive_css(manifest: dict) -> str:
    versions = {entry["file"]: entry["sha256"][:12] for entry in manifest["painting"]}

    def url(width: int, extension: str) -> str:
        path = f"optimized/fructus-{width}.{extension}"
        return f'url("{path}?v={versions[path]}")'

    def images(width: int, retina: int | None = None) -> str:
        entries = []
        for size, density in [(width, 1), *([(retina, 2)] if retina else [])]:
            for extension, mime in (
                ("avif", "avif"),
                ("webp", "webp"),
                ("jpg", "jpeg"),
            ):
                entries.append(
                    f'{url(size, extension)} {density}x type("image/{mime}")'
                )
        return (
            f"  background-image: {url(width, 'jpg')};\n"
            "  background-image: image-set(\n    " + ",\n    ".join(entries) + "\n  );"
        )

    return "\n".join(
        [
            CSS_START,
            "/* The source crop and mobile position remain unchanged. */",
            "body.money-page::before {",
            images(1600, 2500),
            "  background-size: cover;",
            "  background-position: center;",
            "  background-repeat: no-repeat;",
            "}",
            "@media (min-width: 1601px) {",
            "  body.money-page::before {",
            images(2500),
            "  }",
            "}",
            "/* Cap narrow-screen downloads at 1600px even on 3x displays. */",
            "@media (max-width: 700px) {",
            "  body.money-page::before {",
            images(960, 1600),
            "  }",
            "}",
            CSS_END,
        ]
    )


def update_css(manifest: dict) -> None:
    text = CSS.read_text()
    generated = responsive_css(manifest)
    if CSS_START in text and CSS_END in text:
        before, remainder = text.split(CSS_START, 1)
        _, after = remainder.split(CSS_END, 1)
        text = before + generated + after
    else:
        # Migrate only the previous background block, preserving all layout CSS.
        selector = "body.money-page::before {"
        start = text.index(selector)
        end = text.index("}", start) + 1
        text = text[:start] + generated + text[end:]
    if CSS.read_text() != text:
        CSS.write_text(text)


def source_paths() -> list[Path]:
    return [STATIC / "marble-fructus.jpg", *sorted((STATIC / "logos").glob("*.png"))]


def generate() -> dict:
    if not features.check("avif") or not features.check("webp"):
        raise SystemExit("Pillow must support both AVIF and WebP encoding.")
    sources = source_paths()
    original_hashes = {p: digest(p) for p in sources}
    logos = sources[1:]
    if len({p.stem for p in logos}) != len(logos):
        raise SystemExit("Logo stems must be unique before creating thumbnails.")
    manifest = {
        "recipe": RECIPE,
        "encoders": {
            "pillow": Image.__version__,
            "webp": features.version("webp"),
            "avif": features.version("avif"),
        },
        "sources": [source_entry(p) for p in sources],
        "painting": [],
        "logos": [],
    }
    with Image.open(sources[0]) as original:
        painting = ImageOps.exif_transpose(original).convert("RGB")
        # Keep the existing crop, color profile, and aspect ratio. No overlays,
        # palette transformations, or further cropping are applied.
        profile = original.info.get("icc_profile")
        for width in RECIPE["painting_widths"]:
            width = min(width, painting.width)
            height = round(painting.height * width / painting.width)
            resized = painting.resize((width, height), Image.Resampling.LANCZOS)
            for extension, options in RECIPE["painting_formats"].items():
                target = STATIC / "optimized" / f"fructus-{width}.{extension}"
                settings = options | ({"icc_profile": profile} if profile else {})
                fmt = "JPEG" if extension == "jpg" else extension.upper()
                manifest["painting"].append(write_image(resized, target, fmt, settings))
    for path in logos:
        with Image.open(path) as original:
            thumbnail = ImageOps.exif_transpose(original).convert("RGBA")
            thumbnail.thumbnail(
                (RECIPE["logo_max_dimension"],) * 2, Image.Resampling.LANCZOS
            )
            profile = (
                {"icc_profile": original.info["icc_profile"]}
                if original.info.get("icc_profile")
                else {}
            )
            candidates = {}
            for mode, settings in RECIPE["logo_webp_candidates"].items():
                buffer = BytesIO()
                thumbnail.save(buffer, format="WEBP", **(settings | profile))
                candidates[mode] = buffer.getvalue()
            mode = min(candidates, key=lambda key: len(candidates[key]))
            settings = RECIPE["logo_webp_candidates"][mode] | profile
            target = STATIC / "logos" / "thumbs" / f"{path.stem}.webp"
            entry = write_image(
                thumbnail,
                target,
                "WEBP",
                settings,
                encoded_data=candidates[mode],
            )
            # Simple logos retain lossless encoding when it is smaller. Detailed
            # marks may use quality90, with exact alpha and no enlargement.
            with Image.open(target) as encoded:
                rgba = encoded.convert("RGBA")
                assert (
                    rgba.getchannel("A").tobytes()
                    == thumbnail.getchannel("A").tobytes()
                )
                if mode == "lossless":
                    assert rgba.tobytes() == thumbnail.tobytes()
            entry["encoding"] = mode
            entry["source"] = path.relative_to(STATIC).as_posix()
            manifest["logos"].append(entry)
    if any(digest(p) != expected for p, expected in original_hashes.items()):
        raise SystemExit("An original asset changed during generation.")
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    update_css(manifest)
    return manifest


def check() -> dict:
    manifest = json.loads(MANIFEST.read_text())
    if manifest["recipe"] != RECIPE:
        raise SystemExit("The image recipe changed; regenerate the derivatives.")
    current_sources = {p.relative_to(STATIC).as_posix() for p in source_paths()}
    if current_sources != {entry["file"] for entry in manifest["sources"]}:
        raise SystemExit("The original asset inventory changed; regenerate.")
    for section in ("sources", "painting", "logos"):
        for entry in manifest[section]:
            path = STATIC / entry["file"]
            if not path.is_file() or digest(path) != entry["sha256"]:
                raise SystemExit(f"Missing or changed image: {entry['file']}")
    if responsive_css(manifest) not in CSS.read_text():
        raise SystemExit("The responsive image CSS is stale; regenerate.")
    return manifest


def report(manifest: dict) -> None:
    logo_source_bytes = sum(
        entry["bytes"]
        for entry in manifest["sources"]
        if entry["file"].startswith("logos/")
    )
    logo_bytes = sum(entry["bytes"] for entry in manifest["logos"])
    print(
        f"{len(manifest['logos'])} logos: {logo_source_bytes:,} → {logo_bytes:,} bytes"
    )
    for entry in manifest["painting"]:
        print(
            f"{entry['file']}: {entry['width']}×{entry['height']}, {entry['bytes']:,} bytes"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check existing derivatives"
    )
    args = parser.parse_args()
    report(check() if args.check else generate())
