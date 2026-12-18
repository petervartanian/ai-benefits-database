"""List sentences of verifier narration in record prose.  Usage: extract_residue.py RECORDS OUT [IDS_JSON]"""

import json, re, sys

PAT = re.compile(
    r"\b40[34]\b(?!\sMedia)|could not be (?:re-)?read|this (?:fetch|pass|session)\b|\bearlier review|security page"
    r"|\bread here\b|\(not found|\bfetch|\bverifier|\bwas read\b|\bwere read\b|\bpages? read\b|\bnot read\b|\bre-read\b"
    r"|\bread for this\b|\bthe pages? (?:I|we) read|\bduring the session|\bwhen (?:read|checked|fetched)\b|\bin this session\b"
    r"|\bRSS\b|no readable content|listed in search results|title seen"
    r"|\bearlier check|\bthis time\b|could not be checked|\bread outlet|not located|\bobtainable\b|\bretrieved\b|\bread directly\b|\bearlier attempt|\bbot check",
    re.I,
)


def fields(r):
    yield ("account", None), r["account"]
    yield ("purpose", None), r["purpose"]
    yield ("ai_role", None), r["ai_role"]["statement"]
    for i, rt in enumerate(r["ratings"]):
        yield ("reason", i), rt["reason"]
    for k in ("produced_by", "must_hold"):
        for i, t in enumerate(r["replication"][k]):
            yield (k, i), t
    if r.get("brief"):
        yield ("brief", None), r["brief"]


def main(records_path, out_path, ids_path=None):
    recs = json.load(open(records_path))
    keep = set(json.load(open(ids_path))) if ids_path else None
    out = []
    for r in recs:
        if keep is not None and r["id"] not in keep:
            continue
        for (f, i), t in fields(r):
            if not t:
                continue
            for s in re.split(r"(?<=[.!?])\s+", t):
                if PAT.search(s):
                    out.append(
                        {
                            "id": r["id"],
                            "field": f,
                            "index": i,
                            "sentence": s,
                            "context": t,
                        }
                    )
    json.dump(out, open(out_path, "w"), indent=1, ensure_ascii=False)
    print("sentences:", len(out), "| records:", len({o["id"] for o in out}))


if __name__ == "__main__":
    main(*sys.argv[1:])
