#!/usr/bin/env python3
"""host-overlay.py — secondary-monitor instruction overlay for the garnet bring-up.

The automation (agent-side scripts) drives everything it can from adb/fastboot, but
some steps are physically human: button combos, cable reseats, entering Mi Unlock.
At those timing points the automation sends a text line over UDP to this tool and it
shows fullscreen on the user's secondary monitor with large letters.

Usage
  py tools/host-overlay.py                      # monitor 1 (primary), UDP :5077
  py tools/host-overlay.py --monitor 2          # first secondary monitor
  py tools/host-overlay.py --alpha 0.85         # 0=passthrough transparent, 1=solid
  py tools/host-overlay.py --text "READY"       # start showing something immediately
  echo msg | py tools/host-overlay.py --once    # send one message and exit (sender side)

UDP protocol (see tools/overlay-send.py): a single UTF-8 line (bounded 1000 bytes)
or SENDTIME: seconds to set a countdown ring text overlay. When nothing arrives
for OVERLAY.TTL seconds, the display fades to idle text so a stale instruction
cannot linger on screen after the state changed.

Runme from the desktop taskbar, not from a service context: tkinter needs a desktop.
"""
import argparse
import socket
import struct
import sys
import threading
import time

DEFAULT_PORT = 5077
DEFAULT_ALPHA = 0.88
DEFAULT_TTL = 30          # overlay drops to idle text after this many seconds
LINE_OK = "λ overlay OK"


# ------------------------------------------------------------------ monitors --
def monitor_list():
    """Windows virtual-screen coordinates per monitor, 0=primary. Win32 via ctypes
    so we stay stdlib-only. On None (non-Windows) we degrade to a single fullscreen
    window and NOTE it."""
    try:
        import ctypes
        import ctypes.wintypes as wt
    except ImportError:
        return None
    user32 = ctypes.windll.user32
    out = []

    def _cb(hmon, hdc, rect, data):
        r = rect.contents
        out.append({"index": len(out),
                    "x": r.left, "y": r.top, "w": r.right - r.left,
                    "h": r.bottom - r.top,
                    "primary": bool(user32.GetMonitorInfoA and 0)})
        # way to distinguish the primary: its rect contains (0,0)
        out[-1]["primary"] = (r.left == 0 and r.top == 0)
        return 1

    cb = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                            ctypes.POINTER(wt.RECT), ctypes.c_void_p)
    cb2 = cb(_cb)
    if not user32.EnumDisplayMonitors(0, None, cb2, 0):
        return None
    return out


class Overlay:
    def __init__(self, monitor: int, alpha: float, port: int, ttl: int,
                 start_text: str, idle_text: str):
        import tkinter as tk
        self.tk = tk
        self.ttl = ttl
        self.idle = idle_text

        self.root = tk.Tk()
        self.root.title("garnet overlay")
        self.root.configure(bg="black")
        self.root.attributes("-topmost", True)
        self.root.attributes("-fullscreen", True)
        try:
            self.root.attributes("-alpha", alpha)
        except tk.TclError:
            pass
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)
        self.root.bind("<Escape>", lambda e: self.root.destroy())

        mons = monitor_list()
        if mons and 0 <= monitor < len(mons):
            m = mons[monitor]
            self.root.geometry(f"{m['w']}x{m['h']}+{m['x']}+{m['y']}")
        elif mons:
            print(f"NOTE: monitor {monitor} not found "
                  f"({len(mons)} monitors present); using the primary", file=sys.stderr)
        # else: leave tkinter to pick (covers the primary on non-Windows)

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=0)

        self.gold = 10**6  # last wall time a message was accepted
        self.show = None
        self.step_label = tk.Label(self.root, text=start_text or idle_text,
                                   fg="#f2f2f2", bg="black",
                                   font=("Segoe UI", 34), wraplength=1800,
                                   justify="center")
        self.step_label.grid(row=0, column=0, sticky="nsew", padx=80, pady=60)
        self.state_label = tk.Label(self.root, text="garnet overlay · UDP ← localhost:%d"
                                    " · Esc closes" % port,
                                    fg="#5a5a5a", bg="black", font=("Segoe UI", 13))
        self.state_label.grid(row=1, column=0, sticky="s", pady=18)

        threading.Thread(target=self.serve, args=(port,), daemon=True).start()
        threading.Thread(target=self.tick, args=(), daemon=True).start()
        self.root.mainloop()

    # ------------------------------------------------------------------ sched --
    def tick(self):
        """Low-cost TTL decay check; label writes hop back to Tk via after()."""
        while True:
            import tkinter as tk
            time.sleep(1)
            fresh = (time.time() - self.gold) <= self.ttl
            self.root.after(0, self._decay if not fresh
                            else (lambda: None))

    def _decay(self):
        if self.show and (time.time() - self.gold) > self.ttl:
            self._set(self.idle)
            self.show = None

    def _set(self, text: str):
        self.step_label.configure(text=text)

    # ------------------------------------------------------------------- net --
    def serve(self, port):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", port))
        while True:
            data, _ = s.recvfrom(1100)
            try:
                msg = data.decode("utf-8").strip()[:1000]
            except UnicodeDecodeError:
                continue
            if not msg:
                continue
            self.gold = time.time()
            if msg.startswith("TICK:"):
                # TICK: [seconds] TEXT — a countdown hint that re-renders per second
                try:
                    secs, text = msg[5:].split(" ", 1)
                    self._countdown(float(secs), text)
                except ValueError:
                    continue
                continue
            self._apply_text(msg)

    def _apply_text(self, text):
        self.root.after(0, self._set, text)

    def _countdown(self, secs, text):
        end = time.time() + secs

        def render():
            remain = end - time.time()
            if remain <= 0:
                return
            self._set(f"{text}\n{int(remain) + 1}s")
            self.root.after(1000, render)

        render()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--monitor", type=int, default=1, help="0=primary, 1=first secondary")
    a.add_argument("--alpha", type=float, default=DEFAULT_ALPHA,
                   help="0 transparent .. 1 solid (background level)")
    a.add_argument("--port", type=int, default=DEFAULT_PORT)
    a.add_argument("--ttl", type=int, default=DEFAULT_TTL)
    a.add_argument("--text", default="", help="initial text to show")
    a.add_argument("--idle", default="WAIT — 이 컴퓨터의 자동화가 다음 지시를 보낼 것입니다",
                    help="text after TTL expiry")
    args = a.parse_args()

    if not args.text and sys.stdin and "--once" in (sys.argv + [])[1:]:
        pass
    try:
        Overlay(args.monitor, args.alpha, args.port, args.ttl, args.text, args.idle)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
