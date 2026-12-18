"""Convert British spellings to U.S. spellings in the database's own prose.

Quotations, citations, source titles, URLs and registry ids are left verbatim.
Capitalised words are left alone except for a short list of safe sentence-initial forms.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ISE_STEMS = (
    "organis recognis realis minimis maximis optimis prioritis utilis summaris categoris "
    "characteris criticis authoris standardis specialis stabilis neutralis mobilis finalis "
    "normalis visualis hospitalis immunis sterilis randomis digitis localis centralis formalis "
    "legalis penalis personalis civilis colonis industrialis commercialis generalis harmonis "
    "modernis monetis operationalis popularis rationalis scrutinis subsidis apologis familiaris "
    "capitalis decentralis equalis incentivis memoris mechanis sanitis sensitis socialis "
    "sympathis theoris emphasis synthesis catalys paralys analys anonymis customis fertilis "
    "galvanis jeopardis legitimis liberalis magnetis marginalis materialis maximis minimis "
    "naturalis pressuris publicis pulveris recognis revolutionis romanticis satiris "
    "serialis stigmatis symbolis systematis tantalis terroris tranquillis trivialis "
    "unionis urbanis vandalis verbalis victimis vocalis westernis"
).split()
ISE_ENDINGS = ("e", "ed", "es", "ing", "ation", "ations", "er", "ers")

PAIRS = {
    "behaviour": "behavior",
    "behaviours": "behaviors",
    "behavioural": "behavioral",
    "colour": "color",
    "colours": "colors",
    "coloured": "colored",
    "colouring": "coloring",
    "favour": "favor",
    "favours": "favors",
    "favoured": "favored",
    "favourable": "favorable",
    "favourite": "favorite",
    "flavour": "flavor",
    "harbour": "harbor",
    "harbours": "harbors",
    "honour": "honor",
    "honours": "honors",
    "humour": "humor",
    "labour": "labor",
    "laboured": "labored",
    "labouring": "laboring",
    "neighbour": "neighbor",
    "neighbours": "neighbors",
    "neighbouring": "neighboring",
    "neighbourhood": "neighborhood",
    "neighbourhoods": "neighborhoods",
    "odour": "odor",
    "odours": "odors",
    "rumour": "rumor",
    "rumours": "rumors",
    "savour": "savor",
    "tumour": "tumor",
    "tumours": "tumors",
    "vapour": "vapor",
    "vigour": "vigor",
    "endeavour": "endeavor",
    "endeavours": "endeavors",
    "armour": "armor",
    "armoured": "armored",
    "candour": "candor",
    "rigour": "rigor",
    "splendour": "splendor",
    "valour": "valor",
    "centre": "center",
    "centres": "centers",
    "centred": "centered",
    "metre": "meter",
    "metres": "meters",
    "kilometre": "kilometer",
    "kilometres": "kilometers",
    "millimetre": "millimeter",
    "millimetres": "millimeters",
    "centimetre": "centimeter",
    "centimetres": "centimeters",
    "litre": "liter",
    "litres": "liters",
    "millilitre": "milliliter",
    "millilitres": "milliliters",
    "fibre": "fiber",
    "fibres": "fibers",
    "calibre": "caliber",
    "theatre": "theater",
    "theatres": "theaters",
    "spectre": "specter",
    "sombre": "somber",
    "lustre": "luster",
    "manoeuvre": "maneuver",
    "manoeuvres": "maneuvers",
    "manoeuvred": "maneuvered",
    "meagre": "meager",
    "defence": "defense",
    "defences": "defenses",
    "licence": "license",
    "licences": "licenses",
    "offence": "offense",
    "offences": "offenses",
    "pretence": "pretense",
    "practise": "practice",
    "practised": "practiced",
    "practises": "practices",
    "practising": "practicing",
    "travelled": "traveled",
    "travelling": "traveling",
    "traveller": "traveler",
    "travellers": "travelers",
    "modelled": "modeled",
    "modelling": "modeling",
    "labelled": "labeled",
    "labelling": "labeling",
    "cancelled": "canceled",
    "cancelling": "canceling",
    "signalled": "signaled",
    "signalling": "signaling",
    "totalled": "totaled",
    "totalling": "totaling",
    "levelled": "leveled",
    "levelling": "leveling",
    "channelled": "channeled",
    "channelling": "channeling",
    "fuelled": "fueled",
    "fuelling": "fueling",
    "marvelled": "marveled",
    "counselled": "counseled",
    "counsellor": "counselor",
    "counsellors": "counselors",
    "equalled": "equaled",
    "rivalled": "rivaled",
    "jewellery": "jewelry",
    "enrol": "enroll",
    "enrols": "enrolls",
    "enrolment": "enrollment",
    "enrolments": "enrollments",
    "instalment": "installment",
    "instalments": "installments",
    "fulfil": "fulfill",
    "fulfils": "fulfills",
    "fulfilment": "fulfillment",
    "skilful": "skillful",
    "wilful": "willful",
    "instil": "instill",
    "distil": "distill",
    "anaemia": "anemia",
    "anaemic": "anemic",
    "haemorrhage": "hemorrhage",
    "haemorrhages": "hemorrhages",
    "haemorrhagic": "hemorrhagic",
    "haemoglobin": "hemoglobin",
    "haematology": "hematology",
    "haematological": "hematological",
    "oedema": "edema",
    "oesophagus": "esophagus",
    "oesophageal": "esophageal",
    "foetal": "fetal",
    "foetus": "fetus",
    "paediatric": "pediatric",
    "paediatrics": "pediatrics",
    "paediatrician": "pediatrician",
    "orthopaedic": "orthopedic",
    "leukaemia": "leukemia",
    "ischaemia": "ischemia",
    "ischaemic": "ischemic",
    "diarrhoea": "diarrhea",
    "gynaecology": "gynecology",
    "gynaecological": "gynecological",
    "anaesthesia": "anesthesia",
    "anaesthetic": "anesthetic",
    "caesarean": "cesarean",
    "aetiology": "etiology",
    "oestrogen": "estrogen",
    "grey": "gray",
    "greys": "grays",
    "ageing": "aging",
    "artefact": "artifact",
    "artefacts": "artifacts",
    "aluminium": "aluminum",
    "sulphur": "sulfur",
    "sulphate": "sulfate",
    "programme": "program",
    "programmes": "programs",
    "catalogue": "catalog",
    "catalogues": "catalogs",
    "catalogued": "cataloged",
    "cataloguing": "cataloging",
    "judgement": "judgment",
    "judgements": "judgments",
    "acknowledgement": "acknowledgment",
    "acknowledgements": "acknowledgments",
    "aeroplane": "airplane",
    "aeroplanes": "airplanes",
    "tyre": "tire",
    "tyres": "tires",
    "mould": "mold",
    "moulds": "molds",
    "moulded": "molded",
    "plough": "plow",
    "ploughing": "plowing",
    "speciality": "specialty",
    "specialities": "specialties",
    "amongst": "among",
    "whilst": "while",
    "learnt": "learned",
    "spelt": "spelled",
    "maths": "math",
    "per cent": "percent",
    "cosy": "cozy",
    "doughnut": "donut",
    "draught": "draft",
    "kerb": "curb",
    "pyjamas": "pajamas",
    "sceptical": "skeptical",
    "sceptic": "skeptic",
    "scepticism": "skepticism",
    "storey": "story",
    "storeys": "stories",
    "titbit": "tidbit",
    "waggon": "wagon",
}
for stem in ISE_STEMS:
    for end in ISE_ENDINGS:
        PAIRS[stem + end] = stem[:-1] + "z" + end

SAFE_CAPITALS = {
    "Organisation": "Organization",
    "Organisations": "Organizations",
    "Programme": "Program",
    "Programmes": "Programs",
    "Behaviour": "Behavior",
    "Colour": "Color",
    "Recognising": "Recognizing",
    "Recognised": "Recognized",
    "Analysed": "Analyzed",
    "Analysing": "Analyzing",
    "Organised": "Organized",
    "Prioritising": "Prioritizing",
    "Licence": "License",
    "Judgement": "Judgment",
    "Catalogue": "Catalog",
    "Grey": "Gray",
    "Artefact": "Artifact",
    "Amongst": "Among",
    "Whilst": "While",
    "Modelling": "Modeling",
    "Labelled": "Labeled",
    "Travelling": "Traveling",
    "Centre": "Center",
    "Centres": "Centers",
}
WORDS = {**PAIRS, **SAFE_CAPITALS}
PATTERN = re.compile(
    r"\b(" + "|".join(sorted(map(re.escape, WORDS), key=len, reverse=True)) + r")\b"
)
PROTECTED_CAPITAL = re.compile(
    r"(Ministry of Defence|Centre for|Defence Research|Defence Force|Defence Forces|National Centre|Medical Centre|Health Centre|Research Centre|Labour Party)"
)

counts: Counter = Counter()


def convert(text: str) -> str:
    if not isinstance(text, str) or not text:
        return text
    keep: dict[str, str] = {}

    def shield(m: re.Match) -> str:
        key = f"\x00{len(keep)}\x00"
        keep[key] = m.group(0)
        return key

    shielded = PROTECTED_CAPITAL.sub(shield, text)

    def rep(m: re.Match) -> str:
        w = m.group(1)
        counts[w] += 1
        return WORDS[w]

    out = PATTERN.sub(rep, shielded)
    for key, val in keep.items():
        out = out.replace(key, val)
    return out


RECORD_FIELDS = (
    "title",
    "summary",
    "headline",
    "metric",
    "account",
    "purpose",
    "system",
    "developer",
    "deployer",
    "location",
    "domain",
    "segment",
    "taxonomy_note",
    "brief",
)


def convert_record(r: dict) -> None:
    for f in RECORD_FIELDS:
        if r.get(f):
            r[f] = convert(r[f])
    r["ai_role"]["statement"] = convert(r["ai_role"]["statement"])
    for rt in r["ratings"]:
        rt["reason"] = convert(rt["reason"])
    rep = r["replication"]
    rep["produced_by"] = [convert(x) for x in rep["produced_by"]]
    rep["must_hold"] = [convert(x) for x in rep["must_hold"]]
    for ec in rep["echoes"]:
        ec["setting"] = convert(ec["setting"])
    if r.get("paired_incident") and r["paired_incident"].get("basis"):
        r["paired_incident"]["basis"] = convert(r["paired_incident"]["basis"])
    for v in r["revisions"]:
        v["change"] = convert(v["change"])


def main(write: bool) -> None:
    recs = json.loads((ROOT / "data" / "records.json").read_text())
    for r in recs:
        convert_record(r)
    rows = json.loads((ROOT / "data" / "not_admitted.json").read_text())
    for row in rows:
        row["candidate"] = convert(row["candidate"])
        row["reason"] = convert(row["reason"])
    if write:
        (ROOT / "data" / "records.json").write_text(
            json.dumps(recs, ensure_ascii=False, indent=1)
        )
        (ROOT / "data" / "not_admitted.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=1)
        )
    print("replacements:", sum(counts.values()), "| top:", counts.most_common(15))


if __name__ == "__main__":
    main(write="--write" in sys.argv)
