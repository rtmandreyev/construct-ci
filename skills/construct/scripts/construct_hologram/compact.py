"""Compacting a masterpiece run's pictures, so long runs do not fill a disk (a Prague building's twelve rounds came
to about 480 MB, two thirds of it PNG renders).

What changes, once a round is recorded (its critic's answer in and `rounds record` run): renders are kept for at
most three rounds,
- the best round: its checkpoint's renders full size (the pairwise gate renders it again from its scene);
- the newest recorded round: its packet's renders (step-1/renders, step-2's A/B pairs) and its checkpoint's renders
  become small previews, a JPEG of the same base name, the longest side 800 px (the best round's packet too);
- a round not yet recorded (its packet still with the critic): untouched;
- every other recorded round loses its rendered images (PNG, JPEG, WebP) in checkpoints/round-NN/ and
  packets/round-NN/; its scene.json and artwork, round.json, the critic's answer, the packet's text and JSON stay,
  and `construct review checkpoints/round-NN/scene.json --out <folder>` draws its pictures again;
- builds/ keeps its newest builds whole; an older build drops its page and geometry only when a kept scene (a
  checkpoint's or the working one) is the scene it was built from (the same canonical hash), so it can be built again;
  its audit and its thumbnail stay;
- review/ keeps its newest review whole; older ones keep previews of their renders, and drop their page and
  geometry on the same rule.

What never changes: every text and JSON file (scenes, answers, ledgers, packet.md and packet.json, timelines,
hashes, rounds.md), a packet still waiting for its critic, a scene's artwork, and the reference pictures
(`checkpoints/references/`, and each packet's `references/`). Every replaced or removed file is listed in
`compacted.json` beside the run, with its size and its sha256, and each round whose images went is listed under
"rounds" with its files, their bytes and the command that draws them again, so the trajectory of the run (every
scene version, every answer and score) stays whole.

    compact(folder, dry_run=False)       one project or run folder; returns a report
    compact_tree(folder, dry_run=False)  the folder itself if it is a project, else each project under it
    after_record(folder)                 what `rounds record` runs (never raises)

Previews are made with ffmpeg when it is there, else with the headless browser Construct captures with; with
neither, the renders are left as they are and the report says so.
"""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path

LONGEST = 800
QUALITY = 80
KEEP_BUILDS = 3
KEEP_REVIEWS = 1
LOG = "compacted.json"
BUILD = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")
ROUND = re.compile(r"^round-(\d{2,})$")
# the renders `review` and `stills` write, and the critic's A/B pairs; nothing else is a render
RENDER = re.compile(r"^(hero|solid|rounds|still-[A-Za-z0-9_.-]+|view-[A-Za-z0-9_.-]+|sheet-[A-Za-z0-9_.-]+)\.png$")
PAIR = re.compile(r"^[AB]-[0-9a-f]{4}-.+\.png$")
IMAGES = (".png", ".jpg", ".jpeg", ".webp")   # a dropped round's rendered images: whatever they became
LARGE = ("construct.html", "geometry.json")   # what an older build or review drops when it can be built again
SAMPLE = 6   # a dry run converts this many renders (into a temporary folder) to estimate the previews' size


class CompactError(Exception):
    pass


# ---------------------------------------------------------------------------- what to do

def _read(path):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _scene_hash(path):
    from .scene import canonical_sha256
    doc = _read(path)
    return canonical_sha256(doc) if doc is not None else None


def _round_of(path):
    m = ROUND.match(Path(path).name)
    return int(m.group(1)) if m else None


def _renders(folder, pattern=RENDER, skip=()):
    """The render PNGs directly in a folder (never a reference, never artwork a scene names)."""
    if not Path(folder).is_dir():
        return []
    return sorted(p for p in Path(folder).iterdir() if p.is_file() and pattern.match(p.name) and p.name not in skip)


def _art(cp):
    """The files directly in a checkpoint that its scene names (its artwork): an input, never a render."""
    named = (cp / "scene.json").read_text(encoding="utf-8", errors="replace") if (cp / "scene.json").is_file() else ""
    return {p.name for p in cp.iterdir() if p.name in named}


def _images(folder, deep=False, skip=()):
    """The image files (IMAGES) in a folder: directly in it, or `deep` at any depth outside a references/ folder."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    found = folder.rglob("*") if deep else folder.iterdir()
    return sorted(p for p in found if p.is_file() and p.suffix.lower() in IMAGES and p.name not in skip
                  and "references" not in p.relative_to(folder).parts[:-1])


def regenerate(n):
    """How a removed round's pictures are drawn again: from the scene its checkpoint keeps."""
    return "construct review checkpoints/round-%02d/scene.json --out <folder>" % n


def plan(folder, keep_builds=KEEP_BUILDS, keep_reviews=KEEP_REVIEWS):
    """What compacting a project or run folder would do: [(action, path, why)], action "preview", "remove" (an older
    build's or review's page and geometry) or "drop" (a round's rendered image, neither the best's nor the newest
    recorded round's)."""
    folder = Path(folder).resolve()
    st = _read(folder / "state.json")
    is_run = bool(st and st.get("format") == "construct-rounds")
    recorded = {h.get("round") for h in (st.get("history") or [])} if is_run else set()
    best = st.get("best_round") if is_run else None
    newest = max((n for n in recorded if isinstance(n, int)), default=None)
    dropped = {n for n in recorded if isinstance(n, int) and n not in (best, newest)}   # at most three rounds' renders
    waiting = None   # the packet a critic may still be judging: never touched
    if is_run and st.get("packet") and st.get("round") not in recorded:
        waiting = Path(st["packet"]).resolve()
    out = []
    packets = [p for p in (folder / "packets").iterdir() if p.is_dir()] if (folder / "packets").is_dir() else []
    for pk in sorted(packets):
        n = _round_of(pk)
        if n is None or n not in recorded or pk.resolve() == waiting:
            continue
        if n in dropped:
            for img in _images(pk, deep=True):
                out.append(("drop", img, "round %d's packet (neither the best nor the newest recorded round)" % n))
            continue
        for png in _renders(pk / "step-1" / "renders") + _renders(pk / "step-2", PAIR):
            out.append(("preview", png, "round %d's packet (recorded)" % n))
    cps = [p for p in (folder / "checkpoints").iterdir() if p.is_dir()] if (folder / "checkpoints").is_dir() else []
    for cp in sorted(cps):
        n = _round_of(cp)
        if n is None or n not in recorded or n == best:
            continue
        art = _art(cp)   # artwork the scene uses is an input, not a render
        if n in dropped:
            for img in _images(cp, skip=art):
                out.append(("drop", img, "round %d's checkpoint (neither the best nor the newest recorded round)" % n))
            continue
        for png in _renders(cp, skip=art):
            out.append(("preview", png, "round %d's checkpoint (not the best)" % n))
    kept = {h for h in [_scene_hash(folder / "scene.json")] +
            [_scene_hash(cp / "scene.json") for cp in cps] if h}
    for sub, keep, kind in (("builds", keep_builds, "build"), ("review", keep_reviews, "review")):
        root = folder / sub
        if keep < 0 or not root.is_dir():   # a negative keep leaves them alone (what `rounds record` does)
            continue
        dirs = sorted(p for p in root.iterdir() if p.is_dir() and BUILD.match(p.name))
        for b in dirs[:len(dirs) - keep] if keep else dirs:
            for png in _renders(b / "review"):
                out.append(("preview", png, "an older %s's render" % kind))
            geo = _read(b / "geometry.json") or {}
            if geo.get("scene_sha256") in kept:
                for name in LARGE:
                    if (b / name).is_file():
                        out.append(("remove", b / name, "an older %s, its scene kept (it can be built again)" % kind))
    return out


def projects_under(folder):
    """The folder if it is a project or a run, else each one directly under it."""
    folder = Path(folder)
    mark = ("state.json", "packets", "checkpoints", "builds", "review")
    if any((folder / m).exists() for m in mark):
        return [folder]
    return sorted(p for p in folder.iterdir() if p.is_dir() and any((p / m).exists() for m in mark)) \
        if folder.is_dir() else []


# ---------------------------------------------------------------------------- making previews

def _ffmpeg():
    try:
        from .film_audio import find_ffmpeg
        return find_ffmpeg()
    except Exception:
        return shutil.which("ffmpeg")


class Previews:
    """Makes a JPEG preview of a PNG: ffmpeg if found, else the headless browser; `ready` is False with neither."""

    def __init__(self, longest=LONGEST, quality=QUALITY, browser=None, use_ffmpeg=True):
        self.longest, self.quality = longest, quality
        self.ffmpeg = _ffmpeg() if use_ffmpeg else None
        self._browser, self._want_browser, self.how = None, browser, None
        if self.ffmpeg:
            self.how = "ffmpeg"
        else:
            try:
                from . import render
                if browser or render.find_browser():
                    self.how = "browser"
            except Exception:
                self.how = None

    @property
    def ready(self):
        return self.how is not None

    def make(self, src, dst):
        if self.how == "ffmpeg":
            from . import procenv
            q = max(2, min(31, round((100 - self.quality) / 5)))   # ffmpeg's JPEG scale: 2 is best, 31 worst
            scale = "scale='min(%d,iw)':'min(%d,ih)':force_original_aspect_ratio=decrease" % (self.longest, self.longest)
            subprocess.run([self.ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-vf", scale, "-q:v", str(q),
                            str(dst)], check=True, capture_output=True, timeout=120, env=procenv.minimal())
            return
        if self.how != "browser":
            raise CompactError("no ffmpeg and no browser to make previews with")
        from . import render
        import base64
        if self._browser is None:
            self._browser = render.Browser(320, 240, browser=self._want_browser, gpu=False)
        data = base64.b64encode(Path(src).read_bytes()).decode("ascii")
        url = self._browser.evaluate(
            "(async () => { const i = new Image(); i.src = 'data:image/png;base64,%s'; await i.decode();"
            " const s = Math.min(1, %d / Math.max(i.naturalWidth, i.naturalHeight));"
            " const c = document.createElement('canvas'); c.width = Math.max(1, Math.round(i.naturalWidth * s));"
            " c.height = Math.max(1, Math.round(i.naturalHeight * s)); const x = c.getContext('2d');"
            " x.imageSmoothingQuality = 'high'; x.drawImage(i, 0, 0, c.width, c.height);"
            " return c.toDataURL('image/jpeg', %.2f); })()" % (data, self.longest, self.quality / 100.0), timeout=120)
        if not isinstance(url, str) or not url.startswith("data:image/jpeg;base64,"):
            raise CompactError("the browser made no preview of %s" % src)
        Path(dst).write_bytes(base64.b64decode(url.split(",", 1)[1]))

    def close(self):
        if self._browser is not None:
            try:
                self._browser.close()
            finally:
                self._browser = None


# ---------------------------------------------------------------------------- doing it

def _writable(path):
    try:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    except OSError:
        pass


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _log(folder, entries, rounds=None):
    path = Path(folder) / LOG
    doc = _read(path) or {"format": "construct-compacted", "version": 1, "files": {}}
    files = doc.setdefault("files", {})
    for rel, e in entries.items():   # a preview removed with its round: its original's entry says so
        for old in files.values():
            if isinstance(old, dict) and e.get("removed") and old.get("preview") == rel:
                old["preview_removed"] = e["when"]
    files.update(entries)
    for key, r in (rounds or {}).items():   # each round whose images went: which files, how many bytes, how back
        had = doc.setdefault("rounds", {}).setdefault(key, {"files": [], "bytes": 0})
        had["files"] = sorted(set(had["files"]) | set(r["files"]))
        had["bytes"] += r["bytes"]
        had.update(regenerate=r["regenerate"], when=r["when"])
    tmp = path.with_suffix(".tmp-%d" % os.getpid())
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def compact(folder, dry_run=False, keep_builds=KEEP_BUILDS, keep_reviews=KEEP_REVIEWS, previews=None, browser=None):
    """Compact one project or run folder. Returns {folder, files, before, after, saved, estimated, how, skipped}.
    A dry run changes nothing: it sizes what would go and makes a few previews in a temporary folder to estimate
    the rest."""
    folder = Path(folder).resolve()
    todo = plan(folder, keep_builds, keep_reviews)
    rep = {"folder": str(folder), "files": len(todo), "before": 0, "after": 0, "saved": 0, "estimated": dry_run,
           "how": None, "skipped": 0, "previews": sum(1 for a, _, _ in todo if a == "preview"),
           "removed": sum(1 for a, _, _ in todo if a == "remove"),
           "dropped": sum(1 for a, _, _ in todo if a == "drop"), "dropped_bytes": 0,
           "dropped_rounds": sorted({_round_of(p.relative_to(folder).parts[1]) for a, p, _ in todo if a == "drop"})}
    if not todo:
        return rep
    own = previews is None
    previews = previews or Previews(browser=browser)
    rep["how"] = previews.how
    try:
        if dry_run:
            pngs = [p for a, p, _ in todo if a == "preview"]
            ratio = 0.0
            if pngs and previews.ready:
                tmp = Path(tempfile.mkdtemp(prefix="construct-compact-"))
                try:
                    sample = pngs[:: max(1, len(pngs) // SAMPLE)][:SAMPLE]
                    made = before = 0
                    for i, p in enumerate(sample):
                        previews.make(p, tmp / ("%d.jpg" % i))
                        made += (tmp / ("%d.jpg" % i)).stat().st_size
                        before += p.stat().st_size
                    ratio = made / before if before else 0.0
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
            for action, p, _ in todo:
                size = p.stat().st_size
                rep["before"] += size
                if action == "drop":
                    rep["dropped_bytes"] += size
                if action == "preview":
                    if previews.ready:
                        rep["after"] += int(size * ratio)
                    else:
                        rep["after"] += size
                        rep["skipped"] += 1
            rep["saved"] = rep["before"] - rep["after"]
            return rep
        entries, rounds, now = {}, {}, time.strftime("%Y-%m-%dT%H:%M:%S")
        for action, p, why in todo:
            size, digest = p.stat().st_size, _sha(p)
            rel = p.relative_to(folder).as_posix()
            if action in ("remove", "drop"):
                _writable(p)
                p.unlink()
                entries[rel] = {"bytes": size, "sha256": digest, "removed": True, "why": why, "when": now}
                rep["before"] += size
                if action == "drop":
                    n = _round_of(p.relative_to(folder).parts[1])
                    entries[rel].update(round=n, regenerate=regenerate(n))
                    r = rounds.setdefault("round-%02d" % n, {"files": [], "bytes": 0, "regenerate": regenerate(n),
                                                             "when": now})
                    r["files"].append(rel)
                    r["bytes"] += size
                    rep["dropped_bytes"] += size
                continue
            if not previews.ready:
                rep["skipped"] += 1
                continue
            dst = p.with_suffix(".jpg")
            if dst.exists():   # never write over a file that is not ours
                rep["skipped"] += 1
                continue
            sealed = not os.access(p, os.W_OK)
            tmp = p.with_name(p.stem + ".compact-tmp.jpg")
            try:
                previews.make(p, tmp)
            except (CompactError, subprocess.SubprocessError, OSError):
                try:
                    tmp.unlink()
                except OSError:
                    pass
                rep["skipped"] += 1
                continue
            tmp.replace(dst)
            _writable(p)
            p.unlink()
            if sealed:   # a sealed packet stays read-only
                os.chmod(dst, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
            new = dst.stat().st_size
            entries[rel] = {"bytes": size, "sha256": digest, "preview": dst.relative_to(folder).as_posix(),
                            "preview_bytes": new, "why": why, "when": now}
            rep["before"] += size
            rep["after"] += new
        if entries:
            _log(folder, entries, rounds)
        rep["saved"] = rep["before"] - rep["after"]
        return rep
    finally:
        if own:
            previews.close()


def compact_tree(folder, dry_run=False, keep_builds=KEEP_BUILDS, keep_reviews=KEEP_REVIEWS, browser=None):
    """Every project under a folder (or the folder itself), one shared preview maker."""
    found = projects_under(folder)
    if not found:
        raise CompactError("%s holds no project or run (no state.json, packets/, checkpoints/, builds/ or review/)"
                           % folder)
    previews = Previews(browser=browser)
    try:
        return [compact(p, dry_run, keep_builds, keep_reviews, previews=previews) for p in found]
    finally:
        previews.close()


def after_record(folder):
    """At `rounds record`: renders for at most three rounds (the best whole, the newest recorded as previews, one
    not yet recorded untouched; every other round's images removed, its scene kept to draw them again). Builds and
    reviews are the host's: the CLI and the plugin's command compact them. Never raises; returns the report or None."""
    try:
        return compact(folder, keep_builds=-1, keep_reviews=-1)
    except Exception:
        return None


def mb(n):
    return "%.1f MB" % (n / 1e6)


def format_report(reports, dry_run=False):
    lines = []
    total_before = total_after = 0
    for r in reports:
        if not r["files"]:
            lines.append("%s: nothing to compact" % r["folder"])
            continue
        total_before += r["before"]
        total_after += r["after"]
        lines.append("%s: %d renders to previews, %d large files removed; %s -> %s, %s %s%s%s" % (
            r["folder"], r["previews"], r["removed"], mb(r["before"]), mb(r["after"]),
            "would save about" if dry_run else "saved", mb(r["saved"]),
            ("; %d left as they are (%s)" % (r["skipped"], "no ffmpeg or browser" if not r["how"] else "see the folder"))
            if r["skipped"] else "",
            ("; the rendered images of round%s %s %s (%d files, %s), neither the best nor the newest recorded: each "
             "round's pictures can be drawn again from its scene with `construct review "
             "checkpoints/round-NN/scene.json --out <folder>`" % (
                 "s" if len(r.get("dropped_rounds") or ()) > 1 else "",
                 ", ".join(str(n) for n in r["dropped_rounds"]), "would be removed" if dry_run else "removed",
                 r["dropped"], mb(r["dropped_bytes"]))) if r.get("dropped") else ""))
    if len(reports) > 1:
        lines.append("in all: %s -> %s, %s %s" % (mb(total_before), mb(total_after),
                                                   "would save about" if dry_run else "saved",
                                                   mb(total_before - total_after)))
    if dry_run:
        lines.append("a dry run: nothing changed (the previews' size is estimated from a few made in a temporary "
                     "folder); run it again without --dry-run to compact")
    return "\n".join(lines)
