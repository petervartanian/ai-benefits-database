from copy import deepcopy
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path

import pytest

from aibd.build import build, field_answer_html, paragraphs
from aibd.requirements import (
    CASE_KEYS,
    INTERNAL_KEYS,
    CaseProfile,
    load_requirement_catalog,
    migrate_snapshot,
)
from tests.test_models import base

DATA = Path(__file__).resolve().parents[1] / "data"


def test_embedded_identity_marks_preserve_text_and_escape_source_markup():
    country = str(field_answer_html("United Kingdom <unknown>", "places[]"))
    assert "../flags/united-kingdom.png" in country
    assert "United Kingdom" in country and "&lt;unknown&gt;" in country
    assert "<unknown>" not in country
    organization = str(field_answer_html("Microsoft: developer.", "actors[]"))
    assert "../logos/" in organization and "Microsoft" in organization
    assert ": developer." in organization
    assert str(field_answer_html("Microsoft", "purpose")) == "Microsoft"


def test_reviewed_account_keeps_its_trial_paragraphs():
    record = next(
        r
        for r in json.loads((DATA / "records.json").read_text())
        if r["id"] == "AIBD-0042"
    )
    rendered = paragraphs(record["account"])
    assert len(rendered) == 4
    assert rendered[0].startswith("Researchers at BenevolentAI")
    assert rendered[1].startswith("In ACTT-2")
    assert rendered[2].startswith("COV-BARRIER")
    assert "The subsequent RECOVERY trial" in rendered[3]


class AssessmentFields(HTMLParser):
    def __init__(self):
        super().__init__()
        self.keys = []
        self.text = []
        self.details_depth = 0
        self.answers_hidden_in_details = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "details":
            self.details_depth += 1
        if "field-answer" in attributes.get("class", "").split() and self.details_depth:
            self.answers_hidden_in_details.append(attributes)
        if "data-field-key" in attributes:
            self.keys.append(attributes["data-field-key"])

    def handle_endtag(self, tag):
        if tag == "details":
            self.details_depth -= 1

    def handle_data(self, data):
        self.text.append(data)


@pytest.mark.parametrize("complete", [False, True])
def test_assessment_preserves_public_fields_and_redacts_private_values(
    tmp_path, complete
):
    record = base(unexpected=False)
    records_path = tmp_path / "records.json"
    records_path.write_text(json.dumps([record]), encoding="utf-8")
    catalog = load_requirement_catalog(DATA / "requirements.json")
    profiles, collections = migrate_snapshot([record], catalog)
    profile = profiles.profiles[0].model_dump(mode="json")
    withheld = {
        "state": "withheld",
        "value": {"kind": "text", "text": "SECRET_PAYLOAD"},
        "reason": "SECRET_REASON",
        "provenance": {"kind": "curatorial", "basis": "SECRET_PROVENANCE"},
        "review_state": "reviewed",
        "coverage": "complete",
    }
    profile["fields"]["systems[].model_name"] = deepcopy(withheld)
    for key in INTERNAL_KEYS:
        profile["fields"][key] = deepcopy(withheld)
    profile["fields"]["outcomes[].distribution"] = {
        "state": "value_present",
        "value": {
            "kind": "structured",
            "data": {
                "visible": "Public value <with brackets>",
                "nested": [
                    "Public nested value",
                    deepcopy(withheld),
                    {"visibility": "internal", "text": "SECRET_NESTED"},
                ],
            },
        },
        "provenance": {
            "kind": "source_review",
            "basis": "Public evidence notes",
            "source_refs": profile["source_ids"],
            "reviewed_on": "2026-10-25",
        },
        "review_state": "reviewed",
        "coverage": "partial",
        "display": {
            "answer": "Public value <with brackets>",
            "editor_note": "Qualified <note> with meaningful uncertainty.",
        },
    }
    if complete:
        for resolution in [*profile["families"].values(), *profile["fields"].values()]:
            resolution.update(review_state="reviewed", coverage="complete")
            if resolution["state"] == "not_assessed":
                resolution.update(
                    state="not_reported",
                    reason="The reviewed source does not report this information.",
                )
            if not resolution.get("provenance"):
                resolution["provenance"] = {
                    "kind": "source_review",
                    "basis": "The test source was reviewed.",
                    "source_refs": profile["source_ids"],
                    "reviewed_on": "2026-10-25",
                }
        profile["curation_complete"] = True
    profiles.profiles[0] = CaseProfile.model_validate_json(json.dumps(profile))
    (tmp_path / "profiles.json").write_text(
        profiles.model_dump_json(exclude_none=True), encoding="utf-8"
    )
    (tmp_path / "collections.json").write_text(
        collections.model_dump_json(exclude_none=True), encoding="utf-8"
    )

    out = tmp_path / "site"
    build(records_path, out, DATA / "taxonomy.json", DATA / "site.json")
    legacy_page = (out / "benefit/AIBD-0001.assessment.html").read_text()
    page = (out / "benefit/AIBD-0001.html").read_text()
    assert "url=AIBD-0001.html#field-profile" in legacy_page
    assert 'rel="canonical"' in legacy_page
    assert len(legacy_page) < 2000
    assert 'href="AIBD-0001.assessment.html"' not in page
    assert 'id="field-profile"' in page
    assert 'href="AIBD-0001.json"' in page
    assert 'href="../fields.html"' in page
    assert "benefit.css?v=" in page
    # Review notes and symbols stay in the data; the page shows answers in words.
    assert '<details class="field-review">' not in page
    assert "review-symbol" not in page

    parsed = AssessmentFields()
    parsed.feed(page)
    assert not parsed.answers_hidden_in_details
    # A field appears once at most, and only public fields appear.
    assert len(parsed.keys) == len(set(parsed.keys))
    assert set(parsed.keys) <= CASE_KEYS - INTERNAL_KEYS
    assert "outcomes[].distribution" in parsed.keys
    rendered_text = " ".join(parsed.text)
    assert "Public value <with brackets>" in rendered_text
    assert "Editor’s note." in rendered_text
    assert "Qualified <note> with meaningful uncertainty." in rendered_text
    assert "Withheld from the published benefit" not in rendered_text
    assert "Public evidence notes" not in rendered_text
    assert "Coverage" not in rendered_text
    assert 'class="profile-definition"' not in page
    assert 'class="profile-review"' not in page
    assert 'class="profile-evidence"' not in page
    exported = json.loads((out / "benefit/AIBD-0001.json").read_text())
    assert "summary" not in exported["profile"]
    assert "Public evidence notes" in json.dumps(exported)
    assert "SECRET" not in unescape(page)
    assert "<with brackets>" not in page
    assert "<note>" not in page
