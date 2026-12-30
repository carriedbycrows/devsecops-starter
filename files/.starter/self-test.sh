#!/bin/sh
# Plants a fake password in a throwaway project and fails unless it is stopped.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
[ -z "$(git -C "$root" rev-parse --show-prefix)" ] || { echo "FAIL: these files must be in the project's top folder: $(git -C "$root" rev-parse --show-toplevel)" >&2; exit 1; }
[ "$(git -C "$root" config core.hooksPath || true)" = ".githooks" ] || { echo "FAIL: the check before each commit is switched off" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/.starter"
cp -R "$root/.githooks" "$root/.gitleaks.toml" "$tmp/"
cp -R "$root/.starter/bin" "$tmp/.starter/"
cd "$tmp"
git init -q
git config user.email test@example.com
git config user.name test
git config core.hooksPath .githooks
echo 'print("hello")' > ok.py
git add ok.py
git commit -qm ok || { echo "FAIL: normal code was stopped" >&2; exit 1; }
printf 'pass%s = "%s"\n' word hunter2 > bad.py
git add bad.py
if git commit -qm bad >/dev/null 2>&1; then echo "FAIL: the fake password got through" >&2; exit 1; fi
guard() { printf '{"tool_input":{"command":"%s"}}' "$1" | sh "$root/.claude/hooks/guard.sh" >/dev/null 2>&1; }
guard 'git status' || { echo "FAIL: Claude can't run a normal command" >&2; exit 1; }
if guard 'git commit --no-verify -m x'; then echo "FAIL: Claude can skip the check" >&2; exit 1; fi
if guard 'cat .env'; then echo "FAIL: Claude can print the secrets file" >&2; exit 1; fi
if guard 'rm -rf .githooks'; then echo "FAIL: Claude can delete the check" >&2; exit 1; fi
echo "PASS: normal code goes through, the fake password is stopped, and Claude's usual ways to skip or delete the check are blocked."
