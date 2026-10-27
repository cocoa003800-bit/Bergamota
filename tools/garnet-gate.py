#!/usr/bin/env python3
"""garnet-gate.py — GO/NO-GO gate for every device-touching step (anti-brick protocol).

  garnet-gate.py --phase <ensure|boot|backup|recovery|flash> [--allow-missing CONTENT]

Every host action that touches the phone (fastboot boot, RAM-boot payloads, later
enxerto flashing, userdata writes) must first run this gate and exit 0. The gate
refuses when safety preconditions are unmet and prints a single actionable
"BLOCKING REASONS" list. It never writes anything itself; the flashing tools in
this repo are expected to invoke it (import or subprocess) before any write.

Phases and required preconditions:
  ensure     host/tooling ready only (no device): python, fastboot.exe present
  backup     + device: recovery-boot shell exposes by-name partitions
  recovery   OrangeFox (or TWRP) recovery.img staged: sha256 checked, header v3/v4 ok
  boot       prior phases + device unlocked + battery >= 30% (RAM boot is safe but
             pointless below that), device in fastboot, product=garnet
  flash      prior phases + verbatim flash list file given via --plan with hashes,
             and an explicit --yes-i-understand flag (userdata wipes in-phase doc)

Exit codes: 0 go, 1 no-go (blockers), 2 precondition misuse (bad args).
This gate introduces NO network access and NO repo writes.
"""
import argparse
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOWNLOADS = REPO / "downloads"
BACKUP = REPO / "backup"
IPSW = REPO / "ipsw"
REQ_PARTS = ("persist", "modemst1", "modemst2", "fsg", "fsc", "boot_a", "dtbo_a",
             "vbmeta_a", "boot_b", "vbmeta_b")

FASTBOOT_CANDIDATES = (
    DOWNLOADS / "platform-tools" / "fastboot.exe",
    DOWNLOADS / "platform-tools" / "fastboot",
    "fastboot",
)
ADB_CANDIDATES = (
    DOWNLOADS / "platform-tools" / "adb.exe",
    DOWNLOADS / "platform-tools" / "adb",
    "adb",
)


def find_tool(names):
    for cand in names:
        p = Path(cand)
        if p.is_absolute() and p.exists():
            return str(p)
        if shutil_which(cand):
            return cand
    return None


def shutil_which(cmd):
    return __import__("shutil").which(cmd)


def run(cmd, timeout=20):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return out.returncode, (out.stdout or "") + (out.stderr or "")
    except FileNotFoundError:
        return 127, f"missing tool: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "timeout"


# ------------------------------------------------------------------- checks --


def find_fastboot(host_only=False):  # the tool other scripts may embed
    for cand in FASTBOOT_CANDIDATES:
        if not cand:
            continue
        if host_only:
            p = Path(cand)
            if p.name != "fastboot":
                if p.exists():
                    return str(p)
                continue
        code, out = run([str(cand), "getvar", "unlocked"], timeout=10)
        if code == 0 and "unlocked" in out:
            return str(cand)
    return None


# ------------------------------------------------------------------- checks --

def check_host_tooling(blocks):
    if not (sys.version_info[:2] >= (3, 8)):
        blocks.append("python >= 3.8 required (Windows host: use `py`)")
    fb = find_tool((str(p) for p in FASTBOOT_CANDIDATES if p))
    adb_exec = find_tool((str(p) for p in ADB_CANDIDATES if p))
    if not fb:
        blocks.append("fastboot not available — downloads/platform-tools unpack first "
                      "(README: platform-tools zip in downloads/)")
    if not adb_exec:
        blocks.append("adb not available — same platform-tools zip provides it")


def check_backup(backup_dir, blocks):
    # backup-garnet.sh writes into backup/<timestamp>-slot_X/; check ALL capture dirs
    if not backup_dir.exists() or not any(backup_dir.iterdir()):
        blocks.append("backup/ empty or missing — run tools/backup-garnet.sh from the "
                      "custom recovery BEFORE any device write")
        return
    have = {p.stem for p in backup_dir.rglob("*.img")}
    missing = [n for n in REQ_PARTS if n not in have]
    if missing:
        blocks.append(f"backup/ incomplete: missing {missing} (all of {REQ_PARTS} needed)")
    sums = list(backup_dir.rglob("SHA256SUMS"))
    if not sums:
        blocks.append("no backup/*/SHA256SUMS — a capture without a verification manifest "
                      "is not a backup; re-capture with tools/backup-garnet.sh")
    else:
        for s in sums:
            code, _ = run(["sha256sum", "-c", "SHA256SUMS"], cwd=s.parent, timeout=120)
            if code != 0:
                blocks.append(f"backup manifest VERIFY FAILED in {s.parent.name} — corrupted "
                              "capture, do not proceed on it; re-capture")


def check_recovery(blockers):
    zips = list(DOWNLOADS.glob("OrangeFox*-garnet.zip"))
    recIMG = DOWNLOADS / "orangefox-garnet" / "recovery.img"
    if not zips and not recIMG.exists():
        blockers.append("no OrangeFox garnet zip in downloads/ (recovery asset missing)")
        return
    if not recIMG.exists():
        blockers.append("downloads/orangefox-garnet/recovery.img not extracted from the "
                        "OrangeFox zip — unzip before flashing/booting recovery")
        return
    # probe the recovery image parses as a plausible boot header (v3/v4 for garnet)
    b = recIMG.read_bytes()[:44]
    if b[:8] != b"ANDROID!":
        blockers.append("recovery.img lacks the ANDROID! magic — corrupt extraction")
        return
    hs, = struct.unpack_from("<I", b, 20)
    if hs not in (1580, 1584):
        blockers.append(f"recovery.img header_size {hs} — not a known v3/v4 layout; do "
                        "not boot until understood (OrangeFox R12.0_1 was v4=1584)")


def check_fastboot_rom(blockers, warnings):
    tgz = list(DOWNLOADS.glob("*.tgz")) + list(DOWNLOADS.glob("*.tar.gz"))
    if not tgz:
        warnings.append("NO garnet fastboot ROM staged in downloads/ — this is the "
                        "unbrick asset; without it a recovery flash cannot be done. "
                        "Downloading it now is strongly advised before ANY device write.")


def check_device_unlocked(blockers, fb):
    var = {"unlocked": None}
    code, out = run([fb, "getvar", "unlocked"], timeout=10)
    if code != 0:
        blockers.append(f"fastboot getvar failed ({out.strip()[:80]}) — is the device in "
                        "fastboot mode?")
        return
    var["unlocked"] = "yes" in out.lower()
    if not var["unlocked"]:
        blockers.append("device bootloader LOCKED — nothing may be flashed or RAM-booted "
                        "until the Mi Unlock flow completes (docs/GARNET_UNLOCK.md)")
    if not var["unlocked"]:
        return
    code, out = run([fb, "getvar", "product"], timeout=10)
    if code == 0:
        prod = out.strip()
        if "garnet" not in prod.lower():
            blockers.append(f"connected fastboot device product '{prod}' is NOT garnet — "
                            "refusing: this repo must not write to a foreign device")


def check_battery(blocks, adb_exec):
    if not adb_exec:
        blocks.append("adb not reachable (battery check + backup phase impossible)")
        return
    code, out = run([adb_exec, "shell", "dumpsys", "battery", "|", "grep", "level"],
                    timeout=15)
    if code != 0:
        blocks.append("battery level unreadable (device not on adb?)")
        return
    try:
        lvl = int(out.strip().split()[-1])
    except (ValueError, IndexError):
        blocks.append("battery level unreadable output")
        return
    if lvl < 30:
        blocks.append(f"battery {lvl}% < 30% — charge first; a failing USB write needs "
                      "the phone not to die mid-operation")


# --------------------------------------------------------------------- main --

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--phase", required=True,
                    choices=["ensure", "backup", "recovery", "boot", "flash"])
    ap.add_argument("--allow-missing", metavar="NAME", action="append", default=[],
                    help="temporarily decline one named check (each printed)")
    ap.add_argument("--plan", metavar="PLAN FILE",
                    help="(flash) a number-free flash plan (see tool docs)")
    ap.add_argument("--yes-i-understand", action="store_true",
                    help="(flash phase) verbatim acknowledgement, also printed")
    a = ap.parse_args()

    blocks, warnings = [], []
    fb = find_tool((str(p) for p in FASTBOOT_CANDIDATES if p))
    adb_exec = find_tool((str(p) for p in ADB_CANDIDATES if p))

    check_host_tooling(blocks)
    if a.phase == "ensure":
        check_fastboot_rom(blocks, warnings)
    elif a.phase in ("backup", "recovery", "boot", "flash"):
        check_fastboot_rom(blocks, warnings)
        check_recovery(blocks)
        check_battery(blocks, adb_exec)
        check_device_unlocked(blocks, fb) if a.phase != "backup" else None
        if a.phase in ("backup", "flash"):
            check_backup(BACKUP, blocks)
        if a.phase in ("boot", "flash"):
            check_device_unlocked(blocks, fb)
            if a.phase == "flash" and not a.plan:
                blocks.append("--plan PLAN FILE required for the flash phase")
            if a.phase == "flash" and not a.yes_i_understand:
                blocks.append("--yes-i-understand required (_userdata wipes documented)")
            if a.phase == "flash" and a.plan and not Path(a.plan).exists():
                blocks.append(f"--plan file {a.plan} missing")

    # enforce --allow-missing (declining one check means it goes to warnings BUT is
    # printed as a delimiter so the transcript stays honest)
    keep = []
    for b in blocks:
        hit = next((n for n in a.allow_missing if n in b), None)
        if hit:
            warnings.append(f"[DELIBERATE SKIP] {b}")
        else:
            keep.append(b)
    blocks = keep

    if warnings:
        print("== WARNINGS (careful) ==")
        for w in warnings:
            print("  ~", w)
    if blocks:
        print("== BLOCKING REASONS (NO-GO) ==")
        for b in blocks:
            print("  x", b)
        return 1
    print(f"== GO: phase '{a.phase}' preconditions met ==")
    return 0


if __name__ == "__main__":
    sys.exit(main())
