"""Record a deposited edition in data/editions.json.

add_edition.py <editions.json> <manifest.json> <revision> [<swhid>]
"""

import json
import sys
from pathlib import Path

DOI = "10.7910/DVN/HZ8IIB"


def add_edition(
    editions: dict, manifest: dict, revision: str, swhid: str | None = None
) -> bool:
    if any(e["id"] == manifest["id"] for e in editions["editions"]):
        return False
    editions["editions"].append(
        {
            "id": manifest["id"],
            "date": manifest["date"],
            "sha256": manifest["sha256"],
            "cases": manifest["cases"],
            "doi": DOI,
            "record_url": f"https://huggingface.co/datasets/petervartanian/AIBD/tree/{revision}",
            # An archive identifier is kept only when the edition was archived.
            **({"swhid": swhid} if swhid else {}),
        }
    )
    return True


if __name__ == "__main__":
    path, manifest_path, revision = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    swhid = sys.argv[4] if len(sys.argv) > 4 else None
    editions = json.loads(path.read_text())
    manifest = json.loads(manifest_path.read_text())
    if add_edition(editions, manifest, revision, swhid):
        path.write_text(json.dumps(editions, ensure_ascii=False, indent=2) + "\n")
        print("added", manifest["id"], manifest["cases"])
    else:
        print("exists")
