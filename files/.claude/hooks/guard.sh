#!/bin/sh
# Claude Code runs this before every shell command. Exit 2 blocks the command.
# It catches mistakes. It does not stop someone who is trying to get round it.
input=$(cat | tr '\n' ' ')
cmd=$(printf '%s' "$input" | sed -nE 's/.*"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\1/p')
[ -n "$cmd" ] || cmd=$input
has() { printf '%s' "$cmd" | grep -Eiq -- "$1"; }
option() { printf '%s' "$bare" | grep -Eq -- "$1"; }
left() { printf '%s\n%s' "$rest" "$bare" | grep -Eq -- "$1"; }
block() { echo "Blocked by the starter's guard: $1" >&2; exit 2; }

# Words inside quotes, such as a commit message, don't count as options.
# A new line starts a new command, unless the line before it ends in a backslash.
bare=$(printf '%s' "$cmd" | sed -E 's/\\"[^"]*\\"//g; s/'"'[^']*'"'//g; s/\\\\\\n/ /g; s/\\n/;/g')
option 'git[^|;&]* commit[^|;&]* -[a-zA-Z]*n' && block "never skip the checks. Fix what they found."
has '--no-verif' && block "never skip the checks. Fix what they found."
option '(^|[;&|( ])HUSKY=0' && block "never skip the checks. Fix what they found."
# Looking at this setting is fine. Changing it switches the checks off.
changes=$(printf '%s' "$cmd" | sed -E 's/(^|\\n|[;&|(]) *git( -C [^ ;&|]+)? config( --(local|global|system|worktree|get|show-origin|show-scope)| get)* core\.[Hh]ooks[Pp]ath( 2>\/dev\/null)? *($|\\n|[;&|)])/;/g')
printf '%s' "$changes" | grep -iq 'core\.hookspath' && block "don't switch the checks off."
if option 'git[^|;&]* push[^|;&]* (--force([^-]|$)|-[a-zA-Z]*f|\+[^ ])' || has 'git[^|;&]* push[^|;&]* (\\"|'"'"')\+'; then
  block "no force-pushing, because it can erase other people's work. After a rebase, use --force-with-lease."
fi

# A search through a whole folder prints the .env files in it too, unless they are left out.
if option '(^|[|;&( ])[ef]?grep[^|;&]* (-[a-zA-Z]*[rR]|--(dereference-)?recursive)' && ! has '--exclude=[^ ]*\.env'; then
  where=$(printf '%s' "$bare" | sed -nE 's/.*grep[^|;&]* ([^ |;&]+) *([|;&].*)?$/\1/p')
  [ -d "$where" ] || where=.
  if [ -n "$(find "$where" -name node_modules -prune -o -name '.env*' ! -name '.env.example' ! -name '.env.sample' -print 2>/dev/null | head -n 1)" ]; then
    block "this search would also print a .env file. Add --exclude='.env*'."
  fi
fi

# What is left when plain commit messages and pull request texts are taken out.
rest=$cmd
if has 'git[^|;&]* commit|gh (pr|issue) '; then
  rest=$(printf '%s' "$rest" | sed -E '
    s/\$\(cat <<'"'EOF'"'\\n.*\\nEOF\\n\)//
    s/ (-[a-z]*m|-[bt]|--(body|title|message))[ =]\\"[^"$`]*\\"//g
    s/ (-[a-z]*m|-[bt]|--(body|title|message))[ =]'"'[^']*'"'//g')
fi
rest=$(printf '%s' "$rest" | sed -E 's/\\n/;/g')

# The safety files are changed with the Edit tool, which asks the person first.
files='(\.claude|\.githooks|\.github|\.starter|\.gitleaks\.toml|\.(gitleaks|semgrep)ignore|osv-scanner\.toml|zizmor\.ya?ml|\.husky/pre-commit)([^A-Za-z0-9_-]|$)'
writes='(rm|mv|cp|ln|tee|chmod|truncate|rsync|unlink|(sed|perl) [^;&|]*-[a-zA-Z]*i[^ ]*|git (rm|mv|checkout|restore))'
before='([^;&|]*[] "'"'"'/=\\])?'
if left "(^|[;&|( ])$writes $before$files" || left ">[>|]? *[^ ;&|]*$files" ||
  left "(^|[;&|( ])find $before$files.*-(delete|exec)" || left "(^|[;&|( ])cd $before$files.*[;&|( ]($writes |[^ ]*>)"; then
  block "change the safety files with the Edit tool, so the person is asked first."
fi

# Harmless uses of the name .env: hiding it from git, starting one from the example, loading it or looking whether it's there.
bare=
rest=$(printf '%s' "$rest" | sed -E '
  s/(echo|printf) (\\"|'"'"')?\.env[A-Za-z.*]*(\\?;)?(\\"|'"'"')? *>> *\.gitignore//g
  s/cp (-n )?\.env\.(example|sample) \.env(\.local)?( |;|&|$)/\4/g
  s/git rm( -[a-z-]+)* --cached( -[a-z-]+)* \.env[A-Za-z.]*( |;|&|$)/\3/g
  s/--env-file[= ]\.env[A-Za-z.]*//g
  s/(ls|touch|test|\[)( -[a-zA-Z]+)* \.env[A-Za-z.]*( |;|&|$)/\3/g
  s/\.env\.(example|sample)//g
  s/--exclude=[^ ]*//g')
left '(^|[^A-Za-z0-9_])\.env([^A-Za-z0-9_]|$)' && block "stay away from .env files. They hold secrets."
exit 0
