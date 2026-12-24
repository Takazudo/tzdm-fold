"""Names and signal path printed on the panel. The positions come from layout.py; panel_art.py draws the rest."""
from __future__ import annotations

import layout as L
import panel_art as A

NAMES = {'J1': 'IN', 'J2': 'FOLD CV', 'J3': 'BIAS CV', 'J4': 'OUT', 'RV1': 'FOLD', 'RV2': 'CV DEPTH', 'RV3': 'BIAS', 'RV4': 'LEVEL'}
LANE = (L.JACK_X + L.POT_X) / 2 - 0.7       # the signal runs down between jacks and knobs
PANEL = A.Panel(
    'fold', L.PANEL_W, L.PANEL_H,
    [A.Part(r, 'out' if r == 'J4' else 'in', x, y, NAMES[r], L.JACK_BORE_D) for r, (x, y, _) in L.JACKS.items()]
    + [A.Part(r, 'trimmer' if L.spec.POTS[r][1].startswith('small') else 'knob', x, y, NAMES[r], L.POT_BORE_D, bipolar=r in ('RV2', 'RV3'), size=2.1 if r == 'RV2' else None) for r, (x, y, _) in L.POTS.items()],
    [['J1', 'RV1'], [(LANE, L.ROWS[0]), (LANE, L.ROWS[3]), 'J4'], ['RV4', (LANE, L.ROWS[3])]])
