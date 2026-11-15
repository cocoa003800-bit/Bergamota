#!/usr/bin/env bash
# Fetch Mu-Silicium's submodules on Windows without `git submodule update`.
#
# `git submodule update` clones with --separate-git-dir, which pushes GIT_DIR past the
# Windows path limit in this workspace ("fatal: '$GIT_DIR' too big"), even with
# core.longpaths=true. Cloning each submodule straight into its final path works, so we
# do that and then check out the commit the superproject pins.
#
#   GIT_CONFIG_GLOBAL=logs/tc/gitconfig tools/d2s-fetch-submodules.sh research/mu-silicium
set -uo pipefail

SRC="${1:?usage: d2s-fetch-submodules.sh <mu-silicium clone>}"
cd "$SRC" || exit 1

git submodule status | while read -r line; do
  sha=$(echo "$line" | awk '{print $1}' | tr -d '+-')
  path=$(echo "$line" | awk '{print $2}')
  url=$(git config -f .gitmodules --get-regexp "submodule\..*\.path" | awk -v p="$path" '$2==p{print $1}' | head -1)
  url=$(git config -f .gitmodules --get "${url%.path}.url")
  [ -n "$url" ] || { echo "skip $path (no url)"; continue; }
  [ -n "$(ls -A "$path" 2>/dev/null)" ] && { echo "have $path"; continue; }

  echo "== $path ($sha)"
  mkdir -p "$(dirname "$path")"
  if ! git clone --depth 1 "$url" "$path" 2>&1 | tail -2; then
    echo "   clone failed: $path"; continue
  fi
  if ! git -C "$path" cat-file -e "$sha^{commit}" 2>/dev/null; then
    git -C "$path" fetch --depth 1 origin "$sha" 2>&1 | tail -1
  fi
  git -C "$path" checkout --detach "$sha" 2>&1 | tail -1 || echo "   checkout $sha failed"
done

# Nested submodules (OpenSSL lives inside Silicon/Silicium)
if [ -f Silicon/Silicium/.gitmodules ]; then
  echo "== nested: Silicon/Silicium"
  "$0" "$SRC/Silicon/Silicium" || true
fi

echo "done"
