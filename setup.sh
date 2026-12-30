#!/bin/sh
# Adds the starter to a project. Usage: sh setup.sh /path/to/project [--with-my-hooks]
# Never overwrites a file: if one of the starter's is already there, it stops before adding anything.
# It keeps your own .github/dependabot.yml, and adds Claude's limits to your own .claude/settings.json.
# --with-my-hooks: for a project with git hooks of its own. Adds one line to your pre-commit hook, so both run.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
stop() { echo "$1" >&2; echo "Nothing was added to the project." >&2; exit 1; }
folder=.
with_mine=no
for word in "$@"; do
  case "$word" in
    --with-my-hooks) with_mine=yes ;;
    -*) stop "Give the project's folder, for example: sh setup.sh ." ;;
    *) folder=$word ;;
  esac
done
cd "$folder"
if [ -n "$(git rev-parse --show-prefix 2>/dev/null || true)" ]; then
  stop "This folder is inside a bigger project. Run it in that project's top folder: $(git rev-parse --show-toplevel)"
fi
project=$(pwd)

# --- Look first
for item in .claude .claude/* .githooks .github .github/* .starter .gitignore .prettierignore; do
  [ ! -L "$item" ] || stop "$item is a shortcut to somewhere else, so the starter could change files outside this project."
done
clash=$(cd "$here/files" && { find . -type f; echo ./.starter/README.md; } | while read -r f; do
  case "$f" in (./.github/dependabot.yml | ./.claude/settings.json) continue ;; esac
  [ ! -e "$project/$f" ] || echo "  $f"
done)
if [ -n "$clash" ]; then
  echo "If an earlier setup was interrupted, finish it with: sh .starter/install-scanner.sh && sh .starter/self-test.sh" >&2
  stop "These files are already in the project:
$clash"
fi
add_limits() { # add_limits <read|write>: puts Claude's limits in the project's own settings
  python3 - "$here/files/.claude/settings.json" .claude/settings.json "$1" <<'EOF'
import json, sys

ours = json.load(open(sys.argv[1]))
theirs = json.load(open(sys.argv[2]))
for part in ("permissions", "hooks"):
    for name, items in ours[part].items():
        mine = theirs.setdefault(part, {}).setdefault(name, [])
        mine += [item for item in items if item not in mine]
if sys.argv[3] == "write":
    with open(sys.argv[2], "w") as f:
        json.dump(theirs, f, indent=2, ensure_ascii=False)
        f.write("\n")
EOF
}
if [ -f .claude/settings.json ]; then
  add_limits read 2>/dev/null || stop "The starter adds Claude's limits to your .claude/settings.json. That needs Python 3, and the file must be plain JSON without comments."
fi
hook=$(sh "$here/files/.starter/own-hook.sh") || { echo "Nothing was added to the project." >&2; exit 1; }
if [ -n "$hook" ] && [ "$with_mine" = no ]; then
  stop "This project already uses git hooks of its own, and the starter would switch them off. To let both run, add --with-my-hooks to the setup command. It adds one line to $hook."
fi

# --- Then add
[ -n "$(git rev-parse --git-dir 2>/dev/null || true)" ] || git init -q
trap '[ $? -eq 0 ] || echo "NOT FINISHED: passwords are not being stopped yet. When the problem above is solved, run: sh .starter/install-scanner.sh && sh .starter/self-test.sh" >&2' EXIT
if [ -f .claude/settings.json ]; then
  add_limits write
  echo "Added Claude's limits to your own .claude/settings.json."
fi
(cd "$here/files" && find . -type f) | while read -r f; do
  if [ -e "$f" ]; then
    [ "$f" = ./.claude/settings.json ] || echo "Kept your own ${f#./}. Compare it with starter/files/${f#./}."
    continue
  fi
  mkdir -p "$(dirname "$f")"
  cp "$here/files/$f" "$f"
done
cp "$here/README.md" .starter/README.md
add_lines() { # add_lines <file> <line...>: adds the lines that aren't there yet
  file=$1; shift
  touch "$file"
  if [ -s "$file" ] && [ -n "$(tail -c 1 "$file")" ]; then echo >>"$file"; fi
  for line in "$@"; do grep -qxF -- "$line" "$file" || echo "$line" >>"$file"; done
}
add_lines .gitignore '.env' '.env.*' '!.env.example' '.starter/bin/'
# Prettier would rewrite the starter's files, or call them wrong.
add_lines .prettierignore '.starter/' '.claude/' '.github/dependabot.yml' '.github/workflows/checks.yml' '.github/workflows/safety-net.yml'
sh .starter/install-scanner.sh ${hook:+--with-my-hooks}
sh .starter/self-test.sh
