# Drawing craft: what makes a construct read

A clean audit says a construct stands up; it does not say it reads. The strongest constructs
made with this skill were not the ones with the most code or the most effort. They were drawn
with a few habits that every model can follow. Measured on the same skill, the same prompts and
the same time, the strongest runs against the rest:

| | strongest runs | the rest |
|---|---|---|
| distinct line weights | 8–19 | 0 (the defaults) |
| parts with a dark, depth-writing fill | 9–128 | 0–7 |
| identity parts | 22–125 | 10–29 |
| independent critic | every round, each answered by a refine pass | some runs never |

Five rules follow, in the words of the scripts that drew them. Read them with the examples that
ship with this skill (its `assets/examples/` folder): `leica-m3.json`, `open-reel.json`,
`sea-cliff.json`, `juggernaut-et7.json`, `porsche-911-964.json` and `sagrada-familia.json`.

## 1. A line-weight hierarchy

Three weights, and the eye reads the object in that order:

| layer | `look.weight` | also |
|---|---|---|
| identity: the lines that name it | 1.1–1.5 (a signature line up to 2.6) | `glow` 0.3–0.7 |
| structure: the form | 0.8–0.9 | |
| detail: seams, lenses, slats | 0.55–0.65 | `alpha` 0.25–0.6: faded |

```python
curve('side-window-frame', window, 'identity', 'x', look={'weight': 1.5})
curve('door-seam', seam, 'detail', 'x', look={'weight': .8})
curve('rear-demister-' + str(k), [[-w, y, z], [0, y + .008, z], [w, y, z]], look={'alpha': .25, 'weight': .4})
curve('rear-lightbar', bar, 'identity', look={'weight': 2.6})
```

Without weights every line is the same line, and nothing is first.

## 2. A dark fill under a faint contour; feature lines on top

Every visible main surface (a body, a roof, a hood, a bumper, a glasshouse, a tower's mass)
keeps a **faint contour wire** over its dark, depth-writing fill: `look` weight about 0.4–0.5,
alpha about 0.5–0.6. That fine wire following the surface is what makes it read as sculpted;
without it the surface is a flat dark shape and the construct looks like a cardboard mockup.
Then draw the feature lines yourself, heavier: roof rails, lower edges, bumper faces, window
frames.

```python
# The cabin keeps its faint surface wire over a depth-writing shell; its contours are authored on top.
by['glasshouse']['look'] = {'fill': 'dark', 'weight': .45, 'alpha': .55}
for sg in [-1, 1]:
    cv('roof-rail-' + str(sg), rail(sg), 'identity', look={'weight': 1.2})
by['front-bumper']['look'] = {'fill': 'dark', 'weight': .45, 'alpha': .55}
cv('front-lower-edge', lower_edge, 'identity', look={'weight': 1.1})
```

Hide only true construction scaffolding: helper volumes, guides, a section stack that is not a
surface. `line: "none"` is for occluders and backings (a dark panel behind a grille, a plate
that hides the far side), never for a visible main surface; `check` warns `bare-surface` when
one is. A critic that calls a surface's faint contour "construction lines" is wrong: it is the
surface.

The dark fill also hides what is behind it, so the far side stops showing through.

```python
# Main masses recede; foreground architecture and silhouettes dominate.
for x in parts:
    if x['role'] == 'mass':
        x['look'] = {'fill': 'dark', 'alpha': .42, 'glow': .08, 'weight': .65}
```

## 3. Sub-volumes per feature, each conforming to its neighbours

Not one body: a volume for each feature, shaped to the ones it meets. Wings that rise above the
bonnet and seat the lamps; a bowl behind each lamp; arches that follow the tyre, with the
body's sections lowered around them.

```python
# Smooth, substantial front wings seat the lenses and sit higher than the bonnet.
add('front-fender-' + str(sg), 'mass', {'type': 'loft', 'sections': secs, 'round': 1}, [sg * .615, 0, 0], 2,
    look={'fill': 'dark', 'weight': .65, 'alpha': .75})
# Complete lamp bowls behind the lens.
add('headlamp-bowl-' + str(sg), 'mass', {'type': 'sphere', 'radii': [.157, .165, .16]}, [sg * .62, .735, 1.83], 2,
    look={'fill': 'dark', 'weight': .5, 'alpha': .7})
# Conform the lower body's arches to the tyres without deleting structure through the car.
for s in body_sections:
    if abs(s[0] - zc) < R * 1.10:
        s[2] = max(.205, R + math.sqrt((R * 1.10) ** 2 - (s[0] - zc) ** 2))
```

A building works the same way: a foot under each tower, a deck under each lantern, the gables
standing on the walls.

## 4. Density where identity lives, and detail everywhere

Two looks, and a construct needs both:
- **at hero scale, one clear object:** the silhouette and the identity features read first;
- **up close (4×), every region still has something true to find:** seams, panel lines,
  louvres, fixings, tracery, coursing. A bare face or an empty corner is unfinished work.

Spend parts on what names the subject, three to five times more than on the rest: lamp rims
and lenses, louvres and slats, window rows, spires, tracery. Keep the masses simple in shape,
not empty: they carry their faint contour and their true seams. Clutter is detail that is not
true to the subject or that drowns the silhouette; it is not detail as such.

```python
for r in [.132, .146]:          # two concentric rims on each round lamp
    curve('lamp-rim-' + suffix + '-' + str(r), rim(r), 'identity', look={'weight': 1.2})
for dy in [-.07, 0, .07]:       # and the refractor lines inside, faint
    curve('lens-' + suffix + '-' + str(dy), lens(dy), stage=4, look={'alpha': .35, 'weight': .5})
for k in range(12):             # twelve slats on the engine-lid grille
    curve('grille-slat-' + str(k), slat(k), 'detail', stage=4, look={'weight': .75})
```

## 5. Checkpoint, critic, then a refine pass that answers the defects in order

Every round: save a checkpoint of the scene, run the independent critic
(`python3 ${HERMES_SKILL_DIR}/scripts/cli.py critique scene.json --reference side=photo.jpg ...`), then write a refine
pass that takes the ranked defects one by one, most severe first, and says which one each change
answers. Re-measure positions from the photos rather than nudging by eye.

```python
"""Second geometry pass responding to independent critic's ranked defects."""
d = json.loads(Path('checkpoints/round-01/scene.json').read_text())
# Re-seat headlights at measured wing-end height.
for p in parts:
    if p['id'].startswith('headlamp-'):
        p['at'][1] -= .057; p['at'][2] += .055
# Spatial 12-point star: three interlocking axes, no flat gear-like rosette.
...
d['authoring']['review_rounds'] = 2
```

Keep each round's reasoning in the comments: the next round, and the next reader, can see what
was answered. A changed scene makes the critic's record stale; critique the version you deliver.

## 6. Figures and ruins

Three weaknesses a second critic sees where the first one passes them (the Parthenon, round 13):
- **Figure sculpture from profiles, not stacked primitives.** A statue, a pediment group or an acroterion
  built from cylinders and spheres reads as a toy. Trace its outline and section from photographs or
  drawings (`trace-image`, `loft-from-traces`), front and side, and loft or revolve that profile; keep
  the faces few and the contour true.
- **A ruin's interior is not an empty grid.** Where the walls are gone, show what is there: rubble,
  fallen drums lying where they fell, exposed foundations and cuttings, the floor's broken edge.
  Each from the evidence (a photograph, a plan); a ruin left as clean slabs reads as unfinished.
- **Views never crop the building.** Every named view frames the whole subject (or the one feature it
  is named for) with a margin; check every view's still, not only the hero.

## 7. Architecture

What Prague's full-detail buildings taught (the solid view shows all of it; the light forgives it):
- **Survey and GIS geometry is reference.** A city's roof planes, a cadastral footprint, a scanned outline are
  evidence: keep them as parts marked `"reference": true` (drawn faint, left out of the solid view and exports once
  your modelled parts cover them), and model the building's own walls and roofs on them. Never leave a surveyed
  plane standing as a second skin a metre outside the modelled wall (`source-skin`).
- **Close every gable.** A pitched roof of two sheets leaves its ends open: under it, the solid view sees the sky
  (`open-roof`). Close each end with a gable wall (an `extrude` of the triangle under the roof), or make the roof
  one extruded prism.
- **A symmetric facade is built from its axis.** Set the openings from the middle of what holds them, or under the
  apex of a gable or arch, and keep a traced gable outline symmetric when the building is (`off-centre-opening`,
  `lopsided-gable`). Draw one half and `mirror` it where you can.
- **A repeat steps from its first copy.** `at` is the first window, not the middle of the row: three lancets centred
  on a gable start at -(count - 1) / 2 x step, or say `"anchor": "centre"` (`repeat-anchor` names the slip and gives
  the corrected `at`).
- **Name a part for what it is.** The solid view takes a part whose id says window, glass or canopy for glass: a
  wall or a frame named so is drawn see-through (`see-through-by-name`). Mullions, lintels, reveals and facades are
  never glass by name; a finish-map rule naming a part wins over its name.
- **What stands in the air is a solid.** Masts, wires, lamp posts, bollards, benches, gate bars and posts drawn
  as lines (`paths`, a `curve`) vanish from the solid view, exports and prints, whatever their role: make them a
  tube, a lathe or a box at their real size (`no-surface` names each one clear of every surface, and holds a
  quality stop and a world's placement like every solid-view warning). Lines lying on a surface (seams,
  rustication, trim, glazing bars, cobble courses) stay lines.
- **A mark lies on what it marks.** A seam, a crease, wood grain, an arris or a body line set off its surface is
  flagged by the same warning: it is not an object, so do not give it a solid. Move it onto the surface (the
  warning names the nearest surface and how far off it stands), or move the surface to it where the line is the
  truer drawing (a cheek's real edge). The tracks, fronts and axes `python3 ${HERMES_SKILL_DIR}/scripts/cli.py netlogo` draws from a recording are
  marked `data_line` under its data lock and owe no surface; the mark excuses nothing in a hand-built scene.
- **Close the shell.** Walls, roofs and cornices that should meet, meet: a slot between two of them shows the
  inside (galleries, a stair, the void under a roof) to anyone walking round, while the front, side and back views
  look at the corners edge-on, so a critic may not see it (the Frauenkirche's stair-tower slits, 4 Dec 2026). `check`
  looks from all round (about two hundred and forty directions, every period) and lists each gap the outside sees into
  (`shell-leak`: how wide and how long, measured at its mouth, how high, from which yaws, the parts on each side, what
  shows through it); its first line says the narrowest gap it can find (two and a half cells of its lattice). Close
  it: carry the wall, roof or cornice on, add the pier, reveal, spandrel or closing slab that fills it, or put glass in
  it. A real opening (a door, a window, an arcade, a vent, an open hatch) is declared on the part that frames it,
  `"opening": "door"`; a part on a joint and a facade's own openings are declared already. A declaration excuses
  only what it frames: the sight lines through the part's box (or through the box round declared parts that touch,
  two jambs under a head), or a gap with a declared part at its own mouth. A slit at the corner of a declared lattice,
  an open storey above it or a roof clear of the walls beside it is a leak of its own (the Kyoto machiya test, 6 Dec
  2026). A declared part that is a solid box frames nothing: build the frame round the opening. An open `tube`
  declares its own open ends for what comes in through them into it (a worm's tube, a jet's core), when they are
  wide enough to look through; an open lathe, cylinder or cone does not (it is a tyre or a rim as often as a pipe):
  declare its mouth with `"opening": "vent"`. Air open to the sky that the outside looks down into is listed apart (`shell-court`: a court, or a
  roof missing): roof it, or, for a real court (a light well, a roof terrace, a trench between a nave and its
  gables), declare `"opening": "court"` on its floor or the walls round it; sight lines from above then pass, a slit
  in its walls does not. A `terrain` or `globe` shape is a surface like any other when it bounds a body (the Samba's
  roof panels); it is the site only when it lies under everything and spans it. Eye height is measured from the
  ground (y 0 when foundations go below it). A reason in `defects.md` does not answer a gap or a court, and a round
  is not kept while one is open. A world checks across the seams of a building built in pieces (placements whose
  boxes touch, or that share `"building"`); a gap between one member's own parts is that member's.
- **Answer every solid-view warning** by fixing it, or by one line in `defects.md`: `- <part id> (<code>):
  <reason>`. A quality stop and a world's placement wait for them. `--accept-open-warnings` is the owner's
  override, in their words: never use it on your own.
- **Pipes and ridges with corners stay straight between them.** List each point where a tube turns sharply in
  `corners` (its index in the path: `"corners": [2]` for a 3-point ridge); the tube is smoothed only between them.
  Points spaced unevenly round a bend still swing past them (`curve-bulge`): add points, mark the corner, or
  `"smooth": false`.
  A scene built on a 1.4.0.dev engine (16 Nov to 1 Dec 2026) had every turn over 45 degrees kept as a corner by the
  engine: `python3 ${HERMES_SKILL_DIR}/scripts/cli.py migrate-corners scene.json --force` writes those corners in, so it is drawn as it was built
  (a 1.3 scene needs nothing: 1.3 smoothed as 1.4 does).

## What does not help

- More code. The strongest generators were 160–420 lines; the rest were longer.
- One body with everything on it. Sub-volumes read; one skin reads as a blob.
- Every line at the default weight, every wire showing.
- Main surfaces with no contour at all (`line: "none"`): a dark cardboard mockup.
- Bare faces and empty corners left for "later": up close they are the unfinished work.
- Calling a construct finished because the audit passes. A clean audit is not a good picture.
