"""Replace sentences of verifier narration with reader-facing sentences, under the prose guards.  --write to save."""

import collections, glob, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from merge_prose import RECORDS, TODAY, ok, punctuate

PROCESS = re.compile(
    r"\b(fetch|fetched|pass|session|reviewer|re-read|HTTP|40[34]|API|REST|JavaScript|firewall|CAPTCHA|"
    r"connection refused|Internet Archive was offline|record cap|read here|in this (?:pass|session))\b",
    re.I,
)


# Sentences to remove outright: tautologies ("the article is among the sources") and duplicates left by the rewrite.
DROP = {
    (
        "AIBD-0256",
        "account",
        "The article was read through the Wayback Machine because the publisher blocks automated access.",
    ),
    (
        "AIBD-0245",
        "account",
        "The article was read through the Wayback Machine because the publisher blocks automated access.",
    ),
    ("AIBD-0280", "account", "This pass found none either."),
    # History of an earlier review that the record itself has moved past.
    (
        "AIBD-0342",
        "account",
        "An earlier review recorded this case only as an echo of the Algeria record because of the renewed emissions.",
    ),
    (
        "AIBD-0274",
        "account",
        "An earlier review set the case aside because no beneficial outcome was observed.",
    ),
    # No named source gives the date, so the aside goes.
    ("AIBD-0179", "account", "GovInsider's date comes from the RSS feed."),
    # Duplicates of the sentence before them, and a place name no source gives.
    ("AIBD-0324", "ai_role", "An earlier check reached the same finding."),
    ("AIBD-0270", "account", "An earlier check set the case aside for that reason."),
    (
        "AIBD-0342",
        "account",
        "An earlier check of this case names the site as Kamenistoe.",
    ),
}


# Rewrites accepted by eye although a guard would hold them (here: a sentence grew past the length guard).
ALLOW = {
    # CGU is the record's deployer; the abbreviation is new only to this field.
    (
        "AIBD-0081",
        "ai_role",
        "The gov.br page was retrieved from the Internet Archive because the live page was restricted during Brazil's 2026 electoral period.",
    ),
    (
        "AIBD-0082",
        "ai_role",
        "The gov.br page was retrieved from the Internet Archive because the live page was restricted during Brazil's 2026 electoral period.",
    ),
    (
        "AIBD-0326",
        "account",
        "No other read outlet corroborates it, and it could not be checked.",
    ),
}


def get(r, field, index):
    if field == "account" or field == "purpose" or field == "brief":
        return r[field]
    if field == "ai_role":
        return r["ai_role"]["statement"]
    if field == "reason":
        return r["ratings"][index]["reason"]
    return r["replication"][field][index]


def put(r, field, index, text):
    if field == "account" or field == "purpose" or field == "brief":
        r[field] = text
    elif field == "ai_role":
        r["ai_role"]["statement"] = text
    elif field == "reason":
        r["ratings"][index]["reason"] = text
    else:
        r["replication"][field][index] = text


def main(write):
    recs = json.load(open(RECORDS))
    by = {r["id"]: r for r in recs}
    tally = collections.Counter()
    changed = collections.defaultdict(set)
    for f in sorted(glob.glob("residue_out*.json")):
        for e in json.load(open(f)):
            rid, field, index = e["id"], e["field"], e.get("index")
            old, new = e["old_sentence"], (e.get("new_sentence") or "").strip()
            r = by.get(rid)
            if r is None or ((not new or new == old) and (rid, field, old) not in DROP):
                tally["unchanged"] += 1
                continue
            text = get(r, field, index)
            if old not in text:
                tally["anchor missing"] += 1
                continue
            if (rid, field, old) in DROP:
                put(
                    r,
                    field,
                    index,
                    re.sub(r"\s*" + re.escape(old), "", text, count=1).strip(),
                )
                changed[rid].add(field)
                tally["dropped"] += 1
                continue
            v = (
                "ok"
                if (rid, field, old) in ALLOW
                else ok(old, new, "reason" if field == "reason" else field)
            )
            if v == "ok" and PROCESS.search(new):
                v = "process"
            tally[v] += 1
            if v != "ok":
                print("HELD", rid, field, v, "|", new[:140])
                continue
            put(r, field, index, text.replace(old, punctuate(new), 1))
            changed[rid].add(field)
    print("tally:", dict(sorted(tally.items())), "| records changed:", len(changed))
    if write:
        for rid, fields in changed.items():
            by[rid]["revisions"].append(
                {
                    "date": TODAY,
                    "change": "Notes about which sources could be read were reworded for readers; facts, figures and quotations unchanged.",
                    "source": None,
                    "editor": "AIBD",
                }
            )
        json.dump(recs, open(RECORDS, "w"), indent=2, ensure_ascii=False)
        open(RECORDS, "a").write("\n")
        print("written")


if __name__ == "__main__":
    main("--write" in sys.argv)
