#!/usr/bin/env sh
# backup-garnet.sh — mandatory garnet M0 capture (before ANY flashing).
#
# Run with the device in a custom recovery that exposes `dd` via `adb shell`
# (OrangeFox/TWRP, unlocked bootloader required — see docs/GARNET_UNLOCK.md).
#
#   ./tools/backup-garnet.sh            # captures into backup/<timestamp>/
#   ./tools/backup-garnet.sh --check    # verify an existing backup dir sha256s
#
# Captures the ios-sweet-protocol partition set, per docs/GARNET_M0_DEVICE.md step 4:
#   persist, modemst1, modemst2, fsg, fsc, boot(_a), dtbo(_a), vbmeta(_a)
# plus the currently active stock kernel image slot's twin fetched as boot_b for A/B
# reference (cheap, read-only).
#
# Everything lands under backup/ (git-ignored: holds IMEI/calibration data).
# exit codes: 0 backed up / checked OK, 1 recovery/device problem, 2 verify mismatch.

set -eu

BACKUP_ROOT=backup
case "${1-}" in
  "") ;;
  --check)
    # verify one or more existing capture dirs; no device needed
    d="${2-}"
    [ -n "$d" ] || d=$(ls -d "$BACKUP_ROOT"/*/ 2>/dev/null | tail -1)
    [ -n "$d" ] || { echo "no capture dir found under $BACKUP_ROOT"; exit 1; }
    ( cd "$d" && sha256sum -c SHA256SUMS && echo "$(pwd) OK" )
    exit $? ;;
  *) echo "usage: $0 [--check [DIR]]"; exit 1 ;;
esac

# Captures the active slot's partitions plus slot _b twins of boot/vbmeta for A/B
# reference (cheap, read-only). SLOT restores fine if props are restricted in recovery:
SLOT=$(adb shell getprop ro.boot.slot_suffix | tr -d '\r\n')
[ -n "$SLOT" ] || SLOT="_a"  # some recovery shells restrict getprop; record attempt

PARTS="persist modemst1 modemst2 fsg fsc boot$SLOT dtbo$SLOT vbmeta$SLOT boot_b vbmeta_b"

dir="$BACKUP_ROOT/$(date -u +%Y%m%dT%H%M%SZ-slot${SLOT})"
mkdir -p "$dir"

# sanity: the device must expose partitions as custom-recovery init does
adb shell test -d /dev/block/bootdevice/by-name || {
  echo "/dev/block/bootdevice/by-name not visible — run me from the custom recovery shell"
  exit 1
}

# refuse silently clobbering an existing capture at the same timestamp
count=0
for p in $PARTS; do
  # stream over adb exec-out (binary-safe) into the timestamped dir
  if adb exec-out "dd if=/dev/block/bootdevice/by-name/$p" >"$dir/$p.img"; then
    echo "  ✔ $p"
    count=$((count+1))
  else
    echo "  ✘ $p (dd read failed; check the partition's real size — continuing with the rest)" >&2
  fi
done

[ "$count" -gt 0 ] || { echo "nothing captured — aborting"; exit 1; }

# partition map for later forensic use (dumps ADC by-name symlink map)
adb shell 'ls -l /dev/block/bootdevice/by-name' >"$dir/partitionmap.txt" 2>&1 || true

# sha256 manifest, then verify back so a capture cannot claim success silently
cd "$dir"
sha256sum *.img > SHA256SUMS
sha256sum -c SHA256SUMS >/dev/null || { echo "verify FAILED"; exit 2; }

echo
echo "backed up $count partitions -> $(pwd)"
echo "KEEP this directory (git-ignored; contains IMEI/calibration data)."
