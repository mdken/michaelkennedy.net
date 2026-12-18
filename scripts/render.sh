#!/usr/bin/env bash
# Render a local HTML page to PDF or PNG with Windows Edge (or Chrome),
# headless, from WSL. Nothing is downloaded.
#
#   scripts/render.sh pdf <folder> <page.html> <out.pdf>
#   scripts/render.sh png <folder> <page.html> <out.png> [WIDTHxHEIGHT]
#
# <folder> is copied to a Windows temp folder first, because the browser
# reads Windows paths more reliably than \\wsl.localhost ones. <page.html>
# is relative to <folder>.
set -euo pipefail
exec </dev/null

MODE=${1:?pdf or png}; SRC=${2:?folder}; PAGE=${3:?page}; OUT=${4:?output file}
SIZE=${5:-1200x630}

BROWSER=""
for b in "/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" \
         "/mnt/c/Program Files/Microsoft/Edge/Application/msedge.exe" \
         "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe"; do
  [[ -x "$b" ]] && { BROWSER=$b; break; }
done
[[ -n "$BROWSER" ]] || { echo "render.sh: Edge or Chrome not found under /mnt/c" >&2; exit 1; }

WIN_TEMP=$(cd /mnt/c && cmd.exe /c 'echo %TEMP%' 2>/dev/null | tr -d '\r')
WORK=$(wslpath -u "$WIN_TEMP")/resume-render-$$
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/site" "$WORK/profile"
cp -r "$SRC"/. "$WORK/site/"

W=$(wslpath -w "$WORK")
URL="file:///$(wslpath -w "$WORK/site/$PAGE" | tr '\\' '/')"
ARGS=(--headless --disable-gpu --no-first-run --no-default-browser-check
      --disable-extensions --hide-scrollbars --user-data-dir="$W\\profile")
case "$MODE" in
  pdf) "$BROWSER" "${ARGS[@]}" --no-pdf-header-footer --print-to-pdf="$W\\out.pdf" "$URL" >/dev/null 2>&1 ;;
  png) "$BROWSER" "${ARGS[@]}" --force-device-scale-factor=1 --window-size="${SIZE/x/,}" \
         --screenshot="$W\\out.png" "$URL" >/dev/null 2>&1 ;;
  *) echo "render.sh: mode must be pdf or png" >&2; exit 1 ;;
esac
# The browser only writes the file when the name has an extension.
[[ -s "$WORK/out.$MODE" ]] || { echo "render.sh: $BROWSER produced no output" >&2; exit 1; }
mkdir -p "$(dirname "$OUT")"
cp "$WORK/out.$MODE" "$OUT"
echo "Rendered $OUT"
