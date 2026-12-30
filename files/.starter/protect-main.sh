#!/bin/sh
# Asks GitHub to refuse a change to the main branch until the checks are green, and to refuse force-pushes.
# Usage: sh .starter/protect-main.sh [how many people must approve each change, 0 if you work alone]
# Needs GitHub's own command, gh, signed in as someone who may change the project's settings.
set -eu
cd "$(dirname "$0")/.."
stop() { echo "NOT ON: $1" >&2; exit 1; }
people=${1:-0}
case "$people" in [0-6]) ;; *) stop "give a number from 0 to 6, for example: sh .starter/protect-main.sh 1" ;; esac
command -v gh >/dev/null 2>&1 || stop "install GitHub's command first: https://cli.github.com, then run: gh auth login"
found=$(gh repo view --json nameWithOwner,defaultBranchRef --jq '.nameWithOwner + " " + .defaultBranchRef.name') || stop "this project isn't on GitHub yet, or gh isn't signed in."
repo=${found% *}
branch=${found#* }
# Without the checks on the main branch, every change would wait for an answer that never comes.
gh api "repos/$repo/contents/.github/workflows/safety-net.yml?ref=$branch" --jq .name >/dev/null || stop "send the starter's files to $branch on GitHub first."
# With a list of who owns the safety files, one of them must approve changes to those.
owners=false
if [ -f .github/CODEOWNERS ] && [ "$people" -gt 0 ]; then owners=true; fi
name="Starter: green checks only"
answer=$(mktemp)
trap 'rm -f "$answer"' EXIT

old=$(gh api "repos/$repo/rulesets" --jq ".[] | select(.name == \"$name\") | .id" 2>"$answer") || old=
if [ -n "$old" ]; then method=PUT; address="repos/$repo/rulesets/$old"; else method=POST; address="repos/$repo/rulesets"; fi
# 15368 is GitHub Actions itself, so nothing else can report a green check.
if ! gh api -X "$method" "$address" --input - >"$answer" 2>&1 <<EOF
{
  "name": "$name",
  "target": "branch",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["~DEFAULT_BRANCH"], "exclude": [] } },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "pull_request", "parameters": {
      "required_approving_review_count": $people,
      "dismiss_stale_reviews_on_push": true,
      "require_code_owner_review": $owners,
      "require_last_push_approval": false,
      "required_review_thread_resolution": false } },
    { "type": "required_status_checks", "parameters": {
      "strict_required_status_checks_policy": false,
      "required_status_checks": [
        { "context": "checks", "integration_id": 15368 },
        { "context": "safety-net", "integration_id": 15368 }] } }
  ]
}
EOF
then
  if grep -qi 'upgrade to github' "$answer"; then
    stop "GitHub only does this for public projects, or for private ones on a paid plan. Until then a red check is a warning: look before you merge."
  fi
  stop "GitHub said: $(cat "$answer")"
fi

# Read it back, because asking isn't the same as having.
kept=$(gh api "repos/$repo/rules/branches/$branch" --jq '.[] | .type,
  (.parameters.required_status_checks[]? | "check " + .context),
  (.parameters.required_approving_review_count? | values | "people " + tostring)') || stop "GitHub didn't say which rules it kept."
for rule in deletion non_fast_forward pull_request required_status_checks "check checks" "check safety-net" "people $people"; do
  printf '%s\n' "$kept" | grep -qxF "$rule" || stop "GitHub didn't keep this rule: $rule"
done
echo "ON: GitHub now refuses changes to $branch in $repo until the checks are green. People who must approve: $people."
