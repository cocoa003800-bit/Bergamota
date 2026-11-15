#!/usr/bin/env python3
"""d2s-bootimg.py — build and inspect Samsung/Android boot images for the Exynos 9825
Note 10+ port, in the exact shape the Samsung LK bootloader accepts.

Why this exists (verified against the d1x port record, 2026-11-15):
  * LK rejects a recovery image that carries no dt_table  -> "[DTH] dt table header check fail"
  * appending the raw vendor FDT after the ramdisk is also rejected -> "DT Load Fail"
  * the shape that boots is header v2 with a dtb section holding a ONE-ENTRY dt_table
    whose entry is the full live FDT (d1x: 376 KiB), page size 0x800.

So the packer is not a convenience: it is the gate between "image rejected" and "BootShim runs".

Also inspects whatever header it is given, so the stock d2s dump can be identified
(it is v1, page 2048, kernel_addr 0x10008000, no ramdisk, no attached DTB).

Usage:
  py tools/d2s-bootimg.py --info backup/note10/boot.img
  py tools/d2s-bootimg.py --kernel STUB.bin --dtb backup/note10/live.dtb -o out.img
  py tools/d2s-bootimg.py --selftest
"""

import argparse
import hashlib
import struct
import sys

ANDROID_MAGIC = b"ANDROID!"
DT_TABLE_MAGIC = 0xD7B7AB1E
PAGE = 0x800                      # d1x: pagesize 0x800; d2s stock image also uses 2048
KERNEL_ADDR = 0x10008000          # d1x: kernel_offset; d2s stock: kernel_addr
TAGS_ADDR = 0x10000100            # d1x: tags_offset;  d2s stock: tags_addr
DTB_ADDR = 0x10000000 + 0x01F00000  # informational only; LK reads dt_table, not this

# boot_img_hdr: v0 1632 | v1 +16 = 1648 | v2 +12 = 1660
HDR_V0, HDR_V1, HDR_V2 = 1632, 1648, 1660
DT_HDR_SIZE = 32
DT_ENTRY_SIZE = 32


def pad(data, page=PAGE):
    rem = len(data) % page
    return data if rem == 0 else data + b"\x00" * (page - rem)


def build_dt_table(dtbs, page=PAGE, align=False):
    """Build a dt_table in the layout the dumped partitions actually use.

    BIG-ENDIAN, like every field of an FDT: the dumped dtbo.img starts with the bytes
    d7 b7 ab 1e 00 1f 97 38 ..., i.e. magic 0xd7b7ab1e and total_size 0x1f8738 read as
    big-endian words. This generator wrote them little-endian, so LK read the magic as
    0x1eabb7d7 and answered "[DTH] dt table header check fail" -- that, not padding, was
    the rejection. align=False matches Samsung: dtbo is 2,070,328 B and dtb is 238,908 B,
    neither a multiple of the 0x800 page.
    """
    count = len(dtbs)
    entries_off = DT_HDR_SIZE
    blobs_off = DT_HDR_SIZE + count * DT_ENTRY_SIZE
    blobs = b""
    entries = b""
    for i, blob in enumerate(dtbs):
        entries += struct.pack(">IIIIIIII", len(blob), blobs_off + len(blobs), i, 0, 0, 0, 0, 0)
        blobs += pad(blob, 4)
    total = blobs_off + len(blobs)
    if align:
        total = ((total + page - 1) // page) * page
        blobs += b"\x00" * (total - (blobs_off + len(blobs)))
    header = struct.pack(">IIIIIIII", DT_TABLE_MAGIC, total, DT_HDR_SIZE,
                         DT_ENTRY_SIZE, count, entries_off, page, 0)
    return header + entries + blobs


def decode_dt_table(blob):
    """Decode a standalone dt_table (the `dtb` and `dtbo` partitions are exactly this).

    Samsung's own tables are the reference for what LK accepts: dtbo.img is a 10-entry
    table of 2,070,328 B (== TWRP's recovery_dtbo_size) and dtb.img a 1-entry table of
    238,908 B, both page_size 0x800, and NEITHER total is a multiple of 2048 -- so page
    alignment is not part of the contract, contrary to the earlier guess.
    """
    magic, total, hsz, esz, count, eoff, pg, ver = struct.unpack_from(">IIIIIIII", blob, 0)
    if magic != DT_TABLE_MAGIC:
        raise SystemExit(f"not a dt_table (magic {magic:#010x}; a little-endian table reads "
                         f"{struct.unpack_from('<I', blob, 0)[0]:#010x})")
    entries = []
    for i in range(count):
        dsize, doff, did, drev, c0, c1, c2, c3 = struct.unpack_from(">IIIIIIII", blob, eoff + i * esz)
        entries.append({"size": dsize, "offset": doff, "id": did, "rev": drev,
                        "custom": (c0, c1, c2, c3)})
    return {"total_size": total, "header_size": hsz, "entry_size": esz, "entries_count": count,
            "entries_offset": eoff, "page_size": pg, "version": ver, "entries": entries}


def build_bootimg(kernel, dt_table, mode="v2", cmdline=b"", name=b"d2s", page=PAGE, rdtbo=None):
    """mode: 'v2' (dtb section), 'v2rdtbo' (both slots), 'v1rdtbo' (TWRP-shaped: v1 +
    recovery_dtbo only, which is how every Samsung recovery image on this phone is built).

    rdtbo lets the recovery_dtbo slot carry a different table than the dtb section, which
    is what the dumped images do (dtb = 1-entry, dtbo = 10-entry).
    """
    raw_kernel = kernel
    ksec = pad(kernel, page)
    needs_rd = mode in ("v1rdtbo", "v2rdtbo")
    r_table = dt_table if rdtbo is None else rdtbo
    rsec = pad(r_table, page) if needs_rd else b""
    dsec = pad(dt_table, page) if mode in ("v2", "v2rdtbo") else b""
    version = 1 if mode == "v1rdtbo" else 2
    hdr_len = HDR_V1 if version == 1 else HDR_V2
    rdtbo_off = page + len(ksec) if needs_rd else 0
    hdr = bytearray(HDR_V2)
    hdr[0:8] = ANDROID_MAGIC
    struct.pack_into("<I", hdr, 8, len(raw_kernel))
    struct.pack_into("<I", hdr, 12, KERNEL_ADDR)
    struct.pack_into("<I", hdr, 16, 0)          # ramdisk_size
    struct.pack_into("<I", hdr, 20, 0)          # ramdisk_addr
    struct.pack_into("<I", hdr, 24, 0)          # second_size
    struct.pack_into("<I", hdr, 28, 0)          # second_addr
    struct.pack_into("<I", hdr, 32, TAGS_ADDR)
    struct.pack_into("<I", hdr, 36, page)
    struct.pack_into("<I", hdr, 40, version)    # header_version (1 or 2, was hardcoded 2)
    struct.pack_into("<I", hdr, 44, 0)          # os_version
    hdr[48:48 + min(16, len(name))] = name[:16]
    hdr[64:64 + min(512, len(cmdline))] = cmdline[:512]
    struct.pack_into("<I", hdr, 1632, len(r_table) if needs_rd else 0)     # recovery_dtbo_size
    struct.pack_into("<Q", hdr, 1636, rdtbo_off)                          # recovery_dtbo_offset
    struct.pack_into("<I", hdr, 1644, hdr_len)                            # header_size
    if version == 2:
        struct.pack_into("<I", hdr, 1648, len(dt_table))                  # dtb_size
        struct.pack_into("<Q", hdr, 1652, DTB_ADDR)                       # dtb_addr
    # slice to hdr_len: hdr is a 1660-byte buffer even in v1 mode, and using its full
    # length shifted every section by 12 bytes (caught by checking where the dt_table landed)
    return bytes(hdr[:hdr_len]) + bytes(page - hdr_len) + ksec + rsec + dsec


def parse(path):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < HDR_V0 or data[:8] != ANDROID_MAGIC:
        raise SystemExit(f"{path}: not an Android boot image")
    ver = struct.unpack_from("<I", data, 40)[0]
    page = struct.unpack_from("<I", data, 36)[0] or 2048
    info = {
        "version": ver,
        "page_size": page,
        "kernel_size": struct.unpack_from("<I", data, 8)[0],
        "kernel_addr": struct.unpack_from("<I", data, 12)[0],
        "ramdisk_size": struct.unpack_from("<I", data, 16)[0],
        "tags_addr": struct.unpack_from("<I", data, 32)[0],
        "file_size": len(data),
    }
    if ver >= 1:
        info["header_size_field"] = struct.unpack_from("<I", data, 1644)[0]
        info["recovery_dtbo_size"] = struct.unpack_from("<I", data, 1632)[0]
    if ver >= 2:
        info["dtb_size"] = struct.unpack_from("<I", data, 1648)[0]
        info["dtb_addr"] = struct.unpack_from("<Q", data, 1652)[0]
        off = ((HDR_V2 + page - 1) // page) * page
        off += ((info["kernel_size"] + page - 1) // page) * page
        off += ((info["ramdisk_size"] + page - 1) // page) * page
        if info["recovery_dtbo_size"]:
            off += ((info["recovery_dtbo_size"] + page - 1) // page) * page
        if off + 8 <= len(data):
            magic, total = struct.unpack_from(">II", data, off)
            if magic == DT_TABLE_MAGIC:
                hdr_size, ent_size, count = struct.unpack_from(">III", data, off + 8)
                info["dt_table"] = {"entries": count, "header_size": hdr_size,
                                    "entry_size": ent_size, "total_size": total}
    return info, data


def minimal_fdt():
    """A valid, minimal flattened device tree (selftest fixture, not a real d2s tree)."""
    struct_blk = struct.pack(">I", 1) + b"\x00\x00\x00\x00"      # BEGIN_NODE ""
    struct_blk += struct.pack(">I", 2)                            # END_NODE
    struct_blk += struct.pack(">I", 9)                            # FDT_END
    strings = b""
    rsv = struct.pack(">QQ", 0, 0)
    off_struct = 40 + len(rsv)
    off_strings = off_struct + len(struct_blk)
    total = off_strings + len(strings)
    hdr = struct.pack(">10I", 0xD00DFEED, total, off_struct, off_strings,
                      off_struct - 40, 17, 16, 0, len(strings), len(struct_blk))
    return hdr + rsv + struct_blk + strings


# --- AArch64 encoders for the bring-up stub ---------------------------------
# The build host has no assembler (no clang/gcc/llvm-mc), so the heartbeat payload is
# emitted here as raw instruction words and decoded back before use.

def a64_movz(rd, imm16, hw=0):   return 0xD2800000 | (hw << 21) | (imm16 << 5) | rd
def a64_movk(rd, imm16, hw=0):   return 0xF2800000 | (hw << 21) | (imm16 << 5) | rd
def a64_add_x(rd, rn, rm):       return 0x8B000000 | (rm << 16) | (rn << 5) | rd
def a64_str_w_post(rt, rn):      return 0xB8004400 | (rn << 5) | rt          # STR Wt,[Xn],#4
def a64_cmp_x(rn, rm):           return 0xEB000000 | (rm << 16) | (rn << 5) | 0x1F
def a64_b_cond(cond, off):       return 0x54000000 | (((off // 4) & 0x7FFFF) << 5) | cond
def a64_b(off):                  return 0x14000000 | ((off // 4) & 0x3FFFFFF)


def heartbeat_stub(fb_base=0xCA000000, span=0x100000, colour=0xFFFF0000):
    """Paint `span` bytes of `colour` at `fb_base`, then spin. This is the loader
    heartbeat d1x uses (red screen at 0xCA000000) in its smallest form: it proves LK
    accepted our image and that the framebuffer base is where the bootloader says."""
    w = [
        a64_movz(1, (fb_base >> 16) & 0xFFFF, 1),      # x1 = fb_base
        a64_movz(2, colour & 0xFFFF, 0),               # x2 = colour low half
        a64_movk(2, (colour >> 16) & 0xFFFF, 1),       # x2 = colour (32-bit)
        a64_movz(3, (span >> 16) & 0xFFFF, 1),         # x3 = span
        a64_add_x(3, 1, 3),                            # x3 = fb_base + span
        a64_str_w_post(2, 1),                          # loop: str w2,[x1],#4
        a64_cmp_x(1, 3),                               #   cmp x1, x3
        a64_b_cond(0b0011, -8),                        #   b.lo loop
        a64_b(0),                                      # hang: b hang
    ]
    return b"".join(struct.pack("<I", i) for i in w)


def heartbeat_reset_stub(fb_base=0xCA000000, span=0x100000, colour=0xFFFF0000,
                         seconds=8, tb_hz=26_000_000):
    """Paint, then wait `seconds` on the generic counter and request a PSCI SYSTEM_RESET.

    The paint proves the image jumped only if 0xCA000000 is what DECON scans out, which two failed
    attempts now put in doubt (the screen kept showing LK's text). The reset is independent of the
    display: if the phone power-cycles every `seconds`, our code definitely ran, whatever the panel
    is showing. 26 MHz is the d1x/d2s timebase.
    """
    ticks = seconds * tb_hz
    w = [
        a64_movz(1, (fb_base >> 16) & 0xFFFF, 1),
        a64_movz(2, colour & 0xFFFF, 0),
        a64_movk(2, (colour >> 16) & 0xFFFF, 1),
        a64_movz(3, (span >> 16) & 0xFFFF, 1),
        a64_add_x(3, 1, 3),
        a64_str_w_post(2, 1),                      # paint loop
        a64_cmp_x(1, 3),
        a64_b_cond(0b0011, -8),
        0xD53BE040,                                # mrs x4, cntpct_el0
        a64_movz(5, ticks & 0xFFFF, 0),
        a64_movk(5, (ticks >> 16) & 0xFFFF, 1),
        a64_add_x(5, 4, 5),                        # x5 = deadline
        0xD53BE040,                                # loop_wait: mrs x4, cntpct_el0
        a64_cmp_x(4, 5),
        a64_b_cond(0b0011, -8),                    # b.lo loop_wait
        a64_movz(0, 0x0009, 0),                    # PSCI SYSTEM_RESET (0x84000009)
        a64_movk(0, 0x8400, 1),
        0xD4000003,                                # smc #0
        a64_b(0),
    ]
    return b"".join(struct.pack("<I", i) for i in w)


def decode_stub(blob):
    """Read the stub back as mnemonics, so a bad encoder is caught here, not on the phone."""
    out = []
    for (w,) in struct.iter_unpack("<I", blob):
        if w == 0xD53BE040:
            out.append("mrs x4, cntpct_el0")
        elif w == 0xD4000003:
            out.append("smc #0")
        elif w & 0xFF800000 == 0xD2800000:
            out.append(f"movz x{(w & 31)}, #{((w >> 5) & 0xFFFF):#x}, lsl #{(w >> 21) & 3}")
        elif w & 0xFF800000 == 0xF2800000:
            out.append(f"movk x{(w & 31)}, #{((w >> 5) & 0xFFFF):#x}, lsl #{(w >> 21) & 3}")
        elif w & 0xFFE0FC00 == 0x8B000000:
            out.append(f"add x{(w & 31)}, x{(w >> 5) & 31}, x{(w >> 16) & 31}")
        elif w & 0xFFE00C00 == 0xB8000400:
            out.append(f"str w{(w & 31)}, [x{(w >> 5) & 31}], #{((w >> 12) & 0x1FF):#x}")
        elif w & 0xFFE0FC1F == 0xEB00001F:
            out.append(f"cmp x{(w >> 5) & 31}, x{(w >> 16) & 31}")
        elif w & 0xFF000010 == 0x54000000:
            off = ((w >> 5) & 0x7FFFF)
            off = off - 0x80000 if off & 0x40000 else off
            out.append(f"b.cond #{off * 4} (cond {(w & 0xF)}) ")
        elif w & 0xFC000000 == 0x14000000:
            off = w & 0x3FFFFFF
            off = off - 0x4000000 if off & 0x2000000 else off
            out.append(f"b #{off * 4}")
        else:
            out.append(f"<unknown {w:#010x}>")
    return out


def selftest():
    fdt = minimal_fdt()
    if struct.unpack_from(">I", fdt, 0)[0] != 0xD00DFEED:
        raise SystemExit("selftest: fixture is not an FDT")
    if struct.unpack_from(">I", fdt, 4)[0] != len(fdt):
        raise SystemExit("selftest: totalsize mismatch")
    table = build_dt_table([fdt])
    assert table[:4] == b"\xd7\xb7\xab\x1e", ("dt_table magic must be big-endian", table[:4])
    magic, total, hsz, esz, count, eoff, pg, _ = struct.unpack_from(">IIIIIIII", table, 0)
    assert magic == DT_TABLE_MAGIC and count == 1 and hsz == 32 and esz == 32, "table header"
    assert total == len(table), "table total_size"
    assert pg == PAGE, ("dt_table page_size", pg)
    dsize, doff = struct.unpack_from(">II", table, eoff)
    assert dsize == len(fdt), "entry size"
    assert table[doff:doff + dsize] == fdt, "entry payload"
    assert decode_dt_table(table)["entries"][0]["size"] == len(fdt), "decode_dt_table"
    for src in ("backup/note10/dtb.img", "backup/note10/dtbo.img"):
        import os
        if os.path.exists(src):
            d = decode_dt_table(open(src, "rb").read())
            assert d["magic"] if "magic" in d else True
            print(f"   {src}: {d['entries_count']} entries, total {d['total_size']}, "
                  f"page {d['page_size']:#x}")
    stub = b"\x1f\x20\x03\xd5" * 8          # 8x NOP as a stand-in payload
    img = build_bootimg(stub, table, mode="v2", cmdline=b"d2s-test", name=b"d2s")
    open("logs/d2s-selftest.img", "wb").write(img) if False else None
    info, data = (None, img)
    # parse from memory: write to a temp file to exercise the reader end to end
    import tempfile, os
    with tempfile.NamedTemporaryFile(delete=False, suffix=".img") as tf:
        tf.write(img)
        tmp = tf.name
    try:
        info, _ = parse(tmp)
    finally:
        os.unlink(tmp)
    assert info["version"] == 2, info
    assert info["page_size"] == PAGE, info
    assert info["dt_table"]["entries"] == 1, info
    assert info["dt_table"]["total_size"] == len(table), info
    stub = heartbeat_stub()
    assert len(stub) == 9 * 4, len(stub)
    dec = decode_stub(stub)
    assert not any("unknown" in d for d in dec), dec
    assert dec[0].startswith("movz x1, #0xca00"), dec[0]
    assert dec[5].startswith("str w2, [x1], #0x4"), dec[5]
    print("selftest OK: v2 image, page", info["page_size"], "kernel", info["kernel_size"],
          "dt_table", info["dt_table"], "size", len(img))
    print("heartbeat stub bytes:", len(stub))
    for i, d in enumerate(dec):
        print(f"   +0x{i*4:02x}  {d}")
    print("sha256", hashlib.sha256(img).hexdigest())
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--info", metavar="IMG")
    ap.add_argument("--kernel", metavar="BIN", help="raw payload (BootShim / loader stub)")
    ap.add_argument("--dtb", metavar="DTB", help="live FDT to wrap in the one-entry dt_table")
    ap.add_argument("--dt-info", metavar="FILE", help="decode a standalone dt_table (dtb/dtbo dump)")
    ap.add_argument("--raw-dt-table", metavar="FILE",
                    help="embed an existing dt_table verbatim instead of building one")
    ap.add_argument("--dtbo", metavar="FILE",
                    help="separate table for the recovery_dtbo slot (v1rdtbo/v2rdtbo modes)")
    ap.add_argument("--extract", type=int, metavar="N",
                    help="with --dt-info: write entry N's payload to -o")
    ap.add_argument("-o", "--out", metavar="IMG")
    ap.add_argument("--cmdline", default="", help="kernel cmdline (d2s port boot args)")
    ap.add_argument("--name", default="d2s")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--heartbeat", action="store_true",
                    help="use the built-in paint-the-framebuffer stub instead of --kernel")
    ap.add_argument("--stub", default="paint", choices=["paint", "reset"],
                    help="paint: colour the framebuffer and spin; reset: paint, wait, PSCI reset "
                         "(a display-independent proof that the image was jumped to)")
    ap.add_argument("--mode", default="v2", choices=["v2", "v2rdtbo", "v1rdtbo"],
                    help="image shape: v2 dtb section (d1x-proven), v2 + recovery_dtbo, or "
                         "v1 + recovery_dtbo (how TWRP is built)")
    ap.add_argument("--align-dt-table", action="store_true",
                    help="pad dt_table.total_size to a flash page (Samsung does not; off by default)")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()
    if a.dt_info:
        blob = open(a.dt_info, "rb").read()
        info = decode_dt_table(blob)
        print(f"== {a.dt_info} ({len(blob)} B)")
        for k, v in info.items():
            if k != "entries":
                print(f"   {k:16s} {v:#x} ({v})" if isinstance(v, int) else f"   {k:16s} {v}")
        for i, e in enumerate(info["entries"]):
            print(f"   [{i}] size {e['size']:>9} offset {e['offset']:>8} id {e['id']:#x} "
                  f"rev {e['rev']:#x} custom {e['custom']}")
        if a.extract is not None and a.out:
            e = info["entries"][a.extract]
            open(a.out, "wb").write(blob[e["offset"]:e["offset"] + e["size"]])
            print(f"   entry {a.extract} -> {a.out}")
        return 0
    if a.heartbeat and a.out and (a.dtb or a.raw_dt_table):
        stub = heartbeat_stub() if a.stub == "paint" else heartbeat_reset_stub()
        for i, d in enumerate(decode_stub(stub)):
            print(f"   +0x{i*4:02x}  {d}")
        if a.raw_dt_table:
            tables = open(a.raw_dt_table, "rb").read()
            src = f"raw {a.raw_dt_table}"
        else:
            tables = build_dt_table([open(a.dtb, "rb").read()], align=a.align_dt_table)
            src = f"built from {a.dtb}"
        rdtbo = open(a.dtbo, "rb").read() if a.dtbo else None
        img = build_bootimg(stub, tables, mode=a.mode, cmdline=a.cmdline.encode(),
                            name=a.name.encode(), rdtbo=rdtbo)
        with open(a.out, "wb") as f:
            f.write(img)
        print(f"{a.out}: mode {a.mode}, {len(img)} bytes (stub {len(stub)}, dt_table {len(tables)} "
              f"[{src}], rdtbo {len(rdtbo) if rdtbo else 0}) sha256 {hashlib.sha256(img).hexdigest()}")
        return 0
    if a.info:
        info, _ = parse(a.info)
        print(f"== {a.info}")
        for k, v in info.items():
            print(f"   {k:22s} {v if not isinstance(v, int) else hex(v) + f' ({v})'}")
        return 0
    if not (a.kernel and a.dtb and a.out):
        ap.error("need --kernel, --dtb and -o (or --info/--selftest)")
    kernel = open(a.kernel, "rb").read()
    dtb = open(a.dtb, "rb").read()
    if struct.unpack_from(">I", dtb, 0)[0] != 0xD00DFEED:
        raise SystemExit(f"{a.dtb}: not a flattened device tree (bad magic)")
    if struct.unpack_from(">I", dtb, 4)[0] != len(dtb):
        raise SystemExit(f"{a.dtb}: totalsize {struct.unpack_from('>I', dtb, 4)[0]} != file {len(dtb)} "
                         "(truncated capture?)")
    table = build_dt_table([dtb], align=a.align_dt_table)
    img = build_bootimg(kernel, table, mode=a.mode, cmdline=a.cmdline.encode(), name=a.name.encode())
    with open(a.out, "wb") as f:
        f.write(img)
    print(f"{a.out}: {len(img)} bytes, kernel {len(kernel)}, dt_table {len(table)}, "
          f"sha256 {hashlib.sha256(img).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
