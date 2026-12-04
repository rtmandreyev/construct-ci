"""Shell closure (1.4, the owner's Frauenkirche slits of 4 Dec 2026): a gap in a construct's shell that the outside
sees into is found from the geometry, where it is; a declared opening passes, glass closes, a niche is no gap; check
lists it; a round with one is not kept; a world checks across the seams of a building in pieces; the critic's packet
has the all-around sheet and the gaps close up."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from . import diagnose, rounds, shell, studio, world
from .test_scene import _check_in, _round_answer

CELLS = 160   # coarser than check's lattice, for speed: the gaps below are three to ten cells wide


def scene_of(*parts):
    sc = studio.starter("object", "A shell test")
    sc["parts"] = [dict({"role": "mass", "certainty": "inferred", "stage": 0}, **p) for p in parts]
    return sc


def box(pid, size, at, **kw):
    return dict({"id": pid, "shape": {"type": "box", "size": size}, "at": at}, **kw)


def house(east, x0=-5.0, x1=5.0, west=True):
    """A hall 10 x 5 x 8 m (walls 0.3 m, a roof slab, pews inside); `east`: its east wall's parts."""
    w, mid = x1 - x0, (x0 + x1) / 2
    r0, r1 = x0 - (0.2 if west else 0.0), x1 + (0.2 if east else 0.0)   # the roof overhangs the end walls only
    parts = [box("wall-south", [w, 5, 0.3], [mid, 2.5, -3.85]), box("wall-north", [w, 5, 0.3], [mid, 2.5, 3.85]),
             box("roof", [r1 - r0, 0.3, 8.4], [(r0 + r1) / 2, 5.15, 0]), box("pews", [min(4, w - 1), 1, 2], [mid, 0.5, 0])]
    if west:
        parts.append(box("wall-west", [0.3, 5, 8], [x0 + 0.15, 2.5, 0]))
    return parts + east


CLOSED = [box("wall-east", [0.3, 5, 8], [4.85, 2.5, 0])]
SLIT = [box("wall-east-a", [0.3, 5, 3.85], [4.85, 2.5, -2.075]), box("wall-east-b", [0.3, 5, 3.85], [4.85, 2.5, 2.075])]
DOORWAY = [box("wall-east-a", [0.3, 5, 3.5], [4.85, 2.5, -2.25]), box("wall-east-b", [0.3, 5, 3.5], [4.85, 2.5, 2.25]),
           box("lintel", [0.3, 2.5, 1.0], [4.85, 3.75, 0])]
JAMBS = [box("door-jamb-s", [0.4, 2.5, 0.1], [4.85, 1.25, -0.45], opening="door"),
         box("door-jamb-n", [0.4, 2.5, 0.1], [4.85, 1.25, 0.45], opening="door")]
WINDOW = [box("wall-east-a", [0.3, 5, 3.5], [4.85, 2.5, -2.25]), box("wall-east-b", [0.3, 5, 3.5], [4.85, 2.5, 2.25]),
          box("sill-wall", [0.3, 1.5, 1.0], [4.85, 0.75, 0]), box("lintel", [0.3, 1.5, 1.0], [4.85, 4.25, 0]),
          box("window-glass", [0.02, 2.0, 1.0], [4.85, 2.5, 0], role="detail")]
# a niche: a thick east wall (1 m) with a 0.5 m wide recess 0.5 m deep, closed at its back
NICHE = [box("wall-east-a", [1.0, 5, 3.75], [4.5, 2.5, -2.125]), box("wall-east-b", [1.0, 5, 3.75], [4.5, 2.5, 2.125]),
         box("niche-back", [0.5, 5, 0.5], [4.25, 2.5, 0])]


class Gaps(unittest.TestCase):
    def check(self, east):
        return shell.check(scene_of(*house(east)), cells=CELLS)

    def test_a_closed_hall_has_no_gap(self):
        r = self.check(CLOSED)
        self.assertEqual((r["leaks"], r["declared"], r["more"]), ([], [], 0))
        self.assertAlmostEqual(r["cell_m"], 10.4 / CELLS, places=3)

    def test_a_slit_is_found_where_it_is_with_the_parts_on_each_side(self):
        r = self.check(SLIT)
        self.assertEqual(len(r["leaks"]), 1, [shell.describe(s) for s in r["leaks"]])
        s = r["leaks"][0]
        self.assertEqual({s["left"], s["right"]}, {"wall-east-a", "wall-east-b"})
        self.assertLess(abs(s["width_m"] - 0.3), 2 * r["cell_m"])
        self.assertAlmostEqual(s["at"][2], 0.0, delta=0.3)
        self.assertLess(s["height_m"][0], 1.0)
        self.assertGreater(s["height_m"][1], 4.0)
        frm, to = s["yaw"]
        self.assertTrue(frm <= 90 <= to, s["yaw"])   # seen from the right side (+x), as the page's yaw 90
        self.assertEqual(shell.side_name(s["best"]["yaw"]), "right")
        self.assertIn("between wall-east-a | wall-east-b", shell.describe(s))

    def test_a_declared_door_passes_and_an_undeclared_doorway_does_not(self):
        r = self.check(DOORWAY)
        self.assertEqual(len(r["leaks"]), 1)
        r = self.check(DOORWAY + JAMBS)
        self.assertEqual(r["leaks"], [])
        self.assertEqual(len(r["declared"]), 1)
        self.assertIn(r["declared"][0]["opening"], ("door-jamb-s", "door-jamb-n"))

    def test_glass_closes_a_window(self):
        self.assertEqual(self.check(WINDOW)["leaks"], [])

    def test_a_niche_closed_at_its_back_is_no_gap(self):
        self.assertEqual(self.check(NICHE)["leaks"], [])

    def test_opening_is_a_part_key_with_its_kinds(self):
        sc = scene_of(*house(DOORWAY + [dict(JAMBS[0], opening="portal")]))
        rep = diagnose.diagnose(sc)
        self.assertIn("parts[8].opening", " ".join(d["path"] + d["message"] for d in rep["diagnostics"]
                                                   if d["severity"] == "error").replace("$.", ""))
        self.assertTrue(diagnose.diagnose(scene_of(*house(DOORWAY + JAMBS)))["ok"])


class Check(unittest.TestCase):
    """`construct check` reports the gaps at once (cached by what the surfaces are made of)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name, "scene.json")
        self.path.write_text(json.dumps(scene_of(*house(SLIT))), encoding="utf-8")

    def run_check(self, *extra):
        from .__main__ import main
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["check", str(self.path), *extra])
        return code, buf.getvalue()

    def test_check_lists_the_gap_and_summary_asks_for_an_answer(self):
        code, text = self.run_check()
        self.assertIn("shell closure (to ", text)
        self.assertIn("1 gap the outside sees into", text)
        self.assertIn("between wall-east-a | wall-east-b", text)
        _, js = self.run_check("--summary")
        summary = json.loads(js)
        self.assertEqual([r["code"] for r in summary["answer"]], ["shell-leak"])
        self.assertEqual(summary["shell"]["leaks"], 1)
        _, js = self.run_check("--json")
        rep = json.loads(js)
        leak = next(d for d in rep["diagnostics"] if d["code"] == "shell-leak")
        self.assertEqual(leak["severity"], "warning")
        self.assertEqual({leak["measured"]["left"], leak["measured"]["right"]}, {"wall-east-a", "wall-east-b"})
        _, text = self.run_check("--no-shell")
        self.assertNotIn("shell closure", text)

    def test_a_reason_in_defects_md_does_not_answer_it(self):
        Path(self.tmp.name, "defects.md").write_text("- wall-east-a (shell-leak): it is meant\n- $: meant\n")
        _, js = self.run_check("--summary")
        self.assertEqual([r["code"] for r in json.loads(js)["answer"]], ["shell-leak"])


class Rounds(unittest.TestCase):
    """`rounds record` never keeps a version the outside sees into: the gap goes into the ledger, the best stays."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.closed, self.slit = scene_of(*house(CLOSED)), scene_of(*house(SLIT))
        self.path.write_text(json.dumps(self.closed), encoding="utf-8")
        rounds.start(self.path, folder=self.folder, now=100)

    def record(self, doc, **kw):
        n = rounds.state(self.folder)["round"]
        _check_in(self.folder, doc)
        return rounds.record(self.folder, _round_answer(self.folder, n, **kw), self.path, compact=False,
                             critic_model="claude-opus-5-5")

    def test_a_round_with_a_gap_is_not_kept_and_the_repair_is(self):
        self.record(self.closed)
        e = self.record(self.slit, scores=dict.fromkeys(rounds.tiers.CRITERIA, 3), defects=[])   # the critic prefers it: shell closure does not
        self.assertFalse(e["kept"])
        self.assertTrue(e["shell_held"])
        self.assertIn("1 gap in the shell the outside sees into", e["shell"])
        self.assertIn("not kept: the outside sees in through gaps in its shell", rounds.summary(e))
        self.assertEqual(rounds.state(self.folder)["best_round"], 1)
        item = next(i for i in rounds.ledger(self.folder)["items"] if i.get("source") == "shell")
        self.assertEqual((item["status"], item["severity"]), ("open", "critical"))
        self.assertIn("wall-east-a", item["parts"])
        self.assertIn("not kept: gaps in its shell", (self.folder / rounds.LOG).read_text())
        e = self.record(self.closed, fixed=(item["id"],))
        self.assertTrue(e["kept"])
        item = next(i for i in rounds.ledger(self.folder)["items"] if i.get("source") == "shell")
        self.assertEqual(item["status"], "fixed")

    def test_no_quality_stop_while_the_first_version_has_a_gap(self):
        self.path.write_text(json.dumps(self.slit), encoding="utf-8")
        e = self.record(self.slit, scores=dict.fromkeys(rounds.tiers.CRITERIA, 3), defects=[])
        self.assertTrue(e["kept"] and e["baseline"])   # the first version stands: there is nothing to go back to
        self.assertIsNone(e.get("stop"))
        self.assertIn("the first version stands, the gaps lead the ledger", e["shell"])
        self.assertIn("not a quality stop yet", e["gate"])


class Worlds(unittest.TestCase):
    """A building in pieces: each half is open at its seam; together they are closed, or not."""

    def make(self, gap=0.0, building=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        for name, parts in (("west", house([], -5.0, 0.0)), ("east", house(CLOSED, 0.0, 5.0, west=False))):
            (d / name).mkdir()
            (d / name / "scene.json").write_text(json.dumps(scene_of(*parts)))
        pl = [{"id": "west", "construct": "west/scene.json"},
              {"id": "east", "construct": "east/scene.json", "at": [gap, 0, 0]}]
        if building:
            for p in pl:
                p["building"] = building
        doc = {"format": "construct-world", "version": 1, "id": "w", "title": "Halves", "placements": pl}
        (d / "world.json").write_text(json.dumps(doc))
        return d / "world.json"

    def test_two_halves_that_meet_are_one_closed_shell(self):
        rep = world.check(str(self.make()), shell=True)
        self.assertEqual(rep["shell"]["seams"], 1)
        self.assertEqual(rep["shell"]["leaks"], 0, [d["message"] for d in rep["diagnostics"]])

    def test_a_slit_at_the_seam_is_found_across_the_two(self):
        rep = world.check(str(self.make(gap=0.3, building="hall")), shell=True)
        rows = [d for d in rep["diagnostics"] if d["code"] == "shell-leak"]
        self.assertTrue(any(r["message"].startswith("the seam of west and east") for r in rows), rows)
        self.assertNotIn("building", " ".join(d["message"] for d in rep["diagnostics"] if d["severity"] == "error"))


class Packet(unittest.TestCase):
    """The critic sees the construct from all around in one picture and each gap close up in another: two files."""

    def test_the_packet_text_names_the_two_sheets(self):
        from . import critic
        pk = {"title": "t", "scene_sha256": "0" * 64, "request": "", "identity": [], "pairs": [],
              "renders": ["renders/around.png", "renders/hero.png", "renders/shell.png"],
              "shell": {"around": "renders/around.png", "leaks": "renders/shell.png", "gaps": ["a gap"], "more": 0,
                        "declared": 0, "earlier": 1}}
        text = critic.packet_text(pk)
        self.assertIn("renders/around.png: the solid view from all around", text)
        self.assertIn("renders/shell.png: shell closure measured gaps the outside sees into (1 now, 1 before, closed now)",
                      text)
        self.assertIn("  - gap 1: a gap", text)
        self.assertEqual(rounds.ONE_ONLY, {"around.png", "shell.png"})

    def test_a_leak_close_up_frames_the_gap_from_where_it_shows(self):
        from . import critic
        s = shell.check(scene_of(*house(SLIT)), cells=CELLS)["leaks"][0]
        row = critic.leak_row(s, "gap-01", "gap 1", 10.4)
        self.assertEqual((row["yaw"], row["pitch"]), (s["best"]["yaw"], s["best"]["pitch"]))
        self.assertEqual(set(row["parts"]), {"wall-east-a", "wall-east-b"})
        self.assertGreaterEqual(row["dist"], 0.15 * 10.4)
        self.assertTrue(shell.same_site(s, [s]))
        far = dict(s, at=[s["at"][0] + 5, s["at"][1], s["at"][2]])
        self.assertFalse(shell.same_site(far, [s]))


if __name__ == "__main__":
    unittest.main()
