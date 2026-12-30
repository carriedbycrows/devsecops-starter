#!/bin/sh
# Judges what a pull request does to the safety net. It fails if the change switches a check off or edits
# the checks, deletes a test, or adds code without a test. Usage: check-change.sh <before> <after>
#
# A real need gets through with its reason in writing, where whoever merges can see it:
# - for one line: "reason: why" at the end of that line
# - for code without a test: a line in a commit message, "No-test: why"
# - for anything else: a line in a commit message, "Check-exception: why"
# With CODE_NEEDS_A_TEST=no, code without a test is a warning.
set -eu
before=$1
after=$2
g() { git -c core.quotePath=false "$@"; }
pick() { grep -E -- "$1" || :; }
drop() { grep -vE -- "$1" || :; }
changed_lines() { # "file: line" for every new line (+), every removed one (-), or both (+-)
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

# 1. New lines that switch a check off. The three scripts left out name these words themselves, and so may a text.
added=$(changed_lines + | drop '^(\.starter/(check-change|self-test)\.sh|\.claude/hooks/guard\.sh): ')
texts=$(printf '%s\n' "$added" | pick '^[^:]*\.md: ' | drop '^\.starter/')
added=$(printf '%s\n' "$added" | drop '^[^:]*\.md: ')
skips='(^|[^A-Za-z0-9_])((it|test|describe|context|suite)(\.[a-z]+)*\.(skip|only|todo|fixme)|x(it|describe|test)\(|f(it|describe)\(["'"'"'`]|this\.skip\(|self\.skipTest|t\.Skip|pytest\.(mark\.)?(skip|xfail)|unittest\.(skip|expectedFailure))'
in_tests=$(printf '%s\n' "$added" | awk -F': ' '{ print $1 }' | sort -u | pick "$code" | pick "$test")
weak=$(
  printf '%s\n' "$added" | pick "$skips" | while IFS= read -r line; do
    if printf '%s\n' "$in_tests" | grep -qxF -- "${line%%: *}"; then printf '%s\n' "$line"; fi
  done
  printf '%s\n' "$added" | pick 'gitleaks:allow|nosemgrep|zizmor: *ignore|--no-verify|passWithNoTests'
  printf '%s\n' "$texts" | pick 'gitleaks:allow'
  printf '%s\n' "$added" | pick '^(\.github/|\.githooks/|([^:]*/)?package\.json)[^:]*: .*(continue-on-error: *true|\|\| *(true|:|exit 0)([^A-Za-z]|$))'
)
excused=$(printf '%s\n' "$weak" | pick 'reason: *[^ ]')
weak=$(printf '%s\n' "$weak" | drop 'reason: *[^ ]' | pick .)
[ -z "$excused" ] || note "These new lines switch a check off, and give a reason:" "$excused"
[ -z "$weak" ] || problem "These new lines switch a check off:" "$weak"

# 2. Changes to the checks themselves. New versions of the pinned tools, as Dependabot suggests them, are fine.
if g cat-file -e "$before:.starter/check-change.sh" 2>/dev/null; then
  edited=$(printf '%s\n' "$status" | awk -F'\t' '{ for (i = 2; i <= NF; i++) print $i }' | sort -u |
    pick '^(\.starter/|\.githooks/|\.claude/(settings\.json|hooks/)|\.github/workflows/(checks|safety-net)\.yml$|\.gitleaks\.toml$|\.(gitleaks|semgrep)ignore$|(\.github/)?zizmor\.ya?ml$)|(^|/)osv-scanner\.toml$' |
    while IFS= read -r file; do
      lines=$(changed_lines +- -- "$file")
      rest=$(printf '%s\n' "$lines" | drop '^\.github/workflows/(checks|safety-net)\.yml: *(- )?uses: [^ ]+@[0-9a-f]{40}( #.*)?$' | drop '^\.starter/tools\.txt: ')
      if [ -z "$lines" ] || [ -n "$rest" ]; then printf '%s\n' "$file"; fi
    done)
  [ -z "$edited" ] || problem "These files are the checks themselves, or tell them what to skip:" "$edited"
fi
line='# Security starter$' # what the setup adds to a project's own git hook
unhooked=$(changed_lines - | pick "$line")
if [ -n "$unhooked" ] && [ -z "$(changed_lines + | pick "$line")" ]; then problem "Your own git hook no longer starts the password check:" "$unhooked"; fi
workflows=$(printf '%s\n' "$status" | awk -F'\t' '$1 == "D" { print $2 }' | pick '^\.github/workflows/' | drop '/(checks|safety-net)\.yml$')
[ -z "$workflows" ] || note "These GitHub workflows were deleted. Did they check something?" "$workflows"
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
untested=
if [ -n "$new_code" ] && [ -z "$new_tests" ]; then untested=$(printf '%s\n' "$new_code" | sed 's/^/- /'); fi

red=no
judge() { # judge <what is wrong> <the word that excuses it, in a commit message>
  reason=$(g log --format=%B "$before..$after" | sed -nE "s/^$2: *([^ ].*)\$/\1/p" | head -n 1)
  if [ -n "$reason" ]; then
    printf '::warning::%s This was let through on purpose. The reason given: %s\n' "$1" "$reason"
  else
    echo "::error::$1 The lines above say where. If it's on purpose, add a line to a commit message: $2: the reason"
    red=yes
  fi
}
if [ -n "$notes" ]; then
  printf '%s\n' "$notes"
  echo "::warning::Look at this change before you merge it. The lines above say why."
fi
if [ -n "$problems" ]; then
  printf '%s\n' "$problems"
  judge "This change weakens the safety net." Check-exception
fi
if [ -n "$untested" ]; then
  printf '\nThis code changed, but no test did:\n%s\n' "$untested"
  if [ "${CODE_NEEDS_A_TEST:-yes}" = no ]; then echo "::warning::This code changed without a test."
  else judge "This code changed without a test." No-test; fi
fi
[ "$red" = no ]
