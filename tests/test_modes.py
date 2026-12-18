import pytest
from pathlib import Path

from aibd.modes import (
    FUNCTIONS,
    GROUPS,
    MODE_NAV,
    MODE_PROMPT,
    MODES,
    NOTES,
    OLD_LETTERS,
    body_of,
    currency_of,
    note_colors,
    _contrast,
)


@pytest.mark.parametrize(
    ("amount", "place", "code"),
    [
        ("US $49 million", None, "USD"),
        ("$12,950", None, "USD"),
        ("NT$3,600", None, "TWD"),
        ("3,600元 (New Taiwan dollars)", None, "TWD"),
        ("R$ 39 milhões", None, "BRL"),
        ("£2.5m per year", None, "GBP"),
        ("40 millions d’euros", None, "EUR"),
        ("half a billion Danish crowns (approximately 70 million euros)", None, "DKK"),
        ("11만 8000원", None, "KRW"),
        ("Rs 79.5 lakh", None, "INR"),
        ("15 million Cedis", None, "GHS"),
        ("4億円超", None, "JPY"),
        ("NOK 2 million", None, "NOK"),
        ("12 million kr", "Oslo, Norway", "NOK"),
    ],
)
def test_currency_comes_from_the_amount_itself(amount, place, code):
    assert currency_of(amount, place) == code


def test_every_note_color_reads_at_four_and_a_half_to_one():
    for code in NOTES:
        colors = note_colors(code)
        assert _contrast(colors["ink"], colors["tint"]) >= 4.5, code


def test_body_is_the_head_of_a_citation():
    assert (
        body_of(
            "U.S. Food and Drug Administration, Center for Devices and Radiological Health. 510(k) summary"
        )
        == "U.S. Food and Drug Administration"
    )
    assert (
        body_of(
            "RDW (Rijksdienst voor het Wegverkeer, Netherlands Vehicle Authority). Toelichting"
        )
        == "RDW"
    )
    assert (
        body_of("Board of Audit and Inspection of Korea (감사원). 감사보고서")
        == "Board of Audit and Inspection of Korea"
    )


def test_modes_have_unique_slugs_and_plain_subtitles():
    slugs = [mode["slug"] for mode in MODES]
    assert len(slugs) == len(set(slugs)) == 30
    for mode in MODES:
        assert " and " not in mode["subtitle"] and " or " not in mode["subtitle"]


def test_fructus_band_keeps_the_amount_and_its_description():
    # The note's colors once overwrote the description with a color code.
    import json
    from pathlib import Path

    from aibd.models import Record
    from aibd.modes import mode_fields

    records = json.loads(
        (Path(__file__).resolve().parents[1] / "data" / "records.json").read_text(
            encoding="utf-8"
        )
    )
    checked = 0
    for raw in records:
        record = Record.model_validate(raw)
        if not record.value:
            continue
        band = mode_fields(record, None, {}, []).get("fructus")
        if band:
            assert band["amount"] == record.value.amount
            assert band["what"] == record.value.what
            assert not str(band["what"]).startswith("#")
            checked += 1
    assert checked >= 20


def test_every_mode_reads_as_one_sentence_in_the_menu():
    # The menu opens on "I want to…", and each Mode finishes the sentence. At 30
    # characters a line still fits the masthead at 1024 pixels and on a 360-pixel phone.
    assert MODE_PROMPT == "I need to…"
    readers = [mode["reader"] for mode in MODES]
    assert len(set(readers)) == len(readers)
    for reader in readers:
        assert reader.startswith(("a ", "an ")) and len(reader) <= 20 and reader.islower(), reader
    picks = [mode["pick"] for mode in MODES]
    assert len(set(picks)) == len(picks)
    for pick in picks:
        assert not pick.startswith(("I ", "to ")), pick
        assert pick[0].islower() and len(pick) <= 30 and not pick.endswith("."), pick


def test_fructus_amounts_read_by_hand_belong_to_bands_in_other_currencies():
    # Each hand-read amount converts a band that is not already in US dollars, and it
    # states a number or a range, so that the dollar view never invents a sum.
    import json
    from pathlib import Path

    from aibd.modes import VALUE_CURRENCIES, currency_of

    root = Path(__file__).resolve().parents[1]
    amounts = json.loads((root / "data/fructus-amounts.json").read_text())
    records = {r["id"]: r for r in json.loads((root / "data/records.json").read_text())}
    for record_id, stated in amounts.items():
        if record_id.startswith("_"):
            continue
        record = records[record_id]
        code = VALUE_CURRENCIES.get(record_id) or currency_of(
            record["value"]["amount"], record.get("location")
        )
        assert code and code != "USD", record_id
        assert "value" in stated or ("lower" in stated and "upper" in stated), record_id


def test_letters_follow_menu_order_and_the_address_script_agrees():
    letters = [mode["letter"] for mode in MODES]
    # Letters are written by hand, unique, in menu order, and may leave gaps where a Mode went.
    assert len(set(letters)) == len(letters)
    # After Z the letters are the small Greek ones, which follow the Latin letters in code order too.
    assert all(letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZαβγδεζηθικλμνξοπρστυφχψω" and len(letter) == 1 for letter in letters)
    assert letters == sorted(letters)
    assert letters[-6:] == ["Y", "Z", "α", "β", "γ", "δ"]
    # The menu groups the Modes by question. A Mode added later takes the next letter and may join an earlier group.
    assert sorted(mode["slug"] for mode in MODES) == sorted(slug for _, slugs in GROUPS for slug in slugs)
    script = (Path(__file__).resolve().parents[1] / "aibd/static/mode.js").read_text()
    new_map = ",".join(f"{mode['letter']}:'{mode['slug']}'" for mode in MODES)
    assert "var L = {" + new_map + "}" in script
    # An address written before 11 November 2026 (?mode=J) keeps its meaning for good: every
    # old letter stays in the script beside the new ones, and names the Mode that it named then.
    # The Modes that came after that day have no old letter.
    assert sorted(OLD_LETTERS.values()) == sorted(mode["slug"] for mode in MODES if mode["letter"] < "Y")
    assert OLD_LETTERS["J"] == "amicus" and OLD_LETTERS["E"] == "viator" and OLD_LETTERS["M"] == "pharmakon"
    old_map = ",".join(f"{letter}:'{slug}'" for letter, slug in sorted(OLD_LETTERS.items()))
    assert "O = {" + old_map + "}" in script
    assert "q.get('m')" in script and "q.get('mode')" in script
    # Nothing new is written with the old parameter.
    page_script = (Path(__file__).resolve().parents[1] / "aibd/static/app.js").read_text()
    assert "set('mode'" not in page_script and 'name = \'mode\'' not in page_script


def test_every_function_of_the_report_is_served_and_every_mode_serves_one():
    slugs = {mode["slug"] for mode in MODES}
    assert len(FUNCTIONS) == 9
    served = set()
    for function, modes in FUNCTIONS.items():
        assert modes, function
        assert set(modes) <= slugs, function
        served |= set(modes)
    assert served == slugs


def test_every_listed_mode_sits_in_one_group_and_pending_modes_stay_out_of_the_menu():
    listed = {mode["slug"] for mode in MODE_NAV}
    grouped = [slug for _, slugs in GROUPS for slug in slugs]
    assert len(grouped) == len(set(grouped))
    assert listed <= set(grouped)
    assert all(mode.get("pending") for mode in MODES if mode["slug"] not in listed)
    assert len(MODES) == 30
