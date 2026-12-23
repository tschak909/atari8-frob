#!/usr/bin/env python3
"""The 74LVC541's enables, from the netlist KiCad derives from the schematic (not from design.py).

A '541 drives Y1-Y8 only when /OE1 and /OE2 are both low (TI SN74LVC541A function table: /OE1 /OE2 A -> Y:
L L L -> L, L L H -> H, H X X -> Z, X H X -> Z).  This prints the table, marks the rows the board can reach with its
/OE nets, and checks that the only reachable row is 'enabled' (both enables on GND), that VCC is the 3.3 V rail,
that every A input is a 2600 socket line with a 100k pull-down, and that every Y output's net holds the buffer and
one RP2354B GPIO and nothing else (no second driver).

Usage: python3 tools/audit/truth541.py
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import check_nets as C

def main():
    comps, net_of, nodes = C.netlist()
    lvc = [r for r, c in comps.items() if c['value'] == '74LVC541'][0]
    rp = [r for r, c in comps.items() if c['value'] == 'RP2354B'][0]
    oe = {pin: net_of.get((lvc, pin)) for pin in ('1', '19')}
    level = lambda net: {'GND': (0,), '+3V3': (1,)}.get(net, (0, 1))      # a net that is neither rail could be either
    fail = []
    print('%s /OE1 (pin 1) = %s, /OE2 (pin 19) = %s' % (lvc, oe['1'], oe['19']))
    print('  /OE1 /OE2 | Y        | reachable')
    reach = []
    for o1 in (0, 1):
        for o2 in (0, 1):
            y = 'A (driven)' if (o1, o2) == (0, 0) else 'Z (off)'
            ok = o1 in level(oe['1']) and o2 in level(oe['19'])
            if ok:
                reach.append((o1, o2))
            print('    %d    %d  | %-8s | %s' % (o1, o2, y, 'yes' if ok else '-'))
    if reach != [(0, 0)]:
        fail.append('reachable rows %s: the outputs are not always driven' % reach)
    if net_of.get((lvc, '20')) != '+3V3' or net_of.get((lvc, '10')) != 'GND':
        fail.append('supply: VCC %s, GND %s' % (net_of.get((lvc, '20')), net_of.get((lvc, '10'))))
    for k in range(1, 9):
        a, y = net_of.get((lvc, str(1 + k))), net_of.get((lvc, str(19 - k)))
        an = nodes.get(a, [])
        if not any(r.startswith('J') for r, _p in an):
            fail.append('A%d (%s) is not a socket line' % (k, a))
        if not any(comps[r]['value'] == '4x100k' for r, _p in an):
            fail.append('A%d (%s) has no 100k pull-down' % (k, a))
        yn = sorted(nodes.get(y, []))
        others = [n for n in yn if n[0] not in (lvc, rp)]
        if len([n for n in yn if n[0] == rp]) != 1 or others:
            fail.append('Y%d (%s) net %s: want the buffer and one RP GPIO' % (k, y, yn))
    for f in fail:
        print('FAIL:', f)
    print('truth541: %s' % ('FAIL %d' % len(fail) if fail else 'ok (both enables on GND: always driving; 8 inputs '
                                                                 'pulled down; 8 outputs, one RP GPIO each)'))
    return 1 if fail else 0

if __name__ == '__main__':
    sys.exit(main())
