#!/usr/bin/env python3
"""After route.py: take out vias the router left joining a single layer (DRC 'via_dangling': the fan vias whose net
Freerouting carried on along F.Cu), stitch the F.Cu / B.Cu GND pours to the In1 plane on a grid (each via DRC-checked,
the ones that break a rule taken back), move small parts' references off the silkscreen (F.Fab keeps them), refill
every zone and save.

Usage: python3 tools/postroute.py
"""
import json, math, os, re, subprocess, sys, tempfile, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sexpr import parse, dump, find, findall, Q
import design as D
import gen_pcb as G

PCB = G.PCB
GRID = 2.6
STITCH_IDS = set()
KEEP_SILK = re.compile(r'^U[12]$')              # the RP2354B and the '541 keep their reference on the silkscreen


def drc(path, refill=True):
    fname = os.path.join(tempfile.gettempdir(), 'frob-post-%d.json' % os.getpid())
    subprocess.run(['kicad-cli', 'pcb', 'drc'] + (['--refill-zones'] if refill else []) +
                   ['--format', 'json', '-o', fname, path], capture_output=True)
    return json.load(open(fname))


def via_xy(elem):
    at = find(elem, 'at')
    return round(float(at[1]), 3), round(float(at[2]), 3)


def prune_dangling(board):
    rep = drc(PCB)
    spots = {(round(i['pos']['x'], 3), round(i['pos']['y'], 3)) for v in rep['violations'] if v['type'] == 'via_dangling'
             for i in v['items']}
    keep = [e for e in board if not (isinstance(e, list) and e and e[0] == 'via' and via_xy(e) in spots)]
    return keep, len(board) - len(keep)


def stitch(board):
    """GND vias on a GRID over the body, clear of the RP's fan square, the finger field and the regulator corner."""
    gnd = G.NET('GND')
    ru, rv, _r = G.RP_AT
    cands = []
    u = 1.6
    while u < G.BODY_W - 1.2:
        v = 1.6
        while v < G.BODY_H + 9.0:
            inside_tab = v > G.BODY_H - 0.8 and not (G.TAB_U0 + 1.2 < u < G.TAB_U0 + G.TAB_W - 1.2)
            if (v < G.FIELD_TOP - 1.0 and not inside_tab and not (abs(u - ru) < 12.0 and abs(v - rv) < 12.0)):
                cands.append(G.k(round(u, 3), round(v, 3)))
            v += GRID
        u += GRID
    vias = [['via', ['at', x, y], ['size', 0.6], ['drill', 0.3], ['layers', Q('F.Cu'), Q('B.Cu')],
             ['net', Q(gnd)], ['uuid', Q(str(uuid.uuid5(G.NS, 'stitch/%s/%s' % (x, y))))]] for x, y in cands]
    trial = board[:-1] + vias + board[-1:]
    import shutil
    tdir = tempfile.mkdtemp(prefix='frob-stitch-')
    tmp = os.path.join(tdir, 'trial.kicad_pcb')
    for ext in ('.kicad_pro', '.kicad_dru'):
        shutil.copy(PCB[:-len('.kicad_pcb')] + ext, os.path.join(tdir, 'trial' + ext))
    open(tmp, 'w').write(dump(trial) + '\n')
    rep = drc(tmp)
    bad = set()
    spots = {via_xy(v) for v in vias}
    for v in rep['violations']:
        if v['severity'] == 'error' or v['type'] in ('via_dangling', 'hole_to_hole'):
            for i in v['items']:
                pos = (round(i['pos']['x'], 3), round(i['pos']['y'], 3))
                if i['description'].startswith('Via') and pos in spots:
                    bad.add(pos)
    for u in rep.get('unconnected_items', []):
        for i in u['items']:
            pos = (round(i['pos']['x'], 3), round(i['pos']['y'], 3))
            if pos in spots:
                bad.add(pos)
    shutil.rmtree(tdir)
    good = [via for via in vias if via_xy(via) not in bad]
    STITCH_IDS.update(str(find(v, 'uuid')[1]) for v in good)
    return board[:-1] + good + board[-1:], len(good)


def silk(board):
    moved = 0
    for fp in board:
        if not (isinstance(fp, list) and fp and fp[0] == 'footprint'):
            continue
        for prop in findall(fp, 'property'):
            if prop[1] == 'Reference' and not KEEP_SILK.match(str(prop[2])):
                lay = find(prop, 'layer')
                if lay and str(lay[1]) == 'F.SilkS':
                    lay[1] = Q('F.Fab')
                    moved += 1
            if prop[1] == 'Reference' and KEEP_SILK.match(str(prop[2])):
                eff = find(prop, 'effects')
                font = find(eff, 'font') if eff else None
                if font:
                    size = find(font, 'size')
                    if size and float(size[1]) < 0.8:
                        size[1:] = [0.8, 0.8]
    return moved


def main():
    board = parse(open(PCB).read())
    board, gone = prune_dangling(board)
    open(PCB, 'w').write(dump(board) + '\n')
    board, added = stitch(board)
    moved = silk(board)
    open(PCB, 'w').write(dump(board) + '\n')
    import pcbnew
    for _round in range(4):
        brd = pcbnew.LoadBoard(PCB)
        pcbnew.ZONE_FILLER(brd).Fill(brd.Zones())
        pcbnew.SaveBoard(PCB, brd)
        rep = drc(PCB)
        stitched = {(round(float(find(e, 'at')[1]), 3), round(float(find(e, 'at')[2]), 3))
                    for e in board if isinstance(e, list) and e and e[0] == 'via'
                    and str(find(e, 'uuid')[1]) in STITCH_IDS}
        bad = set()
        for v in rep['violations']:
            if v['severity'] == 'error' or v['type'] in ('via_dangling', 'hole_to_hole'):
                for i in v['items']:
                    pos = (round(i['pos']['x'], 3), round(i['pos']['y'], 3))
                    if i['description'].startswith('Via') and pos in stitched:
                        bad.add(pos)
        if not bad:
            break
        board = parse(open(PCB).read())
        board = [e for e in board if not (isinstance(e, list) and e and e[0] == 'via' and via_xy(e) in bad)]
        open(PCB, 'w').write(dump(board) + '\n')
        added -= len(bad)
    print('postroute: %d dangling vias out, %d GND stitching vias, %d references to F.Fab' % (gone, added, moved))


if __name__ == '__main__':
    main()
