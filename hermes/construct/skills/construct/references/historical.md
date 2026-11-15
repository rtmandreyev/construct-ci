# Historical mode: time and historical state as provenance

> Draft for 1.4.0. Everything here is implemented on the `historic/1.4` branch and tested
> (`construct_hologram/test_history.py`); the grade cut-offs are provisional until the calibration runs
> (below).

Construct rebuilds a thing from its evidence, and says of every part how it is known. Historical mode adds
**when**: what stands today, what was there at a named date and is lost, what was rebuilt, and what came later.
It is for a ruin in two states (as the photographs show it today, and as it was built), and for a historic place
as it stands or as it stood at a named date.

A historical reconstruction is an evidence-shaded hypothesis, never the scholarly record. Each lost part names its
basis, each placement its source, and every number carries its error band.

**Historical constructs stay ordinary constructs.** The additions are optional keys; a historical construct opens
as Measured Light and solid, exports to glTF, OBJ, print, kit and FreeCAD, and places in worlds. Every export is
made of one period (by default the construct's default period, usually THEN): `--period now` makes the ruin.

## What a historical construct adds

### Periods

```json
"history": {
  "periods": [
    {"id": "then", "label": "As built", "date": "c. 540 BC", "kind": "then"},
    {"id": "roman", "label": "Roman Corinth", "date": "after 44 BC", "kind": "between"},
    {"id": "now", "label": "Today", "date": "2026", "kind": "now"}],
  "built": "c. 570-540 BC",
  "default": "then",
  "claim": {"then": "Partly reconstructed", "now": "Well documented"}
}
```

- Periods run earliest first; NOW, when named, is last and is always what physically survives or can be observed
  today. At most one THEN (the named date of the reconstruction) and one NOW; any number of dated periods between.
- A `then` or `between` period names its date in words a reader and the checker both read: "c. 540 BC",
  "1773", "1726-1743", "after 44 BC".
- `built` is when the thing was built; a world dated before it flags the placement (below).
- `claim` is the grade the construct claims, one for all periods or one per period. The audit checks it against
  the grade it computes (below), both ways.

### Each part in time

```json
{"id": "column-lost", "certainty": {"size": "analogy", "shape": "analogy"},
 "analogy": {"of": "column-standing", "strength": "same_building"},
 "history": {"state": "lost", "band_m": 0.03}}
```

Every part of a historical construct says how it stands in time (`history.state`):

| State | Means | Present in |
| --- | --- | --- |
| `surviving` | seen in the photographs or recorded as standing | every period |
| `lost` | there at the named date, gone today: reconstructed | every period but NOW |
| `restored` | a modern anastylosis or rebuild, said so | NOW (list it: `periods: ["now"]`) |
| `later` | added after the named date | every period after the first |

A part may list its periods instead (`history.periods`), for a part that came and went (a Roman addition lost
since). The checker holds the list to the state: a lost part is never in NOW, a surviving or restored one always
is, a later one never in the first period.

- **Error bands.** A lost or restored part carries `band_m`: how far its size and place may be off, from its
  source's precision ("traced from the 1773 plan, ±0.4 m" is `0.4`). Bands replace disclaimers. A surviving part
  may carry one too; without it, the check uses the bands of the dimensions in its `basis`.
- **Further sources.** `history.sources` lists sources beyond the part's own `source` and its basis facts': a
  reconstruction resting on several indirect sources says which.
- **Scholars who disagree.** `history.alternatives` names the alternative and its source
  (`[{"source": "dinsmoor-1950", "note": "a lower pitch from the cornice blocks"}]`). Where the disagreement is a
  different part, it is a competing hypothesis (below).
- **A lost part is never verified by a photograph.** A photograph shows a lost part; it does not measure it.

### By analogy: a certainty on either axis

`analogy` joins `verified | user_supplied | traced | inferred | decorative`, on either axis (size, shape). The part
names its comparable and how close it is:

```json
"analogy": {"of": "column-standing", "strength": "same_building"}
```

- `of`: a surviving part of the same construct, or a source (kind `analogy` for a comparable building).
- `strength`: `same_building` (strongest), `same_site` (the same site or period), `type` (the general type).
- The comparable is itself what survives or is documented: an analogy of a reconstruction is refused.
- Corinth: 7 of 38 columns stand, so a lost column's size and shape are by analogy, same building. The lost roof's
  size is traced (its span fixed by the foundations on the excavation plan); its shape is by analogy, Archaic Doric
  type: `{"size": "traced", "shape": "analogy"}`.

Analogy works in any construct, historical or not.

### Competing hypotheses

```json
"history": {
  "hypotheses": [
    {"id": "dinsmoor", "label": "Low pediment", "sources": ["dinsmoor-1950"], "confidence": "high"},
    {"id": "robinson", "label": "Steeper pediment", "sources": ["robinson-1976"], "confidence": "moderate"}],
  "default_hypothesis": "dinsmoor"}
```

A part common to every hypothesis (the evidence base) names none; a competing part names its one hypothesis in
`history.hypothesis`. What survives is common evidence by definition: only a lost or later part competes.
Switching hypotheses never touches the common parts (tested). Each hypothesis names the sources it rests on and its
`confidence` (`high | moderate | low`); every hypothesis has at least one part of its own, and one hypothesis alone
is refused (there is nothing to compete with).

### Sources and facts

Historical evidence adds three source kinds to Construct's own: `report` (an archaeological or survey report),
`reconstruction` (a scholar's reconstruction: cited as an interpretation, never proof) and `analogy` (a surviving
comparable). A source may carry its `date`, its `licence` and a `credit` line. A fact may carry its `tolerance` (in
its unit: the stated precision, or half the spread between sources) and its `date`. The research dossiers are
written in exactly this format, so they drop into a construct unchanged.

## What the audit computes

### The seven-step epistemic order

Each part's rank, from its state, certainty, sources and band:

1. surviving present-day geometry (`surviving`);
2. directly measured or documented historical evidence (both axes `verified` or `user_supplied`);
3. high-confidence reconstruction: traced, with a tight band (within 5% of the part's largest size);
4. reconstruction supported by several indirect sources (traced with a wider band; or inferred from two or more
   sources);
5. by analogy (the weaker axis is `analogy`);
6. lower-confidence inference (inferred, from one source or a stated fact);
7. illustrative or design-dependent (decorative, or designed with nothing cited).

The ranks drive the page's assembly (knowledge accumulating, step by step), the source lens and the measure's
detail. `geometry.history.parts[id]` carries each part's state, periods, rank and sources.

### The evidence measure and its grade

The measure is computed by the audit, never claimed by the model. For each period (and the default hypothesis):

- each part scores on three axes: **identity** (that it was there: 1 for what survives, 0.85 for a lost part a
  source documents, its analogy's strength, else its inferred shade), **size** and **shape** (by its certainty on
  that axis: verified 1, user-supplied 0.9, traced 0.75 (0.8 checked), analogy 0.65 / 0.5 / 0.35 by strength,
  inferred 0.4 / 0.3 / 0.2 / 0.1 by shade, decorative 0);
- each axis is the mean over the parts **weighted by built volume** (each copy's box, every side at least 2% of the
  construct's largest size so thin plates count);
- a world adds **position**: each placement's position certainty (verified 1, traced 0.75, inferred 0.3, unstated
  0.1), weighted by the volume it holds;
- the grade comes from the mean of the axes:

| Grade | Mean of the axes |
| --- | --- |
| Well documented | 0.75 and above |
| Mostly documented | 0.55 to 0.75 |
| Partly reconstructed | 0.35 to 0.55 |
| Mostly reconstructed | below 0.35 |

**The cut-offs are provisional.** The spec sets them from the calibration runs (each test site checked against its
ground truth: the bands are right when the truth falls inside them most of the time); these starting values are
what the first runs are measured against, and will move with them.

A ruin has a measure per period: the surviving state and the as-built state. `construct check` prints them (here
for the small test ruin in `test_history.py`, whose surviving stylobate and columns are measured):

```
evidence measure, then: Well documented (0.78; identity 0.88, size 0.83, shape 0.64)
evidence measure, now: Well documented (1.00; identity 1.00, size 1.00, shape 1.00)
```

### Over-claims and under-claims, equally

The critic and the audit flag under-claims as hard as over-claims:

- **the claimed grade** must equal the computed one: higher is `overclaim`, lower is `underclaim` (both errors);
- **a part claiming less than its source**: an axis `inferred` while the part cites a drawing, measurement or
  dataset of it is an `underclaim` error (claim it traced or verified, or move that source to `history.sources` if
  it does not show this part); a size inferred with a verified dimension in its basis, and a lost part inferred
  while a surviving part of the same kind stands in the same construct, are `underclaim` warnings;
- the existing over-claim checks stand (a verified part needs its source; a verified shape needs shape evidence),
  and a decorative part cannot be surviving.

### Findings for every construct of a real thing (1.4)

- **`all-inferred`** (a warning): every part is inferred or by analogy, though the scene holds measured evidence (a
  verified dimension, or a drawing, survey or dataset among its sources). The grading then says nothing: a size from
  a measured dimension is verified, an outline fitted to a measured drawing traced, split as `{size, shape}` where
  they differ (as the T1 Samba does). A scene with no measured evidence is not flagged: everything inferred is honest
  there. A construct made for a world is held to it like any other: the sizes its research found are graded by
  their source, so never all inferred.
- **`unsupported-base`** (a warning, architecture): a building's mass whose base is mostly in the air, measured on
  the real surfaces (rays cast down from its base onto the other parts, with an allowance for eaves and cornices that
  overhang). A lintel on two posts and an arch on its abutments pass; so does a roof whose underside meets its walls
  at both ends of its long side while its eaves hang below and beyond them. The hint names the nearest part under
  the base. In a historical world, a placement standing on nothing is an error.

### Measured survivors and known defects (1.4, after the Sol Corinth run)

- **`survivors-unmeasured`** (a warning): most of what survives, by built volume, is sized as inferred or analogy,
  though the construct holds measured dimensions. What stands today and was surveyed is measured: a column whose
  total height and lower diameter a survey gives has its shaft sized verified (traced if secondhand), the height
  being the total less the capital; only the subdivisions no survey gives (the capital's and abacus's proportions,
  the flutes) stay inferred or analogy. (`all-inferred` now counts analogy too.)
- **A figure worked out from others is not a measurement.** The import grades a value "reconstructed from surviving
  capitals" as a reconstruction, and one "derived from" or "estimated from" other figures as inferred, even when
  the note names what survives.
- **Known defects:** `construct explain` runs the fit check on each period (the default hypothesis, so mutually
  exclusive versions never count against each other) and lists what pokes through, crosses glass or is left open.
  Each is open unless `--defects defects.md` gives its reason (`- <part id>: <reason>`); an open one marks the report
  **not done**.
- **The masterpiece floor:** two rounds without a win do not end a masterpiece run while the best round is below 3
  on a major axis or a major defect is open (the cap and the time ceiling still end it).

## Worlds: placement provenance

```json
{"id": "frauenkirche", "construct": "constructs/frauenkirche/scene.json", "at": [0, 0, 0], "yaw": 12.4,
 "provenance": {
   "tier": "landmark",
   "position": {"certainty": "verified", "source": "geosn-lod2", "band_m": 0.3},
   "orientation": {"certainty": "verified", "source": "geosn-lod2", "band_deg": 0.5},
   "footprint": {"certainty": "verified", "source": "geosn-lod2", "band_m": 0.3}}}
```

- A world may carry `sources` (the same format as a construct's) and `history` (`periods`, `default`, `claim`).
- Each placement may carry `provenance`: its **tier** (`landmark`, researched in full, or `fabric`, the ordinary
  buildings around them, lighter) and a certainty, a source and an error band for its **position**, **orientation**
  and **footprint**. Verified cites survey, cadastre or LOD2 data (a `dataset` or `measurement`); traced cites a
  historic map or plan (a `drawing`); inferred comes from the photographs.
- `periods` lists the world periods a placement stands in (a wing lost in 1945).
- The world's audit: an inferred position citing survey data is an under-claim, a verified one citing a photograph
  is refused; a placement in a historical world with no provenance is a warning; a construct `built` after the
  world's date and placed in its THEN is flagged (`date`); the world's measure (identity, size, shape, position)
  and its claimed grade are checked as a construct's are.
- A historical world assembles in order of evidence: surveyed placements first, then traced, then inferred.
- Each placed historical construct shows its default period and hypothesis; its own parts keep their states.

## From a dossier to a build

A research dossier says what was **read**: its `verified` means the number is printed in the cited publication, and
its tolerance is the precision of the printed digits. A construct's certainty says how a thing is **known**. So a
dossier is never passed through; `construct dossier import` re-grades every fact:

| Grade | What it is | The fact's certainty |
| --- | --- | --- |
| verified | a direct survey or excavation measurement of what survives | verified |
| traced | read from a plan or drawing, or a measurement reported secondhand (the original not read) | inferred |
| analogy | a scholar's reconstruction: proportions, restorations, options, bounds | inferred |
| inferred | derived: a computed value, an interpretation | inferred |

- The rules read the source's kind and the dossier's note ("not a surviving measurement" counts as no measurement);
  the site's import file sets a grade for every fact of a source, or for one fact, each with its reason. Every
  imported fact keeps `dossier_certainty` and `dossier_tolerance`, so the re-grading stays visible, and carries its
  `grade`, `grade_reason`, `quantity`, `band` and `band_basis`.
- **Bands** come from the spread between the build's sources of one quantity (half the range), or from a survey
  precision a note states; never from the rounding. A quantity with one source gets an assumed band by grade (0.5%,
  1%, 3% or 5% of the value, more for a rounded reading), and `band_basis` says so. Upper and lower bounds are
  inequalities: they never set a value or a spread.
- **A reconstructed outline's band is at least 1% of its length (PROVISIONAL).** The spread of the build's own
  sources can understate how far publications disagree: Corinth's stylobate band from Powell and Andrikou was
  ±0.08 m, and the held-out CCP length (Stillwell's) lay 0.52 m away. The floor was chosen **after** seeing that
  result, so it is not calibrated: `band_basis` says "provisional floor, not yet calibrated", and the rule is
  marked calibrated only when a fresh held-out check (Sounion, or another source held back before the build)
  falls inside it. Corinth's recorded calibration stays as it was: an honest over-claim at ±0.08 m.
- **Under-claims are defects too:** the rules do not push everything to inferred; a part whose basis dimensions
  are graded verified or traced and which claims less gets an under-claim warning, and a part claiming more than its
  basis dimensions' grade is an over-claim error. Only lengths count: a count or a date in the basis says nothing of
  a part's size. A part's size may be `traced` on a basis dimension graded traced, without a drawing of its own; a
  traced shape still needs the drawing as its source.
- **One fact per source.** Where several sources give one key, the import appends each source's id
  (`stylobate-length` from `table` becomes `stylobate-length-table`, keeping `dossier_key`), so the scene's keys stay
  unique and the quantity is unchanged. `build/sources.json` keeps every dossier source except those only the
  held-out facts and checks cite.
- **The ground truth is held out.** Every fact the site's ground truth checks against (only the check's own
  source's fact when the check names its source: another source's reading of the same quantity stays in the build,
  renamed with its source), and every key, pattern, source or note word the import file names, goes to
  `heldout/holdout.json`, which the builder never reads; the
  import and `construct dossier check build/ --holdout heldout/holdout.json` fail when a held-out key reaches the
  build input. The calibration compares against the held-out set only at the ledger's ground-truth step. Where the
  ground truth repeats the dossier's own facts, the held-out set is chosen by source, so the build never uses the
  publication it is checked against.

```sh
construct dossier import dossier/ --config import.json --build build/ --holdout heldout/holdout.json
construct dossier check build/ constructs/ --holdout heldout/holdout.json
```

## Calibration against the held-out truth

**Find the independent pair first.** A ruin: an old excavation plan or report against a modern survey, the site's
open GIS, photogrammetry or a re-measurement. A rebuilt structure: pre-destruction evidence against the rebuild's
figures. A standing building: measured drawings against city 3D or LOD data. What is held back is chosen by source
before its numbers are read, where possible. When none exists, the plan says so up front and the report says **no
independent check**; a comparison with values the construct was built from is a consistency check, labelled so and
never counted as the check (found in the Sol Corinth run, which reported "13 of 13" consistency checks and no
holdout although an excavation report and a modern survey were both at hand).

```sh
construct calibrate scene.json --holdout heldout/holdout.json --map ground-truth/map.json [--hypothesis id]
```

At the ledger's ground-truth step, each held-out check is measured on the construct through a small map: a part's
`extent` along an axis, the `distance` between two parts, or the `count` of copies standing in a period. Each
measurement is compared with its band (the part's `band_m`, plus the truth's own tolerance). A check left
deliberately unbuilt is mapped `not_built` and said, never counted either way; a check with no map is reported as
unmapped. The bands are right when the truth falls inside them most of the time: wider is over-caution, narrower
is over-claiming. A failed check is reported, never fixed by retuning bands against the held-out values.

### Three rules adopted after Dresden (owner, 2026-11-13)

- **A source that disagrees with itself widens the band.** When a source's own drawings disagree on scale (Gurlitt's
  section against his plan, 8% apart), a traced value carries `readings`, its value under each scale, and its `band`
  must cover every reading. The checker refuses a narrower band.
- **What a drawing does not show is neither claimed nor checked.** A check whose span includes something the
  construct does not build (the cross on a dome the drawing stops below) is mapped with `unbuilt` and reported as not
  checked, never counted.
- **Every check names its endpoints before the run.** A map entry without `endpoints` is reported as unmapped.

Dresden's own result (0 of 6) stays recorded as it was run, before these rules; like the 1% floor, they are validated
on fresh sites, not on the figures already seen.

### A real place without a past state: a world or a measured world (1.4)

A world of a real place records how it is made in `authoring.approach`: `{mode: "standard" | "measured", place,
date, fast?, data?}` (`construct_world` op `record`; each construct made for it carries the same block; records
written as `"picture"` and `"researched"` before the names were settled read as the same two). **A world**
(standard) is the Stortorget workflow: the pictures set the look, every building is researched by name, the sizes
that research finds are graded by their source and only the rest inferred, so `all-inferred` applies as anywhere.
**A measured world** adds open footprints and heights, a dossier per building and a held-out check where data
allows; the world audit warns `all-inferred` when it holds measured data that no placement stands on, and
`measured-no-data` when it records no data and does not say so (`data: "none"`). A then and now of a place is
always a measured world. Each measured construct's check prints its evidence measure, and
`construct explain world.json` writes the world's report: how it was made, the world's measure, each building's
grade, the check, what is unknown, the sources and licences. See [Worlds](WORLDS.md).

## The footprint importer

```sh
python3 construct_hologram/cli.py footprints neumarkt.json lod2.city.json \
  --match frauenkirche=DEBY_LOD2_4959 --match coselpalais=DEBY_LOD2_4961 \
  --source geosn-lod2 --source-title "GeoSN, 3D-Stadtmodell LoD2, 2024" --licence "dl-de/by-2-0" \
  --band 0.3 --origin 411520 5656830 --out neumarkt.placed.json
```

The agent fetches the data and gives Construct the file; Construct stays offline. From a GeoJSON
FeatureCollection (longitude/latitude, or projected metres) or a CityJSON file (its ground surfaces, or the outline
of all its vertices), each matched placement gets:

- its **position**: the footprint's centre, with the construct's own plan centre set on it; verified, the data as
  its source, the data's stated accuracy as its band;
- its **orientation**: the footprint's long axis (the facing along it kept from the placement's yaw); its band the
  accuracy over the footprint's length; a near-square footprint fixes no axis and says so (inferred, ±45°);
- a **footprint check**: the construct's plan against the footprint's smallest rectangle. Within the band on both
  sides, its footprint is verified too; outside, the report gives the misfit and nothing is claimed. CityJSON also
  gives the data's height beside the built one.

Longitude and latitude go to local metres on the WGS84 ellipsoid around the world's origin (x east, z south).
Projected data takes `--origin X Y` in its own coordinates (else the first footprint's centre, reported).

## The page

A historical construct's page opens on one clean model: its default period (usually THEN) under its default
hypothesis, whole and readable. Uncertainty is quiet; the full provenance is on demand.

- **Then and now are one toggle** (the period buttons, or N), and the camera stays where you left it. NOW is the
  ruin: lost parts drift down to their footprints and dissolve. THEN: their footprints trace in light, then they rise
  and lock into place.
- **The light view is the construct as it looks.** Every part is drawn in the standard Measured Light look,
  whatever its period or grade. The provenance view (P) shows how each is known: its colour (by analogy is
  chartreuse, deeper the closer its comparable) and archaeology's line convention (solid standing, dashed lost or
  restored, dotted conjectural, later additions thin and fading, what is lost in a cooler ghost light).
- **GHOSTS** keeps what is lost faintly in view in NOW (dotted in the provenance view).
- **Hypotheses are one switch away** (H), never drawn over each other; the common evidence never changes.
- **The order of evidence** (E): the construct assembles step by step from what survives to what is illustrative,
  the step named as it builds. ORDER · AS BUILT gives the stock assembly.
- **The grade** (the audit's measure for the period shown) opens to its bars per axis, the claimed grade beside
  it, and the **source lens**: hover a source and everything it supports lights up, with its share ("supports 42%
  of what is built"; in a world, "holds 31% of positions").
- **One line per part** under the pointer: "west column 4 · lost · by analogy, same building · ±5 cm".
- **The caption** names the period and, where parts compete, the hypothesis shown.
- **A view named after a period** (`now`, `now-south`) opens the page on that period, framed: a still rendered
  from it (`?view=now`) is the ruin. Switching periods afterwards never moves the camera.
- **In a world**, every placement's footprint is drawn on the ground: solid where surveyed, dashed where traced,
  dotted where placed from photographs; the world assembles surveyed first.
- URL parameters: `period`, `hypothesis`, `order=evidence|build`, `ghosts=1`. A host drives it through
  `HOLO.history` (`period`, `hypothesis`, `ghosts`, `order`, `lens`, `measure`, `state`).

Exports are the default period and hypothesis as ordinary geometry (glTF, OBJ, print, kit, FreeCAD); `--period`
and `--hypothesis` choose another. A glTF carries the history as attributes: each part's state, periods, band and
analogy in its node's extras, and on the root the period and hypothesis the file is, its measure and each part's
rank. A construct without a history is exactly as it was.

## Commands

| Command | What it does |
| --- | --- |
| `construct check scene.json` | validates the history, computes the ranks and the measure per period, checks the claim |
| `construct period scene.json --period now --out now.json` | a plain construct of one period (and `--hypothesis`) |
| `construct export scene.json --period now --out ruin.glb` | any export of any period; also `print`, `kit`, `freecad` |
| `construct footprints world.json data.geojson --match ...` | places a world on surveyed footprints |
| `construct dossier import dossier/ --config import.json --build build/ --holdout heldout/holdout.json` | a research dossier into build input, re-graded, the ground truth held out |
| `construct dossier check build/ --holdout heldout/holdout.json` | fails if a held-out fact reached the build |
| `construct calibrate scene.json --holdout ... --map ...` | the held-out checks against the bands |

## Not in 1.4.0

Photogrammetry or meshes from photographs (constructs stay part-based and declared); Construct fetching data itself;
whole lost cities at once (the format allows it; 1.4.0 proves one ruin and two places). Historical worlds that switch
period across all their placements are prepared for (world `history.periods`, placement `periods`, each construct's
own periods) and come later.
