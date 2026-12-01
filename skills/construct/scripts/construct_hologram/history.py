"""Historical mode: time and historical state as provenance (docs/HISTORICAL.md).

A historical construct is an ordinary construct with three additions, all optional and all declarative:

- `scene.history`: its periods (NOW, THEN and any dated period between), its competing hypotheses and the
  evidence grade it claims;
- `part.history`: which periods each part belongs to and how (`surviving`, `lost`, `restored`, `later`), the
  hypothesis a competing part belongs to, its error band and any further sources or scholarly alternatives;
- `part.analogy`: what a size or shape certified `analogy` was derived from, and how close that comparable is.

From these the audit computes, never the model: each part's rank in the seven-step epistemic order, and the
evidence measure (identity, size, shape, and position for worlds) weighted by built volume, with its plain-language
grade. The claimed grade is checked against the computed one both ways: over-claims and under-claims are errors.

Every historical construct still compiles, renders and exports as before; `select` makes a plain construct of one
period (and one hypothesis), which is what every export of a historical construct reads.
"""

import math
import re
from typing import NoReturn

STATES = ("surviving", "lost", "restored", "later")
PERIOD_KINDS = ("then", "between", "now")
STRENGTHS = ("same_building", "same_site", "type")       # strongest first
CONFIDENCE = ("high", "moderate", "low")
GRADES = ("Well documented", "Mostly documented", "Partly reconstructed", "Mostly reconstructed")
# where the grade changes, on the mean of the axes (0..1). PROVISIONAL: the spec sets them from the calibration runs
# against each test site's ground truth; until those runs, these are the starting values (docs/HISTORICAL.md).
GRADE_CUTS = (0.75, 0.55, 0.35)
MAX_PERIODS = 12
MAX_HYPOTHESES = 8
TIGHT_BAND = 0.05        # a band within 5% of the part's largest size is tight (rank 3, not 4)
FLOOR_SHARE = 0.02       # a part's built volume counts each of its sizes as at least 2% of the construct's largest
RANKS = {1: "surviving present-day geometry",
         2: "directly measured or documented historical evidence",
         3: "high-confidence reconstruction (traced, tight band)",
         4: "reconstruction supported by several indirect sources",
         5: "by analogy",
         6: "lower-confidence inference",
         7: "illustrative or design-dependent"}
PART_HISTORY_KEYS = {"state", "periods", "hypothesis", "band_m", "sources", "alternatives", "note"}
HISTORY_KEYS = {"periods", "default", "hypotheses", "default_hypothesis", "built", "claim", "note"}
# what each certainty is worth on an axis of the measure; analogy by its strength, inferred by its evidence shade
SCORE = {"verified": 1.0, "user_supplied": 0.9, "traced": 0.75, "decorative": 0.0}
ANALOGY_SCORE = {"same_building": 0.65, "same_site": 0.5, "type": 0.35}
INFERRED_SCORE = {4: 0.4, 3: 0.3, 2: 0.2, 1: 0.1}
TRACED_CHECKED = 0.8
POSITION_SCORE = {"verified": 1.0, "traced": 0.75, "inferred": 0.3}
DOCUMENTARY = ("document", "report", "drawing", "reference_image", "measurement", "dataset", "observation",
               "reconstruction", "user_supplied")
SHAPE_SOURCES = ("drawing", "measurement", "dataset")    # an axis inferred while citing one of these is an under-claim
PHOTO = ("reference_image",)
STRONGER = ("inferred", "analogy", "traced", "verified")   # a dossier fact's import grades, weakest first


def is_historical(scene):
    return isinstance(scene, dict) and isinstance(scene.get("history"), dict)


# ---------------------------------------------------------------------------- dates

_YEAR = re.compile(r"(\d{1,4})(?:\s*[-–]\s*(\d{1,4}))?\s*(BCE|BC|CE|AD)?", re.I)


def year_of(text, last=True):
    """The year a date string names, BC negative: "c. 540 BC" -540, "1726-1743" 1743 (last) or 1726, "1773" 1773.
    None when it names none."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    if not isinstance(text, str):
        return None
    m = _YEAR.search(text)
    if not m:
        return None
    a, b, era = m.group(1), m.group(2), (m.group(3) or "").upper()
    y = float(b if (b and last) else a)
    if b and era in ("BC", "BCE") and len(b) < len(a):   # "570-40 BC"
        y = float(a[:len(a) - len(b)] + b) if last else float(a)
    return -y if era in ("BC", "BCE") else y


# ---------------------------------------------------------------------------- reading a scene's history

def periods(scene):
    return [p for p in (scene.get("history") or {}).get("periods", []) if isinstance(p, dict)]


def period_ids(scene):
    return [p.get("id") for p in periods(scene)]


def now_id(scene):
    return next((p["id"] for p in periods(scene) if p.get("kind") == "now"), None)


def then_id(scene):
    return next((p["id"] for p in periods(scene) if p.get("kind") == "then"), None)


def default_period(scene):
    h = scene.get("history") or {}
    return h.get("default") or then_id(scene) or (period_ids(scene) or [None])[-1]


def _year(date):
    """A period's date as a year (negative BC), or None: "c. 400 BC" -400, "after 44 BC" -44, "1900" 1900."""
    import re
    m = re.search(r"(\d{1,4})(?:\s*-\s*\d{1,4})?\s*(BCE|BC|B\.C\.)?", str(date or ""), re.I)
    if not m:
        return None
    y = float(m.group(1))
    return -y if m.group(2) else y


def map_period(world_period, member, explicit=None):
    """The member's period that a world period shows (finding 36): an explicit placement map first, then the same id,
    then the same kind when the member has one of it (THEN, NOW), then the nearest date, else the member's default."""
    import time as time_mod
    ids = period_ids(member)
    if not ids:
        return None
    wid = world_period.get("id")
    if explicit and explicit.get(wid) in ids:
        return explicit[wid]
    if wid in ids:
        return wid
    kind = world_period.get("kind")
    same = [p["id"] for p in periods(member) if kind and p.get("kind") == kind]
    if len(same) == 1:
        return same[0]
    now = float(time_mod.localtime().tm_year)
    wy = _year(world_period.get("date"))
    if wy is None and kind == "now":
        wy = now
    dated = [(abs((_year(p.get("date")) if _year(p.get("date")) is not None else now) - wy), p["id"])
             for p in periods(member) if _year(p.get("date")) is not None or p.get("kind") == "now"]
    if wy is not None and dated:
        return min(dated)[1]
    return default_period(member)


def default_hypothesis(scene):
    h = scene.get("history") or {}
    hs = [x.get("id") for x in h.get("hypotheses", []) if isinstance(x, dict)]
    return h.get("default_hypothesis") or (hs[0] if hs else None)


def state_of(part):
    return (part.get("history") or {}).get("state", "surviving")


def member_periods(scene, part):
    """The periods a part is present in: its own list, or what its state implies."""
    ids = period_ids(scene)
    h = part.get("history") or {}
    if isinstance(h.get("periods"), list):
        return [p for p in ids if p in h["periods"]]
    st, now = h.get("state", "surviving"), now_id(scene)
    if st == "lost":
        return [p for p in ids if p != now]
    if st == "later":
        return ids[1:]
    return list(ids)


def in_state(scene, part, period=None, hypothesis=None):
    """Whether a part is drawn in a period under a hypothesis (None: any)."""
    if period is not None and period not in member_periods(scene, part):
        return False
    hy = (part.get("history") or {}).get("hypothesis")
    return hypothesis is None or hy is None or hy == hypothesis


# ---------------------------------------------------------------------------- validation (scene.py calls this)

def check(c, scene, source_ids, source_kind):
    """scene.history, each part's history and analogy: into the scene checker `c`."""
    h = scene.get("history")
    w = "scene.history"
    parts = [p for p in scene.get("parts", []) if isinstance(p, dict)]
    part_ids = {p.get("id") for p in parts}
    pids = []
    if h is not None:
        if not c.keys(h, HISTORY_KEYS, {"periods"}, w):
            h = None
    if h is not None:
        ps = h.get("periods")
        if not isinstance(ps, list) or not 1 <= len(ps) <= MAX_PERIODS:
            c.err(w + ".periods", "expected 1..%d periods, earliest first (NOW, if named, last)" % MAX_PERIODS)
            ps = []
        kinds = []
        for i, p in enumerate(ps):
            pw = "%s.periods[%d]" % (w, i)
            if not c.keys(p, {"id", "label", "date", "kind", "note"}, {"id", "label", "kind"}, pw):
                continue
            if c.ident(p.get("id"), pw + ".id"):
                if p["id"] in pids:
                    c.err(pw + ".id", "duplicate %r" % p["id"])
                pids.append(p["id"])
            c.text(p.get("label"), pw + ".label", 60)
            c.choice(p.get("kind"), PERIOD_KINDS, pw + ".kind")
            kinds.append(p.get("kind"))
            if "date" in p:
                c.text(p["date"], pw + ".date", 60)
                if year_of(p["date"]) is None and p.get("kind") != "now":
                    c.err(pw + ".date", "names no year: write it as \"c. 540 BC\", \"1773\" or \"1726-1743\"")
            elif p.get("kind") in ("then", "between"):
                c.err(pw, "a %s period names its date (\"c. 540 BC\", \"1773\")" % p.get("kind"), "history",
                      "Add \"date\": the date this period shows.")
            if "note" in p:
                c.text(p["note"], pw + ".note", 300)
        if kinds.count("now") > 1 or kinds.count("then") > 1:
            c.err(w + ".periods", "at most one NOW and one THEN period")
        if "now" in kinds and kinds[-1] != "now":
            c.err(w + ".periods", "NOW is the last period: periods run earliest first")
        dated = [(year_of(p.get("date")), p.get("id")) for p in ps if isinstance(p, dict) and p.get("kind") != "now"
                 and year_of(p.get("date")) is not None]
        if any(a[0] > b[0] for a, b in zip(dated, dated[1:])):
            c.err(w + ".periods", "periods run earliest first: %s" % ", ".join("%s (%g)" % (i, y) for y, i in dated))
        if "default" in h and h["default"] not in pids:
            c.err(w + ".default", "names no period %r" % h.get("default"))
        if "built" in h:
            c.text(h["built"], w + ".built", 60)
            first = year_of(h["built"], last=False)
            if first is None:
                c.err(w + ".built", "names no year")
            else:   # the construct's own dates contradict it: a period before it was begun
                for p in ps:
                    y = year_of(p.get("date"), last=True) if isinstance(p, dict) and p.get("kind") != "now" else None
                    if y is not None and y < first:
                        c.err(w + ".periods", "period %r (%s) is dated before the construct was begun (%s)" % (
                            p.get("id"), p.get("date"), h["built"]), "history",
                            "Correct the period's date or the construct's built date.")
        if "note" in h:
            c.text(h["note"], w + ".note", 600)
        hids = []
        hs = h.get("hypotheses", [])
        if not isinstance(hs, list) or len(hs) > MAX_HYPOTHESES:
            c.err(w + ".hypotheses", "expected at most %d hypotheses" % MAX_HYPOTHESES)
            hs = []
        for i, x in enumerate(hs):
            hw = "%s.hypotheses[%d]" % (w, i)
            if not c.keys(x, {"id", "label", "sources", "confidence", "note"}, {"id", "label", "sources", "confidence"}, hw):
                continue
            if c.ident(x.get("id"), hw + ".id"):
                if x["id"] in hids:
                    c.err(hw + ".id", "duplicate %r" % x["id"])
                hids.append(x["id"])
            c.text(x.get("label"), hw + ".label", 80)
            c.choice(x.get("confidence"), CONFIDENCE, hw + ".confidence")
            srcs = x.get("sources")
            if not isinstance(srcs, list) or not srcs:
                c.err(hw + ".sources", "a hypothesis names the sources it rests on (at least one source id)")
            else:
                for s in srcs:
                    if s not in source_ids:
                        c.err(hw + ".sources", "unknown source %r" % s)
            if "note" in x:
                c.text(x["note"], hw + ".note", 600)
        if len(hids) == 1:
            c.err(w + ".hypotheses", "one hypothesis is no competition: drop it, or name the alternative")
        if "default_hypothesis" in h and h["default_hypothesis"] not in hids:
            c.err(w + ".default_hypothesis", "names no hypothesis %r" % h.get("default_hypothesis"))
        if "claim" in h:
            _claim_check(c, h["claim"], pids, w + ".claim")
        used = {(p.get("history") or {}).get("hypothesis") for p in parts}
        for x in hids:
            if x not in used:
                c.err(w + ".hypotheses", "hypothesis %r has no part of its own: a competing part names it in "
                      "part.history.hypothesis" % x)
    else:
        hids = []
    now = next((p.get("id") for p in (h or {}).get("periods", []) if isinstance(p, dict) and p.get("kind") == "now"), None)
    first = pids[0] if pids else None
    for i, p in enumerate(parts):
        pw = "scene.parts[%d]" % i
        ph = p.get("history")
        if ph is not None:
            if h is None:
                c.err(pw + ".history", "a part's history needs the scene's history (its periods)", "history",
                      "Add scene.history with its periods, or drop the part's history.")
            elif c.keys(ph, PART_HISTORY_KEYS, {"state"}, pw + ".history"):
                n0 = len(c.items)
                c.choice(ph.get("state"), STATES, pw + ".history.state")
                if "periods" in ph:
                    if not isinstance(ph["periods"], list) or not ph["periods"]:
                        c.err(pw + ".history.periods", "expected the ids of the periods it is present in")
                    else:
                        for x in ph["periods"]:
                            if x not in pids:
                                c.err(pw + ".history.periods", "unknown period %r" % x)
                mem = member_periods(scene, p) if len(c.items) == n0 else []
                st = ph.get("state")
                if now and st in ("surviving", "restored") and now not in mem:
                    c.err(pw + ".history", "a %s part is present NOW: include %r in its periods" % (st, now))
                if now and st == "lost" and now in mem:
                    c.err(pw + ".history", "a lost part is not present NOW: drop %r from its periods (or call it "
                          "restored, if it was rebuilt)" % now)
                if st == "later" and first in mem and len(pids) > 1:
                    c.err(pw + ".history", "a later addition is not in the first period %r" % first)
                if "hypothesis" in ph:
                    if ph["hypothesis"] not in hids:
                        c.err(pw + ".history.hypothesis", "unknown hypothesis %r" % ph["hypothesis"])
                    if st in ("surviving", "restored") or (now and now in mem):
                        c.err(pw + ".history.hypothesis", "what is there today is the common evidence of every "
                              "hypothesis: only a lost or later part competes")
                if "band_m" in ph:
                    c.num(ph["band_m"], pw + ".history.band_m", 0, 100)
                cert = p.get("certainty")
                if st in ("lost", "restored") and cert != "decorative" and "band_m" not in ph:
                    c.err(pw + ".history", "a %s part carries its error band: \"band_m\", how far its size and place "
                          "may be off (\"traced from the plan, ±0.4 m\" is 0.4)" % st, "history",
                          "Add \"band_m\": a number in metres, from its source's precision.")
                for k in ("sources",):
                    if k in ph:
                        if not isinstance(ph[k], list) or len(ph[k]) > 16:
                            c.err(pw + ".history.sources", "expected at most 16 source ids")
                        else:
                            for s in ph[k]:
                                if s not in source_ids:
                                    c.err(pw + ".history.sources", "unknown source %r" % s)
                alts = ph.get("alternatives", [])
                if not isinstance(alts, list) or len(alts) > 8:
                    c.err(pw + ".history.alternatives", "expected at most 8 alternatives")
                else:
                    for j, a in enumerate(alts):
                        aw = "%s.history.alternatives[%d]" % (pw, j)
                        if c.keys(a, {"source", "note"}, {"source", "note"}, aw):
                            if a.get("source") not in source_ids:
                                c.err(aw + ".source", "unknown source %r" % a.get("source"))
                            c.text(a.get("note"), aw + ".note", 300)
                if "note" in ph:
                    c.text(ph["note"], pw + ".history.note", 600)
        elif h is not None and pids:
            c.err(pw, "a historical construct says of every part how it stands in time: \"history\": "
                  "{\"state\": \"surviving\" | \"lost\" | \"restored\" | \"later\"}", "history",
                  "Add \"history\": {\"state\": ...} (surviving: seen today; lost: reconstructed; restored: a modern "
                  "rebuild; later: added after the named date).")
        _analogy_check(c, p, pw, part_ids, source_ids, parts)
        _photo_rule(c, p, pw, source_kind, scene)


def _claim_check(c, claim, pids, w):
    if isinstance(claim, str):
        c.choice(claim, GRADES, w)
    elif isinstance(claim, dict):
        for k, v in claim.items():
            if k not in pids:
                c.err(w, "names no period %r" % k)
            c.choice(v, GRADES, "%s.%s" % (w, k))
    else:
        c.err(w, "expected a grade (%s), or one per period {period: grade}" % ", ".join(GRADES))


def _axes(p):
    cert = p.get("certainty")
    return (cert.get("size"), cert.get("shape")) if isinstance(cert, dict) else (cert, cert)


def _analogy_check(c, p, pw, part_ids, source_ids, parts):
    an = p.get("analogy")
    uses = "analogy" in _axes(p)
    if an is None:
        if uses:
            c.err(pw, "a part known by analogy names its comparable: \"analogy\": {\"of\": <a surviving part's id or "
                  "a source id>, \"strength\": \"same_building\" | \"same_site\" | \"type\"}", "certainty",
                  "Add \"analogy\" naming the comparable and how close it is, or use \"inferred\".")
        return
    if not c.keys(an, {"of", "strength", "note"}, {"of", "strength"}, pw + ".analogy"):
        return
    c.choice(an.get("strength"), STRENGTHS, pw + ".analogy.strength")
    of = an.get("of")
    if of not in part_ids and of not in source_ids:
        from . import scene as scene_mod
        known = sorted(x for x in set(part_ids) | set(source_ids) if isinstance(x, str))
        near = scene_mod._closest(of, known) if isinstance(of, str) else None
        c.err(pw + ".analogy.of", "names neither a part nor a source: %r" % of, "rule",
              "Give the exact id of a part (for example %r) or of a source in \"sources\"%s." % (
                  next(iter(sorted(x for x in part_ids if isinstance(x, str))), "col-standing"),
                  "; did you mean %r?" % near if near else ""))
    elif of == p.get("id"):
        c.err(pw + ".analogy.of", "a part is not its own comparable")
    elif of in part_ids:
        q = next(x for x in parts if x.get("id") == of)
        if "analogy" in _axes(q) or (q.get("history") or {}).get("state") == "lost" and "verified" not in _axes(q):
            c.err(pw + ".analogy.of", "%r is itself reconstructed: an analogy names what survives or is documented" % of)
    if "note" in an:
        c.text(an["note"], pw + ".analogy.note", 300)
    if not uses:
        c.err(pw + ".analogy", "names a comparable, but neither axis of its certainty is \"analogy\"", "certainty",
              "Set the axis it gives to \"analogy\" ({\"size\": .., \"shape\": \"analogy\"}), or drop \"analogy\".")


def _photo_rule(c, p, pw, source_kind, scene):
    """A lost part is never verified by a photograph."""
    if state_of(p) != "lost" or "verified" not in _axes(p):
        return
    facts = {f.get("key"): f for f in scene.get("facts", []) if isinstance(f, dict)}
    backing = [source_kind.get(p.get("source"))] + [source_kind.get(facts.get(b, {}).get("source"))
                                                    for b in _basis_keys(p) if facts.get(b, {}).get("certainty") == "verified"]
    backing = [k for k in backing if k]
    if backing and all(k in PHOTO for k in backing):
        c.err(pw, "a lost part is never verified by a photograph: a picture shows it, it does not measure it",
              "certainty", "Make the axis \"traced\" (fitted to an orthographic picture) or \"inferred\" (read off it).")


# ---------------------------------------------------------------------------- ranks and the measure

def sources_of(scene, part):
    """Every source a part rests on: its own, its basis facts', its further sources, its analogy's."""
    facts = {f["key"]: f for f in scene.get("facts", [])}
    out = []
    for s in [part.get("source")] + [facts.get(b, {}).get("source") for b in _basis_keys(part)] + \
            list((part.get("history") or {}).get("sources", [])):
        if s and s not in out:
            out.append(s)
    an = part.get("analogy") or {}
    ids = {s["id"] for s in scene.get("sources", [])}
    if an.get("of") in ids and an["of"] not in out:
        out.append(an["of"])
    return out



def _basis_keys(part):
    """The fact keys a part's basis names (an entry may also be an object: scene.BASIS_KINDS)."""
    return [b for b in part.get("basis") or [] if isinstance(b, str)]

def basis_sources(scene, part):
    """The sources a part counts only through the facts in its `basis` ([{source, fact}]): they count toward its
    rank like its own (a measured basis is evidence), and are listed so the count is never hidden (found in a Corinth
    run: roof tiles reached rank 4 through a basis fact's source alone)."""
    facts = {f["key"]: f for f in scene.get("facts", [])}
    own = {part.get("source")} | set((part.get("history") or {}).get("sources", []))
    out = []
    for b in _basis_keys(part):
        s = facts.get(b, {}).get("source")
        if s and s not in own and s not in [x["source"] for x in out]:
            out.append({"source": s, "fact": b})
    return out


def rank(scene, part, evidence=None, size_m=None):
    """The part's step (1..7) in the epistemic order: what is there first, then what is documented, then each
    weaker kind of reconstruction."""
    from . import scene as scene_mod
    st = state_of(part)
    size, shape = _axes(part)
    if st == "surviving":
        return 1
    if "decorative" in (size, shape):
        return 7
    weakest = min((size, shape), key=lambda v: scene_mod.STRENGTH.get(v, -1))
    n_sources = len(sources_of(scene, part))
    if weakest in ("verified", "user_supplied"):
        return 2
    if weakest == "traced":
        band = (part.get("history") or {}).get("band_m")
        tight = band is not None and size_m and band <= TIGHT_BAND * size_m
        return 3 if tight else 4
    if weakest == "analogy":
        return 5
    if n_sources >= 2:
        return 4
    return 6 if (evidence or 1) >= 2 else 7


def axis_scores(scene, part, evidence=None, has_sources=None):
    """(identity, size, shape) for one part, 0..1. `has_sources`: whether it rests on any source (worked out from the
    scene when not given)."""
    an = (part.get("analogy") or {}).get("strength")

    def one(v):
        if v == "analogy":
            return ANALOGY_SCORE.get(an, 0.35)
        if v == "inferred":
            return INFERRED_SCORE.get(evidence or 1, 0.1)
        if v == "traced" and evidence == 2:
            return TRACED_CHECKED
        return SCORE.get(v, 0.0)
    size, shape = _axes(part)
    st = state_of(part)
    if st in ("surviving", "restored") and size != "decorative":
        ident = 1.0
    elif "decorative" in (size, shape):
        ident = 0.0
    elif {"verified", "user_supplied", "traced"} & {size, shape} or \
            (has_sources if has_sources is not None else bool(sources_of(scene, part))) and \
            not (size == shape == "analogy") and (evidence or 2) >= 2:
        ident = 0.85
    elif "analogy" in (size, shape):
        ident = ANALOGY_SCORE.get(an, 0.35)
    else:
        ident = INFERRED_SCORE.get(evidence or 1, 0.1)
    return ident, one(size), one(shape)


def volume(inst_boxes, floor):
    v = 0.0
    for b in inst_boxes:
        d = [max(b["max"][k] - b["min"][k], floor) for k in range(3)]
        v += d[0] * d[1] * d[2]
    return v


def grade(value):
    for cut, name in zip(GRADE_CUTS, GRADES):
        if value >= cut:
            return name
    return GRADES[-1]


def measure_parts(rows):
    """rows: (weight, identity, size, shape[, position]) -> the weighted measure per axis, its mean and grade."""
    total = sum(r[0] for r in rows)
    if total <= 0:
        return None
    axes = ["identity", "size", "shape"] + (["position"] if rows and len(rows[0]) > 4 else [])
    out = {a: round(sum(r[0] * r[1 + i] for r in rows) / total, 3) for i, a in enumerate(axes)}
    mean = round(sum(out.values()) / len(out), 3)
    return {"axes": out, "value": mean, "grade": grade(mean), "weight_m3": round(total, 3)}


def measure_scene(scene, geometry, period=None, hypothesis=None, context=False):
    """Evidence for the subject (default) or explicitly declared context, never a mixture.
    Each scope has its own size floor so terrain cannot inflate the weights of thin subject parts."""
    from . import scene as scene_mod
    parts = {p["id"]: p for p in scene["parts"]}
    scoped = [gp for gp in geometry["parts"] if bool(parts.get(gp["id"], {}).get("context")) == context]
    b = scene_mod.part_bounds(scoped)
    if b is None:
        return None
    floor = FLOOR_SHARE * max(b["max"][k] - b["min"][k] for k in range(3))
    rows = []
    for gp in scoped:
        sp = parts.get(gp["id"])
        if sp is None or not in_state(scene, sp, period, hypothesis):
            continue
        rows.append((volume(gp["instances"], floor),) + axis_scores(scene, sp, gp.get("evidence")))
    return measure_parts(rows)


def report(scene, geometry):
    """What the compiler hands the page and the audit: periods, hypotheses, each part's state and rank, and the
    measure per period."""
    parts = {p["id"]: p for p in scene["parts"]}
    b = geometry["bounds"]
    largest = max(b["max"][k] - b["min"][k] for k in range(3))
    hyp = default_hypothesis(scene)
    out = {"periods": [dict(p) for p in periods(scene)], "default": default_period(scene),
           "hypotheses": [dict(x) for x in (scene["history"].get("hypotheses") or [])], "default_hypothesis": hyp,
           "built": scene["history"].get("built"), "claim": scene["history"].get("claim"),
           "ranks": RANKS, "parts": {}, "measure": {}}
    for gp in geometry["parts"]:
        sp = parts.get(gp["id"])
        if sp is None:
            continue
        size_m = max(max(i["max"][k] - i["min"][k] for k in range(3)) for i in gp["instances"]) if gp["instances"] else largest
        out["parts"][gp["id"]] = {"state": state_of(sp), "periods": member_periods(scene, sp),
                                  "rank": rank(scene, sp, gp.get("evidence"), size_m),
                                  "sources": sources_of(scene, sp)}
        via = basis_sources(scene, sp)
        if via:
            out["parts"][gp["id"]]["via_basis"] = via
    for p in period_ids(scene):
        out["measure"][p] = measure_scene(scene, geometry, p, hyp)
    if any(p.get("context") for p in scene["parts"]):
        out["context_measure"] = {p: measure_scene(scene, geometry, p, hyp, context=True) for p in period_ids(scene)}
    return out


def part_info(scene, part):
    """The per-part history the compiler writes into geometry.parts[] (what the page needs to draw states)."""
    h = part.get("history") or {}
    info = {"state": h.get("state", "surviving"), "periods": member_periods(scene, part)}
    for k in ("hypothesis", "band_m"):
        if k in h:
            info[k] = h[k]
    if h.get("alternatives"):
        info["alternatives"] = [dict(a) for a in h["alternatives"]]
    return info


# ---------------------------------------------------------------------------- the audit's historical pass

def audit(scene, geometry, add, errors, warnings, info):
    """Over- and under-claims, the measure and the claimed grade. Only for scenes with a history."""
    if not is_historical(scene):
        return
    source_kind = {s["id"]: s["kind"] for s in scene.get("sources", [])}
    facts = {f["key"]: f for f in scene.get("facts", [])}
    for sp in scene["parts"]:
        size, shape = _axes(sp)
        kind = source_kind.get(sp.get("source"))
        drawn = {"traced", "verified"} & {size, shape}   # the cited drawing already gives one axis: it is accounted for
        weak = [axis for axis, v in (("size", size), ("shape", shape)) if v == "inferred"]
        if weak and kind in SHAPE_SOURCES and not drawn:
            add(errors, "underclaim", sp["id"],
                "its %s %s inferred, but it cites %s (%s), which gives %s: claim %s as traced or verified, or move "
                "that source to history.sources if it does not show this part" % (
                    " and ".join(weak), "are" if len(weak) > 1 else "is", sp.get("source"), kind,
                    "them" if len(weak) > 1 else "it", "them" if len(weak) > 1 else "it"))
        if size == "inferred" and any(facts.get(b, {}).get("certainty") == "verified" and
                                      facts.get(b, {}).get("unit") in ("m", "mm", "cm") for b in _basis_keys(sp)):
            add(warnings, "underclaim", sp["id"],
                "its size is inferred, but a verified dimension is in its basis: if that dimension is this part's, "
                "its size is verified")
        if state_of(sp) == "lost" and size == "inferred" and shape == "inferred" and \
                any(q.get("id") != sp["id"] and state_of(q) == "surviving" and q.get("shape", {}).get("type") ==
                    sp.get("shape", {}).get("type") and q.get("role") == sp.get("role") and _kin(q["id"], sp["id"])
                    for q in scene["parts"]) and not sp.get("analogy"):
            add(warnings, "underclaim", sp["id"],
                "is lost and inferred, while a surviving part of the same kind stands in the same construct: if it "
                "was modelled on it, it is known by analogy (same building)")
        graded = [facts[k].get("grade") for k in _basis_keys(sp) if facts.get(k, {}).get("grade")
                  and facts[k].get("unit") in LENGTH_UNITS]   # a count or a date says nothing of a part's size
        if graded and size in STRONGER:
            best = max(graded, key=lambda g: STRONGER.index(g) if g in STRONGER else -1)
            if STRONGER.index(size) > STRONGER.index(best):
                add(errors, "overclaim", sp["id"], "its size is %s, but its basis facts are graded at most %s on import "
                    "(the dossier's own word was 'read in the source', not how it is known)" % (size, best))
            elif size in ("inferred", "analogy") and best in ("verified", "traced") and STRONGER.index(size) < STRONGER.index(best) \
                    and not sp.get("analogy"):
                add(warnings, "underclaim", sp["id"], "its size is %s, but its basis facts are graded %s: if they are this "
                    "part's dimensions, claim %s" % (size, best, best))
        if (sp.get("history") or {}).get("state") == "surviving" and "decorative" in (size, shape):
            add(errors, "overclaim", sp["id"], "a decorative part cannot be surviving: what survives is evidence")
    measured = [f["key"] for f in scene.get("facts", []) if f.get("certainty") == "verified" and f.get("unit") in LENGTH_UNITS
                and isinstance(f.get("value"), (int, float))]
    standing = [sp for sp in scene["parts"] if not sp.get("context") and state_of(sp) == "surviving" and
                "decorative" not in _axes(sp)]
    guessed = [sp["id"] for sp in standing if _axes(sp)[0] in ("inferred", "analogy")]
    # by built volume: a measured shaft outweighs its proportioned capital, abacus and flutes, which may stay inferred
    from . import scene as scene_mod
    b = scene_mod.part_bounds([gp for gp in geometry["parts"] if not gp.get("context")])
    floor = FLOOR_SHARE * max(b["max"][k] - b["min"][k] for k in range(3)) if b else 0.0
    vol = {gp["id"]: volume(gp["instances"], floor) for gp in geometry["parts"]}
    total = sum(vol.get(sp["id"], 0.0) for sp in standing)
    share = sum(vol.get(pid, 0.0) for pid in guessed) / total if total > 0 else 0.0
    if measured and len(standing) >= 3 and share > 0.5:
        add(warnings, "survivors-unmeasured", None,
            "%.0f%% of what survives (by volume; %d of %d parts) is sized as inferred or analogy, though the construct "
            "holds measured dimensions (%s). A surviving column whose total height and lower diameter are measured has "
            "its shaft sized verified (traced if the figure is secondhand): its diameter is measured and its height is "
            "the total less the capital. Only the subdivisions no survey gives (capital, abacus, flutes) stay inferred "
            "or analogy (first: %s)" % (100 * share, len(guessed), len(standing), ", ".join(measured[:4]),
                                         ", ".join(guessed[:5])))
    rep = report(scene, geometry)
    info["history"] = {"measure": rep["measure"], "ranks": _rank_counts(rep), "default": rep["default"]}
    if "context_measure" in rep:
        info["history"]["context_measure"] = rep["context_measure"]
    claim = scene["history"].get("claim")
    if claim is None:
        add(warnings, "no-claim", None, "the construct claims no grade: state the grade the audit computes (%s)" %
            ", ".join("%s: %s" % (p, m["grade"]) for p, m in rep["measure"].items() if m))
        return
    claims = claim if isinstance(claim, dict) else {p: claim for p in rep["measure"]}
    for p, said in claims.items():
        m = rep["measure"].get(p)
        if not m:
            continue
        got = GRADES.index(m["grade"])
        want = GRADES.index(said) if said in GRADES else got
        if want < got:
            add(errors, "overclaim", None, "%s claims %r, but its evidence measures %s (%.2f: %s)" % (
                p, said, m["grade"], m["value"], _axes_text(m)))
        elif want > got:
            add(errors, "underclaim", None, "%s claims only %r, but its evidence measures %s (%.2f: %s): claim at the "
                "strongest level the evidence supports" % (p, said, m["grade"], m["value"], _axes_text(m)))


LENGTH_UNITS = ("m", "mm", "cm", "km")
KIN_STOP = {"lost", "then", "now", "upper", "lower", "left", "right", "north", "south", "east", "west", "front",
            "back", "side", "end", "top", "low", "mid", "inner", "outer", "main", "part", "original", "restored", "surviving"}


def _fact_band(f):
    """A fact's band in metres (the import's `band`, else its tolerance), or None."""
    if not f or f.get("unit") not in LENGTH_UNITS:
        return None
    b = f.get("band", f.get("tolerance"))
    return b * {"m": 1, "mm": 0.001, "cm": 0.01, "km": 1000}[f["unit"]] if isinstance(b, (int, float)) else None


def _kin(a, b):
    """Two part ids that name the same kind of thing (column-north-3 and column-south-1 share "column")."""
    words = lambda x: {t for t in re.split(r"[-_\d]+", x.lower()) if len(t) > 2 and t not in KIN_STOP}
    return bool(words(a) & words(b))


def _axes_text(m):
    return ", ".join("%s %.2f" % (k, v) for k, v in m["axes"].items())


def _rank_counts(rep):
    out = {}
    for p in rep["parts"].values():
        out[p["rank"]] = out.get(p["rank"], 0) + 1
    return {str(k): out[k] for k in sorted(out)}


# ---------------------------------------------------------------------------- a plain construct of one state

def select(scene, period=None, hypothesis=None, default=True):
    """A plain construct of one period under one hypothesis: what every export of a historical construct reads.
    With `default`, a historical scene with no period named gives its default period and hypothesis; a scene with
    no history comes back unchanged."""
    import copy
    if not is_historical(scene):
        if period or hypothesis:
            raise ValueError("this construct has no history: it has no periods or hypotheses to choose from")
        return scene
    if period is None and default:
        period = default_period(scene)
    if hypothesis is None and default:
        hypothesis = default_hypothesis(scene)
    if period is not None and period not in period_ids(scene):
        raise ValueError("no period %r (it has %s)" % (period, ", ".join(period_ids(scene))))
    hyps = [x["id"] for x in scene["history"].get("hypotheses", [])]
    if hypothesis is not None and hypothesis not in hyps:
        raise ValueError("no hypothesis %r (it has %s)" % (hypothesis, ", ".join(hyps) or "none"))
    s = copy.deepcopy(scene)
    keep = [p for p in s["parts"] if in_state(scene, p, period, hypothesis)]
    if not keep:
        raise ValueError("period %r has no parts" % period)
    ids = {p["id"] for p in keep}
    gone = {p["id"]: p for p in s["parts"] if p["id"] not in ids}
    for p in keep:   # a comparable that is not in this period: the analogy names what that comparable rests on
        an = p.get("analogy")
        if an and an.get("of") in gone:
            q = gone[an["of"]]
            src = next(iter(sources_of(scene, q)), None)
            if src:
                p["analogy"] = dict(an, of=src, note=("%s (comparable %s, not in this period)" % (
                    an.get("note", ""), q["id"])).strip()[:300])
    s["parts"] = keep
    arts = []
    for a in s.get("articulations", []):
        a = dict(a, parts=[x for x in a.get("parts", []) if x in ids])
        if a["parts"]:
            arts.append(a)
    if "articulations" in s:
        s["articulations"] = arts
    for k in ("labels", "annotations"):
        if k in s:
            s[k] = [x for x in s[k] if x.get("part") in ids]
    if "anchors" in s:
        s["anchors"] = {k: v for k, v in s["anchors"].items() if not isinstance(v, dict) or v.get("part") in (None, *ids)}
    pres = s.get("presentation")
    if isinstance(pres, dict):
        for v in pres.get("views", []):
            if v.get("target") not in (None, *ids) and isinstance(v.get("target"), str):
                v.pop("target", None)
    label = next((p.get("label") for p in periods(scene) if p.get("id") == period), period)
    s["history"] = dict(s["history"], default=period)
    if hypothesis:
        s["history"]["default_hypothesis"] = hypothesis
    s["history"]["periods"] = [p for p in s["history"]["periods"] if p["id"] == period] if period else s["history"]["periods"]
    s["history"].pop("hypotheses", None) if hypothesis else None
    s["history"].pop("default_hypothesis", None) if hypothesis else None
    if isinstance(s["history"].get("claim"), dict):
        s["history"]["claim"] = s["history"]["claim"].get(period) or s["history"].pop("claim")
        if s["history"].get("claim") is None:
            s["history"].pop("claim", None)
    for p in s["parts"]:
        p["history"] = {k: v for k, v in p["history"].items() if not (k == "hypothesis" and hypothesis)}
        if period:
            p["history"]["periods"] = [period]
    if period:
        s["title"] = ("%s (%s)" % (s["title"], label))[:200]
    return s


# ---------------------------------------------------------------------------- worlds: placement provenance

TIERS = ("landmark", "fabric")
PLACEMENT_AXES = {"position": "band_m", "orientation": "band_deg", "footprint": "band_m"}
POSITION_CERTAINTIES = ("verified", "traced", "inferred")
# what each certainty of a placement may cite: survey, cadastre or LOD2 data verifies; a historic map or plan is
# traced; the photographs give an inferred position
POSITION_SOURCES = {"verified": ("dataset", "measurement"), "traced": ("drawing", "dataset", "measurement"),
                    "inferred": None}


def world_validate(doc, err):
    """A world's sources, history and each placement's provenance and periods (world.validate calls this)."""
    sids, kinds = [], {}
    from . import scene as scene_mod
    srcs = doc.get("sources", [])
    if not isinstance(srcs, list) or len(srcs) > 256:
        err("world.sources", "expected at most 256 sources")
        srcs = []
    for i, s in enumerate(srcs):
        w = "world.sources[%d]" % i
        if not isinstance(s, dict) or set(s) - {"id", "kind", "title", "rights", "ref", "date", "licence", "credit", "note",
                                                "cite"} \
                or not {"id", "kind", "title", "rights"} <= set(s):
            err(w, "expected {id, kind, title, rights, ref?, date?, licence?, credit?, note?, cite?}")
            continue
        if s["id"] in sids:
            err(w + ".id", "duplicate %r" % s["id"])
        sids.append(s["id"])
        kinds[s["id"]] = s["kind"]
        if s["kind"] not in scene_mod.SOURCE_KINDS:
            err(w + ".kind", "expected one of %s" % ", ".join(scene_mod.SOURCE_KINDS))
        if s["rights"] not in scene_mod.SOURCE_RIGHTS:
            err(w + ".rights", "expected one of %s" % ", ".join(scene_mod.SOURCE_RIGHTS))
    auth = doc.get("authoring")
    if isinstance(auth, dict) and "approach" in auth:
        from . import tiers
        tiers.check_approach(auth["approach"], err, "world.authoring.approach")
    h = doc.get("history")
    pids = []
    if h is not None:
        if not isinstance(h, dict) or set(h) - {"periods", "default", "claim", "note"} or not isinstance(h.get("periods"), list) \
                or not 1 <= len(h["periods"]) <= MAX_PERIODS:
            err("world.history", "expected {periods: [{id, label, kind, date?}], default?, claim?, note?}")
        else:
            kinds_p = []
            for i, p in enumerate(h["periods"]):
                w = "world.history.periods[%d]" % i
                if not isinstance(p, dict) or set(p) - {"id", "label", "date", "kind", "note"} or \
                        not isinstance(p.get("id"), str) or not isinstance(p.get("label"), str) or p.get("kind") not in PERIOD_KINDS:
                    err(w, "expected {id, label, kind: then | between | now, date?}")
                    continue
                if p.get("kind") != "now" and year_of(p.get("date")) is None:
                    err(w + ".date", "a %s period names its date" % p["kind"])
                pids.append(p["id"])
                kinds_p.append(p["kind"])
            if "now" in kinds_p and kinds_p[-1] != "now":
                err("world.history.periods", "NOW is the last period: periods run earliest first")
            if "default" in h and h["default"] not in pids:
                err("world.history.default", "names no period %r" % h.get("default"))
            cl = h.get("claim")
            if cl is not None and not (cl in GRADES or isinstance(cl, dict) and all(k in pids and v in GRADES for k, v in cl.items())):
                err("world.history.claim", "expected a grade (%s), or {period: grade}" % ", ".join(GRADES))
    for i, p in enumerate(doc.get("placements") or []):
        if not isinstance(p, dict):
            continue
        w = "world.placements[%d]" % i
        if "periods" in p:
            if not isinstance(p["periods"], list) or not p["periods"] or any(x not in pids for x in p["periods"]):
                err(w + ".periods", "expected ids of the world's history periods it stands in")
        pv = p.get("provenance")
        if pv is None:
            continue
        if not isinstance(pv, dict) or set(pv) - {"tier", "position", "orientation", "footprint", "note"}:
            err(w + ".provenance", "expected {tier, position, orientation?, footprint?, note?}")
            continue
        if pv.get("tier") not in TIERS:
            err(w + ".provenance.tier", "expected landmark (researched in full) or fabric (lighter research)")
        if "position" not in pv:
            err(w + ".provenance", "a placement's provenance gives at least its position")
        for axis, band in PLACEMENT_AXES.items():
            a = pv.get(axis)
            if a is None:
                continue
            aw = "%s.provenance.%s" % (w, axis)
            if not isinstance(a, dict) or set(a) - {"certainty", "source", band, "note"} or a.get("certainty") not in POSITION_CERTAINTIES:
                err(aw, "expected {certainty: verified | traced | inferred, source, %s, note?}" % band)
                continue
            if not isinstance(a.get(band), (int, float)) or isinstance(a.get(band), bool) or a[band] < 0:
                err(aw + "." + band, "every placement carries its error band (%s)" % ("metres" if band == "band_m" else "degrees"))
            src = a.get("source")
            if src is None and a["certainty"] != "inferred" or src is not None and src not in sids:
                err(aw + ".source", "a %s %s cites one of the world's sources" % (a["certainty"], axis) if src is None
                    else "unknown source %r" % src)
            elif src is not None and POSITION_SOURCES[a["certainty"]] and kinds.get(src) not in POSITION_SOURCES[a["certainty"]]:
                err(aw + ".certainty", "%s cannot make a %s %s (a %s source): %s" % (
                    src, a["certainty"], axis, kinds.get(src),
                    "survey, cadastre or LOD2 data verifies" if a["certainty"] == "verified" else "a plan or map traces"))
    return sids


def placement_score(p):
    pv = (p.get("provenance") or {}).get("position")
    return POSITION_SCORE.get(pv["certainty"], 0.1) if pv else 0.1


def placement_rank(p):
    """The order a world assembles in: surveyed, then traced, then inferred, then what says nothing."""
    pv = (p.get("provenance") or {}).get("position")
    return {"verified": 0, "traced": 1, "inferred": 2}.get(pv["certainty"], 3) if pv else 3


def world_measure(doc, g, period=None, context=False):
    """The world's measure per axis (identity, size, shape, position), weighted by built volume, over the placements
    standing in `period` and, in each, the parts its construct shows in that period (the world's period mapped to
    the construct's own: finding 36), at its default hypothesis."""
    recs = {r["id"]: r for r in g["world"]["placements"]}
    from . import scene as scene_mod
    scoped = [gp for gp in g["parts"] if bool(gp.get("context")) == context and not gp.get("sky")]
    b = scene_mod.part_bounds(scoped)
    if b is None:
        return None
    floor = FLOOR_SHARE * max(1e-6, min(max(b["max"][k] - b["min"][k] for k in range(3)), 100.0))
    rows = []
    for gp in scoped:
        r = recs.get(gp.get("placement"))
        if r is None or gp.get("sky"):
            continue
        if period and r.get("periods") and period not in r["periods"]:
            continue
        hist = gp.get("history")
        own = r.get("history") or {}
        ws = gp.get("world_state")
        if ws is not None:   # the compiler's state of this part in each world period
            if not ((ws.get("periods") or {}).get(period, ws) if period else ws)["present"]:
                continue
        elif hist and own.get("default") and own["default"] not in hist.get("periods", [own["default"]]):
            continue
        if hist and hist.get("hypothesis") and own.get("default_hypothesis") and hist["hypothesis"] != own["default_hypothesis"]:
            continue
        pseudo = {"certainty": gp.get("certainty_axes") or gp.get("certainty"), "history": hist or {},
                  "analogy": gp.get("analogy") or {}}
        ident, size, shape = axis_scores(None, pseudo, gp.get("evidence"), has_sources=bool(gp.get("source") or gp.get("basis")))
        rows.append((volume(gp["instances"], floor), ident, size, shape, placement_score(r)))
    return measure_parts(rows)


DATA_KINDS = ("dataset", "measurement", "drawing")


def approach_findings(doc, recs):
    """A measured world: its placements stand on measured data (a footprint, a surveyed position), or it says the
    research found none. A world (standard) is not asked for survey data; its constructs answer the audit's own
    never-all-inferred rule."""
    from . import tiers
    a = (doc.get("authoring") or {}).get("approach") or {}
    if tiers.approach_mode(a) != "measured":
        return []
    data = [s["id"] for s in doc.get("sources", []) if s.get("kind") in DATA_KINDS]
    placed = [r["id"] for r in recs if "sky" not in r]
    measured = [r["id"] for r in recs if any(((r.get("provenance") or {}).get(ax) or {}).get("certainty") in
                                             ("verified", "traced") for ax in ("position", "footprint"))]
    if a.get("data") == "none":
        return []
    if not data and not measured:
        return [("measured-no-data", "the world is a measured world, but it records no measured data: no footprint, height "
                 "or city dataset among its sources, no placement on a measured position. Record what you used "
                 "(`construct footprints`, in Hermes construct_command footprints, places constructs on open footprints), or, if none exists, set "
                 "authoring.approach.data to \"none\" and say so in the report")]
    if data and placed and not measured:
        return [("all-inferred", "the world is a measured world and holds measured data (%s), but no placement stands on it: "
                 "place each building on its footprint (`construct footprints`; in Hermes, construct_command footprints), with its position verified or "
                 "traced" % ", ".join(data[:4]))]
    return []


def world_audit(doc, g, add):
    """Placement provenance over- and under-claims, landmarks without provenance, dates that contradict the world's,
    the world's measure and its claimed grade. add(code, placement, message, error)."""
    hist = doc.get("history") or {}
    recs = g["world"]["placements"]
    if not hist and not any(r.get("provenance") for r in recs):
        return None
    kinds = {s["id"]: s["kind"] for s in doc.get("sources", [])}
    for r in recs:
        pv = r.get("provenance") or {}
        for axis in PLACEMENT_AXES:
            a = pv.get(axis)
            if a and a["certainty"] == "inferred" and kinds.get(a.get("source")) in ("dataset", "measurement"):
                add("underclaim", r["id"], "%s's %s is inferred but cites %s (%s): survey data verifies it" % (
                    r["id"], axis, a["source"], kinds[a["source"]]), True)
            if a and a["certainty"] == "inferred" and kinds.get(a.get("source")) == "drawing":
                add("underclaim", r["id"], "%s's %s is inferred but cites %s, a plan or map: it is traced" % (
                    r["id"], axis, a["source"]), True)
        if hist and not pv and "sky" not in r:
            add("no-provenance", r["id"], "%s says nothing of where its position comes from: give it provenance "
                "(position: certainty, source, band_m; and its tier)" % r["id"], False)
    then = next((p for p in hist.get("periods", []) if p.get("kind") == "then"), None)
    wy = year_of(then.get("date")) if then else None
    if wy is not None:
        for r in recs:
            built = (r.get("history") or {}).get("built")
            by = year_of(built, last=True) if built else None
            if by is not None and by > wy and not (r.get("periods") and then["id"] not in r["periods"]):
                add("date", r["id"], "%s was built %s, after the world's date %s: leave it out of %s (periods), or "
                    "correct the date" % (r["id"], built, then.get("date"), then["id"]), True)
    pids = [p["id"] for p in hist.get("periods", [])] or [None]
    measures = {}
    for p in pids:
        measures[p or "world"] = world_measure(doc, g, p)
    claim = hist.get("claim")
    if claim is not None:
        claims = claim if isinstance(claim, dict) else {k: claim for k in measures}
        for p, said in claims.items():
            m = measures.get(p)
            if not m:
                continue
            got, want = GRADES.index(m["grade"]), GRADES.index(said)
            if want < got:
                add("overclaim", None, "the world claims %r for %s, but its evidence measures %s (%.2f: %s)" % (
                    said, p, m["grade"], m["value"], _axes_text(m)), True)
            elif want > got:
                add("underclaim", None, "the world claims only %r for %s, but its evidence measures %s (%.2f: %s): "
                    "claim at the strongest level the evidence supports" % (said, p, m["grade"], m["value"], _axes_text(m)), True)
    elif measures and hist:   # a world without periods has nowhere to claim a grade: its report states it
        add("no-claim", None, "the world claims no grade: state the grade the audit computes (%s)" % ", ".join(
            "%s: %s" % (k, m["grade"]) for k, m in measures.items() if m), False)
    result = {"measure": measures}
    if any(gp.get("context") for gp in g["parts"]):
        result["context_measure"] = {p or "world": world_measure(doc, g, p, context=True) for p in pids}
    return result


def world_explain(doc, g, buildings, calibration=None, questions=None):
    """A world's final report in a fixed outline: how it was made (a world, or a measured world), how sure the world
    and each building are, the check, what is unknown, and the sources with their licences. `buildings`: {construct:
    (title, measure or None)} for the constructs it places."""
    from . import tiers
    a = (doc.get("authoring") or {}).get("approach") or {}
    mode = tiers.approach_mode(a)
    out = ["# %s: how it is known" % doc.get("title", doc.get("id", "the world")), ""]
    where = " of %s" % a["place"] if a.get("place") else ""
    when = " (%s)" % a["date"] if a.get("date") else ""
    if mode == "measured":
        out.append("Made as **a measured world**%s%s: open footprints, heights and city data where they exist, a short "
                   "dossier per building, the pictures for appearance.%s" % (where, when, (
                       " The research found no usable open data, so sizes come from the pictures." if a.get("data") == "none" else "")))
    elif mode == "standard":
        out.append("Made as **a world**%s%s: the pictures set the look; each building identified and researched by "
                   "name, the sizes that research found graded by their source, the rest worked out from the pictures "
                   "(inferred, and each part says so)." % (where, when))
    if a.get("fast"):
        out.append("A **fast** draft: one pass per construct, no judged rounds.")
    out += ([""] if out[-1] else []) + ["## How sure the world is", ""]
    m = world_measure(doc, g)
    if m:
        out.append("- **The world: %s** (%.2f of 1; %s)." % (m["grade"], m["value"], _axes_text(m)))
    context = world_measure(doc, g, context=True)
    if context:
        out.append("- **Context (not included in the subject): %s** (%.2f of 1; %s)." % (
            context["grade"], context["value"], _axes_text(context)))
    recs = [r for r in g["world"]["placements"] if "sky" not in r]
    seen = set()
    for r in recs:
        if r["construct"] in seen:
            continue
        seen.add(r["construct"])
        title, bm = buildings.get(r["construct"], (r.get("label") or r["construct"], None))
        pv = r.get("provenance") or {}
        pos = pv.get("position") or pv.get("footprint")
        where_from = ("position %s from %s (±%s m)" % (pos["certainty"], pos.get("source", "?"), pos.get("band_m", "?"))
                      if pos else "position worked out from the pictures")
        copies = sum(1 for x in recs if x["construct"] == r["construct"])
        out.append("- %s%s: %s; %s." % (title, " (×%d)" % copies if copies > 1 else "",
                                         ("%s (%.2f; size %.2f, shape %.2f)" % (bm["grade"], bm["value"], bm["axes"]["size"],
                                                                                bm["axes"]["shape"])) if bm else "no measure",
                                         where_from))
    out += ["", "## The held-out check", ""]
    if calibration and calibration.get("checks"):
        out.append("%d of %d checks fall inside the bands." % (calibration["inside"], calibration["checked"]))
        out.extend(_blindness_summary(calibration["checks"]))
        out.append("Held-out does not establish independence; source lineage and builder exposure are separate. "
                   "Comparisons with build values are consistency checks, not independent validation.")
        for r in calibration["checks"]:
            if r["status"] == "checked":
                unit = r.get("band_unit") or r.get("unit") or "m"
                diff = "%.12g %s off; " % (abs(r["difference"]), unit) if "difference" in r else ""
                out.append("- %s: the source gives %.12g, the world %.12g (%sband %s): %s." % (
                    r["key"], r["truth"], r["construct"], diff, _printed_band(r), "inside" if r["inside"] else "outside"))
            else:
                out.append("- %s: %s." % (r["key"], r["status"]))
            if r.get("band_basis", "").startswith("none"):
                out.append("  Uncertainty: " + r["band_basis"] + ".")
            out.append("  " + _check_lineage(r))
    else:
        out.append("**No independent check**: %s." % (
            "a world, not a measured one" if mode == "standard" else "no independent data was held out, or calibrate was not run"))
    out += ["", "## What is unknown", ""]
    qs = [q.strip() for q in (questions or "").splitlines() if q.strip().startswith(("-", "*"))]
    out += qs[:12] or ["- None recorded."]
    out += ["", "## Sources and licences", ""]
    for s in doc.get("sources", []):
        bits = [x for x in (s.get("credit"), s.get("licence") or s.get("rights"), s.get("date")) if x]
        out.append("- %s (%s)%s" % (s["title"], s["kind"], ": " + ", ".join(bits) if bits else ""))
    if not doc.get("sources"):
        out.append("- The world records no sources of its own; each construct lists its own.")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------- calibration against held-out truth

AXIS = {"x": 0, "y": 1, "z": 2}
BLINDNESS_GROUPS = ("blind", "non-blind", "unknown")


def _blindness(check):
    """Exposure is explicit boolean metadata, never inferred from a holdout or a numerical match."""
    value = check.get("blind")
    return ("blind" if value else "non-blind") if isinstance(value, bool) else "unknown"


def _blindness_totals(rows):
    totals = {}
    for group in BLINDNESS_GROUPS:
        members = [r for r in rows if _blindness(r) == group]
        checked = [r for r in members if r["status"] == "checked"]
        inside = sum(bool(r["inside"]) for r in checked)
        totals[group] = {"checked": len(checked), "inside": inside,
                         "rate": round(inside / len(checked), 3) if checked else None,
                         "keys": [r["key"] for r in members],
                         "unmapped": [r["key"] for r in members if r["status"] != "checked"]}
    return totals


def _blindness_summary(rows):
    totals = _blindness_totals(rows)
    return ["%s: %d of %d checked inside the bands%s." % (
        group.capitalize(), totals[group]["inside"], totals[group]["checked"],
        "; %d not checked" % len(totals[group]["unmapped"]) if totals[group]["unmapped"] else "")
        for group in BLINDNESS_GROUPS]


def _check_lineage(check):
    def text(key):
        value = check.get(key)
        return value.strip() if isinstance(value, str) and value.strip() else "unknown"
    return "Blindness: %s; reason: %s; lineage: %s. Source: %s." % (
        _blindness(check), text("blind_reason"), text("lineage"), text("source"))


def _boxes(geometry, pattern, period, scene, hypothesis):
    import fnmatch
    parts = {p["id"]: p for p in scene["parts"]}
    return [(gp, b) for gp in geometry["parts"] if fnmatch.fnmatch(gp["id"], pattern)
            and gp["id"] in parts and in_state(scene, parts[gp["id"]], period, hypothesis) for b in gp["instances"]]


LENGTH_SCALE = {"m": 1.0, "mm": 0.001, "cm": 0.01, "km": 1000.0}


# ---- measures that follow the geometry (a bounding box over-reads a curved beam and cannot see a refinement)

def _segments(scene, pattern, period, hypothesis):
    """The world-space edges of the matching parts present in the period: each triangle's three sides and each
    drawn line, every copy of a repeated part included."""
    import fnmatch
    from . import scene as scene_mod
    out = []
    for p in scene["parts"]:
        if not fnmatch.fnmatch(p["id"], pattern) or not in_state(scene, p, period, hypothesis):
            continue
        m = scene_mod._local_mesh(p["shape"], scene.get("seed", 0), fine=True)
        for f, _, _, _ in scene_mod._instances(p):
            for a, b, c in m.tris:
                A, B, C = f(a), f(b), f(c)
                out += [(A, B), (B, C), (C, A)]
            for a, b, _ in m.lines:
                out.append((f(a), f(b)))
    return out


def _station(segs, along, entry, key="at", fraction_key="at_fraction", default=None):
    """A coordinate along an axis: absolute (`at`, metres) or a fraction of the parts' own extent (`at_fraction`)."""
    if key in entry:
        return float(entry[key])
    lo = min(min(a[along], b[along]) for a, b in segs)
    hi = max(max(a[along], b[along]) for a, b in segs)
    return lo + (hi - lo) * float(entry.get(fraction_key, default if default is not None else 0.5))


def _cut(segs, along, t):
    """Where the edges cross the plane `along` = t."""
    pts = []
    for a, b in segs:
        da, db = a[along] - t, b[along] - t
        if da == 0 and db == 0:
            pts += [a, b]
        elif da * db <= 0 and a[along] != b[along]:
            u = da / (da - db)
            pts.append(tuple(a[k] + (b[k] - a[k]) * u for k in range(3)))
    return pts


def geometry_measure(scene, m, period, hypothesis):
    """The value (metres) of a section, rise, tilt or deviation measure; None when the parts have no geometry there.
    See docs/HISTORICAL.md, Calibration map format."""
    measure = m["measure"]
    if measure == "rise":
        ends = []
        for pt in m["points"]:
            segs = _segments(scene, pt["parts"], period, hypothesis)
            if not segs:
                return None
            al = AXIS[pt.get("along", "x")]
            cut = _cut(segs, al, _station(segs, al, pt))
            if not cut:
                return None
            k = AXIS[m.get("axis", "y")]
            ends.append(max(p[k] for p in cut) if pt.get("edge", "top") == "top" else min(p[k] for p in cut))
        return ends[1] - ends[0]
    segs = _segments(scene, m["parts"], period, hypothesis)
    if not segs:
        return None
    al = AXIS[m.get("along", "y" if measure in ("tilt", "deviation") else "x")]
    if measure == "section":
        cut = _cut(segs, al, _station(segs, al, m))
        k = AXIS[m["axis"]]
        return (max(p[k] for p in cut) - min(p[k] for p in cut)) if cut else None
    across = AXIS[m.get("toward" if measure == "tilt" else "across", "x")]
    lo, hi = float(m.get("from", 0.05 if measure == "tilt" else 0.02)), float(m.get("to", 0.95 if measure == "tilt" else 0.98))

    def at(f):
        cut = _cut(segs, al, _station(segs, al, {"at_fraction": f}))
        return (min(p[across] for p in cut), max(p[across] for p in cut)) if cut else None
    if measure == "tilt":   # the lean over the parts' whole height, from the section centres at two inner stations
        a, b = at(lo), at(hi)
        if a is None or b is None or hi <= lo:
            return None
        return abs((b[0] + b[1]) / 2 - (a[0] + a[1]) / 2) / (hi - lo)
    # deviation: the largest bulge of the half-width over the straight chord between the end stations (entasis)
    n = 24
    widths = [at(lo + (hi - lo) * i / n) for i in range(n + 1)]
    if any(w is None for w in widths):
        return None
    half = [(w[1] - w[0]) / 2 for w in widths]
    return max(half[i] - (half[0] + (half[-1] - half[0]) * i / n) for i in range(n + 1))


def _calibration_error(path, message) -> NoReturn:
    # The native CLI already renders SceneError as a diagnostic, without a traceback.
    from .scene import SceneError
    raise SceneError("calibration %s: %s (see docs/HISTORICAL.md, Calibration map format)" % (path, message))


def _calibration_number(value, path, nonnegative=True):
    valid = not isinstance(value, bool) and isinstance(value, (int, float))
    if valid:
        try:
            valid = math.isfinite(value) and (not nonnegative or value >= 0)
        except OverflowError:
            valid = False
    if not valid:
        _calibration_error(path, "expected a finite %snumber, not %r" % ("nonnegative " if nonnegative else "", value))


def _calibration_text(value, path):
    if not isinstance(value, str) or not value.strip():
        _calibration_error(path, "expected nonempty text")


def validate_calibration_map(scene, holdout, mapping, hypothesis=None):
    """Validate before measuring, including unused entries; missing endpoints remain an unmapped result."""
    if not isinstance(holdout, dict) or not isinstance(holdout.get("checks"), list):
        _calibration_error("holdout.checks", "expected an object containing a checks array")
    checks = {}
    for i, check in enumerate(holdout["checks"]):
        path = "holdout.checks[%d]" % i
        if not isinstance(check, dict):
            _calibration_error(path, "expected a check object")
        _calibration_text(check.get("key"), path + ".key")
        if check["key"] in checks:
            _calibration_error(path + ".key", "duplicate check key %r" % check["key"])
        _calibration_number(check.get("value"), path + ".value", nonnegative=False)
        _calibration_number(check.get("tolerance", 0), path + ".tolerance")
        unit = check.get("unit")
        if unit is not None and (not isinstance(unit, str) or unit not in (*LENGTH_UNITS, "count")):
            _calibration_error(path + ".unit", "expected m, mm, cm, km or count (omit for legacy metre checks)")
        checks[check["key"]] = check
    if not isinstance(mapping, dict):
        _calibration_error("map", "expected an object keyed by held-out check key, not a list or scalar")
    parts = {p["id"]: p for p in scene["parts"]}
    facts = {f["key"]: f for f in scene.get("facts", [])}
    if hypothesis is not None and hypothesis not in [h["id"] for h in scene.get("history", {}).get("hypotheses", [])]:
        _calibration_error("hypothesis", "unknown hypothesis %r" % hypothesis)
    common = {"measure", "endpoints", "period", "unbuilt"}
    band_keys = {"band_m", "band_fact", "band_from"}
    allowed = {"extent": common | band_keys | {"parts", "axis", "less"},
               "level": common | band_keys | {"parts", "edge"},
               "distance": common | {"parts", "axis", "band_m", "band_fact"},
               "count": common | {"parts"}, "not_built": {"measure", "why", "endpoints", "period"},
               # measures that follow the geometry, not its bounding box
               "section": common | band_keys | {"parts", "axis", "along", "at", "at_fraction"},
               "rise": common | {"points", "axis", "band_m", "band_fact"},
               "tilt": common | {"parts", "along", "toward", "from", "to", "band_m", "band_fact"},
               "deviation": common | {"parts", "along", "across", "from", "to", "band_m", "band_fact"}}
    for key, entry in mapping.items():
        path = "map[%r]" % key
        if not isinstance(key, str) or key not in checks:
            _calibration_error(path, "unknown check key; use a key from holdout.checks")
        if not isinstance(entry, dict):
            _calibration_error(path, "expected a measurement object")
        measure = entry.get("measure")
        if not isinstance(measure, str) or measure not in allowed:
            _calibration_error(path + ".measure", "expected extent, level, distance, count, section, rise, tilt, "
                                                  "deviation or not_built")
        unknown = set(entry) - allowed[measure]
        if unknown:
            hint = "; distance needs its own spacing band_m or band_fact, never a shaft's band_from" if measure == "distance" else ""
            _calibration_error(path, "unknown or inapplicable keys: %s%s" % (", ".join(sorted(map(str, unknown))), hint))
        for field in ("endpoints", "unbuilt", "why", "period", "band_fact", "band_from"):
            if field in entry:
                _calibration_text(entry[field], path + "." + field)
        if "period" in entry and entry["period"] not in period_ids(scene):
            _calibration_error(path + ".period", "unknown period %r; use %s" % (entry["period"], period_ids(scene)))
        if measure == "not_built":
            if "why" not in entry:
                _calibration_error(path + ".why", "name why this check was deliberately left unbuilt")
            continue
        patterns = entry.get("parts")
        if measure == "rise":
            pts = entry.get("points")
            if not isinstance(pts, list) or len(pts) != 2 or not all(isinstance(x, dict) for x in pts):
                _calibration_error(path + ".points", 'rise takes two points, e.g. [{"parts": "stylobate-*", "along": "x", '
                                                     '"at_fraction": 0}, {"parts": "stylobate-*", "along": "x", "at_fraction": 0.5}]')
            for j, pt in enumerate(pts):
                if set(pt) - {"parts", "along", "at", "at_fraction", "edge"} or not isinstance(pt.get("parts"), str):
                    _calibration_error("%s.points[%d]" % (path, j), "expected {parts, along, at or at_fraction, edge}")
                if pt.get("along", "x") not in AXIS or pt.get("edge", "top") not in ("top", "bottom"):
                    _calibration_error("%s.points[%d]" % (path, j), "along is x, y or z; edge top or bottom")
            if "axis" in entry and entry["axis"] not in AXIS:
                _calibration_error(path + ".axis", "expected x, y or z")
            for field in ("band_m",):
                if field in entry:
                    _calibration_number(entry[field], path + "." + field)
            if checks[key].get("unit") == "count":
                _calibration_error(path, "rise measures length; truth unit count requires measure count")
            continue
        if measure in ("section", "tilt", "deviation"):
            for field in ("along", "toward", "across"):
                if field in entry and entry[field] not in AXIS:
                    _calibration_error(path + "." + field, "expected x, y or z")
            if measure == "section" and entry.get("axis") not in AXIS:
                _calibration_error(path + ".axis", "section measures along x, y or z (the height of a beam: y)")
            for field in ("at_fraction", "from", "to"):
                if field in entry and not (isinstance(entry[field], (int, float)) and 0 <= entry[field] <= 1):
                    _calibration_error(path + "." + field, "a fraction of the parts' extent, 0 to 1")
            if "at" in entry:
                _calibration_number(entry["at"], path + ".at", nonnegative=False)
        if measure == "distance":
            if not isinstance(patterns, list) or len(patterns) != 2 or any(not isinstance(x, str) or not x.strip() for x in patterns):
                _calibration_error(path + ".parts", 'distance requires exactly two nonempty part patterns, e.g. ["column-a", "column-b"]')
        elif not isinstance(patterns, str) or not patterns.strip():
            _calibration_error(path + ".parts", '%s requires one nonempty part glob string (not a list); use e.g. "column-*"' % measure)
        if measure == "extent" and "axis" not in entry:
            _calibration_error(path + ".axis", "extent requires x, y or z")
        if "axis" in entry and (not isinstance(entry["axis"], str) or entry["axis"] not in AXIS):
            _calibration_error(path + ".axis", "expected x, y or z")
        if "edge" in entry and (not isinstance(entry["edge"], str) or entry["edge"] not in ("top", "bottom")):
            _calibration_error(path + ".edge", "expected top or bottom")
        for field in ("band_m", "less"):
            if field in entry:
                _calibration_number(entry[field], path + "." + field)
        if sum(field in entry for field in band_keys) > 1:
            _calibration_error(path, "choose only one band source: band_m, band_fact or band_from")
        if "band_from" in entry and entry["band_from"] not in parts:
            _calibration_error(path + ".band_from", "unknown part id %r" % entry["band_from"])
        if "band_fact" in entry:
            fact = facts.get(entry["band_fact"])
            if not fact or fact.get("unit") not in LENGTH_UNITS:
                _calibration_error(path + ".band_fact", "name a scene length fact for this measured quantity (not a count, diameter or unrelated basis fact)")
            _calibration_number(fact.get("band", fact.get("tolerance")), path + ".band_fact's band/tolerance")
        check = checks[key]
        if measure == "count":
            if check.get("unit") not in (None, "count") or check["value"] < 0 or int(check["value"]) != check["value"]:
                _calibration_error(path, "count requires a nonnegative integer truth value in unit count")
        elif check.get("unit") == "count":
            _calibration_error(path, "%s measures length; truth unit count requires measure count" % measure)


def _part_calibration_band(part, facts):
    value = (part.get("history") or {}).get("band_m")
    if value is not None:
        _calibration_number(value, "part[%r].history.band_m" % part["id"])
        return value, "the parts' band_m"
    bands = []
    for key in _basis_keys(part):
        fact = facts.get(key)
        if fact and fact.get("unit") in LENGTH_UNITS and ("band" in fact or "tolerance" in fact):
            _calibration_number(fact.get("band", fact.get("tolerance")), "fact[%r].band/tolerance" % key)
            bands.append(_fact_band(fact))
    return (max(bands), "its basis facts' bands") if bands else (0.0, "none: no band_m on the parts, none on their basis facts")


def _endpoint_band(low_boxes, high_boxes, parts, facts, low_edge, high_edge, axis):
    """Add endpoint uncertainties, not unrelated interior parts; one box's extent has one size band."""
    def endpoint(boxes, edge, choose):
        extreme = choose(b[edge][axis] for _, b in boxes)
        candidates = [(gp, b) for gp, b in boxes if math.isclose(b[edge][axis], extreme, abs_tol=1e-10, rel_tol=0)]
        return max(candidates, key=lambda pair: _part_calibration_band(parts[pair[0]["id"]], facts)[0])
    low = endpoint(low_boxes, low_edge, min)
    high = endpoint(high_boxes, high_edge, max if high_edge == "max" else min)
    selected = [low] if low[1] is high[1] else [low, high]
    components = []
    for gp, _ in selected:
        value, basis = _part_calibration_band(parts[gp["id"]], facts)
        components.append({"part": gp["id"], "band_m": value, "basis": basis})
    basis = components[0]["basis"] if len(components) == 1 else "sum of the endpoint bands (worst-case propagation)"
    if any(c["basis"].startswith("none") for c in components):
        basis = "none: missing endpoint uncertainty; give each endpoint part a band, or give the map band_m/band_fact"
    return sum(c["band_m"] for c in components), basis, components


def calibrate(scene, geometry, holdout, mapping, hypothesis=None):
    """Measure a validated, frozen map against held-out values. See docs/HISTORICAL.md for the full schema,
    endpoint propagation and dedicated distance bands. All result lengths/bands use each truth check's unit."""
    validate_calibration_map(scene, holdout, mapping, hypothesis)
    hypothesis = hypothesis or default_hypothesis(scene)
    parts = {p["id"]: p for p in scene["parts"]}
    facts = {f["key"]: f for f in scene.get("facts", [])}
    rows = []
    for c in holdout["checks"]:
        m = mapping.get(c["key"])
        row = {"key": c["key"], "truth": c["value"], "unit": c.get("unit"), "truth_tolerance": c.get("tolerance", 0),
               "source": c.get("source"), "blind": c.get("blind") if isinstance(c.get("blind"), bool) else None,
               "blind_reason": c.get("blind_reason"), "lineage": c.get("lineage"), "blindness": _blindness(c)}
        if m is None:
            rows.append(dict(row, status="unmapped"))
            continue
        if m["measure"] == "not_built":
            rows.append(dict(row, status="not built: " + m["why"]))
            continue
        if "endpoints" not in m:
            rows.append(dict(row, status="unmapped: the map names no endpoints for this check"))
            continue
        row["endpoints"] = m["endpoints"]
        if "unbuilt" in m:
            rows.append(dict(row, status="not checked: the construct does not build " + m["unbuilt"]))
            continue
        period = m.get("period", default_period(scene))
        measure = m["measure"]
        if measure == "count":
            n = len(_boxes(geometry, m["parts"], period, scene, hypothesis))
            row.update(construct=n, band=0, construct_band=0, effective_band=0, band_unit="count",
                       band_components={"construct": 0, "truth_tolerance": 0, "unit": "count"},
                       band_basis="exact count; truth tolerance is not applied", inside=n == c["value"], period=period)
        else:
            components = []
            if measure in ("section", "rise", "tilt", "deviation"):
                val = geometry_measure(scene, m, period, hypothesis)
                if val is None:
                    rows.append(dict(row, status="no parts", period=period))
                    continue
                import fnmatch
                groups = [pt["parts"] for pt in m["points"]] if measure == "rise" else [m["parts"]]
                band, band_basis = 0.0, ""
                for g in groups:   # a measure across parts: each part's band (the widest of a group), added
                    got = [(_part_calibration_band(p, facts), p["id"]) for p in scene["parts"]
                           if fnmatch.fnmatch(p["id"], g) and in_state(scene, p, period, hypothesis)]
                    if got:
                        (b, basis), pid = max(got, key=lambda x: x[0][0])
                        band += b
                        components.append({"part": pid, "band_m": b, "basis": basis})
                band_basis = ("the measured parts' bands (%s)" % "; ".join("%s: %s" % (c["part"], c["basis"]) for c in components)
                              if components else "none: give the map band_m or band_fact")
                if any(c["basis"].startswith("none") for c in components):
                    band_basis = "none: missing part uncertainty; give the parts a band, or give the map band_m/band_fact"
            elif measure in ("extent", "level"):
                bs = _boxes(geometry, m["parts"], period, scene, hypothesis)
                if not bs:
                    rows.append(dict(row, status="no parts", period=period))
                    continue
                if measure == "extent":
                    k = AXIS[m["axis"]]
                    val = max(b["max"][k] for _, b in bs) - min(b["min"][k] for _, b in bs) - m.get("less", 0.0)
                    endpoint_args = (bs, bs, "min", "max", k)
                else:
                    all_boxes = _boxes(geometry, "*", period, scene, hypothesis)
                    ground = min(b["min"][1] for _, b in all_boxes)
                    edge = "max" if m.get("edge", "top") == "top" else "min"
                    val = (max(b[edge][1] for _, b in bs) if edge == "max" else min(b[edge][1] for _, b in bs)) - ground
                    endpoint_args = (all_boxes, bs, "min", edge, 1)
                band, band_basis = 0.0, ""
                if not any(field in m for field in ("band_m", "band_fact", "band_from")):
                    lo, hi, le, he, k = endpoint_args
                    band, band_basis, components = _endpoint_band(lo, hi, parts, facts, le, he, k)
            else:
                a, b = (_boxes(geometry, x, period, scene, hypothesis) for x in m["parts"])
                if not a or not b:
                    rows.append(dict(row, status="no parts", period=period))
                    continue
                ca = [(a[0][1]["min"][k] + a[0][1]["max"][k]) / 2 for k in range(3)]
                cb = [(b[0][1]["min"][k] + b[0][1]["max"][k]) / 2 for k in range(3)]
                ks = [AXIS[m["axis"]]] if "axis" in m else [0, 1, 2]
                val = math.sqrt(sum((ca[k] - cb[k]) ** 2 for k in ks))
                band, band_basis = 0.0, "none: distance needs a dedicated spacing band_m or band_fact; size/diameter bands are not position bands"
            if "band_m" in m:
                band, band_basis = m["band_m"], "the map's band_m (whole measurement)"
            elif "band_fact" in m:
                band = _fact_band(facts[m["band_fact"]])
                if band is None:
                    _calibration_error("map[%r].band_fact" % c["key"], "the referenced measurement fact has no length band")
                band_basis = "spacing/measurement fact %s: %s" % (
                    m["band_fact"], facts[m["band_fact"]].get("band_basis", "its band or tolerance"))
            elif "band_from" in m:
                band, band_basis = _part_calibration_band(parts[m["band_from"]], facts)
                if not band_basis.startswith("none"):
                    band_basis = "explicit whole-measurement band_from %s: %s" % (m["band_from"], band_basis)
                else:
                    band_basis += "; requested by band_from %s" % m["band_from"]
            unit = c.get("unit") or "m"
            scale = LENGTH_SCALE[unit]
            val, band = val / scale, band / scale
            diff = val - c["value"]
            total_band = band + row["truth_tolerance"]
            row.update(construct=val, difference=diff, band=total_band, effective_band=total_band, construct_band=band,
                       band_unit=unit, band_components={"construct": band, "truth_tolerance": row["truth_tolerance"], "unit": unit},
                       band_basis=band_basis, endpoint_bands=components, period=period,
                       inside=abs(diff) <= total_band or math.isclose(abs(diff), total_band, rel_tol=1e-12, abs_tol=0))
        rows.append(dict(row, status="checked"))
    checked = [r for r in rows if r["status"] == "checked"]
    inside = sum(1 for r in checked if r["inside"])
    return {"hypothesis": hypothesis, "checks": rows, "checked": len(checked), "inside": inside,
            "rate": round(inside / len(checked), 3) if checked else None,
            "blindness": _blindness_totals(rows),
            "unmapped": [r["key"] for r in rows if r["status"] != "checked"]}


def _printed_band(row):
    unit = row.get("band_unit") or row.get("unit") or "m"
    text = "±%.12g %s" % (row["band"], unit)
    if "construct_band" in row and unit != "count":
        text += " (construct %.12g + truth tolerance %.12g)" % (row["construct_band"], row["truth_tolerance"])
    return text


def format_calibration(rep):
    out = ["calibration%s: %s of %s held-out checks inside their bands%s" % (
        " (%s)" % rep["hypothesis"] if rep["hypothesis"] else "", rep["inside"], rep["checked"],
        " (%.0f%%)" % (100 * rep["rate"]) if rep["rate"] is not None else "")]
    out.extend("  " + line for line in _blindness_summary(rep["checks"]))
    out.append("  Held-out does not establish independence; source lineage and builder exposure are separate.")
    for r in rep["checks"]:
        out.append("  %s: %s" % (r["key"], _check_lineage(r)))
        if r["status"] != "checked":
            out.append("  %-40s %s" % (r["key"], r["status"]))
            continue
        out.append("  %-40s truth %.12g, construct %.12g (%s), band %s: %s" % (
            r["key"], r["truth"], r["construct"], "%+.12g" % r["difference"] if "difference" in r else "count",
            _printed_band(r), "inside" if r["inside"] else "OUTSIDE"))
        if r.get("band_basis", "").startswith("none"):
            out.append("    " + r["band_basis"])
    return out


# ---------------------------------------------------------------------------- the report in plain words

RANK_WORDS = {1: ("survives", "survive"), 2: ("comes from measured or documented evidence", "come from measured or documented evidence"),
              3: ("is traced from plans or drawings", "are traced from plans or drawings"),
              4: ("rests on several indirect sources", "rest on several indirect sources"),
              5: ("is by analogy with a surviving or comparable part", "are by analogy with a surviving or comparable part"),
              6: ("is inferred from one source", "are inferred from one source"),
              7: ("is illustrative (designed where nothing says)", "are illustrative (designed where nothing says)")}


def fit_defects(scene, cells=240, hidden=None):
    """What pokes through what, per period (the default hypothesis), measured on the solids: [(period, issue)]. A
    part of another period or hypothesis is never in the same solid, so mutually exclusive versions do not count.
    With a list as `hidden`, the parts almost wholly inside another ("buried": not a defect, a solid never shows
    them) are put in it, once each."""
    from . import fit as fit_mod
    out, seen = [], set()
    for p in periods(scene) or [{"id": None}]:
        sc = select(scene, p["id"])
        for i in fit_mod.check(sc, cells=cells)["issues"]:
            if i["code"] in ("pokes", "crosses-glass", "open"):
                out.append((p["id"], i))
            elif i["code"] == "buried" and hidden is not None and i["parts"][0] not in seen:
                seen.add(i["parts"][0])
                hidden.append((p["id"], i))
    return out


def _defect_lines(defects, reasons):
    lines = []
    for period, i in defects[:40]:
        key = " / ".join(i["parts"])
        why = next((r for k, r in reasons.items() if k in i["parts"] or k == key), None)
        lines.append("- %s%s: %s%s" % (key, " (%s)" % period if period else "", i["message"][:160],
                                       (" **Kept, because:** " + why) if why else " **Open.**"))
    if len(defects) > 40:   # the rest by name, so each can be fixed or given its reason
        lines.append("- and %d more: %s" % (len(defects) - 40, "; ".join(
            "%s%s" % (" / ".join(i["parts"]), " (%s)" % pe if pe else "") for pe, i in defects[40:])))
    return lines


def explain(scene, geometry, calibration=None, questions=None, no_holdout=None, defects=None, reasons=None, hidden=None):
    """The builder's final report, in a fixed outline: how sure each period is, what survives and how the rest is
    known, the held-out check with exposure and lineage, the open questions. Plain words, numbers, no hedges."""
    rep = geometry["history"]
    parts = {p["id"]: p for p in scene["parts"]}
    out = ["# %s: then and now" % scene["title"], "", "## How sure each period is", ""]
    for p in periods(scene):
        m = rep["measure"].get(p["id"])
        if not m:
            continue
        here = [pid for pid in rep["parts"] if not parts[pid].get("context") and
                in_state(scene, parts[pid], p["id"], rep.get("default_hypothesis"))]
        counts = {}
        for pid in here:
            counts[rep["parts"][pid]["rank"]] = counts.get(rep["parts"][pid]["rank"], 0) + 1
        how = "; ".join("%d %s" % (counts[r], RANK_WORDS[r][counts[r] != 1]) for r in sorted(counts))
        out.append("- **%s%s: %s** (%.2f of 1; identity %.2f, size %.2f, shape %.2f). Of its %d parts, %s." % (
            p.get("label", p["id"]), " (%s)" % p["date"] if p.get("date") and p.get("kind") != "now" else "",
            m["grade"], m["value"], m["axes"]["identity"], m["axes"]["size"], m["axes"]["shape"], len(here), how))
    for p in periods(scene):
        m = rep.get("context_measure", {}).get(p["id"])
        if m:
            out.append("- **%s context (not included in the subject): %s** (%.2f of 1; %s)." % (
                p.get("label", p["id"]), m["grade"], m["value"], _axes_text(m)))
    hyps = scene["history"].get("hypotheses") or []
    if hyps:
        out += ["", "Where scholars disagree, the construct carries %d reconstructions; it shows %s by default (%s)." % (
            len(hyps), next((h["label"] for h in hyps if h["id"] == rep.get("default_hypothesis")), hyps[0]["label"]),
            "; ".join("%s: %s confidence" % (h["label"], h["confidence"]) for h in hyps))]
    out += ["", "## The held-out check", ""]
    if calibration and calibration.get("checks"):
        c = calibration
        out.append("%d of %d checks fall inside the construct's bands%s." % (
            c["inside"], c["checked"], " (%.0f%%)" % (100 * c["rate"]) if c.get("rate") is not None else ""))
        out.extend(_blindness_summary(c["checks"]))
        out.append("Held-out does not establish independence; source lineage and builder exposure are separate. "
                   "Comparisons with build values are consistency checks, not independent validation.")
        for r in c["checks"]:
            if r["status"] == "checked":
                unit = " %s" % r["unit"] if r.get("unit") and r["unit"] != "count" else ""
                diff = ("%.12g%s off" % (abs(r["difference"]), unit)) if "difference" in r else "a count"
                out.append("- %s%s: the source gives %.12g%s, the construct %.12g%s (%s; band %s): %s." % (
                    r["key"], " (%s)" % r["endpoints"] if r.get("endpoints") else "", r["truth"], unit, r["construct"],
                    unit, diff, _printed_band(r), "inside" if r["inside"] else "outside"))
            else:
                out.append("- %s: %s." % (r["key"], r["status"]))
            if r.get("band_basis", "").startswith("none"):
                out.append("  Uncertainty: " + r["band_basis"] + ".")
            out.append("  " + _check_lineage(r))
    else:   # a consistency check against values the build used is not a check: it is never counted as one
        out.append("**No independent check**: %s. A comparison with values the construct was built from is a "
                   "consistency check, not this one." % (no_holdout.rstrip(".") if no_holdout else
                                                          "nothing was held out, or calibrate was not run"))
    if defects is not None:
        reasons = reasons or {}
        out += ["", "## Known defects (the fit check, per period)", ""]
        if not defects:
            out.append("None: nothing pokes through another part, crosses glass or is left open.")
        else:
            unexplained = [d for d in defects if not any(k in d[1]["parts"] or k == " / ".join(d[1]["parts"]) for k in reasons)]
            out += _defect_lines(defects, reasons)
            if unexplained:
                out += ["", "**Not done:** %d defect%s open without a reason. Fix each, or say why it stays in "
                        "`defects.md` (one `- <part id>: <reason>` line each)." % (len(unexplained), "" if len(unexplained) == 1 else "s")]
        if hidden:   # the fit check's "buried": shown, so the report and the check say the same, but not a defect
            out += ["", "Hidden inside another part (not a defect: a solid never shows them, a print or kit leaves them "
                        "out): " + "; ".join("%s inside %s%s" % (i["parts"][0], i["parts"][1], " (%s)" % pe if pe else "")
                                             for pe, i in hidden[:24]) +
                    ("; and %d more" % (len(hidden) - 24) if len(hidden) > 24 else "") + "."]
    out += ["", "## Open questions", ""]
    qs = [q.strip() for q in (questions or "").splitlines() if q.strip().startswith(("-", "*"))]
    out += qs[:12] or ["- None recorded."]
    out += ["", "This is an evidence-shaded reconstruction, not the scholarly record: each reconstructed part names its "
                "basis, and the provenance view (P) shows how every part is known."]
    return "\n".join(out) + "\n"
