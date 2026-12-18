"""The database's own terms as a SKOS vocabulary, each with a permanent address.

The grades of evidence, the broad benefits, the statuses and the kinds of beneficiary are the
values that the data files use. Here each is a concept with its label and, where the database has
approved one, its definition, word for word. Nothing is defined here for the first time.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .discovery import AUTHOR_ORCID, TEXTS

FILE = "vocabulary.jsonld"
BASE = "https://w3id.org/aibd/" + FILE
GRADES = ("found", "studied", "reported", "claimed")
STATUS_ORDER = ("intended", "tested", "mixed", "reported", "unclear")


def _grade_definitions(texts: dict) -> dict[str, str]:
    """The approved sentence that defines each grade."""
    found = {}
    for sentence in texts["characteristic"]:
        match = re.match(r"The grade “(\w+)” means that (.+)$", sentence)
        if match:
            found[match.group(1)] = sentence
    return found


# The same word can be a grade and a status, so each address carries the name of its kind.
KINDS = {
    "grades": "grade",
    "broad-benefits": "benefit",
    "statuses": "status",
    "beneficiaries": "beneficiary",
}


def _concept(
    scheme: str,
    key: str,
    label: str,
    definition: str | None = None,
    order: int | None = None,
) -> dict:
    return {
        "@id": f"{BASE}#{KINDS[scheme]}-{key}",
        "@type": "skos:Concept",
        "skos:inScheme": {"@id": f"{BASE}#{scheme}"},
        "skos:topConceptOf": {"@id": f"{BASE}#{scheme}"},
        "skos:prefLabel": {"@value": label, "@language": "en"},
        "skos:notation": key,
        **(
            {"skos:definition": {"@value": definition, "@language": "en"}}
            if definition
            else {}
        ),
        **({"schema:position": order} if order is not None else {}),
    }


def vocabulary(
    site, categories, statuses: dict[str, str], groups: dict[str, str]
) -> dict:
    """Four concept schemes: grades, broad benefits, statuses and kinds of beneficiary."""
    texts = json.loads(TEXTS.read_text(encoding="utf-8"))
    grades = _grade_definitions(texts)
    schemes = [
        ("grades", "Grades of evidence", None),
        ("broad-benefits", "Broad benefits", None),
        ("statuses", "Statuses of a benefit", None),
        ("beneficiaries", "Kinds of beneficiary", None),
    ]
    concepts = [
        *(
            _concept("grades", key, key.capitalize(), grades.get(key), order)
            for order, key in enumerate(GRADES, 1)
        ),
        *(
            _concept("broad-benefits", key, name, definition)
            for key, name, definition, _harm in categories
        ),
        *(
            _concept("statuses", key, statuses[key], None, order)
            for order, key in enumerate(STATUS_ORDER, 1)
            if key in statuses
        ),
        *(
            _concept("beneficiaries", key, word[0].upper() + word[1:])
            for key, word in groups.items()
        ),
    ]
    return {
        "@context": {
            "skos": "http://www.w3.org/2004/02/skos/core#",
            "dct": "http://purl.org/dc/terms/",
            "schema": "https://schema.org/",
        },
        "@graph": [
            *(
                {
                    "@id": f"{BASE}#{key}",
                    "@type": "skos:ConceptScheme",
                    "skos:prefLabel": {"@value": label, "@language": "en"},
                    "dct:title": {
                        "@value": f"{site.name}: {label[0].lower() + label[1:]}",
                        "@language": "en",
                    },
                    "dct:creator": {"@id": AUTHOR_ORCID},
                    "dct:license": {"@id": str(site.license_url)},
                    "dct:isPartOf": {"@id": "https://w3id.org/aibd/"},
                    **(
                        {"skos:definition": {"@value": note, "@language": "en"}}
                        if note
                        else {}
                    ),
                }
                for key, label, note in schemes
            ),
            *concepts,
        ],
    }


def write_vocabulary(out: Path, site, categories, statuses, groups) -> Path:
    path = out / FILE
    path.write_text(
        json.dumps(
            vocabulary(site, categories, statuses, groups), ensure_ascii=False, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    return path
