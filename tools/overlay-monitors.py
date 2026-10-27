#!/usr/bin/env python3
"""overlay-monitors.py — show Windows monitor geometry as seen by host-overlay.py,
so the --monitor N index can be picked by eye (the enum index is NOT guaranteed to
match the Settings display number)."""
import importlib.util, sys, os
_spec = importlib.util.spec_from_file_location(
    "overlay_helpers", os.path.join(os.path.dirname(__file__), "host-overlay.py"))
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
monitor_list = _mod.monitor_list

mons = monitor_list()
if not mons:
    print("no monitors returned (non-Windows?)"); sys.exit(1)
print(f"{len(mons)} monitor(s), EnumDisplayMonitors order == --monitor N index:")
for m in mons:
    kind = "PRIMARY" if m["primary"] else "secondary"
    print(f"  --monitor {m['index']}  {kind:9s}  pos=({m['x']:+5d},{m['y']:+5d})  {m['w']}x{m['h']}")
