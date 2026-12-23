#!/usr/bin/env python3
"""The board against docs/design.md, independent of tools/design.py.

Reads the pin tables out of docs/design.md (section 1: the 800's right slot; section 2: the 2732 socket; section 3:
the GPIO map), the RP2354B's GPIO -> package pin numbers out of KiCad's own MCU_RaspberryPi symbol, the netlist
KiCad derives from the schematic and the pad positions in the .kicad_pcb, then checks:

  * slot: every signal the frob uses reaches the GPIO section 3 gives it (data lines through exactly one 33R array
    element); +5V and RD4 on one net with the 800's OR diode; GND on GND; the unused pins (R/W late, /CCTL, RASTIME)
    on nothing;
  * socket: J2 pin n is socket pin n, J3 pin k is socket pin 12 + k, and the pads sit on the 600-mil DIP-24 pattern
    with that numbering (pins 1-12 along one row, 13-24 back along the other, 24 opposite 1), so a straight
    DIP-plug ribbon (plug pin 1 to plug pin 1) lands 2732 pin n of the user's board on socket pin n here;
    every 2732 signal reaches its GPIO (D0-D7 through 33R, A4-A11 through the 74LVC541, VCC through the 10k/20k
    sense divider and the 2600's OR diode), GND on GND, /OE on nothing.

Usage: python3 tools/check_nets.py
"""
import os, re, subprocess, sys, tempfile, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sexpr import parse, find, findall

PRJ = os.path.dirname(HERE)
DESIGN_MD = os.path.join(os.path.dirname(PRJ), 'docs', 'design.md')
SCH = os.path.join(PRJ, 'Frob-Rev0.kicad_sch')
PCB = os.path.join(PRJ, 'Frob-Rev0.kicad_pcb')
FAIL = []


def check(cond, msg):
    if not cond:
        FAIL.append(msg)
    return cond


def section(text, num):
    m = re.search(r'^## %d\. .*?$(.*?)(?=^## \d+\. )' % num, text, re.S | re.M)
    return m.group(1)


def tables():
    text = open(DESIGN_MD).read()
    slot = {}
    for line in section(text, 1).splitlines():
        m = re.match(r'^    (\d+)\s+(.+?)\s{2,}([A-Z])\s+(.+?)\s*$', line)
        if m:
            slot[m.group(1)] = m.group(2).strip()
            slot[m.group(3)] = m.group(4).strip()
    sock = {}
    for line in section(text, 2).splitlines():
        m = re.match(r'^    (\d+)\s+(\S+)\s+(\d+)\s+(\S+)', line)
        if m:
            sock[int(m.group(1))] = m.group(2)
            sock[int(m.group(3))] = m.group(4)
    gpio = {}
    for line in section(text, 3).splitlines():
        m = re.match(r'^    GPIO(\d+)(?:-(\d+))?\s+(800|2600)\s+(\S+)', line)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
            side, sig = m.group(3), m.group(4)
            r = re.match(r'([A-Z]+)(\d+)-[A-Z]*(\d+)$', sig)
            if r:
                for k, g in enumerate(range(lo, hi + 1)):
                    gpio[(side, '%s%d' % (r.group(1), int(r.group(2)) + k))] = g
            else:
                gpio[(side, sig)] = lo
    return slot, sock, gpio


def rp_pins():
    """GPIOn -> package pin, from KiCad's RP2350B symbol (the RP2354B extends it)."""
    lib = parse(open('/usr/share/kicad/symbols/MCU_RaspberryPi.kicad_sym').read())
    sym = next(e for e in lib if isinstance(e, list) and e and e[0] == 'symbol' and str(e[1]) == 'RP2350B')
    out = {}
    for sub in findall(sym, 'symbol'):
        for pin in findall(sub, 'pin'):
            name = str(find(pin, 'name')[1])
            m = re.match(r'GPIO(\d+)', name)
            if m:
                out[int(m.group(1))] = str(find(pin, 'number')[1])
    return out


def netlist():
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'n')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', SCH, '-o', out],
                       check=True, capture_output=True)
        tree = parse(open(out).read())
    comps = {}
    for c in findall(find(tree, 'components'), 'comp'):
        comps[str(find(c, 'ref')[1])] = {'value': str(find(c, 'value')[1]), 'fp': str(find(c, 'footprint')[1])}
    net_of, nodes = {}, {}
    for net in findall(find(tree, 'nets'), 'net'):
        name = str(find(net, 'name')[1])
        ns = [(str(find(n, 'ref')[1]), str(find(n, 'pin')[1])) for n in findall(net, 'node')]
        nodes[name] = ns
        for n in ns:
            net_of[n] = name
    return comps, net_of, nodes


def main():
    slot, sock, gpio = tables()
    check(len(slot) == 30, 'design.md section 1: %d slot pins parsed' % len(slot))
    check(len(sock) == 24, 'design.md section 2: %d socket pins parsed' % len(sock))
    check(len(gpio) >= 46, 'design.md section 3: %d GPIO signals parsed' % len(gpio))
    pkg = rp_pins()
    comps, net_of, nodes = netlist()
    by_fp = lambda name: [r for r, c in comps.items() if c['fp'].endswith(':' + name)]
    rp = [r for r, c in comps.items() if c['value'] == 'RP2354B'][0]
    slot_ref = by_fp('Atari8_Cart_Edge_30')[0]
    lvc = [r for r, c in comps.items() if c['value'] == '74LVC541'][0]
    rns = {r for r, c in comps.items() if c['fp'].endswith(':R_Array_Convex_4x0603')}
    socka = [r for r, c in comps.items() if c['value'] == '2732 socket 1-12'][0]
    sockb = [r for r, c in comps.items() if c['value'] == '2732 socket 13-24'][0]
    gpio_net = {g: net_of.get((rp, pkg[g])) for g in pkg}

    def through(net, kinds):
        """Follow a net through one series element of the given kind: ('rn',) a 33R array element, ('541',) the
        buffer's channel; returns (the far net, the element) or (None, None)."""
        for ref, pin in nodes.get(net, []):
            if 'rn' in kinds and ref in rns:
                return net_of.get((ref, str(9 - int(pin)))), (ref, pin)
            if '541' in kinds and ref == lvc and 2 <= int(pin) <= 9:
                return net_of.get((ref, str(19 - (int(pin) - 1)))), (ref, pin)
        return None, None

    # ---- the slot
    used = {'PHI2': 'A', 'R/W early': 'R', '/S4 ($8000-$9FFF)': '12'}
    for pad, sig in slot.items():
        name = sig.split()[0]
        m = re.match(r'^(A|D)(\d+)$', name)
        if m:
            g = gpio[('800', name)]
            net = net_of.get((slot_ref, pad))
            if name.startswith('D'):
                far, el = through(net, ('rn',))
                check(el and comps[el[0]]['value'] == '4x33R', 'slot %s (%s): no 33R in line' % (pad, name))
                check(far == gpio_net[g], 'slot %s (%s) -> %s, want GPIO%d (%s)' % (pad, name, far, g, gpio_net[g]))
            else:
                check(net == gpio_net[g], 'slot %s (%s) on %s, want GPIO%d (%s)' % (pad, name, net, g, gpio_net[g]))
    for sig, pad in (('PHI2', 'A'), ('R/W', 'R'), ('/S4', '12')):
        g = gpio[('800', sig)]
        check(net_of.get((slot_ref, pad)) == gpio_net[g], 'slot %s (%s) not on GPIO%d' % (pad, sig, g))
    check(slot['R'].startswith('R/W early') and slot['1'].startswith('R/W late'), 'R/W pins as design.md says')
    p5, prd = net_of.get((slot_ref, '13')), net_of.get((slot_ref, '14'))
    check(slot['13'] == '+5V' and slot['14'].startswith('RD4'), 'slot 13 / 14 are +5V / RD4 in design.md')
    check(p5 and p5 == prd, 'RD4 (14) tied to the slot +5V (13)')
    check(any(comps[r]['value'] == 'SS34' and pin == '2' for r, pin in nodes.get(p5, [])), 'slot +5V to an OR diode anode')
    check(net_of.get((slot_ref, 'B')) == 'GND', 'slot B on GND')
    for pad in ('1', '15', 'S'):
        n = net_of.get((slot_ref, pad))
        check(n is None or n.startswith('unconnected-') or len(nodes[n]) == 1, 'slot %s (unused) connected: %s' % (pad, n))

    # ---- the socket: numbering, geometry, signals
    sockpin = {}
    for k in range(1, 13):
        sockpin[k] = (socka, str(k))
        sockpin[12 + k] = (sockb, str(k))
    board = parse(open(PCB).read())
    pos = {}
    for fp in findall(board, 'footprint'):
        ref = next(str(p[2]) for p in findall(fp, 'property') if p[1] == 'Reference')
        if ref not in (socka, sockb):
            continue
        at = find(fp, 'at')
        fx, fy, rot = float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0
        r = math.radians(rot)
        for pad in findall(fp, 'pad'):
            pa = find(pad, 'at')
            lx, ly = float(pa[1]), float(pa[2])
            pos[(ref, str(pad[1]))] = (round(fx + lx * math.cos(r) + ly * math.sin(r), 3),
                                       round(fy - lx * math.sin(r) + ly * math.cos(r), 3))
    p1x, p1y = pos[sockpin[1]]
    p12x, p12y = pos[sockpin[12]]
    along = ((p12x - p1x) / 27.94, (p12y - p1y) / 27.94)            # unit vector pin 1 -> pin 12
    check(abs(math.hypot(*along) - 1) < 1e-3, 'socket pins 1 and 12 are 27.94 mm apart')
    across = (along[1], -along[0])                                   # 90 deg CCW of `along` on screen (y down)
    for n in range(1, 25):
        want = ((p1x + along[0] * 2.54 * (n - 1), p1y + along[1] * 2.54 * (n - 1)) if n <= 12 else
                (p1x + along[0] * 2.54 * (24 - n) + across[0] * 15.24, p1y + along[1] * 2.54 * (24 - n) + across[1] * 15.24))
        have = pos[sockpin[n]]
        check(math.hypot(have[0] - want[0], have[1] - want[1]) < 0.01,
              'socket pin %d at %s, the DIP-24 pattern puts it at (%.3f, %.3f)' % (n, have, want[0], want[1]))
    # seen from the component side with pin 1 at the left of its row, pins 13-24 lie on the row above: the
    # DIP's counter-clockwise numbering (a straight ribbon plug then meets pin n on pin n)
    check(across[1] < 0 and along[0] > 0, 'socket numbering runs counter-clockwise seen from the top')
    for n, sig in sock.items():
        net = net_of.get(sockpin[n])
        m = re.match(r'^(A|D)(\d+)$', sig)
        if m:
            g = gpio[('2600', sig)]
            bit = int(m.group(2))
            if sig.startswith('D'):
                far, el = through(net, ('rn',))
                check(el and comps[el[0]]['value'] == '4x33R', 'socket %d (%s): no 33R in line' % (n, sig))
                check(far == gpio_net[g], 'socket %d (%s) -> %s, want GPIO%d' % (n, sig, far, g))
            elif bit >= 4:
                far, el = through(net, ('541',))
                check(el is not None, 'socket %d (%s): not through the 74LVC541' % (n, sig))
                check(far == gpio_net[g], 'socket %d (%s) -> %s, want GPIO%d' % (n, sig, far, g))
            else:
                check(net == gpio_net[g], 'socket %d (%s) on %s, want GPIO%d' % (n, sig, net, g))
        elif sig == '/CE':
            check(net == gpio_net[gpio[('2600', '/CE')]], 'socket 18 (/CE) on GPIO32')
        elif sig == 'GND':
            check(net == 'GND', 'socket %d (GND) on GND' % n)
        elif sig == 'VCC':
            sense = gpio_net[gpio[('2600', 'VCC')]]
            rs = [r for r, _p in nodes.get(net, []) if comps[r]['value'] == '10k']
            check(any(net_of.get((r, '1')) in (sense,) or net_of.get((r, '2')) in (sense,) for r in rs),
                  'socket 24 (VCC) -> 10k -> GPIO33')
            lows = [r for r, _p in nodes.get(sense, []) if comps[r]['value'] == '20k']
            check(any('GND' in (net_of.get((r, '1')), net_of.get((r, '2'))) for r in lows), 'GPIO33 -> 20k -> GND')
            check(any(comps[r]['value'] == 'SS34' and p == '2' for r, p in nodes.get(net, [])), 'socket VCC to an OR diode')
        elif sig == '/OE':
            check(net is None or net.startswith('unconnected-'), 'socket 20 (/OE) left open: %s' % net)
    # the '541 always on
    check(net_of.get((lvc, '1')) == 'GND' and net_of.get((lvc, '19')) == 'GND', "74LVC541 /OE1, /OE2 on GND")
    check(net_of.get((lvc, '20')) == '+3V3' and net_of.get((lvc, '10')) == 'GND', "74LVC541 VCC +3V3, GND")
    for n in sorted(set(FAIL)):
        print('FAIL:', n)
    print('check_nets: %s (%d slot pins, %d socket pins, %d GPIOs from docs/design.md)' %
          ('FAIL %d' % len(FAIL) if FAIL else 'ok', len(slot), len(sock), len(gpio)))
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
