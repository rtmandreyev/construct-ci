"""A project's or a world's budget, in rounds and/or tokens (docs/PORTABLE.md).

    construct budget FOLDER --rounds 12            a construct's run: at most 12 recorded rounds
    construct budget WORLD --rounds 60 --tokens 40000000    a world: summed over its members
    construct budget FOLDER                        what is spent against it
    construct budget FOLDER --clear                no budget

There is no budget unless the user sets one. It is kept as budget.json in the project's (or the world's) folder, so it
travels with a pack. The rounds count the recorded rounds (rounds.md's sections); the tokens are the opt-in usage
(usage.py: every token a session moved), so a token budget is set only while usage is on, and is not checked while it
is off (status says so). A world's budget counts its members' runs (each placed construct's own project, or its copy
when the rounds ran there) and the world's own; a member's run finds the world it belongs to beside it or above it.

The rounds check it before each round and at packet time: at the limit the run is paused cleanly with its resume point
recorded (status `paused`, never stopped), and raising the budget lets `rounds status` resume it.
"""

import json
import time
from pathlib import Path

NAME = "budget.json"
FORMAT = "construct-budget"
VERSION = 1


class BudgetError(ValueError):
    pass


def read(folder):
    try:
        doc = json.loads(Path(folder, NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        return None
    out = {k: doc[k] for k in ("rounds", "tokens") if isinstance(doc.get(k), int) and not isinstance(doc[k], bool)}
    return out or None


def _write(folder, doc):
    p = Path(folder, NAME)
    tmp = p.with_name("." + NAME + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def set_budget(folder, rounds=None, tokens=None, clear=False):
    """Set (or with `clear`, remove) the folder's budget; returns it (None when cleared). A token budget needs the
    opt-in usage on: without it the tokens cannot be read, and a budget nobody can check is no budget."""
    from . import usage
    folder = Path(folder)
    if not folder.is_dir():
        raise BudgetError("%s is not a folder" % folder)
    if clear:
        if rounds is not None or tokens is not None:
            raise BudgetError("--clear removes the budget: give it alone")
        Path(folder, NAME).unlink(missing_ok=True)
        return None
    for name, v in (("rounds", rounds), ("tokens", tokens)):
        if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 1):
            raise BudgetError("--%s is a whole number, at least 1" % name)
    if tokens is not None and not usage.enabled():
        raise BudgetError("a token budget needs the usage on (the tokens are read from the hosts' own records, only "
                          "with the user's yes: `construct metrics --usage on`); a rounds budget needs nothing")
    doc = dict(read(folder) or {})
    if rounds is not None:
        doc["rounds"] = rounds
    if tokens is not None:
        doc["tokens"] = tokens
    if not doc:
        raise BudgetError("give --rounds N and/or --tokens N (or --clear)")
    _write(folder, dict(doc, format=FORMAT, version=VERSION, set=time.strftime("%Y-%m-%dT%H:%M:%S")))
    return doc


def _rounds_of(folder):
    from . import usage
    try:   # the run's state wherever it is kept: the folder, or its run folder (rounds start --dir run)
        st = json.loads(Path(usage.run_dir(folder) or folder, "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    hist = st.get("history") if isinstance(st, dict) and st.get("format") == "construct-rounds" else None
    return len(hist) if isinstance(hist, list) else 0


def _tokens_of(folder):
    from . import usage
    m = usage.measure(folder)
    u = m.get("usage")
    return usage.total(u["tokens"]) if u and u.get("tokens") else 0


def run_folders(folder):
    """The folders whose runs a budget at `folder` counts: the folder itself and, for a world, its members'."""
    from . import portable
    folder = Path(folder).resolve()
    out = [folder]
    if (folder / "world.json").is_file():
        for m in portable.members(folder):
            if m.get("folder") and Path(m["folder"]) not in out:
                out.append(Path(m["folder"]))
    return out


def spent(folder, tokens=False):
    """{"rounds": recorded rounds, "tokens": tokens moved (None: not read)} for what the folder's budget counts."""
    from . import usage
    folders = run_folders(folder)
    out = {"rounds": sum(_rounds_of(f) for f in folders), "tokens": None}
    if tokens and usage.enabled():
        out["tokens"] = sum(_tokens_of(f) for f in folders)
    return out


def _worlds_around(folder):
    """Worlds with a budget that might hold this run: above it (a copy's folder, constructs/<key>/) or beside it (a
    project placed in a world of the same projects folder)."""
    folder = Path(folder).resolve()
    seen, out = set(), []
    cands = [folder.parent, folder.parent.parent, folder.parent.parent.parent]
    try:
        cands += sorted(p for p in folder.parent.iterdir() if p.is_dir() and p != folder)
    except OSError:
        pass
    for c in cands:
        try:   # a neighbour we may not read (e.g. /tmp/snap-private-tmp on Linux) holds no world of ours
            here = (c / "world.json").is_file() and (c / NAME).is_file()
        except OSError:
            here = False
        if c in seen or not here:
            continue
        seen.add(c)
        out.append(c)
    return out


def home_of(folder):
    """The project a run belongs to: a run folder inside a project (rounds start --dir run) answers to the
    project's budget.json at the top; any other folder is its own."""
    from . import usage
    folder = Path(folder).resolve()
    parent = folder.parent
    if parent != folder and not (folder / NAME).is_file() and \
            any((parent / n).is_file() for n in ("scene.json", "scene.params.json", "project.json")) and \
            not any((folder / n).is_file() for n in ("scene.json", "world.json", "project.json")) and \
            usage.run_dir(parent) == folder:
        return parent
    return folder


def governing(folder):
    """[(the budget's folder, its budget, "own" or "world")]: the run's own budget, and its world's."""
    folder = home_of(folder)
    out = []
    own = read(folder)
    if own:
        out.append((folder, own, "world" if (folder / "world.json").is_file() else "own"))
    for w in _worlds_around(folder):
        b = read(w)
        if b and folder in run_folders(w):
            out.append((w, b, "world"))
    return out


def check(folder):
    """Why another round may not run now (a budget at its limit), or None."""
    for owner, b, kind in governing(folder):
        sp = spent(owner, tokens="tokens" in b)
        whose = "this run's" if kind == "own" else "the world %s's" % owner.name
        if b.get("rounds") and sp["rounds"] >= b["rounds"]:
            return "%s budget of %d rounds is spent (%d recorded)" % (whose, b["rounds"], sp["rounds"])
        if b.get("tokens") and sp["tokens"] is not None and sp["tokens"] >= b["tokens"]:
            return "%s budget of %s tokens is spent (%s read)" % (whose, _n(b["tokens"]), _n(sp["tokens"]))
    return None


def _n(v):
    return "{:,}".format(int(v))


def lines(folder):
    """What is spent against each budget that governs the folder, a line each ([] when there is none)."""
    out = []
    for owner, b, kind in governing(folder):
        sp = spent(owner, tokens="tokens" in b)
        bits = []
        if b.get("rounds"):
            bits.append("%d of %d rounds" % (sp["rounds"], b["rounds"]))
        if b.get("tokens"):
            bits.append("%s of %s tokens" % (_n(sp["tokens"]), _n(b["tokens"])) if sp["tokens"] is not None
                        else "tokens not read (usage is off), budget %s" % _n(b["tokens"]))
        whose = "Budget" if kind == "own" else "World %s's budget" % owner.name
        out.append("%s: %s." % (whose, "; ".join(bits)))
    return out


def summary(folder):
    """{"budget", "spent", "lines"} for a folder with a budget of its own, else None (a world's list, a pack)."""
    b = read(folder)
    if not b:
        return None
    return {"budget": b, "spent": spent(folder, tokens="tokens" in b), "lines": lines(folder)}
