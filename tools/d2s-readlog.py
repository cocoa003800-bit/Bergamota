#!/usr/bin/env python3
"""Print a build log with the Windows console encoding (cp949) decoded.

EDK2's logger writes child output using the console code page, so a plain UTF-8 read shows mojibake
and the tool's own Korean messages look like garbage.
"""
import sys

path = sys.argv[1]
data = open(path, 'rb').read()
try:
    text = data.decode('cp949')
except UnicodeDecodeError:
    text = data.decode('cp949', 'replace')
sys.stdout.write(text)
