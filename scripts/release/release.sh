#!/bin/bash
# Publish the AI Benefits Database.
#
#   bash scripts/release/release.sh             the site only
#   bash scripts/release/release.sh --deposit   the site, and an edition under the one DOI
#
# The site is the working copy of the database: it is built, staged (scripts/publish_site.sh),
# committed, deployed to Cloudflare and pushed. Nothing else changes.
#
# A deposit is an editorial act, done on the editor's word. It puts the files of the current
# build on Hugging Face under the one DOI as one commit, copies them to the private GitHub
# mirror, publishes them as the one live version of the archive copy at Harvard Dataverse
# (scripts/release/harvard.py), records the edition in data/editions.json, and publishes the
# site again so that its citation names the deposited edition. The card names the current
# edition only. Software Heritage is not asked to archive anything
# (scripts/release/save_to_software_heritage.py stays for the day that changes).
#
# Needs the working clones under deploy/ (ignored by git): personal-site (the website), and
# for a deposit hf-upload/AIBD (the dataset's files and card) and aibd-data (the mirror), the
# hf command on PATH with a token in ~/.cache/huggingface/token.
#
# Every step can be run again. If the upload step already happened, pass its revision:
#   AIBD_HF_REVISION=<sha> bash scripts/release/release.sh --deposit
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
HF="$ROOT/deploy/hf-upload/AIBD"
MIRROR="$ROOT/deploy/aibd-data"
SITE="$ROOT/deploy/personal-site"
BUILD=/tmp/aibdsess/site-release
DATASET=petervartanian/AIBD
DEPOSIT=no
[ "${1:-}" = "--deposit" ] && DEPOSIT=yes
g() { git -c user.name="Peter H. Vartanian" -c user.email="176768912+petervartanian@users.noreply.github.com" "$@"; }

if [ "$DEPOSIT" = yes ]; then
  [ -f "$HF/README.md" ] || { echo "missing $HF/README.md"; exit 1; }
  [ -d "$MIRROR/.git" ] || { echo "missing mirror clone $MIRROR"; exit 1; }
  [ -z "$(git -C "$MIRROR" status --porcelain)" ] || { echo "mirror clone is not clean"; exit 1; }
  command -v hf >/dev/null || { echo "hf is not on PATH"; exit 1; }
  [ -s "$HOME/.cache/huggingface/token" ] || { echo "no Hugging Face token"; exit 1; }
fi

cd "$ROOT"
echo "== publish"; bash scripts/publish_site.sh 2>&1 | tail -2
ED=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$BUILD/data/manifest.json")
echo "== build $ED"
REV=none

if [ "$DEPOSIT" = yes ]; then
  python3 scripts/release/stage_upload.py "$BUILD" "$HF"
  cd "$HF"
  OUT=$(hf upload "$DATASET" . . --repo-type dataset --commit-message "Edition $ED" 2>&1 | grep -v -i token | tail -1)
  REV=$(echo "$OUT" | sed -n 's#.*/commit/\([0-9a-f]*\).*#\1#p')
  REV=${REV:-${AIBD_HF_REVISION:-}}
  [ -n "$REV" ] || { echo "no revision from the upload: $OUT"; exit 1; }
  echo "== hf revision $REV"

  python3 "$ROOT/scripts/release/mirror.py" "$HF" "$MIRROR"
  cd "$MIRROR"
  if [ -n "$(git status --porcelain)" ]; then git add -A && g commit -q -m "Edition $ED"; fi
  git tag -a "$ED" -m "Edition $ED" 2>/dev/null || true
  git push -q origin main && git push -q origin "$ED"
  echo "== mirror $(git rev-parse --short HEAD)"

  cd "$ROOT"
  # Harvard Dataverse holds the DOI's own copy. A failure there is reported and does not stop
  # the release: run scripts/release/harvard.py again by hand until Harvard has the edition.
  if [ -s "$HOME/.config/aibd/dataverse_token" ]; then
    HARVARD=$(python3 scripts/release/harvard.py "$HF" --go 2>&1 | tail -1) || true
  else
    HARVARD="HARVARD skipped: no token"
  fi
  echo "== $HARVARD"
  python3 scripts/release/add_edition.py data/editions.json "$BUILD/data/manifest.json" "$REV"
  cd "$SITE" && git reset -q -- aibd content/public-files.json content/public-pages.json sitemap.xml \
    && git checkout -q -- aibd content/public-files.json content/public-pages.json sitemap.xml && git clean -fdq aibd
  cd "$ROOT" && git add data/editions.json && g commit -q -m "Edition $ED: deposited under the one DOI"
  echo "== republish"; bash scripts/publish_site.sh 2>&1 | tail -1
fi

cd "$SITE"
if [ -n "$(git status --porcelain)" ]; then g commit -q -m "Update the AI Benefits Database"; fi
# Each step on its own line: a failed deploy stops the script here, before the pushes and
# before the word DEPLOYED.
cd "$ROOT"
bash scripts/deploy_cloudflare.sh 2>&1 | tail -2
git -C "$SITE" push -q
git push -q
echo "DEPLOYED $ED $REV ${HARVARD:-}"
