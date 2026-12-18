"""Build the scripts of the front page's painted band from their sources in aibd/paintings.

    uv run scripts/build_banner.py            write aibd/static/front/banner-paintings.js and banner.js
    uv run scripts/build_banner.py --check    fail if those two files differ from what the sources give
    uv run scripts/build_banner.py --sheet DIR
        also write a sheet of every painting (index.html, paintings.js, taxonomy-full.js) into DIR

The sources: prelude.glsl and tail.glsl (the shared head and foot of every painting's program),
ways/NAME.glsl (one painting each: `vec3 painting(vec2 p, float aspect)`), plan.json (the number
of a domain, unit, or part -> its painting), taxonomy.json (the whole taxonomy with its colors),
color.js (the paints of a painting), and runtime.js (the band's own script).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "aibd" / "paintings"
OUT = ROOT / "aibd" / "static" / "front"
# Before a domain is chosen the band shows the painting of the whole Database.
FIRST = "0"


def nodes(tree: list[dict], plan: dict[str, dict]) -> dict[str, dict]:
    """The colors and the painting of every domain, and of every unit that has a painting of its own."""
    found: dict[str, dict] = {
        FIRST: {"colors": [domain["color"] for domain in tree], **plan[FIRST]}
    }
    for domain in tree:
        shown = [unit for unit in domain["units"] if not unit["awaited"]]
        entry = plan[domain["number"]]
        found[domain["number"]] = {
            "colors": [domain["color"], *[unit["color"] for unit in shown]],
            **entry,
        }
        for place, unit in enumerate(domain["units"]):
            if unit["awaited"] or unit["number"] not in plan:
                continue
            other = domain["units"][(place + 3) % len(domain["units"])]["color"]
            found[unit["number"]] = {
                "colors": [unit["color"], domain["color"], other],
                **plan[unit["number"]],
            }
    return found


def build() -> dict[str, str]:
    ways = {
        source.stem: source.read_text(encoding="utf-8")
        for source in sorted((SOURCES / "ways").glob("*.glsl"))
    }
    plan = json.loads((SOURCES / "plan.json").read_text(encoding="utf-8"))
    tree = json.loads((SOURCES / "taxonomy.json").read_text(encoding="utf-8"))
    missing = sorted({entry["way"] for entry in plan.values()} - set(ways))
    if missing:
        raise SystemExit(f"plan.json names paintings without a source: {missing}")
    painted = nodes(tree, plan)
    used = {entry["way"] for entry in painted.values()}
    data = {
        "prelude": (SOURCES / "prelude.glsl").read_text(encoding="utf-8"),
        "tail": (SOURCES / "tail.glsl").read_text(encoding="utf-8"),
        "ways": {name: text for name, text in ways.items() if name in used},
        "nodes": painted,
        "domains": [
            {"number": domain["number"], "color": domain["color"]} for domain in tree
        ],
        "first": FIRST,
    }
    head = "// Built by scripts/build_banner.py from aibd/paintings. Change the sources, never this file.\n"
    paintings = (
        head
        + "window.AIBD_PAINTINGS = "
        + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    color = (SOURCES / "color.js").read_text(encoding="utf-8")
    runtime = (SOURCES / "runtime.js").read_text(encoding="utf-8")
    if runtime.count("/*COLOR*/") != 1:
        raise SystemExit("runtime.js must hold the mark /*COLOR*/ once")
    return {
        "banner-paintings.js": paintings,
        "banner.js": head + runtime.replace("/*COLOR*/", color.rstrip("\n")),
    }


def sheet(folder: Path) -> None:
    """A page with every painting: each domain, its units, and the parts of a unit."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from banner_sheet import page  # noqa: PLC0415

    ways = {
        source.stem: source.read_text(encoding="utf-8")
        for source in sorted((SOURCES / "ways").glob("*.glsl"))
    }
    plan = json.loads((SOURCES / "plan.json").read_text(encoding="utf-8"))
    tree = json.loads((SOURCES / "taxonomy.json").read_text(encoding="utf-8"))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "paintings.js").write_text(
        "const PRELUDE = "
        + json.dumps((SOURCES / "prelude.glsl").read_text(encoding="utf-8"))
        + ";\n"
        + "const TAIL = "
        + json.dumps((SOURCES / "tail.glsl").read_text(encoding="utf-8"))
        + ";\n"
        + "const WAYS = "
        + json.dumps(ways)
        + ";\n"
        + "const PLAN = "
        + json.dumps(plan)
        + ";\n",
        encoding="utf-8",
    )
    (folder / "taxonomy-full.js").write_text(
        "const FULL = " + json.dumps(tree, ensure_ascii=False) + ";\n", encoding="utf-8"
    )
    (folder / "index.html").write_text(
        page((SOURCES / "color.js").read_text(encoding="utf-8")), encoding="utf-8"
    )


def main() -> None:
    files = build()
    if "--check" in sys.argv:
        stale = [
            name
            for name, text in files.items()
            if (OUT / name).read_text(encoding="utf-8") != text
        ]
        if stale:
            raise SystemExit(f"stale: {stale}; run scripts/build_banner.py")
        print("the band's scripts match their sources")
        return
    for name, text in files.items():
        (OUT / name).write_text(text, encoding="utf-8")
    print("wrote", ", ".join(sorted(files)))
    if "--sheet" in sys.argv:
        folder = Path(sys.argv[sys.argv.index("--sheet") + 1])
        sheet(folder)
        print("wrote the sheet into", folder)


if __name__ == "__main__":
    main()
