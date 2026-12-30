#!/bin/sh
# Looks for packages with known security holes. Usage: check-packages.sh <osv-scanner> [before]
# With <before>, only holes that the change adds are a problem. Without it, every hole is.
#
# To accept a risk you know about, add this to osv-scanner.toml in the project's top folder,
# and put the line "Check-exception: why" in the commit message:
#   [[IgnoredVulns]]
#   id = "GHSA-..."
#   ignoreUntil = 2027-03-01
#   reason = "why this is safe for now"
set -eu
scanner=$1
before=${2:-}
work=$(mktemp -d)
trap '[ ! -d "$work/before" ] || git worktree remove --force "$work/before"; rm -rf "$work"' EXIT
settings=
[ ! -f osv-scanner.toml ] || settings=$(pwd)/osv-scanner.toml

look() { # look <folder> <answer>
  code=0
  "$scanner" scan source --allow-no-lockfiles ${settings:+--config "$settings"} --format json -r "$1" >"$2" 2>"$work/messages" || code=$?
  # 0 is nothing found and 1 is something found. Anything else means it couldn't look.
  [ "$code" -le 1 ]
}
look . "$work/now.json" || { cat "$work/messages" >&2; echo "::error::The package scan couldn't do its work, so nothing is known."; exit 1; }
echo '{}' >"$work/then.json"
if [ -n "$before" ]; then
  git worktree add --quiet --detach "$work/before" "$before"
  if look "$work/before" "$work/answer.json"; then mv "$work/answer.json" "$work/then.json"
  else echo "The scan couldn't read what was there before, so every hole counts as new."; fi
fi
python3 - "$work/then.json" "$work/now.json" <<'EOF'
import json, sys

def holes(path):
    found = {}
    for result in json.load(open(path)).get("results") or []:
        for p in result.get("packages") or []:
            for hole in p.get("vulnerabilities") or []:
                found[p["package"]["name"], hole["id"]] = p["package"]["version"]
    return found

# A newer version of a package that still has the same hole is not a new problem.
old, now = holes(sys.argv[1]), holes(sys.argv[2])
new = sorted(now.keys() - old.keys())
if len(new) < len(now):
    print(f"{len(now) - len(new)} older security holes were already there. Monday's run lists them.")
for name, hole in new:
    print(f"- {name} {now[name, hole]}: https://osv.dev/{hole}")
if new:
    print("::error::Packages with known security holes. Ask Claude to move each one listed above to a safe version.")
    sys.exit(1)
EOF
