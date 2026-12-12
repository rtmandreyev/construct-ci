"""Finding 11: an absent part contributes neither colour nor depth, including in worlds.

Browser regressions compare the real WebGL output with identical geometry whose absent primitives
have been physically removed. Bounds, camera, styles and packed solid vertices stay identical.
"""

import base64
import contextlib
import copy
import io
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from construct_hologram import history, render, scene, studio, world
from construct_hologram.__main__ import build_parser

REPO = Path(__file__).resolve().parent.parent
SCRATCH = REPO / ".local" / "period-visibility-tests"


def fixture():
    def box(pid, at, size, state, stage):
        return {"id": pid, "role": "mass", "shape": {"type": "box", "size": size}, "at": at,
                "certainty": "inferred", "stage": stage,
                "look": {"fill": "dark", "line": "solid"},
                "history": {"state": state, "sources": ["photo"],
                            **({"band_m": 0.05} if state != "surviving" else {})}}
    return {"format": "construct-scene", "version": 2, "id": "period-probe", "title": "Period probe",
            "units": "m", "seed": 3,
            "subject": {"category": "architecture", "accuracy": "approximate", "synthetic": False},
            "facts": [], "sources": [{"id": "photo", "kind": "reference_image", "title": "Test photograph",
                                        "rights": "permitted"}],
            "history": {"default": "then", "periods": [
                {"id": "then", "label": "Then", "date": "1900", "kind": "then"},
                {"id": "now", "label": "Today", "kind": "now"}]},
            "parts": [box("back", [0, 1.5, -1], [6, 3, 0.3], "surviving", 0),
                      box("lost-front", [0, 1.5, 1], [2, 3, 0.3], "lost", 1),
                      box("restored", [2, 0.5, 1], [1, 1, 1], "restored", 1),
                      box("later", [-2, 0.5, 1], [1, 1, 1], "later", 1)],
            "labels": [{"id": "lost-label", "part": "lost-front", "face": "front", "text": "LOST"}],
            "presentation": {"atmosphere": {"haze": 0, "grid": False, "motes": 0,
                                             "scanlines": False, "vignette": False},
                             "views": [{"id": "now", "yaw": 0, "pitch": 12}]},
            "animation": {"assembly": {"style": "build", "seconds": 1},
                          "idle": {"life": "off", "events": []}, "camera": {"drift": 0, "breathe": 0}}}


def kept_parts(doc, period):
    return {p["id"] for p in doc["parts"] if history.in_state(doc, p, period, None)}


def without_absent(g, payload, keep):
    """Remove draw primitives, not history metadata or framing; packed vertices retain their quantisation."""
    g = copy.deepcopy(g)
    payload = copy.deepcopy(payload)
    keep_indices = {i for i, p in enumerate(g["parts"]) if p["id"] in keep}
    def belongs(si):
        return int(g["styles"][int(si)][6]) in keep_indices
    for key, stride, style_at in (("lines", 9, 6), ("fills", 15, 3), ("points", 7, 4)):
        data = g[key]
        g[key] = [x for i in range(0, len(data), stride) if belongs(data[i + style_at])
                  for x in data[i:i + stride]]
    for key in ("labels", "artwork"):
        g[key] = [a for a in g[key] if a["part"] in keep]
    if payload:
        sty = struct.unpack("<%dH" % payload["vertices"], base64.b64decode(payload["sty"]))
        kind = "I" if payload["wide"] else "H"
        count = payload["opaque"] + payload["clear"]
        idx = struct.unpack("<%d%s" % (count, kind), base64.b64decode(payload["idx"]))
        opaque, clear = [], []
        for i in range(0, count, 3):
            if belongs(sty[idx[i]]):
                (opaque if i < payload["opaque"] else clear).extend(idx[i:i + 3])
        payload["opaque"], payload["clear"] = len(opaque), len(clear)
        payload["idx"] = base64.b64encode(struct.pack("<%d%s" % (len(opaque + clear), kind),
                                                     *(opaque + clear))).decode()
    return g, payload


class LocalScratch(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        # Browser profiles and subprocess temporary files must also stay inside the repository.
        patches = contextlib.ExitStack()
        self.addCleanup(patches.close)
        patches.enter_context(mock.patch.object(tempfile, "tempdir", str(self.d)))
        patches.enter_context(mock.patch.dict(os.environ, {"TMPDIR": str(self.d), "TMP": str(self.d), "TEMP": str(self.d)}))


class PeriodExports(LocalScratch):
    def test_glb_and_obj_contain_exactly_selected_period_parts(self):
        doc = fixture()
        self.assertEqual(scene.validate(doc), [])
        src = self.d / "scene.json"
        src.write_text(json.dumps(doc))
        for period in ("then", "now"):
            expected = kept_parts(doc, period)
            for fmt in ("glb", "obj"):
                with self.subTest(period=period, format=fmt):
                    out = self.d / (period + "." + fmt)
                    args = build_parser().parse_args(["export", str(src), "--period", period,
                                                       "--wire", "none", "--out", str(out)])
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(studio.run(args), 0)
                    if fmt == "glb":
                        raw = out.read_bytes()
                        gltf = json.loads(raw[20:20 + struct.unpack("<I", raw[12:16])[0]])
                        actual = {n["extras"]["construct"]["id"] for n in gltf["nodes"]
                                  if "mesh" in n and "id" in n.get("extras", {}).get("construct", {})}
                        root = next(n for n in gltf["nodes"] if "history" in n.get("extras", {}).get("construct", {}))
                        self.assertEqual(root["extras"]["construct"]["history"]["period"], period)
                    else:
                        actual = {line[2:] for line in out.read_text().splitlines() if line.startswith("o ")}
                    self.assertEqual(actual, expected)

    def test_world_export_filters_period_placements_and_child_default(self):
        # World periods select placements; children retain their own default periods, as in the viewer.
        doc = fixture()
        doc["history"]["default"] = "now"
        doc["animation"]["assembly"]["order"] = "build"
        (self.d / "child.json").write_text(json.dumps(doc))
        wd = {"format": "construct-world", "version": 1, "id": "export-world", "title": "Export world",
              "history": copy.deepcopy(doc["history"]),
              "placements": [{"id": "standing", "construct": "child.json", "at": [-5, 0, 0]},
                             {"id": "vanished", "construct": "child.json", "at": [5, 0, 0], "periods": ["then"]}]}
        src, out = self.d / "world.json", self.d / "world.obj"
        src.write_text(json.dumps(wd))
        args = build_parser().parse_args(["export", str(src), "--period", "now", "--wire", "none", "--out", str(out)])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(studio.run(args), 0)
        actual = {line[2:] for line in out.read_text().splitlines() if line.startswith("o ")}
        self.assertEqual(actual, {"standing/" + pid for pid in kept_parts(doc, "now")})


@unittest.skipUnless(render.find_browser() and os.environ.get("HOLOGRAM_SKIP_CAPTURE") != "1",
                     "needs a Chromium-family browser (HOLOGRAM_SKIP_CAPTURE=1 skips)")
class PeriodBrowser(LocalScratch):
    def setUp(self):
        super().setUp()
        self.browser = render.Browser(400, 300)
        self.addCleanup(self.browser.close)

    def page(self, name, g, payload):
        path = self.d / (name + ".html")
        html, _ = render.build_html(g, solid=payload)
        path.write_text(html)
        return path

    def open(self, path, period="now", extra=""):
        self.browser.open(path.as_uri() + "?ui=0&capture=1&motion=reduced&period=" + period + extra)
        self.assertTrue(self.browser.evaluate("!!HOLO.history"))

    def pixels(self, mode, solid=False, depth=False, build=2):
        return self.browser.evaluate("""(() => {
          HOLO.renderAt(10, {mode: %s, solid: %s, build: %s, reduced: true, text: true});
          const h = HOLO.hologram, gl = h.gl;
          if (%s) {
            if (!window.depthProbe) {
              const shader = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src);
                gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s)); return s; };
              const p = gl.createProgram();
              gl.attachShader(p, shader(gl.VERTEX_SHADER, `#version 300 es
                void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
                  gl_Position = vec4(p * 2.0 - 1.0, 0.99998, 1.0); }`));
              gl.attachShader(p, shader(gl.FRAGMENT_SHADER, `#version 300 es
                precision highp float; out vec4 o; void main() { o = vec4(1.0); }`));
              gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p));
              window.depthProbe = {p, vao: gl.createVertexArray()};
            }
            gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS); gl.depthMask(false); gl.disable(gl.BLEND);
            gl.useProgram(depthProbe.p); gl.bindVertexArray(depthProbe.vao); gl.drawArrays(gl.TRIANGLES, 0, 3);
          }
          const a = new Uint8Array(gl.drawingBufferWidth * gl.drawingBufferHeight * 4);
          gl.readPixels(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight, gl.RGBA, gl.UNSIGNED_BYTE, a);
          if (gl.getError() !== gl.NO_ERROR) throw Error('WebGL error');
          let out = ''; for (let i = 0; i < a.length; i += 8192) out += String.fromCharCode(...a.subarray(i, i + 8192));
          return btoa(out);
        })()""" % (json.dumps(mode), json.dumps(solid), build, json.dumps(depth)))

    def compare(self, g, payload, keep, period):
        full = self.page("full-" + period, g, payload)
        absent_g, absent_payload = without_absent(g, payload, keep)
        absent = self.page("removed-" + period, absent_g, absent_payload)
        modes = [(mode, solid, depth) for mode in ("light", "provenance")
                 for solid in (False, True) for depth in (False, True)]
        self.open(absent, period)
        expected = {(mode, solid, depth): self.pixels(mode, solid, depth)
                    for mode, solid, depth in modes}
        self.open(full, period)
        for mode, solid, depth in modes:
            with self.subTest(period=period, mode=mode, solid=solid, depth=depth):
                self.assertTrue(self.pixels(mode, solid, depth) == expected[mode, solid, depth],
                                "absent primitives changed colour or depth")
        # Build-progress overrides must never resurrect a hidden solid (the old sentinel phase was 9).
        self.assertTrue(self.pixels("light", True, build=10) == expected["light", True, False])
        return full

    def test_absent_parts_have_no_colour_lines_fills_labels_or_depth_in_every_view(self):
        doc = fixture()
        doc["parts"].append({"id": "lost-point", "role": "ornament", "certainty": "inferred", "stage": 1,
                             "at": [0, 3.5, 1], "shape": {"type": "marker", "size_px": 18},
                             "history": {"state": "lost", "band_m": 0.05}})
        g = scene.compile_scene(doc)
        payload = render.solid_payload(doc, g)
        self.assertTrue(g["fills"] and payload and g["labels"] and g["points"])
        for period in ("then", "now"):
            self.compare(g, payload, kept_parts(doc, period), period)

    def test_period_switch_ghost_toggle_and_source_lens_do_not_resurrect_absent_fills(self):
        doc = fixture()
        g = scene.compile_scene(doc)
        page = self.page("switch", g, render.solid_payload(doc, g))
        self.open(page)
        expected = self.pixels("light")
        self.browser.evaluate("HOLO.history.ghosts(true)")
        self.assertNotEqual(self.pixels("light"), expected, "ghosts-on should actually show lost geometry")
        self.browser.evaluate("HOLO.history.ghosts(false)")
        self.assertEqual(self.pixels("light"), expected)
        # With surviving parts lit, physically removing the lost part must still give the same image.
        self.browser.evaluate("HOLO.history.lens('photo')")
        lit = self.pixels("light")
        removed_g, removed_payload = without_absent(g, render.solid_payload(doc, g), kept_parts(doc, "now"))
        removed = self.page("lens-removed", removed_g, removed_payload)
        self.open(removed)
        self.browser.evaluate("HOLO.history.lens('photo')")
        self.assertTrue(self.pixels("light") == lit)
        self.open(page)
        self.browser.evaluate("HOLO.history.period('then'); HOLO.hologram.hst.dur = 0")
        self.assertNotEqual(self.pixels("light"), expected)
        self.browser.evaluate("HOLO.history.period('now'); HOLO.hologram.hst.dur = 0")
        self.assertEqual(self.pixels("light"), expected)

    def test_world_periods_remove_placements_and_their_footprints_and_drive_each_childs_period(self):
        doc = fixture()
        doc["history"]["default"] = "now"
        # A vanished roof must not determine the surviving building's ground outline either.
        doc["parts"][1]["shape"]["size"] = [9, 3, 4]
        (self.d / "child.json").write_text(json.dumps(doc))
        wd = {"format": "construct-world", "version": 1, "id": "period-world", "title": "Period world",
              "history": copy.deepcopy(doc["history"]),
              "placements": [{"id": "standing", "construct": "child.json", "at": [-5, 0, 0]},
                             {"id": "vanished", "construct": "child.json", "at": [5, 0, 0], "periods": ["then"]}]}
        self.assertEqual(world.validate(wd), [])
        g = world.compile_world(wd, str(self.d))
        solid_g = world.compile_world(wd, str(self.d), solid=True)
        payload = render.solid_payload(doc, g, solid=solid_g)
        for period in ("then", "now"):
            # the world's period drives the child's own (finding 36): its THEN parts in THEN, whatever its default
            keep = {p["id"] for p in g["parts"] if p["id"].split("/")[-1] in kept_parts(doc, period)
                    and (period == "then" or p["placement"] == "standing")}
            self.compare(g, payload, keep, period)

    def test_ghosts_respect_child_hypotheses_in_worlds(self):
        doc = fixture()
        doc["history"].update(default="now", default_hypothesis="alpha", hypotheses=[
            {"id": name, "label": name, "sources": ["photo"], "confidence": "low"}
            for name in ("alpha", "beta")])
        doc["parts"][1]["history"]["hypothesis"] = "alpha"
        alternative = copy.deepcopy(doc["parts"][1])
        alternative.update(id="other-roof", at=[0, 4, 1])
        alternative["history"]["hypothesis"] = "beta"
        doc["parts"].append(alternative)
        (self.d / "child.json").write_text(json.dumps(doc))
        wd = {"format": "construct-world", "version": 1, "id": "hyp-world", "title": "Hypothesis world",
              "history": {"periods": doc["history"]["periods"], "default": "now"},
              "placements": [{"id": "ruin", "construct": "child.json", "at": [0, 0, 0]}]}
        g = world.compile_world(wd, str(self.d))
        payload = render.solid_payload(doc, g, solid=world.compile_world(wd, str(self.d), solid=True))
        page = self.page("hyp-full", g, payload)
        without_other = {p["id"] for p in g["parts"] if p["id"] != "ruin/other-roof"}
        trimmed = self.page("hyp-trimmed", *without_absent(g, payload, without_other))
        self.open(page, extra="&ghosts=1")
        expected = self.pixels("provenance")
        self.browser.evaluate("HOLO.history.ghosts(false)")
        self.assertTrue(self.pixels("provenance") != expected, "the selected child's lost hypothesis should ghost")
        self.open(trimmed, extra="&ghosts=1")
        self.assertTrue(self.pixels("provenance") == expected, "an alternate hypothesis must never ghost")

    def test_build_order_uses_compiled_setting_and_url_override(self):
        doc = fixture()
        for setting in ("structural", "build", "evidence"):
            doc["animation"]["assembly"]["order"] = setting
            g = scene.compile_scene(doc)
            page = self.page("order-" + setting, g, render.solid_payload(doc, g))
            for extra, expected in (("", setting == "evidence"), ("&order=evidence", True), ("&order=build", False)):
                self.open(page, extra=extra)
                self.assertEqual(self.browser.evaluate("HOLO.hologram.hst.epi"), expected)
                self.assertEqual(self.browser.evaluate("HOLO.history.state().order"), "evidence" if expected else "build")

    def test_cli_review_accepts_scene_json_and_produces_period_stills(self):
        src = self.d / "scene.json"
        src.write_text(json.dumps(fixture()))
        out = self.d / "review-build"
        args = build_parser().parse_args(["review", str(src), "--out", str(out), "--size", "400x300", "--sheets", "views"])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(studio.run(args), 0)
        paths = list(out.rglob("*.png"))
        self.assertTrue(paths)
        self.assertIn("view-now.png", {p.name for p in paths})
        self.assertTrue(all(p.stat().st_size > 100 for p in paths))


if __name__ == "__main__":
    unittest.main()
