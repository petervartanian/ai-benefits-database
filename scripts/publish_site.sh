# Build the AIBD edition, copy the site into the personal-site clone, stage the data files
# for Cloudflare, refresh the allowlist, and run every check that the site's CI runs.
# Nothing is committed or pushed here. Cloudflare serves the site: after committing, run
# scripts/deploy_cloudflare.sh and push only then. The data files stay out of git; the
# deploy script adds them from the staging folder.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SITE="$ROOT/deploy/personal-site"
STAGE="$ROOT/hosting/petervartanian/aibd-data"
cd "$SITE"
git fetch -q origin
if [ -n "$(git status --porcelain)" ]; then echo "personal-site clone is not clean"; exit 1; fi
git merge -q --ff-only origin/main
echo "personal-site at $(git log --oneline -1)"

cd "$ROOT"
mkdir -p /tmp/aibdsess && rm -rf /tmp/aibdsess/site-release
uv run python -m aibd.build --records data/records.json --out /tmp/aibdsess/site-release
# The site publishes its own data. Files above Cloudflare's 25 MiB limit go out as .gz,
# beside one zip of every file; worklists and the monetary collection's old name stay out.
# A zip above the limit cannot shrink, so it goes out in parts that the worker joins at the
# zip's own address.
rm -rf "$STAGE" && mkdir -p "$STAGE"
python3 - "$STAGE" <<'PY'
import json, shutil, sys
from pathlib import Path
stage, data = Path(sys.argv[1]), Path("/tmp/aibdsess/site-release/data")
limit = 25 * 1024 * 1024
part_size = 20 * 1024 * 1024
kept = []
for path in sorted(data.iterdir()):
    if not path.is_file() or path.name == "coverage.csv" or "-candidates." in path.name or path.name.startswith("pecunia"):
        continue
    if path.stat().st_size > limit:
        if (data / (path.name + ".gz")).is_file():
            continue
        if path.suffix != ".zip":
            raise SystemExit(f"{path.name} exceeds 25 MiB and has no compressed copy")
        blob = path.read_bytes()
        parts = [blob[start : start + part_size] for start in range(0, len(blob), part_size)]
        for number, part in enumerate(parts, 1):
            (stage / f"{path.name}.part{number}").write_bytes(part)
        (stage / f"{path.name}.parts").write_text(json.dumps({"parts": len(parts), "length": len(blob)}) + "\n")
        print(f"{path.name} staged in {len(parts)} parts")
        kept.append(path.name)
        continue
    shutil.copy2(path, stage / path.name)
    kept.append(path.name)
print(f"staged {len(kept)} data files for Cloudflare")
PY
find /tmp/aibdsess/site-release -name .DS_Store -delete
# The release index serves the archive checks above, not visitors.
# The data files reach Cloudflare from the staging folder, not from git.
rsync -a --delete --delete-excluded --exclude /releases/ --exclude /data/ /tmp/aibdsess/site-release/ "$SITE/aibd/"

cd "$SITE"
python3 - <<'EOF'
import json, datetime
from pathlib import Path
root = Path(".")
files = json.loads(Path("content/public-files.json").read_text())
keep = [f for f in files if not f.startswith("aibd/")]
aibd = sorted(str(p) for p in Path("aibd").rglob("*") if p.is_file() and p.name != ".DS_Store")
Path("content/public-files.json").write_text(json.dumps(sorted(keep + aibd), indent=2) + "\n")
pages = json.loads(Path("content/public-pages.json").read_text())
for page in pages:
    if page.get("path") == "/aibd/":
        page["modified"] = datetime.date.today().isoformat()
Path("content/public-pages.json").write_text(json.dumps(pages, indent=2, ensure_ascii=False) + "\n")
print("allowlist:", len(keep), "other +", len(aibd), "aibd")
EOF
python3 build.py
# Stage first: the snapshot test lists tracked files, and removed files must be gone.
git add -A
# The checks come from the site's own workflow file, so that a test that the site renames or
# adds never leaves this script behind. The build ran above, and the tree holds staged
# changes by design, so those two steps of the workflow are left out.
python3 - > /tmp/aibdsess/site-checks.txt <<'EOF'
import re
import sys
from pathlib import Path

steps = re.findall(
    r"^\s*run:\s*(.+)$", Path(".github/workflows/jekyll-build.yml").read_text(), re.M
)
if not steps or any(step.strip() in ("|", ">") for step in steps):
    sys.exit("the site's workflow has a step that this script cannot read")
for step in steps:
    if step.strip() in ("python build.py", "git diff --exit-code"):
        continue
    print(re.sub(r"^python ", "python3 ", step.strip()))
EOF
while IFS= read -r step; do
  echo "check: $step"
  bash -c "$step"
done < /tmp/aibdsess/site-checks.txt
git add -A
echo "tracked MiB: $(git ls-files -z | xargs -0 stat -f %z | awk '{s+=$1} END {printf "%.1f", s/1048576}')"
git diff --cached --stat | tail -3
echo "next: commit, bash scripts/deploy_cloudflare.sh, then git push"
