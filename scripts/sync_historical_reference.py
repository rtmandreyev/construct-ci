"""Refresh the canonical historical reference before regenerating host packages.

    python3 scripts/sync_historical_reference.py
    python3 -m construct_hologram.prompts
    python3 scripts/hermes_submission.py --hub
    python3 scripts/hermes_plugin.py

Edit docs/HISTORICAL.md, never its shipped copies. The engine reference is byte-identical;
host package builders perform only their usual command/example-path substitutions.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sync():
    source = ROOT / "docs" / "HISTORICAL.md"
    target = ROOT / "construct_hologram" / "skill" / "references" / "historical.md"
    target.write_bytes(source.read_bytes())
    return target


if __name__ == "__main__":
    print(sync().relative_to(ROOT))
