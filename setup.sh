#!/bin/sh
# Adds the starter to a project. Usage: sh setup.sh /path/to/project
# Never overwrites a file: if one is already there, it stops before adding anything.
# The only exception is your own .github/dependabot.yml, which it keeps.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
stop() { echo "$1" >&2; echo "Nothing was added to the project." >&2; exit 1; }
case "${1:-.}" in -*) stop "Give the project's folder, for example: sh setup.sh ." ;; esac
cd "${1:-.}"
if [ -n "$(git rev-parse --show-prefix 2>/dev/null || true)" ]; then
  stop "This folder is inside a bigger project. Run it in that project's top folder: $(git rev-parse --show-toplevel)"
fi
project=$(pwd)
for item in .claude .claude/* .githooks .github .github/* .starter .gitignore; do
  [ ! -L "$item" ] || stop "$item is a shortcut to somewhere else, so the starter could change files outside this project."
done
clash=$(cd "$here/files" && { find . -type f; echo ./.starter/README.md; } | while read -r f; do [ "$f" = ./.github/dependabot.yml ] || [ ! -e "$project/$f" ] || echo "  $f"; done)
if [ -n "$clash" ]; then
  echo "If an earlier setup was interrupted, finish it with: sh .starter/install-scanner.sh && sh .starter/self-test.sh" >&2
  stop "These files are already in the project:
$clash"
fi
old=$(git config core.hooksPath || true)
[ -z "$old" ] || stop "This project already uses its own git hooks ($old), and the starter would switch them off."
if git rev-parse --git-dir >/dev/null 2>&1; then
  for hook in "$(git rev-parse --git-path hooks)"/*; do
    case "$hook" in *.sample) continue ;; esac
    if [ -f "$hook" ] && [ -x "$hook" ]; then stop "This project already uses its own git hook ($hook), and the starter would switch it off."; fi
  done
else
  git init -q
fi
trap '[ $? -eq 0 ] || echo "NOT FINISHED: passwords are not being stopped yet. When the problem above is solved, run: sh .starter/install-scanner.sh && sh .starter/self-test.sh" >&2' EXIT
(cd "$here/files" && find . -type f) | while read -r f; do
  if [ -e "$f" ]; then echo "Kept your own ${f#./}. Compare it with starter/files/${f#./}."; continue; fi
  mkdir -p "$(dirname "$f")"
  cp "$here/files/$f" "$f"
done
cp "$here/README.md" .starter/README.md
touch .gitignore
if [ -s .gitignore ] && [ -n "$(tail -c 1 .gitignore)" ]; then echo >> .gitignore; fi
for line in '.env' '.env.*' '!.env.example' '.starter/bin/' '.starter/venv/'; do
  grep -qxF -- "$line" .gitignore || echo "$line" >> .gitignore
done
sh .starter/install-scanner.sh
sh .starter/self-test.sh
