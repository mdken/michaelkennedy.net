#!/usr/bin/env bash
# Rebuild the 1200x630 social share image from scripts/share-card/card.html.
set -euo pipefail
exec </dev/null
cd "$(dirname "$0")/.."
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
cp scripts/share-card/card.html "$TMP/"
cp web/sites/default/files/profile/mike-kennedy.jpg "$TMP/"
scripts/render.sh png "$TMP" card.html web/themes/custom/resume/images/share.png 1200x630
