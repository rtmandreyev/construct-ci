"""Regressions for BRIEF findings 8 and 10: subject/context scopes and structural assembly.

Keep independent of the shared historical tests; the fixture deliberately gives the traced entablature an
incorrect earlier authored stage than its analogy columns, reproducing the Sounion assembly failure.
"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from construct_hologram import audit, history, scene, world


def temple():
    return {
        "format": "construct-scene", "version": 2, "id": "context-temple", "title": "Context temple",
        "units": "m", "seed": 1,
        "subject": {"category": "architecture", "accuracy": "approximate", "synthetic": False},
        "sources": [
            {"id": "survey", "kind": "measurement", "title": "Standing column survey", "rights": "permitted"},
            {"id": "plan", "kind": "drawing", "title": "Entablature drawing", "rights": "public_domain"},
            {"id": "photo", "kind": "reference_image", "title": "Headland photographs", "rights": "permitted"}],
        "facts": [{"key": "height", "value": 6, "unit": "m", "certainty": "verified", "source": "survey"}],
        "history": {"periods": [
            {"id": "then", "label": "As built", "kind": "then", "date": "440 BC"},
            {"id": "now", "label": "Today", "kind": "now"}]},
        "parts": [
            {"id": "foundation", "role": "mass", "shape": {"type": "box", "size": [12, 0.2, 8]},
             "at": [0, 0.1, 0], "certainty": "verified", "source": "survey", "stage": 0,
             "history": {"state": "surviving"}},
            {"id": "column-standing", "role": "identity", "shape": {"type": "cylinder", "radius": 0.5, "height": 6},
             "at": [-4, 0.2, 0], "certainty": "verified", "source": "survey", "basis": ["height"], "stage": 3,
             "history": {"state": "surviving"}},
            {"id": "columns-lost", "role": "structure", "shape": {"type": "cylinder", "radius": 0.5, "height": 6},
             "at": [0, 0.2, 0], "certainty": "analogy", "analogy": {"of": "column-standing", "strength": "same_building"},
             "look": {"fill": "dark"},
             "repeat": {"count": 2, "step": {"at": [4, 0, 0]}}, "stage": 3,
             "history": {"state": "lost", "band_m": 0.1}},
            {"id": "entablature", "role": "structure", "shape": {"type": "box", "size": [12, 1, 2]},
             "at": [0, 6.7, 0], "certainty": "traced", "source": "plan", "stage": 1, "look": {"fill": "dark"},
             "history": {"state": "lost", "band_m": 0.05}}]}


def headland():
    return {"id": "headland", "role": "ground", "context": True,
            "shape": {"type": "box", "size": [500, 60, 500]}, "at": [0, -30, 0],
            "certainty": "inferred", "source": "photo", "stage": 0, "history": {"state": "surviving"}}


def phases(g, field="lines"):
    result = {}
    stride, style_at, phase_at = {"lines": (9, 6, (7, 8)), "fills": (5, 3, (4,)), "points": (7, 4, (6,))}[field]
    for i in range(0, len(g[field]), stride):
        part = g["parts"][int(g["styles"][int(g[field][i + style_at])][6])]["id"]
        result.setdefault(part, []).extend(g[field][i + n] for n in phase_at)
    return result


class ContextScopes(unittest.TestCase):
    def test_huge_inferred_context_changes_neither_subject_measure_nor_volume_floor(self):
        s = temple()
        baseline = scene.compile_scene(s)
        s["parts"].append(headland())
        g = scene.compile_scene(s)
        self.assertEqual(g["history"]["measure"], baseline["history"]["measure"])
        self.assertGreater(g["history"]["context_measure"]["then"]["weight_m3"],
                           g["history"]["measure"]["then"]["weight_m3"])
        self.assertLess(g["history"]["context_measure"]["then"]["value"], g["history"]["measure"]["then"]["value"])
        self.assertEqual(g["subject_bounds"]["min"], baseline["bounds"]["min"])
        self.assertTrue(g["parts"][-1]["context"])
        self.assertEqual(g["context_bounds"]["max"], [250, 0, 250])

    def test_audit_and_explain_report_context_without_mixing_or_regrading_subject(self):
        s = temple()
        baseline = scene.compile_scene(s)
        s["history"]["claim"] = {p: m["grade"] for p, m in baseline["history"]["measure"].items()}
        s["parts"].append(headland())
        g = scene.compile_scene(s)
        report = audit.audit(s, g)
        self.assertFalse([e for e in report["errors"] if e["code"] in ("overclaim", "underclaim")], report["errors"])
        self.assertEqual(report["info"]["history"]["measure"], baseline["history"]["measure"])
        self.assertEqual(report["info"]["history"]["context_measure"], g["history"]["context_measure"])
        self.assertIn("context evidence measure, then (not included in subject)", audit.format_report(report))
        self.assertIn("Today context (not included in the subject)", history.explain(s, g))
        self.assertIn("Of its 4 parts", history.explain(s, g))

    def test_context_is_explicit_not_guessed_from_role_label_or_identifier(self):
        s = temple()
        baseline = scene.compile_scene(s)["history"]["measure"]["then"]
        p = headland()
        p.pop("context")
        s["parts"].append(p)
        g = scene.compile_scene(s)
        self.assertNotEqual(g["history"]["measure"]["then"], baseline)
        self.assertNotIn("context_measure", g["history"])
        p["context"] = False
        self.assertNotIn("context_measure", scene.compile_scene(s)["history"])
        for invalid in (1, "true", None, [], {}):
            p["context"] = invalid
            self.assertIn(".context", "\n".join(scene.validate(s)))

    def test_tiny_uses_subject_bounds_and_retains_genuinely_tiny_warning(self):
        s = temple()
        s["parts"].append({"id": "small-detail", "role": "detail", "shape": {"type": "box", "size": [0.001] * 3},
                           "at": [0, 0.2, 0], "certainty": "inferred", "stage": 2, "history": {"state": "surviving"}})
        tiny = lambda doc: {w["part"] for w in audit.audit(doc, scene.compile_scene(doc))["warnings"] if w["code"] == "tiny"}
        before = tiny(s)
        self.assertEqual(before, {"small-detail"})
        s["parts"].append(headland())
        self.assertEqual(tiny(s), before)
        self.assertFalse([w for w in audit.audit(s, scene.compile_scene(s))["warnings"] if w["code"] == "thin"])

    def test_context_period_membership_and_empty_subject_scope(self):
        s = temple()
        p = headland()
        p["history"] = {"state": "lost", "band_m": 10}
        s["parts"].append(p)
        g = scene.compile_scene(s)
        self.assertIsNotNone(g["history"]["context_measure"]["then"])
        self.assertIsNone(g["history"]["context_measure"]["now"])
        s["parts"] = [p]
        g = scene.compile_scene(s)
        self.assertIsNone(g["history"]["measure"]["then"])
        self.assertIsNone(g["subject_bounds"])
        self.assertIsNotNone(g["history"]["context_measure"]["then"])

    def test_measured_nonhistorical_subject_also_reports_context(self):
        s = temple()
        s.pop("history")
        s["authoring"] = {"tier": "standard", "research": "off", "approach": {"mode": "measured"}}
        for p in s["parts"]:
            p.pop("history")
        baseline = history.measure_scene(s, scene.compile_scene(s))
        p = headland()
        p.pop("history")
        s["parts"].append(p)
        report = audit.audit(s, scene.compile_scene(s))
        self.assertEqual(report["info"]["evidence_measure"], baseline)
        self.assertIn("context_evidence_measure", report["info"])

    def test_transformed_context_does_not_set_subject_floor(self):
        s = temple()
        baseline = scene.compile_scene(s)["history"]["measure"]
        p = headland()
        p.update(rotate=[0, 30, 0], scale=[2, 1, 0.5], mirror="x", repeat={"count": 2, "step": {"at": [400, 0, 0]}})
        s["parts"].append(p)
        g = scene.compile_scene(s)
        self.assertEqual(len(g["parts"][-1]["instances"]), 4)
        self.assertEqual(g["history"]["measure"], baseline)

    def test_world_aggregation_preserves_subject_context_split(self):
        doc = {"format": "construct-world", "version": 1, "id": "test-context-world", "title": "Context world",
               "sources": [{"id": "survey", "kind": "dataset", "title": "Positions", "rights": "permitted"}],
               "history": {"periods": [{"id": "then", "label": "Then", "kind": "then", "date": "440 BC"}]},
               "placements": [{"id": "temple", "construct": "temple.json", "at": [0, 0, 0],
                               "provenance": {"tier": "landmark", "position": {
                                   "certainty": "verified", "source": "survey", "band_m": 0.1}}}]}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "temple.json"
            s = temple()
            p.write_text(json.dumps(s))
            baseline = world.compile_world(doc, d)["world"]["measure"]
            s["parts"].append(headland())
            p.write_text(json.dumps(s))
            g = world.compile_world(doc, d)
            self.assertEqual(g["world"]["measure"], baseline)
            context = history.world_measure(doc, g, "then", context=True)
            self.assertIsNotNone(context)
            self.assertEqual(context["axes"]["position"], 1)
            rep = history.world_audit(doc, g, lambda *args: None)
            self.assertEqual(rep["context_measure"]["then"], context)
            self.assertIn("Context (not included in the subject)", history.world_explain(doc, g, {}))

    def test_context_geometry_contract_and_reframed_scope_bounds(self):
        from construct_hologram.test_scene import schema_errors
        root = json.loads((Path(__file__).parent / "geometry.schema.json").read_text())
        s = temple()
        s["parts"].append(headland())
        s.pop("history")
        for p in s["parts"]:
            p.pop("history")
            p.pop("analogy", None)
            p["certainty"] = "inferred"
        g = scene.compile_scene(s)
        for frame in ("y-up", "z-up"):
            reframed = scene.reframe(g, frame)
            self.assertEqual(schema_errors(reframed, root, root), [])
            self.assertEqual(reframed["subject_bounds"], scene.part_bounds([p for p in reframed["parts"] if not p.get("context")]))
            self.assertEqual(reframed["context_bounds"], scene.part_bounds([p for p in reframed["parts"] if p.get("context")]))


class StructuralOrder(unittest.TestCase):
    def test_buildings_default_to_structural_phases_despite_evidence_ranks_and_bad_stages(self):
        s = temple()
        g = scene.compile_scene(s)
        self.assertEqual(g["animation"]["assembly"]["order"], "structural")
        self.assertLess(g["history"]["parts"]["entablature"]["rank"], g["history"]["parts"]["columns-lost"]["rank"])
        for field in ("lines", "fills"):
            phase = phases(g, field)
            self.assertLess(max(phase["foundation"]), min(phase["columns-lost"]))
            self.assertLess(max(phase["columns-lost"]), min(phase["entablature"]))
        self.assertEqual(next(p for p in s["parts"] if p["id"] == "columns-lost")["stage"], 3)
        self.assertEqual(next(p for p in g["parts"] if p["id"] == "columns-lost")["stage"], 1)
        self.assertEqual(audit.before_holders(g), [], "the structural tiers never show a part before its holder")
        # stage-order judges the stages the author wrote (the glTF and FreeCAD groups), not the engine's tiers
        rows = [w for w in audit.audit(s, g)["warnings"] if w["code"] == "stage-order"]
        self.assertEqual([w["part"] for w in rows], ["entablature"])
        self.assertIn("structural assembly is not affected", rows[0]["message"])

    def test_a_hung_part_follows_its_support_in_the_structural_order(self):
        s = temple()   # a lamp hangs under the entablature: by base height alone it would come first
        s["parts"].append({"id": "lamp", "role": "detail", "shape": {"type": "box", "size": [0.4, 1, 0.4]},
                           "at": [2, 5.7, 0], "certainty": "inferred", "stage": 2,
                           "history": {"state": "lost", "band_m": 0.1}})
        g = scene.compile_scene(s)
        tier = {p["id"]: p["stage"] for p in g["parts"]}
        self.assertGreater(tier["lamp"], tier["entablature"])
        self.assertLess(max(phases(g)["entablature"]), min(phases(g)["lamp"]))
        self.assertEqual(audit.before_holders(g), [])

    def test_buildings_without_a_history_keep_their_authored_stages(self):
        s = temple()   # 1.3's order: a building without a history is not re-tiered
        s.pop("history")
        for p in s["parts"]:
            p.pop("history")
        g = scene.compile_scene(s)
        self.assertEqual(g["animation"]["assembly"]["order"], "build")
        self.assertEqual({p["id"]: p["stage"] for p in g["parts"]}, {p["id"]: p["stage"] for p in s["parts"]})
        self.assertEqual([x["stage"] for x in g["stages"]], [0, 1, 3])

    def test_gltf_and_freecad_groups_follow_the_authored_stages(self):
        from construct_hologram import export, freecad
        s = temple()
        self.assertEqual(scene.compile_scene(s)["animation"]["assembly"]["order"], "structural")
        out, _ = export.render(s, "glb")
        doc = json.loads(out["glb"][20:20 + int.from_bytes(out["glb"][12:16], "little")])
        groups = {n["name"] for n in doc["nodes"] if n["name"].startswith("stage-")}
        self.assertEqual(groups, {"stage-0", "stage-1", "stage-3"})
        self.assertEqual({p["id"]: p["stage"] for p in freecad.payload(s, exact=False)["parts"]},
                         {p["id"]: p["stage"] for p in s["parts"]})

    def test_explicit_authored_build_order_remains_available(self):
        s = temple()
        s["animation"] = {"assembly": {"order": "build"}}
        g = scene.compile_scene(s)
        self.assertEqual(g["animation"]["assembly"]["order"], "build")
        phase = phases(g)
        self.assertLess(max(phase["entablature"]), min(phase["columns-lost"]))
        self.assertEqual(next(p for p in g["parts"] if p["id"] == "columns-lost")["stage"], 3)
        self.assertTrue(any(w["code"] == "stage-order" for w in audit.audit(s, g)["warnings"]))

    def test_explicit_evidence_view_keeps_structural_alternative_and_ranks(self):
        s = temple()
        baseline = scene.compile_scene(s)
        s["animation"] = {"assembly": {"order": "evidence"}}
        g = scene.compile_scene(s)
        self.assertEqual(g["animation"]["assembly"]["order"], "evidence")
        self.assertEqual(g["lines"], baseline["lines"])
        self.assertEqual(g["history"], baseline["history"])
        for invalid in ("roof-first", [], None, True):
            s["animation"]["assembly"]["order"] = invalid
            self.assertIn(".assembly.order", "\n".join(scene.validate(s)))

    def test_nonbuilding_defaults_and_explicit_structural_override(self):
        s = temple()
        s["subject"]["category"] = "object"
        self.assertEqual(scene.compile_scene(s)["animation"]["assembly"]["order"], "evidence")
        s.pop("history")
        for p in s["parts"]:
            p.pop("history")
        self.assertEqual(scene.compile_scene(s)["animation"]["assembly"]["order"], "build")
        s["animation"] = {"assembly": {"order": "structural"}}
        phase = phases(scene.compile_scene(s))
        self.assertLess(max(phase["columns-lost"]), min(phase["entablature"]))

    def test_points_annotations_and_labels_use_same_structural_tier(self):
        s = temple()
        s["parts"].append({"id": "roof-marker", "role": "detail", "stage": 0, "certainty": "inferred",
                           "at": [0, 7.2, 0], "shape": {"type": "marker"}, "history": {"state": "lost", "band_m": 0.1}})
        s["annotations"] = [{"id": "beam-note", "part": "entablature", "text": "Entablature"}]
        s["labels"] = [{"id": "beam-label", "part": "entablature", "text": "ENTABLATURE"}]
        g = scene.compile_scene(s)
        beam = phases(g)["entablature"]
        self.assertLess(max(beam), min(phases(g, "points")["roof-marker"]))
        self.assertGreaterEqual(g["annotations"][0]["phase"], min(beam))
        self.assertLessEqual(g["annotations"][0]["phase"], max(beam))
        self.assertGreaterEqual(g["labels"][0]["phase"], min(beam))
        self.assertLessEqual(g["labels"][0]["phase"], max(beam))

    def test_facades_have_identical_structural_tiers_and_line_phases_in_solid_and_light(self):
        from construct_hologram.test_export import load
        s = load("castle")  # facade outlines omit surfaces retained by the solid compile
        light = scene.compile_scene(s)
        solid = scene.compile_scene(s, solid=True)
        self.assertEqual([(p["id"], p["stage"]) for p in light["parts"]],
                         [(p["id"], p["stage"]) for p in solid["parts"]])
        strip = lambda g: [tuple(g["lines"][i:i + 6] + g["lines"][i + 7:i + 9])
                           for i in range(0, len(g["lines"]), 9)]
        self.assertTrue(strip(light) == strip(solid), "solid-only surfaces must not change assembly phases")

    def test_solid_export_phases_and_no_input_mutation(self):
        s = temple()
        original = copy.deepcopy(s)
        g = scene.compile_scene(s, solid=True)
        phase = phases(g, "fills")
        self.assertLess(max(phase["columns-lost"]), min(phase["entablature"]))
        self.assertEqual(s, original)
        self.assertEqual(g, scene.compile_scene(s, solid=True))


if __name__ == "__main__":
    unittest.main()
