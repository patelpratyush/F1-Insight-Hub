#!/bin/bash
# Vercel's Ignored Build Step: exit 0 skips the deployment, exit 1 builds it. Usage: vercel-skip.sh web|api
#
# Both projects are told about every push. Without this, a change to the documentation stores another copy
# of both. A skipped push stores nothing and the version that is live stays live. In any doubt: build.
set -u
cd "$(git rev-parse --show-toplevel)" || exit 1

# What goes into each deployment. CI fails if a workspace package one of them needs is missing here.
case "${1:-}" in
  web) paths=(apps/web packages/ui packages/contract package.json pnpm-lock.yaml pnpm-workspace.yaml turbo.json tsconfig.base.json
    ':!*.test.ts' ':!*.test.tsx' ':!apps/web/e2e' ':!apps/web/e2e-outage' ':!apps/web/playwright*.config.ts' ':!apps/web/vitest.*') ;;
  api) paths=(apps/api packages/core-py packages/db-py pyproject.toml uv.lock ':!*/tests/*' ':!apps/api/scripts/export_saved_data.py') ;;
  *) exit 1 ;;
esac
paths+=(scripts/vercel-skip.sh)

remote="https://github.com/${VERCEL_GIT_REPO_OWNER:-}/${VERCEL_GIT_REPO_SLUG:-}.git"
remote="${SKIP_TEST_REMOTE:-$remote}"
last="${VERCEL_GIT_PREVIOUS_SHA:-}" # the last commit of this branch that was deployed

if [ -n "$last" ]; then
  # The same commit again means somebody pressed Redeploy, for a new setting perhaps.
  [ "$last" = "$(git rev-parse HEAD)" ] && { echo "Asked for again: building."; exit 1; }
  git cat-file -e "$last^{commit}" 2>/dev/null || git fetch -q --depth=1 "$remote" "$last" || exit 1
elif [ "${VERCEL_ENV:-}" = preview ]; then
  # A new branch: is it any different from what is live?
  git fetch -q --depth=1 "$remote" main || exit 1
  last=$(git rev-parse FETCH_HEAD)
else
  exit 1
fi

if git diff --quiet "$last" HEAD -- "${paths[@]}"; then
  echo "Nothing in this deployment changed since ${last:0:7}: skipped."
  exit 0
fi
echo "Changed since ${last:0:7}:"
git diff --name-only "$last" HEAD -- "${paths[@]}" | head -20
exit 1
