#!/bin/sh
# Prints the project's own pre-commit hook, if it has git hooks. The password check then starts from there,
# because Git runs only one set of hooks. Fails if the check can't be added to it.
stop() { echo "$1" >&2; exit 1; }
hook=
setting=$(git config core.hooksPath || true)
case "$setting" in
  "")
    git rev-parse --git-dir >/dev/null 2>&1 || exit 0
    for own in "$(git rev-parse --git-path hooks)"/*; do
      case "$own" in (*.sample) continue ;; esac
      if [ -f "$own" ] && [ -x "$own" ]; then hook=$(git rev-parse --git-path hooks)/pre-commit; fi
    done ;;
  .githooks) ;;
  /* | "~"*) stop "Git uses hooks from outside this project ($setting), and the starter would switch them off here. If this project doesn't need them, run: git init && git config core.hooksPath .githooks. Then start again." ;;
  .husky/_ | */.husky/_) hook=${setting%/_}/pre-commit ;; # the other files in there are Husky's own
  *) hook=$setting/pre-commit ;;
esac
if [ -f "$hook" ] && head -n 1 "$hook" | grep '^#!' | grep -Evq '(/| )(sh|bash|zsh|dash)( |$)'; then
  stop "$hook isn't a shell script, so the starter can't add its line."
fi
printf '%s\n' "$hook"
