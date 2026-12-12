"""Finding 13: the sealed critic gets citations and graded scene facts, bounded without silent loss."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from construct_hologram import critic, scene, world
from construct_hologram.test_history import ruin

TMP = Path(__file__).resolve().parent.parent / ".local" / "tmp"


def packet_doc(brief):
    return {"title": "A ruin", "scene_sha256": "a" * 64, "request": "Then and now", "identity": [],
            "pairs": [], "renders": [], "history": brief}


def evidence_scene():
    doc = ruin()
    doc["sources"][0].update(ref="Excavations, vol. II, plate 3", date="1900")
    doc["facts"][0].update(grade="verified", grade_reason="Measured on surviving foundations", band=0.05,
                            band_basis="Stated survey precision")
    doc["facts"].append({"key": "roof-span", "value": 8.0, "unit": "m", "certainty": "inferred",
                         "grade": "traced", "grade_reason": "Read from the plan, not a printed measurement",
                         "source": "plan", "tolerance": 0.08, "band": 0.08, "band_basis": "Reading precision",
                         "note": "Measured between the outside faces"})
    doc["parts"][3]["basis"] = ["roof-span"]
    return doc


class CriticProvenance(unittest.TestCase):
    def test_citations_facts_and_explicit_grades_reach_markdown(self):
        doc = evidence_scene()
        self.assertEqual(scene.validate(doc), [])
        before = copy.deepcopy(doc)
        brief = critic.history_brief(doc, scene.compile_scene(doc))
        self.assertEqual(doc, before)
        self.assertEqual(brief["sources"], doc["sources"])
        self.assertEqual(brief["facts"], doc["facts"])
        self.assertEqual(brief["omitted"], {})
        roof = next(r for r in brief["reconstructed"] if r["parts"] == ["roof-flat"])
        self.assertEqual(roof["basis"], ["roof-span"])
        self.assertEqual(roof["source"], "plan")
        self.assertEqual(roof["certainty"], {"size": "traced", "shape": "analogy"})
        text = critic.packet_text(packet_doc(brief))
        for expected in ('Excavation plan, 1900', 'Excavations, vol. II, plate 3', '"kind": "drawing"',
                         '"date": "1900"', '"key": "roof-span"', '"value": 8.0', '"unit": "m"',
                         '"certainty": "inferred"', '"grade": "traced"', '"source": "plan"',
                         '"tolerance": 0.08', 'Reading precision', '"band_m": 0.05',
                         'a lower pitch from the cornice blocks', '"strength": "same_building"'):
            self.assertIn(expected, text)
        self.assertNotIn("TRUNCATED", text)

    def test_missing_dates_refs_and_import_grades_are_not_invented(self):
        doc = ruin()
        doc["facts"].extend([{"key": "no-foundation", "value": False, "certainty": "user_supplied"},
                             {"key": "offset", "value": 0, "unit": "m", "certainty": "inferred"}])
        brief = critic.history_brief(doc, scene.compile_scene(doc))
        report = next(s for s in brief["sources"] if s["id"] == "report")
        self.assertNotIn("date", report)
        self.assertNotIn("ref", report)
        self.assertTrue(all("grade" not in f for f in brief["facts"]))
        self.assertIs(brief["facts"][-2]["value"], False)
        self.assertEqual(brief["facts"][-1]["value"], 0)
        text = critic.packet_text(packet_doc(brief))
        self.assertIn('"value": false', text)
        self.assertIn('"value": 0', text)
        self.assertIn("absent grades are not inferred", text)

    def test_large_bibliography_facts_and_part_groups_have_exact_omission_counts(self):
        doc = evidence_scene()
        geo = scene.compile_scene(doc)
        # The briefing is independently budgeted even when the input is already compiled/validated elsewhere.
        doc["sources"] = [dict(doc["sources"][0], id="source-%d" % i, title="計画" * 150) for i in range(256)]
        doc["facts"] = [dict(doc["facts"][-1], key="fact-%d" % i, note="é" * 600) for i in range(256)]
        template = doc["parts"][3]
        doc["parts"] = [dict(template, id="roof-%d" % i, basis=["fact-%d" % i]) for i in range(256)]
        geo["history"]["parts"] = {p["id"]: {"rank": 3, "sources": ["source-0"]} for p in doc["parts"]}
        original = copy.deepcopy(doc)
        brief = critic.history_brief(doc, geo)
        self.assertLessEqual(len(json.dumps(brief, ensure_ascii=False).encode("utf-8")), critic.HISTORY_BRIEF_MAX_BYTES)
        for key in ("sources", "facts", "reconstructed"):
            self.assertGreater(len(brief[key]), 0)
            self.assertEqual(brief["omitted"][key], 256 - len(brief[key]))
        self.assertEqual(doc, original)
        self.assertEqual(critic.history_brief(doc, geo), brief)  # deterministic, never sampled
        self.assertEqual(critic._bounded_history(brief), brief)  # text rendering does not double-count omissions
        for fact in brief["facts"]:
            self.assertIn(fact, doc["facts"])
        text = critic.packet_text(packet_doc(brief))
        self.assertIn("TRUNCATED provenance", text)
        self.assertIn(json.dumps(brief["omitted"], ensure_ascii=False), text)
        self.assertIn("do not treat omitted evidence as absent", text)
        provenance = text.split("## The provenance pass", 1)[1]
        self.assertLess(len(provenance.encode("utf-8")), critic.HISTORY_BRIEF_MAX_BYTES + 2500)

    def test_oversized_record_is_omitted_whole_but_does_not_hide_later_records(self):
        doc = evidence_scene()
        geo = scene.compile_scene(doc)
        large_source = dict(doc["sources"][0], title="大" * critic.HISTORY_BRIEF_MAX_BYTES)
        large_fact = dict(doc["facts"][0], value="大" * critic.HISTORY_BRIEF_MAX_BYTES)
        doc["sources"].insert(0, large_source)
        doc["facts"].insert(0, large_fact)
        brief = critic.history_brief(doc, geo)
        self.assertNotIn(large_source, brief["sources"])
        self.assertNotIn(large_fact, brief["facts"])
        self.assertIn(doc["sources"][-1], brief["sources"])
        self.assertIn(doc["facts"][-1], brief["facts"])
        self.assertEqual(brief["omitted"], {"sources": 1, "facts": 1})
        self.assertLessEqual(len(json.dumps(brief, ensure_ascii=False).encode("utf-8")), critic.HISTORY_BRIEF_MAX_BYTES)

    def test_packet_text_also_bounds_unbudgeted_legacy_briefs(self):
        doc = ruin()
        brief = critic.history_brief(doc, scene.compile_scene(doc))
        brief.pop("omitted")
        brief.pop("budget_bytes")
        brief["facts"] *= 1000
        before = copy.deepcopy(brief)
        text = critic.packet_text(packet_doc(brief))
        self.assertEqual(brief, before)
        self.assertIn("TRUNCATED provenance", text)
        self.assertLess(len(text.split("## The provenance pass", 1)[1].encode("utf-8")),
                        critic.HISTORY_BRIEF_MAX_BYTES + 2500)

    def test_packet_json_and_markdown_use_the_same_evidence_without_authoring_history(self):
        doc = evidence_scene()
        doc["authoring"] = {"tier": "masterpiece", "research": "done", "sources": ["plan"],
                            "next": ["AUTHOR-PRIVATE-NEXT"]}
        TMP.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TMP) as directory:
            path = Path(directory, "scene.json")
            path.write_text(json.dumps(doc), encoding="utf-8")
            out = Path(directory, "packet")
            # Build and serialize the real scene. Only browser image capture is isolated for this fast regression.
            with patch("construct_hologram.render.review", return_value=[]), \
                    patch("construct_hologram.render.stills", return_value=[]):
                pk = critic.packet(path, out, summary=False)
            self.assertEqual(json.loads((out / "packet.json").read_text(encoding="utf-8")), pk)
            text = (out / "packet.md").read_text(encoding="utf-8")
            self.assertEqual(text, critic.packet_text(pk))
            self.assertIn("Excavations, vol. II, plate 3", text)
            self.assertIn('"grade": "traced"', text)
            self.assertNotIn("AUTHOR-PRIVATE-NEXT", text)
            self.assertNotIn("authoring", pk["history"])


class InferredFaces(unittest.TestCase):
    """Prague (finding 8): the critic is told which faces no photograph shows, so a guessed front is never judged as
    researched; for a world, per construct it places."""

    def test_the_packet_names_the_inferred_faces(self):
        from construct_hologram.test_history import box_scene
        doc = box_scene("house", 10, 12, 8)
        doc["title"] = "Storch house"
        doc["sources"].append({"id": "photo-front", "kind": "reference_image", "title": "The front", "rights": "reference_only"})
        doc["authoring"] = {"tier": "masterpiece", "research": "done", "sources": ["photo-front"],
                            "approach": {"mode": "measured", "faces": {"front": "photo-front", "left": "inferred",
                                                                       "rear": "inferred"}}}
        self.assertEqual(scene.validate(doc), [])
        TMP.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TMP) as directory:
            d = Path(directory)
            (d / "house.json").write_text(json.dumps(doc), encoding="utf-8")
            # a cited front whose photograph was never saved is a guess too
            self.assertEqual(critic.face_notes(doc, d), [{"construct": "Storch house", "faces": ["front", "rear", "left"]}])
            photos = d / "dossier" / "photos"
            photos.mkdir(parents=True)
            (photos / "front.jpg").write_bytes(b"\xff\xd8\xff\xe0" + bytes(64))
            (photos / "credits.json").write_text(json.dumps([{"id": "photo-front", "file": "front.jpg", "faces": ["front"],
                                                              "page": "https://example.org/front"}]), encoding="utf-8")
            with patch("construct_hologram.render.review", return_value=[]), \
                    patch("construct_hologram.render.stills", return_value=[]):
                pk = critic.packet(d / "house.json", d / "packet", summary=False)
            self.assertEqual(pk["inferred_faces"], [{"construct": "Storch house", "faces": ["rear", "left"]}])
            text = critic.packet_text(pk)
            self.assertIn("Faces no photograph shows", text)
            self.assertIn("  - Storch house: rear, left", text)
            # a world: each construct it places, once
            w = {"format": "construct-world", "version": 1, "id": "sq", "title": "A square",
                 "placements": [{"id": "a", "construct": "house.json", "at": [0, 0, 0]},
                                {"id": "b", "construct": "house.json", "at": [20, 0, 0]}]}
            self.assertEqual(critic.face_notes(w, d), [{"construct": "Storch house", "faces": ["rear", "left"]}])
            # nothing inferred: no note
            doc["authoring"]["approach"]["faces"] = {"front": "photo-front"}
            (d / "house.json").write_text(json.dumps(doc), encoding="utf-8")
            self.assertEqual(critic.face_notes(w, d), [])
            self.assertNotIn("Faces no photograph", critic.packet_text(dict(pk, inferred_faces=[])))


class WorldCriticProvenance(unittest.TestCase):
    def test_world_sources_namespaced_child_facts_and_placement_provenance_reach_packet(self):
        TMP.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TMP) as directory:
            child = evidence_scene()
            Path(directory, "ruin.json").write_text(json.dumps(child), encoding="utf-8")
            doc = {"format": "construct-world", "version": 1, "id": "ruins", "title": "Ruins",
                   "sources": [{"id": "survey", "kind": "dataset", "title": "Site coordinates survey",
                                "date": "2025", "rights": "permitted", "ref": "Survey catalogue, sheet 8"}],
                   "history": {"periods": copy.deepcopy(child["history"]["periods"]), "default": "then"},
                   "placements": [{"id": "temple", "construct": "ruin.json", "at": [0, 0, 0],
                                   "provenance": {"tier": "landmark", "position": {
                                       "certainty": "verified", "source": "survey", "band_m": 0.3}}}]}
            self.assertEqual(world.validate(doc), [])
            geo = world.compile_world(doc, directory)
            # Earlier critic metadata must never be copied from the world's placement records.
            geo["world"]["placements"][0]["critic"] = {"verdict": "AUTHOR-PRIVATE-VERDICT", "round": 7}
            brief = critic.history_brief(doc, geo)
            self.assertEqual(brief["kind"], "world")
            self.assertEqual(brief["measure"], geo["world"]["measure"])
            self.assertTrue(any(s["id"] == "survey" and s["ref"] == "Survey catalogue, sheet 8"
                                for s in brief["sources"]))
            self.assertTrue(any(s["id"] == "temple/plan" and s["date"] == "1900" for s in brief["sources"]))
            fact = next(f for f in brief["facts"] if f["key"] == "temple/roof-span")
            self.assertEqual((fact["source"], fact["grade"], fact["certainty"]), ("temple/plan", "traced", "inferred"))
            text = critic.packet_text(packet_doc(brief))
            self.assertIn("Placement provenance", text)
            self.assertIn('"band_m": 0.3', text)
            self.assertIn("temple/roof-span", text)
            self.assertNotIn("AUTHOR-PRIVATE-VERDICT", text)
            self.assertNotIn("parts survive", text)
            path = Path(directory, "world.json")
            path.write_text(json.dumps(doc), encoding="utf-8")
            with patch("construct_hologram.render.review", return_value=[]), \
                    patch("construct_hologram.render.stills", return_value=[]):
                pk = critic.packet(path, Path(directory, "packet"))
            self.assertEqual(pk["history"], brief)

    def test_world_without_periods_still_includes_research_facts(self):
        TMP.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TMP) as directory:
            Path(directory, "ruin.json").write_text(json.dumps(evidence_scene()), encoding="utf-8")
            doc = {"format": "construct-world", "version": 1, "id": "ruins", "title": "Ruins",
                   "placements": [{"id": "temple", "construct": "ruin.json"}]}
            brief = critic.history_brief(doc, world.compile_world(doc, directory))
            self.assertEqual(brief["periods"], [])
            self.assertIsNone(brief["claim"])
            self.assertTrue(brief["facts"])
            self.assertIn("temple/roof-span", critic.packet_text(packet_doc(brief)))


if __name__ == "__main__":
    unittest.main()
