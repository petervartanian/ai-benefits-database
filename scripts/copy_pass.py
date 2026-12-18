"""Copy pass over record prose: U.S. spellings, day-month-year dates, no pipeline words, no registry ids in prose.

Quotations, citations and source titles stay verbatim. Field limits are respected: a record whose
summary, headline or metric would break a limit is left as it was.

    uv run python scripts/copy_pass.py [--write]
"""

from __future__ import annotations

import copy
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUOTED = re.compile(
    r"“[^”]*”|\"[^\"]*\"|‘[^’]*’|(?<![A-Za-z0-9])'(?:[^']|'(?=[a-z]))*?'(?![A-Za-z0-9])"
)
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
ABBR = {
    "Jan": "January",
    "Feb": "February",
    "Mar": "March",
    "Apr": "April",
    "Jun": "June",
    "Jul": "July",
    "Aug": "August",
    "Sep": "September",
    "Sept": "September",
    "Oct": "October",
    "Nov": "November",
    "Dec": "December",
}
US_ORDER = re.compile(
    r"\b(" + "|".join(MONTHS) + r"|" + "|".join(ABBR) + r")\.? (\d{1,2}), (\d{4})\b"
)
SPELL = {
    "hypoglycaemia": "hypoglycemia",
    "hypoglycaemic": "hypoglycemic",
    "haemorrhage": "hemorrhage",
    "haemorrhagic": "hemorrhagic",
    "anaemia": "anemia",
    "oedema": "edema",
    "paediatric": "pediatric",
    "orthopaedic": "orthopedic",
    "oesophagus": "esophagus",
    "oesophageal": "esophageal",
    "ischaemic": "ischemic",
    "ischaemia": "ischemia",
    "leukaemia": "leukemia",
    "diarrhoea": "diarrhea",
    "foetal": "fetal",
    "foetus": "fetus",
    "aetiology": "etiology",
    "anaesthesia": "anesthesia",
    "anaesthetic": "anesthetic",
    "haematology": "hematology",
    "counselling": "counseling",
    "counsellor": "counselor",
    "analysed": "analyzed",
    "analyse": "analyze",
    "analysing": "analyzing",
    "regularise": "regularize",
    "regularised": "regularized",
    "per cent": "percent",
    "towards": "toward",
    "dialled": "dialed",
    "dialling": "dialing",
    "recognised": "recognized",
    "recognise": "recognize",
    "recognising": "recognizing",
    "cheque": "check",
    "cheques": "checks",
    "programme": "program",
    "programmes": "programs",
    "summarised": "summarized",
    "summarise": "summarize",
    "randomised": "randomized",
    "randomise": "randomize",
    "hospitalised": "hospitalized",
    "digitised": "digitized",
    "digitise": "digitize",
    "behavioural": "behavioral",
    "behaviour": "behavior",
    "behaviours": "behaviors",
    "prioritise": "prioritize",
    "prioritised": "prioritized",
    "prioritising": "prioritizing",
    "tumour": "tumor",
    "tumours": "tumors",
    "colour": "color",
    "colours": "colors",
    "labour": "labor",
    "favour": "favor",
    "favourable": "favorable",
    "licence": "license",
    "licences": "licenses",
    "grey": "gray",
    "catalogue": "catalog",
    "judgement": "judgment",
    "cancelled": "canceled",
    "travelled": "traveled",
    "travelling": "traveling",
    "modelling": "modeling",
    "modelled": "modeled",
    "signalling": "signaling",
    "signalled": "signaled",
    "labelled": "labeled",
    "labelling": "labeling",
    "fuelled": "fueled",
    "metres": "meters",
    "metre": "meter",
    "kilometres": "kilometers",
    "kilometre": "kilometer",
    "litres": "liters",
    "litre": "liter",
    "offence": "offense",
    "offences": "offenses",
    "enrol": "enroll",
    "enrolment": "enrollment",
    "fulfil": "fulfill",
    "whilst": "while",
    "amongst": "among",
    "ageing": "aging",
    "artefact": "artifact",
    "artefacts": "artifacts",
    "aluminium": "aluminum",
    "sulphur": "sulfur",
    "mould": "mold",
    "organisation": "organization",
    "organisations": "organizations",
    "organise": "organize",
    "organised": "organized",
    "organising": "organizing",
    "realise": "realize",
    "realised": "realized",
    "minimise": "minimize",
    "minimised": "minimized",
    "optimise": "optimize",
    "optimised": "optimized",
    "optimisation": "optimization",
    "utilise": "utilize",
    "utilised": "utilized",
    "authorise": "authorize",
    "authorised": "authorized",
    "criticise": "criticize",
    "criticised": "criticized",
    "emphasise": "emphasize",
    "emphasised": "emphasized",
    "specialise": "specialize",
    "specialised": "specialized",
    "stabilise": "stabilize",
    "stabilised": "stabilized",
    "characterise": "characterize",
    "characterised": "characterized",
    "localise": "localize",
    "localised": "localized",
    "mobilise": "mobilize",
    "mobilised": "mobilized",
    "neutralise": "neutralize",
    "neutralised": "neutralized",
    "normalise": "normalize",
    "normalised": "normalized",
    "practise": "practice",
    "practised": "practiced",
    "defence": "defense",
    "defences": "defenses",
    "centre": "center",
    "centres": "centers",
    "centred": "centered",
    "theatre": "theater",
    "fibre": "fiber",
    "manoeuvre": "maneuver",
    "neighbour": "neighbor",
    "neighbouring": "neighboring",
    "honour": "honor",
    "harbour": "harbor",
    "rumour": "rumor",
    "vapour": "vapor",
    "armour": "armor",
    "endeavour": "endeavor",
    "flavour": "flavor",
    "humour": "humor",
    "odour": "odor",
    "savour": "savor",
    "vigour": "vigor",
    "kerb": "curb",
    "tyre": "tire",
    "tyres": "tires",
    "pyjamas": "pajamas",
    "plough": "plow",
    "draught": "draft",
    "sceptical": "skeptical",
    "skilful": "skillful",
    "instalment": "installment",
    "jewellery": "jewelry",
    "storey": "story",
    "mum": "mom",
    "paralysed": "paralyzed",
    "paralyse": "paralyze",
}
CAPITAL_OK = {
    "hypoglycaemia",
    "hypoglycaemic",
    "haemorrhage",
    "anaemia",
    "oedema",
    "paediatric",
    "orthopaedic",
    "ischaemic",
    "leukaemia",
    "diarrhoea",
    "anaesthesia",
    "randomised",
    "hospitalised",
    "digitised",
    "behavioural",
    "counselling",
    "towards",
    "whilst",
    "amongst",
}
SPELL_RE = re.compile(
    r"\b(" + "|".join(sorted(map(re.escape, SPELL), key=len, reverse=True)) + r")\b"
)
SPELL_CAP_RE = re.compile(
    r"\b("
    + "|".join(w.capitalize() for w in sorted(CAPITAL_OK, key=len, reverse=True))
    + r")\b"
)
PIPELINE = [
    (re.compile(r"\bin any fetched source\b"), "in any source on file"),
    (re.compile(r"\bthe fetched sources\b"), "the sources"),
    (re.compile(r"\bfetched sources\b"), "sources on file"),
    (re.compile(r"\bthe fetched source\b"), "the source on file"),
    (re.compile(r"\bfetched source\b"), "source on file"),
    (re.compile(r"\bthe fetched texts?\b"), "the text on file"),
    (re.compile(r"\bfetched pages?\b"), "pages read"),
    (re.compile(r"\bfetched\b"), "read"),
    (re.compile(r"\bthe earlier verifier's reason\b"), "an earlier check of this case"),
    (re.compile(r"\bthe earlier verifier\b"), "an earlier check"),
    (re.compile(r"\bverifiers'\b"), "reviewers'"),
    (re.compile(r"\bverifier's\b"), "reviewer's"),
    (re.compile(r"\bverifiers\b"), "reviewers"),
    (re.compile(r"\bverifier\b"), "reviewer"),
    (
        re.compile(
            r"\b(?:Monitor )?(?:record|entry) (\d{4}-\d{2}-\d{2}-[0-9a-f]{4})\b"
        ),
        "entry",
    ),
]
HEADLINES = {
    "AIBD-0383": "Sky Sentinel AI turret may have downed four Shahed drones",
    "AIBD-0249": "AI crossing cameras to alert train drivers at Nonsan and Boseong",
    "AIBD-0235": "AI triage of abuse imagery under test to find victims faster",
    "AIBD-0009": "AI intrusion alert stops Kamrup Express as about 60 elephants cross",
    "AIBD-0087": "CGU's ALICE alert leads to a R$100 million cut in a road-works tender",
    "AIBD-0209": "Saronic Corsair sea drone picks up two Apache crew off Oman",
    "AIBD-0246": "Odakyu to brake trains when cameras see someone inside a crossing",
}
METRICS = {
    "AIBD-0322": "2.0-5.0 kg per plant against 0.5 kg",
    "AIBD-0143": "5-15% lower errors than IFS",
    "AIBD-0163": "at least £30m a year in avoided imbalance costs",
    "AIBD-0231": None,
    "AIBD-0304": None,
    "AIBD-0368": None,
    "AIBD-0381": None,
    "AIBD-0383": None,
    "AIBD-0384": None,
}
FIELDS = (
    "title",
    "summary",
    "headline",
    "metric",
    "account",
    "purpose",
    "taxonomy_note",
    "brief",
    "unrated_because",
    "system",
    "developer",
    "deployer",
    "location",
    "segment",
)
LIMITS = {"summary": 300, "headline": 90, "metric": 100}
counts: Counter = Counter()


def convert(text):
    if not isinstance(text, str) or not text:
        return text
    keep: dict[str, str] = {}

    def shield(m):
        key = f"\x00{len(keep)}\x00"
        keep[key] = m.group(0)
        return key

    out = QUOTED.sub(shield, text)

    def us_date(m):
        counts["date order"] += 1
        month = m.group(1)
        return f"{int(m.group(2))} {ABBR.get(month, month)} {m.group(3)}"

    out = US_ORDER.sub(us_date, out)

    def sp(m):
        counts["spelling"] += 1
        return SPELL[m.group(1)]

    out = SPELL_RE.sub(sp, out)

    def spc(m):
        counts["spelling"] += 1
        return SPELL[m.group(1).lower()].capitalize()

    out = SPELL_CAP_RE.sub(spc, out)
    for rx, rep in PIPELINE:
        out, n = rx.subn(rep, out)
        counts["pipeline"] += n
    for key, val in keep.items():
        out = out.replace(key, val)
    return out


def convert_record(r: dict) -> None:
    for f in FIELDS:
        if r.get(f):
            r[f] = convert(r[f])
    if r.get("brief_notes"):
        r["brief_notes"] = [convert(x) for x in r["brief_notes"]]
    r["ai_role"]["statement"] = convert(r["ai_role"]["statement"])
    for rt in r["ratings"]:
        rt["reason"] = convert(rt["reason"])
    rep = r["replication"]
    rep["produced_by"] = [convert(x) for x in rep["produced_by"]]
    rep["must_hold"] = [convert(x) for x in rep["must_hold"]]
    for ec in rep["echoes"]:
        ec["setting"] = convert(ec["setting"])
        if ec.get("source"):
            ec["source"] = convert(ec["source"])
    for key in ("comparator", "later"):
        if r.get(key) and r[key].get("note"):
            r[key]["note"] = convert(r[key]["note"])
    if r.get("comparator") and r["comparator"].get("against"):
        r["comparator"]["against"] = convert(r["comparator"]["against"])
    if r.get("paired_incident") and r["paired_incident"].get("basis"):
        r["paired_incident"]["basis"] = convert(r["paired_incident"]["basis"])
    for v in r["revisions"]:
        v["change"] = convert(v["change"])
    if r["id"] in HEADLINES:
        r["headline"] = HEADLINES[r["id"]]
        counts["headline"] += 1
    if r["id"] in METRICS:
        r["metric"] = METRICS[r["id"]]
        counts["metric"] += 1


def fits(r: dict) -> bool:
    for f, n in LIMITS.items():
        if r.get(f) and len(r[f]) > n:
            return False
    m = r.get("metric")
    return not m or m in r["summary"] or m in r["account"]


def main(write: bool) -> None:
    path = ROOT / "data" / "records.json"
    recs = json.loads(path.read_text())
    skipped = []
    for i, r in enumerate(recs):
        before = copy.deepcopy(r)
        convert_record(r)
        if not fits(r):
            recs[i] = before
            skipped.append(r["id"])
    print("changes:", dict(counts), "| left as they were:", skipped)
    if write:
        path.write_text(json.dumps(recs, indent=2, ensure_ascii=False) + "\n")
        print("written")


if __name__ == "__main__":
    main("--write" in sys.argv)
