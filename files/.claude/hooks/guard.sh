#!/bin/sh
# Claude Code runs this before every shell command. Exit 2 blocks the command.
# It catches mistakes. It does not stop someone who is trying to get round it.
input=$(cat | tr '\n' ' ')
cmd=$(printf '%s' "$input" | sed -nE 's/.*"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\1/p')
[ -n "$cmd" ] || cmd=$input
has() { printf '%s' "$cmd" | grep -Eiq -- "$1"; }
option() { printf '%s' "$bare" | grep -Eq -- "$1"; }
left() { printf '%s' "$rest" | grep -Eq -- "$1"; }
block() { echo "Blocked by the starter's guard: $1" >&2; exit 2; }

# Words inside quotes, such as a commit message, don't count as options.
# A new line starts a new command, unless the line before it ends in a backslash.
bare=$(printf '%s' "$cmd" | sed -E 's/\\"[^"]*\\"//g; s/'"'[^']*'"'//g; s/\\\\\\n/ /g; s/\\n/;/g')
option 'git[^|;&]* commit[^|;&]* -[a-zA-Z]*n' && block "never skip the checks. Fix what they found."
has '--no-verif' && block "never skip the checks. Fix what they found."
has 'core\.hookspath' && block "don't switch the checks off."
option 'git[^|;&]* push[^|;&]* (--force|-[a-zA-Z]*f|\+[^ ])' && block "no force-pushing. It can erase work."
# A search through a whole folder prints .env files too, unless they are left out.
if option '(^|[|;&( ])[ef]?grep[^|;&]* (-[a-zA-Z]*[rR]|--(dereference-)?recursive)' && ! has '--exclude=[^ ]*\.env'; then
  block "this search would also print .env files. Add --exclude='.env*'."
fi

# What is left when plain commit messages are taken out.
rest=$cmd
if has 'git[^|;&]* commit'; then
  rest=$(printf '%s' "$rest" | sed -E '
    s/\$\(cat <<'"'EOF'"'\\n.*\\nEOF\\n\)//
    s/ -[a-z]*m \\"[^"$`]*\\"//g
    s/ -[a-z]*m '"'[^']*'"'//g')
fi
rest=$(printf '%s' "$rest" | sed -E 's/\\n/;/g')

# The safety files are changed with the Edit tool, which asks the person first.
safety='([^;&|]*[] "'"'"'/=\\])?(\.claude|\.githooks|\.github|\.starter|\.gitleaks\.toml)([^A-Za-z0-9_-]|$)'
writes='(rm|mv|cp|ln|tee|chmod|truncate|rsync|unlink|(sed|perl) [^;&|]*-[a-zA-Z]*i[^ ]*|git (rm|mv|checkout|restore))'
if left "(^|[;&|( ])$writes $safety" || left ">[>|]? *[^ ;&|]*(\.claude|\.githooks|\.github|\.starter|\.gitleaks\.toml)([^A-Za-z0-9_-]|\$)"; then
  block "change the safety files with the Edit tool, so the person is asked first."
fi

# Harmless uses of the name .env: hiding it from git, starting one from the example, loading it or looking whether it's there.
rest=$(printf '%s' "$rest" | sed -E '
  s/(echo|printf) (\\"|'"'"')?\.env[A-Za-z.*]*(\\?;)?(\\"|'"'"')? *>> *\.gitignore//g
  s/cp (-n )?\.env\.example \.env(\.local)?( |;|&|$)/\3/g
  s/--env-file[= ]\.env[A-Za-z.]*//g
  s/(ls|touch|test|\[)( -[a-zA-Z]+)* \.env[A-Za-z.]*( |;|&|$)/\3/g
  s/\.env\.example//g
  s/--exclude=[^ ]*//g')
left '(^|[^A-Za-z0-9_])\.env([^A-Za-z0-9_]|$)' && block "stay away from .env files. They hold secrets."
exit 0
