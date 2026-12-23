#!/usr/bin/env python3
"""Fabrication outputs for Frob-Rev0 (after FujiNet-ZX Rev0's export.py):

  exports/jlcpcb/  BOM-JLCPCB.csv (Comment, Designator, Footprint, LCSC Part #), CPL-JLCPCB.csv (rotations and
                   origins corrected per tools/audit/jlc/jlc_rotations.json, measured against each LCSC part's
                   EasyEDA footprint), Frob-Rev0-gerbers.zip (4 layers + drill)
  docs/            the schematic PDF, layout SVGs, the assembly drawing, 3D renders

JLCPCB order notes (README "Ordering"): 4 layers, 1.6 mm, ENIG, gold fingers + 30-degree bevel on the tab, which
forces Standard PCBA (Economic refuses gold fingers).
"""
import csv, json, math, os, shutil, subprocess, sys, tempfile, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design as D

PRJ = os.path.dirname(HERE)
PCB = os.path.join(PRJ, D.PROJECT + '.kicad_pcb')
SCH = os.path.join(PRJ, D.PROJECT + '.kicad_sch')
JOUT = os.path.join(PRJ, 'exports', 'jlcpcb')
DOCS = os.path.join(PRJ, 'docs')
GERBER_LAYERS = 'F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts'
TMP = tempfile.mkdtemp(prefix='frob-export-')


def run(*args):
    subprocess.run(args, check=True, capture_output=True)


def jlc_table():
    out = {}
    for e in json.load(open(os.path.join(HERE, 'audit', 'jlc', 'jlc_rotations.json'))):
        out[(e['footprint'], e['lcsc'])] = (e['rotation_correction_deg'], tuple(e['origin_offset_mm']), e['confidence'])
    return out


def boms():
    groups = {}
    for part in D.PARTS:
        if not part.bom:
            continue
        assert part.lcsc, '%s has no LCSC code' % part.ref
        key = (part.value, part.footprint.split(':')[1], part.lcsc)
        groups.setdefault(key, []).append(part.ref)
    os.makedirs(JOUT, exist_ok=True)
    with open(os.path.join(JOUT, 'BOM-JLCPCB.csv'), 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #'])
        for (value, fp, lcsc), refs in sorted(groups.items(), key=lambda kv: sorted(kv[1])[0]):
            nat = lambda r: (r.rstrip('0123456789'), int(r[len(r.rstrip('0123456789')):]))
            w.writerow([value, ','.join(sorted(refs, key=nat)), fp, lcsc])
    return {r for refs in groups.values() for r in refs}, groups


def positions():
    pos = os.path.join(TMP, 'pos.csv')
    run('kicad-cli', 'pcb', 'export', 'pos', '--format', 'csv', '--units', 'mm', '--side', 'both', '-o', pos, PCB)
    return list(csv.DictReader(open(pos)))


def cpl(bom_refs, rows):
    table = jlc_table()
    seen = set()
    with open(os.path.join(JOUT, 'CPL-JLCPCB.csv'), 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
        for row in rows:
            ref = row['Ref']
            if ref not in bom_refs:
                continue
            part = D.BY_REF[ref]
            fp = part.footprint.split(':')[1]
            if (fp, part.lcsc) not in table:
                raise SystemExit('no JLC rotation measured for %s %s' % (fp, part.lcsc))
            corr, (dx, dy), _conf = table[(fp, part.lcsc)]
            if row['Side'] != 'top':
                raise SystemExit('%s is on the bottom: this board is assembled on F.Cu only' % ref)
            rot = float(row['Rot'])
            t = math.radians(rot)
            x = float(row['PosX']) + dx * math.cos(t) + dy * math.sin(t)       # the .pos frame is y-up
            y = float(row['PosY']) + dx * math.sin(t) - dy * math.cos(t)
            w.writerow([ref, '%.4fmm' % x, '%.4fmm' % y, 'Top', '%g' % ((rot + corr) % 360)])
            seen.add(ref)
    missing = bom_refs - seen
    if missing:
        raise SystemExit('BOM parts missing from the placement file: ' + ' '.join(sorted(missing)))
    return len(seen)


def gerbers():
    gdir = os.path.join(TMP, 'gerbers')
    os.makedirs(gdir)
    run('kicad-cli', 'pcb', 'export', 'gerbers', '--layers', GERBER_LAYERS, '--subtract-soldermask',
        '--no-protel-ext', '--check-zones', '-o', gdir + '/', PCB)
    run('kicad-cli', 'pcb', 'export', 'drill', '--format', 'excellon', '--excellon-separate-th',
        '--generate-map', '--map-format', 'gerberx2', '-o', gdir + '/', PCB)
    zpath = os.path.join(JOUT, D.PROJECT + '-gerbers.zip')
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(os.listdir(gdir)):
            zf.writestr(name, open(os.path.join(gdir, name), 'rb').read())
    return zpath, sorted(os.listdir(gdir))


def docs():
    os.makedirs(DOCS, exist_ok=True)
    run('kicad-cli', 'sch', 'export', 'pdf', '-o', os.path.join(DOCS, D.PROJECT + '-schematic.pdf'), SCH)
    run('kicad-cli', 'pcb', 'export', 'svg', '--layers', 'F.Cu,F.SilkS,F.Mask,Edge.Cuts', '--mode-single',
        '--fit-page-to-board', '--exclude-drawing-sheet', '-o', os.path.join(DOCS, 'layout-front.svg'), PCB)
    run('kicad-cli', 'pcb', 'export', 'svg', '--layers', 'B.Cu,B.SilkS,B.Mask,Edge.Cuts', '--mode-single', '--mirror',
        '--fit-page-to-board', '--exclude-drawing-sheet', '-o', os.path.join(DOCS, 'layout-back.svg'), PCB)
    run('kicad-cli', 'pcb', 'export', 'pdf', '--layers', 'F.Fab,F.SilkS,Edge.Cuts', '--mode-single',
        '--include-border-title', '-o', os.path.join(DOCS, 'assembly-top.pdf'), PCB)
    for side, name in (('top', 'board-top.png'), ('bottom', 'board-bottom.png')):
        subprocess.run(['kicad-cli', 'pcb', 'render', '--side', side, '--width', '1400', '--height', '1700',
                        '--quality', 'basic', '--background', 'opaque', '-o', os.path.join(DOCS, name), PCB],
                       capture_output=True)


def main():
    bom_refs, groups = boms()
    placed = cpl(bom_refs, positions())
    zpath, files = gerbers()
    docs()
    shutil.rmtree(TMP)
    print('export: BOM %d lines / %d parts, CPL %d, gerbers %s (%d files)' % (len(groups), len(bom_refs), placed,
                                                                            os.path.basename(zpath), len(files)))


if __name__ == '__main__':
    main()
