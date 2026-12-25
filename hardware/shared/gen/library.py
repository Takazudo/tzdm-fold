#!/usr/bin/env python3
"""Project symbol, footprint and 3D model library.

    python3 library.py --sources DIR           # rebuild from checkouts of the source repositories, DIR/tzdm-osc and so on
    python3 library.py --check                 # offline: committed files match the receipt and the generated files
    python3 library.py --check --sources DIR   # also rebuild from the checkouts and compare

Most symbols and all footprints and package models are copies from other tzdm repositories with only the library name changed:
pads and drills are untouched. The symbols of the LM13700, the BAV99 and the MMBT3906 are drawn here from their data sheets.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import model_geometry  # noqa: E402
import spec  # noqa: E402
from core import block  # noqa: E402

LIBDIR = HERE.parent / 'lib'
SOURCES = {'osc': ('https://github.com/Takazudo/tzdm-osc', '87f8784da3b4b57fe1f4a2c9a7a963c74fe0aa1e'),
           'noise': ('https://github.com/Takazudo/tzdm-noise', '5e3008f9bd9ba24a3d1baa46123d8f7daa53a4ef'),
           'central': ('https://github.com/Takazudo/tzdm-central', '70f7b1be24107650977f50a60f91b6d41b603843'),
           'scopes': ('https://github.com/Takazudo/tzdm-scopes', '726d8d6a9d676d1aa53a7fc83476d1d98c22b80e'),
           'ar': ('https://github.com/Takazudo/tzdm-ar', '4aa363bd57974b4f38a6c7af1dca574870dfb565')}
FOLDER = 'hardware/shared/lib'
SYM, RECEIPT = f'{spec.LIB}.kicad_sym', 'library-receipts.json'
COPIED = {'PJ301CM': 'central',
          **dict.fromkeys(('OPA4197IPWR', 'D_Schottky', 'Conn_02x05_Odd_Even', 'Polyfuse', 'R', 'C', 'PTV09A', 'TC33X', 'PWR_FLAG'), 'osc'),
          'UA78L05ACDR': 'noise', 'RV09AF': 'scopes', 'PTL30': 'ar'}
POTS = {spec.JACK_FP: 'central', spec.POT_FP: 'central', spec.SMALL_FP: 'scopes', spec.SLIDER_FP: 'ar'}        # footprints that do not come from tzdm-osc
FOOTPRINTS = sorted({fp for _, _, fp, *_ in spec.LINES.values()})
MESHES = [fp for fp in FOOTPRINTS if fp not in spec.THROUGH_FP and fp != spec.TRIM_FP]
WRLS = ('IC_SOIC-16_3.9x9.9', 'IC_SOIC-8_3.9x4.9', 'IC_SOT-23', 'IC_TSSOP-14_4.4x5.0')

_FONT = '(effects (font (size 1.27 1.27)){})'


def _pin(number, name, kind, x, y, angle):
    return (f'(pin {kind} line (at {x:g} {y:g} {angle}) (length 2.54) (name "{name}" {_FONT.format("")}) (number "{number}" {_FONT.format("")}))')


def _line(*points, fill='none'):
    return f'(polyline (pts {" ".join(f"(xy {x:g} {y:g})" for x, y in points)}) (stroke (width 0.254) (type default)) (fill (type {fill})))'


def _symbol(name: str, reference: str, description: str, units: dict[int, tuple[list[str], list[tuple]]], names: bool = True) -> str:
    """units: {unit: (graphics, pins as (number, name, electrical type, x, y, angle))}."""
    hide = _FONT.format(' (hide yes)')
    bodies = '\n    '.join(f'(symbol "{name}_{unit}_1"\n      ' + '\n      '.join([*graphics, *(_pin(*p) for p in pins)]) + '\n    )'
                           for unit, (graphics, pins) in units.items())
    return f'''(symbol "{name}"
    (pin_names (offset 1.016){"" if names else " (hide yes)"})
    (exclude_from_sim no) (in_bom yes) (on_board yes)
    (property "Reference" "{reference}" (at 0 2.54 0) {_FONT.format('')})
    (property "Value" "{name}" (at 0 -2.54 0) {_FONT.format('')})
    (property "Footprint" "" (at 0 0 0) {hide})
    (property "Datasheet" "" (at 0 0 0) {hide})
    (property "Description" "{description}" (at 0 0 0) {hide})
    {bodies}
  )'''


def own_symbols() -> list[str]:
    box = lambda x, y: f'(rectangle (start {-x:g} {y:g}) (end {x:g} {-y:g}) (stroke (width 0.254) (type default)) (fill (type background)))'
    # TI SNOSBW2F, pin configuration: (number, name, electrical type) by half, in the order of spec.OTA.
    # The output is a current, and halves may share a load, so it is passive for the electrical rules check.
    half = lambda pins: ([box(10.16, 7.62)], [
        (pins[2], 'IN+', 'input', -12.7, 5.08, 0), (pins[3], 'IN-', 'input', -12.7, 2.54, 0), (pins[1], 'DIODE BIAS', 'passive', -12.7, -2.54, 0),
        (pins[0], 'BIAS', 'passive', -12.7, -5.08, 0), (pins[4], 'OUT', 'passive', 12.7, 5.08, 180),
        (pins[5], 'BUF IN', 'input', 12.7, 0, 180), (pins[6], 'BUF OUT', 'output', 12.7, -5.08, 180)])
    ota = _symbol('LM13700', 'U', 'Dual operational transconductance amplifier with linearizing diodes and buffers, SOIC-16', {
        1: half(spec.OTA[1]), 2: half(spec.OTA[2]),
        3: ([box(2.54, 5.08)], [('11', 'V+', 'power_in', 0, 7.62, 270), ('6', 'V-', 'power_in', 0, -7.62, 90)])})
    # Nexperia BAV99, Table 2: 1 anode of diode 1, 2 cathode of diode 2, 3 cathode of diode 1 and anode of diode 2.
    diodes = _symbol('BAV99', 'D', 'High-speed switching diode pair in series, SOT-23', {1: (
        [_line((-5.08, 0), (5.08, 0)), _line((0, 0), (0, -2.54)), _line((-3.81, 1.27), (-1.27, 0), (-3.81, -1.27), (-3.81, 1.27)), _line((-1.27, 1.27), (-1.27, -1.27)),
         _line((1.27, 1.27), (3.81, 0), (1.27, -1.27), (1.27, 1.27)), _line((3.81, 1.27), (3.81, -1.27))],
        [('1', 'A1', 'passive', -7.62, 0, 0), ('2', 'K2', 'passive', 7.62, 0, 180), ('3', 'K1A2', 'passive', 0, -5.08, 90)])}, names=False)
    # Nexperia MMBT3906, Table 2: 1 base, 2 emitter, 3 collector.
    pnp = _symbol('MMBT3906', 'Q', 'PNP transistor, -40 V, -200 mA, SOT-23', {1: (
        [_line((-2.54, 0), (0, 0)), _line((0, 2.54), (0, -2.54)), _line((0, 1.27), (2.54, 2.54)), _line((0, -1.27), (2.54, -2.54)),
         _line((0.508, 1.524), (1.27, 2.413), (1.778, 1.524), (0.508, 1.524), fill='outline')],
        [('1', 'B', 'passive', -5.08, 0, 0), ('2', 'E', 'passive', 2.54, 5.08, 270), ('3', 'C', 'passive', 2.54, -5.08, 90)])}, names=False)
    return [ota, diodes, pnp]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def shape_file(fp: str) -> str:
    return f'{spec.LIB}.3dshapes/{fp}.wrl'


def shown(paths: dict[str, Path], repo: str, path: str) -> bytes:
    return subprocess.run(['git', '-C', str(paths[repo]), 'show', f'{SOURCES[repo][1]}:{path}'], check=True, capture_output=True).stdout


def footprint(paths: dict[str, Path], fp: str) -> tuple[bytes, str, bytes, str]:
    """(footprint with the library name of this project, repository, original, its path)."""
    repo = POTS.get(fp, 'osc')
    path = f'catalog/footprints/{fp}.kicad_mod' if repo == 'central' else f'{FOLDER}/tzdm-{repo}.pretty/{fp}.kicad_mod'
    raw = shown(paths, repo, path)
    return raw.replace(f'tzdm-{repo}'.encode(), spec.LIB.encode()), repo, raw, path


def build(paths: dict[str, Path]) -> dict[str, bytes]:
    def show(repo, name):
        return shown(paths, repo, f'{FOLDER}/{name}')
    there = lambda name, repo='osc': name.replace(spec.LIB, f'tzdm-{repo}')
    library = lambda r: 'catalog/symbols/PJ301CM.kicad_sym' if r == 'central' else f'{FOLDER}/tzdm-{r}.kicad_sym'
    texts = {r: shown(paths, r, library(r)).decode() for r in sorted(set(COPIED.values()))}
    symbols = [block(texts[r], f'(symbol "{name}"').replace(f'tzdm-{r}', spec.LIB) for name, r in COPIED.items()] + own_symbols()
    out = {SYM: ('(kicad_symbol_lib\n  (version 20241209)\n  (generator "tzdm_fold_library")\n  (generator_version "10.0")\n  '
                 + '\n  '.join(symbols) + '\n)\n').encode()}
    origin = {SYM: {'from': 'symbols of the source repositories and symbols drawn by hardware/shared/gen/library.py',
                    'source_sha256': {f'{r}: {library(r)}': sha(t.encode()) for r, t in texts.items()}}}
    source_receipt = json.loads(show('osc', RECEIPT))['files']
    for fp in FOOTPRINTS:
        name = f'{spec.LIB}.pretty/{fp}.kicad_mod'
        out[name], repo, raw, path = footprint(paths, fp)
        origin[name] = {'repository': repo, 'from': path, 'source_sha256': sha(raw), 'change': 'none' if raw == out[name] else 'library name only'}
    for name in [*(shape_file(w) for w in WRLS), *(f'packages/{fp}.glb' for fp in MESHES)]:
        out[name] = show('osc', there(name))
        origin[name] = {'repository': 'osc', 'from': f'{FOLDER}/{there(name)}', 'source_sha256': sha(out[name]), 'change': 'none',
                        **{k: source_receipt[there(name)][k] for k in ('fidelity', 'licence', 'step', 'step_sha256') if k in source_receipt[there(name)]}}
    for fp in model_geometry.KIND:
        out[shape_file(fp)] = model_geometry.wrl(fp).encode()
        origin[shape_file(fp)] = {'generated_by': 'hardware/shared/gen/model_geometry.py'}
    receipt = {'sources': {k: {'repository': url, 'commit': commit} for k, (url, commit) in SOURCES.items()},
               'files': {k: {'sha256': sha(v)} | origin[k] for k, v in sorted(out.items())}}
    return out | {RECEIPT: (json.dumps(receipt, indent=2) + '\n').encode()}


def check() -> list[str]:
    receipt = json.loads((LIBDIR / RECEIPT).read_text())
    problems = [f'{k}: differs from the receipt' for k, v in receipt['files'].items() if sha((LIBDIR / k).read_bytes()) != v['sha256']]
    present = {str(p.relative_to(LIBDIR)) for p in LIBDIR.rglob('*') if p.is_file()}
    problems += [f'{k}: not in the receipt' for k in sorted(present - set(receipt['files']) - {RECEIPT})]
    problems += [f'{shape_file(fp)}: differs from model_geometry.py' for fp in model_geometry.KIND
                 if (LIBDIR / shape_file(fp)).read_bytes() != model_geometry.wrl(fp).encode()]
    library = (LIBDIR / SYM).read_text()
    return problems + [f'{SYM}: a symbol differs from library.py' for symbol in own_symbols() if symbol not in library]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--sources', type=Path, metavar='DIR')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    paths = {name: a.sources / f'tzdm-{name}' for name in SOURCES} if a.sources else {}
    if not a.check and not paths:
        ap.error('--sources DIR is required to rebuild')
    if not a.check:                 # the part shapes read their footprints
        for fp in model_geometry.KIND:
            name = f'{spec.LIB}.pretty/{fp}.kicad_mod'
            (LIBDIR / name).parent.mkdir(parents=True, exist_ok=True)
            (LIBDIR / name).write_bytes(footprint(paths, fp)[0])
    files = build(paths) if paths else {}
    if a.check:
        problems = check() + [f'{k}: differs from a rebuild' for k, v in files.items() if (LIBDIR / k).read_bytes() != v]
        for p in problems:
            print('FAIL', p)
        if not problems:
            print('PASS library matches its receipt' + (' and a rebuild from its sources' if files else ''))
        return 1 if problems else 0
    for k, v in files.items():
        (LIBDIR / k).parent.mkdir(parents=True, exist_ok=True)
        (LIBDIR / k).write_bytes(v)
    print(f'{len(files)} files written')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
