#!/usr/bin/env python3
"""Fit of the BAV99 model in diodes.lib to its data sheet. Needs numpy.

    python3 hardware/shared/sim/fit.py            # print the model line and the error at every point
    python3 hardware/shared/sim/fit.py --check    # the committed model line is this fit

Nexperia BAV99 data sheet, 1 July 2022, Fig. 1 (006aab132), typical. The curves are vector lines in the PDF: the points are read
from their coordinates against the grid. The figure starts at 0.1 mA, so the folder's 3 to 100 uA rest on the straight line of
the fit. Fig. 2 supports it: the reverse current starts near 5 nA at 25 C, the size of the fitted IS.
"""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

K_Q = 8.617333e-5                  # V/K
T0 = 300.15                        # ngspice's nominal temperature
# temperature in C: {forward current in A: forward voltage in V}
POINTS = {-40: {1e-4: 0.6538, 3.162e-4: 0.6998, 1e-3: 0.7449, 3.162e-3: 0.7920},
          25: {1e-4: 0.4960, 3.162e-4: 0.5530, 1e-3: 0.6118, 3.162e-3: 0.6737},
          85: {1e-4: 0.3508, 3.162e-4: 0.4188, 1e-3: 0.4860, 3.162e-3: 0.5571}}
FITTED = (25, 85)                  # the -40 C curve is left out of the fit and checks its temperature law
DYNAMIC = 'CJO=1.5p M=0.33 VJ=0.6 TT=4n BV=100 IBV=0.5u'      # Table 7 maxima: Cd 1.5 pF, trr 4 ns, IR 0.5 uA


def voltage(p, i, celsius):
    """Forward voltage of the SPICE diode; p = (ln IS, N, RS, EG), XTI = 3."""
    ln_is, n, rs, eg = p
    t = celsius + 273.15
    vt = K_Q * t
    ln_is_t = ln_is + (3 * np.log(t / T0) + eg * (t / T0 - 1) / vt) / n
    return n * vt * np.log1p(i / np.exp(ln_is_t)) + i * rs


def fit():
    rows = [(i, c, v) for c in FITTED for i, v in POINTS[c].items()]
    p = np.array([np.log(5e-9), 1.95, 1.0, 1.1])
    for _ in range(60):
        error = np.array([v - voltage(p, i, c) for i, c, v in rows])
        jacobian = np.array([[(voltage(p + d, i, c) - voltage(p - d, i, c)) / (2 * d.sum()) for d in np.diag([1e-4] * 4)] for i, c, _ in rows])
        p = p + np.linalg.lstsq(jacobian, error, rcond=None)[0]
    return p


def line(p) -> str:
    return f'.model D_BAV99_TYP D (IS={np.exp(p[0]):.4g} N={p[1]:.4g} RS={p[2]:.3g} EG={p[3]:.4g} XTI=3 {DYNAMIC})'


if __name__ == '__main__':
    p = fit()
    if '--check' in sys.argv:
        ok = line(p) in (Path(__file__).parent / 'diodes.lib').read_text().splitlines()
        print('PASS BAV99 model is the fit' if ok else 'FAIL diodes.lib differs from the fit')
        raise SystemExit(not ok)
    print(line(p))
    for c, points in POINTS.items():
        print(c, 'C:', ', '.join(f'{i * 1e3:.3g} mA {(voltage(p, i, c) - v) * 1e3:+.1f} mV' for i, v in points.items()))
    print('25 C at 5 uA:', round(voltage(p, 5e-6, 25), 3), 'V')
