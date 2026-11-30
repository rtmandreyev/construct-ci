"""Write the one research text into every surface that carries it, before regenerating host packages.

    python3 scripts/sync_research.py
    python3 -m construct_hologram.prompts
    python3 scripts/hermes_submission.py --hub
    python3 scripts/hermes_plugin.py

Edit `RESEARCH` in construct_hologram/prompts.py, never a copy. Each surface below holds it between the marker lines
(MARK_OPEN, MARK_CLOSE), indented as the opening marker is; the prompts and the MCP instructions read it from
prompts.py, and the host packages copy these files. test_research (construct_hologram/test_research.py) fails when a
copy differs from the source.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MARK_OPEN = "<!-- research: generated from prompts.RESEARCH by scripts/sync_research.py; edit it there -->"
MARK_CLOSE = "<!-- /research -->"
SURFACES = ["construct_hologram/skill/SKILL.md", "construct_hologram/skill/references/effort.md",
            "hosts/hermes/construct/skills/construct/SKILL.md", "scripts/hermes_submission/SKILL.md"]


def blocks(text):
    """[(indent, start line, end line)] of every marked block in a text (line indices of the two markers)."""
    lines, out, start = text.split("\n"), [], None
    for i, ln in enumerate(lines):
        if ln.strip() == MARK_OPEN:
            start = (ln[:len(ln) - len(ln.lstrip())], i)
        elif ln.strip() == MARK_CLOSE and start is not None:
            out.append((start[0], start[1], i))
            start = None
    return out


def carried(text):
    """The research text each block carries, its indentation removed."""
    lines = text.split("\n")
    return ["\n".join(ln[len(indent):] if ln.startswith(indent) else ln.lstrip()
                      for ln in lines[a + 1:b]) for indent, a, b in blocks(text)]


def write(text, research):
    lines = text.split("\n")
    for indent, a, b in reversed(blocks(text)):
        body = [(indent + ln) if ln else "" for ln in research.split("\n")]
        lines[a + 1:b] = body
    return "\n".join(lines)


def sync():
    from construct_hologram import prompts
    done = []
    for rel in SURFACES:
        p = ROOT / rel
        text = p.read_text(encoding="utf-8")
        if not blocks(text):
            raise SystemExit("%s holds no research block (%s ... %s)" % (rel, MARK_OPEN, MARK_CLOSE))
        new = write(text, prompts.RESEARCH)
        if new != text:
            p.write_text(new, encoding="utf-8")
            done.append(rel)
    return done


if __name__ == "__main__":
    for rel in sync():
        print("wrote %s" % rel)
