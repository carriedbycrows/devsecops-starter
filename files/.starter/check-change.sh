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
# The long number is Git's empty folder: a project's .gitattributes can't make a change invisible here.
g() { GIT_ATTR_SOURCE=4b825dc642cb6eb9a060e54bf8d69288fbee4904 git -c core.quotePath=false "$@"; }
pick() { grep -E -- "$1" || :; }
drop() { grep -vE -- "$1" || :; }
changed_lines() { # "file: line" for every new line (+), every removed one (-), or both (+-)
  signs=$1; shift
  g diff --no-color --no-ext-diff --no-renames -U0 "$before" "$after" "$@" | awk -v signs="$signs" '
    { gsub(/\r/, "") }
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
test='(^|/)([Tt]ests?|__tests__|specs?|e2e|cypress|[^/]*\.Tests)/|(^|/)(test_[^/]*|tests\.py|conftest\.py)$|[._-](test|spec)\.[a-z]+$|Tests?\.(cs|swift|java|kt|php)$'
no_test_needed='\.(config|stories)\.[a-z]+$|(^|/)\.[^/]*rc\.[a-z]+$|\.d\.ts$|(^|/)(migrations|alembic/versions)/|^\.(starter|claude|githooks|github)/'
in_test_files() { # keeps the lines "file: line" where the file is a test
  code=$code test=$test awk '{ file = $0; sub(/: .*/, "", file) } file ~ ENVIRON["code"] && file ~ ENVIRON["test"]'
}
status=$(g diff --name-status --find-renames "$before" "$after")

# 1. New lines that switch a check off. The three scripts left out name these words themselves, and so may a text.
added=$(changed_lines + | drop '^(\.starter/(check-change|self-test)\.sh|\.claude/hooks/guard\.sh): ')
texts=$(printf '%s\n' "$added" | pick '^[^:]*\.md: ' | drop '^\.starter/')
added=$(printf '%s\n' "$added" | drop '^[^:]*\.md: ')
skips='(^|[^A-Za-z0-9_])((it|test|describe|context|suite)(\.[a-z]+)*\.(skip|only|todo|fixme)|x(it|describe|test)\(|f(it|describe)\(["'"'"'`]|this\.skip\(|self\.skipTest|t\.Skip|pytest\.(mark\.)?(skip|xfail)|unittest\.(skip|expectedFailure)|@(Disabled|Ignore)([^A-Za-z]|$)|markTest(Skipped|Incomplete)|x(it|describe) ["'"'"']|(it|test|describe)\(.*\{ *(skip|todo): *(true|["'"'"']))'
made='^[^:]*(^|[/._-])(gen|generated|__generated__|mockServiceWorker)[/._-][^:]*: ' # files that a program writes
weak=$(
  printf '%s\n' "$added" | pick "$skips" | in_test_files
  printf '%s\n' "$added" | pick 'gitleaks:allow|(^|[^a-z])nosem|zizmor: *ignore|--no-verify|passWithNoTests|#\[ignore'
  printf '%s\n' "$added" | drop "$made" | pick '@ts-nocheck|eslint-disable([^-]|$)|biome-ignore-all|mypy: *ignore-errors|(flake8|ruff): *noqa|pylint: *skip-file'
  printf '%s\n' "$texts" | pick 'gitleaks:allow'
  printf '%s\n' "$added" | pick '^\.github/[^:]*: .*continue-on-error: *true'
  printf '%s\n' "$added" | pick '^(\.github/|\.githooks/|([^:]*/)?package\.json)[^:]*: .*[^a-z](test|vitest|pytest|jest|e2e|playwright|cypress|lint|eslint|stylelint|biome|ruff|check|typecheck|types|tsc|mypy|audit|scan|semgrep|gitleaks)([^a-z].*)?\|\| *(true|:|exit 0)([^A-Za-z]|$)'
)
given='reason *[:=] *["'"'"']?[^ "'"'"')]' # with "=", as pytest itself writes it
# A line that only moved to another place or file isn't new.
gone=$(mktemp)
trap 'rm -f "$gone"' EXIT
changed_lines - >"$gone"
weak=$(printf '%s\n' "$weak" | awk '{ text = $0; sub(/^[^:]*: /, "", text); gsub(/[ \t]/, "", text) } !second { old[text]; next } !(text in old)' "$gone" second=1 -)
excused=$(printf '%s\n' "$weak" | pick "$given")
weak=$(printf '%s\n' "$weak" | drop "$given" | pick .)
[ -z "$excused" ] || note "These new lines switch a check off, and give a reason:" "$excused"
[ -z "$weak" ] || problem "These new lines switch a check off:" "$weak"
silenced=$(printf '%s\n' "$added" | drop "$made" | pick 'eslint-disable-|@ts-ignore|biome-ignore |type: *ignore|# *noqa|pylint: *disable')
[ -z "$silenced" ] || note "These new lines silence a check for one line:" "$silenced"
words=$(g log -1 --format=%B "$after" | pick '\[(skip ci|ci skip|no ci|skip actions|actions skip)\]|^skip-checks: *true')
[ -z "$words" ] || problem "These words in the last commit message make GitHub skip the other checks:" "$words"

# 2. Changes to the checks themselves. New versions of the pinned actions, as Dependabot suggests them, are fine.
if g cat-file -e "$before:.starter/check-change.sh" 2>/dev/null; then
  edited=$(printf '%s\n' "$status" | awk -F'\t' '{ for (i = 2; i <= NF; i++) print $i }' | sort -u |
    pick '^(\.starter/|\.githooks/|\.claude/(settings\.json|hooks/)|\.github/workflows/(checks|safety-net)\.yml$|\.gitleaks\.toml$|\.gitleaksignore$|(\.github/)?zizmor\.ya?ml$)|(^|/)(osv-scanner\.toml|\.semgrepignore)$' |
    while IFS= read -r file; do
      lines=$(changed_lines +- -- "$file")
      rest=$(printf '%s\n' "$lines" | drop '^\.github/workflows/(checks|safety-net)\.yml: *(- )?uses: [^ ]+@[0-9a-f]{40}( #.*)?$')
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
lost_commands=$(sed -n 's/^gone	//p' "${TMPDIR:-/tmp}/scripts.$$")
other=$(sed -n 's/^other	//p' "${TMPDIR:-/tmp}/scripts.$$")
rm -f "${TMPDIR:-/tmp}/scripts.$$"
[ -z "$lost_commands" ] || problem "These test or lint commands were removed:" "$lost_commands"
[ -z "$other" ] || note "These test or lint commands changed. Do they still test something?" "$other"

# 3. Deleted test files, or renamed so that they no longer run. A moved one is fine.
lost=$(printf '%s\n' "$status" | awk -F'\t' '$1 == "D" || $1 ~ /^R/ { print $2 "\t" $3 }' | while IFS='	' read -r old new; do
  if [ -n "$(printf '%s\n' "$old" | pick "$code" | pick "$test")" ] && [ -z "$(printf '%s\n' "$new" | pick "$code" | pick "$test")" ]; then printf '%s\n' "$old"; fi
done)
[ -z "$lost" ] || problem "These test files were deleted or no longer run:" "$lost"
# Fewer tests than before, inside the files that are still there. One that only moved or got a new name is fine.
a_test='^[^:]*:[[:space:]]*((async )?def test|((it|test|specify)(\.[a-z]+)*|x(it|test))\(|(it|specify|scenario) ["'"'"']|func [Tt]est|((public|async) )*function test|#\[([a-z_]+::)?test|@(Parameterized)?Test([^A-Za-z]|$)|\[(Fact|Theory|Test|TestMethod))'
old_tests=$(changed_lines - | pick "$a_test" | in_test_files)
new_ones=$(changed_lines + | pick "$a_test" | in_test_files)
if [ -z "$lost" ] && [ "$(printf '%s' "$old_tests" | grep -c .)" -gt "$(printf '%s' "$new_ones" | grep -c .)" ]; then
  problem "There are fewer tests than before. These lines were removed or changed:" "$old_tests"
fi

# 4. Code without a test. A file that only moved (R100) needs none.
touched=$(printf '%s\n' "$status" | awk -F'\t' '$1 !~ /^D/ && $1 != "R100" { print $NF }')
new_code=$(printf '%s\n' "$touched" | pick "$code" | drop "$test" | drop "$no_test_needed")
new_tests=$(printf '%s\n' "$touched" | pick "$code" | pick "$test"; printf '%s\n' "$added" | pick '\.rs: *#\[(tokio::)?test\]')
untested=
if [ -n "$new_code" ] && [ -z "$new_tests" ]; then untested=$(printf '%s\n' "$new_code" | sed 's/^/- /'); fi

red=no
judge() { # judge <what is wrong> <the word that excuses it, in a commit message>
  reason=$(g log --format=%B "$before..$after" | sed -nE "s/^$2: *([^ ].*)\$/\1/p" | tr -d '\r' | head -n 1)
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
