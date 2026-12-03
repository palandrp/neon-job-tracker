#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
lock=$(cat core.lock)
[[ $lock =~ ^[a-f0-9]{40}$ ]] || { echo 'Invalid Core lock.' >&2; exit 1; }
if git rev-parse --is-inside-work-tree >/dev/null 2>&1 && [[ $(git ls-files --stage -- core | awk '$1==160000 {print $1}') == 160000 ]]; then
  git submodule update --init --recursive core
  [[ $(git -C core rev-parse HEAD) == "$(git ls-files --stage -- core | awk '$1==160000 {print $2}')" ]] || { echo 'Core checkout does not match the gitlink.' >&2; exit 1; }
else
  if [[ ! -e core ]]; then
    tmp=$(mktemp -d .core-fetch.XXXXXX)
    trap 'rm -rf "$tmp"' EXIT
    git init -q "$tmp"
    git -C "$tmp" remote add origin https://github.com/palandrp/neon-core.git
    git -C "$tmp" fetch --depth 1 origin "$lock"
    git -C "$tmp" checkout -q --detach FETCH_HEAD
    mv "$tmp" core
    trap - EXIT
  fi
  [[ -d core/.git && $(git -C core rev-parse HEAD) == "$lock" ]] || { echo 'Core checkout does not match core.lock.' >&2; exit 1; }
fi
[[ -z $(git -C core status --porcelain --untracked-files=no) ]] || { echo 'Core has local changes.' >&2; exit 1; }
[[ -f core/neon_core/web.py && -f core/deploy/Dockerfile ]] || { echo 'Core checkout is incomplete.' >&2; exit 1; }
