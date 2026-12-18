"""Merge the prose pass with guards: numbers, quotations and lengths must survive.  --write to save."""

import glob, json, re, sys, collections, copy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from punctuation_pass import convert as punctuate

RECORDS = Path(__file__).resolve().parents[1] / "data" / "records.json"
TODAY = "2026-10-21"
NUM = re.compile(r"\d[\d,.:%\u2013-]*")
REGISTRY = re.compile(r"^\d{4}-\d{2}-\d{2}(-[0-9a-f]{0,4})?-?$")
# Codes a rewrite may drop: registry ids, record ids, UNEP case ids, HTTP statuses in verifier notes.
IGNORABLE = re.compile(
    r"\d{4}-\d{2}-\d{2}-[0-9a-f]{4}|AIBD-\d{4}|[A-Z]{3}_S_\d{3}"
    r"|(?:HTTP\s|returned\s(?:a\s)?|returns\s|\(|:\s|\ba\s|page\s)40[34]\b(?!\sMedia)"
)
# Rating codes in a reason ("-3", "(depth 4)", "a removed risk (3)", "stays at 2") may become words.
RATING_CODE = re.compile(
    r"\(depth \d\)|depth \d|\(\d\)|(?<![\w.,])-\d(?!\d)|(?:rating|rated|stays?) at -?\d\b"
)
QUOTES = re.compile(
    r"“[^”]+”|\"[^\"]+\"|(?<![A-Za-z0-9])'(?:[^']|'(?=[a-z]))+?'(?![A-Za-z0-9])"
)
CAPS = re.compile(r"(?<![A-Za-z])[A-Z]{2,}(?=s?(?![A-Za-z]))")
KNOWN_CAPS = {"AI", "UK", "US", "EU", "UN", "OECD", "FDA", "UNEP"}


def new_abbreviations(old, new):
    """Capitalized abbreviations the rewrite introduces without defining them in parentheses."""
    fresh = set(CAPS.findall(new)) - set(CAPS.findall(old)) - KNOWN_CAPS
    return {c for c in fresh if not re.search(r"\(" + re.escape(c) + r"s?\)", new)}


LIMITS = {"summary": 300}
# Rewrites held back by eye: the condition's sense ("exists as stated") would change.
SKIP = {("AIBD-0205", "must_hold", 2)}
# Rewrites accepted by eye where a guard would hold them: "twelve" became "12", the site's numeral style.
# AIBD-0276 and AIBD-0367: a date given twice is given once.
ALLOW = {("AIBD-0031", "account"), ("AIBD-0276", "account"), ("AIBD-0367", "account")}


def tokens(text, field=None):
    text = IGNORABLE.sub(" ", (text or "").replace("\u2013", "-"))
    if field == "reason":
        text = RATING_CODE.sub(" ", text)
    out = collections.Counter()
    for raw in NUM.findall(text):
        for tok in re.split(r"[/-]", raw):
            tok = tok.rstrip(".,:;-")
            if not tok or REGISTRY.match(tok):
                continue
            out[tok] += 1
    return out


def longest_sentence(text):
    return max(
        (len(s.split()) for s in re.split(r"(?<=[.!?])\s+", text or "")), default=0
    )


def quotes(text):
    return collections.Counter(q.strip("“”\"'") for q in QUOTES.findall(text or ""))


def ok(old, new, field):
    if not isinstance(new, str) or not new.strip():
        return "empty"
    new = punctuate(new)
    if len(new) > len(old) * 1.15 + 40:
        return "longer"
    to, tn = tokens(old, field), tokens(new, field)
    # No number may be lost and no new number may appear; repeating a number already there is fine.
    if (to - tn) or (set(tn) - set(to)):
        return "numbers"
    if quotes(old) != quotes(new):
        return "quotes"
    if longest_sentence(new) > 32 and longest_sentence(new) > longest_sentence(old):
        return "sentence"
    if new_abbreviations(old, new):
        return "abbreviation"
    if re.search(r"\b(fetched|verifier)\b", new):
        return "pipeline"
    return "ok"


def main(write):
    recs = json.load(open(RECORDS))
    by = {r["id"]: r for r in recs}
    entries = {}
    for f in sorted(glob.glob("edit_out/batch_*.json")):
        for e in json.load(open(f)).get("records", []):
            entries[e["id"]] = e
    tally = collections.Counter()
    changed_records = 0
    for rid, e in entries.items():
        r = by.get(rid)
        if not r:
            continue
        changed = []
        for field in ("account", "purpose"):
            if e.get(field) and e[field] != r[field]:
                v = "ok" if (rid, field) in ALLOW else ok(r[field], e[field], field)
                tally[field + ":" + v] += 1
                if v == "ok":
                    r[field] = punctuate(e[field])
                    changed.append(field)
        if e.get("ai_role") and e["ai_role"] != r["ai_role"]["statement"]:
            v = ok(r["ai_role"]["statement"], e["ai_role"], "ai_role")
            tally["ai_role:" + v] += 1
            if v == "ok":
                r["ai_role"]["statement"] = punctuate(e["ai_role"])
                changed.append("the system's part")
        for rt_new in e.get("ratings") or []:
            for rt in r["ratings"]:
                if (
                    rt["group"] == rt_new.get("group")
                    and rt_new.get("reason")
                    and rt_new["reason"] != rt["reason"]
                ):
                    v = ok(rt["reason"], rt_new["reason"], "reason")
                    tally["reason:" + v] += 1
                    if v == "ok":
                        rt["reason"] = punctuate(rt_new["reason"])
                        changed.append("a rating reason")
        for key in ("produced_by", "must_hold"):
            new = e.get(key)
            if (
                isinstance(new, list)
                and new
                and new != r["replication"][key]
                and len(new) == len(r["replication"][key])
            ):
                vs = [
                    "skip" if (rid, key, i) in SKIP else ok(o, n, key)
                    for i, (o, n) in enumerate(zip(r["replication"][key], new))
                ]
                if all(v == "ok" for v in vs):
                    r["replication"][key] = [punctuate(n) for n in new]
                    changed.append("the replication conditions")
                    tally[key + ":ok"] += 1
                else:
                    tally[key + ":" + next(v for v in vs if v != "ok")] += 1
        if changed:
            changed_records += 1
            if write:
                r["revisions"].append(
                    {
                        "date": TODAY,
                        "change": "Prose pass: "
                        + ", ".join(sorted(set(changed)))
                        + " rewritten in shorter sentences with abbreviations expanded; facts, figures and quotations unchanged.",
                        "source": None,
                        "editor": "AIBD",
                    }
                )
    print("entries:", len(entries), "| records changed:", changed_records)
    print("guards:", dict(sorted(tally.items())))
    if write:
        json.dump(recs, open(RECORDS, "w"), indent=2, ensure_ascii=False)
        open(RECORDS, "a").write("\n")
        print("written")


if __name__ == "__main__":
    main("--write" in sys.argv)
