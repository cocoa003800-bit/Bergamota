#!/usr/bin/env bash
# Flash a d2s boot image to the recovery partition from TWRP, verify the write, and reboot.
#
#   tools/d2s-flash.sh <image>          # default image: research/mu-silicium/Mu-d2s.img
#
# The phone must already be sitting in TWRP (adb state "recovery"). Nothing is written until the
# image passes the boot-header/DT-table check and the device state is confirmed, and the write is
# only reported as done once a readback hash matches.
set -uo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
ADB="$HERE/downloads/platform-tools/adb.exe"
PARTITION="/dev/block/by-name/recovery"
IMAGE="${1:-$HERE/research/mu-silicium/Mu-d2s.img}"
REMOTE="/sdcard/d2s-test.img"
BLOCK=4096

[ -x "$ADB" ] || { echo "error: adb not found at $ADB" >&2; exit 1; }
[ -f "$IMAGE" ] || { echo "error: image not found: $IMAGE" >&2; exit 1; }

state="$("$ADB" devices | awk '$2 == "recovery" { print $2 }')"
if [ -z "$state" ]; then
    echo "error: no device in TWRP/recovery mode. adb devices says:" >&2
    "$ADB" devices >&2
    exit 1
fi

echo "== validating image"
py "$HERE/tools/d2s-bootimg.py" --dt-info "$IMAGE" || { echo "error: image failed validation" >&2; exit 1; }

size=$(stat -c%s "$IMAGE")
blocks=$(( (size + BLOCK - 1) / BLOCK ))
host_md5=$(md5sum "$IMAGE" | cut -d' ' -f1)
echo "   $size bytes, $blocks x $BLOCK, md5 $host_md5"

echo "== pushing to $REMOTE"
"$ADB" push "$IMAGE" "$REMOTE" >/dev/null || { echo "error: push failed" >&2; exit 1; }

echo "== writing $PARTITION"
"$ADB" shell "dd if=$REMOTE of=$PARTITION bs=$BLOCK count=$blocks" || { echo "error: dd failed" >&2; exit 1; }

echo "== verifying readback"
device_md5="$("$ADB" shell "dd if=$PARTITION bs=$BLOCK count=$blocks 2>/dev/null | md5sum" | awk '{print $1}')"
if [ "$device_md5" != "$host_md5" ]; then
    echo "error: readback mismatch (device $device_md5, host $host_md5)" >&2
    echo "       flash the pristine TWRP backup with tools/d2s-restore-twrp.sh" >&2
    exit 1
fi
echo "   readback ok"

echo "== rebooting (recovery boot slot is what LK will start)"
"$ADB" reboot || true
echo "done. Watch the screen: a working payload paints or resets the phone once."
