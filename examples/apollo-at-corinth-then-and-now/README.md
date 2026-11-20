# The Temple of Apollo at Corinth, then and now

![The Temple of Apollo at Corinth, a historical construct](hero.jpg)

**Then and now: masterpiece, 13 rounds of review**

The archaic temple as built, c. 560 to 540 BC, and the ruin as documented from 2007 to 2018, as one construct with
two periods and two readings of the cella's west end: a traditional closed cross-wall, and Andrikou's adyton with
side accesses. Switch the hypothesis on its evidence board to see which parts change. It has no independent check:
no blind source survives for it, so its comparisons (in `verification/`) are consistency checks, as its import
report says.

This folder carries what the construct's evidence board reads: the build input (`build/`), the open questions and
the photographs with their credits (`dossier/`), the reported check (`verification/`) and the reasons for known
fit defects (`defects.md`). The dossier's own texts and the held-out material are not shipped.

```sh
construct build examples/apollo-at-corinth-then-and-now/scene.json --out out/corinth
construct board examples/apollo-at-corinth-then-and-now --out out/corinth-board.html
construct explain examples/apollo-at-corinth-then-and-now/scene.json --calibration examples/apollo-at-corinth-then-and-now/verification/calibration.json
```

The walkthrough: [docs/NEW-IN-1.4.md](../../docs/NEW-IN-1.4.md#then-and-now-with-the-shipped-examples).
Photographs: Wikimedia Commons, each under its own licence (CC BY-SA or CC0), credited in
`dossier/photos/credits.json`.
