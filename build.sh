#!/bin/sh
# Rebuilds devsecops-starter.zip, the file people download. Run it after every change.
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/starter"
cp -R README.md LICENSE setup.sh files "$tmp/starter/"
(cd "$tmp" && zip -qrX new.zip starter)
mv "$tmp/new.zip" devsecops-starter.zip
