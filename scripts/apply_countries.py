"""Write developer_country and deployer_country into records.json from the placed organizations.  --write to save."""

import glob, json, re, sys, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "data" / "records.json"
TODAY = "2026-10-21"
placed = {}
for f in sorted(glob.glob("country_out_*.json")):
    placed.update(json.load(open(f))["organizations"])
recs = json.load(open(RECORDS))


def key_of(v):
    return re.split(r"\s*[(,;]| per | with | and | for the ", v)[0].strip()


done = collections.Counter()
unknown = collections.Counter()
for r in recs:
    changed = []
    for role in ("developer", "deployer"):
        v = r.get(role)
        if not v:
            continue
        k = key_of(v)
        info = placed.get(k)
        country = (info or {}).get("country")
        if country and country.lower() != "unknown":
            if r.get(f"{role}_country") != country:
                r[f"{role}_country"] = country
                changed.append(role)
            done[role] += 1
        else:
            unknown[role] += 1
    if changed and "--write" in sys.argv:
        r["revisions"].append(
            {
                "date": TODAY,
                "change": "Country of the "
                + " and the ".join(changed)
                + " added from the organization's own site or a registry.",
                "source": "; ".join(
                    placed[key_of(r[c])]["source"]
                    for c in changed
                    if placed.get(key_of(r[c]), {}).get("source")
                ),
                "editor": "AIBD",
            }
        )
print(
    "placed:",
    dict(done),
    "| unknown:",
    dict(unknown),
    "| organizations known:",
    len(placed),
)
print(
    "developer countries:",
    collections.Counter(
        r.get("developer_country") for r in recs if r.get("developer_country")
    ).most_common(8),
)
if "--write" in sys.argv:
    json.dump(recs, open(RECORDS, "w"), indent=2, ensure_ascii=False)
    open(RECORDS, "a").write("\n")
    print("written")
    srcs = {k: v for k, v in placed.items()}
    review = ROOT / "data" / "review"
    review.mkdir(parents=True, exist_ok=True)
    (review / "organizations_2026-10-21.json").write_text(
        json.dumps(srcs, indent=1, ensure_ascii=False)
    )
