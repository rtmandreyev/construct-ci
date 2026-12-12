"""Findings 14–16: strict native calibration diagnostics, propagated bands and source-aware reports."""

import contextlib
import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from construct_hologram import history, scene, studio
from construct_hologram.__main__ import build_parser
from construct_hologram.test_history import ruin


ROOT = Path(__file__).resolve().parents[1]


def extent(**fields):
    return dict(measure="extent", parts="stylobate", axis="x", endpoints="west edge to east edge", **fields)


class CalibrationMapValidation(unittest.TestCase):
    def setUp(self):
        self.doc = ruin()
        self.geometry = scene.compile_scene(self.doc)
        self.holdout = {"checks": [{"key": "check", "value": 20, "unit": "m"}]}

    def invalid(self, mapping, message, holdout=None):
        with self.assertRaises(scene.SceneError) as caught:
            history.calibrate(self.doc, self.geometry, self.holdout if holdout is None else holdout, mapping)
        self.assertIn(message, str(caught.exception))
        self.assertIn("docs/HISTORICAL.md", str(caught.exception))

    def test_extent_count_and_level_require_a_glob_not_parts_lists(self):
        for measure in ("extent", "count", "level"):
            for parts in ([], ["stylobate"], {}, None, 2, True, ""):
                entry = {"measure": measure, "parts": parts, "endpoints": "the measured span"}
                if measure == "extent":
                    entry["axis"] = "x"
                with self.subTest(measure=measure, parts=parts):
                    self.invalid({"check": entry}, "requires one nonempty part glob string")

    def test_distance_requires_two_strings_not_any_other_arity_or_shape(self):
        for parts in ("ab", {}, None, True, 2, [], ["a"], ["a", "b", "c"], ["a", 2], ["", "b"], [["a"], "b"]):
            with self.subTest(parts=parts):
                self.invalid({"check": {"measure": "distance", "parts": parts, "endpoints": "axis to axis"}},
                             "distance requires exactly two")

    def test_root_entry_measure_and_unknown_keys_are_strict(self):
        for mapping, message in (([], "expected an object"), (None, "expected an object"),
                                 ({"check": []}, "measurement object"), ({"check": None}, "measurement object"),
                                 ({"check": {}}, ".measure"), ({"check": {"measure": []}}, ".measure"),
                                 ({"check": {"measure": "extnet"}}, ".measure"),
                                 ({"check": dict(extent(), axes="x")}, "axes"),
                                 ({"typo": extent()}, "unknown check key")):
            with self.subTest(mapping=mapping):
                self.invalid(mapping, message)

    def test_wrong_field_types_enums_and_negative_or_nonfinite_numbers(self):
        for field, values in {"axis": [[], 1, None, "w"], "period": [[], 1, None, "future"],
                              "endpoints": [[], True, None, ""], "unbuilt": [True, [], ""],
                              "band_m": [True, "0.1", [], -1, float("nan"), float("inf")],
                              "less": [True, "1", {}, -1, float("nan")],
                              "band_fact": [[], 1, "missing"], "band_from": [[], 1, "missing"]}.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    self.invalid({"check": dict(extent(), **{field: value})}, field)
        for edge in ([], None, "side"):
            self.invalid({"check": {"measure": "level", "parts": "stylobate", "edge": edge}}, ".edge")
        missing_axis = extent()
        del missing_axis["axis"]
        self.invalid({"check": missing_axis}, ".axis")
        self.invalid({"check": extent(band_m=0.1, band_from="stylobate")}, "only one band source")

    def test_inapplicable_keys_and_bad_not_built_are_not_silently_ignored(self):
        for entry in ({"measure": "count", "parts": "*", "band_m": 1},
                      {"measure": "level", "parts": "*", "axis": "y"},
                      {"measure": "distance", "parts": ["a", "b"], "band_from": "stylobate"},
                      {"measure": "not_built", "why": "not modelled", "parts": "*"}):
            self.invalid({"check": entry}, "unknown or inapplicable keys")
        self.invalid({"check": {"measure": "not_built"}}, ".why")
        self.invalid({"check": {"measure": "not_built", "why": False}}, ".why")

    def test_holdout_wrong_shapes_and_bad_numeric_types_fail_cleanly(self):
        for holdout in ([], {"checks": {}}, {"checks": [None]}, {"checks": [{"key": []}]},
                        {"checks": [{"key": "check", "value": True}]},
                        {"checks": [{"key": "check", "value": 20, "unit": []}]},
                        {"checks": [{"key": "check", "value": 20, "unit": "ft"}]},
                        {"checks": [{"key": "check", "value": 20, "tolerance": -1}]},
                        {"checks": self.holdout["checks"] * 2}):
            with self.subTest(holdout=holdout):
                self.invalid({"check": extent()}, "holdout.checks", holdout)

    def test_count_units_and_fractional_values_cannot_be_mixed_with_lengths(self):
        count_map = {"check": {"measure": "count", "parts": "*", "endpoints": "standing copies"}}
        self.invalid(count_map, "count requires")
        for value in (-1, 1.5):
            self.invalid(count_map, "count requires", {"checks": [{"key": "check", "value": value, "unit": "count"}]})
        self.invalid({"check": extent()}, "truth unit count", {"checks": [{"key": "check", "value": 2, "unit": "count"}]})

    def test_missing_endpoints_unbuilt_not_built_and_absent_parts_are_reported_not_counted(self):
        checks = [{"key": key, "value": 20, "unit": "m"} for key in ("missing", "no-endpoints", "partial", "omitted", "empty")]
        without = extent()
        del without["endpoints"]
        mapping = {"no-endpoints": without, "partial": extent(unbuilt="the cross"),
                   "omitted": {"measure": "not_built", "why": "not researched"}, "empty": dict(extent(), parts="absent-*")}
        report = history.calibrate(self.doc, self.geometry, {"checks": checks}, mapping)
        self.assertEqual(report["checked"], 0)
        self.assertEqual([r["status"] for r in report["checks"]], ["unmapped", "unmapped: the map names no endpoints for this check",
                         "not checked: the construct does not build the cross", "not built: not researched", "no parts"])

    def test_native_cli_errors_have_actionable_paths_and_no_tracebacks(self):
        scratch = ROOT / ".local" / "tmp"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch, prefix="calibration-validation-") as directory:
            directory = Path(directory)
            source, holdout, mapping = [directory / name for name in ("scene.json", "holdout.json", "map.json")]
            source.write_text(json.dumps(self.doc))
            holdout.write_text(json.dumps(self.holdout))
            cases = [(dict(extent(), parts=["stylobate"]), "glob string"),
                     ({"measure": "distance", "parts": ["a"], "endpoints": "axis to axis"}, "exactly two")]
            for entry, message in cases:
                mapping.write_text(json.dumps({"check": entry}))
                proc = subprocess.run([sys.executable, "-m", "construct_hologram", "calibrate", str(source),
                                       "--holdout", str(holdout), "--map", str(mapping)], cwd=ROOT,
                                      capture_output=True, text=True)
                self.assertEqual(proc.returncode, 1, proc.stderr)
                self.assertIn("error: calibration map['check'].parts", proc.stderr)
                self.assertIn(message, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertEqual(proc.stdout, "")


    def test_native_cli_malformed_auxiliary_json_names_the_input_without_traceback(self):
        scratch = ROOT / ".local" / "tmp"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            source, holdout, mapping = [Path(directory) / name for name in ("scene.json", "holdout.json", "map.json")]
            source.write_text(json.dumps(self.doc))
            for malformed, kind in ((mapping, "map"), (holdout, "holdout")):
                holdout.write_text(json.dumps(self.holdout))
                mapping.write_text(json.dumps({"check": extent()}))
                malformed.write_text('{"check":')
                proc = subprocess.run([sys.executable, "-m", "construct_hologram", "calibrate", str(source),
                                       "--holdout", str(holdout), "--map", str(mapping)], cwd=ROOT,
                                      capture_output=True, text=True)
                self.assertEqual(proc.returncode, 1)
                self.assertIn("error: calibration " + kind, proc.stderr)
                self.assertIn(str(malformed), proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertEqual(proc.stdout, "")


class CalibrationUncertainty(unittest.TestCase):
    def setUp(self):
        self.doc = ruin()
        self.doc["parts"][0]["history"]["band_m"] = 0.1

    def result(self, entry=None, value=20.0, unit="m", tolerance=0.0, doc=None, **metadata):
        doc = doc or self.doc
        return history.calibrate(doc, scene.compile_scene(doc), {"checks": [dict(key="check", value=value, unit=unit,
                                 tolerance=tolerance, **metadata)]}, {"check": entry or extent()})

    def row(self, **kwargs):
        return self.result(**kwargs)["checks"][0]

    def endpoints_doc(self):
        doc = ruin()
        doc["history"].pop("hypotheses")
        doc["parts"] = []
        for key, x, band in (("span-left", -9, 0.1), ("span-right", 9, 0.2), ("span-middle", 0, 5)):
            doc["parts"].append({"id": key, "role": "mass", "shape": {"type": "box", "size": [2, 1, 2]},
                                 "at": [x, 0.5, 0], "certainty": "inferred", "stage": 0,
                                 "history": {"state": "surviving", "band_m": band}})
        return doc

    def test_missing_explicit_band_from_uncertainty_is_printed_not_hidden(self):
        result = self.result(doc=ruin(), entry=dict(extent(), band_from="stylobate"))
        row = result["checks"][0]
        self.assertEqual(row["construct_band"], 0)
        self.assertTrue(row["band_basis"].startswith("none"))
        self.assertIn("requested by band_from stylobate", row["band_basis"])
        self.assertIn("no band_m", "\n".join(history.format_calibration(result)))
        self.assertIn("Uncertainty: none", history.explain(ruin(), scene.compile_scene(ruin()), result))

    def test_extent_aggregates_two_endpoints_not_maximum_or_interior_bands(self):
        row = self.row(doc=self.endpoints_doc(), entry=dict(extent(), parts="span-*"), value=20.25)
        self.assertAlmostEqual(row["construct_band"], 0.3)
        self.assertTrue(row["inside"])
        self.assertEqual([c["part"] for c in row["endpoint_bands"]], ["span-left", "span-right"])
        self.assertIn("sum of the endpoint bands", row["band_basis"])

    def test_single_part_band_is_not_doubled_but_two_repeated_endpoints_are(self):
        self.assertEqual(self.row()["construct_band"], 0.1)
        doc = self.endpoints_doc()
        doc["parts"] = doc["parts"][:1]
        doc["parts"][0]["repeat"] = {"count": 2, "step": {"at": [18, 0, 0]}}
        row = self.row(doc=doc, entry=dict(extent(), parts="span-*"))
        self.assertAlmostEqual(row["construct_band"], 0.2)
        self.assertEqual(len(row["endpoint_bands"]), 2)

    def test_each_endpoint_falls_back_to_its_own_basis_and_ties_use_larger_band(self):
        doc = self.endpoints_doc()
        del doc["parts"][0]["history"]["band_m"]
        doc["parts"][0]["basis"] = ["left-reading"]
        doc["facts"].append({"key": "left-reading", "value": 2, "unit": "m", "band": 0.3, "certainty": "inferred"})
        tied = copy.deepcopy(doc["parts"][1])
        tied["id"] = "span-right-tied"
        tied["history"]["band_m"] = 0.4
        doc["parts"].append(tied)
        row = self.row(doc=doc, entry=dict(extent(), parts="span-*"))
        self.assertAlmostEqual(row["construct_band"], 0.7)
        self.assertEqual(row["endpoint_bands"][0]["basis"], "its basis facts' bands")

    def test_level_propagates_ground_and_named_edge(self):
        doc = self.endpoints_doc()
        doc["parts"][1]["at"][1] = 10.5
        for edge, value in (("top", 11), ("bottom", 10)):
            row = self.row(doc=doc, entry={"measure": "level", "parts": "span-right", "edge": edge,
                                         "endpoints": "ground to the named edge"}, value=value)
            self.assertAlmostEqual(row["construct_band"], 5.2)  # tied ground endpoint takes the larger band
            self.assertAlmostEqual(row["construct"], value)

    def test_explicit_whole_measurement_map_band_overrides_endpoint_propagation(self):
        row = self.row(doc=self.endpoints_doc(), entry=dict(extent(band_m=0.07), parts="span-*"))
        self.assertEqual(row["construct_band"], 0.07)
        self.assertEqual(row["endpoint_bands"], [])
        self.assertEqual(self.row(entry=extent(band_from="stylobate"))["construct_band"], 0.1)

    def distance(self, **fields):
        return dict(measure="distance", parts=["col-standing", "col-lost"], axis="x", endpoints="first column axes", **fields)

    def test_distance_never_inherits_column_size_or_diameter_bands(self):
        self.doc["parts"][1]["history"]["band_m"] = 100
        row = self.row(entry=self.distance(), value=6.16)
        self.assertEqual(row["construct_band"], 0)
        self.assertFalse(row["inside"])
        self.assertIn("dedicated spacing", row["band_basis"])
        report = self.result(entry=self.distance(), value=6.16)
        self.assertIn("diameter bands are not position bands", "\n".join(history.format_calibration(report)))

    def test_distance_explicit_one_percent_spacing_band_fails_2_7_percent_misfit(self):
        # A broad shaft-size band used to hide this roughly 2.7% spacing discrepancy.
        self.doc["parts"][1]["history"]["band_m"] = 0.5
        row = self.row(entry=self.distance(band_m=0.06), value=6.166)
        self.assertAlmostEqual(row["construct"], 6)
        self.assertEqual(row["construct_band"], 0.06)
        self.assertFalse(row["inside"])

    def test_distance_dedicated_fact_converts_units_and_never_uses_fact_value_as_construct(self):
        self.doc["facts"].append({"key": "front-spacing", "value": 999, "unit": "cm", "band": 6,
                                   "certainty": "inferred", "band_basis": "1% registered spacing band"})
        row = self.row(entry=self.distance(band_fact="front-spacing"), value=616.6, unit="cm", tolerance=0.1)
        self.assertAlmostEqual(row["construct"], 600)
        self.assertAlmostEqual(row["construct_band"], 6)
        self.assertAlmostEqual(row["band"], 6.1)
        self.assertFalse(row["inside"])
        self.assertIn("front-spacing", row["band_basis"])
        self.assertIn("1% registered spacing band", row["band_basis"])
        self.doc["facts"][-1]["unit"] = "count"
        with self.assertRaises(scene.SceneError):
            self.row(entry=self.distance(band_fact="front-spacing"))

    def test_truth_units_and_tolerance_are_reflected_in_json_and_all_printed_effective_bands(self):
        for unit, scale in history.LENGTH_SCALE.items():
            with self.subTest(unit=unit):
                row = self.row(value=20.14 / scale, unit=unit, tolerance=0.05 / scale)
                self.assertTrue(row["inside"])
                self.assertAlmostEqual(row["construct"], 20 / scale)
                self.assertAlmostEqual(row["band"], 0.15 / scale)
                self.assertEqual(row["effective_band"], row["band"])
                self.assertAlmostEqual(row["band_components"]["construct"] + row["band_components"]["truth_tolerance"], row["band"])
                self.assertEqual(row["band_components"]["unit"], unit)
        report = self.result(value=20.14, tolerance=0.05)
        for text in ("\n".join(history.format_calibration(report)), history.explain(self.doc, scene.compile_scene(self.doc), report)):
            self.assertIn("band ±0.15 m (construct 0.1 + truth tolerance 0.05)", text)

    def test_count_remains_exact_even_with_truth_tolerance(self):
        entry = {"measure": "count", "parts": "col-standing", "period": "now", "endpoints": "standing columns"}
        row = self.row(entry=entry, value=4, unit="count", tolerance=100)
        self.assertEqual(row["construct"], 3)
        self.assertEqual(row["truth_tolerance"], 100)
        self.assertEqual(row["band"], 0)
        self.assertEqual(row["band_components"]["truth_tolerance"], 0)
        self.assertFalse(row["inside"])

    def test_distance_axis_projection_and_euclidean_default(self):
        doc = self.endpoints_doc()
        doc["parts"][1]["at"] = [-6, 4.5, 0]
        entry = {"measure": "distance", "parts": ["span-left", "span-right"], "endpoints": "centres", "band_m": 0.1}
        self.assertAlmostEqual(self.row(doc=doc, entry=entry, value=5)["construct"], 5)
        entry["axis"] = "x"
        self.assertAlmostEqual(self.row(doc=doc, entry=entry, value=3)["construct"], 3)

    def test_extent_less_is_metres_even_when_truth_is_centimetres(self):
        row = self.row(entry=extent(less=0.5), value=1950, unit="cm")
        self.assertAlmostEqual(row["construct"], 1950)
        self.assertTrue(row["inside"])

    def test_source_identity_lineage_blindness_and_small_difference_survive_json_and_reports(self):
        report = self.result(value=20.006, source="stais-plate-1900", blind=True, blind_reason="sealed extraction",
                             lineage="Staïs copied Dörpfeld's earlier plan")
        row = json.loads(json.dumps(report))["checks"][0]
        self.assertAlmostEqual(row["difference"], -0.006)
        self.assertEqual(row["source"], "stais-plate-1900")
        for text in ("\n".join(history.format_calibration(report)), history.explain(self.doc, scene.compile_scene(self.doc), report)):
            self.assertIn("Source: stais-plate-1900", text)
            self.assertIn("Blindness: blind", text)
            self.assertIn("Staïs copied Dörpfeld's earlier plan", text)
            self.assertIn("0.006", text)
            self.assertNotIn("0.01 m off", text)
        tiny = self.row(value=20.000006)
        self.assertNotEqual(tiny["difference"], 0)
        self.assertAlmostEqual(tiny["difference"], -0.000006)

    def test_native_cli_json_matches_printed_total_and_components(self):
        scratch = ROOT / ".local" / "tmp"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch, prefix="calibration-output-") as directory:
            directory = Path(directory)
            for name, data in (("scene.json", self.doc), ("holdout.json", {"checks": [{"key": "check", "value": 20.14,
                                   "unit": "m", "tolerance": 0.05}]}), ("map.json", {"check": extent()})):
                (directory / name).write_text(json.dumps(data))
            output = directory / "calibration.json"
            args = build_parser().parse_args(["calibrate", str(directory / "scene.json"), "--holdout", str(directory / "holdout.json"),
                                             "--map", str(directory / "map.json"), "--json", str(output)])
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                self.assertEqual(studio.run(args), 0)
            row = json.loads(output.read_text())["checks"][0]
            self.assertAlmostEqual(row["band"], 0.15)
            self.assertEqual(row["band_components"], {"construct": 0.1, "truth_tolerance": 0.05, "unit": "m"})
            self.assertIn("band ±0.15 m (construct 0.1 + truth tolerance 0.05)", text.getvalue())


if __name__ == "__main__":
    unittest.main()
