#!/usr/bin/env bash
# Regenerate the frob board end to end: the generated footprints, the schematic from tools/design.py (wired, with
# netlist parity against design.py), KiCad ERC; with LAYOUT=1 also the board (placement, the RP2354B's rings and
# Raspberry Pi's regulator corner, escape and GND fans, Freerouting, clean-up, stitching, silkscreen; routing varies
# run to run); then DRC with schematic parity, the netlist against docs/design.md (and that check's mutants), the
# 74LVC541 enable table, and the JLCPCB package.  SOURCING=1 adds the JLC / LCSC stock check (network).
# Needs KiCad 10 (kicad-cli + pcbnew Python), Python 3, and for LAYOUT=1 Java + Freerouting 2.4.1 at
# ~/.local/share/freerouting/freerouting-2.4.1.jar.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
python3 tools/make_fp.py
python3 tools/gen_sch.py
kicad-cli sch erc --severity-all --exit-code-violations Frob-Rev0.kicad_sch -o /dev/null
if [ "${LAYOUT:-0}" = 1 ]; then
    python3 tools/gen_pcb.py
    python3 tools/rp_escape.py
    python3 tools/route.py --passes "${PASSES:-30}"
    python3 tools/postroute.py
fi
kicad-cli pcb drc --schematic-parity --severity-all --exit-code-violations Frob-Rev0.kicad_pcb -o /dev/null
python3 tools/check_nets.py
python3 tools/audit/check_nets_mutants.py | tail -1
python3 tools/audit/truth541.py | tail -1
python3 tools/export.py
if [ "${SOURCING:-0}" = 1 ]; then
    python3 tools/audit/sourcing.py
fi
echo 'build_all: every gate passed'
