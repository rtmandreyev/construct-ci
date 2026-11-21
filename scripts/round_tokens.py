#!/usr/bin/env python3
"""What one builder round of a world member sends a model, today and with the lean round (finding 52), measured
without any model, on real members' run folders (read only: each is copied to a temporary folder first).

    python3 scripts/round_tokens.py <run folder> [<run folder> ...] [--json out.json]

Today (the skill before the brief), a member's builder works in one long resumed session. Each round it reads the
skill's instructions once per session, then `rounds status`, the whole ledger, the whole scene, `check`, the
two renders the skill names (opened, so kept in the context) and `record`'s report; every turn re-reads all of it,
and every earlier round's too. The lean round starts a fresh session from brief.md: the instructions again, the
brief, the scene's index and the parts its items name (`rounds parts`), `check --summary`, two short text answers from a side call
about the renders, and `record`'s report; nothing carried from earlier rounds.

Text is counted at 4 characters a token; a picture at GPT's high-detail rate (85 + 170 per 512-pixel tile after
fitting 2048 and 768: Prague's Sol), with Claude's (pixels / 750, fitted to 1568) beside it. The critic's packet is
the same in both (a fresh blind critic, unchanged) and is shown apart. The run's own metrics.json, when it has one,
gives the measured re-read tokens, and the implied turns a round under the "today" model.
"""
import argparse, io, json, math, os, shutil, struct, subprocess, sys, tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from construct_hologram import brief, rounds  # noqa: E402

SKILL = ROOT / "construct_hologram" / "skill"
SIDE_ANSWER_TOKENS = 150   # a side call's answer about the renders: a few lines of text, asked twice a round
WINDOW = 272_000           # a resumed session is compacted near its window: today's context never grows past it


def tok(text):
    return math.ceil(len(text) / 4)


def dims(p):
    b = Path(p).read_bytes()[:65536]
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", b[16:24])
    if b[:2] == b"\xff\xd8":
        i = 2
        while i < len(b) - 9:
            if b[i] != 0xFF:
                i += 1
                continue
            m, n = b[i + 1], struct.unpack(">H", b[i + 2:i + 4])[0]
            if m in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", b[i + 5:i + 9])
                return w, h
            i += 2 + n
    return 0, 0


def img_gpt(w, h):
    if not w:
        return 0
    k = min(1.0, 2048 / max(w, h)); w, h = w * k, h * k
    k = min(1.0, 768 / min(w, h)); w, h = w * k, h * k
    return 85 + 170 * math.ceil(w / 512) * math.ceil(h / 512)


def img_claude(w, h):
    if not w:
        return 0
    k = min(1.0, 1568 / max(w, h), math.sqrt(1.15e6 / (w * h))); return math.ceil(w * k * h * k / 750)


def copy_run(src, dst):
    """The files a round reads, copied (the pack stays read-only); the run set running so its brief shows a round."""
    st = json.loads((src / "state.json").read_text())
    dst.mkdir(parents=True)
    scene = (src / st["scene"]).resolve()
    for f in ("state.json", "ledger.json", "rounds.md", "defects.md"):
        if (src / f).is_file():
            shutil.copy2(src / f, dst / f)
    sc_dst = (dst / st["scene"]).resolve()
    sc_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(scene, sc_dst)
    mat = scene.with_name(scene.stem + ".materials.json")
    if mat.is_file():
        shutil.copy2(mat, sc_dst.with_name(mat.name))
    best = st.get("best_round")
    if best and (src / "checkpoints" / ("round-%02d" % best)).is_dir():
        (dst / "checkpoints").mkdir()
        os.symlink(src / "checkpoints" / ("round-%02d" % best), dst / "checkpoints" / ("round-%02d" % best))
    st.update(status="running", stop=None, step="recorded")
    (dst / "state.json").write_text(json.dumps(st))
    for f in dst.rglob("*"):
        if f.is_file() and not f.is_symlink():
            os.chmod(f, 0o644)
    return st, sc_dst


def cli(*args):
    r = subprocess.run([sys.executable, "-m", "construct_hologram", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout + r.stderr


def round_sections(rounds_md):
    """rounds.md's sections, one a round: record's report of each round, as the builder saw it."""
    out, cur = [], []
    for line in rounds_md.splitlines():
        if line.startswith("## Round ") and cur:
            out.append("\n".join(cur)); cur = []
        cur.append(line)
    if cur:
        out.append("\n".join(cur))
    return [s for s in out if s.startswith("## Round ")]


def measure(src):
    src = Path(src).resolve()
    tmp = Path(tempfile.mkdtemp(prefix="round-tokens-"))
    try:
        st, scene = copy_run(src, tmp / "run")
        run = tmp / "run"
        led_text = (run / "ledger.json").read_text()
        scene_text = scene.read_text()
        status_text = cli("rounds", "status", "--dir", str(run))
        check_text = cli("check", str(scene))   # the skill: `check` until clean
        check_lean = cli("check", str(scene), "--summary")
        brief_text = brief.text(run)
        work = brief.items(rounds.ledger(run))
        parts_text = "\n".join("\n".join(brief.parts(run, item=i["id"])) for i in work)
        index_text = "\n".join(brief.parts(run, index=True))   # read once a round, to find the parts nearby
        secs = round_sections((src / "rounds.md").read_text()) if (src / "rounds.md").is_file() else []
        record_tok = round(sum(tok(s) for s in secs) / len(secs)) if secs else 0
        best = st.get("best_round")
        cp = src / "checkpoints" / ("round-%02d" % best) if best else None
        shown = [cp / n for n in ("sheet-views.png", "solid.png") if cp and (cp / n).is_file()]   # the two the skill names
        img = {"gpt": sum(img_gpt(*dims(p)) for p in shown), "claude": sum(img_claude(*dims(p)) for p in shown)}
        instr = tok((SKILL / "SKILL.md").read_text()) + tok((SKILL / "references" / "rounds.md").read_text())
        pk = src / "packets" / ("round-%02d" % best) if best else None
        packet = None
        if pk and pk.is_dir():
            files = [f for f in pk.rglob("*") if f.is_file()]
            packet = {"text": sum(tok(f.read_text(errors="replace")) for f in files if f.suffix in (".md", ".json", ".txt")),
                      "images_gpt": sum(img_gpt(*dims(f)) for f in files if f.suffix.lower() in (".png", ".jpg", ".jpeg")),
                      "images": sum(1 for f in files if f.suffix.lower() in (".png", ".jpg", ".jpeg"))}
        today_round = {"status": tok(status_text), "ledger": tok(led_text), "scene": tok(scene_text),
                       "check": tok(check_text), "renders": img["gpt"], "record": record_tok}
        lean_round = {"brief": tok(brief_text), "index": tok(index_text), "parts": tok(parts_text), "check": tok(check_lean),
                      "side_answers": 2 * SIDE_ANSWER_TOKENS, "record": record_tok}
        n = max(1, len(st.get("history") or []))
        t_round, l_round = sum(today_round.values()), sum(lean_round.values())
        # the context every turn re-reads at round k: today the session's instructions and every round so far;
        # lean the instructions and this round's own material
        today_ctx = [min(WINDOW, instr + k * t_round) for k in range(1, n + 1)]
        lean_ctx = [instr + l_round] * n
        out = {"member": src.parent.name if src.name == "run" else src.name, "rounds": n, "items_this_round": [i["id"] for i in work],
               "instructions": instr, "today_round": today_round, "lean_round": lean_round,
               "today_round_total": t_round, "lean_round_total": l_round,
               "today_context_last_round": today_ctx[-1], "lean_context_last_round": lean_ctx[-1],
               "rereads_ratio": round(sum(today_ctx) / sum(lean_ctx), 1),
               "renders_claude": img["claude"], "packet_unchanged": packet,
               "scene_bytes": len(scene_text.encode()), "parts_in_scene": len(json.loads(scene_text).get("parts") or [])}
        m = src / "metrics.json"
        if m.is_file():
            mt = json.loads(m.read_text()).get("tokens") or {}
            if mt.get("cached"):
                out["measured"] = {k: mt.get(k) for k in ("new", "cached", "output")}
                out["implied_turns_a_round_today"] = round(mt["cached"] / sum(today_ctx), 1)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    global WINDOW
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--window", type=int, default=WINDOW, help="the context a resumed session is compacted at (tokens)")
    a = ap.parse_args(argv)
    WINDOW = a.window
    res = [measure(r) for r in a.runs]
    for r in res:
        print("%s: %d rounds, scene %d parts (%d KB); items this round %s" % (
            r["member"], r["rounds"], r["parts_in_scene"], r["scene_bytes"] // 1024, ",".join(r["items_this_round"]) or "none"))
        print("  a round's own material: today %d tokens %s; lean %d tokens %s" % (
            r["today_round_total"], r["today_round"], r["lean_round_total"], r["lean_round"]))
        print("  context each turn re-reads in the last round: today %d (compacted at %d), lean %d (instructions %d); "
              "over the run %sx" % (r["today_context_last_round"], WINDOW, r["lean_context_last_round"], r["instructions"],
                                     r["rereads_ratio"]))
        if r.get("measured"):
            print("  measured (metrics.json): %s; the today model implies %s turns a round" % (r["measured"], r["implied_turns_a_round_today"]))
        if r.get("packet_unchanged"):
            print("  the critic's packet (unchanged): %s" % r["packet_unchanged"])
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    main()
