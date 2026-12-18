"""Turn the re-found quotes into a sweep batch so merge_sweep.py verifies and applies them."""

import json
from pathlib import Path

items = json.load(open("requote_out.json"))["items"]
unv = json.load(open("sweep_unverified.json"))
key = {(u["id"], u["field"]): u for u in unv}
recs = {}
for it in items:
    if not it.get("found") or not it.get("quote"):
        continue
    u = key.get((it["id"], it["field"]))
    if not u:
        continue
    data = dict(u["data"])
    data["quote"] = it["quote"]
    data["url"] = it.get("url") or data.get("url")
    e = recs.setdefault(
        it["id"],
        {
            "id": it["id"],
            "comparator": None,
            "later": None,
            "model_version": None,
            "value": None,
            "sources_read": [],
            "unreachable": [],
            "new_sources": [],
        },
    )
    e[it["field"]] = data
json.dump(
    {"records": list(recs.values())},
    open("sweep_out/batch_requote.json", "w"),
    indent=1,
    ensure_ascii=False,
)
print(
    "requoted records:",
    len(recs),
    "| fields:",
    sum(
        1
        for r in recs.values()
        for f in ("comparator", "later", "model_version", "value")
        if r[f]
    ),
)
