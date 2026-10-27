#!/usr/bin/env python3
"""overlay-send.py — the automation-side client of tools/host-overlay.py.

Usage (from scripts):
  py tools/host-overlay-send.py "지금 전원+볼륨다운 동시 5초 눌러주세요"
  py tools/host-overlay-send.py --countdown 10 "놓지 말고 대기"   # per-second re-render
Messages are UDP, fire-and-forget: the overlay script must already be running
(its TTL drops stale text automatically).
"""
import socket
import sys

PORT = 5077

def main():
    args = sys.argv[1:]
    if len(args) < 1:
        print(__doc__)
        return 1
    countdown = None
    if args[0] == "--countdown":
        countdown = float(args[1])
        text = args[2]
    else:
        text = " ".join(args)
    payload = b"TICK:" + str(countdown).encode() + b" " + text.encode() \
        if countdown else text.encode()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(payload[:1000], ("127.0.0.1", PORT))
    return 0

if __name__ == "__main__":
    sys.exit(main())
