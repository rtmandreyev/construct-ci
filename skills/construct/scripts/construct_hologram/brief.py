"""A round's brief: what one round must fix, the ledger items, the paths and the steps, in a short file a fresh
builder session starts from. A world of many members built in long resumed sessions re-read their whole history
every turn (Prague: 4,848 M cached tokens against 147 M new; finding 52); a round started fresh from this brief
carries none of it. The quality rules are the run's own and unchanged: at most four ledger items a round, one fresh
blind critic, the stop rules.

`rounds record` (and `rounds start`) write `brief.md` beside the run's state; `construct rounds brief` writes it again
and prints it; `construct rounds parts --item D3` prints only the scene parts an item names (a summarised read of
the scene instead of the whole file).
"""
import json
import os
from pathlib import Path

from . import rounds

BRIEF = "brief.md"
TITLE_MAX, FIX_MAX, TRIED_MAX = 220, 320, 160
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
CLI = "construct"  # the engine's command line; in Hermes, the construct_command tool


def _cut(text, n):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[:n - 1].rstrip() + "..."


def items(led, n=rounds.MAX_ITEMS):
    """The items this round works on: the ledger's own order (regressions, then open items by severity and age),
    at most the run's limit."""
    return [i for i in rounds._sorted(led["items"]) if i["status"] in ("regressed", "open")][:n]


def _rel(folder, path):
    try:
        return os.path.relpath(path, folder)
    except ValueError:
        return str(path)


def _images(folder, rd):
    d = Path(folder) / "checkpoints" / ("round-%02d" % rd) if rd else None
    if not d or not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if p.suffix.lower() in IMAGE_EXT)


def text(folder):
    """The brief, as Markdown."""
    folder = Path(folder).resolve()
    st, led = rounds.state(folder), rounds.ledger(folder)
    scene = folder / st["scene"]
    try:
        doc = json.loads(scene.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    work = items(led)
    hist = st.get("history") or []
    last = hist[-1] if hist else None
    best = st.get("best_round")
    lim = st.get("limit_seconds")
    left = "%d active minutes left" % max(0, (lim - st.get("active_seconds", 0)) // 60) if lim else "no time ceiling"
    d = "--dir %s" % folder
    out = ["# Round %d brief: %s" % (st["round"], _cut(doc.get("title") or doc.get("id") or st["scene"], 120)), ""]
    out.append("Run `%s` (%s), round %d of %s, best round %s; %s; status %s%s." % (
        folder.name, st["tier"], st["round"], st.get("max_rounds") or "no cap", best if best is not None else "none yet",
        left, st["status"], " (%s)" % st["stop"] if st.get("stop") else ""))
    if last:
        out.append("Last round (%d): %s%s." % (last["round"], "kept, now the best" if last.get("kept") else "lost, reverted to the best",
                                               "; the critic's verdict: %s" % last["verdict"] if last.get("verdict") else ""))
    if st["status"] != "running":
        out += ["", "This run is %s: no round to work on. `%s rounds status %s` says what comes next." % (st["status"], CLI, d)]
        return "\n".join(out) + "\n"
    out += ["", "## Fix this round (at most %d ledger items, the ledger's own order)" % rounds.MAX_ITEMS]
    if not work:
        out.append("- No open item. Look at the solid view (a side call, below) and the critic's last requests in "
                   "`%s rounds status %s`." % (CLI, d))
    for i in work:
        parts = ", ".join(i.get("parts") or []) or "no part named"
        tried = i.get("rounds_attempted") or 0
        out.append("- **%s** (%s, %s, %s; parts: %s%s): %s" % (
            i["id"], i["status"], i["severity"], i["criterion"], parts,
            "; tried in %d rounds" % tried if tried else "", _cut(i["title"], TITLE_MAX)))
        if i.get("fix"):
            out.append("  Fix: " + _cut(i["fix"], FIX_MAX))
        if tried >= 2 and i.get("history"):
            out.append("  Last time: " + _cut(i["history"][-1], TRIED_MAX) + " Try a different fix.")
    open_rest = sum(1 for i in led["items"] if i["status"] in ("regressed", "open")) - len(work)
    limits = sum(1 for i in led["items"] if i["status"] == "known-limit")
    if open_rest or limits:
        out.append("(%d more open item%s wait for later rounds; %d known limit%s.)" % (
            open_rest, "" if open_rest == 1 else "s", limits, "" if limits == 1 else "s"))
    if work:   # where the items' parts sit, so a fresh builder does not go looking for them
        try:
            from . import scene as scene_mod
            g = scene_mod.compile_scene(doc)
            gp = {p["id"]: p for p in g["parts"]}
            sp = {p["id"]: p for p in doc.get("parts") or []}
        except Exception:   # a scene that does not compile: the check says why; the brief still names the items
            gp, sp = {}, {}
        rows = []
        for i in work:
            for pid in (i.get("parts") or [])[:12]:
                b = (gp.get(pid) or {}).get("instances") or []
                if not b:
                    continue
                lo = [min(x["min"][k] for x in b) for k in range(3)]
                hi = [max(x["max"][k] for x in b) for k in range(3)]
                rows.append("- `%s` (%s; %s, %s%s): centre %s, size %s m" % (
                    pid, i["id"], (sp.get(pid) or {}).get("role", "?"), ((sp.get(pid) or {}).get("shape") or {}).get("type", "?"),
                    ", %d copies" % len(b) if len(b) > 1 else "",
                    [round((lo[k] + hi[k]) / 2, 2) for k in range(3)], [round(hi[k] - lo[k], 2) for k in range(3)]))
        if rows:
            out += ["", "## Where the items' parts sit (x, y up, z; metres)"] + rows[:40]
    out += ["", "## Files (read only what an item needs)",
            "- Scene: `%s`. Never read it whole: `%s rounds parts %s --item <id>` prints the parts an item names, "
            "`--part <id>` one part, `--match <text>` the parts whose id has it, `--index` one short line a part."
            % (_rel(folder, scene), CLI, d)]
    defects = folder / "defects.md"
    out.append("- Accepted warnings: `%s`%s." % (_rel(folder, defects), "" if defects.is_file() else " (none yet)"))
    refs = st.get("references") or []
    if refs:
        out.append("- References (%d): `%s`%s." % (len(refs), "`, `".join(refs[:6]), ", ..." if len(refs) > 6 else ""))
    imgs = _images(folder, best)
    if imgs:
        out.append("- The best round's pictures: `checkpoints/round-%02d/` (%s)." % (best, ", ".join(imgs[:8]) + (", ..." if len(imgs) > 8 else "")))
    out += ["", "## Steps",
            "1. For each item: read its parts, edit, then `%s rounds change <id> \"what changed\" %s`." % (CLI, d),
            "   Edit with construct's own edit (in Hermes, construct_edit: operations by part, `{\"op\": \"set\", "
            "\"part\": \"<id>\", \"field\": \"shape.height\", \"value\": 3.2}`, `{\"op\": \"move\", \"part\": \"<id>\", "
            "\"by\": [0, 0.1, 0]}`, or by path; `dry_run` first when unsure): it checks every step and answers with only "
            "what changed. Never rewrite scene.json with a script or by hand.",
            "2. `%s check %s --summary` until clean; answer every warning it lists under `answer` with a fix or a line in "
            "defects.md (`- <part> (<code>): <reason>`)." % (CLI, scene),
            "3. `%s review %s --out %s --summary`, then look at its `sheet-solid.png` and `solid.png` through a side "
            "call (below)." % (CLI, scene, folder / "review"),
            "4. `%s rounds packet %s`; give the packet folder to ONE fresh critic and nothing else; "
            "`%s rounds record answer.json %s`." % (CLI, d, CLI, d),
            "5. Report the round as `record` prints it, then end this session: the next round starts fresh from the "
            "new `%s`." % BRIEF,
            "", "## A lean round",
            "- Start from this brief alone. Do not open rounds.md, ledger.json, state.json, earlier packets or answers: "
            "what this round needs is above.",
            "- Pictures: never open a render in this session. Ask a short side call a question about named images, "
            "and nothing else: in Hermes, delegate_task with toolsets [\"vision\"] and the goal `Look only at <the "
            "image paths>. Answer in at most 8 lines: <one question>. Read no other file and use no other tool.` Only "
            "its text comes back.",
            "- Everything this round needs is in this brief: do not read the engine's source, its --help or its tool "
            "descriptions.",
            "- Files: read slices (`rounds parts`, `check --summary`), never whole files, and paste nothing whole.",
            "- If the session grows long before the packet (about half the context window), compact, or write what is "
            "done to a note beside the run and start a fresh session from this brief and the note.",
            "- The rules do not change: at most %d items, a fresh blind critic, the stop rules, the same effort." % rounds.MAX_ITEMS]
    return "\n".join(out) + "\n"


def write(folder):
    """Write `brief.md` in the run's folder; return its path."""
    p = Path(folder) / BRIEF
    p.write_text(text(folder), encoding="utf-8")
    return p


def parts(folder, ids=(), item=None, match=None, index=False):
    """A summarised read of the run's scene: the parts named (by id, by a ledger item, by a piece of their id), each
    as one compact JSON line; or with index, one short line a part."""
    folder = Path(folder)
    st = rounds.state(folder)
    doc = json.loads((folder / st["scene"]).read_text(encoding="utf-8"))
    ps = doc.get("parts") or []
    if index:
        rows = []
        for p in ps:
            sh = p.get("shape") or {}
            rows.append("%s  %s %s%s" % (p["id"], p.get("role", ""), sh.get("type", ""),
                                          " x%d" % p["repeat"]["count"] if isinstance(p.get("repeat"), dict) and p["repeat"].get("count") else ""))
        return rows
    want = set(ids)
    if item:
        led = rounds.ledger(folder)
        hit = [i for i in led["items"] if i["id"] == item]
        if not hit:
            raise rounds.RoundsError("no ledger item %s" % item)
        want |= set(hit[0].get("parts") or [])
    sel = [p for p in ps if p["id"] in want or (match and match in p["id"])]
    missing = sorted(want - {p["id"] for p in sel})
    rows = [json.dumps(p, ensure_ascii=False, separators=(",", ":")) for p in sel]
    if missing:
        rows.append("(not in the scene: %s)" % ", ".join(missing))
    return rows
