"""Case profiles, stored as one file per case.

A single profiles.json outgrew the 100 MB limit of code hosts, and one change
rewrote the whole file. The store keeps each profile in data/profiles/<id>.json
and the bundle's other keys, with the order of the cases, in
data/profiles/_bundle.json. Callers keep naming data/profiles.json: a single
file at that path is still read, which tests and release packages use.
"""

from __future__ import annotations

import json
from pathlib import Path

META = "_bundle.json"


def folder(path: Path | str) -> Path:
    """data/profiles.json names the store whose files live in data/profiles/."""
    path = Path(path)
    return path.with_suffix("") if path.suffix == ".json" else path


def exists(path: Path | str) -> bool:
    path = Path(path)
    return path.is_file() or (folder(path) / META).is_file()


def read_bundle(path: Path | str) -> dict:
    path = Path(path)
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    base = folder(path)
    meta = json.loads((base / META).read_text(encoding="utf-8"))
    order = meta.pop("order")
    profiles = [
        json.loads((base / f"{case_id}.json").read_text(encoding="utf-8"))
        for case_id in order
    ]
    return {**meta, "profiles": profiles}


def read_text(path: Path | str) -> str:
    """The bundle as JSON text, for validators that parse text."""
    path = Path(path)
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return json.dumps(read_bundle(path), ensure_ascii=False)


def write_bundle(path: Path | str, bundle: dict) -> None:
    """Write each profile to its own file, rewriting only the files that changed."""
    path = Path(path)
    base = folder(path)
    base.mkdir(parents=True, exist_ok=True)
    order = [p["case_id"] for p in bundle["profiles"]]
    if len(set(order)) != len(order):
        raise ValueError("Duplicate case profiles")
    for profile in bundle["profiles"]:
        target = base / f"{profile['case_id']}.json"
        text = json.dumps(profile, ensure_ascii=False, indent=2) + "\n"
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            target.write_text(text, encoding="utf-8")
    keep = set(order)
    for stale in base.glob("*.json"):
        if stale.name != META and stale.stem not in keep:
            stale.unlink()
    meta = {key: value for key, value in bundle.items() if key != "profiles"}
    (base / META).write_text(
        json.dumps({**meta, "order": order}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    if path.suffix == ".json" and path.is_file():
        # The folder replaces the single file, which would otherwise be read first.
        path.unlink()
