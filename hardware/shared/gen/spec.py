"""The circuit: the only maintained electrical source.

control_half() and signal_half() together are the LM13700 amplifier cell. They are kept apart from the rest of the wavefolder so
that another module can copy one or both. Every pin of every part is listed; None is a deliberate no-connect. Orderable
identities live here once; the evidence for them is in the component owner bundles.
"""
from __future__ import annotations

from core import Part, Sheet

LIB = 'tzdm-fold'
BOARD = 'tzdm-fold-3u'
FOLDER = {BOARD: f'hardware/{BOARD}'}
GND, VCC, VEE, P5V = 'GND', 'VCC', 'VEE', '+5V'

R0603, R1206, C0603, C1206 = 'R_0603_1608Metric', 'R_1206_3216Metric', 'C_0603_1608Metric', 'C_1206_3216Metric'
JACK_FP, POT_FP = 'Jack_3.5mm_HOAUC_PJ301CM', 'PTV09A-4020F'
SMALL_FP = 'Potentiometer_Alpha_RV09AF-40'                  # the small potentiometer: its knurled shaft is the knob
SLIDER_FP = 'Slider_Bourns_PTL30'
POT_FPS = (POT_FP, SMALL_FP)
TRIM_FP, POWER_FP = 'Potentiometer_Bourns_TC33X_Vertical', 'IDC-Header_2x05_XUNPU_Vertical'

# Parts that stand on the front of the board. Everything else stands on the rear.
FRONT_FP = {JACK_FP, SLIDER_FP, *POT_FPS}
THROUGH_FP = FRONT_FP | {POWER_FP}


def _r(value, mpn, lcsc, fp=R0603):
    return ('R', value, fp, mpn, 'YAGEO', lcsc)


# kind: (symbol, value, footprint, MPN, manufacturer, LCSC code; empty = none adopted)
LINES = {
    'jack': ('PJ301CM', 'PJ301CM', JACK_FP, 'HYCW-PJ301CM-146B', 'HOAUC', 'C56407603'),
    'slider': ('PTL30', '10k linear, red lamp', SLIDER_FP, 'PTL30-10R0-103B2', 'Bourns', 'C17590043'),
    'pot10k': ('PTV09A', '10k linear, centre click', POT_FP, 'PTV09A-4225F-B103', 'Bourns', 'C5440403'),
    'small100k': ('RV09AF', '100k linear, centre click', SMALL_FP, 'RV09AF-40-25K-B100K-0C85', 'Alpha', ''),
    'power': ('Conn_02x05_Odd_Even', 'IDC2.54-01-05PZS', POWER_FP, 'IDC2.54-01-05PZS', 'XUNPU', 'C7501626'),
    'ota': ('LM13700', 'LM13700MX/NOPB', 'SOIC-16_3.9x9.9mm_P1.27mm', 'LM13700MX/NOPB', 'Texas Instruments', 'C174050'),
    'opamp': ('OPA4197IPWR', 'OPA4197IPWR', 'TSSOP-14_4.4x5mm_P0.65mm', 'OPA4197IPWR', 'Texas Instruments', 'C2057327'),
    'regulator': ('UA78L05ACDR', 'UA78L05ACDR', 'SOIC-8_3.9x4.9mm_P1.27mm', 'UA78L05ACDR', 'Texas Instruments', 'C87360'),
    'pnp': ('MMBT3906', 'MMBT3906,215', 'SOT-23', 'MMBT3906,215', 'Nexperia', 'C75549'),
    'diodes': ('BAV99', 'BAV99,215', 'SOT-23', 'BAV99,215', 'Nexperia', 'C2500'),
    'schottky': ('D_Schottky', 'SS14', 'D_SMA', 'SS14-E3/61T', 'Vishay', 'C47460'),
    'fuse': ('Polyfuse', '160mA 30V PTC', R1206, '1206L016WR', 'Littelfuse', 'C151161'),
    'trim1k': ('TC33X', '1k', TRIM_FP, 'TC33X-2-102E', 'Bourns', 'C719174'),
    'trim10k': ('TC33X', '10k', TRIM_FP, 'TC33X-2-103E', 'Bourns', 'C719176'),
    '100R': _r('100 1%', 'RC0603FR-07100RL', 'C105588'), '330R': _r('330 1%', 'RC0603FR-07330RL', 'C105881'),
    '499R': _r('499 1%', 'RC0603FR-07499RL', 'C137714'), '1k': _r('1k 1%', 'RC0603FR-071KL', 'C22548'),
    '2.2k': _r('2.2k 1%', 'RC0603FR-072K2L', 'C114662'),
    '10k': _r('10k 1%', 'RC0603FR-0710KL', 'C98220'), '12.1k': _r('12.1k 1%', 'RC0603FR-0712K1L', 'C123417'),
    '13.3k': _r('13.3k 1%', 'RC0603FR-0713K3L', 'C185373'), '20k': _r('20k 1%', 'RC0603FR-0720KL', 'C105575'),
    '100k': _r('100k 1%', 'RC0603FR-07100KL', 'C14675'), '110k': _r('110k 1%', 'RC0603FR-07110KL', 'C137807'),
    '130k': _r('130k 1%', 'RC0603FR-07130KL', 'C163432'), '39k': _r('39k 1%', 'RC0603FR-0739KL', 'C163424'),
    '220k': _r('220k 1%', 'RC0603FR-07220KL', 'C123420'), '330k': _r('330k 1%', 'RC0603FR-07330KL', 'C114618'),
    '1M': _r('1M 1%', 'RC0603FR-071ML', 'C105578'), '1.5M': _r('1.5M 1%', 'RC0603FR-071M5L', 'C137773'),
    '1k-out': _r('1k 1% 0.25W', 'RC1206FR-071KL', 'C131398', R1206),
    '10p': ('C', '10p 50V C0G', C0603, 'CC0603JRNPO9BN100', 'YAGEO', 'C106245'),
    '22p': ('C', '22p 50V C0G', C0603, 'CC0603JRNPO9BN220', 'YAGEO', 'C105620'),
    '100p': ('C', '100p 50V C0G', C0603, 'CC0603JRNPO9BN101', 'YAGEO', 'C14665'),
    '100n': ('C', '100n 50V X7R', C0603, 'CC0603KRX7R9BB104', 'YAGEO', 'C14663'),
    '100n-c0g': ('C', '100n 50V C0G', C1206, 'CGA5L2C0G1H104JT0Y0N', 'TDK', 'C338082'),
    '1u': ('C', '1u 50V X5R', C0603, 'CL10A105KB8NNNC', 'Samsung Electro-Mechanics', 'C15849'),
    '10u': ('C', '10u 50V X5R', C1206, 'CL31A106KBHNNNE', 'Samsung Electro-Mechanics', 'C13585'),
}

# Panel: reference: (name, net of the tip); inputs have their switch contact on GND, so an unpatched input reads 0 V.
JACKS = {'J1': ('IN', 'IN'), 'J2': ('FOLD CV', 'FOLD_CV'), 'J3': ('BIAS CV', 'BIAS_CV'), 'J4': ('OUT', 'OUT')}
INPUTS = ('J1', 'J2', 'J3')
# reference: (name, kind, counter-clockwise or lower end, wiper, clockwise or upper end)
POTS = {'RV1': ('FOLD', 'slider', GND, 'FOLD_W', P5V), 'RV2': ('CV depth', 'small100k', GND, 'DEPTH_W', 'FOLD_CV'),
        'RV3': ('BIAS', 'pot10k', GND, 'BIAS_W', P5V), 'RV4': ('LEVEL', 'slider', GND, 'LEVEL_W', 'CL')}
# Lamp in the lever of a slider: (anode, cathode). Bourns PTL data sheet, page 4, Circuit: B is plus, E is minus, L is a dummy terminal.
LAMPS = {'RV1': ('FOLD_B', 'FOLD_E'), 'RV4': ('LEVEL_B', 'LEVEL_E')}
STAGES = 4

# OPA4197 TSSOP-14 sections: (output, inverting, non-inverting); section 5 is the supply pair 4 and 11.
QUAD = {1: ('1', '2', '3'), 2: ('7', '6', '5'), 3: ('8', '9', '10'), 4: ('14', '13', '12')}
# LM13700 halves: (bias, diode bias, non-inverting, inverting, output, buffer in, buffer out); section 3 is the supply pair 11 and 6.
OTA = {1: ('1', '2', '3', '4', '5', '7', '8'), 2: ('16', '15', '14', '13', '12', '10', '9')}


class _Builder:
    """Collects the parts of one sheet on a grid and numbers resistors, capacitors, diodes and trimmers from a base."""

    def __init__(self, base: int):
        self.base, self.count, self.parts, self.spot = base, {}, [], 0

    def _place(self):
        column, row = self.spot % 10, self.spot // 10
        self.spot += 1
        return round(38.1 + 55.88 * column, 4), round(43.18 + 50.8 * row, 4)

    def add(self, kind, pins, role, ref=None, unit=1):
        symbol, value, fp, mpn, maker, lcsc = LINES[kind]
        if ref is None:
            prefix = {'R': 'R', 'C': 'C', 'Polyfuse': 'F'}.get(symbol, 'D')
            self.count[prefix] = self.count.get(prefix, 0) + 1
            ref = f'{prefix}{self.base + self.count[prefix]}'
        if not isinstance(pins, dict):
            pins = {str(n): net for n, net in enumerate(pins, 1)}
        self.parts.append(Part(symbol, ref, *self._place(), pins, value, f'{LIB}:{fp}', {'MPN': mpn, 'Manufacturer': maker, 'LCSC': lcsc, 'Role': role}, unit))
        return ref

    def amp(self, section, out, minus, plus, role):
        ref, unit = section
        self.add('opamp', dict(zip(QUAD[unit], (out, minus, plus))), role, ref, unit)

    def supply(self, kind, ref, unit, pins):
        """Supply pins of a chip with a 100 nF capacitor at each."""
        self.add(kind, dict(zip(pins, (VCC, VEE))), 'supply pins', ref, unit)
        self.add('100n', (VCC, GND), f'{ref} VCC decoupling')
        self.add('100n', (GND, VEE), f'{ref} VEE decoupling')

    def panel(self, *refs):
        for ref in refs:
            if ref in JACKS:
                name, net = JACKS[ref]
                self.add('jack', {'T': net, 'S': GND, 'TN': GND if ref in INPUTS else None}, name, ref)
            else:
                name, kind, low, wiper, high = POTS[ref]
                rest = {'B': LAMPS[ref][0], 'E': LAMPS[ref][1], 'L': None} if ref in LAMPS else {'4': GND, '5': GND}
                self.add(kind, {'1': low, '2': wiper, '3': high, **rest}, name, ref)

    def lamp(self, section, slider, source):
        """Current through the lamp of a slider: the voltage of source over 2.2k. The diode carries the current while source is negative, so
        the lamp stays dark, sees no reverse voltage, and the amplifier keeps its loop closed."""
        anode, cathode = LAMPS[slider]
        name = POTS[slider][0]
        self.amp(section, anode, cathode, source, f'{name} lamp driver')
        self.add('2.2k', (cathode, GND), f'{name} lamp current')
        self.add('diodes', (cathode, None, anode), f'{name} lamp: carries the current of negative voltages; second diode unused')

    def flags(self, *nets):
        for net in nets:
            self.parts.append(Part('PWR_FLAG', f'#FLG{self.base + len(self.parts)}', *self._place(), {'1': net}, 'PWR_FLAG', flag=True))

    def sheet(self, name, title):
        return Sheet(name, title, tuple(self.parts))


# --- the amplifier cell -------------------------------------------------------------------------------------------------------------

def control_half(b: _Builder, amp, transistor: str, vsum: str, bias: tuple[str, ...], limit: str) -> None:
    """Currents into vsum (held at 0 V) come out of the PNP as LM13700 bias current; a negative sum gives none.

    amp: (reference, section) of the op amp. bias: nets of the bias pins; the current divides evenly between them. Add one resistor
    per control voltage from outside; the limit resistors, one per bias pin, set the ceiling."""
    out, base, collector = f'{vsum}_DRV', f'{vsum}_B', f'{vsum}_C'
    b.amp(amp, out, vsum, GND, 'control amplifier, holds the summing node at 0 V')
    b.add('1k', (out, base), 'control transistor base')
    b.add('pnp', (base, vsum, collector), 'control transistor: emitter on the summing node', transistor)
    for net in bias:
        b.add(limit, (collector, net), 'bias current ceiling')
    b.add('100p', (out, vsum), 'control loop compensation')
    b.add('diodes', (out, None, vsum), 'holds the summing node when the sum is negative; second diode unused')
    b.add('1.5M', (vsum, VEE), 'dead zone: 8 uA against the control voltages')


def signal_half(b: _Builder, ota: str, amp, source: str, bias: tuple[str, ...], out: str, mid: str, trimmers) -> None:
    """Attenuator and offset trimmer at the inputs of the LM13700, and the op amp that turns its output current into a voltage.

    source goes to the inverting input, so that the two inversions cancel. mid is the op amp's non-inverting input. bias: one net
    uses half 1 of the chip; two nets put both halves in parallel, which lowers the noise at the same gain."""
    gain, offset = trimmers
    sig, ofs, current = f'{out}_SIG', f'{out}_OFS', f'{out}_I'
    for half, net in enumerate(bias, 1):
        b.add('ota', dict(zip(OTA[half], (net, None, ofs, sig, current, GND, None))), 'voltage controlled amplifier', ota, half)
    b.add('100k', (source, sig), 'input attenuator')
    b.add('330R', (sig, f'{out}_TRIM'), 'input attenuator')
    b.add('trim1k', (f'{out}_TRIM', GND, GND), 'DRIVE: clockwise is more', gain)
    b.add('330k', (P5V, sig), 'moves the offset trimmer range to both sides of zero')
    b.add('trim10k', (GND, f'{out}_OFS_W', P5V), 'OFFSET', offset)
    b.add('130k', (f'{out}_OFS_W', ofs), 'offset trimmer range')
    b.add('499R', (ofs, GND), 'offset input')
    b.amp(amp, out, current, mid, 'drive amplifier, current to voltage')
    b.add('20k', (out, current), 'drive amplifier feedback')
    b.add('22p', (out, current), 'drive amplifier compensation')


# --- sheets -------------------------------------------------------------------------------------------------------------------------

def _power() -> Sheet:
    b = _Builder(0)
    b.add('power', ('NEG_RAW',) * 2 + (GND,) * 6 + ('POS_RAW',) * 2, 'Eurorack 10-pin: 1-2 -12 V (red stripe), 3-8 GND, 9-10 +12 V', 'P1')
    b.add('schottky', ('POS_D', 'POS_RAW'), '+12 V reverse polarity')
    b.add('fuse', ('POS_D', VCC), '+12 V resettable fuse')
    b.add('10u', (VCC, GND), 'VCC bulk')
    b.add('schottky', ('NEG_RAW', 'NEG_D'), '-12 V reverse polarity')
    b.add('fuse', ('NEG_D', VEE), '-12 V resettable fuse')
    b.add('10u', (GND, VEE), 'VEE bulk')
    b.add('100R', (VCC, 'REG_IN'), '+5 V supply filter')
    b.add('1u', ('REG_IN', GND), 'regulator input')
    b.add('regulator', {'8': 'REG_IN', **{p: GND for p in '2367'}, '1': P5V, '4': None, '5': None}, '+5 V for the controls and trimmers', 'U4')
    b.add('10u', (P5V, GND), '+5 V bulk')
    b.flags(GND, VCC, VEE, 'REG_IN')
    return b.sheet('power', 'Power entry and +5 V')


def _control() -> Sheet:
    b = _Builder(10)
    b.panel('J2', 'RV2', 'RV1')
    # Depth knob: the output is (2 w - 1) times the CV.
    b.add('100k', ('FOLD_CV', 'DEPTH_FB'), 'CV depth input')
    b.add('100k', ('DEPTH', 'DEPTH_FB'), 'CV depth feedback')
    b.add('22p', ('DEPTH', 'DEPTH_FB'), 'CV depth compensation')
    b.add('10k', ('DEPTH_W', 'DEPTH_P'), 'CV depth input protection')
    b.amp(('U1', 1), 'DEPTH', 'DEPTH_FB', 'DEPTH_P', 'CV depth')
    b.add('12.1k', ('FOLD_W', 'VSUM'), 'FOLD slider to the summing node')
    b.add('12.1k', ('DEPTH', 'VSUM'), 'FOLD CV to the summing node')
    control_half(b, ('U1', 2), 'Q1', 'VSUM', ('IABC1', 'IABC2'), '39k')
    b.supply('opamp', 'U1', 5, ('4', '11'))
    return b.sheet('control', 'FOLD control: CV depth and control half of the amplifier cell')


def _signal() -> Sheet:
    b = _Builder(30)
    b.panel('J1')
    signal_half(b, 'U3', ('U1', 3), 'IN', ('IABC1', 'IABC2'), 'DRV', 'DRV_MID', ('RV5', 'RV6'))
    b.panel('RV3', 'J3')
    b.add('110k', ('BIAS_W', 'DRV_I'), 'BIAS knob')
    b.add('220k', ('BIAS_CV', 'DRV_I'), 'BIAS CV')
    b.add('130k', (P5V, 'DRV_MID'), 'puts zero bias at the middle of the knob')
    b.add('10k', ('DRV_MID', GND), 'puts zero bias at the middle of the knob')
    b.supply('ota', 'U3', 3, ('11', '6'))
    sections = (('U1', 4), ('U2', 1), ('U2', 2), ('U2', 3))
    last = 'DRV'
    for n in range(1, STAGES + 1):
        clip, sense, out = f'C{n}', f'S{n}', f'F{n}'
        b.add('10k', (last, clip), f'stage {n} diode resistor')
        b.add('diodes', (GND, GND, clip), f'stage {n} diodes, one each way to GND')
        b.add('10k', (last, sense), f'stage {n} input')
        b.add('10k', (out, sense), f'stage {n} feedback')
        b.add('10p', (out, sense), f'stage {n} compensation')
        b.amp(sections[n - 1], out, sense, clip, f'stage {n}: twice the diode voltage minus the input')
        last = out
    b.add('1k', (last, 'CL'), 'overload clamp')
    b.add('diodes', (GND, GND, 'CL'), 'overload clamp, one each way to GND')
    b.panel('RV4')
    b.add('100n-c0g', ('LEVEL_W', 'OUT_P'), 'AC coupling')
    b.add('1M', ('OUT_P', GND), 'AC coupling')
    b.amp(('U2', 4), 'OUT_DRV', 'OUT_FB', 'OUT_P', 'output amplifier, gain 14.3')
    b.add('13.3k', ('OUT_DRV', 'OUT_FB'), 'output gain')
    b.add('1k', ('OUT_FB', GND), 'output gain')
    b.add('22p', ('OUT_DRV', 'OUT_FB'), 'output amplifier compensation')
    b.add('1k-out', ('OUT_DRV', 'OUT'), 'output short protection')
    b.panel('J4')
    b.supply('opamp', 'U2', 5, ('4', '11'))
    return b.sheet('signal', 'Signal path: signal half of the amplifier cell, bias, folder, output')


def _lamps() -> Sheet:
    b = _Builder(60)
    # Half of FOLD plus CV: the amount of folding before the ceiling of the amplifier.
    b.add('100k', ('FOLD_W', 'FOLD_M'), 'FOLD lamp: slider')
    b.add('100k', ('DEPTH', 'FOLD_M'), 'FOLD lamp: CV')
    b.lamp(('U5', 1), 'RV1', 'FOLD_M')
    b.lamp(('U5', 2), 'RV4', 'OUT_DRV')
    for section in (3, 4):
        spare = f'SPARE{section}'
        b.amp(('U5', section), spare, spare, GND, 'unused section')
    b.supply('opamp', 'U5', 5, ('4', '11'))
    return b.sheet('lamps', 'Lamps in the sliders: folding amount and output level')


BOARDS = {BOARD: ('tzdm-fold-3u: wavefolder', (_power(), _control(), _signal(), _lamps()))}


def parts(board: str) -> list[tuple[str, Part]]:
    """(sheet name, part) of every real part; a multi-unit part appears once per unit."""
    return [(s.name, p) for s in BOARDS[board][1] for p in s.parts if not p.flag]


def global_nets(board: str) -> set[str]:
    """Nets that more than one sheet uses."""
    where: dict[str, set[str]] = {}
    for sheet, p in parts(board):
        for net in p.pins.values():
            where.setdefault(net, set()).add(sheet)
    return {net for net, sheets in where.items() if net and len(sheets) > 1}


def placed(board: str = BOARD) -> dict[str, dict]:
    """{reference: {kind fields}} of every real part, for boards, parts lists and checks."""
    out: dict[str, dict] = {}
    for _, p in parts(board):
        out.setdefault(p.ref, dict(value=p.value, footprint=p.footprint.split(':')[1], **p.attributes))
    return out


def nets(board: str = BOARD) -> dict[tuple[str, str], str | None]:
    """(reference, pin) to KiCad net name; None is unconnected."""
    shared = global_nets(board)
    return {(p.ref, pin): net if net is None or net in shared else f'/{sheet}/{net}' for sheet, p in parts(board) for pin, net in p.pins.items()}


def plain(net: str) -> str:
    """Net name without its sheet path. The specification never uses one name for two nets."""
    return net.rsplit('/', 1)[-1]
