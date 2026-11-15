# d2s (SM-N976N) hardware inventory — read from the device's own FDT

Everything below comes from `backup/note10/live.dtb` (390,213 B, FDT **v17**, 1,916 nodes),
pulled from `/sys/firmware/fdt` while TWRP was running on 2026-11-16, read back with
`tools/d2s-fdt.py` (no dtc/libfdt on this host). Nothing here is copied from another device:
where d1x matches, it is said so explicitly.

```
py tools/d2s-fdt.py backup/note10/live.dtb --summary
py tools/d2s-fdt.py backup/note10/live.dtb --node /reserved-memory
py tools/d2s-fdt.py backup/note10/live.dtb --grep ufs
```

## 1. Board identity

| Field | Value |
|---|---|
| `model` | `Samsung D2X EUR OPEN 24 board based on EXYNOS9825` |
| `compatible` | `samsung,armv8`, `samsung,exynos9825` |
| Root `#address-cells` / `#size-cells` | 2 / 1 |
| `dtb-hw_rev` range | `0x00` … `0xff` |
| Bootloader | `N976NKSU2HXJ2`, `rp=2`, `revision=24`, `dtbo_idx=9` |
| Boot state | `verifiedbootstate=orange`, `selinux=enforcing`, `warranty_bit=1` |
| Display type | `lcdtype=8455186`; framebuffer `s3cfb.bootloaderfb=0xca000000` |
| Linux initrd window | `0x89000000` … `0x89D15800` |

`warranty_bit` read **0** before the first flash and **1** after it: the KNOX tripping that
§7 of the target document predicted is now a fact about this unit, not a risk.

## 2. Memory map (from `/memory@*`, `#address-cells = 2`)

There are **eight** `/memory@*` nodes, and together they do describe the full 12 GB:

| Node | Base | Size |
|---|---|---|
| `memory@80000000` | `0x0000_0000_8000_0000` | 938 MiB (`0x3AB00000`) |
| `memory@C0000000` | `0x0000_0000_C000_0000` | 512 MiB (`0x20000000`) |
| `memory@E1900000` | `0x0000_0000_E190_0000` | 487 MiB (`0x1E700000`) |
| `memory@880000000` | `0x0000_0008_8000_0000` | 2 GiB |
| `memory@900000000` | `0x0000_0009_0000_0000` | 2 GiB |
| `memory@980000000` | `0x0000_0009_8000_0000` | 2 GiB |
| `memory@A00000000` | `0x0000_000A_0000_0000` | 2 GiB |
| `memory@A80000000` | `0x0000_000A_8000_0000` | 2 GiB |

Declared total **12,177 MiB ≈ 11.9 GiB** — i.e. the whole 12 GB, including the five 2 GiB
blocks that d1x only documented as one 10 GiB region at `0x880000000`. The low 2 GiB is also
not one range but three (938 + 512 + 487 MiB, separated by the framebuffer at `0xCA000000`
and the modem/secure holes). **An ADT that declares one range, as d1x's did, throws away most
of the RAM**: a d2s ADT should carry all eight.

### 2a. Reserved-memory (15 nodes)

| Node | Base | Size |
|---|---|---|
| `kaslr` | `0x80001000` | 4 KiB |
| `el2_code` | `0x87000000` | 2 MiB |
| `sec_rdx_bootdev` | `0x88000000` | 173 MiB |
| `secure_camera` | `0x96000000` | 34 MiB |
| `camera_contig` | `0x98200000` | 14 MiB |
| `camera` | `0x99000000` | 440 MiB |
| `seclog_mem` | `0xC0000000` | 0.5 MiB |
| `modem_spare` | `0xD0000000` | 22 MiB |
| `modem_if2` | `0xD1600000` | 66 MiB |
| `cp2cp_shm` | `0xD5800000` | 64 MiB |
| `s5100_msi` | `0xD9800000` | — |
| `modem_if` | `0xF0000000` | 185 MiB |
| `cp_ram_logging` | `0xFB900000` | 32 MiB |
| `el2_earlymem` | `0xAFC800000` | 56 MiB |
| plus `ion_video_stream`, `ion_crypto`, `debug_snapshot`, `abox-rmem` | — | (no reg) |

## 3. CPUs — identical cluster/MPIDR layout to d1x

| Node | `compatible` | MPIDR (`reg` is 64-bit hi/lo) | Cluster |
|---|---|---|---|
| `cpu@0000`–`cpu@0003` | `arm,ananke` | `0x0`–`0x3` | Cortex-A55 |
| `cpu@0004`, `cpu@0005` | `arm,ananke` | `0x4`, `0x5` | Cortex-A75 |
| `cpu@0100`, `cpu@0101` | `arm,cheetah` | `0x100`, `0x101` | Mongoose M4 |

`enable-method = psci`; `/cpus/cpu-map`, `idle-states`, `energy-data`, `ems` all present.
The MPIDR map matches the d1x record exactly, so the ADT `cpu_regs` from d1x
(`0x0,0x1,0x2,0x3,0x4,0x5,0x100,0x101`) carries over unchanged.

## 4. Interrupts — GIC-400 (GICv2), same frames as d1x

`/interrupt-controller@10100000`, `compatible = arm,cortex-a15-gic`, `#interrupt-cells = 3`,
`phandle = 1` (the root `interrupt-parent`).

| Frame | Base | Size |
|---|---|---|
| Distributor | `0x10101000` | `0x1000` |
| CPU interface | `0x10102000` | `0x1000` |
| (second, e.g. GICV/hyp) | `0x10104000` | `0x2000` |
| Virtual interface | `0x10106000` | `0x2000` |

Exactly the d1x constants: **no GIC work is needed for the port.**

## 5. Storage — Exynos UFS, same controller

`/ufs@0x13D60000`, `compatible = samsung,exynos-ufs`, `dma-coherent`:

| Region | Base | Size |
|---|---|---|
| Host controller | `0x13D60000` | `0x200` |
| UNIPRO | `0x13D61100` | `0x200` |
| PHY | `0x13D50000` | `0x8000` |
| (extra) | `0x13D70000` | `0x100` |

`hw-rev = 6`, `ufs,pmd-attr-gear = 4` (HS-G4), `ufs,pmd-attr-lane = 2`, coherent DMA,
`freq-table-hz` all zero (DVFS left to the vendor driver). Matches d1x's `0x13D60000`.

## 6. Display path

| Node | Purpose | Notes |
|---|---|---|
| `decon_f@0x19030000` | primary DECON | `chip_ver 0x265c`, `max_win 6`, `default_win 5`, `psr_mode 2`, `dpp_cnt 7`, `dsim_cnt 2` |
| `decon_t@0x19050000` | secondary DECON | `dsim_cnt 2` |
| `dsim@0x19080000` | MIPI DSI | `samsung,exynos9-dsim` |
| `dphy_m4s4_dsim0@0x19160000` | MIPI PHY (top) | `samsung,mipi-phy-m4s4-top` |
| `dphy_m4s0_dsim0@0x19161000` | MIPI PHY (0) | |

Scanout buffer is `0xCA000000` (bootloader-provided), panel is 3040×1440 (6.8"), so a full
RGB32 frame is **17,510,400 B** — the d1x `S6E3HA9` 1080×2280 numbers must not be reused.
The panel driver binding is `/panel@0` (`samsung,panel-drv`) with `gpios/disp-reset`, and the
DT carries candidate panel tables `/s6e3hf4_wqhd`, `/s6e3ha2k_wqhd`, `/s6e3ha3_wqhd`,
`/s6e3ha6_ddi`; `dsim@0x19080000` reports `lcd_info = 0x332`. Which of those is the assembled
panel must be decided from `lcdtype` (8455186) and the vendor `panel` driver, not guessed.

## 7. Serial, PMIC, misc

- UARTs: `uart@10440000`, `uart@10450000`, `uart@10470000`, `uart@10490000`, `uart@10840000`
  (`samsung,exynos-uart`); pinctrl groups exist for `uart1`…`uart20`.
- PMIC: `s2mps19mfd@00` under **`speedy@15970000`** (SPI, not I2C) with the usual BUCK/LDO set.
- Touch: **`/hsi2c@104B0000/touchscreen@48`**, `compatible = sec,sec_ts`, `reg = 0x48` — the exact
  d1x controller and address. `sec,max_coords = 0x1000,0x1000`, `sec,irq_type = 0x2008`,
  `sec,project_name = "DAVINCI"/"N975"` (the Note 10+ LTE DT variant is compiled in, while the
  unit is the 5G N976N), regulators `tsp_io`/`tsp_avdd`, `support_fod`, `support_dex_mode`,
  `sync-reportrate-120`, `sec,area-size` (three cells).
- `exynos-pm` declares `num-gic = 0x10`; `exynos-helper`, `exynos-handler`, `exynos-itmon`,
  `exynos-ehld`, `coresight@1e000000`, `debug-snapshot-soc` are all present (the ramoops
  material the 8895 lineage uses).

## 8. GPT (4,096-byte logical blocks — sizes below use 4 KiB per LBA)

Full list in `logs/d2s-gpt.txt` (37 entries). The ones the port touches:

| Partition | LBA range | Size | Cross-check |
|---|---|---|---|
| `dtb` | 23168–25215 | 8 MiB | dumped `dtb.img` = 8,388,688 B |
| `dtbo` | 25216–27263 | 8 MiB | dumped `dtbo.img` = 8,388,688 B |
| `boot` | 27264–41343 | 55 MiB | dumped `boot.img` = 57,671,762 B (`14,080 × 4096 = 57,671,680`) |
| `recovery` | 41344–57855 | 64.5 MiB | dumped `recovery.img` = 67,633,234 B |
| `param` / `up_param` | 9216 / 11264 | 8 MiB each | `param` carries the BCB |
| `persistent` | 83712–83839 | 0.5 MiB | dumped 524,367 B |
| `misc` | 83840–84095 | 1 MiB | boot-control block (the stuck recovery flag) |
| `userdata` | 3538432–62476282 | 224.8 GiB | d1x used 3313152–62476282; **our start LBA differs** |

## 9. Delta against d1x, and what it costs

| Item | d1x | d2s | Consequence |
|---|---|---|---|
| GIC frames | `0x10101000/0x10102000/0x10106000` | identical | none — reuse |
| UFS | `0x13D60000`, G4, 2 lanes | identical | none — reuse |
| Framebuffer | `0xCA000000` | identical | BootShim heartbeat unchanged |
| CPU/MPIDR | 4×A55, 2×A75, 2×M4 | identical | ADT `cpu_regs` unchanged |
| Panel | S6E3HA9 1080×2280, stride 4320 | 3040×1440 (17.5 MB frames) | real work: IOMFB swap record, presenter |
| DRAM description | one 10 GiB block at `0x880000000` + low 2 GiB | 3 low ranges + 5×2 GiB = 11.9 GiB usable | ADT must list eight ranges; d1x's single range would hide ~10 GiB |
| `userdata` window | starts LBA 3313152 | starts LBA 3538432 | do not copy d1x LBA numbers |
| PMIC bus | — | `s2mps19` on `speedy@15970000` (SPI) | battery/power work |
| dtbo entry in use | — | index **9** | extract entry 9, not entry 0 |
| VAR window | 32 MiB (filled, ENOSPC) | to be carved | size it properly the first time |

## 10. Open items this inventory does not answer

- Panel driver IC and its init sequence (`lcdtype=8455186` only names the type).
- Touch is located and matches d1x (§7); what is still unknown is the firmware/`tclm` level
  content and the FOD area geometry semantics.
- **Resolved:** entry 9 of `dtbo` is extracted to `logs/d2s-dtbo9.dtb` (207,988 B, 1,368 nodes,
  `compatible = samsung,D2X EUR OPEN 24 / samsung,EXYNOS9825`, no `model`, no `/memory`). It is an
  **overlay**: the bootloader merges it onto the base DT (the `dtb` partition's 1-entry table,
  238,844 B payload) and the kernel then sees `live.dtb` (1,915 nodes, 390,213 B, model present).
  So the port has three options and must pick one deliberately: ship the merged `live.dtb` in the
  boot image's dt_table (what `logs/v2-be-live.img` does), ship base DT + overlay and let LK merge,
  or ship Samsung's own base table verbatim (`logs/v2-raw-dtb.img`).
  Measured check of that choice: base = 1,111 nodes, overlay = 1,368 nodes (all of them under
  `/fragment@N/__overlay__` plus `__local_fixups__`), merged = 1,915 nodes. The two raw trees
  therefore **cannot be concatenated** — the overlay is a real fragment/fixup image and merging
  rewrites phandles. Shipping the merged tree is the only option that needs no merge work on our
  side, which is why `logs/v2-be-live.img` is the first candidate to try.
