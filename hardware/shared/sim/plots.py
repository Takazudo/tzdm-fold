#!/usr/bin/env python3
"""Draw the two simulated curves of the architecture page into doc/public/simulation/ (ngspice 42 and numpy).

    python3 hardware/shared/sim/plots.py [--check]

Every picture names the circuit it was drawn from. --check runs offline and fails when that is no longer the present circuit.
"""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

import run as S

OUT = S.HERE.parents[2] / 'doc/public/simulation'
INK, MUTED, GRID, LINE = '#1f2328', '#59636e', '#d8dee4', '#2a78d6'
WAVES = [('FOLD 10 %', {'FOLD': 0.1}), ('FOLD 50 %', {'FOLD': 0.5}), ('FOLD 100 %', {'FOLD': 1.0}), ('FOLD 100 %, BIAS fully right', {'FOLD': 1.0, 'BIAS': 1.0})]


def panel(x, y, left, top, width, height, title, x_ticks, y_max, x_label, y_label) -> str:
    """One chart: a single line on a light surface. x_ticks: {value: label}."""
    low, high = min(x_ticks), max(x_ticks)
    px = lambda v: left + (v - low) / (high - low) * width
    py = lambda v: top + (y_max - v) / (2 * y_max) * height
    text = lambda a, b, s, more='': f'<text x="{a:.1f}" y="{b:.1f}" {more}>{s}</text>'
    out = [text(left, top - 12, title, f'fill="{INK}" font-weight="600"')]
    for v in (-y_max, 0, y_max):
        out += [f'<line x1="{left}" x2="{left + width}" y1="{py(v):.1f}" y2="{py(v):.1f}" stroke="{GRID if v else MUTED}"/>',
                text(left - 8, py(v) + 4, f'{v:+g}' if v else '0', f'fill="{MUTED}" text-anchor="end"')]
    for v, label in x_ticks.items():
        out += [f'<line x1="{px(v):.1f}" x2="{px(v):.1f}" y1="{top}" y2="{top + height}" stroke="{GRID}"/>',
                text(px(v), top + height + 18, label, f'fill="{MUTED}" text-anchor="middle"')]
    out += [text(left + width / 2, top + height + 36, x_label, f'fill="{MUTED}" text-anchor="middle"') if x_label else '',
            text(left - 8, top - 12, y_label, f'fill="{MUTED}" text-anchor="end"')]
    points = ' '.join(f'{px(a):.1f},{py(b):.1f}' for a, b in zip(x, y))
    return '\n'.join([*filter(None, out), f'<polyline points="{points}" fill="none" stroke="{LINE}" stroke-width="2" stroke-linejoin="round"/>'])


def svg(name: str, width: int, height: int, title: str, body: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text('\n'.join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" font-family="system-ui, sans-serif" font-size="13">',
        f'<title>{title}</title>', f'<desc>Simulated, not measured. Circuit {S.circuit_digest()}</desc>',
        f'<rect width="{width}" height="{height}" rx="6" fill="#ffffff"/>', *body, '</svg>']) + '\n')


def main() -> int:
    if sys.argv[1:] == ['--check']:
        stale = [n for n in ('transfer.svg', 'waves.svg') if S.circuit_digest() not in (OUT / n).read_text()]
        print(f'FAIL drawn from another circuit: {stale}; run sim/plots.py' if stale else 'PASS: the simulated curves belong to this circuit')
        return bool(stale)
    S.LIBRARIES[:] = S.models()
    trim = S.calibrate()
    x, y = S.sweep('v(cl)', step=0.05, knobs=trim)
    svg('transfer.svg', 640, 360, 'Output against input at full FOLD, simulated', [
        panel(x, y[:, 0] * S.GAIN, 60, 50, 550, 250, 'FOLD 100 %, BIAS in the middle, LEVEL full', {v: f'{v:+d} V' if v else '0' for v in range(-5, 6)}, 5, 'IN', 'OUT, V')])
    body = []
    for i, (title, knobs) in enumerate(WAVES):
        # The output is AC-coupled: without its mean, the wave before the capacitor is the settled wave after it.
        t, y = S.wave(trim | knobs, what='v(cl)')
        t, y = (t - t[0]) * 1e3, (y[:, 0] - y[:, 0].mean()) * S.GAIN
        body.append(panel(t[::3], y[::3], 60 + 320 * (i % 2), 46 + 210 * (i // 2), 240, 140, title, {0: '0', 2.5: '2.5', 5: '5 ms'}, 5, '', 'V'))
    svg('waves.svg', 640, 430, 'Waves at OUT for a sine of 200 Hz and 5 V peak, simulated', body)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
