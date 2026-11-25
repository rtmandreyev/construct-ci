#!/usr/bin/env python3
"""The construct database (docs/DATABASE.md): add a frozen construct or a world to database/, and check its entries.

    python3 scripts/database.py add PROJECT-OR-SCENE --author "Your Name" [--model ...] [--id ...]
    python3 scripts/database.py add WORLD-PROJECT-OR-WORLD.JSON --author "Your Name" [--status "in progress"]
    python3 scripts/database.py check [ID ... | worlds/ID ...]     # the named entries (default: every entry)
    python3 scripts/database.py check --changed-since origin/main  # the entries a pull request adds or changes
    python3 scripts/database.py signoff origin/main                # every commit since has a Signed-off-by line
    python3 scripts/database.py site --out FOLDER                  # a browsable copy: every entry, its page built

A single construct is database/<id>/; a world is database/worlds/<id>/, its own constructs in members/<id>/ (each an
entry of its own) and the single entries it places named, not copied (../../<id>), so a construct is in the database
once.

`add` copies a construct's scene, finish map, defects.md, one or two stills and its licensed reference photographs into
database/<id>/ and writes a draft entry.json from what the scene records (title, tier, rounds, the critic's verdict and
scores, sources, periods). Given a world, it adds the world and its members. A construct still being made is added with
`--status "in progress"`: its open solid-view warnings are written into its defects.md as `open, in progress`. Read the
draft and fill in what it could not know before you open a pull request.

`check` is the pull request's check: entry.json against construct_hologram/database-entry.schema.json (a world's against
database-world.schema.json), a licence (and LICENSE plus training: false for anything but CC BY 4.0), the id matching
its folder and unique, only the files an entry holds and within their sizes, a licence for every photograph in refs/,
`construct check` with no errors, and the solid-view gate passed: every solid-view warning fixed or given a reason in
the entry's defects.md (`- <part id> (<code>): <reason>`); a finished entry gives no `open, in progress` reason. A world
passes when it compiles and every member passes. Every entry gets the quick checks; the named or changed ones also the
audit and the gate (a few seconds each). Standard library only.
"""

import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from construct_hologram import audit, diagnose, export, studio, world as world_mod  # noqa: E402

DB = ROOT / "database"
SCHEMA = ROOT / "construct_hologram" / "database-entry.schema.json"
WORLD_SCHEMA = ROOT / "construct_hologram" / "database-world.schema.json"
WORLDS = "worlds"
MEMBERS = "members"
LICENCE = "CC BY 4.0"
FINISHED, IN_PROGRESS, NOT_STARTED = "finished", "in progress", "not started"
OPEN = "open, in progress"
# a photograph republished in refs/ must be free to share and reuse: public domain, CC0, CC BY or CC BY-SA. Any other
# (NC, ND, all rights reserved) stays a cited URL in entry.json, with no file.
OPEN_PHOTO = re.compile(r"^(public domain|pd|cc0( 1\.0)?|cc by(-sa)? ?(1\.0|2\.0|2\.5|3\.0|4\.0)?( [a-z]{2,3})?)$", re.I)
STILL_NAMES = ("hero.jpg", "thumb.jpg", "poster.jpg", "hero.png", "thumb.png")
FILES = {"scene.json", "scene.materials.json", "entry.json", "defects.md", "LICENSE"}
WORLD_FILES = {"world.json", "world.materials.json", "entry.json", "defects.md", "LICENSE"}
REFS = "refs"
SYSTEM_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".svg")
MB = 1_000_000
LIMITS = {"scene.json": 2 * MB, "world.json": 2 * MB, "still": 1 * MB, "ref": 2 * MB, "other": MB // 2,
          "entry": 12 * MB, "world": 120 * MB, "refs": 40}
ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,78}[a-z0-9]$")


class DatabaseError(Exception):
    pass


# --- the schema (the keywords the database schemas use; standard library only) -----------------------------------------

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


def load_schema(world=False):
    return json.loads((WORLD_SCHEMA if world else SCHEMA).read_text(encoding="utf-8"))


# --- add ----------------------------------------------------------------------------------------------------------------

def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return s[:80].strip("-") or "construct"


def open_photo_licence(licence):
    return bool(OPEN_PHOTO.match((licence or "").strip()))


def _year(token, bc):
    y = int(token)
    return -y if bc else y


def period_of(doc):
    """A historical scene's or world's periods as an entry's period: their labels, from the first period's first year
    to the last period's (the end of its first range). None for one without periods."""
    periods = ((doc.get("history") or {}).get("periods")) or []
    if not periods:
        return None
    label = " / ".join("%s (%s)" % (p.get("label") or p.get("id"), p["date"]) if p.get("date")
                       and p["date"] not in (p.get("label") or "") else (p.get("label") or p.get("id")) for p in periods)
    out = {"label": label[:200]}
    rng = re.compile(r"(\d{1,4})(?:\s*[\u2013\u2014-]\s*(\d{1,4}))?\s*(BCE|BC)?")
    first = rng.search(periods[0].get("date") or "")
    last = rng.search(periods[-1].get("date") or "")
    if first:
        out["from"] = _year(first.group(1), first.group(3))
    if last:
        out["to"] = _year(last.group(2) or last.group(1), last.group(3))
    return out


def _is_world(path):
    return studio._is_world_file(str(path))


def _scene_in(src):
    src = Path(src)
    if src.is_dir():
        for name in ("scene.json", "scene.params.json", "world.json"):
            if (src / name).is_file():
                return src / name
        raise DatabaseError("%s holds no scene.json or world.json" % src)
    if not src.is_file():
        raise DatabaseError("%s is not there" % src)
    return src


def _stills_beside(folder):
    found = [folder / n for n in STILL_NAMES if (folder / n).is_file()]
    if not found:   # a project: the newest review's hero
        heroes = sorted(folder.glob("review/**/hero.png"), key=lambda p: p.stat().st_mtime, reverse=True)
        found = heroes[:1]
    return found[:2]


def snap(scene_path, out_jpg, width=1200, height=750, quality=82):
    """A still of a construct or a world: built, assembled and opened, from its hero view, as a JPEG. Needs a
    Chromium-family browser (render.find_browser)."""
    from construct_hologram import render
    with tempfile.TemporaryDirectory() as d:
        studio.build(str(scene_path), d)
        html = Path(d, "construct.html")
        b = render.open_browser(render._url(html, ui=0, capture=1, t="0"), width, height, 1.0)
        try:
            tl = json.loads(b.evaluate("JSON.stringify(HOLO.timeline())"))
            end = max(tl["assembly"]["end"], tl.get("settled", 0.0))
            b.open(render._url(html, t="%.3f" % (end + 2.0), view="hero", camera="still", ui=0, capture=1))
            b.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(1))))")
            import base64
            data = b.call("Page.captureScreenshot", format="jpeg", quality=quality, captureBeyondViewport=False)["data"]
            Path(out_jpg).write_bytes(base64.b64decode(data))
        finally:
            b.close()
    return Path(out_jpg)


def _copy_stills(stills, folder, dest, scene_path, render_still, todo):
    names = []
    for s in [Path(p) for p in stills] if stills else _stills_beside(folder):
        if s.stat().st_size > LIMITS["still"]:
            todo.append("%s: %.1f MB, over the still limit; not copied" % (s.name, s.stat().st_size / MB))
            continue
        name = s.name if s.suffix.lower() in (".jpg", ".jpeg", ".png") else s.stem + ".jpg"
        if name in names or name in FILES:
            name = "still-%d%s" % (len(names) + 1, s.suffix.lower())
        shutil.copyfile(s, dest / name)
        names.append(name)
    if not names and render_still:
        try:
            snap(scene_path, dest / "hero.jpg")
            names.append("hero.jpg")
        except Exception as exc:   # noqa: BLE001 (no browser, or the page would not draw: say so, carry on)
            todo.append("no still: rendering one failed (%s)" % str(exc).splitlines()[0][:120])
    if not names:
        todo.append("add a still (hero.jpg, from `construct review`) and list it in stills")
    return names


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
        if name and (folder / name).is_file() and open_photo_licence(row["licence"]) \
                and (folder / name).stat().st_size <= LIMITS["ref"]:
            (dest / REFS).mkdir(exist_ok=True)
            shutil.copyfile(folder / name, dest / REFS / name)
            row = {"file": "%s/%s" % (REFS, name), **row}
        elif name and (folder / name).is_file() and open_photo_licence(row["licence"]):
            notes.append("%s: over %d MB; kept as a cited URL only (resize it to include it)" % (name, LIMITS["ref"] // MB))
        elif name and (folder / name).is_file():
            notes.append("%s: %s does not allow republishing here; kept as a cited URL only" % (name, row["licence"] or "no licence"))
        if "file" in row or row.get("url"):
            rows.append(row)
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() in IMAGE_SUFFIXES and p.name not in listed:
            notes.append("%s: not in credits.json, so not copied (no licence)" % p.name)
    return rows, notes


def open_warnings_text(scene_path, reasons=None):
    """The solid-view warnings a scene leaves open (no reason in `reasons`), as defects.md lines marked open."""
    rows = audit.open_solid_view(studio.load(str(scene_path)), reasons or {})
    return ["- %s (%s): %s: %s" % (w.get("part"), w["code"], OPEN, re.sub(r"\s+", " ", w.get("message") or "")[:220])
            for w in rows]


def _record(doc, a, title, entry_id, author, licence, training, model, tier, rounds, period, place, featured,
            gallery, construct_version, notes, added, status, fmt):
    critic = a.get("critic") or {}
    n_rounds = rounds if rounds is not None else (len(a["rounds"]) if isinstance(a.get("rounds"), list) and a["rounds"]
                                                  else a.get("review_rounds"))
    entry = {"format": fmt, "version": 1, "id": entry_id, "title": (title or doc.get("title") or entry_id)[:160],
             "author": author or "", "licence": licence,
             "training": (licence == LICENCE) if training is None else bool(training)}
    subject = doc.get("subject") or {}
    if fmt == "construct-database-entry":
        if subject.get("category"):
            entry["category"] = str(subject["category"])[:60]
        if subject.get("accuracy"):
            entry["accuracy"] = str(subject["accuracy"])[:60]
    if status != FINISHED or fmt != "construct-database-entry":
        entry["status"] = status
    made = {"model": model, "tier": tier or a.get("tier"), "rounds": n_rounds if isinstance(n_rounds, int) else None}
    if construct_version:
        made["construct"] = construct_version
    entry["made_with"] = made
    entry["verdict"] = critic.get("verdict")
    entry["scores"] = critic.get("scores") or None
    entry["period"] = period if period is not None else period_of(doc)
    entry["place"] = place
    entry["sources"] = [{k: v for k, v in (("id", s.get("id")), ("title", (s.get("title") or s.get("id") or "")[:600]),
                                           ("url", s.get("ref") or s.get("url")), ("kind", s.get("kind"))) if v}
                        for s in doc.get("sources") or [] if isinstance(s, dict) and (s.get("title") or s.get("id"))][:400]
    entry["photos"] = []
    entry["stills"] = []
    entry["featured"] = bool(featured)
    if gallery:
        entry["gallery"] = gallery
    entry["added"] = added or datetime.date.today().isoformat()
    if notes:
        entry["notes"] = notes[:2000]
    return entry


def add(src, db=None, entry_id=None, author=None, licence=LICENCE, training=None, model=None, tier=None,
        rounds=None, period=None, place=None, featured=False, gallery=None, stills=None, refs=None, title=None,
        construct_version=None, notes=None, added=None, force=False, status=FINISHED, world=None, render_still=False,
        scene_doc=None):
    """Copy a frozen construct into the database as <db>/<id>/ with a draft entry.json (a world: add_world). Returns
    (folder, entry, what is left to fill in or look at). `scene_doc` replaces the scene's text (an edited copy)."""
    db = Path(db or DB)
    scene_path = _scene_in(src)
    if _is_world(scene_path):
        if world:
            raise DatabaseError("%s is a world: a world's member is a construct" % scene_path)
        return add_world(scene_path, db, entry_id, author, licence, training, model, tier, rounds, period, place,
                         featured, gallery, stills, refs, title, notes, added, force, status, render_still)
    scene = scene_doc if scene_doc is not None else json.loads(scene_path.read_text(encoding="utf-8"))
    folder = scene_path.parent
    entry_id = entry_id or slug(folder.name if Path(src).is_dir() else (scene.get("id") or scene.get("title")))
    if not ID.match(entry_id) or (entry_id == WORLDS and not world):
        raise DatabaseError("id %r: lowercase letters, digits and hyphens, 3 to 80 characters (not %r)" % (entry_id, WORLDS))
    if status not in (FINISHED, IN_PROGRESS):
        raise DatabaseError("status %r: finished or in progress" % status)
    dest = db / entry_id
    if dest.exists():
        if not force:
            raise DatabaseError("%s is already there (--force replaces it)" % dest)
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    todo = []
    try:
        if scene_doc is not None:
            (dest / "scene.json").write_text(json.dumps(scene_doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        else:
            shutil.copyfile(scene_path, dest / "scene.json")
        finish = export.map_beside(scene_path)
        if finish:
            shutil.copyfile(finish, dest / "scene.materials.json")
        defects = (folder / "defects.md").read_text(encoding="utf-8") if (folder / "defects.md").is_file() else ""
        if status == IN_PROGRESS:
            lines = open_warnings_text(dest / "scene.json", audit.read_reasons(folder / "defects.md"))
            if lines:
                defects = (defects.rstrip() + "\n\n" if defects.strip() else "") + (
                    "## Open while in progress\n\nThe solid-view warnings this construct still has, recorded as it is "
                    "now; a finished entry fixes each or gives its reason.\n\n" + "\n".join(lines) + "\n")
        if defects.strip():
            (dest / "defects.md").write_text(defects, encoding="utf-8")
        if licence != LICENCE and not world:
            if (folder / "LICENSE").is_file():
                shutil.copyfile(folder / "LICENSE", dest / "LICENSE")
            else:
                todo.append("add a LICENSE file: the entry is under %s, not %s" % (licence, LICENCE))
        names = _copy_stills(stills, folder, dest, dest / "scene.json", render_still, todo)
        photos, photo_notes = _photos(folder, refs, dest)
        todo += photo_notes
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    entry = _record(scene, scene.get("authoring") or {}, title, entry_id, author, licence, training, model, tier,
                    rounds, period, place, featured, gallery, construct_version, notes, added, status,
                    "construct-database-entry")
    if world:
        entry = {**{k: entry[k] for k in list(entry)[:5]}, "world": world, **{k: entry[k] for k in list(entry)[5:]}}
    entry["photos"], entry["stills"] = photos, names
    write_entry(dest, entry)
    if not author:
        todo.insert(0, "fill in author: who made it, as they want to be credited")
    if model is None:
        todo.append("made_with.model is null: name the model(s) that wrote the scene, if any did")
    if entry["place"] is None and not world and (scene.get("subject") or {}).get("category") in (
            "architecture", "landmark", "building", "place"):
        todo.append("place is null: a building can carry where it stands (latitude, longitude, height, heading)")
    return dest, entry, todo


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def single_index(db):
    """{sha256 of scene.json: id} for every single entry: a world places one of these by name, never a copy."""
    return {_sha(f / "scene.json"): f.name for f in entries(db) if (f / "scene.json").is_file()}


def add_world(src, db=None, world_id=None, author=None, licence=LICENCE, training=None, model=None, tier=None,
              rounds=None, period=None, place=None, featured=False, gallery=None, stills=None, refs=None, title=None,
              notes=None, added=None, force=False, status=FINISHED, render_still=False, members=None, member_status=None,
              member_models=None, extra_members=(), member_titles=None, member_notes=None, resolver=None):
    """A world into <db>/worlds/<id>/: world.json with its placements pointing at members/<m>/scene.json (each of
    its own constructs, added as an entry) or ../../<id>/scene.json (a single entry already in the database, the same
    bytes), its finish map, stills, photographs and entry.json listing every member. `extra_members` adds members it
    does not place yet: (id, scene or project path or None, status, note). Returns (folder, entry, todo)."""
    db = Path(db or DB)
    src = _scene_in(src)
    if not _is_world(src):
        raise DatabaseError("%s is not a world" % src)
    doc = json.loads(src.read_text(encoding="utf-8"))
    folder = src.parent
    world_id = world_id or slug(folder.name if src.name == "world.json" else doc.get("id") or doc.get("title"))
    if not ID.match(world_id):
        raise DatabaseError("id %r: lowercase letters, digits and hyphens, 3 to 80 characters" % world_id)
    if status not in (FINISHED, IN_PROGRESS):
        raise DatabaseError("status %r: finished or in progress" % status)
    dest = db / WORLDS / world_id
    if dest.exists():
        if not force:
            raise DatabaseError("%s is already there (--force replaces it)" % dest)
        shutil.rmtree(dest)
    (dest / MEMBERS).mkdir(parents=True)
    member_status, member_models = member_status or {}, member_models or {}
    member_titles, member_notes = member_titles or {}, member_notes or {}
    singles = single_index(db)
    resolve = resolver or world_mod.default_resolver
    todo, rows, by_path = [], {}, {}
    try:
        for p in doc.get("placements") or []:
            if p.get("kind") == "world":
                raise DatabaseError("placement %s is a world: a world in a world is not an entry yet" % p.get("id"))
            path = Path(resolve(p["construct"], str(folder))).resolve()
            if path not in by_path:
                sha = _sha(path)
                if sha in singles:
                    mid, ref = singles[sha], "../../%s" % singles[sha]
                    mdoc = json.loads(path.read_text(encoding="utf-8"))
                    mstat = FINISHED
                else:
                    name = p["construct"]
                    mid = slug(Path(name).parent.name if name.endswith(".json") else name)
                    mid = (members or {}).get(mid, mid)
                    while any(r["id"] == mid for r in rows.values()):
                        mid += "-2"
                    mstat = member_status.get(mid, status)
                    _, mentry, mtodo = add(path.parent if path.name == "scene.json" else path, dest / MEMBERS, mid,
                                           author, licence, training, member_models.get(mid, model), None, None, None,
                                           None, False, None, None, None, member_titles.get(mid), None, None, added,
                                           False, mstat, world_id, render_still)
                    todo += ["%s: %s" % (mid, t) for t in mtodo if not t.startswith(("fill in author", "made_with.model"))]
                    ref, mdoc = "%s/%s" % (MEMBERS, mid), json.loads(path.read_text(encoding="utf-8"))
                by_path[path] = mid
                rows[mid] = {"id": mid, "title": (member_titles.get(mid) or mdoc.get("title") or mid)[:200],
                             "entry": ref, "status": mstat, "placements": 0}
                if member_notes.get(mid):
                    rows[mid]["note"] = member_notes[mid][:400]
            mid = by_path[path]
            rows[mid]["placements"] += 1
            p["construct"] = "%s/scene.json" % rows[mid]["entry"]
        for mid, mpath, mstat, mnote in extra_members:
            if mid in rows:
                continue
            row = {"id": mid, "title": (member_titles.get(mid) or mid)[:200], "entry": None, "status": mstat,
                   "placements": 0}
            if mpath:
                _, mentry, mtodo = add(mpath, dest / MEMBERS, mid, author, licence, training,
                                       member_models.get(mid, model), None, None, None, None, False, None, None, None,
                                       member_titles.get(mid), None, None, added, False,
                                       FINISHED if mstat == FINISHED else IN_PROGRESS, world_id, render_still)
                todo += ["%s: %s" % (mid, t) for t in mtodo if not t.startswith(("fill in author", "made_with.model"))]
                row.update(title=mentry["title"], entry="%s/%s" % (MEMBERS, mid))
                if mstat == NOT_STARTED:
                    row["status"] = IN_PROGRESS
            if mnote:
                row["note"] = mnote[:400]
            rows[mid] = row
        (dest / "world.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        if (folder / "world.materials.json").is_file():
            shutil.copyfile(folder / "world.materials.json", dest / "world.materials.json")
        if (folder / "defects.md").is_file():
            shutil.copyfile(folder / "defects.md", dest / "defects.md")
        if licence != LICENCE:
            if (folder / "LICENSE").is_file():
                shutil.copyfile(folder / "LICENSE", dest / "LICENSE")
            else:
                todo.append("add a LICENSE file: the world is under %s, not %s" % (licence, LICENCE))
        names = _copy_stills(stills, folder, dest, dest / "world.json", render_still, todo)
        photos, photo_notes = _photos(folder, refs, dest)
        todo += photo_notes
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    if place is None and isinstance(doc.get("origin"), dict) and "lat" in doc["origin"] and "lon" in doc["origin"]:
        o = doc["origin"]
        place = {"latitude": o["lat"], "longitude": o["lon"], "source": "the world's own origin"}
        if isinstance(o.get("alt_m"), (int, float)):
            place = {"latitude": o["lat"], "longitude": o["lon"], "height": o["alt_m"], "source": "the world's own origin"}
    entry = _record(doc, doc.get("authoring") or {}, title, world_id, author, licence, training, model, tier, rounds,
                    period, place, featured, gallery, None, notes, added, status, "construct-database-world")
    entry["photos"], entry["stills"] = photos, names
    entry["members"] = list(rows.values())
    if status == FINISHED and any(r["status"] != FINISHED for r in rows.values()):
        todo.append("a member is still in progress: the world is marked in progress")
        entry["status"] = IN_PROGRESS
    write_entry(dest, entry)
    if not author:
        todo.insert(0, "fill in author: who made it, as they want to be credited")
    return dest, entry, todo


def write_entry(folder, entry):
    Path(folder, "entry.json").write_text(json.dumps(entry, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


# --- check --------------------------------------------------------------------------------------------------------------

def _is_image(path):
    head = Path(path).read_bytes()[:12]
    return head.startswith(b"\xff\xd8\xff") or head.startswith(b"\x89PNG\r\n\x1a\n") or (
        head[:4] == b"RIFF" and head[8:12] == b"WEBP") or Path(path).suffix.lower() == ".svg"


def _read_entry(folder):
    ef = Path(folder) / "entry.json"
    if not ef.is_file():
        return None, ["entry.json is missing"]
    try:
        return json.loads(ef.read_text(encoding="utf-8")), []
    except (ValueError, UnicodeDecodeError) as exc:
        return None, ["entry.json is not JSON: %s" % exc]


def _licence(entry, folder, inherited=None):
    p = []
    lic = (entry.get("licence") or "").strip()
    if lic and lic != LICENCE:
        if not (Path(folder) / "LICENSE").is_file() and not (inherited and inherited[0] == lic):
            p.append("licence %s: an entry not under %s carries its own LICENSE file" % (lic, LICENCE))
        if entry.get("training") is not False:
            p.append("licence %s: an entry not under %s is marked training: false" % (lic, LICENCE))
    return p


def _files(folder, entry, own, main, skip_dirs=()):
    """Only the files an entry holds, within their sizes; its stills and photographs. Returns (problems, bytes)."""
    folder = Path(folder)
    p = []
    stills = [s for s in entry.get("stills") or [] if isinstance(s, str)]
    total = 0
    for f in sorted(folder.rglob("*")):
        rel = f.relative_to(folder).as_posix()
        if f.is_dir() or f.name in SYSTEM_FILES or rel.split("/")[0] in skip_dirs:
            continue
        size = f.stat().st_size
        total += size
        if rel in stills:
            kind = "still"
        elif rel.startswith(REFS + "/"):
            kind = "ref"
            if "/" in rel[len(REFS) + 1:]:
                p.append("%s: refs/ holds files only, no folders" % rel)
        elif rel in own:
            kind = main if rel == main else "other"
        else:
            p.append("%s: not a file an entry holds (%s, its stills and refs/)" % (rel, ", ".join(sorted(own))))
            continue
        if size > LIMITS[kind]:
            p.append("%s: %.1f MB, over the %.1f MB a%s %s may be" % (rel, size / MB, LIMITS[kind] / MB,
                                                                     "n" if kind[0] in "aeio" else "", kind))
        if kind in ("still", "ref") and not _is_image(f):
            p.append("%s: not a JPEG, PNG, WebP or SVG picture" % rel)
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
                  if x.is_file() and x.name not in SYSTEM_FILES) if (folder / REFS).is_dir() else []
    for r in refs:
        if r not in listed:
            p.append("%s: a photograph with no row in photos (its author and licence)" % r)
    if len(refs) > LIMITS["refs"]:
        p.append("refs/ holds %d photographs, more than %d" % (len(refs), LIMITS["refs"]))
    return p, total


LOCAL_PATH = re.compile(r"(?<![\w.:/-])(/Users/|/home/|[A-Za-z]:\\\\Users\\\\|[A-Za-z]:\\Users\\)[^\s\"'<>]+")
TEXT_SUFFIXES = (".json", ".md", ".txt", "")


def _local_paths(folder, skip_dirs=()):
    """No file names a path on someone's computer (a home folder): it would publish a private path."""
    p = []
    for f in sorted(Path(folder).rglob("*")):
        rel = f.relative_to(folder).as_posix()
        if f.is_dir() or rel.split("/")[0] in skip_dirs or f.suffix.lower() not in TEXT_SUFFIXES \
                or f.name in SYSTEM_FILES:
            continue
        m = LOCAL_PATH.search(f.read_text(encoding="utf-8", errors="replace"))
        if m:
            p.append("%s: names a path on a computer (%s...): take it out" % (rel, m.group(0)[:24]))
    return p


def _open_reasons(folder, entry):
    """A finished entry gives every warning a reason: no `open, in progress` line stays in its defects.md."""
    if (entry.get("status") or FINISHED) != FINISHED:
        return []
    still_open = [k for k, why in audit.read_reasons(Path(folder) / "defects.md").items() if why.startswith(OPEN)]
    return ["defects.md: %d warning%s still marked %r (%s): a finished entry fixes each or gives its reason" % (
        len(still_open), "" if len(still_open) == 1 else "s", OPEN, ", ".join(still_open[:4]))] if still_open else []


def quick(folder, schema=None, world=None, inherited=None):
    """The checks that need no audit: the entry against the schema, its id, licence, files, sizes and photographs.
    `world`: the world a member belongs to; `inherited`: (licence, where) a member may take its LICENSE from.
    Returns (problems, entry or None)."""
    folder = Path(folder)
    entry, p = _read_entry(folder)
    if entry is None:
        return p, None
    p += ["entry.json %s" % e for e in schema_errors(entry, schema or load_schema())]
    if not isinstance(entry, dict):
        return p, None
    if entry.get("id") != folder.name:
        p.append("the id %r is not its folder's name %r" % (entry.get("id"), folder.name))
    if world and entry.get("world") != world:
        p.append("world: a member of %s says %r" % (world, entry.get("world")))
    if not world and entry.get("world"):
        p.append("world: %r, but it is a single entry (a member lives in database/worlds/<world>/members/)" % entry["world"])
    p += _licence(entry, folder, inherited)
    if entry.get("featured") and entry.get("gallery") and not (ROOT / entry["gallery"]).is_dir():
        p.append("gallery %s is not a folder in examples/" % entry["gallery"])
    if not (folder / "scene.json").is_file():
        p.append("scene.json is missing")
    fp, total = _files(folder, entry, FILES, "scene.json")
    p += fp
    if total > LIMITS["entry"]:
        p.append("the entry is %.1f MB, over the %d MB an entry may be" % (total / MB, LIMITS["entry"] // MB))
    if (folder / "scene.materials.json").is_file():
        try:
            m = json.loads((folder / "scene.materials.json").read_text(encoding="utf-8"))
            if not isinstance(m, dict) or not isinstance(m.get("materials"), list):
                p.append("scene.materials.json: a finish map is an object with a materials list")
        except (ValueError, UnicodeDecodeError):
            p.append("scene.materials.json is not JSON")
    p += _open_reasons(folder, entry)
    p += _local_paths(folder)
    return p, entry


def quick_world(folder, schemas=None, singles=None):
    """A world's quick checks: its entry, files and sizes, every member's quick checks, the member list against its
    folders and its placements, and no member a copy of a single entry. Returns (problems, entry or None)."""
    folder = Path(folder)
    wschema, eschema = schemas or (load_schema(world=True), load_schema())
    entry, p = _read_entry(folder)
    if entry is None:
        return p, None
    p += ["entry.json %s" % e for e in schema_errors(entry, wschema)]
    if not isinstance(entry, dict):
        return p, None
    if entry.get("id") != folder.name:
        p.append("the id %r is not its folder's name %r" % (entry.get("id"), folder.name))
    p += _licence(entry, folder)
    if entry.get("featured") and entry.get("gallery") and not (ROOT / entry["gallery"]).is_dir():
        p.append("gallery %s is not a folder in examples/" % entry["gallery"])
    if not (folder / "world.json").is_file():
        return p + ["world.json is missing"], entry
    fp, total = _files(folder, entry, WORLD_FILES, "world.json", skip_dirs=(MEMBERS,))
    p += fp + _local_paths(folder, skip_dirs=(MEMBERS,))
    rows = [r for r in entry.get("members") or [] if isinstance(r, dict)]
    by_entry = {r.get("entry"): r for r in rows if r.get("entry")}
    ids = [r.get("id") for r in rows]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        p.append("members: %s is listed twice" % dup)
    member_dirs = sorted(d for d in (folder / MEMBERS).iterdir() if d.is_dir()) if (folder / MEMBERS).is_dir() else []
    singles = singles if singles is not None else single_index(folder.parent.parent)
    lic = (entry.get("licence") or "").strip()
    for d in member_dirs:
        rel = "%s/%s" % (MEMBERS, d.name)
        if rel not in by_entry:
            p.append("%s: a member folder the entry does not list" % rel)
        mp, me = quick(d, eschema, world=entry.get("id"), inherited=(lic, folder))
        p += ["%s: %s" % (rel, x) for x in mp]
        if me and by_entry.get(rel) and (me.get("status") or FINISHED) != by_entry[rel].get("status"):
            p.append("%s: its status %r is not the world's %r for it" % (rel, me.get("status") or FINISHED,
                                                                        by_entry[rel].get("status")))
        if (d / "scene.json").is_file() and _sha(d / "scene.json") in singles:
            p.append("%s: the same construct as the single entry %s: place that one (../../%s/scene.json), do not "
                     "copy it" % (rel, singles[_sha(d / "scene.json")], singles[_sha(d / "scene.json")]))
        total += sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
    for r in rows:
        e = r.get("entry")
        if e is None:
            if r.get("status") == FINISHED:
                p.append("members: %s is finished but has no scene" % r.get("id"))
        elif e.startswith("../../"):
            if not (folder / e / "scene.json").is_file():
                p.append("members: %s places %s, which is not a single entry" % (r.get("id"), e[6:]))
        elif not (folder / e).is_dir():
            p.append("members: %s is not in the folder" % e)
    if (entry.get("status") or FINISHED) == FINISHED and any(r.get("status") != FINISHED for r in rows):
        p.append("status finished, but a member is not: a world is finished when every member is")
    try:
        doc = json.loads((folder / "world.json").read_text(encoding="utf-8"))
        counts = {}
        for pl in doc.get("placements") or []:
            c = str(pl.get("construct") or "")
            m = re.match(r"^((?:members/|\.\./\.\./)[a-z0-9-]+)/scene\.json$", c)
            if not m or m.group(1) not in by_entry:
                p.append("world.json: placement %s names %r: a world in the database places members/<id>/scene.json "
                         "or ../../<id>/scene.json, as its entry lists them" % (pl.get("id"), c))
                continue
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
        for e, r in by_entry.items():
            if r.get("placements") is not None and counts.get(e, 0) != r["placements"]:
                p.append("members: %s says %d placements, world.json has %d" % (r.get("id"), r["placements"], counts.get(e, 0)))
    except (ValueError, UnicodeDecodeError) as exc:
        p.append("world.json is not JSON: %s" % exc)
    if total > LIMITS["world"]:
        p.append("the world is %.1f MB, over the %d MB a world may be" % (total / MB, LIMITS["world"] // MB))
    return p, entry


def audited(folder):
    """`construct check` with no errors, and the solid-view gate: every solid-view warning fixed or given a reason
    in defects.md. Returns problems."""
    scene_path = Path(folder) / "scene.json"
    if not scene_path.is_file():
        return []
    text = scene_path.read_text(encoding="utf-8")
    if _is_world(scene_path):
        return ["scene.json is a world: a world is database/worlds/<id>/world.json"]
    report = diagnose.diagnose_text(text)
    where = Path(folder).relative_to(DB).as_posix() if Path(folder).is_relative_to(DB) else Path(folder).name
    if not report["ok"]:
        errs = [d for d in report.get("diagnostics") or [] if d.get("severity") == "error"]
        shown = "; ".join("%s %s" % (d.get("code"), d.get("message", ""))[:160] for d in errs[:5])
        return ["construct check: %d error%s (%s); run `construct check database/%s/scene.json`" % (
            len(errs) or report.get("errors", 0), "" if len(errs) == 1 else "s", shown or "it does not compile", where)]
    rows = audit.open_solid_view(studio.load(str(scene_path)), audit.read_reasons(Path(folder) / "defects.md"))
    if rows:
        return ["the solid-view gate: " + audit.gate_text(rows, "database/%s/defects.md" % where)]
    return []


def audited_world(folder, entry=None):
    """A world passes when it compiles with no errors (`construct check` of world.json) and every member passes."""
    folder = Path(folder)
    p = []
    if (folder / "world.json").is_file():
        rep = world_mod.check(str(folder / "world.json"))
        errs = [d for d in rep.get("diagnostics") or [] if d.get("severity") == "error"]
        if not rep.get("ok"):
            p.append("construct check of world.json: %d error%s (%s)" % (len(errs), "" if len(errs) == 1 else "s",
                     "; ".join(("%s %s" % (d.get("code"), d.get("message")))[:160] for d in errs[:4])))
    for d in sorted((folder / MEMBERS).iterdir()) if (folder / MEMBERS).is_dir() else []:
        if d.is_dir():
            p += ["%s/%s: %s" % (MEMBERS, d.name, x) for x in audited(d)]
    return p


def entries(db=None):
    """The single entries: database/<id>/ (worlds aside)."""
    db = Path(db or DB)
    return sorted(p for p in db.iterdir() if p.is_dir() and not p.name.startswith(".") and p.name != WORLDS) \
        if db.is_dir() else []


def worlds(db=None):
    w = Path(db or DB) / WORLDS
    return sorted(p for p in w.iterdir() if p.is_dir() and not p.name.startswith(".")) if w.is_dir() else []


def changed(base, db=None, cwd=None):
    """The entries a branch adds or changes since `base` (a git ref): their ids (a world's as worlds/<id>), those still
    there."""
    db = Path(db or DB)
    rel = db.resolve().relative_to(Path(cwd or ROOT).resolve()).as_posix()
    out = subprocess.run(["git", "diff", "--name-only", "%s...HEAD" % base, "--", rel], cwd=cwd or ROOT,
                         capture_output=True, text=True, check=True).stdout
    ids = []
    for line in out.splitlines():
        parts = line[len(rel) + 1:].split("/")
        if parts[0] == WORLDS and len(parts) > 2:
            key = "%s/%s" % (WORLDS, parts[1])
        elif parts[0] != WORLDS and len(parts) > 1:
            key = parts[0]
        else:
            continue
        if key not in ids and (db / key).is_dir():
            ids.append(key)
    return ids


def check(ids=None, db=None, gate=True, out=None):
    """Every entry's quick checks; the named ones (default: all; a world as worlds/<id>) also the audit and the gate.
    Returns {id: [problems]} for the entries with any."""
    db = Path(db or DB)
    out = out or sys.stdout
    schema, wschema = load_schema(), load_schema(world=True)
    folders = entries(db)
    wfolders = worlds(db)
    names = [f.name for f in folders] + ["%s/%s" % (WORLDS, f.name) for f in wfolders]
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
            out.write("%-52s %s\n" % (f.name, "ok" if not problems else "%d problem%s" % (
                len(problems), "" if len(problems) == 1 else "s")))
            out.flush()
        if problems:
            found[f.name] = problems
    singles = single_index(db)
    for f in wfolders:
        key = "%s/%s" % (WORLDS, f.name)
        problems, entry = quick_world(f, (wschema, schema), singles)
        if key in full:
            problems += audited_world(f, entry) if gate else []
            out.write("%-52s %s\n" % (key, "ok" if not problems else "%d problem%s" % (
                len(problems), "" if len(problems) == 1 else "s")))
            out.flush()
        if problems:
            found[key] = problems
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
    a = sub.add_parser("add", help="copy a frozen construct (or a world and its members) into the database with a "
                                   "draft entry.json", allow_abbrev=False)
    a.add_argument("source", help="a project folder (its scene.json or world.json), a scene.json or a world.json")
    a.add_argument("--id", help="the entry's id and folder name (default: from the folder's name)")
    a.add_argument("--title", help="default: the scene's title")
    a.add_argument("--author", help="who made it, as they want to be credited")
    a.add_argument("--licence", default=LICENCE, help="default: CC BY 4.0 (any other needs a LICENSE beside the scene)")
    a.add_argument("--not-for-training", action="store_true", help="training: false (implied by any licence but CC BY 4.0)")
    a.add_argument("--status", choices=(FINISHED, IN_PROGRESS), default=FINISHED,
                   help="in progress: its open solid-view warnings are recorded in defects.md as open")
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
    a.add_argument("--render-still", action="store_true", help="with no still found, render one (needs a browser)")
    a.add_argument("--refs", help="a folder of reference photographs with credits.json (default: dossier/photos)")
    a.add_argument("--featured", action="store_true", help="it is also in the gallery")
    a.add_argument("--gallery", help="its gallery folder, e.g. examples/garden-shed")
    a.add_argument("--notes", help="anything a reader should know")
    a.add_argument("--db", default=str(DB), help="the database folder (default: database/ in this checkout)")
    a.add_argument("--force", action="store_true", help="replace an entry already there")
    c = sub.add_parser("check", help="check entries as a pull request is checked", allow_abbrev=False)
    c.add_argument("ids", nargs="*", help="the entries to audit, a world as worlds/<id> (default: every entry)")
    c.add_argument("--changed-since", metavar="REF", help="audit the entries changed since this git ref")
    c.add_argument("--no-gate", action="store_true", help="skip the audit and the gate (the quick checks only)")
    c.add_argument("--db", default=str(DB))
    c.add_argument("--json", action="store_true", help="print the problems as JSON")
    s = sub.add_parser("signoff", help="every commit since REF carries a Signed-off-by line (the DCO)", allow_abbrev=False)
    s.add_argument("base", help="the git ref the branch starts from, e.g. origin/main")
    w = sub.add_parser("site", help="a browsable copy of the database: every entry with its still and its page built",
                       allow_abbrev=False)
    w.add_argument("--out", required=True, help="the folder to write (it is not part of the repository)")
    w.add_argument("--db", default=str(DB))
    w.add_argument("--no-pages", action="store_true", help="the index and stills only, no built pages (fast)")
    w.add_argument("--jobs", type=int, default=4, help="pages built at once (default 4)")
    args = ap.parse_args(argv)

    if args.command == "site":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import database_site
        return database_site.main(Path(args.db), Path(args.out), pages=not args.no_pages, jobs=args.jobs)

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
                                    args.title, args.construct_version, args.notes, force=args.force,
                                    status=args.status, render_still=args.render_still)
        except (DatabaseError, OSError, ValueError, world_mod.WorldError) as exc:
            sys.stderr.write("add: %s\n" % exc)
            return 1
        sys.stdout.write("wrote %s: %s, %d still%s, %d photograph%s%s\n" % (
            dest, entry["title"], len(entry["stills"]), "" if len(entry["stills"]) == 1 else "s",
            len(entry["photos"]), "" if len(entry["photos"]) == 1 else "s",
            ", %d members" % len(entry["members"]) if "members" in entry else ""))
        for t in todo:
            sys.stdout.write("  - %s\n" % t)
        sys.stdout.write("then: python3 scripts/database.py check %s%s\n" % (
            "%s/" % WORLDS if "members" in entry else "", entry["id"]))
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
    n, nw = len(entries(args.db)), len(worlds(args.db))
    sys.stdout.write("\n%d entr%s and %d world%s; %s\n" % (n, "y" if n == 1 else "ies", nw, "" if nw == 1 else "s",
                     "all pass" if not found else "%d with problems" % len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
