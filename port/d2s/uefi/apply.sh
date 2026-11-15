#!/usr/bin/env bash
# Install the d2s (Galaxy Note10+, Exynos 9825) platform files into a Mu-Silicium clone.
#
#   ./apply.sh /path/to/mu-silicium
#
# The clone is expected to be a git-ignored working copy; this script only adds files
# (d2sPkg, S5E9825Pkg, Resources/Configs/d2s.toml). Resources/DTBs/d2s.dtb has to be
# supplied separately from the device dump (see NOTES.md).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="${1:?usage: apply.sh <mu-silicium clone>}"

[ -f "$DEST/build_uefi.py" ] || { echo "error: $DEST does not look like a Mu-Silicium clone" >&2; exit 1; }

rm -rf "$DEST/Platforms/Samsung/d2sPkg" "$DEST/Silicon/Samsung/S5E9825Pkg"
cp -r "$HERE/Platforms/Samsung/d2sPkg"        "$DEST/Platforms/Samsung/"
cp -r "$HERE/Silicon/Samsung/S5E9825Pkg"      "$DEST/Silicon/Samsung/"
cp    "$HERE/Resources/Configs/d2s.toml"      "$DEST/Resources/Configs/"

echo "installed d2sPkg + S5E9825Pkg + Resources/Configs/d2s.toml into $DEST"
