"""The world run's scheduler against a simulated builder and critic (no model at all): fake members whose rounds take
time and memory, on a fake machine whose memory another program takes for a while. Concurrency rises and falls with
memory, builders stay busy while their critics judge, the guard steps back up once the pressure is gone, and every
switch off gives the old behaviour (finding 45)."""

import random
import unittest

from . import scheduler

TOTAL_GB, BASE_GB = 64.0, 8.0
JOB_GB = {"build": 3.0, "judge": 2.0, "verify": 4.0}


def kinds(n):
    """Members of three kinds: still improving at their cap, plateauing early, done early (every criterion 3)."""
    return ["improving" if k % 3 == 0 else "plateau" if k % 3 == 1 else "early" for k in range(n)]


def verdict(kind, rnd, builder):
    if kind == "improving":
        return {"won": True, "all_three": False}
    if kind == "plateau":   # wins its first three rounds, then stalls; a fresh builder finds two more wins
        return {"won": rnd <= 3 or (builder > 1 and rnd in (5, 6)), "all_three": False}
    return {"won": True, "all_three": rnd >= 5}


def simulate(cfg=None, members=24, seed=7, spike=(300, 420), spike_gb=40.0, minutes=6000):
    """Minute by minute: jobs take time and memory; the guard reads the machine every 5 minutes."""
    rng = random.Random(seed)
    ms = [scheduler.Member("m%02d" % k) for k in range(members)]
    kind = dict(zip((m.id for m in ms), kinds(members)))
    s = scheduler.Scheduler(ms, cfg)
    ends, swap, t = {}, 0.0, 0
    series, build_minutes, verifies = [], 0, 0

    def start(jobs):
        for job, k, mid in jobs:
            if k == "build":
                dur = rng.randint(20, 40)
            elif k == "judge":
                dur = rng.randint(8, 15)
            else:   # the world's full verification: longer the more members are built
                dur = 10 + sum(1 for m in ms if m.state in ("accepted", "verified"))
            ends[job] = (t + dur, k, mid)

    while t < minutes and not all(m.state == "verified" for m in ms):
        for job, (end, k, mid) in sorted(ends.items(), key=lambda kv: kv[1][0]):
            if end <= t:
                del ends[job]
                m = s.members.get(mid)
                res = verdict(kind[mid], m.rounds + 1, m.builder) if k == "judge" else {"ok": True} if k == "verify" else None
                verifies += k == "verify"
                start(s.done(t, job, res))
        used = BASE_GB + sum(JOB_GB[k] for _, k, _ in ends.values()) + (spike_gb if spike[0] <= t < spike[1] else 0)
        swap = max(0.0, swap + (used - TOTAL_GB) * 0.05) if used > TOTAL_GB else max(0.0, swap - 0.2)
        if t % 5 == 0:
            r = {"mem_free": max(0.0, (TOTAL_GB - used) / TOTAL_GB), "swap_gb": swap, "disk_free_gb": 200.0}
            start(s.tick(t, r))
        builds = sum(1 for _, k, _ in ends.values() if k == "build")
        build_minutes += builds
        series.append((t, s.guard.limit, len(ends), builds))
        t += 1
    return {"s": s, "series": series, "minutes": t, "build_minutes": build_minutes, "verifies": verifies,
            "mean_jobs": sum(r[2] for r in series) / len(series), "rounds": sum(m.rounds for m in ms),
            "all_done": all(m.state == "verified" for m in ms)}


OLD = {"adaptive": False, "pipeline": False, "light_accept": False, "extend_improving": False, "fresh_on_plateau": False}


class Scheduler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.new = simulate()
        cls.old = simulate(OLD)

    def test_concurrency_rises_falls_under_pressure_and_steps_back_up(self):
        s, series = self.new["s"], self.new["series"]
        before = max(lim for t, lim, _, _ in series if t < 300)
        during = min(lim for t, lim, _, _ in series if 330 <= t < 420)
        after = max(lim for t, lim, _, _ in series if 480 <= t < 900)
        self.assertGreater(before, 3)            # up from the 3 it starts at, while memory is free
        self.assertLess(during, before)          # down while another program holds the memory
        self.assertGreaterEqual(after, before)   # and back up once it is gone
        moves = [why for _, _, _, why in s.guard.log]
        self.assertIn("pressure", moves)
        self.assertIn("calm", moves)

    def test_the_old_guard_only_steps_down(self):
        log = self.old["s"].guard.log
        self.assertTrue(log)
        self.assertTrue(all(b > a for _, b, a, _ in log))
        self.assertLessEqual(max(lim for _, lim, _, _ in self.old["series"]), 3)

    def test_builders_stay_busy_and_the_world_finishes_sooner(self):
        new, old = self.new, self.old
        self.assertTrue(new["all_done"] and old["all_done"])
        self.assertGreater(new["mean_jobs"], 1.5 * old["mean_jobs"])
        self.assertLess(new["minutes"], 0.6 * old["minutes"])
        # one round in flight per member: never a build and a judge of one member at once
        s = new["s"]
        self.assertEqual(len({mid for _, mid in s.running.values() if mid}), len([1 for _, mid in s.running.values() if mid]))

    def test_light_acceptance_verifies_the_world_at_checkpoints(self):
        self.assertLess(self.new["verifies"], self.old["verifies"] / 3)
        self.assertGreaterEqual(self.new["verifies"], 1)
        self.assertGreaterEqual(self.old["verifies"], 12)   # the old way: after every acceptance (two at once share one)

    def test_an_improving_member_gets_more_rounds_and_a_plateau_a_fresh_builder(self):
        ms = self.new["s"].members
        improving = [m for k, m in sorted(ms.items()) if kinds(24)[int(k[1:])] == "improving"]
        plateau = [m for k, m in sorted(ms.items()) if kinds(24)[int(k[1:])] == "plateau"]
        self.assertTrue(all(m.extended and m.rounds > 12 and m.rounds <= scheduler.DEFAULTS["extend_ceiling"] for m in improving))
        self.assertTrue(all(m.builder >= 2 and m.rounds > 5 for m in plateau))
        # the stop rule is untouched: each plateau member stopped on two rounds in a row without a win
        self.assertTrue(all(m.stop == "two rounds without a win" and m.no_gain == 2 for m in plateau))
        old = self.old["s"].members
        self.assertTrue(all(m.rounds == 12 for k, m in old.items() if kinds(24)[int(k[1:])] == "improving"))
        self.assertTrue(all(m.builder == 1 and m.rounds == 5 for k, m in old.items() if kinds(24)[int(k[1:])] == "plateau"))

    def test_every_switch_can_be_taken_back_alone(self):
        for key in ("adaptive", "pipeline", "light_accept", "extend_improving", "fresh_on_plateau"):
            with self.subTest(switch=key):
                r = simulate({key: False})
                self.assertTrue(r["all_done"])
        self.assertEqual(max(lim for _, lim, _, _ in simulate({"adaptive": False})["series"]), 3)

    def test_the_quality_rules_are_not_the_schedulers(self):
        # a member stops on the run's own rules: every criterion 3, two rounds without a win, the cap
        stops = {m.stop for m in self.new["s"].members.values()}
        self.assertLessEqual(stops, {"every criterion 3", "two rounds without a win", "the round cap"})

    def test_a_reading_of_this_machine(self):
        r = scheduler.reading()
        self.assertTrue(0 <= r["mem_free"] <= 1 and r["swap_gb"] >= 0 and r["disk_free_gb"] > 0)


if __name__ == "__main__":
    unittest.main()


class RealRun(unittest.TestCase):
    """`world schedule` on member runs as they lie on disk: it reads each run's state.json and writes only the world's
    schedule.json; its actions are commands for the coordinator."""

    def setUp(self):
        import json, tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = Path(self.tmp.name)
        (self.world / "world.json").write_text("{}")
        def run(mid, **st):
            d = self.world / "members" / mid
            d.mkdir(parents=True)
            base = {"round": 3, "step": "recorded", "status": "running", "best_round": 2, "no_gain": 0, "max_rounds": 12}
            base.update(st)
            (d / "state.json").write_text(json.dumps(base))
            before = {f: f.read_bytes() for f in [d / "state.json"]}
            self.addCleanup(lambda: self.assertEqual(before[d / "state.json"], (d / "state.json").read_bytes()))
        run("a")
        run("b", no_gain=1, round=5)
        run("c", step="packet")
        run("d", status="stopped", round=13, best_round=12, stop="the 12-round cap (best: round 12)")
        run("e", status="stopped", round=6, best_round=3, stop="2 rounds in a row did not beat round 3", no_gain=2)
        run("f", status="paused")
        self.calm = {"mem_free": 0.5, "swap_gb": 0.0, "disk_free_gb": 500.0}

    def plan(self, **kw):
        runs = sorted((self.world / "members").iterdir())
        return scheduler.plan(self.world, runs, r=kw.pop("r", self.calm), now=kw.pop("now", 0), **kw)

    def test_actions_from_the_runs_on_disk(self):
        res = self.plan(settings=["start_jobs=5"])
        do = {(a["do"], a.get("member")) for a in res["actions"]}
        self.assertIn(("build", "a"), do)
        self.assertIn(("build", "b"), do)
        self.assertIn(("judge", "c"), do)
        self.assertIn(("extend", "d"), do)        # stopped at the cap, its best its last round
        self.assertIn(("accept", "e"), do)        # plateaued: accepted on its rounds result, lightly
        self.assertEqual([x["state"] for x in res["members"] if x["member"] == "f"], ["ready"])   # paused: still to do
        fresh = [a["text"] for a in res["actions"] if a.get("member") == "b" and a["do"] == "build"][0]
        self.assertIn("a fresh builder", fresh)   # its last round did not win
        self.assertEqual(res["counts"]["judging"], 1)

    def test_switches_are_kept_and_off_is_the_old_behaviour(self):
        res = self.plan(settings=["extend_improving=false", "light_accept=false"])
        do = {(a["do"], a.get("member")) for a in res["actions"]}
        self.assertNotIn(("extend", "d"), do)
        self.assertIn("verify", {a["do"] for a in res["actions"]})   # a full verification for each acceptance
        again = self.plan()
        self.assertFalse(again["config"]["extend_improving"])          # kept in schedule.json
        self.plan(settings=["extend_improving=true"])
        self.assertTrue(self.plan()["config"]["extend_improving"])
        with self.assertRaises(ValueError):
            self.plan(settings=["nonsense=1"])

    def test_the_guard_steps_down_and_back_up_across_calls(self):
        low = {"mem_free": 0.05, "swap_gb": 0.0, "disk_free_gb": 500.0}
        self.assertEqual(self.plan(r=low)["limit"], 2)
        self.assertEqual(self.plan(r=low)["limit"], 1)
        lim = [self.plan()["limit"] for _ in range(6)]
        self.assertEqual(lim[-1], 3)   # back up after calm readings

    def test_a_builder_started_holds_its_member_and_a_verification_is_recorded(self):
        self.plan(building=["a"])
        res = self.plan()
        self.assertEqual([x["state"] for x in res["members"] if x["member"] == "a"], ["building"])
        self.assertNotIn(("build", "a"), {(x["do"], x.get("member")) for x in res["actions"]})
        res = self.plan(verified=["d", "e"])
        self.assertEqual(res["counts"]["verified"], 2)
