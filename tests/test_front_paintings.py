"""The paintings of the front page's band: the Database's own, one for each domain of the taxonomy.

The page draws them itself (aibd/paintings, scripts/build_banner.py); a still picture of each
stands in the band first. A found painting would have a credit in the order of a Chicago note.
"""

import json
import subprocess
import sys

from aibd.front import (
    PACKAGE,
    ROOT,
    Painting,
    load_domain_paintings,
    load_outcome_taxonomy,
    load_painting,
    painting_caption,
    painting_note,
)


def test_each_domain_has_its_own_painting_with_a_still_picture() -> None:
    paintings = load_domain_paintings()
    assert set(paintings) == {domain.key for domain in load_outcome_taxonomy().domains}
    for key, painting in paintings.items():
        assert painting.own and painting.alt, key
        # The Database's own paintings have no credit: no tooltip and no note under the band.
        assert painting_note(painting) == "" and str(painting_caption(painting)) == ""
        for name in (
            f"domain-{key}-1440.webp",
            f"domain-{key}-2880.webp",
            f"domain-{key}-1440.jpg",
        ):
            assert (PACKAGE / "static" / "front" / name).is_file(), name
    first = load_painting()
    assert first.own and first.alt and painting_note(first) == ""


def test_the_bands_scripts_match_their_sources() -> None:
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_banner.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_every_domain_and_planned_unit_has_a_painting_to_draw() -> None:
    sources = PACKAGE / "paintings"
    plan = json.loads((sources / "plan.json").read_text(encoding="utf-8"))
    ways = {source.stem for source in (sources / "ways").glob("*.glsl")}
    taxonomy = load_outcome_taxonomy()
    for domain in taxonomy.domains:
        assert plan[domain.number]["way"] in ways, domain.number
    assert {entry["way"] for entry in plan.values()} <= ways
    # The plan's numbers are numbers of the whole taxonomy, and the site's units are among them.
    tree = json.loads((sources / "taxonomy.json").read_text(encoding="utf-8"))
    numbers = {domain["number"]: domain["name"] for domain in tree}
    # The painting of the whole Database has the number 0 in the plan.
    assert plan["0"]["general"] and plan["0"]["way"] in ways
    numbers["0"] = ""
    for domain in tree:
        for unit in domain["units"]:
            numbers[unit["number"]] = unit["name"]
            numbers.update({part["number"]: part["name"] for part in unit["parts"]})
    assert set(plan) <= set(numbers)
    for domain in taxonomy.domains:
        assert numbers[domain.number] == domain.name
        for unit in domain.units:
            assert numbers[unit.number] == unit.name, unit.number
    for source in (sources / "ways").glob("*.glsl"):
        assert "vec3 painting(vec2 p, float aspect)" in source.read_text(
            encoding="utf-8"
        ), source.name


def test_a_found_paintings_credit_is_a_note_in_chicagos_order() -> None:
    marc = Painting(
        artist="Franz Marc",
        title="Vögel",
        title_language="de",
        title_in_english="Birds",
        date="1914",
        medium="oil on canvas",
        dimensions="109 × 100 cm",
        collection="Städtische Galerie im Lenbachhaus und Kunstbau",
        city="Munich",
        accession="G 17489",
        url="https://www.lenbachhaus.de/digital/sammlung-online/detail/voegel-30015046",
        part="detail",
        image_source="https://commons.wikimedia.org/wiki/File:Franz_Marc_-_V%C3%B6gel.jpg",
        license="Public domain",
    )
    assert painting_note(marc) == (
        "Franz Marc, Vögel [Birds] (detail), 1914, oil on canvas, 109 × 100 cm, "
        "Städtische Galerie im Lenbachhaus und Kunstbau, Munich, G 17489, "
        "https://www.lenbachhaus.de/digital/sammlung-online/detail/voegel-30015046."
    )
    assert str(painting_caption(marc)).startswith(
        'Franz Marc, <a href="https://www.lenbachhaus.de/digital/sammlung-online/detail/voegel-30015046">'
        '<cite lang="de">Vögel</cite></a> [Birds] (detail), 1914, '
    )


def test_a_credit_leaves_out_what_the_holder_does_not_give() -> None:
    klee = Painting(
        artist="Paul Klee",
        title="Burg und Sonne",
        title_language="de",
        title_in_english="Castle and Sun",
        date="1928",
        medium="oil on canvas",
        collection="private collection",
        part="detail",
        image_source="https://commons.wikimedia.org/wiki/File:Paul_Klee,_Burg_und_Sonne.jpg",
        license="Public domain",
    )
    assert painting_note(klee) == (
        "Paul Klee, Burg und Sonne [Castle and Sun] (detail), 1928, oil on canvas, private collection."
    )
    assert str(painting_caption(klee)) == (
        'Paul Klee, <cite lang="de">Burg und Sonne</cite> [Castle and Sun] (detail), 1928, '
        "oil on canvas, private collection."
    )
