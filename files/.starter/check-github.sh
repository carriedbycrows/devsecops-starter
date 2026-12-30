#!/bin/sh
# Looks for unsafe settings in .github. Usage: check-github.sh <zizmor> [before]
# With <before>, only what the change adds is a problem. Without it, everything is.
set -eu
scanner=$1
before=${2:-}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
look() { (cd "$1" && "$scanner" --offline --no-progress --min-severity medium --no-exit-codes --format json .github); }

if ! look . >"$work/now.json" 2>"$work/messages" || [ ! -s "$work/now.json" ]; then
  cat "$work/messages" >&2
  echo "::error::The scan of .github couldn't do its work, so nothing is known."
  exit 1
fi
echo '[]' >"$work/then.json"
if [ -n "$before" ]; then
  mkdir "$work/before"
  # If there was nothing to scan before, everything found now is new.
  git archive "$before" .github 2>/dev/null | tar -x -C "$work/before" 2>/dev/null || :
  look "$work/before" >"$work/answer.json" 2>/dev/null && [ -s "$work/answer.json" ] && mv "$work/answer.json" "$work/then.json" || :
fi
python3 - "$work/then.json" "$work/now.json" <<'EOF'
import collections, json, sys

def problems(path):
    found = collections.defaultdict(list)
    for p in json.load(open(path)):
        place = p["locations"][0]
        file = place["symbolic"]["key"]["Local"]["verbatim_path"]
        line = place["concrete"]["location"]["start_point"]["row"] + 1
        found[file, p["ident"]].append(f"- {file}, line {line}: {p['desc']}. {p['url']}")
    return found

old, now = problems(sys.argv[1]), problems(sys.argv[2])
# More of the same kind in the same file means that at least one is new.
new = [kind for kind in now if len(now[kind]) > len(old[kind])]
older = sum(len(now[kind]) for kind in now if kind not in new)
if older:
    print(f"{older} older problems were already there. Monday's run lists them.")
for kind in new:
    print("\n".join(now[kind]))
if new:
    print("::error::Unsafe settings in .github. Ask Claude to fix each one listed above.")
    sys.exit(1)
EOF
