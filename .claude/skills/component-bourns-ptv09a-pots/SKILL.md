---
name: component-bourns-ptv09a-pots
description: "Resolve the exact Bourns PTV09A-4025F panel potentiometers: PTV09A-4025F-B103, PTV09A-4025F-B104: identity, order codes, pins, limits, project nets and open checks. Use whenever a Bourns PTV09A potentiometer, its footprint, a substitution or bring-up is relevant."
---

# Bourns PTV09A potentiometer evidence owner

Run `pnpm circuit:check`, read every local JSON record, and cite fact/source IDs with conditions and exact locators. Keep each record aligned with its inventory line and direct-routing fixture. Preserve `SOURCE UNAVAILABLE`, `UNSOURCED` and `NEEDS BENCH`; never replace exact-orderable evidence with memory, family data or same-name vendor data. A datasheet does not qualify procurement, physical fit or the circuit.

## Human component reference

- [rec-ptv09a-4025f-b103](/docs/components/records/ptv09a-4025f-b103/): Bourns PTV09A-4025F-B103 (9 mm potentiometer, rear mount, 25 mm flat shaft (THT))
- [rec-ptv09a-4025f-b104](/docs/components/records/ptv09a-4025f-b104/): Bourns PTV09A-4025F-B104 (9 mm potentiometer, rear mount, 25 mm flat shaft (THT))

See the [component catalog](/docs/components/catalog/) and [cross-component rules](/docs/components/integration/). The generated pages project only records selected in `circuit/publication/selection.json`; these JSON files remain the evidence source.

## Open review points

- The data sheet allows 500 ohm of end resistance; FOLD needs less than about 190 ohm to be silent.
- The pots have no bushing: the jack nuts hold the board.
