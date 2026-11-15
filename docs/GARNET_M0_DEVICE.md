> **SUPERSEDED 2026-11-15** — the target is now Galaxy Note 10 / Exynos 9825. Kept for the
> record of what a live-device M0 capture looked like. See `docs/NOTE10_EXYNOS_TARGET.md`.

# garnet M0 — device facts verified 2026-10-27 (adb, live device)

Data recorded from a live adb session. Source for every line: `adb shell getprop` /
`adb devices -l` on 2026-10-27 unless noted. No hardware detail below is assumed; things
we could not read are listed as open items for M0 execution.

## Verified identity (corrects HANDOFF 2026-10-27)

| Prop | Value | Meaning |
|---|---|---|
| `ro.product.marketname` | Redmi Note 13 Pro 5G | |
| product | `garnet_global` | Global-region build |
| model | `2312DRA50G` | suffix **G = Global** for garnet (HANDOFF mapped G→China — wrong; hwc `GL` + mod_device `garnet_global` + global build fingerprint `VNRMIXM` are the evidence). C suffix is therefore *not* Global for this generation; if we ever need it, `ro.boot.hwc` reads live per phone. |
| `ro.boot.hwc` | `GL` | hardware config = Global region |
| build fingerprint | `OS2.0.206.0.VNRMIXM` | HyperOS 2.0.206.0, `XM` tail = global distribution |
| Android | 15 (`ro.build.version.sdk=35`) | |
| `ro.build.version.security_patch` | 2025-12-01 | quite new: assume 2025/26 unlock policy applies |
| `ro.boot.flash.locked` | 1 | bootloader LOCKED (as user reported) |
| `ro.boot.verifiedbootstate` | `green` | stock AVB state, nothing tampered |
| `ro.boot.slot_suffix` | `_a` | A/B slots confirmed (virtual-A/B: `ro.boot.dynamic_partitions=true`) |

Open item logged: which firmware the **phone as shipped** had before any update is
unknown; irrelevant for the experiment (unlock policy is what it is on the current
build), relevant only to reference ROM versions during recovery.

## Partition surface (shell-visible)

- `ls /dev/block/bootdevice/by-name` is readable from the adb shell (listed boot_a,
  boot_b, abl_a/b, …). **Reads of partition data still require root/custom recovery** —
  with the bootloader locked we cannot pull boot.img or the FDT through adb shell.
- `/sys/firmware/fdt` — **Permission denied** under shell SELinux context. FDT capture
  therefore needs either the unlocked BootROM/RAM-boot path or recovery `dd`.

## M0 execution order (corrected vs HANDOFF: unlock gates everything)

1. Unlock (docs/GARNET_UNLOCK.md) — Community app petition, 168h wait is the long pole
   and cannot be shortened; start the petition and use the wait to build host-side.
2. baseline captures (docs/GARNET_RECOVERY.md §2) — fastboot getvar set + partition map.
3. custom recovery RAM boot (OrangeFox or TWRP garnet; the variant's build must match
   SM7435 + this panel; correct build source is picked at execution time).
4. `tools/backup-garnet.sh` — persist/modemst1/2/fsg/fsc/boot/dtbo/vbmeta → `backup/`,
   sha256 manifest, verified copies. NO flashing happens before these files exist.
5. `dd` the stock `boot_a` image out; inspect with `tools/bootimg-inspect.py`
   (header version, DTB location: gzipped kernel-attached Image.gz-dtb per Xiaomi v1
   headers, or separate dtb/dtbo partitions per header v2/v4 — decision must not be
   made until we see the real header).
6. FDT: try `/sys/firmware/fdt` from recovery shell (usually readable there), plus the
   boot.img-attached DTBs. Both land in `dtb/` (git-ignored).
7. Panel/touch IC identification comes from the FDT contents + the vendor kernel tree
   (`LineageOS/android_kernel_xiaomi_sm7435`, `-devicetrees`) with source-path comments.
   Unknown until step 6.

## A tooling note (host)

- The host already has adb working (v40 client here; the phone's server was v41 and got
  restarted — scrcpy reconnects on its own after an adb server bounce).
- `fastboot` from platform-tools on Windows. Run the flashing/unlock steps from a
  normal (non-VM) Windows host — MiFlash and Mi Unlock Tool need raw USB access.
