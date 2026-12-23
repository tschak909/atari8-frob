"""Schematic symbols for gen_sch.py: KiCad's stock ones (flattened out of /usr/share/kicad/symbols) and this board's.

Every custom symbol is a box with pins on 2.54 mm rows: so that the schematic can wire a bus straight across from
one part to the next, the pins sit in the order the next part wants them (gen_sch.py's rows).
"""
import copy, os
from sexpr import parse, find, findall, Q
import design as D

STOCK = '/usr/share/kicad/symbols'
P = 2.54
_cache = {}


def _lib(name):
    if name not in _cache:
        _cache[name] = {str(elem[1]): elem for elem in parse(open(os.path.join(STOCK, name + '.kicad_sym')).read())
                        if isinstance(elem, list) and elem and elem[0] == 'symbol'}
    return _cache[name]


def stock(lib_id, rename=None):
    """lib_id 'Lib:Name' -> a flattened copy named lib_id (or rename) for a schematic's lib_symbols."""
    lib, name = lib_id.split(':')
    syms = _lib(lib)
    sym = copy.deepcopy(syms[name])
    ext = find(sym, 'extends')
    if ext:
        base = copy.deepcopy(syms[str(ext[1])])
        assert not find(base, 'extends')
        props = {str(p[1]): p for p in findall(sym, 'property')}
        out = [elem for elem in base if not (isinstance(elem, list) and elem and elem[0] == 'property')]
        bprops = [p for p in findall(base, 'property')]
        merged = [props.pop(str(p[1]), p) for p in bprops] + list(props.values())
        idx = next(i for i, elem in enumerate(out) if isinstance(elem, list) and elem[0] == 'symbol')
        out[idx:idx] = merged
        for sub in findall(out, 'symbol'):
            sub[1] = Q(name + sub[1][len(str(ext[1])):])
        sym = out
    sym[1] = Q(rename or lib_id)
    sym = [elem for elem in sym if not (isinstance(elem, list) and elem and elem[0] == 'extends')]
    return sym


def _font():
    return ['effects', ['font', ['size', 1.27, 1.27]]]


def _prop(name, value, xpos=0, ypos=0, hide=False, justify=None):
    eff = _font()
    if justify:
        eff.append(['justify', justify])
    if hide:
        eff.append(['hide', 'yes'])
    return ['property', Q(name), Q(value), ['at', xpos, ypos, 0], eff]


def _pin(kind, xpos, ypos, ang, name, number, hide_name=False):
    nm = ['name', Q(name), _font()]
    return ['pin', kind, 'line', ['at', round(xpos, 4), round(ypos, 4), ang], ['length', P], nm,
            ['number', Q(str(number)), _font()]]


def box_unit(unit, name, left=(), right=(), top=(), bottom=(), width=15.24):
    """One unit: lists of (pin name, number, kind) or None (a gap) per side, rows 2.54 mm apart from y = 0 down.
    Returns the unit's sub-symbol and its body box."""
    rows = max(len(left), len(right), 1)
    half = width / 2
    y_top, y_bot = P / 2, -(rows - 1) * P - P / 2
    body = ['rectangle', ['start', -half, y_top], ['end', half, y_bot], ['stroke', ['width', 0.254], ['type', 'default']],
            ['fill', ['type', 'background']]]
    pins = []
    for idx, pin in enumerate(left):
        if pin:
            pins.append(_pin(pin[2], -half - P, -idx * P, 0, pin[0], pin[1]))
    for idx, pin in enumerate(right):
        if pin:
            pins.append(_pin(pin[2], half + P, -idx * P, 180, pin[0], pin[1]))
    span = lambda items: [(-((len(items) - 1) * P) / 2 + i * P) for i in range(len(items))]
    for xpos, pin in zip(span(top), top):
        if pin:
            pins.append(_pin(pin[2], xpos, y_top + P, 270, pin[0], pin[1]))
    for xpos, pin in zip(span(bottom), bottom):
        if pin:
            pins.append(_pin(pin[2], xpos, y_bot - P, 90, pin[0], pin[1]))
    return ['symbol', Q('%s_%d_1' % (name, unit)), body] + pins


def box_symbol(lib_name, ref, value, footprint, desc, units, datasheet='', power=False):
    name = lib_name.split(':')[1]
    sym = ['symbol', Q(lib_name), ['pin_names', ['offset', 1.016]], ['exclude_from_sim', 'no'], ['in_bom', 'yes'],
           ['on_board', 'yes'],
           _prop('Reference', ref, 0, 7.62), _prop('Value', value, 0, 5.08),
           _prop('Footprint', footprint, hide=True), _prop('Datasheet', datasheet, hide=True),
           _prop('Description', desc, hide=True)]
    for idx, spec in enumerate(units):
        sym.append(box_unit(idx + 1, name, **spec))
    sym.append(['embedded_fonts', 'no'])
    return sym


def power_symbol(net):
    """A global power symbol named after its rail (the stock +3V3 drawing, renamed)."""
    sym = stock('power:+3V3', 'Frob:PWR_' + net.replace('+', 'P'))
    sym[1] = Q('Frob:PWR_' + net.replace('+', 'P'))
    for prop in findall(sym, 'property'):
        if prop[1] == 'Value':
            prop[2] = Q(net)
        if prop[1] == 'Description':
            prop[2] = Q('Power symbol: global net "%s"' % net)
    base = 'PWR_' + net.replace('+', 'P')
    for sub in findall(sym, 'symbol'):
        sub[1] = Q(base + str(sub[1])[len('+3V3'):])
    return sym


# ---- the board's own symbols ---------------------------------------------------------------------------------------
BI, IN, OUT, PAS, PWR, NC = 'bidirectional', 'input', 'output', 'passive', 'power_in', 'no_connect'


def rp_names():
    sym = _lib('MCU_RaspberryPi')['RP2350B']
    names = {}
    for sub in findall(sym, 'symbol'):
        for pin in findall(sub, 'pin'):
            names[str(find(pin, 'number')[1])] = (str(find(pin, 'name')[1]), pin[1])
    return names


def _spread(seq):
    out = []
    for item in seq:
        out += [item, None]
    return out[:-1]


RP_UNIT_A = list(range(0, 13)) + [None] + _spread(range(13, 21)) + [None, 21, 22, 23]   # 800 bus, left side
RP_UNIT_B = (_spread([24, 25, 26]) + [None] + _spread([27, 28, 29, 30, 31]) + [None, 32, None] +
             [36, 37, 38, 39, None, 40, 41, 42, 43, None, 44, 45, 46, 47])   # 2600 bus, right (gen_sch.py rows)
SOCK_ROWS = {('J_SOCKA', 1): 0, ('J_SOCKB', 1): 6, ('J_SOCKA', 2): 18, ('J_SOCKA', 3): 23, ('J_SOCKB', 2): 28}
RP_UNIT_C = [33, None, None, None, None, 34, None, None, None, None, 35]   # sense / LED / test pad, right


def rp_symbol():
    names = rp_names()
    gp = lambda g: (names[str(D.RP_GPIO_PIN[g])][0], D.RP_GPIO_PIN[g], BI) if g is not None else None
    for g, pin in D.RP_GPIO_PIN.items():                 # design.py's table against KiCad's pin names
        assert names[str(pin)][0].split('/')[0] == 'GPIO%d' % g, (g, pin, names[str(pin)])
    rows = lambda spec, n: [spec.get(i) for i in range(n)]
    core_left = rows({0: ('XIN', 30, IN), 3: ('XOUT', 31, OUT), 10: ('RUN', 35, IN), 18: ('~{QSPI_SS}', 75, BI),
                      24: ('SWCLK', 33, IN), 26: ('SWDIO', 34, BI), 30: ('USB_DP', 67, BI), 31: ('USB_DM', 66, BI)}, 32)
    core_right = rows({0: ('VREG_AVDD', 61, PWR), 4: ('VREG_LX', 63, 'power_out'), 7: ('VREG_FB', 65, PAS),
                       10: ('QSPI_SD0', 72, BI), 11: ('QSPI_SD1', 74, BI), 12: ('QSPI_SD2', 73, BI),
                       13: ('QSPI_SD3', 70, BI), 14: ('QSPI_SCLK', 71, OUT)}, 15)
    top = ([('IOVDD', pin, PWR if idx == 0 else PAS) for idx, pin in enumerate(D.RP_IOVDD_PINS)] +
           [('ADC_AVDD', 59, PWR), ('USB_OTP_VDD', 68, PWR), ('QSPI_IOVDD', 69, PWR), ('VREG_VIN', 64, PWR), None] +
           [('DVDD', pin, PWR if idx == 0 else PAS) for idx, pin in enumerate(D.RP_DVDD_PINS)])
    bottom = [('VREG_PGND', 62, PWR), None, ('GND', 81, PWR)]
    units = [dict(left=[gp(g) for g in RP_UNIT_A], width=20.32),
             dict(right=[gp(g) for g in RP_UNIT_B], width=20.32),
             dict(right=[gp(g) for g in RP_UNIT_C], width=20.32),
             dict(left=core_left, right=core_right, top=top, bottom=bottom, width=50.8)]
    # every package pin exactly once
    seen = sorted(int(pin[1]) for unit in units for side in unit.values() if isinstance(side, list)
                  for pin in side if pin)
    assert seen == list(range(1, 82)), [n for n in range(1, 82) if n not in seen]
    return box_symbol('Frob:RP2354B_Split', 'U', 'RP2354B', D.FOOTPRINT('QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm'),
                      'RP2354B (RP2350B + 2 MB flash), split: 800 bus, 2600 bus, misc GPIO, core', units,
                      'https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf')


# J1, unit 1: the 800 bus in GPIO order (the RP's unit A rows); unit 2 the rest
SLOT_ROWS = [D.GPIO_NET[g] if g is not None else None for g in RP_UNIT_A]


def slot_symbol():
    pad_of = {net: pad for pad, (net, _n) in D.SLOT.items() if net and net != 'A8_5V' and net != 'GND'}
    unit1 = [(D.SLOT[pad_of[net.replace('_DS', '_D')]][1], pad_of[net.replace('_DS', '_D')], PAS) if net else None
             for net in SLOT_ROWS]
    unit2 = [('+5V', '13', PAS), ('RD4', '14', PAS), None, ('GND', 'B', PAS), None,
             ('R/W late', '1', PAS), ('~{CCTL}', '15', PAS), ('RASTIME', 'S', PAS)]
    return box_symbol('Frob:Atari800_Right_Slot', 'J', 'Atari 800 right slot', D.FOOTPRINT('Atari8_Cart_Edge_30'),
                      'Atari 800 right cartridge slot (15/30 edge)', [dict(right=unit1, width=15.24),
                                                                      dict(right=unit2, width=15.24)])


# the socket: J2 = pins 1-12, J3 = pins 13-24 (header pin = socket pin - 12)
def socket_symbols():
    name = lambda pin: D.SOCKET[pin][1]
    a = lambda pin: (name(pin), pin, PAS)
    b = lambda pin: (name(pin), pin - 12, PAS)
    j2 = [dict(left=_spread([a(9), a(10), a(11)]), width=12.7),          # D0-D2
          dict(left=[a(8), a(7), a(6), a(5)], width=12.7),                # A0-A3
          dict(left=[a(4), a(3), a(2), a(1)], width=12.7),                # A4-A7 (from the '541)
          dict(left=[a(12)], width=12.7)]                                 # GND
    j3 = [dict(left=_spread([b(13), b(14), b(15), b(16), b(17), b(18)]), width=12.7),   # D3-D7, /CE
          dict(left=[b(23), b(22), b(19), b(21)], width=12.7),           # A8, A9, A10, A11
          dict(left=[b(24), None, b(20)], width=12.7)]                    # VCC, /OE
    return (box_symbol('Frob:Socket2732_Pins1_12', 'J', '2732 socket 1-12',
                       D.FOOTPRINT('PinSocket_1x12_P2.54mm_Vertical'), '2732 socket pins 1-12 (1x12 header)', j2),
            box_symbol('Frob:Socket2732_Pins13_24', 'J', '2732 socket 13-24',
                       D.FOOTPRINT('PinSocket_1x12_P2.54mm_Vertical'),
                       '2732 socket pins 13-24 (1x12 header; header pin k = socket pin 12 + k)', j3))


def rpack_symbol():
    """4 x R in one package, a unit per element: pin k (left) to pin 9 - k (right)."""
    sym = ['symbol', Q('Frob:R_Pack04_Split'), ['pin_numbers', ['hide', 'yes']], ['pin_names', ['offset', 0], ['hide', 'yes']],
           ['exclude_from_sim', 'no'],
           ['in_bom', 'yes'], ['on_board', 'yes'],
           _prop('Reference', 'RN', 0, 2.54), _prop('Value', '4x33R', 0, -2.54),
           _prop('Footprint', D.FOOTPRINT('R_Array_Convex_4x0603'), hide=True), _prop('Datasheet', '', hide=True),
           _prop('Description', '4 x resistor array, convex 0603, a unit per element', hide=True)]
    for unit in range(1, 5):
        body = ['rectangle', ['start', -2.54, 0.762], ['end', 2.54, -0.762], ['stroke', ['width', 0.254],
                                                                                 ['type', 'default']],
                ['fill', ['type', 'none']]]
        sym.append(['symbol', Q('R_Pack04_Split_%d_1' % unit), body,
                    _pin(PAS, -5.08, 0, 0, 'R%d.1' % unit, unit), _pin(PAS, 5.08, 0, 180, 'R%d.2' % unit, 9 - unit)])
    sym.append(['embedded_fonts', 'no'])
    return sym


def lvc541_symbol():
    """Outputs Y1..Y8 left, inputs A1..A8 right on the same rows (A_k opposite Y_k), supplies top and bottom."""
    left = [('Y%d' % k, 19 - k, 'tri_state') for k in range(1, 5)] + [None] + \
        [('Y%d' % k, 19 - k, 'tri_state') for k in range(5, 9)]
    right = [('A%d' % k, 1 + k, IN) for k in range(1, 5)] + [None] + [('A%d' % k, 1 + k, IN) for k in range(5, 9)]
    return box_symbol('Frob:74LVC541_Flow', 'U', '74LVC541', D.FOOTPRINT('TSSOP-20_4.4x6.5mm_P0.65mm'),
                      'Octal buffer, 3-state (74LVC541A): drawn right to left', [
                          dict(left=left, right=right,
                               bottom=[('~{OE1}', 1, IN), None, ('GND', 10, PWR), None, ('~{OE2}', 19, IN), None,
                                       ('VCC', 20, PWR)],
                               width=17.78)],
                      'https://www.ti.com/lit/ds/symlink/sn74lvc541a.pdf')


def usbc_symbol():
    left = [('CC1', 'A5', PAS), ('CC2', 'B5', PAS), None, ('SBU1', 'A8', PAS), ('SBU2', 'B8', PAS)]
    right = [('VBUS', 'A4', PAS), ('VBUS', 'A9', PAS), ('VBUS', 'B4', PAS), ('VBUS', 'B9', PAS), None, None,
             ('D+', 'A6', PAS), ('D+', 'B6', PAS), ('D-', 'A7', PAS), ('D-', 'B7', PAS)]
    bottom = [('GND', 'A1', PAS), ('GND', 'A12', PAS), ('GND', 'B1', PAS), ('GND', 'B12', PAS), ('SHIELD', 'SH', PAS)]
    return box_symbol('Frob:USB_C_HRO', 'J', 'USB-C', D.FOOTPRINT('USB_C_Receptacle_HRO_TYPE-C-31-M-12'),
                      'USB 2.0 Type-C receptacle (HRO TYPE-C-31-M-12)', [dict(left=left, right=right, bottom=bottom,
                                                                               width=15.24)])


RAILS = ['GND', D.RAIL, D.VIN, 'VBUS', 'A8_5V', 'VCS_VCC', 'DVDD']


def all_symbols():
    syms = {}
    for lib_id in ('Device:R', 'Device:C', 'Device:L', 'Device:LED', 'Device:D_Schottky', 'Device:Crystal_GND24',
                   'Switch:SW_Push', 'Connector:TestPoint', 'Power_Protection:USBLC6-2SC6',
                   'Regulator_Linear:XC6206PxxxMR', 'power:GND', 'power:PWR_FLAG'):
        syms[lib_id] = stock(lib_id)
    for sym in [rp_symbol(), slot_symbol(), *socket_symbols(), rpack_symbol(), lvc541_symbol(), usbc_symbol()]:
        syms[str(sym[1])] = sym
    for net in RAILS:
        if net != 'GND':
            sym = power_symbol(net)
            syms[str(sym[1])] = sym
    return syms


def rail_lib(net):
    return 'power:GND' if net == 'GND' else 'Frob:PWR_' + net.replace('+', 'P')
