# tzdm-fold-3u

Voltage-controlled wavefolder for Eurorack 3U, 6HP. J1 is IN, J2 FOLD CV, J3 BIAS CV and J4 OUT. RV1 is the FOLD slider, RV2 CV depth, RV3 BIAS and RV4 the LEVEL slider; the lamps in the levers are driven by U5; RV5 DRIVE and RV6 OFFSET are trimmers on the rear. The power header is shrouded. Digital work on physical hold.

- `cad/layout.py` is the only source of the board and panel geometry, including every track and via. After a change, run `/usr/bin/python3 cad/build.py` (KiCad 10.0.9, trimesh), `python3 cad/width_study.py` and `/usr/bin/python3 test/stray.py` (ngspice 42), then commit every file they write. `cad/build.py --renders DIR` also writes pictures to look at.
- `cad/panel.py` holds the names on the panel and the signal path of its lines. Positions come from `layout.py`, the look from `hardware/shared/panel/`.
- The schematics and `cad/tzdm-fold-3u.kicad_pro` come from `hardware/shared/gen/`.
- `cad/fab/` holds Gerbers, drill files, the parts list and the placement file for review only. `cad/assembly/` holds the 3D model.
- `test/check.sh` (needs KiCad) covers the rebuild, design rules, nets and copper isolation, and checks that the phase margin record belongs to the present tracks. `test/offline.sh` (Python standard library) covers the mechanical fit and the placement limits. Both include failing mutations. `python3 test/fit.py --report` prints every value.

## Rules for the layout

- `DRV_SIG` and `DRV_OFS` carry only about 30 mV. Their resistors stand at the LM13700, and the tracks stay short and at least 5 mm away from the output.
- `DRV_I` goes straight to the drive amplifier, U1.
- The folding stages stand next to each other in their order. Their diodes stand together, away from the regulator, the fuses and the header, so that they share one temperature.
- The trimmers stay clear of the power cable.

See the [board page](../../doc/src/content/docs/project/tzdm-fold-3u/index.mdx) for results and holds, and [shared hardware](../shared/README.md) for the board tools.
