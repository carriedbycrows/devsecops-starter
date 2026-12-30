#!/bin/sh
# Runs the project's own tests, lint and type checks, in every folder that has them.
# Knows npm, pnpm, pip and uv. If your project needs something else, such as a database or yarn,
# write the commands in .starter/my-tests.sh. Then only that file is run.
set -eu
cd "$(dirname "$0")/.."
if [ -f .starter/my-tests.sh ]; then exec sh .starter/my-tests.sh; fi
top=$(pwd)
tools=$top/.starter/venv/tools/bin
tested=no
failed=
list() { find . \( -name node_modules -o -name .starter -o -name .git -o -name .venv -o -name venv \) -prune -o -type f \( "$@" \) -print; }
folders() { sed 's#/[^/]*$##' | sort -u; }
fail() { failed="$failed
- $1"; }
unknown() { fail "$1: this starter doesn't know $2. Write your own commands in .starter/my-tests.sh"; }
# attempt <folder> <command...>: runs it there and remembers a failure, so the rest still runs.
attempt() {
  where=$1; shift
  echo "== $where: $*"
  (cd "$where" && "$@") </dev/null || fail "$where: $*"
}

# --- JavaScript and TypeScript. Packages may not run code while they are installed; the project's own steps may.
install_node() {
  if [ -f "$1/yarn.lock" ] || [ -f "$1/bun.lock" ] || [ -f "$1/bun.lockb" ]; then unknown "$1" "yarn or bun"; return 1
  elif [ -f "$1/pnpm-lock.yaml" ]; then attempt "$1" npx --yes pnpm@10 install --frozen-lockfile --ignore-scripts
  elif [ -f "$1/package-lock.json" ]; then attempt "$1" npm ci --ignore-scripts
  else attempt "$1" npm install --ignore-scripts; fi
  attempt "$1" npm run --if-present postinstall
}
shared=no
if [ -f pnpm-workspace.yaml ] || { [ -f package.json ] && node -e 'process.exit(require("./package.json").workspaces ? 0 : 1)'; }; then
  shared=yes
  install_node . || shared=failed
fi
while IFS= read -r folder; do
  [ -n "$folder" ] && [ "$shared" != failed ] || continue
  # One command of each kind, by the names projects use for them.
  scripts=$(cd "$folder" && node -p '
    const s = require("./package.json").scripts || {}
    const kinds = [["lint"], ["typecheck", "type-check", "check-types", "check:types", "types:check"], ["test", "test:ci", "test:run", "test:unit"]]
    kinds.map(names => names.find(n => s[n] && !s[n].includes("no test specified"))).filter(Boolean).join(" ")')
  case " $scripts" in *type*) ;; *) [ ! -f "$folder/tsconfig.json" ] || echo "::warning::$folder: TypeScript types aren't checked. Add a script named typecheck to package.json, such as: tsc --noEmit" ;; esac
  [ -n "$scripts" ] || continue
  [ "$shared" = yes ] || install_node "$folder" || continue
  for script in $scripts; do
    case "$script" in test*) tested=yes ;; esac
    attempt "$folder" npm run "$script"
  done
done <<EOF
$(list -name package.json | folders)
EOF

# --- Python
python_folders=$(list -name requirements.txt -o -name pyproject.toml | folders)
python_tests=$(list -name 'test_*.py' -o -name '*_test.py')
if [ -z "$python_folders" ] && [ -n "$python_tests" ]; then python_folders=.; fi
n=0
while IFS= read -r folder; do
  [ -n "$folder" ] || continue
  n=$((n + 1))
  settings=$folder/pyproject.toml
  mypy=no
  if [ -f "$folder/mypy.ini" ] || grep -qs '^\[tool\.mypy\]' "$settings"; then mypy=yes; fi
  if [ -f "$folder/poetry.lock" ] || [ -f "$folder/Pipfile" ]; then unknown "$folder" "Poetry or Pipenv"; continue; fi
  if { [ -f "$folder/uv.lock" ] || [ -f uv.lock ]; } && [ -f "$settings" ]; then
    # One uv.lock in the top folder can serve every folder below it.
    if [ ! -x "$tools/uv" ]; then fail "$folder: uv isn't installed here"; continue; fi
    set -- "$tools/uv" run --locked --all-extras --all-groups --with pytest --with mypy python
  else
    env=$top/.starter/venv/$n
    python3 -m venv "$env"
    set -- "$env/bin/python"
    for file in requirements.txt requirements-dev.txt; do
      [ ! -f "$folder/$file" ] || attempt "$folder" "$@" -m pip install -q --disable-pip-version-check -r "$file"
    done
    if [ -f "$settings" ]; then "$@" .starter/python-packages.py "$settings" >"$env/packages.txt"; fi
    echo pytest >>"$env/packages.txt"
    [ "$mypy" = no ] || echo mypy >>"$env/packages.txt"
    attempt "$folder" "$@" -m pip install -q --disable-pip-version-check -r "$env/packages.txt"
  fi
  if [ "$mypy" = yes ]; then
    if grep -Eqs '^ *(files|packages|modules) *=' "$folder/mypy.ini" "$settings"; then attempt "$folder" "$@" -m mypy
    else attempt "$folder" "$@" -m mypy .; fi
  fi
  if [ -f "$folder/manage.py" ] && ! grep -qs 'DJANGO_SETTINGS_MODULE' "$settings" "$folder/pytest.ini" "$folder/setup.cfg"; then
    if grep -rqs --include='test*.py' 'def test' "$folder"; then tested=yes; fi
    attempt "$folder" "$@" manage.py test
    continue
  fi
  # A folder below this one that has its own packages gets its own turn.
  set -- "$@" -m pytest
  while IFS= read -r other; do
    case "$other" in "$folder"/*) set -- "$@" "--ignore=${other#"$folder"/}" ;; esac
  done <<LIST
$python_folders
LIST
  echo "== $folder: pytest"
  code=0
  (cd "$folder" && PYTHONPATH="src:.${PYTHONPATH:+:$PYTHONPATH}" "$@") </dev/null || code=$?
  # pytest answers 5 when it found no tests at all.
  if [ "$code" -ne 5 ]; then tested=yes; [ "$code" -eq 0 ] || fail "$folder: pytest"; fi
done <<EOF
$python_folders
EOF
printf '%s\n' "$python_tests" | while IFS= read -r file; do
  if [ -n "$file" ] && printf '%s\n' "$python_folders" | { while IFS= read -r folder; do case "$file" in "$folder"/*) exit 1 ;; esac; done; }; then
    echo "::warning::$file wasn't run, because it is outside every folder with a requirements.txt or pyproject.toml."
  fi
done
# Without settings of its own, a project is only checked for Python that can't work.
if [ -x "$tools/ruff" ] && [ -n "$(list -name '*.py')" ]; then
  if [ -f ruff.toml ] || [ -f .ruff.toml ] || grep -qs '^\[tool\.ruff' pyproject.toml; then attempt . "$tools/ruff" check .
  else attempt . "$tools/ruff" check --select E9,F63,F7,F82 .; fi
fi

if [ "$tested" = no ]; then echo "::warning::No tests ran. The starter looks for a script named test in package.json, and for Python files named test_*.py or *_test.py."; fi
[ -z "$failed" ] || { echo "FAILED:$failed"; echo "::error::The project's own checks failed. The list above says which."; exit 1; }
