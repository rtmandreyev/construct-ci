"""Findings 28-30 from the Parthenon run on Gemini 4 Hydrogen: import and schema agree on a dossier's own grade,
rejections name the allowed values with an example, and raw held-out material in the dossier is said."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from . import diagnose, dossier, scene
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


if __name__ == "__main__":
    unittest.main()
