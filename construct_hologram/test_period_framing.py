"""Finding 18: opt-in period framing, exercised in the real WebGL viewer via render.Browser.

The oracle fits independently selected compiled boxes, not the viewer's selection helper.
No third-party browser/test packages are needed; render.stills is the existing capture facility.
"""

import contextlib
import copy
import itertools
import json
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from construct_hologram import render, scene, world

REPO = Path(__file__).resolve().parent.parent


def fixture():
    def box(pid, at, size, state, hyp=None):
        h = {"state": state, "sources": ["photo"]}
        if state != "surviving":
            h["band_m"] = 0.1
        if hyp:
            h["hypothesis"] = hyp
        return {"id": pid, "role": "mass", "certainty": "inferred", "stage": 0,
                "shape": {"type": "box", "size": size}, "at": at, "history": h}
    return {"format": "construct-scene", "version": 2, "id": "frame-probe", "title": "Framing probe",
            "units": "m", "seed": 1,
            "subject": {"category": "architecture", "accuracy": "approximate", "synthetic": False},
            "facts": [], "sources": [{"id": "photo", "kind": "reference_image", "title": "Test photograph",
                                        "rights": "permitted"}],
            "history": {"default": "then", "periods": [
                {"id": "then", "label": "Then", "date": "1900", "kind": "then"},
                {"id": "now", "label": "Today", "kind": "now"}],
                "hypotheses": [{"id": name, "label": name, "sources": ["photo"], "confidence": "low"}
                               for name in ("alpha", "beta")], "default_hypothesis": "alpha"},
            "parts": [box("standing", [10, 1, -2], [4, 2, 2], "surviving"),
                      box("lost", [80, 10, 0], [20, 20, 20], "lost"),
                      box("alpha-roof", [12, 4, 0], [2, 4, 2], "lost", "alpha"),
                      box("beta-roof", [-90, 15, 0], [30, 30, 30], "lost", "beta")],
            "presentation": {"framing": {"yaw": 31, "pitch": 20},
                             "atmosphere": {"haze": 0, "grid": False, "motes": 0,
                                            "scanlines": False, "vignette": False},
                             "views": [{"id": "now", "yaw": 31, "pitch": 20, "fit": "current-period"},
                                       {"id": "then-fit", "yaw": 31, "pitch": 20, "fit": "current-period"},
                                       {"id": "old-target", "yaw": 31, "pitch": 20, "target": "lost"},
                                       {"id": "present-target", "yaw": 31, "pitch": 20,
                                        "target": "standing", "fit": "current-period"}]},
            "animation": {"assembly": {"style": "build", "seconds": 1},
                          "idle": {"life": "off", "events": []}, "camera": {"drift": 0, "breathe": 0}}}


def world_fixture():
    return {"format": "construct-world", "version": 1, "id": "frame-world", "title": "Framing world",
            "history": {"periods": fixture()["history"]["periods"], "default": "then"},
            "placements": [{"id": "standing", "construct": "child.json", "at": [-8, 0, 0], "yaw": 27},
                           {"id": "vanished", "construct": "child.json", "at": [300, 0, 0], "periods": ["then"]}],
            "presentation": {"views": [{"id": "now", "yaw": 31, "pitch": 20, "fit": "current-period"},
                                       {"id": "then-fit", "yaw": 31, "pitch": 20, "fit": "current-period"},
                                       {"id": "child-fit", "target": "standing", "yaw": 31, "pitch": 20,
                                        "fit": "current-period"},
                                       {"id": "saved", "target": [2, 3, 4], "distance_m": 7,
                                        "yaw": 11, "pitch": 9}]}}


def boxes_of(g, ids):
    return [(b["min"], b["max"]) for p in g["parts"] if p["id"] in ids for b in p["instances"]]


def fitted(boxes, yaw=31, pitch=20, aspect=1.6):
    """Independent Python perspective-fit oracle, including the viewer's documented 14% margin."""
    lo = [min(a[k] for a, b in boxes) for k in range(3)]
    hi = [max(b[k] for a, b in boxes) for k in range(3)]
    target = [(a + b) / 2 for a, b in zip(lo, hi)]
    y, p = math.radians(yaw), math.radians(pitch)
    back = [math.sin(y) * math.cos(p), math.sin(p), math.cos(y) * math.cos(p)]
    right = [math.cos(y), 0, -math.sin(y)]
    up = [-math.sin(y) * math.sin(p), math.cos(p), -math.cos(y) * math.sin(p)]
    tan_v = math.tan(math.radians(17))
    dist = 0.001
    for a, b in boxes:
        for bits in itertools.product((0, 1), repeat=3):
            d = [(b[k] if bits[k] else a[k]) - target[k] for k in range(3)]
            x, yy, z = [sum(v * t for v, t in zip(d, axis)) for axis in (right, up, back)]
            dist = max(dist, z + abs(x) / (tan_v * aspect * 0.86), z + abs(yy) / (tan_v * 0.86))
    return {"target": target, "dist": dist, "yaw": yaw, "pitch": pitch}


class CompilerFraming(unittest.TestCase):
    def test_scene_accepts_and_preserves_explicit_fit_and_existing_targets(self):
        doc = fixture()
        self.assertEqual(scene.validate(doc), [])
        g = scene.compile_scene(doc)
        self.assertEqual(g["presentation"]["views"], doc["presentation"]["views"])
        self.assertEqual(g["presentation"]["framing"]["fit"], 1)

    def test_scene_rejects_invalid_fit_values_at_the_field(self):
        for bad in (None, True, 1, "visible", "now", [], {}):
            with self.subTest(fit=bad):
                doc = fixture()
                doc["presentation"]["views"][0]["fit"] = bad
                errors = scene.validate(doc)
                self.assertTrue(any("views[0].fit" in str(e) for e in errors), errors)
                with self.assertRaises(scene.SceneError):
                    scene.compile_scene(doc)

    def test_world_accepts_fit_and_rejects_invalid_values_and_saved_camera_conflict(self):
        doc = world_fixture()
        self.assertEqual(world.validate(doc), [])
        for bad in (None, True, 1, "all", [], {}):
            changed = copy.deepcopy(doc)
            changed["presentation"]["views"][0]["fit"] = bad
            self.assertTrue(any("views[0].fit" in str(e) for e in world.validate(changed)))
        for saved in ({"target": [0, 0, 0], "distance_m": 4}, {"distance_m": 4}):
            changed = copy.deepcopy(doc)
            changed["presentation"]["views"][0].update(saved)
            self.assertTrue(any("saved camera" in str(e) for e in world.validate(changed)))

    def test_geometry_schema_exposes_the_option(self):
        schema = json.loads((REPO / "construct_hologram" / "geometry.schema.json").read_text())
        prop = schema["properties"]["presentation"]["properties"]["views"]["items"]["properties"]["fit"]
        self.assertEqual(prop["enum"], ["current-period"])


class LocalScratch(unittest.TestCase):
    def setUp(self):
        scratch = REPO / ".local" / "tmp"
        scratch.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(prefix="period-framing-", dir=scratch)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        patches = contextlib.ExitStack()
        self.addCleanup(patches.close)
        patches.enter_context(mock.patch.object(tempfile, "tempdir", str(self.d)))
        patches.enter_context(mock.patch.dict(os.environ, {"TMPDIR": str(self.d), "TMP": str(self.d), "TEMP": str(self.d)}))


@unittest.skipUnless(render.find_browser() and os.environ.get("HOLOGRAM_SKIP_CAPTURE") != "1",
                     "needs a Chromium-family browser (HOLOGRAM_SKIP_CAPTURE=1 skips)")
class BrowserFraming(LocalScratch):
    def setUp(self):
        super().setUp()
        self.browser = render.Browser(640, 400)
        self.addCleanup(self.browser.close)

    def page(self, g, solid=None):
        path = self.d / "construct.html"
        html, _ = render.build_html(g, solid=solid)
        path.write_text(html)
        return path

    def open(self, path, query="view=now"):
        self.browser.open(path.as_uri() + "?ui=0&capture=1&motion=reduced&camera=still&" + query)
        self.assertTrue(self.browser.evaluate("!!HOLO.history"))

    def camera(self):
        return self.browser.evaluate("HOLO.renderAt(10); HOLO.camera()")

    def assertCamera(self, actual, expected):
        for key in ("yaw", "pitch", "dist"):
            self.assertAlmostEqual(actual[key], expected[key], places=6, msg=key)
        for a, b in zip(actual["target"], expected["target"]):
            self.assertAlmostEqual(a, b, places=6)

    def assertContained(self, boxes):
        corners = [[b[k] if bits[k] else a[k] for k in range(3)]
                   for a, b in boxes for bits in itertools.product((0, 1), repeat=3)]
        projected = self.browser.evaluate("%s.map(p => HOLO.project(p))" % json.dumps(corners))
        self.assertTrue(all(p is not None and 0 <= p[0] <= 640 and 0 <= p[1] <= 400 for p in projected), projected)
        # It must actually fill the picture, not merely be contained somewhere in a distant whole-scene view.
        self.assertGreater(max(p[1] for p in projected) - min(p[1] for p in projected), 100)

    def test_declared_period_view_fits_survivors_on_load_in_all_render_modes(self):
        doc = fixture()
        g = scene.compile_scene(doc)
        path = self.page(g, render.solid_payload(doc, g))
        boxes = boxes_of(g, {"standing"})
        for mode in ("light", "provenance", "solid"):
            with self.subTest(mode=mode):
                self.open(path, "view=now&mode=" + mode)
                self.assertEqual(self.browser.evaluate("HOLO.history.state().period"), "now")
                self.assertCamera(self.camera(), fitted(boxes))
                self.assertContained(boxes)
                self.browser.evaluate("HOLO.history.ghosts(true)")
                self.assertCamera(self.camera(), fitted(boxes))
                self.assertEqual(self.browser.evaluate("HOLO.hologram.gl.getError()"), 0)
        still = self.d / "survivors.png"
        self.browser.shot(still)
        self.assertGreater(still.stat().st_size, 1000)

    def test_live_fit_preserves_direction_excludes_ghosts_and_period_changes_do_not_refit(self):
        g = scene.compile_scene(fixture())
        self.open(self.page(g), "view=old-target&period=now&ghosts=1")
        old = self.camera()
        self.assertCamera(old, fitted(boxes_of(g, {"lost"})))
        self.browser.evaluate("HOLO.hologram.userCamera = {...HOLO.hologram.lastCamera, yaw: 67, pitch: 33}")
        self.assertTrue(self.browser.evaluate("HOLO.action('fit-current-period')"))
        now = self.camera()
        self.assertCamera(now, fitted(boxes_of(g, {"standing"}), yaw=67, pitch=33))
        self.browser.evaluate("HOLO.history.period('then')")
        self.assertCamera(self.camera(), now)
        self.assertTrue(self.browser.evaluate("HOLO.history.fit()"))
        self.assertCamera(self.camera(), fitted(boxes_of(g, {"standing", "lost", "alpha-roof"}), yaw=67, pitch=33))
        self.browser.evaluate("HOLO.history.period('now'); HOLO.history.ghosts(false)")
        self.assertTrue(self.browser.evaluate("[...document.querySelectorAll('.history button')].some(b => b.textContent === 'FIT PERIOD' && (b.click(), true))"))
        self.assertCamera(self.camera(), now)

    def test_hypotheses_change_fit_only_when_explicitly_requested(self):
        g = scene.compile_scene(fixture())
        self.open(self.page(g), "view=then-fit")
        first = self.camera()
        self.assertCamera(first, fitted(boxes_of(g, {"standing", "lost", "alpha-roof"})))
        self.browser.evaluate("HOLO.history.hypothesis('beta')")
        self.assertCamera(self.camera(), first)
        # Selecting the fit view again is an explicit fit, even when its id hasn't changed.
        self.assertTrue(self.browser.evaluate("HOLO.view('then-fit')"))
        second = self.camera()
        self.assertCamera(second, fitted(boxes_of(g, {"standing", "lost", "beta-roof"})))
        self.assertNotEqual(first["target"], second["target"])
        self.browser.evaluate("HOLO.history.period('now')")
        self.assertCamera(self.camera(), second)
        self.assertTrue(self.browser.evaluate("HOLO.history.fit()"))
        self.assertCamera(self.camera(), fitted(boxes_of(g, {"standing"})))

    def test_legacy_targets_and_plain_period_switches_keep_their_camera(self):
        g = scene.compile_scene(fixture())
        self.open(self.page(g), "view=old-target")
        before = self.camera()
        self.assertCamera(before, fitted(boxes_of(g, {"lost"})))
        self.browser.evaluate("HOLO.history.period('now')")
        self.assertCamera(self.camera(), before)
        self.browser.evaluate("HOLO.view('present-target')")
        self.assertCamera(self.camera(), fitted(boxes_of(g, {"standing"})))

    def test_url_period_and_hypothesis_override_the_view_name(self):
        g = scene.compile_scene(fixture())
        self.open(self.page(g), "view=now&period=then&hypothesis=beta&ghosts=1")
        self.assertCamera(self.camera(), fitted(boxes_of(g, {"standing", "lost", "beta-roof"})))

    def test_a_tour_using_a_fit_view_does_not_reframe_on_a_period_switch(self):
        doc = fixture()
        doc["animation"]["camera"]["tour"] = [{"view": "then-fit", "at": 0, "fly": 1}]
        g = scene.compile_scene(doc)
        self.open(self.page(g), "view=hero&period=then")
        # Exercise the tour, not reduced-motion's fixed view camera.
        before = self.browser.evaluate("HOLO.hologram.opt.freezeCamera = false; HOLO.renderAt(10, {reduced: false}); HOLO.camera()")
        self.assertCamera(before, fitted(boxes_of(g, {"standing", "lost", "alpha-roof"})))
        self.browser.evaluate("HOLO.history.period('now')")
        self.assertCamera(self.camera(), before)

    def test_an_absent_explicit_target_does_not_fall_back_to_the_whole_scene(self):
        doc = fixture()
        doc["presentation"]["views"].append({"id": "lost-only", "target": "lost", "yaw": 31,
                                                 "pitch": 20, "fit": "current-period"})
        g = scene.compile_scene(doc)
        self.open(self.page(g), "view=present-target&period=now")
        before = self.camera()
        self.browser.evaluate("HOLO.view('lost-only')")
        self.assertCamera(self.camera(), before)
        self.assertEqual(self.browser.evaluate("HOLO.hologram.framingBoxes('lost', true, true).length"), 0)

    def test_world_placement_periods_drive_the_childs_period_whatever_its_default(self):
        # the world's period drives each child's own (finding 36): its default no longer decides what a world shows
        for child_period in ("now", "then"):
            with self.subTest(child_period=child_period):
                child = fixture()
                child["history"]["default"] = child_period
                (self.d / "child.json").write_text(json.dumps(child))
                wd = world_fixture()
                g = world.compile_world(wd, str(self.d))
                self.assertEqual(g["presentation"]["views"][0]["fit"], "current-period")
                now_keep = {"standing/standing"}
                then_ids = {"standing", "lost", "alpha-roof"}
                then_keep = {"standing/" + pid for pid in then_ids}
                boxes = boxes_of(g, now_keep)
                self.open(self.page(g), "view=now&ghosts=1")
                self.assertCamera(self.camera(), fitted(boxes))
                self.assertContained(boxes)
                self.browser.evaluate("HOLO.history.period('then')")
                self.assertCamera(self.camera(), fitted(boxes))   # a period switch keeps the camera
                self.assertTrue(self.browser.evaluate("HOLO.history.fit()"))
                both = then_keep | {"vanished/" + pid for pid in then_ids}
                self.assertCamera(self.camera(), fitted(boxes_of(g, both)))
                self.browser.evaluate("HOLO.view('child-fit')")
                self.assertCamera(self.camera(), fitted(boxes_of(g, then_keep)))
                # Existing saved world cameras still mean exactly their saved coordinates and metres.
                self.browser.evaluate("HOLO.view('saved')")
                self.assertCamera(self.camera(), {"target": [2, 3, 4], "dist": 7, "yaw": 11, "pitch": 9})

    def test_empty_period_has_finite_fallback_and_live_fit_is_a_noop(self):
        doc = fixture()
        doc["parts"][0]["history"] = {"state": "lost", "band_m": 0.1}
        g = scene.compile_scene(doc)
        self.open(self.page(g), "view=now&ghosts=1")
        before = self.camera()
        self.assertTrue(math.isfinite(before["dist"]))
        self.assertEqual(before["target"], [0, 0, 0])
        self.assertFalse(self.browser.evaluate("HOLO.history.fit()"))
        self.assertFalse(self.browser.evaluate("HOLO.action('fit-current-period')"))
        self.assertCamera(self.camera(), before)

    def test_existing_stills_facility_captures_a_declared_current_period_view(self):
        path = self.page(scene.compile_scene(fixture()))
        written = render.stills(path, self.d / "stills", ["now"], width=640, height=400)
        self.assertEqual([Path(p).name for p in written], ["still-now.png"])
        self.assertGreater(Path(written[0]).stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
