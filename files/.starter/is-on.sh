#!/bin/sh
# Answers whether passwords are stopped before each commit on this computer. Says nothing when all is well.
# Claude Code runs it at the start of every session, because Git doesn't copy this setting to a new computer.
cd "$(dirname "$0")/.." || exit 1
off() { echo "The password check is OFF on this computer: $1 Tell the person, then run: sh .starter/install-scanner.sh"; exit 1; }
main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)")
[ -x .starter/bin/gitleaks ] || [ -x "$main/.starter/bin/gitleaks" ] || off "the scanner isn't installed."
hook=$(git rev-parse --git-path hooks)/pre-commit
[ -x "$hook" ] || off "Git doesn't run it."
case "$hook" in
  .githooks/pre-commit | */.githooks/pre-commit) exit 0 ;;
  .husky/_/pre-commit | */.husky/_/pre-commit) hook=${hook%/_/pre-commit}/pre-commit ;; # Husky's own starts this one
esac
grep -v '^ *#' "$hook" 2>/dev/null | grep -q '\.githooks/pre-commit' || off "the project's own hook, $hook, doesn't start it."
