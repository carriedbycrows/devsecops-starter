#!/bin/sh
# Runs the project's tests. Knows npm and pytest; add your own line for anything else.
set -eu
cd "$(dirname "$0")/.."
found=no
npmtest=
if [ -f package.json ]; then
  npmtest=$(node -p 'const s = require("./package.json").scripts; const t = s && s.test || ""; t.includes("no test specified") ? "" : t')
fi
if [ -n "$npmtest" ]; then
  found=yes
  if [ -f package-lock.json ]; then npm ci --ignore-scripts; else npm install --ignore-scripts; fi
  npm test
fi
pytests=$(find . \( -name node_modules -o -name .starter -o -name .git \) -prune -o \( -name 'test_*.py' -o -name '*_test.py' \) -print)
if [ -f requirements.txt ] || [ -f pyproject.toml ] || [ -n "$pytests" ]; then
  python3 -m venv .starter/venv
  if [ -f requirements.txt ]; then .starter/venv/bin/pip install -q -r requirements.txt; fi
  if [ -f pyproject.toml ]; then .starter/venv/bin/pip install -q .; fi
  .starter/venv/bin/pip install -q pytest
  code=0
  .starter/venv/bin/python -m pytest || code=$?
  # pytest answers 5 when it found no tests at all.
  if [ "$code" -ne 5 ]; then found=yes; [ "$code" -eq 0 ] || exit "$code"; fi
fi
if [ "$found" = no ]; then echo "::warning::There are no tests yet, so nothing was tested."; fi
