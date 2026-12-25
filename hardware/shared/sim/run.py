#!/usr/bin/env python3
"""Simulate the wavefolder and write results.json.

    python3 hardware/shared/sim/run.py            # fetch the models if needed, run every gate, write results.json
    python3 hardware/shared/sim/run.py --check    # offline: the recorded results belong to the current circuit

Decks are built from gen/spec.py. TI does not allow its models to be redistributed: they stay in the git-ignored cache and only
their URLs and hashes are recorded here. The LM13700 model is typical. It knows neither the spread of the gain nor offset, so the
spread is a current gain behind the output and the offset a source at the input. Needs ngspice 42 and numpy.
"""
from __future__ import annotations

import argparse
import cmath
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent / 'gen')]
import spec  # noqa: E402

if '--check' not in sys.argv:  # the offline check runs in CI without numpy
    import numpy as np

RESULTS = HERE / 'results.json'
CACHE = ROOT / '.circuit-cache/models'
OPAMP = {'part': 'OPA4197IPWR (the model covers OPAx197)', 'title': 'TI OPAx197 PSpice Model (Rev. D), Final 1.3',
         'url': 'https://www.ti.com/lit/zip/SBOMA34',
         'sha256': '9e55fcaa23d54cee025dda3fa9872b11c41c531f82e0802c2b93d51e943666e5',
         'file': 'OPAx197.LIB', 'file_sha256': 'fc5b020e63346e511bd808bf41c856b0150b000bcf8a41fe00eeececb1f422a5'}
OTA = {'part': 'LM13700MX/NOPB', 'title': 'National Semiconductor LM13700 model, copy in Takazudo/zudo-osc-hole-field',
       'url': 'https://raw.githubusercontent.com/Takazudo/zudo-osc-hole-field/f0d2a768dd39ee04a81b7d758b6b84bf25c6390f/design/spec/modules/spice/filter-model/LM13700.MOD',
       'sha256': '666df501773da5e65f7fd3b3c806b2c1ae7770784685dd8191a9df33b382f390'}
# The op amp model's noise generators have zero DC, AC and transient output but stall ngspice's operating point search.
NOISE = re.compile(r'(?s)\.SUBCKT VNSE_OPAx197 1 2 PARAMS: FLW=0\.1 GLF=0\.1352 RNV=35\.8\n.*?\.ENDS  VNSE_OPAx197')
NOISELESS = '.SUBCKT VNSE_OPAx197 1 2 PARAMS: FLW=0.1 GLF=0.1352 RNV=35.8\nVNOISELESS 1 2 0\n.ENDS  VNSE_OPAx197'

# OPA4197 data sheet: 10 MHz, 120 dB, 20 V/us, output to 0.2 V from the rails, 65 mA, 1.6 pF differential and 6.4 pF common-mode input capacitance.
SIMPLE = '''.subckt SIMPLE p n vp vm o
CD p n 1.6p
CP p 0 6.4p
CN n 0 6.4p
G1 0 x value={limit(1e-3*(v(p)-v(n))*62.83, 1.99e-2, -1.99e-2)}
R1 x 0 15.9Meg
C1 x 0 1n
D1 x hi DCL
D2 lo x DCL
BH hi 0 V=v(vp)-0.9
BL lo 0 V=v(vm)+0.9
.model DCL D (IS=1e-14 N=1)
B2 y 0 V=v(x)
R2 y o 50
.ends'''
FUSE_R = 4.5                       # 1206L016 R1max, one hour after reflow or a trip
REG_A = 6e-3 + 2.5e-3              # UA78L05 bias current maximum, and the knobs and trimmers
END = 0.01                         # end resistance of a pot or slider as a share of its value


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def value(text: str) -> float:
    number, unit = re.match(r'([\d.]+)([pnukM]?)', text).groups()
    return float(number) * {'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'k': 1e3, 'M': 1e6, '': 1}[unit]


def circuit_digest() -> str:
    """Hash of everything the results are built from: values, nets, models and these scripts."""
    parts = {r: p['value'] for r, p in spec.placed().items()}
    nets = sorted((r, p, n or '') for (r, p), n in spec.nets().items())
    return sha(json.dumps([parts, nets, *(sha((HERE / f).read_bytes()) for f in ('diodes.lib', 'run.py'))]).encode())


def fetch(model: dict) -> bytes:
    path = CACHE / model['sha256'][:16]
    stored = path.exists()
    if stored:
        data = path.read_bytes()
    else:
        request = urllib.request.Request(model['url'], headers={'User-Agent': 'Mozilla/5.0'})
        data = urllib.request.urlopen(request, timeout=60).read()
    if sha(data) != model['sha256']:
        raise SystemExit(f'{model["part"]}: the file differs from the recorded hash; review the new revision')
    if not stored:
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return data


def models() -> list[Path]:
    text = zipfile.ZipFile(io.BytesIO(fetch(OPAMP))).read(OPAMP['file'])
    if sha(text) != OPAMP['file_sha256']:
        raise SystemExit('the TI op amp model file differs from the recorded hash')
    patched, count = NOISE.subn(NOISELESS, text.decode('latin-1').replace('\r\n', '\n'))
    if count != 1:
        raise SystemExit('the noise generator patch does not apply')
    out = [CACHE / 'opamp.lib', CACHE / 'ota.lib']
    out[0].write_text(patched, encoding='latin-1')
    out[1].write_text(fetch(OTA).decode('latin-1').replace('\r\n', '\n'), encoding='latin-1')
    return out


LIBRARIES: list[Path] = []
PLACED, NETS = spec.placed(), spec.nets()


def node(net: str | None) -> str:
    return '0' if net == spec.GND else 'p5v' if net == spec.P5V else spec.plain(net).lower() if net else 'nc'


def at(ref: str, pin: str) -> str:
    return node(NETS[ref, pin]) if NETS[ref, pin] else f'nc_{ref}_{pin}'.lower()


KNOBS = {name: ref for ref, (name, *_) in spec.POTS.items()}
JACK = {name: ref for ref, (name, _) in spec.JACKS.items()}
NOMINAL = {'FOLD': 1.0, 'CV depth': 0.5, 'BIAS': 0.5, 'LEVEL': 1.0, 'DRIVE': 0.27, 'OFFSET': 0.4}
REFS = {**KNOBS, 'DRIVE': 'RV5', 'OFFSET': 'RV6'}
QUAD_NAMES = {(ref, unit): node(NETS[ref, spec.QUAD[unit][0]]) for ref in ('U1', 'U2', 'U5') for unit in spec.QUAD}


def deck(control: str, knobs=None, sources=None, bus=12.0, celsius=25.0, gm=1.0, vos=0.0, cable=0.0, load=100e3, loop=None, tweaks=None, strays=None,
         noisy=False, exact=(), bare=False) -> str:
    """knobs: travel 0 to 1 by name; sources: SPICE source text by input jack name; gm: factor on the LM13700's gain; vos: its input
    offset; loop: output node of the amplifier that gets the loop gain sources; tweaks: {reference: value}; strays: {(net, net): F}. exact: output
    nodes of the amplifiers that use the TI model; the others are SIMPLE. True means all.
    bare: the LM13700 is only its two bias diodes. With its full model some operating points of the TI model do not converge."""
    knobs, sources, tweaks = NOMINAL | (knobs or {}), {'IN': 'DC 0', 'FOLD CV': 'DC 0', 'BIAS CV': 'DC 0'} | (sources or {}), tweaks or {}
    ohms = lambda ref: tweaks.get(ref, value(PLACED[ref]['value']))
    lines = ['* tzdm-fold', *(f'.include "{f}"' for f in LIBRARIES), f'.include "{HERE / "diodes.lib"}"', SIMPLE,
             # Gear: trapezoidal integration collapses on the op amp model's 1 F internal nodes (found in tzdm-ao).
             # 1 fF at every node: the LM13700 model stalls transients at zero bias current without it. Not with the TI model,
             # whose internal nodes are scaled so that 1 fF changes the phase.
             f'.options method=gear {"" if exact else "cshunt=1e-15 "}abstol=1e-11 temp={celsius:g}', f'VBUSP pos_raw 0 DC {bus:g}', f'VBUSM neg_raw 0 DC {-bus:g}']
    for ref, p in PLACED.items():
        kind, one, two = p['MPN'], at(ref, '1') if (ref, '1') in NETS else '', at(ref, '2') if (ref, '2') in NETS else ''
        if ref in spec.JACKS:
            name = spec.JACKS[ref][0]
            if name in sources:
                lines.append(f'VJ{ref} {at(ref, "T")} 0 {sources[name]}')
            else:
                lines.append(f'RL{ref} {at(ref, "T")} 0 {load:g}')
                if cable:
                    lines.append(f'CL{ref} {at(ref, "T")} 0 {cable:g}')
        elif ref[:2] == 'RV':
            travel = min(max(knobs[next(k for k, r in REFS.items() if r == ref)], 0), 1)
            total, three = ohms(ref), at(ref, '3')
            if one != two:
                lines.append(f'R{ref}A {one} {two} {total * max(travel, END):g}')
            if two != three:
                lines.append(f'R{ref}B {two} {three} {total * max(1 - travel, END):g}')
            if ref in spec.LAMPS:
                lines.append(f'D{ref} {at(ref, "B")} {at(ref, "E")} D_LAMP')
        elif ref == 'P1':
            continue
        elif ref[0] in 'RC':
            lines.append(f'{ref} {one} {two} {ohms(ref):g}')
        elif ref[0] == 'F':
            lines.append(f'R{ref} {one} {two} {FUSE_R}')
        elif kind == 'SS14-E3/61T':
            lines.append(f'D{ref} {two} {one} D_SS14_TYP')
        elif kind == 'BAV99,215':
            lines += [f'D{ref}A {one} {at(ref, "3")} D_BAV99_TYP', f'D{ref}B {at(ref, "3")} {two} D_BAV99_TYP']
        elif kind == 'MMBT3906,215':
            lines.append(f'Q{ref} {at(ref, "3")} {one} {two} Q_MMBT3906_GENERIC')
        elif kind == 'UA78L05ACDR':
            lines += [f'VREG {one} 0 DC {5 if bus else 0}', f'IREG {at(ref, "8")} 0 DC {REG_A if bus else 0:g}']
        elif kind == 'OPA4197IPWR':
            for unit, pins in spec.QUAD.items():
                o, i, q = (at(ref, x) for x in pins)
                own = f'{o}_amp' if loop == o else o
                if noisy:           # 5.5 nV/rtHz of input noise as the thermal noise of a resistor
                    lines.append(f'RN{ref}{unit} {q} {q}_n{ref}{unit} 1.84k')
                    q = f'{q}_n{ref}{unit}'
                lines.append(f'X{ref}{unit} {q} {i} vcc vee {own} {'OPAx197' if exact is True or o in exact else 'SIMPLE'}')
                if loop == o:
                    lines += [f'VINJ {own} {o} DC 0 AC 1', f'IINJ 0 {o} DC 0 AC 0']
        elif kind == 'LM13700MX/NOPB':
            if bare:
                lines.append('.model DBIAS D (IS=1e-14 N=1 CJO=5p)')
            for half, (bias, diode, plus, minus, out, bin_, bout) in spec.OTA.items():
                b, d, p_, m, o, i, e = (at(ref, x) for x in (bias, diode, plus, minus, out, bin_, bout))
                if bare:
                    lines += [f'VIABC{half} {b} {b}_x DC 0', f'DB{half} {b}_x {b}_y DBIAS', f'DC{half} {b}_y vee DBIAS']
                    continue
                # Offset at the input, the gain factor behind the output, and a leak that keeps the bias pin defined at zero current.
                lines += [f'VOS{half} {p_} {p_}_{half} DC {-vos:g}', f'VGM{half} {o}_{half} {o} DC 0', f'FGM{half} 0 {o} VGM{half} {gm - 1:g}',
                          f'VIABC{half} {b} {b}_x DC 0', f'RLEAK{half} {b} vee 100Meg',
                          f'X{ref}{half} {b}_x {d} {p_}_{half} {m} {o}_{half} vee {i} {e} vcc LM13700/NS']
                lines += [f'RNC{ref}{half}{n} {x} 0 1G' for n, x in enumerate((d, e))]
        else:
            raise SystemExit(f'no model for {ref} {kind}')
    lines += [f'CSTRAY{n} {a} {b} {farad:g}' for n, ((a, b), farad) in enumerate((strays or {}).items())]
    return '\n'.join([*lines, '.control', 'set numdgt=10', control, '.endc', '.end']) + '\n'


def spice(text: str) -> list:
    """Rows of numbers of every out* file that the deck wrote with wrdata."""
    with tempfile.TemporaryDirectory() as d:
        # optran: the last resort of the operating point search. Its default of 10 us ends before the op amps have settled.
        (Path(d) / '.spiceinit').write_text('set ngbehavior=psa\nset num_threads=1\nset noaskquit\noptran 1 1 1 1u 5m 0\n')
        (Path(d) / 'deck.cir').write_text(text)
        r = subprocess.run(['ngspice', '-b', 'deck.cir'], cwd=d, capture_output=True, text=True, timeout=300, env=dict(os.environ, HOME=d))
        files = sorted(Path(d).glob('out*'))
        if not files or re.search(r'(?m)^Error|Timestep too small|aborted', r.stdout + r.stderr):
            raise RuntimeError('ngspice failed:\n' + (r.stdout + r.stderr)[-2500:])
        return [np.loadtxt(f, ndmin=2) for f in files]


# --- measurements -------------------------------------------------------------------------------------------------------------------

GM = (0.69, 1.34)                  # LM13700 data sheet: 6.7 and 13 mS at 0.5 mA against the 9.7 mS of the model
VOS = 4e-3                         # input offset voltage limit
VOS_SHIFT = (0.1e-3, 3e-3)         # change of the offset from 5 to 500 uA: typical and limit
TRIMMER = 0.25                     # resistance tolerance of the Bourns TC33X
GAIN = 1 + value(PLACED['R55']['value']) / value(PLACED['R56']['value'])  # output amplifier
DRIVE_PEAK = 3.75                  # drive amplifier output for IN 5 V after calibration: just past the fourth turning point


def sweep(what='v(drv) v(cl)', low=-5.0, high=5.0, step=0.02, jack='IN', **kw):
    d = spice(deck(f'dc VJ{JACK[jack]} {low:g} {high:g} {step:g}\nwrdata out {what}', **kw))[0]
    return d[:, 0], d[:, 1::2]


def point(what: str, **kw):
    """Node voltages and currents with IN at 0 V."""
    return sweep(what, 0, 0.02, 0.02, **kw)[1][0]


def folds(x, y) -> tuple[int, int]:
    """Turning points for negative and positive input."""
    s = np.sign(np.diff(y))
    at_ = x[np.where(s[1:] * s[:-1] < 0)[0] + 1]
    return int((at_ < 0).sum()), int((at_ > 0).sum())


def bisect(rises, low=0.0, high=1.0, steps=11) -> float:
    for _ in range(steps):
        middle = (low + high) / 2
        low, high = (low, middle) if rises(middle) else (middle, high)
    return (low + high) / 2


def calibrate(**kw) -> dict:
    """Trimmer travels after the calibration of the docs: DRIVE for the target at IN 5 V, OFFSET for no drive at IN 0 V."""
    def offset(drive):
        return bisect(lambda t: point('v(drv)', knobs={'DRIVE': drive, 'OFFSET': t}, **kw)[0] < 0)

    def peak(drive):
        return np.ptp(sweep('v(drv)', step=5, knobs={'DRIVE': drive, 'OFFSET': offset(drive)}, **kw)[1][:, 0]) / 2
    drive = bisect(lambda t: peak(t) > DRIVE_PEAK, steps=8)
    return {'DRIVE': drive, 'OFFSET': offset(drive)}


def wave(knobs, level=5.0, hertz=200, cycles=3, what='v(out)', source=None, **kw):
    period = 1 / hertz
    text = source or f'SIN(0 {level:g} {hertz:g})'
    d = spice(deck(f'tran {period / 500:g} {cycles * period:g} {(cycles - 1) * period:g} {period / 500:g}\nwrdata out {what}', knobs=knobs, sources={
        'IN': text, **kw.pop('others', {})}, **kw))[0]
    return d[:, 0], d[:, 1::2]


def mean(t, y) -> float:
    """Mean over time; the time steps of ngspice are not equal."""
    return float(np.trapezoid(y, t) / (t[-1] - t[0]))


def harmonics(t, y, hertz) -> list[float]:
    grid = np.linspace(t[-1] - 1 / hertz, t[-1], 4097)
    last = np.interp(grid, t, y)
    # The output coupling capacitor may still settle from the operating point: take out the drift over the period.
    last -= np.linspace(0, last[-1] - last[0], 4097)
    return list(np.abs(np.fft.rfft(last[:-1]))[:40] / 2048)


def margin(out: str, **kw) -> float:
    """Phase margin in degrees of the loop around one amplifier, by Middlebrook's double injection at its output."""
    control = (f'ac dec 100 1k 100meg\nlet tv=-v({out}_amp)/v({out})\nwrdata out1 tv\nalter vinj ac=0\nalter iinj ac=1\n'
               'ac dec 100 1k 100meg\nlet ti=-i(vinj)/(i(vinj)+1)\nwrdata out2 ti')
    knobs = kw.get('knobs', NOMINAL)
    nets = sorted({node(n) for n in NETS.values() if n} - {'0'})
    rest = spice(deck(f'op\nwrdata out {" ".join(f"v({n})" for n in nets)}', **{k: v for k, v in kw.items() if k != 'strays'}))[0][0, 1::2]
    hint = '.nodeset ' + ' '.join(f'v({n})={v:.6g}' for n, v in [*zip(nets, rest), (f'{out}_amp', rest[nets.index(out)])])
    # The TI model misses some operating points. The voltages of the simple model as a start, or a few millivolts elsewhere, find one
    # and leave the loop as it is.
    for shift, start in ((s, h) for s in (0, 0.02, -0.02, 0.05, -0.05, 0.1) for h in (hint, '')):
        try:
            text = deck(control, loop=out, exact={out}, **kw | {'knobs': knobs | {'OFFSET': knobs['OFFSET'] + shift}})
            a, b = spice(text.replace('.control', f'{start}\n.control', 1))
            break
        except RuntimeError:
            continue
    else:
        raise RuntimeError(f'loop at {out} with {kw}')
    tv, ti = a[:, 1] + 1j * a[:, 2], b[:, 1] + 1j * b[:, 2]
    loop = (tv * ti - 1) / (tv + ti + 2)
    phase = np.degrees(np.unwrap(np.angle(loop)))
    phase -= 360 * round(phase[0] / 360)
    below = np.where(np.abs(loop) < 1)[0]
    if not len(below) or not below[0]:
        raise RuntimeError(f'{out}: no crossover')
    return float(phase[below[0]] + 180)


# Sum of the output noise currents of the LM13700 halves, from figure 15 of the data sheet (typical): points at 100 uA and 1 mA, pA/rtHz.
NOISE_HZ = [10, 100, 1e3, 1e4, 1e5]
NOISE_PA = {1e-4: [75, 42, 33, 28, 20], 1e-3: [600, 300, 200, 160, 155]}


def sheet_noise(amps: list[float], ohms: float, gain: float) -> float:
    hertz = np.geomspace(20, 20e3, 400)
    low, high = (np.interp(np.log10(hertz), np.log10(NOISE_HZ), p) * 1e-12 for p in NOISE_PA.values())
    power = sum((low * (i / 1e-4) ** np.log10(high / low)) ** 2 for i in amps)
    return float(np.sqrt(np.trapezoid(power, hertz)) * ohms * gain)


# --- gates --------------------------------------------------------------------------------------------------------------------------

GATES: list = []


def gate(limit: str):
    def add(function):
        GATES.append((function.__name__, limit, function))
        return function
    return add


@gate('4 turning points per side at 25 C, at least 3 from 5 to 45 C')
def fold_count(trim, run):
    kelvin = (5, 15, 25, 35, 45)
    counts = dict(zip(kelvin, run(lambda c: folds(*(lambda x, y: (x, y[:, 1]))(*sweep(celsius=c, knobs=trim))), kelvin)))
    return all(min(v) >= (4 if c == 25 else 3) for c, v in counts.items()), {f'{c} C': list(v) for c, v in counts.items()}


@gate('the trimmers reach the target inside 3 to 97 % of their travel over gain spread, offset and trimmer tolerance')
def trim_range(trim, run):
    corners = [(gm, vos, tol) for gm in GM for vos in (-VOS, VOS) for tol in (1 - TRIMMER, 1 + TRIMMER)]
    found = run(lambda c: calibrate(gm=c[0], vos=c[1], tweaks={'RV5': value(PLACED['RV5']['value']) * c[2]}), corners)
    travel = {k: [round(min(f[k] for f in found), 3), round(max(f[k] for f in found), 3)] for k in ('DRIVE', 'OFFSET')}
    return all(0.03 <= a and b <= 0.97 for a, b in travel.values()), {'nominal': {k: round(v, 3) for k, v in trim.items()}, 'travel': travel}


@gate('OUT peaks between 3 and 6 V, 200 Hz sine of 5 V, FOLD 25 to 100 %')
def level(trim, run):
    steps = (0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0)
    peaks = run(lambda f: float(np.abs(wave(trim | {'FOLD': f})[1]).max()), steps)
    return 3 <= min(peaks) and max(peaks) <= 6, {f'FOLD {f:.1%}': round(p, 2) for f, p in zip(steps, peaks)}


@gate('9 V peak or less with IN 5 V at every extreme; with IN 10 V it may clip but must recover')
def extremes(trim, run):
    cases = [(f, d, cv, b, bcv, v) for v in (5, 10) for f in (0, 1) for d, cv in ((1, 10), (0, 10), (1, -10)) for b in (0, 1) for bcv in (-10, 10)]

    def one(c):
        f, d, cv, b, bcv, v = c
        t, y = wave(trim | {'FOLD': f, 'CV depth': d, 'BIAS': b}, v, cycles=2, what='v(cl)', others={'FOLD CV': f'DC {cv}', 'BIAS CV': f'DC {bcv}'})
        # The coupling capacitor needs 0.1 s to settle on the mean, so the settled output comes from the voltage before it.
        return float(np.abs(y[:, 0] - mean(t, y[:, 0])).max()) * GAIN
    peaks = run(one, cases)
    normal = max(p for c, p in zip(cases, peaks) if c[-1] == 5)
    # 10 V sine for 10 ms, then the normal 1 V sine; the last periods must equal those of an undisturbed run.
    tail = wave(trim, cycles=24, source='PWL(0 0 1m 10 3m -10 5m 10 7m -10 9m 10 10m 0 20m 0 21m 1 23m -1 25m 0 120m 0)', what='v(out) v(drv)')[1]
    left = float(np.abs(tail).max())
    return normal <= 9 and left < 0.05, {'IN 5 V': round(normal, 2), 'IN 10 V': round(max(peaks), 2),
                                        'left 0.1 s after the overload, V': round(left, 4)}


@gate('signal 80 dB or more below full with FOLD at zero (1 % end resistance) or a negative CV sum')
def silence(trim, run):
    cases = [(trim, {}), (trim | {'FOLD': 0}, {}), (trim | {'FOLD': 0, 'CV depth': 1}, {'FOLD CV': 'DC -5'})]
    a, b, c = run(lambda k: harmonics(*(lambda t, y: (t, y[:, 0]))(*wave(k[0], others=k[1])), 200)[1:], cases)
    total = [float(np.sqrt(np.sum(np.square(x)))) for x in (a, b, c)]
    ratio = [20 * math.log10(max(x, 1e-12) / total[0]) for x in total[1:]]
    return max(ratio) <= -80, {'FOLD zero, dB': round(ratio[0], 1), 'CV sum -5 V, dB': round(ratio[1], 1)}


@gate('THD 3 % or less at FOLD 5 %, 200 Hz sine of 5 V')
def sine(trim, run):
    t, y = wave(trim | {'FOLD': 0.05})
    h = harmonics(t, y[:, 0], 200)
    thd = float(np.sqrt(np.sum(np.square(h[2:]))) / h[1])
    return thd <= 0.03, {'THD, %': round(100 * thd, 2), 'OUT peak, V': round(float(np.abs(y).max()), 2)}


@gate('gain -1 and +1 within 3 % at the ends, 0 within 1 % at the electrical centre')
def cv_depth(trim, run):
    gain = run(lambda w: float(np.ptp(sweep('v(depth)', step=5, jack='FOLD CV', knobs=trim | {'CV depth': w})[1]) / 10
                               * np.sign(w - 0.5 or 1)), (0, 0.5, 1))
    return abs(gain[0] + 1) <= 0.03 and abs(gain[1]) <= 0.01 and abs(gain[2] - 1) <= 0.03, {'ends and centre': [round(g, 4) for g in gain]}


@gate('drive offset 30 mV or less at the centre of BIAS with nominal parts; the 1 % resistor corners are reported')
def bias_centre(trim, run):
    # The offset of the amplifier cell is trimmed separately, so FOLD is at zero here.
    refs = {r: value(PLACED[r]['value']) for r in PLACED if r[0] == 'R' and any(plain in ('drv_i', 'drv_mid') for plain in (at(r, '1'), at(r, '2')))}
    base = trim | {'FOLD': 0}
    nominal = float(point('v(drv)', knobs=base)[0])
    shift = run(lambda r: float(point('v(drv)', knobs=base, tweaks={r: refs[r] * 1.01})[0]) - nominal, refs)
    ends = run(lambda b: float(point('v(drv)', knobs=base | {'BIAS': b})[0]), (0, 1))
    return abs(nominal) <= 0.03, {'nominal, mV': round(1e3 * nominal, 1), '1 % corners, mV': round(1e3 * (abs(nominal) + sum(map(abs, shift))), 1),
                                  'ends of the knob, V': [round(e, 2) for e in ends]}


@gate('within 1 dB from 20 Hz to 20 kHz at FOLD 5 %')
def response(trim, run):
    d = spice(deck('ac dec 20 20 20k\nwrdata out vdb(out)', knobs=trim | {'FOLD': 0.05}, sources={'IN': 'DC 0 AC 1'}))[0]
    return float(np.ptp(d[:, 1])) <= 1, {'spread, dB': round(float(np.ptp(d[:, 1])), 2)}


@gate('3 mV RMS or less at full FOLD and 0.3 mV or less at zero, 20 Hz to 20 kHz; by the model and by the data sheet curve')
def noise(trim, run):
    def one(f):
        d = spice(deck('noise v(out) VJJ1 dec 20 20 20k 1\nsetplot noise1\nwrdata out onoise_spectrum', knobs=trim | {'FOLD': f},
                       sources={'IN': 'DC 0 AC 1'}, noisy=True))[0]
        return float(np.sqrt(np.trapezoid(d[:, 1] ** 2, d[:, 0])))
    full, zero = run(one, (1, 0))
    amps = [float(a) for a in point('i(viabc1) i(viabc2)', knobs=trim)]
    sheet = math.hypot(sheet_noise(amps, value(PLACED['R36']['value']), GAIN), zero)
    return max(full, sheet) <= 3e-3 and zero <= 0.3e-3, {'model, full, mV': round(1e3 * full, 2), 'zero, mV': round(1e3 * zero, 2),
                                                         'data sheet curve, full, mV': round(1e3 * sheet, 2)}


def loop_margins(trim, run, strays=None) -> dict:
    cases = {o: (o, {}) for o in ('f2', 'f3', 'f4')} | {o: (o, {'bare': True}) for o in ('depth', 'f1')}
    cases |= {f'drv, FOLD {f:.0%}': ('drv', {'knobs': trim | {'FOLD': f}}) for f in (0.2, 1)}
    cases |= {f'control half, FOLD {f:.1%}': ('vsum_drv', {'bare': True, 'knobs': trim | {'FOLD': f}}) for f in (0.026, 0.1, 0.5, 1)}
    # The model finds no operating point above 60 %. The loop hardly changes there: 2.2k is far above the resistance of the lit lamp.
    cases |= {'FOLD lamp, 60%': ('fold_b', {'knobs': trim | {'FOLD': 0.6}}), 'FOLD lamp, zero': ('fold_b', {'knobs': trim | {'FOLD': 0}}), 'FOLD lamp, dark': ('fold_b', {'knobs': trim | {'FOLD': 0, 'CV depth': 1}, 'sources': {'FOLD CV': 'DC -2'}}), 'LEVEL lamp': ('level_b', {})}
    cases['control half, ceiling'] = ('vsum_drv', {'bare': True, 'knobs': trim | {'CV depth': 1}, 'sources': {'FOLD CV': 'DC 10'}})
    cases |= {f'out, {c * 1e9:g} nF': ('out_drv', {'cable': c}) for c in (0, 1e-10, 1e-9, 1e-8)}
    names = {o: node(n) for (_, _), n in NETS.items() if n for o in [node(n)]}
    assert all(o in names for o, _ in cases.values())
    return dict(zip(cases, run(lambda c: round(margin(c[0], **({'knobs': trim} | c[1]), strays=strays), 1), cases.values())))


@gate('45 degrees or more around every amplifier; the amplifier under test uses the TI model')
def phase_margin(trim, run):
    found = loop_margins(trim, run)
    return min(found.values()) >= 45, found


@gate('lamps: FOLD 1 to 1.5 mA at full, dark at zero and with a negative sum, LEVEL 0.4 mA or more on average at full and dark at zero; 10 mA or less at every extreme')
def lamps(trim, run):
    def fold(c):
        f, cv = c
        return float(point('v(fold_e)', knobs=trim | {'FOLD': f, 'CV depth': 1}, sources={'FOLD CV': f'DC {cv}'})[0]) / value(PLACED['R63']['value'])
    def level(c):
        travel, volt = c
        t, y = wave(trim | {'LEVEL': travel}, volt, what='v(level_e)')
        i = np.maximum(y[:, 0], 0) / value(PLACED['R64']['value'])
        return mean(t, i), float(i.max())
    full, half, zero, negative, most = run(fold, ((1, 0), (0.5, 0), (0, 0), (0, -5), (1, 12)))
    loud, quiet, clipped = run(level, ((1, 5), (0, 5), (1, 10)))
    worst = max(most, clipped[1])
    dark = max(zero, negative, quiet[0])
    return 1e-3 <= full <= 1.5e-3 and dark <= 0.03e-3 and loud[0] >= 0.4e-3 and worst <= 10e-3, {
        'FOLD full, half, mA': [round(1e3 * full, 2), round(1e3 * half, 2)], 'FOLD zero, negative sum, mA': [round(1e3 * zero, 3), round(1e3 * negative, 3)],
        'LEVEL full, mean and peak, mA': [round(1e3 * loud[0], 2), round(1e3 * loud[1], 2)],
        'LEVEL zero, mean, mA': round(1e3 * quiet[0], 3), 'largest, mA': round(1e3 * worst, 2)}


@gate('0.7 mA or less into each LM13700 bias pin with any input on a 12.6 V bus')
def bias_current(trim, run):
    amps = run(lambda c: float(point('i(viabc1)', bus=12.6, celsius=c, knobs={'CV depth': 1}, sources={'FOLD CV': 'DC 12'})[0]), (5, 45))
    full = float(point('i(viabc1)', knobs=trim)[0])
    return max(amps) <= 0.7e-3, {'ceiling per half, uA': round(1e6 * max(amps)), 'full FOLD per half, uA': round(1e6 * full)}


@gate('reported: jump at OUT for a FOLD CV step of 0 to 5 V, IN grounded, OFFSET trimmed at full FOLD')
def thump(trim, run):
    # The offset drifts between 5 and 500 uA: full FOLD is trimmed, so the change is seen at low bias current where the gain is small.
    def one(vos):
        what = 'v(out) v(drv)'
        d = spice(deck(f'tran 10u 30m\nwrdata out {what}', knobs=trim | {'FOLD': 0, 'CV depth': 1}, vos=vos,
                       sources={'FOLD CV': 'PULSE(0 5 10m 50u 50u 1 2)'}))[0]
        return float(np.abs(d[:, 1]).max())
    best, typical, limit = run(one, (0, *VOS_SHIFT))
    return True, {'trimmed, V': round(best, 3), 'typical offset change, V': round(typical, 3), 'data sheet limit, V': round(limit, 2)}


@gate('OUT shorted and 12 V on every input, module on and off: every part inside its ratings')
def faults(trim, run):
    short = wave(trim | {'FOLD': 1, 'BIAS': 1}, 10, what='v(out_drv)', load=1e-3)[1]
    amps = float(np.abs(short).max()) / value(PLACED['R57']['value'])
    found = {'OUT short, mA': round(1e3 * amps, 1), 'output resistor, mW': round(1e3 * amps ** 2 * value(PLACED['R57']['value']))}
    fine = amps < 65e-3 and amps ** 2 * value(PLACED['R57']['value']) < 0.25
    resistor = {'IN': ('R31', 'drv_sig'), 'FOLD CV': ('R11', 'depth_fb'), 'BIAS CV': ('R38', 'drv_i')}

    def one(c):
        bus, volt = c
        names = [n for _, n in resistor.values()] + ['drv_ofs', 'vcc', 'vee', 'depth_p']
        v = dict(zip(names, point(' '.join(f'v({n})' for n in names), bus=bus, knobs=trim | {'CV depth': 1}, sources={k: f'DC {volt}' for k in resistor})))
        current = max(abs(volt - v[n]) / value(PLACED[r]['value']) for r, n in resistor.values())
        return current, max(abs(volt - v['depth_p']) / value(PLACED['R13']['value']), 0), abs(v['drv_sig'] - v['drv_ofs'])
    rows = run(one, [(b, v) for b in (0.0, 12.0) for v in (-12, 12)])
    found |= {'largest input current, mA': round(1e3 * max(max(r[:2]) for r in rows), 2), 'LM13700 differential input, V': round(max(r[2] for r in rows), 3)}
    # 10 mA is the op amp's input limit, 5 V the LM13700's differential input limit.
    return fine and max(max(r[:2]) for r in rows) < 10e-3 and max(r[2] for r in rows) < 5, found


def build(only: list[str]) -> dict:
    LIBRARIES[:] = models()
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        def run(function, items):
            return list(pool.map(function, items))
        trim = calibrate()
        out = {}
        for name, limit, function in GATES:
            if only and name not in only:
                continue
            start = time.monotonic()
            ok, found = function(trim, run)
            out[name] = {'limit': limit, 'status': 'PASS' if ok else 'FAIL', 'found': found}
            print(f'{out[name]["status"]} {name}: {json.dumps(found)} ({time.monotonic() - start:.0f} s)', flush=True)
    return {'circuit_sha256': circuit_digest(),
            'models': [{k: m[k] for k in ('part', 'title', 'url', 'sha256')} for m in (OPAMP, OTA)],
            'conditions': 'Digital simulation with typical models; nothing was measured. The op amps are a simple 10 MHz model except in the phase margin '
                          'gate, because the full circuit does not converge with every TI model in place. The diodes are fits to the data sheet, the transistor '
                          'is generic.', 'gates': out}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('gates', nargs='*', help='run only these gates and do not write results.json')
    options = parser.parse_args()
    if options.check:
        found = json.loads(RESULTS.read_text())
        failed = [k for k, v in found['gates'].items() if v['status'] != 'PASS']
        if found['circuit_sha256'] != circuit_digest() or failed:
            print(f'FAIL: failed gates {failed}, or the results belong to another circuit; run sim/run.py')
            return 1
        print(f'PASS: {len(found["gates"])} recorded gates belong to this circuit')
        return 0
    found = build(options.gates)
    if not options.gates:
        RESULTS.write_text(json.dumps(found, indent=1) + '\n')
    return any(g['status'] != 'PASS' for g in found['gates'].values())


if __name__ == '__main__':
    raise SystemExit(main())
