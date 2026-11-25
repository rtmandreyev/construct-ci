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

`entry.json` (schema: [construct_hologram/database-entry.schema.json](../construct_hologram/database-entry.schema.json)):

| field | |
| --- | --- |
| `format`, `version` | `"construct-database-entry"`, `1` |
| `id`, `title` | lowercase words joined by hyphens, the folder's name; the title as the scene gives it |
| `author` | who made the construct, as they want to be credited |
| `licence`, `training` | `"CC BY 4.0"` and `true`; any other licence needs a `LICENSE` file and `training: false` |
| `category`, `accuracy` | the scene's own subject category and how well it is known (optional) |
| `made_with` | `model` (the AI model or models that wrote the scene, or what made it), `tier`, `rounds`; optional `construct` (the version) and `note`. `null` where it is not recorded |
| `verdict`, `scores` | the independent critic's verdict and its scores (0 to 3 a criterion), `null` when it had none |
| `period` | `{label, from, to}`: when the thing shown stands, years negative before the common era; `null` if timeless or unknown |
| `place` | `{latitude, longitude, height, heading, source}`: where its origin stands (WGS84, metres above sea level, the compass bearing its front faces); `null` when it stands nowhere in particular |
| `sources` | the public references it was made from, as the scene cites them: `{id, title, url, kind}` |
| `photos` | each reference photograph: `{file, url, author, licence, date, note, modified}`; a row with no `file` is cited only |
| `stills` | the stills' file names |
| `featured`, `gallery` | whether it is also in the gallery, and its folder there |
| `added`, `notes` | the date it went in; anything a reader should know |

A draft is written for you; check what it says, and fill in what the scene does not record.

## Adding one

```sh
python3 scripts/database.py add path/to/project --author "Your Name" --model "GPT-6.1 Sol"
python3 scripts/database.py check <id>
```

`add` takes a project folder (its `scene.json`) or a scene file. It copies the scene, its finish map (wherever
Construct keeps one), `defects.md`, the stills beside it (or the newest review's hero) and the photographs in
`dossier/photos/` (or `--refs DIR`) that `credits.json` lists with an open licence, and it writes `entry.json` from
what the scene records: title, tier, rounds, the critic's verdict and scores, sources, a historical construct's
periods. It prints what is left to fill in. Options: `--id`, `--title`, `--licence`, `--not-for-training`, `--tier`,
`--rounds`, `--construct-version`, `--period "..." --from YEAR --to YEAR`, `--place LAT LON [HEIGHT [HEADING]]
--place-source "..."`, `--still FILE` (twice at most), `--featured --gallery examples/<slug>`, `--notes`, `--force`.

Freeze the construct first: the database holds the version that was judged, not a work in progress.

## The check

Every pull request runs [.github/workflows/database.yml](../.github/workflows/database.yml):

- **Sign-off.** Every commit carries a `Signed-off-by:` line with its author's email
  (`python3 scripts/database.py signoff origin/main`); see [CONTRIBUTING.md](../CONTRIBUTING.md).
- **Each entry the pull request adds or changes** (`check --changed-since origin/main`):
  - `entry.json` holds to the schema; the id is its folder's name and unique (whatever its case);
  - a licence: CC BY 4.0, or another with its own `LICENSE` and `training: false`;
  - only the files above, within their sizes: `scene.json` 2 MB, each still 1 MB, each photograph 2 MB, the rest
    0.5 MB each, the entry 12 MB in all, at most 40 photographs;
  - every file in `refs/` has a row in `photos`, and a photograph included is public domain, CC0, CC BY or CC BY-SA.
    Any other licence (NC, ND, all rights reserved) stays a cited `url` with no file: the database never republishes
    someone else's copyright;
  - `construct check` finds no errors, and the solid-view gate passes: every solid-view warning (see-through-by-name,
    curve-bulge, open-roof, source-skin, repeat-anchor, off-centre-opening, lopsided-gable) is fixed, or given a
    reason in the entry's `defects.md`.
- **Every other entry** gets the quick checks (everything but the audit), so a change elsewhere cannot break one.

Then a person reviews it: the stills, the record, the sources and the photographs' licences.

Run it all locally with `python3 scripts/database.py check` (every entry, about four minutes) or name the entries.

## Licence

Entries are under [CC BY 4.0](../database/LICENSE): anyone may use them, commercially too, and to train models, with
credit to the entry's author. Entries that cannot be CC BY keep their own licence and are marked not for training:
the seven NetLogo-derived entries are under CC BY-NC-SA 3.0, as the models they come from are. Photographs keep their
own licences. Construct's code stays Apache 2.0. (Not legal advice.)

## What is in it

The 50 constructs of the 1.4 gallery, each marked `featured`: the gallery's objects and buildings, the two then and
now constructs (with their photographs, and a place each), the three films and the seven NetLogo runs. Worlds are not
entries yet; a world's constructs can go in one by one.
