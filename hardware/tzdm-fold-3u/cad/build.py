#!/usr/bin/env python3
"""Write every generated file from layout.py (KiCad's python + trimesh).

    /usr/bin/python3 hardware/tzdm-fold-3u/cad/build.py [--renders DIR]

--renders also writes KiCad pictures to DIR. They are for looking at and are not committed.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.dont_write_bytecode = True
CAD = Path(__file__).resolve().parent
sys.path[:0] = [str(CAD), str(CAD.parents[1] / 'shared/gen'), str(CAD.parents[1] / 'shared/panel')]
import pcbnew  # noqa: E402

import board_tools as T  # noqa: E402
import exports as X  # noqa: E402
import layout as L  # noqa: E402
import model_geometry as G  # noqa: E402
import panel_art as A  # noqa: E402
from panel import PANEL as FACE  # noqa: E402

PCB, PANEL = CAD / f'{L.VARIANT}.kicad_pcb', CAD / f'{L.VARIANT}-panel.kicad_pcb'
LAYERS = {L.F: pcbnew.F_Cu, L.B: pcbnew.B_Cu}


def draw_board():
    board = T.new_board(L.BOARD_T, L.VARIANT, L.REVISION)
    T.place_parts(board, L.VARIANT, L.positions())
    (x0, x1), (y0, y1) = L.BOARD_X, L.BOARD_Y
    T.outline(board, x0, y0, x1, y1)
    tracks, vias = L.copper()
    for net, layer, width, points in tracks:
        T.track(board, net, points, LAYERS[layer], width)
    for net, x, y in vias:
        T.via(board, net, x, y)
    T.gnd_pour(board, x0 + L.POUR_INSET, y0 + L.POUR_INSET, x1 - L.POUR_INSET, y1 - L.POUR_INSET)
    silk(board)
    return board


# Names of the panel parts and trimmers, each beside or behind its part: (text, x, y, angle)
LABELS = [
    ('IN', 6.78, 96.45, 0),
    ('FOLD CV', 1.65, 62.72, 90),
    ('BIAS CV', 5.5, 80.25, 0),
    ('OUT', 23.32, 99.6, 0),
    ('FOLD', 6.52, 32.25, 0),
    ('CV depth', 25.65, 64.45, 90),
    ('BIAS', 23.85, 80.85, 0),
    ('LEVEL', 23, 31.65, 0),
    ('DRIVE', 2.88, 92.7, 0),
    ('CW +', 4.95, 96.72, 90),
    ('OFFSET', 26.55, 90, 0),
    ('CW +', 26.98, 96.6, 0),
    ('tzdm-fold-3u r1', 8.1, 54.3, 0),
]
# Test points are existing pads. A short line leads from the name to its pad: (x, y, angle, line start, line end)
TEST_POINTS = {
    'VCC': (13.08, 49.35, 0, (14.90, 48.79), (15.22, 48.71)),
    'VEE': (9.35, 100.3, 0, (10.39, 99.44), (10.39, 99.13)),
    '+5V': (23.78, 85.45, 0, (23.58, 84.59), (23.58, 84.28)),
    'GND': (10.32, 43.15, 0, (11.93, 44.00), (11.97, 44.32)),
    'VSUM': (26.8, 75.3, 0, (24.40, 75.32), (24.64, 75.32)),
    'DRV': (2.28, 86.8, 0, (3.78, 85.95), (3.83, 85.63)),
    'CL': (25.25, 56.9, 0, (23.94, 57.22), (23.59, 57.22)),
    'OUT': (26.88, 68.8, 0, (25.04, 68.80), (24.68, 68.80)),
}


def silk(board):
    rear = pcbnew.B_SilkS
    for text, x, y, angle in LABELS:
        T.text(board, text, x, y, angle=angle)
    for name, (x, y, angle, start, end) in TEST_POINTS.items():
        T.text(board, name, x, y, angle=angle)
        T.line(board, rear, start, end)
    T.text(board, '-12 V RED', 14.9, 109.035)
    T.text(board, 'STRIPE', 4.75, 106.85, angle=90)
    T.text(board, '+12 V', 25.6, 107.0, angle=90)
    T.text(board, 'PANEL TOP', 14.9, 10.65)
    for wing in (-0.7, 0.7):
        T.line(board, rear, (9.5, 10.2), (9.5 + wing, 11.1))


def draw_panel():
    if faults := A.check(FACE):
        raise SystemExit('FAIL panel print: ' + '; '.join(faults))
    panel = T.new_board(L.PANEL_T, f'{L.VARIANT} panel', L.REVISION)
    T.outline(panel, 0, 0, L.PANEL_W, L.PANEL_H)
    for part in FACE.parts:
        if part.window:
            A.window_on(panel, part)
        else:
            T.npth(panel, f'B{part.ref}', part.x, part.y, L.JACK_BORE_D if part.ref in L.JACKS else L.POT_BORE_D, part.ref)
    A.screws_on(panel, FACE)
    A.print_on(panel, FACE)
    return panel


def write(board, path: Path = PCB) -> None:
    T.save(board, path, T.INTERLOCKED_JACKS)


def build() -> None:
    write(draw_board())
    T.panel_project(PANEL.with_suffix('.kicad_pro'))
    T.save(draw_panel(), PANEL, None)


def export() -> None:
    drawings, fab = CAD / 'drawings', CAD / 'fab'
    drawings.mkdir(exist_ok=True)
    fab.mkdir(exist_ok=True)
    X.gerbers(PCB, fab / 'gerber')
    X.gerbers(PANEL, fab / 'panel-gerber')
    X.bom(PCB, fab / f'{L.VARIANT}-bom.csv')
    X.placement(PCB, fab / f'{L.VARIANT}-placement.csv')
    X.check_placement(PCB, fab / f'{L.VARIANT}-bom.csv', fab / f'{L.VARIANT}-placement.csv')
    X.assembly_drawing(PCB, drawings / f'{L.VARIANT}-assembly.svg', L.VARIANT,
                       ['Rear parts are seen from the back. RV2 (100k) and RV3 (10k) click in the middle.'])
    X.layer_svg(PCB, drawings / 'board-front-copper.svg', 'F.Cu,Edge.Cuts')
    X.layer_svg(PCB, drawings / 'board-rear-copper.svg', 'B.Cu,Edge.Cuts', mirror=True)
    (drawings / 'panel-front.svg').write_text(A.svg(FACE))
    G.write_glb(PCB, A.meshes(FACE, L.BOARD_T + G.FRONT_Z), CAD / f'assembly/{L.VARIANT}-assembly.glb', X.parts(PCB), L.BOARD_T, L.PANEL_T,
                nuts=A.nut_colours(FACE))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--renders', type=Path)
    a = ap.parse_args()
    build()
    export()
    if a.renders:
        a.renders.mkdir(parents=True, exist_ok=True)
        for pcb, name in ((PCB, 'board'), (PANEL, 'panel')):
            for side, view in (('top', 'front'), ('bottom', 'rear')):
                X.render(pcb, a.renders / f'{name}-{view}.png', side, 600, 1800)


if __name__ == '__main__':
    main()
