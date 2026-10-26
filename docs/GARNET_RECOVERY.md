# Recovery (unbrick) — garnet / Redmi Note 13 Pro 5G, 2312DRA50G (Global)

**Read this FIRST.** Device state verified over adb 2026-10-27: model 2312DRA50G,
product `garnet_global`, hwc `GL`, build `OS2.0.206.0.VNRMIXM` (HyperOS 2, Global region),
`ro.boot.flash.locked=1`, `ro.boot.verifiedbootstate=green`, active slot `_a`.

This page defines the worst-case path back to a working boot at all times.

## 1. Boot state ladder — first, identify where you are

| Rung | State | How to detect |
|---|---|---|
| 1 | Android + ADB alive | `adb devices` lists the device |
| 2 | Fastboot | hold **Vol−** while plugging from power-off, or `adb reboot bootloader`; verify `fastboot getvar product` |
| 3 | EDL (9008) | black screen, USB VID 18d1/Qualcomm 9008 VID/PID enumeration |
| 4 | Nothing | no USB enumeration at all |


Rung 1 → 2: `adb reboot bootloader`. Rung 2 is the safe harbour **as long as the
bootloader is unlocked**: every partition can be rewritten from there, so we are never
worse than "flash the Global fastboot ROM and be whole again".

## 2. Baseline captures (do once after unlock, before ANY experimental flash)

```sh
# from fastboot
fastboot getvar product && fastboot getvar current-slot \
  && fastboot getvar unlocked && fastboot getvar partition-size:boot_a
# from Android (rooted/custom-recovery shell)
adb shell ls -la /dev/block/bootdevice/by-name   # save output into backup/partitionmap.txt
```

`backup/` is git-ignored (see .gitignore) — these dumps and this map contain
device-unique identifiers. They MUST have a stored copy before any flashing queue runs.

## 3. Rung 2 — Global fastboot ROM flash (primary recovery, verified route)

1. Global-region fastboot ROM for garnet matched to the shipped firmware
   (`OS2.0.206.0.VNRMIXM` at time of writing). Source: xiaomifirmwareupdater /
   xiaomirom collection page "Redmi Note 13 Pro 5G (garnet)", tag suffixed `global`
   (`VNRMIXM`). **Never flash China (`CNXM`) or India (`INXM`) ROM builds onto this
   device** — same SoC, but different modem/NV/cust partitions and different
   anti-rollback expectations.
2. Windows `MiFlash` → select the extracted ROM directory → bottom-right select
   **clean all** (NOT "clean all and lock" — that re-fuses the bootloader and ends the
   project) → flash. This rewrites all A/B partitions (boot, vbmeta, dtbo, system,
   vendor, …). User data is expected lost; our userdata target is the experiment itself.
3. Post-flash verification, repeat §2: `flash.locked=0`, aboot returns `unlocked=yes`,
   and `adb reboot bootloader` still lands in fastboot.

## 4. Rung 3 — EDL (only if Rung 2 is exhausted)

garnet is Qualcomm SM7435 (SD 7s Gen 2). EDL requires a signed programmer that we do not
have and cannot invent (project rule: no invented capability). Routes, in order:

1. **Xiaomi authorized service centre** — they hold signed loaders; this is the only
   project-verified route.
2. Community EDL tools referenced on XDA garnet threads exist but are **unverified
   here**; treat as research questions, never as a run.

Before beginning the experiment chain in the first place, mitigate Rung-3 risk by
storing a second copy of the Global fastboot ROM on a second PC/USB stick with
`sha256sum` recorded in NOTES.md.

## 5. Never-do list (things that can permanently brick)

- `fastboot flashing lock` / `oem lock` after touching vbmeta/boot — refuse.
- `fastboot erase` on `abl`, `xbl*`, `cmnlib`*, `keymaster`*, `splash`, `cdt`, `oem`,
  or anything not authored in flashing queues.
- Flashing non-garnet images. `tools/bergamota-flash.py` gates on `product=garnet`; keep
  that gate alive.
- "clean all and lock" (§3).
- Any experiment without the §2 captures complete.

## 6. Rung 4 — no USB enumeration at all

Rear USB port, known-good cable, wall charger (off-mode charge), 2–5 min wait, then
`Vol−` while plugging (forces fastboot on most Xiaomi devices). If still nothing:
second PC + second cable before concluding board failure.
