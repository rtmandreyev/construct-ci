# The construct database

`database/` holds every construct that passes Construct's checks, each with its honest record. The gallery
(`examples/`, listed in `examples.json`) stays what we curate and show; an entry marked `featured` is also in the
gallery. A website will read both. The long-run aim is an open, measured model of the world made of constructs, so an
entry can say when the thing it shows stands and where on Earth.

## An entry

`database/<id>/`, the folder named by the entry's id:

| file | what it is |
| --- | --- |
| `scene.json` | the construct, frozen: the scene as it was judged |
| `scene.materials.json` | its finish map, when it has one (each part's paint, for exports, kits and the website) |
| `entry.json` | its record (below) |
| one or two stills | `hero.jpg` and `thumb.jpg` usually, from `construct review`; listed in `stills` |
| `defects.md` | a reason for each solid-view warning that stays: `- <part id> (<code>): <reason>` |
| `refs/` | reference photographs, each listed in `photos` with its author and licence (optional) |
| `LICENSE` | only for an entry under another licence than CC BY 4.0 |

Nothing else goes in: no build output, review folders, dossiers or source texts.

The database holds **finished, original constructs, each once**: work still being made comes in when it is finished,
and a copy or a draft of a construct already here stays out. Where the same subject was built twice in genuinely
different ways (the Eames chair by two models, KESTREL v1 and v2), both are entries: they are different constructs.

A **world** is `database/worlds/<id>/`, for a world made as a world: its constructs were built for it. A world that
only arranges constructs already in the database (the gallery's Villa Savoye lived in, say) is not an entry; its
constructs are. A world holds its `world.json`, its finish map `world.materials.json` when it has one, `entry.json`,
stills, `refs/`, `LICENSE` when it needs one, and `members/<id>/` for each construct built for it, each an entry of its
own as above (with `"world": "<id>"`). A construct that is also a single entry is not copied: the world places it by
name, `../../<id>/scene.json`, so every construct is in the database once. `world.json` places only
`members/<id>/scene.json` and `../../<id>/scene.json`, and builds as it is (`construct build
database/worlds/<id>/world.json`).

`entry.json` (schema: [construct_hologram/database-entry.schema.json](../construct_hologram/database-entry.schema.json)):

| field | |
| --- | --- |
| `format`, `version` | `"construct-database-entry"`, `1` |
| `id`, `title` | lowercase words joined by hyphens, the folder's name; the title as the scene gives it |
| `author` | who made the construct, as they want to be credited |
| `licence`, `training` | `"CC BY 4.0"` and `true`; any other licence needs a `LICENSE` file and `training: false` |
| `group` | required for a single construct: its curated browsing group from the list below; not required for world members, which stay under their world |
| `category`, `accuracy` | the scene's own subject category and how well it is known (optional); not the curated group |
| `made_with` | `model` (the AI model or models that wrote the scene, or what made it), `tier`, `rounds`; optional `construct` (the version) and `note`. `null` where it is not recorded |
| `verdict`, `scores` | the independent critic's verdict and its scores (0 to 3 a criterion), `null` when it had none |
| `period` | `{label, from, to}`: when the thing shown stands, years negative before the common era; `null` if timeless or unknown |
| `place` | `{latitude, longitude, height, heading, source}`: where its origin stands (WGS84, metres above sea level, the compass bearing its front faces); `null` when it stands nowhere in particular |
| `sources` | the public references it was made from, as the scene cites them: `{id, title, url, kind}` |
| `photos` | each reference photograph: `{file, url, author, licence, date, note, modified}`; a row with no `file` is cited only |
| `stills` | the stills' file names |
| `featured`, `gallery` | whether it is also in the gallery, and its folder there |
| `curation` | a curator's verdict on showing it, apart from the critic's: `{date, verdict: SHIP, MAYBE or NO, note}` |
| `world` | a world's member only: the world's id |
| `added`, `notes` | the date it went in; anything a reader should know |

A world's `entry.json` (schema: [construct_hologram/database-world.schema.json](../construct_hologram/database-world.schema.json))
has the same record except `group`, and `members`: each `{id, title, entry, placements, note}`, where `entry` is `members/<id>` or
`../../<id>` (a single entry) and `placements` how many times the world places it.

The closed list of groups, in browsing order:

1. Buildings and places
2. Cars and motorcycles
3. Spacecraft
4. Space
5. Music and sound
6. Watches, clocks and instruments
7. Furniture
8. Characters and fiction
9. Simulations

World members do not need a `group`: they are shown only inside their world's toggle.

A draft is written for you; check what it says, and fill in what the scene does not record.

## Adding one

```sh
python3 scripts/database.py add path/to/project --author "Your Name" --group "Buildings and places" --model "GPT-6.1 Sol"
python3 scripts/database.py check <id>
```

`add` takes a project folder (its `scene.json`) or a scene file; a single construct requires `--group` from the list
above. It copies the scene, its finish map (wherever
Construct keeps one), `defects.md`, the stills beside it (or the newest review's hero) and the photographs in
`dossier/photos/` (or `--refs DIR`) that `credits.json` lists with an open licence, and it writes `entry.json` from
what the scene records: title, tier, rounds, the critic's verdict and scores, sources, a historical construct's
periods. It prints what is left to fill in. Options: `--id`, `--title`, `--licence`, `--not-for-training`, `--tier`,
`--rounds`, `--construct-version`, `--period "..." --from YEAR --to YEAR`, `--place LAT LON [HEIGHT [HEADING]]
--place-source "..."`, `--still FILE` (twice at most), `--featured --gallery examples/<slug>`, `--notes`, `--force`.

Freeze the construct first, and only once it is finished: the database holds the version that was judged.

Given a world (a world project folder or its `world.json`), `add` does not require `--group` and adds the world and every construct it places: a
construct with the same bytes as a single entry is named, any other becomes a member. A world that only places
constructs already in the database is refused.

## The check

Every pull request runs [.github/workflows/database.yml](../.github/workflows/database.yml):

- **Sign-off.** Every commit carries a `Signed-off-by:` line with its author's email
  (`python3 scripts/database.py signoff origin/main`); see [CONTRIBUTING.md](../CONTRIBUTING.md).
- **Each entry the pull request adds or changes** (`check --changed-since origin/main`):
  - `entry.json` holds to the schema; the id is its folder's name and unique (whatever its case);
  - a licence: CC BY 4.0, or another with its own `LICENSE` and `training: false`;
  - only the files above, within their sizes: `scene.json` 2 MB, each still 1 MB, each photograph 2 MB, the rest
    0.5 MB each, the entry 12 MB in all, at most 40 photographs;
  - the licence filter: every file in `refs/` has a row in `photos`, and a file is published only under a licence
    that allows redistribution (public domain, CC0, CC BY or CC BY-SA, any version or port), with its attribution
    carried through (a CC BY or BY-SA file names its author and its source url, unless it is the entry author's own);
    a scene may embed only a generated picture (rights `synthetic`). Anything else (non-commercial, no-derivatives, all
    rights reserved, Construct's own `permitted` or `reference only`, or no licence known) stays a cited row with no
    file: its source (url and credit) and `withheld`, why. The database never republishes someone else's copyright;
  - `construct check` finds no errors, and the solid-view gate passes: every solid-view warning (see-through-by-name,
    curve-bulge, open-roof, source-skin, repeat-anchor, off-centre-opening, lopsided-gable) is fixed, or given a
    reason in the entry's `defects.md`.
- **Each world the pull request adds or changes:** its entry against the world schema, its files and sizes (120 MB
  for a world with its members), every member as an entry, the member list against its folders and against the
  placements in `world.json`, at least one member built for it, `construct check` of `world.json` with no errors, and
  every member's audit and gate.
- **One entry per construct:** no two entries (single or a world's member) hold the same `scene.json`.
- **Every other entry** gets the quick checks (everything but the audit), so a change elsewhere cannot break one.

Then a person reviews it: the stills, the record, the sources and the photographs' licences.

Run it all locally with `python3 scripts/database.py check` (every entry, about four minutes) or name the entries.

## Browsing it

```sh
python3 scripts/database.py site --out ../database-site
```

writes a browsable copy (not part of the repository): one page with every single construct as a card and every world
as a toggle that opens to its members. Single constructs appear in the curated group order above, with a heading
and count for each group and titles A to Z within it by default (the sort control can change that order). The index
is searchable and filterable by verdict, licence and the scene's category; each card
shows its still, maker, verdict, licence, period and place, and opens the construct's own page, built with `construct
build`, to turn and examine. `--no-pages` writes the index alone; `--jobs` builds that many pages at once.

## Licence

Entries are under [CC BY 4.0](../database/LICENSE): anyone may use them, commercially too, and to train models, with
credit to the entry's author. Entries that cannot be CC BY keep their own licence and are marked not for training:
the seven NetLogo-derived entries are under CC BY-NC-SA 3.0, as the models they come from are, and the Stortorget
world is under CC BY-SA 4.0, as the photograph it was made to match is. Photographs keep their
own licences. Construct's code stays Apache 2.0. (Not legal advice.)

**The licence filter.** Research keeps every photograph, drawing and reference with its source, date and licence when
known, with no filter; licences are checked when publishing, and the database is the publishing step. `add` copies a
file only under a licence that allows redistribution and keeps every other one as a cited source, saying why
(`withheld`); the check refuses an entry that would publish one. `python3 scripts/database.py licences` lists, per
entry, what is published and what is withheld.

## What is in it

- **The 1.4 gallery:** its 50 constructs (objects, buildings, the two then and now constructs with their photographs,
  the three films, the seven NetLogo runs), each marked `featured`, with the gallery's own curation verdicts where it
  made them; and its two worlds made as worlds, Stortorget at Christmas and Rain Harbour. The gallery's other four
  worlds arrange gallery constructs (the Villa Savoye lived in, the shed and the things around it, a street of
  landmarks, KESTREL at Saturn): their constructs are here, the arrangements are not.
- **Built, not in the gallery:** the Temple of Poseidon at Sounion and the Stari Most, then and now; VIGIL (the mask,
  without its fins), CANTICLE (the hall) and the skull cyborg; and six constructs once in the gallery, back from the
  repository's history (the Apollo Lunar Module, a black hole, the Porsche 911 (964), the K6 kiosk, and the films'
  brass refractor and Soyuz).
- **When they are finished:** the Kagerō, and the measured worlds of Prague's Old Town Square at Christmas 2023 and
  Dresden's Neumarkt.
