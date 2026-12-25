#!/usr/bin/env python3
"""Schematic gate, from KiCad's own ERC and netlist exports.

    python3 verify.py [--mutate]

check_nets() traces the circuit from the jacks and the header with the data sheet pin numbers below, without reading the
specification: it also runs on the pad nets of a board file. Every net it passes must hold exactly the listed terminals. The
netlist is then compared with the specification, and every part with the component inventory. --mutate breaks a copy once per
rule and requires the matching finding.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spec  # noqa: E402

REPO = HERE.parents[2]
KICAD = '10.0.9'
INVENTORY = REPO / '.claude/skills/component-spec-audit/references/inventory.json'
FIELDS = ('MPN', 'Manufacturer', 'LCSC')
KINDS = {line[3]: kind for kind, line in spec.LINES.items()}

# Data sheet pins. Two-pin resistors, capacitors and fuses have no polarity and need no entry.
PINS = {
    'power': {**dict.fromkeys(('1', '2'), 'neg'), **dict.fromkeys('345678', 'gnd'), **dict.fromkeys(('9', '10'), 'pos')},  # Doepfer A-100 10-pin bus
    'opamp': {'1': 'out1', '2': 'in1-', '3': 'in1+', '7': 'out2', '6': 'in2-', '5': 'in2+', '8': 'out3', '9': 'in3-', '10': 'in3+',
              '14': 'out4', '13': 'in4-', '12': 'in4+', '4': 'v+', '11': 'v-'},                                            # OPA4197 PW, TI SBOS737
    'ota': {'1': 'bias1', '2': 'diode1', '3': 'in1+', '4': 'in1-', '5': 'out1', '7': 'buffer-in1', '8': 'buffer-out1', '16': 'bias2', '15': 'diode2',
            '14': 'in2+', '13': 'in2-', '12': 'out2', '10': 'buffer-in2', '9': 'buffer-out2', '6': 'v-', '11': 'v+'},      # LM13700, TI SNOSBW2F
    'regulator': {'1': 'out', '2': 'gnd', '3': 'gnd', '6': 'gnd', '7': 'gnd', '8': 'in', '4': 'nc', '5': 'nc'},            # UA78L05 D, TI SLVS010X
    'pnp': {'1': 'b', '2': 'e', '3': 'c'},                                                                                 # MMBT3906, Nexperia
    'diodes': {'1': 'a', '2': 'k', '3': 'mid'},                                                                            # BAV99: anode 1, cathode 2, 3 common
    'schottky': {'1': 'k', '2': 'a'},                                                                                      # D_SMA footprint: pad 1 is the cathode band
    **dict.fromkeys(('pot10k', 'small100k'), {'1': 'ccw', '2': 'wiper', '3': 'cw', '4': 'tab', '5': 'tab'}),                 # PTV09A and RV09AF drawings
    'slider': {'1': 'low', '2': 'wiper', '3': 'high', 'L': 'free', 'E': 'lamp-k', 'B': 'lamp-a'},                          # PTL, page 4, Circuit: B (+), E (-), L dummy
    **dict.fromkeys(('trim1k', 'trim10k'), {'1': 'ccw', '2': 'wiper', '3': 'cw'}),                                         # TC33X drawing
    'jack': {'T': 'tip', 'TN': 'switch', 'S': 'sleeve'},
}
SECTIONS = '1234'


def kicad(*args) -> str:
    r = subprocess.run(['kicad-cli', *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f'kicad-cli {" ".join(map(str, args))} failed: {r.stdout}{r.stderr}')
    return r.stdout.strip()


def read_netlist(path: Path):
    """({net name: set of (ref, pin)}, {ref: (MPN, manufacturer, LCSC code, footprint)})."""
    root = ET.parse(path).getroot()
    nets = {n.get('name'): {(x.get('ref'), x.get('pin')) for x in n.iter('node')} for n in root.iter('net')}
    parts = {c.get('ref'): (*(c.findtext(f'fields/field[@name="{f}"]') or '' for f in FIELDS), c.findtext('footprint').split(':')[-1])
             for c in root.iter('comp')}
    return nets, parts


class Trace:
    """Follows nets through parts, and collects findings instead of stopping.

    A terminal is written kind.pin, such as pot10k.cw, or only the kind for a part without polarity. Op amp and LM13700 terminals
    leave out the section, because any section may do any job."""

    def __init__(self, nets, kinds):
        self.nets, self.kinds, self.errors = nets, kinds, []
        self.at = {node: name for name, nodes in nets.items() for node in nodes}

    def need(self, ok, message):
        if not ok:
            self.errors.append(message)
        return ok

    def terminal(self, node):
        ref, pin = node
        kind = self.kinds.get(ref, '?')
        return f'{kind}.{re.sub("[1-4]", "", PINS[kind].get(pin, pin))}' if kind in PINS else kind

    def pin(self, ref, name):
        """The net of a named pin."""
        return next((self.at.get((ref, p)) for p, n in PINS[self.kinds[ref]].items() if n == name), None)

    def holds(self, net, want, label):
        """The net has exactly these terminals, written as '2*kind.pin kind'."""
        expected = []
        for item in want.split():
            count, _, name = item.rpartition('*')
            expected += [name] * int(count or 1)
        have = sorted(map(self.terminal, self.nets.get(net, ())))
        self.need(have == sorted(expected), f'{label}: {net} holds {", ".join(have)}, expected {", ".join(sorted(expected))}')

    def across(self, net, kind, label):
        """Far net of the only unpolarized part of a kind on a net."""
        found = sorted({r for r, _ in self.nets.get(net, ()) if self.kinds.get(r) == kind})
        if not self.need(len(found) == 1, f'{label}: expected one {kind} on {net}, found {found}'):
            return None
        a, b = (self.at.get((found[0], p)) for p in '12')
        return b if a == net else a

    def between(self, a, b, kind, label):
        """At least one part of a kind joins two nets."""
        self.need(any(self.kinds.get(r) == kind and {self.at.get((r, '1')), self.at.get((r, '2'))} == {a, b} for r, _ in self.nets.get(a, ())),
                  f'{label}: no {kind} between {a} and {b}')

    def owner(self, net, terminal, label):
        """(reference, section) of the only such terminal on a net."""
        found = [(r, PINS[self.kinds[r]][p]) for r, p in self.nets.get(net, ()) if self.terminal((r, p)) == terminal]
        if not self.need(len(found) == 1, f'{label}: expected one {terminal} on {net}, found {len(found)}'):
            return None, ''
        ref, name = found[0]
        return ref, ''.join(c for c in name if c in SECTIONS)

    def amp(self, net, side, label):
        """(output net, net of the other input) of the amplifier that has one input on a net."""
        ref, n = self.owner(net, f'opamp.in{side}', label)
        return (self.pin(ref, f'out{n}'), self.pin(ref, f'in{n}{"+" if side == "-" else "-"}')) if ref else (None, None)

    def loose(self, node):
        net = self.at.get(node)
        return net is None or (len(self.nets[net]) == 1 and net.startswith('unconnected-'))


def _power(t: Trace) -> None:
    gnd, vcc, vee, p5 = spec.GND, spec.VCC, spec.VEE, spec.P5V
    header = next((r for r, k in t.kinds.items() if k == 'power'), None)
    rail = {name: {t.at.get((header, p)) for p, n in PINS['power'].items() if n == name} for name in ('neg', 'gnd', 'pos')}
    t.need(rail['gnd'] == {gnd}, f'power header: ground pins are on {rail["gnd"]}')
    for name, supply, first, second in (('pos', vcc, 'a', 'k'), ('neg', vee, 'k', 'a')):
        label = f'{"+12" if name == "pos" else "-12"} V entry'
        if not t.need(len(rail[name]) == 1, f'{label}: header pins are on {rail[name]}'):
            continue
        raw = next(iter(rail[name]))
        t.holds(raw, f'2*power.{name} schottky.{first}', label)
        middle = t.pin(t.owner(raw, f'schottky.{first}', label)[0] or header, second)
        t.holds(middle, f'schottky.{second} fuse', label)
        t.need(t.across(middle, 'fuse', label) == supply, f'{label}: the fuse does not feed {supply}')
        t.between(supply, gnd, '10u', f'{label}, bulk')
        near = sum(1 for r in {r for r, _ in t.nets.get(supply, ())} if t.kinds[r] == '100n' and {t.at.get((r, p)) for p in '12'} == {supply, gnd})
        t.need(near == 4, f'{supply} has {near} decoupling capacitors, needs 4')
    t.holds(vcc, 'fuse 10u 4*100n 3*opamp.v+ ota.v+ 100R', 'VCC')
    t.holds(vee, 'fuse 10u 4*100n 3*opamp.v- ota.v- 1.5M', 'VEE')
    feed = t.across(vcc, '100R', '+5 V supply')
    t.holds(feed, '100R 1u regulator.in', '+5 V supply, regulator input')
    t.between(feed, gnd, '1u', '+5 V supply, regulator input')
    t.between(p5, gnd, '10u', '+5 V supply, output')
    t.holds(p5, 'regulator.out 10u pot10k.cw slider.high trim10k.cw 330k 130k', '+5 V loads')
    for ref, kind in t.kinds.items():
        if kind == 'regulator':
            t.need(all(t.at.get((ref, p)) == gnd for p in '2367') and all(t.loose((ref, p)) for p in '45'), f'{ref}: ground or unused pins are wrong')


def check_nets(board: str, nets: dict[str, set], kinds: dict[str, str] | None = None) -> list[str]:
    """Findings of the circuit rules on {net name: {(ref, pin)}}, from a schematic or from board pads."""
    kinds = kinds or {ref: KINDS[p['MPN']] for ref, p in spec.placed(board).items()}
    t = Trace(nets, kinds)
    gnd, p5 = spec.GND, spec.P5V
    _power(t)

    tip = {}
    for ref, (name, _) in spec.JACKS.items():
        tip[name] = t.at.get((ref, 'T'))
        t.need(t.at.get((ref, 'S')) == gnd, f'{name} jack: sleeve is on {t.at.get((ref, "S"))}')
        if name == 'OUT':
            t.need(t.loose((ref, 'TN')), f'OUT jack: switch contact is on {t.at.get((ref, "TN"))}')
        else:
            t.need(t.at.get((ref, 'TN')) == gnd, f'{name} jack: switch contact is on {t.at.get((ref, "TN"))}, not GND')
    pot = {}
    for ref, (name, *_) in spec.POTS.items():
        if kinds.get(ref) == 'slider':
            pot[name] = {n: t.pin(ref, n) for n in ('low', 'wiper', 'high', 'lamp-a', 'lamp-k')}
            t.need(t.loose((ref, 'L')), f'{name} slider: the dummy pin L is connected')
        else:
            pot[name] = {n: t.pin(ref, n) for n in ('ccw', 'wiper', 'cw')}
            t.need(all(t.at.get((ref, p)) == gnd for p in '45'), f'{name} pot: a mounting tab is not on GND')

    # CV depth: (2 w - 1) times the CV.
    t.holds(tip['FOLD CV'], 'jack.tip 100k small100k.cw', 'FOLD CV')
    t.need((pot['CV depth']['ccw'], pot['CV depth']['cw']) == (gnd, tip['FOLD CV']), 'CV depth pot: clockwise is not the CV')
    sense = t.across(tip['FOLD CV'], '100k', 'CV depth')
    t.holds(sense, '2*100k 22p opamp.in-', 'CV depth')
    depth, plus = t.amp(sense, '-', 'CV depth')
    t.between(sense, depth, '100k', 'CV depth feedback')
    t.between(sense, depth, '22p', 'CV depth feedback')
    t.holds(plus, '10k opamp.in+', 'CV depth')
    t.holds(pot['CV depth']['wiper'], '10k small100k.wiper', 'CV depth')
    t.between(plus, pot['CV depth']['wiper'], '10k', 'CV depth')
    t.holds(depth, 'opamp.out 2*100k 22p 12.1k', 'CV depth')

    # Control half
    t.need((pot['FOLD']['low'], pot['FOLD']['high']) == (gnd, p5), 'FOLD slider: up is not +5 V')
    t.holds(pot['FOLD']['wiper'], 'slider.wiper 12.1k 100k', 'FOLD')
    vsum = t.across(pot['FOLD']['wiper'], '12.1k', 'FOLD')
    t.between(depth, vsum, '12.1k', 'CV depth to the summing node')
    t.holds(vsum, '2*12.1k 1.5M opamp.in- pnp.e 100p diodes.mid', 'summing node')
    t.between(vsum, spec.VEE, '1.5M', 'dead zone')
    drive, plus = t.amp(vsum, '-', 'control amplifier')
    t.need(plus == gnd, f'control amplifier: the non-inverting input is on {plus}')
    t.between(drive, vsum, '100p', 'control amplifier')
    t.holds(drive, 'opamp.out 1k 100p diodes.a', 'control amplifier')      # anode at the output: conducts for a negative sum
    diode, _ = t.owner(vsum, 'diodes.mid', 'reverse diode')
    t.need(diode and t.at.get((diode, '1')) == drive and t.loose((diode, '2')), 'reverse diode: not from the amplifier output to the summing node')
    pnp, _ = t.owner(vsum, 'pnp.e', 'control transistor')
    if pnp:
        t.holds(t.pin(pnp, 'b'), '1k pnp.b', 'control transistor base')
        t.between(t.pin(pnp, 'b'), drive, '1k', 'control transistor base')
        t.holds(t.pin(pnp, 'c'), 'pnp.c 2*39k', 'control transistor collector')
    ota = next((r for r, k in kinds.items() if k == 'ota'), None)
    for n in '12':
        bias = t.pin(ota, f'bias{n}')
        t.holds(bias, 'ota.bias 39k', f'LM13700 bias {n}')
        t.between(bias, t.pin(pnp, 'c') if pnp else None, '39k', f'LM13700 bias {n}')
        t.need(t.pin(ota, f'buffer-in{n}') == gnd, f'LM13700: buffer input {n} is not on GND')
        for name in ('diode', 'buffer-out'):
            t.need(t.loose((ota, next(p for p, v in PINS['ota'].items() if v == f'{name}{n}'))), f'LM13700: {name} {n} is connected')

    # Signal half: signal on the inverting input, offset on the other
    t.holds(tip['IN'], 'jack.tip 100k', 'IN')
    signal = t.across(tip['IN'], '100k', 'IN')
    t.holds(signal, '100k 330R 330k 2*ota.in-', 'LM13700 signal input')
    t.between(signal, p5, '330k', 'LM13700 signal input')
    trim = t.across(signal, '330R', 'DRIVE trimmer')
    t.holds(trim, '330R trim1k.ccw', 'DRIVE trimmer')
    gain, _ = t.owner(trim, 'trim1k.ccw', 'DRIVE trimmer')
    t.need(gain and t.pin(gain, 'wiper') == t.pin(gain, 'cw') == gnd, 'DRIVE trimmer: clockwise is not more')
    offset = t.pin(ota, 'in1+')
    t.holds(offset, '130k 499R 2*ota.in+', 'LM13700 offset input')
    t.between(offset, gnd, '499R', 'LM13700 offset input')
    wiper = t.across(offset, '130k', 'OFFSET trimmer')
    t.holds(wiper, '130k trim10k.wiper', 'OFFSET trimmer')
    trimmer, _ = t.owner(wiper, 'trim10k.wiper', 'OFFSET trimmer')
    t.need(trimmer and (t.pin(trimmer, 'ccw'), t.pin(trimmer, 'cw')) == (gnd, p5), 'OFFSET trimmer: wrong ends')
    current = t.pin(ota, 'out1')
    t.holds(current, '2*ota.out opamp.in- 20k 22p 110k 220k', 'LM13700 output')
    last, middle = t.amp(current, '-', 'drive amplifier')
    t.between(current, last, '20k', 'drive amplifier feedback')
    t.between(current, last, '22p', 'drive amplifier feedback')
    t.holds(middle, 'opamp.in+ 130k 10k', 'drive amplifier reference')
    t.between(middle, p5, '130k', 'drive amplifier reference')
    t.between(middle, gnd, '10k', 'drive amplifier reference')
    t.need((pot['BIAS']['ccw'], pot['BIAS']['cw']) == (gnd, p5), 'BIAS pot: wrong ends')
    t.holds(pot['BIAS']['wiper'], 'pot10k.wiper 110k', 'BIAS')
    t.between(pot['BIAS']['wiper'], current, '110k', 'BIAS')
    t.holds(tip['BIAS CV'], 'jack.tip 220k', 'BIAS CV')
    t.between(tip['BIAS CV'], current, '220k', 'BIAS CV')

    # Folding stages: the one amplifier whose clip node comes from the last output through 10k
    behind = 'opamp.out 20k 22p'
    for n in range(1, spec.STAGES + 1):
        label = f'folding stage {n}'
        t.holds(last, f'{behind} 2*10k', f'{label}, input')
        far = [t.at.get((r, '2' if t.at.get((r, '1')) == last else '1')) for r in sorted({r for r, _ in nets.get(last, ())}) if kinds[r] == '10k']
        clip = [x for x in far if any(t.terminal(p) == 'diodes.mid' for p in nets.get(x, ()))]
        ahead = [x for x in far if x not in clip and x is not None and last not in (t.amp(x, '-', label) if len(clip) == 1 else ())]
        if not t.need(len(clip) == 1 and len(ahead) == 1, f'{label}: {last} does not feed one diode node and one inverting input'):
            break
        t.holds(clip[0], '10k diodes.mid opamp.in+', label)
        pair, _ = t.owner(clip[0], 'diodes.mid', label)
        t.need(pair and t.at.get((pair, '1')) == t.at.get((pair, '2')) == gnd, f'{label}: {pair} is not one diode each way to GND')
        t.holds(ahead[0], '2*10k 10p opamp.in-', label)
        out, plus = t.amp(ahead[0], '-', label)
        t.need(plus == clip[0], f'{label}: its amplifier has its other input on {plus}')
        t.between(ahead[0], out, '10k', f'{label}, feedback')
        t.between(ahead[0], out, '10p', f'{label}, feedback')
        last, behind = out, 'opamp.out 10k 10p'

    # Clamp, LEVEL, AC coupling, output
    t.holds(last, f'{behind} 1k', 'overload clamp')
    clamp = t.across(last, '1k', 'overload clamp')
    t.holds(clamp, '1k diodes.mid slider.high', 'overload clamp')
    pair, _ = t.owner(clamp, 'diodes.mid', 'overload clamp')
    t.need(pair and t.at.get((pair, '1')) == t.at.get((pair, '2')) == gnd, 'overload clamp: not one diode each way to GND')
    t.need((pot['LEVEL']['low'], pot['LEVEL']['high']) == (gnd, clamp), 'LEVEL slider: up is not the clamp')
    t.holds(pot['LEVEL']['wiper'], 'slider.wiper 100n-c0g', 'LEVEL')
    plus = t.across(pot['LEVEL']['wiper'], '100n-c0g', 'AC coupling')
    t.holds(plus, '100n-c0g 1M opamp.in+', 'AC coupling')
    t.between(plus, gnd, '1M', 'AC coupling')
    out, minus = t.amp(plus, '+', 'output amplifier')
    t.holds(minus, 'opamp.in- 13.3k 1k 22p', 'output amplifier')
    t.between(minus, out, '13.3k', 'output amplifier')
    t.between(minus, out, '22p', 'output amplifier')
    t.between(minus, gnd, '1k', 'output amplifier')
    t.holds(out, 'opamp.out opamp.in+ 13.3k 22p 1k-out', 'output amplifier')
    t.holds(tip['OUT'], 'jack.tip 1k-out', 'OUT')
    t.between(out, tip['OUT'], '1k-out', 'OUT')

    # Lamps: the slider's lamp in the feedback of an amplifier, its current set by 2.2k to GND, one diode the other way round
    half = t.across(pot['FOLD']['wiper'], '100k', 'FOLD lamp')
    t.holds(half, '2*100k opamp.in+', 'FOLD lamp'), t.between(half, depth, '100k', 'FOLD lamp, CV')
    for name, source in (('FOLD', half), ('LEVEL', out)):
        label, low, high = f'{name} lamp', pot[name]['lamp-k'], pot[name]['lamp-a']
        t.holds(low, 'slider.lamp-k opamp.in- 2.2k diodes.a', label), t.between(low, gnd, '2.2k', label)
        t.holds(high, 'slider.lamp-a opamp.out diodes.mid', label)
        t.need(t.amp(low, '-', label) == (high, source), f'{label}: its amplifier does not follow the right voltage')
        back, _ = t.owner(high, 'diodes.mid', label)
        t.need(back and t.at.get((back, '1')) == low and t.loose((back, '2')), f'{label}: the diode does not run against the lamp')
    lamps, _ = t.owner(half, 'opamp.in+', 'FOLD lamp')
    for n in '1234' if lamps else ():
        if t.pin(lamps, f'in{n}+') == gnd:
            rest = t.pin(lamps, f'out{n}')
            t.holds(rest, 'opamp.out opamp.in-', f'{lamps}: unused section {n}')
            t.need(t.pin(lamps, f'in{n}-') == rest, f'{lamps}: unused section {n} has no feedback')
    return [f'{board}: {e}' for e in t.errors]


def inventory(board: str) -> dict[str, tuple]:
    out = {}
    for line in json.loads(INVENTORY.read_text())['lines']:
        out |= {p['refdes']: (line['mpn'], line['manufacturer'], line['lcsc']) for p in line['placements'] if p['board'] == board and not p['dnp']}
    return out


def check(root: Path, board: str, erc=True) -> list[str]:
    sch = root / spec.FOLDER[board] / 'cad' / f'{board}.kicad_sch'
    errors = []
    with tempfile.TemporaryDirectory() as d:
        if erc:
            kicad('sch', 'erc', '--severity-all', '--format', 'json', '-o', f'{d}/erc.json', sch)
            report = json.loads(Path(f'{d}/erc.json').read_text())
            errors += [f'{board}: ERC {v["type"]}: {v["description"]}' for s in report['sheets'] for v in s['violations']]
        kicad('sch', 'export', 'netlist', '--format', 'kicadxml', '-o', f'{d}/net.xml', sch)
        nets, parts = read_netlist(Path(f'{d}/net.xml'))
    unknown = {r: p[0] for r, p in parts.items() if p[0] not in KINDS}
    if unknown:
        return errors + [f'{board}: unknown parts {unknown}']
    errors += check_nets(board, nets, {r: KINDS[p[0]] for r, p in parts.items()})
    at = {node: name for name, nodes in nets.items() for node in nodes}
    for pin, want in spec.nets(board).items():
        have = at.pop(pin, None)
        if have != want and not (want is None and (have or '').startswith('unconnected-')):
            errors.append(f'{board}: {pin} is on {have}, the specification says {want}')
    errors += [f'{board}: unexpected pin {pin}' for pin in at]
    if (want := {r: (p['MPN'], p['Manufacturer'], p['LCSC'], p['footprint']) for r, p in spec.placed(board).items()}) != parts:
        errors.append(f'{board}: parts differ from the specification: {sorted(set(parts.items()) ^ set(want.items()))}')
    if (listed := inventory(board)) != (have := {r: p[:3] for r, p in parts.items()}):
        errors.append(f'{board}: parts differ from the inventory: {sorted(set(have.items()) ^ set(listed.items()))}')
    return errors


def netlist(board: str) -> dict[str, set]:
    out: dict[str, set] = {}
    for pin, net in spec.nets(board).items():
        out.setdefault(net or f'unconnected-({pin[0]}-{pin[1]})', set()).add(pin)
    return out


def move(*steps):
    """Mutation: put pins on other nets. Pins are written U1.3; a target is a pin or a net name."""
    def change(nets):
        for pin, target in steps:
            node, goal = tuple(pin.split('.')), tuple(target.split('.'))
            net = next(k for k, v in nets.items() if goal in v or k == target)
            for nodes in nets.values():
                nodes.discard(node)
            nets[net].add(node)
    return change


def swap(a, b):
    """Mutation: exchange two pins."""
    def change(nets):
        one, two = tuple(a.split('.')), tuple(b.split('.'))
        x, y = (next(k for k, v in nets.items() if n in v) for n in (one, two))
        nets[x].remove(one), nets[y].remove(two), nets[x].add(two), nets[y].add(one)
    return change


# rule: (expected finding, change to the netlist)
MUTATIONS = {
    'a reversed Schottky on +12 V': (r'\+12 V entry', swap('D1.1', 'D1.2')),
    'a reversed Schottky on -12 V': (r'-12 V entry', swap('D2.1', 'D2.2')),
    'a header turned round': (r'power header|V entry: header pins', move(('P1.1', 'D1.2'), ('P1.9', 'D2.1'))),
    'a header ground pin on a rail': (r'power header: ground pins', move(('P1.3', 'P1.1'))),
    'swapped op amp supplies': (r'VCC holds', swap('U2.4', 'U2.11')),
    'swapped LM13700 supplies': (r'VCC holds', swap('U3.11', 'U3.6')),
    'a missing decoupling capacitor': (r'VEE has 3 decoupling', move(('C41.2', 'GND'))),
    'swapped regulator pins': (r'\+5 V supply', swap('U4.1', 'U4.8')),
    'a regulator ground pin off ground': (r'U4: ground', move(('U4.6', 'U4.8'))),
    'an extra load on +5 V': (r'\+5 V loads', move(('R38.1', '+5V'))),
    'a reversed FOLD slider': (r'FOLD slider: up', swap('RV1.1', 'RV1.3')),
    'a reversed CV depth pot': (r'CV depth pot: clockwise', swap('RV2.1', 'RV2.3')),
    'a reversed BIAS pot': (r'BIAS pot: wrong ends', swap('RV3.1', 'RV3.3')),
    'a reversed LEVEL slider': (r'LEVEL slider: up', swap('RV4.1', 'RV4.3')),
    'a wiper swapped with an end': (r'FOLD: ', swap('RV1.2', 'RV1.3')),
    'swapped CV depth amplifier inputs': (r'CV depth: .*opamp\.in\+', swap('U1.2', 'U1.3')),
    'swapped control amplifier inputs': (r'summing node', swap('U1.6', 'U1.5')),
    'a PNP with collector and emitter swapped': (r'summing node: .*pnp\.c', swap('Q1.2', 'Q1.3')),
    'a PNP with base and emitter swapped': (r'summing node: .*pnp\.b', swap('Q1.1', 'Q1.2')),
    'a reversed reverse diode': (r'reverse diode', swap('D11.1', 'D11.2')),
    'the reverse diode on the wrong pair of pins': (r'summing node', swap('D11.1', 'D11.3')),
    'no dead zone': (r'dead zone', move(('R19.2', 'GND'))),
    'one bias pin without its resistor': (r'LM13700 bias 2', move(('U3.16', 'U3.1'))),
    'signal and offset inputs swapped on one half': (r'LM13700 signal input', swap('U3.13', 'U3.14')),
    'signal and offset inputs swapped on both halves': (r'LM13700 signal input', lambda n: (swap('U3.13', 'U3.14')(n), swap('U3.3', 'U3.4')(n))),
    'an LM13700 buffer input left open': (r'buffer input 2', move(('U3.10', 'U3.9'))),
    'a connected diode bias pin': (r'diode 1 is connected', move(('U3.2', 'VCC'))),
    'a DRIVE trimmer that works backwards': (r'DRIVE trimmer', swap('RV5.1', 'RV5.3')),
    'an OFFSET trimmer with a swapped wiper': (r'OFFSET trimmer', swap('RV6.1', 'RV6.2')),
    'a BIAS CV into the wrong node': (r'LM13700 output', move(('R38.2', 'U1.10'))),
    'both diodes of a stage the same way': (r'folding stage 2: .*each way', move(('D32.1', 'D32.3'))),
    'a stage diode with a wrong common pin': (r'folding stage 3', swap('D33.1', 'D33.3')),
    'stage diodes off ground': (r'folding stage 1: .*each way', move(('D31.2', 'VEE'))),
    'a stage fed from the one before the last': (r'folding stage', lambda n: move(('R47.1', 'R44.1'), ('R48.1', 'R45.1'))(n)),
    'swapped inputs in a stage': (r'folding stage 4', swap('U2.9', 'U2.10')),
    'a stage without its compensation': (r'folding stage 1', move(('C34.1', 'GND'))),
    'a clamp diode reversed onto a supply': (r'overload clamp', move(('D35.1', 'VCC'))),
    'LEVEL directly on the output amplifier': (r'AC coupling|LEVEL', move(('C38.1', 'GND'), ('RV4.2', 'C38.2'))),
    'no DC path behind the coupling capacitor': (r'AC coupling', move(('R54.2', 'OUT_NOWHERE'))),
    'output feedback after the 1k': (r'output amplifier', move(('R55.1', 'J4.T'))),
    'an input switch contact left open': (r'IN jack: switch contact', move(('J1.TN', 'J4.TN'))),
    'a connected OUT switch contact': (r'OUT jack: switch contact', move(('J4.TN', 'GND'))),
    'a sleeve off ground': (r'BIAS CV jack: sleeve', move(('J3.S', 'J3.T'))),
    'a lamp the wrong way round': (r'FOLD lamp', swap('RV1.B', 'RV1.E')),
    'exchanged lamps': (r'lamp', lambda n: (swap('RV1.B', 'RV4.B')(n), swap('RV1.E', 'RV4.E')(n))),
    'a diode in the direction of the lamp': (r'LEVEL lamp', swap('D62.1', 'D62.3')),
    'a lamp without its current resistor': (r'LEVEL lamp', move(('R64.1', 'GND'))),
    'swapped inputs of a lamp driver': (r'LEVEL lamp|output amplifier', swap('U5.5', 'U5.6')),
    'a FOLD lamp that ignores the CV': (r'FOLD lamp|CV depth', move(('R62.1', 'GND'))),
    'the dummy pin L of a slider on ground': (r'dummy pin L', move(('RV4.L', 'GND'))),
    'a lamp on the dummy pin L': (r'dummy pin L', swap('RV4.B', 'RV4.L')),
    'an unused section without feedback': (r'unused section', move(('U5.9', 'GND'))),
    'swapped input jacks': (r'FOLD CV: ', swap('J1.T', 'J2.T')),
}


def mutate() -> int:
    clean = netlist(spec.BOARD) | {'OUT_NOWHERE': set()}
    if found := check_nets(spec.BOARD, clean):
        print('FAIL the clean netlist has findings', found)
        return 1
    failed = 0
    for label, (pattern, change) in MUTATIONS.items():
        nets = {k: set(v) for k, v in clean.items()}
        change(nets)
        errors = check_nets(spec.BOARD, nets)
        found = [e for e in errors if re.search(pattern, e)]
        failed += not found
        print(f'PASS rejects {label}: {found[0][:170]}' if found else f'FAIL accepts {label}: {errors}')
    # The same rules on edited schematic files, to prove that the KiCad export path reaches them.
    files = {
        'a schematic with an open net': (r'summing node', 'control', '(label "VSUM"', '(label "OPEN"'),
        'a schematic with another resistor': (r'differ from the inventory', 'signal', '"RC1206FR-071KL"', '"RC0603FR-0710KL"'),
    }
    for label, (pattern, sheet, old, new) in files.items():
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(REPO / 'hardware', Path(d) / 'hardware', ignore=shutil.ignore_patterns('fab', 'assembly', 'drawings', '*.glb'))
            path = Path(d) / spec.FOLDER[spec.BOARD] / f'cad/{sheet}.kicad_sch'
            text = path.read_text()
            assert old in text, (sheet, old)
            path.write_text(text.replace(old, new, 1))
            found = [e for e in check(Path(d), spec.BOARD, erc=False) if re.search(pattern, e)]
        failed += not found
        print(f'PASS rejects {label}: {found[0][:170]}' if found else f'FAIL accepts {label}')
    return int(failed > 0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--mutate', action='store_true')
    options = parser.parse_args()
    if (version := kicad('version')) != KICAD:
        raise SystemExit(f'requires KiCad {KICAD}, found {version}')
    errors = [e for board in spec.BOARDS for e in check(REPO, board)]
    for e in errors:
        print('FAIL', e)
    if errors:
        return 1
    print('PASS schematics: ERC empty, circuit rules, specification and inventory agree')
    return mutate() if options.mutate else 0


if __name__ == '__main__':
    raise SystemExit(main())
