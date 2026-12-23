#!/usr/bin/env python3
"""design.py -> Frob-Rev0.kicad_sch: one A2 sheet, every signal drawn as a wire, rails as power symbols.

Signal flow left to right across the top: the 800's slot (J1) -> the data lines' 33R -> the RP2354B's 800 half
(U1A) | its 2600 half (U1B) -> 33R / the 74LVC541 -> the 2732 socket (J2, J3).  Below: the misc GPIO (U1C), the
slot's power pins, then power in (USB-C, the three OR diodes, the LDO), the RP core (U1D) with its crystal,
buttons and test pads, and the decoupling rows.

After writing, the netlist KiCad itself derives (kicad-cli sch export netlist) is compared with design.py's,
net for net: any difference is a failure.
"""
import os, re, subprocess, sys, tempfile, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sexpr import parse, dump, find, findall, Q
import design as D
import symbols as S

PRJ = os.path.dirname(HERE)
SCH = os.path.join(PRJ, D.PROJECT + '.kicad_sch')
NS = uuid.UUID('6d1f3a52-8b7e-4c21-9f0e-5a3c2b1d0e47')
ROOT_UUID = str(uuid.uuid5(NS, 'root'))
P = 2.54
DATE = '2026-12-23'


def uid(*args):
    return str(uuid.uuid5(NS, '/'.join(str(a) for a in args)))


def snap(val):
    return round(round(val / 1.27) * 1.27, 4)


def xform(rot, mirror=None):
    def f(xpos, ypos):
        first, second = xpos, -ypos
        for _ in range((rot // 90) % 4):
            first, second = second, -first
        if mirror == 'y':
            first = -first
        elif mirror == 'x':
            second = -second
        return first, second
    return f


OUT_DIR = {0: (-1, 0), 90: (0, -1), 180: (1, 0), 270: (0, 1)}   # lib pin angle (toward the body) -> outward, y up


class Sheet:
    def __init__(self, syms):
        self.syms = syms
        self.placed = {}       # (ref, unit) -> dict
        self.wires, self.junctions, self.ncs, self.rails, self.flags, self.texts = [], [], [], [], [], []
        self.used = set()

    # -- symbols
    def lib_pins(self, lib_id, unit):
        out = {}
        for sub in findall(self.syms[lib_id], 'symbol'):
            uval = int(str(sub[1]).rsplit('_', 2)[-2])
            if uval not in (0, unit):
                continue
            for pin in findall(sub, 'pin'):
                at = find(pin, 'at')
                out[str(find(pin, 'number')[1])] = (float(at[1]), float(at[2]), int(float(at[3])))
        return out

    def place(self, ref, unit, xpos, ypos, rot=0, fields='above'):
        part = D.BY_REF[ref]
        self.placed[(ref, unit)] = dict(part=part, x=snap(xpos), y=snap(ypos), rot=rot, fields=fields)
        self.used.add(part.lib_id)
        return self

    def key(self, key):
        return D.KEY[key]

    def pin(self, ref, num, unit=None):
        """(x, y) of a placed part's pin, and its outward direction (dx, dy) on the sheet."""
        part = D.BY_REF[ref]
        cands = [(r, u) for (r, u) in self.placed if r == ref and (unit is None or u == unit)]
        for r, u in cands:
            val = self.placed[(r, u)]
            pins = self.lib_pins(part.lib_id, u)
            if str(num) in pins:
                lx, ly, ang = pins[str(num)]
                fx = xform(val['rot'])
                dx, dy = fx(lx, ly)
                ox, oy = OUT_DIR[ang]
                odx, ody = fx(ox, oy)
                return (snap(val['x'] + dx), snap(val['y'] + dy)), (round(odx), round(ody))
        raise KeyError('%s pin %s not placed' % (ref, num))

    def p(self, ref, num, unit=None):
        return self.pin(ref, num, unit)[0]

    # -- wiring
    def wire(self, *pts):
        pts = [(snap(a), snap(b)) for a, b in pts]
        for first, second in zip(pts, pts[1:]):
            if first != second:
                assert first[0] == second[0] or first[1] == second[1], ('not orthogonal', first, second)
                self.wires.append((first, second))

    def link(self, first, second, via_x=None):
        """Wire two points: straight if level, else across at via_x (default: second's x)."""
        if first[1] == second[1] or first[0] == second[0]:
            self.wire(first, second)
        else:
            mid = second[0] if via_x is None else via_x
            self.wire(first, (mid, first[1]), (mid, second[1]), second)

    def junction(self, pt):
        self.junctions.append((snap(pt[0]), snap(pt[1])))

    def nc(self, ref, num, unit=None):
        self.ncs.append(self.p(ref, num, unit))

    def rail(self, net, pt, up=None):
        """A power symbol at pt; GND points down, the others up (up=False turns a rail symbol down)."""
        up = (net != 'GND') if up is None else up
        rot = 0 if up == (net != 'GND') else 180
        self.rails.append((net, snap(pt[0]), snap(pt[1]), rot))
        self.used.add(S.rail_lib(net))

    def stub_rail(self, ref, num, net, length=2.54, unit=None):
        """Out from a pin by `length`, then a power symbol pointing away from it."""
        (xpos, ypos), (dx, dy) = self.pin(ref, num, unit)
        end = (xpos + dx * length, ypos + dy * length)
        self.wire((xpos, ypos), end)
        if dy:
            self.rail(net, end, up=(dy < 0))
        else:
            self.rail(net, end)
        return end

    def gang_rail(self, ref, nums, net, length=2.54, unit=None):
        """Pins on one side stubbed out by `length`, joined by a wire, one power symbol in the middle."""
        ends = []
        for num in nums:
            (xpos, ypos), (dx, dy) = self.pin(ref, num, unit)
            end = (xpos + dx * length, ypos + dy * length)
            self.wire((xpos, ypos), end)
            ends.append(end)
        ends.sort()
        self.wire(ends[0], ends[-1])
        for end in ends[1:-1]:
            self.junction(end)
        mid = ends[len(ends) // 2]
        if len(ends) % 2 == 0:
            mid = ends[len(ends) // 2 - 1]
        self.junction(mid) if mid not in (ends[0], ends[-1]) else None
        self.rail(net, mid, up=(dy < 0) if dy else None)

    def flag(self, net, pt):
        self.flags.append((net, snap(pt[0]), snap(pt[1])))
        self.used.add('power:PWR_FLAG')

    def auto_labels(self):
        """A local label on every net no power symbol names, at a pin end where its wire starts (KiCad then names
        the net as design.py does)."""
        ends = set()
        for first, second in self.wires:
            ends.add(first)
            ends.add(second)
        rails = {net for net, *_r in self.rails}
        order = {'J': 0, 'U': 2, 'RN': 1}
        self.labels = []
        for net, pads in sorted(D.nets().items()):
            if net in rails:
                continue
            cands = []
            for ref, pad in pads:
                try:
                    pt, (dx, dy) = self.pin(ref, pad)
                except KeyError:
                    continue
                if pt in ends and dx:
                    pref = re.match(r'[A-Z]+', ref).group(0)
                    cands.append((order.get(pref, 3), ref, pad, pt, dx))
            assert cands, 'no label spot for %s' % net
            cands.sort()
            _o, _ref, _pad, pt, dx = cands[0]
            self.labels.append((net, pt, 0 if dx > 0 else 180))

    def text(self, sval, xpos, ypos, size=1.27):
        self.texts.append((sval, xpos, ypos, size))


def R(key):
    return D.KEY[key]


# ===================================================================================================================
def layout(sh):
    y0 = 50.8                      # first bus row
    row = lambda n, base=y0: base + n * P

    # ---- the 800 bus: J1 unit 1 -> 33R -> U1A --------------------------------------------------------------------
    j1, rp = R('J_SLOT'), R('U_RP')
    sh.place(j1, 1, 35.56, y0)
    sh.place(rp, 1, 116.84, y0, fields='above')
    rn_a8 = [(R('RN_A8L'), u) for u in range(1, 5)] + [(R('RN_A8H'), u) for u in range(1, 5)]
    for idx, gpio in enumerate(S.RP_UNIT_A):
        if gpio is None:
            continue
        net = D.GPIO_NET[gpio].replace('_DS', '_D')
        left = sh.p(j1, [pad for pad, (n, _x) in D.SLOT.items() if n == net and pad != '14'][0], 1)
        right = sh.p(rp, D.RP_GPIO_PIN[gpio], 1)
        if net.startswith('A8_D'):
            ref, unit = rn_a8[int(net[4:])]
            sh.place(ref, unit, 76.2, left[1])
            sh.wire(left, sh.p(ref, unit, unit))
            sh.wire(sh.p(ref, 9 - unit, unit), right)
        else:
            sh.wire(left, right)
    sh.text('800 right slot -> RP2354B GPIO0-23 (docs/design.md 1, 3)', 25.4, 38.1, 2.0)

    # ---- the 2600 bus: U1B -> 33R / 74LVC541 -> J2 / J3 -------------------------------------------------------
    sh.place(rp, 2, 160.02, y0)
    xs = 248.92                    # the socket units' x
    j2, j3 = R('J_SOCKA'), R('J_SOCKB')
    for (key, unit), nrow in S.SOCK_ROWS.items():
        sh.place(R(key), unit, xs, row(nrow))
    u541 = R('U_541')
    sh.place(u541, 1, 210.82, row(S.SOCK_ROWS[('J_SOCKA', 3)]))
    rn_vcs = [(R('RN_VCSL'), u) for u in range(1, 5)] + [(R('RN_VCSH'), u) for u in range(1, 5)]
    sock_pin = {net: pin for pin, (net, _n) in D.SOCKET.items()}
    jpin = lambda net: (j2, sock_pin[net]) if sock_pin[net] <= 12 else (j3, sock_pin[net] - 12)
    for idx, gpio in enumerate(S.RP_UNIT_B):
        if gpio is None:
            continue
        start = sh.p(rp, D.RP_GPIO_PIN[gpio], 2)
        net = D.GPIO_NET[gpio]
        if net.startswith('VCS_DS'):
            bit = int(net[6:])
            ref, unit = rn_vcs[bit]
            sh.place(ref, unit, 190.5, start[1])
            sh.wire(start, sh.p(ref, unit, unit))
            sref, spin = jpin('VCS_D%d' % bit)
            sh.wire(sh.p(ref, 9 - unit, unit), sh.p(sref, spin))
        elif net.startswith('VCS_AB'):
            bit = int(net[6:])
            k = bit - 3
            sh.wire(start, sh.p(u541, 19 - k))
            sref, spin = jpin('VCS_A%d' % bit)
            sh.wire(sh.p(u541, 1 + k), sh.p(sref, spin))
        else:                      # /CE, A0-A3: straight across
            sref, spin = jpin(net)
            sh.wire(start, sh.p(sref, spin))
    # the '541: both enables and GND down to GND; VCC down, right to its capacitor and +3V3
    sh.gang_rail(u541, (1, 10, 19), 'GND', 2.54)
    vcc = sh.p(u541, 20)
    c541 = R('C_541')
    sh.wire(vcc, (vcc[0], vcc[1] + 5.08))
    sh.place(c541, 1, vcc[0], vcc[1] + 5.08 + 3.81)
    sh.junction((vcc[0], vcc[1] + 5.08))
    sh.wire((vcc[0], vcc[1] + 5.08), (vcc[0] + 2.54, vcc[1] + 5.08))
    sh.rail(D.RAIL, (vcc[0] + 2.54, vcc[1] + 5.08))
    sh.stub_rail(c541, 2, 'GND', 2.54)
    # the inputs' 100k pull-downs: a tap on each input line, down past the bus to its array element, the elements'
    # far ends on one GND wire (taps step west as the lines go down, so no tap crosses another's run)
    pd = [(R('RN_PDL'), u) for u in range(1, 5)] + [(R('RN_PDH'), u) for u in range(1, 5)]
    ybase = row(33)
    gx = None
    for i, bit in enumerate(range(4, 12)):
        k = bit - 3
        line_y = sh.p(u541, 1 + k)[1]
        xt = 231.14 - 1.27 * i
        yr = ybase + 2.54 * i
        ref, unit = pd[i]
        sh.place(ref, unit, 238.76, yr)
        sh.junction((xt, line_y))
        sh.wire((xt, line_y), (xt, yr), sh.p(ref, unit, unit))
        far = sh.p(ref, 9 - unit, unit)
        gx = far[0] + 2.54
        sh.wire(far, (gx, far[1]))
        if i:
            sh.junction((gx, far[1]))
    sh.wire((gx, ybase), (gx, ybase + 2.54 * 7 + 2.54))
    sh.rail('GND', (gx, ybase + 2.54 * 7 + 2.54))
    sh.text('%s A-D (A4-A7), %s A-D (A8-A11):\n4 x 100k pull-downs' % (R('RN_PDL'), R('RN_PDH')), gx + 3.81,
            ybase - 1.27, 1.27)
    # J2 / J3 leftovers: GND, VCC, /OE
    sh.place(j2, 4, xs, row(48)).place(j3, 3, xs, row(52))
    gnd = sh.p(j2, 12)
    sh.wire(gnd, (gnd[0] - 5.08, gnd[1]), (gnd[0] - 5.08, gnd[1] + 2.54))
    sh.rail('GND', (gnd[0] - 5.08, gnd[1] + 2.54))
    vccs = sh.p(j3, 12)
    sh.wire(vccs, (vccs[0] - 5.08, vccs[1]), (vccs[0] - 5.08, vccs[1] - 2.54))
    sh.rail('VCS_VCC', (vccs[0] - 5.08, vccs[1] - 2.54))
    sh.flag('VCS_VCC', (vccs[0] - 12.7, vccs[1] - 2.54))
    cv = R('C_VCSVCC')
    sh.wire((vccs[0] - 5.08, vccs[1] - 2.54), (vccs[0] - 12.7, vccs[1] - 2.54))
    sh.place(cv, 1, vccs[0] - 12.7, vccs[1] - 2.54 + 3.81)
    sh.stub_rail(cv, 2, 'GND', 2.54)
    sh.nc(j3, 8)
    sh.text('RP2354B GPIO24-47 -> 2732 socket (J2 pins 1-12, J3 pins 13-24; docs/design.md 2, 3)', 152.4, 38.1, 2.0)
    sh.text('J2 + J3 = one 600-mil DIP-24 socket wired as the 2732 itself (J3 header pin k = socket pin 12 + k).\n'
            'Ribbon: a straight DIP-plug cable, plug pin 1 to plug pin 1 (hardware/README.md).', 271.78, 50.8, 1.5)

    # ---- U1C: VCC sense, LED, test pad ---------------------------------------------------------------------------
    yc = row(37)
    sh.place(rp, 3, 160.02, yc)
    sense = sh.p(rp, D.RP_GPIO_PIN[33], 3)
    node = (sense[0] + 12.7, sense[1])
    sh.wire(sense, node)
    rh, rl = R('R_SNSH'), R('R_SNSL')
    sh.place(rh, 1, node[0], node[1] - 3.81)
    sh.place(rl, 1, node[0], node[1] + 3.81)
    sh.junction(node)
    sh.wire(sh.p(rh, 1), (node[0], node[1] - 10.16))
    sh.rail('VCS_VCC', (node[0], node[1] - 10.16))
    sh.wire(sh.p(rl, 2), (node[0], node[1] + 10.16))
    sh.rail('GND', (node[0], node[1] + 10.16))
    led = sh.p(rp, D.RP_GPIO_PIN[34], 3)
    rled, dled = R('R_LED'), R('D_LED')
    sh.place(rled, 1, led[0] + 10.16, led[1], rot=90)
    sh.wire(led, sh.p(rled, 1))
    sh.place(dled, 1, led[0] + 22.86, led[1], rot=180)
    sh.wire(sh.p(rled, 2), sh.p(dled, 2))
    kpt = sh.p(dled, 1)
    sh.wire(kpt, (kpt[0] + 2.54, kpt[1]), (kpt[0] + 2.54, kpt[1] + 2.54))
    sh.rail('GND', (kpt[0] + 2.54, kpt[1] + 2.54))
    tp = sh.p(rp, D.RP_GPIO_PIN[35], 3)
    tpr = R('TP_GP35')
    sh.place(tpr, 1, tp[0] + 7.62, tp[1], rot=270)
    sh.wire(tp, sh.p(tpr, 1))

    # ---- J1 unit 2: +5V and RD4 to A8_5V, GND, the unused pins ---------------------------------------------------
    sh.place(j1, 2, 35.56, row(37))
    p5, prd = sh.p(j1, '13', 2), sh.p(j1, '14', 2)
    xb = p5[0] + 7.62
    sh.wire(p5, (xb, p5[1]))
    sh.wire(prd, (xb, prd[1]), (xb, p5[1]), (xb, p5[1] - 2.54))
    sh.junction((xb, p5[1]))
    sh.rail('A8_5V', (xb, p5[1] - 2.54))
    sh.flag('A8_5V', (xb + 10.16, p5[1] - 2.54))
    pg = sh.p(j1, 'B', 2)
    sh.wire(pg, (pg[0] + 5.08, pg[1]), (pg[0] + 5.08, pg[1] + 2.54))
    sh.rail('GND', (pg[0] + 5.08, pg[1] + 2.54))
    sh.wire((pg[0] + 5.08, pg[1]), (pg[0] + 10.16, pg[1]))
    sh.junction((pg[0] + 5.08, pg[1]))
    sh.flag('GND', (pg[0] + 10.16, pg[1]))
    for pad in ('1', '15', 'S'):
        sh.nc(j1, pad, 2)
    c5 = R('C_A85V')
    sh.place(c5, 1, xb + 10.16, p5[1] + 1.27)
    sh.wire((xb, p5[1] - 2.54), (xb + 10.16, p5[1] - 2.54), sh.p(c5, 1))
    sh.wire(sh.p(c5, 2), (xb + 10.16, sh.p(c5, 2)[1] + 2.54))
    sh.rail('GND', (xb + 10.16, sh.p(c5, 2)[1] + 2.54))

    layout_bottom(sh)
    sh.auto_labels()
    return sh

def layout_bottom(sh):
    """Power in (USB-C, ESD, the OR diodes, the LDO) and the RP core (U1D) with everything on its pins."""
    core, usb, esd = R('U_RP'), R('J_USB'), R('U_ESD')
    xc, yc = 337.82, 190.5                          # U1D: first row
    sh.place(core, 4, xc, yc)
    xl = sh.p(core, 30, 4)[0]                        # its left pins' x
    crow = lambda n: yc + n * P
    # -- USB-C: D+ at the core's USB_DP row (its row 6)
    yu = crow(30) - 6 * P
    xu = 58.42
    sh.place(usb, 1, xu, yu)
    sh.gang_rail(usb, ('A1', 'A12', 'B1', 'B12', 'SH'), 'GND', 2.54)
    for num in ('A8', 'B8'):
        sh.nc(usb, num)
    for num, key, xr in (('A5', 'R_CC1', xu - 25.4), ('B5', 'R_CC2', xu - 17.78)):
        pt = sh.p(usb, num)
        ref = R(key)
        sh.wire(pt, (xr, pt[1]))
        sh.place(ref, 1, xr, pt[1] + 3.81)
        sh.stub_rail(ref, 2, 'GND', 2.54)
    vb = [sh.p(usb, n) for n in ('A4', 'A9', 'B4', 'B9')]
    xv = vb[0][0] + 5.08
    for pt in vb:
        sh.wire(pt, (xv, pt[1]))
    for pt in vb[1:]:
        sh.junction((xv, pt[1])) if pt is not vb[-1] else None
    yv = vb[0][1] - 12.7
    sh.wire((xv, vb[-1][1]), (xv, yv))
    sh.junction((xv, vb[0][1]))
    # VBUS: the pull-down, the PWR_FLAG and on to D_USB
    rvb, dusb, da8, dvcs = R('R_VBUS'), R('D_USB'), R('D_A8'), R('D_VCS')
    xd = xv + 20.32
    sh.place(dusb, 1, xd, yv, rot=180)
    sh.wire((xv, yv), sh.p(dusb, 2))
    sh.place(rvb, 1, xv + 7.62, yv + 3.81)
    sh.junction((xv + 7.62, yv))
    sh.stub_rail(rvb, 2, 'GND', 2.54)
    sh.rail('VBUS', (xv, yv))
    sh.flag('VBUS', (xv, yv))
    # the 800's +5V and the 2600's VCC from their rails
    for ref, net, dy in ((da8, 'A8_5V', -10.16), (dvcs, 'VCS_VCC', -20.32)):
        sh.place(ref, 1, xd, yv + dy, rot=180)
        an = sh.p(ref, 2)
        sh.wire(an, (an[0] - 5.08, an[1]))
        sh.rail(net, (an[0] - 5.08, an[1]))
    xo = sh.p(dusb, 1)[0] + 7.62
    for ref in (dusb, da8, dvcs):
        kpt = sh.p(ref, 1)
        sh.wire(kpt, (xo, kpt[1]))
    sh.wire((xo, sh.p(dvcs, 1)[1]), (xo, sh.p(dusb, 1)[1]))
    sh.junction((xo, sh.p(da8, 1)[1]))
    sh.flag(D.VIN, (xo, sh.p(dvcs, 1)[1]))
    # the LDO: VI on the A8 diode's row
    ldo = R('U_LDO')
    yl = sh.p(da8, 1)[1]
    sh.place(ldo, 1, xo + 30.48, yl)
    vi, vo = sh.p(ldo, 3), sh.p(ldo, 2)
    sh.wire((xo, yl), vi)
    sh.stub_rail(ldo, 1, 'GND', 2.54)
    for idx, key in enumerate(('C_VIN', 'C_LDOIN')):
        xcap = xo + 7.62 + idx * 7.62
        ref = R(key)
        sh.place(ref, 1, xcap, yl + 3.81)
        sh.junction((xcap, yl))
        sh.stub_rail(ref, 2, 'GND', 2.54)
    xout = vo[0] + 7.62
    sh.wire(vo, (xout + 7.62, vo[1]))
    cout = R('C_LDOOUT')
    sh.place(cout, 1, xout, vo[1] + 3.81)
    sh.junction((xout, vo[1]))
    sh.stub_rail(cout, 2, 'GND', 2.54)
    sh.rail(D.RAIL, (xout + 7.62, vo[1]))
    sh.text('Power in: USB VBUS, the 800\'s +5V and the 2600\'s VCC, ORed by Schottkys into the 3.3 V LDO',
            22.86, yv - 33.02, 2.0)

    # -- USB data: the joined pairs through the ESD (I/O1 on D+, I/O2 on D-) and the 27R to the core
    dp = [sh.p(usb, n) for n in ('A6', 'B6')]
    dm = [sh.p(usb, n) for n in ('A7', 'B7')]
    xp, xm = dp[0][0] + 5.08, dp[0][0] + 7.62
    for pt in dp:
        sh.wire(pt, (xp, pt[1]))
    sh.wire((xp, dp[0][1]), (xp, dp[1][1]))
    for pt in dm:
        sh.wire(pt, (xm, pt[1]))
    sh.wire((xm, dm[1][1]), (xm, dp[1][1]))
    sh.junction((xm, dm[0][1]))
    ydp, ydm = dp[0][1], dp[1][1]                     # D+ row, D- row
    # the ESD below the pair, each of its pins tapped up to its line (I/O1 pins 1 + 6 on D+, I/O2 3 + 4 on D-)
    xe = xv + 50.8
    sh.place(esd, 1, xe, ydm + 17.78)
    for num, line in ((1, ydp), (6, ydp), (3, ydm), (4, ydm)):
        (px, py), (dx, _dy) = sh.pin(esd, num)
        xt = px + dx * (2.54 if num in (1, 6) else 5.08)
        sh.wire((px, py), (xt, py), (xt, line))
        sh.junction((xt, line))
    sh.stub_rail(esd, 2, 'GND', 2.54)
    sh.stub_rail(esd, 5, 'VBUS', 2.54)
    rp27, rm27 = R('R_USBP'), R('R_USBM')
    cdp, cdm = sh.p(core, 67, 4), sh.p(core, 66, 4)
    assert (cdp[1], cdm[1]) == (ydp, ydm), ((cdp, cdm), (ydp, ydm))
    sh.place(rp27, 1, xl - 7.62, ydp, rot=90)
    sh.place(rm27, 1, xl - 7.62 - 10.16, ydm, rot=90)
    sh.wire((xp, ydp), sh.p(rp27, 1))
    sh.wire(sh.p(rp27, 2), cdp)
    sh.wire((xm, ydm), sh.p(rm27, 1))
    sh.wire(sh.p(rm27, 2), cdm)

    # -- the core's supply pins: +3V3 pins up to one rail wire, DVDD pins to another; GND pins down
    tops = [5, 15, 24, 29, 41, 50, 60, 76, 59, 68, 69, 64]
    pts = [sh.p(core, n, 4) for n in tops]
    ytop = pts[0][1] - 5.08
    for pt in pts:
        sh.wire(pt, (pt[0], ytop))
    sh.wire((pts[0][0] - 5.08, ytop), (pts[-1][0], ytop))
    for pt in pts[:-1]:
        sh.junction((pt[0], ytop))
    sh.rail(D.RAIL, (pts[0][0] - 5.08, ytop))
    dpts = [sh.p(core, n, 4) for n in D.RP_DVDD_PINS]
    for pt in dpts:
        sh.wire(pt, (pt[0], ytop))
    sh.wire((dpts[0][0], ytop), (dpts[-1][0] + 5.08, ytop))
    for pt in dpts[1:]:
        sh.junction((pt[0], ytop))
    sh.rail('DVDD', (dpts[-1][0] + 5.08, ytop))
    for num in (62, 81):
        sh.stub_rail(core, num, 'GND', 2.54, unit=4)
    for num in (70, 71, 72, 73, 74):
        sh.nc(core, num, 4)

    # -- right: VREG_AVDD's RC, VREG_LX through the inductor to DVDD, VREG_FB to DVDD
    av, lx, fb = sh.p(core, 61, 4), sh.p(core, 63, 4), sh.p(core, 65, 4)
    node = (av[0] + 33.02, av[1])
    sh.wire(av, node)
    ravdd, cavdd, lrp = R('R_AVDD'), R('C_AVDD'), R('L_RP')
    sh.place(ravdd, 1, node[0] + 3.81, node[1], rot=270)
    end = sh.p(ravdd, 1)
    sh.wire(end, (end[0] + 2.54, end[1]))
    sh.rail(D.RAIL, (end[0] + 2.54, end[1]))
    xca = node[0] - 10.16
    sh.place(cavdd, 1, xca, node[1] + 3.81)
    sh.junction((xca, node[1]))
    sh.stub_rail(cavdd, 2, 'GND', 2.54)
    xfl = node[0] - 20.32
    sh.wire((xfl, node[1]), (xfl, node[1] - 2.54))
    sh.junction((xfl, node[1]))
    sh.flag('VREG_AVDD', (xfl, node[1] - 2.54))
    sh.stub_rail(cavdd, 2, 'GND', 2.54)
    sh.place(lrp, 1, lx[0] + 7.62, lx[1], rot=270)
    sh.wire(lx, sh.p(lrp, 2))
    l1 = sh.p(lrp, 1)
    sh.wire(l1, (l1[0] + 2.54, l1[1]))
    sh.rail('DVDD', (l1[0] + 2.54, l1[1]))
    sh.wire(fb, (fb[0] + 7.62, fb[1]))
    sh.rail('DVDD', (fb[0] + 7.62, fb[1]))

    # -- left: the crystal (XIN row 0, XOUT row 3), RUN, QSPI_SS / BOOTSEL, SWD
    xin, xout = sh.p(core, 30, 4), sh.p(core, 31, 4)
    yr, rx, cxi, cxo = R('Y_RP'), R('R_XOUT'), R('C_XIN'), R('C_XOUT')
    xcr = xl - 35.56
    sh.place(yr, 1, xcr, xin[1] + 3.81, rot=270)
    assert sh.p(yr, 1) == (xcr, xin[1]) and sh.p(yr, 3) == (xcr, xout[1]), (sh.p(yr, 1), sh.p(yr, 3))
    sh.wire(xin, sh.p(yr, 1))
    g = sh.p(yr, 2)
    sh.wire(g, (g[0] - 2.54, g[1]))
    sh.rail('GND', (g[0] - 2.54, g[1]))
    sh.wire(sh.p(yr, 1), (xcr - 12.7, xin[1]))
    sh.place(cxi, 1, xcr - 12.7, xin[1] + 3.81)
    sh.stub_rail(cxi, 2, 'GND', 2.54)
    sh.place(rx, 1, xl - 12.7, xout[1], rot=270)
    sh.wire(sh.p(rx, 1), xout)
    sh.wire(sh.p(yr, 3), sh.p(rx, 2))
    xn = xcr + 5.08
    sh.place(cxo, 1, xn, xout[1] + 3.81)
    sh.junction((xn, xout[1]))
    sh.stub_rail(cxo, 2, 'GND', 2.54)

    def pin_circuit(pin, pull_key, sw_key, ser_key=None, tp_key=None):
        """A pin with a pull-up to +3V3, a button to GND (through ser_key's resistor if given) and a test pad."""
        pt = sh.p(core, pin, 4)
        n1 = (xl - 7.62, pt[1])
        pull = R(pull_key)
        sh.place(pull, 1, n1[0], n1[1] - 3.81)
        sh.wire(sh.p(pull, 1), (n1[0], n1[1] - 7.62 - 2.54))
        sh.rail(D.RAIL, (n1[0], n1[1] - 7.62 - 2.54))
        sh.junction(n1)
        x2 = n1[0] - 12.7
        if ser_key:
            ser = R(ser_key)
            sh.place(ser, 1, x2, pt[1], rot=270)
            sh.wire(pt, sh.p(ser, 1))
            x2 = sh.p(ser, 2)[0] - 5.08
            sh.wire(sh.p(ser, 2), (x2, pt[1]))
        else:
            sh.wire(pt, (x2, pt[1]))
        sw = R(sw_key)
        sh.place(sw, 1, x2, pt[1] + 5.08, rot=270)
        sh.stub_rail(sw, 2, 'GND', 2.54)
        if tp_key:
            tp = R(tp_key)
            sh.wire((x2, pt[1]), (x2 - 7.62, pt[1]))
            sh.junction((x2, pt[1]))
            sh.place(tp, 1, x2 - 7.62, pt[1], rot=90)

    pin_circuit(35, 'R_RUN', 'SW_RUN', tp_key='TP_RUN')
    pin_circuit(75, 'R_SS', 'SW_BOOTSEL', ser_key='R_BSEL')
    for pin, key in ((33, 'TP_SWCLK'), (34, 'TP_SWDIO')):
        pt = sh.p(core, pin, 4)
        tp = R(key)
        sh.wire(pt, (xl - 10.16, pt[1]))
        sh.place(tp, 1, xl - 10.16, pt[1], rot=90)
    tpg = R('TP_GND')
    pt = sh.p(core, 34, 4)
    sh.place(tpg, 1, xl - 22.86, pt[1] + 2.54, rot=0)
    sh.wire(sh.p(tpg, 1), (sh.p(tpg, 1)[0], sh.p(tpg, 1)[1] + 2.54))
    sh.rail('GND', (sh.p(tpg, 1)[0], sh.p(tpg, 1)[1] + 2.54))
    sh.text('RP2354B core: Raspberry Pi minimal design (crystal, core SMPS), RUN / BOOTSEL buttons, SWD pads',
            xc - 60.96, yc - 40.64, 2.0)

    # -- decoupling: +3V3 caps in a row between a +3V3 wire and a GND wire, DVDD caps the same
    def cap_row(keys, net, x0, y0):
        xs = [x0 + i * 7.62 for i in range(len(keys))]
        for xcap, key in zip(xs, keys):
            ref = R(key)
            sh.place(ref, 1, xcap, y0 + 3.81)
        sh.wire((x0 - 5.08, y0), (xs[-1], y0))
        sh.wire((x0 - 5.08, y0 + 10.16), (xs[-1], y0 + 10.16))
        for xcap in xs:
            sh.wire((xcap, y0 + 7.62), (xcap, y0 + 10.16))
            if xcap != xs[-1]:
                sh.junction((xcap, y0))
                sh.junction((xcap, y0 + 10.16))
        sh.rail(net, (x0 - 5.08, y0))
        sh.rail('GND', (x0 - 5.08, y0 + 10.16))
        if net == 'DVDD':
            sh.wire((xs[-1], y0), (xs[-1] + 5.08, y0))
            sh.flag('DVDD', (xs[-1] + 5.08, y0))

    iov = ['C_IOV%d' % n for n in D.RP_IOVDD_PINS] + ['C_QSPI', 'C_OTP', 'C_ADC', 'C_VREGIN', 'C_IOBULK']
    cap_row(iov, D.RAIL, xc - 50.8, yc - 22.86 - 2.54)
    cap_row(['C_DV%d' % n for n in D.RP_DVDD_PINS] + ['C_DVBULK'], 'DVDD', xc + 66.04, yc - 22.86 - 2.54)


def serialize(sh):
    items = []
    pwr = {'pwr': 0, 'flg': 0}

    def field(name, value, xpos, ypos, hide=False, justify=None):
        eff = ['effects', ['font', ['size', 1.27, 1.27]]]
        if justify:
            eff.append(['justify', justify])
        if hide:
            eff.append(['hide', 'yes'])
        return ['property', Q(name), Q(value), ['at', round(xpos, 4), round(ypos, 4), 0], eff]

    def inst(lib_id, xpos, ypos, rot, unit, ref, uuid_, fields, pins, bom=True, board=True):
        elem = ['symbol', ['lib_id', Q(lib_id)], ['at', xpos, ypos, rot], ['unit', unit],
                ['exclude_from_sim', 'no'], ['in_bom', 'yes' if bom else 'no'], ['on_board', 'yes' if board else 'no'],
                ['dnp', 'no'], ['uuid', uuid_]] + fields
        for num in pins:
            elem.append(['pin', Q(num), ['uuid', uid(ref, unit, 'pin', num)]])
        elem.append(['instances', ['project', Q(D.PROJECT), ['path', Q('/' + ROOT_UUID), ['reference', Q(ref)],
                                                                  ['unit', unit]]]])
        items.append(elem)

    for (ref, unit), val in sorted(sh.placed.items()):
        part = val['part']
        sym = sh.syms[part.lib_id]
        xpos, ypos, rot = val['x'], val['y'], val['rot']
        pins = sorted(sh.lib_pins(part.lib_id, unit))
        bx = [sh.p(ref, n, unit) for n in pins]
        top = min(b[1] for b in bx) - 2.54 if bx else ypos - 5
        left = min(b[0] for b in bx)
        right = max(b[0] for b in bx)
        cxp = (left + right) / 2
        just = None
        if part.lib_id == 'Frob:R_Pack04_Split':
            rpos, vpos = (xpos, ypos - 1.905), None
            if part.key in ('RN_PDL', 'RN_PDH'):
                rpos = None
        elif part.lib_id.startswith('Frob:'):
            body_top = top + 2.54 - 1.27 if rot == 0 else ypos
            rpos, vpos = (cxp, ypos - 3.81), (cxp, ypos - 6.35)
            if any(b[0] > xpos for b in bx) and not any(b[0] < xpos for b in bx):      # pins right only
                rpos, vpos = (xpos, ypos - 3.81), (xpos, ypos - 6.35)
            if unit > 1:
                vpos = None
            if part.lib_id in ('Frob:Socket2732_Pins1_12', 'Frob:Socket2732_Pins13_24'):
                rpos, just = (xpos + 7.62, ypos - 1.27), 'left'
                vpos = (xpos + 7.62, ypos + 1.27) if unit == 1 else None
        elif rot in (90, 270) or (part.lib_id.startswith('Device:D') and rot in (0, 180)):
            rpos, vpos = (xpos, ypos - 3.175), (xpos, ypos + 3.175)
        else:
            rpos, vpos, just = (xpos + 2.54, ypos - 1.27), (xpos + 2.54, ypos + 1.27), 'left'
        ds = part.datasheet or next((str(p[2]) for p in findall(sym, 'property') if p[1] == 'Datasheet'), '')
        fields = [field('Reference', ref, *(rpos or (xpos, ypos)), hide=rpos is None, justify=just),
                  field('Value', part.value, *(vpos or (xpos, ypos)), hide=vpos is None, justify=just),
                  field('Footprint', part.footprint, xpos, ypos, True), field('Datasheet', ds, xpos, ypos, True),
                  field('Description', part.desc, xpos, ypos, True)]
        for kval, val2 in (('MPN', part.mpn), ('Manufacturer', part.mfr), ('LCSC', part.lcsc)):
            if val2:
                fields.append(field(kval, val2, xpos, ypos, True))
        inst(part.lib_id, xpos, ypos, rot, unit, ref, uid(ref, unit), fields, pins, bom=part.bom)
    for net, xpos, ypos, rot in sh.rails:
        pwr['pwr'] += 1
        ref = '#PWR%03d' % pwr['pwr']
        down = (net == 'GND') == (rot == 0)
        vy = ypos + 5.08 if down else ypos - 3.81
        inst(S.rail_lib(net), xpos, ypos, rot, 1, ref, uid('rail', net, xpos, ypos),
             [field('Reference', ref, xpos, ypos, True), field('Value', net, xpos, vy),
              field('Footprint', '', xpos, ypos, True), field('Datasheet', '', xpos, ypos, True),
              field('Description', '', xpos, ypos, True)], ['1'], bom=False, board=False)
    for net, xpos, ypos in sh.flags:
        pwr['flg'] += 1
        ref = '#FLG%02d' % pwr['flg']
        inst('power:PWR_FLAG', xpos, ypos, 0, 1, ref, uid('flag', net),
             [field('Reference', ref, xpos, ypos, True), field('Value', 'PWR_FLAG', xpos, ypos - 3.81),
              field('Footprint', '', xpos, ypos, True), field('Datasheet', '', xpos, ypos, True),
              field('Description', '', xpos, ypos, True)], ['1'], bom=False, board=False)
    stroke = ['stroke', ['width', 0], ['type', 'default']]
    for first, second in sh.wires:
        items.append(['wire', ['pts', ['xy', first[0], first[1]], ['xy', second[0], second[1]]], stroke,
                      ['uuid', uid('w', first, second)]])
    for xpos, ypos in sorted(set(sh.junctions)):
        items.append(['junction', ['at', xpos, ypos], ['diameter', 0], ['color', 0, 0, 0, 0],
                      ['uuid', uid('j', xpos, ypos)]])
    for xpos, ypos in sh.ncs:
        items.append(['no_connect', ['at', xpos, ypos], ['uuid', uid('nc', xpos, ypos)]])
    for net, (xpos, ypos), ang in sh.labels:
        items.append(['label', Q(net), ['at', xpos, ypos, ang],
                      ['effects', ['font', ['size', 1.0, 1.0]], ['justify', 'left' if ang == 0 else 'right', 'bottom']],
                      ['uuid', uid('label', net)]])
    for sval, xpos, ypos, size in sh.texts:
        items.append(['text', Q(sval.replace('\n', '\\n')), ['exclude_from_sim', 'no'], ['at', xpos, ypos, 0],
                      ['effects', ['font', ['size', size, size]], ['justify', 'left', 'top']],
                      ['uuid', uid('text', xpos, ypos)]])
    used = sorted(sh.used)
    lib_symbols = ['lib_symbols'] + [sh.syms[k] for k in used]
    tb = ['title_block', ['title', Q(D.TITLE)], ['date', Q(DATE)], ['rev', Q('0')], ['company', Q('atari8-frob')],
          ['comment', 1, Q('Generated by hardware/tools/gen_sch.py from tools/design.py: edit those, not this file')],
          ['comment', 2, Q('Atari 800 right slot -> RP2354B -> 2732 socket for a 2600 EPROM board')]]
    return ['kicad_sch', ['version', 20250114], ['generator', Q('eeschema')], ['generator_version', Q('9.0')],
            ['uuid', Q(ROOT_UUID)], ['paper', Q('A2')], tb, lib_symbols] + items + \
        [['sheet_instances', ['path', Q('/'), ['page', Q('1')]]], ['embedded_fonts', 'no']]


def kicad_netlist(sch):
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'net.xml')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', sch, '-o', out],
                       check=True, capture_output=True)
        tree = parse(open(out).read())
    nets = {}
    for net in findall(find(tree, 'nets'), 'net'):
        name = str(find(net, 'name')[1]).lstrip('/')
        nodes = [(str(find(n, 'ref')[1]), str(find(n, 'pin')[1])) for n in findall(net, 'node')]
        nets[name] = sorted(nodes)
    return nets


def parity():
    want = {net: sorted(pads) for net, pads in D.nets().items()}
    have = kicad_netlist(SCH)
    have = {n: p for n, p in have.items() if not n.startswith('unconnected-')}
    want_sets = {frozenset(v): k for k, v in want.items()}
    bad = []
    for name, pads in have.items():
        key = frozenset(pads)
        if key not in want_sets:
            bad.append('schematic net %s %s matches no design net' % (name, pads))
        elif want_sets[key] != name and not name.startswith('Net-('):
            bad.append('schematic net %s is design net %s' % (name, want_sets[key]))
    have_sets = {frozenset(v) for v in have.values()}
    for name, pads in want.items():
        if frozenset(pads) not in have_sets:
            bad.append('design net %s %s not in the schematic' % (name, pads))
    return bad, len(have)


def write_library(syms):
    """Frob.kicad_sym: the project's own symbols (the schematic embeds copies; the library makes them editable)."""
    import copy
    out = ['kicad_symbol_lib', ['version', 20241209], ['generator', Q('frob_gen_sch')], ['generator_version', Q('1.0')]]
    for lib_id, sym in sorted(syms.items()):
        if lib_id.startswith('Frob:'):
            sym = copy.deepcopy(sym)
            sym[1] = Q(lib_id.split(':', 1)[1])
            out.append(sym)
    open(os.path.join(PRJ, D.LIB + '.kicad_sym'), 'w').write(dump(out) + '\n')
    # the stock symbols as the schematic embeds them (tools/audit/jlc/measure_rotations.py reads pin names here)
    cache = ['symcache'] + [sym for lib_id, sym in sorted(syms.items()) if not lib_id.startswith('Frob:')]
    open(os.path.join(HERE, 'symcache.sexpr'), 'w').write(dump(cache) + '\n')
    open(os.path.join(PRJ, 'sym-lib-table'), 'w').write(
        '(sym_lib_table\n  (version 7)\n  (lib (name "Frob")(type "KiCad")(uri "${KIPRJMOD}/Frob.kicad_sym")'
        '(options "")(descr "project symbols"))\n)\n')
    pro = os.path.join(PRJ, D.PROJECT + '.kicad_pro')
    if not os.path.exists(pro):
        import json
        json.dump({'meta': {'filename': D.PROJECT + '.kicad_pro', 'version': 3}}, open(pro, 'w'), indent=2)


def main():
    syms = S.all_symbols()
    write_library(syms)
    sh = layout(Sheet(syms))
    open(SCH, 'w').write(dump(serialize(sh)) + '\n')
    bad, count = parity()
    for line in bad:
        print('PARITY:', line)
    print('schematic: %d placed units, %d wires, %d nets; parity %s' % (len(sh.placed), len(sh.wires), count,
                                                                       'FAIL (%d)' % len(bad) if bad else 'ok'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
