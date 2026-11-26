# The evidence board

One page that shows what a construct, a world or a historical dossier stands on, drawn as a drawing sheet: the
construct in the middle, annotations on it, a title block in the corner and notes beside it.

```sh
construct board <project folder | scene.json | world.json> [--out board.html] [--no-images] [--no-shrink]
construct board <project folder> --remove-images        # ask the user first
```

It writes one self-contained page (default `board.html` in the project folder) that opens in any WebGL2 browser
and fetches nothing. A project folder may hold its construct as `scene.json` or as its one `constructs/<name>/`;
the dossier, build input, calibration and metrics are read from the project folder (the scene's folder, or one or two
above it). On every host with a shell it is this command; the MCP server's hosts run it the same way; in
Hermes it is `construct_inspect` with `board=true` (shown in the chat like a build; no new tool) and
`construct_command(argv=["board", <project>, "--remove-images"])`.

## What it shows

- **The drawing** is the construct's own glTF export (gzipped onto the page), every part with its node extras. Its
  line type says how the part is known: continuous for measured (bright) or traced, dashed for by analogy, phantom
  (long dash, two dots) for a reconstruction (a competing hypothesis's part, or one inferred only from a scholar's
  reconstruction), dim for inferred, dotted for decoration. Hover a part for its certainty per axis, its state in
  time and band, and its sources; click it for what sizes it (its basis facts), what a design's part was designed from (a
  measured fact, a sourced principle, a decision) and what it rests on.
- **Lettered balloons** are what the figures are about (A Platform, B Columns, C Walls and rooms, D Entablature,
  E Roof: a fact's `about`, else the first of these its key names), each on the largest part of that group;
  **numbered balloons** (on the Sources tab, or where there are no groups) are the sources, each on the largest part
  resting on it. A leader always ends on its part (a point of the part itself), and a balloon whose part is out of
  view or under the title block is left off; balloons never sit on one another or on a dimension's text. Click a
  source: **the source lens** lights every part that rests on it.
- **Facts drawn as dimensions**: a length fact is drawn where the model has its span: the whole construct's length,
  width or height outside the drawing, a part's span beside the part, or exactly the parts and axis the calibration
  map (`ground-truth/map.json`) names for that quantity. Where the model's span differs from the documented figure
  by more than its tolerance (at least 3 cm), the dimension says both ("4.28 m documented, model 4.24"). At first
  the overall spans are drawn (the whole construct's, a part spanning most of it, the map's), at most four and one
  per quantity (the reading the model matches best), outside the drawing with extension lines to the part; a
  part's own span appears when its figure is chosen. The text runs along its line; a steep line's stands level
  beside it.
- **The title block**: what it is, the period shown (then and now as buttons), the evidence measure for that period, the counts of parts by line
  type, the hypothesis switch, the line legend, the **revision table** (the authoring rounds, and the build time
  from `metrics.json`), the evidence counts and the pictures on disk.
- **Notes**: Figures (by part, lettered as on the drawing, each with "N figures, M disputed, K not settled"; in
  each, every fact with each publication in its own column, disagreements marked with how far apart they are,
  bounds, reconstructions, secondhand and rounded figures marked; dates apart), Photos, Plans, Open data (what each licence
  lets you do: trace, print or exhibit, use commercially, share-alike), Sources, Questions, Check, Parts, Revisions,
  References.

**The timeline** under a historical construct or world is a row of discrete stops, never a continuous slider: the
scene has states only at its periods, and the board does not invent one between them. The stops are each period
(as built, any dated period, today), each dated event (when it was built, a dated figure: a removal, a restoration),
showing the state the scene has for that date and saying so, and each year with photographs, which shows the state
they show and stands the camera where the first of them was taken. Click a stop, or move along them with the left and
right arrow keys; the selected one is marked and a line under the row says what is shown.

**A historical dossier** adds the photographs placed where they were taken: their viewpoint words ("from the NW
corner", "looking SE", "west facade", "plan (top)", "interior") put a camera glyph on the drawing in the period the
photograph shows (the latest period begun by its date; never one before photography). A photograph gets a camera
only from Construct's own record or the scene's own views, never a guess: the view the builder compared it with in
the rounds (`references` in the run's state: `now-west=…/parthenon-west.jpg`), else a scene view its viewpoint
words name (a compass direction in the view's id or label), else, for a plan, a view looking down. The camera is that
view fitted as the construct page fits it, its field of view the photograph's own lens where the JPEG records a 35 mm
equivalent focal length. A photograph with no camera has no marker and leaves the view where it is. Markers stand on
the ground just outside the construct, toward where each photograph was taken (its direction is recorded, its
distance is not); they show with the Photos tab, or when switched on in the title block. Click a marker, a
photograph or a photograph's stop to stand there: the drawing shows that period, the camera takes the photograph's
angle, and the photograph is one click from being laid over the drawing, at the same scale. The board labels it an
approximate viewpoint: no dossier yet records image points to fit a camera to. In a world, compass words read x as
east and z as south, as worlds are laid out. **The check** is sealed until `calibrate` reports: before, the board says only how many figures are held out
(from `build/import-report.json`); after, it shows what calibrate wrote (each `calibration*.json`, one per
hypothesis say), each figure with its band, inside or outside, blind or not.

**A world** gets a tag per construct (a construct placed 41 times has one tag), lines by what each construct rests
on (records and pictures, pictures only, the request only), by its evidence grade or by certainty, the world's own
sources with their licences (click one to light the placements resting on it), the photograph the world was built
from (`reference.jpg` beside it), and each construct's own board on a click: its grade, where it stands and how
that is known, its sources, facts and rounds. A world with periods has a drawing for each.

**A dossier without a construct yet** shows the notes and an empty sheet that says so.

## What it reads, and what it never opens

Only Construct's own outputs: the scene or world (sources, facts, parts, periods, hypotheses, authoring rounds),
its glTF export, the dossier's build input (`build/facts.json`, `build/sources.json`, `build/import-report.json`),
the dossier's sources (`dossier/sources.json`; one the build input left out is listed as such),
`dossier/photos/credits.json` and the pictures it lists, `dossier/open_questions.md`, `dossier/plans.json` and
`dossier/open_data.json` when the research step wrote them, `calibration.json` (`ground-truth/` or
`verification/`), `ground-truth/map.json` and `metrics.json`. It never opens `heldout/` or
`dossier/ground_truth.json`; a dossier with a ground truth shows its figures only once `construct dossier import`
has split them from the held-out check.

**Plain words come from the research step**, never written by hand into the board:

- a fact's `label`: what is measured in plain words, the same for every publication of it ("Stylobate length"), and
  `about`: the part or group it is about ("platform"); both pass through `dossier import` into the scene;
- a source's `cite`: its short citation ("Powell 1905");
- each line of `dossier/open_questions.md` as `- [about] A plain question? Where it stands, naming the sources.`

Without them the board derives what it can: a fact's quantity in plain words (its period in brackets, "(today)"
or "(as built)", a survey year as "(measured 2007)", abbreviations spelt out, an axis-to-axis reading as a spacing:
"Spacing, west central, first bay (today)"), its group from the words of its key, "Author year" from a source's
author and year or title, the question up to its question mark.

## Pictures

The board fetches nothing. A picture is on the page only when it is already on disk: saved into `dossier/photos/`
at research by `construct fetch`, which writes its credit entry (the research step's rule: no asking, no licence
filter). Large
pictures are shrunk to 1600 pixels for the page in a headless browser when one is present (else they stay links);
`--no-images` leaves them all off. `--remove-images` deletes the downloaded files and keeps `credits.json`: every
link, credit, date and viewpoint stays, and the board shows links instead. A reference image that is
reference-only is never put on the page.

## Its colours

The board's colours are the construct page's own: read when the board is made from `viewer/hologram.js` (the house
palette: near-black, the light tones, cyan and violet) and `viewer/template.html` (its ink, dim and accent, its
warning colour), so the two never drift apart. The page itself holds no colour of its own (a test says so).

## The page

`window.BOARD` holds the data; `window.BOARD_API` drives it (`tab(id)`, `period(id)`, `source(id)`, `photo(i)`,
`construct(n)`, `fact(key)`, `home()`); `window.BOARD_STATE` and the body's `data-ready` and `data-period` say where
it is. three.js r180 (MIT) with its GLTFLoader and OrbitControls is the Hermes plugin's own bundle
(`viewer/three-bundle.min.js`); the line types are a dash pattern on its line material.
