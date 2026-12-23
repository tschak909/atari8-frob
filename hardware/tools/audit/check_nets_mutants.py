#!/usr/bin/env python3
"""check_nets.py must fail on broken boards: five mutants (two socket signals swapped in the design.md table, R/W
moved to the late pin, two 800 address GPIOs swapped, J3 turned the wrong way round, J2 shifted one pin), each must
be caught.

Usage: python3 tools/audit/check_nets_mutants.py
"""
import io, os, re, sys, tempfile, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import check_nets as C

ORIG_TABLES, ORIG_PCB = C.tables, C.PCB


def table_mutant(fn):
    def tables():
        s, k, g = ORIG_TABLES()
        fn(s, k, g)
        return s, k, g
    return tables


def pcb_mutant(ref, edit):
    t = open(ORIG_PCB).read()
    i = t.index('(property "Reference" "%s"' % ref)
    j = t.rfind('(footprint', 0, i)
    k = t.index('(at ', j)
    e = t.index(')', k)
    parts = t[k:e].split()
    new = edit(parts)
    d = tempfile.mkdtemp()
    p = os.path.join(d, 'm.kicad_pcb')
    open(p, 'w').write(t[:k] + ' '.join(new) + t[e:])
    return p


def main():
    def swap_d(s, k, g): k[9], k[10] = k[10], k[9]
    def late_rw(s, k, g): s['R'], s['1'] = 'R/W late', 'R/W early'
    def swap_a(s, k, g): g[('800', 'A0')], g[('800', 'A1')] = 1, 0
    turn = lambda p: p[:3] + ['90' if p[3] in ('270', '-90') else '270']
    shift = lambda p: [p[0], '%g' % (float(p[1]) + 2.54)] + p[2:]
    j2 = next(r for r, c in C.netlist()[0].items() if c['value'] == '2732 socket 1-12')
    j3 = next(r for r, c in C.netlist()[0].items() if c['value'] == '2732 socket 13-24')
    cases = [('socket D0/D1 swapped', table_mutant(swap_d), ORIG_PCB),
             ('R/W from the late pin', table_mutant(late_rw), ORIG_PCB),
             ('800 A0/A1 GPIOs swapped', table_mutant(swap_a), ORIG_PCB),
             ('J3 turned round', ORIG_TABLES, pcb_mutant(j3, turn)),
             ('J2 one pin east', ORIG_TABLES, pcb_mutant(j2, shift))]
    missed = []
    for name, tables, pcb in cases:
        C.tables, C.PCB = tables, pcb
        C.FAIL.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            rc = C.main()
        print('  %-26s %s' % (name, 'caught' if rc else 'MISSED'))
        if not rc:
            missed.append(name)
    C.tables, C.PCB = ORIG_TABLES, ORIG_PCB
    print('check_nets_mutants: %s' % ('%d/%d caught' % (len(cases), len(cases)) if not missed else 'MISSED %s' % missed))
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())
