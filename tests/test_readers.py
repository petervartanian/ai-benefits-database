"""The reader downloads follow their published specification."""

from types import SimpleNamespace

from aibd.readers import EMPTY, READERS, UNCHECKED, unchecked

KNOWN = {
    "purpose",
    "later",
    "savings",
    "independent_review",
    "deployment",
    "groups",
    "status",
}


def test_every_reader_names_its_document():
    for slug, reader in READERS.items():
        for key in (
            "label",
            "reader",
            "document",
            "date",
            "section",
            "url",
            "passage",
            "scope",
            "columns",
        ):
            assert reader.get(key), (slug, key)
        assert reader["url"].startswith("https://"), slug


def test_every_column_has_a_known_source():
    for slug, reader in READERS.items():
        headers = [column[0] for column in reader["columns"]]
        assert len(headers) == len(set(headers)), slug
        for column in reader["columns"]:
            assert 2 <= len(column) <= 3, (slug, column)
            kind, _, key = column[1].partition(":")
            assert (kind in {"csv", "profile", "mode"} and key) or column[1] in KNOWN, (
                slug,
                column,
            )


def _profile(**states):
    return SimpleNamespace(
        fields={key: SimpleNamespace(review_state=s) for key, s in states.items()}
    )


def test_unread_questions_read_not_checked():
    profile = _profile(
        **{"outcomes[].tradeoffs": "not_assessed", "human_oversight": "reviewed"}
    )
    never = SimpleNamespace(later=None)
    looked = SimpleNamespace(later=SimpleNamespace(status="unknown"))
    assert unchecked("later", never, profile)
    assert not unchecked("later", looked, profile)
    assert unchecked("mode:pharmakon", never, profile)
    assert unchecked("mode:obelus", never, profile)
    assert unchecked("profile:ai_contribution", never, profile)
    assert not unchecked("profile:human_oversight", never, profile)
    assert unchecked("csv:design", never, profile)
    assert not unchecked("csv:developer", never, profile)
    assert UNCHECKED != EMPTY
