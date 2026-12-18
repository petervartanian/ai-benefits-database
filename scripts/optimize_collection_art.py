# /// script
# requires-python = ">=3.13"
# dependencies = ["pillow==12.3.0", "pydantic>=2.12,<3"]
# ///
"""Create responsive backgrounds from the paintings of the collections and Modes.

Run ``uv run scripts/optimize_collection_art.py`` to regenerate the derivatives,
CSS, and manifest. Run with ``--check`` to verify that they still match the
originals and artwork metadata. Original files remain unchanged and are never
needed by the published pages. No network access is used after the declared
dependencies are available.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any

from PIL import Image, ImageOps, features
from pydantic import BaseModel, ConfigDict, HttpUrl, TypeAdapter, field_validator

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "aibd" / "static"
METADATA = ROOT / "data" / "collection-artwork.json"
MANIFEST = STATIC / "optimized" / "collection-art-manifest.json"
CSS = STATIC / "collection-art.css"
# The Modes that keep their collection's painting as the ground of every page.
MODE_CSS = STATIC / "mode-art.css"
SLUGS = ("querist", "viator", "adyt", "chanticleer", "nilometer", "populus", "ager")
MODE_GROUNDS = ("querist", "viator", "chanticleer", "nilometer", "populus", "ager")
RECIPE = {
    "version": 1,
    "widths": [960, 1600, 2500],
    "formats": {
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
    "resampling": "LANCZOS",
    "enlarge": False,
    "mobile_max_width": 700,
    "large_min_width": 1601,
}


class Artwork(BaseModel):
    """A credited work and the focal positions that its page will use."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str
    artist: str
    date: str
    source_url: HttpUrl
    image_url: HttpUrl | None = None
    license: str
    license_url: HttpUrl | None = None
    credit: str | None = None
    image_file: str
    desktop_position: str = "center"
    mobile_position: str = "center"

    @field_validator("title", "artist", "date", "license")
    @classmethod
    def nonempty(cls, value: str) -> str:
        if not value:
            raise ValueError("Artwork credit fields must not be empty.")
        return value

    @field_validator("image_file")
    @classmethod
    def original_path(cls, value: str) -> str:
        path = PurePosixPath(value)
        if (
            path.is_absolute()
            or ".." in path.parts
            or len(path.parts) < 2
            or path.parts[0] != "artwork"
        ):
            raise ValueError("Original artwork must be within static/artwork/.")
        return value

    @field_validator("desktop_position", "mobile_position")
    @classmethod
    def focal_position(cls, value: str) -> str:
        token = r"(?:left|right|top|bottom|center|-?\d+(?:\.\d+)?%)"
        if not re.fullmatch(rf"{token}(?:\s+{token}){{0,3}}", value):
            raise ValueError("Use background-position keywords or percentages.")
        return value


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_if_changed(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file() or path.read_bytes() != data:
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_bytes(data)
        temporary.replace(path)


def load_artwork() -> dict[str, Artwork]:
    if not METADATA.is_file():
        raise SystemExit(f"Missing artwork metadata: {METADATA}")
    artwork = TypeAdapter(dict[str, Artwork]).validate_json(METADATA.read_text())
    if set(artwork) != set(SLUGS):
        raise SystemExit("Artwork metadata must contain exactly the named works.")
    for slug in SLUGS:
        source = STATIC / artwork[slug].image_file
        if not source.is_file():
            raise SystemExit(f"Missing original artwork: {source}")
        if not source.resolve().is_relative_to((STATIC / "artwork").resolve()):
            raise SystemExit(f"Original artwork resolves outside artwork/: {source}")
    return artwork


def image_entry(path: Path) -> dict[str, Any]:
    with Image.open(path) as image:
        return {
            "file": path.relative_to(STATIC).as_posix(),
            "sha256": digest(path),
            "bytes": path.stat().st_size,
            "width": image.width,
            "height": image.height,
        }


def collection_selector(slug: str) -> str:
    return f"body.collection-{slug}::before"


def mode_selector(slug: str) -> str:
    return f'html[data-mode="{slug}"] body:not(.collection-page):not(.money-page)::before'


def responsive_css(
    manifest: dict[str, Any],
    slugs: tuple[str, ...] = SLUGS,
    selector=collection_selector,
) -> str:
    lines = [
        "/* Generated by scripts/optimize_collection_art.py. */",
        "/* Original artwork retains its aspect ratio, color, and texture. */",
    ]

    for slug in slugs:
        artwork = manifest["artwork"][slug]
        versions = {
            entry["file"]: entry["sha256"][:12] for entry in artwork["derivatives"]
        }

        def url(width: int, extension: str) -> str:
            path = f"optimized/{slug}-{width}.{extension}"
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
                "  background-image: image-set(\n    "
                + ",\n    ".join(entries)
                + "\n  );"
            )

        lines.extend(
            [
                f"{selector(slug)} {{",
                images(1600, 2500),
                "  background-size: cover;",
                f"  background-position: {artwork['desktop_position']};",
                "  background-repeat: no-repeat;",
                "}",
                f"@media (min-width: {RECIPE['large_min_width']}px) {{",
                f"  {selector(slug)} {{",
                images(2500),
                "  }",
                "}",
                "/* Limit phone downloads to 1600px, including 3x displays. */",
                f"@media (max-width: {RECIPE['mobile_max_width']}px) {{",
                f"  {selector(slug)} {{",
                images(960, 1600),
                f"  background-position: {artwork['mobile_position']};",
                "  }",
                "}",
            ]
        )
    return "\n".join(lines) + "\n"


def generate() -> dict[str, Any]:
    if not features.check("avif") or not features.check("webp"):
        raise SystemExit("Pillow must support both AVIF and WebP encoding.")
    artwork = load_artwork()
    metadata_hash = digest(METADATA)
    manifest: dict[str, Any] = {
        "recipe": RECIPE,
        "encoders": {
            "pillow": Image.__version__,
            "webp": features.version("webp"),
            "avif": features.version("avif"),
        },
        "metadata": {
            "file": METADATA.relative_to(ROOT).as_posix(),
            "sha256": metadata_hash,
        },
        "artwork": {},
    }
    for slug in SLUGS:
        metadata = artwork[slug]
        path = STATIC / metadata.image_file
        source = image_entry(path)
        entry: dict[str, Any] = {
            "source": source,
            "desktop_position": metadata.desktop_position,
            "mobile_position": metadata.mobile_position,
            "derivatives": [],
        }
        with Image.open(path) as original:
            painting = ImageOps.exif_transpose(original).convert("RGB")
            profile = original.info.get("icc_profile")
            for target_width in RECIPE["widths"]:
                width = min(target_width, painting.width)
                height = round(painting.height * width / painting.width)
                resized = painting.resize((width, height), Image.Resampling.LANCZOS)
                for extension, settings in RECIPE["formats"].items():
                    target = STATIC / "optimized" / f"{slug}-{target_width}.{extension}"
                    options = settings | ({"icc_profile": profile} if profile else {})
                    buffer = BytesIO()
                    fmt = "JPEG" if extension == "jpg" else extension.upper()
                    resized.save(buffer, format=fmt, **options)
                    write_if_changed(target, buffer.getvalue())
                    derivative = image_entry(target)
                    if (derivative["width"], derivative["height"]) != resized.size:
                        raise SystemExit(f"Incorrect derivative dimensions: {target}")
                    entry["derivatives"].append(derivative)
        if digest(path) != source["sha256"]:
            raise SystemExit(f"Original artwork changed during generation: {path}")
        manifest["artwork"][slug] = entry
    if digest(METADATA) != metadata_hash:
        raise SystemExit("Artwork metadata changed during generation; run again.")
    css = responsive_css(manifest).encode()
    manifest["css"] = {
        "file": CSS.relative_to(STATIC).as_posix(),
        "sha256": hashlib.sha256(css).hexdigest(),
    }
    write_if_changed(CSS, css)
    mode_css = responsive_css(manifest, MODE_GROUNDS, mode_selector).encode()
    manifest["mode_css"] = {
        "file": MODE_CSS.relative_to(STATIC).as_posix(),
        "sha256": hashlib.sha256(mode_css).hexdigest(),
    }
    write_if_changed(MODE_CSS, mode_css)
    write_if_changed(
        MANIFEST, (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode()
    )
    return manifest


def check() -> dict[str, Any]:
    artwork = load_artwork()
    if not MANIFEST.is_file():
        raise SystemExit("Missing collection art manifest; generate the derivatives.")
    manifest = json.loads(MANIFEST.read_text())
    if manifest["recipe"] != RECIPE:
        raise SystemExit("The collection art recipe changed; regenerate derivatives.")
    if manifest["metadata"]["sha256"] != digest(METADATA):
        raise SystemExit("Artwork metadata changed; regenerate derivatives and CSS.")
    if set(manifest["artwork"]) != set(SLUGS):
        raise SystemExit("The collection art inventory changed; regenerate.")
    for slug in SLUGS:
        entry = manifest["artwork"][slug]
        if entry["source"]["file"] != artwork[slug].image_file:
            raise SystemExit(f"The original artwork changed for {slug}; regenerate.")
        expected = {
            f"optimized/{slug}-{width}.{extension}"
            for width in RECIPE["widths"]
            for extension in RECIPE["formats"]
        }
        if expected != {item["file"] for item in entry["derivatives"]}:
            raise SystemExit(
                f"The derivative inventory changed for {slug}; regenerate."
            )
        for item in [entry["source"], *entry["derivatives"]]:
            path = STATIC / item["file"]
            if not path.is_file() or image_entry(path) != item:
                raise SystemExit(f"Missing or changed image: {item['file']}")
    expected_css = responsive_css(manifest)
    if not CSS.is_file() or CSS.read_text() != expected_css:
        raise SystemExit("The responsive collection CSS is stale; regenerate.")
    if digest(CSS) != manifest["css"]["sha256"]:
        raise SystemExit("The collection CSS hash is stale; regenerate.")
    expected_mode_css = responsive_css(manifest, MODE_GROUNDS, mode_selector)
    if not MODE_CSS.is_file() or MODE_CSS.read_text() != expected_mode_css:
        raise SystemExit("The Mode painting CSS is stale; regenerate.")
    if digest(MODE_CSS) != manifest.get("mode_css", {}).get("sha256"):
        raise SystemExit("The Mode painting CSS hash is stale; regenerate.")
    return manifest


def report(manifest: dict[str, Any]) -> None:
    for slug in SLUGS:
        artwork = manifest["artwork"][slug]
        sizes = {
            item["file"].rsplit("/", 1)[-1]: item["bytes"]
            for item in artwork["derivatives"]
        }
        mobile = sizes[f"{slug}-1600.avif"]
        desktop = sizes[f"{slug}-2500.avif"]
        print(f"{slug}: mobile AVIF {mobile:,} bytes; largest AVIF {desktop:,} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check existing derivatives"
    )
    args = parser.parse_args()
    report(check() if args.check else generate())
