#!/usr/bin/env python3
"""The construct database (docs/DATABASE.md): add a frozen construct to database/, and check its entries.

    python3 scripts/database.py add PROJECT-OR-SCENE --author "Your Name" [--model ...] [--id ...]
    python3 scripts/database.py check [ID ...]                     # the named entries (default: every entry)
    python3 scripts/database.py check --changed-since origin/main  # the entries a pull request adds or changes
    python3 scripts/database.py signoff origin/main                # every commit since has a Signed-off-by line

`add` copies a construct's scene, finish map, defects.md, one or two stills and its licensed reference photographs into
database/<id>/ and writes a draft entry.json from what the scene records (title, tier, rounds, the critic's verdict and
scores, sources, periods). Read the draft and fill in what it could not know before you open a pull request.

`check` is the pull request's check: entry.json against construct_hologram/database-entry.schema.json, a licence (and
LICENSE plus training: false for anything but CC BY 4.0), the id matching its folder and unique, only the files an
entry holds and within their sizes, a licence for every photograph in refs/, `construct check` with no errors, and the
solid-view gate passed: every solid-view warning fixed or given a reason in the entry's defects.md (`- <part id>
(<code>): <reason>`). Every entry gets the quick checks; the named or changed ones also the audit and the gate (a few
seconds each). Standard library only.
"""

import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from construct_hologram import audit, diagnose, export, studio  # noqa: E402

DB = ROOT / "database"
SCHEMA = ROOT / "construct_hologram" / "database-entry.schema.json"
LICENCE = "CC BY 4.0"
# a photograph republished in refs/ must be free to share and reuse: public domain, CC0, CC BY or CC BY-SA. Any other
# (NC, ND, all rights reserved) stays a cited URL in entry.json, with no file.
OPEN_PHOTO = re.compile(r"^(public domain|pd|cc0( 1\.0)?|cc by(-sa)? ?(1\.0|2\.0|2\.5|3\.0|4\.0)?( [a-z]{2,3})?)$", re.I)
STILL_NAMES = ("hero.jpg", "thumb.jpg", "poster.jpg", "hero.png", "thumb.png")
FILES = {"scene.json", "scene.materials.json", "entry.json", "defects.md", "LICENSE"}
REFS = "refs"
SYSTEM_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".svg")
MB = 1_000_000
LIMITS = {"scene.json": 2 * MB, "still": 1 * MB, "ref": 2 * MB, "other": MB // 2, "entry": 12 * MB, "refs": 40}
ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,78}[a-z0-9]$")


class DatabaseError(Exception):
    pass


# --- the schema (the keywords database-entry.schema.json uses; standard library only) ---------------------------------

def schema_errors(inst, sch, root=None, path="$"):
    """`inst` against the JSON Schema `sch`: a list of "path: problem" (empty when it holds)."""
    root = root or sch
    if "$ref" in sch:
        return schema_errors(inst, root["$defs"][sch["$ref"].split("/")[-1]], root, path)
    kinds = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}

    def is_type(v, t):
        if t == "integer":
            return isinstance(v, int) and not isinstance(v, bool)
        if t == "number":
            return isinstance(v, (int, float)) and not isinstance(v, bool)
        return isinstance(v, kinds[t])
    if "type" in sch:
        ts = sch["type"] if isinstance(sch["type"], list) else [sch["type"]]
        if not any(is_type(inst, t) for t in ts):
            return ["%s: should be %s" % (path, " or ".join(ts))]
    errs = []
    if "const" in sch and inst != sch["const"]:
        errs.append("%s: should be %s" % (path, json.dumps(sch["const"])))
    if "enum" in sch and inst not in sch["enum"]:
        errs.append("%s: %s is not one of %s" % (path, json.dumps(inst), json.dumps(sch["enum"])))
    if isinstance(inst, (int, float)) and not isinstance(inst, bool):
        if "minimum" in sch and inst < sch["minimum"] or "maximum" in sch and inst > sch["maximum"]:
            errs.append("%s: %s is outside %s to %s" % (path, inst, sch.get("minimum"), sch.get("maximum")))
    if isinstance(inst, str):
        if "minLength" in sch and len(inst) < sch["minLength"]:
            errs.append("%s: is empty" % path if sch["minLength"] == 1 else "%s: too short" % path)
        if "maxLength" in sch and len(inst) > sch["maxLength"]:
            errs.append("%s: longer than %d characters" % (path, sch["maxLength"]))
        if "pattern" in sch and not re.search(sch["pattern"], inst):
            errs.append("%s: %s does not match %s" % (path, json.dumps(inst), sch["pattern"]))
    if isinstance(inst, dict):
        for k in sch.get("required", []):
            if k not in inst:
                errs.append("%s: %s is missing" % (path, k))
        props = sch.get("properties", {})
        extra = sch.get("additionalProperties", True)
        for k, v in inst.items():
            if k in props:
                errs += schema_errors(v, props[k], root, "%s.%s" % (path, k))
            elif extra is False:
                errs.append("%s: %s is not a field of an entry" % (path, k))
            elif isinstance(extra, dict):
                errs += schema_errors(v, extra, root, "%s.%s" % (path, k))
    if isinstance(inst, list):
        if "minItems" in sch and len(inst) < sch["minItems"] or "maxItems" in sch and len(inst) > sch["maxItems"]:
            errs.append("%s: %d items (%s to %s)" % (path, len(inst), sch.get("minItems", 0), sch.get("maxItems", "any")))
        if "items" in sch:
            for i, v in enumerate(inst):
                errs += schema_errors(v, sch["items"], root, "%s[%d]" % (path, i))
    return errs


def load_schema():
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


# --- add ----------------------------------------------------------------------------------------------------------------

def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return s[:80].strip("-") or "construct"


def open_photo_licence(licence):
    return bool(OPEN_PHOTO.match((licence or "").strip()))


def _year(token, bc):
    y = int(token)
    return -y if bc else y


def period_of(scene):
    """A historical scene's periods as an entry's period: their labels, from the first period's first year to the
    last period's (the end of its first range). None for a scene without periods."""
    periods = ((scene.get("history") or {}).get("periods")) or []
    if not periods:
        return None
    label = " / ".join("%s (%s)" % (p.get("label") or p.get("id"), p["date"]) if p.get("date")
                       else (p.get("label") or p.get("id")) for p in periods)
    out = {"label": label[:200]}
    rng = re.compile(r"(\d{1,4})(?:\s*[\u2013\u2014-]\s*(\d{1,4}))?\s*(BCE|BC)?")
    first = rng.search(periods[0].get("date") or "")
    last = rng.search(periods[-1].get("date") or "")
    if first:
        out["from"] = _year(first.group(1), first.group(3))
    if last:
        out["to"] = _year(last.group(2) or last.group(1), last.group(3))
    return out


def _scene_in(src):
    src = Path(src)
    if src.is_dir():
        for name in ("scene.json", "scene.params.json"):
            if (src / name).is_file():
                return src / name
        if (src / "world.json").is_file():
            raise DatabaseError("%s is a world: the database holds constructs (one scene each) for now" % src)
        raise DatabaseError("%s holds no scene.json" % src)
    if not src.is_file():
        raise DatabaseError("%s is not there" % src)
    return src


def _stills_beside(folder):
    found = [folder / n for n in STILL_NAMES if (folder / n).is_file()]
    if not found:   # a project: the newest review's hero
        heroes = sorted(folder.glob("review/**/hero.png"), key=lambda p: p.stat().st_mtime, reverse=True)
        found = heroes[:1]
    return found[:2]


def _photos(folder, refs_dir, dest):
    """The reference photographs beside a construct (dossier/photos/ or --refs, each listed in its credits.json): an
    openly licensed one is copied into refs/, any other is kept as a cited URL. Returns (rows, notes)."""
    rows, notes = [], []
    folder = Path(refs_dir) if refs_dir else folder / "dossier" / "photos"
    credits = folder / "credits.json"
    if not credits.is_file():
        if refs_dir:
            raise DatabaseError("%s has no credits.json: each photograph needs its author and licence" % folder)
        return rows, notes
    listed = set()
    for c in json.loads(credits.read_text(encoding="utf-8")):
        name = Path(c.get("file") or "").name
        listed.add(name)
        row = {"author": (c.get("author") or "").strip() or "unknown", "licence": (c.get("licence") or "").strip()}
        for key, src_key in (("url", "page"), ("url", "url"), ("date", "date"), ("note", "viewpoint"),
                             ("note", "note"), ("modified", "modified")):
            if c.get(src_key) and key not in row:
                row[key] = str(c[src_key])[:300 if key != "url" else 1000]
        if name and (folder / name).is_file() and open_photo_licence(row["licence"]):
            (dest / REFS).mkdir(exist_ok=True)
            shutil.copyfile(folder / name, dest / REFS / name)
            row = {"file": "%s/%s" % (REFS, name), **row}
        elif name and (folder / name).is_file():
            notes.append("%s: %s does not allow republishing here; kept as a cited URL only" % (name, row["licence"] or "no licence"))
        rows.append(row)
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() in IMAGE_SUFFIXES and p.name not in listed:
            notes.append("%s: not in credits.json, so not copied (no licence)" % p.name)
    return rows, notes


def add(src, db=None, entry_id=None, author=None, licence=LICENCE, training=None, model=None, tier=None,
        rounds=None, period=None, place=None, featured=False, gallery=None, stills=None, refs=None, title=None,
        construct_version=None, notes=None, added=None, force=False):
    """Copy a frozen construct into the database as database/<id>/ with a draft entry.json. Returns (folder, entry,
    what is left to fill in or look at)."""
    db = Path(db or DB)
    scene_path = _scene_in(src)
    scene = json.loads(scene_path.read_text(encoding="utf-8"))
    if scene.get("format") == "construct-world":
        raise DatabaseError("%s is a world: the database holds constructs (one scene each) for now" % scene_path)
    folder = scene_path.parent
    entry_id = entry_id or slug(folder.name if Path(src).is_dir() else (scene.get("id") or scene.get("title")))
    if not ID.match(entry_id):
        raise DatabaseError("id %r: lowercase letters, digits and hyphens, 3 to 80 characters" % entry_id)
    dest = db / entry_id
    if dest.exists():
        if not force:
            raise DatabaseError("database/%s is already there (--force replaces it)" % entry_id)
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    todo = []
    try:
        shutil.copyfile(scene_path, dest / "scene.json")
        finish = export.map_beside(scene_path)
        if finish:
            shutil.copyfile(finish, dest / "scene.materials.json")
        if (folder / "defects.md").is_file():
            shutil.copyfile(folder / "defects.md", dest / "defects.md")
        if licence != LICENCE:
            if (folder / "LICENSE").is_file():
                shutil.copyfile(folder / "LICENSE", dest / "LICENSE")
            else:
                todo.append("add a LICENSE file: the entry is under %s, not %s" % (licence, LICENCE))
        names = []
        for s in [Path(p) for p in stills] if stills else _stills_beside(folder):
            name = s.name if s.suffix.lower() in (".jpg", ".jpeg", ".png") else s.stem + ".jpg"
            if name in names or name in FILES:
                name = "still-%d%s" % (len(names) + 1, s.suffix.lower())
            shutil.copyfile(s, dest / name)
            names.append(name)
        if not names:
            todo.append("add a still (hero.jpg, from `construct review`) and list it in stills")
        photos, photo_notes = _photos(folder, refs, dest)
        todo += photo_notes
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise

    a = scene.get("authoring") or {}
    critic = a.get("critic") or {}
    n_rounds = rounds if rounds is not None else (len(a["rounds"]) if isinstance(a.get("rounds"), list) and a["rounds"]
                                                  else a.get("review_rounds"))
    subject = scene.get("subject") or {}
    entry = {
        "format": "construct-database-entry", "version": 1,
        "id": entry_id,
        "title": (title or scene.get("title") or entry_id)[:160],
        "author": author or "",
        "licence": licence,
        "training": (licence == LICENCE) if training is None else bool(training),
    }
    if subject.get("category"):
        entry["category"] = str(subject["category"])[:60]
    if subject.get("accuracy"):
        entry["accuracy"] = str(subject["accuracy"])[:60]
    made = {"model": model, "tier": tier or a.get("tier"), "rounds": n_rounds if isinstance(n_rounds, int) else None}
    if construct_version:
        made["construct"] = construct_version
    entry["made_with"] = made
    entry["verdict"] = critic.get("verdict")
    entry["scores"] = critic.get("scores") or None
    entry["period"] = period if period is not None else period_of(scene)
    entry["place"] = place
    entry["sources"] = [{k: v for k, v in (("id", s.get("id")), ("title", (s.get("title") or s.get("id") or "")[:600]),
                                           ("url", s.get("ref") or s.get("url")), ("kind", s.get("kind"))) if v}
                        for s in scene.get("sources") or [] if isinstance(s, dict) and (s.get("title") or s.get("id"))]
    entry["photos"] = photos
    entry["stills"] = names
    entry["featured"] = bool(featured)
    if gallery:
        entry["gallery"] = gallery
    entry["added"] = added or datetime.date.today().isoformat()
    if notes:
        entry["notes"] = notes
    write_entry(dest, entry)
    if not author:
        todo.insert(0, "fill in author: who made it, as they want to be credited")
    if model is None:
        todo.append("made_with.model is null: name the model(s) that wrote the scene, if any did")
    if entry["place"] is None and subject.get("category") in ("architecture", "landmark", "building", "place"):
        todo.append("place is null: a building can carry where it stands (latitude, longitude, height, heading)")
    return dest, entry, todo


def write_entry(folder, entry):
    Path(folder, "entry.json").write_text(json.dumps(entry, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


# --- check --------------------------------------------------------------------------------------------------------------

def _is_image(path):
    head = Path(path).read_bytes()[:12]
    return head.startswith(b"\xff\xd8\xff") or head.startswith(b"\x89PNG\r\n\x1a\n") or (
        head[:4] == b"RIFF" and head[8:12] == b"WEBP") or Path(path).suffix.lower() == ".svg"


def quick(folder, schema=None):
    """The checks that need no audit: the entry against the schema, its id, licence, files, sizes and photographs.
    Returns (problems, entry or None)."""
    folder = Path(folder)
    p = []
    ef = folder / "entry.json"
    if not ef.is_file():
        return ["entry.json is missing"], None
    try:
        entry = json.loads(ef.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        return ["entry.json is not JSON: %s" % exc], None
    p += ["entry.json %s" % e for e in schema_errors(entry, schema or load_schema())]
    if not isinstance(entry, dict):
        return p, None
    if entry.get("id") != folder.name:
        p.append("the id %r is not its folder's name %r" % (entry.get("id"), folder.name))
    lic = (entry.get("licence") or "").strip()
    if lic and lic != LICENCE:
        if not (folder / "LICENSE").is_file():
            p.append("licence %s: an entry not under %s carries its own LICENSE file" % (lic, LICENCE))
        if entry.get("training") is not False:
            p.append("licence %s: an entry not under %s is marked training: false" % (lic, LICENCE))
    if entry.get("featured") and entry.get("gallery") and not (ROOT / entry["gallery"]).is_dir():
        p.append("gallery %s is not a folder in examples/" % entry["gallery"])
    if not (folder / "scene.json").is_file():
        p.append("scene.json is missing")
    stills = [s for s in entry.get("stills") or [] if isinstance(s, str)]
    total = 0
    for f in sorted(folder.rglob("*")):
        if f.is_dir() or f.name in SYSTEM_FILES:   # a desktop's own files, ignored by git: never in a pull request
            continue
        rel = f.relative_to(folder).as_posix()
        size = f.stat().st_size
        total += size
        if rel in stills:
            kind = "still"
        elif rel.startswith(REFS + "/"):
            kind = "ref"
            if "/" in rel[len(REFS) + 1:]:
                p.append("%s: refs/ holds files only, no folders" % rel)
        elif rel in FILES:
            kind = "scene.json" if rel == "scene.json" else "other"
        else:
            p.append("%s: not a file an entry holds (scene.json, scene.materials.json, entry.json, defects.md, "
                     "LICENSE, its stills and refs/)" % rel)
            continue
        if size > LIMITS[kind]:
            p.append("%s: %.1f MB, over the %.1f MB a%s %s may be" % (rel, size / MB, LIMITS[kind] / MB,
                                                                     "n" if kind[0] in "aeio" else "", kind))
        if kind in ("still", "ref") and not _is_image(f):
            p.append("%s: not a JPEG, PNG, WebP or SVG picture" % rel)
    if total > LIMITS["entry"]:
        p.append("the entry is %.1f MB, over the %d MB an entry may be" % (total / MB, LIMITS["entry"] // MB))
    for s in stills:
        if not (folder / s).is_file():
            p.append("stills: %s is not in the folder" % s)
    photos = [r for r in entry.get("photos") or [] if isinstance(r, dict)]
    listed = {r["file"] for r in photos if r.get("file")}
    for r in photos:
        if r.get("file"):
            if not (folder / r["file"]).is_file():
                p.append("photos: %s is not in the folder" % r["file"])
            if not open_photo_licence(r.get("licence")):
                p.append("photos: %s is under %r, which does not allow republishing it here: keep it as a url "
                         "with no file (public domain, CC0, CC BY and CC BY-SA can be included)" % (r["file"], r.get("licence")))
        elif not r.get("url"):
            p.append("photos: a row with neither a file nor a url")
    refs = sorted(x.relative_to(folder).as_posix() for x in (folder / REFS).glob("*")
                  if x.is_file() and x.name not in SYSTEM_FILES) \
        if (folder / REFS).is_dir() else []
    for r in refs:
        if r not in listed:
            p.append("%s: a photograph with no row in photos (its author and licence)" % r)
    if len(refs) > LIMITS["refs"]:
        p.append("refs/ holds %d photographs, more than %d" % (len(refs), LIMITS["refs"]))
    if (folder / "scene.materials.json").is_file():
        try:
            m = json.loads((folder / "scene.materials.json").read_text(encoding="utf-8"))
            if not isinstance(m, dict) or not isinstance(m.get("materials"), list):
                p.append("scene.materials.json: a finish map is an object with a materials list")
        except (ValueError, UnicodeDecodeError):
            p.append("scene.materials.json is not JSON")
    return p, entry


def audited(folder):
    """`construct check` with no errors, and the solid-view gate: every solid-view warning fixed or given a reason
    in defects.md. Returns problems."""
    scene_path = Path(folder) / "scene.json"
    if not scene_path.is_file():
        return []
    text = scene_path.read_text(encoding="utf-8")
    if studio._is_world_file(str(scene_path)):
        return ["scene.json is a world: the database holds constructs (one scene each) for now"]
    report = diagnose.diagnose_text(text)
    if not report["ok"]:
        errs = [d for d in report.get("diagnostics") or [] if d.get("severity") == "error"]
        shown = "; ".join("%s %s" % (d.get("code"), d.get("message", ""))[:160] for d in errs[:5])
        return ["construct check: %d error%s (%s)%s" % (len(errs) or report.get("errors", 0),
                "" if len(errs) == 1 else "s", shown or "it does not compile",
                "; run `construct check database/%s/scene.json`" % Path(folder).name)]
    rows = audit.open_solid_view(studio.load(str(scene_path)), audit.read_reasons(Path(folder) / "defects.md"))
    if rows:
        return ["the solid-view gate: " + audit.gate_text(rows, "database/%s/defects.md" % Path(folder).name)]
    return []


def entries(db=None):
    db = Path(db or DB)
    return sorted(p for p in db.iterdir() if p.is_dir() and not p.name.startswith(".")) if db.is_dir() else []


def changed(base, db=None, cwd=None):
    """The entries a branch adds or changes since `base` (a git ref): their ids, those still there."""
    db = Path(db or DB)
    rel = db.resolve().relative_to(Path(cwd or ROOT).resolve()).as_posix()
    out = subprocess.run(["git", "diff", "--name-only", "%s...HEAD" % base, "--", rel], cwd=cwd or ROOT,
                         capture_output=True, text=True, check=True).stdout
    ids = []
    for line in out.splitlines():
        parts = line[len(rel) + 1:].split("/")
        if len(parts) > 1 and parts[0] not in ids and (db / parts[0]).is_dir():
            ids.append(parts[0])
    return ids


def check(ids=None, db=None, gate=True, out=None):
    """Every entry's quick checks; the named ones (default: all) also the audit and the gate. Returns
    {id: [problems]} for the entries with any."""
    db = Path(db or DB)
    out = out or sys.stdout
    schema = load_schema()
    folders = entries(db)
    names = [f.name for f in folders]
    full = names if ids is None else list(ids)
    found = {}
    for i in full:
        if i not in names:
            found[i] = ["database/%s is not there" % i]
    seen = {}
    for f in folders:
        problems, entry = quick(f, schema)
        key = f.name.lower()
        if key in seen:
            problems.append("the id is also %s's (ids are unique, whatever their case)" % seen[key])
        seen[key] = f.name
        if f.name in full:
            problems += audited(f) if gate else []
            out.write("%-48s %s\n" % (f.name, "ok" if not problems else "%d problem%s" % (
                len(problems), "" if len(problems) == 1 else "s")))
            out.flush()
        if problems:
            found[f.name] = problems
    return found


# --- signoff ------------------------------------------------------------------------------------------------------------

SIGNED = re.compile(r"^Signed-off-by:\s*(.+?)\s*<([^<>@\s]+@[^<>\s]+)>\s*$", re.M)


def unsigned(base, cwd=None):
    """The commits since `base` (merges aside) with no Signed-off-by line, or none matching the author's email."""
    log = subprocess.run(["git", "log", "--no-merges", "--format=%H%x1f%ae%x1f%s%x1f%B%x1e", "%s..HEAD" % base],
                         cwd=cwd or ROOT, capture_output=True, text=True, check=True).stdout
    bad = []
    for rec in log.split("\x1e"):
        if not rec.strip():
            continue
        sha, email, subject, body = rec.strip("\n").split("\x1f", 3)
        signs = [m.group(2).lower() for m in SIGNED.finditer(body)]
        if email.lower() not in signs:
            bad.append((sha[:10], subject, "no sign-off" if not signs else "signed off by another email than the author's"))
    return bad


# --- command line -------------------------------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    sub = ap.add_subparsers(dest="command", required=True)
    a = sub.add_parser("add", help="copy a frozen construct into database/<id>/ with a draft entry.json", allow_abbrev=False)
    a.add_argument("source", help="a project folder (its scene.json) or a scene.json")
    a.add_argument("--id", help="the entry's id and folder name (default: from the folder's name)")
    a.add_argument("--title", help="default: the scene's title")
    a.add_argument("--author", help="who made it, as they want to be credited")
    a.add_argument("--licence", default=LICENCE, help="default: CC BY 4.0 (any other needs a LICENSE beside the scene)")
    a.add_argument("--not-for-training", action="store_true", help="training: false (implied by any licence but CC BY 4.0)")
    a.add_argument("--model", help="the AI model or models that wrote the scene")
    a.add_argument("--tier", help="default: the scene's authoring tier")
    a.add_argument("--rounds", type=int, help="default: the rounds the scene's authoring block records")
    a.add_argument("--construct-version", help="the Construct version it was made or last checked with")
    a.add_argument("--period", help="when the thing shown stands, in words (default: a historical scene's periods)")
    a.add_argument("--from", dest="year_from", type=int, help="the period's first year (negative before the common era)")
    a.add_argument("--to", dest="year_to", type=int, help="the period's last year")
    a.add_argument("--place", nargs="+", type=float, metavar="N",
                   help="LATITUDE LONGITUDE [HEIGHT [HEADING]]: where its origin stands (WGS84, metres, degrees)")
    a.add_argument("--place-source", help="where the position comes from")
    a.add_argument("--still", action="append", default=[], help="a still to include (up to two; default: hero.jpg and "
                                                                 "thumb.jpg beside the scene, else the newest review hero)")
    a.add_argument("--refs", help="a folder of reference photographs with credits.json (default: dossier/photos)")
    a.add_argument("--featured", action="store_true", help="it is also in the gallery")
    a.add_argument("--gallery", help="its gallery folder, e.g. examples/garden-shed")
    a.add_argument("--notes", help="anything a reader should know")
    a.add_argument("--db", default=str(DB), help="the database folder (default: database/ in this checkout)")
    a.add_argument("--force", action="store_true", help="replace an entry already there")
    c = sub.add_parser("check", help="check entries as a pull request is checked", allow_abbrev=False)
    c.add_argument("ids", nargs="*", help="the entries to audit (default: every entry)")
    c.add_argument("--changed-since", metavar="REF", help="audit the entries changed since this git ref")
    c.add_argument("--no-gate", action="store_true", help="skip the audit and the gate (the quick checks only)")
    c.add_argument("--db", default=str(DB))
    c.add_argument("--json", action="store_true", help="print the problems as JSON")
    s = sub.add_parser("signoff", help="every commit since REF carries a Signed-off-by line (the DCO)", allow_abbrev=False)
    s.add_argument("base", help="the git ref the branch starts from, e.g. origin/main")
    args = ap.parse_args(argv)

    if args.command == "add":
        place = None
        if args.place:
            if len(args.place) < 2 or len(args.place) > 4:
                ap.error("--place takes LATITUDE LONGITUDE [HEIGHT [HEADING]]")
            place = dict(zip(("latitude", "longitude", "height", "heading"), args.place))
            if args.place_source:
                place["source"] = args.place_source
        period = None
        if args.period:
            period = {"label": args.period}
            if args.year_from is not None:
                period["from"] = args.year_from
            if args.year_to is not None:
                period["to"] = args.year_to
        try:
            dest, entry, todo = add(args.source, args.db, args.id, args.author, args.licence,
                                    False if args.not_for_training else None, args.model, args.tier, args.rounds,
                                    period, place, args.featured, args.gallery, args.still[:2] or None, args.refs,
                                    args.title, args.construct_version, args.notes, force=args.force)
        except (DatabaseError, OSError, ValueError) as exc:
            sys.stderr.write("add: %s\n" % exc)
            return 1
        sys.stdout.write("wrote %s: %s, %d still%s, %d photograph%s\n" % (
            dest, entry["title"], len(entry["stills"]), "" if len(entry["stills"]) == 1 else "s",
            len(entry["photos"]), "" if len(entry["photos"]) == 1 else "s"))
        for t in todo:
            sys.stdout.write("  - %s\n" % t)
        sys.stdout.write("then: python3 scripts/database.py check %s\n" % entry["id"])
        return 0

    if args.command == "signoff":
        try:
            bad = unsigned(args.base)
        except subprocess.CalledProcessError as exc:
            sys.stderr.write("signoff: git: %s\n" % (exc.stderr or exc).strip())
            return 2
        for sha, subject, why in bad:
            sys.stdout.write("%s %s: %s\n" % (sha, subject, why))
        if bad:
            sys.stdout.write("\n%d commit%s without a matching Signed-off-by line. Sign off each one (git commit -s; "
                             "for those already made, git rebase --signoff %s) to certify the Developer Certificate of "
                             "Origin (CONTRIBUTING.md).\n" % (len(bad), "" if len(bad) == 1 else "s", args.base))
            return 1
        sys.stdout.write("every commit since %s is signed off\n" % args.base)
        return 0

    ids = args.ids or None
    if args.changed_since:
        try:
            ids = changed(args.changed_since, args.db)
        except subprocess.CalledProcessError as exc:
            sys.stderr.write("check: git: %s\n" % (exc.stderr or exc).strip())
            return 2
        if not ids:
            sys.stdout.write("no database entry changed since %s; the quick checks still ran on every entry\n"
                             % args.changed_since)
    found = check(ids, args.db, gate=not args.no_gate)
    if args.json:
        sys.stdout.write(json.dumps(found, indent=1, ensure_ascii=False) + "\n")
    else:
        for i, problems in found.items():
            sys.stdout.write("\ndatabase/%s:\n" % i)
            for p in problems:
                sys.stdout.write("  - %s\n" % p)
    n = len(entries(args.db))
    sys.stdout.write("\n%d entr%s; %s\n" % (n, "y" if n == 1 else "ies",
                     "all pass" if not found else "%d with problems" % len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
