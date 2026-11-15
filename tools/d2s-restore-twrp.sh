#!/usr/bin/env bash
# Put the phone's original recovery image back from TWRP.
#
#   tools/d2s-restore-twrp.sh
#
# Uses the exact-size backup kept on the phone (/sdcard/twrp-recovery-backup.img). If that file is
# gone, push logs/odin/clean/recovery.img first with:  adb push <file> /sdcard/twrp-recovery-backup.img
set -uo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
ADB="$HERE/downloads/platform-tools/adb.exe"
BACKUP="/sdcard/twrp-recovery-backup.img"
PARTITION="/dev/block/by-name/recovery"
BLOCK=4096
EXPECTED=67633152

[ -x "$ADB" ] || { echo "error: adb not found at $ADB" >&2; exit 1; }

if [ -z "$("$ADB" devices | awk '$2 == "recovery"')" ]; then
    echo "error: no device in TWRP/recovery mode" >&2
    exit 1
fi

size="$("$ADB" shell "stat -c %s $BACKUP 2>/dev/null" | tr -d '\r')"
if [ "$size" != "$EXPECTED" ]; then
    echo "error: $BACKUP is '$size' bytes, expected $EXPECTED." >&2
    echo "       push the pristine image (logs/odin/clean/recovery.img) there first." >&2
    exit 1
fi

blocks=$(( EXPECTED / BLOCK ))
echo "== restoring $EXPECTED bytes from $BACKUP"
"$ADB" shell "dd if=$BACKUP of=$PARTITION bs=$BLOCK count=$blocks" || { echo "error: dd failed" >&2; exit 1; }

host_md5=$(md5sum "$HERE/logs/odin/clean/recovery.img" 2>/dev/null | cut -d' ' -f1)
if [ -n "$host_md5" ]; then
    device_md5="$("$ADB" shell "dd if=$PARTITION bs=$BLOCK count=$blocks 2>/dev/null | md5sum" | awk '{print $1}')"
    [ "$device_md5" = "$host_md5" ] && echo "   readback ok" || echo "   warning: readback $device_md5 != $host_md5" >&2
fi

"$ADB" reboot || true
echo "restored; the phone should come back to the stock recovery/system."
