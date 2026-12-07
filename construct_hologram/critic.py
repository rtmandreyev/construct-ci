"""The independent critic: fresh eyes on a construct, beside the real thing.

An author grading its own work is lenient (seen in live runs: two unfinished castles graded
"good"). The critic is someone else, a subagent, a delegated task or a second model call with a
fresh context, that sees only the request, the identity checklist, the reference photos and
renders taken from the matching views, and answers a `construct-critique`:

    {"format": "construct-critique", "version": 1, "scene_sha256": "<from the packet>",
     "scores": {"silhouette": 2, ...every criterion 0..3},
     "checklist": [{"feature": "periscope roof channel", "present": true, "quality": 2, "comment": "..."}],
     "defects": [{"rank": 1, "severity": "critical", "criterion": "proportions", "parts": ["body"],
                  "view": "side", "problem": "...", "fix": "..."}],
     "verdict": "improve"}

The verdict is recomputed here from the scores, the defects and the checklist, so a critic can
not call something outstanding that its own scores do not support: outstanding is every score
3, no critical or major defect and every checklist feature present at quality 3; good is every
score at least 2 and no critical defect; anything else is improve. Recording a critique writes
`authoring.critic` (bound to the scene's hash) and, for good or outstanding, the outcome; the
author can never write those outcomes without it (the audit's `self-graded`).
"""

import json
from pathlib import Path

from . import tiers

FORMAT = "construct-critique"
VERSION = 1
SEVERITIES = ("critical", "major", "minor")
VIEWS = ("front", "side", "back", "top", "three-quarter", "hero")


class CriticError(Exception):
    pass


KEYS = {"format", "version", "scene_sha256", "scores", "checklist", "defects", "verdict", "summary", "notes"}


def validate_items(doc):
    from . import scene as scene_mod
    c = scene_mod._Check()
    if not c.keys(doc, KEYS, {"format", "version", "scene_sha256", "scores", "defects", "verdict"}, "scene"):
        return c.items
    if "notes" in doc:   # the critic's own notes beside its judgement
        c.text(doc["notes"], "scene.notes", 4000)
    if doc.get("format") != FORMAT:
        c.err("scene.format", "must be %r" % FORMAT, "choice")
    if not (isinstance(doc.get("scene_sha256"), str) and len(doc["scene_sha256"]) == 64):
        c.err("scene.scene_sha256", "copy the scene hash from the packet", "type")
    sc = doc.get("scores")
    if c.keys(sc, set(tiers.CRITERIA), set(tiers.CRITERIA), "scene.scores") and all(k in sc for k in tiers.CRITERIA):
        for k in tiers.CRITERIA:
            c.num(sc[k], "scene.scores." + k, 0, 3, True)
    for i, item in enumerate(doc.get("checklist", []) if isinstance(doc.get("checklist", []), list) else []):
        w = "scene.checklist[%d]" % i
        if c.keys(item, {"feature", "present", "quality", "comment"}, {"feature", "present"}, w):
            if not isinstance(item.get("present"), bool):
                c.err(w + ".present", "expected true or false")
            if "quality" in item:
                c.num(item["quality"], w + ".quality", 0, 3, True)
    defects = doc.get("defects")
    if not isinstance(defects, list):
        c.err("scene.defects", "expected a ranked list (empty when there is nothing to fix)", "type")
        defects = []
    for i, d in enumerate(defects):
        w = "scene.defects[%d]" % i
        if c.keys(d, {"rank", "severity", "criterion", "parts", "view", "problem", "fix"},
                  {"rank", "severity", "problem", "fix"}, w):
            c.choice(d.get("severity"), SEVERITIES, w + ".severity")
            if "criterion" in d:
                c.choice(d["criterion"], tiers.CRITERIA, w + ".criterion")
            c.text(d.get("problem"), w + ".problem", 1500)
            c.text(d.get("fix"), w + ".fix", 1500)
    c.choice(doc.get("verdict"), tiers.VERDICTS, "scene.verdict")
    if isinstance(sc, dict) and isinstance(defects, list):  # a score below 3 names what is wrong
        cited = {d.get("criterion") for d in defects if isinstance(d, dict)}
        for k in tiers.CRITERIA:
            if isinstance(sc.get(k), int) and sc[k] < 3 and k not in cited:
                c.err("scene.scores." + k, "a score below 3 must cite a defect for %s (a defect with \"criterion\": "
                      "\"%s\"); a score with no named defect is noise" % (k, k), "rule")
    return c.items


def verdict(doc):
    """The verdict the scores, defects and checklist support (a critic's claim is not enough)."""
    low = min(doc["scores"].values())
    sev = {d.get("severity") for d in doc.get("defects", [])}
    checks = doc.get("checklist", [])
    if low == 3 and not sev & {"critical", "major"} and all(
            i.get("present") and i.get("quality", 3) == 3 for i in checks):
        return "outstanding"
    if low >= 2 and "critical" not in sev and all(i.get("present") for i in checks):
        return "good"
    return "improve"


def ranked(doc, top=None):
    order = {s: k for k, s in enumerate(SEVERITIES)}
    out = sorted(doc.get("defects", []), key=lambda d: (order.get(d.get("severity"), 9), d.get("rank", 99)))
    return out[:top] if top else out


def defects_text(doc, top=5):
    """The ranked defects as the author's next instruction."""
    lines = ["An independent critic compared your construct with the references (verdict: %s; lowest score %d)."
             % (verdict(doc), min(doc["scores"].values())),
             "Fix these, most severe first, then send the whole corrected JSON object:"]
    for i, d in enumerate(ranked(doc, top), 1):
        where = " / ".join(x for x in (d.get("view"), ", ".join(d.get("parts", []))) if x)
        lines.append("%d. [%s%s] %s Fix: %s" % (i, d["severity"], (" " + where) if where else "", d["problem"], d["fix"]))
    missing = [i["feature"] for i in doc.get("checklist", []) if not i.get("present")]
    if missing:
        lines.append("Missing identity features: %s." % ", ".join(missing))
    return "\n".join(lines)


def record(scene, doc, model=None, round=None):
    """Write the critique into the scene's authoring block; returns (scene, verdict). `round`: the improvement run's
    round (else the count of critiques this scene has had)."""
    items = validate_items(doc)
    if items:
        from . import scene as scene_mod
        raise CriticError("not a valid critique:\n" + "\n".join("%s: %s" % (scene_mod.named(i["where"], "critique"), i["message"])
                                                                 for i in items))
    if doc["scene_sha256"] != tiers.critic_hash(scene):
        raise CriticError("the critique is for another version of this scene: build a new packet and critique again")
    v = verdict(doc)
    from . import compare as compare_mod
    from . import params
    full = params.expand({k: x for k, x in scene.items() if k != "authoring"}) if params.is_params(scene) else scene
    current = tiers.critic_hash(scene)
    passing = [cp for cp in (scene.get("authoring") or {}).get("compare", [])
               if cp.get("pass") and cp.get("scene_sha256") == current]
    if v == "outstanding" and compare_mod.needs_likeness(full) and not passing:
        v = "good"  # "recognisable exactly" is measured, not only seen: compare first
    a = dict(scene.get("authoring") or {"tier": tiers.DEFAULT, "research": "unavailable"})
    prev = (a.get("critic") or {}).get("round", 0)
    a["critic"] = {"scene_sha256": doc["scene_sha256"], "verdict": v, "scores": dict(doc["scores"]),
                   "round": round if round is not None else prev + 1, "defects": len(doc.get("defects", []))}
    if model:
        a["critic"]["model"] = str(model)[:120]
    if v in ("outstanding", "good"):
        a["outcome"] = v
    elif a.get("outcome") in ("outstanding", "good"):
        a["outcome"] = "self-reviewed"
    scene = json.loads(json.dumps(scene))
    scene["authoring"] = a
    return scene, v


# ---------------------------------------------------------------------------- the packet

def parse_references(refs):
    """["side=photo.jpg", "ref-front34=photo.jpg", "front=https://...", "photo.jpg"] -> [(view or None, ref)]:
    a view is one of VIEWS or one of the scene's own views (an id: lower case, digits, . _ -)."""
    import re
    out = []
    for r in refs or ():
        view, sep, path = r.partition("=")
        if sep and path and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", view):
            out.append((view, path))
        else:
            out.append((None, r))
    return out


def views_of(doc):
    """The views a reference can name: the standard ones and the scene's own (a world's, and each placement's)."""
    from . import params
    scene = params.expand(doc) if params.is_params(doc) else doc
    pres = scene.get("presentation") if isinstance(scene.get("presentation"), dict) else {}
    own = {v.get("id") for v in (pres.get("views") if isinstance(pres.get("views"), list) else [])
           if isinstance(v, dict) and isinstance(v.get("id"), str)}
    if scene.get("format") == "construct-world":   # its page has a view of each placement (but the sky's)
        own |= {p.get("id") for p in scene.get("placements", []) if isinstance(p, dict) and isinstance(p.get("id"), str)
                and "sky" not in p}
    return set(VIEWS) | own


def check_views(doc, refs):
    """Refuse a reference whose view the scene does not have; refs as parse_references returns them."""
    known = views_of(doc)
    unknown = sorted({v for v, _ in refs if v and v not in known})
    if unknown:
        raise CriticError("reference view %s is not a view of this scene: use one of %s, or give the picture with no "
                          "view (just its path) to set it beside the hero"
                          % (", ".join(repr(v) for v in unknown), ", ".join(list(VIEWS) + sorted(known - set(VIEWS)))))


# what a scene records of its own making: earlier rounds, critics' verdicts, comparisons, the author's next steps.
# A critic judges blind, so none of it reaches a packet, in a picture or in text.
HISTORY_KEYS = ("rounds", "critic", "compare", "outcome", "next", "review_rounds")


def blind_scene(doc):
    """The scene a critic's renders are built from: its authoring without the run's history (the same object when
    there is nothing to remove). World builds apply this to every resolved child as well."""
    a = doc.get("authoring") if isinstance(doc, dict) else None
    if not isinstance(a, dict) or not set(a) & set(HISTORY_KEYS):
        return doc
    return dict(doc, authoring={k: v for k, v in a.items() if k not in HISTORY_KEYS})


def packet(scene_path, out_dir, references=(), request=None, width=1280, height=800, browser=None, summary=True,
           shell_sites=(), closure=True):
    """Render what the critic looks at and write packet.md / packet.json; returns the packet dict.

    Renders: the hero, the views and assembly sheets, and a still from each reference's view. Without a request, the
    scene's own summary stands for it, unless `summary` is false (a rounds critic sees only the user's words). Also
    the solid view from all around in one picture (around.png) and, for a construct, each gap shell closure finds
    close up in one picture (shell.png), with `shell_sites`, gaps found before (a rounds run's), looked at again."""
    from . import diagnose, params, render, rounds, studio
    out = Path(out_dir)
    renders = out / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    text = Path(scene_path).read_text(encoding="utf-8")
    doc, _ = diagnose.parse_text(text)
    if doc is None:
        raise CriticError("cannot read %s" % scene_path)
    scene = params.expand(doc) if params.is_params(doc) else doc
    if params.is_params(doc) and doc.get("authoring"):
        scene["authoring"] = doc["authoring"]
    try:
        scene = blind_scene(rounds.with_history(scene, scene_path))
    except rounds.RoundsError as exc:
        raise CriticError(str(exc)) from exc
    check_views(doc, parse_references(references))   # before the (slow) build
    build_dir = out / "build"
    # Strip after the external overlay, including every world child. Building in place keeps artwork,
    # material maps and relative child paths anchored to their original files, without copying sidecars.
    studio.build(str(scene_path), str(build_dir), blind=True)
    html = studio.page_in(build_dir)
    refs = parse_references(references)
    views = sorted({v for v, _ in refs if v and v != "hero"} | {"front", "side", "top"})
    shots = render.review(html, str(renders), width, height, sheets=("views", "assembly"), browser=browser,
                          rounds=False)
    shots += render.stills(html, str(renders), views, width, height, browser=browser)
    # what the audit measured in the solid view (finding 51): each flagged part close up, coloured, for the critic
    from . import audit as audit_mod
    try:
        rep = json.loads((build_dir / "audit.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rep = {}
    flagged, seen = [], set()
    for w in rep.get("warnings", []):
        if w.get("code") in audit_mod.SOLID_VIEW_CODES and w.get("part") and w["part"] not in seen and len(flagged) < 4:
            seen.add(w["part"])
            flagged.append({"part": w["part"], "code": w["code"], "message": w["message"]})
    close = render.closeups(html, str(renders), flagged, width, height, browser=browser) if flagged else []
    msg = {f["part"]: f["message"] for f in flagged}
    shots += [str(renders / c["render"]) for c in close]
    closure = shell_pictures(scene, html, renders, browser, shell_sites) if closure else {}
    shots += [str(out / closure[k]) for k in ("around", "leaks") if closure.get(k)]
    names = {Path(p).name for p in shots}
    pairs = [{"view": v or "hero", "reference": r, "render": "renders/%s" % ("hero.png" if (v or "hero") == "hero"
                                                                             else "still-%s.png" % v)}
             for v, r in refs]
    a = scene.get("authoring") or {}
    pk = {"format": "construct-critique-packet", "version": 1, "scene_sha256": tiers.critic_hash(scene),
          "title": scene.get("title"),
          "request": request or ((scene.get("subject") or {}).get("summary", "") if summary else ""),
          "identity": [{"feature": i["feature"], "parts": i["parts"]} for i in a.get("identity", [])],
          "pairs": pairs, "renders": sorted("renders/" + n for n in names if n.endswith(".png"))}
    if close:
        pk["closeups"] = [dict(c, render="renders/" + c["render"], message=msg[c["part"]][:240]) for c in close]
    if closure:
        pk["shell"] = closure
    if any(f.get("key") == "data_lock" for f in scene.get("facts", [])):   # a NetLogo run: judged for reading and truth
        pk["run"] = _run_brief(scene)
        if not pk["identity"]:   # what to check: every claim of the art layer
            pk["identity"] = [{"feature": p["label"], "parts": [p["id"]]} for p in scene["parts"] if p.get("source") == "art"]
            pk["identity"] += [{"feature": n["text"], "parts": [n["part"]]} for n in scene.get("annotations", [])
                               if not n["id"].startswith("legend-")]
    guessed = face_notes(scene, Path(scene_path).parent)
    if guessed:   # the coverage gate: a guessed front is never judged as a researched one
        pk["inferred_faces"] = guessed
    from . import history
    if history.is_historical(scene) or scene.get("format") == "construct-world":
        # Worlds keep their own placement sources and the children's namespaced facts in the compiled geometry.
        geo = json.loads((build_dir / "geometry.json").read_text(encoding="utf-8"))
        pk["history"] = history_brief(scene, geo)
    (out / "packet.json").write_text(json.dumps(pk, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "packet.md").write_text(packet_text(pk), encoding="utf-8")
    return pk


LEAK_PICTURES = 9   # close-ups on shell.png at most (gaps now first, then gaps found before)


def leak_row(site, name, label, size):
    """The camera for a close-up of one shell-closure site: from its best yaw and pitch, near enough to see the gap
    and its sides, far enough to see where it is."""
    ext = max(site["box"][1][a] - site["box"][0][a] for a in range(3))
    return {"name": name, "label": label, "target": site["at"], "yaw": site["best"]["yaw"],
            "pitch": site["best"]["pitch"], "dist": max(3.0 * ext, 0.15 * size, 0.05), "period": site.get("period"),
            "parts": [x for x in (site.get("left"), site.get("right")) if x]}


def shell_pictures(scene, html, renders, browser=None, earlier=()):
    """around.png (the solid view from all around: 8 yaws at eye level and raised, one picture) and, for a construct,
    shell.png (each gap shell closure finds now, the parts on each side magenta, and each gap `earlier` named that is
    gone now, to judge the repair); {} when nothing could be drawn."""
    import shutil
    import tempfile
    from . import render, rounds, scene as scene_mod, shell
    out = {}
    tmp = Path(tempfile.mkdtemp(prefix="construct-around-"))
    try:
        try:
            panels = render.around(html, tmp / "around", browser=browser)
        except Exception:   # noqa: BLE001 (no browser, or it failed: the other renders still stand)
            panels = []
        if panels and rounds.contact_sheet(Path(renders) / "around.png", panels, 4, browser, box=(480, 300)):
            out["around"] = "renders/around.png"
        if scene.get("format") not in scene_mod.FORMATS:
            return out
        try:
            res = shell.cached(scene)
        except (ValueError, KeyError, TypeError, scene_mod.SceneError):
            return out
        size = (res.get("cell_m") or 0.0) * shell.CELLS
        rows, now = [], (res["leaks"] + res.get("courts", []))[:LEAK_PICTURES]
        for k, s in enumerate(now, 1):
            rows.append(leak_row(s, "gap-%02d" % k, "gap %d: %.2g m wide, %.1f-%.1f m up, from yaw %d%s" % (
                k, s["width_m"], s["height_m"][0], s["height_m"][1], s["best"]["yaw"],
                " (%s)" % s["period"] if s.get("period") else ""), size))
        for k, e in enumerate([e for e in earlier if not shell.same_site(e, res["leaks"] + res.get("courts", []))], 1):
            if len(rows) >= LEAK_PICTURES:
                break
            rows.append(dict(leak_row(e, "was-%02d" % k, "where a gap was (round %s): closed now?" % e.get("round", "?"),
                                      size), parts=[]))   # as it is now, nothing coloured
        try:
            shots = render.leak_views(html, tmp / "leaks", rows, 640, 400, browser=browser) if rows else []
        except Exception:   # noqa: BLE001
            shots = []
        if shots and rounds.contact_sheet(Path(renders) / "shell.png", shots, 3, browser, box=(480, 300)):
            out["leaks"] = "renders/shell.png"
        out["gaps"] = [shell.describe(s) for s in now]
        out["more"] = len(res["leaks"]) + len(res.get("courts", [])) - len(now) + res.get("more", 0)
        out["declared"] = len(res["declared"])
        out["earlier"] = sum(1 for r in rows if r["name"].startswith("was-"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def face_notes(scene, base_dir):
    """The faces no photograph shows, per construct: [{"construct", "faces"}], from the scene's own
    authoring.approach.faces, or for a world from each construct it places."""
    from . import audit as audit_mod, world as world_mod
    if scene.get("format") != "construct-world":
        faces = audit_mod.inferred_faces(scene, base_dir)
        return [{"construct": scene.get("title") or scene.get("id") or "this construct", "faces": faces}] if faces else []
    out, seen = [], set()
    for r in scene.get("placements") or []:
        name = r.get("construct")
        if not isinstance(name, str) or name in seen:
            continue
        seen.add(name)
        try:
            where = world_mod.default_resolver(name, base_dir)
            child = world_mod.load(where)
        except (OSError, ValueError, world_mod.WorldError):
            continue
        faces = audit_mod.inferred_faces(child, Path(where).parent) if isinstance(child, dict) and child.get("subject") else []
        if faces:
            out.append({"construct": child.get("title") or name, "faces": faces})
    return out


# UTF-8 bytes of the JSON provenance payload (not the rubric, request, references or renders). Reserve room for
# keys and omission counts. Independent section budgets keep a large bibliography from crowding out all facts.
HISTORY_BRIEF_MAX_BYTES = 48_000
_HISTORY_BUDGETS = {"periods": 3000, "hypotheses": 3000, "claim": 1000, "measure": 4000,
                    "reconstructed": 8000, "sources": 10_000, "facts": 14_000, "placements": 3000}


def _history_json(value):
    return json.dumps(value, ensure_ascii=False)


def _bounded_history(brief):
    """Keep whole records, never cut a citation, value, grade or identifier mid-field. Count omissions explicitly.

    Oversized records are skipped, not a reason to hide every smaller record that follows. No source's date or
    fact's grade is guessed from prose. The same bounded object feeds packet.json and packet.md/model calls.
    """
    out = dict(brief)
    omitted = dict(brief.get("omitted", {}))
    for key, budget in _HISTORY_BUDGETS.items():
        value = brief.get(key)
        if isinstance(value, list):
            kept, size = [], 2  # JSON brackets, then comma-space separators
            for row in value:
                cost = len(_history_json(row).encode("utf-8")) + (2 if kept else 0)
                if size + cost <= budget:
                    kept.append(row)
                    size += cost
            out[key] = kept
            if len(value) > len(kept):
                omitted[key] = omitted.get(key, 0) + len(value) - len(kept)
        elif value is not None and len(_history_json(value).encode("utf-8")) > budget:
            out[key] = None
            omitted[key] = omitted.get(key, 0) + 1
    out["omitted"] = omitted
    out["budget_bytes"] = HISTORY_BRIEF_MAX_BYTES
    return out


def _evidence_brief(sources, facts):
    # Keep the import grade distinct from certainty: traced/analogy dossier facts can have certainty=inferred.
    source_keys = ("id", "title", "kind", "ref", "date", "rights", "licence", "credit", "note", "placement")
    fact_keys = ("key", "value", "unit", "certainty", "grade", "source", "tolerance", "date", "note",
                 "grade_reason", "band", "band_basis", "bound", "quantity", "readings", "requirement",
                 "dossier_key", "dossier_certainty", "dossier_tolerance", "placement")
    return {"sources": [{k: s[k] for k in source_keys if k in s} for s in sources],
            "facts": [{k: f[k] for k in fact_keys if k in f} for f in facts]}


def history_brief(scene, geo):
    """The critic's bounded provenance record: citations (date includes publication year), graded facts, periods,
    hypotheses, reconstructed parts and the audit measure. A world includes placement provenance and namespaced
    child citations/facts, without copying authoring history or earlier critics' verdicts."""
    h = scene.get("history") or {}
    if scene.get("format") == "construct-world":
        rep = geo["world"]
        pv = geo.get("provenance") or {}
        return _bounded_history({
            "kind": "world", "periods": h.get("periods", []), "hypotheses": [], "claim": h.get("claim"),
            "measure": rep.get("measure", {}),
            "placements": [{k: p[k] for k in ("id", "title", "periods", "provenance", "history") if k in p}
                           for p in rep["placements"]],
            **_evidence_brief(scene.get("sources", []) + pv.get("sources", []), pv.get("facts", []))})
    rep = geo["history"]
    rows, groups = [], {}
    for p in scene["parts"]:
        ph = p.get("history") or {}
        if ph.get("state", "surviving") == "surviving" and not ph.get("hypothesis"):
            continue
        r = {"part": p["id"], "state": ph.get("state"), "certainty": p["certainty"], "rank": rep["parts"][p["id"]]["rank"],
             "sources": rep["parts"][p["id"]]["sources"]}
        for k in ("basis", "source"):
            if k in p:
                r[k] = p[k]
        for k in ("band_m", "hypothesis", "alternatives"):
            if k in ph:
                r[k] = ph[k]
        if p.get("analogy"):
            r["analogy"] = p["analogy"]
        # parts that share one evidence record (31 lost columns, 160 triglyphs) are one row, every id listed
        key = json.dumps({k: x for k, x in r.items() if k != "part"}, sort_keys=True)
        if key in groups:
            groups[key]["parts"].append(p["id"])
        else:
            r = dict(r, parts=[r.pop("part")])
            groups[key] = r
            rows.append(r)
    return _bounded_history({
        "periods": [{k: x.get(k) for k in ("id", "label", "date", "kind")} for x in h["periods"]],
        "hypotheses": h.get("hypotheses", []), "claim": h.get("claim"), "measure": rep["measure"],
        "surviving": sum(1 for p in scene["parts"] if (p.get("history") or {}).get("state", "surviving") == "surviving"),
        "reconstructed": rows, **_evidence_brief(scene.get("sources", []), scene.get("facts", []))})


def _run_brief(scene):
    """What a run's critic checks claims against: the recording's facts, the art's own, the reading, the counts."""
    def fact(f):
        return {k: f[k] for k in ("key", "value", "source", "note") if k in f}
    r = scene.get("reading") or {}
    return {"facts": [fact(f) for f in scene["facts"] if f.get("source") == "run" and f["key"] != "data_lock"],
            "art_facts": [fact(f) for f in scene["facts"] if f.get("source") == "art"],
            "legend": [n["text"] for n in scene.get("annotations", []) if n["id"].startswith("legend-")],
            "reading": r.get("how", []), "clock": {k: v for k, v in (r.get("clock") or {}).items() if k != "phase"},
            "counts": [{"name": s["name"], "values": s["values"][::max(1, len(s["values"]) // 40)]}
                       for s in r.get("series", [])]}


def packet_text(pk):
    from . import prompts
    run = pk.get("run")
    lines = [prompts.build()["critic-run.md" if run else "critic.md"], "", "## This packet", "",
             "- Scene: %s (scene_sha256 `%s`: copy it into your answer)" % (pk["title"], pk["scene_sha256"]),
             "- The request: %s" % (pk["request"] or "(not given)")]
    if pk["identity"]:
        lines.append("- Identity checklist (check every item):")
        lines += ["  - %s (parts: %s)" % (i["feature"], ", ".join(i["parts"]) or "none") for i in pk["identity"]]
    else:
        lines.append("- No identity checklist was written: list the features you expected and did not find.")
    if pk["pairs"]:
        lines.append("- Compare each reference with the render from the same view:")
        lines += ["  - %s: reference %s beside %s" % (p["view"], p["reference"], p["render"]) for p in pk["pairs"]]
    elif not run:   # a run has none: the recording is its reference
        lines.append("- No reference images: judge against what you know of the subject, and say so.")
    if run:
        lines.append("- The recording's facts (true by construction): " + json.dumps(run["facts"], ensure_ascii=False))
        lines.append("- The art layer's facts (check each against the recording): " + json.dumps(run["art_facts"], ensure_ascii=False))
        lines.append("- The legend: " + json.dumps(run["legend"], ensure_ascii=False))
        lines.append("- The reading lines: " + json.dumps(run["reading"], ensure_ascii=False))
        if run["clock"]:
            lines.append("- The clock: " + json.dumps(run["clock"]))
        for cnt in run["counts"]:
            lines.append("- Counts over time, %s, as [%s, value]: %s" % (cnt["name"], run["clock"].get("label", "tick"),
                                                                       json.dumps(cnt["values"])))
    if pk.get("inferred_faces"):
        lines.append("- Faces no photograph shows (the builder inferred them): judge each as a guess, never as researched, "
                     "and name any that looks wrong for the building (a mirrored front, a missing oriel or painted facade):")
        lines += ["  - %s: %s" % (x["construct"], ", ".join(x["faces"])) for x in pk["inferred_faces"]]
    hb = pk.get("history")
    if hb:
        hb = _bounded_history(hb)  # also bound older packets passed directly to run()/packet_text()
        lines += ["", "## The provenance pass (%s)" % ("a world" if hb.get("kind") == "world" else "a historical construct"), "",
                  "Judge how each part is known as hard as how it looks. Under-claims are defects exactly as over-claims "
                  "are: a part marked inferred when a cited plan or survey gives it, a band wider than its source's "
                  "precision, an analogy weaker than the comparable it names, a grade claimed below what the evidence "
                  "supports. So are over-claims: a lost part verified by a photograph, a band narrower than its source, "
                  "an analogy to a building that does not match, THEN drawn as if equally certain everywhere. Where "
                  "scholars disagree, the part names the alternative and its source. Write numbers, not hedges.",
                  "- Periods: " + json.dumps(hb["periods"], ensure_ascii=False),
                  "- Hypotheses: " + (json.dumps(hb["hypotheses"], ensure_ascii=False) if hb["hypotheses"] else "none shown"),
                  "- Claimed grade: %s; the audit's measure: %s" % (json.dumps(hb["claim"]), _history_json(hb["measure"]))]
        lines.append("- Sources (date records the publication year/date when supplied): " +
                     _history_json(hb.get("sources", [])))
        lines.append("- Scene facts (certainty and, where imported, grade are distinct; absent grades are not inferred): " +
                     _history_json(hb.get("facts", [])))
        if "reconstructed" in hb:
            lines.append("- %d parts survive; the reconstructed, restored, later and competing evidence rows shown:" % hb["surviving"])
            lines += ["  - " + _history_json(r) for r in hb["reconstructed"]]
        if "placements" in hb:
            lines.append("- Placement provenance: " + _history_json(hb["placements"]))
        if hb["omitted"]:
            lines.append("- TRUNCATED provenance: omitted whole records/sections by category: " +
                         _history_json(hb["omitted"]) + ". This is not the complete evidence record; do not treat "
                         "omitted evidence as absent or endorse claims that depend on it.")
        lines.append("- Provenance budget: %d UTF-8 bytes of JSON payload; citations, values and grades are never cut mid-field."
                     % hb["budget_bytes"])
    if pk.get("closeups"):   # finding 51: what the audit measured, shown, for the critic to judge
        lines.append("- The audit flags these parts in the solid view; each close-up colours the part magenta. Judge "
                     "whether each is a rendering glitch (a see-through wall, an open gable, a second skin, a bowed "
                     "pipe, an opening off its axis) and score it under the criterion it hurts:")
        lines += ["  - %s: %s (%s): %s" % (c["render"], c["part"], c["code"], c["message"]) for c in pk["closeups"]]
    sh = pk.get("shell") or {}
    if sh.get("around"):
        lines.append("- %s: the solid view from all around (8 yaws at eye level, 8 raised): look at every corner and "
                     "seam for a slit where walls should meet and the inside shows through" % sh["around"])
    if sh.get("gaps") or sh.get("earlier"):
        lines.append("- %s: shell closure measured gaps the outside sees into (%d now%s%s); each close-up colours the "
                     "parts on each side magenta. A gap that is not a real opening is a defect: score it under the "
                     "criterion it hurts. The panels \"where a gap was\" show a repair: judge whether it holds:" % (
                         sh.get("leaks", "renders/shell.png"), len(sh.get("gaps", [])) + sh.get("more", 0),
                         ", %d before, closed now" % sh["earlier"] if sh.get("earlier") else "",
                         "; %d more not drawn" % sh["more"] if sh.get("more") else ""))
        lines += ["  - gap %d: %s" % (k, g) for k, g in enumerate(sh.get("gaps", []), 1)]
    lines.append("- Renders: " + ", ".join(pk["renders"]))
    return "\n".join(lines) + "\n"


def run(pk, out_dir, base_url, model, key=None, log=None):
    """The critic as a second model call with a fresh context: the packet text and its images."""
    from . import diagnose, runner
    out = Path(out_dir)
    content = [{"type": "text", "text": packet_text(pk)}]
    for p in pk["pairs"]:
        content.append({"type": "text", "text": "Reference, %s view:" % p["view"]})
        content.append(runner.image_part(p["reference"]))
        content.append({"type": "text", "text": "Render, %s view:" % p["view"]})
        content.append(runner.image_part(str(out / p["render"])))
    for r in ("renders/hero.png", "renders/sheet-views.png", "renders/sheet-assembly.png", "renders/solid.png",
              "renders/sheet-solid.png"):
        if (out / r).exists():
            content.append({"type": "text", "text": r + ":"})
            content.append(runner.image_part(str(out / r)))
    messages = [{"role": "system", "content": "You are an independent critic. You did not make this construct."},
                {"role": "user", "content": content}]
    text, usage = "", {}
    for attempt in range(3):
        text, usage = runner.chat(base_url, model, messages, key)
        doc, _ = diagnose.parse_text(text)
        items = validate_items(doc) if isinstance(doc, dict) else [{"where": "$", "message": "no JSON object"}]
        if not items:
            return doc, usage
        if log:
            log("critic answer %d invalid: %s" % (attempt, items[0]["message"]))
        messages += [{"role": "assistant", "content": text},
                     {"role": "user", "content": "Fix these and send the whole critique JSON again:\n" +
                      "\n".join("- %s: %s" % (i["where"], i["message"]) for i in items)}]
    raise CriticError("the critic never produced a valid critique")
