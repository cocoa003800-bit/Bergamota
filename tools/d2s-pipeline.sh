#!/usr/bin/env bash
# One command from source to a running phone: build UEFI for d2s, check the image, then (with
# --flash) push it from TWRP, verify the write and reboot.
#
#   tools/d2s-pipeline.sh              build only
#   tools/d2s-pipeline.sh --flash      build, then flash + reboot
#   tools/d2s-pipeline.sh --flash-only flash an already built image
#
# The build runs through a subst drive because the workspace path is long enough that EDK2's
# section steps fail on MAX_PATH otherwise.
set -uo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
WORKSPACE="$(cd "$HERE/.." && pwd)"
DRIVE="X:"
LOG="$HERE/logs/tc/pipeline-$(date +%Y%m%d-%H%M%S).log"
IMAGE="$HERE/research/mu-silicium/Mu-d2s.img"

mode="build"
case "${1:-}" in
    --flash)      mode="build+flash" ;;
    --flash-only) mode="flash" ;;
    "")           ;;
    *)            echo "usage: $0 [--flash|--flash-only]" >&2; exit 2 ;;
esac

if [ "$mode" != "flash" ]; then
    echo "== mapping $DRIVE -> $WORKSPACE"
    cmd //c "if not exist ${DRIVE}\\" subst ${DRIVE} "$WORKSPACE"" >/dev/null

    echo "== building (log: $LOG)"
    if ! cmd //c "${DRIVE}\\ios-on-garnet\\tools\\d2s-uefi-build.cmd RELEASE" > "$LOG" 2>&1; then
        echo "build failed; last lines:" >&2
        tail -20 "$LOG" >&2
        echo "full log: $LOG" >&2
        exit 1
    fi
    grep -E "Build total time|Return Code" "$LOG" | tail -2
fi

if [ ! -f "$IMAGE" ]; then
    echo "error: expected image not produced: $IMAGE" >&2
    find "$HERE/research/mu-silicium" -maxdepth 1 -name "Mu-*.img" >&2
    exit 1
fi

echo "== image $IMAGE ($(stat -c%s "$IMAGE") bytes, md5 $(md5sum "$IMAGE" | cut -d' ' -f1))"
py "$HERE/tools/d2s-bootimg.py" --dt-info "$IMAGE" || { echo "error: header/DT table check failed" >&2; exit 1; }

if [ "$mode" = "build+flash" ] || [ "$mode" = "flash" ]; then
    "$HERE/tools/d2s-flash.sh" "$IMAGE" || exit 1
else
    echo "== build only; re-run with --flash (or --flash-only) to write it from TWRP"
fi
