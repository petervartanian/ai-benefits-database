"""Check a new headline and description of a benefit against docs/procedures/wording.md.

The guards find by pattern what a pattern can find. A "fault" holds a rewrite back. A
"check" is a candidate for a reader, who decides.

    uv run python scripts/wording_guards.py --patches FILE.json [--json OUT.json]

FILE.json is a list of objects with `id`, `headline`, `summary` and an optional `note`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from us_spelling import convert as to_us_spelling  # noqa: E402

log = logging.getLogger("aibd.wording")
RECORDS = ROOT / "data" / "records.json"
KNOWN = ROOT / "data" / "wording-known-names.json"
FLAGS = ROOT / "data" / "flags.json"
HEADLINE_MAX = 90
SUMMARY_MAX = 300
HEADLINE_WORDS = 20

MONTHS = (
    "January February March April May June July August September October November December"
).split()
MONTH = "(?:" + "|".join(MONTHS) + ")"
DAY_FIRST = re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)? (?:of )?{MONTH}\b")
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
AI_WORD = re.compile(r"\bAI\b|\bA\.I\.|\bartificial intelligence\b", re.IGNORECASE)
AI_SPELLED = re.compile(r"\bAI\b|\bA\.I\.")
AI_DENIED = re.compile(
    r"\b(?:not|no|neither|nor|never|whether|without|none|unclear|unknown)\b[^.!?]{0,90}?"
    r"(?:\bAI\b|\bA\.I\.|artificial intelligence|machine[- ]learning|deep[- ]learning"
    r"|neural network|language model|\bLLM\b)",
    re.IGNORECASE,
)
AI_GROUND = re.compile(
    r"\bAI\b|\bA\.I\.|artificial intelligence|machine[- ]learning|deep[- ]learning"
    r"|neural network|language model|\bLLM\b",
    re.IGNORECASE,
)
NUMBER = re.compile(r"\d[\d,.]*\d|\d")
NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
    "thirteen": "13", "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17",
    "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30", "forty": "40",
    "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90",
    "hundred": "100", "thousand": "1000", "million": "1000000", "billion": "1000000000",
    "half": "2", "third": "3", "quarter": "4", "twice": "2", "double": "2", "doubled": "2",
    "first": "1", "second": "2", "single": "1", "once": "1", "dozen": "12", "zero": "0",
}  # fmt: skip
CAPITALIZED = re.compile(r"(?<![\w’'-])[A-ZÀ-ÖØ-Þ][\w’'.-]*")
SENTENCE_START = re.compile(
    r"(?:^|(?<=[.!?]) +|(?<=[.!?][”\"]) +)([“\"(]?[A-ZÀ-ÖØ-Þ][\w’'-]*)"
)
TRANSLATION = re.compile(r"\(“[^”]{1,80}”\)")
HEADLINE_MARKS = re.compile(r"[:;()“”\"*]|—| – | - ")
INTENSIFIERS = (
    "significantly dramatically remarkably crucial critical pivotal key vital comprehensive "
    "groundbreaking revolutionary revolutionizes revolutionize game-changing cutting-edge "
    "state-of-the-art seamlessly robust notably truly really very highly greatly actually "
    "genuinely streamline streamlines leverages leverage showcases showcase unprecedented"
).split()
MARKETING = re.compile(r"\bAI[- ](?:powered|driven|enabled|based)\b", re.IGNORECASE)
ANTITHESIS = re.compile(
    r"\brather than\b|\binstead of\b|, not \b|\bnot only\b|\bnot just\b"
)
CONTRACTION = re.compile(r"\b\w+(?:n[’']t|[’'](?:re|ve|ll|d|m))\b")
SAYING = (
    "say says said report reports reported find finds found show shows showed shown "
    "state states stated note notes noted conclude concludes concluded estimate estimates "
    "estimated mean means meant claim claims claimed believe believes believed confirm "
    "confirms confirmed announce announces announced explain explains explained"
).split()
NO_THAT = re.compile(
    r"\b(" + "|".join(SAYING) + r")\s+(?!that\b)"
    r"(it|its|he|she|they|their|his|her|there|this|these|those|the \w+ (?:is|was|are|were|has|had|will|can|could)\b)"
)
TACKED_ON = re.compile(
    r", (?:and|so|but) (?:it|its|he|she|they|the|this|that|a|an|after|when)\b"
    r"|, (?:with|which|including|allowing|enabling|making|leading|resulting)\b"
)
COMMA_GLOSS = re.compile(
    r"\b[A-ZÀ-ÖØ-Þ][\w’'.-]+(?: (?:de|da|do|del|of|the|[A-ZÀ-ÖØ-Þ][\w’'.-]+)){0,5}, (?:a|an|the) [^,.]{3,70},"
)
DOCUMENT_SUBJECT = re.compile(
    r"\b(?:study|studies|report|paper|document|article|review|analysis|audit|trial|evaluation|data|record|entry)"
    r" (?:says|said|states|stated|argues|argued|finds|found|concludes|concluded|notes|noted|claims|claimed)\b",
    re.IGNORECASE,
)
STAND = re.compile(r"\b(?:stand|stands|stood|standing)\b")
THREE_NOUNS_HINT = re.compile(
    r"\b[A-Z][a-z]+ [A-Z][a-z]+ (?:spokesperson|representative|official|staff|team|system|platform|model)\b"
)
OPENING_CLAUSE = re.compile(
    r"(?:After|With|In|When|Within|As|By|Using|Through|Thanks to|During|At|On)\b[^,]*, "
)
OWNED_AI = re.compile(r"\b(?:ChatGPT|Gemini|Copilot|Claude|Siri|Alexa)[’']s AI\b")
NAME_BEFORE_NOUN = re.compile(
    r"\b(?:A|An|The|a|an|the) ([A-Z][A-Za-z]+) (?:AI|model|models|system|systems|tool|tools|app|"
    r"camera|cameras|user|users|spokesperson|official|officials|team|platform|software|"
    r"engineer|engineers|researcher|researchers|employee|employees|study|report|trial)\b"
)
BARE_RELATIVE = re.compile(
    r"\b(?:[a-z]{3,}) (?:it|he|she|they) (?:never |had |has |have |also )?[a-z]+(?:ed|es|s)\b"
)
INITIALS = re.compile(r"(?:[A-Z]\.)+[A-Z]")
ORDINAL_OR_CODE = re.compile(r"^(?:911|999|112|24/7|3D|4G|5G)$")


@dataclass
class Verdict:
    """What the guards found for one benefit."""

    id: str
    faults: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)

    @property
    def held(self) -> bool:
        return bool(self.faults)


def load_known() -> set[str]:
    """Every name that a headline may use: the list in the data folder and the countries."""
    known: set[str] = set()
    for key, names in json.loads(KNOWN.read_text(encoding="utf-8")).items():
        if isinstance(names, list):
            known.update(names)
    if FLAGS.exists():
        known.update(json.loads(FLAGS.read_text(encoding="utf-8")))
    return known


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [str(value)]
    return []


def entry_text(record: dict[str, Any]) -> str:
    """Everything that the entry says, as one text against which a rewrite is checked."""
    parts = _strings({k: v for k, v in record.items() if k != "revisions"})
    for raw in ISO_DATE.findall(" ".join(parts)):
        try:
            day = dt.date.fromisoformat(raw)
        except ValueError:
            continue
        parts.append(f"{MONTHS[day.month - 1]} {day.day}, {day.year}")
    return " \n".join(parts)


def _plain_number(token: str) -> str:
    token = token.rstrip(".,").replace(",", "")
    if "." in token:
        token = token.rstrip("0").rstrip(".")
    return token.lstrip("0") or "0"


def numbers_in(text: str, with_words: bool = False) -> set[str]:
    """The figures of a text, without separators; number words count when asked."""
    found = {_plain_number(m) for m in NUMBER.findall(text)}
    if with_words:
        for word in re.findall(r"[A-Za-z]+", text):
            if word.lower() in NUMBER_WORDS:
                found.add(NUMBER_WORDS[word.lower()])
    return found


def unsupported_numbers(new: str, entry: str) -> list[str]:
    have = numbers_in(entry, with_words=True)
    return sorted(
        n for n in numbers_in(new) if n not in have and not ORDINAL_OR_CODE.match(n)
    )


def _names(text: str) -> list[str]:
    """Capitalized words and runs of them, without the first word of each sentence."""
    starts = {
        m.start(1) + (1 if m.group(1)[0] in '“"(' else 0)
        for m in SENTENCE_START.finditer(text)
    }
    runs: list[str] = []
    current: list[str] = []
    last_end = -2
    for match in CAPITALIZED.finditer(text):
        word = (
            match.group().rstrip(".").removesuffix("’s").removesuffix("'s").rstrip("’'")
        )
        if INITIALS.fullmatch(word):
            word += "."
        if match.start() in starts and (not current or match.start() - last_end > 1):
            if current:
                runs.append(" ".join(current))
                current = []
            last_end = -2
            continue
        if current and match.start() - last_end <= 1:
            current.append(word)
        else:
            if current:
                runs.append(" ".join(current))
            current = [word]
        # A word that closes a sentence cannot join the first word of the next one.
        closes = match.group().endswith(".") and not word.endswith(".")
        last_end = -2 if closes else match.end()
    if current:
        runs.append(" ".join(current))
    return [r for r in runs if r]


def unknown_headline_names(headline: str, known: set[str]) -> list[str]:
    """Capitalized words in a headline that the list of known names lacks."""
    out = []
    for run in _names(headline):
        words = [w for w in run.split() if not AI_SPELLED.match(w)]
        if run in known or " ".join(words) in known:
            continue
        if all(word in known for word in words):
            continue
        out.append(run)
    return out


def unsupported_names(new: str, entry: str, known: set[str]) -> list[str]:
    """Capitalized words in a description that neither the entry nor the known list has."""
    stripped = TRANSLATION.sub(" ", new)
    out = []
    for run in _names(stripped):
        words = run.split()
        if run in entry or run in known:
            continue
        if all(word in known or word in entry for word in words):
            continue
        out.append(run)
    return out


KNOWN_ADJECTIVES = {
    name
    for key, names in json.loads(KNOWN.read_text(encoding="utf-8")).items()
    if key
    in {"peoples_and_languages", "abbreviations", "us_states", "cities", "regions"}
    for name in names
}


def prose_checks(text: str) -> list[str]:
    """Candidates for a breach of the prose rules; a reader decides each."""
    found: list[str] = []
    if ";" in text:
        found.append("a semicolon")
    if "—" in text or " – " in text or " - " in text:
        found.append("a dash")
    for pattern, label in (
        (ANTITHESIS, "an antithesis"),
        (CONTRACTION, "a contraction"),
        (NO_THAT, "a verb of saying without “that”"),
        (TACKED_ON, "a clause that hangs behind a comma"),
        (COMMA_GLOSS, "a name followed by a comma and its explanation"),
        (DOCUMENT_SUBJECT, "a document as the subject of a verb of saying"),
        (STAND, "“stand” for a thing"),
        (MARKETING, "“AI-powered” or the like"),
    ):
        match = pattern.search(text)
        if match:
            found.append(f"{label}: “{match.group().strip()}”")
    for match in NAME_BEFORE_NOUN.finditer(text):
        if match.group(1) not in KNOWN_ADJECTIVES:
            found.append(f"a name in front of a noun: “{match.group().strip()}”")
            break
    bare = BARE_RELATIVE.search(text)
    if bare and not re.search(
        r"\b(?:that|which|who|whom|when|where|after|before|because|although|while|if|and|but|as|since|until|once)\s+"
        + re.escape(bare.group().split(" ", 1)[1]),
        text,
    ):
        found.append(f"a relative clause without “that”: “{bare.group()}”")
    lowered = re.findall(r"[a-z-]+", text.lower())
    loud = sorted({w for w in lowered if w in INTENSIFIERS})
    if loud:
        found.append("an intensifier or a marketing word: " + ", ".join(loud))
    if to_us_spelling(text) != text:
        found.append("a British spelling")
    if re.search(r"”[.,]", text):
        found.append("a period or comma outside a closing quotation mark")
    if re.search(r"\b[A-Za-z]+, (?:[A-Za-z-]+ ){1,3}(?:and|or) [A-Za-z]", text):
        found.append("a list without its serial comma")
    return found


def ai_grounds(record: dict[str, Any]) -> bool:
    """Whether a headline may say “AI”: a source calls the system AI, or it learns from data."""
    if (record.get("learns_from_data") or {}).get("value") == "shown":
        return True
    # Another system's harm on record and other teams' studies are no ground for this one.
    own = {
        key: value
        for key, value in record.items()
        if key not in {"revisions", "paired_incident", "registry_ids", "replication"}
    }
    own["replication"] = {
        key: value
        for key, value in (record.get("replication") or {}).items()
        if key != "echoes"
    }
    for text in _strings(own):
        if text.startswith("http"):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if AI_GROUND.search(sentence) and not AI_DENIED.search(sentence):
                return True
    return False


def headline_verdict(
    headline: str,
    entry: str,
    known: set[str],
    note: str = "",
    grounds: bool = True,
) -> tuple[list[str], list[str]]:
    faults: list[str] = []
    checks: list[str] = []
    if len(headline) > HEADLINE_MAX:
        faults.append(
            f"the headline has {len(headline)} characters (limit {HEADLINE_MAX})"
        )
    if len(headline.split()) > HEADLINE_WORDS:
        faults.append(
            f"the headline has {len(headline.split())} words (limit {HEADLINE_WORDS})"
        )
    if headline.rstrip().endswith("."):
        faults.append("the headline ends with a period")
    mark = HEADLINE_MARKS.search(headline)
    if mark:
        faults.append(
            f"the headline has a mark that the rules exclude: “{mark.group().strip()}”"
        )
    if OPENING_CLAUSE.match(headline):
        faults.append("the headline opens with a clause before a comma")
    elif "," in re.sub(r"(?<=\d),(?=\d)", "", headline):
        checks.append("the headline has a comma: is a clause behind it?")
    owned = OWNED_AI.search(headline)
    if owned:
        checks.append(
            f"the headline gives an AI system an AI of its own: “{owned.group()}”"
        )
    ai = AI_WORD.search(headline)
    if not ai and grounds:
        faults.append("the headline has no “AI”, and the entry gives a ground for it")
    elif not ai:
        (checks if note.strip() else faults).append(
            "the headline has no “AI”: no source calls the system AI, and the entry "
            "does not show that it learns from data"
        )
    elif not grounds:
        checks.append("the headline says “AI”, and the entry gives no ground for it")
    elif ai.start() > len(headline) / 2:
        faults.append("“AI” comes after the middle of the headline")
    if ai and not grounds and ai.start() > len(headline) / 2:
        faults.append("“AI” comes after the middle of the headline")
    names = unknown_headline_names(headline, known)
    if names:
        faults.append(
            "the headline has a name that the known list lacks: " + ", ".join(names)
        )
    numbers = unsupported_numbers(headline, entry)
    if numbers:
        faults.append(
            "the headline has a figure that the entry lacks: " + ", ".join(numbers)
        )
    if DAY_FIRST.search(headline) or ISO_DATE.search(headline):
        faults.append("the headline has a date in another order than the American one")
    checks += ["headline: " + c for c in prose_checks(headline)]
    return faults, checks


def summary_verdict(
    summary: str, entry: str, known: set[str]
) -> tuple[list[str], list[str]]:
    faults: list[str] = []
    checks: list[str] = []
    if len(summary) > SUMMARY_MAX:
        faults.append(
            f"the description has {len(summary)} characters (limit {SUMMARY_MAX})"
        )
    if not summary.rstrip().endswith((".", ".”", ")")):
        faults.append("the description does not end with a period")
    if "*" in summary:
        faults.append("the description has an asterisk")
    numbers = unsupported_numbers(summary, entry)
    if numbers:
        faults.append(
            "the description has a figure that the entry lacks: " + ", ".join(numbers)
        )
    names = unsupported_names(summary, entry, known)
    if names:
        faults.append(
            "the description has a name that the entry lacks: " + ", ".join(names)
        )
    if DAY_FIRST.search(summary) or ISO_DATE.search(summary):
        faults.append(
            "the description has a date in another order than the American one"
        )
    if len(re.findall(r"[.!?](?:”)?(?: |$)", summary)) > 3:
        checks.append("the description has more than 3 sentences")
    checks += ["description: " + c for c in prose_checks(summary)]
    return faults, checks


def verdict_for(
    patch: dict[str, Any], record: dict[str, Any], known: set[str]
) -> Verdict:
    """Check one benefit's new headline and description against its entry."""
    entry = entry_text(record)
    out = Verdict(id=patch["id"])
    note = patch.get("note") or ""
    for text, judge in (
        (patch.get("headline"), "headline"),
        (patch.get("summary"), "summary"),
    ):
        if not isinstance(text, str) or not text.strip():
            out.faults.append(f"the {judge} is empty")
            continue
        if judge == "headline":
            faults, checks = headline_verdict(
                text.strip(), entry, known, note, ai_grounds(record)
            )
        else:
            faults, checks = summary_verdict(text.strip(), entry, known)
        out.faults += faults
        out.checks += checks
    return out


def repeated_openings(
    patches: list[dict[str, Any]], words: int = 3, limit: int = 3
) -> list[str]:
    """Openings that more than `limit` headlines of one batch share."""
    seen: dict[str, list[str]] = {}
    for patch in patches:
        opening = " ".join((patch.get("headline") or "").split()[:words]).lower()
        seen.setdefault(opening, []).append(patch["id"])
    return [
        f"{len(ids)} headlines open with “{opening}”"
        for opening, ids in sorted(seen.items())
        if opening and len(ids) > limit
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--patches", type=Path, required=True)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    records = {r["id"]: r for r in json.loads(RECORDS.read_text(encoding="utf-8"))}
    patches = json.loads(args.patches.read_text(encoding="utf-8"))
    known = load_known()
    verdicts = []
    for patch in patches:
        if patch.get("id") not in records:
            log.error("no benefit with the number %s", patch.get("id"))
            continue
        verdicts.append(verdict_for(patch, records[patch["id"]], known))
    held = [v for v in verdicts if v.held]
    for v in verdicts:
        for fault in v.faults:
            print(f"FAULT {v.id} {fault}")
        for check in v.checks:
            print(f"CHECK {v.id} {check}")
    for line in repeated_openings(patches):
        print(f"CHECK batch {line}")
    log.info(
        "%d benefits read, %d held, %d with candidates for a reader",
        len(verdicts),
        len(held),
        sum(1 for v in verdicts if v.checks),
    )
    if args.json:
        args.json.write_text(
            json.dumps(
                [
                    {"id": v.id, "faults": v.faults, "checks": v.checks}
                    for v in verdicts
                ],
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
