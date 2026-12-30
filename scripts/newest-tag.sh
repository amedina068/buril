#!/usr/bin/env bash
# Print true if a tag is the newest release tag of origin, else false.
# Usage: scripts/newest-tag.sh <tag>, for example scripts/newest-tag.sh v0.1.0
# A release tag is v<major>.<minor>.<patch>. A pre-release tag is never the newest.
set -euo pipefail

tag=${1:?Usage: scripts/newest-tag.sh <tag>}
tags=$(git ls-remote --tags --refs origin 'v*' | sed 's|.*refs/tags/||')
newest=$(printf '%s\n' "$tags" "$tag" | { grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' || true; } | sort -V | tail -n 1)
if [[ "$tag" == "$newest" ]]; then echo true; else echo false; fi
