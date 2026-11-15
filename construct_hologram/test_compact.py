"""Compacting a long run's pictures: recorded packets and non-best checkpoints keep previews; a packet still being
judged, the best round, every text file and every reference stay as they are; a dry run changes nothing."""

import hashlib
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import compact, png as png_mod, scene as scene_mod

BIG = png_mod.encode(64, 40, lambda x, y: ((x * 7) % 256, (y * 11) % 256, 90))


class FakePreviews:
    """A preview maker that needs no ffmpeg or browser: a tiny file of the same base name."""
    how = "fake"
    ready = True

    def make(self, src, dst):
        Path(dst).write_bytes(b"\xff\xd8preview of " + Path(src).name.encode())

    def close(self):
        pass


def tree_hashes(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(root).rglob("*")) if p.is_file()}


def a_run(d):
    """A run of three rounds: 1 and 2 recorded (2 the best), round 3's packet still waiting for its critic; four builds
    and two reviews, the oldest build made from round 1's checkpoint scene."""
    d = Path(d)
    scenes = {}
    for n in (1, 2, 3):
        cp = d / "checkpoints" / ("round-%02d" % n)
        cp.mkdir(parents=True)
        scenes[n] = {"format": "construct-scene", "version": 2, "id": "s", "title": "A house %d" % n,
                     "assets": [{"id": "sign", "path": "hero-sign.png"}]}
        (cp / "scene.json").write_text(json.dumps(scenes[n]))
        (cp / "round.json").write_text('{"verdict": "good"}')
        for name in ("hero.png", "still-front.png", "view-street.png", "sheet-views.png", "hero-sign.png"):
            (cp / name).write_bytes(BIG)   # hero-sign.png is the scene's artwork: an input, not a render
        pk = d / "packets" / ("round-%02d" % n)
        (pk / "step-1" / "renders").mkdir(parents=True)
        (pk / "step-1" / "references").mkdir()
        (pk / "step-2").mkdir()
        (pk / "step-3").mkdir()
        for name in ("hero.png", "solid.png", "sheet-assembly.png"):
            (pk / "step-1" / "renders" / name).write_bytes(BIG)
        (pk / "step-1" / "renders" / "timeline.json").write_text('{"assembly": {}}')
        (pk / "step-1" / "references" / "photo.png").write_bytes(BIG)   # the user's: never touched
        (pk / "step-2" / "A-1a2b-hero.png").write_bytes(BIG)
        (pk / "step-2" / "B-1a2b-hero.png").write_bytes(BIG)
        (pk / "step-1" / "packet.json").write_text('{"renders": ["renders/hero.png"]}')
        (pk / "packet.md").write_text("# packet %d" % n)
        (pk / "step-3" / "ledger.json").write_text('{"items": []}')
        for f in pk.rglob("*"):   # sealed, as rounds seals a packet
            if f.is_file():
                os.chmod(f, stat.S_IREAD)
    (d / "state.json").write_text(json.dumps({
        "format": "construct-rounds", "version": 2, "round": 3, "best_round": 2, "status": "running", "step": "packet",
        "packet": str(d / "packets" / "round-03"), "history": [{"round": 1}, {"round": 2}],
        "active_seconds": 60, "critic_seconds": 30}))
    (d / "scene.json").write_text(json.dumps(scenes[3]))
    for i, made_from in enumerate((scenes[1], {"other": True}, scenes[2], scenes[3])):
        b = d / "builds" / ("20261115-0%d0000-abc%d" % (i, i))
        b.mkdir(parents=True)
        (b / "construct.html").write_text("<html>" + "x" * 5000)
        (b / "geometry.json").write_text(json.dumps({"scene_sha256": scene_mod.canonical_sha256(made_from)}))
        (b / "audit.json").write_text("{}")
        (b / "thumb.png").write_bytes(BIG)
    for i in range(2):
        r = d / "review" / ("20261115-1%d0000-def%d" % (i, i))
        (r / "review").mkdir(parents=True)
        (r / "review" / "hero.png").write_bytes(BIG)
        (r / "construct.html").write_text("<html>")
        (r / "geometry.json").write_text(json.dumps({"scene_sha256": "not a kept scene"}))
    return d


class Compact(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = a_run(self.tmp.name)

    def tearDown(self):
        for f in Path(self.tmp.name).rglob("*"):
            if f.is_file():
                os.chmod(f, stat.S_IREAD | stat.S_IWRITE)
        self.tmp.cleanup()

    def run_it(self, **kw):
        return compact.compact(self.d, previews=FakePreviews(), **kw)

    def test_a_dry_run_changes_nothing(self):
        before = tree_hashes(self.d)
        rep = self.run_it(dry_run=True)
        self.assertEqual(tree_hashes(self.d), before)
        self.assertTrue(rep["files"] and rep["before"] > 0 and rep["estimated"])
        out = compact.format_report([rep], dry_run=True)
        self.assertIn("would save about", out)
        self.assertIn("nothing changed", out)

    def test_what_changes_and_what_never_does(self):
        before = tree_hashes(self.d)
        rep = self.run_it()
        after = tree_hashes(self.d)
        # every text and JSON file is byte for byte the same
        for rel, h in before.items():
            if not rel.endswith(".png") and not rel.startswith(("builds/20261115-000000", "builds/20261115-020000")):
                self.assertEqual(after.get(rel), h, rel)
        # the round still being judged (packet and checkpoint), the best round's checkpoint, every reference, the
        # scene's artwork: untouched
        for rel, h in before.items():
            if rel.startswith(("packets/round-03/", "checkpoints/round-02/", "checkpoints/round-03/")) or "/references/" in rel \
                    or rel.endswith("hero-sign.png"):
                self.assertEqual(after.get(rel), h, rel)
        # recorded packets and the other checkpoints: previews of the same base name, the originals gone
        for rel in ("packets/round-01/step-1/renders/hero", "packets/round-02/step-2/A-1a2b-hero",
                    "checkpoints/round-01/view-street", "checkpoints/round-01/sheet-views"):
            self.assertNotIn(rel + ".png", after, rel)
            self.assertIn(rel + ".jpg", after, rel)
        # a sealed packet stays read-only
        self.assertFalse(os.access(self.d / "packets" / "round-01" / "step-1" / "renders" / "hero.jpg", os.W_OK))
        # builds: the newest three whole; the oldest, built from a kept scene, drops its page and geometry, keeps
        # its audit and thumbnail; reviews: the newest whole, the older keeps a preview and (not rebuildable) its page
        old = self.d / "builds" / "20261115-000000-abc0"
        self.assertFalse((old / "construct.html").exists() or (old / "geometry.json").exists())
        self.assertTrue((old / "audit.json").exists() and (old / "thumb.png").exists())
        for b in ("20261115-010000-abc1", "20261115-020000-abc2", "20261115-030000-abc3"):
            self.assertTrue((self.d / "builds" / b / "construct.html").exists(), b)
        self.assertTrue((self.d / "review" / "20261115-100000-def0" / "review" / "hero.jpg").exists())
        self.assertTrue((self.d / "review" / "20261115-100000-def0" / "construct.html").exists())
        self.assertTrue((self.d / "review" / "20261115-110000-def1" / "review" / "hero.png").exists())
        # the log keeps each original's size and hash: the trajectory stays whole
        log = json.loads((self.d / compact.LOG).read_text())["files"]
        entry = log["packets/round-01/step-1/renders/hero.png"]
        self.assertEqual(entry["sha256"], before["packets/round-01/step-1/renders/hero.png"])
        self.assertEqual(entry["preview"], "packets/round-01/step-1/renders/hero.jpg")
        self.assertTrue(log["builds/20261115-000000-abc0/construct.html"]["removed"])
        self.assertGreater(rep["saved"], 0)
        # done once: a second pass finds nothing
        self.assertEqual(self.run_it()["files"], 0)

    def test_record_keeps_builds_and_reviews_for_the_host(self):
        with mock.patch.object(compact, "Previews", lambda **k: FakePreviews()):
            rep = compact.after_record(self.d)
        self.assertTrue((self.d / "builds" / "20261115-000000-abc0" / "construct.html").exists())
        self.assertTrue((self.d / "review" / "20261115-100000-def0" / "review" / "hero.png").exists())
        self.assertTrue((self.d / "packets" / "round-01" / "step-1" / "renders" / "hero.jpg").exists())
        self.assertGreater(rep["saved"], 0)

    def test_no_converter_leaves_the_renders_and_says_so(self):
        class Nothing(FakePreviews):
            how, ready = None, False
        before = tree_hashes(self.d)
        rep = compact.compact(self.d, previews=Nothing(), keep_builds=-1, keep_reviews=-1)
        self.assertEqual(tree_hashes(self.d), before)
        self.assertEqual(rep["skipped"], rep["previews"])
        self.assertIn("no ffmpeg or browser", compact.format_report([rep]))

    def test_a_folder_of_projects(self):
        with tempfile.TemporaryDirectory() as t:
            a_run(Path(t, "one"))
            a_run(Path(t, "two"))
            Path(t, "not-a-project").mkdir()
            with mock.patch.object(compact, "Previews", lambda **k: FakePreviews()):
                reports = compact.compact_tree(t)
            self.assertEqual([Path(r["folder"]).name for r in reports], ["one", "two"])
            self.assertIn("in all:", compact.format_report(reports))
            for f in Path(t).rglob("*"):
                if f.is_file():
                    os.chmod(f, stat.S_IREAD | stat.S_IWRITE)
        with self.assertRaises(compact.CompactError):
            compact.compact_tree(Path(self.tmp.name, "nowhere"))

    @unittest.skipUnless(compact.Previews().ready and os.environ.get("HOLOGRAM_SKIP_CAPTURE") != "1",
                         "no ffmpeg or browser to make previews with")
    def test_a_real_preview_is_a_smaller_jpeg(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t, "hero.png")
            src.write_bytes(png_mod.encode(1280, 800, lambda x, y: ((x * 3) % 256, (y * 5) % 256, (x ^ y) % 256)))
            for use_ffmpeg in (True, False):   # ffmpeg when it is there; the browser otherwise
                p = compact.Previews(use_ffmpeg=use_ffmpeg)
                if not p.ready:
                    continue
                out = Path(t, "hero-%s.jpg" % p.how)
                try:
                    p.make(src, out)
                finally:
                    p.close()
                data = out.read_bytes()
                self.assertTrue(data.startswith(b"\xff\xd8"), p.how)
                self.assertLess(len(data), src.stat().st_size, p.how)


class RecordCompacts(unittest.TestCase):
    """`rounds record` compacts what it can, and --keep-renders (compact=False) leaves every render."""

    def test_a_superseded_best_keeps_a_preview_and_the_new_best_stays_whole(self):
        from . import rounds
        from .test_scene import _check_in, _round_answer, base
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            scene = d / "s.json"
            doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
            scene.write_text(json.dumps(doc))
            rounds.start(str(scene), "masterpiece", d)
            with mock.patch.object(compact, "Previews", lambda **k: FakePreviews()):
                _check_in(d, doc)
                (d / "checkpoints" / "round-01" / "hero.png").write_bytes(BIG)
                rounds.record(d, _round_answer(d, 1), scene)
                self.assertTrue((d / "checkpoints" / "round-01" / "hero.png").exists())   # round 1 is the best
                doc["parts"][0]["shape"]["size"] = [1, 0.8, 1]
                scene.write_text(json.dumps(doc))
                _check_in(d, doc, seed=0)
                (d / "checkpoints" / "round-02" / "hero.png").write_bytes(BIG)
                e = rounds.record(d, _round_answer(d, 2, win=True), scene)
                self.assertTrue(e["kept"])
                self.assertFalse((d / "checkpoints" / "round-01" / "hero.png").exists())
                self.assertTrue((d / "checkpoints" / "round-01" / "hero.jpg").exists())
                self.assertTrue((d / "checkpoints" / "round-02" / "hero.png").exists())   # the new best, whole
                self.assertTrue(e["compacted"]["saved_bytes"] > 0)
                doc["parts"][0]["shape"]["size"] = [1, 0.7, 1]
                scene.write_text(json.dumps(doc))
                _check_in(d, doc, seed=1)
                (d / "checkpoints" / "round-03" / "hero.png").write_bytes(BIG)
                rounds.record(d, _round_answer(d, 3, win=False), scene, compact=False)
                self.assertTrue((d / "checkpoints" / "round-03" / "hero.png").exists())   # --keep-renders


if __name__ == "__main__":
    unittest.main()
