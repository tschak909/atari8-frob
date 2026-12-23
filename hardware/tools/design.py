"""atari8-frob Rev0 board: the single source of truth for parts, values, footprints, LCSC codes and pin -> net.

gen_sch.py, gen_pcb.py and export.py import it; the KiCad files are generated output.  check_nets.py does NOT import
it: it reads the KiCad netlist and docs/design.md's tables and checks one against the other.

The board sits in the Atari 800's right cartridge slot (an Atari 8-bit cart edge, 15/30 at 0.100").  One RP2354B
(QFN-80, 2 MB flash in the package) serves both buses straight off its 5 V-tolerant GPIOs (docs/design.md 3):
  GPIO0-12 800 A0-A12, GPIO13-20 800 D0-D7 (33R series), GPIO21 /S4, GPIO22 R/W (early, pin R), GPIO23 PHI2 (pin A);
  GPIO24-31 2600 D0-D7 (33R series), GPIO32 /CE, GPIO33 2600 VCC sense (10k/20k), GPIO34 LED, GPIO35 test pad,
  GPIO36-39 2600 A0-A3, GPIO40-47 2600 A4-A11 through a 74LVC541 (the ADC pins are not 5 V-tolerant).
The 2600 side is a 24-pin socket wired as a 2732 (docs/design.md 2) for a straight DIP-plug ribbon to the user's 4K
EPROM board.  JLCPCB stocks no 600-mil DIP-24 socket, so the socket is two 1x12 female headers on the DIP-24 hole
pattern: J2 carries pins 1-12, J3 pins 13-24 (J3's header pin k = socket pin 12 + k).
Power: SS34 Schottkys OR the slot's +5V, USB VBUS and the 2600's VCC (socket pin 24) into an XC6206 3.3 V LDO.
RD4 (slot pin 14) is tied to the slot's +5V, as a stock cart does.

Circuit provenance: the RP2354B core and Raspberry Pi's minimal-design regulator corner (MIT, tools/
RPI-MINIMAL-LICENSE.txt), the USB-C, ESD and button circuits follow the FujiNet RP2354B carts (FujiNet-ZX Rev0).
"""

LIB = 'Frob'
PROJECT = 'Frob-Rev0'
TITLE = 'atari8-frob Rev0'
NO_CONNECT = None

FOOTPRINT = lambda name: '%s:%s' % (LIB, name)
R0603 = FOOTPRINT('R_0603_1608Metric')
C0603 = FOOTPRINT('C_0603_1608Metric')
C0805 = FOOTPRINT('C_0805_2012Metric')
R0402 = FOOTPRINT('RPI_R0402')

RAIL = '+3V3'      # the one 3.3 V rail: RP2354B (IOVDD, VREG_VIN, ADC, USB_OTP, QSPI_IOVDD) and the 74LVC541
VIN = '+5V_OR'     # after the Schottky OR, into the LDO

# ---- RP2354B (QFN-80) GPIO -> package pin (KiCad MCU_RaspberryPi:RP2354B; gen_sch.py re-checks the names) -------
RP_GPIO_PIN = {0: 77, 1: 78, 2: 79, 3: 80, 4: 1, 5: 2, 6: 3, 7: 4, 8: 6, 9: 7, 10: 8, 11: 9,
               12: 11, 13: 12, 14: 13, 15: 14, 16: 16, 17: 17, 18: 18, 19: 19, 20: 20, 21: 21,
               22: 22, 23: 23, 24: 25, 25: 26, 26: 27, 27: 28, 28: 36, 29: 37, 30: 38, 31: 39,
               32: 40, 33: 42, 34: 43, 35: 44, 36: 45, 37: 46, 38: 47, 39: 48, 40: 49, 41: 52,
               42: 53, 43: 54, 44: 55, 45: 56, 46: 57, 47: 58}
RP_IOVDD_PINS = [5, 15, 24, 29, 41, 50, 60, 76]
RP_DVDD_PINS = [10, 32, 51]

# ---- the 800's right slot (docs/design.md 1): pad -> (net, signal name) ------------------------------------------
# Pads 1-15 on B.Cu, A-S (no G, I, O, Q) on F.Cu; letter k sits over number k.
LETTERS = 'ABCDEFHJKLMNPRS'
SLOT = {
    '1': (NO_CONNECT, 'R/W late'), 'A': ('A8_PHI2', 'PHI2'),
    '2': ('A8_A3', 'A3'), 'B': ('GND', 'GND'),
    '3': ('A8_A2', 'A2'), 'C': ('A8_A4', 'A4'),
    '4': ('A8_A1', 'A1'), 'D': ('A8_A5', 'A5'),
    '5': ('A8_A0', 'A0'), 'E': ('A8_A6', 'A6'),
    '6': ('A8_D4', 'D4'), 'F': ('A8_A7', 'A7'),
    '7': ('A8_D5', 'D5'), 'H': ('A8_A8', 'A8'),
    '8': ('A8_D2', 'D2'), 'J': ('A8_A9', 'A9'),
    '9': ('A8_D1', 'D1'), 'K': ('A8_A12', 'A12'),
    '10': ('A8_D0', 'D0'), 'L': ('A8_D3', 'D3'),
    '11': ('A8_D6', 'D6'), 'M': ('A8_D7', 'D7'),
    '12': ('A8_S4_N', '~{S4}'), 'N': ('A8_A11', 'A11'),
    '13': ('A8_5V', '+5V'), 'P': ('A8_A10', 'A10'),
    '14': ('A8_5V', 'RD4'), 'R': ('A8_RW', 'R/~{W}'),
    '15': (NO_CONNECT, '~{CCTL}'), 'S': (NO_CONNECT, 'RASTIME'),
}
assert len(SLOT) == 30 and all(str(k) in SLOT for k in range(1, 16)) and all(c in SLOT for c in LETTERS)

# ---- the 2600 side: a 2732's pinout (docs/design.md 2): socket pin -> (net, signal name) --------------------------
SOCKET = {
    1: ('VCS_A7', 'A7'), 2: ('VCS_A6', 'A6'), 3: ('VCS_A5', 'A5'), 4: ('VCS_A4', 'A4'), 5: ('VCS_A3', 'A3'),
    6: ('VCS_A2', 'A2'), 7: ('VCS_A1', 'A1'), 8: ('VCS_A0', 'A0'), 9: ('VCS_D0', 'D0'), 10: ('VCS_D1', 'D1'),
    11: ('VCS_D2', 'D2'), 12: ('GND', 'GND'), 13: ('VCS_D3', 'D3'), 14: ('VCS_D4', 'D4'), 15: ('VCS_D5', 'D5'),
    16: ('VCS_D6', 'D6'), 17: ('VCS_D7', 'D7'), 18: ('VCS_CE_N', '~{CE}'), 19: ('VCS_A10', 'A10'),
    20: (NO_CONNECT, '~{OE}'), 21: ('VCS_A11', 'A11'), 22: ('VCS_A9', 'A9'), 23: ('VCS_A8', 'A8'),
    24: ('VCS_VCC', 'VCC'),
}
assert sorted(SOCKET) == list(range(1, 25))

# ---- GPIO map (docs/design.md 3): GPIO -> RP-side net ---------------------------------------------------------
GPIO_NET = {}
for _n in range(13):
    GPIO_NET[_n] = 'A8_A%d' % _n                    # straight from the edge
for _n in range(8):
    GPIO_NET[13 + _n] = 'A8_DS%d' % _n              # after the 33R
GPIO_NET.update({21: 'A8_S4_N', 22: 'A8_RW', 23: 'A8_PHI2'})
for _n in range(8):
    GPIO_NET[24 + _n] = 'VCS_DS%d' % _n             # after the 33R
GPIO_NET.update({32: 'VCS_CE_N', 33: 'VCS_SENSE', 34: 'LED', 35: 'GP35'})
for _n in range(4):
    GPIO_NET[36 + _n] = 'VCS_A%d' % _n              # straight from the socket
for _n in range(8):
    GPIO_NET[40 + _n] = 'VCS_AB%d' % (4 + _n)       # A4-A11 through the 74LVC541
assert sorted(GPIO_NET) == list(range(48))


class Part:
    def __init__(self, ref, lib_id, value, footprint, pins, lcsc='', mpn='', mfr='', desc='', key=None,
                 bom=True, datasheet=''):
        self.ref, self.lib_id, self.value, self.footprint = ref, lib_id, value, footprint
        self.pins = {str(pad): net for pad, net in pins.items()}
        self.lcsc, self.mpn, self.mfr, self.desc, self.key = lcsc, mpn, mfr, desc, key or ref
        self.bom, self.datasheet = bom, datasheet
        self.dnp = False


PARTS = []
_count = {}


def add(prefix, lib_id, value, footprint, pins, **kw):
    _count[prefix] = _count.get(prefix, 0) + 1
    part = Part('%s%d' % (prefix, _count[prefix]), lib_id, value, footprint, pins, **kw)
    PARTS.append(part)
    return part


RES = {'1k': ('0603WAF1001T5E', 'C21190'), '5.1k': ('0603WAF5101T5E', 'C23186'),
       '10k': ('0603WAF1002T5E', 'C25804'), '20k': ('0603WAF2002T5E', 'C4184'),
       '680R': ('0603WAF6800T5E', 'C23228')}
RES0402 = {'27R': ('0402WGF270JTCE', 'C25100'), '33R': ('0402WGF330JTCE', 'C25105'),
           '1k': ('0402WGF1001TCE', 'C11702')}
CAP = {'15pF': (C0603, 'CL10C150JB8NNNC', 'C1644'),
       '100nF': (C0603, 'CC0603KRX7R9BB104', 'C14663'),
       '1uF': (C0603, 'CL10A105KB8NNNC', 'C15849'),
       '10uF': (C0603, 'CL10A106KP8NNNC', 'C19702'),
       '100nF/0402': (FOOTPRINT('RPI_C0402'), 'CL05B104KO5NNNC', 'C1525'),
       '4.7uF/0402': (FOOTPRINT('RPI_C0402'), 'CL05A475MP5NRNC', 'C23733'),
       '4.7uF/0402w': (FOOTPRINT('RPI_C0402_wide'), 'CL05A475MP5NRNC', 'C23733')}
MFR = {'RP2354B': 'Raspberry Pi', 'SN74LVC541APWR': 'Texas Instruments', 'XC6206P332MR-G': 'Torex',
       'SS34': 'MDD (Microdiode Semiconductor)', 'USBLC6-2SC6': 'STMicroelectronics',
       'TYPE-C-31-M-12': 'Korean Hroparts Elec', 'TS-1187A-B-A-B': 'XKB Connection', 'KT-0603R': 'Hubei KENTO Elec',
       'AOTA-B201610S3R3-101-T': 'Abracon', 'ABM8-272-T3': 'Abracon', '4D03WGJ0330T5E': 'UNI-ROYAL',
       'KH-2.54FH-1X12P-H8.5': 'Shenzhen Kinghelm Elec', 'CC0603KRX7R9BB104': 'YAGEO'}
for _v in list(RES.values()) + list(RES0402.values()):
    MFR.setdefault(_v[0], 'UNI-ROYAL')
for _v in CAP.values():
    MFR.setdefault(_v[1], 'Samsung Electro-Mechanics')


def resistor(value, first, second, desc='', key=None):
    mpn, lcsc = RES[value]
    return add('R', 'Device:R', value, R0603, {1: first, 2: second}, lcsc=lcsc, mpn=mpn, mfr=MFR[mpn], desc=desc,
               key=key)


def resistor_0402(value, first, second, desc='', key=None):
    mpn, lcsc = RES0402[value]
    return add('R', 'Device:R', value.split('/')[0], R0402, {1: first, 2: second}, lcsc=lcsc, mpn=mpn, mfr=MFR[mpn],
               desc=desc, key=key)


def capacitor(value, first, second='GND', desc='', key=None):
    footprint, mpn, lcsc = CAP[value]
    return add('C', 'Device:C', value.split('/')[0], footprint, {1: first, 2: second}, lcsc=lcsc, mpn=mpn,
               mfr=MFR[mpn], desc=desc, key=key)


def series_array(pairs, desc, key):
    """4D03WGJ0330T5E, 4 x 33R convex 0603: element k joins pad k and pad 9 - k (pads 1-4 on one side).
    pairs: [(pad-k side net, pad 9-k side net)] for k = 1..4."""
    pins = {}
    for idx, (first, second) in enumerate(pairs):
        pins[idx + 1], pins[8 - idx] = first, second
    return add('RN', '%s:R_Pack04_Split' % LIB, '4x33R', FOOTPRINT('R_Array_Convex_4x0603'), pins,
               lcsc='C25508', mpn='4D03WGJ0330T5E', mfr='UNI-ROYAL', desc=desc, key=key)


def test_pad(net, desc, key):
    return add('TP', 'Connector:TestPoint', net if net else 'TP', FOOTPRINT('TestPoint_Pad_D1.5mm'), {1: net},
               desc=desc, key=key, bom=False)


# ===================================================================================================================
# the RP2354B.  Every supply pin on +3V3 (IOVDD x8, ADC_AVDD, VREG_VIN, USB_OTP_VDD, QSPI_IOVDD).
rp_pins = {30: 'XIN', 31: 'XOUT', 33: 'SWCLK', 34: 'SWDIO', 35: 'RUN', 59: RAIL,
           61: 'VREG_AVDD', 62: 'GND', 63: 'RP_LX', 64: RAIL, 65: 'DVDD',
           66: 'RP_USB_DM', 67: 'RP_USB_DP', 68: RAIL, 69: RAIL,
           70: NO_CONNECT, 71: NO_CONNECT, 72: NO_CONNECT, 73: NO_CONNECT, 74: NO_CONNECT,   # flash in the package
           75: 'QSPI_SS', 81: 'GND'}
rp_pins.update({pin: RAIL for pin in RP_IOVDD_PINS})
rp_pins.update({pin: 'DVDD' for pin in RP_DVDD_PINS})
for _g, _pin in RP_GPIO_PIN.items():
    rp_pins[_pin] = GPIO_NET[_g]
U_RP = add('U', '%s:RP2354B_Split' % LIB, 'RP2354B', FOOTPRINT('QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm'), rp_pins,
           lcsc='C39843328', mpn='RP2354B', mfr='Raspberry Pi',
           desc='RP2350B + 2 MB flash in package: serves the 800 and 2600 buses', key='U_RP',
           datasheet='https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf')

# -- the 800's right slot: gold fingers on the tab
add('J', '%s:Atari800_Right_Slot' % LIB, 'Atari 800 right slot', FOOTPRINT('Atari8_Cart_Edge_30'),
    {pad: net for pad, (net, _name) in SLOT.items()},
    desc='Atari 8-bit cartridge edge, 15/30 at 0.100 in: A-S on F.Cu (the face toward the 800\'s keyboard), 1-15 on '
    'B.Cu, letter k over number k; hard gold, bevelled', key='J_SLOT', bom=False)

# -- the 2732 socket: two 1x12 female headers on the DIP-24 600-mil pattern
add('J', '%s:Socket2732_Pins1_12' % LIB, '2732 socket 1-12', FOOTPRINT('PinSocket_1x12_P2.54mm_Vertical'),
    {pin: SOCKET[pin][0] for pin in range(1, 13)}, lcsc='C2905419', mpn='KH-2.54FH-1X12P-H8.5',
    mfr=MFR['KH-2.54FH-1X12P-H8.5'],
    desc='2732 socket, pins 1-12 (A7..A0, D0..D2, GND): 1x12 female header, the DIP-24 600-mil row', key='J_SOCKA')
add('J', '%s:Socket2732_Pins13_24' % LIB, '2732 socket 13-24', FOOTPRINT('PinSocket_1x12_P2.54mm_Vertical'),
    {pin - 12: SOCKET[pin][0] for pin in range(13, 25)}, lcsc='C2905419', mpn='KH-2.54FH-1X12P-H8.5',
    mfr=MFR['KH-2.54FH-1X12P-H8.5'],
    desc='2732 socket, pins 13-24 (D3..D7, /CE, A10, /OE, A11, A9, A8, VCC): 1x12 female header, header pin k = '
    'socket pin 12 + k', key='J_SOCKB')

# -- the data lines' 33R series resistors (both buses), element k joins the edge/socket side and the RP side
series_array([('A8_D%d' % n, 'A8_DS%d' % n) for n in range(0, 4)], '800 D0-D3 series 33R', 'RN_A8L')
series_array([('A8_D%d' % n, 'A8_DS%d' % n) for n in range(4, 8)], '800 D4-D7 series 33R', 'RN_A8H')
series_array([('VCS_DS%d' % n, 'VCS_D%d' % n) for n in range(0, 4)], '2600 D0-D3 series 33R', 'RN_VCSL')
series_array([('VCS_DS%d' % n, 'VCS_D%d' % n) for n in range(4, 8)], '2600 D4-D7 series 33R', 'RN_VCSH')

# -- 2600 A4-A11 -> GPIO40-47: 74LVC541 at 3.3 V (5 V-tolerant inputs, Ioff), always on: /OE1 and /OE2 to GND.
# Channel k: input A_k (pad 1 + k), output Y_k (pad 19 - k).  LVC541_CH: channel -> socket address bit.
LVC541_CH = {k: 3 + k for k in range(1, 9)}     # Y1..Y8 -> GPIO40..47 in order (gen_pcb turns it 270)
_lvc = {1: 'GND', 19: 'GND', 10: 'GND', 20: RAIL}
for _k, _bit in LVC541_CH.items():
    _lvc[1 + _k] = 'VCS_A%d' % _bit
    _lvc[19 - _k] = 'VCS_AB%d' % _bit
add('U', '%s:74LVC541_Flow' % LIB, '74LVC541', FOOTPRINT('TSSOP-20_4.4x6.5mm_P0.65mm'), _lvc, lcsc='C113281',
    mpn='SN74LVC541APWR', mfr='Texas Instruments',
    desc='2600 A4-A11 -> GPIO40-47 (the RP\'s ADC pins are not 5 V-tolerant); always enabled', key='U_541',
    datasheet='https://www.ti.com/lit/ds/symlink/sn74lvc541a.pdf')
capacitor('100nF', RAIL, desc='74LVC541 decoupling', key='C_541')
# 100k pull-downs on the '541's inputs: CMOS inputs never float with the 2600 off or the ribbon out
def pulldown_array(nets, desc, key):
    pins = {}
    for idx, net in enumerate(nets):
        pins[idx + 1], pins[8 - idx] = net, 'GND'
    return add('RN', '%s:R_Pack04_Split' % LIB, '4x100k', FOOTPRINT('R_Array_Convex_4x0603'), pins,
               lcsc='C1996', mpn='4D03WGJ0104T5E', mfr='UNI-ROYAL', desc=desc, key=key)


pulldown_array(['VCS_A%d' % n for n in range(4, 8)], '74LVC541 input pull-downs A4-A7', 'RN_PDL')
pulldown_array(['VCS_A%d' % n for n in range(8, 12)], '74LVC541 input pull-downs A8-A11', 'RN_PDH')

# -- the 2600's VCC: sense divider onto GPIO33 (5 V x 20k / 30k = 3.33 V)
resistor('10k', 'VCS_VCC', 'VCS_SENSE', desc='2600 VCC sense, upper', key='R_SNSH')
resistor('20k', 'VCS_SENSE', 'GND', desc='2600 VCC sense, lower', key='R_SNSL')

# -- LED on GPIO34, test pad on GPIO35
resistor('680R', 'LED', 'LED_A', desc='LED series (~2 mA)', key='R_LED')
add('D', 'Device:LED', 'red', FOOTPRINT('LED_0603_1608Metric'), {1: 'GND', 2: 'LED_A'}, lcsc='C2286',
    mpn='KT-0603R', mfr=MFR['KT-0603R'], desc='activity LED (GPIO34)', key='D_LED')
test_pad('GP35', 'test pad: GPIO35 (spare)', 'TP_GP35')

# ---- the RP core ---------------------------------------------------------------------------------------------------
NARROW = (5, 10, 15, 24, 29, 32, 41, 50, 51, 76)
for _pin in RP_IOVDD_PINS:
    capacitor('100nF/0402' if _pin in NARROW else '100nF', RAIL, desc='IOVDD decoupling (pin %d)' % _pin,
              key='C_IOV%d' % _pin)
capacitor('100nF/0402', RAIL, desc='QSPI_IOVDD decoupling', key='C_QSPI')
capacitor('100nF/0402', RAIL, desc='USB_OTP_VDD decoupling', key='C_OTP')
capacitor('100nF', RAIL, desc='ADC_AVDD decoupling', key='C_ADC')
capacitor('10uF', RAIL, desc='RP rail bulk (at the RP)', key='C_IOBULK')
capacitor('4.7uF/0402w', RAIL, desc='VREG_VIN input (C_IN, at the pins)', key='C_VREGIN')
for _pin in RP_DVDD_PINS:
    capacitor('100nF/0402' if _pin in NARROW else '100nF', 'DVDD', desc='DVDD decoupling (pin %d)' % _pin,
              key='C_DV%d' % _pin)
capacitor('4.7uF/0402w', 'DVDD', desc='core regulator output (C_OUT)', key='C_DVBULK')
resistor_0402('33R', RAIL, 'VREG_AVDD', desc='VREG_AVDD filter', key='R_AVDD')
capacitor('4.7uF/0402', 'VREG_AVDD', desc='VREG_AVDD filter', key='C_AVDD')
add('L', 'Device:L', '3.3uH', FOOTPRINT('RPI_L_AOTA-B201610S3R3'), {1: 'DVDD', 2: 'RP_LX'}, lcsc='C42411119',
    mpn='AOTA-B201610S3R3-101-T', mfr='Abracon', desc='RP2350 core SMPS inductor (polarity marked)', key='L_RP')
add('Y', 'Device:Crystal_GND24', '12MHz', FOOTPRINT('Crystal_SMD_3225-4Pin_3.2x2.5mm'),
    {1: 'XIN', 2: 'GND', 3: 'XOUT_Y', 4: 'GND'}, lcsc='C20625731', mpn='ABM8-272-T3', mfr='Abracon',
    desc='RP2350 12 MHz crystal', key='Y_RP')
capacitor('15pF', 'XIN', desc='crystal load', key='C_XIN')
capacitor('15pF', 'XOUT_Y', desc='crystal load', key='C_XOUT')
resistor_0402('1k', 'XOUT', 'XOUT_Y', desc='crystal drive limit (0402 in XOUT\'s pin lane)', key='R_XOUT')
resistor('10k', RAIL, 'RUN', desc='RUN pull-up', key='R_RUN')
add('SW', 'Switch:SW_Push', 'RUN', FOOTPRINT('SW_SPST_TS-1187A'), {1: 'RUN', 2: 'GND'}, lcsc='C318884',
    mpn='TS-1187A-B-A-B', mfr=MFR['TS-1187A-B-A-B'], desc='RP2354B reset (RUN low)', key='SW_RUN')
resistor('10k', RAIL, 'QSPI_SS', desc='QSPI_SS pull-up', key='R_SS')
resistor('1k', 'QSPI_SS', 'BOOTSEL_BTN', desc='BOOTSEL button series', key='R_BSEL')
add('SW', 'Switch:SW_Push', 'BOOTSEL', FOOTPRINT('SW_SPST_TS-1187A'), {1: 'BOOTSEL_BTN', 2: 'GND'},
    lcsc='C318884', mpn='TS-1187A-B-A-B', mfr=MFR['TS-1187A-B-A-B'],
    desc='BOOTSEL: hold while pressing RUN for the UF2 drive', key='SW_BOOTSEL')
test_pad('SWCLK', 'SWD clock', 'TP_SWCLK')
test_pad('SWDIO', 'SWD data', 'TP_SWDIO')
test_pad('GND', 'SWD ground', 'TP_GND')
test_pad('RUN', 'RUN (reset)', 'TP_RUN')

# the USB pair's 27R (Raspberry Pi's minimal design, in the graft)
resistor_0402('27R', 'USB_DP', 'RP_USB_DP', desc='USB D+ series', key='R_USBP')
resistor_0402('27R', 'USB_DM', 'RP_USB_DM', desc='USB D- series', key='R_USBM')

# ---- USB-C (firmware updates: UF2 via BOOTSEL) ---------------------------------------------------------------------
add('J', '%s:USB_C_HRO' % LIB, 'USB-C', FOOTPRINT('USB_C_Receptacle_HRO_TYPE-C-31-M-12'),
    {'A1': 'GND', 'A12': 'GND', 'B1': 'GND', 'B12': 'GND', 'A4': 'VBUS', 'A9': 'VBUS', 'B4': 'VBUS', 'B9': 'VBUS',
     'A5': 'CC1', 'B5': 'CC2', 'A6': 'USB_DP', 'B6': 'USB_DP', 'A7': 'USB_DM', 'B7': 'USB_DM',
     'A8': NO_CONNECT, 'B8': NO_CONNECT, 'SH': 'GND'},
    lcsc='C165948', mpn='TYPE-C-31-M-12', mfr=MFR['TYPE-C-31-M-12'], desc='USB-C: firmware (UF2) and bench power',
    key='J_USB')
resistor('5.1k', 'CC1', 'GND', desc='UFP Rd', key='R_CC1')
resistor('5.1k', 'CC2', 'GND', desc='UFP Rd', key='R_CC2')
add('U', 'Power_Protection:USBLC6-2SC6', 'USBLC6-2SC6', FOOTPRINT('SOT-23-6'),
    {1: 'USB_DP', 2: 'GND', 3: 'USB_DM', 4: 'USB_DM', 5: 'VBUS', 6: 'USB_DP'}, lcsc='C7519', mpn='USBLC6-2SC6',
    mfr=MFR['USBLC6-2SC6'], desc='USB ESD: D+, D-, VBUS', key='U_ESD')
resistor('10k', 'VBUS', 'GND', desc='VBUS pull-down: holds VBUS low against the OR diode\'s leakage', key='R_VBUS')

# ---- power: three Schottkys OR the 800's +5V, VBUS and the 2600's VCC; XC6206 to +3V3 ----------------------------
def schottky(anode, desc, key):
    return add('D', 'Device:D_Schottky', 'SS34', FOOTPRINT('D_SMA'), {1: VIN, 2: anode}, lcsc='C8678', mpn='SS34',
               mfr=MFR['SS34'], desc=desc, key=key)


schottky('A8_5V', 'OR: the 800\'s +5V (slot pin 13)', 'D_A8')
schottky('VBUS', 'OR: USB VBUS', 'D_USB')
schottky('VCS_VCC', 'OR: the 2600\'s VCC (socket pin 24)', 'D_VCS')
capacitor('10uF', VIN, desc='LDO input bulk', key='C_VIN')
capacitor('1uF', VIN, desc='LDO input', key='C_LDOIN')
add('U', 'Regulator_Linear:XC6206PxxxMR', 'XC6206P332MR', FOOTPRINT('SOT-23'), {1: 'GND', 2: RAIL, 3: VIN},
    lcsc='C5446', mpn='XC6206P332MR-G', mfr=MFR['XC6206P332MR-G'], desc='3.3 V LDO, 200 mA, 6 V max in',
    key='U_LDO', datasheet='https://product.torexsemi.com/system/files/series/xc6206.pdf')
capacitor('10uF', RAIL, desc='LDO output', key='C_LDOOUT')
capacitor('100nF', 'A8_5V', desc='slot +5V decoupling', key='C_A85V')
capacitor('100nF', 'VCS_VCC', desc='2600 VCC decoupling', key='C_VCSVCC')

PWR_FLAG_NETS = ['GND', 'VBUS', VIN, RAIL, 'DVDD', 'A8_5V', 'VCS_VCC']

BY_REF = {part.ref: part for part in PARTS}
KEY = {part.key: part.ref for part in PARTS}
BY_KEY = {part.key: part for part in PARTS}
assert len(KEY) == len(PARTS), 'duplicate keys'


def nets():
    """net -> [(ref, pad)]"""
    out = {}
    for part in PARTS:
        for pad, net in part.pins.items():
            if net:
                out.setdefault(net, []).append((part.ref, pad))
    return out


if __name__ == '__main__':
    found = nets()
    print('%d parts, %d nets' % (len(PARTS), len(found)))
    for net, pads in sorted(found.items()):
        if len(pads) < 2:
            print('single-pad net:', net, pads)
