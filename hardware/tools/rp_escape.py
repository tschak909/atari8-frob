#!/usr/bin/env python3
"""Escape fans for the RP2354B, drawn before routing (FujiNet-ZX Rev0's method): every signal pin gets a locked F.Cu
stub, a 45-degree spread to 0.8 mm pitch and a via outside the pad square, so Freerouting only joins vias.  Its own
fan-out walls 0.4 mm-pitch pins in.  A fan DRC finds in a clearance or short (a part in its way) is taken back and
left to the router.

GROUPS (board frame round the RP at rotation 90, y south): pins taken from the anchor, the side's outward normal,
the lateral direction the group spreads in, the anchor's lateral offset, and the odd tracks that take the inner via
row instead of the outer.

Usage: python3 tools/rp_escape.py
"""
import json, math, os, re, subprocess, sys, tempfile, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sexpr import parse, dump, find, findall, Q
import design as D
import gen_pcb as G

GROUPS = [
    ([33, 34, 35, 36, 37, 38, 39, 40], (1, 0), (0, -1), 0.0, (1,)),        # east, upper: north, over the crystal
    ([28, 27, 26, 25, 23, 22, 21], (1, 0), (0, 1), 0.4, (1, 3, 5)),        # east, lower: south, past C_XIN
    ([49, 48, 47, 46, 45, 44, 43, 42], (0, -1), (1, 0), 0.4, ()),          # north, east half: east
    ([52, 53, 54, 55, 56, 57, 58], (0, -1), (-1, 0), 0.4, ()),             # north, west half: west
    ([11, 9, 8, 7, 6, 4, 3, 2, 1], (0, 1), (-1, 0), 0.0, (7,)),            # south, west half: west
    ([12, 13, 14, 16, 17, 18, 19, 20], (0, 1), (1, 0), 0.4, ()),           # south, east half: east
    ([77, 78, 79, 80], (-1, 0), (0, 1), 0.4, ()),                          # west, GPIO0-3: south
    ([75], (-1, 0), (0, 1), 0.0, ()),                                      # west, QSPI_SS
]
PAD_END = 5.35
VIA_D, VIA_DRILL = 0.6, 0.3


def rp_pads(board):
    ref = D.KEY['U_RP']
    fp = next(e for e in board if isinstance(e, list) and e and e[0] == 'footprint'
              and any(p[1] == 'Reference' and str(p[2]) == ref for p in findall(e, 'property')))
    return {num: (net, x, y) for num, net, x, y in G.fp_pads(fp)}


def fans(board, width=0.2):
    cx, cy = G.k(G.RP_AT[0], G.RP_AT[1])
    pad = rp_pads(board)
    out = {}
    for pins, (nx, ny), (lx, ly), off, even in GROUPS:
        net0, fx, fy = pad[str(pins[0])]
        lat0 = (fx - cx) * lx + (fy - cy) * ly
        last = len(pins) - 1
        r1 = PAD_END + 0.3
        for idx, num in enumerate(pins):
            net, px, py = pad[str(num)]
            if not net:
                continue
            lat = (px - cx) * lx + (py - cy) * ly
            final = lat0 + off + 0.8 * idx
            shift = abs(final - lat)
            refs = r1 + 0.4 * (last - idx)
            re_ = refs + shift
            via_r = re_ + (0.6 if (idx % 2 == 0 or idx in even) else 1.4)
            pt = lambda r, l: (round(cx + nx * r + lx * l, 4), round(cy + ny * r + ly * l, 4))
            pts = [(round(px, 4), round(py, 4)), pt(refs, lat), pt(re_, final), pt(via_r, final)]
            items = []
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                if (x0, y0) != (x1, y1):
                    items.append(['segment', ['start', x0, y0], ['end', x1, y1], ['width', width], ['layer', Q('F.Cu')],
                                  ['locked', 'yes'], ['net', Q(net)], ['uuid', Q(str(uuid.uuid4()))]])
            items.append(['via', ['at', pts[-1][0], pts[-1][1]], ['size', VIA_D], ['drill', VIA_DRILL],
                          ['layers', Q('F.Cu'), Q('B.Cu')], ['locked', 'yes'], ['net', Q(net)],
                          ['uuid', Q(str(uuid.uuid4()))]])
            out[net] = items
    return out


def all_pads(board):
    """[(ref, num, net, x, y, hw, hh, layers, thru, fp_xy)] absolute, pad half-sizes turned with the footprint."""
    out = []
    for fp in board:
        if not (isinstance(fp, list) and fp and fp[0] == 'footprint'):
            continue
        at = find(fp, 'at')
        fx, fy = float(at[1]), float(at[2])
        rot = float(at[3]) if len(at) > 3 else 0.0
        ref = next(str(p[2]) for p in findall(fp, 'property') if p[1] == 'Reference')
        for pad in findall(fp, 'pad'):
            pat, size = find(pad, 'at'), find(pad, 'size')
            dx, dy = G.rot_pt(float(pat[1]), float(pat[2]), rot)
            ang = ((float(pat[3]) if len(pat) > 3 else 0.0)) % 180
            w, h = float(size[1]) / 2, float(size[2]) / 2
            if abs(ang - 90) < 1:
                w, h = h, w
            net = find(pad, 'net')
            layers = [str(s) for s in find(pad, 'layers')[1:]]
            out.append((ref, str(pad[1]), str(net[1]) if net else None, fx + dx, fy + dy, w, h, layers,
                        pad[2] in ('thru_hole', 'np_thru_hole'), (fx, fy)))
    return out


def gnd_fans(board, taken):
    """A plane via for every GND SMD pad (Freerouting's own fan-out is off: it would wall the RP's pins in): out of
    the pad, away from its part's centre if there is room, else the other ways, a short track and a via onto In1."""
    gnd = G.NET('GND')
    pads = all_pads(board)
    skip = {D.KEY[k] for k in ('U_RP', 'J_SLOT')} | {D.KEY[str(e[1])] for e in G.GRAFT[1:] if e[0] == 'part'}
    vias = list(taken)
    out = {}
    cx, cy = G.k(G.RP_AT[0], G.RP_AT[1])
    for ref, num, net, x, y, hw, hh, layers, thru, (fx, fy) in pads:
        if net != gnd or thru or ref in skip or 'F.Cu' not in layers:
            continue
        dirs = sorted([(1, 0), (-1, 0), (0, 1), (0, -1)], key=lambda d: -((x - fx) * d[0] + (y - fy) * d[1]))
        for dx, dy in dirs:
            reach = (hw if dx else hh) + 0.55
            vx, vy = round(x + dx * reach, 4), round(y + dy * reach, 4)
            if max(abs(vx - cx), abs(vy - cy)) < 11.0:
                continue
            ok = all(math.hypot(vx - ox, vy - oy) > 0.95 for ox, oy in vias)
            for r2, n2, net2, x2, y2, w2, h2, l2, t2, f2 in pads:
                if (r2, n2) == (ref, num):
                    continue
                gap = max(abs(vx - x2) - w2, abs(vy - y2) - h2)
                if gap < 0.3 + (0.0 if net2 == gnd else 0.15):
                    ok = False
                    break
            if ok:
                key = 'gndfan/%s/%s' % (ref, num)
                out[key] = [['segment', ['start', round(x, 4), round(y, 4)], ['end', vx, vy], ['width', 0.3],
                             ['layer', Q('F.Cu')], ['locked', 'yes'], ['net', Q(gnd)], ['uuid', Q(str(uuid.uuid4()))]],
                            ['via', ['at', vx, vy], ['size', VIA_D], ['drill', VIA_DRILL],
                             ['layers', Q('F.Cu'), Q('B.Cu')], ['locked', 'yes'], ['net', Q(gnd)],
                             ['uuid', Q(str(uuid.uuid4()))]]]
                vias.append((vx, vy))
                break
    # the GND finger (B, F.Cu): a stub out of the finger field and a via
    fing = next(p for p in pads if p[0] == D.KEY['J_SLOT'] and p[1] == 'B')
    top = G.Y0 + G.FIELD_TOP - 1.0
    out['gndfan/finger'] = [['segment', ['start', fing[3], fing[4]], ['end', fing[3], top], ['width', 0.5],
                             ['layer', Q('F.Cu')], ['locked', 'yes'], ['net', Q(gnd)], ['uuid', Q(str(uuid.uuid4()))]],
                            ['via', ['at', fing[3], top], ['size', VIA_D], ['drill', VIA_DRILL],
                             ['layers', Q('F.Cu'), Q('B.Cu')], ['locked', 'yes'], ['net', Q(gnd)],
                             ['uuid', Q(str(uuid.uuid4()))]]]
    return out


def main():
    base = open(G.PCB).read()
    board = parse(base)
    drawn = fans(board)
    taken = [(float(find(it, 'at')[1]), float(find(it, 'at')[2])) for items in drawn.values() for it in items
             if it[0] == 'via']
    drawn.update(gnd_fans(board, taken))
    at = max(i for i, e in enumerate(board) if isinstance(e, list) and e and e[0] in ('segment', 'via', 'footprint'))
    board[at + 1:at + 1] = [it for items in drawn.values() for it in items]
    open(G.PCB, 'w').write(dump(board) + '\n')
    fname = os.path.join(tempfile.gettempdir(), 'frob-escape-%d.json' % os.getpid())
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--format', 'json', '-o', fname, G.PCB], capture_output=True)
    bad = set()
    for val in json.load(open(fname))['violations']:
        if val['severity'] == 'error' and val['type'] in ('clearance', 'shorting_items', 'hole_clearance',
                                                           'tracks_crossing', 'courtyards_overlap'):
            for item in val['items']:
                m = re.search(r'\[(.*?)\]', item['description'])
                if m and m.group(1) in drawn:
                    bad.add(m.group(1))
                if m and m.group(1) == G.NET('GND'):
                    px, py = item['pos']['x'], item['pos']['y']
                    for key, items in drawn.items():
                        if key.startswith('gndfan/') and any(
                                it[0] == 'via' and math.hypot(float(find(it, 'at')[1]) - px,
                                                              float(find(it, 'at')[2]) - py) < 0.05 for it in items):
                            bad.add(key)
    board = parse(base)
    board[at + 1:at + 1] = [it for key, items in drawn.items() if key not in bad for it in items]
    open(G.PCB, 'w').write(dump(board) + '\n')
    print('rp_escape: %d fans drawn, %d kept, %d taken back: %s' % (len(drawn), len(drawn) - len(bad), len(bad),
                                                                     ', '.join(sorted(bad))))


if __name__ == '__main__':
    main()
