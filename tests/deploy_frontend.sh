#!/usr/bin/env bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
live="$tmp/live"
src="$tmp/upload/dist"
mkdir -p "$live/assets" "$src"
echo old > "$live/index.html"
echo old > "$live/assets/old.js"
inode=$(stat -c %i "$live")
cp -R frontend/dist/. "$src/"
publish() { bash scripts/deploy_frontend.sh "$src" "$live"; }
docker() { return 0; }
sleep() { return 0; }
curl() {
  case "${!#}" in
    */api/v1/health) echo ok ;;
    */) [[ -z "${FORBIDDEN:-}" ]] && cat "$live/index.html" ;;
    *) local url="${!#}"; cat "$live/assets/${url##*/}" ;;
  esac
}
export live
export -f docker sleep curl
mv "$src/assets" "$tmp/backup"
if publish; then exit 1; fi
grep -qx old "$live/index.html"
mv "$tmp/backup" "$src/assets"
publish
test "$(stat -c %i "$live")" = "$inode"
cmp frontend/dist/index.html "$live/index.html"
grep -qx old "$live/assets/old.js"
cp frontend/dist/index.html "$src/"
if FORBIDDEN=1 publish >/dev/null; then exit 1; fi
