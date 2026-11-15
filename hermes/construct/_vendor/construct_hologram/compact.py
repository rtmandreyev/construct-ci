"""Compacting a masterpiece run's pictures, so long runs do not fill a disk (a Prague building's twelve rounds came
to about 480 MB, two thirds of it PNG renders).

What changes, once a round is recorded (its critic's answer in and `rounds record` run):
- its packet's renders (step-1/renders, step-2's A/B pairs) become small previews: a JPEG of the same base name, the
  longest side 800 px;
- the checkpoints' renders the same way, except the best round's, which stay full size;
- builds/ keeps its newest builds whole; an older build drops its page and geometry only when a kept scene (a
  checkpoint's or the working one) is the scene it was built from (the same canonical hash), so it can be built again;
  its audit and its thumbnail stay;
- review/ keeps its newest review whole; older ones keep previews of their renders, and drop their page and
  geometry on the same rule.

What never changes: every text and JSON file (scenes, answers, ledgers, packet.md and packet.json, timelines,
hashes), a packet still waiting for its critic, and the reference pictures the user supplied (`references/`).
Every replaced file is listed in `compacted.json` beside the run, with its size and its sha256, so the trajectory
of the run (every scene version, every answer and score, a preview of every render) stays whole.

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


def plan(folder, keep_builds=KEEP_BUILDS, keep_reviews=KEEP_REVIEWS):
    """What compacting a project or run folder would do: [(action, path, why)], action "preview" or "remove"."""
    folder = Path(folder).resolve()
    st = _read(folder / "state.json")
    is_run = bool(st and st.get("format") == "construct-rounds")
    recorded = {h.get("round") for h in (st.get("history") or [])} if is_run else set()
    best = st.get("best_round") if is_run else None
    waiting = None   # the packet a critic may still be judging: never touched
    if is_run and st.get("packet") and st.get("round") not in recorded:
        waiting = Path(st["packet"]).resolve()
    out = []
    packets = [p for p in (folder / "packets").iterdir() if p.is_dir()] if (folder / "packets").is_dir() else []
    for pk in sorted(packets):
        n = _round_of(pk)
        if n is None or n not in recorded or pk.resolve() == waiting:
            continue
        for png in _renders(pk / "step-1" / "renders") + _renders(pk / "step-2", PAIR):
            out.append(("preview", png, "round %d's packet (recorded)" % n))
    cps = [p for p in (folder / "checkpoints").iterdir() if p.is_dir()] if (folder / "checkpoints").is_dir() else []
    for cp in sorted(cps):
        n = _round_of(cp)
        if n is None or n not in recorded or n == best:
            continue
        named = (cp / "scene.json").read_text(encoding="utf-8", errors="replace") if (cp / "scene.json").is_file() else ""
        art = {p.name for p in cp.iterdir() if p.name in named}   # artwork the scene uses is an input, not a render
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


def _log(folder, entries):
    path = Path(folder) / LOG
    doc = _read(path) or {"format": "construct-compacted", "version": 1, "files": {}}
    doc.setdefault("files", {}).update(entries)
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
           "removed": sum(1 for a, _, _ in todo if a == "remove")}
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
                if action == "preview":
                    if previews.ready:
                        rep["after"] += int(size * ratio)
                    else:
                        rep["after"] += size
                        rep["skipped"] += 1
            rep["saved"] = rep["before"] - rep["after"]
            return rep
        entries, now = {}, time.strftime("%Y-%m-%dT%H:%M:%S")
        for action, p, why in todo:
            size, digest = p.stat().st_size, _sha(p)
            rel = p.relative_to(folder).as_posix()
            if action == "remove":
                _writable(p)
                p.unlink()
                entries[rel] = {"bytes": size, "sha256": digest, "removed": True, "why": why, "when": now}
                rep["before"] += size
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
            _log(folder, entries)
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
    """At `rounds record`: the recorded rounds' packets and the checkpoints that are not the best (builds and
    reviews are the host's: the CLI and the plugin's command compact them). Never raises; returns the report or None."""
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
        lines.append("%s: %d renders to previews, %d large files removed; %s -> %s, %s %s%s" % (
            r["folder"], r["previews"], r["removed"], mb(r["before"]), mb(r["after"]),
            "would save about" if dry_run else "saved", mb(r["saved"]),
            ("; %d left as they are (%s)" % (r["skipped"], "no ffmpeg or browser" if not r["how"] else "see the folder"))
            if r["skipped"] else ""))
    if len(reports) > 1:
        lines.append("in all: %s -> %s, %s %s" % (mb(total_before), mb(total_after),
                                                   "would save about" if dry_run else "saved",
                                                   mb(total_before - total_after)))
    if dry_run:
        lines.append("a dry run: nothing changed (the previews' size is estimated from a few made in a temporary "
                     "folder); run it again without --dry-run to compact")
    return "\n".join(lines)
