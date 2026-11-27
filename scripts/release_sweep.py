#!/usr/bin/env python3
"""The release sweep: every shipped example's audit against its recorded baseline (finding 51).

    python3 scripts/release_sweep.py                 # fails on any new error or new solid-view warning
    python3 scripts/release_sweep.py --update        # record the current findings as the baseline
    python3 scripts/release_sweep.py --only villa    # just the examples whose path holds this

Every scene under examples/ (constructs, parameter documents and the constructs inside the shipped worlds) is loaded,
compiled and audited as `construct check` does. What is compared, per example: its errors, and its solid-view and
opening warnings (audit.SOLID_VIEW_CODES: see-through-by-name, curve-bulge, open-roof, source-skin, repeat-anchor,
off-centre-opening, lopsided-gable, no-surface), each as `code part`. A finding the baseline (scripts/release_sweep.json) does not
hold fails the sweep; one it holds that is gone is reported as fixed (run --update to record it). A scene that no
longer compiles is a new error. Standard library only; about four minutes for every example on a laptop.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from construct_hologram import audit, scene as scene_mod, studio  # noqa: E402

BASELINE = ROOT / "scripts" / "release_sweep.json"


def examples(only=None):
    found = []
    for p in sorted((ROOT / "examples").rglob("*.json")):
        if p.name not in ("scene.json", "scene.params.json"):
            continue
        rel = p.relative_to(ROOT).as_posix()
        if only and not any(o in rel for o in only):
            continue
        found.append(p)
    return found


def findings(path):
    try:
        doc = studio.load(str(path))
        g = scene_mod.compile_scene(doc)
    except Exception as exc:   # noqa: BLE001 (any failure to load or compile is the finding)
        return ["error does-not-compile %s" % str(exc).splitlines()[0][:120]]
    rep = audit.audit(doc, g)
    out = ["error %s %s" % (e["code"], e.get("part") or "-") for e in rep["errors"]]
    out += ["warning %s %s" % (w["code"], w.get("part") or "-") for w in rep["warnings"]
            if w["code"] in audit.SOLID_VIEW_CODES]
    return sorted(set(out))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--update", action="store_true", help="record the current findings as the baseline")
    ap.add_argument("--only", nargs="*", help="only the examples whose path holds one of these")
    ap.add_argument("--baseline", default=str(BASELINE))
    args = ap.parse_args(argv)
    base_path = Path(args.baseline)
    base = json.loads(base_path.read_text(encoding="utf-8")) if base_path.exists() else {}
    now = {}
    for p in examples(args.only):
        rel = p.relative_to(ROOT).as_posix()
        now[rel] = findings(p)
        sys.stdout.write("%-72s %s\n" % (rel, "; ".join(now[rel]) or "clean"))
        sys.stdout.flush()
    if args.update:
        merged = dict(base) if args.only else {}
        merged.update(now)
        base_path.write_text(json.dumps(merged, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        sys.stdout.write("baseline written: %d examples (%s)\n" % (len(merged), base_path))
        return 0
    new, fixed, unknown = [], [], []
    for rel, got in now.items():
        if rel not in base:
            unknown.append(rel)
            new += ["%s: %s" % (rel, f) for f in got]
            continue
        new += ["%s: %s" % (rel, f) for f in got if f not in base[rel]]
        fixed += ["%s: %s" % (rel, f) for f in base[rel] if f not in got]
    if fixed:
        sys.stdout.write("\nfixed since the baseline (run --update to record):\n" + "\n".join("  " + f for f in fixed) + "\n")
    if new:
        sys.stdout.write("\nNEW since the baseline (%d):\n" % len(new) + "\n".join("  " + f for f in new) + "\n")
        if unknown:
            sys.stdout.write("(not in the baseline at all: %s)\n" % ", ".join(unknown))
        return 1
    sys.stdout.write("\nrelease sweep: %d examples, nothing new\n" % len(now))
    return 0


if __name__ == "__main__":
    sys.exit(main())
