"""Each project's time, tokens and cost, for the Desktop half's Metrics panel and the project's metrics.json.

Time and rounds come from the project's own folder (the rounds' state.json, the builds folder), as the engine
records them for every host. Tokens and cost come from Hermes's own session records (state.db, opened read only):

- A session belongs to the projects its Construct calls named (`project`, or `world` for construct_world), split by
  how many calls named each when it worked on several. A subagent (a builder, a critic) that made no Construct call
  of its own counts with the session that started it.
- Cost keeps Hermes's own status. "included" (a subscription) costs nothing per token; beside it stands what the same
  tokens would cost at the API's list prices, labelled as that and dated. "estimated" and "actual" are Hermes's own
  dollar figures. "unknown" stays unknown: no figure is made up for it.
- A list price comes from Hermes's own bundled pricing table when it has one, otherwise from prices.json beside this
  file. Every API-equivalent figure names the date of the prices it used.

Nothing here writes to Hermes, and nothing reads any other application's records.
"""

import json
import os
import re
import sqlite3
import threading
import time
from collections import Counter
from pathlib import Path

PRICES = Path(__file__).with_name("prices.json")
METRICS = "metrics.json"
BUILD = re.compile(r"^(\d{8})-(\d{6})-[0-9a-f]{4}$")
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
# a subscription route and the API whose list prices it mirrors
API_PROVIDER = {"openai-codex": "openai"}
PAID = ("estimated", "actual")
_SESSION_COLS = ("id", "parent_session_id", "model", "billing_provider", "cost_status", "estimated_cost_usd",
                 "actual_cost_usd", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens",
                 "reasoning_tokens", "started_at", "last_activity_at")
_lock = threading.Lock()
_scans = {}   # db path -> {"last": newest message id read, "calls": {session: Counter(project)}}


# ---------------------------------------------------------------------------- time (every host)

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
    try:
        return _iso(time.mktime(time.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S"))) if m else None
    except ValueError:
        return None


def time_of(folder):
    """Rounds and builds from a project's folder (the same numbers the engine writes into metrics.json)."""
    folder = Path(folder)
    out = {"rounds": 0, "best_round": None, "active_seconds": 0.0, "critic_seconds": 0.0, "status": None,
           "builds": 0, "first_build": None, "last_build": None}
    st = _read(folder / "state.json")
    if st and st.get("format") == "construct-rounds":
        hist = st.get("history") if isinstance(st.get("history"), list) else []
        try:
            active, critic = float(st.get("active_seconds") or 0.0), float(st.get("critic_seconds") or 0.0)
        except (TypeError, ValueError):
            active, critic = 0.0, 0.0
        out.update(rounds=len(hist), best_round=st.get("best_round"), status=st.get("stop") or st.get("status"),
                   tier=st.get("tier"), active_seconds=round(active, 1), critic_seconds=round(critic, 1))
    builds = folder / "builds"
    names = sorted(p.name for p in builds.iterdir() if p.is_dir() and BUILD.match(p.name)) if builds.is_dir() else []
    if names:
        out.update(builds=len(names), first_build=_build_time(names[0]), last_build=_build_time(names[-1]))
    return out


def add_times(times):
    """A world's time with its constructs': seconds, rounds and builds added; first and last build kept."""
    out = {"rounds": 0, "active_seconds": 0.0, "critic_seconds": 0.0, "builds": 0, "first_build": None,
           "last_build": None}
    for t in times:
        for k in ("rounds", "builds"):
            out[k] += int(t.get(k) or 0)
        for k in ("active_seconds", "critic_seconds"):
            out[k] = round(out[k] + float(t.get(k) or 0.0), 1)
        if t.get("first_build") and (not out["first_build"] or t["first_build"] < out["first_build"]):
            out["first_build"] = t["first_build"]
        if t.get("last_build") and (not out["last_build"] or t["last_build"] > out["last_build"]):
            out["last_build"] = t["last_build"]
    return out


# ---------------------------------------------------------------------------- Hermes's sessions (tokens, cost)

def _calls(obj, out):
    """Construct calls anywhere in a message's tool calls: direct ones, and ones a model sent through a wrapper
    call (`tool_call` with `calls: [{name, arguments}]`, its arguments a JSON string)."""
    if isinstance(obj, dict):
        name = obj.get("name")
        if isinstance(name, str) and name.startswith("construct_"):
            args = obj.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            if isinstance(args, dict):
                target = args.get("world") if name == "construct_world" and args.get("world") else args.get("project")
                if isinstance(target, str) and SLUG.match(target):
                    out.append(target)
        for key, value in obj.items():
            if key == "arguments" and isinstance(value, str) and "construct_" in value:
                try:
                    _calls(json.loads(value), out)
                except ValueError:
                    pass
            elif isinstance(value, (dict, list)):
                _calls(value, out)
    elif isinstance(obj, list):
        for value in obj:
            _calls(value, out)


def _connect(db_path):
    return sqlite3.connect("file:%s?mode=ro" % Path(db_path), uri=True, timeout=5)


def _scan(db, key):
    """Which projects each session's Construct calls named. The first read goes through every message once; later
    reads take only the messages added since (the newest id read is kept), so the panel stays quick."""
    with _lock:
        scan = _scans.setdefault(key, {"last": 0, "calls": {}})
        rows = db.execute(r"select id, session_id, tool_calls from messages where id > ? and tool_calls like "
                          r"'%construct\_%' escape '\' order by id", (scan["last"],)).fetchall()
        for mid, session, raw in rows:
            scan["last"] = max(scan["last"], mid)
            try:
                found = []
                _calls(json.loads(raw), found)
            except (TypeError, ValueError):
                continue
            if found:
                scan["calls"].setdefault(session, Counter()).update(found)
        return {s: Counter(c) for s, c in scan["calls"].items()}


def attribute(db_path):
    """{project: [(session, share)]}: each session's row and the part of it that belongs to the project."""
    if not db_path or not Path(db_path).is_file():
        return {}
    db = _connect(db_path)
    try:
        calls = _scan(db, str(Path(db_path).resolve()))
        db.row_factory = sqlite3.Row
        have = {r[1] for r in db.execute("pragma table_info(sessions)")}
        cols = ", ".join(c if c in have else "null as " + c for c in _SESSION_COLS)
        sessions = {r["id"]: dict(r) for r in db.execute("select %s from sessions" % cols)}
    finally:
        db.close()

    def shares(sid, seen=()):
        own = calls.get(sid)
        if own:
            total = sum(own.values())
            return {p: n / total for p, n in own.items()}
        parent = (sessions.get(sid) or {}).get("parent_session_id")
        if parent and parent not in seen and len(seen) < 32:   # a subagent with no Construct call: its parent's
            return shares(parent, seen + (sid,))
        return {}

    out = {}
    for sid, row in sessions.items():
        for project, share in shares(sid).items():
            out.setdefault(project, []).append((row, share))
    return out


# ---------------------------------------------------------------------------- prices and cost

def _hermes_price(model, provider):
    """A list price from Hermes's own bundled pricing table (no network): per million tokens, with its version."""
    try:
        from agent import usage_pricing as up
        entry = up._lookup_official_docs_pricing(up.BillingRoute(provider=provider, model=model))
    except Exception:   # an older or newer Hermes, or outside Hermes (tests)
        return None
    if not entry or not entry.input_cost_per_million or entry.output_cost_per_million is None:
        return None
    rate = lambda v, default: float(v) if v is not None else default
    inp = float(entry.input_cost_per_million)
    return {"input": inp, "cached_input": rate(entry.cache_read_cost_per_million, inp),
            "cache_write": rate(entry.cache_write_cost_per_million, inp), "output": float(entry.output_cost_per_million),
            "date": entry.pricing_version or "Hermes's bundled prices", "from": "Hermes"}


def price_list(path=PRICES):
    doc = _read(path) or {}
    return doc if isinstance(doc.get("models"), dict) else {"models": {}}


def price(model, billing_provider, hermes=True, path=PRICES):
    """What a million tokens of this model cost at the API's list prices, and the date of those prices; None when
    no price is known (then no API-equivalent figure is shown)."""
    if not model:
        return None
    provider = API_PROVIDER.get(billing_provider, billing_provider)
    found = _hermes_price(model, provider) if hermes and provider else None
    if found:
        return found
    doc = price_list(path)
    row = doc["models"].get(model)
    if not isinstance(row, dict) or not isinstance(row.get("input"), (int, float)) or not isinstance(row.get("output"), (int, float)):
        return None
    return {"input": float(row["input"]), "cached_input": float(row.get("cached_input", row["input"])),
            "cache_write": float(row.get("cache_write", row["input"])), "output": float(row["output"]),
            "date": str(row.get("date") or doc.get("date") or "undated"), "from": "Construct's price list"}


def _status(row):
    status = row.get("cost_status")
    return status if status in PAID + ("included", "unknown") else "unknown"


def summarise(pairs, hermes=True, prices=PRICES):
    """Tokens and cost of (session, share) pairs: a project's, or a world's with its constructs'."""
    tok = {"new": 0.0, "cached": 0.0, "cache_write": 0.0, "output": 0.0, "reasoning": 0.0}
    cost = {"paid_usd": None, "paid_status": [], "included_sessions": 0, "api_equivalent_usd": None,
            "unpriced_sessions": 0, "price_dates": [], "unknown_sessions": 0, "unknown_models": []}
    models, seen, shared = set(), set(), set()
    for row, share in pairs:
        if share <= 0:
            continue
        n = {"new": row.get("input_tokens"), "cached": row.get("cache_read_tokens"),
             "cache_write": row.get("cache_write_tokens"), "output": row.get("output_tokens"),
             "reasoning": row.get("reasoning_tokens")}
        for k, v in n.items():
            tok[k] += (v or 0) * share
        if row.get("model"):
            models.add(row["model"])
        first = row["id"] not in seen
        seen.add(row["id"])
        if share < 0.999:
            shared.add(row["id"])
        status = _status(row)
        if status in PAID:
            usd = row.get("actual_cost_usd") if status == "actual" and row.get("actual_cost_usd") is not None \
                else row.get("estimated_cost_usd")
            cost["paid_usd"] = (cost["paid_usd"] or 0.0) + float(usd or 0.0) * share
            if status not in cost["paid_status"]:
                cost["paid_status"].append(status)
        elif status == "included":
            cost["included_sessions"] += first
            p = price(row.get("model"), row.get("billing_provider"), hermes=hermes, path=prices)
            if p is None:
                cost["unpriced_sessions"] += first
                continue
            usd = ((n["new"] or 0) * p["input"] + (n["cached"] or 0) * p["cached_input"]
                   + (n["cache_write"] or 0) * p["cache_write"] + (n["output"] or 0) * p["output"]) / 1e6
            cost["api_equivalent_usd"] = (cost["api_equivalent_usd"] or 0.0) + usd * share
            if p["date"] not in cost["price_dates"]:
                cost["price_dates"].append(p["date"])
        else:
            cost["unknown_sessions"] += first
            if row.get("model") and row["model"] not in cost["unknown_models"]:
                cost["unknown_models"].append(row["model"])
    for k in ("paid_usd", "api_equivalent_usd"):
        if cost[k] is not None:
            cost[k] = round(cost[k], 4)
    tokens = {k: int(round(v)) for k, v in tok.items()}
    tokens.update(sessions=len(seen), shared_sessions=len(shared), models=sorted(models))
    return {"tokens": tokens, "cost": cost}


# ---------------------------------------------------------------------------- words

def count(n):
    n = n or 0
    return "%.1fM" % (n / 1e6) if n >= 1e6 else "%dk" % round(n / 1e3) if n >= 1e3 else str(int(n))


def minutes(seconds):
    m = int((seconds or 0) / 60 + 0.5)
    return "%dh %02dm" % (m // 60, m % 60) if m >= 60 else "%d min" % m


def cost_lines(cost):
    """The cost in words, each kind under its own label: paid, included (with its API equivalent), unknown."""
    out = []
    if cost.get("paid_usd") is not None:
        out.append("Paid: $%.2f (%s by Hermes)" % (cost["paid_usd"], " and ".join(cost.get("paid_status") or ["estimated"])))
    if cost.get("included_sessions"):
        n = cost["included_sessions"]
        line = "Included in your subscription (%d session%s)" % (n, "" if n == 1 else "s")
        if cost.get("api_equivalent_usd") is not None:
            line += "; API equivalent $%.2f at list prices dated %s" % (cost["api_equivalent_usd"], ", ".join(cost["price_dates"]))
            if cost.get("unpriced_sessions"):
                line += " (%d session%s with no list price)" % (cost["unpriced_sessions"], "" if cost["unpriced_sessions"] == 1 else "s")
        else:
            line += "; no list price known for an API equivalent"
        out.append(line)
    if cost.get("unknown_sessions"):
        n = cost["unknown_sessions"]
        models = ", ".join(cost.get("unknown_models") or [])
        out.append("Unknown for %d session%s%s (Hermes recorded no cost)" % (n, "" if n == 1 else "s",
                                                                                ": " + models if models else ""))
    return out


def lines(time_, usage):
    """The panel's lines: rounds and time for every host, tokens and cost when Hermes recorded them."""
    out = []
    t = time_ or {}
    if t.get("rounds"):
        out.append("Rounds: %d%s" % (t["rounds"], " (best: round %s)" % t["best_round"] if t.get("best_round") else ""))
    if t.get("active_seconds") or t.get("critic_seconds"):
        out.append("Time: %s active, %s critic" % (minutes(t.get("active_seconds")), minutes(t.get("critic_seconds"))))
    if t.get("builds"):
        out.append("Builds: %d" % t["builds"])
    if not usage or not usage["tokens"]["sessions"]:
        out.append("Tokens: none recorded (Hermes records them for its own sessions)")
        return out
    k = usage["tokens"]
    out.append("Tokens: %s new, %s cached, %s output (%d session%s: %s)" % (
        count(k["new"]), count(k["cached"]), count(k["output"]), k["sessions"], "" if k["sessions"] == 1 else "s",
        ", ".join(k["models"]) or "model not recorded"))
    if k.get("shared_sessions"):
        out.append("%d session%s also worked on other projects: split by their Construct calls" % (
            k["shared_sessions"], "" if k["shared_sessions"] == 1 else "s"))
    return out + cost_lines(usage["cost"])


# ---------------------------------------------------------------------------- the record in the project's folder

def state_db(data_dir):
    """Hermes's session records for the profile whose plugin data this is (<home>/plugin-data/construct)."""
    return Path(data_dir).resolve().parent.parent / "state.db"


def record(folder, project, db_path):
    """Write metrics.json into a project's folder: its time, and the tokens and cost Hermes recorded for it."""
    folder = Path(folder)
    old = _read(folder / METRICS) or {}
    usage = summarise(attribute(db_path).get(project, []))
    doc = dict(old)
    doc.update(format="construct-metrics", version=1, updated=_iso(time.time()), time=time_of(folder),
               tokens=usage["tokens"], cost=usage["cost"], host="hermes")
    tmp = folder / (METRICS + ".tmp-%d" % os.getpid())
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(folder / METRICS)
    return doc


def record_later(folder, project, db_path):
    """record() in the background: the first read of a large state.db takes a few seconds, never the tool's."""
    def run():
        try:
            record(folder, project, db_path)
        except Exception:
            pass
    threading.Thread(target=run, name="construct-metrics", daemon=True).start()
