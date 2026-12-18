#!/usr/bin/env bash
# Export the site as static files into static/, print the resume to
# static/Mike-Kennedy-Resume.pdf with headless Edge, and upload it all by FTP
# when scripts/publish.env exists.
#
#   scripts/publish.sh            export, then upload if publish.env is set up
#   scripts/publish.sh --no-upload  export only
set -euo pipefail
exec </dev/null   # ddev reads stdin otherwise

cd "$(dirname "$0")/.."
ROOT=$(pwd)
ENV_FILE="$ROOT/scripts/publish.env"
UPLOAD=1
[[ "${1:-}" == "--no-upload" ]] && UPLOAD=0

SITE_URL=""
if [[ -f "$ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$ENV_FILE"
fi

ddev start >/dev/null
python3 scripts/export-static.py --out "$ROOT/static" --site-url "${SITE_URL:-}"
# The PDF is the front page printed with the theme's print styles.
scripts/render.sh pdf "$ROOT/static" index.html "$ROOT/static/Mike-Kennedy-Resume.pdf"

if [[ $UPLOAD -eq 0 ]]; then
  echo "Skipped upload (--no-upload)."
  exit 0
fi
if [[ ! -f "$ENV_FILE" ]]; then
  echo "No scripts/publish.env, so nothing was uploaded."
  echo "Copy scripts/publish.env.example to scripts/publish.env and fill it in to enable upload."
  exit 0
fi
: "${FTP_HOST:?FTP_HOST missing in publish.env}"
: "${FTP_USER:?FTP_USER missing in publish.env}"
: "${FTP_PASS:?FTP_PASS missing in publish.env}"
# Folder relative to the FTP account's root. Empty means upload straight into
# that root (for an FTP account whose directory is already the document root).
FTP_DIR="${FTP_DIR-public_html}"
FTP_DIR="${FTP_DIR#/}"; FTP_DIR="${FTP_DIR%/}"
REMOTE="ftp://$FTP_HOST/${FTP_DIR:+$FTP_DIR/}"

# Keep the password off the command line (visible in ps) by using a netrc file.
NETRC=$(mktemp)
trap 'rm -f "$NETRC"' EXIT
chmod 600 "$NETRC"
printf 'machine %s login %s password %s\n' "$FTP_HOST" "$FTP_USER" "$FTP_PASS" > "$NETRC"

echo "Uploading to $REMOTE ..."
cd "$ROOT/static"
count=0
while IFS= read -r -d '' f; do
  rel="${f#./}"
  curl --silent --show-error --fail --ssl-reqd --ftp-create-dirs \
       --netrc-file "$NETRC" -T "$f" "$REMOTE$rel"
  count=$((count + 1))
done < <(find . -type f -print0)
echo "Uploaded $count file(s). Old files on the server are left in place."
