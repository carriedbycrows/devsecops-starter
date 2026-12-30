#!/bin/sh
# Runs the project's own tests, lint and type checks, in every folder that has them.
# Knows npm, pnpm and Python. Add your own line before the summary for anything else.
set -eu
cd "$(dirname "$0")/.."
top=$(pwd)
tools=$top/.starter/venv/tools/bin
tested=no
failed=
list() { find . \( -name node_modules -o -name .starter -o -name .git -o -name .venv -o -name venv \) -prune -o -type f \( "$@" \) -print; }
folders() { sed 's#/[^/]*$##' | sort -u; }
fail() { failed="$failed
  $1"; }
# attempt <folder> <command...>: runs it there and remembers a failure, so the rest still runs.
attempt() {
  dir=$1; shift
  echo "== $dir: $*"
  (cd "$dir" && "$@") </dev/null || fail "$dir: $*"
}

install_node() {
  if [ -f "$1/pnpm-lock.yaml" ]; then attempt "$1" npx --yes pnpm@10 install --frozen-lockfile --ignore-scripts
  elif [ -f "$1/yarn.lock" ] || [ -f "$1/bun.lock" ]; then fail "$1: this starter doesn't know yarn or bun. Add your own lines to .starter/run-tests.sh"
  elif [ -f "$1/package-lock.json" ]; then attempt "$1" npm ci --ignore-scripts
  else attempt "$1" npm install --ignore-scripts; fi
}
shared=no
if [ -f pnpm-workspace.yaml ] || { [ -f package.json ] && node -e 'process.exit(require("./package.json").workspaces ? 0 : 1)'; }; then
  shared=yes
  install_node .
fi
while IFS= read -r folder; do
  [ -n "$folder" ] || continue
  scripts=$(cd "$folder" && node -p 'const s = require("./package.json").scripts || {}; ["lint", "typecheck", "type-check", "test"].filter(n => s[n] && !s[n].includes("no test specified")).join(" ")')
  [ -n "$scripts" ] || continue
  [ "$shared" = yes ] || install_node "$folder"
  for script in $scripts; do
    [ "$script" != test ] || tested=yes
    attempt "$folder" npm run "$script"
  done
done <<EOF
$(list -name package.json | folders)
EOF

python_folders=$(list -name requirements.txt -o -name pyproject.toml | folders)
python_tests=$(list -name 'test_*.py' -o -name '*_test.py')
if [ -z "$python_folders" ] && [ -n "$python_tests" ]; then python_folders=.; fi
n=0
while IFS= read -r folder; do
  [ -n "$folder" ] || continue
  n=$((n + 1))
  if [ -f "$folder/uv.lock" ] && [ -x "$tools/uv" ]; then
    set -- "$tools/uv" run --locked --all-extras --all-groups --with pytest --with mypy python
  else
    env=$top/.starter/venv/$n
    python3 -m venv "$env"
    set -- "$env/bin/python"
    for file in requirements.txt requirements-dev.txt; do
      [ ! -f "$folder/$file" ] || attempt "$folder" "$@" -m pip install -q -r "$file"
    done
    if grep -qs '^\[project\]' "$folder/pyproject.toml"; then attempt "$folder" "$@" -m pip install -q -e '.[dev,test]'; fi
    attempt "$folder" "$@" -m pip install -q pytest
  fi
  if [ -f "$folder/mypy.ini" ] || grep -qs '^\[tool\.mypy\]' "$folder/pyproject.toml"; then
    [ -x "$tools/uv" ] && [ -f "$folder/uv.lock" ] || attempt "$folder" "$@" -m pip install -q mypy
    attempt "$folder" "$@" -m mypy
  fi
  echo "== $folder: pytest"
  code=0
  (cd "$folder" && "$@" -m pytest) </dev/null || code=$?
  # pytest answers 5 when it found no tests at all.
  if [ "$code" -ne 5 ]; then tested=yes; [ "$code" -eq 0 ] || fail "$folder: pytest"; fi
done <<EOF
$python_folders
EOF
for file in $(printf '%s\n' "$python_tests" | tr ' ' '?'); do
  printf '%s\n' "$python_folders" | { while IFS= read -r folder; do case "$file" in "$folder"/*) exit 1 ;; esac; done; } &&
    echo "::warning::$file wasn't run, because it is outside every folder with a requirements.txt or pyproject.toml."
done
# Without settings of its own, a project is only checked for Python that can't work.
if [ -x "$tools/ruff" ] && [ -n "$(list -name '*.py')" ]; then
  if [ -f ruff.toml ] || [ -f .ruff.toml ] || grep -qs '^\[tool\.ruff' pyproject.toml; then attempt . "$tools/ruff" check .
  else attempt . "$tools/ruff" check --select E9,F63,F7,F82 .; fi
fi

if [ "$tested" = no ]; then echo "::warning::There are no tests yet, so nothing was tested."; fi
[ -z "$failed" ] || { echo "::error::Something failed. See the list below."; echo "FAILED:$failed"; exit 1; }
