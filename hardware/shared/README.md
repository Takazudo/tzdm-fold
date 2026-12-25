# Shared hardware

| Path | Purpose |
| --- | --- |
| `gen/spec.py` | Parts, sheets and nets: the only circuit source |
| `gen/generate.py` | Writes the schematics and project file (`--check` compares) |
| `gen/library.py` | Symbols, footprints and package models (`--check` compares with the receipt; `--osc PATH --noise PATH` rebuilds from checkouts of tzdm-osc and tzdm-noise) |
| `gen/verify.py` | ERC and circuit rules (`--mutate` proves that faults are rejected) |
| `gen/board_tools.py` | Board building: part placement on both sides, tracks, vias, ground pour, silk, panel holes, stable save, DRC |
| `panel/` | Panel generator, an unchanged copy from [tzdm-central](https://github.com/Takazudo/tzdm-central/tree/main/panels). `python3 hardware/shared/panel/sync.py --check` compares it. Change it in central, not here |
| `gen/exports.py` | Review Gerbers, parts list, placement file, assembly drawing, layer SVG, render |
| `gen/model_geometry.py` | Jack, slider, pot, header, socket and cable shapes from their drawings, clearance and conflict helpers, assembly GLB, CAD receipts |
| `sim/run.py` | ngspice gates of the whole circuit; writes `sim/results.json`. Name gates to run only those |
| `sim/plots.py` | The simulated curves of the architecture page (`--check` compares the circuit) |
| `sim/fit.py` | The BAV99 fit behind `sim/diodes.lib`, with its data sheet points (`--check` compares) |

Run with KiCad 10.0.9, `/usr/bin/python3` (for `pcbnew`), numpy 2.5.3 and trimesh 5.2.6. The simulation needs ngspice 42.

## The LM13700 amplifier cell

`control_half()` and `signal_half()` in `gen/spec.py` are the two halves of a voltage-controlled amplifier. Another module can
copy one or both. `signal_half()` takes one or two bias nets: two put both halves of the chip in parallel, which lowers the noise.
The [cell page](../../doc/src/content/docs/architecture/amplifier-cell.mdx) has the law, the limits and the list of files to take.

## Frame and sides

Front view, millimetres, X right, Y down, origin at the top left corner of the panel. Board files are shifted by
`board_tools.ORIGIN` (100, 100). Jacks, sliders and pots are on the front, every other part is on the rear. A rear part mirrors its local Y
before it turns, as KiCad stores it: `model_geometry.xform()`.

## Simulation

`sim/run.py --check` runs offline and fails when the circuit has changed after the recorded run. The full run downloads the
OPAx197 model from TI and the LM13700 model from a pinned commit of zudo-osc-hole-field, and checks their hashes. TI does not
allow its models to be redistributed, so never commit them here.

- With the TI op amp model everywhere the circuit finds no operating point. The TI model is used for the amplifier under test in
  the phase margin gate, and a simple 10 MHz model everywhere else.
- The LM13700 model is typical and has no spread. Gain spread and input offset from the data sheet are added as sources.
- Nexperia's models could not be fetched. The BAV99 is a fit to the data sheet curves, and the PNP is generic.

## Holds

The jack holes come from the maker's drawing; no real jack has been tried in them. The footprint is a copy of the
central one: change it in [tzdm-central](https://github.com/Takazudo/tzdm-central/tree/main/catalog), not here. Nut, washer, knob, plug and cable bend sizes without a drawing are trial values.
