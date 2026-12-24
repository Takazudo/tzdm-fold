"""Names and signal path printed on the panel. The positions come from layout.py; panel_art.py draws the rest."""
from __future__ import annotations

import layout as L
import panel_art as A

NAMES = {'J1': 'IN', 'J2': 'FOLD CV', 'J3': 'BIAS CV', 'J4': 'OUT', 'RV1': 'FOLD', 'RV2': 'CV DEPTH', 'RV3': 'BIAS', 'RV4': 'LEVEL'}
KIND = {L.spec.SLIDER_FP: 'window', L.spec.SMALL_FP: 'trimmer', L.spec.POT_FP: 'knob'}
MID = (L.LEFT + L.RIGHT) / 2                # the signal runs up between the jacks and knobs, and down again


def _control(ref, x, y):
    kind = KIND[L.spec.placed()[ref]['footprint']]
    if kind == 'window':
        return A.Part(ref, kind, x, y, NAMES[ref], window=(*L.SLIDER_SLOT, L.SLIDER_SLOT[0] / 2), dy=L.SLIDER_SLOT[1] / 2 + 2.1, size=2.3)
    return A.Part(ref, kind, x, y, NAMES[ref], L.POT_BORE_D, bipolar=True, size=2.1 if kind == 'trimmer' else None)


PANEL = A.Panel(
    'fold', L.PANEL_W, L.PANEL_H,
    [A.Part(r, 'out' if r == 'J4' else 'in', x, y, NAMES[r], L.JACK_BORE_D) for r, (x, y, _) in L.JACKS.items()]
    + [_control(r, x, y) for r, (x, y, _) in L.POTS.items()],
    [['J1', (MID, L.ROWS[2]), (MID, L.SLIDER_Y), 'RV1'], [(MID, L.SLIDER_Y), 'RV4'], [(MID, L.ROWS[2]), (MID, L.JACKS['J4'][1]), 'J4']])
