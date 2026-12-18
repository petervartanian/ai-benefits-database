"""The published collections from which entries were taken: who selected an entry, apart from who wrote its sources."""

from __future__ import annotations

import re

# A phrase in a source's citation -> the collection's name. The first match for a source wins.
COLLECTIONS: tuple[tuple[str, str], ...] = (
    (r"Innovate for Impact", "ITU, AI for Good: Innovate for Impact"),
    (r"United Nations Activities on Artificial Intelligence", "ITU, United Nations Activities on Artificial Intelligence"),
    (r"AI for Good Impact Awards", "ITU, AI for Good Impact Awards"),
    (r"IRCAI", "IRCAI, Global Top 100"),
    (r"IndiaAI Mission", "IndiaAI Mission, casebooks"),
    (r"UNICEF Venture Fund", "UNICEF Venture Fund"),
    (r"GSMA", "GSMA"),
    (r"Local Government Association", "Local Government Association, bank of AI case studies"),
    (r"fAIr LAC", "Inter-American Development Bank, fAIr LAC"),
    (r"Google\.org", "Google.org"),
)


def selected_by(record) -> list[str]:
    """The collections whose publications carry this entry, in the order of its sources."""
    names: list[str] = []
    for source in record.evidence:
        for pattern, name in COLLECTIONS:
            if re.search(pattern, source.citation or ""):
                if name not in names:
                    names.append(name)
                break
    return names
