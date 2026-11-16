"""Regressions for per-check blindness/lineage and period-specific world exports."""

import contextlib
import copy
import io
import json
import unittest

from construct_hologram import dossier, export, history, scene, studio, world
from construct_hologram.__main__ import build_parser
from construct_hologram.test_history import ruin
from construct_hologram.test_period_visibility import LocalScratch, fixture, kept_parts


class BlindnessContract(LocalScratch):
    def setUp(self):
        super().setUp()
        self.doc = ruin()
        self.doc["parts"][0]["history"]["band_m"] = 0.05
        self.geometry = scene.compile_scene(self.doc)

    def calibration(self):
        checks = [
            {"key": "sealed", "value": 20.006, "blind": True, "blind_reason": "Separate sealed extractor",
             "lineage": "Staïs copied Dörpfeld's plan; shared origin"},
            {"key": "exposed", "value": 22, "blind": False, "blind_reason": "Build source quoted the table",
             "lineage": "Quotation of the held-out table"},
            {"key": "legacy", "value": 20},
            {"key": "invalid-string", "value": 20, "blind": "false"},
            {"key": "invalid-int", "value": 22, "blind": 1},
            {"key": "unmapped", "value": 20, "blind": True, "blind_reason": "Sealed but no map",
             "lineage": "A second survey"},
            {"key": "unbuilt", "value": 20, "blind": False, "blind_reason": "Previously exposed",
             "lineage": "Quoted earlier plan"}]
        for check in checks:
            check.update(unit="m", source="heldout-survey")
        mapping = {c["key"]: {"measure": "extent", "parts": "stylobate", "axis": "x", "endpoints": "edge to edge"}
                   for c in checks if c["key"] != "unmapped"}
        mapping["unbuilt"] = {"measure": "not_built", "why": "No surviving endpoints"}
        original = copy.deepcopy(checks)
        result = history.calibrate(self.doc, self.geometry, {"checks": checks}, mapping)
        self.assertEqual(checks, original, "calibration must not rewrite extraction metadata")
        return result

    def test_calibration_preserves_metadata_and_separates_three_groups(self):
        result = self.calibration()
        rows = {r["key"]: r for r in result["checks"]}
        self.assertIs(rows["sealed"]["blind"], True)
        self.assertIs(rows["exposed"]["blind"], False)
        self.assertEqual(rows["sealed"]["lineage"], "Staïs copied Dörpfeld's plan; shared origin")
        self.assertEqual(rows["exposed"]["blind_reason"], "Build source quoted the table")
        for key in ("legacy", "invalid-string", "invalid-int"):
            self.assertIsNone(rows[key]["blind"])
            self.assertEqual(rows[key]["blindness"], "unknown")
        for group, totals in {"blind": (1, 1), "non-blind": (1, 0), "unknown": (3, 2)}.items():
            self.assertEqual((result["blindness"][group]["checked"], result["blindness"][group]["inside"]), totals)
        self.assertEqual(result["blindness"]["blind"]["unmapped"], ["unmapped"])
        self.assertEqual(result["blindness"]["non-blind"]["unmapped"], ["unbuilt"])
        self.assertEqual(rows["unmapped"]["blind_reason"], "Sealed but no map")
        self.assertEqual(rows["unbuilt"]["lineage"], "Quoted earlier plan")

    def assert_exposure_report(self, text):
        for expected in ("Blind: 1 of 1 checked inside", "Non-blind: 0 of 1 checked inside",
                         "Unknown: 2 of 3 checked inside", "Blindness: blind; reason: Separate sealed extractor",
                         "Blindness: non-blind; reason: Build source quoted the table",
                         "Blindness: unknown; reason: unknown; lineage: unknown",
                         "lineage: Staïs copied Dörpfeld's plan; shared origin",
                         "Held-out does not establish independence"):
            self.assertIn(expected, text)
        self.assertNotIn("## The check against an independent source", text)

    def test_cli_text_and_explain_do_not_promote_holdouts_to_independent(self):
        result = self.calibration()
        self.assert_exposure_report("\n".join(history.format_calibration(result)))
        text = history.explain(self.doc, self.geometry, result)
        self.assert_exposure_report(text)
        self.assertIn("0.006 m off", text)
        self.assertNotIn("0.01 m off", text)

    def test_calibrate_cli_writes_blindness_and_lineage_to_json(self):
        source, holdout, mapping, output = [self.d / name for name in
                                            ("scene.json", "holdout.json", "map.json", "calibration.json")]
        source.write_text(json.dumps(self.doc))
        holdout.write_text(json.dumps({"checks": [{"key": "width", "value": 20, "blind": False,
                                                  "blind_reason": "Quoted before freezing", "lineage": "Shared plan"}]}))
        mapping.write_text(json.dumps({"width": {"measure": "extent", "parts": "stylobate", "axis": "x",
                                                 "endpoints": "edge to edge"}}))
        args = build_parser().parse_args(["calibrate", str(source), "--holdout", str(holdout), "--map", str(mapping),
                                          "--json", str(output)])
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            self.assertEqual(studio.run(args), 0)
        result = json.loads(output.read_text())
        self.assertEqual(result["blindness"]["non-blind"]["checked"], 1)
        self.assertEqual(result["checks"][0]["lineage"], "Shared plan")
        self.assertIn("Non-blind: 1 of 1 checked inside", text.getvalue())

    def test_world_explain_uses_same_blindness_contract(self):
        child = self.d / "scene.json"
        child.write_text(json.dumps(self.doc))
        doc = {"format": "construct-world", "version": 1, "id": "report-world", "title": "Report world",
               "placements": [{"id": "temple", "construct": "scene.json"}]}
        geometry = world.compile_world(doc, str(self.d))
        self.assert_exposure_report(history.world_explain(doc, geometry, {}, self.calibration()))

    def test_legacy_calibration_explain_treats_absent_and_invalid_status_as_unknown(self):
        result = self.calibration()
        result.pop("blindness")
        for row in result["checks"]:
            row.pop("blind", None)
            row.pop("blindness", None)
            row.pop("lineage", None)
            row.pop("blind_reason", None)
        text = history.explain(self.doc, self.geometry, result)
        self.assertIn("Blind: 0 of 0 checked inside", text)
        self.assertIn("Non-blind: 0 of 0 checked inside", text)
        self.assertIn("Unknown: 3 of 5 checked inside", text)
        self.assertIn("reason: unknown; lineage: unknown", text)

    def test_imported_metadata_survives_split_calibration_and_json(self):
        source = {"id": "held", "kind": "report", "title": "Held-out survey", "rights": "reference_only"}
        check = {"key": "held-width", "value": 20, "unit": "m", "source": "held", "blind": False,
                 "blind_reason": "A build source quoted it", "lineage": "Shared original plan"}
        (self.d / "sources.json").write_text(json.dumps([source]))
        (self.d / "facts.json").write_text("[]")
        (self.d / "ground_truth.json").write_text(json.dumps({"checks": [check]}))
        imported = dossier.import_dossier(self.d)
        self.assertEqual(imported["holdout"]["checks"], [check])
        result = history.calibrate(self.doc, self.geometry, imported["holdout"], {
            "held-width": {"measure": "extent", "parts": "stylobate", "axis": "x", "endpoints": "edge to edge"}})
        row = json.loads(json.dumps(result))["checks"][0]
        for key in ("blind", "blind_reason", "lineage"):
            self.assertEqual(row[key], check[key])


class SelectedWorldExports(LocalScratch):
    def make_world(self, child=None):
        child = child or fixture()
        child["history"]["default"] = "now"
        (self.d / "child.json").write_text(json.dumps(child))
        doc = {"format": "construct-world", "version": 1, "id": "selected-world", "title": "Selected world",
               "history": {"periods": copy.deepcopy(child["history"]["periods"]), "default": "now"},
               "placements": [{"id": "gone", "construct": "child.json", "at": [-5, 0, 0], "periods": ["then"]},
                              {"id": "standing", "construct": "child.json", "at": [5, 0, 0]}]}
        path = self.d / "world.json"
        path.write_text(json.dumps(doc))
        return child, doc, path

    def exported_ids(self, path, fmt="glb", period=None):
        out = self.d / (path.stem + "-" + str(period) + "." + fmt)
        result = world.export(path, out, wire="none", period=period)
        if fmt == "glb":
            gltf, _ = export.read_glb(out.read_bytes())
            ids = {n["extras"]["construct"]["id"] for n in gltf["nodes"]
                   if "mesh" in n and "id" in n.get("extras", {}).get("construct", {})}
            return ids, result, gltf
        return {s[2:] for s in out.read_text().splitlines() if s.startswith("o ")}, result, None

    def test_glb_and_obj_select_world_period_and_it_drives_the_childs_period(self):
        child, doc, path = self.make_world()
        for fmt in ("glb", "obj"):
            for period in (None, "then", "now"):
                with self.subTest(format=fmt, period=period):
                    ids, result, gltf = self.exported_ids(path, fmt, period)
                    placements = {"gone", "standing"} if period == "then" else {"standing"}
                    # the world's period drives the child's own (finding 36): THEN shows the child's THEN parts
                    expected = {p + "/" + pid for p in placements for pid in kept_parts(child, period or "now")}
                    self.assertEqual(ids, expected)
                    self.assertEqual(result["parts"], len(expected))
                    self.assertEqual(result["placements"], len(placements))
                    self.assertEqual(result["period"], period or "now")
                    if gltf:
                        root = next(n for n in gltf["nodes"] if "world" in n.get("extras", {}).get("construct", {}))
                        self.assertEqual(root["extras"]["construct"]["world"]["period"], period or "now")
                        self.assertEqual({p["id"] for p in root["extras"]["construct"]["world"]["placements"]}, placements)

    def test_child_default_hypothesis_and_nested_world_default_are_selected(self):
        child = ruin()
        child["history"].update(default="then", default_hypothesis="steep")
        _, inner, inner_path = self.make_world(child)
        # make_world sets the child default to now; explicitly choose THEN to test competing lost roofs.
        child["history"]["default"] = "then"
        (self.d / "child.json").write_text(json.dumps(child))
        outer = {"format": "construct-world", "version": 1, "id": "outer", "title": "Outer",
                 "placements": [{"id": "district", "construct": inner_path.name}]}
        path = self.d / "outer.json"
        path.write_text(json.dumps(outer))
        for fmt in ("glb", "obj"):
            # the plain outer world shows the inner world's default (NOW), and so the child's NOW (finding 36)
            ids, _, _ = self.exported_ids(path, fmt)
            self.assertEqual(ids, {"district/standing/" + pid for pid in ("stylobate", "col-standing")})
            # in THEN the child's own default hypothesis (steep) decides which lost roof stands
            ids, _, _ = self.exported_ids(inner_path, fmt, "then")
            self.assertEqual({i for i in ids if i.startswith("standing/")},
                             {"standing/" + pid for pid in ("stylobate", "col-standing", "col-lost", "roof-steep")})

    def test_selection_does_not_reposition_parts_after_removing_an_absent_support(self):
        child, doc, path = self.make_world()
        child["parts"][1]["at"][1] = 8
        (self.d / "child.json").write_text(json.dumps(child))
        doc["placements"][1]["on"] = "gone/lost-front"
        path.write_text(json.dumps(doc))
        full, cache = world._compiled_all(doc, self.d, None, True)
        selected = world._export_selection(doc, full, path, cache, None, "now")
        before = {p["id"]: p["instances"] for p in full["parts"]}
        for part in selected["parts"]:
            self.assertEqual(part["instances"], before[part["id"]])
        self.assertEqual({p["id"] for p in selected["parts"]},
                         {"standing/" + pid for pid in kept_parts(child, "now")})

    def test_an_empty_period_exports_no_geometry(self):
        _, doc, path = self.make_world()
        doc["placements"] = doc["placements"][:1]
        path.write_text(json.dumps(doc))
        for fmt in ("glb", "obj"):
            ids, result, _ = self.exported_ids(path, fmt, "now")
            self.assertEqual(ids, set())
            self.assertEqual(result["parts"], 0)
            self.assertEqual(result["placements"], 0)

    def test_cli_unknown_world_period_is_a_diagnostic_not_an_export(self):
        _, _, path = self.make_world()
        out = self.d / "invalid.glb"
        args = build_parser().parse_args(["export", str(path), "--period", "missing", "--out", str(out)])
        message = io.StringIO()
        with contextlib.redirect_stderr(message):
            self.assertEqual(studio.run(args), 1)
        self.assertIn("no world period 'missing'", message.getvalue())
        self.assertFalse(out.exists())

    def test_absent_first_copy_does_not_remove_visible_copys_shared_artwork(self):
        from construct_hologram.test_export import art_scene
        (self.d / "art").mkdir()
        child = art_scene(self.d / "art", joint=True)
        # The artwork child need not have history.
        child_path = self.d / "art" / "scene.json"
        child_path.write_text(json.dumps(child))
        _, doc, path = self.make_world()
        for placement in doc["placements"]:
            placement["construct"] = "art/scene.json"
        path.write_text(json.dumps(doc))
        _, result, gltf = self.exported_ids(path)
        self.assertEqual(result["images"], 1)
        self.assertIsNotNone(gltf)
        assert gltf is not None
        self.assertTrue(gltf.get("images"))
        self.assertEqual(result["placements"], 1)


if __name__ == "__main__":
    unittest.main()
