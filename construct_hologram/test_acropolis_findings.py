"""Findings 36-41, from the Acropolis fast test world.

36 the world's period drives each member's own (by an explicit map, the same id, the same kind, else the nearest
   date) in the compile, the audit, the measure and every export; 37 overlap per period; 38 oriented boxes for the
   overlap check; 39 one member's bad finish rule no longer drops the whole world's map; 40 a footprint placement
   stands on a terrain member; 41 the world operations from the command line.
"""

import contextlib
import io
import json
import math
import tempfile
import unittest
from pathlib import Path

from construct_hologram import footprints, history, world, worldcli
from construct_hologram.__main__ import build_parser, main as cli_main


def box(pid, at, size, state=None, certainty="inferred"):
    p = {"id": pid, "role": "mass", "shape": {"type": "box", "size": size}, "at": at, "certainty": certainty, "stage": 0,
         "look": {"fill": "dark", "line": "solid"}}
    if certainty in ("measured", "verified"):
        p["source"] = "plan"
    if state:
        p["history"] = {"state": state, "sources": ["plan"], **({"band_m": 0.1} if state != "surviving" else {})}
    return p


def scene(sid, parts, periods=None, default=None):
    doc = {"format": "construct-scene", "version": 2, "id": sid, "title": sid.title(), "units": "m", "seed": 1,
           "subject": {"category": "architecture", "accuracy": "approximate", "synthetic": False},
           "facts": [], "sources": [{"id": "plan", "kind": "drawing", "title": "A survey plan", "rights": "permitted"}],
           "parts": parts}
    if periods:
        doc["history"] = {"default": default or periods[0]["id"], "periods": periods}
    return doc


def temple():
    """THEN: the roof stands, the later wall does not; NOW: the ruin (the wall added, the roof gone)."""
    return scene("temple", [box("stylobate", [0, 0.25, 0], [8, 0.5, 4], "surviving", "verified"),
                            box("columns", [0, 2.5, 0], [7, 4, 3], "surviving", "verified"),
                            box("roof", [0, 5.5, 0], [8, 2, 4], "lost"),
                            box("later-wall", [0, 1.5, 3], [6, 2, 0.4], "later")],
                 [{"id": "c440bc", "label": "c. 440 BC", "date": "c. 440 BC", "kind": "then"},
                  {"id": "today", "label": "Today", "kind": "now"}])


def dated():
    """A member with two periods of one kind: the nearest date chooses between them."""
    return scene("dated", [box("base", [0, 0.25, 0], [3, 0.5, 3], "surviving", "verified"),
                           box("tower", [0, 3, 0], [2, 5, 2], "lost")],
                 [{"id": "archaic", "label": "Archaic", "date": "600 BC", "kind": "then"},
                  {"id": "classical", "label": "Classical", "date": "430 BC", "kind": "between"},
                  {"id": "medieval", "label": "Medieval", "date": "1200", "kind": "between"},
                  {"id": "today", "label": "Today", "kind": "now"}])


def write(folder, name, doc):
    p = Path(folder) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return p


def the_world(folder, placements=None):
    write(folder, "constructs/temple/scene.json", temple())
    write(folder, "constructs/dated/scene.json", dated())
    doc = {"format": "construct-world", "version": 1, "id": "acropolis-probe", "title": "Acropolis probe",
           "history": {"default": "THEN", "periods": [
               {"id": "THEN", "label": "438 BC", "date": "438 BC", "kind": "then"},
               {"id": "NOW", "label": "Today", "kind": "now"}]},
           "placements": placements or [
               {"id": "temple", "construct": "constructs/temple/scene.json", "at": [0, 0, 0]},
               {"id": "dated", "construct": "constructs/dated/scene.json", "at": [20, 0, 0]}]}
    return write(folder, "world.json", doc)


def shown(g, pid, part, period):
    p = next(q for q in g["parts"] if q.get("placement") == pid and q["id"].endswith("/" + part))
    return p["world_state"]["periods"][period]["present"]


class WorldPeriodDrivesMembers(unittest.TestCase):   # finding 36
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_mapping_rules(self):
        t, d = temple(), dated()
        then, now = {"id": "THEN", "date": "438 BC", "kind": "then"}, {"id": "NOW", "kind": "now"}
        self.assertEqual(history.map_period(then, t), "c440bc")       # the same kind
        self.assertEqual(history.map_period(now, t), "today")
        self.assertEqual(history.map_period(then, d), "archaic")
        self.assertEqual(history.map_period(now, d), "today")
        mid = {"id": "MID", "date": "1100", "kind": "between"}     # two of its kind: the nearest date
        self.assertEqual(history.map_period(mid, d), "medieval")
        self.assertEqual(history.map_period({"id": "X", "date": "450 BC"}, d), "classical")
        self.assertEqual(history.map_period(now, t, {"NOW": "c440bc"}), "c440bc")   # an explicit map wins
        self.assertEqual(history.map_period({"id": "today"}, t), "today")            # the same id

    def test_member_parts_follow_the_world_period(self):
        doc = world.load(the_world(self.dir))
        g = world.compile_world(doc, str(self.dir))
        self.assertTrue(shown(g, "temple", "roof", "THEN"))
        self.assertFalse(shown(g, "temple", "roof", "NOW"))
        self.assertFalse(shown(g, "temple", "later-wall", "THEN"))
        self.assertTrue(shown(g, "temple", "later-wall", "NOW"))
        self.assertTrue(shown(g, "dated", "tower", "THEN"))
        self.assertFalse(shown(g, "dated", "tower", "NOW"))
        roof = next(q for q in g["parts"] if q["id"] == "temple/roof")
        self.assertTrue(roof["world_state"]["present"])               # the world's default period: THEN

    def test_explicit_period_map(self):
        doc = world.load(the_world(self.dir, [
            {"id": "temple", "construct": "constructs/temple/scene.json", "period_map": {"NOW": "c440bc"}}]))
        self.assertEqual(world.validate(doc), [])
        g = world.compile_world(doc, str(self.dir))
        self.assertTrue(shown(g, "temple", "roof", "NOW"))           # rebuilt in the present: shown whole
        bad = dict(doc, placements=[dict(doc["placements"][0], period_map={"NOW": 3})])
        self.assertTrue(any("period_map" in e for e in world.validate(bad)))

    def test_measure_and_audit_differ_by_period(self):
        doc = world.load(the_world(self.dir))
        g = world.compile_world(doc, str(self.dir))
        self.assertNotEqual(history.world_measure(doc, g, "THEN"), history.world_measure(doc, g, "NOW"))

    def test_exports_differ_by_period(self):
        path = the_world(self.dir)
        a = world.export(path, self.dir / "then.glb", period="THEN")
        b = world.export(path, self.dir / "now.glb", period="NOW")
        self.assertEqual((a["period"], b["period"]), ("THEN", "NOW"))
        names = lambda f: json.dumps(json.loads(f.read_bytes()[20:20 + int.from_bytes(f.read_bytes()[12:16], "little")]))
        self.assertIn("roof", names(self.dir / "then.glb"))
        self.assertNotIn("roof", names(self.dir / "now.glb"))
        self.assertIn("later-wall", names(self.dir / "now.glb"))
        self.assertNotIn("later-wall", names(self.dir / "then.glb"))


class OverlapPerPeriodAndOriented(unittest.TestCase):   # findings 37, 38
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def overlaps(self, placements, extra=None):
        path = the_world(self.dir, placements)
        for name, doc in (extra or {}).items():
            write(self.dir, name, doc)
        doc = world.load(path)
        rep = world.audit(doc, world.compile_world(doc, str(self.dir)))
        return [x["message"] for x in rep["warnings"] if x["code"] == "overlap"]

    def test_then_and_now_copies_at_one_spot_do_not_overlap(self):
        got = self.overlaps([
            {"id": "old", "construct": "constructs/dated/scene.json", "periods": ["THEN"]},
            {"id": "new", "construct": "constructs/dated/scene.json", "periods": ["NOW"]}])
        self.assertEqual(got, [])
        got = self.overlaps([
            {"id": "old", "construct": "constructs/dated/scene.json"},
            {"id": "new", "construct": "constructs/dated/scene.json", "at": [0.5, 0, 0]}])
        self.assertEqual(len(got), 1, got)

    def test_overlap_only_in_one_period_says_which(self):
        # the tower (THEN only) of one reaches the other's tower; their bases are apart
        got = self.overlaps([
            {"id": "a", "construct": "constructs/dated/scene.json"},
            {"id": "b", "construct": "constructs/wide.json", "at": [0, 0, 0]}],
            {"constructs/wide.json": scene("wide", [box("ring", [0, 3, 2.2], [6, 1, 2], "surviving", "verified"),
                                                     box("arm", [0, 3, 0], [1, 1, 1], "lost")],
                                            [{"id": "then", "label": "Then", "date": "400 BC", "kind": "then"},
                                             {"id": "now", "label": "Now", "kind": "now"}])})
        self.assertEqual(len(got), 1, got)
        self.assertIn("THEN", got[0])

    def test_turned_member_beside_a_neighbour_is_clear(self):
        beam = scene("beam", [box("beam", [0, 0.25, 0], [12, 0.5, 0.5], certainty="verified")])
        post = scene("post", [box("post", [0, 0.5, 0], [0.6, 1, 0.6], certainty="verified")])
        extra = {"constructs/beam.json": beam, "constructs/post.json": post}
        # turned 45 degrees, its axis-aligned box covers (3, 3) and (3, -3); only one of them is on the beam
        hit = self.overlaps([{"id": "beam", "construct": "constructs/beam.json", "yaw": 45},
                             {"id": "p1", "construct": "constructs/post.json", "at": [3, 0, 3]},
                             {"id": "p2", "construct": "constructs/post.json", "at": [3, 0, -3]}], extra)
        self.assertEqual(len(hit), 1, hit)
        self.assertNotEqual("p1" in hit[0], "p2" in hit[0])

    def test_oriented_meet(self):
        a = ([0, 0, 0], [1, 1, 1], None)
        b = ([0.5, 0, 0.5], [1.5, 1, 1.5], None)
        self.assertTrue(world._oriented_meet(a, b))
        s = math.sqrt(0.5) * 4
        # a thin beam along the diagonal from (0, 0, 0) to (s, s): its axis-aligned box holds `far`, the beam does not
        turned = ([-0.1, 0, 0], [s, 1, s + 0.1], [0, 0, 0, s, 0, s, 0, 1, 0, 0.1, 0, -0.1])
        far = ([2.2, 0, 0.2], [2.6, 1, 0.6], None)
        self.assertTrue(world._meets(turned[:2], far[:2]))       # the axis-aligned boxes meet
        self.assertFalse(world._oriented_meet(turned, far))


class FinishMapRules(unittest.TestCase):   # finding 39
    def test_bad_rule_skipped_and_named(self):
        with tempfile.TemporaryDirectory() as d:
            path = the_world(d)
            write(d, "constructs/temple/scene.materials.json", {"materials": [
                {"parts": "roof", "finish": "stone"},
                {"parts": "columns", "finish": "paint", "color": "#d8d0c0"}]})
            write(d, "constructs/dated/scene.materials.json", {"materials": [
                {"parts": "tower", "finish": "paint", "color": "#a0a0a0"}]})
            notes = []
            got = world.materials(world.load(path), d, notes=notes)
            parts = [x for r in got["materials"] for x in r["parts"]]
            self.assertEqual(sorted(parts), ["dated/tower", "temple/columns"])
            self.assertEqual(len(notes), 1)
            self.assertIn("temple", notes[0])
            self.assertIn("rule 0", notes[0])
            self.assertIn("paint, brushed", notes[0])     # the allowed finishes listed


class FootprintOnTerrain(unittest.TestCase):   # finding 40
    def test_height_sampled_and_supported(self):
        with tempfile.TemporaryDirectory() as d:
            slope = math.degrees(math.atan(0.1))
            hill = scene("hill", [{"id": "ground", "role": "mass", "shape": {"type": "box", "size": [60, 0.2, 60]},
                                   "at": [0, -0.1, 0], "rotate": [0, 0, slope], "certainty": "verified",
                                   "source": "plan", "stage": 0, "look": {"fill": "dark", "line": "solid"}}])
            hut = scene("hut", [box("walls", [0, 1.5, 0], [4, 3, 3], certainty="verified")])
            write(d, "constructs/hill.json", hill)
            write(d, "constructs/hut.json", hut)
            doc = {"format": "construct-world", "version": 1, "id": "hill-probe", "title": "Hill probe",
                   "sources": [{"id": "plan", "kind": "dataset", "title": "A survey", "rights": "permitted"}],
                   "placements": [{"id": "hill", "construct": "constructs/hill.json"},
                                  {"id": "hut", "construct": "constructs/hut.json"}]}
            outline = [[8, -1.5], [12, -1.5], [12, 1.5], [8, 1.5], [8, -1.5]]   # projected metres, x east, north up
            data = {"h1": {"outline": outline, "projected": True}}
            placed, rep = footprints.place(doc, d, data, {"hut": "h1"}, "plan", 0.3, origin=(0, 0), ground="hill")
            hut_p = next(p for p in placed["placements"] if p["id"] == "hut")
            self.assertEqual(hut_p["ground"]["on"], "hill")
            # the lowest point under the footprint: its downhill edge, x = 8, on a 1 in 10 slope
            self.assertAlmostEqual(hut_p["at"][1], 0.8, delta=0.05)
            self.assertEqual(world.validate(placed), [])
            g = world.compile_world(placed, d)
            codes = [(x["code"], x["part"]) for x in world.audit(placed, g)["warnings"]]
            self.assertNotIn(("unsupported", "hut"), codes)
            outside = {"h2": {"outline": [[80, 0], [84, 0], [84, 3], [80, 3], [80, 0]], "projected": True}}
            placed2, rep2 = footprints.place(doc, d, outside, {"hut": "h2"}, "plan", 0.3, origin=(0, 0), ground="hill")
            self.assertNotIn("ground", next(p for p in placed2["placements"] if p["id"] == "hut"))
            self.assertTrue(any("outside" in n for n in rep2["notes"]))

    def test_cli_takes_ground(self):
        ns = build_parser().parse_args(["footprints", "w.json", "d.geojson", "--match", "a=b", "--source", "s",
                                        "--band", "0.3", "--ground", "hill"])
        self.assertEqual(ns.ground, "hill")


class WorldFromTheCommandLine(unittest.TestCase):   # finding 41
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_ops(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "src"
            write(src, "temple/scene.json", temple())
            write(src, "post.json", scene("post", [box("post", [0, 0.5, 0], [0.6, 1, 0.6], certainty="verified")]))
            w = str(Path(d) / "yard")
            code, out, err = self.run_cli("world", "new", w, "--title", "Yard", "--construct", str(src / "temple"))
            self.assertEqual(code, 0, err)
            self.assertTrue((Path(w) / "constructs" / "temple" / "scene.json").is_file())
            self.assertTrue((Path(w) / "constructs" / "temple" / ".source.json").is_file())
            code, out, err = self.run_cli("world", "place", w, "--construct", str(src / "post.json"), "--at", "10,0,0",
                                          "--yaw", "30", "--id", "post")
            self.assertEqual(code, 0, err)
            doc = json.loads((Path(w) / "world.json").read_text())
            self.assertEqual([p["id"] for p in doc["placements"]], ["temple", "post"])
            self.assertEqual(doc["placements"][1]["at"], [10.0, 0.0, 0.0])
            code, out, err = self.run_cli("world", "move", w, "--id", "post", "--at", "12,0,0", "--period-map",
                                          "NOW=today")
            self.assertEqual(code, 0, err)
            doc = json.loads((Path(w) / "world.json").read_text())
            self.assertEqual(doc["placements"][1]["at"], [12.0, 0.0, 0.0])
            code, out, err = self.run_cli("world", "move", w, "--id", "post", "--at", "nonsense")
            self.assertEqual(code, 1)
            code, out, err = self.run_cli("world", "remove", w, "--id", "temple")
            self.assertEqual(code, 1)
            self.assertIn("holds the others", err)
            code, out, err = self.run_cli("world", "view", w, "--label", "The post", "--target", "post",
                                          "--distance", "4")
            self.assertEqual(code, 0, err)
            doc = json.loads((Path(w) / "world.json").read_text())
            self.assertEqual(doc["presentation"]["views"][0]["id"], "the-post")
            code, out, err = self.run_cli("world", "record", w, "--approach", '{"mode": "measured", "place": "Athens"}')
            self.assertEqual(code, 0, err)
            code, out, err = self.run_cli("world", "list", w, "--id", "temple", "--json")
            got = json.loads(out)
            self.assertEqual(got["approach"]["mode"], "measured")
            self.assertTrue(got["surfaces"])
            code, out, err = self.run_cli("world", "undo", w)   # the record undone
            self.assertEqual(code, 0, err)
            self.assertNotIn("authoring", json.loads((Path(w) / "world.json").read_text()))
            code, out, err = self.run_cli("world", "remove", w, "--id", "post")
            self.assertEqual(code, 1)                              # a view still looks at it
            self.assertIn("views[0].target", err)
            self.assertEqual(self.run_cli("world", "view", w, "--id", "the-post", "--remove")[0], 0)
            code, out, err = self.run_cli("world", "remove", w, "--id", "post")
            self.assertEqual(code, 0, err)
            self.assertEqual(len(json.loads((Path(w) / "world.json").read_text())["placements"]), 1)
            # a change that would not be valid writes nothing
            before = (Path(w) / "world.json").read_text()
            code, out, err = self.run_cli("world", "place", w, "--construct", str(src / "post.json"), "--on",
                                          "temple/no-such-part")
            self.assertEqual(code, 1)
            self.assertEqual((Path(w) / "world.json").read_text(), before)
            code, out, err = self.run_cli("world", "refresh", w)
            self.assertEqual(code, 0, err)

    def test_batch_and_world_in_commands(self):
        from construct_hologram import studio
        self.assertIn("world", studio.COMMANDS)
        with tempfile.TemporaryDirectory() as d:
            write(d, "post.json", scene("post", [box("post", [0, 0.5, 0], [0.6, 1, 0.6], certainty="verified")]))
            write(d, "slab.json", scene("slab", [box("slab", [0, 0.1, 0], [20, 0.2, 20], certainty="verified")]))
            w = Path(d) / "w"
            self.assertEqual(self.run_cli("world", "new", str(w), "--title", "W", "--construct",
                                          str(Path(d) / "slab.json"))[0], 0)
            batch = write(d, "batch.json", [{"construct": str(Path(d) / "post.json"), "id": "p%d" % i,
                                              "on": "slab/slab", "at": [i * 2.0, 0, 0]} for i in range(3)])
            code, out, err = self.run_cli("world", "place", str(w), "--batch", str(batch))
            self.assertEqual(code, 0, err)
            doc = json.loads((w / "world.json").read_text())
            self.assertEqual([p["id"] for p in doc["placements"]], ["slab", "p0", "p1", "p2"])
            self.assertEqual(len(list((w / "constructs").iterdir())), 2)   # the post copied once

    def test_documented_on_every_surface(self):
        repo = Path(__file__).resolve().parent.parent
        for rel in ("construct_hologram/skill/SKILL.md", "scripts/hermes_submission/SKILL.md", "docs/WORLDS.md"):
            self.assertIn("world place", (repo / rel).read_text(encoding="utf-8"), rel)
        self.assertIn("construct world", (repo / "hosts/hermes/construct/skills/construct/SKILL.md").read_text())
        from construct_hologram import mcp_server
        self.assertIn("construct world new", mcp_server.INSTRUCTIONS)



@unittest.skipUnless(__import__("construct_hologram.render", fromlist=["x"]).find_browser()
                     and __import__("os").environ.get("HOLOGRAM_SKIP_CAPTURE") != "1",
                     "needs a Chromium-family browser (HOLOGRAM_SKIP_CAPTURE=1 skips)")
class ViewsOfAPeriodSwitchIt(unittest.TestCase):
    """The world's "TODAY (2026)" view moved the camera and left the period on THEN: a view that belongs to a
    period shows that period, from the views bar, a host (HOLO.view) and a capture (renderAt, ?view=)."""

    @classmethod
    def setUpClass(cls):
        from construct_hologram import render
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        write(d, "constructs/temple/scene.json", temple())
        doc = {"format": "construct-world", "version": 1, "id": "view-probe", "title": "View probe",
               "history": {"default": "then", "periods": [
                   {"id": "then", "label": "438 BC", "date": "438 BC", "kind": "then"},
                   {"id": "now", "label": "Today", "kind": "now"}]},
               "presentation": {"views": [{"id": "then", "label": "438 BC", "target": "temple"},
                                          {"id": "now", "label": "TODAY (2026)", "target": "temple"},
                                          {"id": "close", "label": "Close", "target": "temple", "distance": 20}]},
               "placements": [{"id": "temple", "construct": "constructs/temple/scene.json"}]}
        path = write(d, "world.json", doc)
        world.build(path, d / "build")
        cls.page = (d / "build" / "construct.html").as_uri()
        cls.browser = render.Browser(640, 400)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.tmp.cleanup()

    def open(self, query):
        self.browser.open(self.page + "?capture=1&motion=reduced" + query)

    def period(self):
        return self.browser.evaluate("document.body.getAttribute('data-period')")

    def test_the_views_bar_switches_the_period(self):
        self.open("")
        self.assertEqual(self.period(), "then")
        got = self.browser.evaluate("(() => { const b = [...document.querySelectorAll('.viewsbar button')]"
                                    ".find((x) => x.textContent.trim().startsWith('TODAY')); if (!b) return 'none'; "
                                    "b.click(); return 'clicked'; })()")
        self.assertEqual(got, "clicked")
        self.assertEqual(self.period(), "now")
        self.browser.evaluate("HOLO.view('close')")          # a view of no period leaves it as it is
        self.assertEqual(self.period(), "now")

    def test_a_host_and_a_capture_switch_it(self):
        self.open("")
        self.assertTrue(self.browser.evaluate("HOLO.view('now')"))
        self.assertEqual(self.period(), "now")
        self.browser.evaluate("HOLO.renderAt(5, {view: 'then'})")
        self.assertEqual(self.period(), "then")
        self.open("&view=now")                                # a still or a film opened on the view
        self.assertEqual(self.period(), "now")

    def test_a_period_in_the_address_holds_a_capture(self):
        self.open("&period=now")
        self.browser.evaluate("HOLO.renderAt(5, {view: 'then'})")
        self.assertEqual(self.period(), "now")
        self.browser.evaluate("HOLO.view('then')")            # a choice on the page still switches
        self.assertEqual(self.period(), "then")


if __name__ == "__main__":
    unittest.main()
