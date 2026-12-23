#!/usr/bin/env python3
"""Write the two generated footprints into Frob.pretty:

Atari8_Cart_Edge_30  the Atari 8-bit cartridge edge, 15 positions at 2.54 mm per face.  Letters A-S (no G, I, O,
    Q) on F.Cu, numbers 1-15 on B.Cu, letter k directly over number k.  Seen from F.Cu with the fingers down,
    position 1 (A / 1) is at the RIGHT and position 15 (S / 15) at the left.  Geometry measured from
    A8PicoCart's XL/XE board (pcbs/"XL or XE version (fits case)", its footprint "Atari8Cartridge"; measured only,
    its files are not copied): fingers 1.524 mm wide, copper 0.57-7.05 mm in from the edge (here 0.6-7.0, as the
    JLC-built and hardware-verified FujiNet-5200 Rev0), the tab 39.8 mm wide and 21 mm deep, position 1 at
    17.78 mm right of the tab's centre.  hardware/README.md "Edge face" has the proof.
    Local frame: y = 0 is the insertion edge, the board extends in -y: place it on the board's south edge at
    rotation 0.

PinSocket_1x12_P2.54mm_Vertical  one row of the 600-mil DIP-24 socket: 12 pins at 2.54 mm along +y, pin 1 square,
    drill 1.0 mm, pad 1.7 mm (KiCad's PinSocket_1x12 numbers).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexpr import dump, Q
import design as D

PRJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(PRJ, D.LIB + '.pretty')

PITCH = 2.54
N_POS = 15
FINGER_W = 1.524
LAND_Y0, LAND_Y1 = 0.6, 7.0
MASK_Y1 = 7.5
TAB_W, TAB_D = 39.8, 21.0


def pos_x(pos):
    """Centre x of position 1..15 seen from F.Cu, fingers down: position 1 right (+x)."""
    return round((8 - pos) * PITCH, 4)


F = lambda: ['effects', ['font', ['size', 1, 1], ['thickness', 0.15]]]
FM = lambda: ['effects', ['font', ['size', 1, 1], ['thickness', 0.15]], ['justify', 'mirror']]


def line(first, second, layer, width=0.1):
    return ['fp_line', ['start', first[0], first[1]], ['end', second[0], second[1]],
            ['stroke', ['width', width], ['type', 'solid']], ['layer', Q(layer)]]


def rect(layer, x0, y0, x1, y1, width=0.05, fill='no'):
    return ['fp_rect', ['start', x0, y0], ['end', x1, y1], ['stroke', ['width', width], ['type', 'solid']],
            ['fill', fill], ['layer', Q(layer)]]


def edge():
    name = 'Atari8_Cart_Edge_30'
    fpr = ['footprint', Q(name), ['version', 20241229], ['generator', Q('frob_make_fp')],
           ['generator_version', Q('1.0')], ['layer', Q('F.Cu')],
           ['descr', Q('Atari 8-bit cartridge edge, 15/30 at 2.54 mm: A-S on F.Cu, 1-15 on B.Cu, letter k over '
                       'number k; position 1 (A/1) right seen from F.Cu, fingers down.  Fingers %.3f mm, copper '
                       '%.1f-%.1f mm in.  Tab %.1f x %.1f mm.  Hard gold, bevelled.'
                       % (FINGER_W, LAND_Y0, LAND_Y1, TAB_W, TAB_D))],
           ['tags', Q('atari 400 800 xl xe cartridge edge')],
           ['property', Q('Reference'), Q('REF**'), ['at', 0, -(TAB_D - 3), 0], ['layer', Q('F.Fab')], F()],
           ['property', Q('Value'), Q(name), ['at', 0, -(TAB_D - 5), 0], ['layer', Q('F.Fab')], F()],
           ['attr', 'smd', 'exclude_from_pos_files', 'exclude_from_bom', 'allow_soldermask_bridges']]
    half = TAB_W / 2
    for lay in ('F.CrtYd', 'B.CrtYd'):
        fpr.append(rect(lay, -half, 0, half, -TAB_D))
    for lay in ('F.Fab', 'B.Fab'):
        pts = [(-half, -TAB_D), (-half, 0), (half, 0), (half, -TAB_D)]
        fpr += [line(a, b, lay) for a, b in zip(pts, pts[1:])]
    x0, x1 = pos_x(15) - FINGER_W / 2 - 0.5, pos_x(1) + FINGER_W / 2 + 0.5
    for lay in ('F.Mask', 'B.Mask'):
        fpr.append(rect(lay, x0, 0.2, x1, -MASK_Y1, 0, 'yes'))
    ty = -(MASK_Y1 + 1.2)
    fpr += [['fp_text', 'user', Q('A'), ['at', pos_x(1), ty, 0], ['layer', Q('F.SilkS')], F()],
            ['fp_text', 'user', Q('S'), ['at', pos_x(15), ty, 0], ['layer', Q('F.SilkS')], F()],
            ['fp_text', 'user', Q('1'), ['at', pos_x(1), ty, 0], ['layer', Q('B.SilkS')], FM()],
            ['fp_text', 'user', Q('15'), ['at', pos_x(15), ty, 0], ['layer', Q('B.SilkS')], FM()]]
    for pos in range(1, N_POS + 1):
        for padname, layer in ((D.LETTERS[pos - 1], 'F'), (str(pos), 'B')):
            fpr.append(['pad', Q(padname), 'smd', 'rect', ['at', pos_x(pos), round(-(LAND_Y0 + LAND_Y1) / 2, 4)],
                        ['size', FINGER_W, round(LAND_Y1 - LAND_Y0, 4)], ['layers', Q(layer + '.Cu')]])
    fpr.append(['embedded_fonts', 'no'])
    return name, fpr


def socket_row():
    name = 'PinSocket_1x12_P2.54mm_Vertical'
    fpr = ['footprint', Q(name), ['version', 20241229], ['generator', Q('frob_make_fp')],
           ['generator_version', Q('1.0')], ['layer', Q('F.Cu')],
           ['descr', Q('Through hole straight socket strip, 1x12, 2.54 mm pitch, single row (one row of a 600-mil '
                       'DIP-24 socket)')],
           ['tags', Q('Through hole socket strip THT 1x12 2.54mm single row')],
           ['property', Q('Reference'), Q('REF**'), ['at', 0, -2.77, 0], ['layer', Q('F.SilkS')], F()],
           ['property', Q('Value'), Q(name), ['at', 0, 30.71, 0], ['layer', Q('F.Fab')], F()],
           ['attr', 'through_hole']]
    length = 11 * PITCH
    fpr.append(rect('F.CrtYd', -1.8, -1.8, 1.75, length + 1.75))
    fpr.append(rect('F.Fab', -1.27, -1.27, 1.27, length + 1.27, 0.1))
    fpr.append(rect('F.SilkS', -1.33, -1.33, 1.33, length + 1.33, 0.12))
    fpr.append(line((-1.33, -1.6), (-2.0, -1.6), 'F.SilkS', 0.12))
    for pin in range(1, 13):
        fpr.append(['pad', Q(str(pin)), 'thru_hole', 'rect' if pin == 1 else 'oval', ['at', 0, round((pin - 1) * PITCH, 4)],
                    ['size', 1.7, 1.7], ['drill', 1.0], ['layers', Q('*.Cu'), Q('*.Mask')],
                    ['remove_unused_layers', 'no']])
    fpr.append(['embedded_fonts', 'no'])
    return name, fpr


if __name__ == '__main__':
    for name, fpr in (edge(), socket_row()):
        open(os.path.join(OUT, name + '.kicad_mod'), 'w').write(dump(fpr) + '\n')
    print('ok: edge position 1 x=%+.2f, 15 x=%+.2f; socket row 1x12' % (pos_x(1), pos_x(15)))
