"""Draw a second-rating sample and score a second rater's sheet against the database.

    uv run python scripts/agreement.py sample --n 60 --seed 20261029 --out sheet.csv
    uv run python scripts/agreement.py score --sheet filled.csv

The sample is stratified by evidence grade and kind of case. The second rater
fills benefit_status, category and one depth per listed group (blank = not
rated), working only from the case's sources and the editor's guide. The score
reports exact agreement, Cohen's kappa for the nominal fields, quadratic
weighted kappa and Krippendorff's ordinal alpha for depth, and agreement on
whether a group is rated at all.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aibd.models import Record  # noqa: E402

SITE = "https://petervartanian.xyz/aibd/benefit/"
PACKETS = "packets.md"


def packet(r: Record) -> str:
    """The material a blind rater reads: the account and the sources, no judgments."""
    lines = [f"## {r.id}", "", f"**{r.title}**", "", r.summary, ""]
    lines += [paragraph + "\n" for paragraph in r.account.split("\n\n")]
    facts = [
        ("Purpose", r.purpose),
        ("System", r.system),
        ("Developer", r.developer),
        ("Deployer", r.deployer),
        ("Location", r.location),
        ("Field", r.domain),
        ("Groups to rate", ", ".join(g.group.value for g in r.ratings)),
    ]
    lines += [f"- {name}: {value}" for name, value in facts if value]
    if r.comparator:
        lines.append(f"- Comparison: {r.comparator.model_dump_json(exclude_none=True)}")
    if r.later:
        lines.append(f"- Later: {r.later.note}")
    lines += ["", "Sources:", ""]
    for i, e in enumerate(r.evidence, 1):
        lines.append(
            f"{i}. {e.citation} ({e.kind}; written by {e.written_by}). {e.url or ''}"
        )
        if e.quote:
            lines.append(f"   > {e.quote}")
    return "\n".join(lines) + "\n"


def load() -> dict[str, Record]:
    return {
        r["id"]: Record.model_validate(r)
        for r in json.loads((ROOT / "data" / "records.json").read_text())
    }


def sample(n: int, seed: int, out: Path) -> None:
    records = load()
    strata = defaultdict(list)
    for r in records.values():
        strata[(r.evidence_word, r.category)].append(r.id)
    rng = random.Random(seed)
    total = len(records)
    chosen = []
    for key in sorted(strata):
        ids = sorted(strata[key])
        take = max(1, round(n * len(ids) / total))
        chosen += rng.sample(ids, min(take, len(ids)))
    rng.shuffle(chosen)
    chosen = sorted(chosen[:n])
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(
            ["id", "url", "group", "benefit_status", "category", "depth", "reason"]
        )
        for rid in chosen:
            for rating in records[rid].ratings:
                w.writerow(
                    [
                        rid,
                        f"{PACKETS}#{rid.lower()}",
                        rating.group.value,
                        "",
                        "",
                        "",
                        "",
                    ]
                )
    # The record pages show the recorded ratings, so the rater reads packets.
    (out.parent / PACKETS).write_text(
        "# Blind packets\n\nEach packet holds a record's account and sources, without "
        "its benefit status, kind of record or depth ratings.\n\n"
        + "\n".join(packet(records[rid]) for rid in chosen),
        encoding="utf-8",
    )
    print(f"{len(chosen)} cases written to {out} with {PACKETS}")


def kappa(pairs: list[tuple[str, str]]) -> float:
    cats = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    n = len(pairs)
    if not n:
        return float("nan")
    po = sum(a == b for a, b in pairs) / n
    pa = {c: sum(a == c for a, _ in pairs) / n for c in cats}
    pb = {c: sum(b == c for _, b in pairs) / n for c in cats}
    pe = sum(pa[c] * pb[c] for c in cats)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def weighted_kappa(pairs: list[tuple[int, int]], k: int = 5) -> float:
    n = len(pairs)
    if not n:
        return float("nan")
    obs = [[0.0] * k for _ in range(k)]
    for a, b in pairs:
        obs[a - 1][b - 1] += 1 / n
    ra = [sum(row) for row in obs]
    rb = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    w = [[((i - j) ** 2) / ((k - 1) ** 2) for j in range(k)] for i in range(k)]
    num = sum(w[i][j] * obs[i][j] for i in range(k) for j in range(k))
    den = sum(w[i][j] * ra[i] * rb[j] for i in range(k) for j in range(k))
    return 1 - num / den if den else 1.0


def ordinal_alpha(pairs: list[tuple[int, int]]) -> float:
    """Krippendorff's alpha for two coders, ordinal metric, no missing values."""
    values = [v for p in pairs for v in p]
    if len(set(values)) < 2:
        return 1.0
    cats = sorted(set(values))
    freq = {c: values.count(c) for c in cats}

    def delta(c, k):
        lo, hi = sorted((c, k))
        between = sum(freq[g] for g in cats if lo <= g <= hi)
        return (between - (freq[c] + freq[k]) / 2) ** 2

    n = len(values)
    do = sum(delta(a, b) for a, b in pairs) * 2 / n
    de = sum(freq[c] * freq[k] * delta(c, k) for c in cats for k in cats) / (
        n * (n - 1)
    )
    return 1 - do / de if de else 1.0


def score(sheet: Path) -> None:
    records = load()
    status, category, depth, rated = [], [], [], []
    seen = set()
    for row in csv.DictReader(sheet.open(newline="", encoding="utf-8")):
        r = records.get(row["id"])
        if r is None:
            continue
        if row["id"] not in seen:
            seen.add(row["id"])
            if row["benefit_status"]:
                status.append(
                    (r.benefit_status or "unclear", row["benefit_status"].strip())
                )
            if row["category"]:
                category.append((r.category, row["category"].strip()))
        recorded = next(
            (g.depth for g in r.ratings if g.group.value == row["group"]), None
        )
        second = int(row["depth"]) if row["depth"].strip() else None
        rated.append(
            ("rated" if recorded else "not rated", "rated" if second else "not rated")
        )
        if recorded and second:
            depth.append((recorded, second))

    def exact(pairs):
        return sum(a == b for a, b in pairs) / len(pairs) if pairs else float("nan")

    print(f"cases: {len(seen)}")
    print(
        f"benefit status: exact {exact(status):.2f}, kappa {kappa(status):.2f} (n={len(status)})"
    )
    print(
        f"kind of case: exact {exact(category):.2f}, kappa {kappa(category):.2f} (n={len(category)})"
    )
    print(
        f"rated or not: exact {exact(rated):.2f}, kappa {kappa(rated):.2f} (n={len(rated)})"
    )
    within = (
        sum(abs(a - b) <= 1 for a, b in depth) / len(depth) if depth else float("nan")
    )
    print(
        f"depth: exact {exact(depth):.2f}, within one {within:.2f}, quadratic weighted kappa "
        f"{weighted_kappa(depth):.2f}, ordinal alpha {ordinal_alpha(depth):.2f} (n={len(depth)})"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--n", type=int, default=60)
    s.add_argument("--seed", type=int, default=20261029)
    s.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("score")
    c.add_argument("--sheet", type=Path, required=True)
    args = parser.parse_args()
    if args.cmd == "sample":
        sample(args.n, args.seed, args.out)
    else:
        score(args.sheet)


if __name__ == "__main__":
    main()
