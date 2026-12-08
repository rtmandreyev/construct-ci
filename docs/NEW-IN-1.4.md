# What's new in 1.4, a walkthrough

1.4 is about **then and now**: a building as it was and as it is, as one construct, with every part saying how it is
known, competing readings of what is lost kept side by side, and a check against figures the build never saw. Two
finished then-and-nows ship with Construct to try it on: the Parthenon and the Temple of Apollo at Corinth. A whole
real place made this way ships in the database: Dresden's Neumarkt, around 1930 and today. This page goes through the
examples on the command line, then in Hermes, then the rest of what changed: the database as the one site, the shell
check, big worlds, portable work and how it was made. The rules behind then and now are in
[Historical mode](HISTORICAL.md); the evidence board in [The Evidence Board](BOARD.md); the full list of changes in
the [changelog](../CHANGELOG.md).

In the commands below, `construct` is short for `python3 construct_hologram/cli.py` in a checkout of Construct.

- [Then and now with the shipped examples](#then-and-now-with-the-shipped-examples)
- [On the command line](#on-the-command-line)
- [In Hermes](#in-hermes)
- [What is in an example's folder](#what-is-in-an-examples-folder)
- [Dresden's Neumarkt: a measured world](#dresdens-neumarkt-a-measured-world)
- [One site: the construct database](#one-site-the-construct-database)
- [No gap the outside sees into](#no-gap-the-outside-sees-into)
- [Big worlds, whole and quick](#big-worlds-whole-and-quick)
- [Take work anywhere](#take-work-anywhere)
- [How it was made: rounds, time and tokens](#how-it-was-made-rounds-time-and-tokens)
- [Photographs are researched](#photographs-are-researched)
- [Evidence is saved by tools](#evidence-is-saved-by-tools)
- [Smaller changes](#smaller-changes)

<p align="center"><img src="../examples/parthenon-then-and-now/hero.jpg" width="95%" alt="The Parthenon as built in 432 BC, in lines of light: the peristyle of Doric columns, the pediments and the inferred marble roof, Athena inside the cella, labels for the east octastyle and the north flank"></p>
<!-- PICTURE: the Parthenon's page switched to NOW (the ruin), from the same view, beside the hero above; from out/parthenon/construct.html?period=now -->

## Then and now with the shipped examples

| Example | Periods | Readings of what is lost | Its check |
|---|---|---|---|
| [The Parthenon](../examples/parthenon-then-and-now/) | as built (432 BC); the ruin in 2019 to 2021 photographs | a continuous pitched roof; a hypaethral light well (Fergusson) | 10 of 12 held-out figures within band |
| [Apollo at Corinth](../examples/apollo-at-corinth-then-and-now/) | as built (c. 560 to 540 BC); the ruin as documented 2007 to 2018 | a traditional closed cross-wall; Andrikou's adyton with side accesses | no independent check: consistency checks only, and the import report says why |

Each is an ordinary construct with periods and hypotheses: it builds, exports and prints like any other, one period
at a time. Each also carries what its evidence board reads, so the board can be made from the example as it ships.

## On the command line

**1. Build it and look at both periods.**

```sh
construct build examples/parthenon-then-and-now/scene.json --out out/parthenon
```

Open `out/parthenon/construct.html`. It opens as built. **N** moves to the next period (the ruin: lost parts drift
down to their footprints), **H** to the next hypothesis, **E** switches the assembly between the evidence order and
the build order, and **P** colours each part by how it is known. The grade in the corner is the measure the audit
computed, never the scene's own claim; click it for its bars. `construct.html?period=now` opens on the ruin.

**2. Make the evidence board.**

```sh
construct board examples/parthenon-then-and-now --out out/parthenon-board.html
```

The board is one page of what the construct stands on, drawn as a drawing sheet: the sources as numbered balloons,
the figures as dimensions, how each part is known as its line type (continuous, dashed, phantom, dim). Its tabs hold
the figures by publication, the photographs, the sources, the open questions and the check. The timeline below the
drawing has a stop for each period, dated event and photograph; at either end it says how many stops lie off screen.

- **Hypotheses.** In the band below the drawing, switch the hypothesis. The parts the new reading brings are lit,
  drawn over the walls in front of them; the parts it takes away stay in the conflict colour; a note says what
  changed, with the reading's confidence, note and sources. On Corinth the competing parts are inside the cella:
  this is how you see them.
- **Photographs.** On the Photos tab (or with "show where N photos were taken" under Lines), each photograph that
  has a viewpoint is a named marker in the drawing. Click one to stand where it was taken; the picture is beside the
  drawing, and "Lay it over the drawing" compares the two.

**3. Read the report.**

```sh
construct explain examples/parthenon-then-and-now/scene.json \
  --calibration examples/parthenon-then-and-now/ground-truth/calibration.json \
  --questions examples/parthenon-then-and-now/dossier/open_questions.md \
  --import-report examples/parthenon-then-and-now/build/import-report.json \
  --defects examples/parthenon-then-and-now/defects.md
```

It says, in plain words, how sure each period is and why, what survives, the check's result (blind and non-blind
figures counted apart), the known fit defects with their reasons, and the open questions. For Corinth, use
`verification/calibration.json`; its report says there is no independent check and why.

**4. Export one period.**

```sh
construct export examples/apollo-at-corinth-then-and-now/scene.json --period now --out out/corinth-ruin.glb
```

Every export is one period (and one hypothesis), its provenance kept on each part.

**5. Make it your own.** An example's folder is a project: copy it and work in the copy
(`cp -R examples/parthenon-then-and-now my-parthenon`). Its rounds, pack and budget work as for any project
([Portable work](PORTABLE.md)).

**Long runs keep at most three rounds' renders.** The best round's whole, the newest recorded round's as previews,
and a round still with its critic untouched; every other round's images go, its scene and answers stay, and
`construct review checkpoints/round-NN/scene.json --out <folder>` draws them again (`construct compact` does the
same to an older run).

## In Hermes

**1. Open one.** Constructs page, then **Shipped constructs to start from**. The two then-and-nows carry a
**Then & Now** mark. **Open** makes the example yours with no chat and no model turn: its scene and everything its
board reads are copied into a new project, it is built, and its project view opens.

**2. The project view.** At the top, the trail back (**Constructs**, the construct, and what is open in it), the
**Then & Now** mark and the grade the audit computed. Below it:

- **As built** and **Today**: the construct's page at that period (the page's own buttons switch it too);
- **Evidence board**: the first time, **Make the evidence board** (it is made in the background from the files the
  example brought; a minute or two with photographs). It opens in the large frame with **Full screen** and **Open
  in browser**; a source's link opens in the browser. When the construct or its dossier changes afterwards, the board
  says it is older than the construct and offers **Make it again**;
- **Check**: the held-out check as `calibrate` reported it, "10 of 12 within band" for the Parthenon, or "No
  independent check" with the reason for Corinth;
- **Report**: **Write the report** runs `construct explain` in the background and keeps the result; it is marked
  when the construct changed after it.

**3. On the board.** The same board as on the command line: switch the hypothesis in the band below the drawing to
see what changes, and open the Photos tab to stand where each photograph was taken.

**4. How it was made.** The info control on the tile, or **How it was made** in the project view: Construct's own
record (mode, rounds, the best round's scores, why it stopped, time, the engine version, the models by role), and
the tokens and cost only for the hosts you agreed may be read. A shipped example was made elsewhere, so most of it
says "not recorded", and the panel says why.

**5. Find them again.** The **Historical** filter on the Constructs page shows every construct with periods; with it
on, a tile opens straight on its evidence board.

Or ask in a chat: "show me the then and now of the Parthenon" starts the same example in the conversation, and
"make me a then and now of <a building>" starts your own ([Historical mode](HISTORICAL.md) has the checklist the
agent follows).

## What is in an example's folder

| Path | What it is |
|---|---|
| `scene.json`, `scene.materials.json` | the construct, with its periods, hypotheses and each part's history; its finishes |
| `build/` | the build input the dossier became: facts and sources as graded on import, and the import report |
| `dossier/open_questions.md` | what the evidence does not settle |
| `dossier/photos/` | the openly licensed photographs and drawings, each credited in `credits.json` |
| `ground-truth/` or `verification/` | the check as `calibrate` reported it (the held-out figures appear here only as compared) |
| `defects.md` | why each known fit defect stays |

Not shipped: the dossier's own texts and publications, the raw held-out material and anything copyrighted.

## Dresden's Neumarkt: a measured world

<p align="center"><img src="../database/worlds/dresden-neumarkt/hero.jpg" width="95%" alt="Dresden's Neumarkt as it was around 1930, in lines of light: the Frauenkirche's dome in the middle of the square, the houses around it, each with its own label, on the measured terrain with its contour lines"></p>

The Neumarkt in Dresden, with the Frauenkirche, as one world of 33 constructs: the church, the Johanneum, the
monuments and the houses around the square, each built in its own masterpiece rounds, stood on the surveyed
footprints and the measured terrain of the city's open data, with two periods: THEN (about 1930 to 1933) and NOW
(2026). Its reference photographs, from about 1898 to 2024, are dated and credited in its record, and what the
sources could not settle is graded so. It was made by Gemini 4 Hydrogen, and its record keeps what the last critic
still asked for. Its held-out check came out at 0 of 6 within band, recorded as it was run, and the
[three rules adopted after it](HISTORICAL.md#three-rules-adopted-after-dresden-owner-2026-11-13) came from that result.

- **Open it.** On the site, [its page](https://rtmandreyev.github.io/construct/db/worlds/dresden-neumarkt/) has its
  stills, its record and the live world a click away. The live world loads in pieces: the page draws at once and fills
  in nearest the camera first. THEN and NOW switch the whole square, and its views come in pairs from the same place
  (`then-juedenhof`, `now-juedenhof`).
- **Build it yourself.** It is in the database under CC BY 4.0, with its members and its credited photographs:

  ```sh
  construct build database/worlds/dresden-neumarkt/world.json --out out/dresden --pieces
  python3 -m http.server -d out/dresden/site 8000     # then open http://localhost:8000/
  ```

  `out/dresden/construct.html` is the same world as one file, for offline use (about 205 MB); the folder in
  `out/dresden/site/` is what a web host serves (36 files, the largest piece 1.3 MB).
- **Check it.** `construct check database/worlds/dresden-neumarkt/world.json` checks every member in place and the
  houses that touch as one shell (below); the first check of the whole world takes about a quarter of an hour, then
  it is cached.

<!-- PICTURE: Dresden's Neumarkt at NOW from the same view as the hero above (the rebuilt square, 2026); from the world's page, view now-square -->

## One site: the construct database

The published site is now the construct database: 84 constructs and 5 worlds, each with its record (who made it,
the model, tier and rounds, the critic's verdict and scores, the period, a place on Earth, the sources, and the licence
of every reference photograph). Its front page is a browsing page: search with <kbd>/</kbd>, filter by group,
licence, period and model, sort, and switch between the gallery view (the featured entries) and everything. Every
entry has its own page with its still and the live construct one click away; the gallery's old addresses send you
on to it. Shared links show a picture and a line of text.

```sh
python3 scripts/database.py site --out ../database-site     # the database's pages, on your machine
python3 scripts/database.py add path/to/project --author "Your Name" --group "Buildings and places" --model "GPT-6.1 Sol"
python3 scripts/database.py check <id>                       # what the pull request's check runs
```

Entries are under CC BY 4.0 and may be used to train models; those that cannot be (the NetLogo-derived ones, the
Stortorget world, and a few proprietary ones, the author's own projects, shown on the site and nothing more) say so.
Contributions come as pull requests, each commit signed off. [The construct database](DATABASE.md)

<!-- PICTURE: the site's browsing page, gallery view, with the filters open; from the built site's index.html -->

## No gap the outside sees into

`construct check` now looks at every construct from about two hundred and forty directions all round, in each
period, and lists each gap the outside sees into (`shell-leak`): how wide and how high it is, from which directions
it shows, the parts on each side and what shows through. A niche, a porch or a notch is no gap; a pane of glass
closes its window. A real opening is declared on the part that frames it, `"opening": "door"` (or `window`,
`arcade`, `vent`, `hatch`, `court`), and is listed apart.

```sh
construct check examples/villa-savoye/scene.json
```

ends with a line such as `shell closure (finds gaps from 0.17 m, cell 0.067 m, 4.9 s): closed; 2 through declared
openings`. `check --summary` lists every `shell-leak` for the round to answer, and a reason in `defects.md` never
answers one: the gap is closed or the opening declared. `check --no-shell` leaves the check out.

In masterpiece rounds it is a gate: `rounds record` never keeps a version the outside sees into, or one the audit
fails; the critic's pick is recorded, the best round stays, and the gaps lead the ledger until a kept version is
clean. Every packet carries `around.png`, the solid view from sixteen directions, and, when there are gaps,
`shell.png`, each gap close up with the parts on each side marked. In a world, members that touch, or that share a
`building` key, are checked as one shell across their seam.

A part drawn only as lines that stands clear of every surface (a mast, a wire, a lamp post) warns `no-surface`,
says whether it is a mark that belongs on a surface or an object that needs a solid, and holds back a quality stop
until it is fixed or has its reason in `defects.md`.

<!-- PICTURE: a critic packet's shell.png, one gap close up with the parts on each side in magenta; from any round packet of a construct with a planted slit (testdata) -->

## Big worlds, whole and quick

A world's page now draws every part of every construct: no line or triangle cap switches it to an overview. Each
placement is a piece of the page with its own box, and a piece wholly outside the view is not drawn, which changes no
pixel. The page carries its numbers packed, so it is smaller and quicker to read. `construct build world.json --out
build --pieces` also writes `build/site/`, a folder any static web host serves, every file under 25 MiB: it draws at
once and fills in nearest the camera first, six pieces at a time. On Dresden, the single page shows its first picture
in 3.4 to 4.0 s; in pieces, in 1.0 to 1.5 s. A construct placed eight times or more (stalls, lamps, trees) is drawn
once for all its copies. [Worlds](WORLDS.md#limits)

## Take work anywhere

```sh
construct pack my-world --out my-world.zip      # one pack: every file with its checksum, each member's state, a HANDOFF.md
construct resume my-world.zip --into ~/work     # verified, upgraded if it is older, and paused where it was
construct budget my-world --rounds 6            # a round budget up front
```

A construct or a world, with its rounds, ledger, sources and decisions, goes to another agent, model, host or
workflow and goes on from where it was; a run that was going on resumes paused, never finished. When a run's time
runs out in the middle of a round, `construct rounds stop` closes it with the stop it would have recorded (or, with
no budget spent, `--reason` and "at the person's request"). [Portable work](PORTABLE.md)

## How it was made: rounds, time and tokens

`construct metrics <project> --html` shows a project's time and rounds, and, for the hosts you agree to, its tokens
and tool calls on Hermes, Claude Code, Codex and Antigravity, per round and per accepted round, the builder and
critic apart. Nothing is read before you say yes for a host (`construct metrics --usage on --host claude-code`), only
usage numbers are read, and nothing leaves the machine. In Hermes Desktop the same record is behind the info control
on every card and tile, **How it was made**.

The Hermes plugin is also prepared for Hermes Desktop's redesigned shell: a full-screen card, world editor or Evidence
Board starts below its taller window-drag band, so its header takes clicks; the Start buttons wait for the new chat
Hermes opens.

## Photographs are researched

A world, a measured world and a named subject now research every photograph, drawing and postcard of each building the agent can find online, with no question first and no licence filter, each saved with `construct fetch`, which records its source URL, and the date and licence added when known. Pictures you attach anchor the date and the views; say "only these photos" to keep it to yours. Each construct lists its faces (front, rear, left, right, roof, court) with the picture that shows each or `"inferred"`; `construct check` warns `face-inferred` for each guessed face, `check --summary` lists it for the round to answer, and the critic's packet names it, so a guessed front is never judged as researched. A cited face counts only when its photograph is saved in `dossier/photos/` and its `credits.json` entry lists that face; otherwise `check` warns `face-unshown`, and where no photograph exists `"inferred"` is the honest answer. Licences are enforced only on what is published: the database, a public pack and the repository's examples. [Historical mode](HISTORICAL.md#photographs-in-either-kind-of-world)

## Evidence is saved by tools

What a construct stands on is acquired by a tool; the agent only points at it, and `check` holds every claim to it.

`construct fetch <url> [<url> ...] --into <project>` saves an image (kept only if its bytes are a real JPEG, PNG, GIF or WebP, at most 20 MB, never replacing a file) in `dossier/photos/`, and a page (HTML, plain text, the text of a PDF where the standard library can read it) in `dossier/pages/` as a small text snapshot headed by its URL, the time and the sha256 of the response. It writes each entry itself, in `credits.json` or `pages/index.json`: the file, the page, when, the hashes, the size. The agent adds only what it saw (the faces, what it shows, the viewpoint, and the author, date and licence the page states). `check` warns `credit-unfetched` for an entry the tool did not write and `credit-altered` for a file changed since; a reason in defects.md answers neither. A file the user attached is saved the same way from its path. Without a network the command says the host must fetch, and how. [Historical mode](HISTORICAL.md#photographs-in-either-kind-of-world)

A verified fact now carries `quote`, the exact sentence or table row of its source, and `as_written` when the page writes the figure otherwise ("25.5 in" for 0.648 m). `check` warns `fact-unquoted` (no quote), `quote-missing` (the quote is not in the snapshot `fetch` saved of the source's page, compared ignoring case and spacing) and `number-not-in-quote` (the value is not in the quote, as written or converted between in, ft, mm, cm and m within 0.5%). No reason in defects.md answers them: fetch and quote, or grade the fact inferred. `dossier import` keeps a dossier fact's quote and lists each figure read in a source that no saved page backs. [Quoted facts](PROVENANCE.md#facts-not-only-parts)

On a clean background (a cut-out, plain white, or a grey gradient behind a coloured object), `construct trace-photo dossier/photos/front.jpg --out traces/body.json --mask mask.png` reads the outline from the pixels: deterministic, standard library only (PNG here, JPEG, GIF and WebP through the browser the review uses), with the photo's sha256 and every parameter recorded in the trace. A model's trace stays the way for a busy photo, and names the saved photo it was traced on. [Tracing](../construct_hologram/skill/references/tracing.md)

A traced outline (a profile, a path, a curve, a loft) now names its trace: `"basis": [..., {"kind": "trace", "file": "traces/body.json"}]` (the part stub `construct trace` writes carries it). `check` warns `traced-no-trace` for a part whose outline is traced but whose basis names no trace file in the project (a box or a cylinder sized from a drawing has no outline and needs none), `trace-unbacked` for a trace whose photo matches no picture saved in `dossier/photos/`, and with `--verify-traces` `trace-edited` for a `trace-photo` trace whose outline its tool, re-run with the recorded parameters, no longer gives. An outline placed by eye is inferred, whatever it cites.

A design built from real things can now say what each part rests on, in its `basis`: a fact **measured** from a source (`{"kind": "measured", "fact": ..., "scale": 1.5}`), a sourced **principle** quoted from its saved page (`{"kind": "principle", "source": ..., "note": ..., "quote": ...}`) or the design's own **decision** (`{"kind": "decision", "note": ...}`). `check` warns `principle-unquoted`; the legend (P) and the evidence board show the three kinds. [New things from real ones](for/invent-from-what-exists.md#say-what-each-part-rests-on)

## Smaller changes

- **A lens per view.** A view may carry `fov`, its field of view in degrees; stills, boards, films and Hermes use it
  (`construct world view --eye --target --fov`).
- **Short commands.** "make me a construct of …", "make me a world of …", "make me a measured world of …" and "then and
  now: …" start the flagship workflow; in Hermes, `/construct make|world|measured|then-and-now <it>`.
- **The flagship path by default.** A historical construct or a world of a real place is planned with its honest cost
  (2 to 4 hours of active work for a construct to this standard), in masterpiece rounds; **fast** is offered as a
  stated draft.
- **A second critic, when asked for.** `rounds start --confirm-family` holds an all-3 verdict until a critic of
  another model family agrees.
- **Copies almost free.** A construct may hold 8,192 copies (was 1,024) and 64,000 triangles (was 48,000).
