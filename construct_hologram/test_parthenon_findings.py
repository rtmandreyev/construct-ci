"""Findings 28-30 from the Parthenon run on Gemini 4 Hydrogen: import and schema agree on a dossier's own grade,
rejections name the allowed values with an example, and raw held-out material in the dossier is said."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from . import diagnose, dossier, history, scene
from .test_history import errs, ruin

HERE = Path(__file__).resolve().parent


def diagnostics(s):
    return diagnose.diagnose_text(json.dumps(s))["diagnostics"]


def cli(*argv):
    from .__main__ import main
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


def a_dossier(root):
    d = Path(root) / "dossier"
    d.mkdir(parents=True)
    (d / "sources.json").write_text(json.dumps([
        {"id": "plan", "kind": "drawing", "title": "Measured plan, 1900", "rights": "public_domain", "date": "1900"}]))
    (d / "facts.json").write_text(json.dumps([
        {"key": "cella-width", "value": 19.2, "unit": "m", "certainty": "traced", "source": "plan",
         "note": "read off the measured plan"}]))
    return d


class DossierGrade(unittest.TestCase):
    """28: `dossier import` keeps the dossier's own grade (traced, say), and `check` accepts it."""

    def test_import_and_schema_agree(self):
        with tempfile.TemporaryDirectory() as t:
            res = dossier.import_dossier(a_dossier(t), {}, "no later survey of this temple")
            fact = res["facts"][0]
            self.assertEqual(fact["dossier_certainty"], "traced")
            s = ruin()
            s["facts"].append(fact)
            self.assertNotIn("dossier_certainty", errs(s))
        s = ruin()
        s["facts"].append(dict(s["facts"][0], key="x", dossier_certainty="guessed"))
        self.assertIn("dossier_certainty", errs(s))


class Messages(unittest.TestCase):
    """29: a rejection names the allowed values and gives an example."""

    def test_rights_written_as_a_licence(self):
        s = ruin()
        s["sources"][2]["rights"] = "CC-BY-SA"
        hint = " ".join(str(i.get("hint", "")) for i in diagnostics(s) if i["path"].endswith(".rights"))
        self.assertIn("permitted", hint)
        self.assertIn('"licence": "CC BY-SA 4.0"', hint)

    def test_a_traced_part_names_the_kinds_and_an_example(self):
        s = ruin()
        s["parts"][0]["certainty"] = {"size": "verified", "shape": "traced"}
        s["parts"][0]["source"] = "report"   # a report, not a drawing
        hint = " ".join(str(i.get("hint", "")) for i in diagnostics(s) if "traced part" in i["message"])
        self.assertIn("drawing or reference_image", hint)
        self.assertIn('"kind": "drawing"', hint)

    def test_analogy_of_says_the_nearest_id(self):
        s = ruin()
        s["parts"][2]["analogy"]["of"] = "col-standin"
        report = diagnostics(s)
        hit = [i for i in report if i["path"].endswith(".analogy.of")]
        self.assertTrue(hit, report)
        self.assertIn("did you mean 'col-standing'", str(hit[0].get("hint")))


class HeldOutMaterial(unittest.TestCase):
    """30: raw held-out material in the dossier (a heldout* folder, a file the pre-registration names) is said at
    import and at check; the rule is on every surface."""

    def test_import_and_check_warn(self):
        with tempfile.TemporaryDirectory() as t:
            d = a_dossier(t)
            (d / "heldout-raw").mkdir()
            (d / "heldout-raw" / "notes.txt").write_text("raw")
            (Path(t) / "ground-truth").mkdir()
            (Path(t) / "ground-truth" / "preregistration.md").write_text(
                "Held-out corpus: survey-2007.pdf (the later survey); ground_truth.json is written by the extractor.\n")
            (d / "survey-2007.pdf").write_bytes(b"%PDF-1.4")
            warnings = dossier.heldout_material(d)
            self.assertEqual(len(warnings), 2, warnings)
            self.assertTrue(any("dossier/heldout-raw" in w for w in warnings))
            self.assertTrue(any("dossier/survey-2007.pdf" in w for w in warnings))
            res = dossier.import_dossier(d, {}, "the survey is the check, still to be extracted")
            self.assertTrue(any("heldout-raw" in w for w in res["report"]["warnings"]))
            code, out, err = cli("dossier", "import", d, "--build", Path(t, "build"), "--holdout", Path(t, "heldout", "holdout.json"),
                                 "--no-holdout", "the survey is still to be extracted")
            self.assertEqual(code, 0, err)
            self.assertIn("raw held-out material goes under heldout/ only", out)
            code, out, err = cli("dossier", "check", Path(t, "build"), "--holdout", Path(t, "heldout", "holdout.json"))
            self.assertIn("dossier check: WARNING:", err)
            (d / "survey-2007.pdf").unlink()
            (d / "heldout-raw" / "notes.txt").unlink()
            (d / "heldout-raw").rmdir()
            self.assertEqual(dossier.heldout_material(d), [])   # ground_truth.json named in it is the dossier's own

    def test_every_surface_says_it(self):
        from . import prompts
        for text in ((HERE.parent / "docs" / "HISTORICAL.md").read_text(), (HERE / "skill" / "SKILL.md").read_text(),
                     (HERE.parent / "hosts" / "hermes" / "construct" / "skills" / "construct" / "SKILL.md").read_text(),
                     (HERE.parent / "scripts" / "hermes_submission" / "SKILL.md").read_text(), prompts.HISTORICAL):
            self.assertRegex(" ".join(text.split()), r"under `?heldout/`? only")


class SecondCritic(unittest.TestCase):
    """31, opt-in since 30 Nov (the owner: the 1.3 rule by default): a run started with --confirm-family has a quality
    stop (every criterion at 3) wait for a critic of another family (not the builder's either); one that scores below 3
    opens its defects and the run goes on. Evidence: on the same Parthenon bundles Gemini 4 Hydrogen gave eight 3s
    where Claude Opus gave all 2s."""

    def setUp(self):
        from . import rounds
        from .test_scene import base
        self.rounds = rounds
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.scene = self.d / "s.json"
        self.doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
        self.scene.write_text(json.dumps(self.doc))
        rounds.start(str(self.scene), "masterpiece", self.d, builder_model="gemini-4-hydrogen", confirm_family=True)

    def tearDown(self):
        self.tmp.cleanup()

    def answer(self, n, scores, model=None, defects=()):
        from .test_scene import _check_in, _round_answer
        from . import tiers
        _check_in(self.d, self.doc)
        a = _round_answer(self.d, n, scores=dict.fromkeys(tiers.CRITERIA, 3) if scores == 3 else scores,
                          defects=list(defects))
        if model:
            a["model"] = model   # the answer may name its own model
        return a

    def test_another_family_must_agree(self):
        from . import tiers
        r = self.rounds
        e = r.record(self.d, self.answer(1, 3, model="gemini-4-hydrogen"), self.scene)
        self.assertIsNone(e["stop"])
        self.assertEqual(e["critic_model"], "gemini-4-hydrogen")
        e = r.record(self.d, self.answer(2, 3, model="gemini-4-flash"), self.scene)   # the same family again
        self.assertIsNone(e["stop"])
        self.assertEqual(r.state(self.d)["awaiting_confirmation"]["families"], ["google"])
        low = dict(dict.fromkeys(tiers.CRITERIA, 3), proportions=2)
        e = r.record(self.d, self.answer(3, low, model="claude-opus-5-5", defects=[
            {"rank": 1, "severity": "major", "criterion": "proportions", "parts": ["body"], "problem": "too tall",
             "fix": "lower it"}]), self.scene)
        self.assertIsNone(e["stop"])
        self.assertIn("not confirmed by claude-opus-5-5", e["confirmation"])
        self.assertNotIn("awaiting_confirmation", r.state(self.d))
        self.assertIn("The quality stop was not confirmed", (self.d / "rounds.md").read_text())

    def test_another_family_agrees_and_the_run_stops(self):
        r = self.rounds
        e = r.record(self.d, self.answer(1, 3, model="claude-opus-5-5"), self.scene)
        self.assertIsNone(e["stop"])
        self.assertIn("awaiting a critic of another model family", e["awaiting_confirmation"])
        self.assertIn("Awaiting a second critic", r.status(self.d))
        e = r.record(self.d, self.answer(2, 3, model="gemini-4-flash"), self.scene)   # the builder's family: no
        self.assertIsNone(e["stop"])
        self.assertEqual(r.state(self.d)["awaiting_confirmation"]["families"], ["anthropic", "google"])
        e = r.record(self.d, self.answer(3, 3, model="gpt-6.1-sol"), self.scene)
        self.assertEqual(e["stop"], "every criterion at 3 (critic: claude-opus-5-5), confirmed by a critic of another "
                                    "model family (gpt-6.1-sol)")
        self.assertNotIn("awaiting_confirmation", r.state(self.d))

    def test_families_and_confirmers(self):
        from . import tiers
        self.assertEqual([tiers.model_family(m) for m in ("claude-opus-5-5", "gpt-6.1-sol", "gemini-4-hydrogen",
                                                          "deepseek/deepseek-v4.1-flash", None)],
                         ["anthropic", "openai", "google", "deepseek", None])
        self.assertTrue(tiers.confirms("gpt-6.1-sol", ["anthropic"]))
        self.assertFalse(tiers.confirms("claude-sonnet-5-5", ["anthropic"]))      # the same family
        self.assertFalse(tiers.confirms("gemini-4-flash", ["anthropic"], "gemini-4-hydrogen"))   # the builder's
        self.assertFalse(tiers.confirms(None, ["anthropic"]))                     # unrecorded
        # OpenAI's bare reasoning ids are OpenAI's, not families of their own (audit 1.4 F4)
        self.assertEqual([tiers.model_family(m) for m in ("o1", "o3", "openai/o4-mini", "o3-2025-04-16", "o3.5")],
                         ["openai"] * 5)
        self.assertFalse(tiers.confirms("o3", ["openai"]))
        self.assertNotEqual(tiers.model_family("opus-5"), "openai")

    def test_every_surface_says_it(self):
        from . import mcp_server
        for text in ((HERE / "skill" / "references" / "rounds.md").read_text(),
                     (HERE.parent / "hosts" / "hermes" / "construct" / "skills" / "construct" / "SKILL.md").read_text(),
                     mcp_server.INSTRUCTIONS):
            self.assertIn("another model family", " ".join(text.split()))
            self.assertRegex(text, r"confirm[-_]family")


class GeometryMeasures(unittest.TestCase):
    """33: calibrate measures that follow the geometry: a section at a station (a beam following the stylobate's
    curvature over-read 1.399 m for 1.35 m by its bounding box), a rise between two points (curvature), an axis tilt
    (inclination) and a profile's deviation from its chord (entasis); the bounding box stays the default."""

    def scene_(self):
        import math
        s = ruin()
        # a beam that follows a 4-degree slope, a shaft with entasis (a bulge of 0.02 m over its chord), a column
        # leaning 0.07 m over its 6 m, and a stylobate whose top rises 0.11 m to its middle
        prof = [[0.6 - 0.15 * (y / 6) + 0.02 * math.sin(math.pi * y / 6), y] for y in [i * 0.25 for i in range(25)]]
        s["parts"] += [
            {"id": "beam", "role": "structure", "shape": {"type": "box", "size": [20, 1.35, 1]}, "at": [0, 8, 0],
             "rotate": [0, 0, 4], "certainty": "inferred", "stage": 2, "history": {"state": "lost", "band_m": 0.02}},
            {"id": "shaft", "role": "structure", "shape": {"type": "lathe", "profile": prof, "segments": 48},
             "at": [12, 1, 0], "certainty": "inferred", "stage": 1, "history": {"state": "lost", "band_m": 0.005}},
            {"id": "leaning", "role": "structure", "shape": {"type": "cylinder", "radius": 0.5, "height": 6},
             "at": [14, 1, 0], "rotate": [0, 0, -math.degrees(math.atan2(0.07, 6))], "certainty": "inferred", "stage": 1,
             "history": {"state": "lost", "band_m": 0.005}},
            {"id": "curve", "role": "structure", "shape": {"type": "extrude", "profile": [[-10, 0], [0, 0.11], [10, 0],
                                                                                         [10, -0.5], [-10, -0.5]],
                                                           "height": 4, "axis": "z"},
             "at": [0, 0, 6], "certainty": "inferred", "stage": 0, "history": {"state": "lost", "band_m": 0.01}}]
        return s

    def test_the_measures(self):
        s = self.scene_()
        g = scene.compile_scene(s)
        keys = {"beam-height": 1.35, "beam-box": 1.35, "entasis": 0.02, "inclination": 0.07, "curvature": 0.11,
                "upper-diameter": 0.9}
        hold = {"checks": [{"key": k, "value": v, "unit": "m"} for k, v in keys.items()]}
        mp = {"beam-height": {"measure": "section", "parts": "beam", "axis": "y", "along": "x", "at_fraction": 0.5,
                              "endpoints": "soffit to top, at mid-span"},
              "beam-box": {"measure": "extent", "parts": "beam", "axis": "y", "endpoints": "the bounding box"},
              "entasis": {"measure": "deviation", "parts": "shaft", "across": "x", "from": 0, "to": 1,
                          "endpoints": "the profile against its chord"},
              "inclination": {"measure": "tilt", "parts": "leaning", "toward": "x",
                              "endpoints": "the axis at the foot and the top"},
              "curvature": {"measure": "rise", "points": [{"parts": "curve", "along": "x", "at_fraction": 0},
                                                          {"parts": "curve", "along": "x", "at_fraction": 0.5}],
                            "endpoints": "the top at the corner and at the middle"},
              "upper-diameter": {"measure": "section", "parts": "shaft", "axis": "x", "along": "y", "at_fraction": 1,
                                 "endpoints": "the top of the shaft, across"}}
        r = {c["key"]: c for c in history.calibrate(s, g, hold, mp)["checks"]}
        self.assertAlmostEqual(r["beam-height"]["construct"], 1.35 / __import__("math").cos(__import__("math").radians(4)), places=3)
        self.assertTrue(r["beam-height"]["inside"])
        self.assertGreater(r["beam-box"]["construct"], 2.0)   # the bounding box over-reads a sloped beam
        self.assertFalse(r["beam-box"]["inside"])
        self.assertAlmostEqual(r["entasis"]["construct"], 0.02, delta=0.003)
        self.assertAlmostEqual(r["inclination"]["construct"], 0.07, delta=0.01)
        self.assertAlmostEqual(r["curvature"]["construct"], 0.11, delta=0.005)
        self.assertAlmostEqual(r["upper-diameter"]["construct"], 0.9, delta=0.02)
        self.assertIn("the measured parts' bands", r["entasis"]["band_basis"])

    def test_bad_maps_are_diagnosed_and_documented(self):
        s = self.scene_()
        hold = {"checks": [{"key": "c", "value": 0.11, "unit": "m"}]}
        for bad, msg in (({"measure": "rise", "points": [{"parts": "curve"}], "endpoints": "e"}, "rise takes two points"),
                         ({"measure": "section", "parts": "beam", "along": "x", "endpoints": "e"}, "section measures along"),
                         ({"measure": "tilt", "parts": "leaning", "from": 2, "endpoints": "e"}, "a fraction")):
            with self.assertRaisesRegex(scene.SceneError, msg):
                history.calibrate(s, scene.compile_scene(s), hold, {"c": bad})
        doc = " ".join((HERE.parent / "docs" / "HISTORICAL.md").read_text().split())
        for word in ('"measure": "section"', '"measure": "rise"', '"measure": "tilt"', '"measure": "deviation"'):
            self.assertIn(word, doc)


if __name__ == "__main__":
    unittest.main()


class CompactPacketWithManyPairs(unittest.TestCase):
    """Finding 42 (the Parthenon, round 13): with 21 A/B pairs the compact packet skipped part 2's sheet and said
    'this is the first version' although a best round existed. Part 2 is there whenever a best round is; the pairs
    are drawn on at most two sheets (part 2 stays three files), or the packet points at step-2/."""

    def packet(self, tmp, views):
        from . import png, rounds
        pk = Path(tmp) / "pk"
        (pk / "step-1" / "renders").mkdir(parents=True)
        (pk / "step-1" / "packet.md").write_text("part one", encoding="utf-8")
        tiny = png.encode_rows(8, 5, bytes([40, 60, 90] * 40))
        (pk / "step-1" / "renders" / "view-00.png").write_bytes(tiny)
        two = pk / "step-2"
        two.mkdir()
        for i, v in enumerate(views):
            (two / ("A-%04x-%s" % (i, v))).write_bytes(tiny)
            (two / ("B-%04x-%s" % (i, v))).write_bytes(tiny)
        rounds._compact_packet(pk, "abc", views, [], None)
        return pk

    def test_twenty_two_pairs_keep_part_two(self):
        from . import render
        with tempfile.TemporaryDirectory() as tmp:
            pk = self.packet(tmp, ["view-%02d.png" % i for i in range(22)])
            part2 = (pk / "part2.md").read_text(encoding="utf-8")
            self.assertNotIn("first version", part2)
            self.assertIn("against the best so far", part2)
            self.assertIn("22 views", part2)
            sheets = sorted(p.name for p in pk.glob("sheet-2-AB*.png"))
            if render.find_browser():
                self.assertEqual(sheets, ["sheet-2-AB-2.png", "sheet-2-AB.png"])
                for s in sheets:
                    self.assertIn(s, part2)
                    self.assertIn(s, (pk / "packet.md").read_text(encoding="utf-8"))
            else:
                self.assertIn("step-2/", part2)
            self.assertLessEqual(len(sheets) + 1, 3)   # part2.md and at most two sheets

    def test_only_a_packet_without_a_best_is_a_first_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            pk = self.packet(tmp, [])
            self.assertIn("first version", (pk / "part2.md").read_text(encoding="utf-8"))
            self.assertEqual(list(pk.glob("sheet-2-AB*.png")), [])
