"""Write data/outcome-taxonomy.json from the taxonomy's working files.

    uv run scripts/front_taxonomy.py <folder with units.json, codes/all.json, palette.json and subcolors.json>

The front page reads the result: twelve domains, their units with fixed decimal numbers,
and one unit for each benefit. A unit's number follows the count of all its benefits on
the day the taxonomy was settled, so a later count never renumbers a unit.
"""

from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICONS = {
    "H": "heart-pulse",
    "S": "life-preserver",
    "C": "shield",
    "J": "unlock",
    "D": "bank",
    "W": "briefcase",
    "E": "gear",
    "R": "lightbulb",
    "K": "mortarboard",
    "I": "universal-access",
    "F": "flower1",
    "N": "tree",
}
# The color family of each domain in palette.json.
HUES = {
    "H": "red",
    "S": "orange",
    "C": "ink blue",
    "J": "purple",
    "D": "teal",
    "W": "brown",
    "E": "yellow",
    "R": "blue",
    "K": "pink",
    "I": "sky",
    "F": "fuchsia",
    "N": "green",
}


def main(source: Path, as_of: str) -> None:
    units = json.loads((source / "units.json").read_text(encoding="utf-8"))
    codes = json.loads((source / "codes" / "all.json").read_text(encoding="utf-8"))
    palette = json.loads((source / "palette.json").read_text(encoding="utf-8"))
    subcolors = json.loads((source / "subcolors.json").read_text(encoding="utf-8"))
    tally = collections.Counter(codes.values())
    domains = []
    for number, (key, (name, members)) in enumerate(units.items(), 1):
        order = sorted(members, key=lambda unit: -tally[unit])
        domains.append(
            {
                "key": key,
                "number": str(number),
                "name": name,
                "icon": ICONS[key],
                "color": palette[HUES[key]].lower(),
                "units": [
                    {
                        "code": unit,
                        "number": f"{number}.{place}",
                        "name": members[unit],
                        "color": subcolors[key][place - 1].lower(),
                    }
                    for place, unit in enumerate(order, 1)
                ],
            }
        )
    result = {
        "as_of": as_of,
        "domains": domains,
        "codes": {f"AIBD-{number}": unit for number, unit in sorted(codes.items())},
    }
    target = ROOT / "data" / "outcome-taxonomy.json"
    target.write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(
        len(domains),
        "domains,",
        sum(len(d["units"]) for d in domains),
        "units,",
        len(codes),
        "benefits",
    )


if __name__ == "__main__":
    main(
        Path(sys.argv[1]).expanduser(),
        sys.argv[2] if len(sys.argv) > 2 else "2026-11-23",
    )
