# Target — Galaxy Note 10+ (Exynos 9825, `d2s`), 2026-11-15

**Route B chosen.** The target is the Note 10 family on Exynos 9825, and the work is a **port
onto an existing Exynos 9825 base**, not a from-scratch bring-up. This page replaces an earlier
first-pass assessment in this file that called the Samsung path infeasible without a
reverse-engineered `sboot`; that assessment was made before the prior art below was found, and
§2/§3 record what changed and why.

Read with `NOTES.md` (pivot entry + same-day correction). Previous target documents
(`GARNET_*`) are superseded.

## 1. Device identity

| Item | Value | Source |
|---|---|---|
| Unit on the bench | **SM-N976N** — Note 10+ **5G**, Korean open (`sales_code=KOO`, `region1=KOR`) | live `/proc/cmdline`, 2026-11-15 |
| SoC | Samsung **Exynos 9825** (S5E9825), 7 nm EUV | `ro.board.platform=exynos9825`; GSMArena |
| CPU | 2× Mongoose M4 @2.73 + 2× Cortex-A75 @2.40 + 4× Cortex-A55 @1.95 | LineageOS `d2s`; d1x port record |
| GPU | **ARM Mali-G76 MP12** | LineageOS `d2s` |
| RAM / storage | 12 GB / 256 GB, UFS 3.0, 4096-byte logical blocks | cmdline `dram_info=…12G`; d1x record |
| Display | 6.8" 3040×1440 Dynamic AMOLED | GSMArena |
| Codenames | `d2s` (Note 10+ 4G), `d2x`/`d2xks` (5G), `d1` (Note 10), `d1x`/`d1xks` (Note 10 5G KR) | ExtremeXT TWRP device tree |
| Bootloader | `N976NKSU2HXJ2` → **SW REV 2**, `androidboot.rp=2` | live cmdline |

### 1a. The actual unit (read 2026-11-15, before the user's own backup)

| Read from the device | Value |
|---|---|
| `ro.product.device` / `ro.product.name` | `d2s` / **`twrp_d2s`** — TWRP is the running recovery |
| `androidboot.em.model` | **SM-N976N** |
| `androidboot.warranty_bit` / `wb.snapQB` | **0** / `CUSTOM` |
| `androidboot.dtbo_idx` | **9** → active board DTB is entry 9 of `dtbo` |
| `androidboot.revision` | 24 |
| Partitions | `boot`→sda14, `dtbo`→sda13, `dtb`→sda12, `param`→sda4, `persistent`→sda19; **separate `recovery`** partition; `bota0..bota3`, `efs`, `sec_efs`, `keydata`, `keystorage`, `prism`, `optics`, `spu`, `nad_refer` |
| Stock boot header | `ANDROID!` **v1**, page 2048, `kernel_addr 0x10008000`, `tags_addr 0x10000100`, `kernel_size` ≈ 52 MB, **no ramdisk, no attached DTB** |

**Codename ambiguity to settle in S0:** the model is 5G (`SM-N976N`), and the TWRP device tree
lists the Korean 5G Note 10+ as `d2xks` (`d2x` international) while the running recovery reports
`d2s`. Follow the bootloader/device-tree identity, not TWRP's build config, when choosing the
device repository name — and read the live DT before naming anything.

State: **already unlocked, TWRP installed, KNOX untripped at the time of the read.** The
previous target's blocker (Xiaomi quota/server maintenance) is irrelevant here. Note that
flashing a foreign boot image is what trips KNOX — see §7.

## 2. Prior art — why this is a port now

| Project | Device / SoC | State | What it proves |
|---|---|---|---|
| [`KosugiYukina/UniXNU-d1x`](https://github.com/KosugiYukina/UniXNU-d1x) (record: <https://unixnu.com/devices/d1x>) | **Note 10 5G SM-N971N, Exynos 9825** | UEFI + prelinked XNU + Exynos UFS + APFS root + framebuffer scanout; launchd + 64 processes, no panic, 300 s runs. SpringBoard execs and exits (legacy IOMobileFramebuffer selectors 3/4/5/6 unserved) | **The same SoC boots Apple's kernel and userland.** Boot chain, page/header format, GIC, timer, UFS, memory map and FB address are all solved and documented for 9825 |
| [`Floppikrob/ios-galaxy-s8`](https://github.com/Floppikrob/ios-galaxy-s8) | Galaxy S8 SM-G950F, Exynos 8895 | iOS 16.7.16 → **lock screen**, touch/buttons, CPU rendering | The Samsung S-Boot → BOOT partition loader pattern, ramoops logging, S6SY761 touch, ALIVE GPIO keys, RTC, Exynos UFS driver |
| [`Scion-Project/scion-kernel`](https://github.com/Scion-Project/scion-kernel) | Galaxy S9 `starlte` **Exynos 9810** (Note9 untested) | iOS 16.5 on Exynos 9810 | One generation below ours, same vendor boot chain; device-conf/build layout to copy |
| [`wardevsa/ios-a5xelte` `herolte`](https://github.com/wardevsa/ios-a5xelte/tree/herolte) | Galaxy S7, Exynos 8890 | iOS 16 with **real GPU acceleration on Mali-T880** via Mesa/Panfrost + EAGL bridge | **Mali GPU acceleration is reachable** — the earlier "GPU is impossible" note is withdrawn. Mali-G76 (Bifrost) has better Panfrost support than T880 (Midgard) |
| r/hackios **"iOS 16.7 booted on Galaxy Note10+"** (2026-10-30, 79 upvotes) | **Note 10+** | booted | Our exact device family has already booted iOS 16.7 |
| [`EithanAsulin/Ubuntu-Touch-Samsung-d2s`](https://github.com/EithanAsulin/Ubuntu-Touch-Samsung-d2s) | Note 10+ `d2s` | working port | Confirms `d2s` runs foreign kernels from the recovery/boot path; device-tree reference |
| LineageOS `d2s` (kernel 4.14, Linux4) | Note 10+ | official | Vendor kernel = hardware-constant source |

### Two corrections to the first assessment

1. **"No fastboot" is not a blocker.** Nobody in this lineage uses fastboot. Installation is a
   **recovery image written from TWRP/Android over adb**; the UniXNU d1x record flashes from
   Android over adb and powers the phone off so the operator presses power once. The `boot`
   partition is only needed for a permanent install (55 MiB on d1x; ours to be measured).
2. **"GPU is a second project" was too strong.** Mali + Panfrost + an EAGL bridge is
   demonstrated on Exynos 8890. It is still *later* work (Bifrost), but it is not unprecedented.

## 3. How an Exynos 9825 device actually boots — verified constants (d1x record)

```
Samsung LK bootloader (Odin download mode; NO fastboot; EL1)
  -> recovery image (or BOOT partition): BootShim
     -> Mu-Silicium UEFI firmware volume (ENABLE_SECUREBOOT=0)
        -> UniXNU.efi boot manager -> DarwinBoot loader
           -> prelinked XNU + ADT + boot_args  -> drivers -> APFS/HFS root -> launchd
```

| Constant | Value (d1x, Exynos 9825) |
|---|---|
| Boot image header | **v2**, page size **0x800**, `kernel_offset 0x10008000`, `tags_offset 0x10000100`, base 0 |
| `dt_table` | **required** (376 KiB, one entry). v1 without it fails `[DTH] dt table header check fail`; header v2 + live FDT wrapped in a one-entry dt_table boots |
| Framebuffer (GOP) | **0xCA000000**, painted red by BootShim as a heartbeat |
| Interrupts | **GIC-400 / GICv2**: dist `0x10101000`, CPU if `0x10102000`, virt `0x10106000` |
| Timebase | **26 MHz** |
| MPIDR map | A55 `0x0-0x3`, A75 `0x4-0x5`, **M4 `0x100-0x101`** |
| PSCI | SMC |
| UFS | Exynos UFS at **0x13D60000**, HS-GEAR4, 2 lanes, 4096-byte LBA |
| DRAM | 12 GB **not contiguous**: ~2 GiB below 4 GiB, 10 GiB at `0x880000000`; the ADT declares one range `0x80000000-0xFFFFFFFF` |
| GPT | 37 entries, **4096-byte logical blocks** (d1x: boot=sda14 55 MiB, recovery=sda15, userdata LBA 3313152-62476282) |
| Pages | d1x used **16 KiB** pages for iPadOS 17; the 8895/iOS 16 lineage used 4 KiB — decide per target OS |
| Bring-up loop | flash → boot 300 s → auto reset → pull console log; pass marker `d1x: alive 300 s`, checkpoints C0-C25 |

### 3a. What the d1x tree already gives us (local copy: `research/unixnu-d1x/`, git-ignored)

A shallow clone is on disk (857 KB, BSD-2-Clause-Patent). Layout: `porting.toml` (authoritative
record), `board.toml` / `board.v28.toml` (board identity, components, kernel archives, firmware
DSC, bootimg), `dts/d1x.dts`, `configs/d1x_defconfig`, `patches/xnu/`, `scripts/`, `reports/`
(v28 boot log, manifest, state JSON), `ARCHIVE.md`, `BUILD-LOG.md`.

| Known on d1x | Value | Relevance to d2s |
|---|---|---|
| Boot chain | LK → BootShim → UEFI `d1xPkg` → DarwinBoot → XNU `10063.141.1` → launchd | identical platform; only board data changes |
| Panel | **S6E3HA9, 1080×2280 @60 Hz, stride 4320** | **d2s is 3040×1440** — panel/stride must be re-read |
| Touch | `sec_ts` on HSI2C `0x104B0000` (i2c-4) @ `0x48`; S Pen on i2c-9 @ `0x56` | likely the same family; confirm from our DT |
| Wi-Fi | Broadcom **BCM4375** (bcmdhd) | not started even on d1x |
| CPU | kernel declares **max_cpus 4 of 8** — the M4 cluster is not brought up | same work for us |
| Memory | only the low ~2 GiB is declared; 10 GiB at `0x880000000` unused | same |
| Storage windows | carved from `userdata`: OS 6.08 GB read-only, SystemOS 3.3 GB, **VAR only 32 MiB (fills up: launchd hits ENOSPC)** | must be re-carved with a bigger VAR |
| Display ABI | `IOMobileFramebuffer` selectors **3/4/5/6**, swap record **0x508 bytes** for 17.7.11 (iOS 16 used 0x46c) | the exact SpringBoard blocker; v200 implements them, built but never flashed |
| GPU on 17.7 | **Metal plugin model falsified** in six boots (IOAcceleratorES/AGXAccelerator opened and closed, plugin never loads) | use the EAGL→OSMesa path Scion used on iOS 16.5, not the Metal plugin route |

The repo's own `limits` are honest: board archives are listed by absolute `/opt/unixnu/...` paths,
the SoC repo is not pinned, and the UEFI `uefi-d1x` branch is unpublished — so a `d2s` fork must
fix those paths locally before it can build.

## 4. Base decision

| Candidate base | Why / why not |
|---|---|
| **UniXNU-d1x (same SoC, UEFI path)** | Recommended. Same Exynos 9825, same LK bootloader, same UFS/GIC/FB/memory facts; a device repository is the unit of work (`porting.toml`, `d1x_defconfig`, `d1xPkg.dsc`, `dt_table.bin`). Our delta becomes "d2s device repo", not "invent the platform" |
| ios-galaxy-s8 / ios-sweet lineage (iOS 16, shim-in-boot) | Simplest iOS-16 target and the most-proven userland path (lock screen). Use it for the iOS 16 shim/XNU-patch layer and the ramoops/log discipline |
| Scion `starlte` (Exynos 9810) | Nearest-generation reference for the S-Boot hand-off and cluster power sequencing |
| This repo's `enxerto/` | **Retired for this target.** It is a Qualcomm ABL loader; the ABL→loader contract does not exist on Samsung |

## 5. d2s delta list (what differs from d1x) and the gate

Must be captured from **our** unit before any build is trusted:

- [ ] GPT + partition geometry (Note 10+ sizes differ; do not copy d1x LBA numbers)
- [ ] Live FDT (`/proc/device-tree` while Android runs, or `/sys/firmware/fdt` from TWRP) and the
      `dtbo_idx=9` entry — the dt_table that the boot image must carry
- [ ] Panel: 3040×1440, panel ID from `lcdtype`, DECON mode; current stock `fb` base confirm
- [ ] Touch controller + bus (d1x: HSI2C + `sec_ts` private protocol — G76-era Note 10+ likely the
      same family, must be read from the vendor DT, not assumed)
- [ ] DRAM node map from the live DT (12 GB, same split expected, verify)
- [ ] Bootloader SW REV 2 + rollback index 2 — never flash a lower-revision BL, ever
- [ ] `boot` partition size and whether `recovery` (TWRP) stays intact through the install

**Gate to first boot:** a `d2s` recovery image with header v2 + a one-entry `dt_table` from our
own live FDT, BootShim painting `0xCA000000`, and a console log pulled after the 300 s auto-reset.
Nothing is flashed to `boot` until that loop works from `recovery`.

## 6. Stage plan

| Stage | Goal | Done when |
|---|---|---|
| S0 | Capture (blocked until the user's backup finishes): GPT, live FDT, `dtbo` entry 9, panel/touch/PMIC IDs, hashes into git-ignored `backup/note10/` | files + manifest exist, nothing written to the phone |
| S1 | Device repo from d1x: `d2s` config, `dt_table` from our FDT, BootShim, UEFI firmware volume | recovery image builds |
| S2 | First run: BootShim heartbeat + UEFI + XNU checkpoints on the real device, log pulled | pass marker in log, no panic |
| S3 | Root: Exynos UFS + APFS/HFS root window in `userdata`, `launchd` | launchd starts from our root |
| S4 | Display: framebuffer scanout + `IOMobileFramebuffer` selectors 3/4/5/6, i.e. finish d1x's v200 work (selector 5 = 0x508-byte swap record; `SweetSurface` port as `D2sSurfaceRoot/UserClient`, CPU memcpy presentation, text console off, presenter thread) | SpringBoard stays alive and draws a frame |
| S5+ | Touch (HSI2C + `sec_ts`), keys, RTC/PMIC, then Panfrost/Mali G76 for GPU | per-subsystem |

## 7. Risk and cost, stated plainly

- **KNOX**: flashing a non-Samsung boot image trips the warranty bit permanently (Samsung
  Pay/Pass, Secure Folder, banking apps). The unit is a dedicated experiment now.
- **No fastboot** means the install loop is TWRP/adb — slower, and every iteration costs a reboot
  plus a log pull. UniXNU's 300 s auto-reset harness exists for exactly this.
- **Cluster bring-up**: the Mongoose M4 cluster has its own power/L2 sequencing (d1x lists M4 at
  MPIDR 0x100 and still declares only 4 of 8 CPUs; the S8 port could not start its Mongoose
  cluster either). Expect core-count work, not a switch.
- **Disk space**: d1x's 32 MiB VAR fills and launchd hits `No space left on device`. Carve a real
  VAR/Data window for d2s from the start instead of copying that limitation.
- **GPU on 17.7**: the Metal-plugin route is already falsified on this SoC; plan the EAGL→OSMesa
  path (Scion, iOS 16.5) or a native Panfrost/Mali driver, and treat it as post-SpringBoard work.
- **Memory**: only the low ~2 GiB window is describable by the ADT today; 10 GiB above 32 GiB is
  unused. This limits what can run, not whether it boots.
- **Input/GPU/network/audio/power** are "planned" on d1x: they are our work, not inherited.
- **This repo's Qualcomm assets** (enxerto, fastboot delta flashing, Xiaomi tooling) do not apply.

## 8. Rules that still apply

Apple payloads never in git (`ipsw/`); device dumps, serials and calibration never in git
(`backup/`, `dtb/`); `userdata` writes only with explicit confirmation; recovery path documented
before any flash; hardware constants carry a source path; every boot and decision goes into
`NOTES.md`.
