#!/usr/bin/env python3
"""design.py (+ the schematic's symbol paths) -> Frob-Rev0.kicad_pcb: placed, outlined, planes, the RP2354B's supply
rings and Raspberry Pi's regulator corner drawn; routing is route.py's.

Board frame (u, v), mm: u east from the body's west edge, v south from its north edge; KiCad x = X0 + u,
y = Y0 + v.  The body is BODY_W x BODY_H; the tab (TAB_W x TAB_D, the fingers at its south end) hangs from its
south edge, centred.  Seen from F.Cu (the component side: it faces the 800's keyboard) with the tab down, finger
position 1 (A / 1) is at the east end (make_fp.py, README "Edge face").
"""
import copy, json, math, os, re, sys, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sexpr import parse, dump, find, findall, Q
import design as D
import gen_sch

PRJ = os.path.dirname(HERE)
PCB = os.path.join(PRJ, D.PROJECT + '.kicad_pcb')
PRO = os.path.join(PRJ, D.PROJECT + '.kicad_pro')
NS = uuid.UUID('9b2f7c41-3d5e-4a18-8c6b-1e0f4d2a7b93')

X0, Y0 = 100.0, 60.0
BODY_W, BODY_H = 53.8, 50.0
TAB_W, TAB_D = 39.8, 21.0
TAB_U0 = (BODY_W - TAB_W) / 2                  # 7.0
TIP_V = BODY_H + TAB_D                         # 71.0
TAB_CU = TIP_V                                 # the fingers' edge
CHAMFER = 0.5                                  # lead-in on the tab's two tip corners
FINGER_TOP = TIP_V - 7.0                       # the fingers' inner ends (make_fp: copper 0.6-7.0 in)
FIELD_TOP = TIP_V - 8.5                        # no pour, no via south of here on the tab (the mask window ends 7.5 in)
RP_AT = (27.0, 33.0, 90)

RING_DVDD, RING_3V3, STUB_3V3, STUB_DVDD = 2.75, 3.9, 3.35, 2.3      # FujiNet-ZX Rev0's, after Raspberry Pi's
REG_CUT = [(1.75, -4.6), (6.1, -4.6), (6.1, -10.3), (1.75, -10.3)]     # no F.Cu GND under the inductor (RP-local)
RP_KEEP = 4.45


def k(u, v):
    return round(X0 + u, 4), round(Y0 + v, 4)


def uid(*args):
    return Q(str(uuid.uuid5(NS, '/'.join(str(a) for a in args))))


def rot_pt(xpos, ypos, rot):
    """KiCad's rotation (CCW on screen, y down)."""
    rad = math.radians(rot)
    return xpos * math.cos(rad) + ypos * math.sin(rad), -xpos * math.sin(rad) + ypos * math.cos(rad)


# ---- placement: key -> (u, v, rot); the RP macro relative to the RP (board frame, RP at rotation 90) -------------
RP_MACRO = [
    # the supply decoupling sits beyond the escape fans (rp_escape.py), in the four corners: each cap reaches its
    # rail through the In2 plane (+3V3) or the router (DVDD), within 14 mm of its pin
    ('C_IOV41', 8.0, -12.0, 0), ('C_IOV50', 10.2, -12.0, 0),                      # north-east
    ('C_IOV60', -7.4, -12.0, 0), ('C_ADC', -10.6, -12.0, 0), ('C_QSPI', -13.0, -11.0, 90),  # north-west
    ('C_IOV76', -10.4, 7.2, 0), ('C_IOV5', -10.4, 8.8, 0),                        # south-west
    ('C_DV10', -12.4, -3.6, 0), ('C_DV32', -12.4, -2.2, 0), ('C_DV51', -12.4, -0.8, 0),   # west, by the graft
    ('C_IOV15', 11.0, 9.6, 0), ('C_IOV24', 13.2, 9.6, 0), ('C_IOV29', 11.0, 11.2, 0),  # south-east
    ('C_IOBULK', 13.6, 11.4, 0),
    # the crystal: FujiNet-ISA / ZX Rev0's corner (R_XOUT 0402 in XOUT's own lane)
    ('R_XOUT', 6.6, -0.2, 0), ('Y_RP', 11.7, -0.2, 0), ('C_XIN', 10.6, 3.2, 270), ('C_XOUT', 15.4, -1.05, 0),
]
PLACE_UV = {
    'J_SLOT': (BODY_W / 2, TIP_V, 0),
    'J_SOCKA': (22.86, 18.0, 90),               # socket pins 1-12, pin 1 west
    'J_SOCKB': (22.86 + 27.94, 18.0 - 15.24, 270),   # socket pins 13-24: header pin 1 (socket 13) east
    'J_USB': (7.0, 3.19, 180),                  # opening north, the edge at its local y 3.19
    'U_541': (29.2, 10.4, 0), 'C_541': (34.9, 7.8, 90),
    'RN_PDL': (23.6, 8.2, 0), 'RN_PDH': (23.6, 12.6, 0),
    'R_SNSH': (36.8, 8.2, 90), 'R_SNSL': (36.8, 12.0, 90), 'C_VCSVCC': (19.2, 6.0, 90),
    'RN_VCSL': (42.6, 37.0, 0), 'RN_VCSH': (40.6, 28.0, 0),
    'RN_A8L': (29.2, 46.2, 90), 'RN_A8H': (33.4, 46.2, 90),
    'U_ESD': (7.0, 11.2, 0), 'R_CC1': (2.3, 11.0, 90), 'R_CC2': (11.6, 11.0, 90), 'R_VBUS': (11.6, 14.4, 90),
    'D_USB': (4.6, 16.4, 0), 'D_A8': (4.6, 20.6, 0), 'D_VCS': (4.6, 24.8, 0),
    'U_LDO': (11.6, 20.4, 0), 'C_VIN': (11.6, 24.6, 90), 'C_LDOIN': (14.0, 24.6, 90), 'C_LDOOUT': (14.6, 18.0, 90),
    'SW_RUN': (5.0, 31.6, 0), 'SW_BOOTSEL': (5.0, 38.4, 0),
    'R_RUN': (10.6, 29.2, 90), 'R_SS': (12.6, 36.0, 90), 'R_BSEL': (10.6, 36.0, 90),
    'D_LED': (43.2, 21.6, 0), 'R_LED': (43.2, 24.0, 0), 'TP_GP35': (47.2, 22.6, 0),
    'TP_SWCLK': (50.8, 31.8, 0), 'TP_SWDIO': (50.8, 34.6, 0), 'TP_RUN': (50.8, 37.4, 0), 'TP_GND': (50.8, 40.2, 0),
    'C_A85V': (10.4, 45.8, 90),
}
FIDUCIALS = [(2.0, 47.0), (51.8, 47.0), (51.8, 13.0)]


def placement():
    place = {}
    ru, rv, rrot = RP_AT
    place['U_RP'] = (ru, rv, rrot)
    for key, du, dv, rot in RP_MACRO:
        place[key] = (round(ru + du, 4), round(rv + dv, 4), rot)
    for key, val in PLACE_UV.items():
        place[key] = val
    graft = parse(open(os.path.join(HERE, 'rpi_core_graft.sexpr')).read())
    for elem in graft[1:]:
        if elem[0] == 'part':
            at = find(elem, 'at')
            du, dv = rot_pt(float(at[1]), float(at[2]), rrot)
            place[str(elem[1])] = (round(ru + du, 4), round(rv + dv, 4), (float(at[3]) + rrot) % 360)
    missing = [p.key for p in D.PARTS if p.key not in place]
    assert not missing, 'unplaced: %s' % missing
    return place, graft


def rp_xy(local_x, local_y):
    ru, rv, rrot = RP_AT
    du, dv = rot_pt(local_x, local_y, rrot)
    return k(ru + du, rv + dv)


# ---- footprints ----------------------------------------------------------------------------------------------------
def load_fp(name):
    return parse(open(os.path.join(PRJ, D.LIB + '.pretty', name + '.kicad_mod')).read())


SMALL = re.compile(r'_0603_|_0805_|0402|SOT-23|R_Array|AOTA|Crystal_SMD|TestPoint|D_SMA|LED_0603')


def sym_path(part):
    units = sorted(u for (r, u) in SYMBOL_UNITS if r == part.ref)
    return '/' + gen_sch.uid(part.ref, units[0])


SYMBOL_UNITS = set()
SCH_NET = {}        # design.py net -> the schematic's net name ('/XIN' for a label-named net, 'GND' for a rail)
SCH_NC = {}         # (ref, pad) -> the schematic's 'unconnected-(...)' net of a no-connect pin


def NET(name):
    return SCH_NET.get(name, name) if name else name


def load_sch_nets():
    import subprocess, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', gen_sch.SCH, '-o', out],
                       check=True, capture_output=True)
        tree = parse(open(out).read())
    by_pads = {}
    for net in findall(find(tree, 'nets'), 'net'):
        pads = frozenset((str(find(n, 'ref')[1]), str(find(n, 'pin')[1])) for n in findall(net, 'node'))
        by_pads[pads] = str(find(net, 'name')[1])
    for name, pads in D.nets().items():
        SCH_NET[name] = by_pads[frozenset(pads)]
    for pads, name in by_pads.items():
        if name.startswith('unconnected-') and len(pads) == 1:
            SCH_NC[next(iter(pads))] = name
SCH_FIELDS = {}     # ref -> {field: value} as the schematic has them (parity compares them)


def instance(part, xpos, ypos, rot):
    footprint = load_fp(part.footprint.split(':')[1])
    out = ['footprint', Q(part.footprint), ['layer', Q('F.Cu')], ['uuid', uid(part.ref)],
           ['at', xpos, ypos, rot] if rot else ['at', xpos, ypos]]
    for key in ('descr', 'tags'):
        node = find(footprint, key)
        if node:
            out.append(node)
    fields = {'Reference': part.ref, 'Value': part.value, 'Footprint': part.footprint,
              'Datasheet': SCH_FIELDS.get(part.ref, {}).get('Datasheet', part.datasheet or ''),
              'Description': part.desc}
    for key, val in (('MPN', part.mpn), ('Manufacturer', part.mfr), ('LCSC', part.lcsc)):
        if val:
            fields[key] = val
    done = set()
    for prop in findall(footprint, 'property'):
        key = str(prop[1])
        if key in fields:
            prop = copy.deepcopy(prop)
            prop[2] = Q(fields[key])
            at = find(prop, 'at')
            ang = (float(at[3]) if len(at) > 3 else 0) + rot
            at[:] = ['at', float(at[1]), float(at[2]), ang % 360]
            prop = [e for e in prop if not (isinstance(e, list) and e and e[0] == 'uuid')]
            prop.insert(3, ['uuid', uid(part.ref, 'prop', key)])
            if key == 'Reference' and SMALL.search(part.footprint):
                prop = [e for e in prop if not (isinstance(e, list) and e and e[0] == 'effects')]
                prop.append(['effects', ['font', ['size', 0.7, 0.7], ['thickness', 0.12]]])
            out.append(prop)
            done.add(key)
    for key, val in fields.items():
        if key not in done:
            out.append(['property', Q(key), Q(val), ['at', 0, 0, rot], ['layer', Q('F.Fab')], ['hide', 'yes'],
                        ['uuid', uid(part.ref, 'prop', key)], ['effects', ['font', ['size', 1, 1], ['thickness', 0.15]]]])
    out += [['path', Q(sym_path(part))], ['sheetname', Q('/')], ['sheetfile', Q(D.PROJECT + '.kicad_sch')]]
    attr = find(footprint, 'attr')
    attr = list(attr) if attr else ['attr', 'smd']
    if not part.bom and 'exclude_from_bom' not in attr:
        attr.append('exclude_from_bom')
    out.append(attr)
    for elem in footprint[2:]:
        if not isinstance(elem, list) or not elem:
            continue
        if elem[0] in ('version', 'generator', 'generator_version', 'layer', 'descr', 'tags', 'property', 'attr',
                       'uuid', 'embedded_fonts'):
            continue
        elem = copy.deepcopy(elem)
        if elem[0] == 'fp_text':
            at = find(elem, 'at')
            ang = (float(at[3]) if len(at) > 3 else 0) + rot
            at[:] = ['at', float(at[1]), float(at[2]), ang % 360]
        elif elem[0] == 'pad':
            at = find(elem, 'at')
            ang = (float(at[3]) if len(at) > 3 else 0) + rot
            at[:] = ['at', float(at[1]), float(at[2])] + ([ang % 360] if ang % 360 else [])
            elem = [e for e in elem if not (isinstance(e, list) and e and e[0] in ('net', 'uuid'))]
            num = str(elem[1])
            if num and elem[2] != 'np_thru_hole':
                if num not in part.pins:
                    raise SystemExit('%s pad %s has no pin in design.py' % (part.ref, num))
                net = NET(part.pins[num]) or SCH_NC.get((part.ref, num))
                if net:
                    elem.append(['net', Q(net)])
            elem.append(['uuid', uid(part.ref, 'pad', num, len(out))])
        elif elem[0] == 'model':
            pass
        out.append(elem)
    out.append(['embedded_fonts', 'no'])
    return out


def board_only(name, fpname, xpos, ypos, desc):
    footprint = load_fp(fpname)
    out = ['footprint', Q('%s:%s' % (D.LIB, fpname)), ['layer', Q('F.Cu')], ['uuid', uid(name)], ['at', xpos, ypos]]
    out.append(['property', Q('Reference'), Q(name), ['at', 0, -1.5, 0], ['layer', Q('F.Fab')], ['hide', 'yes'],
                ['uuid', uid(name, 'ref')], ['effects', ['font', ['size', 0.8, 0.8], ['thickness', 0.12]]]])
    out.append(['property', Q('Value'), Q(desc), ['at', 0, 1.5, 0], ['layer', Q('F.Fab')], ['hide', 'yes'],
                ['uuid', uid(name, 'val')], ['effects', ['font', ['size', 0.8, 0.8], ['thickness', 0.12]]]])
    out.append(['attr', 'smd', 'board_only', 'exclude_from_pos_files', 'exclude_from_bom'])
    for elem in footprint[2:]:
        if isinstance(elem, list) and elem and elem[0] in ('pad', 'fp_circle', 'fp_line', 'fp_rect', 'fp_poly'):
            elem = copy.deepcopy(elem)
            if elem[0] == 'pad':
                elem = [e for e in elem if not (isinstance(e, list) and e and e[0] in ('net', 'uuid'))]
                elem.append(['uuid', uid(name, 'pad')])
            out.append(elem)
    out.append(['embedded_fonts', 'no'])
    return out


# ---- copper primitives ---------------------------------------------------------------------------------------------
def seg(start, end, width, layer, net, key, locked=True):
    out = ['segment', ['start', start[0], start[1]], ['end', end[0], end[1]], ['width', width], ['layer', Q(layer)]]
    if locked:
        out.append(['locked', 'yes'])
    return out + [['net', Q(NET(net))], ['uuid', uid('seg', *key)]]


def via(pt, net, key, size=0.6, drill=0.3):
    return ['via', ['at', pt[0], pt[1]], ['size', size], ['drill', drill], ['layers', Q('F.Cu'), Q('B.Cu')],
            ['locked', 'yes'], ['net', Q(NET(net))], ['uuid', uid('via', *key)]]


def zone(name, net, layers, pts, priority=0, clearance=0.25, min_thick=0.25, solid=False, keepout=None):
    lay = ['layers'] + [Q(l) for l in layers] if len(layers) > 1 else ['layer', Q(layers[0])]
    out = ['zone', ['net', Q(NET(net) or '')], ['net_name', Q(NET(net) or '')], lay, ['uuid', uid('zone', name)],
           ['name', Q(name)], ['hatch', 'edge', 0.5]]
    if priority:
        out.append(['priority', priority])
    out.append(['connect_pads', 'yes' if solid else None, ['clearance', clearance]] if solid else
               ['connect_pads', ['clearance', clearance]])
    out[-1] = [e for e in out[-1] if e is not None]
    out += [['min_thickness', min_thick], ['filled_areas_thickness', 'no']]
    if keepout:
        out.append(['keepout'] + [[kk, vv] for kk, vv in keepout.items()])
        out.append(['placement', ['enabled', 'no'], ['sheetname', Q('')]])
    else:
        out.append(['fill', 'yes', ['thermal_gap', 0.3], ['thermal_bridge_width', 0.4],
                    ['island_removal_mode', 0 if name.endswith(('_In1', '_In2')) else 1]])
    out.append(['polygon', ['pts'] + [['xy', x, y] for x, y in pts]])
    return out


def outline_uv():
    """The board outline (u, v), clockwise from the body's north-west corner."""
    t0, t1 = TAB_U0, TAB_U0 + TAB_W
    return [(0, 0), (BODY_W, 0), (BODY_W, BODY_H), (t1, BODY_H), (t1, TIP_V - CHAMFER), (t1 - CHAMFER, TIP_V),
            (t0 + CHAMFER, TIP_V), (t0, TIP_V - CHAMFER), (t0, BODY_H), (0, BODY_H)]


def outline():
    pts = [k(u, v) for u, v in outline_uv()]
    out = []
    for idx, (first, second) in enumerate(zip(pts, pts[1:] + pts[:1])):
        out.append(['gr_line', ['start', first[0], first[1]], ['end', second[0], second[1]],
                    ['stroke', ['width', 0.1], ['type', 'default']], ['layer', Q('Edge.Cuts')], ['uuid', uid('edge', idx)]])
    return out


def inset(pts, pull):
    """A polygon pulled in by `pull` (axis-aligned outline: move each vertex along its two edges' normals)."""
    out = []
    num = len(pts)
    for idx in range(num):
        prev, cur, nxt = pts[idx - 1], pts[idx], pts[(idx + 1) % num]
        def normal(a, b):
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            return (-dy / ln, dx / ln)            # clockwise outline in y-down frame: inward is to the right
        n1, n2 = normal(prev, cur), normal(cur, nxt)
        nx, ny = n1[0] + n2[0], n1[1] + n2[1]
        dot = n1[0] * n2[0] + n1[1] * n2[1]
        scale = pull / (1 + dot) if (1 + dot) > 1e-9 else pull
        out.append((round(cur[0] + nx * scale, 4), round(cur[1] + ny * scale, 4)))
    return out


# ---- the RP2354B: rings, stubs, graft ------------------------------------------------------------------------------
def fp_pads(fp_elem):
    """[(num, net, x, y)] absolute, for a placed footprint sexpr."""
    at = find(fp_elem, 'at')
    fx, fy = float(at[1]), float(at[2])
    rot = float(at[3]) if len(at) > 3 else 0.0
    out = []
    for pad in findall(fp_elem, 'pad'):
        pat = find(pad, 'at')
        dx, dy = rot_pt(float(pat[1]), float(pat[2]), rot)
        net = find(pad, 'net')
        out.append((str(pad[1]), str(net[1]) if net else None, round(fx + dx, 4), round(fy + dy, 4)))
    return out


def rp_support(rp_fp):
    """F.Cu under the RP2354B (Raspberry Pi's minimal design, sized for the QFN-80, as FujiNet-ZX Rev0): a DVDD
    ring round the exposed pad and a +3V3 ring round that; every supply pin stubs inward to its ring; the +3V3 ring
    drops to In2 through a via at each corner; the DVDD ring joins the graft's DVDD vias through a via and a B.Cu
    link."""
    ru, rv, rrot = RP_AT
    cx, cy = k(ru, rv)
    items, zones = [], []
    for num, net, x, y in fp_pads(rp_fp):
        if net not in (NET(D.RAIL), NET('DVDD')) or num in ('81', '65', ''):
            continue
        lx, ly = rot_pt(x - cx, y - cy, -rrot)
        rval = STUB_3V3 if net == NET(D.RAIL) else STUB_DVDD
        end = (math.copysign(rval, lx), ly) if abs(lx) > abs(ly) else (lx, math.copysign(rval, ly))
        items.append(seg((x, y), rp_xy(*end), 0.2, 'F.Cu', net, ('rpstub', num)))
    sq = lambda h: [rp_xy(x, y) for x, y in ((-h, -h), (h, -h), (h, h), (-h, h))]
    zones.append(zone('rp_dvdd_ring', 'DVDD', ['F.Cu'], sq(RING_DVDD), priority=9, clearance=0.15, min_thick=0.2))
    zones.append(zone('rp_3v3_ring', D.RAIL, ['F.Cu'], sq(RING_3V3), priority=8, clearance=0.15, min_thick=0.2))
    cval = (RING_DVDD + 0.15 + RING_3V3) / 2
    for idx, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        items.append(via(rp_xy(sx * cval, sy * cval), D.RAIL, ('rp3v3v', idx)))
    gv = sorted((float(find(e, 'at')[1]), float(find(e, 'at')[2])) for e in GRAFT[1:]
                if e[0] == 'via' and str(find(e, 'net')[1]) == 'DVDD')
    assert len(gv) == 2 and abs(gv[0][0] - gv[1][0]) < 1e-6, gv
    gap_x = gv[0][0]
    first = (gap_x, -STUB_DVDD)
    items.append(via(rp_xy(*first), 'DVDD', ('rpdvv',)))
    items.append(seg(rp_xy(*first), rp_xy(gap_x, min(v[1] for v in gv)), 0.6, 'B.Cu', 'DVDD', ('rpdvb',)))
    # the exposed pad: a 3 x 3 grid of GND vias
    for ix in (-1, 0, 1):
        for iy in (-1, 0, 1):
            items.append(via(rp_xy(ix * 1.1, iy * 1.1), 'GND', ('ep', ix, iy)))
    return items, zones


GRAFT = parse(open(os.path.join(HERE, 'rpi_core_graft.sexpr')).read())
GRAFT_NET = {'+3V3_RP': D.RAIL}


def graft_copper():
    items, zones = [], []
    gnet = lambda e: GRAFT_NET.get(str(find(e, 'net')[1]), str(find(e, 'net')[1]))
    for idx, elem in enumerate(GRAFT[1:]):
        if elem[0] == 'segment':
            s, e = find(elem, 'start'), find(elem, 'end')
            items.append(seg(rp_xy(float(s[1]), float(s[2])), rp_xy(float(e[1]), float(e[2])),
                             float(find(elem, 'width')[1]), 'F.Cu', gnet(elem), ('graft', idx)))
        elif elem[0] == 'via':
            at = find(elem, 'at')
            items.append(via(rp_xy(float(at[1]), float(at[2])), gnet(elem), ('graft', idx),
                             float(find(elem, 'size')[1]), max(0.3, float(find(elem, 'drill')[1]))))
        elif elem[0] == 'zone':
            pts = [rp_xy(float(p[1]), float(p[2])) for p in find(elem, 'pts')[1:]]
            zones.append(zone('rpi_graft_%d' % idx, gnet(elem), ['F.Cu'], pts, priority=int(find(elem, 'priority')[1]) + 10,
                              clearance=float(find(elem, 'clearance')[1]), min_thick=float(find(elem, 'min_thickness')[1]),
                              solid=True))
    for elem in GRAFT[1:]:
        if elem[0] == 'part':
            key = str(elem[1])
            want = {str(o[0]): GRAFT_NET.get(str(o[1]), str(o[1])) for o in find(elem, 'pads')[1:]}
            have = dict(D.BY_KEY[key].pins)
            assert want == have, ('graft %s: reference pads %s, design.py %s' % (key, want, have))
    return items, zones


def dvdd_links(fps):
    """The three DVDD capacitors west of the regulator corner: their DVDD pads joined on F.Cu, a via, B.Cu east
    to the graft's DVDD via (drawn: the router found no way to the core rail from the corners)."""
    ru, rv, _r = RP_AT
    pads = []
    for key in ('C_DV10', 'C_DV32', 'C_DV51'):
        p1 = next((x, y) for num, net, x, y in fp_pads(fps[key]) if num == '1')
        pads.append(p1)
    pads.sort(key=lambda p: p[1])
    out = [seg(a, b, 0.3, 'F.Cu', 'DVDD', ('dvj', i)) for i, (a, b) in enumerate(zip(pads, pads[1:]))]
    gx, gy = k(ru - 7.3, rv - 1.5)
    vpt = (pads[1][0] + 0.9, gy)
    out.append(seg(pads[1], (pads[1][0], gy), 0.3, 'F.Cu', 'DVDD', ('dvj', 'm')) if pads[1][1] != gy else None)
    out.append(seg((pads[1][0], gy), vpt, 0.3, 'F.Cu', 'DVDD', ('dvj', 'v')))
    out.append(via(vpt, 'DVDD', ('dvv',)))
    out.append(seg(vpt, (gx, gy), 0.4, 'B.Cu', 'DVDD', ('dvb',)))
    return [o for o in out if o]


def xin_link():
    """XIN (pin 30) to the crystal: out of its pad, a jog into IOVDD 29's free lane (29 stubs inward), under R_XOUT
    (XOUT's own lane), east to the crystal's XIN pad and on to C_XIN (FujiNet-ZX Rev0's corner, drawn)."""
    pts = [(4.95, 0.2), (5.6, 0.2), (6.0, 0.6), (10.6, 0.6), (10.6, 0.65), (10.6, 2.4)]
    pts = [rp_xy(*rot_pt(x, y, -RP_AT[2])) for x, y in pts]
    return [seg(a, b, 0.2, 'F.Cu', 'XIN', ('xin', i)) for i, (a, b) in enumerate(zip(pts, pts[1:])) if a != b]


# ---- texts ---------------------------------------------------------------------------------------------------------
def text(sval, u, v, layer, size=1.0, rot=0, key=None, justify=None):
    x, y = k(u, v)
    eff = ['effects', ['font', ['size', size, size], ['thickness', round(size * 0.15, 3)]]]
    if layer.startswith('B.'):
        eff.append(['justify', 'mirror'] + ([justify] if justify else []))
    elif justify:
        eff.append(['justify', justify])
    return ['gr_text', Q(sval), ['at', x, y, rot] if rot else ['at', x, y], ['layer', Q(layer)],
            ['uuid', uid('text', key or sval)], eff]


def silk():
    return [
        text('atari8-frob Rev0', 26.9, 56.4, 'F.SilkS', 1.2),
        text('THIS FACE (A-S) TOWARD THE KEYBOARD', 26.9, 58.6, 'F.SilkS', 0.9),
        text('Atari 800 RIGHT slot only', 26.9, 60.4, 'F.SilkS', 0.8),
        text('1-15 FACE: TOWARD THE BACK OF THE 800', 26.9, 58.6, 'B.SilkS', 0.9),
        text('2732: plug pin 1 to pin 1', 38.4, 15.5, 'F.SilkS', 0.8, key='sock'),
        text('1', 22.86, 15.6, 'F.SilkS', 0.8, key='pin1'),
        text('24', 22.86, 5.1, 'F.SilkS', 0.8, key='pin24'),
        text('12', 50.8, 15.6, 'F.SilkS', 0.8, key='pin12'),
        text('13', 50.8, 5.1, 'F.SilkS', 0.8, key='pin13'),
        text('USB: firmware (BOOTSEL)', 7.0, 9.4, 'F.SilkS', 0.6, key='usb') if False else None,
        text('RUN', 5.0, 34.9, 'F.SilkS', 0.8, key='run'),
        text('BOOTSEL', 5.0, 41.7, 'F.SilkS', 0.8, key='bootsel'),
        text('SWCLK', 48.8, 31.8, 'F.SilkS', 0.8, key='tpc', justify='right'),
        text('SWDIO', 48.8, 34.6, 'F.SilkS', 0.8, key='tpd', justify='right'),
        text('RUN', 48.8, 37.4, 'F.SilkS', 0.8, key='tpr', justify='right'),
        text('GND', 48.8, 40.2, 'F.SilkS', 0.8, key='tpg', justify='right'),
    ]


# ---- project: rules, net classes -----------------------------------------------------------------------------------
NETCLASSES = [  # name, clearance, track, via, drill, nets
    ('PWR', 0.2, 0.4, 0.6, 0.3, [D.VIN, 'A8_5V', 'VCS_VCC', 'VBUS', D.RAIL]),
    ('USB', 0.15, 0.25, 0.6, 0.3, ['USB_DP', 'USB_DM', 'RP_USB_DP', 'RP_USB_DM']),
]


def configure_project():
    tmpl = os.path.expanduser('~/Workspace/fujinet-hardware/Sinclair-ZX-Spectrum/FujiNet-ZX-Rev0/FujiNet-ZX-Rev0.kicad_pro')
    pro = json.load(open(PRO)) if os.path.exists(PRO) and 'board' in json.load(open(PRO)) else json.load(open(tmpl))
    pro['meta']['filename'] = D.PROJECT + '.kicad_pro'
    rules = pro['board']['design_settings']['rules']
    rules.update({'min_clearance': 0.12, 'min_copper_edge_clearance': 0.3, 'min_track_width': 0.1,
                  'min_via_diameter': 0.5, 'min_through_hole_diameter': 0.25, 'min_hole_clearance': 0.25,
                  'min_hole_to_hole': 0.25, 'min_via_annular_width': 0.125, 'solder_mask_min_width': 0.0,
                  'solder_mask_clearance': 0.0, 'solder_mask_to_copper_clearance': 0.0})
    pro['board']['design_settings'].setdefault('rule_severities', {})['solder_mask_bridge'] = 'warning'
    pro['board']['design_settings']['drc_exclusions'] = []
    ns = pro['net_settings']
    base = dict(ns['classes'][0])
    base.update({'name': 'Default', 'clearance': 0.15, 'track_width': 0.2, 'via_diameter': 0.6, 'via_drill': 0.3})
    classes, patterns = [base], []
    for idx, (name, clr, tw, vd, vdr, nets) in enumerate(NETCLASSES):
        c = dict(base)
        c.update({'name': name, 'clearance': clr, 'track_width': tw, 'via_diameter': vd, 'via_drill': vdr,
                  'priority': idx})
        classes.append(c)
        patterns += [{'netclass': name, 'pattern': NET(n)} for n in nets]
    ns['classes'] = classes
    ns['netclass_patterns'] = patterns
    ns['netclass_assignments'] = None
    pro['sheets'] = [[gen_sch.ROOT_UUID, 'Root']]
    pro.setdefault('schematic', {})['top_level_sheets'] = [{'filename': D.PROJECT + '.kicad_sch', 'name': D.PROJECT,
                                                            'uuid': gen_sch.ROOT_UUID}]
    pro.setdefault('pcbnew', {}).setdefault('last_paths', {})['specctra_dsn'] = ''
    pro['boards'] = []
    json.dump(pro, open(PRO, 'w'), indent=2)
    open(PRO, 'a').write('\n')
    open(os.path.join(PRJ, D.PROJECT + '.kicad_dru'), 'w').write(
        '(version 1)\n'
        '(rule "default_clearance"\n\t(constraint clearance (min 0.12mm)))\n'
        '(rule "gnd_solid_under_ics"\n'
        "\t(condition \"A.NetName == 'GND' && (A.memberOfFootprint('%s') || A.memberOfFootprint('%s'))\")\n"
        '\t(constraint zone_connection solid))\n'
        % (D.KEY['U_RP'], D.KEY['U_LDO']))


def main():
    # the schematic's symbol units (their uuids are the footprints' paths)
    tree = parse(open(gen_sch.SCH).read())
    for sym in findall(tree, 'symbol'):
        inst = find(find(find(sym, 'instances'), 'project'), 'path')
        ref = str(find(inst, 'reference')[1])
        if not ref.startswith('#'):
            SYMBOL_UNITS.add((ref, int(find(sym, 'unit')[1])))
            SCH_FIELDS[ref] = {str(p[1]): str(p[2]) for p in findall(sym, 'property')}
    load_sch_nets()
    place, _graft = placement()
    board = parse(open(os.path.join(HERE, 'pcb_header.sexpr')).read())
    find(board, 'general')[1:] = [['thickness', 1.6], ['legacy_teardrops', 'no']]
    items = []
    fps = {}
    for part in D.PARTS:
        u, v, rot = place[part.key]
        x, y = k(u, v)
        fps[part.key] = instance(part, x, y, rot)
        items.append(fps[part.key])
    for idx, (u, v) in enumerate(FIDUCIALS):
        items.append(board_only('FID%d' % (idx + 1), 'Fiducial_1mm_Mask2mm', *k(u, v), 'fiducial'))
    items += outline()
    rp_items, rp_zones = rp_support(fps['U_RP'])
    g_items, g_zones = graft_copper()
    items += rp_items + g_items + xin_link() + dvdd_links(fps)
    # the In1 GND plane, stopping short of the tab's bevelled tip (In2 is a routing layer; route.py pours +3V3 there)
    plane = inset([k(u, v) for u, v in outline_uv()[:4]] +
                  [k(TAB_U0 + TAB_W, FIELD_TOP), k(TAB_U0, FIELD_TOP)] + [k(u, v) for u, v in outline_uv()[8:]], 0.3)
    items.append(zone('GND_In1', 'GND', ['In1.Cu'], plane, clearance=0.25))
    items += rp_zones + g_zones
    # the finger field: no pours, no vias on any layer (tracks: the finger stubs only)
    field = [k(TAB_U0 - 0.5, FIELD_TOP), k(TAB_U0 + TAB_W + 0.5, FIELD_TOP), k(TAB_U0 + TAB_W + 0.5, TIP_V + 0.5),
             k(TAB_U0 - 0.5, TIP_V + 0.5)]
    items.append(zone('finger_field', None, ['F.Cu', 'B.Cu', 'In1.Cu', 'In2.Cu'], field,
                      keepout={'tracks': 'allowed', 'vias': 'not_allowed', 'pads': 'allowed', 'copperpour': 'not_allowed',
                               'footprints': 'allowed'}))
    items += [t for t in silk() if t]
    board += items
    board.append(['embedded_fonts', 'no'])
    open(PCB, 'w').write(dump(board) + '\n')
    configure_project()
    print('board: %d footprints, outline %.1f x %.1f (+ tab %.1f x %.1f)' % (len(fps), BODY_W, BODY_H, TAB_W, TAB_D))


if __name__ == '__main__':
    main()
