#!/bin/sh
# Downloads gitleaks 8.30.1, checks it is the official file, and turns the check on.
set -eu
cd "$(dirname "$0")/.."
if [ -n "$(git rev-parse --show-prefix)" ]; then echo "These files must be in the project's top folder: $(git rev-parse --show-toplevel)" >&2; exit 1; fi
version=8.30.1
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)               f=darwin_arm64; sum=b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5 ;;
  Darwin-x86_64)              f=darwin_x64;   sum=dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709 ;;
  Linux-x86_64)               f=linux_x64;    sum=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb ;;
  Linux-aarch64|Linux-arm64)  f=linux_arm64;  sum=e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080 ;;
  *) echo "This starter supports Mac and Linux only." >&2; exit 1 ;;
esac
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL -o "$tmp/g.tgz" "https://github.com/gitleaks/gitleaks/releases/download/v$version/gitleaks_${version}_$f.tar.gz"
if command -v sha256sum >/dev/null 2>&1; then got=$(sha256sum "$tmp/g.tgz"); else got=$(shasum -a 256 "$tmp/g.tgz"); fi
if [ "${got%% *}" != "$sum" ]; then echo "The download doesn't match the official file. Stopping." >&2; exit 1; fi
mkdir -p .starter/bin
tar -xzf "$tmp/g.tgz" -C .starter/bin gitleaks
chmod +x .starter/bin/gitleaks .githooks/pre-commit
# A project with git hooks of its own starts ours from there, so its setting stays as it is.
if ! sh .starter/is-on.sh >/dev/null; then
  if [ -n "$(git config core.hooksPath || true)" ]; then sh .starter/is-on.sh >&2 || true; echo "Add this line to it: sh .githooks/pre-commit || exit 1" >&2; exit 1; fi
  git config core.hooksPath .githooks
fi
