#!/usr/bin/env python3
"""mkxex.py raw.bin load-address out.xex: one segment plus RUNAD = load."""
import sys
raw = open(sys.argv[1], "rb").read()
a = int(sys.argv[2], 0)
e = a + len(raw) - 1
hdr = bytes([0xFF, 0xFF, a & 0xFF, a >> 8, e & 0xFF, e >> 8])
run = bytes([0xE0, 0x02, 0xE1, 0x02, a & 0xFF, a >> 8])
open(sys.argv[3], "wb").write(hdr + raw + run)
