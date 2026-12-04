# Contributing to Construct

Thanks for looking. Construct is a small, single-author project, and this file is short on
purpose.

## Setup

```sh
git clone https://github.com/rtmandreyev/construct.git
cd construct
python3 construct_hologram/cli.py check construct_hologram/examples/v2/lighthouse.json
```

Python 3.10 or newer. **No third-party packages**; please keep it that way:

- **Python** stays standard-library only.
- **The construct page** (the hologram viewer, `construct_hologram/viewer/hologram.js` and its template) stays
  plain WebGL2 with no dependencies: it is Construct's look and its one renderer for constructs.
- **three.js** (r180, MIT, with GLTFLoader and OrbitControls) is the single permitted library, and only for
  secondary viewers that read the exported glTF: the Hermes plugin's viewer, the evidence board, film and website
  integrations, future XR. It is one bundled file, `construct_hologram/viewer/three-bundle.min.js` (the
  repository's one copy; the Hermes plugin build copies it), never fetched.
- **Any other library** needs a named requirement and the owner's OK.

## Running the tests

```sh
python3 -m unittest discover -s construct_hologram -t . -p 'test_*.py'
```

A Chromium-family browser enables the capture tests (review stills, critic packets); without
one, or with `HOLOGRAM_SKIP_CAPTURE=1`, they are skipped. CI runs the suite on every push and
pull request with the captures skipped, so run them locally when you change the viewer or the
renderer.

Before a release, and whenever you change the audit or an example, run the release sweep: every shipped example's
errors and solid-view warnings against the recorded baseline (`scripts/release_sweep.json`); it fails on anything
new. CI runs it too. When a change is meant to fix or add a finding, record it with `--update`.

```sh
python3 scripts/release_sweep.py
```

## Principles

- **Truth first.** Facts carry their certainty and sources; nothing unknown is guessed. Every
  example says how well it is known (generic, approximate, documented or original, and synthetic where
  it is), and a named subject cites the public references it was made from. No private data or real artwork in the repository, and no reference photograph
  except a database entry's, with its licence recorded.
- **One style.** A scene describes what a thing is; the compiler and viewer decide how it looks.
  Changes to the look go into the viewer and the compiler's style rows, never into scenes.
- **Determinism.** The same scene compiles to the same bytes. Keep randomness seeded.
- **The audit runs to zero.** Every skill example and golden passes `check` with no errors, and a
  test enforces it; any warning left is one you can explain.
- **Look at it.** Run `review` and read the images before calling a visual change done; attach a
  before/after still to the pull request.

## Common changes

- **A new shape or field:** `scene.py` (validation and compiler), the JSON Schema
  (`construct_hologram/geometry.schema.json`) if the output changes,
  `skill/references/vocabulary.md`, the prompts (`prompts.py`, then
  `python3 construct_hologram/cli.py prompts --out construct_hologram/prompts`) and tests. An
  output change is a contract change: bump the contract version in `product.py` and document it
  in `CONTRACT.md` and the changelog.
- **A new archetype:** `params.py` (a builder and its variants), a golden document in
  `construct_hologram/examples/v2/`, a row in `docs/ARCHETYPES.md`; review its renders.
- **A new audit check:** `audit.py`, a hint in `diagnose.py`, the code in the repair list in
  `prompts.py`, and a failing and a passing test.
- **An example construct:** see [examples/README.md](examples/README.md) and
  [PUBLISHING.md](PUBLISHING.md).

## The construct database

Outside pull requests are welcome: add a construct you made to [`database/`](database/) (see
[docs/DATABASE.md](docs/DATABASE.md)).

```sh
python3 scripts/database.py add path/to/your-project --author "Your Name" --group "Buildings and places" --model "the model that made it"
python3 scripts/database.py check your-project
```

- **Licence.** A contribution to `database/` is released under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([database/LICENSE](database/LICENSE)): anyone may use
  it, commercially too, with credit to you as the entry's `author`. Every accepted entry appears on the
  [Construct site](https://rtmandreyev.github.io/construct/) with its page. (`proprietary` is reserved for the
  project author's own constructs; a contribution is CC BY.)
- **Training.** Database entries may be used to train models, by anyone. Do not contribute a construct you do not
  want used that way.
- **Reference photographs** are welcome, only with their licence recorded in the entry's `photos`: your own photograph
  (you choose its licence, and it must allow sharing: CC BY, CC BY-SA or CC0), or an openly licensed one (public
  domain, CC0, CC BY, CC BY-SA) with its author and source page. A photograph under any other licence, or none known,
  is cited by its URL and credit only, with why it was withheld, and never added as a file: the check refuses it.
- **Other licences.** An entry that cannot be CC BY (the NetLogo-derived ones are CC BY-NC-SA 3.0, as their models
  are) names its licence in `entry.json`, carries its own `LICENSE` file and is marked `"training": false`.
- **Group.** A single construct requires `--group`, one of the curated browsing groups in
  [docs/DATABASE.md](docs/DATABASE.md#an-entry); this is separate from the scene's `subject.category`. Worlds and their
  members stay in their own section, without separate groups.
- **Finished, original constructs, each once.** Add a construct when it is finished; a copy or a draft of one already
  here stays out.
- **Worlds** made as worlds go in whole (`add` takes a world project or its `world.json`): the world in
  `database/worlds/<id>/`, the constructs built for it as its members, any single entry it places named, not copied.
  A world that only arranges constructs already here is not an entry.
- **Checks.** The pull request runs the database check: the entry against its schema, a licence, a unique id, size
  limits, a licence for every photograph, `construct check` with no errors and the solid-view gate (every
  warning fixed or given a reason in the entry's `defects.md`). A person then reviews it.

## Sign-off (Developer Certificate of Origin)

Every commit carries a sign-off line, for code and database entries alike:

```
Signed-off-by: Your Name <you@example.org>
```

`git commit -s` adds it (`git rebase --signoff origin/main` for commits already made). With it you certify the
[Developer Certificate of Origin 1.1](https://developercertificate.org/): that you wrote the contribution or have the
right to submit it under the project's licences. The pull request's check refuses a commit without one whose email
matches the commit's author.

## Pull requests

The pull request template lists the checks. Keep a change to one concern, and say in the
description what you deliberately did not do.

## Credit and licence

By contributing code or documentation you agree that your work is released under the
[Apache License 2.0](LICENSE); a contribution to `database/` is released under CC BY 4.0 (above).
Construct's method is inspired by Anatomy's truth-first construction
([wheresryan22/anatomy](https://github.com/wheresryan22/anatomy)); do not copy code, assets or
text from Anatomy or any other project into this one.
