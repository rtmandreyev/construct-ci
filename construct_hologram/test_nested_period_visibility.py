"""Findings 11/18, revised by finding 36: descendant selections survive plain/nested world flattening, and the
outermost world's period drives every descendant's own period (by id, kind or date), through plain worlds between.

Real Chrome colour/depth comparisons physically remove forbidden primitives; independent selected
boxes are the camera oracle. All fixtures and Chrome profiles live in repository .local/tmp.
"""

import copy
import json
import os
import struct
import unittest

from construct_hologram import render, world
from construct_hologram.test_period_framing import LocalScratch, boxes_of, fitted
from construct_hologram import test_period_visibility as visibility

fixture = visibility.fixture
without_absent = visibility.without_absent


THEN = {"back", "lost-front", "restored"}
NOW = {"back", "restored", "later"}


def historical_child(period):
    doc = fixture()
    doc["history"].update(default=period, default_hypothesis="alpha", hypotheses=[
        {"id": name, "label": name, "sources": ["photo"], "confidence": "low"}
        for name in ("alpha", "beta")])
    doc["parts"][1]["history"]["hypothesis"] = "alpha"
    doc["parts"][1]["shape"]["size"] = [12, 3, 7]
    alternate = copy.deepcopy(doc["parts"][1])
    alternate.update(id="beta-roof", at=[-90, 12, 0])
    alternate["history"]["hypothesis"] = "beta"
    doc["parts"].append(alternate)
    return doc


def world_doc(pid, placements, historical=False):
    doc = {"format": "construct-world", "version": 1, "id": pid, "title": pid,
           "placements": placements,
           "presentation": {"views": [{"id": "fit", "yaw": 31, "pitch": 20, "fit": "current-period"},
                                      {"id": "now", "yaw": 31, "pitch": 20, "fit": "current-period"}]}}
    if historical:
        doc["history"] = {"periods": fixture()["history"]["periods"], "default": "now"}
    return doc


class WorldFixtures(LocalScratch):
    def write_doc(self, name, doc):
        path = self.d / name
        path.write_text(json.dumps(doc))
        return path

    def fixtures(self, nested):
        self.write_doc("now.json", historical_child("now"))
        self.write_doc("then.json", historical_child("then"))
        if not nested:
            doc = world_doc("plain", [{"id": "ruin", "construct": "now.json"}])
            expected = {"default": {"ruin/" + pid for pid in NOW}}
            ghosts = {"ruin/lost-front"}
        else:
            # The outer world's period reaches every descendant, whatever each child's own default (finding 36).
            inner = world_doc("inner", [
                {"id": "old", "construct": "then.json", "at": [-10, 0, 0]},
                {"id": "new", "construct": "now.json", "at": [10, 0, 0]},
                {"id": "absent", "construct": "then.json", "at": [200, 0, 0], "periods": ["then"]}], True)
            self.write_doc("inner.json", inner)
            # A plain intermediate world must carry the inner constraints, not erase them.
            middle = world_doc("middle", [{"id": "district", "construct": "inner.json", "at": [7, 0, 0]}])
            self.write_doc("middle.json", middle)
            doc = world_doc("outer", [
                {"id": "campus", "construct": "middle.json"},
                {"id": "vanished", "construct": "middle.json", "at": [500, 0, 0], "periods": ["then"]}], True)
            now = {"campus/district/%s/%s" % (c, pid) for c in ("old", "new") for pid in NOW}
            then = {"campus/district/%s/%s" % (c, pid) for c in ("old", "new", "absent") for pid in THEN}
            expected = {"default": now, "now": now, "then": then}
            ghosts = {"campus/district/old/lost-front", "campus/district/new/lost-front"}
        path = self.write_doc("world.json", doc)
        g = world.compile_world(doc, str(self.d))
        solid = world.compile_world(doc, str(self.d), solid=True)
        return path, g, render.solid_payload(None, g, solid=solid), expected, ghosts


class WorldSelection(WorldFixtures):
    def test_compiler_preserves_locked_leaf_and_inner_placement_selections_and_schema(self):
        for nested in (False, True):
            with self.subTest(nested=nested):
                _, g, _, expected, ghosts = self.fixtures(nested)
                actual = {p["id"] for p in g["parts"] if p.get("world_state", {}).get("present")
                          and p["placement"] != "vanished"}
                self.assertEqual(actual, expected["default"])
                allowed_ghosts = {p["id"] for p in g["parts"] if p["world_state"]["ghost"]
                                  and not p["world_state"]["present"] and p["placement"] != "vanished"}
                self.assertEqual(allowed_ghosts, ghosts)
                html, _ = render.build_html(g)
                self.assertIn("P.periodPresent", html)
        schema = json.loads((self.d.parents[2] / "construct_hologram" / "geometry.schema.json").read_text())
        prop = schema["properties"]["parts"]["items"]["properties"]["world_state"]
        self.assertEqual(set(prop["required"]), {"present", "ghost"})
        self.assertIn("periods", prop["properties"])

    def test_plain_and_nested_glb_obj_agree_with_independently_selected_geometry(self):
        for nested in (False, True):
            src, _, _, expected, _ = self.fixtures(nested)
            for period in (("now", "then") if nested else (None,)):
                shown = expected[period or "default"]
                keep = shown | ({pid.replace("campus/", "vanished/", 1) for pid in shown} if period == "then" else set())
                for fmt in ("glb", "obj"):
                    with self.subTest(nested=nested, period=period, fmt=fmt):
                        out = self.d / ("selected." + fmt)
                        world.export(src, out, wire="none", period=period)
                        if fmt == "glb":
                            raw = out.read_bytes()
                            gltf = json.loads(raw[20:20 + struct.unpack("<I", raw[12:16])[0]])
                            actual = {n["extras"]["construct"]["id"] for n in gltf["nodes"]
                                      if "mesh" in n and "id" in n.get("extras", {}).get("construct", {})}
                        else:
                            actual = {line[2:] for line in out.read_text().splitlines() if line.startswith("o ")}
                        self.assertEqual(actual, keep)


@unittest.skipUnless(render.find_browser() and os.environ.get("HOLOGRAM_SKIP_CAPTURE") != "1",
                     "needs a Chromium-family browser")
class WorldBrowser(WorldFixtures):
    page = visibility.PeriodBrowser.page
    open = visibility.PeriodBrowser.open
    pixels = visibility.PeriodBrowser.pixels
    compare = visibility.PeriodBrowser.compare

    def setUp(self):
        super().setUp()
        self.browser = render.Browser(640, 400)
        self.addCleanup(self.browser.close)

    def assert_camera(self, g, keep):
        expected = fitted(boxes_of(g, keep))
        actual = self.browser.evaluate("HOLO.renderAt(10); HOLO.camera()")
        for key in ("dist", "yaw", "pitch"):
            self.assertAlmostEqual(actual[key], expected[key], places=6, msg=key)
        for a, b in zip(actual["target"], expected["target"]):
            self.assertAlmostEqual(a, b, places=6)
        selected = self.browser.evaluate("HOLOGRAM_GEOMETRY.parts.filter(p => HOLO.hologram.periodPresent(p)).map(p => p.id)")
        self.assertEqual(set(selected), keep)

    def test_plain_world_historical_descendants_hide_colour_depth_footprints_and_fit_in_chrome(self):
        _, g, payload, keep, _ = self.fixtures(False)
        keep = keep["default"]
        page = self.compare(g, payload, keep, "now")
        for mode in ("light", "solid", "provenance"):
            self.open(page, extra="&view=fit&hypothesis=beta&mode=" + mode)
            self.assertEqual(self.browser.evaluate("HOLO.history.periods()"), [])
            self.assertFalse(self.browser.evaluate("HOLO.history.hypothesis('beta')"))
            self.assert_camera(g, keep)
            self.assertTrue(self.browser.evaluate("[...document.querySelectorAll('.history button')].some(b => b.textContent === 'GHOSTS')"))
            self.browser.evaluate("HOLO.history.ghosts(true)")
            self.assert_camera(g, keep)
            self.browser.evaluate("HOLO.history.ghosts(false)")
            self.assertTrue(self.browser.evaluate("HOLO.history.fit()"))
            self.assert_camera(g, keep)

    def test_plain_outer_world_activates_history_for_deep_descendants_in_actual_build(self):
        _, _, _, inner_keep, _ = self.fixtures(True)
        wrapper = world_doc("plain-wrapper", [{"id": "wrapped", "construct": "world.json"}])
        src = self.write_doc("wrapper.json", wrapper)
        out = self.d / "built"
        g, _, _ = world.build(src, out)
        keep = {"wrapped/" + pid for pid in inner_keep["default"]}
        for mode in ("light", "solid", "provenance"):
            self.open(out / "construct.html", extra="&view=fit&mode=" + mode)
            self.assertEqual(self.browser.evaluate("HOLO.history.periods()"), [])
            self.assert_camera(g, keep)
            self.assertFalse(self.browser.evaluate("HOLO.history.period('then')"))
        exported = self.d / "wrapper.obj"
        world.export(src, exported, wire="none")
        objects = {line[2:] for line in exported.read_text().splitlines() if line.startswith("o ")}
        self.assertEqual(objects, keep)

    def test_nested_worlds_match_selected_pixels_depth_footprints_and_follow_the_outer_period(self):
        _, g, payload, keep, _ = self.fixtures(True)
        def seen(period):
            return keep[period] | ({pid.replace("campus/", "vanished/", 1) for pid in keep[period]}
                                   if period == "then" else set())
        for period in ("now", "then"):
            expected = seen(period)
            page = self.compare(g, payload, expected, period)
            for mode in ("light", "solid", "provenance"):
                with self.subTest(period=period, mode=mode):
                    self.open(page, period, "&view=fit&mode=" + mode + "&ghosts=1&hypothesis=beta")
                    self.assert_camera(g, expected)
                    self.browser.evaluate("HOLO.history.ghosts(false)")
                    self.assertTrue(self.browser.evaluate("HOLO.history.fit()"))
                    self.assert_camera(g, expected)
            other = "then" if period == "now" else "now"
            self.browser.evaluate("HOLO.history.period(%s); HOLO.hologram.hst.dur = 0; HOLO.history.fit()" % json.dumps(other))
            self.assert_camera(g, seen(other))
            self.assertEqual(self.browser.evaluate("HOLO.hologram.gl.getError()"), 0)

    def test_nested_ghosts_and_picking_never_resurrect_absent_ancestors_or_other_hypotheses(self):
        for nested in (False, True):
            _, g, payload, keep, ghosts = self.fixtures(nested)
            full = self.page("ghost-full", g, payload)
            keep = keep["default"]
            trimmed = self.page("ghost-trimmed", *without_absent(g, payload, keep | ghosts))
            self.open(trimmed, extra="&ghosts=1")
            expected = {(mode, solid): self.pixels(mode, solid) for mode in ("light", "provenance")
                        for solid in (False, True)}
            self.open(full, extra="&ghosts=1")
            for (mode, solid), pixels in expected.items():
                with self.subTest(nested=nested, mode=mode, solid=solid):
                    self.assertEqual(self.pixels(mode, solid), pixels)
            before = self.pixels("light")
            self.browser.evaluate("HOLO.history.ghosts(false)")
            self.assertNotEqual(self.pixels("light"), before)
            # Feed a ray through every part in isolation: forbidden parts must never be picked,
            # even with an explicit caller filter. This exercises pickPart, not just its predicate.
            def picked():
                return self.browser.evaluate("""(() => {
                  const h = HOLO.hologram, old = h.rayAt;
                  try { return HOLOGRAM_GEOMETRY.parts.filter((p, i) => {
                    const b = p.instances[0];
                    h.rayAt = () => ({o: [(b.min[0]+b.max[0])/2, (b.min[1]+b.max[1])/2, b.max[2]+1], d: [0,0,-1]});
                    return !!h.pickPart(0, 0, 640, 400, pi => pi === i);
                  }).map(p => p.id); } finally { h.rayAt = old; }
                })()""")
            self.assertEqual(set(picked()), keep)
            self.browser.evaluate("HOLO.history.ghosts(true)")
            self.assertEqual(set(picked()), keep | ghosts)


if __name__ == "__main__":
    unittest.main()
