# The Parthenon, then and now

![The Parthenon, a historical construct](hero.jpg)

**Then and now: 17 rounds of review**

The temple as built in 432 BC and the ruin as 2019 to 2021 photographs show it, as one construct with two periods.
Each part says how it is known: measured from the survey, traced from a plan, by analogy with a surviving part, or
a reconstruction. The held-out check compares the frozen construct with published figures it never saw.

This folder carries what the construct's evidence board reads: the build input (`build/`), the open questions and
the photographs and drawings with their credits (`dossier/`), the reported check (`ground-truth/`) and the reasons
for known fit defects (`defects.md`). The dossier's own texts and the held-out material are not shipped.

```sh
construct build examples/parthenon-then-and-now/scene.json --out out/parthenon
construct board examples/parthenon-then-and-now --out out/parthenon-board.html
construct explain examples/parthenon-then-and-now/scene.json --calibration examples/parthenon-then-and-now/ground-truth/calibration.json
```

The walkthrough: [docs/NEW-IN-1.4.md](../../docs/NEW-IN-1.4.md#then-and-now-with-the-shipped-examples).
Photographs and drawings: Wikimedia Commons, each under its own licence (CC BY-SA, CC0 or public domain), credited
in `dossier/photos/credits.json`.
