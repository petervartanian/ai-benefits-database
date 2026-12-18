"""Create the mandatory coverage files without changing original case records.

Run from the repository with its Python environment. Repeated runs preserve an
already valid profile set, including later editorial review. Changed records or
catalogs stop the migration instead of silently overwriting reviewed work.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aibd.requirements import (  # noqa: E402
    CoverageError,
    load_profiles,
    load_requirement_catalog,
    migrate_snapshot,
)


def migrate_files(
    records_path: Path,
    catalog_path: Path,
    profiles_path: Path,
    collections_path: Path,
) -> dict[str, int | bool]:
    """Create both files once, validate them, and safely preserve subsequent work."""
    original_bytes = records_path.read_bytes()
    records = json.loads(original_bytes)
    catalog = load_requirement_catalog(catalog_path)
    if profiles_path.exists() or collections_path.exists():
        # Either existing file activates the preservation path. Incomplete,
        # changed, or invalid datasets require deliberate editorial resolution.
        profiles = load_profiles(profiles_path, records, catalog, collections_path)
        return {"created": False, "cases": len(profiles), "definitions_per_case": 96}

    profiles, collections = migrate_snapshot(records, catalog)
    profiles_path.parent.mkdir(parents=True, exist_ok=True)
    collections_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_paths: list[Path] = []
    try:
        for target, data in (
            (profiles_path, profiles),
            (collections_path, collections),
        ):
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as stream:
                temp = Path(stream.name)
                temporary_paths.append(temp)
                stream.write(data.model_dump_json(indent=2, exclude_none=True))
                stream.write("\n")
        load_profiles(temporary_paths[0], records, catalog, temporary_paths[1])
        if records_path.read_bytes() != original_bytes:
            raise CoverageError(
                "Original case data changed during migration; no profiles were installed"
            )
        # Refuse to replace an intervening editor's files. File pairs are then
        # checked together by every production load, including interrupted runs.
        if profiles_path.exists() or collections_path.exists():
            raise CoverageError(
                "Coverage files appeared during migration; nothing was overwritten"
            )
        os.replace(temporary_paths[1], collections_path)
        os.replace(temporary_paths[0], profiles_path)
    finally:
        for temp in temporary_paths:
            temp.unlink(missing_ok=True)
    return {
        "created": True,
        "cases": len(profiles.profiles),
        "definitions_per_case": 96,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=Path, default=ROOT / "data/records.json")
    parser.add_argument("--catalog", type=Path, default=ROOT / "data/requirements.json")
    parser.add_argument("--profiles", type=Path, default=ROOT / "data/profiles.json")
    parser.add_argument(
        "--collections", type=Path, default=ROOT / "data/collections.json"
    )
    args = parser.parse_args()
    try:
        result = migrate_files(
            args.records, args.catalog, args.profiles, args.collections
        )
    except (CoverageError, OSError, ValueError) as exc:
        parser.exit(1, f"Migration stopped: {exc}\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
