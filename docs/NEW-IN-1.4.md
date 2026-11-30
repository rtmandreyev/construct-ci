# What's new in 1.4, a walkthrough

1.4 is about **then and now**: a building as it was and as it is, as one construct, with every part saying how it is
known, competing readings of what is lost kept side by side, and a check against figures the build never saw. Two
finished then-and-nows ship with Construct to try it on: the Parthenon and the Temple of Apollo at Corinth. This page
goes through them on the command line, then in Hermes. The rules behind them are in
[Historical mode](HISTORICAL.md); the evidence board in [The Evidence Board](BOARD.md); the full list of changes in
the [changelog](../CHANGELOG.md).

In the commands below, `construct` is short for `python3 construct_hologram/cli.py` in a checkout of Construct.

- [Then and now with the shipped examples](#then-and-now-with-the-shipped-examples)
- [On the command line](#on-the-command-line)
- [In Hermes](#in-hermes)
- [What is in an example's folder](#what-is-in-an-examples-folder)
- [Photographs are researched](#photographs-are-researched)
- [Evidence is saved by tools](#evidence-is-saved-by-tools)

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

## Photographs are researched

A world, a measured world and a named subject now research every photograph, drawing and postcard of each building the agent can find online, with no question first and no licence filter, each saved with `construct fetch`, which records its source URL, and the date and licence added when known. Pictures you attach anchor the date and the views; say "only these photos" to keep it to yours. Each construct lists its faces (front, rear, left, right, roof, court) with the picture that shows each or `"inferred"`; `construct check` warns `face-inferred` for each guessed face, `check --summary` lists it for the round to answer, and the critic's packet names it, so a guessed front is never judged as researched. A cited face counts only when its photograph is saved in `dossier/photos/` and its `credits.json` entry lists that face; otherwise `check` warns `face-unshown`, and where no photograph exists `"inferred"` is the honest answer. Licences are enforced only on what is published: the database, a public pack and the repository's examples. [Historical mode](HISTORICAL.md#photographs-in-either-kind-of-world)

## Evidence is saved by tools

What a construct stands on is acquired by a tool; the agent only points at it, and `check` holds every claim to it.

`construct fetch <url> [<url> ...] --into <project>` saves an image (kept only if its bytes are a real JPEG, PNG, GIF or WebP, at most 20 MB, never replacing a file) in `dossier/photos/`, and a page (HTML, plain text, the text of a PDF where the standard library can read it) in `dossier/pages/` as a small text snapshot headed by its URL, the time and the sha256 of the response. It writes each entry itself, in `credits.json` or `pages/index.json`: the file, the page, when, the hashes, the size. The agent adds only what it saw (the faces, what it shows, the viewpoint, and the author, date and licence the page states). `check` warns `credit-unfetched` for an entry the tool did not write and `credit-altered` for a file changed since; a reason in defects.md answers neither. A file the user attached is saved the same way from its path. Without a network the command says the host must fetch, and how. [Historical mode](HISTORICAL.md#photographs-in-either-kind-of-world)

A verified fact now carries `quote`, the exact sentence or table row of its source, and `as_written` when the page writes the figure otherwise ("25.5 in" for 0.648 m). `check` warns `fact-unquoted` (no quote), `quote-missing` (the quote is not in the snapshot `fetch` saved of the source's page, compared ignoring case and spacing) and `number-not-in-quote` (the value is not in the quote, as written or converted between in, ft, mm, cm and m within 0.5%). No reason in defects.md answers them: fetch and quote, or grade the fact inferred. `dossier import` keeps a dossier fact's quote and lists each figure read in a source that no saved page backs. [Quoted facts](PROVENANCE.md#facts-not-only-parts)

On a clean background (a cut-out, plain white, or a grey gradient behind a coloured object), `construct trace-photo dossier/photos/front.jpg --out traces/body.json --mask mask.png` reads the outline from the pixels: deterministic, standard library only (PNG here, JPEG, GIF and WebP through the browser the review uses), with the photo's sha256 and every parameter recorded in the trace. A model's trace stays the way for a busy photo, and names the saved photo it was traced on. [Tracing](../construct_hologram/skill/references/tracing.md)

A traced outline (a profile, a path, a curve, a loft) now names its trace: `"basis": [..., {"kind": "trace", "file": "traces/body.json"}]` (the part stub `construct trace` writes carries it). `check` warns `traced-no-trace` for a part whose outline is traced but whose basis names no trace file in the project (a box or a cylinder sized from a drawing has no outline and needs none), `trace-unbacked` for a trace whose photo matches no picture saved in `dossier/photos/`, and with `--verify-traces` `trace-edited` for a `trace-photo` trace whose outline its tool, re-run with the recorded parameters, no longer gives. An outline placed by eye is inferred, whatever it cites.

A design built from real things can now say what each part rests on, in its `basis`: a fact **measured** from a source (`{"kind": "measured", "fact": ..., "scale": 1.5}`), a sourced **principle** quoted from its saved page (`{"kind": "principle", "source": ..., "note": ..., "quote": ...}`) or the design's own **decision** (`{"kind": "decision", "note": ...}`). `check` warns `principle-unquoted`; the legend (P) and the evidence board show the three kinds. [New things from real ones](for/invent-from-what-exists.md#say-what-each-part-rests-on)
