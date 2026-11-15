#!/usr/bin/env python3
"""List include directories that .dec files reference but that are absent.

EDK2's build stops at the first `File/directory not found in workspace`, which on a
partially populated Mu-Silicium tree means one missing submodule at a time. This reports
them all at once so they can be fetched in one pass.

    python3 tools/find-missing-dec-includes.py research/mu-silicium
"""
import glob
import os
import sys

ROOTS = [
    "Mu_Basecore", "Common/Mu", "Common/Mu_OEM_Sample", "Silicon/Samsung",
    "Silicon/Silicium", "Silicium-ACPI", "Platforms/Samsung",
]

workspace = sys.argv[1] if len(sys.argv) > 1 else "."
os.chdir(workspace)

missing = []
for root in ROOTS:
    for dec in glob.glob(os.path.join(root, "**", "*.dec"), recursive=True):
        base = os.path.dirname(dec)
        in_includes = False
        with open(dec, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                s = line.strip()
                if s.startswith("["):
                    in_includes = "Includes" in s
                    continue
                if in_includes and s and not s.startswith("#"):
                    rel = s.replace(chr(92), "/")
                    if not os.path.isdir(os.path.join(base, rel)):
                        missing.append((dec, rel))

for dec, rel in missing:
    print(f"{dec} -> {rel}")
print(f"total missing: {len(missing)}")
