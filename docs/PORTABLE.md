# Portable work: pack, resume, budgets

Any construct or world can be packed whole and taken up later by a different agent, provider, harness or workflow
with nothing lost: a world of thirty buildings handed to another model months from now, one building given to a
second agent, a run moved from one host to another.

```bash
construct pack prague-square --out prague.zip --attach PRAGUE-STATE.md
construct resume prague.zip --into ~/work
construct budget prague-square --rounds 60
```

## `construct pack <project|world>`

`--out X.zip` writes a zip, `--out DIR` a folder (default: `<name>.construct-pack.zip` in the current folder). In Hermes the
default is `<data>/packs/<name>-<time to the microsecond>.construct-pack.zip`: two packs made in the same second
each get their own name, and an existing pack is never overwritten.
Packing only reads: nothing in the source changes, and a pack is never written inside what it packs.

**A world's members not placed yet.** A world's pack holds its placed members' projects. Members built for it and
not placed yet (a placeholder stands in) come too when the world plans them, `construct world record <world>
--members a,b` (kept as `authoring.members`; the world's budget counts them), or when the pack names them:
`--with NAME` (a project beside the world, or a path; repeatable) and `--with-glob 'prague-christmas-2023-*'`. They
are packed beside the world as `members/<name>/`, show in HANDOFF.md as "not placed yet" with their own state, and
resume restores them beside the world like the placed ones.

**Nothing related is left out silently.** A project beside the world that looks like part of it (its name shares
the world's first two words or more, or its project.json records it as built for this world) but is not in the pack
is named in a WARNING when packing, and in HANDOFF.md under "Not in this pack, though they look related". It is
never taken in without being named.

| in the pack | what it is |
|---|---|
| `manifest.json` | the pack's format and version; the engine's version, commit and contract; a sha256, size and time for every file; the state of the project and, for a world, of each member; the sources with their rights; the decisions recorded; the budget; the usage so far; the attachments; what was left out |
| `HANDOFF.md` | written for whoever resumes, human or model: how to resume, where each run stands, the next action for each, open warnings and ledger items, sources and rights, decisions, usage, attachments |
| `project/` | the project's (or the world's) folder as it is |
| `members/<name>/` | a world: each member's own project, where its rounds ran (the world's `constructs/` holds only copies); and the members not placed yet that the world plans or the pack names |
| `attachments/` | notes given with `--attach` |

**Each member's state** (also the project's own): rounds recorded, the best round and its scores, the run's step and
round, open ledger items, the audit's warnings by code, the solid-view warnings still open without a reason, the
next action as a command, and the status:

| status | means |
|---|---|
| accepted | the run stopped on a quality stop (every criterion at 3) |
| placed | the run ended on its round cap or a time ceiling: in the world as it stands (outside a world: `finished`) |
| in progress | the run is going on |
| paused | `rounds pause`, or resumed from a pack and not yet taken up |
| plateaued | rounds in a row that did not beat the best |
| budget-blocked | paused at its budget |
| not started | no rounds yet |

A member placed from a construct the engine or the gallery ships is `placed` and not packed (it ships with
Construct); one whose source is not on this machine travels as the world's copy only, and the manifest says so.

**Notes are carried, never interpreted.** Text files at a packed folder's top that are not Construct's own (a
coordinator's `PRAGUE-STATE.md`, `notes.md`) and every `--attach` file travel byte for byte and are listed as
attachments; Construct does not read them for meaning.

**Left out, and said so:** what can be made again from what the pack holds: `builds/`, `review/`, `exports/`,
`films/`, `stills/`, `kit/`, `work/`, `metrics.html`, caches and half-written temporary files, and links. The
checkpoints and packets (the run's memory) are always kept. The manifest lists every path left out, why, and its size.

**Usage so far** is the opt-in usage as recorded in `metrics.json` (or read at packing while usage is on); with usage
off, only the time and the rounds.

A run kept in a folder of its own inside the project (`construct rounds start scene.json --dir run`: state.json,
ledger.json and rounds.md in `run/`, the scene and budget.json at the top) is found where it is: the pack's status,
its next action (`--dir <project>/run`), the budget's rounds and the resumed run's `rounds status` all read it there.

**A world run in a pack.** Each member's run carries its `brief.md`, the next round's short brief that `rounds
record` writes (what the round must fix, at most four ledger items, the files and the steps); `construct rounds brief
--dir <run>` writes it again after a resume, and a fresh builder session starts the round from it
([WORLDS.md](WORLDS.md), a lean round). The world's `schedule.json` (the scheduler's switches, its guard and the
builders it was told were started) travels with the world. After `resume`, the members are projects beside the world:
`construct world schedule <world> --runs '../*,../*/run'` says what to start, once the builders recorded as started on
the other machine are freed (`--free a,b`: nothing of theirs runs here). Each run resumes paused, as above.

## `construct resume <pack>`

1. Every file is checked against the manifest: a changed, missing or added file refuses the whole pack, before
   anything is written.
2. A pack made by a newer Construct (or in a newer pack format) is refused: update Construct to resume it.
3. A pack from an older Construct is upgraded through the engine's migrations (the Tessera-era format ids, a version
   1 rounds state), after a backup of the restored files in `<into>/.construct-backup-<time>/` that is verified
   against the manifest first; the migrated files are listed.
4. The project is restored as `<into>/<name>/` (default: the current folder) and, for a world, each member's
   project beside it, as a projects folder holds them; nothing existing is overwritten. A world's copies are pointed
   at their members' new places, so `world refresh` finds them.
5. The pack's `HANDOFF.md` and its `attachments/` are written into the restored project (the world's folder for a
   world), so whoever is given only the folder sees them: byte for byte, never read for meaning. Notes that were
   in a folder come back where they were. Packing it again writes a new handoff (the old one is left out) and
   carries `attachments/` along.
6. It prints the handoff, the attachments and where to start: `construct rounds status --dir <folder>` for each
   run, and its next action.

**One member alone.** `construct resume <world pack> --member <name> --into <folder>` restores only that member of a
world's pack, as `<folder>/<name>/`: its files checked against the manifest (the rest of the pack is not read), the
pack's handoff and attachments beside it, its run resumed paused as below. A name not in the pack is refused with
the members it has. Prague's one house came back in seven seconds as 51 MB, against the whole pack's 8 GB.

**A run that was going on resumes paused, never finished.** It gets a `resumed.json` beside its state; its first
`rounds` command (`rounds status`) takes it up: the time since it was packed is not counted, and `status` says it was
resumed. Every other file is as it was packed.

## `construct budget <project|world>`

```bash
construct budget house --rounds 12
construct budget prague-square --rounds 60 --tokens 40000000
construct budget house             # what is spent against it
construct budget house --clear
```

No budget unless the user sets one; it is kept as `budget.json` in the folder and travels with a pack. Rounds count
the recorded rounds; a world's budget counts its members' runs (each member's own project, or its copy where the
rounds ran there) and the world's own. Tokens are the opt-in usage: a token budget is set only while usage is on
(`construct metrics --usage on`), and while usage is off it is not checked (status says so).

The rounds check it before each round (after `rounds record`) and at packet time. At the limit the run is
**paused**, never stopped: its status is `paused`, the reason and the resume point (round and step) are recorded in
its state and in `rounds.md`, and `rounds packet` refuses with them. Only the person raises a budget; then `rounds
status` resumes the run. `rounds status` and `world list` show what is spent against each budget that governs the
run; Hermes Desktop's metrics show it too.

## Every surface

| | pack | resume | budget |
|---|---|---|---|
| command line | `construct pack` | `construct resume` | `construct budget` |
| MCP | `construct_rounds` action `pack` (a world's planned members come with it) (written to `packs/` in the output folder) | action `resume` with `pack` | action `budget` with `budget_rounds` / `budget_tokens` / `clear_budget` |
| Hermes | `construct_command` `["pack"]` (written to the plugin's data folder; `--with`, `--with-glob`; `construct_world` record `members` plans them) | `["resume", "<pack>"]` (restored as projects) | `["budget", "--rounds", "N"]` |
