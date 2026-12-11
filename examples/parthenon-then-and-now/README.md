# The Parthenon, then and now

**Then and now: 17 rounds of review**

The temple on the Acropolis as built in 432 BC and the ruin as photographs of 2019 to 2021 show it, as one construct
of 596 parts with two periods. Every part says how it stands in time (surviving, lost, restored) and how it is known:
measured from the survey, traced from a plan, by analogy with a surviving part, or reconstructed. The lost roof is held
as two readings side by side. It ran 17 rounds of review, built by Gemini 4 Hydrogen and then GPT-6.1 Sol, and a check
against figures the build never saw came out at 10 of 12 within band.

<p align="center">
  <img src="blender-then.jpg" width="49%" alt="The Parthenon as built in 432 BC, in Blender: the whole peristyle, the pediments and the marble roof">
  <img src="blender-now.jpg" width="49%" alt="The Parthenon as it stands today, from the same place: the colonnades with their gaps, no roof">
</p>
<p align="center"><sub>THEN and NOW from the same place: the construct exported for each period and rendered in Blender
with Construct's add-on, finished with its material map. Nothing moved between the two; the second picture is the
first without the parts the scene marks lost.</sub></p>

## Beside the photographs

<p align="center">
  <img src="dossier/photos/parthenon-ne-2021.jpg" width="49%" alt="The photograph: the Parthenon from the north-east in June 2021, the east front on the left, the north colonnade running away to the right">
  <img src="blender-ne-2021.jpg" width="49%" alt="The construct at NOW from the same place">
</p>
<p align="center"><sub>Left, from the north-east, 21 June 2021 (George E. Koronaios, CC BY-SA 4.0); right, the construct at
NOW from the same place. The east front, the north colonnade running away and what is left of the east pediment line
up with the photograph. The marble is one even colour where the real stone is weathered gold with the restorers' new
white blocks in it, and the restoration's scaffold and crane are not part of the construct.</sub></p>

## In Blender

The construct exported once for each period and finished with Construct's Blender add-on and its material map
([scene.materials.json](scene.materials.json)), rendered in Cycles. Each pair is one camera: THEN on the left, NOW on
the right, so what was lost is what changes.

<p align="center">
  <img src="blender-corner-then.jpg" width="49%" alt="The north-east corner as built, in Blender: the corner column under the entablature, the triglyphs and metopes of the frieze, the cornice and the edge of the pediment">
  <img src="blender-corner-now.jpg" width="49%" alt="The same corner today from the same place: the corner columns and the entablature still standing, the sky through the colonnade where the cella stood">
</p>
<p align="center">
  <img src="blender-above-then.jpg" width="49%" alt="The Parthenon from high over the south-east as built, in Blender: the marble roof, the two pediments and the peristyle">
  <img src="blender-above-now.jpg" width="49%" alt="The same view today: no roof, the peristyle with its gaps, what is left of the cella walls inside">
</p>
<p align="center">
  <img src="blender-west-then.jpg" width="49%" alt="The west front as built, low from the west, in Blender: eight columns under the frieze, the pediment with its figures and the acroteria">
  <img src="blender-west-now.jpg" width="49%" alt="The same west front today from the same place: the columns and the entablature still standing, what is left of the pediment">
</p>
<p align="center">
  <img src="blender-south-then.jpg" width="49%" alt="The south flank as built, in an even overcast light, in Blender: seventeen columns under the frieze and the marble roof">
  <img src="blender-south-now.jpg" width="49%" alt="The south flank today from the same place: the entablature gone along the middle, the restored columns in new white marble, no roof">
</p>
<p align="center"><sub>The north-east corner from below, then and now; from high over the south-east, then and now, with
the continuous pitched roof (the default reading) on the temple as built; the west front from low in front of it, and
the long south flank under an overcast sky, each then and now.</sub></p>

## Try it

```sh
construct build examples/parthenon-then-and-now/scene.json --out out/parthenon
construct board examples/parthenon-then-and-now --out out/parthenon-board.html
construct explain examples/parthenon-then-and-now/scene.json --calibration examples/parthenon-then-and-now/ground-truth/calibration.json
construct export examples/parthenon-then-and-now/scene.json --period now --out out/parthenon-ruin.glb
```

On the page, **N** steps through the periods (the lost parts sink to their footprints and come back), **H** through
the readings of the roof, **E** switches the assembly between the evidence order and the build order, and **P**
colours each part by how it is known. `construct.html?period=now` opens on the ruin. In Hermes it is on the Constructs
page under **Shipped constructs to start from**, marked Then & Now: **Open** copies it in with its board inputs and no
model turn.

## The roof: two readings

What covered the cella is lost. The construct carries both readings as hypotheses, one shown at a time: a continuous
pitched roof (the default), and a hypaethral light well after Fergusson. On the evidence board, switch the hypothesis
and the parts the reading brings light up.

## The check against what it never saw

Before the build, the research set figures aside: column heights and diameters, spacings, the architrave, the cella
frieze, the curvature of the stylobate, how many columns stand today. `construct dossier import` held them out of the
build, and `construct calibrate` measured the frozen construct against them through a map written before the result
was seen (`ground-truth/calibration.json`):

| | checked | within band |
|---|---|---|
| figures the build never saw | 9 | 7 |
| figures it had seen (labelled, counted apart) | 3 | 3 |
| all | 12 | 10 |

The two outside are the architrave's height (1.35 m in the survey) and the number of peristyle columns standing
today (42). Six more (the upper column diameter, the orthostate height, the two curvatures, the columns' inward lean
and the entasis) are not mapped to anything the construct builds, so they are listed and never counted.

## What is in this folder

| Path | What it is |
|---|---|
| `scene.json`, `scene.materials.json` | the construct, with its periods, hypotheses and each part's history; its finishes |
| `build/` | the build input the dossier became: facts and sources as graded on import, and the import report |
| `dossier/open_questions.md` | what the evidence does not settle |
| `dossier/photos/` | the openly licensed photographs and drawings, each credited in `credits.json` |
| `ground-truth/` | the check as `calibrate` reported it, and its map |
| `defects.md` | why each known fit defect stays |
| `blender-*.jpg` | the renders on this page |

Not shipped: the dossier's own texts and publications, the raw held-out material and anything copyrighted.

## Credits

Photographs and drawings: Wikimedia Commons, each under its own licence (CC BY-SA, CC0 or public domain), credited in
`dossier/photos/credits.json`. The photograph above: [The East Facade and the North Side of the Parthenon on June 21,
2021](https://commons.wikimedia.org/wiki/File:The_East_Facade_and_the_North_Side_of_the_Parthenon_on_June_21,_2021.jpg),
George E. Koronaios, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), resized to 1600 px. The walkthrough: [what's new in 1.4](../../docs/NEW-IN-1.4.md#2-the-parthenon-then-and-now-and-corinth).
