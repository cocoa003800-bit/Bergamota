#!/usr/bin/env python3
"""Inspect an Android boot / vendor_boot image without unpacking (garnet M0 tool).

  bootimg-inspect.py IMG.img [--extract DIR] [--selftest]

IMG.img may be a boot image or a vendor_boot image (magic is probed). It answers,
before anything is flashed or byte-patched (docs/GARNET_M0_DEVICE.md step 5):
  * boot-header generation: v0/v1/v2 vs v3/v4.
      - v2: DTB has its own section inside boot.img.
      - v0/v1: Image.gz-dtb — FDT blobs glued to the (gzipped) kernel section.
      - v3/v4: page size is FIXED at 4096 and the DTB is NOT in boot.img; it lives
        in vendor_boot (run this tool on the vendor_boot image for those builds).
  * FDT inventory: how many d00dfeed blobs each section holds. Kernel blobs are
    gunzip-probed first, so Image.gz-dtb attachments are counted too.

Byte layout follows AOSP system/tools/mkbootimg/include/bootimg/bootimg.h (master,
fetched from android.googlesource.com, 2026-10-27):
  * v0 body: magic, kernel_size@8, kernel_addr@12, ramdisk_size@16, ramdisk_addr@20,
    second_size@24, second_addr@28, tags_addr@32, page_size@36, header_version@40,
    os_version@44, name[16]@48, cmdline[512]@64, id[8 x u32]@576, extra_cmdline@608 ->
    struct size 1632. v1 adds recovery_dtbo_size@1632, recovery_dtbo_offset@1636(u64),
    header_size@1644 (v1 struct = 1652). v2 adds dtb_size@1648, dtb_addr@1652(u64)
    (v2 struct = 1660). Offsets 1632/1648 are the ones the repo's validated
    extract-dtb.py/unpack_bootv2.py use on real sweet/beryllium ROM images.
  * v3 boot: header_size field = 1580 (v4: 1584 with signature_size appended);
    page FIXED at 4096; sections kernel, ramdisk, (v4: boot signature), page-aligned.
  * vendor_boot v3: header_size = 2112 (v4: 2128). Fields: magic@0,
    header_version@8, page_size@12, kernel_addr@16, ramdisk_addr@20,
    vendor_ramdisk_size@24, cmdline[2048]@28, tags_addr@2076, name[16]@2080,
    header_size@2096, dtb_size@2100, dtb_addr@2104(u64); v4 appends at 2112:
    vendor_ramdisk_table_size, vendor_ramdisk_table_entry_num,
    vendor_ramdisk_table_entry_size, bootconfig_size.
"""
import argparse
import os
import struct
import sys
import zlib

BOOT_MAGIC = b"ANDROID!"
VENDOR_BOOT_MAGIC = b"VNDRBOOT"
FDT_MAGIC = 0xD00DFEED
GZIP_MAGIC = b"\x1f\x8b"
PAGE_34 = 4096  # boot header v3/v4 page size is FIXED at 4096 (AOSP spec)


def align(n, page):
    return (n + page - 1) // page * page


# ---------------------------------------------------------------- parsers --

def boot_v02_sections(b):
    """boot.img header v0/v1/v2. Byte offsets identical to the repo's validated
    tools/extract-dtb.py (used against real sweet/beryllium stock images)."""
    ks, ka, rs, ra, ss, sa, ta, ps, ver = struct.unpack_from("<9I", b, 8)
    if not (512 <= ps <= 4096 and ps & (ps - 1) == 0):
        sys.exit(f"implausible page_size {ps} for header v<3")
    hdr = {"version": ver, "page_size": ps, "kernel_addr": f"0x{ka:x}",
           "ramdisk_addr": f"0x{ra:x}", "second_addr": f"0x{sa:x}",
           "tags_addr": f"0x{ta:x}"}
    off = ps
    secs = []
    for name, sz in (("kernel", ks), ("ramdisk", rs), ("second", ss)):
        secs.append((name, b[off:off + sz]))
        off = align(off + sz, ps)
    if ver >= 1:
        rds, _rdo, hs = struct.unpack_from("<IQI", b, 1632)
        if hs != 1652:
            hdr["header_size_WARNING"] = f"{hs} != 1652 (spec v1)"
        secs.append(("recovery_dtbo", b[off:off + rds]))
        off = align(off + rds, ps)
    if ver >= 2:
        ds, da = struct.unpack_from("<IQ", b, 1648)
        secs.append(("dtb", b[off:off + ds]))
        hdr["dtb_addr"] = f"0x{da:x}"
    return hdr, secs


def boot_v34_sections(b):
    """boot.img header v3/v4: fixed 4096-page, kernel+ramdisk(+v4 signature); the DTB
    is not here (vendor_boot holds it)."""
    ks, rs, osv, hs = struct.unpack_from("<4I", b, 8)
    ver, = struct.unpack_from("<I", b, 40)
    spec_hs = 1584 if ver == 4 else 1580
    if hs != spec_hs:
        sys.exit(f"header_size {hs} != spec {spec_hs} for v{ver}")
    hdr = {"version": ver, "header_size": hs, "page_size": PAGE_34,
           "os_version": decode_os_version(osv), "reserved_zero": all(x == 0 for x in b[24:40])}
    sig_sz = struct.unpack_from("<I", b, 1580)[0] if ver == 4 else 0
    off = PAGE_34
    secs = [("kernel", b[off:off + ks])]
    off = align(off + ks, PAGE_34)
    secs.append(("ramdisk", b[off:off + rs]))
    off = align(off + rs, PAGE_34)
    if ver == 4:
        secs.append(("boot_signature", b[off:off + sig_sz]))
        off = align(off + sig_sz, PAGE_34)
    if off < len(b):
        hdr["trailing_bytes_WARNING"] = len(b) - off
    return hdr, secs


def vendor_boot_sections(b):
    """vendor_boot v3/v4 header — where the DTB lives for v3/v4 boot images."""
    if b[:8] != VENDOR_BOOT_MAGIC:
        sys.exit("not a vendor_boot image")
    ver, ps, ka, ra, vrs = struct.unpack_from("<5I", b, 8)
    if not (512 <= ps <= 4096 and ps & (ps - 1) == 0):
        sys.exit(f"implausible vendor_boot page_size {ps}")
    tags, = struct.unpack_from("<I", b, 2076)
    hs, ds, da = struct.unpack_from("<IIQ", b, 2096)
    spec_hs = 2128 if ver == 4 else 2112
    if hs != spec_hs:
        sys.exit(f"vendor_boot header_size {hs} != spec {spec_hs} for v{ver}")
    hdr = {"version": ver, "page_size": ps, "header_size": hs,
           "kernel_addr": f"0x{ka:x}", "ramdisk_addr": f"0x{ra:x}",
           "tags_addr": f"0x{tags:x}", "dtb_addr": f"0x{da:x}"}
    off = align(hs, ps)
    secs = [("vendor_ramdisk", b[off:off + vrs])]
    off = align(off + vrs, ps)
    secs.append(("dtb", b[off:off + ds]))
    off = align(off + ds, ps)
    if ver == 4:
        tsize, tnum, tesz, bcsz = struct.unpack_from("<4I", b, 2112)
        hdr["vramdisk_table"] = f"{tsize} bytes, {tnum} entries x {tesz} bytes"
        hdr["bootconfig_size"] = bcsz
        secs.append(("vendor_ramdisk_table", b[off:off + tsize]))
        off = align(off + tsize, ps)
        secs.append(("bootconfig", b[off:off + bcsz]))
        off = align(off + bcsz, ps)
    if off < len(b):
        hdr["trailing_bytes_WARNING"] = len(b) - off
    return hdr, secs


def decode_os_version(osv):
    """AOSP bootimg.h encoding: OS "A.B.C", security patch "Y-M"."""
    a, b, c = (osv >> 25) & 0x7F, (osv >> 18) & 0x7F, (osv >> 11) & 0x7F
    y, m = (osv >> 4) & 0x7F, osv & 0xF
    return f"{a}.{b}.{c} (security 20{y:02d}-{m:02d})"


# ------------------------------------------------------------- FDT hunting --

def split_fdts(buf):
    """Consecutive FDT blobs: walk 0xd00dfeed + big-endian totalsize, 4-aligned."""
    out, i = [], 0
    need = struct.pack(">I", FDT_MAGIC)
    while i + 8 <= len(buf):
        if buf[i:i + 4] != need:
            i = buf.find(need, i)
            if i < 0 or i + 8 > len(buf):
                break
        tsz, = struct.unpack_from(">I", buf, i + 4)
        if not (40 <= tsz <= len(buf) - i):
            i += 4
            continue
        out.append(buf[i:i + tsz])
        i = align(i + tsz, 4)
    return out


def fdt_blobs_for(data):
    """FDT blobs found in one section; gunzip first when the section is gzip
    (Image.gz-dtb case), returning (blob_list, extra_note_dict)."""
    if not data:
        return [], {}
    blobs = split_fdts(data)
    if blobs or data[:2] != GZIP_MAGIC:
        return blobs, {}
    try:
        return split_fdts(zlib.decompress(data, zlib.MAX_WBITS | 32)), {"from_gunzip": True}
    except zlib.error as e:
        return [], {"gunzip_error": str(e)}


# ------------------------------------------------------------------ report --

def report_img(path):
    with open(path, "rb") as f:
        b = f.read()
    if b[:8] == VENDOR_BOOT_MAGIC:
        kind = "vendor_boot"
        hdr, secs = vendor_boot_sections(b)
    elif b[:8] == BOOT_MAGIC:
        kind = "boot"
        if len(b) >= 44 and struct.unpack_from("<I", b, 20)[0] in (1580, 1584):
            hdr, secs = boot_v34_sections(b)
        else:
            hdr, secs = boot_v02_sections(b)
    else:
        sys.exit(f"{path}: not a boot or vendor_boot image (magic {b[:8]!r})")

    lines = [f"== {kind}: {path}", f"    {hdr}"]
    all_blobs = []
    dtb_seen = False
    for name, data in secs:
        blobs, note = fdt_blobs_for(data)
        gz = data[:2] == GZIP_MAGIC
        lines.append(f"    section {name:22s} bytes={len(data):8d} gzip={str(gz):5s} "
                     f"fdt_blobs={len(blobs)} {note or ''}" if blobs or len(data) else
                     f"    section {name:22s} (empty)")
        if name in ("dtb",) and blobs:
            dtb_seen = True
        all_blobs.extend(blobs)
        # preserve per-section blob list for extraction
        secs[secs.index((name, data))] = (name, data, blobs)
    if kind == "boot" and not dtb_seen:
        hint = ""
        if hdr.get("version", 0) >= 3:
            hint = " -> v3/v4 build: the DTB lives in vendor_boot; " \
                   "run: bootimg-inspect.py VENDORBOOT.img"
        elif not any(isinstance(s, tuple) and len(s) == 3 and s[2] for s in secs):
            hint = " -> no FDT found anywhere in this boot.img (kernels without " \
                   "an attached DTB are unusual for Xiaomi; double-check the file)"
        if hint:
            lines.append(f"    !!{hint}")
    return kind, secs, all_blobs, lines


def extract(a, kind, secs, blobs):
    os.makedirs(a.extract, exist_ok=True)
    for i, entry in enumerate(secs):
        name, data = entry[0], entry[1]
        open(os.path.join(a.extract, f"{kind}_{i:02d}_{name}.bin"), "wb").write(data)
        sub = entry[2] if len(entry) == 3 else []
        for j, bl in enumerate(sub):
            open(os.path.join(a.extract, f"{kind}_{i:02d}_{name}_fdt{j:02d}.fdt"),
                 "wb").write(bl)
    print(f"extracted -> {a.extract}")


# ----------------------------------------------------------------- selftest --

def _v34_boot(ks, rs, sig=0, ver=4):
    hs = 1584 if ver == 4 else 1580
    hdr = struct.pack("<8s4I16sI1536s", BOOT_MAGIC, ks, rs, 0x000C0418, hs,
                      b"\0" * 16, ver, b"\0" * 1536)
    assert len(hdr) == 1580, len(hdr)
    if ver == 4:
        hdr += struct.pack("<I", sig)
    body = b"\x01" * ks + b"\0" * ((-ks) % PAGE_34)
    body += b"\x02" * rs + b"\0" * ((-rs) % PAGE_34)
    if ver == 4:
        body += b"\x03" * sig + b"\0" * ((-sig) % PAGE_34)
    return hdr + body


def _vendor_boot_v4(n_dtb, dtb_size, vrs=64):
    ps = 4096
    fdt = struct.pack(">2I", FDT_MAGIC, dtb_size) + b"\0" * (dtb_size - 8)
    hdr = struct.pack("<8s5I2048sI16s2IQ4I", VENDOR_BOOT_MAGIC, 4, ps, 0x8000, 0x8200,
                      vrs, b"\0" * 2048, 0x8fff, b"test", 2128, n_dtb * dtb_size,
                      0x9000, 108 * n_dtb, n_dtb, 108, 0)
    assert len(hdr) == 2128, len(hdr)
    body = b"\0" * (align(2128, ps) - 2128)
    body += b"R" * vrs + b"\0" * ((-vrs) % ps)
    body += fdt * n_dtb + b"\0" * ((-n_dtb * dtb_size) % ps)
    body += b"\0" * (108 * n_dtb)
    return hdr + body


def selftest():
    # synthetic v3 & v4 boot images: header constant checks and section carving
    for ver, sig in ((3, 0), (4, 300)):
        hdr, secs = boot_v34_sections(_v34_boot(100, 200, sig, ver))
        assert hdr["version"] == ver and hdr["page_size"] == PAGE_34, hdr
        wants = {"kernel": 100, "ramdisk": 200}
        if ver == 4:
            wants["boot_signature"] = sig
        for name, data in secs:
            assert len(data) == wants[name], (name, len(data), wants[name])
        assert not any(fdt_blobs_for(d)[0] for _, d in secs)
    # synthetic vendor_boot v4 carrying two concatenated FDT blobs
    hdr, secs = vendor_boot_sections(_vendor_boot_v4(2, 64))
    assert hdr["version"] == 4 and hdr["page_size"] == 4096, hdr
    by = {name: data for name, data in secs}
    assert set(by) == {"vendor_ramdisk", "dtb", "vendor_ramdisk_table",
                       "bootconfig"}, set(by)
    assert len(by["vendor_ramdisk"]) == 64 and by["bootconfig"] == b""
    blobs = split_fdts(by["dtb"])
    assert len(blobs) == 2, len(blobs)
    assert all(x[:4] == struct.pack(">I", FDT_MAGIC) for x in blobs)
    print("selftest OK (boot v3, boot v4, vendor_boot v4 with 2 FDTs)")


# --------------------------------------------------------------------- main --

def main():
    ap = argparse.ArgumentParser(
        description="Print boot/vendor_boot layout + FDT inventory without unpacking")
    ap.add_argument("img", nargs="?", help="boot.img or vendor_boot.img")
    ap.add_argument("--extract", metavar="DIR", help="also write sections+FDTs to DIR")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return 0
    if not a.img:
        ap.error("img required (boot.img or vendor_boot.img), or --selftest")
    kind, secs, blobs, lines = report_img(a.img)
    print("\n".join(lines))
    if a.extract:
        extract(a, kind, secs, blobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
