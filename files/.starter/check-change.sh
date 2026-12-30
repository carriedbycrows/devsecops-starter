#!/bin/sh
# Judges what a pull request does to the safety net. It fails if the change switches a check off or edits
# the checks, deletes a test, or adds code without a test. Usage: check-change.sh <before> <after>
#
# A real need gets through with its reason in writing, where whoever merges can see it:
# - for one line: "reason: why" at the end of that line
# - for anything else: a line in a commit message, "Check-exception: why"
set -eu
before=$1
after=$2
g() { git -c core.quotePath=false "$@"; }
pick() { grep -E -- "$1" || :; }
drop() { grep -vE -- "$1" || :; }
changed_lines() { # "file: line" for every new line (+), or for new and removed lines (+-)
  signs=$1; shift
  g diff --no-color --no-ext-diff --no-renames -U0 "$before" "$after" "$@" | awk -v signs="$signs" '
    /^diff --git / { header = 1 }
    /^@@/ { header = 0 }
    header && /^(---|\+\+\+) / { if ($0 !~ /^(---|\+\+\+) \/dev\/null/) { file = $0; sub(/^(---|\+\+\+) ([ab]\/)?/, "", file); sub(/\t$/, "", file) }; next }
    !header && index(signs, substr($0, 1, 1)) { print file ": " substr($0, 2) }'
}
problems=
notes=
problem() { problems="$problems
$1
$(printf '%s\n' "$2" | sed 's/^/- /')
"; }
note() { notes="$notes
$1
$(printf '%s\n' "$2" | sed 's/^/- /')
"; }

code='\.(py|jsx?|tsx?|mjs|cjs|vue|svelte|go|rb|php|java|kt|cs|rs|swift)$'
test='(^|/)([Tt]ests?|__tests__|specs?|e2e|cypress|[^/]*\.Tests)/|(^|/)(test_[^/]*|tests\.py)$|[._-](test|spec)\.[a-z]+$|Tests?\.(cs|swift|java|kt|php)$'
no_test_needed='\.config\.[a-z]+$|\.d\.ts$|(^|/)(migrations|alembic/versions)/|^\.(starter|claude|githooks|github)/'
status=$(g diff --name-status --find-renames "$before" "$after")

# 1. New lines that switch a check off. The three files left out name these words themselves.
added=$(changed_lines + | drop '^([^:]*\.md|\.starter/(check-change|self-test)\.sh|\.claude/hooks/guard\.sh): ')
skips='(^|[^A-Za-z0-9_])((it|test|describe|context|suite)(\.[a-z]+)*\.(skip|only|todo|fixme)|x(it|describe|test)\(|f(it|describe)\(["'"'"'`]|this\.skip\(|self\.skipTest|t\.Skip|pytest\.(mark\.)?(skip|xfail)|unittest\.(skip|expectedFailure))'
in_tests=$(printf '%s\n' "$added" | awk -F': ' '{ print $1 }' | sort -u | pick "$code" | pick "$test")
weak=$(
  printf '%s\n' "$added" | pick "$skips" | while IFS= read -r line; do
    if printf '%s\n' "$in_tests" | grep -qxF -- "${line%%: *}"; then printf '%s\n' "$line"; fi
  done
  printf '%s\n' "$added" | pick 'gitleaks:allow|nosemgrep|zizmor: *ignore|--no-verify|passWithNoTests'
  printf '%s\n' "$added" | pick '^(\.github/|\.githooks/|([^:]*/)?package\.json)[^:]*: .*(continue-on-error: *true|\|\| *(true|:|exit 0)([^A-Za-z]|$))'
)
excused=$(printf '%s\n' "$weak" | pick 'reason: *[^ ]')
weak=$(printf '%s\n' "$weak" | drop 'reason: *[^ ]' | pick .)
[ -z "$excused" ] || note "These new lines switch a check off, and give a reason:" "$excused"
[ -z "$weak" ] || problem "These new lines switch a check off:" "$weak"

# 2. Changes to the checks themselves. New versions of the pinned tools, as Dependabot suggests them, are fine.
if g cat-file -e "$before:.starter/check-change.sh" 2>/dev/null; then
  edited=$(printf '%s\n' "$status" | awk -F'\t' '{ for (i = 2; i <= NF; i++) print $i }' | sort -u |
    pick '^(\.starter/|\.githooks/|\.claude/(settings\.json|hooks/)|\.github/workflows/checks\.yml$|\.gitleaks\.toml$|\.semgrepignore$)' |
    while IFS= read -r file; do
      lines=$(changed_lines +- -- "$file")
      rest=$(printf '%s\n' "$lines" | drop '^\.github/workflows/checks\.yml: *(- )?uses: [^ ]+@[0-9a-f]{40}( #.*)?$' | drop '^\.starter/tools\.txt: ')
      if [ -z "$lines" ] || [ -n "$rest" ]; then printf '%s\n' "$file"; fi
    done)
  [ -z "$edited" ] || problem "These files are the checks themselves:" "$edited"
fi
printf '%s\n' "$status" | awk -F'\t' '$1 ~ /^M/ { print $2 }' | pick '(^|/)package\.json$' | {
  while IFS= read -r file; do
    for side in "$before" "$after"; do
      g show "$side:$file" | node -e '
        let text = ""
        process.stdin.on("data", d => text += d).on("end", () => {
          let scripts = {}
          try { scripts = JSON.parse(text).scripts || {} } catch {}
          for (const k of Object.keys(scripts)) if (/^(test|lint|type-?check|types|check[-:]types)/.test(k)) console.log(k + "\t" + JSON.stringify(scripts[k]))
        })' | sed "s/^/$([ "$side" = "$before" ] && echo old || echo new)	/"
    done | awk -F'\t' -v file="$file" '$1 == "old" { old[$2] = $3 } $1 == "new" { new[$2] = $3 }
      END { for (k in old) if (!(k in new)) print "gone\t" file ": " k; else if (old[k] != new[k]) print "other\t" file ": " k " is now " new[k] }'
  done
} >"${TMPDIR:-/tmp}/scripts.$$"
gone=$(sed -n 's/^gone	//p' "${TMPDIR:-/tmp}/scripts.$$")
other=$(sed -n 's/^other	//p' "${TMPDIR:-/tmp}/scripts.$$")
rm -f "${TMPDIR:-/tmp}/scripts.$$"
[ -z "$gone" ] || problem "These test or lint commands were removed:" "$gone"
[ -z "$other" ] || note "These test or lint commands changed. Do they still test something?" "$other"

# 3. Deleted test files, or renamed so that they no longer run. A moved one is fine.
lost=$(printf '%s\n' "$status" | awk -F'\t' '$1 == "D" || $1 ~ /^R/ { print $2 "\t" $3 }' | while IFS='	' read -r old new; do
  if [ -n "$(printf '%s\n' "$old" | pick "$code" | pick "$test")" ] && [ -z "$(printf '%s\n' "$new" | pick "$code" | pick "$test")" ]; then printf '%s\n' "$old"; fi
done)
[ -z "$lost" ] || problem "These test files were deleted or no longer run:" "$lost"

# 4. Code without a test. A file that only moved (R100) needs none.
touched=$(printf '%s\n' "$status" | awk -F'\t' '$1 !~ /^D/ && $1 != "R100" { print $NF }')
new_code=$(printf '%s\n' "$touched" | pick "$code" | drop "$test" | drop "$no_test_needed")
new_tests=$(printf '%s\n' "$touched" | pick "$code" | pick "$test"; printf '%s\n' "$added" | pick '\.rs: *#\[(tokio::)?test\]')
if [ -n "$new_code" ] && [ -z "$new_tests" ]; then problem "This code changed, but no test did:" "$new_code"; fi

if [ -n "$notes" ]; then
  printf '%s\n' "$notes"
  echo "::warning::Look at this change before you merge it. The lines above say why."
fi
[ -n "$problems" ] || exit 0
printf '%s\n' "$problems"
reason=$(g log --format=%B "$before..$after" | sed -nE 's/^Check-exception: *([^ ].*)$/\1/p' | head -n 1)
if [ -n "$reason" ]; then
  printf '::warning::The problems above were let through on purpose. The reason given: %s\n' "$reason"
  exit 0
fi
echo "::error::This change weakens the safety net. The lines above say how. If it's on purpose, add a line to a commit message: Check-exception: the reason"
exit 1
