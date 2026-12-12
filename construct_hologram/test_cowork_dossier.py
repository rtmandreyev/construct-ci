"""Regression coverage for dossier import findings 4–7 (no optional dependencies)."""

import contextlib
import io
import json
import math
from pathlib import Path
import tempfile
import unittest

from construct_hologram import dossier
from construct_hologram.__main__ import main


class DossierImportRegression(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent.parent)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.sources = [{"id": "plan", "kind": "drawing", "title": "Measured plan", "rights": "public_domain"},
                        {"id": "survey", "kind": "report", "title": "Survey", "rights": "public_domain"}]
        self.fact = {"key": "outline-length", "value": 50.0, "unit": "m", "source": "plan",
                     "certainty": "verified"}

    def run_import(self, facts=None, config=None, checks=None):
        (self.root / "sources.json").write_text(json.dumps(self.sources))
        (self.root / "facts.json").write_text(json.dumps(facts if facts is not None else [self.fact]))
        (self.root / "ground_truth.json").write_text(json.dumps({"checks": checks or []}))
        return dossier.import_dossier(self.root, config, no_holdout="unit test without independent evidence")

    def test_unknown_config_format_keys_and_shapes_fail_before_reading_dossier(self):
        bad = [([], "config"), (False, "config"), ({"format": "other"}, "config.format"),
               ({"version": 2}, "config.version"), ({"version": True}, "config.version"),
               ({"source_grade": {}}, "config.source_grade"),
               ({"holdout": {"source": []}}, "config.holdout.source"),
               ({"holdout": {"sources": "plan"}}, "config.holdout.sources"),
               ({"holdout": {"truth_checks": 0}}, "config.holdout.truth_checks"),
               ({"overrides": []}, "config.overrides"),
               ({"overrides": {"outline-length": {"bands_m": 1}}}, "bands_m"),
               ({"source_grades": {"plan": {"grade": "trace"}}}, "grade"),
               ({"source_grades": {"plan": {"reason": "why"}}}, "grade"),
               ({"overrides": {"outline-length": {"band_m": True}}}, "band_m"),
               ({"overrides": {"outline-length": {"band_m": -1}}}, "band_m"),
               ({"overrides": {"outline-length": {"band_m": math.nan}}}, "band_m"),
               ({"overrides": {"outline-length": {"reading_tolerance": math.inf}}}, "reading_tolerance"),
               ({"source_grades": {"plan": {"grade": "traced", "reason": ""}}}, "reason")]
        for config, message in bad:
            with self.subTest(config=config), self.assertRaisesRegex(dossier.DossierError, message):
                dossier.import_dossier(self.root / "does-not-exist", config)

    def test_schema_is_json_serializable_and_accepts_documented_config(self):
        schema = json.loads(json.dumps(dossier.config_schema()))
        self.assertFalse(schema["additionalProperties"])
        self.assertFalse(schema["properties"]["holdout"]["additionalProperties"])
        config = {"format": "construct-dossier-import", "version": 1,
                  "qualifiers": ["option"], "holdout": {"truth_checks": True, "keys": [], "patterns": [],
                      "sources": [], "note_words": [], "keep": []},
                  "source_grades": {"plan": {"grade": "traced", "reason": "read from measured drawing"}},
                  "overrides": {"outline-length": {"grade": "traced", "reason": "plan reading",
                      "quantity": "outline-length", "reading_tolerance": 0.02,
                      "reconstructed_outline": True, "band_m": 0.1, "band_reason": "build-source spread"}}}
        result = self.run_import(config=config)
        self.assertEqual(result["facts"][0]["grade"], "traced")
        self.assertEqual(result["facts"][0]["band"], 0.5)
        self.run_import(config={})  # pre-versioned configs remain valid

    def test_cli_rejects_bad_config_without_writing_build(self):
        (self.root / "config.json").write_text('{"format": "unrecognized"}')
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main(["dossier", "import", str(self.root), "--config", str(self.root / "config.json"),
                                "--build", str(self.root / "build"), "--holdout", str(self.root / "heldout.json")])
        self.assertEqual(code, 1)
        self.assertIn("config.format", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())
        self.assertFalse((self.root / "build").exists())

    def test_explicit_fact_grade_and_traced_certainty_ignore_free_note(self):
        for fields in ({"grade": "traced", "grade_reason": "a reading of the outline"}, {"certainty": "traced"}):
            for note in ("not a dimension printed on the plate", "derived from other figures", "a conjectural restoration"):
                with self.subTest(fields=fields, note=note):
                    result = self.run_import([dict(self.fact, **fields, note=note)])
                    self.assertEqual(result["facts"][0]["grade"], "traced")
                    self.assertEqual(result["report"]["note_driven_grades"], [])

    def test_config_grade_precedence_and_invalid_fact_grades(self):
        config = {"source_grades": {"plan": {"grade": "analogy"}},
                  "overrides": {"outline-length": {"grade": "verified", "reason": "direct measurement"}}}
        result = self.run_import([dict(self.fact, grade="traced", note="derived from other figures")], config)
        self.assertEqual(result["facts"][0]["grade"], "verified")
        self.assertEqual(result["report"]["note_driven_grades"], [])
        config.pop("overrides")
        self.assertEqual(self.run_import(config=config)["facts"][0]["grade"], "analogy")
        self.assertEqual(self.run_import([dict(self.fact, grade="traced")], config)["facts"][0]["grade"], "traced")
        with self.assertRaisesRegex(dossier.DossierError, "grade"):
            self.run_import([dict(self.fact, grade="invented")])

    def test_legacy_note_driven_downgrades_and_upgrades_are_reported(self):
        for kind, note, old, new in (("report", "derived from other figures", "verified", "inferred"),
                                     ("reconstruction", "measured on the surviving shaft", "traced", "verified")):
            with self.subTest(kind=kind):
                self.sources[0]["kind"] = kind
                result = self.run_import([dict(self.fact, note=note)])
                change, = result["report"]["note_driven_grades"]
                self.assertEqual((change["key"], change["from"], change["to"]), ("outline-length", old, new))
                self.assertIn("legacy note-driven grade", "\n".join(dossier.summary(result)))
                self.assertIn("set an explicit grade", "\n".join(result["report"]["warnings"]))

    def test_reading_tolerance_is_used_in_native_units_instead_of_assumption(self):
        for unit, value, tolerance in (("m", 50, 0.003), ("cm", 5000, 0.3), ("mm", 50000, 3)):
            for field in ("tolerance", "reading_tolerance"):
                with self.subTest(unit=unit, field=field):
                    result = self.run_import([dict(self.fact, unit=unit, value=value, **{field: tolerance})])
                    fact, = result["facts"]
                    self.assertAlmostEqual(fact["band"], tolerance)
                    self.assertIn("stated reading tolerance", fact["band_basis"])
                    if field == "tolerance":
                        self.assertEqual(fact["dossier_tolerance"], tolerance)
                    self.assertNotIn("reading_tolerance", fact)

    def test_stated_note_precision_and_config_tolerance_are_respected(self):
        fact = dict(self.fact, note="reading uncertainty ±0.03 m", tolerance=0.001)
        self.assertEqual(self.run_import([fact])["facts"][0]["band"], 0.03)
        config = {"overrides": {"outline-length": {"reading_tolerance": 0.07}}}
        self.assertEqual(self.run_import([fact], config)["facts"][0]["band"], 0.07)
        for bad in (-0.01, True, "0.01", math.nan):
            with self.subTest(bad=bad), self.assertRaises(dossier.DossierError):
                self.run_import([dict(self.fact, reading_tolerance=bad)])

    def test_tolerance_is_not_erased_by_spread_or_override_after_key_rename(self):
        facts = [dict(self.fact, tolerance=0.2), dict(self.fact, source="survey", value=50.02, tolerance=0.3)]
        config = {"overrides": {"outline-length": {"band_m": 0.01, "band_reason": "explicit test"}}}
        result = self.run_import(facts, config)
        self.assertEqual([f["band"] for f in result["facts"]], [0.2, 0.3])
        self.assertTrue(all("explicit test" in f["band_basis"] for f in result["facts"]))
        result = self.run_import(facts)
        self.assertEqual([f["band"] for f in result["facts"]], [0.2, 0.3])

    def test_reconstructed_floor_does_not_depend_on_grade_reason_or_override(self):
        for marker in ({"reconstructed_outline": True, "grade": "traced"}, {"grade": "analogy"}):
            with self.subTest(marker=marker):
                fact = dict(self.fact, **marker, grade_reason="reading on plate III", tolerance=0.001)
                config = {"overrides": {"outline-length": {"band_m": 0.01}}}
                output = self.run_import([fact], config)["facts"][0]
                self.assertEqual(output["band"], 0.5)
                self.assertIn("provisional floor, not yet calibrated", output["band_basis"])
                self.assertNotIn("reconstructed_outline", output)

    def test_floor_preserves_wider_bands_and_units_and_does_not_use_holdout(self):
        fact = dict(self.fact, grade="traced", reconstructed_outline=True, tolerance=0.003)
        checks = [{"key": "outline-length", "value": 5000, "unit": "m", "source": "survey"}]
        facts = [fact, dict(fact, source="survey", value=5000)]
        result = self.run_import(facts, checks=checks)
        self.assertEqual(len(result["facts"]), 1)
        self.assertEqual(result["facts"][0]["band"], 0.5)
        for unit, value, tolerance, expected in (("m", 50, 0.8, 0.8), ("cm", 5000, 0.3, 50), ("mm", 50000, 3, 500)):
            with self.subTest(unit=unit):
                output = self.run_import([dict(fact, unit=unit, value=value, tolerance=tolerance)])["facts"][0]
                self.assertEqual(output["band"], expected)
                self.assertIn("provisional floor, not yet calibrated", output["band_basis"])

    def test_floor_from_source_config_and_legacy_reconstruction_is_not_reason_dependent(self):
        config = {"source_grades": {"plan": {"grade": "traced", "reason": "plate reading",
                                              "reconstructed_outline": True}}}
        output = self.run_import([dict(self.fact, tolerance=0.001)], config)["facts"][0]
        self.assertEqual(output["band"], 0.5)
        output = self.run_import([dict(self.fact, note="reconstructed outline on plate III", tolerance=0.001)])["facts"][0]
        self.assertEqual(output["band"], 0.5)
        self.assertIn("provisional floor, not yet calibrated", output["band_basis"])

    def test_written_report_keeps_legacy_warning_and_imported_floor(self):
        self.sources[0]["kind"] = "report"
        facts = [dict(self.fact, note="derived from other figures"),
                 dict(self.fact, key="reconstructed-span", grade="traced", reconstructed_outline=True, tolerance=0.001)]
        result = self.run_import(facts)
        dossier.write(result, self.root / "build", self.root / "heldout.json")
        saved = json.loads((self.root / "build" / "facts.json").read_text())
        self.assertEqual(saved[1]["band"], 0.5)
        self.assertIn("provisional floor, not yet calibrated", saved[1]["band_basis"])
        report = json.loads((self.root / "build" / "import-report.json").read_text())
        self.assertEqual(report["note_driven_grades"][0]["to"], "inferred")
        self.assertIn("legacy note-driven grade", "\n".join(report["warnings"]))
        self.assertEqual(dossier.check_build([self.root / "build"], self.root / "heldout.json"), [])

    def test_floor_never_sets_an_inequality_value(self):
        result = self.run_import([dict(self.fact, key="outline-upper-bound", grade="analogy", reconstructed_outline=True)])
        self.assertEqual(result["facts"][0]["bound"], "upper")
        self.assertNotIn("band", result["facts"][0])


if __name__ == "__main__":
    unittest.main()
