#!/usr/bin/env python3
"""Autoroute Frob-Rev0.kicad_pcb with Freerouting 2.4.1 (FujiNet-ZX Rev0's route.py, cut down).

  1. pcbnew exports the DSN (In1 GND / In2 +3V3 become planes); a keep-out over the square inside the RP2354B's
     pin rows (its supply rings live there) and, unless RP_FAN=0, a via keep-out round the package (Freerouting's
     own fan-out drops a via beside each 0.4 mm-pitch pad and walls the neighbours in) are added to it;
  2. Freerouting (headless, fan-out off) -> SES;
  3. pcbnew imports the session, adds GND pours on F.Cu and B.Cu (not under the regulator corner's inductor),
     fills every zone and saves;
  4. KiCad's DRC says how many connections are left open.

Usage: python3 tools/route.py [--passes N] [--jar PATH]
"""
import argparse, json, os, re, subprocess, sys, tempfile
import pcbnew
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sexpr import parse, dump, find
import design as D
import gen_pcb as G

PCB = G.PCB
EXP = os.path.join(G.PRJ, 'exports')
POURS = ('GND_top', 'GND_bottom', '3V3_In2')


def body_pts():
    return G.inset([G.k(u, v) for u, v in G.outline_uv()[:4]] +
                   [G.k(G.TAB_U0 + G.TAB_W, G.FIELD_TOP), G.k(G.TAB_U0, G.FIELD_TOP)] +
                   [G.k(u, v) for u, v in G.outline_uv()[8:]], 0.3)


def pour(board, layer, name, hole=None, net='GND'):
    zpos = pcbnew.ZONE(board)
    zpos.SetLayer(layer)
    zpos.SetNetCode(board.GetNetInfo().GetNetItem(G.NET(net)).GetNetCode())
    zpos.SetZoneName(name)
    zpos.SetAssignedPriority(0)
    zpos.SetLocalClearance(pcbnew.FromMM(0.2))
    zpos.SetMinThickness(pcbnew.FromMM(0.25))
    zpos.SetThermalReliefGap(pcbnew.FromMM(0.3))
    zpos.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.4))
    zpos.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    outline = zpos.Outline()
    outline.NewOutline()
    for xpos, ypos in body_pts():
        outline.Append(pcbnew.FromMM(xpos), pcbnew.FromMM(ypos))
    if hole:
        hidx = outline.NewHole()
        for xpos, ypos in hole:
            outline.Append(pcbnew.FromMM(xpos), pcbnew.FromMM(ypos), 0, hidx)
    board.Add(zpos)


def reg_cut():
    return [G.rp_xy(x, y) for x, y in G.REG_CUT]


def rp_keepout(dsn):
    sq = lambda h: [G.rp_xy(x, y) for x, y in ((-h, -h), (h, -h), (h, h), (-h, h), (-h, -h))]
    poly = lambda pts: '  '.join('%d %d' % (round(x * 1000), round(-y * 1000)) for x, y in pts)
    shape = '    (keepout "rp_under" (polygon F.Cu 0  %s))\n' % poly(sq(G.RP_KEEP))
    fan = float(os.environ.get('RP_FAN', '6.2'))
    if fan > 0:
        shape += '    (via_keepout "rp_fan" (polygon F.Cu 0  %s))\n' % poly(sq(fan))
    txt = open(dsn).read()
    idx = txt.index('    (keepout ') if '    (keepout ' in txt else txt.index('    (via ')
    open(dsn, 'w').write(txt[:idx] + shape + txt[idx:])


def strip_pours():
    tree = parse(open(PCB).read())
    tree = [e for e in tree if not (isinstance(e, list) and e and e[0] == 'zone' and find(e, 'name')
                                    and str(find(e, 'name')[1]) in POURS)]
    open(PCB, 'w').write(dump(tree) + '\n')


def unconnected():
    fname = os.path.join(tempfile.gettempdir(), 'frob-route-drc-%d.json' % os.getpid())
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--refill-zones', '--format', 'json', '-o', fname, PCB],
                   capture_output=True)
    return len(json.load(open(fname)).get('unconnected_items', []))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--passes', type=int, default=30)
    ap.add_argument('--jar', default=os.path.expanduser('~/.local/share/freerouting/freerouting-2.4.1.jar'))
    ap.add_argument('--timeout', type=int, default=3600)
    args = ap.parse_args()
    os.makedirs(EXP, exist_ok=True)
    dsn, ses = os.path.join(EXP, D.PROJECT + '.dsn'), os.path.join(EXP, D.PROJECT + '.ses')
    strip_pours()
    board = pcbnew.LoadBoard(PCB)
    assert pcbnew.ExportSpecctraDSN(board, dsn)
    rp_keepout(dsn)
    if os.path.exists(ses):
        os.remove(ses)
    logname = os.path.join(EXP, 'freerouting.log')
    with open(logname, 'w') as log:
        subprocess.run(['java', '-jar', args.jar, '-de', dsn, '-do', ses, '-mp', str(args.passes),
                        '--gui.enabled=false', '--router.fanout.enabled=false'] + os.environ.get('FR_SETTINGS', '').split(),
                       stdout=log, stderr=subprocess.STDOUT, timeout=args.timeout, check=True)
    found = re.findall(r'final score: ([\d.]+) \((\d+) unrouted and (\d+) violations\)', open(logname).read())
    board = pcbnew.LoadBoard(PCB)
    assert pcbnew.ImportSpecctraSES(board, ses)
    pour(board, pcbnew.F_Cu, 'GND_top', reg_cut())
    pour(board, pcbnew.B_Cu, 'GND_bottom')
    pour(board, pcbnew.In2_Cu, '3V3_In2', net=D.RAIL)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(PCB, board)
    print('freerouting %s; KiCad unconnected: %d' % (found[-1] if found else '?', unconnected()))


if __name__ == '__main__':
    main()
