"""Merge checked source-review patches into records and their profiles.

Each patch file concerns one record and holds only items that a second reader
confirmed. Before anything is applied, every quotation is checked again against
its page; an item whose quotation cannot be found there is dropped. Records gain
a dated revision, and their profiles are refreshed with the reviewed answers.

    AIBD_PAGE_CACHE=/tmp/aibdsess/cache uv run python scripts/merge_research.py --patches DIR
    ... --write --report merge-report.json
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import logging
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from aibd.models import (
    AIRole,
    Comparator,
    Echo,
    Evidence,
    Later,
    Rating,
    Record,
)  # noqa: E402
from aibd.requirements import (  # noqa: E402
    Resolution,
    load_profiles,
    load_requirement_catalog,
)
from load_candidates import readable_url  # noqa: E402
from refresh_profiles import dump, refresh_profile  # noqa: E402
from source_text import page_text, quote_found  # noqa: E402
from aibd import profile_store  # noqa: E402

log = logging.getLogger("aibd.merge")
RECORDS = ROOT / "data" / "records.json"
PROFILES = ROOT / "data" / "profiles.json"
TODAY = "2026-10-29"
REVIEW_BASIS = "Reviewed against the cited sources on 29 October 2026."

STAGE_SENTENCE = {
    "proposed": "The use was proposed.",
    "simulated": "The benefit was shown in a simulation.",
    "laboratory test": "The system was tested in a laboratory.",
    "pilot": "The system was used in a pilot.",
    "routine use": "The system was in routine use.",
    "scaling": "The system was being scaled up.",
    "retired": "The system has been retired.",
    "unknown": "The stage of use is unknown.",
}
KIND_SENTENCE = {
    "individual experience": "An individual experience.",
    "deployment": "A deployment.",
    "program or activity": "A program or activity.",
    "evaluation or study": "An evaluation or a study.",
    "other": "Other.",
}
STATUS_WORD = {
    "reported": "Reported",
    "tested": "Tested",
    "intended": "Intended",
    "mixed": "Reported and intended",
    "unclear": "Unclear",
}
GROUP_WORD = {
    "personal": "a person",
    "organizational": "an organization",
    "societal": "society",
}
EVAL_CHILDREN = (
    "design",
    "measurement_method",
    "setting_sample",
    "metric",
    "comparator",
    "effect",
    "ai_uplift",
    "uncertainty_limitations",
    "exposure",
    "reproduction_materials",
)
NUMBER = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}


def identity(url: str | None) -> str:
    return re.sub(r"^https?://(www\.)?", "", str(url or "")).rstrip("/").lower()


class Checker:
    """Quotation checks with a memo, so that a page is read once."""

    def __init__(self) -> None:
        self.memo: dict[tuple[str, str], bool] = {}

    def ok(self, url: str | None, quote: str | None) -> bool:
        if not url or not quote:
            return False
        key = (url, quote)
        if key not in self.memo:
            text = page_text(url)
            self.memo[key] = bool(text) and quote_found(quote, text)
        return self.memo[key]


def source_refs(record: Record, urls: list[str | None]) -> list[str]:
    ids = {}
    for i, e in enumerate(record.evidence, 1):
        if e.url:
            ids.setdefault(identity(e.url), f"{record.id}-source-{i:04d}")
    refs = []
    for url in urls:
        if not url:
            continue
        ref = ids.get(identity(url)) or ids.get(identity(readable_url(url)))
        refs.append(ref or url)
    return list(dict.fromkeys(refs))


def reviewed(
    value: dict,
    answer: str,
    refs: list[str],
    record_fields: list[str],
    coverage="complete",
) -> dict:
    resolution = {
        "state": "value_present",
        "value": value,
        "provenance": {
            "kind": "source_review",
            "basis": REVIEW_BASIS,
            "record_fields": record_fields,
            "source_refs": refs,
            "reviewed_on": TODAY,
        },
        "review_state": "reviewed",
        "coverage": coverage,
        "display": {"answer": answer},
    }
    Resolution.model_validate_json(json.dumps(resolution, ensure_ascii=False))
    return resolution


def sentence(text: str) -> str:
    text = (text or "").strip()
    return text if not text or text[-1] in '.!?”"' else text + "."


def apply_patch(
    raw: dict, patch: dict, checker: Checker
) -> tuple[dict, list[str], list[str], dict]:
    """Return the revised record, the revision phrases, dropped items, and profile answers."""
    raw = copy.deepcopy(raw)
    done: list[str] = []
    dropped: list[str] = []
    answers: dict = {}

    # Sources first, so that later answers can cite them by identifier.
    added_kinds = []
    existing = {identity(e.get("url")) for e in raw["evidence"] if e.get("url")}
    for i, item in enumerate(patch.get("new_evidence") or []):
        item = {k: v for k, v in item.items() if k != "adds"}
        if not checker.ok(item.get("url"), item.get("quote")):
            dropped.append(
                f"new_evidence[{i}]: quotation not found at {item.get('url')}"
            )
            continue
        item["url"] = readable_url(item["url"])
        if identity(item["url"]) in existing:
            dropped.append(f"new_evidence[{i}]: already cited")
            continue
        try:
            evidence = Evidence.model_validate(item)
        except Exception as exc:  # noqa: BLE001
            dropped.append(f"new_evidence[{i}]: invalid ({str(exc).splitlines()[0]})")
            continue
        raw["evidence"].append(evidence.model_dump(mode="json"))
        existing.add(identity(item["url"]))
        added_kinds.append((evidence.written_by, evidence.kind))
        answers.setdefault("__added__", []).append(item["url"])
    if added_kinds:
        independent = [k for w, k in added_kinds if w == "independent"]
        n = len(added_kinds)
        phrase = f"Added {NUMBER.get(n, n)} source{'s' if n > 1 else ''}"
        if independent:
            phrase += (
                f", {NUMBER.get(len(independent), len(independent))} of them independent"
                if n > 1
                else ", an independent one"
            )
        done.append(phrase)

    corrected = 0
    for i, fix in enumerate(patch.get("evidence_corrections") or []):
        idx, field, value = fix.get("index"), fix.get("field"), fix.get("value")
        if not isinstance(idx, int) or not 0 <= idx < len(raw["evidence"]):
            dropped.append(f"evidence_corrections[{i}]: no source {idx}")
            continue
        if field not in {
            "written_by",
            "kind",
            "date",
            "url",
            "title",
            "citation",
            "quote",
        }:
            dropped.append(f"evidence_corrections[{i}]: field {field}")
            continue
        if field == "quote" and not (
            checker.ok(raw["evidence"][idx].get("url"), value)
            or (
                # Some publishers serve the same text only as a PDF to scripts.
                page_text(str(raw["evidence"][idx].get("url"))) is None
                and checker.ok(fix.get("url"), value)
            )
        ):
            dropped.append(f"evidence_corrections[{i}]: corrected quotation not found")
            continue
        if (
            fix.get("quote")
            and fix.get("url")
            and not checker.ok(fix["url"], fix["quote"])
        ):
            dropped.append(f"evidence_corrections[{i}]: supporting quotation not found")
            continue
        candidate = dict(raw["evidence"][idx])
        candidate[field] = readable_url(value) if field == "url" else value
        try:
            Evidence.model_validate(candidate)
        except Exception as exc:  # noqa: BLE001
            dropped.append(
                f"evidence_corrections[{i}]: invalid ({str(exc).splitlines()[0]})"
            )
            continue
        raw["evidence"][idx] = candidate
        corrected += 1
    if corrected:
        done.append(
            f"corrected the details of {NUMBER.get(corrected, corrected)} cited source{'s' if corrected > 1 else ''}"
        )

    record = Record.model_validate(raw)

    date = patch.get("date")
    if date:
        if date.get("quote") and not checker.ok(date.get("url"), date["quote"]):
            dropped.append("date: quotation not found")
        else:
            changed = (
                raw["date_observed"] != date["date_observed"]
                or raw.get("date_basis", "unassessed") != date["date_basis"]
                or raw.get("date_precision", "unassessed") != date["date_precision"]
            )
            raw["date_observed"] = date["date_observed"]
            raw["date_basis"] = date["date_basis"]
            raw["date_precision"] = date["date_precision"]
            record = Record.model_validate(raw)
            if changed:
                done.append(
                    f"dated the record to {record.date_display} ({record.date_label.lower()})"
                )
            answers["record_dates"] = reviewed(
                {
                    "kind": "record_fields",
                    "fields": {
                        "date_observed": raw["date_observed"],
                        "date_basis": raw["date_basis"],
                        "date_precision": raw["date_precision"],
                    },
                },
                f"{record.date_label} {record.date_display}. {sentence(date.get('reason'))}",
                source_refs(record, [date.get("url")]),
                ["date_observed", "date_basis", "date_precision"],
            )

    status = patch.get("benefit_status")
    if status:
        if status.get("quote") and not checker.ok(status.get("url"), status["quote"]):
            dropped.append("benefit_status: quotation not found")
        else:
            if raw.get("benefit_status") != status["value"]:
                done.append(
                    f"changed the benefit status from {STATUS_WORD.get(raw.get('benefit_status'), 'unassessed').lower()} to {STATUS_WORD[status['value']].lower()}"
                )
            raw["benefit_status"] = status["value"]
            record = Record.model_validate(raw)
            text = f"{STATUS_WORD[status['value']]}. {sentence(status.get('reason'))}"
            refs = source_refs(record, [status.get("url")])
            answers["outcomes[].status"] = reviewed(
                {"kind": "text", "text": text}, text, refs, ["benefit_status"]
            )
            answers["assessments[].status_basis"] = reviewed(
                {"kind": "text", "text": text}, text, refs, ["benefit_status"]
            )

    category = patch.get("category")
    if category and category.get("value") != raw.get("category"):
        done.append(
            f"changed the kind of event from {raw['category']} to {category['value']}"
        )
        raw["category"] = category["value"]

    ratings = patch.get("ratings")
    if ratings is not None:
        status_now = raw.get("benefit_status")
        if status_now == "intended" and any(
            r.get("depth") is not None for r in ratings
        ):
            dropped.append("ratings: depth given for an intended benefit")
        else:
            try:
                parsed = [
                    Rating.model_validate(r).model_dump(mode="json") for r in ratings
                ]
                if len({r["group"] for r in parsed}) != len(parsed) or not parsed:
                    raise ValueError("groups")
                before = {r["group"]: r.get("depth") for r in raw["ratings"]}
                after = {r["group"]: r.get("depth") for r in parsed}
                if before != after:
                    done.append(depth_change(before, after))
                raw["ratings"] = parsed
            except Exception as exc:  # noqa: BLE001
                dropped.append(f"ratings: invalid ({str(exc).splitlines()[0]})")
    record = Record.model_validate(raw)
    if record.deepest is not None:
        raw["unrated_because"] = None
    elif patch.get("unrated_because"):
        raw["unrated_because"] = sentence(patch["unrated_because"])

    for key, model, phrase in (
        ("comparator", Comparator, "recorded what the benefit is measured against"),
        ("later", Later, "recorded what happened later"),
    ):
        value = patch.get(key)
        if not value:
            continue
        if (
            value.get("quote")
            and value.get("url")
            and not checker.ok(value["url"], value["quote"])
        ):
            dropped.append(f"{key}: quotation not found")
            continue
        if key == "comparator" and not value.get("url"):
            dropped.append("comparator: no url")
            continue
        try:
            obj = model.model_validate(value).model_dump(mode="json")
        except Exception as exc:  # noqa: BLE001
            dropped.append(f"{key}: invalid ({str(exc).splitlines()[0]})")
            continue
        if obj.get("url"):
            obj["url"] = readable_url(obj["url"])
        if raw.get(key) != obj:
            raw[key] = obj
            done.append(phrase if key != "later" else f"{phrase} ({obj['status']})")
        if key == "later":
            record = Record.model_validate(raw)
            answers["follow_up[]"] = reviewed(
                {"kind": "record_fields", "fields": {"later": obj}},
                sentence(obj["note"]),
                source_refs(record, [obj.get("url")]),
                ["later"],
                coverage="partial",
            )

    role = patch.get("ai_role")
    if role:
        try:
            obj = AIRole.model_validate(role).model_dump(mode="json")
            if raw.get("ai_role") != obj:
                if (
                    raw.get("ai_role", {}).get("status") != "assessed"
                    and obj["status"] == "assessed"
                ):
                    done.append("assessed the AI's contribution")
                else:
                    done.append("revised the account of the AI's contribution")
                raw["ai_role"] = obj
                if obj["status"] == "assessed":
                    answers["ai_contribution"] = reviewed(
                        {"kind": "record_fields", "fields": {"ai_role": obj}},
                        sentence(obj["statement"]),
                        [
                            f"{raw['id']}-source-{i:04d}"
                            for i in range(1, len(raw["evidence"]) + 1)
                        ],
                        ["ai_role"],
                        coverage="partial",
                    )
        except Exception as exc:  # noqa: BLE001
            dropped.append(f"ai_role: invalid ({str(exc).splitlines()[0]})")

    mv = patch.get("model_version")
    if mv:
        if not checker.ok(mv.get("url"), mv.get("quote")):
            dropped.append("model_version: quotation not found")
        elif raw.get("model_version") != mv["value"]:
            raw["model_version"] = mv["value"]
            done.append("named the model version")

    echoes = patch.get("echoes") or []
    added_echoes = 0
    seen = {
        (e.get("setting"), e.get("date")) for e in raw["replication"].get("echoes", [])
    }
    for i, echo in enumerate(echoes):
        try:
            obj = Echo.model_validate(echo).model_dump(mode="json")
        except Exception as exc:  # noqa: BLE001
            dropped.append(f"echoes[{i}]: invalid ({str(exc).splitlines()[0]})")
            continue
        if obj.get("source"):
            obj["source"] = readable_url(obj["source"])
        if (obj["setting"], obj.get("date")) in seen:
            continue
        raw["replication"].setdefault("echoes", []).append(obj)
        seen.add((obj["setting"], obj.get("date")))
        added_echoes += 1
    if added_echoes:
        done.append(
            f"recorded {NUMBER.get(added_echoes, added_echoes)} other attempt{'s' if added_echoes > 1 else ''} to repeat the benefit"
        )

    addition = (patch.get("account_addition") or "").strip()
    if addition and addition not in raw["account"]:
        raw["account"] = raw["account"].rstrip() + " " + sentence(addition)

    record = Record.model_validate(raw)

    stage = patch.get("deployment_stage")
    if stage and stage.get("value") in STAGE_SENTENCE:
        if stage.get("quote") and not checker.ok(stage.get("url"), stage["quote"]):
            dropped.append("deployment_stage: quotation not found")
        else:
            answer = f"{STAGE_SENTENCE[stage['value']]} {sentence(stage.get('reason'))}".strip()
            answers["deployment_stage"] = reviewed(
                {
                    "kind": "structured",
                    "data": {
                        "classification": stage["value"],
                        "answer": answer,
                        "scope": "The period and activity described in the case.",
                    },
                },
                answer,
                source_refs(record, [stage.get("url")]),
                ["account", "evidence"],
            )
    kind = patch.get("case_kind")
    if kind and kind.get("value") in KIND_SENTENCE:
        answer = (
            f"{KIND_SENTENCE[kind['value']]} {sentence(kind.get('reason'))}".strip()
        )
        answers["case_kind"] = reviewed(
            {
                "kind": "structured",
                "data": {
                    "classification": kind["value"],
                    "answer": answer,
                    "scope": "The period and activity described in the case.",
                },
            },
            answer,
            source_refs(record, []) or [f"{record.id}-source-0001"],
            ["account", "evidence"],
        )
    answers["claims[].evidence_strength"] = reviewed(
        {
            "kind": "structured",
            "data": {
                "answer": f"{record.claim_status}. {record.claim_basis}",
                "evidence_word": record.evidence_word,
                "claim_status": record.claim_status,
            },
        },
        f"{record.claim_status}. {record.claim_basis}",
        [f"{record.id}-source-{i:04d}" for i in range(1, len(record.evidence) + 1)],
        ["evidence"],
    )

    evaluations = []
    for i, ev in enumerate(patch.get("evaluations") or []):
        if ev.get("quote") and not checker.ok(ev.get("source_url"), ev["quote"]):
            dropped.append(f"evaluations[{i}]: quotation not found")
            continue
        evaluations.append(ev)
    if evaluations:
        answers["__evaluations__"] = evaluations

    return raw, done, dropped, answers


def evaluation_answers(profile: dict, record: Record, evaluations: list[dict]) -> dict:
    """Family and child answers for evaluations found in the source review."""
    if profile["families"]["evaluations"]["state"] == "value_present":
        return {}
    ids, labels = [], []
    for n, ev in enumerate(evaluations, 1):
        refs = source_refs(record, [ev.get("source_url")])
        label = (
            next((r for r in refs if not r.startswith("http")), None)
            or f"{record.id}-evaluation-{n}"
        )
        ident = f"{record.id}-evaluation-{n}"
        ids.append(ident)
        labels.append((ident, label, ev, refs))
    refs_all = list(dict.fromkeys(r for _, _, _, refs in labels for r in refs))
    family = {
        "state": "value_present",
        "value": {
            "kind": "identifiers",
            "identifiers": ids,
            "role": "Evaluations of the benefit",
        },
        "record_ids": ids,
        "provenance": {
            "kind": "source_review",
            "basis": REVIEW_BASIS,
            "source_refs": refs_all,
            "reviewed_on": TODAY,
        },
        "review_state": "reviewed",
        "coverage": "partial",
    }
    out = {"__families__": {"evaluations": family}}
    names = [f"Study {n}" for n in range(1, len(labels) + 1)]
    ident_text = " ".join(
        (
            f"{name}: {sentence(ev.get('design') or 'evaluation')}"
            if len(labels) > 1
            else sentence(ev.get("design") or "Evaluation")
        )
        for name, (_, _, ev, _) in zip(names, labels)
    )
    out["evaluations[].id"] = reviewed(
        {
            "kind": "identifiers",
            "identifiers": ids,
            "role": "Evaluations of the benefit",
        },
        ident_text,
        refs_all,
        ["evidence"],
    )
    for child in EVAL_CHILDREN:
        parts = []
        for name, (_, _, ev, _) in zip(names, labels):
            text = (ev.get(child) or "").strip()
            if text:
                parts.append(
                    f"{name}: {sentence(text)}" if len(labels) > 1 else sentence(text)
                )
        key = f"evaluations[].{child}"
        if parts:
            text = " ".join(parts)
            out[key] = reviewed(
                {"kind": "text", "text": text}, text, refs_all, ["evidence"]
            )
        else:
            resolution = {
                "state": "unresolved",
                "reason": "The evaluation does not state this detail.",
                "provenance": {
                    "kind": "source_review",
                    "basis": REVIEW_BASIS,
                    "record_fields": ["evidence"],
                    "source_refs": refs_all,
                    "reviewed_on": TODAY,
                },
                "review_state": "reviewed",
                "coverage": "partial",
            }
            Resolution.model_validate_json(json.dumps(resolution))
            out[key] = resolution
    return out


def depth_change(before: dict, after: dict) -> str:
    """Say what changed for each group: a depth given, changed or taken away."""
    given, changed, removed = [], [], []
    for group, depth in after.items():
        was = before.get(group)
        if was == depth:
            continue
        who = GROUP_WORD[group]
        if was is None:
            given.append(f"{depth} for {who}")
        elif depth is None:
            removed.append(f"{was} for {who}")
        else:
            changed.append(f"for {who} from {was} to {depth}")
    for group, was in before.items():
        if group not in after and was is not None:
            removed.append(f"{was} for {GROUP_WORD[group]}")
    parts = []
    if given:
        parts.append("rated the depth " + " and ".join(given))
    if changed:
        parts.append("changed the depth " + " and ".join(changed))
    if removed:
        parts.append(
            "removed the depth "
            + " and ".join(removed)
            + ", which the sources do not show"
        )
    return ", and ".join(parts) if parts else "kept every depth"


def revision_text(done: list[str]) -> str:
    if not done:
        return ""
    text = "; ".join(done)
    return text[0].upper() + text[1:] + "."


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--patches", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    records = json.loads(RECORDS.read_text())
    bundle = profile_store.read_bundle(PROFILES)
    by_id = {r["id"]: i for i, r in enumerate(records)}
    prof_at = {p["case_id"]: i for i, p in enumerate(bundle["profiles"])}
    checker = Checker()
    report = {}
    for path in sorted(args.patches.glob("AIBD-*.json")):
        patch = json.loads(path.read_text())
        rid = patch.get("id") or path.stem
        if args.only and rid not in args.only:
            continue
        if rid not in by_id:
            log.warning("no record %s", rid)
            continue
        original = records[by_id[rid]]
        revised, done, dropped, answers = apply_patch(original, patch, checker)
        evaluations = answers.pop("__evaluations__", None)
        added = answers.pop("__added__", [])
        source = added[0] if added else None
        if done:
            revised.setdefault("revisions", []).append(
                {
                    "date": TODAY,
                    "change": revision_text(done),
                    "source": source,
                    "editor": "AIBD",
                }
            )
        record = Record.model_validate(revised)
        profile = bundle["profiles"][prof_at[rid]]
        if evaluations:
            answers.update(evaluation_answers(profile, record, evaluations))
        families = answers.pop("__families__", None)
        if families:
            answers["__families__"] = families
        bundle["profiles"][prof_at[rid]] = refresh_profile(profile, revised, answers)
        records[by_id[rid]] = revised
        report[rid] = {
            "changes": done,
            "dropped": dropped,
            "answers": sorted(k for k in answers if not k.startswith("__")),
        }
        log.info(
            "%s: %s%s",
            rid,
            revision_text(done) or "profile answers only",
            f" (dropped {len(dropped)})" if dropped else "",
        )

    catalog = load_requirement_catalog(ROOT / "data" / "requirements.json")
    tmp = ROOT / "data" / ".profiles.check.json"
    dump(tmp, bundle)
    try:
        load_profiles(tmp, records, catalog, ROOT / "data" / "collections.json")
    finally:
        tmp.unlink(missing_ok=True)
    log.info("merged %d patches; profiles valid", len(report))
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1))
    if args.write:
        dump(RECORDS, records)
        dump(PROFILES, bundle)
        log.info("written")


if __name__ == "__main__":
    main()
