#!/bin/sh
# Plants a fake password in a throwaway project and fails unless it is stopped.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
fail() { echo "FAIL: $1" >&2; exit 1; }
[ -z "$(git -C "$root" rev-parse --show-prefix)" ] || fail "these files must be in the project's top folder: $(git -C "$root" rev-parse --show-toplevel)"
sh "$root/.starter/is-on.sh" >&2 || fail "the check before each commit is switched off"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/.starter"
cp -R "$root/.githooks" "$root/.gitleaks.toml" "$tmp/"
cp -R "$root/.starter/bin" "$tmp/.starter/"
cd "$tmp"
git init -q
git config user.email test@example.com
git config user.name test
git config commit.gpgsign false
git config core.hooksPath .githooks
echo 'print("hello")' > ok.py
git add ok.py
git commit -qm ok || fail "normal code was stopped"
printf 'pass%s = "%s"\n' word hunter2 > bad.py
git add bad.py
if git commit -qm bad >/dev/null 2>&1; then fail "the fake password got through"; fi

settings=$root/.claude/settings.json
grep -qs '\.claude/hooks/guard\.sh' "$settings" || fail "Claude's limits aren't connected in .claude/settings.json"
if grep -Eq '"disableAllHooks" *: *true' "$settings"; then fail "Claude's limits are switched off in .claude/settings.json"; fi
guard() { printf '{"tool_input":{"command":"%s"}}' "$1" | sh "$root/.claude/hooks/guard.sh" >/dev/null 2>&1; }
guard 'git status' || fail "Claude can't run a normal command"
if guard 'git commit --no-verify -m x'; then fail "Claude can skip the check"; fi
if guard 'cat .env'; then fail "Claude can print the secrets file"; fi
if guard 'rm -rf .githooks'; then fail "Claude can delete the check"; fi
echo "PASS: normal code goes through, the fake password is stopped, and Claude's usual ways to skip or delete the check are blocked."
