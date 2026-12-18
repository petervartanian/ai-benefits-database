# AIBD

The AI Benefits Database collects reported and intended benefits of AI, with
cited evidence and separate assessments for each beneficiary group.

The original cases are in `data/records.json`. Mandatory field profiles are in
`data/profiles.json`, their 102 definitions are in `data/requirements.json`, and
versioned collection coverage is in `data/collections.json`. Each case requires
96 field groups (91 public, five internal), plus a reference to the six collection
definitions. A value is not required to be known: unassessed questions remain
explicit and cannot count as completed curation.

Assignment and review are counted separately. Every public question receives a
recorded answer or an explicit disposition. An unresolved assignment states what
is unknown and what evidence is needed; it does not count as a substantive review.
Retained facts can be mapped with partial coverage while their review remains
pending. The public coverage download includes each question's disposition,
review status, reason, and evidence needed. Conditional questions retain their
family relationship without inventing evaluation or monetary records.

Editorial inferences can supply useful qualified answers even when confirmation
remains unresolved. Keep the likely answer in the field's display. Use
`display.editor_note` to explain why that answer is the most likely. A substantive
editorial review can remain partial and unresolved. It does not establish that
the inferred fact was verified. Either an editor's note or an expert's note can
present a reasoned assessment with its basis and uncertainty stated plainly.

One record can contain several separately assessed benefits. Reviewed benefits
are stored in `outcomes[].claim.value.data.benefits` in its field profile. Each
has a stable identifier beneath the parent record, its own source references,
and explicit grades and evidence strength. Pages show these benefits together
under the parent title. Different beneficiary groups or additional studies of
the same result do not, by themselves, constitute separate benefits.

The shared mobile groups separate benefits for the same beneficiary beneath
a fork. That fork and the remaining beneficiary marks connect to one top line.
Each child retains its own depth and fill. Existing stakeholder assessments
remain visible when no separate benefit replaces them.

JSON exports retain this structure. The `benefits` column in CSV exports holds
the same list as JSON. An empty list means that separate benefits have not been
curated for that record. The database total continues to count records, and
records without this explicit list retain their existing presentation.

Fructus, **monetary outcomes**, is the separately curated monetary collection.
Its source claims are in `data/dividend.json`; the public page is `fructus.html`.
Public downloads are `data/fructus.json` and `data/fructus.csv`. Pending and contextual
amounts have separate candidate exports and are excluded from the curated set.
Amounts retain their currencies, periods, recipients, and accounting boundaries.
Each claim can hold several amounts. Source-stated currency equivalents refer
to the same economic observation, with their own evidence and review status.
The default display uses the currency of the monetary jurisdiction. It prefers
a source-stated local equivalent, then calculates a local equivalent where one
jurisdiction and a parsed amount are established. Regional or global amounts
with no single local currency retain their source denomination. Currency filters
use these local headline currencies. The optional USD view converts the same
economic observations without adding them. There is no grand total.

The jurisdiction audit is in `data/fructus-jurisdictions.json`. It follows the
place of the monetary outcome, not a company's headquarters. The fixed
October 2026 InforEuro snapshot is in `data/currency-rates.json`; each rate is
currency units per EUR. Conversions use Decimal arithmetic, retain intervals,
inequalities, units, and periods, and display three significant figures. These
are indicative nominal equivalents, not historical exchange rates, inflation
adjustments, or purchasing-power comparisons. Where a source gives a local
equivalent, the USD view uses that denomination at the same snapshot rates.
It does not substitute an older source-stated USD equivalent.

Original source wording, amounts, review statuses, and downloadable claims remain
unchanged. Missing rates and unparsed amounts have explicit fallback states.
The audit may contain a narrowly guarded numeric parsing override for display;
it must match the exact source wording and currency and does not change the raw
amount. Updating currencies requires a new sourced monthly snapshot and review
of the jurisdiction mapping. A checked secondary source may establish another
denomination of the same economic observation; separate amounts on curated
claims still require their own primary-source review.

Four further collections select cases from the same database:

- Querist: scrutiny and findings, including official material, legal proceedings,
  and documented challenges to earlier claims. Benefit claims and scrutiny appear
  side by side, with documents available beneath each case.
- Viator: cross-border cases, with developer headquarters and named case
  jurisdictions shown separately. Its map and jurisdiction selectors describe
  those places without implying that data or technology moved between them.
- Adyt: safeguards, distinguishing harm prevented from protective responses whose
  preventive effect has not been established. Measured, assumed, and undocumented
  comparisons can be selected separately, with available baselines shown.
- Chanticleer: security and threat-watching, including critical infrastructure
  and warnings of natural hazards. Cases are organized by domain and can be
  filtered by jurisdiction and benefit status. Dates retain their source basis.

Membership and its basis are defined in `aibd/curated_collections.py`. Each
collection has a page, search, filters, and JSON and CSV downloads under its
lowercase name. JSON downloads include the complete public case profiles. The
collections retain the original assessments and do not complete unassessed fields.

The current scope, selection rules, counting units, review cadence, and coverage
limits for all six collections appear on `fields.html`. Earlier versions remain
in the collection export. Membership references follow the same selectors as the
pages; pending monetary statements do not qualify as Fructus membership.

Reviewed field answers link to numbered sources. Source notes retain distinct
supplements and data deposits beneath their parent work, without counting them
as independent corroboration. Publication details are preserved in full. Sources
that concern only procedure, background, or contrary findings remain cited
without increasing confidence in the benefit. Their authorship remains separate.

Each collection has its own artwork and page composition. Artwork credits and
source URLs are in `data/collection-artwork.json`. Regenerate responsive images
with `uv run scripts/optimize_collection_art.py`; add `--check` to verify existing
assets. Original images remain outside the published site.

## Build

```
uv sync
uv run python -m aibd.build --records data/records.json --out site
```

Every edition is deposited at Harvard Dataverse under one DOI, 10.7910/DVN/HZ8IIB,
which names every edition and is never replaced. The same files are on Hugging Face
as the dataset `petervartanian/AIBD`.
The dataset card lists each edition with the revision that holds its files, and
`data/editions.json` records each edition with its revision and the Software
Heritage snapshot of the GitHub mirror `petervartanian/aibd-data`. The site always
shows the newest edition.

To publish a new edition, run `bash scripts/release/release.sh`. It needs the three
working clones under `deploy/` (ignored by git): `personal-site` (the website),
`hf-upload/AIBD` (the dataset's files and card) and `aibd-data` (the mirror), plus
the `hf` command with a token in `~/.cache/huggingface/token`. The script:

1. runs `scripts/publish_site.sh`, which builds the edition, stages the site in the
   website clone and runs that site's checks;
2. copies the edition's files into `deploy/hf-upload/AIBD`, uploads them to the
   dataset and adds the edition's revision to the card;
3. mirrors the files to GitHub, with files over 40 MiB stored gzip-compressed, tags
   the edition and asks Software Heritage to archive the mirror;
4. records the edition in `data/editions.json`, commits, publishes the site again,
   deploys it to Cloudflare and pushes both repositories.

Each step can be run again after an interruption. If the upload already happened,
pass its revision as `AIBD_HF_REVISION`. The website clone is shared with other
work on the site, so publish only into a clean clone.

The public case version covers the record, its public assessments, and the
displayed answers and notes. The source fingerprint continues to detect stale
profile mappings when source records change.

The initial case list renders 40 entries. Remaining rows stay inert until they
match the current view. The complete `all-cases.html` list remains available
without JavaScript. Retired explorer fragments are removed during a build, including
when an existing output directory is reused. The previous `search.json` index remains
available for older open tabs.

Image and font derivatives are checked in; ordinary builds do not require media
tools. Regenerate them with `uv run scripts/optimize_images.py` and
`uv run scripts/optimize_fonts.py`. Both commands support `--check` to detect stale
outputs. Keep the original artwork, logos, typefaces, and font licenses. Font
subsets preserve glyph coverage, spacing, variation axes, and layout features.
Each stylesheet and script has its own content version, so changing one leaves
the others cached.

Brand assets use the four-font gradient wordmark, a white reading surface, and
color and grayscale calibration bands. The shared-link image and compact
AI/BD icons are generated with `uv run scripts/generate_brand_assets.py`.
Append `--check` to verify the checked-in assets without changing them. The
generator also exports the full logo as a transparent PNG. The build publishes
browser icons, Apple home-screen artwork, and an app manifest scoped to AIBD.
Unused background originals stay outside the published site.

Date filters use supported event or source chronology, never access or revision
dates. Entries without a supported date remain available in the list. Case
collections initially mount 40 rows, while searches and counts cover every
entry. Full companion pages support reading without JavaScript, and printing
includes every matching entry.

The build emits Dataset structured metadata and an AIBD `sitemap.xml`. The host's
root `robots.txt` advertises that sitemap alongside its main website sitemap. New generated public files must also appear in the host repository's `content/public-files.json` allowlist.

## Add a record

Trace each claim to its original evidence before admitting a case or changing its
sources. Cite the original study, dataset, document, or firsthand account directly.
Follow embedded references, notes, appendices, and supplementary material to the
work that actually produced each finding. Different claims in one case may have
different primary sources. Preserve their locators, versions, and methods rather
than treating an institution's publication as primary for everything it cites.
Keep an additional source only when it adds evidence, verification, a correction,
or a material limitation. Record its contribution and shared origins in
`sources[].upstream_sources`. Repetition is not corroboration, and different
versions or formats of one work do not become independent sources.

An original source may have an interest in the result. Assess its independence
separately and retain independent scrutiny when it adds evidence. Select the lead
source for its direct support, not its outlet, document type, or a date match.
Keep publication dates and event dates distinct. If the original cannot be
inspected, identify the intermediary and the access limitation. Source review
applies only to the cases that have actually been checked.

Place the reviewed lead source first in the retained evidence and record
`lead_source_ref` and `retained_source_order` in the structured lineage assessment.
The interface preserves that order after a dated source review. Partial access
does not prevent an explicit lead and retained order from being honored when
both match the current source identifiers. Access limitations remain visible.
An earlier version can supply `chronology_source` (URL, title, and date) without
being counted as another work. Unreviewed lists keep their existing order until
a curator has traced their sources.

Append an object to `data/records.json` and create its full requirement profile.
The build rejects missing definitions, changed case fingerprints, invalid
collection references, and unsupported completion claims. Keep reviewed profile
values when updating a case and reassess fields affected by the change. Never
replace a reviewed profile with an automatic blank migration.

For a new dataset, initialize profiles once with
`uv run python scripts/migrate_requirements.py`. Repeating the command preserves
valid existing profiles; changed evidence stops it for deliberate review.
Migration maps existing data without claiming that sources were freshly reviewed.

 The fields are documented on the
site's Data page and in `site/data/schema.json` after a build. A record that
breaks a rule stops the build with the record's id and the rule.

## Check

```
uv run pytest
uv run black aibd tests scripts
```
