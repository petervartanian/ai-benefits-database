"""Public presentation of the mandatory questions and their resolutions."""

from collections import Counter, OrderedDict
from datetime import date
from functools import lru_cache
import re
from urllib.parse import urlsplit

from .benefits import BENEFIT_FIELD, benefits_from_profile

# Public exports replace generated bookkeeping with this short label.
PUBLIC_ASSIGNMENT_TEXT = "Editorial assignment."

# Sentences that narrate the curation process. The review symbol, the method and
# the review date already say what was done, so these sentences stay internal.
PROCESS_SENTENCES = re.compile(
    "|".join(
        (
            r"^preserved from the existing aibd record",
            r"^editorial assignment from retained material",
            r"^not yet checked against the sources",
            r"^the developer comes from the record and has not yet been checked",
            r"^left unknown, as the record states",
            r"^taken from a related field and not yet checked",
            r"^kept as the record states it and not yet checked",
            r"^mapped from (the retained case|dated review provenance|the revised aibd record)",
            r"this assignment performs no new",
            r"no new source review",
            r"no new evidentiary judgment",
            r"no external source was opened",
            r"(independent|no|infer) human approval",
            r"^mapped from the (existing case description|new case record)",
            r"^mapped from eligible fructus statements",
            r"each statement retains its source review status",
            r"for this assignment pass",
            r"retained proposals?\b",
            r"^curatorial presentation of the retained case summary",
            r"^derived from the existing case display properties",
            r"^stable within the fingerprinted record version",
            r"^separated the model, software, hardware, or operation already described",
            r"^restated the mechanical task already described",
            r"partial curatorial (review|mapping)",
            r"fresh (external )?source verification",
            r"original-source verification remains incomplete",
            r"^case-specific public-source inspection",
            r"^each retained proposal was compared",
            r"fields outside this scope retain their prior review status",
            r"^supporting retained fields",
            r"^existing paired_incident classification",
            r"^existing value object only",
            r"^the editor (individually |critically |independently )?(reviewed|compared|assigned|read|classified)",
            r"^reviewed against the cited sources on",
            r"^retained case context",
            r"this assignment does not claim",
            r"^no original source was newly inspected",
            r"^assign an explicit unresolved disposition",
            r"^preserve actual alternative ratings",
            r"do not infer agreement from their absence",
            r"^require an actual monetary-observation record",
            r"^do not calculate roi",
            r"do not invent wage rates",
            r"^map an existing exact claim/passage pair",
            r"a general citation list is not a complete claim-to-evidence map",
            r"^otherwise leave the relation unresolved",
            r"^preserve a documented assessor role",
            r"do not attribute ratings to peter",
            r"a known later field-review date can be recorded separately",
            r"\b(in )?this pass\b",
            r"^external access in",
            r"\bthis (partial )?review\b(?! system)",
            r"\bpartial (source )?review\b",
            r"\bnot (separately |fully |independently )?re-?checked\b",
            r"^re-?checked\b",
            r"\bnot (separately |fully )?re-?opened\b",
            r"could not (be )?re-?open",
            r"\bre-?opened (in|for|during) this\b",
            r"\bnot (separately |independently )?opened\b",
            r"source-lineage assessment",
            r"before marking coverage complete",
            r"^a claimed amount is not audited cash flow",
            r"^map only an explicit",
            r"^retain known artifact links",
            r"apply only within an identified",
            r"^read the relevant source passages and distinguish",
            r"^preserve (observed, estimated|the inspected source version)",
            r"\breturned (http )?4\d\d\b",
            r"\b(full|complete) (paper|page|text|manuscript) (was )?not read\b",
            r"does not verify the external originals",
            r"^identifiers correspond to the retained source order",
            r"^synchronized identifiers with",
            r"^inspected retained source",
            r"\b(fetch|request|download|page|corrigendum) (that )?timed out\b",
            r"\bthat timed out\b",
            r"crawl_livecrawl",
            r"retrieved through (its|their|the) public api",
            r"^each event retains its target",
            r"^dated reviews of the listed case fields",
            r"existing facts remain attributed to the retained account",
        )
    )
)
# Words that describe the record's own bookkeeping become plain words.
_RETAINED = re.compile(
    r"\bretained (?=([A-Z][\w’'.&-]*\s|[a-z]+-[a-z]+\s){0,2}(accounts?|sources?|reporting|"
    r"quotations?|field reports?|independent|evidence|passages?|case|records?|"
    r"reports?|discussion|articles?|coverage|releases?|statements?)\b)"
)
_PLAIN_WORDS = (
    (re.compile(r"\b([Tt])he retained material\b"), r"\1he material on record"),
    (re.compile(r"\b([Tt])he accessible abstract\b"), r"\1he abstract"),
    (re.compile(r"\bRetained (?=(accounts?|sources?|reporting|quotations?)\b)"), ""),
    (
        re.compile(r"(?<![\d.,])\b1 (source|quotation|account|report)s\b"),
        r"1 \1",
    ),
)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z“\"(])")


def strip_process_text(value) -> str:
    """Remove sentences that narrate curation; keep case-specific statements."""
    text = _plain(value) if value else ""
    return _strip_process(text) if text else ""


@lru_cache(maxsize=1 << 16)
def _strip_process(text: str) -> str:
    kept = [
        sentence
        for sentence in _SENTENCE_SPLIT.split(text)
        if not PROCESS_SENTENCES.search(sentence.strip().lower())
    ]
    text = _RETAINED.sub("", " ".join(kept).strip())
    for pattern, replacement in _PLAIN_WORDS:
        text = pattern.sub(replacement, text)
    # A sentence that began with a removed word starts with a capital again.
    text = re.sub(
        r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), text
    )
    return _humanize_field_names(text)


# Follow-up notes that recur on many records belong to the question, which the
# Fields page explains once; a case page shows only its own case's gaps.
GENERIC_FOLLOW_UPS: set[str] = set()


def note_generic_follow_ups(profiles, threshold: int = 25) -> None:
    """Record the follow-up notes that recur on at least ``threshold`` cases."""
    counts = Counter()
    for profile in profiles:
        data = profile if isinstance(profile, dict) else profile.model_dump()
        seen = set()
        for resolution in [*data["fields"].values(), *data["families"].values()]:
            note = _mapping(_mapping(resolution).get("provenance")).get("follow_up")
            if isinstance(note, str) and note.strip():
                seen.add(note.strip())
        counts.update(seen)
    GENERIC_FOLLOW_UPS.clear()
    GENERIC_FOLLOW_UPS.update(note for note, n in counts.items() if n >= threshold)


def _humanize_field_names(text: str) -> str:
    """Write stored field names, such as ai_role or outcomes[].duration, as words."""
    text = re.sub(r"(?<![\w/=#.-])ai_role\b", "AI role", text)
    text = re.sub(r"(?<![\w/=#.-])ai_contribution\b", "AI contribution", text)
    text = re.sub(
        r"(?<![\w/=#.-])([a-z]+)\[\]\.([a-z_]+)\b",
        lambda m: f"{m.group(1)} {m.group(2).replace('_', ' ')}",
        text,
    )
    text = re.sub(
        r"(?<![\w/=#.-])replication\.(must_hold|produced_by)\b",
        lambda m: m.group(1).replace("_", " "),
        text,
    )
    return re.sub(
        r"(?<![\w/=#.-])([a-z]+(?:_[a-z]+)+)\b(?![/.=#]\w)",
        lambda m: m.group(1).replace("_", " "),
        text,
    )


STATE_LABELS = {
    "value_present": "Recorded value",
    "not_reported": "Not reported",
    "unresolved": "Unresolved",
    "not_assessed": "Not assessed",
    "not_applicable": "Not applicable",
    "withheld": "Withheld",
    "source_unavailable": "Source unavailable",
}
STATE_EXPLANATIONS = {
    "value_present": "A value is recorded with its source or basis. Its review status is stated separately.",
    "not_reported": "The identified sources were reviewed and do not state an answer to this question.",
    "unresolved": "The available information does not settle this question.",
    "not_assessed": "This question has not yet been assessed.",
    "not_applicable": "This question has no applicable subject in this record.",
    "withheld": "Information is withheld from the public view.",
    "source_unavailable": "An identified source could not be inspected.",
}

REVIEW_LABELS = {
    "reviewed_complete": "Fully reviewed",
    "reviewed_partial": "Partly reviewed",
    "record_mapped": "Awaiting review",
    "not_assessed": "Not reviewed",
}


def _review_status(resolution):
    """Describe review progress independently of answer availability."""
    if resolution["state"] == "withheld":
        return None
    review = resolution.get("review_state", "not_assessed")
    if resolution["state"] == "not_assessed":
        return "not_assessed"
    if review == "reviewed":
        return (
            "reviewed_complete"
            if resolution.get("coverage") == "complete"
            else "reviewed_partial"
        )
    return "record_mapped" if review == "record_mapped" else "not_assessed"


def _field_qualifications(resolution, child):
    """Keep explicit inferences separate from availability and review progress."""
    state = resolution["state"]
    if state == "withheld":
        return [{"kind": state, "label": STATE_LABELS[state]}]
    qualifiers = []
    display = child.get("display") or resolution.get("display") or {}
    data = (child.get("value") or {}).get("data", {})
    if (
        display.get("inferred")
        or data.get("attribution") == "inferred"
        or any(
            data.get(key) is True
            for key in ("developer_jurisdiction_inferred", "location_inferred")
        )
    ):
        qualifiers.append({"kind": "inferred", "label": "Inferred"})
    if state in {"unresolved", "not_reported", "source_unavailable", "not_applicable"}:
        qualifiers.append({"kind": state, "label": STATE_LABELS[state]})
    return qualifiers


GROUP_NAMES = OrderedDict(
    (
        ("AI system and use", "AI system"),
        ("Benefits and beneficiaries", "Benefits"),
        ("Measurement and comparison", "Measurement"),
        ("Monetary value and costs", "Money"),
        ("Organizations and geography", "Setting"),
        ("Replication, follow-up, and decisions", "Follow-up"),
        ("Sources and claim evidence", "Evidence"),
        ("Ratings and interpretations", "Grades"),
        ("Record identity and dates", "The entry"),
        ("Interoperability and publication", "References"),
    )
)

DISPLAY_LABELS = {
    "id": "Number",
    "case_kind": "Scope",
    "case_links[]": "Related entries",
    "summary": "Summary",
    "sector": "Sector",
    "purpose": "Purpose",
    "record_dates": "Dates",
    "deployment_stage": "Stage",
    "version": "Version",
    "systems[].product_name": "System",
    "systems[].model_name": "Model",
    "systems[].model_version": "Release",
    "systems[].provider": "Provider",
    "systems[].component_role": "Role",
    "systems[].deployment_configuration": "Configuration",
    "systems[].inputs_outputs": "Data",
    "systems[].autonomy_permissions": "Autonomy",
    "workflow": "Workflow",
    "human_oversight": "Human oversight",
    "ai_relationship": "Relation to AI",
    "ai_contribution": "Contribution of the AI",
    "actors[]": "Participants",
    "places[]": "Jurisdictions",
    "actors[].ownership_control": "Control",
    "infrastructure_dependencies[]": "Dependencies",
    "cross_border_flows[]": "Cross-border connections",
    "strategic_assessments[]": "Geopolitical implications",
    "outcomes[].id": "Identifiers of outcomes",
    "outcomes[].claim": "Benefit",
    "outcomes[].benefit_type": "Category",
    "outcomes[].status": "Basis for the status",
    "outcomes[].stakeholder_group": "Kinds of beneficiary",
    "outcomes[].beneficiaries": "Beneficiaries",
    "outcomes[].beneficiary_count": "Reach",
    "outcomes[].distribution": "Distribution",
    "outcomes[].duration": "Duration",
    "outcomes[].unexpected": "Expected?",
    "outcomes[].tradeoffs": "Trade-offs",
    "evaluations[].id": "Studies",
    "evaluations[].design": "Design of the study",
    "evaluations[].measurement_method": "Measurement",
    "evaluations[].setting_sample": "Sample",
    "evaluations[].metric": "Measures",
    "evaluations[].comparator": "Comparison",
    "evaluations[].effect": "Results",
    "evaluations[].ai_uplift": "Additional value from AI",
    "evaluations[].uncertainty_limitations": "Limitations",
    "evaluations[].exposure": "Denominators",
    "evaluations[].reproduction_materials": "Materials for replication",
    "economics[].measure_type": "Kind of value",
    "economics[].currency_price_basis": "Currency",
    "economics[].period_unit": "Period",
    "economics[].realization": "Realization",
    "economics[].recipient_payer": "Who pays whom",
    "economics[].gross_net": "Net of costs?",
    "economics[].costs[]": "Included costs",
    "economics[].counterfactual": "Comparison",
    "economics[].valuation_method": "Method",
    "economics[].return_payback": "Return on investment",
    "sources[].id": "Numbers of the sources",
    "sources[].citation_locator": "Citations",
    "sources[].language": "Language",
    "sources[].relationship": "Ties to the system",
    "sources[].upstream_sources": "Original evidence",
    "sources[].access_version": "Access",
    "claims[].proposition": "Supported findings",
    "claims[].evidence_links": "Links to the evidence",
    "claims[].evidence_strength": "Strength of the evidence",
    "claims[].missingness": "Missing evidence",
    "assessments[].target": "Assessed benefits",
    "assessments[].depth": "Depth",
    "assessments[].rationale": "Reasons",
    "assessments[].status_basis": "Status of the outcome",
    "assessments[].rubric_version": "Rubric",
    "assessments[].assessor_date": "Assessor",
    "assessments[].alternatives": "Alternative assessments",
    "assessments[].display_confidence": "Fill",
    "replication.conditions": "Conditions for replication",
    "replication.attempts[]": "Attempts to repeat it",
    "follow_up[]": "Later findings",
    "availability": "Availability",
    "decisions[].institution_task": "Institutional decision",
    "decisions[].grounds": "Grounds",
    "decisions[].action_outcome": "Action taken",
    "decisions[].success_criterion": "Test of success",
    "external_references[]": "Other identifiers",
    "taxonomy_crosswalks[]": "Mappings to other schemes",
    "brief": "Brief",
    "revision_history[]": "Revisions",
}

GROUP_LABELS = {
    "personal": "People",
    "organizational": "Organizations",
    "societal": "Society",
}
SOURCE_RELATIONSHIPS = {
    "makers": "Developer",
    "deployer": "Operator",
    "beneficiary": "Beneficiary",
    "evaluator": "Evaluator",
    "independent": "Independent",
    "unknown": "Relationship unreported",
}

DATE_LABELS = {
    "event": "Observed",
    "source publication": "Source published",
    "source information": "Source information as of",
    "source access": "Source checked",
    "unassessed": "Basis of the date not assessed",
}
BENEFIT_STATUSES = {
    "reported": "Realized benefit",
    "intended": "Intended benefit",
    "tested": "Tested benefit",
    "mixed": "Partly realized benefit",
    "unclear": "Benefit status unclear",
}

# Reading mode presents the result and the evidence needed to interpret it.
# All other questions remain available in the complete field view.
READING_FIELDS = {
    "outcomes[].claim",
    "outcomes[].beneficiaries",
    "outcomes[].tradeoffs",
    "systems[].product_name",
    "systems[].model_name",
    "ai_contribution",
    "human_oversight",
    "evaluations[].design",
    "evaluations[].comparator",
    "evaluations[].effect",
    "evaluations[].uncertainty_limitations",
    "economics[].amount",
    "follow_up[]",
    "claims[].missingness",
    "sources[].upstream_sources",
    "sources[].access_version",
}

UNCERTAIN_ANSWERS = {
    "strategic_assessments[]": "The geopolitical implications are unclear.",
    "decisions[].action_outcome": "The result of an institutional decision is not established.",
    "decisions[].grounds": "The grounds for an institutional decision are unclear.",
    "decisions[].institution_task": "A relevant institutional decision has not been established.",
    "decisions[].success_criterion": "The criterion for a successful institutional decision is unclear.",
    "evaluations[].id": "A specific evaluation has not been identified.",
    "evaluations[].design": "The design of the study is unclear.",
    "evaluations[].measurement_method": "How the result was measured is unclear.",
    "evaluations[].setting_sample": "The sample of the study is unclear.",
    "evaluations[].metric": "The measure of the outcome is not established.",
    "evaluations[].comparator": "The comparison is not established.",
    "evaluations[].effect": "The size of the effect is not established.",
    "evaluations[].ai_uplift": "The improvement attributable to AI is not established.",
    "evaluations[].uncertainty_limitations": "The uncertainty around the result is not established.",
    "evaluations[].exposure": "The number of people exposed to the system is unclear.",
    "evaluations[].reproduction_materials": "The availability of materials for replication is unclear.",
    "economics[].amount": "The monetary value is not established.",
    "economics[].measure_type": "The kind of monetary value is unclear.",
    "economics[].currency_price_basis": "The currency is unclear.",
    "economics[].period_unit": "The period of the monetary estimate is unclear.",
    "economics[].realization": "Whether the monetary value was realized is unclear.",
    "economics[].recipient_payer": "Who pays whom is unclear.",
    "economics[].gross_net": "Whether the monetary figure includes costs is unclear.",
    "economics[].costs[]": "The costs included in the estimate are unclear.",
    "economics[].counterfactual": "The financial comparison is not established.",
    "economics[].valuation_method": "The method used to calculate monetary value is unclear.",
    "economics[].return_payback": "The return on investment is not established.",
    "outcomes[].id": "Individual benefits have no separate identifiers.",
    "assessments[].rubric_version": "The version of the rubric is unknown.",
    "assessments[].alternatives": "Alternative ratings have not been established.",
    "assessments[].assessor_date": "The assessor is not established.",
    "case_links[]": "Related entries have not been established.",
    "replication.attempts[]": "Whether others have replicated the result is unclear.",
    "outcomes[].beneficiary_count": "The number of beneficiaries is not established.",
    "outcomes[].beneficiaries": "The beneficiaries are not established.",
    "outcomes[].duration": "How long the benefit lasted is unclear.",
    "outcomes[].distribution": "How the benefit was distributed is unclear.",
    "outcomes[].tradeoffs": "The trade-offs are not established.",
    "follow_up[]": "Later outcomes are unknown.",
    "sources[].language": "The languages of the sources are unclear.",
    "claims[].evidence_strength": "The strength of the evidence for each claim is unclear.",
    "claims[].evidence_links": "How each source relates to the claim is unclear.",
    "claims[].missingness": "The remaining evidentiary gaps are unclear.",
    "external_references[]": "Other identifiers are not established.",
    "places[]": "The relevant jurisdictions are not established.",
    "actors[]": "The organizations responsible for the system are not established.",
    "systems[].model_name": "The underlying model is not identified.",
    "taxonomy_crosswalks[]": "A mapping to another taxonomy is not established.",
}


def _administrative_text(value):
    """Recognize generated bookkeeping, without removing substantive caveats."""
    text = _plain(value).lower()
    if text == PUBLIC_ASSIGNMENT_TEXT.lower():
        return True
    return text.startswith(
        (
            "editorial assignment from retained material",
            "the structured profile does not identify an established ",
            "this is an explicit unresolved assignment ",
            "explicit unresolved assignment ",
            "first establish whether a relevant ",
            "no documented set of alternative ratings or interpretations has been assigned",
            "the version of the depth rubric under which the retained assessments were made",
            "the case has not been divided into separately identified stakeholder-specific outcomes",
            "no case-to-case relationship has been assigned beyond the retained references",
            "the current replication list contains no recorded attempt",
            "a beneficiary count is not separately established",
            "no later account is recorded for this case. a dated update is needed",
            "original-language and translation metadata have not been assigned",
            "a supported answer about ",
            "costs and harms in this case remain unassessed. a linked comparable incident",
            "no external registry, collection, related-incident, or identified study reference has been assigned",
            "the relevant locations are not separately resolved in the retained fields",
            "no developer or deployer is identified in the retained actor fields",
            "a case-specific account of missing, disputed, unavailable, or unreported evidence has not been assigned",
            "the retained benefit label is ",
            "dated reviews of the listed case fields are recorded",
        )
    ) or bool(
        re.fullmatch(
            r"the record has .+ assessments, but the actual beneficiaries have not been separately extracted into this field\..*",
            text,
        )
        or re.fullmatch(
            r"the record contains \d+ source entries\. the strength of the evidence for each claim remains unassessed\.",
            text,
        )
        or re.fullmatch(
            r"the distribution of the .+ benefits has not been assessed\.", text
        )
        or re.fullmatch(
            r"the record identifies .+, but no separate underlying-model identification is available in this field\..*",
            text,
        )
        or (
            text.startswith(
                "the duration of the claimed benefit is not separately established."
            )
            and "the recorded follow-up says:" not in text
        )
    )


def catalog_groups(catalog):
    groups = OrderedDict()
    for field in catalog.case_fields:
        if field.visibility != "public":
            continue
        entry = field.model_dump(mode="json")
        entry["display_label"] = DISPLAY_LABELS.get(field.key, field.label)
        groups.setdefault(field.group, []).append(entry)
    return [
        {"name": name, "display_name": GROUP_NAMES.get(name, name), "fields": fields}
        for name, fields in groups.items()
    ]


def _mapping(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)
    return value if isinstance(value, dict) else {}


def _plain(value):
    """Keep scalar wording; never turn a nested object into a printed dump."""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (str, int, float)):
        return str(value).strip()
    if isinstance(value, list) and all(
        isinstance(item, (str, int, float, bool)) for item in value
    ):
        return ", ".join(dict.fromkeys(_plain(item) for item in value))
    return ""


def _sentences(parts):
    return " ".join(
        text if text.endswith((".", "!", "?")) else text + "."
        for part in parts
        if (text := _plain(part))
    )


def _date(value, precision="day"):
    if not value:
        return ""
    value = str(value)
    if precision == "unassessed":
        return f"{value[:4]} (precision unassessed)"
    if precision == "year":
        return value[:4]
    try:
        parsed = date.fromisoformat(value[:10])
    except ValueError:
        return value
    if precision == "month":
        return parsed.strftime("%B %Y")
    return f"{parsed.strftime('%B')} {parsed.day}, {parsed.year}"


def _source_identifiers(ids):
    ids = ids or []
    if not ids:
        return ""
    if len(ids) == 1:
        return ids[0]
    matches = [re.fullmatch(r"(.+-source-)(\d+)", identifier) for identifier in ids]
    if all(matches):
        prefixes = {match[1] for match in matches}
        numbers = [int(match[2]) for match in matches]
        if len(prefixes) == 1 and numbers == list(range(numbers[0], numbers[-1] + 1)):
            return f"{ids[0]}–{matches[-1][2]}"
    return ", ".join(ids)


def _ratings(ratings, key):
    rows = []
    for item in ratings or []:
        item = _mapping(item)
        group = GROUP_LABELS.get(item.get("group"), item.get("group", ""))
        if key == "assessments[].depth":
            depth = item.get("depth")
            rows.append(f"{group}: {depth if depth is not None else 'Not assessed'}")
        elif key == "assessments[].rationale":
            rows.append(f"{group}: {item['reason']}" if item.get("reason") else "")
        else:
            rows.append(group)
    return _sentences(dict.fromkeys(rows))


def _places(data):
    return _sentences(
        f"{label}: {text}"
        for field, label in (
            ("location", data.get("location_label") or "Benefit"),
            ("developer_country", "Developer"),
            ("deployer_country", "Operator"),
        )
        if (text := _plain(data.get(field)))
    )


def _mapped_answer(key, data, profile, record):
    direct = {
        "id": "id",
        "purpose": "purpose",
        "systems[].product_name": "system",
        "systems[].model_version": "model_version",
        "outcomes[].benefit_type": "benefit_type",
        "evaluations[].metric": "metric",
        "brief": "brief",
    }
    if key in direct:
        return _plain(data.get(direct[key])), ""
    if key in {"outcomes[].status", "assessments[].status_basis"}:
        status = data.get("benefit_status", "")
        return BENEFIT_STATUSES.get(status, status), ""
    if key == "title":
        return _plain(data.get("headline") or data.get("title")), ""
    if key == "summary":
        return _plain(data.get("summary")), ""
    if key == "outcomes[].claim":
        return _plain(record.get("metric") or record.get("summary")), ""
    if key == "workflow":
        # A migrated account is not itself a separate workflow assessment.
        steps = _mapping(data.get("replication")).get("produced_by", [])
        return _sentences(steps), ""
    if key == "ai_relationship":
        # The event category does not identify the route through AI. Preserve
        # the account of its contribution without inferring a relationship class.
        return (
            _plain(_mapping(data.get("ai_role")).get("statement")) or "Not assessed",
            "",
        )
    if key == "ai_contribution":
        return _plain(_mapping(data.get("ai_role")).get("statement")), ""
    if key == "outcomes[].unexpected":
        if isinstance(data.get("unexpected"), bool):
            return ("No" if data["unexpected"] else "Yes"), ""
        return "Not assessed", ""
    if key.startswith("assessments[].") or key == "outcomes[].stakeholder_group":
        return _ratings(data.get("ratings"), key), ""
    if key == "actors[]":
        return (
            _sentences(
                f"{label}: {data[field]}"
                for field, label in (
                    ("developer", "Developer"),
                    ("deployer", "Operator"),
                )
                if data.get(field)
            ),
            "",
        )
    if key == "places[]":
        return _places(data), ""
    if key == "sector":
        return _sentences(dict.fromkeys(data.get(k) for k in ("domain", "segment"))), ""
    if key == "record_dates":
        observed = _date(
            data.get("date_observed"),
            data.get("date_precision") or record.get("date_precision", "unassessed"),
        )
        basis = data.get("date_basis") or record.get("date_basis", "unassessed")
        label = DATE_LABELS.get(basis, "Basis of the date not assessed")
        revisions = data.get("revisions") or []
        updated = _date(revisions[-1].get("date")) if revisions else ""
        return (
            _sentences(
                [
                    f"{label}: {observed}" if observed else "",
                    f"Updated: {updated}" if updated else "",
                ]
            ),
            "",
        )
    if key == "sources[].citation_locator":
        return "Numbered references below.", ""
    if key == "sources[].id":
        return _source_identifiers(profile.get("source_ids")), ""
    if key == "sources[].relationship":
        relationships = (
            SOURCE_RELATIONSHIPS.get(item.get("written_by"), "Relationship unreported")
            for item in data.get("evidence", [])
        )
        return ", ".join(dict.fromkeys(relationships)), ""
    if key.startswith("economics[]."):
        money = _mapping(data.get("value"))
        target = {
            "economics[].amount": "amount",
            "economics[].measure_type": "what",
            "economics[].recipient_payer": "who",
        }.get(key)
        answer = _plain(money.get(target))
        if answer and key == "economics[].amount" and money.get("estimate"):
            answer = f"Estimate: {answer}"
        return answer, ""
    if key == "follow_up[]":
        later = _mapping(data.get("later"))
        return _sentences([_date(later.get("date")), later.get("note")]), ""
    if key == "replication.conditions":
        return _sentences(_mapping(data.get("replication")).get("must_hold", [])), ""
    if key == "replication.attempts[]":
        echoes = _mapping(data.get("replication")).get("echoes", [])
        if not echoes:
            return "No attempts recorded.", ""
        outcomes = Counter(echo.get("outcome", "unknown") for echo in echoes)
        places = "once elsewhere" if len(echoes) == 1 else f"in {len(echoes)} places"
        parts = [f"Tried again {places}"]
        if len(echoes) == 1:
            only = next(iter(outcomes))
            parts = [
                {
                    "recurred": "Tried again once elsewhere, where it recurred",
                    "did not recur": "Tried again once elsewhere, where it did not recur",
                }.get(only, "Tried again once elsewhere, with the outcome unknown")
            ]
        else:
            words = {
                "recurred": "It recurred in {}",
                "did not recur": "It did not recur in {}",
                "unknown": "In {} the outcome is unknown",
            }
            parts += [
                words.get(outcome, words["unknown"]).format(count)
                for outcome, count in outcomes.items()
            ]
        return _sentences(parts), ""
    if key == "revision_history[]":
        revisions = data.get("revisions") or []
        if revisions:
            return (
                f"{len(revisions)} revision{'' if len(revisions) == 1 else 's'}. Latest: {_date(revisions[-1].get('date'))}.",
                "",
            )
    if key == "external_references[]":
        references = [
            f"{name}: {value}"
            for name, value in _mapping(data.get("registry_ids")).items()
        ]
        incident = _mapping(data.get("paired_incident"))
        if incident:
            references.append(
                f"{incident.get('title', '')} ({incident.get('source', '')}, {incident.get('date', '')})"
            )
        return _sentences(references), ""
    # Preserve a single plain original field without recursing through accounts,
    # source objects, or metadata that happened to be included in the migration.
    if len(data) == 1:
        return _plain(next(iter(data.values()))), ""
    return "", ""


def _component(value):
    if text := _plain(value):
        return text
    data = _mapping(value)
    for key in ("model", "product", "name", "label", "value", "description"):
        if text := _plain(data.get(key)):
            return text
    return ""


def _source_limitations(data):
    limitations = data.get("limitations") or []
    if not isinstance(limitations, list):
        limitations = [limitations]
    return list(dict.fromkeys(text for item in limitations if (text := _plain(item))))


def _existing_measurement(key, record):
    """Retain concise published comparisons without upgrading field review."""
    comparator = _mapping(record.get("comparator"))
    if key == "evaluations[].metric":
        return _plain(record.get("metric")), ""
    if key == "evaluations[].comparator":
        answer = _plain(comparator.get("against"))
    elif key == "evaluations[].effect":
        answer = _sentences(
            f"{label}: {text}"
            for name, label in (("before", "Reference"), ("after", "Result"))
            if (text := _plain(comparator.get(name)))
        ) or _plain(record.get("metric"))
    else:
        return "", ""
    if not answer:
        return "", ""
    if comparator.get("basis") == "assumed" and (
        key == "evaluations[].comparator"
        or any(comparator.get(part) for part in ("before", "after"))
    ):
        # The assumption belongs to the comparison itself. A generic warning
        # supplies no additional editorial reasoning and should not become a note.
        answer = (
            f"Assumed alternative: {answer}"
            if key == "evaluations[].comparator"
            else f"Assumed comparison. {answer}"
        )
    return answer, ""


def _field_data(profile, key):
    """Read only an explicitly populated, public structured field."""
    resolution = profile.get("fields", {}).get(key, {})
    if resolution.get("state") != "value_present":
        return {}
    value = _mapping(resolution.get("value"))
    if value.get("kind") != "structured":
        return {}
    return _mapping(value.get("data"))


def _existing_system_details(key, profile, record):
    """Reuse direct facts without inferring a base model from its application.

    These answers supplement an unassessed field; they never change the stored
    state, review status, or provenance. A reviewed absence takes precedence.
    """
    if key == "systems[].provider":
        participants = profile.get("fields", {}).get("actors[]", {})
        if participants.get("state") == "withheld":
            return "", ""
        return _plain(record.get("developer")), ""
    if key == "systems[].component_role":
        model = _field_data(profile, "systems[].model_name")
        return _plain(model.get("component_role")), ""
    configuration = _field_data(profile, "systems[].deployment_configuration")
    if key == "systems[].inputs_outputs":
        return (
            _sentences(
                f"{label}: {text}"
                for name, label in (("inputs", "Inputs"), ("outputs", "Outputs"))
                if (text := _component(configuration.get(name)))
            ),
            "",
        )
    if key == "human_oversight":
        return (
            _sentences(
                dict.fromkeys(
                    configuration.get(name)
                    for name in ("human_decision", "human_action")
                    if _plain(configuration.get(name))
                )
            ),
            "",
        )
    return "", ""


def _existing_record_details(key, record):
    if key == "assessments[].status_basis":
        status = record.get("benefit_status")
        return BENEFIT_STATUSES.get(status, ""), ""
    if key == "brief":
        return _plain(record.get("brief")), ""
    if key == "places[]":
        return _places(record), ""
    if key == "actors[]":
        return _mapped_answer(key, record, {}, record)
    if key == "follow_up[]":
        later = _mapping(record.get("later"))
        return _sentences([_date(later.get("date")), later.get("note")]), ""
    if key.startswith("economics[]."):
        money = _mapping(record.get("value"))
        field = {
            "economics[].amount": "amount",
            "economics[].measure_type": "what",
            "economics[].recipient_payer": "who",
        }.get(key)
        answer = _plain(money.get(field))
        if answer and money.get("estimate") and field == "amount":
            answer = f"Estimated value: {answer}"
        return answer, ""
    return "", ""


def _structured_answer(key, data, profile):
    if key == "assessments[].display_confidence":
        return _plain(data.get("claim_status") or data.get("evidence_word")), ""
    if key == "places[]":
        answer = [_places(data)]
        notes = []
        for name, inferred_flag in (
            ("developer_note", "developer_jurisdiction_inferred"),
            ("location_note", "location_inferred"),
        ):
            if detail := _plain(data.get(name)):
                (notes if data.get(inferred_flag) else answer).append(detail)
        return _sentences(answer), _sentences(notes)
    if key == "systems[].provider":
        answer = _plain(data.get("provider") or data.get("application_developer"))
        note = (
            _plain(data.get("basis")) if data.get("attribution") == "inferred" else ""
        )
        return answer, note
    if key == "systems[].model_name":
        return _sentences([data.get("named_component"), data.get("scope")]), ""
    if key == "systems[].deployment_configuration":
        parts = []
        for name in (
            "configuration_label",
            "pipeline",
            "hardware",
            "feature",
            "software",
            "inputs",
            "outputs",
            "communications",
            "reported_workflow",
            "use",
        ):
            if text := _component(data.get(name)):
                parts.append(text)
        parts.append(_plain(data.get("qualification")))
        if missing := _plain(data.get("unreported_details")):
            parts.append(f"Not reported: {missing}")
        return _sentences(dict.fromkeys(parts)), ""
    if key == "sources[].upstream_sources":
        # Keep each existing limitation beside the evidence, without repeating
        # identical notes that the access field already displays.
        access = profile.get("fields", {}).get("sources[].access_version", {})
        access_data = _mapping(_mapping(access.get("value")).get("data"))
        repeated = (
            set(_source_limitations(access_data))
            if access.get("state") == "value_present"
            else set()
        )
        limitations = _sentences(
            limitation
            for limitation in _source_limitations(data)
            if limitation not in repeated
        )
        return _sentences(["The sources are listed below.", limitations]), ""
    if key == "sources[].access_version":
        parts = []
        if reviewed := data.get("reviewed_on"):
            parts.append(f"The sources were checked on {_date(reviewed)}")
        parts.extend(_source_limitations(data))
        return _sentences(parts), ""
    for name in ("answer", "statement", "summary", "description", "text"):
        if text := _plain(data.get(name)):
            return _sentences([text, data.get("qualification")]), ""
    # A scalar value is safe to retain. A complex, unlabeled structure needs a
    # reviewed display answer, not an automatic concatenation of all its leaves.
    if len(data) == 1:
        return _plain(next(iter(data.values()))), ""
    return "", ""


def _latest_revision(profile):
    history = _mapping(_mapping(profile.get("fields", {})).get("revision_history[]"))
    revisions = _mapping(_mapping(history.get("value")).get("fields")).get("revisions")
    dates = [
        str(item.get("date"))
        for item in revisions or []
        if isinstance(item, dict) and item.get("date")
    ]
    return max(dates) if dates else ""


# Stock answers written for every entry call it "the record"; the site says "benefit".
ENTRY_WORDS = [
    # Bookkeeping about how quotations were filed says nothing about the benefit.
    (
        re.compile(
            r"^The record attributes (?:\d+|its one) (?:retained )?quotations? to (?:their|its) cited sources?\. "
            r"(?:Their|Its) support for the particular benefit and AI-contribution claims remains unclassified\.$"
        ),
        "",
    ),
    (re.compile(r"^The record attributes "), "The editor attributes "),
    (
        re.compile(r"\bThe record links no related case\."),
        "No related incident is linked.",
    ),
    (
        re.compile(r"\bThe record revision removed the mapped value\."),
        "A revision removed the mapped value.",
    ),
    (
        re.compile(r"\bThe record contains original summaries"),
        "The benefit contains original summaries",
    ),
    (
        re.compile(r"\bAnother case in the database records the same deployment\."),
        "Another benefit in the database comes from the same deployment.",
    ),
]


def _entry_words(text: str) -> str:
    for pattern, replacement in ENTRY_WORDS:
        text = pattern.sub(replacement, text)
    return text


def _answer(key, resolution, profile, record, status_label):
    state = resolution["state"]
    if state == "withheld":
        return "Withheld", ""
    display = resolution.get("display") or {}
    administrative = _administrative_text(display.get("answer"))
    if key == "assessments[].assessor_date" and administrative:
        if latest := _latest_revision(profile):
            return f"AIBD, {_date(latest)}.", ""
    if display.get("answer") and not administrative:
        return _entry_words(display["answer"]), display.get("editor_note") or ""
    if state == "not_assessed" or (
        state == "unresolved"
        and resolution.get("review_state") != "reviewed"
        and (
            administrative
            or _administrative_text(resolution.get("reason"))
            or not resolution.get("reason")
        )
    ):
        answer, note = _existing_measurement(key, record)
        if not answer:
            answer, note = _existing_system_details(key, profile, record)
        if not answer:
            answer, note = _existing_record_details(key, record)
        if answer:
            return answer, note
    if state != "value_present":
        reason = resolution.get("reason") or ""
        if administrative or _administrative_text(reason):
            return UNCERTAIN_ANSWERS.get(key, STATE_LABELS[state]), ""
        if state == "not_applicable":
            return reason or STATE_LABELS[state], ""
        reason = reason if state != "not_assessed" else ""
        return reason or STATE_LABELS[state], ""
    value = resolution.get("value") or {}
    kind = value.get("kind")
    if kind == "text":
        return value.get("text", ""), ""
    if kind == "identifiers":
        if key == "sources[].id":
            return _source_identifiers(value.get("identifiers")), ""
        identifiers = value.get("identifiers", [])
        if key == "version" and len(identifiers) == 1:
            return f"SHA-256: {identifiers[0][:12]}…", ""
        return ", ".join(identifiers), ""
    if kind == "record_fields":
        answer, note = _mapped_answer(key, value.get("fields", {}), profile, record)
    elif kind == "structured":
        answer, note = _structured_answer(key, value.get("data", {}), profile)
    else:
        answer, note = "", ""
    return answer or status_label, note


def _reviewed_source_refs(resolution, source_ids):
    """Link a field's reviewed sources without implying review of legacy values."""
    provenance = _mapping(resolution.get("provenance"))
    if (
        resolution.get("state") == "withheld"
        or resolution.get("review_state") != "reviewed"
        or provenance.get("kind") != "source_review"
        or not provenance.get("reviewed_on")
    ):
        return []
    valid = set(source_ids)
    return list(
        dict.fromkeys(ref for ref in provenance.get("source_refs", []) if ref in valid)
    )


def _field_review(resolution, source_ids, answer, family=None):
    """Explain the stored review without treating displayed text as assessment."""
    state = resolution["state"]
    if state == "withheld":
        return None
    status = _review_status(resolution)
    label = REVIEW_LABELS[status]
    provenance = _mapping(resolution.get("provenance"))
    if state == "not_assessed":
        if answer == STATE_LABELS[state] and not provenance:
            return None
        explanation = "This question has not yet been assessed."
        if answer != STATE_LABELS[state]:
            explanation = "An answer is displayed, but this question remains marked as not assessed."
    elif status in {"reviewed_complete", "reviewed_partial"}:
        explanation = STATE_EXPLANATIONS[state]
    else:
        explanation = "The recorded information has not completed field review."

    methods = {
        "legacy_record": "Existing record",
        "curatorial": "Editorial judgment",
        "source_review": "Source review",
        "derivation": "Derivation",
    }
    source_refs = []
    external_sources = []
    known_sources = set(source_ids)
    for ref in dict.fromkeys(provenance.get("source_refs", [])):
        if ref in known_sources:
            source_refs.append(ref)
            continue
        try:
            address = urlsplit(ref)
        except ValueError:
            continue
        if address.scheme in {"http", "https"} and address.netloc:
            external_sources.append({"url": ref, "title": address.netloc})
    basis = strip_process_text(provenance.get("basis"))
    # The symbols communicate review status. Supporting details contain the
    # case-specific basis and evidence needed; generic curator instructions stay internal.
    if _administrative_text(basis):
        basis = ""
    follow_up = strip_process_text(provenance.get("follow_up"))
    if (
        _administrative_text(follow_up)
        or _plain(provenance.get("follow_up")) in GENERIC_FOLLOW_UPS
    ):
        follow_up = ""
    result = {
        "status": status,
        "label": label,
        "explanation": explanation,
        "scope": (
            f"This status follows the disposition of related {family}."
            if family
            else ""
        ),
        "method": methods.get(provenance.get("kind"), ""),
        "basis": basis,
        "reviewed_on": _date(provenance.get("reviewed_on")),
        "attempted_on": _date(provenance.get("attempted_on")),
        "follow_up": follow_up,
        "source_refs": source_refs,
        "external_sources": external_sources,
    }
    result["has_details"] = bool(
        basis
        or result["reviewed_on"]
        or result["attempted_on"]
        or follow_up
        or source_refs
        or external_sources
    )
    return result


# A comparable incident elsewhere, or another AIBD case about the same deployment.
RELATED_LINKS = {"comparable_harm", "same_deployment"}


def _related_links(resolution):
    """Render explicit related-case and comparable-harm links, never supplied HTML."""
    if resolution.get("state") != "value_present":
        return []
    value = _mapping(resolution.get("value"))
    if value.get("kind") != "structured":
        return []
    links = []
    for item in _mapping(value.get("data")).get("links", []):
        item = _mapping(item)
        url, title = _plain(item.get("url")), _plain(item.get("title"))
        if item.get("relation") not in RELATED_LINKS or not title:
            continue
        try:
            address = urlsplit(url)
        except ValueError:
            continue
        if address.scheme not in {"http", "https"} or not address.netloc:
            continue
        links.append({"url": url, "title": title})
    return links


def _echo_links(record):
    """Each attempt to repeat the benefit, as one dated line with its source."""
    if record is None:
        return []
    echoes = getattr(getattr(record, "replication", None), "echoes", None) or []
    links = []
    for echo in echoes:
        date = _date(getattr(echo, "date", None)) if getattr(echo, "date", None) else ""
        outcome = {"recurred": "it recurred", "did not recur": "it did not recur"}.get(getattr(echo, "outcome", ""), "outcome unknown")
        setting = _plain(getattr(echo, "setting", "")) or ""
        title = ", ".join(part for part in (date, setting, outcome) if part)
        url = _plain(getattr(echo, "source", "")) or ""
        try:
            address = urlsplit(url)
        except ValueError:
            address = None
        if not title:
            continue
        links.append({"url": url if address and address.scheme in {"http", "https"} and address.netloc else "", "title": title})
    return links


def profile_groups(catalog, profile, record=None):
    """Return public fields with compact display text and unchanged resolutions.

    ``record`` is optional and supplies an existing short summary when a legacy
    mapping included only the much longer account. No review status is upgraded.
    """
    groups = catalog_groups(catalog)
    benefits = benefits_from_profile(profile)
    # Only the editor's own briefs are called briefs; the rest are citable summaries.
    editor_brief = bool(
        record.get("brief")
        if isinstance(record, dict)
        else getattr(record, "brief", None)
    )
    record = _mapping(record)
    if not record:
        summary = profile.get("fields", {}).get("summary", {}).get("value", {})
        record = _mapping(summary.get("fields"))
    for group in groups:
        group["display_name"] = GROUP_NAMES.get(group["name"], group["name"])
        for field in group["fields"]:
            child_resolution = profile["fields"][field["key"]]
            resolution = child_resolution
            if resolution.get("family"):
                resolution = profile["families"][resolution["family"]]
            state = resolution["state"]
            label = STATE_LABELS[state]
            if (
                state == "value_present"
                and resolution.get("review_state") != "reviewed"
            ):
                label = REVIEW_LABELS[_review_status(resolution)]
            if (
                state == "value_present"
                and resolution.get("review_state") == "reviewed"
                and resolution.get("coverage") != "complete"
            ):
                label = "Partly reviewed"
            field["resolution"] = resolution
            field["status_label"] = label
            field["explanation"] = (
                resolution.get("reason")
                if state not in {"not_assessed", "withheld"}
                else None
            ) or STATE_EXPLANATIONS[state]
            field["display_label"] = DISPLAY_LABELS.get(field["key"], field["label"])
            if field["key"] == "brief" and not editor_brief:
                field["display_label"] = "Citable summary"
            if (
                field["key"] == "systems[].model_version"
                and state == "value_present"
                and resolution.get("review_state") != "reviewed"
                and not resolution.get("display")
            ):
                field["display_label"] = "Reported configuration"
            # A child can retain a known partial answer while the existence or
            # review of the wider family remains unresolved. Its presentation
            # does not supply an evaluation record or change the family state.
            answer_resolution = resolution
            if child_resolution.get("display"):
                answer_resolution = {
                    **resolution,
                    "display": child_resolution["display"],
                }
            if (
                child_resolution.get("family")
                and resolution.get("review_state") == "not_assessed"
                and state == "unresolved"
            ):
                answer_resolution = {
                    **answer_resolution,
                    "provenance": {
                        **(resolution.get("provenance") or {}),
                        **(child_resolution.get("provenance") or {}),
                    },
                    "reason": child_resolution.get("reason")
                    or resolution.get("reason"),
                }
                field["explanation"] = (
                    answer_resolution["reason"] or STATE_EXPLANATIONS[state]
                )
            answer, note = _answer(
                field["key"], answer_resolution, profile, record, label
            )
            plain = strip_process_text(answer) if isinstance(answer, str) else answer
            if answer and not plain:
                plain = UNCERTAIN_ANSWERS.get(field["key"], label)
            field["answer"] = plain
            field["editor_note"] = strip_process_text(note) if note else note
            if isinstance(field.get("explanation"), str):
                field["explanation"] = strip_process_text(
                    field["explanation"]
                ) or STATE_EXPLANATIONS.get(state, "")
            field["review"] = _field_review(
                answer_resolution,
                profile.get("source_ids", []),
                field["answer"],
                child_resolution.get("family"),
            )
            status = _review_status(resolution)
            field["review_status"] = (
                {"status": status, "label": REVIEW_LABELS[status]} if status else None
            )
            field["qualifications"] = _field_qualifications(
                resolution, child_resolution
            )
            if field["review"] and field["key"] == "assessments[].assessor_date":
                assessor = _field_data(profile, field["key"])
                field["review"]["assessor"] = _plain(assessor.get("assessor"))
                field["review"]["assessor_note"] = _plain(
                    assessor.get("human_approval")
                )
            if field["key"] == BENEFIT_FIELD and benefits:
                field["benefits"] = benefits
                field["answer"] = " ".join(
                    f"{benefit.title}. {benefit.statement}" for benefit in benefits
                )
                field["display_label"] = "Benefits"
            field["source_refs"] = (
                _reviewed_source_refs(
                    child_resolution if child_resolution.get("display") else resolution,
                    profile.get("source_ids", []),
                )
                if state != "withheld"
                else []
            )
            field["links"] = (
                _related_links(resolution)
                if field["key"] == "case_links[]"
                else _echo_links(record)
                if field["key"] == "replication.attempts[]"
                else []
            )
            provider_data = (
                _field_data(profile, "systems[].provider")
                if field["key"] == "systems[].provider"
                else {}
            )
            if field["key"] == "systems[].provider" and (
                (
                    state == "not_assessed"
                    and not resolution.get("display")
                    and field["answer"] != STATE_LABELS[state]
                )
                or (
                    provider_data.get("application_developer")
                    and not provider_data.get("provider")
                )
            ):
                # A developer is known here; a separate foundation-model
                # provider is not established by that fact.
                field["display_label"] = "Developer of the application"
    order = {name: index for index, name in enumerate(GROUP_NAMES)}
    groups.sort(key=lambda group: order.get(group["name"], len(order)))
    seen_notes = set()
    seen_absence_reasons = set()
    for group in groups:
        for field in group["fields"]:
            resolution = field["resolution"]
            reason = resolution.get("reason")
            if (
                reason
                and field["answer"] == reason
                and not resolution.get("display")
                and not profile["fields"][field["key"]].get("display")
                and resolution["state"] not in {"value_present", "withheld"}
            ):
                if reason in seen_absence_reasons:
                    field["answer"] = STATE_LABELS[resolution["state"]]
                else:
                    seen_absence_reasons.add(reason)
            note = field["editor_note"]
            if note and note in seen_notes:
                field["editor_note"] = ""
            elif note:
                seen_notes.add(note)
            field["reading"] = (
                field["key"] in READING_FIELDS
                and field["answer"] not in set(STATE_LABELS.values())
                and field["answer"] not in set(REVIEW_LABELS.values())
                and field["answer"] not in set(UNCERTAIN_ANSWERS.values())
            )
        group["reading_count"] = sum(field["reading"] for field in group["fields"])
    return groups


# The fields page explains each state in the site's own words. The catalog keeps
# its longer instructions to editors.
STATE_DESCRIPTIONS = {
    "value_present": "The field holds an answer with its basis. The answer alone does not prove that it is true.",
    "not_reported": "The sources were checked. They do not report the answer.",
    "unresolved": "The available information does not settle the question.",
    "not_assessed": "No one has checked the question yet.",
    "not_applicable": "The question does not apply to this benefit. Silence in the sources is not enough to show this.",
    "withheld": "The information is kept from public view.",
    "source_unavailable": "A source could not be inspected.",
}

# Labels for the fields that describe a whole collection.
COLLECTION_LABELS = {
    "collections[].scope": "Scope",
    "collections[].ascertainment": "How candidates were found",
    "collections[].counting_rules": "Rules for counting",
    "collections[].coverage_limits": "Limits of coverage",
    "collections[].capture_cadence": "How often sources are collected",
    "collections[].comparison_denominators": "Denominators",
}


def assessment_states(catalog):
    return {
        key: {
            "label": STATE_LABELS[key],
            "description": STATE_DESCRIPTIONS.get(key, description),
        }
        for key, description in catalog.availability_states.items()
    }
