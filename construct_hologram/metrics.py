"""A project's metrics: how long it took and how many rounds, kept as `metrics.json` in the project's folder so the
numbers travel with the construct.

The engine records what every host can know: the rounds (active and critic seconds, rounds, the best round, how the
run ended), the builds kept in the folder (how many, the first and the last) and the Construct version that wrote
the record (`engine`: this one and the first). A host may add what only it knows
under its own keys (the Hermes plugin adds `tokens` and `cost` from Hermes's own session records); the engine keeps
those keys when it rewrites the file, and never reads another application's logs.

    record(folder)        writes metrics.json from the folder's rounds and builds (and keeps a host's keys)
    measure(folder)       the same numbers without writing
    lines(record)         a few plain lines for a reply or a page
"""

import json
import os
import re
import time
from pathlib import Path

NAME = "metrics.json"
FORMAT = "construct-metrics"
VERSION = 1
BUILD = re.compile(r"^(\d{8})-(\d{6})-[0-9a-f]{4}$")
OWN = ("format", "version", "updated", "time", "engine")   # what the engine writes; anything else is a host's


def _read(path):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ts)) if ts else None


def _build_time(name):
    m = BUILD.match(name)
    if not m:
        return None
    try:
        return _iso(time.mktime(time.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")))
    except ValueError:
        return None


def measure(folder):
    """The time a project took, from what its folder holds: the rounds' state and the builds folder."""
    folder = Path(folder)
    out = {"rounds": 0, "best_round": None, "active_seconds": 0.0, "critic_seconds": 0.0, "status": None,
           "builds": 0, "first_build": None, "last_build": None}
    st = _read(folder / "state.json")
    if st and st.get("format") == "construct-rounds":
        hist = st.get("history") if isinstance(st.get("history"), list) else []
        out.update(rounds=len(hist), best_round=st.get("best_round"), status=st.get("stop") or st.get("status"),
                   tier=st.get("tier"), active_seconds=round(float(st.get("active_seconds") or 0.0), 1),
                   critic_seconds=round(float(st.get("critic_seconds") or 0.0), 1))
        lk = [{"round": h.get("round"), "views": h["likeness"]} for h in hist if isinstance(h, dict) and h.get("likeness")]
        if lk:   # the likeness gate's measure, each round (rounds.py)
            out["likeness"] = lk
    builds = folder / "builds"
    names = sorted(p.name for p in builds.iterdir() if p.is_dir() and BUILD.match(p.name)) if builds.is_dir() else []
    if names:
        out.update(builds=len(names), first_build=_build_time(names[0]), last_build=_build_time(names[-1]))
    return out


def _engine(old):
    """The Construct version that wrote this record, and the first one that did (a run resumed on a newer one)."""
    from .product import VERSION as current
    first = old.get("first") if isinstance(old, dict) and isinstance(old.get("first"), str) else current
    return {"version": current, "first": first}


def record(folder, extra=None):
    """Write metrics.json into the folder: the engine's numbers, a host's keys kept (or replaced by `extra`)."""
    folder = Path(folder)
    old = _read(folder / NAME) or {}
    doc = {k: v for k, v in old.items() if k not in OWN}
    doc.update(extra or {})
    doc.update(format=FORMAT, version=VERSION, updated=_iso(time.time()), time=measure(folder),
               engine=_engine(old.get("engine")))
    path = folder / NAME
    tmp = path.with_suffix(".tmp-%d" % os.getpid())
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
    return doc


def minutes(seconds):
    m = int((seconds or 0) / 60 + 0.5)
    return "%dh %02dm" % (m // 60, m % 60) if m >= 60 else "%d min" % m


def lines(doc):
    """The time part as plain lines (a host adds its own lines for its own keys)."""
    t = (doc or {}).get("time") or {}
    out = []
    if t.get("rounds"):
        best = " (best: round %s)" % t["best_round"] if t.get("best_round") else ""
        out.append("Rounds: %d%s" % (t["rounds"], best))
    if t.get("active_seconds") or t.get("critic_seconds"):
        out.append("Time: %s active, %s critic" % (minutes(t.get("active_seconds")), minutes(t.get("critic_seconds"))))
    if t.get("builds"):
        out.append("Builds: %d (first %s, last %s)" % (t["builds"], t.get("first_build"), t.get("last_build")))
    return out
