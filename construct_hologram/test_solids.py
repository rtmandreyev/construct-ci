"""Solids as a modelling program reads them: every primitive wound outward and closed where it should be, and a
mirrored copy wound like its original (seen in Blender's face orientation on the R34: the whole left side of the car
and every tyre, lamp and wheel were inside out; its fully rounded C-pillar was not a closed surface)."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from . import scene, shapes, studio
from .__main__ import build_parser as main_parser


def _volume(tris):
    return sum((a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6 for a, b, c in tris)


def _edges(tris):
    """(edges used twice the same way round, edges with no partner, degenerate triangles)"""
    key = lambda p: tuple(round(x, 7) for x in p)
    used = {}
    for t in tris:
        a, b, c = (key(p) for p in t)
        for e in ((a, b), (b, c), (c, a)):
            used[e] = used.get(e, 0) + 1
    same = sum(1 for n in used.values() if n > 1)
    loose = sum(1 for (a, b) in used if (b, a) not in used)
    flat = sum(1 for t in tris if len({key(p) for p in t}) < 3)
    return same, loose, flat


SQUARE = [(0, 0), (1, 0), (1, 1), (0, 1)]


class Winding(unittest.TestCase):
    def test_every_closed_primitive_is_wound_outward_and_closed(self):
        solids = {
            "box": shapes.box([1, 2, 3]),
            "cylinder": shapes.frustum(0.5, 0.5, 1.0),
            "cone": shapes.frustum(0.5, 0.2, 1.0),
            "lathe up": shapes.lathe([(0, 0), (1, 0), (1, 1), (0, 1)]),
            "lathe down": shapes.lathe([(0, 1), (1, 1), (1, 0), (0, 0)]),
            "torus": shapes.torus(1.0, 0.3),
            "sphere": shapes.ellipsoid([1.0, 2.0, 1.5]),
            "loft": shapes.loft([[0, 1, 0, 1], [1, 0.8, 0.1, 0.9]]),
            "loft fine": shapes.loft([[0, 1, 0, 1], [1, 0.8, 0.1, 0.9], [2, 0.5, 0.2, 0.6]], 0.5, True),
            "tube with caps": shapes.tube([(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)], 0.1, caps=True),
        }
        for axis in "xyz":
            for turn, prof in (("ccw", SQUARE), ("cw", SQUARE[::-1])):
                solids["extrude %s %s" % (axis, turn)] = shapes.extrude(prof, 1.0, axis)
        for name, m in solids.items():
            with self.subTest(name):
                self.assertGreater(_volume(m.tris), 0, "inside out")
                self.assertEqual(_edges(m.tris), (0, 0, 0), "not one closed surface wound one way")

    def test_open_primitives_face_out_and_have_no_slivers(self):
        for name, m in (("open cylinder", shapes.frustum(0.5, 0.5, 1.0, caps=False)),
                        ("bowl", shapes.lathe([(0, 0), (1, 0.2), (1.2, 1)])),
                        ("open tube", shapes.tube([(0, 0, 0), (0, 0.5, 0.5), (0, 0, 1)], 0.1))):
            with self.subTest(name):
                same, _, flat = _edges(m.tris)
                self.assertEqual((same, flat), (0, 0))
                # a sample side face points away from the axis
                (a, b, c) = next(t for t in m.tris if all(abs(p[0]) + abs(p[2]) > 1e-6 for p in t))
                n = shapes._cross(shapes._sub(b, a), shapes._sub(c, a))
                mid = [(a[k] + b[k] + c[k]) / 3 for k in range(3)]
                if name == "open tube":
                    continue   # its axis bends: the closed check above covers its winding
                self.assertGreater(n[0] * mid[0] + n[2] * mid[2], 0)

    def test_a_fully_rounded_loft_is_one_closed_surface(self):
        # the R34's sail panel: round 1 makes two corners of a narrow section meet in one point
        for fine in (False, True):
            m = shapes.loft([[0, 0.025, 0.0, 0.05], [0.5, 0.03, 0.0, 0.07, 0.02], [1, 0.025, 0.0, 0.05]], 1.0, fine)
            self.assertEqual(_edges(m.tris), (0, 0, 0))
            self.assertGreater(_volume(m.tris), 0)

    def test_an_extrude_closed_by_repeating_its_first_point(self):
        # the R34's door glass: a profile that ends where it starts has an edge of no length
        prof = [(0.7, 0.0), (-0.4, 0.0), (-0.45, 0.37), (0.3, 0.34), (0.7, 0.0)]
        m = shapes.extrude(prof, 0.006, "x")
        self.assertEqual(_edges(m.tris), (0, 0, 0))
        self.assertGreater(_volume(m.tris), 0)

    def test_a_mirrored_copy_is_wound_like_its_original(self):
        sc = {"format": "construct-scene", "version": 2, "id": "m", "title": "Mirror",
              "subject": {"category": "object", "summary": "two wings", "accuracy": "generic", "synthetic": True},
              "units": "m", "seed": 1, "sources": [], "facts": [],
              "parts": [{"id": "wing", "role": "mass", "certainty": "inferred", "stage": 0, "mirror": "x",
                         "at": [0.5, 0, 0], "rotate": [0, 20, 10],
                         "shape": {"type": "loft", "sections": [[0, 0.1, 0, 0.2], [0.6, 0.05, 0.02, 0.15]]}}]}
        g = scene.compile_scene(sc, solid=True)
        f = g["fills"]
        sides = {}
        for i in range(0, len(f), 15):
            t = [tuple(f[i + 5 * j + k] for k in range(3)) for j in range(3)]
            sides.setdefault(t[0][0] > 0, []).append(t)
        self.assertEqual(len(sides), 2)
        for right, tris in sides.items():
            self.assertGreater(_volume(tris), 0, "the %s copy is inside out" % ("first" if right else "mirrored"))


if __name__ == "__main__":
    unittest.main()


def _off_path(pts, path):
    """How far the furthest of `pts` lies from the polyline `path`."""
    import math

    def seg(p, a, b):
        ab = [b[k] - a[k] for k in range(3)]
        t = max(0.0, min(1.0, sum(ab[k] * (p[k] - a[k]) for k in range(3)) / max(1e-12, sum(x * x for x in ab))))
        return math.dist(p, [a[k] + t * ab[k] for k in range(3)])
    return max(min(seg(p, path[i], path[i + 1]) for i in range(len(path) - 1)) for p in pts)


class TubeCorners(unittest.TestCase):
    """A smoothed tube bends round its points and keeps the corners it is given (finding 47: a 3-point ridge swept
    through its corner bowed 0.75 m off the roof; a rear ridge 1.86 m). Without `corners` it is smoothed as in 1.3:
    no turn angle decides a corner (the 1.4 audit: a 45 degree rule kinked curves meant smooth)."""

    def test_a_marked_corner_is_kept(self):
        roof = [(0, 0, 0), (5, 5, 0), (10, 0, 0)]   # a 90 degree ridge
        self.assertGreater(_off_path(shapes.catmull_rom(roof, 8), roof), 0.4)   # what uniform smoothing does
        self.assertEqual(shapes.corner_smooth(roof, 8), shapes.catmull_rom(roof, 8))   # unmarked: 1.3's smoothing
        self.assertLess(_off_path(shapes.corner_smooth(roof, 8, [1]), roof), 1e-9)
        # the tube's own surface stays within its radius of the path
        m = shapes.tube(roof, 0.05, corners=[1])
        pts = [p for line in m.lines for p in line[:2]]
        self.assertLess(_off_path(pts, roof), 0.05 * 1.5)

    def test_a_sharp_but_unmarked_bend_stays_smooth(self):
        # Saturn's plume jets turn 54 degrees at a point and are meant smooth: no angle makes a corner
        jet = [(0, 0, 0), (1, 0, 0), (1.588, 0.809, 0), (1.9, 1.8, 0)]   # 54 degrees at its second point
        self.assertEqual(shapes.corner_smooth(jet, 8), shapes.catmull_rom(jet, 8))
        self.assertEqual(shapes.tube(jet, 0.05).lines, shapes.tube(jet, 0.05, corners=()).lines)
        # a corner in the middle of a gentle run: both runs smooth, the marked corner kept
        bent = [(0, 0, 0), (1, 0.1, 0), (2, 0, 0), (2, 1, 0), (2.1, 2, 0), (2, 3, 0)]
        out = shapes.corner_smooth(bent, 8, [2])
        self.assertIn((2, 0, 0), out)
        self.assertGreater(len(out), len(bent))

    def scene(self, **shape):
        return {"format": "construct-scene", "version": 2, "id": "t", "title": "T", "units": "m", "seed": 1,
                "subject": {"category": "architecture", "accuracy": "generic", "synthetic": True},
                "sources": [{"id": "req", "kind": "user_request", "title": "test", "rights": "synthetic"}],
                "facts": [{"key": "h", "value": 1.0, "certainty": "inferred", "source": "req"}],
                "parts": [{"id": "ridge", "role": "structure", "certainty": "inferred", "stage": 0,
                           "shape": dict({"type": "tube", "path": [[0, 0, 0], [5, 5, 0], [10, 0, 0]], "radius": 0.05},
                                         **shape)}]}

    def test_a_scene_tube_keeps_its_marked_corner(self):
        g = scene.compile_scene(self.scene(corners=[1]))
        L = g["lines"]
        pts = [tuple(L[i + j:i + j + 3]) for i in range(0, len(L), 9) for j in (0, 3)]
        self.assertLess(_off_path(pts, [(0, 0, 0), (5, 5, 0), (10, 0, 0)]), 0.05 * 1.5)
        for bad in ([0], [2], [1, 1], ["1"], [True], 1):
            self.assertIn(".corners", "\n".join(scene.validate(self.scene(corners=bad))), bad)

    def test_a_scene_from_the_dev_engines_gets_its_corners_back(self):
        # 1.4.0.dev (16 Nov to 1 Dec 2026) kept turns over 45 degrees as corners by itself; Dresden's members were
        # authored on it. migrate-corners writes those corners, so 1.4 draws the scene as that engine did
        zig = [[0, 0, 0], [0, 1, 0], [1, 0, 0], [1, 1, 0], [1.05, 2, 0], [1.05, 2, 0], [2, 2, 0], [2, 3, 0]]
        # 135 and 135 degrees: corners; 3 degrees: smooth; a zero-length span: never; then 90 degrees: a corner
        self.assertEqual(shapes.dev_turn_corners(zig), [1, 2, 6])
        zig = zig[:4] + [[1, 2, 0]]
        sc = self.scene(path=zig)
        sc["parts"] += [dict(sc["parts"][0], id="marked", shape=dict(sc["parts"][0]["shape"], corners=[2])),
                        dict(sc["parts"][0], id="straight", shape=dict(sc["parts"][0]["shape"], smooth=False)),
                        dict(sc["parts"][0], id="gentle", shape=dict(sc["parts"][0]["shape"],
                                                                     path=[[0, 0, 0], [1, 0.3, 0], [2, 0, 0]]))]
        before = json.loads(json.dumps(sc))
        ridge = lambda g: [tuple(g["lines"][i + j:i + j + 3]) for i in range(0, len(g["lines"]), 9) for j in (0, 3)
                           if g["parts"][g["styles"][int(g["lines"][i + 6])][6]]["id"] == "ridge"]
        self.assertGreater(_off_path(ridge(scene.compile_scene(sc)), [tuple(p) for p in zig]), 0.1)   # 1.4 unmigrated
        self.assertEqual(scene.migrate_dev_corners(sc), [("ridge", [1, 2])])
        self.assertEqual(sc["parts"][0]["shape"]["corners"], [1, 2])
        self.assertEqual(sc["parts"][1:], before["parts"][1:])   # its own corners, unsmoothed, gentle: untouched
        self.assertLess(_off_path(ridge(scene.compile_scene(sc)), [tuple(p) for p in zig]), 0.05 * 1.5)   # no bulge off its points
        self.assertEqual(scene.migrate_dev_corners(sc), [])   # once is enough
        # the command: in place only with --force, the file's own layout kept, only the corners added
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "scene.json"
            path.write_text(json.dumps(before, indent=1) + "\n", encoding="utf-8")
            self.assertEqual(studio.run(main_parser().parse_args(["migrate-corners", str(path)])), 1)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(studio.run(main_parser().parse_args(["migrate-corners", str(path), "--force"])), 0)
            self.assertIn("corners in 1 tube", out.getvalue())
            self.assertEqual(path.read_text(encoding="utf-8"), json.dumps(sc, indent=1) + "\n")
