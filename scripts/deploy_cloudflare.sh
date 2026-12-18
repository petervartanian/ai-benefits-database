#!/usr/bin/env bash
# Deploy the committed files of the personal site to Cloudflare, then send the changed public
# pages to IndexNow. Run it after committing and before pushing.
#   bash scripts/deploy_cloudflare.sh                 (pass --initialize once if the checkpoint is gone)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SITE="$ROOT/deploy/personal-site"
CF="$ROOT/hosting/petervartanian"
git -C "$SITE" fetch -q origin
git -C "$SITE" merge -q --ff-only origin/main
rm -rf "$CF/dist" && mkdir -p "$CF/dist"
git -C "$SITE" archive HEAD | tar -x -C "$CF/dist"
rm -rf "$CF/dist/.github" "$CF/dist/.gitignore" "$CF/dist/.gitattributes" "$CF/dist/.nojekyll"
# The site's sources stay out of the deploy: no page reads them, and the wordmark of Fruition is drawn inline
# from content/. A request for any of them answers 410.
rm -rf "$CF/dist/content" "$CF/dist/scripts" "$CF/dist/build.py" "$CF/dist/validate.py" "$CF/dist/browser_app.py" \
  "$CF/dist/cv_markdown.py" "$CF/dist/institution_logos.py" "$CF/dist/README.md" "$CF/dist/CNAME"
# Cloudflare reads the headers of the plain files from _headers and does not serve it.
cp "$CF/headers.txt" "$CF/dist/_headers"
# The AIBD's data files stay out of git. scripts/publish_site.sh stages them for every deploy.
if [ ! -f "$CF/aibd-data/records.csv" ]; then echo "no staged AIBD data: run scripts/publish_site.sh first"; exit 1; fi
mkdir -p "$CF/dist/aibd/data" && cp "$CF"/aibd-data/* "$CF/dist/aibd/data/"
cd "$CF" && npx --yes wrangler@4 deploy
# Both sitemaps must answer as XML and list only live pages, and retired pages must answer 410.
# Stop here otherwise, so that a broken sitemap never stays live unseen.
for attempt in $(seq 1 6); do
  if python3 "$ROOT/scripts/check_sitemaps.py"; then break; fi
  if [ "$attempt" = 6 ]; then echo "sitemap check failed: see the errors above"; exit 1; fi
  sleep 10
done
# Tell IndexNow about the changed public pages once Cloudflare serves this commit. The script
# refuses while any live page differs from the commit, so wait out the rollout and try again.
cd "$SITE"
for attempt in $(seq 1 12); do
  if out=$(python3 -u scripts/indexnow.py --state "$CF/indexnow-state.json" "$@" 2>&1); then
    echo "$out" | tail -1
    exit 0
  fi
  case "$out" in
    *"differs from the deployed commit"*) sleep 10 ;;
    *) echo "$out" | tail -1; exit 1 ;;
  esac
done
echo "IndexNow: Cloudflare still serves an older copy, so nothing was sent"
exit 1
