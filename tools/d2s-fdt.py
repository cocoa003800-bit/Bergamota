#!/usr/bin/env python3
"""d2s-fdt.py — read the Note 10+'s live device tree without libfdt/dtc.

The build host has no dtc, no compiler and no libfdt, but the port needs the real
hardware numbers from the phone rather than guesses: GIC frame addresses, the serial
port, UFS controller, the framebuffer/decon path, reserved-memory carve-outs and the
memory map. `live.dtb` (390,213 B, pulled from /sys/firmware/fdt on d2s while TWRP was
running) is a normal FDT v17, so a ~150-line reader is enough.

Usage:
  py tools/d2s-fdt.py backup/note10/live.dtb --summary
  py tools/d2s-fdt.py backup/note10/live.dtb --node /reserved-memory
  py tools/d2s-fdt.py backup/note10/live.dtb --grep ufs
  py tools/d2s-fdt.py backup/note10/live.dtb --path /soc/ufs@13d60000
"""

import argparse
import struct
import sys

FDT_MAGIC = 0xD00DFEED
BEGIN_NODE, END_NODE, PROP, NOP, END = 1, 2, 3, 4, 9


class Node:
    __slots__ = ("name", "props", "children")

    def __init__(self, name):
        self.name = name
        self.props = {}
        self.children = []

    def walk(self, prefix=""):
        base = prefix.rstrip("/")
        path = base + "/" + self.name if self.name else (base or "/")
        yield path, self
        for c in self.children:
            yield from c.walk(path)

    def find(self, path):
        for p, n in self.walk():
            if p == path or p.rstrip("/") == path.rstrip("/"):
                return n
        return None


def parse(path):
    data = open(path, "rb").read()
    magic, total, off_struct, off_strings, off_rsv, ver, last_ver, _, sz_strings, sz_struct = \
        struct.unpack_from(">10I", data, 0)
    if magic != FDT_MAGIC:
        raise SystemExit(f"{path}: not an FDT (magic {magic:#010x})")
    if total != len(data):
        print(f"warning: totalsize {total} != file {len(data)}", file=sys.stderr)

    reserved = []
    off = off_rsv
    while off + 16 <= len(data):
        addr, size = struct.unpack_from(">QQ", data, off)
        if addr == 0 and size == 0:
            break
        reserved.append((addr, size))
        off += 16

    strings = data[off_strings:off_strings + sz_strings]
    pos = off_struct
    end = off_struct + sz_struct
    root = Node("")
    stack = [root]
    first = True                    # the first BEGIN_NODE IS the root, not a child of it
    while pos < end:
        token, = struct.unpack_from(">I", data, pos)
        pos += 4
        if token == BEGIN_NODE:
            nul = data.index(b"\x00", pos)
            name = data[pos:nul].decode("ascii", "replace")
            pos = (nul + 4) & ~3
            if first:
                root.name = name
                stack = [root]
                first = False
                continue
            node = Node(name)
            stack[-1].children.append(node)
            stack.append(node)
        elif token == END_NODE:
            if len(stack) > 1:
                stack.pop()
        elif token == PROP:
            plen, nameoff = struct.unpack_from(">II", data, pos)
            pos += 8
            nend = strings.index(b"\x00", nameoff)
            key = strings[nameoff:nend].decode("ascii", "replace")
            stack[-1].props[key] = data[pos:pos + plen]
            pos = (pos + plen + 3) & ~3
        elif token == NOP:
            continue
        elif token == END:
            break
        else:
            raise SystemExit(f"bad FDT token {token:#x} at {pos - 4:#x}")
    return root, reserved, dict(version=ver, last_comp_version=last_ver,
                                off_struct=off_struct, off_strings=off_strings,
                                size_strings=sz_strings, size_struct=sz_struct)


def s(node, key):
    v = node.props.get(key)
    if v is None:
        return None
    return v.rstrip(b"\x00").decode("ascii", "replace")


def u32s(node, key):
    v = node.props.get(key)
    if v is None:
        return []
    return list(struct.unpack_from(f">{len(v) // 4}I", v))


def cells(node, key, addr_cells=2, size_cells=1):
    """Decode a reg property into (addr, size) pairs."""
    v = node.props.get(key)
    if v is None:
        return []
    w = addr_cells + size_cells
    out = []
    for i in range(0, len(v) // 4 // w):
        f = struct.unpack_from(f">{w}I", v, i * w * 4)
        a = 0
        for c in f[:addr_cells]:
            a = (a << 32) | c
        sz = 0
        for c in f[addr_cells:]:
            sz = (sz << 32) | c
        out.append((a, sz))
    return out


def truthy(node, key):
    return key in node.props


def addr_cells_of(node):
    """#address-cells/#size-cells of a bus node, defaulting like the DT spec."""
    return (u32s(node, "#address-cells") or [2])[0], (u32s(node, "#size-cells") or [1])[0]


def regs_of(root, node):
    """reg of a node, using its parent's cell counts."""
    path = None
    for p, n in root.walk():
        if n is node:
            path = p
            break
    if not path:
        return cells(node, "reg")
    parent_path = path.rsplit("/", 1)[0] or "/"
    parent = root.find(parent_path) or root
    ac, sc = addr_cells_of(parent)
    return cells(node, "reg", ac, sc)


def compatible(node):
    return s(node, "compatible") or ""


def summary(root, reserved):
    print(f"model: {s(root, 'model')}")
    print(f"compatible: {compatible(root)}")
    print(f"interrupt-parent: {s(root, 'interrupt-parent')}")
    mem = root.find("/memory") or next((n for p, n in root.walk() if p.startswith("/memory@")), None)
    if mem is not None:
        for a, sz in cells(mem, "reg"):
            print(f"memory: {a:#x}..{a + sz:#x}  ({sz / 2**20:.0f} MiB)")
    chosen = root.find("/chosen")
    if chosen is not None:
        for k in ("bootargs", "stdout-path", "linux,initrd-start"):
            v = s(chosen, k)
            if v:
                print(f"chosen.{k}: {v}")
    cpus = root.find("/cpus")
    if cpus is not None:
        ids = []
        for c in cpus.children:
            reg = u32s(c, "reg")
            ids.append((s(c, "device_type") or c.name, reg[0] if reg else None))
        print("cpus: " + ", ".join(f"{n}[mpidr {r}]" for n, r in ids))
        for k in ("enable-method", "compatible"):
            v = s(cpus, k)
            if v:
                print(f"cpus.{k}: {v}")
    print(f"reserved-memory: {len(reserved)} entries")
    for a, sz in reserved:
        print(f"   {a:#012x}  {sz / 2**20:8.1f} MiB")
    rn = root.find("/reserved-memory")
    if rn is not None:
        for c in rn.children:
            for a, sz in regs_of(root, c):
                print(f"   nm: {c.name:34s} {a:#012x} {sz / 2**20:8.2f} MiB {s(c, 'compatible') or ''}")


def grep(root, pattern):
    pat = pattern.lower()
    hits = 0
    for path, node in root.walk():
        if pat in path.lower() or pat in compatible(node).lower():
            print(f"{path}   compatible={compatible(node)!r}")
            hits += 1
            continue
        for k, v in node.props.items():
            if pat in k.lower():
                print(f"{path}   {k}={v[:48].hex()}")
                hits += 1
    print(f"-- {hits} hits for {pattern!r}")


def dump(root, path, max_props=40):
    node = root.find(path)
    if node is None:
        raise SystemExit(f"no such node: {path}")
    print(f"{path}")
    for k, v in list(node.props.items())[:max_props]:
        if k == "compatible":
            print(f"  {k:24s} {v.rstrip(b'\\x00').decode('ascii', 'replace')}")
        elif k in ("reg", "interrupts", "clocks", "ranges"):
            print(f"  {k:24s} {[hex(x) for x in u32s(node, k)]}")
        else:
            txt = v.rstrip(b"\x00")
            if txt and all(32 <= b < 127 for b in txt) and len(txt) < 64:
                print(f"  {k:24s} {txt.decode()!r}")
            else:
                print(f"  {k:24s} {v.hex()}")
    for c in node.children:
        print(f"  + {c.name}")


def to_dts(root, indent="\t"):
    """Render the tree as dts source (the host has no dtc to do it).

    Output goes to the git-ignored `dtb/` area, not into the repo: it is dump-derived.
    """
    lines = ["/dts-v1/;", ""]

    def emit(node, depth, label=None):
        pad = indent * depth
        name = node.name or "/"
        lines.append(f"{pad}{name} {{")
        body = indent * (depth + 1)
        for k, v in node.props.items():
            txt = v.rstrip(b"\x00")
            # A dt string property is NUL-terminated; a 4-byte cell that happens to be mostly
            # NUL bytes (reg = <0x48>) is not, which is how the two are told apart here.
            printable = (txt and v.endswith(b"\x00")
                         and all(32 <= b < 127 or b in (0, 9, 10) for b in txt))
            if printable:
                parts = [p.decode() for p in txt.split(b"\x00")]
                val = ", ".join('"%s"' % p for p in parts)
            elif v and len(v) % 4 == 0:
                val = "<" + " ".join(f"0x{x:x}" for x in struct.unpack(f">{len(v) // 4}I", v)) + ">"
            elif v:
                val = "/bits/ 8 <" + " ".join(f"0x{b:02x}" for b in v) + ">"
            else:
                val = ""
            lines.append(f"{body}{k} = {val};" if val else f"{body}{k};")
        for c in node.children:
            emit(c, depth + 1)
        lines.append(f"{pad}}};")

    emit(root, 0)
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dtb")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--node", metavar="PATH")
    ap.add_argument("--path", metavar="PATH", help="alias of --node")
    ap.add_argument("--grep", metavar="PATTERN")
    ap.add_argument("--stats", action="store_true", help="header/structure sizes")
    ap.add_argument("--dts", metavar="OUT", help="write the tree as dts source (keep it out of git)")
    a = ap.parse_args(argv)

    root, reserved, hdr = parse(a.dtb)
    if a.stats:
        nodes = sum(1 for _ in root.walk())
        print(hdr)
        print(f"nodes: {nodes}")
    if a.summary:
        summary(root, reserved)
    if a.node or a.path:
        dump(root, a.node or a.path)
    if a.grep:
        grep(root, a.grep)
    if a.dts:
        src = to_dts(root)
        with open(a.dts, "w", encoding="utf-8") as f:
            f.write(src)
        print(f"wrote {a.dts}: {len(src)} chars, {src.count('{')} nodes")
    if not (a.summary or a.node or a.path or a.grep or a.stats):
        summary(root, reserved)
    return 0


if __name__ == "__main__":
    sys.exit(main())
