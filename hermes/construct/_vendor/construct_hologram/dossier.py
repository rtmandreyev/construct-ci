"""A research dossier into a construct's build input (docs/HISTORICAL.md, "From a dossier to a build").

A dossier's facts say what was *read* in a source: "verified" there means the number is printed in the cited
publication, and its tolerance is the precision of the printed digits. A construct's certainty says how a thing is
*known*. Importing re-grades every fact, never passing the dossier's grade through:

- `verified`: a direct survey or excavation measurement of what survives;
- `traced`: read from a plan or drawing, or a measurement reported secondhand;
- `analogy`: a scholar's reconstruction (proportions, restorations, options, bounds);
- `inferred`: anything else derived (a computed value, an interpretation).

Explicit fact grades (or traced/analogy certainty), source grades and per-fact config overrides take precedence
over the legacy source-kind/note rules. Every legacy note-driven grade change is reported. Imported facts keep
the dossier's own `dossier_certainty` and `dossier_tolerance`, so the re-grading stays visible.

Bands use a stated reading tolerance, survey precision ("±0.02 m") or the spread between build sources of the same
quantity (half the range); assumptions by grade are only the fallback when none is stated. Reconstructed outlines
have a provisional 1% minimum band. Upper and lower bounds are inequalities: they never set a value or a spread.

The held-out set: every fact the site's ground truth checks against, or that the import file holds out (by key, key
pattern or source), is written to a separate file the builder never reads; `check_build` fails when a held-out key
reaches the build input.
"""

import fnmatch
import json
import math
import re
from pathlib import Path

GRADES = ("verified", "traced", "analogy", "inferred")
OUTLINE_FLOOR = 0.01   # PROVISIONAL: a reconstructed outline's band, at least this share of its length (see import_dossier)
LENGTH = {"m": 1.0, "cm": 0.01, "mm": 0.001}
ASSUMED = {"verified": (0.005, 0.01), "traced": (0.01, 0.02), "analogy": (0.03, 0.05), "inferred": (0.05, 0.1)}
SECONDHAND = re.compile(r"-via-|\bsecondary report\b|\bas reported\b|\breported by\b|\bnot inspected\b|"
                        r"\bquoted\b|\bsecondhand\b|\bcorresponds to\b", re.I)
RECONSTRUCTED = re.compile(r"reconstruct|restor|\boption\b|upper[- ]bound|lower[- ]bound|\bmaximum\b|\bminimum\b|"
                           r"\bproposed\b|\bproportion|\binterpretation\b|\bconjectur|\bhypothe", re.I)
MEASURED = re.compile(r"\bmeasured\b|\bmeasurement\b|\bsurvey|\blevelling\b|\bNOW geometry\b|\bsurviving\b", re.I)
PLAN = re.compile(r"\bplan\b|\bplate\b|\bfig\.|\bdrawing\b|\bmap\b|\bscale\b", re.I)
ROUNDED = re.compile(r"\brounded\b|\bjust below\b|\babout\b|\bapproximate", re.I)
BOUND = re.compile(r"upper[- ]bound|\bmaximum\b|lower[- ]bound|\bminimum\b", re.I)
# worked out from other evidence: "reconstructed from surviving capitals" is a reconstruction, whatever survives
DERIVED = re.compile(r"\b(?:reconstructed|derived|estimated|calculated|computed|inferred|extrapolated|scaled) from\b|"
                     r"\bby proportion\b|\bproportional\b", re.I)
NEGATED = re.compile(r"\bnot (?:an? |the )?(?:\w+ )?(?:surviving|measured|measurement|survey\w*|intact)\b[\w ]*", re.I)
STATED = re.compile(r"±\s*(\d+(?:\.\d+)?)\s*(mm|cm|m)\b")


class DossierError(ValueError):
    pass


def config_schema():
    """JSON Schema for import configs; also used by the dependency-free validator below.

    The format/version may be omitted for older configs, but are checked when present.
    Tolerances are in the fact's unit; band_m is always in metres.
    """
    text = {"type": "string", "minLength": 1}
    nonnegative = {"type": "number", "minimum": 0}
    grading = {"grade": {"enum": list(GRADES)}, "reason": text,
               "reconstructed_outline": {"type": "boolean"}}
    override = dict(grading, quantity=text, band_m=nonnegative, band_reason=text,
                    reading_tolerance=nonnegative)
    strings = {"type": "array", "items": text}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Construct dossier import config", "type": "object", "additionalProperties": False,
        "properties": {
            "format": {"enum": ["construct-dossier-import"]},
            "version": {"type": "integer", "enum": [1]},
            # the config's own notes for whoever reads it next: what it is for, why these are held out (never read
            # for meaning; the starter configs carry them)
            "about": text,
            "holdout": {"type": "object", "additionalProperties": False,
                        "properties": dict({k: strings for k in ("keys", "patterns", "sources", "note_words", "keep")},
                                           truth_checks={"type": "boolean"}, why=text)},
            "qualifiers": strings,
            "source_grades": {"type": "object", "additionalProperties": {
                "type": "object", "additionalProperties": False, "required": ["grade"], "properties": grading}},
            "overrides": {"type": "object", "additionalProperties": {
                "type": "object", "additionalProperties": False, "properties": override}},
        },
    }


def _validate(value, schema, path):
    """Validate the small JSON Schema vocabulary used by config_schema, without extra packages."""
    typ = schema.get("type")
    good = {"object": isinstance(value, dict), "array": isinstance(value, list),
            "string": isinstance(value, str), "boolean": isinstance(value, bool),
            "number": isinstance(value, (int, float)) and not isinstance(value, bool),
            "integer": isinstance(value, int) and not isinstance(value, bool)}
    if typ and not good[typ]:
        raise DossierError("%s: expected %s" % (path, typ))
    if "enum" in schema and value not in schema["enum"]:
        raise DossierError("%s: expected one of %s, got %r" % (path, schema["enum"], value))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(value) or value < schema.get("minimum", -math.inf):
            raise DossierError("%s: expected a finite number >= %s" % (path, schema.get("minimum", "-infinity")))
    if isinstance(value, str) and len(value.strip()) < schema.get("minLength", 0):
        raise DossierError("%s: expected nonempty text" % path)
    if typ == "object" and isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                raise DossierError("%s.%s: required" % (path, key))
        props = schema.get("properties", {})
        for key, item in value.items():
            rule = props.get(key, schema.get("additionalProperties", True))
            if rule is False:
                raise DossierError("%s.%s: unknown key" % (path, key))
            if isinstance(rule, dict):
                _validate(item, rule, "%s.%s" % (path, key))
    elif typ == "array" and isinstance(value, list):
        for i, item in enumerate(value):
            _validate(item, schema["items"], "%s[%d]" % (path, i))


def validate_config(config):
    _validate(config, config_schema(), "config")
    return config


LATER = re.compile(r"\brebuil|\breconstructed\b|\breconstruction\b|\breopen|\brestor|\bre-?erect|\bresurvey|"
                   r"\banastylosis\b|\breplica\b|\bwiederaufbau|\bdocumented in (19|20)\d\d", re.I)


def later_state(facts, sources):
    """The facts and sources that say the thing was rebuilt, restored or surveyed again later: a held-out check
    likely exists (its values are what the reconstruction is checked against)."""
    hits = []
    for f in facts:
        text = "%s %s %s" % (f.get("key"), f.get("value"), f.get("note") or "")
        if LATER.search(text):
            hits.append("fact %s" % f.get("key"))
    for s in sources:
        if LATER.search("%s %s" % (s.get("title"), s.get("note") or "")):
            hits.append("source %s" % s.get("id"))
    return hits


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except FileNotFoundError:
        if default is not None:
            return default
        raise DossierError("missing %s" % p)
    except ValueError as e:
        raise DossierError("%s is not JSON: %s" % (p, e))


INTERPRETED = re.compile(r"\bassociat|\battribut|\binterpret|\bidentif(?:y|ied) as\b", re.I)


def grade(fact, kind):
    """Explicit grade (or traced/analogy certainty) wins over free text.

    Older dossiers without those fields retain the legacy rules. import_dossier reports
    every legacy note-driven grade change instead of silently trusting a wording match.
    """
    if "grade" in fact:
        if fact["grade"] not in GRADES:
            raise DossierError("fact %s.grade: expected one of %s" % (fact.get("key"), GRADES))
        if "grade_reason" in fact:
            _validate(fact["grade_reason"], {"type": "string", "minLength": 1},
                      "fact %s.grade_reason" % fact.get("key"))
        return fact["grade"], fact.get("grade_reason") or "explicit dossier grade"
    if fact.get("certainty") in ("traced", "analogy"):
        return fact["certainty"], "explicit dossier certainty"
    return _legacy_grade(fact, kind)


def _legacy_grade(fact, kind):
    """Compatibility rules for dossiers that predate explicit epistemic grades."""
    key = str(fact.get("key"))
    note = NEGATED.sub(" ", str(fact.get("note") or ""))   # "not a surviving measurement" says the opposite
    text = key + " " + note
    if fact.get("certainty") not in ("verified", "user_supplied"):
        return "inferred", "the dossier derived it"
    if fact.get("unit") in ("date", "year"):   # a date is a record, not a measurement: read in its source, or secondhand
        if INTERPRETED.search(note):
            return "inferred", "a date the authors infer"
        if SECONDHAND.search(text) or kind in ("reconstruction", "reference_image"):
            return "traced", "a date reported secondhand"
        return "verified", "a date printed in its source"
    if fact.get("unit") == "count" and not RECONSTRUCTED.search(text) and not SECONDHAND.search(text) \
            and not BOUND.search(text) and not INTERPRETED.search(note):
        return "verified", "a count printed in its source"
    if BOUND.search(text):
        return "analogy", "a bound from a reconstruction"
    if DERIVED.search(note) and not RECONSTRUCTED.search(text):
        return "inferred", "worked out from other figures"
    if RECONSTRUCTED.search(text) and (not MEASURED.search(note) or DERIVED.search(note)):
        return ("traced" if kind in ("report", "drawing") else "analogy"), \
            "a reconstruction %s" % ("read from the excavation plan" if kind in ("report", "drawing") else "by a scholar")
    if SECONDHAND.search(text):
        return "traced", "reported secondhand"
    if kind == "drawing" or (PLAN.search(note) and not MEASURED.search(note)) or ROUNDED.search(note):
        return "traced", "read from a plan" if not ROUNDED.search(note) else "a rounded reading"
    if kind in ("measurement", "dataset") or MEASURED.search(note) and kind in ("report", "reconstruction"):
        return "verified", "a survey or excavation measurement"
    if kind == "report":
        return "verified", "printed in the excavation report"
    if kind == "reconstruction":
        return "traced", "printed in a reconstruction study"
    if kind == "document":
        return "traced", "a secondary compilation"
    return "inferred", "an interpretation"


def quantity(key, source_ids, extra=()):
    """The quantity a fact measures, without its source or qualifier: stylobate-length-powell -> stylobate-length."""
    stop = {s.split("-")[0] for s in source_ids} | set(extra)
    toks = key.split("-")
    for i, t in enumerate(toks):
        if i > 0 and (t in stop or re.fullmatch(r"(1[5-9]|20)\d\d", t)):
            return "-".join(toks[:i])
        if i > 1 and t == "via":   # "...-pfaff-via-andrikou": the author named before "via" is the source
            return "-".join(toks[:i - 1])
    return key


def _metres(f):
    u = f.get("unit")
    if u in LENGTH and isinstance(f.get("value"), (int, float)) and not isinstance(f.get("value"), bool):
        return f["value"] * LENGTH[u]
    return None


def held_out(facts, sources, truth, config):
    """The keys held out of the build: the ground truth's checks unless the import file chooses instead, and every
    key, pattern or source it names."""
    h = config.get("holdout", {})
    keys = set() if h.get("truth_checks") is False else {c["key"] for c in truth.get("checks", [])}
    keys |= set(h.get("keys", []))
    for f in facts:
        k = f["key"]
        if any(fnmatch.fnmatch(k, pat) for pat in h.get("patterns", [])) or f.get("source") in h.get("sources", []) \
                or any(w in str(f.get("note") or "") for w in h.get("note_words", [])):
            keys.add(k)
    keys -= set(h.get("keep", []))
    return keys


def _held(f, hold, truth, config):
    """Whether this fact is held out. A ground-truth check that names its source holds out that source's fact of
    its key, not another source's reading of the same quantity (the pre-1993 span stays in the build when the
    rebuild's span is the check); keys, patterns and sources the import file names hold out everything they match."""
    if f["key"] not in hold:
        return False
    h = config.get("holdout", {})
    if f["key"] in h.get("keys", []) or f.get("source") in h.get("sources", []) or \
            any(fnmatch.fnmatch(f["key"], pat) for pat in h.get("patterns", [])) or \
            any(w in str(f.get("note") or "") for w in h.get("note_words", [])):
        return True
    named = [c.get("source") for c in truth.get("checks", []) if c["key"] == f["key"]]
    if named and all(named) and f.get("source") not in named:
        return False
    return True


def import_dossier(dossier_dir, config=None, no_holdout=None):
    """{"sources", "facts", "holdout", "report"} from a dossier folder and a site's import file. Refuses a dossier
    that describes a later rebuild, restoration or survey but holds nothing out, unless `no_holdout` says why there
    is no independent check."""
    d = Path(dossier_dir)
    config = validate_config({} if config is None else config)
    sources = _load(d / "sources.json")
    facts = _load(d / "facts.json")
    truth = _load(d / "ground_truth.json", {})
    kind = {s["id"]: s.get("kind") for s in sources}
    ids = list(kind)
    over = config.get("overrides", {})
    unknown = sorted(set(over) - {f["key"] for f in facts})
    if unknown:
        raise DossierError("config.overrides names no fact: %s" % ", ".join(unknown))
    unknown = sorted(set(config.get("source_grades", {})) - set(kind))
    if unknown:
        raise DossierError("config.source_grades names no source: %s" % ", ".join(unknown))
    hold = held_out(facts, sources, truth, config)
    later = later_state(facts, sources)
    if not hold and later and not no_holdout:
        raise DossierError(
            "nothing is held out, but this dossier describes a later rebuild, restoration or survey (%s). The values "
            "measured on that later state (a rebuilt bridge's span, a restored temple's survey) are the independent "
            "check: put them in dossier/ground_truth.json as {\"what\": ..., \"checks\": [{\"key\", \"value\", "
            "\"unit\", \"tolerance\", \"source\"}]} with the same keys as their facts, so THEN is built without them "
            "and checked against them. If there is truly no independent check, say why: --no-holdout \"<why>\"."
            % ", ".join(later[:6]))
    out, held, rows = [], [], []
    note_changes = []
    outlines = set()
    originals = {}
    is_held = {id(f): _held(f, hold, truth, config) for f in facts}
    # one fact per source: a key that several sources give, or that a kept fact shares with a check, takes its
    # source at the end (stylobate-length -> stylobate-length-powell), so the scene's keys stay unique and the build
    # never carries a held-out key; the quantity is unchanged
    by_key = {}
    for f in facts:
        by_key.setdefault(f["key"], set()).add(f.get("source"))
    checked = hold
    renamed = {}
    for f in facts:
        if f.get("source") and (len(by_key[f["key"]]) > 1 or (f["key"] in checked and not is_held[id(f)])) \
                and not f["key"].endswith("-" + f["source"]):
            renamed[id(f)] = f["key"] + "-" + f["source"]
    for f in facts:
        g, why = grade(f, kind.get(f.get("source")))
        so = config.get("source_grades", {}).get(f.get("source"))   # every fact of one source, by the import file
        explicit = "grade" in f or f.get("certainty") in ("traced", "analogy")
        if so and not explicit and f.get("certainty") in ("verified", "user_supplied"):
            g, why = so["grade"], so.get("reason") or "set for its source by the import file"
            explicit = True
        o = over.get(f["key"], {})
        if o.get("grade"):
            g, why = o["grade"], o.get("reason") or "set by the import file"
            explicit = True
        q = dict(f)
        # Import-only fields never leak into the scene's closed fact vocabulary.
        outline = o.get("reconstructed_outline", f.get("reconstructed_outline",
                        (so or {}).get("reconstructed_outline")))
        if outline is not None and not isinstance(outline, bool):
            raise DossierError("fact %s.reconstructed_outline: expected boolean" % f["key"])
        q.pop("reconstructed_outline", None)
        q.pop("reading_tolerance", None)
        if not str(q.get("unit") or "").strip():   # a count or a ratio written without a unit: the scene needs one
            q["unit"] = "count" if isinstance(q.get("value"), int) and not isinstance(q.get("value"), bool) else "ratio" \
                if isinstance(q.get("value"), float) else "text"
        q["dossier_certainty"] = f.get("certainty")
        if "tolerance" in f:
            q["dossier_tolerance"] = q.pop("tolerance")
        elif "reading_tolerance" in f:
            q["dossier_tolerance"] = f["reading_tolerance"]
        q["grade"] = g
        q["grade_reason"] = why
        q["certainty"] = "verified" if g == "verified" else "inferred"
        if BOUND.search(f["key"] + " " + str(f.get("note") or "")):
            q["bound"] = "lower" if re.search(r"lower[- ]bound|\bminimum\b", f["key"] + " " + str(f.get("note") or ""), re.I) else "upper"
        q["quantity"] = o.get("quantity") or quantity(f["key"], ids, config.get("qualifiers", []))
        if id(f) in renamed:
            q["dossier_key"], q["key"] = f["key"], renamed[id(f)]
        legacy_outline = not explicit and g != "verified" and RECONSTRUCTED.search(
            f["key"] + " " + str(f.get("note") or ""))
        reconstructed = g == "analogy" or kind.get(f.get("source")) == "reconstruction" and g == "traced"
        if outline is True or outline is None and (legacy_outline or reconstructed):
            outlines.add(q["key"])
        originals[q["key"]] = f
        if not explicit:
            baseline, _ = _legacy_grade(dict(f, note=""), kind.get(f.get("source")))
            if baseline != g:
                note_changes.append({"key": q["key"], "from": baseline, "to": g, "reason": why})
        (held if is_held[id(f)] else out).append(q)
        rows.append({"key": q["key"], "from": f.get("certainty"), "grade": g, "reason": why, "held_out": is_held[id(f)],
                     **({"dossier_key": f["key"]} if id(f) in renamed else {})})
    # bands: the spread between the build's own sources of one quantity (a held-out value never sets a band)
    groups = {}
    for q in out:
        m = _metres(q)
        if m is not None and "bound" not in q:
            groups.setdefault(q["quantity"], []).append((m, q))
    for qty, vals in groups.items():
        spread = (max(v for v, _ in vals) - min(v for v, _ in vals)) / 2 if len(vals) > 1 else None
        for v, q in vals:
            o = over.get(q.get("dossier_key", q["key"]), {})
            st = STATED.search(str(q.get("note") or ""))
            original = originals[q["key"]]
            tolerance = o.get("reading_tolerance", original.get("reading_tolerance", original.get("tolerance")))
            if tolerance is not None:
                _validate(tolerance, {"type": "number", "minimum": 0}, "fact %s.reading_tolerance" % q["key"])
            stated = []
            if tolerance is not None:
                stated.append((tolerance * LENGTH[q["unit"]], "stated reading tolerance"))
            if st:
                stated.append((float(st.group(1)) * LENGTH[st.group(2)], "the survey precision its note states"))
            if "band_m" in o:
                q["band"], q["band_basis"] = o["band_m"], o.get("band_reason", "set by the import file")
            elif spread:
                q["band"], q["band_basis"] = round(spread, 4), "half the spread of %d sources (%s)" % (
                    len(vals), ", ".join(sorted({x["source"] for _, x in vals})))
            elif stated:
                q["band"], q["band_basis"] = max(stated, key=lambda item: item[0])
            else:
                rel, floor = ASSUMED[q["grade"]]
                if ROUNDED.search(str(q.get("note") or "")):
                    rel, floor = rel * 3, floor * 3
                q["band"] = round(max(rel * v, floor), 4)
                q["band_basis"] = "assumed for one %s source: %g%% of the value, at least %g m" % (q["grade"], rel * 100, floor)
            # Neither a narrow spread nor a hand-set band may erase a stated tolerance.
            for precision, basis in stated:
                if precision > q["band"]:
                    q["band"], q["band_basis"] = precision, q["band_basis"] + "; " + basis
            if q["key"] in outlines:
                # PROVISIONAL (owner, 2026-11-13): a reconstructed outline's band is at least 1% of its length. Chosen
                # after Corinth's calibration missed (publications 0.52 m apart against a band of 0.08 m), so it is
                # not calibrated until a fresh held-out check passes
                q["band"] = max(OUTLINE_FLOOR * abs(v), q["band"])
                q["band_basis"] = "provisional floor, not yet calibrated: 1%% of a reconstructed outline; %s" % q["band_basis"]
            q["band"] /= LENGTH[q["unit"]]
    used = {q.get("source") for q in out}
    only_held = ({q.get("source") for q in held} | {c.get("source") for c in truth.get("checks", [])}) - used
    material = heldout_material(dossier_dir)
    # a figure the dossier says it read in its source (verified there) quotes that source's saved text, as a verified
    # fact in a scene does (evidence.quote_findings): `quote` and `as_written` pass through the import unchanged
    from . import evidence
    by_id = {s.get("id"): s for s in sources if isinstance(s, dict)}
    quotes = ["%s: %s" % (code, msg) for f in facts if not is_held[id(f)]
              for code, msg in evidence.quote_findings(f, by_id.get(f.get("source")), d.parent)]
    report = {"facts": len(facts), "imported": len(out), "held_out": len(held),
              "grades": {g: sum(1 for q in out if q["grade"] == g) for g in GRADES},
              "dossier_verified": sum(1 for f in facts if f.get("certainty") == "verified"),
              "rows": rows, "truth_checks": len(truth.get("checks", [])),
              # the rule, never its free-text note (holdout.why may name what was held out in words)
              "holdout_rule": {k: v for k, v in config.get("holdout", {}).items() if k != "why"},
              "renamed": len(renamed),
              "quotes": quotes,
              "note_driven_grades": note_changes,
              **({"no_holdout": no_holdout} if no_holdout and not hold else {}),
              "warnings": material + ([] if hold else ["NOTHING IS HELD OUT: the result cannot be checked against an independent "
                                            "source (%s)" % (no_holdout or "no ground_truth.json")]) + [
                  "legacy note-driven grade for %s: %s -> %s (%s); set an explicit grade" % (
                      c["key"], c["from"], c["to"], c["reason"]) for c in note_changes]}
    # every source but those only the held-out check cites: a museum page no number came from still backs a part
    return {"sources": [s for s in sources if s["id"] not in only_held],
            "facts": out, "holdout": {"what": truth.get("what"), "facts": held,
                                      "checks": [c for c in truth.get("checks", []) if c["key"] in hold]},
            "report": report}


def write(result, build_dir, holdout_path):
    b = Path(build_dir)
    b.mkdir(parents=True, exist_ok=True)
    (b / "sources.json").write_text(json.dumps(result["sources"], indent=2, ensure_ascii=False) + "\n")
    (b / "facts.json").write_text(json.dumps(result["facts"], indent=2, ensure_ascii=False) + "\n")
    (b / "import-report.json").write_text(json.dumps(result["report"], indent=2, ensure_ascii=False) + "\n")
    hp = Path(holdout_path)
    hp.parent.mkdir(parents=True, exist_ok=True)
    hp.write_text(json.dumps(result["holdout"], indent=2, ensure_ascii=False) + "\n")


HELDOUT_DIR = re.compile(r"^held[-_ ]?out", re.I)
CORPUS_FILE = re.compile(r"[\w.()+-]+\.(?:pdf|json|csv|txt|md|png|jpe?g|tiff?|docx?|xlsx?|zip)\b", re.I)


def heldout_material(dossier_dir):
    """Held-out material where the builder reads (found in a Parthenon run: the extraction agent saved the raw held-out
    PDFs in dossier/heldout-raw/): a folder named like heldout* inside the dossier, or a file the pre-registration
    (ground-truth/preregistration.md beside the dossier) names. Raw held-out material belongs under heldout/ only.
    Returns warning lines; the dossier's own ground_truth.json (split by the import) is not one."""
    root = Path(dossier_dir)
    if not root.is_dir():
        return []
    out = []
    for d in sorted(p for p in root.rglob("*") if p.is_dir() and HELDOUT_DIR.match(p.name)):
        out.append("%s is inside the dossier, which the builder reads: raw held-out material goes under heldout/ "
                   "only" % d.relative_to(root.parent).as_posix())
    prereg = root.parent / "ground-truth" / "preregistration.md"
    named = set()
    if prereg.is_file():
        try:
            named = {m.group(0).lower() for m in CORPUS_FILE.finditer(prereg.read_text(encoding="utf-8", errors="replace"))}
        except OSError:
            named = set()
    named -= {"ground_truth.json", "preregistration.md", "holdout.json", "sources.json", "facts.json"}
    for f in sorted(p for p in root.rglob("*") if p.is_file() and p.name.lower() in named):
        out.append("%s is named in the pre-registration's held-out corpus but sits in the dossier, which the builder "
                   "reads: move it under heldout/" % f.relative_to(root.parent).as_posix())
    return out


def check_build(build_paths, holdout_path):
    """The held-out keys (and values) that reached the build input: [] when none did. A scene, a facts file or a
    folder of them may be given."""
    hold = _load(holdout_path)
    keys = {f["key"] for f in hold.get("facts", [])} | {c["key"] for c in hold.get("checks", [])}
    leaks = []
    files = []
    for p in build_paths:
        p = Path(p)
        files += sorted(p.rglob("*.json")) if p.is_dir() else [p]
    for p in files:
        try:
            doc = json.loads(p.read_text())
        except ValueError:
            continue
        facts = doc.get("facts", []) if isinstance(doc, dict) else doc if isinstance(doc, list) else []
        for f in facts if isinstance(facts, list) else []:
            if isinstance(f, dict) and f.get("key") in keys:
                leaks.append("%s: %s" % (p.name, f["key"]))
    return leaks


def summary(result):
    r = result["report"]
    lines = ["dossier: %d facts, %d imported, %d held out (ground truth: %d checks)" % (
        r["facts"], r["imported"], r["held_out"], r["truth_checks"]),
        "  the dossier called %d verified (read in the source); imported as %s" % (
            r["dossier_verified"], ", ".join("%d %s" % (n, g) for g, n in r["grades"].items() if n))]
    lines += ["  WARNING: " + w for w in r.get("warnings", [])]
    q = r.get("quotes") or []
    if q:   # warnings, as in check: fetch the page and quote it, or grade the figure lower; never type a quote
        lines.append("  %d read figure%s not backed by a quote in a saved page (construct fetch, then \"quote\"; or "
                     "grade it lower):" % (len(q), "" if len(q) == 1 else "s"))
        lines += ["    " + x for x in q[:12]] + (["    ... and %d more" % (len(q) - 12)] if len(q) > 12 else [])
    if r["held_out"] == 0 and not any("NOTHING IS HELD OUT" in w for w in r.get("warnings", [])):
        # said now, at the start, not first at `calibrate` after the rounds (found in a Corinth run: 0 of 0 at the end)
        lines.append("  WARNING: NOTHING TO CALIBRATE AGAINST: no fact is held out%s, so the final check will be 0 of 0. "
                     "If an independent source exists (a later survey, the site's GIS, a rebuild's figures), add it "
                     "now, before the rounds." % (" (%s)" % r["no_holdout"] if r.get("no_holdout") else ""))
    if r["dossier_verified"] == 0 and r["facts"]:
        lines.append("  WARNING: no fact is marked verified: a number read in a cited source is \"verified\" in the "
                     "dossier (the import re-grades it); \"inferred\" is for what you worked out")
    return lines
