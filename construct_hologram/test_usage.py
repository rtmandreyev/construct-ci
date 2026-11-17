"""Token usage on every surface, from SYNTHETIC host records (never a real transcript): Claude Code, Codex,
Antigravity and Hermes; which sessions count toward a project; prices, unknown models and quotas; the off switch;
the record and the page; the CLI and `rounds record --critic-session`."""

import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from . import usage
from .test_metrics import HomeAway

SECRET = "SECRET CONVERSATION TEXT"   # in every synthetic transcript: it must never reach a record or a page


def jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def claude_message(session, cwd, mid, model="claude-opus-5-5", inp=10, cached=1000, w5=100, w1h=0, out=50, tools=()):
    usage_ = {"input_tokens": inp, "cache_read_input_tokens": cached, "cache_creation_input_tokens": w5 + w1h,
              "output_tokens": out, "cache_creation": {"ephemeral_5m_input_tokens": w5, "ephemeral_1h_input_tokens": w1h}}
    return {"type": "assistant", "sessionId": session, "cwd": str(cwd), "timestamp": "2026-11-15T10:00:00Z",
            "message": {"id": mid, "model": model, "role": "assistant", "usage": usage_,
                        "content": [{"type": "text", "text": SECRET}] + [
                            {"type": "tool_use", "id": t, "name": "Bash", "input": {"command": SECRET}} for t in tools]}}


class Readers(HomeAway):
    def setUp(self):
        super().setUp()
        os.environ["CONSTRUCT_USAGE"] = "on"   # the user agreed (in a test, for every host)
        self.home = Path(self._home.name)
        self.project = self.home / "work" / "parthenon"
        self.project.mkdir(parents=True)
        self.sibling = self.home / "work" / "parthenon_old"   # its folder name starts with the project's
        self.sibling.mkdir()

    # ------------------------------------------------------------------ Claude Code
    def claude(self):
        root = self.home / ".claude" / "projects"
        slug = usage.claude_slug(self.project)
        rows = [claude_message("s1", self.project, "m1"),
                claude_message("s1", self.project, "m1"),                       # the same message, a second block
                claude_message("s1", self.project / "out", "m2", out=70, tools=("t1",)),   # a subfolder still counts
                claude_message("s1", self.project / "out", "m2", out=70, tools=("t2",)),   # its second block: a call
                claude_message("s1", self.home, "m3", out=999),                 # it moved outside: not this project
                {"type": "user", "sessionId": "s1", "cwd": str(self.project), "message": {"content": SECRET}}]
        jsonl(root / slug / "s1.jsonl", rows)
        jsonl(root / slug / "s1" / "subagents" / "agent-a.jsonl",
              [claude_message("agent-a", self.project, "m4", model="claude-haiku-5-5", out=5)])
        jsonl(root / usage.claude_slug(self.sibling) / "s2.jsonl", [claude_message("s2", self.sibling, "m5", out=500)])
        jsonl(root / "-elsewhere" / "s3.jsonl", [claude_message("s3", "/elsewhere", "m6", model="claude-sonnet-5-5", out=7)])
        return root

    def test_claude_code_counts_messages_once_by_folder_and_subagents_with_their_session(self):
        self.claude()
        recs = usage.claude_code_sessions(self.project)
        by = {(r["id"], r["model"]): r for r in recs}
        self.assertEqual(set(by), {("s1", "claude-opus-5-5"), ("s1", "claude-haiku-5-5")})   # the sibling's: no
        self.assertEqual(by[("s1", "claude-opus-5-5")]["tokens"]["output"], 50 + 70)       # m1 once, m3 outside
        self.assertEqual(by[("s1", "claude-opus-5-5")]["tokens"]["cached"], 2000)
        self.assertEqual(by[("s1", "claude-haiku-5-5")]["tokens"]["output"], 5)
        self.assertEqual(by[("s1", "claude-opus-5-5")]["tool_calls"], 2)                  # t1 and t2, once each
        # a recorded session counts wholly, wherever it ran
        recs = usage.claude_code_sessions(None, ids={"s3"})
        self.assertEqual([(r["id"], r["model"], r["tokens"]["output"]) for r in recs], [("s3", "claude-sonnet-5-5", 7)])

    def test_cache_writes_are_priced_by_their_ttl(self):
        t = usage._tokens(new=1_000_000, cache_write=1_000_000, cache_write_1h=1_000_000)
        self.assertAlmostEqual(usage.estimate(t, usage.price("claude-opus-5-5")), 4.0 + 5.0 + 8.0)

    # ------------------------------------------------------------------ Codex
    def codex(self):
        root = self.home / ".codex" / "sessions" / "2026" / "11" / "15"
        def token(inp, cached, out):
            return {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {
                "input_tokens": inp, "cached_input_tokens": cached, "cache_write_input_tokens": 0,
                "output_tokens": out, "reasoning_output_tokens": 3, "total_tokens": inp + out}}}}
        jsonl(root / "rollout-a.jsonl", [
            {"type": "session_meta", "payload": {"id": "cx-1", "cwd": str(self.project), "base_instructions": SECRET}},
            {"type": "turn_context", "payload": {"cwd": str(self.project), "model": "gpt-6.1-sol"}},
            token(1000, 400, 20), {"type": "response_item", "payload": {"type": "message", "content": SECRET}},
            {"type": "response_item", "payload": {"type": "function_call", "name": "shell", "arguments": SECRET}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "apply_patch", "input": SECRET}},
            token(5000, 3000, 90)])
        jsonl(root / "rollout-b.jsonl", [
            {"type": "session_meta", "payload": {"id": "cx-2", "cwd": str(self.sibling)}},
            {"type": "turn_context", "payload": {"model": "gpt-6.1-sol"}}, token(77, 0, 7)])

    def test_codex_takes_the_last_cumulative_count_of_the_projects_sessions(self):
        self.codex()
        recs = usage.codex_sessions(self.project)
        self.assertEqual(len(recs), 1)
        r = recs[0]
        self.assertEqual((r["id"], r["model"]), ("cx-1", "gpt-6.1-sol"))
        self.assertEqual((r["tokens"]["new"], r["tokens"]["cached"], r["tokens"]["output"]), (2000, 3000, 90))
        self.assertEqual(r["tool_calls"], 2)
        self.assertEqual([x["id"] for x in usage.codex_sessions(None, ids={"cx-2"})], ["cx-2"])

    # ------------------------------------------------------------------ Antigravity
    def antigravity(self, cid="ag-1"):
        f = self.home / ".gemini" / "antigravity" / "brain" / cid / ".system_generated" / "logs" / "transcript_full.jsonl"
        jsonl(f, [{"type": "USER_INPUT", "content": SECRET, "step_index": 0},
                  {"type": "PLANNER_RESPONSE", "input_tokens": 1400, "cache_read_tokens": 0, "output_tokens": 25,
                   "tool_calls": [{"name": "view_file", "args": SECRET}, {"name": "run_command", "args": SECRET}]},
                  {"type": "PLANNER_RESPONSE", "input_tokens": 600, "cache_read_tokens": 9000, "output_tokens": 75},
                  {"type": "CHECKPOINT", "content": SECRET, "input_tokens": 0, "cache_read_tokens": 0, "output_tokens": 0}])

    def test_antigravity_counts_only_recorded_conversations_with_the_model_the_run_recorded(self):
        self.antigravity()
        self.assertEqual(usage.project_sessions(self.project), [])   # no folder in its records: never by folder
        usage.add_session(self.project, "antigravity", "ag-1", "gemini-4-hydrogen", "critic")
        recs = usage.project_sessions(self.project)
        self.assertEqual(len(recs), 1)
        r = recs[0]
        self.assertEqual((r["host"], r["model"], r["role"]), ("antigravity", "gemini-4-hydrogen", "critic"))
        self.assertEqual((r["tokens"]["new"], r["tokens"]["cached"], r["tokens"]["output"]), (2000, 9000, 100))
        self.assertEqual(r["tool_calls"], 2)
        s = usage.summarise(recs)
        self.assertIsNone(s["cost"]["api_equivalent_usd"])   # a subscription quota with no public price: tokens only
        self.assertEqual(usage.cost_lines(s["cost"]), ["Tokens only for 1 session (gemini-4-hydrogen: no public list price)"])

    # ------------------------------------------------------------------ every host together
    def test_one_project_on_every_host_and_its_record_and_page(self):
        self.claude()
        self.codex()
        self.antigravity()
        usage.add_session(self.project, "antigravity", "ag-1", "gemini-4-hydrogen", "critic")
        usage.add_note(self.project, "Antigravity weekly Gemini quota: 6%", "antigravity")
        m, page = usage.write(self.project, html=True)
        self.assertNotIn("$", "\n".join(m["lines"]) + usage.one_line(m["usage"]))   # no dollars unless asked
        self.assertIn("Builder / critic:", "\n".join(m["lines"]))
        self.assertIn("Largest:", "\n".join(m["lines"]))
        hosts = {g["host"] for g in m["usage"]["by"]}
        self.assertEqual(hosts, {"claude-code", "codex", "antigravity"})
        roles = {(g["host"], g["role"]) for g in m["usage"]["by"]}
        self.assertIn(("antigravity", "critic"), roles)
        line = usage.one_line(m["usage"], page, estimate=True)
        self.assertIn("estimate at API list prices (2026-09, 2026-11-03), not a bill", line)
        self.assertIn("tool calls", line)
        self.assertIn(str(page), line)
        self.assertIn("Host-reported: Antigravity weekly Gemini quota: 6%", "\n".join(m["lines"]))
        doc = json.loads((self.project / "metrics.json").read_text())
        self.assertEqual(doc["sessions"][0]["id"], "ag-1")             # what the project records stays
        self.assertEqual(doc["usage"]["sessions"], 3)
        html = page.read_text()
        self.assertIn("<title>parthenon: usage</title>", html)
        self.assertIn("Tool calls", html)
        self.assertNotIn("not a bill", html)                           # no money on the page unless asked
        self.assertIn("not a bill", usage.write(self.project, html=True, estimate=True)[1].read_text())
        self.assertNotIn("<script", html)                              # self-contained: no script, nothing fetched
        self.assertNotRegex(html, r'(src|href)="https?:')
        for f in (self.project / "metrics.json", page):                # usage numbers only, never conversation text
            self.assertNotIn(SECRET, f.read_text())

    def test_nothing_is_read_before_a_yes_and_a_yes_is_per_host(self):
        self.claude()
        self.codex()
        os.environ.pop("CONSTRUCT_USAGE", None)
        self.assertEqual(usage.consent(), {h: False for h in usage.HOSTS})      # off by default
        self.assertEqual(usage.project_sessions(self.project), [])
        m, _ = usage.write(self.project, html=False)
        self.assertIsNone(m["usage"])
        self.assertTrue(json.loads((self.project / "metrics.json").read_text())["usage"]["off"])
        self.assertIn("Usage: not read", usage.one_line(m["usage"]))
        ask = usage.ask_text(["claude-code", "codex"])
        self.assertIn("~/.claude/projects/*/*.jsonl", ask)
        self.assertIn("nothing leaves this machine", ask)
        usage.set_consent(True, ["codex"])                                      # yes for Codex only
        self.assertEqual({r["host"] for r in usage.project_sessions(self.project)}, {"codex"})
        stored = json.loads(usage.config_path().read_text())["usage"]
        self.assertEqual(stored["codex"], True)
        os.environ["CONSTRUCT_USAGE"] = "off"                                   # the hard switch wins
        self.assertEqual(usage.project_sessions(self.project), [])
        os.environ.pop("CONSTRUCT_USAGE")
        usage.set_consent(False, ["codex"])                                     # taken back
        self.assertFalse(usage.enabled())
        with self.assertRaises(ValueError):
            usage.set_consent(True, ["slack"])

    def test_sessions_and_notes_are_checked(self):
        for bad in ("nohost", "slack:abc", "claude-code:", "codex:../../x"):
            with self.assertRaises(ValueError, msg=bad):
                usage.parse_session(bad)
        self.assertEqual(usage.parse_session("antigravity:1f2e-3d"), ("antigravity", "1f2e-3d"))
        with self.assertRaises(ValueError):
            usage.add_session(self.project, "codex", "cx-1", role="judge")
        usage.add_session(self.project, "codex", "cx-1")
        usage.add_session(self.project, "codex", "cx-1", role="critic")   # recorded once, the role added
        self.assertEqual(usage.recorded(self.project)[0], [dict(usage.recorded(self.project)[0][0], role="critic")])
        self.assertEqual(len(usage.recorded(self.project)[0]), 1)

    # ------------------------------------------------------------------ Hermes by folder and by id
    def test_hermes_sessions_count_by_working_folder_or_recorded_id_with_their_tool_calls(self):
        db_path = self.home / ".hermes" / "state.db"
        db_path.parent.mkdir()
        db = sqlite3.connect(db_path)
        db.execute("create table sessions (id text, parent_session_id text, model text, billing_provider text, "
                   "cost_status text, estimated_cost_usd real, actual_cost_usd real, input_tokens integer, "
                   "output_tokens integer, cache_read_tokens integer, cache_write_tokens integer, reasoning_tokens "
                   "integer, started_at real, last_activity_at real, cwd text)")
        db.execute("create table messages (id integer primary key, session_id text, role text, tool_calls text)")
        for sid, cwd in (("h-in", str(self.project)), ("h-out", "/elsewhere"), ("h-rec", "/elsewhere")):
            db.execute("insert into sessions values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (sid, None, "gpt-6.1-sol", "openai-codex", "included", 0.0, None, 100, 10, 1000, 0, 0, 0, 0, cwd))
        for i in range(3):   # three tool results in h-in: three tool calls
            db.execute("insert into messages (session_id, role, tool_calls) values ('h-in', 'tool', null)")
        db.commit()
        db.close()
        usage.add_session(self.project, "hermes", "h-rec")
        recs = {r["id"]: r for r in usage.project_sessions(self.project, slug="not-a-project")}
        self.assertEqual(sorted(recs), ["h-in", "h-rec"])
        self.assertEqual((recs["h-in"]["tool_calls"], recs["h-rec"]["tool_calls"]), (3, 0))
        usage._scans.clear()


class Commands(HomeAway):
    """The CLI, `rounds record --critic-session`, and the line after `rounds report`."""

    def test_construct_metrics_records_a_session_and_a_note_and_writes_the_page(self):
        from .__main__ import main as cli
        with tempfile.TemporaryDirectory() as t:
            out = io.StringIO()
            with redirect_stdout(out):
                code = cli(["metrics", t, "--html", "--session", "antigravity:conv-9", "--model", "gemini-4-hydrogen",
                                    "--role", "builder", "--note", "Antigravity weekly Gemini quota: 6%",
                                    "--note-host", "antigravity"])
            self.assertEqual(code, 0)
            text = out.getvalue()
            self.assertIn("Usage: not read", text)                             # no yes yet: nothing read
            self.assertIn("To show what this project used in tokens", text)     # the question, host by host
            with redirect_stdout(io.StringIO()):
                cli(["metrics", t, "--usage", "on", "--host", "antigravity"])
            self.assertTrue(usage.enabled("antigravity"))
            self.assertFalse(usage.enabled("claude-code"))
            self.assertTrue(Path(t, "metrics.html").is_file())
            doc = json.loads(Path(t, "metrics.json").read_text())
            self.assertEqual(doc["sessions"][0], dict(doc["sessions"][0], host="antigravity", id="conv-9",
                                                      model="gemini-4-hydrogen", role="builder"))
            self.assertEqual(doc["host_reported"][0]["text"], "Antigravity weekly Gemini quota: 6%")
            err = io.StringIO()
            from contextlib import redirect_stderr
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                self.assertEqual(cli(["metrics", t, "--session", "nohost:x"]), 1)
            self.assertIn("a session is host:id", err.getvalue())

    def test_rounds_record_keeps_the_critics_session_and_report_prints_the_line(self):
        from . import rounds
        from .__main__ import main as cli
        from .test_scene import _check_in, _round_answer, base
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            scene = d / "s.json"
            doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
            scene.write_text(json.dumps(doc))
            rounds.start(str(scene), "masterpiece", d)
            _check_in(d, doc)
            e = rounds.record(d, _round_answer(d, 1), scene, critic_session="antigravity:crit-1",
                              critic_model="gemini-4-hydrogen")
            self.assertEqual(e["critic_session"], "antigravity:crit-1")
            rec = usage.recorded(d)[0]
            self.assertEqual([(s["host"], s["id"], s["role"], s["model"]) for s in rec],
                             [("antigravity", "crit-1", "critic", "gemini-4-hydrogen")])
            out = io.StringIO()
            with redirect_stdout(out):
                cli(["rounds", "report", "--dir", str(d)])
            self.assertIn("Usage: ", out.getvalue())
            self.assertIn("metrics.html", out.getvalue())
            self.assertTrue((d / "metrics.html").is_file())

    def test_the_plugin_allows_metrics_and_the_skills_say_it(self):
        here = Path(__file__).resolve().parent
        tools = (here.parent / "hosts" / "hermes" / "construct" / "tools.py").read_text()
        self.assertIn('"compact", "metrics"', tools)   # in COMMANDS (portable work follows)
        for skill in (here / "skill" / "SKILL.md", here.parent / "hosts" / "hermes" / "construct" / "skills" / "construct" / "SKILL.md",
                      here.parent / "scripts" / "hermes_submission" / "SKILL.md"):
            text = " ".join(skill.read_text().split())
            self.assertIn("metrics", text, skill)
            self.assertIn("--usage", text, skill)           # the yes, stored only after asking
        from . import mcp_server
        self.assertIn("construct_rounds report prints a one-line usage summary", mcp_server.INSTRUCTIONS)


class AntigravityFindings(HomeAway):
    """34: one line for the hosts not read once one is, the question exits 0, many sessions in one call; 35: an
    Antigravity id with an effort suffix is priced as its base model, and says so."""

    def test_sessions_with_their_model_and_role_and_a_sessions_file(self):
        self.assertEqual(usage.parse_session_spec("antigravity:c1=gemini-4-hydrogen-high:critic"),
                         ("antigravity", "c1", "gemini-4-hydrogen-high", "critic"))
        self.assertEqual(usage.parse_session_spec("claude-code:s2=claude-opus-5-5"), ("claude-code", "s2", "claude-opus-5-5", None))
        self.assertEqual(usage.parse_session_spec("codex:x=builder"), ("codex", "x", None, "builder"))
        self.assertEqual(usage.parse_session("antigravity:c1=m:critic"), ("antigravity", "c1"))
        with tempfile.TemporaryDirectory() as t:
            f = Path(t, "sessions.txt")
            f.write_text("# critics of the Parthenon run\nantigravity:c1=gemini-4-hydrogen-high:critic\n\n"
                         "antigravity:c2=claude-opus-5-5-high:critic\nantigravity:b1=gemini-4-hydrogen-high:builder\n")
            from .__main__ import main as cli
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli(["metrics", t, "--sessions-file", str(f), "--session",
                                      "antigravity:c3=gemini-4-hydrogen-high:critic"]), 0)
            rec = {s["id"]: (s.get("model"), s.get("role")) for s in usage.recorded(t)[0]}
            self.assertEqual(rec, {"c1": ("gemini-4-hydrogen-high", "critic"), "c2": ("claude-opus-5-5-high", "critic"),
                                   "b1": ("gemini-4-hydrogen-high", "builder"), "c3": ("gemini-4-hydrogen-high", "critic")})
            f.write_text("antigravity:\n")
            with self.assertRaisesRegex(ValueError, "line 1"):
                usage.sessions_file(f)

    def test_the_question_once_then_one_line(self):
        from .__main__ import main as cli
        with tempfile.TemporaryDirectory() as t:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli(["metrics", t]), 0)              # no yes yet: the question, and exit 0
            self.assertIn("To show what this project used in tokens", out.getvalue())
            usage.set_consent(True, ["antigravity"])
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli(["metrics", t]), 0)
            self.assertNotIn("To show what this project used in tokens", out.getvalue())
            self.assertIn("Other hosts not read: hermes, claude-code, codex", out.getvalue())

    def test_an_effort_suffix_is_priced_as_its_base(self):
        self.assertEqual(usage.price("claude-opus-5-5-high")["priced_as"], "claude-opus-5-5")
        self.assertEqual(usage.price("claude-opus-5-5")["priced_as"], "claude-opus-5-5")
        self.assertIsNone(usage.price("gemini-4-hydrogen-high"))     # no public price even without the suffix
        rec = [{"host": "antigravity", "id": "c2", "model": "claude-opus-5-5-high", "role": "critic", "share": 1.0,
                "cost_status": None, "tool_calls": 0, "tokens": usage._tokens(new=1_000_000, output=100_000)}]
        lines = usage.cost_lines(usage.summarise(rec)["cost"])
        self.assertIn("claude-opus-5-5-high priced as claude-opus-5-5", "\n".join(lines))
        self.assertTrue(lines[0].startswith("Cost: $6.00"))             # 1M in at $4, 100k out at $20


if __name__ == "__main__":
    unittest.main()
