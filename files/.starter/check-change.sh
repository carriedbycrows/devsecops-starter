#!/bin/sh
# Judges what a pull request does to the safety net. It fails if the change switches a check off,
# deletes a test, or adds code without a test. Usage: check-change.sh <before> <after>
#
# A real need gets through with one line in a commit message: "Check-exception: the reason".
# The problems then turn into warnings that show the reason to whoever merges.
set -eu
before=$1
after=$2
changed() { git -c core.quotePath=false diff --name-only --find-renames --diff-filter="$1" "$before" "$after"; }
pick() { grep -E -- "$1" || :; }
drop() { grep -vE -- "$1" || :; }

code='\.(py|jsx?|tsx?|mjs|cjs|vue|svelte|go|rb|php|java|kt|cs|rs|swift)$'
test='(^|/)(tests?|__tests__|specs?|e2e|cypress)/|(^|/)test_[^/]*$|[._-](test|spec)\.[a-z]+$'
settings='\.config\.[a-z]+$|\.d\.ts$|^\.(starter|claude|githooks|github)/'
problems=

# 1. New lines that switch a check off. The three files left out name these words themselves.
added=$(git -c core.quotePath=false diff --no-color --no-ext-diff --no-renames -U0 "$before" "$after" | awk '
  /^diff --git / { header = 1 }
  /^@@/ { header = 0 }
  header && /^\+\+\+ / { file = $0; sub(/^\+\+\+ (b\/)?/, "", file); next }
  !header && /^\+/ { print file ": " substr($0, 2) }' |
  drop '^(.*\.md|\.starter/(check-change|self-test)\.sh|\.claude/hooks/guard\.sh): ')
anywhere='(^|[^A-Za-z0-9_])((it|test|describe|context|suite)\.(skip|only|todo)|x(it|describe|test)\(|fdescribe\(|pytest\.(mark\.)?(skip|xfail)|unittest\.(skip|expectedFailure))|gitleaks:allow|nosemgrep|zizmor: *ignore|--no-verify|passWithNoTests'
in_checks='^(\.github/|\.githooks/|\.starter/|([^:]*/)?package\.json)[^:]*: .*(continue-on-error: *true|\|\| *(true|:|exit 0)([^A-Za-z]|$))'
weak=$(printf '%s\n' "$added" | pick "$anywhere|$in_checks")
[ -z "$weak" ] || problems="$problems
These new lines switch a check off:
$weak
"

# 2. Deleted test files. A moved one is fine.
gone=$(changed D | pick "$code" | pick "$test")
[ -z "$gone" ] || problems="$problems
These test files were deleted:
$gone
"

# 3. Code without a test.
new_code=$(changed ACMR | pick "$code" | drop "$test" | drop "$settings")
new_tests=$(changed ACMR | pick "$code" | pick "$test")
if [ -n "$new_code" ] && [ -z "$new_tests" ]; then problems="$problems
This code changed, but no test did:
$new_code
"; fi

# 4. Changed safety files are allowed, but whoever merges should know.
safety=$(changed ACDMR | pick '^\.(starter|claude|githooks|github)/|^\.gitleaks\.toml$')
[ -z "$safety" ] || echo "::warning::This change touches the safety files. Merge it only if you know why: $(echo "$safety" | tr '\n' ' ')"

[ -n "$problems" ] || exit 0
echo "$problems"
reason=$(git log --format=%B "$before..$after" | sed -nE 's/^Check-exception: *([^ ].*)$/\1/p' | head -n 1)
if [ -n "$reason" ]; then
  echo "::warning::The problems above were let through on purpose. The reason given: $reason"
  exit 0
fi
echo "::error::This change weakens the safety net. The lines above say how. If it's on purpose, add a line to a commit message: Check-exception: the reason"
exit 1
