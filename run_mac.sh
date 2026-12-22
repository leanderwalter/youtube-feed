#!/usr/bin/env bash
# Mac job (launchd, 3x a day): analyse new videos and push only data/analysis.json.
# The push starts the GitHub Action, which rebuilds the page.
set -euo pipefail
cd "$(dirname "$0")"
exec >>data/mac.log 2>&1
echo "== $(date '+%Y-%m-%d %H:%M')"

# One run at a time; a lock older than 2 hours is left over from a crash.
find data/.lock -maxdepth 0 -mmin +120 -exec rmdir {} \; 2>/dev/null || true
mkdir data/.lock 2>/dev/null || { echo "already running"; exit 0; }
trap 'rmdir data/.lock' EXIT

export GIT_HTTP_LOW_SPEED_LIMIT=1000 GIT_HTTP_LOW_SPEED_TIME=60 GIT_TERMINAL_PROMPT=0
sync() {   # pull; a conflict is undone so the next run starts clean
  git pull -q --rebase --autostash origin main && return 0
  if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; then git rebase --abort || true; fi
  return 1
}
if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; then git rebase --abort || true; fi
# The Action owns these files; a local preview (run.sh) must not get in its way.
git checkout -q HEAD -- data/feed.json data/durations.json docs

[ "$(git branch --show-current)" = main ] || { echo "not on main, nothing done"; exit 1; }
for i in 1 2 3 4 5 6; do sync && break; sleep 20; done   # wifi may still be waking up
rc=0
.venv/bin/python -u analyze.py || rc=$?
git add data/analysis.json
if ! git diff --cached --quiet; then
  git -c user.name="youtube-feed-bot" -c user.email="youtube-feed-bot@users.noreply.github.com" \
    commit -qm "Update video analysis" -- data/analysis.json
fi
pushed=no
for i in 1 2 3; do sync && git push -q origin main && pushed=yes && break; sleep 5; done
[ $pushed = yes ] || { echo "PUSH FAILED: the app does not get new summaries, see above"; rc=1; }
tail -n 2000 data/mac.log > data/mac.log.tmp && cat data/mac.log.tmp > data/mac.log && rm data/mac.log.tmp
exit $rc
