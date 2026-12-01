"""Documentation contracts: historical authoring cannot depend on which host the user chose.

These tests check instructions and generated packages, not runtime enforcement of a sealed agent
or calibration metadata (covered by their implementation tests).
"""

import importlib.util
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

from . import mcp_server, package, prompts

ROOT = Path(__file__).resolve().parent.parent
CANONICAL = ROOT / "docs" / "HISTORICAL.md"
SKILLS = (
    ("construct_hologram/skill/SKILL.md", "## A historical reconstruction"),
    ("scripts/hermes_submission/SKILL.md", "## Then and now:"),
    ("skills/construct/SKILL.md", "## Then and now:"),
    ("hosts/hermes/construct/skills/construct/SKILL.md", "## Then and now:"),
    ("hermes/construct/skills/construct/SKILL.md", "## Then and now:"),
)


def text(path):
    return (ROOT / path).read_text(encoding="utf-8")


def section(body, heading):
    tail = body[body.index(heading):]
    return tail.split("\n## ", 1)[0]


def script(name):
    spec = importlib.util.spec_from_file_location("historical_surface_" + name, ROOT / "scripts" / (name + ".py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class HistoricalSurfaces(unittest.TestCase):
    def assert_protocol(self, body):
        normalized = " ".join(body.lower().replace("**", "").split())
        for word in ("plan", "budget", "dossier", "separate", "agent", "truth values", "map", "calibrat",
                     "explain", "critic", "lineage", "blind", "addenda", "citations"):
            self.assertIn(word, normalized)
        self.assertIn("never writes or reads truth values", normalized)

    def assert_retry(self, body):
        normalized = " ".join(body.lower().replace("**", "").split())
        for phrase in ("validator", "same critic", "once", "fresh critic", "unchanged", "packet"):
            self.assertIn(phrase, normalized)
        self.assertRegex(normalized, r"only (?:the |its )?validator")

    def test_every_shipped_skill_carries_six_steps_and_canonical_link(self):
        for path, heading in SKILLS:
            with self.subTest(skill=path):
                body = section(text(path), heading)
                self.assertIn("references/historical.md", body)
                self.assertEqual(re.findall(r"^([1-6])\. ", body, re.M), list("123456"))
                self.assert_protocol(body)
                self.assert_retry(text(path))

    def test_engine_host_packages_carry_the_checklist_and_canonical_reference(self):
        # Exercise the real packager, not just the source template.
        with tempfile.TemporaryDirectory() as tmp:
            built = package.build(Path(tmp) / "packages")
            roots = (built["hermes"], built["claude-code"] / "skills" / "construct")
            for root in roots:
                with self.subTest(host=root):
                    body = section((root / "SKILL.md").read_text(), "## A historical reconstruction")
                    self.assert_protocol(body)
                    self.assertEqual((root / "references/historical.md").read_bytes(), CANONICAL.read_bytes())
                    self.assertIn("then-and-now checklist", (root / "prompts/historical.md").read_text().lower())

    def test_generated_references_are_current(self):
        canonical = CANONICAL.read_text(encoding="utf-8")
        self.assertEqual(text("construct_hologram/skill/references/historical.md"), canonical)
        submission = script("hermes_submission")
        plugin = script("hermes_plugin")
        hub_text = submission.reference_text(canonical)
        self.assertEqual(text("skills/construct/references/historical.md"), hub_text)
        # the hub skill runs its own script: no bare `construct <subcommand>` it could not run (audit 1.4)
        self.assertNotRegex(hub_text, r"(?m)(^|`)construct (check|build|board|dossier|calibrate|explain|footprints)\b")
        self.assertIn("`python3 ${HERMES_SKILL_DIR}/scripts/cli.py check scene.json`", hub_text)
        # and no link relative to docs/, dead in a skill's copy
        self.assertEqual(re.findall(r"\]\((?!https?://|#)[^)]*\)", canonical), [])
        self.assertEqual(text("hermes/construct/skills/construct/references/historical.md"), plugin.reference_text(canonical))
        self.assertEqual(text("skills/construct/SKILL.md"), (submission.HERE / "SKILL.md").read_text())
        self.assertEqual(text("hermes/construct/skills/construct/SKILL.md"),
                         text("hosts/hermes/construct/skills/construct/SKILL.md"))

    def test_seal_citation_addenda_and_metadata_contract(self):
        body = CANONICAL.read_text()
        self.assert_protocol(body)
        self.assert_retry(body)
        for phrase in ("extractor identity", "value-free check manifest", "per key", "ISO-8601", "post-exposure",
                       "blind_reason", "`blind`: JSON boolean", "Missing or invalid status", "**unknown**",
                       "shared-origin", "a separate identity", "not itself a seal", "never retroactively"):
            self.assertIn(phrase, body)
        for path, _ in SKILLS:
            self.assertNotIn("and put\n   them in `dossier/ground_truth.json`", text(path))
        for phrase in ("**blind**", "**non-blind**", "**unknown**"):
            self.assertIn(phrase, body)

    def test_film_and_adapter_entry_points_link_to_the_same_protocol(self):
        for path in ("docs/FILM.md", "hosts/adapter-template/construct_parts.py",
                     "hosts/hermes/construct/skills/construct/tutorials/08-film-to-music.md"):
            with self.subTest(surface=path):
                self.assert_protocol(text(path))
                self.assert_retry(text(path))
                self.assertRegex(text(path), r"HISTORICAL\.md|references/historical\.md")
        engine_film = section(text(SKILLS[0][0]), "## A construct that assembles across a track")
        hermes_film = section(text(SKILLS[3][0]), "## A film (only when asked)")
        for body in (engine_film, hermes_film):
            self.assert_protocol(body)
            self.assertIn("references/historical.md", body)

    def test_prompts_and_live_mcp_initialize_share_historical_instructions(self):
        built = prompts.build()
        self.assertEqual(built["historical.md"], prompts.HISTORICAL)
        self.assertIn(prompts.HISTORICAL, built["system.md"])
        self.assert_protocol(built["historical.md"])
        self.assert_retry(built["historical.md"])
        self.assertIn("validator", built["round.md"])
        self.assertIn("fresh critic", built["round.md"])
        response = mcp_server._handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, {})
        assert response is not None
        self.assertIn(prompts.HISTORICAL, response["instructions"])
        self.assert_retry(response["instructions"])
        tools = {tool["name"]: tool for tool in mcp_server.TOOLS}
        self.assert_protocol(tools["construct_rounds"]["description"])
        self.assert_retry(tools["construct_rounds"]["description"])
        self.assertIn("historical checklist", tools["construct_diagnose"]["description"])
        for name, expected in built.items():
            self.assertEqual(text("construct_hologram/prompts/" + name), expected, "regenerate prompts: " + name)

    def test_a_host_with_only_the_mcp_server_still_researches_every_photograph(self):
        # The Gemini app reads only the server's instructions: the photo rule and the face list must be in them.
        response = mcp_server._handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, {})
        assert response is not None
        for body in (" ".join(response["instructions"].split()), " ".join(prompts.HISTORICAL.split())):
            self.assertRegex(body, r"(no|without a) licence filter")
            self.assertIn("authoring.approach.faces", body)
            self.assertIn("a gap means search harder", body)
            self.assertNotRegex(body.lower(), r"ask before download")
        for path in ("scripts/hermes_submission/SKILL.md", "skills/construct/SKILL.md"):
            self.assertIn("authoring.approach.faces", text(path), path)

    def test_hermes_tool_descriptions_and_thirteen_tool_limit(self):
        # Execute the schema module in its own package, without importing the host runtime.
        import sys
        import types
        name = "historical_surface_host"
        module = types.ModuleType(name)
        module.__path__ = [str(ROOT / "hosts/hermes/construct")]
        with mock.patch.dict(sys.modules, {name: module}):
            schemas = __import__(name + ".schemas", fromlist=["TOOLS"])
        self.assertEqual(len(schemas.TOOLS), 13)
        for tool in (schemas.START, schemas.COMMAND):
            self.assert_protocol(tool["description"])
        self.assert_retry(schemas.COMMAND["description"])
        self.assertIn("then-and-now", schemas.FILM["description"])


if __name__ == "__main__":
    unittest.main()
