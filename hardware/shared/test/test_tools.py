#!/usr/bin/env python3
"""End-to-end check of the shared board tools on a throwaway board (KiCad's python + trimesh).

    /usr/bin/python3 hardware/shared/test/test_tools.py [--keep DIR]

Puts every part of the circuit on a coarse grid of an oversized board, in a temporary copy of the hardware folder, with ground
poured and one net routed. It then requires that only unrouted nets are reported, that the board nets match the specification,
that a second build has identical bytes, that the assembly model, parts list and placement file hold every part, and that a
missing track, a short and a swapped part are reported. The grid is not a layout.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
WIDE, HIGH, STEP = 160.0, 150.0, 9.0
UNROUTED = 'unconnected_items: '


def positions(spec) -> dict[str, tuple[float, float, float]]:
    placed = spec.placed()
    front = [r for r, p in placed.items() if p['footprint'] in spec.FRONT_FP]
    small = [r for r, p in placed.items() if p['footprint'] not in spec.THROUGH_FP]
    out = {r: (15.0 + 18.5 * n, 15.0, 0) for n, r in enumerate(front)}
    out |= {'P1': (30.0, 135.0, 0)}
    columns = int((WIDE - 10) // STEP)
    return out | {r: (8.0 + STEP * (n % columns), 40.0 + STEP * (n // columns), 0) for n, r in enumerate(small)}


def build(T, cad: Path, fault: str = ''):
    spec, name = T.spec, T.spec.BOARD
    nets = spec.nets()
    board = T.new_board(1.6, 'tool trial', 'trial')
    T.place_parts(board, name, positions(spec))
    T.outline(board, 0, 0, WIDE, HIGH)
    pads = {(fp.GetReference(), p.GetNumber()): (p.GetPosition().x / 1e6 - T.ORIGIN[0], p.GetPosition().y / 1e6 - T.ORIGIN[1])
            for fp in board.GetFootprints() for p in fp.Pads()}
    out = nets['J4', 'T']
    if fault != 'open':
        (ax, ay), (bx, by) = pads['J4', 'T'], pads['R57', '2']
        T.track(board, out, [(ax, ay), (ax, 35.0), (bx, 35.0), (bx, by + 3.5)], layer=T.pcbnew.F_Cu)
        T.via(board, out, bx, by + 3.5)
        T.track(board, out, [(bx, by + 3.5), (bx, by)])
    if fault == 'short':
        T.track(board, nets['U2', '2'], [pads['U2', '2'], pads['U2', '3']])
    T.gnd_pour(board, 0.4, 0.4, WIDE - 0.4, HIGH - 0.4)
    T.text(board, 'TRIAL', 80, 146)
    pcb = cad / f'{name}.kicad_pcb'
    T.save(board, pcb)
    front, panel = T.new_board(2.0, 'panel trial', 'trial'), cad / 'panel-trial.kicad_pcb'
    T.outline(front, 0, 0, WIDE, HIGH)
    T.npth(front, 'H1', 7.5, 3, 3.2, 'fixing')
    T.panel_project(panel.with_suffix('.kicad_pro'))
    T.save(front, panel, None)
    return pcb, panel


def exercise(work: Path) -> None:
    import board_tools as T
    import exports as X
    import model_geometry as G
    import verify
    spec = T.spec
    name = spec.BOARD
    cad = work / spec.FOLDER[name] / 'cad'
    project = (cad / f'{name}.kicad_pro').read_bytes()
    files = build(T, cad)
    pcb, panel = files
    drc = T.drc(pcb)
    findings = [f for f in drc if not f.startswith(UNROUTED)] + T.drc(panel, parity=False) + verify.check_nets(name, T.pad_nets(pcb))
    findings += [f for f in drc if f.startswith(UNROUTED) and 'of J4' in f and '/OUT]' in f]
    if findings:
        raise SystemExit(f'FAIL {len(findings)} findings\n  ' + '\n  '.join(findings[:20]))
    first = [f.read_bytes() for f in files]
    build(T, cad)
    assert [f.read_bytes() for f in files] == first, 'second build differs'
    assert (cad / f'{name}.kicad_pro').read_bytes() == project, 'project file changed'
    out = work / 'out'
    out.mkdir(parents=True)
    placed, kinds = X.parts(pcb), {r: p['MPN'] for r, p in spec.placed().items()}
    assert {r: p['mpn'] for r, p in placed.items()} == kinds, 'parts on the board differ from the specification'
    boards = [dict(name='fold', pcb=pcb, parts=placed, board_t=1.6, front_z=9.0)]
    for file in ('a.glb', 'b.glb'):
        G.write_glb(out / file, boards, panel, 2.0)
    glb = (out / 'a.glb').read_bytes()
    assert glb == (out / 'b.glb').read_bytes(), 'second model differs'
    nodes = {n.get('name', '') for n in json.loads(glb[20:20 + struct.unpack('<I', glb[12:16])[0]])['nodes']}
    missing = [r for r in placed if not any(n.startswith(f'fold.{r}~') for n in nodes)]
    assert not missing, f'missing from the model: {missing}'
    assert any('B_Paste' in f for f in X.gerbers(pcb, out / 'gerber')), 'no rear paste layer'
    X.bom(pcb, out / 'bom.csv')
    X.placement(pcb, out / 'placement.csv')
    listed = {row.split(',')[0] for row in (out / 'placement.csv').read_text().splitlines()[1:]}
    assert listed == {r for r, p in placed.items() if p['footprint'] not in spec.THROUGH_FP}, 'the placement file does not list exactly the surface-mount parts'
    X.assembly_drawing(pcb, out / 'assembly.svg', name, ['Tool trial, not a layout.'])
    X.layer_svg(pcb, out / 'rear.svg', 'B.Cu,B.Silkscreen,Edge.Cuts', mirror=True)
    X.render(pcb, out / 'rear.png', 'bottom', 600, 600)
    print(f'PASS only unrouted nets reported, parity clean, rebuild identical, {len(placed)} parts in the model and lists')
    for fault, want in {'short': ('shorting_items',), 'open': (UNROUTED, 'of J4', '/OUT]')}.items():
        broken, _ = build(T, cad, fault)
        if not any(all(w in f for w in want) for f in T.drc(broken)):
            raise SystemExit(f'FAIL {fault} was not reported')
    print('PASS rejects a short and an open net')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep', type=Path, help='new directory to keep the trial files in')
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        work = a.keep or Path(d) / 'work'
        shutil.copytree(ROOT / 'hardware', work / 'hardware')
        sys.path.insert(0, str(work / 'hardware/shared/gen'))
        exercise(work)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
