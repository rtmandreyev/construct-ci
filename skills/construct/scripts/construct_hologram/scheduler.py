"""The world run's scheduler (finding 45): which member rounds run, how many at once, and what happens when a member
stops. Prague's run used about 3 jobs on average over 38 hours (some 40% of the time 1 to 3): builders idle while
their critic judged, a memory guard that stepped down and never back up, and a full re-verification after every batch.

Each part is a switch, and each switch off is the old behaviour, so any of them can be taken back:

- `adaptive`: the number of jobs at once follows memory, swap and disk, down under pressure and back up when calm
  (off: a fixed limit that only steps down);
- `pipeline`: a builder that has handed its round to the critic takes another ready member's round (one round in flight
  per member; off: it waits for its own critic);
- `light_accept`: a member that stops is accepted on its own rounds result and a placement check, with the full
  verification at checkpoints (off: a full verification at every acceptance);
- `extend_improving`: a member at its round cap that is still improving (its best is its last round or the one
  before) gets more rounds, up to a ceiling (off: the cap is final);
- `fresh_on_plateau`: after a round that did not win, a member's next round goes to a fresh builder that carries
  nothing from the last one, instead of the same builder going on; a second round without a win still stops it, as
  ever (off: the same builder).

The quality rules are not the scheduler's and do not change: at most four ledger items a round, one fresh blind
critic a round, the stop rules (rounds.py). The scheduler only orders and sizes the work. It is std-only and takes
its clock and its resource readings from the caller, so a simulated run (test_scheduler) and a real one use the
same code.
"""
import os
import platform
import shutil
import subprocess

from . import procenv

DEFAULTS = {"adaptive": True, "pipeline": True, "light_accept": True, "extend_improving": True, "fresh_on_plateau": True,
            "min_jobs": 1, "max_jobs": 12, "start_jobs": 3,
            "mem_low": 0.12, "mem_high": 0.30,     # free memory, a share of all: under low, step down; over high, calm
            "swap_rise_gb": 0.5,                   # swap grown this much since the last reading: pressure
            "disk_low_gb": 20.0,                   # free disk under this: pressure (renders and packets are large)
            "calm_readings": 3,                    # this many calm readings in a row before a step up
            "checkpoint_every": 6,                 # light acceptances between full verifications
            "extend_by": 2, "extend_ceiling": 18,  # rounds added to a member still improving at its cap, and the most
            "improving_window": 1}                 # best round within this many of the last: still improving


class Guard:
    """How many jobs may run at once, from readings of free memory, swap and free disk."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.limit = cfg["start_jobs"]
        self.calm = 0
        self.swap = None
        self.log = []

    def read(self, now, r):
        """r: {"mem_free": share 0..1, "swap_gb": used, "disk_free_gb": free}. Returns the limit."""
        c = self.cfg
        rise = 0.0 if self.swap is None else r["swap_gb"] - self.swap
        self.swap = r["swap_gb"]
        pressure = r["mem_free"] < c["mem_low"] or rise >= c["swap_rise_gb"] or r["disk_free_gb"] < c["disk_low_gb"]
        calm = r["mem_free"] > c["mem_high"] and rise <= 0 and r["disk_free_gb"] >= c["disk_low_gb"] * 2
        before = self.limit
        if pressure:
            self.limit, self.calm = max(c["min_jobs"], self.limit - 1), 0
        elif calm and c["adaptive"]:
            self.calm += 1
            if self.calm >= c["calm_readings"]:
                self.limit, self.calm = min(c["max_jobs"], self.limit + 1), 0
        else:
            self.calm = 0
        if self.limit != before:
            self.log.append((now, before, self.limit, "pressure" if pressure else "calm"))
        return self.limit


class Member:
    def __init__(self, mid, cap=12):
        self.id, self.cap = mid, cap
        self.rounds = 0            # rounds judged
        self.best = None           # the best round
        self.no_gain = 0
        self.state = "ready"       # ready, building, judging, accepted, verified
        self.builder = 1           # which builder session: a new one after a plateau
        self.stop = None
        self.extended = 0


class Scheduler:
    """The decisions. The caller starts the jobs it is told to and reports when each ends."""

    def __init__(self, members, cfg=None):
        self.cfg = dict(DEFAULTS, **(cfg or {}))
        self.members = {m.id: m for m in members}
        self.guard = Guard(self.cfg)
        self.running = {}          # job id -> (kind, member id): kind build, judge or verify
        self.idle_builders = 0     # builders waiting for their own critic (pipeline off)
        self.verifying = set()
        self.events = []
        self._n = 0

    # ------------------------------------------------------------------ the caller's side
    def tick(self, now, reading):
        """A resource reading; returns the jobs to start now: [(job id, kind, member id)]."""
        limit = self.guard.read(now, reading)
        out = []
        # the world's full verification: at a checkpoint (light acceptance), or after every acceptance (light off)
        if self._verify_due():
            out.append(self._start("verify", None, now))
        busy = len(self.running) + len(out) + self.idle_builders
        for m in sorted(self.members.values(), key=lambda m: (m.rounds, m.id)):   # the least advanced first
            if busy >= limit:
                break
            if m.state == "ready":
                out.append(self._start("build", m, now))
                busy += 1
        return out

    def done(self, now, job, result=None):
        """A job ended. A build hands its round to a critic (a new job, returned); a judge's result is
        {"won": bool, "all_three": bool}; a verification's {"ok": bool}."""
        kind, mid = self.running.pop(job)
        if kind == "verify":
            ok = (result or {}).get("ok", True)
            for m in self.members.values():
                if m.state == "accepted" and m.id in self.verifying:
                    m.state = "verified" if ok else "ready"
            self.verifying = set()
            self.events.append((now, "verified", "world"))
            return []
        m = self.members[mid]
        if kind == "build":
            m.state = "judging"
            if not self.cfg["pipeline"]:
                self.idle_builders += 1    # the builder waits for its own critic, holding its place
            return [self._start("judge", m, now)]
        if kind == "judge":
            if not self.cfg["pipeline"]:
                self.idle_builders -= 1
            self._judged(now, m, result or {})
            return []
        raise ValueError(kind)

    # ------------------------------------------------------------------ inside
    def _start(self, kind, m, now):
        self._n += 1
        job = "%s-%d" % (kind, self._n)
        mid = m.id if m else None
        self.running[job] = (kind, mid)
        if kind == "build":
            m.state = "building"
        if kind == "verify":
            self.verifying = {x.id for x in self.members.values() if x.state == "accepted"}
        self.events.append((now, "start " + kind, mid or "world"))
        return job, kind, mid

    def _verify_due(self):
        pending = sum(1 for m in self.members.values() if m.state == "accepted")
        if any(k == "verify" for k, _ in self.running.values()) or not pending:
            return False
        return not self.cfg["light_accept"] or pending >= self.cfg["checkpoint_every"] or self._all_stopped()

    def _all_stopped(self):
        return all(m.state in ("accepted", "verified") for m in self.members.values())

    def _judged(self, now, m, r):
        c = self.cfg
        m.rounds += 1
        if m.best is None or r.get("won"):
            m.best, m.no_gain = m.rounds, 0
        else:
            m.no_gain += 1
        stop = None
        if r.get("all_three"):
            stop = "every criterion 3"
        elif m.no_gain >= 2:
            stop = "two rounds without a win"
        elif m.rounds >= m.cap:
            improving = m.rounds - m.best <= c["improving_window"]
            if c["extend_improving"] and improving and m.cap < c["extend_ceiling"]:
                m.cap = min(c["extend_ceiling"], m.cap + c["extend_by"])
                m.extended += 1
                self.events.append((now, "extended to %d" % m.cap, m.id))
            else:
                stop = "the round cap"
        if not stop and m.no_gain == 1 and c["fresh_on_plateau"]:
            # a round that did not win: the next one goes to a fresh builder, carrying nothing from this one (the stop
            # rule is untouched: a second round without a win still stops the member)
            m.builder += 1
            self.events.append((now, "fresh builder", m.id))
        if stop:
            m.stop, m.state = stop, "accepted"
            self.events.append((now, "accepted (%s)" % ("light" if c["light_accept"] else "full check next"), m.id))
        else:
            m.state = "ready"


def reading():
    """This machine's reading: free memory as a share, swap used and free disk, in GB. macOS and Linux; elsewhere
    a reading that never asks for a change."""
    disk = shutil.disk_usage(os.getcwd()).free / 1e9
    try:
        if platform.system() == "Darwin":
            vm = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5, env=procenv.minimal()).stdout
            page = int(vm.split("page size of ")[1].split()[0])
            pages = {k.strip(): int(v.strip().rstrip(".")) for k, v in
                     (line.split(":") for line in vm.splitlines()[1:] if ":" in line)}
            total = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5, env=procenv.minimal()).stdout)
            free = (pages.get("Pages free", 0) + pages.get("Pages inactive", 0) + pages.get("Pages speculative", 0)) * page
            sw = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True, timeout=5, env=procenv.minimal()).stdout
            used = float(sw.split("used = ")[1].split()[0].rstrip("M")) / 1024
            return {"mem_free": free / total, "swap_gb": used, "disk_free_gb": disk}
        if platform.system() == "Linux":
            mi = {k: int(v.split()[0]) for k, v in (l.split(":") for l in open("/proc/meminfo"))}
            return {"mem_free": mi["MemAvailable"] / mi["MemTotal"], "swap_gb": (mi["SwapTotal"] - mi["SwapFree"]) / 1e6,
                    "disk_free_gb": disk}
    except (OSError, ValueError, IndexError, KeyError, subprocess.SubprocessError):
        pass
    return {"mem_free": 0.2, "swap_gb": 0.0, "disk_free_gb": disk}


# ---------------------------------------------------------------------------------------------- a real world run
SCHEDULE = "schedule.json"


def _member_id(run):
    return run.parent.name if run.name == "run" else run.name


def _typed(key, value):
    d = DEFAULTS[key]
    if isinstance(d, bool):
        if value.lower() not in ("true", "false", "on", "off"):
            raise ValueError("%s takes true or false" % key)
        return value.lower() in ("true", "on")
    return type(d)(value)


def plan(world_dir, runs, settings=(), building=(), free=(), verified=(), r=None, now=None):
    """What to start now in a real world run, from each member run's own state.json and a reading of this machine.
    It reads the runs and writes only the world's schedule.json (the switches, the guard, the builders the
    coordinator said it started). Nothing here edits a run: the actions are commands for the coordinator."""
    import json
    import time
    from pathlib import Path
    world_dir = Path(world_dir)
    now = time.time() if now is None else now
    path = world_dir / SCHEDULE
    doc = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    doc.setdefault("format", "construct-schedule"); doc.setdefault("version", 1)
    conf, held, done = doc.setdefault("config", {}), doc.setdefault("building", {}), set(doc.setdefault("verified", []))
    for kv in settings:
        k, _, v = kv.partition("=")
        if k not in DEFAULTS:
            raise ValueError("no switch %s (switches: %s)" % (k, ", ".join(DEFAULTS)))
        conf[k] = _typed(k, v)
    cfg = dict(DEFAULTS, **conf)
    for m in building:
        held[m] = now
    for m in free:
        held.pop(m, None)
    done |= set(verified)
    g = Guard(cfg)
    gs = doc.get("guard") or {}
    g.limit, g.calm, g.swap = gs.get("limit", cfg["start_jobs"]), gs.get("calm", 0), gs.get("swap")
    limit = g.read(now, r or reading())
    doc["guard"] = {"limit": limit, "calm": g.calm, "swap": g.swap}
    if g.log:
        doc.setdefault("log", []).extend([list(x) for x in g.log])
        doc["log"] = doc["log"][-200:]
    rows, actions = [], []
    for run in runs:
        run = Path(run)
        st = json.loads((run / "state.json").read_text(encoding="utf-8"))
        mid = _member_id(run)
        if st["status"] == "stopped":   # running or paused (a paused run resumes with `rounds status`) still works
            state = "verified" if mid in done else "accepted"
            held.pop(mid, None)
        elif st.get("step") == "packet":
            state = "judging"
        elif mid in held:
            state = "building"
        else:
            state = "ready"
        rows.append({"member": mid, "run": str(run), "state": state, "round": st["round"], "best": st.get("best_round"),
                     "no_gain": st.get("no_gain", 0), "stop": st.get("stop"), "max_rounds": st.get("max_rounds")})
    building_n = sum(1 for x in rows if x["state"] == "building")
    judging_n = sum(1 for x in rows if x["state"] == "judging")
    free_slots = limit - building_n - judging_n * (1 if cfg["pipeline"] else 2)
    for x in sorted((x for x in rows if x["state"] == "ready"), key=lambda x: (x["round"], x["member"])):
        if free_slots <= 0:
            break
        fresh = cfg["fresh_on_plateau"] and x["no_gain"] == 1
        actions.append({"do": "build", "member": x["member"], "brief": str(Path(x["run"]) / "brief.md"),
                        "text": "start a builder for %s round %d from %s%s; then `world schedule --building %s`" % (
                            x["member"], x["round"], Path(x["run"]) / "brief.md",
                            " (a fresh builder: its last round did not win, so nothing from that builder carries over)"
                            if fresh else "", x["member"])})
        free_slots -= 1
    for x in rows:
        if x["state"] == "judging":
            actions.append({"do": "judge", "member": x["member"], "text": "%s round %d: its packet goes to ONE fresh critic "
                            "(its builder is free for another member)" % (x["member"], x["round"])})
        stop = x["stop"] or ""
        if x["state"] == "accepted" and stop.startswith("the %d-round cap" % (x["max_rounds"] or 0)) and cfg["extend_improving"]                 and x["best"] is not None and (x["round"] - 1) - x["best"] <= cfg["improving_window"]                 and (x["max_rounds"] or 0) < cfg["extend_ceiling"]:
            n = min(cfg["extend_by"], cfg["extend_ceiling"] - x["max_rounds"])
            actions.append({"do": "extend", "member": x["member"], "text": "%s stopped at its cap still improving (best "
                            "round %d of %d): `construct rounds extend --rounds %d --dir %s` (the world's switch "
                            "extend_improving, set by its owner)" % (x["member"], x["best"], x["round"] - 1, n, x["run"])})
        elif x["state"] == "accepted" and cfg["light_accept"]:
            actions.append({"do": "accept", "member": x["member"], "text": "accept %s lightly: its rounds stopped (%s), "
                            "and `construct world list %s --id %s` shows its placement clean" % (
                                x["member"], stop or "done", world_dir, x["member"])})
    pending = [x["member"] for x in rows if x["state"] == "accepted"]
    all_stopped = rows and all(x["state"] in ("accepted", "verified") for x in rows)
    if pending and (not cfg["light_accept"] or len(pending) >= cfg["checkpoint_every"] or all_stopped):
        actions.append({"do": "verify", "members": pending, "text": "full verification of the world (a checkpoint): "
                        "`construct check %s`, then `world schedule --verified %s`" % (world_dir / "world.json", ",".join(pending))})
    doc["verified"] = sorted(done)
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return {"limit": limit, "config": cfg, "members": rows, "actions": actions,
            "counts": {s: sum(1 for x in rows if x["state"] == s) for s in ("ready", "building", "judging", "accepted", "verified")}}
