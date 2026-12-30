#!/usr/bin/env bash
# Check a finished website build: bash scripts/check_site.sh /<base-path>
# Used by CI and by the Pages deploy, so a site with a missing deck or a blank
# demo is caught in the pull request and again before it ships.
set -euo pipefail

base="$1"
site="$(dirname "$0")/../website/_site"

for page in index.html slides/index.html demo/index.html deck/index.html; do
  test -f "$site/$page" || { echo "missing: $page"; exit 1; }
done

slides=$(grep -o '<section[^>]*class="[^"]*slide' "$site/slides/index.html" | wc -l)
echo "deck contains $slides slides"
test "$slides" -ge 30 || { echo "deck looks truncated"; exit 1; }

# The client is a built bundle. If the --base flag ever stops matching the Pages
# sub-path, the page loads blank with a 404 on its own JS.
grep -q "$base/demo/assets/" "$site/demo/index.html" \
  || { echo "demo client built with the wrong base path"; exit 1; }
