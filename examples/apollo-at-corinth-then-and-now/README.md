# The Temple of Apollo at Corinth, then and now

**Then and now: masterpiece, 13 rounds of review**

The archaic temple as built, about 560 to 540 BC, and the ruin as documented from 2007 to 2018, as one construct of
283 parts with two periods. Seven of its columns stand; the rest are lost, and every part says so, with how it is
known. The inside of the cella is disputed, so the construct holds two readings of its west end side by side: a
traditional closed cross-wall, and Andrikou's adyton with side accesses. It was made by GPT-6.1 Sol in 13 masterpiece
rounds.

<p align="center"><img src="blender-then.jpg" width="95%" alt="The Temple of Apollo at Corinth as built, in Blender: the full peristyle of monolithic columns, the pediments and the roof"></p>
<p align="center"><sub>As built, exported for THEN and rendered in Blender with Construct's add-on, finished with its
material map.</sub></p>

## Beside the photographs

<p align="center">
  <img src="dossier/photos/north.jpg" width="49%" alt="The photograph: the standing columns of the Temple of Apollo from the north, the mountain behind">
  <img src="blender-north.jpg" width="49%" alt="The construct at NOW from the same place">
</p>
<p align="center"><sub>Left, from the north, 3 June 2018 (George E. Koronaios, CC0); right, the construct at NOW from the
same place. The seven columns stand where the photograph has them: the architrave blocks over those on
the left, the shaft that has lost its capital, the last column on the right with its capital. The construct's stone is
clean and pale where the real limestone is weathered brown and grey, and the broken foundations are drawn as one even
platform.</sub></p>

<p align="center">
  <img src="dossier/photos/southwest.jpg" width="49%" alt="The photograph: the standing columns from the south-west, under a blue sky">
  <img src="blender-southwest.jpg" width="49%" alt="The construct at NOW from the same place">
</p>
<p align="center"><sub>Left, from the south-west, 10 October 2017 (Berthold Werner, CC BY-SA 3.0); right, the construct at
NOW from the same place. From here too the columns line up: the two standing apart on the left (the second without
its capital) and the corner with its architrave. The construct's ground is flat; in the photograph the foundations
are broken and the site is strewn with blocks.</sub></p>

## In Blender

Exported for each period and finished with Construct's Blender add-on and its material map
([scene.materials.json](scene.materials.json)), rendered in Cycles. The pairs are one camera each, THEN left and NOW
right.

<p align="center">
  <img src="blender-west-then.jpg" width="49%" alt="The temple as built from the west, in Blender: six columns across the front, the pediment and the roof">
  <img src="blender-west-now.jpg" width="49%" alt="The same view today: the columns that still stand, the architrave over the corner ones, the platform under the rest">
</p>
<p align="center">
  <img src="blender-above-then.jpg" width="49%" alt="The temple as built from high over the south-east, in Blender: the tiled roof over the long peristyle of monolithic columns">
  <img src="blender-above-now.jpg" width="49%" alt="The ruin today from the same direction, closer: the columns that still stand at the south-west corner, the architrave on the corner ones, what is left of the platform">
</p>
<p align="center">
  <img src="blender-colonnade-then.jpg" width="49%" alt="Inside the south colonnade as built, in Blender: the monolithic columns on the left, the cella wall on the right, the light at the far end">
  <img src="blender-corner-now.jpg" width="49%" alt="The south-west corner today from below, in Blender: the capitals and the architrave blocks that still stand on them">
</p>
<p align="center"><sub>From the west, then and now; from high over the south-east, then and now (today's ruin from
closer, along the same line of sight); walking the south colonnade as built; the standing corner today from below.</sub></p>

## Try it

```sh
construct build examples/apollo-at-corinth-then-and-now/scene.json --out out/corinth
construct board examples/apollo-at-corinth-then-and-now --out out/corinth-board.html
construct explain examples/apollo-at-corinth-then-and-now/scene.json --calibration examples/apollo-at-corinth-then-and-now/verification/calibration.json
construct export examples/apollo-at-corinth-then-and-now/scene.json --period now --out out/corinth-ruin.glb
```

On the page, **N** steps between as built and the ruin, and **H** between the two readings of the cella. On its
evidence board, switch the hypothesis in the band below the drawing: the parts the adyton brings are lit inside the
cella, drawn over the walls in front of them, and a note says what changed and on what sources. In Hermes, **Open** on
the Constructs page copies it in with its board inputs and no model turn.

## No independent check, and why

Everything that could be compared with the construct had been used to build it: no blind source survives for this
temple. So its comparisons, in `verification/`, are consistency checks, labelled as such and never counted as a
result, and its report and Hermes's **Check** say "No independent check" with that reason.

## What is in this folder

| Path | What it is |
|---|---|
| `scene.json`, `scene.materials.json` | the construct, with its periods, hypotheses and each part's history; its finishes |
| `build/` | the build input the dossier became, and the import report |
| `dossier/open_questions.md` | what the evidence does not settle |
| `dossier/photos/` | the two openly licensed photographs, credited in `credits.json` |
| `verification/` | the consistency checks and their map |
| `defects.md` | why each known fit defect stays |
| `blender-*.jpg` | the renders on this page |

The dossier's own texts and the held-out material are not shipped.

## Credits

Photographs: [The Temple of Apollo (6th century B.C.) in Corinth on 3 June
2018](https://commons.wikimedia.org/wiki/File:The_Temple_of_Apollo_(6th_century_B.C.)_in_Corinth_on_3_June_2018.jpg),
George E. Koronaios, CC0; [Korinth BW 2017-10-10
10-55-28](https://commons.wikimedia.org/wiki/File:Korinth_BW_2017-10-10_10-55-28.jpg), Berthold Werner,
[CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). Both 1600 px Wikimedia thumbnails, otherwise
unchanged. The walkthrough: [what's new in 1.4](../../docs/NEW-IN-1.4.md#the-temple-of-apollo-at-corinth).
