# What's new in 1.4, a walkthrough

1.4 is about **then and now**: a real building or a real place as it was and as it stands, as one construct, every
part saying whether it survives, was lost or was rebuilt, and how it is known. Worlds of real places now stand on
surveyed footprints and measured ground, and the result is checked: against figures the build never saw, and here,
against the photographs. This page goes through what ships, one thing each, from the largest to the smallest: a whole
square in Dresden, two Greek temples, the page that shows what each one stands on, the site that holds them all, and
the check that keeps a construct closed. Then the rest of what changed. The full list is in the
[changelog](../CHANGELOG.md), the rules in [Historical mode](HISTORICAL.md).

In the commands below, `construct` is short for `python3 construct_hologram/cli.py` in a checkout of Construct.

- [What then and now is](#what-then-and-now-is)
- [1. Dresden's Neumarkt: a real square, then and now](#1-dresdens-neumarkt-a-real-square-then-and-now)
- [2. The Parthenon then and now, and Corinth](#2-the-parthenon-then-and-now-and-corinth)
- [3. The Evidence Board](#3-the-evidence-board)
- [4. One site: the construct database](#4-one-site-the-construct-database)
- [5. No gap the outside sees into](#5-no-gap-the-outside-sees-into)
- [Big worlds, whole and quick](#big-worlds-whole-and-quick)
- [Take work anywhere](#take-work-anywhere)
- [In Hermes](#in-hermes)
- [Evidence is acquired by tools](#evidence-is-acquired-by-tools)
- [Smaller changes](#smaller-changes)
- [The constructs that ship](#the-constructs-that-ship)

## What then and now is

A construct can now carry **periods** (THEN, NOW and any dated one between) and each of its parts a **state** in
time: surviving, lost, restored or added later, with a band in metres for what is reconstructed. Where scholars
disagree about what is lost, each reading is a named **hypothesis**, kept side by side and shown one at a time. Every
part still says how it is known, now on a seven-step scale from measured to inferred, and the audit turns that into
a grade for each period (well documented, mostly documented, partly or mostly reconstructed). A grade the scene claims
is checked both ways: claiming too much and claiming too little are both errors.

It is still one construct. It builds, exports and prints like any other, one period at a time, and on its page
**N** steps through the periods: the lost parts sink to their footprints and come back, and the camera stays where
it is. When the research held some figures back, `construct calibrate` measures the finished construct against them,
and the result is reported as it fell.

Each picture on this page is the construct or world as it ships, exported for one period, imported into Blender with
Construct's own add-on and rendered in Cycles with each construct's finished material map. Where a photograph is
beside it, the render is taken from where the photograph was taken.

## 1. Dresden's Neumarkt: a real square, then and now

<p align="center">
  <img src="../examples/worlds/dresden-neumarkt/blender-then-square.jpg" width="49%" alt="The square around 1930, from high over the south-west">
  <img src="../examples/worlds/dresden-neumarkt/blender-now-square.jpg" width="49%" alt="The same square in 2026 from the same place: the rebuilt church and houses, the Hilton on the north side where older houses stood">
</p>
<p align="center"><sub>THEN and NOW from the same place, the world's <code>then-square</code> and <code>now-square</code>
views, in Blender with Construct's add-on. Switch the period and the houses that went or came change; nothing else moves.</sub></p>

[Dresden's Neumarkt](../examples/worlds/dresden-neumarkt/) is the square around the Frauenkirche, made as one world
of 33 constructs: the church, the Johanneum, the Coselpalais, two monuments and a fountain, and the houses on every
side, each built for this world. It has two periods: **THEN**, about 1930 to 1933, and **NOW**, 2026. In between, the
square was destroyed in February 1945; the church was rebuilt from 1994 to 2005 and the houses around it
after. The world shows both ends of that.

**Made by a small model.** Gemini 4 Hydrogen, a small model, built almost all of it: every one of the 33 constructs,
in its own masterpiece rounds, and the world's four rounds, as builder and critic with a fresh critic each round.
Claude Opus 5.5 made the last three of the Frauenkirche's fifteen rounds (the shell and dormer fixes) and small fixes
to four other constructs (a roof seam, a gable, the Johanneum's skylight and cornice, a courtyard gap). The result is
less detailed than the photographs below: plain fronts where they show carving, one even colour for the stone. Where
the world was measured, it is still close.

**Measured, not placed by eye.** A world of a real place now says where each building stands and how that is
known. Here 24 of the footprints are surveyed, read from the Saxon land survey's open cadastre (GeoSN ALKIS); the
ground under the square is its 1 m terrain model (GeoSN DGM1), with the world's origin at the Frauenkirche, so the
square slopes as it does. Every placement carries that provenance (position, orientation, footprint, each with its
certainty, source and band), and the page draws each footprint on the ground: solid where surveyed, dashed where
traced, dotted where placed from photographs.

```json
{"id": "neumarkt-ground", "construct": "constructs/neumarkt-ground/scene.json",
 "provenance": {"tier": "landmark", "position": {"certainty": "verified", "source": "geosn-dgm1", "band_m": 1.0}}}
```

### How close it is to the photographs

The world was made from research, not from one picture. Its record keeps ten dated photographs of the square from
about 1898 to 2024, each credited, each with where it was taken from. Here are four of them beside the world, rendered
from the photograph's own place. Each camera was solved from points picked in the photograph (houses, the church, a
monument or the fountain); the error in each caption is the average distance between those points in the photograph and
in the render, as a share of the picture's width. THEN first:

<p align="center">
  <img src="../examples/worlds/dresden-neumarkt/refs/04-sw-square-c1898.jpg" width="49%" alt="The photograph: the Neumarkt around 1898 from high on its south-west side, the Frauenkirche in the middle, the Luther monument in front of it">
  <img src="../examples/worlds/dresden-neumarkt/blender-1898.jpg" width="49%" alt="The world at THEN from the same place">
</p>
<p align="center"><sub>Left, the Neumarkt around 1898 (photographer not identified, Library of Congress, public domain); right, the world at
THEN from the same place, an upper window on the square's south-west side (error 2.39 % of the width; Neumarkt 14
and the Regimentshaus, the houses at that window, are left out of the render). The church, its dark stone, the open
square in front of it and the houses on both sides line up. The houses on the left come out nearer and larger than in
the photograph, and the church fits less closely than the houses. The world's square is
empty where the photograph has people and carts, and its fronts are plain where the photograph shows carving and shop
signs.</sub></p>

<p align="center">
  <img src="../examples/worlds/dresden-neumarkt/refs/01-west-square-1930.jpg" width="49%" alt="The photograph: the west side of the square in 1930, the Hotel Stadt Berlin's curved front and the Frauenkirche behind it, cars in front">
  <img src="../examples/worlds/dresden-neumarkt/blender-1930.jpg" width="49%" alt="The world at THEN from the same place">
</p>
<p align="center"><sub>Left, the west side of the square in 1930 (A. Frankl, Bundesarchiv B 145 Bild-P019711,
CC BY-SA 3.0 de); right, the world at THEN from the same place (error 1.83 % of the width; the Johanneum, where the
camera stands in the world, is left out of the render). The Hotel Stadt Berlin with its name across the front and the
sign on its roof, the houses beyond it and the church behind line up with the photograph. The world leaves out the cars, the
people and the awnings, and its fronts are plain where the photograph shows carved window surrounds.</sub></p>

And NOW, the square rebuilt:

<p align="center">
  <img src="../examples/worlds/dresden-neumarkt/refs/08-sw-square-2015.jpg" width="49%" alt="The photograph: the rebuilt Frauenkirche in 2015 from the south-west side of the square">
  <img src="../examples/worlds/dresden-neumarkt/blender-2015.jpg" width="49%" alt="The world at NOW from the same place">
</p>
<p align="center"><sub>Left, the Frauenkirche in August 2015 (Fred Romero, CC BY 2.0); right, the world at NOW from the
same place (error 1.35 % of the width; nothing left out). The church, its four corner towers, the Luther monument at
its foot and the rebuilt houses on the left line up with the photograph; the church fits a little less closely than the
houses. The world draws the church in one pale sandstone with dark
bands where the real one is a patchwork of dark salvaged stones and light new ones, and its fronts carry the windows,
cornices and roofs but not the carving.</sub></p>

<p align="center">
  <img src="../examples/worlds/dresden-neumarkt/refs/06-juedenhof-2024.jpg" width="49%" alt="The photograph: the square from the Jüdenhof in January 2024, the Friedensbrunnen in front, the Frauenkirche behind">
  <img src="../examples/worlds/dresden-neumarkt/blender-2024.jpg" width="49%" alt="The world at NOW from the same place">
</p>
<p align="center"><sub>Left, the square from the Jüdenhof in January 2024 (Dguendel, CC BY 4.0); right, the world at NOW
from the same place (error 2.48 % of the width; the Johanneum, where the camera stands in the world, and a street
lamp and a bench just in front of the camera are left out of the render). The Friedensbrunnen, the row of rebuilt
houses on the left and the church behind line up, but the dome sits a little left of the photograph's. The world's church is paler and more even than the real stone, its square has no
paving pattern, and nobody is in it.</sub></p>

**How close is it?** Where it was measured, close: the surveyed footprints and the slope of the ground, with the
heights from the plans and photographs, put the church, the houses and the open square where the photographs have
them, and from each photograph's place the main lines meet. Where it was not, plainer: the fronts have their windows, cornices and roofs but not their carving, shop
signs, weathering or people, and the sandstone and the plaster are each one even colour. Each photograph's camera
was solved from what it shows: points picked on the houses, the church, the Luther monument or the fountain give where
it stood, which way it looked and its lens, within 1.35 to 2.48 % of the picture's width on average.

### The Frauenkirche

<p align="center">
  <img src="../examples/worlds/dresden-neumarkt/blender-frauenkirche-then.jpg" width="49%" alt="The Frauenkirche around 1930, close, in Blender: the dark sandstone of the dome, the lantern, the corner towers and the tall windows">
  <img src="../examples/worlds/dresden-neumarkt/blender-frauenkirche.jpg" width="49%" alt="The rebuilt Frauenkirche today from the same place: the pale new sandstone with dark bands of salvaged stone">
</p>
<p align="center"><sub>The church THEN and NOW from one camera. More stills, from above and at dusk, in the example's
<a href="../examples/worlds/dresden-neumarkt/#in-blender">In Blender</a>.</sub></p>

The church is the world's largest construct: 728 parts, its dome and lantern, the four stair towers, the portals and
the windows, in both periods, from Gurlitt's survey (1900 and 1901), Sponsel's history (1893) and the 1726 and 1735
sections, with the rebuild's engineers for NOW. It ran 15 masterpiece rounds, the last three (the shell and the dormer
fixes) built and judged by Claude Opus 5.5 after Gemini 4 Hydrogen's twelve. Each of the world's houses says the
same of itself: who built it, in how many rounds, what the last critic still asked for.

### Open it in pieces

A world this size (32 constructs and 11,820 parts at THEN) opens as pieces:

```sh
construct build examples/worlds/dresden-neumarkt/world.json --out out/dresden --pieces
python3 -m http.server -d out/dresden/site 8000     # then open http://localhost:8000/
```

`out/dresden/site/` is what a web host serves: 36 files, the largest 1.3 MB. The page draws at once and fills in
nearest the camera first, six pieces at a time; the first picture shows in 1.0 to 1.5 s, where the single page
(`out/dresden/construct.html`, about 205 MB, for offline use) takes 3.4 to 4.0 s. THEN and NOW switch the whole
square, and its views come in pairs, each matched to a photograph of its period (`then-juedenhof`, `now-juedenhof`). On the site it is
[one click away](https://rtmandreyev.github.io/construct/db/worlds/dresden-neumarkt/).

`construct check examples/worlds/dresden-neumarkt/world.json` checks every member in place and the houses that touch
as one shell across its 63 seams (chapter 5). It passes with 35 warnings: overlaps between neighbours, and three places
where a seam between two houses leaves a gap the outside sees into (two openings to the sky behind Neumarkt 7, one
0.66 m gap between two roofs). The first check of the whole world took 37 minutes on the Mac it was made on, nearly
all of it the shell; after that it is cached and takes seconds.

**The check against what it never saw.** Six figures were held back from the build. The world came out at 0 of 6
within band, and that is recorded as it was run. What it showed became
[three rules](HISTORICAL.md#three-rules-adopted-after-dresden-owner-2026-11-13): a source whose own drawings disagree
widens the band; what a drawing does not show is neither claimed nor checked; every check names its endpoints before
the run. They are judged on fresh sites, not on the figures already seen.

The world's four rounds came after the houses' own; the critic's last verdict was "improve", and its record keeps
what it still asked for. It is
in the database under CC BY 4.0 with its members and its credited photographs, and in
[`examples/worlds/dresden-neumarkt/`](../examples/worlds/dresden-neumarkt/).

## 2. The Parthenon then and now, and Corinth

<p align="center">
  <img src="../examples/parthenon-then-and-now/blender-then.jpg" width="49%" alt="The Parthenon as built in 432 BC, in Blender: the whole peristyle, the pediments and the marble roof">
  <img src="../examples/parthenon-then-and-now/blender-now.jpg" width="49%" alt="The Parthenon as it stands today from the same place: the colonnades with their gaps, no roof, the cella walls gone">
</p>
<p align="center"><sub>The same construct at THEN (432 BC) and NOW, from the same place: the second picture is the first
with the parts the scene marks lost taken away.</sub></p>

[The Parthenon](../examples/parthenon-then-and-now/) is a building as it was and as it stands: as built in 432 BC,
and the ruin as photographs of 2019 to 2021 show it, in 596 parts. Its roof is lost, so it is held as two
hypotheses: a continuous pitched roof, and a hypaethral light well after Fergusson. It ran 17 rounds, built by
Gemini 4 Hydrogen and then GPT-6.1 Sol.

<p align="center">
  <img src="../examples/parthenon-then-and-now/dossier/photos/parthenon-ne-2021.jpg" width="49%" alt="The photograph: the Parthenon from the north-east in June 2021, the east front on the left, the north colonnade running away to the right">
  <img src="../examples/parthenon-then-and-now/blender-ne-2021.jpg" width="49%" alt="The construct at NOW from the same place">
</p>
<p align="center"><sub>Left, the Parthenon from the north-east, June 2021 (George E. Koronaios, CC BY-SA 4.0, one of the
photographs in the example's dossier); right, the construct at NOW from the same place. The east front, the north colonnade running away and what is left of the east pediment line
up with the photograph. The marble is one even colour where the real stone is weathered gold with the restorers' new
white blocks in it, and the restoration's scaffold and crane are not part of the construct.</sub></p>

<p align="center">
  <img src="../examples/parthenon-then-and-now/blender-corner-then.jpg" width="49%" alt="The Parthenon's north-east corner as built, in Blender, from below: the corner column, the frieze of triglyphs and metopes, the cornice">
  <img src="../examples/parthenon-then-and-now/blender-corner-now.jpg" width="49%" alt="The same corner today from the same place: the columns and entablature that stand, the sky through the colonnade">
</p>
<p align="center"><sub>One camera, both periods: the north-east corner as built and today. More in the example's
<a href="../examples/parthenon-then-and-now/#in-blender">In Blender</a>.</sub></p>

**1. Build it and look at both periods.**

```sh
construct build examples/parthenon-then-and-now/scene.json --out out/parthenon
```

Open `out/parthenon/construct.html`. It opens as built. **N** moves to the next period, **H** to the next
hypothesis, **E** switches the assembly between the evidence order and the build order, and **P** colours each part
by how it is known. The grade in the corner is the one the audit computed, never the scene's own claim; click it for
its bars. `construct.html?period=now` opens on the ruin.

**2. The check against figures the build never saw.** Before the build, the research step set figures aside: column
heights and diameters, spacings, the architrave, the cella frieze, the curvature, how many columns stand today.
`construct dossier import` holds them out of the build, with a leak check, and `construct calibrate` measures the
frozen construct against them through a map written before the result is seen. The Parthenon came out at **10 of 12
within band**. Counted apart, 7 of the 9 figures the build never saw, and all 3 it had seen. The two outside are said:
the architrave's height (1.35 m in the survey) and the number of peristyle columns standing today (42). Six more are
not mapped to anything the construct builds, so they are listed and not counted.

**3. Read the report.**

```sh
construct explain examples/parthenon-then-and-now/scene.json \
  --calibration examples/parthenon-then-and-now/ground-truth/calibration.json \
  --questions examples/parthenon-then-and-now/dossier/open_questions.md \
  --import-report examples/parthenon-then-and-now/build/import-report.json \
  --defects examples/parthenon-then-and-now/defects.md
```

It says in plain words how sure each period is and why, what survives, the check's result with the blind and
non-blind figures apart, the known fit defects with their reasons, and the open questions.

**4. Export one period.** Every export is one period and one hypothesis, with each part's provenance on it:

```sh
construct export examples/parthenon-then-and-now/scene.json --period now --out out/parthenon-ruin.glb
```

### The Temple of Apollo at Corinth

<p align="center">
  <img src="../examples/apollo-at-corinth-then-and-now/dossier/photos/north.jpg" width="49%" alt="The photograph: the seven standing columns of the Temple of Apollo at Corinth from the north, the mountain behind">
  <img src="../examples/apollo-at-corinth-then-and-now/blender-north.jpg" width="49%" alt="The construct at NOW from the same place">
</p>
<p align="center"><sub>Left, the temple from the north, June 2018 (George E. Koronaios, CC0); right, the construct at NOW
from the same place. The seven columns stand where the photograph has them: the architrave blocks over those on
the left, the shaft that has lost its capital, the last column on the right with its capital. The construct's stone is
clean and pale where the real limestone is weathered brown and grey, and the broken foundations are drawn as one even
platform.</sub></p>

<p align="center">
  <img src="../examples/apollo-at-corinth-then-and-now/blender-west-then.jpg" width="49%" alt="The Temple of Apollo at Corinth as built, from the west, in Blender: six columns across the front, the pediment, the roof">
  <img src="../examples/apollo-at-corinth-then-and-now/blender-west-now.jpg" width="49%" alt="The same view today: the columns that still stand, the architrave over the corner ones, the platform under the rest">
</p>
<p align="center"><sub>From the west, as built and today. More in the example's
<a href="../examples/apollo-at-corinth-then-and-now/#in-blender">In Blender</a>.</sub></p>

[The Temple of Apollo at Corinth](../examples/apollo-at-corinth-then-and-now/) (GPT-6.1 Sol, 13 masterpiece rounds)
is the harder case: seven of its columns stand. As built (about 560 to 540 BC) the inside of its cella is
disputed, so it carries two readings: a traditional closed cross-wall, and Andrikou's adyton with side accesses.

<p align="center"><img src="../examples/apollo-at-corinth-then-and-now/blender-then.jpg" width="95%" alt="The Temple of Apollo at Corinth as built, in Blender: the full peristyle of monolithic columns, the pediments and the roof"></p>

There is no independent check here: what could be compared had been used to build it. The example says so, and its
report says why: its comparisons are consistency checks, labelled as such and never counted as a result.

Each example's folder is a project: copy it and work in the copy (`cp -R examples/parthenon-then-and-now
my-parthenon`). It carries what its evidence board reads: the build input (`build/`), the open questions and the
openly licensed photographs with their credits (`dossier/`), the check as reported (`ground-truth/` or
`verification/`) and the reasons for known defects (`defects.md`). Never the dossier's own texts, the held-out
material or anything copyrighted.

## 3. The Evidence Board

<p align="center"><img src="media/historic/board-parthenon.jpg" width="95%" alt="The Parthenon's evidence board: the temple drawn as a drawing sheet in lines of light, numbered balloons for the sources, dimensions for the figures, a title block with the period, the grade and the line legend, the timeline of stops below"></p>

```sh
construct board examples/parthenon-then-and-now --out out/parthenon-board.html
```

The board is one page of what a construct stands on, drawn as a drawing sheet. The construct is in the middle, and
how each part is known is its line type: continuous for measured or traced, dashed for by analogy, phantom for a
reconstruction, dim for inferred. The figures are dimensions on the drawing, and where the model's span differs
from the documented figure by more than its tolerance, the dimension says both. The sources are numbered balloons:
click one and every part resting on it lights up. Its tabs hold the figures by publication (each publication its own
column, disagreements marked), the photographs, the sources, the open questions and the check, sealed until
`calibrate` has reported. Below the drawing, a timeline of stops: each period, each dated event, each year with
photographs.

<p align="center">
  <img src="media/historic/board-photo.jpg" width="49%" alt="Standing where a photograph was taken: the drawing seen from the photograph's camera, the photograph beside it">
  <img src="media/historic/board-hypothesis.jpg" width="49%" alt="Corinth's board with the adyton hypothesis: the parts the reading brings lit inside the cella">
</p>
<p align="center"><sub>Left, the Parthenon's board standing where a photograph was taken, ready to lay the photograph over
the drawing. Right, Corinth's board with Andrikou's adyton: the parts the reading brings are lit, drawn over the walls
in front of them.</sub></p>

- **Stand where a photograph was taken.** On the Photos tab, each photograph with a viewpoint is a marker in the
  drawing. Click one and the camera takes its place and angle; **Lay it over the drawing** compares the two. The
  board calls it an approximate viewpoint: a photograph's camera comes only from Construct's own record (the view
  the builder compared it with) or a scene view its words name, never a guess.
- **Switch the hypothesis.** The parts the new reading brings are lit, those it takes away stay in the conflict
  colour, and a note says what changed, with the reading's confidence and sources.
- **A world** gets a tag per construct and each construct's own board on a click.

It writes one self-contained page that opens in any WebGL2 browser and fetches nothing. In Hermes it is **Evidence
board** on a construct's project view. [The Evidence Board](BOARD.md)

## 4. One site: the construct database

The published site is now the [construct database](https://rtmandreyev.github.io/construct/): 84 constructs and 5
worlds, each with its record. Who made it and with which model, tier and rounds, the critic's verdict and scores, the
period, a place on Earth, the sources and the licence of every reference photograph. Search with <kbd>/</kbd>,
filter by group, licence, period and model, sort, and switch between the gallery (the featured entries) and
everything. Every entry has its own page with its stills and its live construct one click away; a world's loads in
pieces. Every entry in the database is shipped with such a page, so any of it can be examined live, not only the
gallery's. The gallery's old addresses send you on, and a shared link shows a picture and a line of text. The whole
list, with a still for each featured entry and each entry's licence, is
[database/README.md](../database/README.md).

```sh
python3 scripts/database.py site --out ../database-site     # the database's pages, on your machine
python3 scripts/database.py add path/to/project --author "Your Name" --group "Buildings and places" --model "GPT-6.1 Sol"
python3 scripts/database.py check <id>                       # what the pull request's check runs
```

Entries are under CC BY 4.0 and may be used to train models. Those that cannot be say so: the NetLogo-derived ones,
the Stortorget world (CC BY-SA 4.0, like the photograph it was made to match) and a few proprietary ones, shown on
the site and nothing more. A reference photograph is published only under a licence that allows it, with its credit;
any other stays a cited source. Contributions come as pull requests, each commit signed off.
[The construct database](DATABASE.md)

One of the proprietary ones, the Kagero, a 2077 ground-effect hypercar made from a written brief (Gemini 4 Argon as
builder and critic, 14 rounds, its side windows and dorsal fin edited by Claude), finished in Blender with Construct's
add-on: its scene stays out of the repository, its record and stills are on the site.

<p align="center">
  <img src="media/kagero/blender-hero.jpg" width="49%" alt="The Kagero in Blender at dusk from the front three-quarter: the low carbon nose with its cyan light strips, the bubble canopy, the rear wing">
  <img src="media/kagero/blender-rear.jpg" width="49%" alt="The Kagero from the rear three-quarter at dusk: the red light bar across the tail, the diffuser, the rear wing and the dorsal fin">
</p>
<p align="center">
  <img src="media/kagero/blender-open.jpg" width="49%" alt="The Kagero with its dihedral doors and canopy open, the two seats and the yoke inside">
  <img src="media/kagero/blender-wheel.jpg" width="49%" alt="A front wheel of the Kagero close: the split spokes of the centre-lock wheel and the yellow brake caliper behind them">
</p>
<p align="center"><sub>The Kagero at dusk from the front and the rear, with its doors and canopy open, and a front wheel
close. More in <a href="media/kagero/">docs/media/kagero</a>: the side and the top.</sub></p>

## 5. No gap the outside sees into

<p align="center"><img src="media/historic/shell-before-after.png" width="95%" alt="Four gaps close up, before (top) and after (bottom): a slit beside a VW T1's windscreen post, a gap at a side window's pillar, a gap under the roof's front edge, and a gap between a Land Cruiser's front wing and its tyre, each circled in red, the parts on either side in magenta; below, each gap closed"></p>
<p align="center"><sub>Top, four gaps <code>check</code> found in the gallery's constructs, close up as the critic's packet
shows them, the parts on either side in magenta; bottom, the same places after. From the left: the VW T1 Samba's
windscreen post (8.1 cm), a side window's pillar (2 cm), the roof's front edge (8.2 cm), the Land Cruiser FJ62's front
wing over its tyre (11.9 cm).</sub></p>

`construct check` now looks at every construct from about 240 directions, in each period, and lists each gap the
outside sees into (`shell-leak`): how wide and how high it is, from which directions it shows, the parts on each side
and what shows through. A niche, a porch or a notch is no gap, and a pane of glass closes its window. A real opening
is declared on the part that frames it (`"opening": "door"`, or `window`, `arcade`, `vent`, `hatch`, `court`) and is
listed apart.

```sh
construct check examples/villa-savoye/scene.json
```

ends with a line such as `shell closure (finds gaps from 0.17 m, cell 0.067 m, 4.9 s): closed; 2 through declared
openings`. Before the fix the same line read `7 gaps the outside sees into`. Run on every construct that ships, the
check found real gaps in the gallery's cars, houses and props; each was closed, or its opening declared, and the fixed
scenes are the ones in this release. `check --summary` lists every `shell-leak` for the round to answer, and a reason
in `defects.md` never answers one.

In masterpiece rounds it is a gate: `rounds record` never keeps a version the outside sees into, or one the audit
fails. Every packet carries `around.png`, the solid view from sixteen directions, and, when there are gaps,
`shell.png`, the pictures above. In a world, members that touch, or that share a `building` key, are checked as one
shell across their seam.

A part drawn only as lines that stands clear of every surface (a mast, a wire, a lamp post) warns `no-surface`, and
a pane whose edge stands clear of its body warns `glass-gap`.

## Big worlds, whole and quick

A world's page now draws every part of every construct: no line or triangle cap switches it to an overview. Each
placement is a piece of the page with its own box, and a piece wholly outside the view is not drawn, which changes no
pixel. The page carries its numbers packed, so it is smaller and quicker to read. A construct placed eight times or
more (stalls, lamps, trees) is drawn once for all its copies. `--pieces` writes the folder Dresden opens from (chapter
1), every file under 25 MiB. A world past 2,000,000 solid triangles is still refused, with both ways out in the
message: `--world-detail overview`, or `construct build --whole` and `construct export --whole` for one page or one
file anyway (it may be slow to open on a smaller machine). [Worlds](WORLDS.md#limits)

## Take work anywhere

```sh
construct pack my-world --out my-world.zip      # one pack: every file with its checksum, each member's state, a HANDOFF.md
construct resume my-world.zip --into ~/work     # verified, upgraded if it is older, and paused where it was
construct budget my-world --rounds 6            # a round budget up front
```

A construct or a world, with its rounds, ledger, sources and decisions, goes to another agent, model, host or
workflow and goes on from where it was; a run that was going on resumes paused, never finished. When a run's time runs
out in the middle of a round, `construct rounds stop` closes it with the stop it would have recorded.
[Portable work](PORTABLE.md)

`construct metrics <project> --html` shows a project's time and rounds and, for the hosts you agree to, its tokens
and tool calls on Hermes, Claude Code, Codex and Antigravity, per round, the builder and critic apart. Nothing is read
before you say yes for a host (`construct metrics --usage on --host claude-code`), only usage numbers are read, and
nothing leaves the machine.

## In Hermes

No new tab and no new tool. On the Constructs page, **Shipped constructs to start from** lists the Parthenon and
Corinth with a **Then & Now** mark; **Open** copies one in with everything its board reads, builds it and opens its
project view, with no chat and no model turn. The project view has **As built** and **Today**, **Evidence board**
(made in the background the first time, in the large frame after), **Check** ("10 of 12 within band" for the
Parthenon, "No independent check" with the reason for Corinth) and **Report**. **How it was made**, behind the info
control on every card and tile, shows Construct's own record (mode, rounds, the best round's scores, why it stopped,
time, the engine version, the models by role) and the tokens only for the hosts you agreed may be read. The
**Historical** filter shows every construct with periods.

Or ask in a chat: "show me the then and now of the Parthenon" starts the same example, and "make me a then and now
of …" starts your own ([Historical mode](HISTORICAL.md) has the checklist the agent follows). A world whose page would be
over 32 MB opens on its card in pieces, nearest the camera first, as on the site: Dresden's does. The plugin is
prepared for Hermes Desktop's redesigned shell. [Construct for Hermes](../hosts/hermes/construct/README.md)

## Evidence is acquired by tools

What a construct stands on is now saved by a tool; the agent only points at it, and `check` holds every claim to it.

- **Photographs are researched.** A world, a measured world and a named subject research every photograph, drawing
  and postcard of each building the agent can find, each saved with `construct fetch`, which records its source,
  date and licence. Each construct lists its faces (front, rear, left, right, roof, court) with the picture that
  shows each, or `"inferred"`; `check` warns `face-inferred` for each guessed face, so a guessed front is never
  judged as researched. Licences are enforced only on what is published: the database, a public pack and the
  examples.
- **`construct fetch <url> … --into <project>`** saves an image (only a real JPEG, PNG, GIF or WebP) in
  `dossier/photos/`, and a page as a small text snapshot headed by its URL, the time and the sha256 of the response,
  and writes each credit entry itself. `check` warns `credit-unfetched` for an entry the tool did not write and
  `credit-altered` for a file changed since.
- **Quoted facts.** A verified fact carries `quote`, the exact sentence or table row of its source; `check` warns
  when the quote is not in the saved snapshot (`quote-missing`) or the number is not in the quote
  (`number-not-in-quote`). [Quoted facts](PROVENANCE.md#facts-not-only-parts)
- **Traced outlines name their trace.** `construct trace-photo` reads an outline from a photo on a clean background,
  deterministic and recorded; a traced part names its trace, and `check` warns `traced-no-trace` and
  `trace-unbacked` otherwise.
- **What a design rests on.** A part of an original design may say what each choice rests on: a **measured** fact, a
  sourced **principle**, or the design's own **decision**. [New things from real ones](for/invent-from-what-exists.md#say-what-each-part-rests-on)

## Smaller changes

- **A lens per view.** A view may carry `fov`, its field of view in degrees; stills, boards, films and Hermes use it
  (`construct world view --eye --target --fov`).
- **Short commands.** "make me a construct of …", "make me a world of …", "make me a measured world of …" and "then
  and now: …" start the flagship workflow; in Hermes, `/construct make|world|measured|then-and-now <it>`.
- **The flagship path by default.** A historical construct or a world of a real place is planned with its honest cost
  (2 to 4 hours of active work for a construct to this standard), in masterpiece rounds; **fast** is offered as a
  stated draft.
- **A second critic, when asked for.** `rounds start --confirm-family` holds an all-3 verdict until a critic of
  another model family agrees.
- **Long runs keep at most three rounds' renders.** The rest are drawn again on request
  (`construct review checkpoints/round-NN/scene.json --out <folder>`); `construct compact` does the same to an older
  run.
- **Copies almost free.** A construct may hold 8,192 copies (was 1,024) and 64,000 triangles (was 48,000).

## The constructs that ship

The plugin ships 26 constructs (24 in 1.3): new are the two then-and-nows, the Parthenon and the Temple of Apollo at
Corinth, each with what its evidence board reads. Seven worlds ship: the six of 1.3 and Dresden's Neumarkt, which
**Open** on the Worlds tab copies in like the others, and its card opens it in pieces, nearest the camera first: a
world whose page would be over 32 MB is built in pieces in Hermes too, and the card loads them one file at a time. Every construct that ships
was checked for gaps the outside sees into, and those the check found were closed or declared.
More in [Historical mode](HISTORICAL.md), [The Evidence Board](BOARD.md) and [The construct database](DATABASE.md).
