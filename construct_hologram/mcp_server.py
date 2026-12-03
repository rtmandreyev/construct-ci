"""Minimal MCP stdio server exposing Construct's tools.

Newline-delimited JSON-RPC 2.0 over stdin/stdout. Standard library only.
Read-only unless the user gives it a folder: without one it never reads or writes files, never spawns processes,
never fetches or renders. With a folder (`--workdir DIR`, or CONSTRUCT_MCP_WORKDIR=DIR) it writes compiled geometry
and exports there, and construct_review (review renders, through headless Chrome) and construct_rounds (the
masterpiece loop: packets for a critic, recorded verdicts) work inside it; it reads nothing outside that folder.

Tools: construct_diagnose, construct_params_template, construct_expand_params,
construct_compile and construct_limits (the effort tier a host enforces) for scenes and parameter documents (contract construct/0.2); the legacy
v0.1 construction sheets (hologram_template, hologram_validate, hologram_compile). The 0.2
pre-release names hologram_diagnose, hologram_params_template, hologram_expand_params and
hologram_compile_scene are still answered for one release. Every tool works
only on the JSON in the request.
"""

import base64
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from . import diagnose, export, hologram, params, product, prompts, scene, tiers, __version__

PROTOCOL_VERSION = "2025-11-25"
MAX_REQUEST_BYTES = 1024 * 1024
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
RESPONSE_BUDGET = MAX_RESPONSE_BYTES - 64 * 1024   # a print's answer, with room for the JSON-RPC envelope
SUMMARY_PARTS = 300     # parts listed in a compile summary (the rest counted): a summary stays a few hundred KB
SUMMARY_WARNINGS = 60
WORKDIR_ENV = "CONSTRUCT_MCP_WORKDIR"
_WORKDIR = None   # set by main(["--workdir", DIR])
ENABLE = ("This needs a folder Construct may write in, which this server was not given: start it with "
          "`--workdir DIR` (add it to the server's args in your MCP config), or set CONSTRUCT_MCP_WORKDIR=DIR in its env "
          "(Claude Desktop: the extension's Output folder setting). Without a folder the server reads only the JSON it "
          "is given and writes nothing.")
INSTRUCTIONS = (
    "Construct turns a researched, checked description of a thing (a scene) into a construct. construct_diagnose "
    "checks a draft and says how to fix each problem; construct_compile returns a summary (construct_compile with "
    "inline: true, the whole geometry). With an output folder (--workdir), construct_export writes files there, "
    "construct_review renders the canonical views (solid, open) to look at, and construct_rounds runs the masterpiece "
    "loop: start, then each round edit the scene, packet, have ONE fresh critic judge the packet, record its answer, "
    "until the run says STOP. The critic must not be you: a subagent in your host if it can start one, a second model, "
    "or the user, given only the packet folder and its instructions; never judge your own packet. "
    "On validator rejection relay only the validator's message to the same critic, once; if rejected again, "
    "give the unchanged sealed packet to a fresh critic with no previous answer or author commentary. Pass the "
    "critic's own session to record as critic_session (antigravity:<conversation id>, claude-code:<session id>) so "
    "its tokens count, and its model as critic_model: a winning all-3 verdict stops the run and the stop names that "
    "model. Only when the user asks for it, start with confirm_family: true, and an all-3 verdict then waits for a "
    "critic of another model family (critics' leniency differs by family) before the run stops or goes on with "
    "that critic's defects. At the end "
    "of a run, construct_rounds report prints a one-line usage summary (tokens and tool "
    "calls, for the hosts the user agreed to; no dollars) and writes metrics.html in the project: give the user both. "
    "Reading a host's records is opt-in: before the first time, ask the user which hosts may be read (only usage "
    "numbers, nothing leaves the machine); a host with a shell stores the yes with `construct metrics --usage on "
    "--host <host>`. A world (whole constructs placed together: a chair in a house, buildings on a terrain) is "
    "assembled with the command line where the host has a shell: `construct world new|place|move|remove|list|view|"
    "record|refresh|undo <folder> ...`, each change checked before it is written, then `construct build "
    "<folder>/world.json`. The evidence board (what a construct, world or dossier stands on: sources, facts as "
    "dimensions, then and now, photographs where they were taken, licences, the check) is `construct board "
    "<project folder>`, one self-contained page; it fetches nothing: it shows the pictures research saved. "
    "\n\n" + prompts.RESEARCH + "\n\n"
    "Photographs: research them all, ask nothing. For a world (measured or not) and for a named real subject, search "
    "the web for photographs, drawings, postcards and street-level images of every building or subject as part of "
    "research, and save each with `construct fetch <url> --into <project folder>` where the host has a shell and a "
    "network: it saves the picture in dossier/photos/ and writes its credits.json entry (file, page, when, hash, "
    "size); add to that entry only what you saw (the faces, what it shows, the viewpoint, and the author, date and "
    "licence the page states), never an entry of your own. No permission step and no licence filter: licences matter only for what "
    "is published, and a construct never contains a photograph's pixels. Pictures the user attached anchor the date "
    "and the views; research adds the rest unless the request says to use only those. Each construct in a world lists "
    "its modelled faces in authoring.approach.faces, each with the source that shows it or \"inferred\"; check lists "
    "every inferred face, and a gap means search harder. A face counts as photographed only when its photograph is "
    "saved and its credits.json entry lists the face in \"faces\"; never record a photograph, a file or a face that "
    "was not found: \"inferred\" is the honest answer where none exists."
    "\n\n" + prompts.HISTORICAL)

TOOLS = [
    {
        "name": "hologram_template",
        "description": "Return a synthetic starter tessera-hologram sheet for a kind.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(hologram.KINDS)},
                "title": {"type": "string", "maxLength": 500},
            },
            "required": ["kind"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "openWorldHint": False,
            "idempotentHint": True,
        },
    },
    {
        "name": "hologram_validate",
        "description": "Validate a tessera-hologram sheet; returns error list.",
        "inputSchema": {
            "type": "object",
            "properties": {"sheet": {"type": "object"}},
            "required": ["sheet"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "openWorldHint": False,
            "idempotentHint": True,
        },
    },
    {
        "name": "hologram_compile",
        "description": "Compile a tessera-hologram sheet into tessera-geometry.",
        "inputSchema": {
            "type": "object",
            "properties": {"sheet": {"type": "object"}},
            "required": ["sheet"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "openWorldHint": False,
            "idempotentHint": True,
        },
    },
]


_READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False, "idempotentHint": True}
_DOC = {"type": "object", "description": "a construct-scene (version 2) or a construct-params document"}
TOOLS += [
    {"name": "construct_diagnose",
     "description": "Check a v2 scene or parameter document (contract construct/0.2): every problem with a "
                    "JSON path, a code and a fix hint, plus repair_text to send back to the model that wrote it. "
                    "Give `text` (the model's raw answer) or `document` (parsed JSON). For then and now, follow the "
                    "historical checklist in the server instructions and references/historical.md before authoring: "
                    "plan/budget, measured dossier, preregister/sealed extraction by a separate agent, THEN/NOW and rounds, "
                    "freeze map/calibrate, explain/report; the builder never writes or reads truth values before checking.",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string", "maxLength": MAX_REQUEST_BYTES},
                                                      "document": _DOC},
                     "additionalProperties": False},
     "annotations": _READ_ONLY},
    {"name": "construct_params_template",
     "description": "A parameter document to fill in for an archetype (case, book, object, vessel) and variant: the "
                    "simple path for models that struggle with full scenes. Without arguments: every archetype.",
     "inputSchema": {"type": "object", "properties": {"archetype": {"type": "string", "enum": sorted(params.VARIANTS)},
                                                      "variant": {"type": "string"}},
                     "additionalProperties": False},
     "annotations": _READ_ONLY},
    {"name": "construct_expand_params",
     "description": "The full v2 scene a valid parameter document builds (or its diagnostics when it is not valid).",
     "inputSchema": {"type": "object", "properties": {"params": {"type": "object"}}, "required": ["params"],
                     "additionalProperties": False},
     "annotations": _READ_ONLY},
    {"name": "construct_compile",
     "description": "Compile a valid v2 scene or parameter document (or return its diagnostics). The answer is a "
                    "summary: counts, bounds, parts, articulations, views and the check's warnings; inline: true returns "
                    "the whole construct-geometry v2 instead (megabytes for a detailed construct). With an output folder "
                    "the geometry is also written there and its path returned. Artwork bytes are never read.",
     "inputSchema": {"type": "object", "properties": {
         "document": _DOC,
         "inline": {"type": "boolean", "description": "the whole geometry in the answer (default false: a summary)"},
         "project": {"type": "string", "description": "with an output folder: the project folder to write into "
                                                      "(default: the scene's id)"}},
                     "required": ["document"], "additionalProperties": False},
     # with an output folder it writes (and replaces) the project's scene.json and geometry.json
     "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False, "idempotentHint": True}},
    {"name": "construct_export",
     "description": "A 3D model of a valid v2 scene or parameter document: glTF 2.0 (base64 .glb: named parts, "
                    "materials by role, the open and idle animations, each vertex's build phase as _PHASE) or OBJ "
                    "text with its MTL. Opens in Blender, Godot, Unreal, Unity (glTFast) and three.js.",
     "inputSchema": {"type": "object", "properties": {
         "document": _DOC, "format": {"type": "string", "enum": ["glb", "obj"]},
         "wire": {"type": "string", "enum": ["edges", "tubes", "seams", "none"]},
         "pose": {"type": "string", "enum": ["closed", "open"]},
         "frame": {"type": "string", "enum": ["y-up", "z-up"]},
         "merge": {"type": "boolean", "description": "merge the parts that do not move, one mesh per material"},
         "colliders": {"type": "boolean", "description": "a box collider per part (Godot: -convcolonly)"},
         "pieces": {"type": "boolean", "description": "the pieces it would break into, each a rigid body with convex "
                                                      "shapes (OMI_physics_body), interlocked parts together"},
         "glued": {"type": "boolean", "description": "with pieces: what stays put is one body, each hinged or sliding "
                                                     "part one more, its joint in its extras (Godot: docs/GODOT.md)"},
         "materials": {"type": "object", "description": "a material map: {\"materials\": [{\"parts\": [...], "
                                                        "\"color\": \"#rrggbb\", \"metallic\", \"roughness\"}]}"},
         "inline": {"type": "boolean", "description": "the file in the answer (base64 or text) even when the server "
                                                      "has an output folder (default: written to the folder when it "
                                                      "has one)"},
         "project": {"type": "string", "description": "with an output folder: the project folder (default: the scene's id)"}},
                     "required": ["document"], "additionalProperties": False},
     # with an output folder it writes the model file there
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False, "idempotentHint": True}},
    {"name": "construct_review",
     "description": "Render a scene to look at, as the masterpiece loop's critic sees it: the hero, contact sheets of "
                    "the canonical views (solid and light, open where it opens) and stills, written as PNGs in the "
                    "project folder; their paths come back, and the images named in `show` inline. Needs the "
                    "server's output folder (--workdir) and Chrome or Chromium on this machine.",
     "inputSchema": {"type": "object", "properties": {
         "project": {"type": "string", "description": "the project folder (default: the scene's id)"},
         "document": {"type": "object", "description": "the scene to render (written as the project's scene.json); "
                                                       "left out: the project's scene.json as it is"},
         "size": {"type": "string", "description": "capture size WxH (default 1280x800)"},
         "show": {"type": "array", "items": {"type": "string"},
                  "description": "images to return inline (default [\"hero\"]; e.g. sheet-views, sheet-assembly, "
                                 "view-open)"}},
                     "additionalProperties": False},
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False, "idempotentHint": True}},
    {"name": "construct_rounds",
     "description": "The masterpiece loop, as in Hermes: action start (the scene, references and the request; mode "
                    "masterpiece, timeboxed or unbounded), then each round: change (tag each edit with its ledger item), "
                    "packet (with the edited scene as `document`: a sealed packet folder for a critic), record (the "
                    "critic's answer), until it says STOP; status and report at any time. stop closes a run whose time ceiling "
                    "or round cap ran out mid-round (the round in flight is not judged; the best round stays), or, "
                    "with a reason, one the person ends. The critic is ONE fresh "
                    "reviewer that has not seen your work (a subagent in your host, a second model, or the user), given "
                    "only the packet folder; never judge your own packet. Two rounds without a win do not stop a "
                    "masterpiece while a major axis is below 3. If record rejects the answer, relay only the validator's "
                    "message to the same critic, once; a second rejection goes to a fresh critic on the unchanged sealed "
                    "packet, no earlier answer or author coaching. For then and now follow the historical checklist in "
                    "the server instructions: plan/budget, measured dossier, preregistration/sealed extraction by a separate "
                    "agent, THEN/NOW/rounds, frozen map/calibration, explain/report. The builder never writes or reads truth "
                    "values before the check; audit citations per key, record blindness/lineage and dated addenda, and "
                    "separate blind/non-blind results. Portable work: pack (the project, or a world with its members, "
                    "packed whole with HANDOFF.md into packs/ for another agent or harness), resume (a pack in the "
                    "output folder, restored there; a run that was going on resumes paused), budget (budget_rounds / "
                    "budget_tokens, set only when the user asks: the run pauses at it, never stops). brief writes the "
                    "round's brief.md (a fresh builder session starts from it); parts lists the parts a ledger item, "
                    "ids or text name (or index: one line a part). Needs the "
                    "server's output folder (--workdir).",
     "inputSchema": {"type": "object", "properties": {
         "action": {"type": "string", "enum": ["start", "change", "packet", "record", "status", "report", "extend", "pause",
                                               "stop", "pack", "resume", "budget", "brief", "parts"]},
         "project": {"type": "string", "description": "the project folder (default: the scene's id)"},
         "document": {"type": "object", "description": "start or packet: the scene (written as the project's scene.json)"},
         "mode": {"type": "string", "enum": ["masterpiece", "timeboxed", "unbounded"]},
         "max_rounds": {"type": "integer", "minimum": 2, "maximum": 12},
         "references": {"type": "array", "items": {"type": "string"},
                        "description": "start or packet: reference pictures, view=path or path, inside the output "
                                       "folder (put them in the project's references/ first)"},
         "request": {"type": "string", "description": "start or packet: the request in plain words, for the critic"},
         "item": {"type": "string", "description": "change: the ledger item id (D3); parts: the parts it names"},
         "part": {"type": "array", "items": {"type": "string"}, "description": "parts: parts by their ids"},
         "match": {"type": "string", "description": "parts: the parts whose id has this text"},
         "index": {"type": "boolean", "description": "parts: one short line a part (id, role, shape, copies)"},
         "what": {"type": "string", "description": "change: what changed, in a line"},
         "answer": {"type": "object", "description": "record: the critic's answer (construct-round JSON)"},
         "reason": {"type": "string", "description": "stop: why the person ends the run while budget remains "
                                                     "(without it, stop closes only a run whose time ceiling or "
                                                     "round cap is exhausted)"},
         "critic_model": {"type": "string", "description": "record: the critic's model id (recorded with the "
                                                           "round and named with the stop)"},
         "builder_model": {"type": "string", "description": "start: the builder's model (with confirm_family, its "
                                                            "family's critic cannot confirm a quality stop)"},
         "critic_session_model": {"type": "string", "description": "record: the model of critic_session, when its "
                                                                   "host does not record it (Antigravity)"},
         "confirm_family": {"type": "boolean", "description": "start: an all-3 verdict waits for a critic of another "
                                                              "model family before the run stops (opt-in; by default "
                                                              "a winning all-3 stops the run)"},
         "critic_session": {"type": "string", "description": "record: the critic's own session as host:id "
                                                             "(antigravity:<conversation id>, claude-code:<session id>), "
                                                             "so its tokens count toward the project"},
         "minutes": {"type": "integer", "minimum": 1, "maximum": 600, "description": "extend: more minutes"},
         "rounds": {"type": "integer", "minimum": 1, "maximum": 12, "description": "extend: raise the round cap of a "
                                                                              "run stopped on it by this many rounds "
                                                                              "(asked for by the person)"},
         "pack": {"type": "string", "description": "resume: the pack (.zip or folder) inside the output folder"},
         "with_projects": {"type": "array", "items": {"type": "string"},
                           "description": "pack, a world: its members built for it and not placed yet (project "
                                          "folders beside it in the output folder)"},
         "with_glob": {"type": "array", "items": {"type": "string"},
                       "description": "pack, a world: every project beside it whose name matches (prague-2023-*)"},
         "budget_rounds": {"type": "integer", "minimum": 1, "description": "budget: at most this many recorded rounds"},
         "budget_tokens": {"type": "integer", "minimum": 1, "description": "budget: at most this many tokens (only "
                                                                           "with the user's usage on)"},
         "clear_budget": {"type": "boolean", "description": "budget: remove it"}},
                     "required": ["action"], "additionalProperties": False},
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False, "idempotentHint": False}},
    {"name": "construct_print",
     "description": "One watertight body of a valid v2 scene or parameter document, to 3D print: 3MF (default) or "
                    "binary STL, base64, in millimetres, Z up, on the bed; with the checks (watertight, separate "
                    "pieces, fits the bed, overhangs that need supports, what was thickened) and the scale.",
     "inputSchema": {"type": "object", "properties": {
         "document": _DOC, "format": {"type": "string", "enum": ["3mf", "stl"]},
         "size": {"type": "number", "description": "the longest side in mm (default 100)"},
         "scale": {"type": "number", "description": "print at 1:N of the real size instead"},
         "detail": {"type": "number", "description": "the voxel size in mm (default 0.4)"},
         "wall": {"type": "number", "description": "open surfaces thickened to this wall in mm (default 0.8)"},
         "join": {"type": "number", "description": "gaps between parts up to this wide are closed, in mm (default 1.6)"},
         "lines": {"type": ["boolean", "string"], "enum": [True, False, "none", "engrave", "raised"],
                   "description": "the parts drawn only in lines: none, engrave (cut in) or raised (true)"},
         "printer": {"type": "string", "enum": ["small", "desktop", "cube", "large", "resin"],
                     "description": "a printer class: its bed, finest voxel and thinnest wall"},
         "fit": {"type": "boolean", "description": "the largest print that stands on the printer's bed"},
         "exact": {"type": "boolean", "description": "3MF: the construct's own solids, parts of one object the slicer "
                                                     "joins; only open and too-thin surfaces become voxels"},
         "compare_printers": {"type": "boolean",
                              "description": "instead of a print: for each printer class, the largest print and how "
                                             "much detail survives"}},
                     "required": ["document"], "additionalProperties": False},
     "annotations": _READ_ONLY},
    {"name": "construct_netlogo_instrument",
     "description": "A NetLogo 7 model (.nlogox text) that records its run for Construct: the recorder included, "
                    "set up after setup's reset-ticks and recording after go's tick (or the model's own buttons; a model "
                    "that never ticks records by steps). Returns the model, a headless BehaviorSpace experiment and the "
                    "recorder (construct.nls) to save beside it; run it in NetLogo, then draw run.jsonl with "
                    "construct_netlogo_draw. NetLogo models in the library keep their own licence.",
     "inputSchema": {"type": "object", "properties": {
         "model": {"type": "string", "maxLength": 900000, "description": "the .nlogox file's text"},
         "title": {"type": "string", "maxLength": 120},
         "turtles": {"type": "array", "items": {"type": "string"}, "description": "turtle variables or reporters, per turtle"},
         "reporters": {"type": "array", "items": {"type": "string"}, "description": "observer reporters, each record"},
         "patches": {"type": "object", "properties": {"reporter": {"type": "string"}, "every": {"type": "integer", "minimum": 1}},
                     "required": ["reporter"], "additionalProperties": False},
         "every": {"type": "integer", "minimum": 1}, "seed": {"type": "integer"},
         "ticks": {"type": "integer", "minimum": 1, "description": "the experiment's length"},
         "skip_turtles": {"type": "boolean"},
         "setup": {"type": "string", "description": "the setup command, if not the model's own (with inputs: \"setup 4\")"},
         "go": {"type": "string", "description": "the go command, if not the model's own"}},
                     "required": ["model", "title"], "additionalProperties": False},
     "annotations": _READ_ONLY},
    {"name": "construct_netlogo_draw",
     "description": "A construct of a recorded NetLogo run (the JSON Lines a run writes), computed from the data alone, "
                    "with its legend, how-to-read lines, replay clock and counts, and a data lock. Views: space-time "
                    "(moving agents), network-time (spreading on a network; give state), phase (two reporters in a "
                    "cycle), field (spreading over patches), pulse (turtles switching a state on and off: how many at once, "
                    "tick by tick), auto (the one the data suits). Moving agents and pulses are drawn over the window "
                    "where their order formed when it forms early (window: auto, whole, or a tick). Optional: an art-direction layer (art: views, labels, "
                    "milestones; never the data), solid (spheres, tubes, a surface, for a 3D model) and materials (the "
                    "run's own colours, for construct_export). Compile or export the scene with the other tools.",
     "inputSchema": {"type": "object", "properties": {
         "recording": {"type": "string", "maxLength": 950000, "description": "the run's JSON Lines (a larger run: "
                       "record with every > 1, or draw it with the command line)"},
         "view": {"type": "string", "enum": ["auto", "space-time", "network-time", "phase", "field", "pulse"]},
         "window": {"type": "string", "description": "space-time and pulse: auto (default), whole, or the tick to end at"},
         "landmarks": {"type": "string", "enum": ["on", "off"], "description": "the moments worth marking, from the counts (on by default)"},
         "colors": {"type": "string", "enum": ["run", "house"], "description": "run (default): the run's own NetLogo colours; house: Construct's tones"},
         "title": {"type": "string", "maxLength": 120},
         "state": {"type": "string"}, "x": {"type": "string"}, "z": {"type": "string"},
         "change": {"type": "string", "enum": ["first", "last"]}, "time": {"type": "string", "enum": ["linear", "sqrt"]},
         "max_agents": {"type": "integer", "minimum": 1}, "smooth": {"type": "integer", "minimum": 1},
         "levels": {"type": "integer", "minimum": 1}, "resolution": {"type": "integer", "minimum": 4},
         "solid": {"type": "boolean"}, "materials": {"type": "boolean"},
         "art": {"type": "object", "description": "an art-direction layer (docs/NETLOGO.md: credit, title, summary, "
                                                  "looks, parts, facts, annotations, presentation, animation, reading, legend)"}},
                     "required": ["recording", "view"], "additionalProperties": False},
     "annotations": _READ_ONLY},
    {"name": "construct_limits",
     "description": "The limits of a mode (fast, masterpiece, timeboxed, unbounded) or tier (wall clock, check and review "
                    "rounds, research counts) with any overrides applied, for the host to enforce: aim for genuinely "
                    "good, stop at the first limit. Overrides can raise a limit, never remove it. Also reads "
                    "'mode:'/'tier:'/'research:' from a request.",
     "inputSchema": {"type": "object", "properties": {
         "tier": {"type": "string", "enum": list(tiers.MODE_OF)},
         "request": {"type": "string", "maxLength": 20000},
         "overrides": {"type": "object", "additionalProperties": False,
                       "properties": {k: {"type": "number", "minimum": 0, "maximum": v} for k, v in tiers.CEILING.items()}}},
                     "additionalProperties": False},
     "annotations": _READ_ONLY},
]


class _RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class _ToolError(Exception):
    """A tool's own refusal, said to the agent as a tool result (not a protocol error)."""


def _valid_id(v):
    if isinstance(v, bool):
        return False
    return isinstance(v, (str, int))


def _response_bytes(result):
    return len(json.dumps({"jsonrpc": "2.0", "id": 0, "result": result}, separators=(",", ":")).encode("utf-8"))


def _print_result(p, fmt, finest=None):
    """A print as the tool's answer. `finest`: the voxel asked for, when a coarser one was used so the answer fits
    the response limit; the report and the notes say so."""
    from . import printing
    report = dict(p["report"])
    notes = printing.notes(report)
    if finest is not None:
        report["detail_for_response_mm"] = {"used": report["detail_mm"], "finest": finest,
                                            "limit_mb": MAX_RESPONSE_BYTES // 1048576}
        notes.insert(0, "voxel %g mm, not %g: the finest whose answer fits this server's %d MB limit; the command "
                        "line (construct print) writes it at %g mm" % (report["detail_mm"], finest,
                                                                       MAX_RESPONSE_BYTES // 1048576, finest))
    data = printing.to_3mf(p) if fmt == "3mf" else printing.to_stl(p)
    return _tool_result({fmt + "_base64": base64.b64encode(data).decode("ascii"), "report": report, "notes": notes})


def _tool_result(payload, is_error=False):
    text = json.dumps(payload, separators=(",", ":"))
    result = {"content": [{"type": "text", "text": text}]}
    if isinstance(payload, dict):
        result["structuredContent"] = payload
    if is_error:
        result["isError"] = True
    return result


def _call_tool(name, args):
    if not isinstance(args, dict):
        raise _RpcError(-32602, "params.arguments must be an object")
    if name == "hologram_template":
        extra = set(args) - {"kind", "title"}
        if extra:
            raise _RpcError(-32602, "unknown arguments")
        if "kind" not in args:
            raise _RpcError(-32602, "missing kind")
        try:
            sheet = hologram.template(args["kind"], args.get("title"))
        except hologram.SheetError as exc:
            return _tool_result({"error": str(exc)}, is_error=True)
        return _tool_result(sheet)
    if name in ("hologram_validate", "hologram_compile"):
        extra = set(args) - {"sheet"}
        if extra:
            raise _RpcError(-32602, "unknown arguments")
        if "sheet" not in args:
            raise _RpcError(-32602, "missing sheet")
        sheet = args["sheet"]
        if name == "hologram_validate":
            errors = hologram.validate(sheet)
            return _tool_result({"valid": not errors, "errors": errors})
        try:
            compiled = hologram.compile_sheet(sheet)
        except hologram.SheetError as exc:
            return _tool_result({"error": str(exc)}, is_error=True)
        return _tool_result(compiled)
    name = DEPRECATED.get(name, name)
    if name in V2_TOOLS:
        try:
            return _call_v2(name, args)
        except _ToolError as exc:
            return _tool_result({"error": str(exc)}, is_error=True)
    raise _RpcError(-32602, "unknown tool")


V2_TOOLS = {"construct_diagnose": ({"text", "document"}, set()),
            "construct_params_template": ({"archetype", "variant"}, set()),
            "construct_expand_params": ({"params"}, {"params"}),
            "construct_compile": ({"document", "inline", "project"}, {"document"}),
            "construct_export": ({"document", "format", "wire", "pose", "frame", "materials", "merge", "colliders", "pieces",
                                  "glued", "inline", "project"},
                                 {"document"}),
            "construct_review": ({"project", "document", "size", "show"}, set()),
            "construct_rounds": ({"action", "project", "document", "mode", "max_rounds", "references", "request", "item",
                                  "what", "answer", "minutes", "critic_model", "critic_session", "confirm_family", "pack", "budget_rounds",
                                  "budget_tokens", "clear_budget", "with_projects", "with_glob", "builder_model",
                                  "critic_session_model", "rounds", "part", "match", "index", "reason"}, {"action"}),
            "construct_print": ({"document", "format", "size", "scale", "detail", "wall", "join", "lines", "printer", "fit",
                                 "compare_printers", "exact"}, {"document"}),
            "construct_limits": ({"tier", "request", "overrides"}, set()),
            "construct_netlogo_instrument": ({"model", "title", "turtles", "reporters", "patches", "every", "seed", "ticks",
                                              "skip_turtles", "setup", "go"}, {"model", "title"}),
            "construct_netlogo_draw": ({"recording", "view", "title", "state", "x", "z", "change", "time", "max_agents", "window", "landmarks", "colors",
                                        "smooth", "levels", "resolution", "solid", "materials", "art"}, {"recording", "view"})}
# the 0.2 pre-release names: still answered for one release, no longer listed
DEPRECATED = {"hologram_diagnose": "construct_diagnose", "hologram_params_template": "construct_params_template",
              "hologram_expand_params": "construct_expand_params", "hologram_compile_scene": "construct_compile"}


def _call_v2(name, args):
    allowed, required = V2_TOOLS[name]
    if set(args) - allowed:
        raise _RpcError(-32602, "unknown arguments")
    if required - set(args):
        raise _RpcError(-32602, "missing " + ", ".join(sorted(required - set(args))))
    if name == "construct_diagnose":
        if ("text" in args) == ("document" in args):
            raise _RpcError(-32602, "give exactly one of text or document")
        if "text" in args:
            if not isinstance(args["text"], str):
                raise _RpcError(-32602, "text must be a string")
            return _tool_result(diagnose.diagnose_text(args["text"]))
        return _tool_result(diagnose.diagnose_text(json.dumps(args["document"])))
    if name == "construct_limits":
        asked = tiers.from_request(args["request"]) if isinstance(args.get("request"), str) else {}
        tier = args.get("tier") or asked.get("tier") or tiers.DEFAULT
        try:
            lim = tiers.limits(tier, **(args.get("overrides") or {}))
        except (tiers.TierError, TypeError) as exc:
            return _tool_result({"error": str(exc)}, is_error=True)
        return _tool_result({"limits": lim, "mode": lim["mode"], "research": asked.get("research", "auto"),
                             "stop": "the review judges it genuinely good, or any limit is reached; then deliver the "
                                     "best version so far with authoring.next"})
    if name in ("construct_netlogo_instrument", "construct_netlogo_draw"):
        return _call_netlogo(name, args)
    if name in ("construct_review", "construct_rounds"):
        return _call_folder(name, args)
    if name == "construct_params_template":
        if "archetype" not in args:
            return _tool_result({"archetypes": {a: sorted(v) for a, v in params.VARIANTS.items()},
                                 "describe": params.describe()})
        try:
            return _tool_result(params.template(args["archetype"], args.get("variant")))
        except scene.SceneError as exc:
            return _tool_result({"error": str(exc)}, is_error=True)
    doc = args["params"] if name == "construct_expand_params" else args["document"]
    if not isinstance(doc, dict):
        raise _RpcError(-32602, "the document must be an object")
    report = diagnose.diagnose_text(json.dumps(doc))
    if not report["ok"]:
        return _tool_result(report, is_error=True)
    built = params.expand(doc) if params.is_params(doc) else doc
    if name == "construct_expand_params":
        if not params.is_params(doc):
            raise _RpcError(-32602, "not a construct-params document")
        return _tool_result(built)
    if name == "construct_export":
        try:
            out, summary = export.render(built, args.get("format", "glb"), args.get("wire", "edges"),
                                         args.get("pose", "closed"), args.get("materials"), args.get("frame", "y-up"),
                                         merge=bool(args.get("merge", False)), colliders=bool(args.get("colliders", False)),
                                         pieces="glued" if args.get("pieces") and args.get("glued") else
                                         bool(args.get("pieces", False)))
        except (export.ExportError, scene.SceneError) as exc:
            return _tool_result({"error": str(exc)}, is_error=True)
        wd, missing = (None, None) if args.get("inline") else _workdir_or_missing()
        if wd is not None:   # the file in the user's folder: the answer stays small
            folder = _project(wd, args.get("project"), built)
            stem = folder / ("%s.%s" % (re.sub(r"[^a-z0-9-]+", "-", str(built.get("id", "construct")).lower())[:60] or
                                        "construct", args.get("format", "glb")))
            files = {}
            if "glb" in out:
                stem.write_bytes(out["glb"])
                files["glb"] = str(stem)
            else:
                stem.write_text(out["obj"], encoding="utf-8")
                stem.with_suffix(".mtl").write_text(out["mtl"], encoding="utf-8")
                files.update(obj=str(stem), mtl=str(stem.with_suffix(".mtl")))
                for fname, data in (out.get("textures") or {}).items():
                    (folder / Path(fname).name).write_bytes(data)
            return _tool_result({"files": files, "summary": summary})
        if "glb" in out:
            out = {"glb_base64": base64.b64encode(out["glb"]).decode("ascii")}
        result = _tool_result({**out, "summary": summary, **({"folder": missing} if missing else {})})
        if _response_bytes(result) > RESPONSE_BUDGET:
            return _tool_result({"error": "the %s is %.1f MB, too large to send inline. %s Or write it with the command "
                                          "line (construct export), which has no limit." % (
                                              args.get("format", "glb"), _response_bytes(result) / 1048576.0, ENABLE),
                                 "summary": summary}, is_error=True)
        return result
    if name == "construct_print":
        from . import printing
        fmt = args.get("format", "3mf")
        try:
            if fmt not in printing.FORMATS:
                raise printing.PrintError("format: 3mf or stl")
            if args.get("compare_printers"):
                return _tool_result({"printers": printing.printers(built, lines=args.get("lines", "none"))})
            kw = {k: args[k] for k in ("size", "scale", "detail", "wall", "join", "fit", "exact") if k in args}
            if kw.get("exact") and fmt != "3mf":
                raise printing.PrintError("an exact print is 3MF (its solids are parts of one object)")
            if args.get("printer"):
                pr = printing.PRINTERS.get(args["printer"])
                if pr is None:
                    raise printing.PrintError("printer: one of " + ", ".join(printing.PRINTERS))
                kw = dict({"detail": pr["detail"], "wall": pr["wall"]}, bed=pr["bed"], coarsen=True, **kw)
            lines = args.get("lines", "none")
            p = printing.make(built, lines=lines, **kw)
            result = _print_result(p, fmt)
            # No detail asked for: a voxel coarse enough for the answer to fit the response limit, rather than an
            # answer refused for its size. The command line writes the file at the finest detail, with no limit.
            finest = p["report"]["detail_mm"]
            tries = 0
            while "detail" not in args and not kw.get("exact") and tries < 4:
                size = _response_bytes(result)
                if size <= RESPONSE_BUDGET:
                    break
                step = p["report"]["detail_mm"]
                detail = math.ceil(step * math.sqrt(size / RESPONSE_BUDGET) * 1.05 * 20) / 20.0   # whole 0.05 mm
                p = printing.make(built, lines=lines, **dict(kw, detail=max(detail, step + 0.05)))
                result = _print_result(p, fmt, finest)
                tries += 1
        except (printing.PrintError, scene.SceneError, TypeError) as exc:
            return _tool_result({"error": str(exc)}, is_error=True)
        return result
    g = scene.compile_scene(built)
    if args.get("inline"):
        return _tool_result(g)
    out = _summary(g, report)
    wd, missing = _workdir_or_missing()
    if missing:
        out["folder"] = missing
    if wd is not None:
        folder = _project(wd, args.get("project"), built)
        (folder / "scene.json").write_text(json.dumps(built, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (folder / "geometry.json").write_text(json.dumps(g, separators=(",", ":")), encoding="utf-8")
        out["files"] = {"scene": str(folder / "scene.json"), "geometry": str(folder / "geometry.json")}
    return _tool_result(out)


def _summary(g, report):
    """What an agent needs from a compile without the megabytes of lines and faces."""
    parts = g.get("parts", [])
    return {
        "format": "construct-geometry-summary", "contract": g.get("contract"), "id": g.get("id"), "title": g.get("title"), "subject": g.get("subject"),
        "scene_sha256": g.get("scene_sha256"), "bounds": g.get("bounds"), "counts": g.get("counts"),
        "stages": g.get("stages"),
        "parts": [{"id": q["id"], "role": q.get("role"), "certainty": q.get("certainty"), "stage": q.get("stage"),
                   "copies": len(q.get("instances", []))} for q in parts[:SUMMARY_PARTS]],
        "parts_total": len(parts),
        "articulations": [{k: a.get(k) for k in ("id", "type", "axis", "pivot", "amount", "unit")} | {"parts": len(a.get("parts", []))}
                          for a in g.get("articulations", [])],
        "views": [v.get("id") for v in (g.get("presentation") or {}).get("views", []) if isinstance(v, dict)],
        "warnings": [{k: d.get(k) for k in ("code", "path", "message")}
                     for d in report.get("diagnostics", []) if d.get("severity") != "error"][:SUMMARY_WARNINGS],
        "warnings_total": report.get("warnings"),
        "note": "a summary: construct_compile with inline: true returns the whole geometry"}


def _workdir():
    """The folder the user gave the server, or None (read-only)."""
    d = _WORKDIR or os.environ.get(WORKDIR_ENV, "").strip()
    if not d or d.startswith("${"):   # unset, or a host's placeholder left unfilled (an optional setting left empty)
        return None
    p = Path(d).expanduser().resolve()
    if not p.is_dir():
        raise _ToolError("the output folder %s does not exist: create it, or point --workdir / %s at one" % (p, WORKDIR_ENV))
    return p


def _workdir_or_missing():
    """(the output folder or None, None), or (None, why) when the folder given does not exist: compile and export
    then answer here, as they do without a folder (1.3), and say why nothing was written."""
    try:
        return _workdir(), None
    except _ToolError as exc:
        return None, "%s; answered here, nothing written" % exc


def _project(wd, name, doc=None):
    """A project folder inside the output folder, made if needed."""
    raw = name or (doc or {}).get("id") or "construct"
    slug = re.sub(r"[^a-z0-9-]+", "-", str(raw).lower()).strip("-")[:60] or "construct"
    folder = (wd / slug).resolve()
    if wd not in folder.parents:
        raise _ToolError("project %r is outside the output folder" % raw)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _inside(wd, path, folder):
    p = Path(path).expanduser()
    p = (p if p.is_absolute() else folder / p).resolve()
    if wd not in p.parents and p != wd:
        raise _ToolError("%s is outside the output folder: copy it into the project folder (references/) first" % path)
    return p


def _run(folder, argv, timeout=600):
    """One Construct command in the project folder, as the command line runs it."""
    pkg = Path(__file__).resolve().parent
    env = dict(os.environ, PYTHONPATH=str(pkg.parent) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    try:
        r = subprocess.run([sys.executable, "-m", pkg.name] + argv, cwd=str(folder), capture_output=True, text=True,
                           timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return 124, "", "timed out after %d s" % timeout
    return r.returncode, r.stdout[-8000:], r.stderr[-4000:]


IMAGE_BUDGET = 2 * 1024 * 1024   # inline review images, in all


def _call_folder(name, args):
    """construct_review and construct_rounds: work in the user's folder, or say how to give one."""
    try:
        wd = _workdir()
    except _ToolError as exc:
        return _tool_result({"error": str(exc)}, is_error=True)
    if wd is None:
        return _tool_result({"error": ENABLE, "enable": {"args": ["--workdir", "DIR"], "env": {WORKDIR_ENV: "DIR"}}},
                            is_error=True)
    try:
        if name == "construct_rounds" and args.get("action") == "resume":   # restored into the output folder
            if not isinstance(args.get("pack"), str) or not args["pack"]:
                raise _ToolError("resume takes `pack`: the pack's path inside the output folder")
            p = _inside(wd, args["pack"], wd)
            code, out, err = _run(wd, ["resume", str(p), "--into", str(wd)])
            return _tool_result({"action": "resume", "exit": code, "output": out.strip(),
                                 **({"error": err.strip()} if code and err.strip() else {})}, is_error=bool(code))
        doc = args.get("document")
        if doc is not None and not isinstance(doc, dict):
            raise _RpcError(-32602, "document must be an object")
        folder = _project(wd, args.get("project"), doc)
        if doc is not None:
            report = diagnose.diagnose_text(json.dumps(doc))
            if not report["ok"]:
                return _tool_result(report, is_error=True)
            (folder / "scene.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if name == "construct_review":
            return _review(folder, args)
        return _rounds(wd, folder, args)
    except _ToolError as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


def _review(folder, args):
    if not (folder / "scene.json").is_file():
        raise _ToolError("no scene.json in %s: give the scene as `document`" % folder)
    size = args.get("size") or "1280x800"
    if not re.fullmatch(r"\d{3,4}x\d{3,4}", size):
        raise _ToolError("size is WxH, e.g. 1280x800")
    code, out, err = _run(folder, ["review", "scene.json", "--out", "review", "--size", size], timeout=900)
    images = {p.stem: str(p) for p in sorted((folder / "review").rglob("*.png"))} if (folder / "review").is_dir() else {}
    if code != 0 or not images:
        return _tool_result({"error": "the review made no images (exit %d): %s" % (code, (err or out).strip()[-1500:]),
                             "hint": "it needs Chrome or Chromium on this machine (CONSTRUCT_CHROME names it)"},
                            is_error=True)
    payload = {"project": folder.name, "folder": str(folder), "images": images, "output": out.strip()[-2000:],
               "next": "look at the images; for the masterpiece loop, construct_rounds packet gives a critic the same views"}
    content = [{"type": "text", "text": json.dumps(payload, separators=(",", ":"))}]
    spent = 0
    for want in (args.get("show") if isinstance(args.get("show"), list) else ["hero"]):
        p = images.get(want)
        if not p:
            continue
        data = Path(p).read_bytes()
        if spent + len(data) > IMAGE_BUDGET:
            payload.setdefault("not_inline", []).append(want)
            continue
        spent += len(data)
        content.append({"type": "image", "data": base64.b64encode(data).decode("ascii"), "mimeType": "image/png"})
    return {"content": content, "structuredContent": payload}


def _rounds(wd, folder, args):
    action = args["action"]
    if action in ("pack", "budget"):
        if action == "pack":
            dest = wd / "packs" / ("%s-%s.construct-pack.zip" % (folder.name, time.strftime("%Y%m%dT%H%M%S")))
            argv = ["pack", ".", "--out", str(dest)]
            for key, flag in (("with_projects", "--with"), ("with_glob", "--with-glob")):
                for v in args.get(key) or []:
                    if not isinstance(v, str) or not v or "/" in v or v.startswith("."):
                        raise _ToolError("%s holds names beside the project in the output folder" % key)
                    argv += [flag, v]
        else:
            argv = ["budget", "."]
            for key, flag in (("budget_rounds", "--rounds"), ("budget_tokens", "--tokens")):
                if args.get(key) is not None:
                    argv += [flag, str(int(args[key]))]
            if args.get("clear_budget"):
                argv.append("--clear")
        code, out, err = _run(folder, argv)
        payload = {"project": folder.name, "folder": str(folder), "action": action, "exit": code, "output": out.strip(),
                   **({"error": err.strip()} if code and err.strip() else {})}
        if action == "pack" and code == 0:
            payload["pack"] = str(dest)
        return _tool_result(payload, is_error=bool(code))
    argv = ["rounds", action]
    if action in ("start", "packet"):
        for ref in args.get("references") or []:
            view, _, path = ref.rpartition("=") if "=" in ref else ("", "", ref)
            p = _inside(wd, path, folder)
            argv += ["--reference", ("%s=%s" % (view, p)) if view else str(p)]
        if args.get("request"):
            argv += ["--request", args["request"]]
    if action == "start":
        if not (folder / "scene.json").is_file():
            raise _ToolError("no scene.json in %s: give the scene as `document`" % folder)
        argv.insert(2, "scene.json")
        argv += ["--mode", args.get("mode") or "masterpiece"]
        if args.get("max_rounds"):
            argv += ["--max-rounds", str(int(args["max_rounds"]))]
        if args.get("confirm_family") is True:
            argv.append("--confirm-family")
        if isinstance(args.get("builder_model"), str) and args["builder_model"].strip():
            argv += ["--builder-model", args["builder_model"].strip()[:120]]
    elif action == "parts":
        if not (args.get("item") or args.get("part") or args.get("match") or args.get("index")):
            raise _ToolError("parts takes item (a ledger id), part (ids), match (text in an id) or index: true")
        if args.get("item"):
            argv += ["--item", str(args["item"])]
        for pid in args.get("part") or []:
            argv += ["--part", str(pid)]
        if args.get("match"):
            argv += ["--match", str(args["match"])]
        if args.get("index") is True:
            argv.append("--index")
    elif action == "change":
        if not args.get("item") or not args.get("what"):
            raise _ToolError("change takes item (the ledger id) and what (what changed)")
        argv += [args["item"], args["what"]]
    elif action == "record":
        if not isinstance(args.get("answer"), dict):
            raise _ToolError("record takes the critic's answer as `answer` (the construct-round JSON object)")
        answers = folder / "answers"
        answers.mkdir(exist_ok=True)
        path = answers / ("answer-%d.json" % (len(list(answers.glob("answer-*.json"))) + 1))
        path.write_text(json.dumps(args["answer"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        argv.append(str(path))
        if isinstance(args.get("critic_model"), str) and args["critic_model"].strip():
            argv += ["--critic-model", args["critic_model"].strip()[:120]]
        if isinstance(args.get("critic_session"), str) and args["critic_session"].strip():
            argv += ["--critic-session", args["critic_session"].strip()[:200]]
        if isinstance(args.get("critic_session_model"), str) and args["critic_session_model"].strip():
            argv += ["--critic-session-model", args["critic_session_model"].strip()[:120]]
    elif action == "stop":
        if isinstance(args.get("reason"), str) and args["reason"].strip():
            argv += ["--reason", args["reason"].strip()[:200]]
    elif action == "extend" and args.get("rounds") is not None:
        argv += ["--rounds", str(int(args["rounds"]))]
    elif action == "extend":
        argv.append(str(int(args.get("minutes") or 60)))
    code, out, err = _run(folder, argv)
    payload = {"project": folder.name, "folder": str(folder), "action": action, "exit": code,
               "output": out.strip(), **({"error": err.strip()} if code and err.strip() else {})}
    if action == "packet" and code == 0:
        packets = sorted((folder / "packets").glob("round-*")) if (folder / "packets").is_dir() else []
        if packets:
            payload["packet"] = str(packets[-1])
        payload["critic"] = ("Give the packet folder to ONE fresh critic that has not seen your work: a subagent in "
                             "your host if it can start one, a second model, or the user. It reads the packet's own "
                             "instructions and answers with construct-round JSON. Then construct_rounds record with "
                             "that answer. Never write the answer yourself.")
    if "STOP" in out:
        payload["stopped"] = True
    return _tool_result(payload, is_error=bool(code))


def _call_netlogo(name, args):
    from . import netlogo
    try:
        if name == "construct_netlogo_instrument":
            pat = args.get("patches")
            model, xml = netlogo.instrument(args["model"], args["title"], "run.jsonl", tuple(args.get("turtles", ())),
                                            tuple(args.get("reporters", ())),
                                            (pat["reporter"], pat.get("every", 1)) if pat else None, args.get("every", 1),
                                            args.get("seed"), args.get("ticks", 500), bool(args.get("skip_turtles")),
                                            args.get("setup"), args.get("go"))
            return _tool_result({"model": model, "experiment": xml, "recorder": netlogo.NLS.read_text(encoding="utf-8"),
                                 "save": {"model": "Model-construct.nlogox", "experiment": "construct-experiment.xml",
                                          "recorder": "construct.nls (beside the model)"},
                                 "next": "Run it in NetLogo (setup, go), or headless: NetLogo_Console --headless --model "
                                         "Model-construct.nlogox --setup-file construct-experiment.xml --experiment "
                                         "construct --threads 1. It writes run.jsonl; draw it with construct_netlogo_draw."})
        run = netlogo.parse_run(args["recording"])
        opts = {k: args[k] for k in ("state", "x", "z", "change", "time", "max_agents", "smooth", "levels", "resolution",
                                     "window", "landmarks", "colors") if k in args}
        sc = netlogo.scene_from_run(run, args["view"], args.get("title"), solid=bool(args.get("solid")), **opts)
        if "art" in args:
            sc = netlogo.apply_art(sc, args["art"])
        out = {"scene": sc, "data_lock": "intact" if netlogo.lock_problem(sc) is None else "broken"}
        if args.get("materials"):
            out["materials"] = netlogo.materials_from_run(run, sc)
        return _tool_result(out)
    except netlogo.NetLogoError as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


def _handle(msg, state):
    if not isinstance(msg, dict):
        raise _RpcError(-32600, "invalid request")
    if msg.get("jsonrpc") != "2.0":
        raise _RpcError(-32600, "invalid JSON-RPC version")
    method = msg.get("method")
    msg_id = msg.get("id")
    is_notification = "id" not in msg
    if not isinstance(method, str):
        if is_notification:
            return None
        raise _RpcError(-32600, "invalid request")
    if not is_notification and not _valid_id(msg_id):
        raise _RpcError(-32600, "invalid id")

    if is_notification:
        return None
    if method == "initialize":
        if not isinstance(msg.get("params", {}), dict):
            raise _RpcError(-32602, "initialize params must be an object")
        state["initialized"] = True
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": product.NAME, "version": __version__},
            "instructions": INSTRUCTIONS + ("" if _workdir_quiet() else " This server has no output folder: " + ENABLE),
        }
    if method == "notifications/initialized":
        return None
    if method.startswith("notifications/"):
        return None
    if not state.get("initialized"):
        raise _RpcError(-32600, "server not initialized")
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        params = msg.get("params")
        if not isinstance(params, dict):
            raise _RpcError(-32602, "params must be an object")
        name = params.get("name")
        if not isinstance(name, str):
            raise _RpcError(-32602, "missing tool name")
        return _call_tool(name, params.get("arguments", {}))
    raise _RpcError(-32601, "method not found")


def _workdir_quiet():
    try:
        return _workdir()
    except _ToolError:
        return None


def _emit(obj):
    data = json.dumps(obj, separators=(",", ":"))
    if len(data.encode("utf-8")) > MAX_RESPONSE_BYTES:
        data = json.dumps({
            "jsonrpc": "2.0",
            "id": obj.get("id"),
            "error": {"code": -32603, "message": "response too large: %.1f MB, the limit is %d MB. A print or a model this "
                      "large: make it smaller (size, scale, a coarser detail; a print given no detail takes the finest "
                      "that fits), give the server an output folder (--workdir DIR) so files are written there, or write "
                      "it with the command line "
                      "(construct print / construct export), which has no limit" % (
                          len(data.encode("utf-8")) / 1048576.0, MAX_RESPONSE_BYTES // 1048576)},
        }, separators=(",", ":"))
    sys.stdout.write(data + "\n")
    sys.stdout.flush()


def serve(stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    state = {"initialized": False}
    while True:
        line = stdin.readline(MAX_REQUEST_BYTES + 2)
        if not line:
            break
        if len(line) > MAX_REQUEST_BYTES + 1 and not line.endswith("\n"):
            # consume remainder of overlong line
            while True:
                chunk = stdin.readline(MAX_REQUEST_BYTES + 2)
                if not chunk or chunk.endswith("\n"):
                    break
            _emit({"jsonrpc": "2.0", "id": None,
                   "error": {"code": -32600, "message": "request too large"}})
            continue
        if len(line.encode("utf-8")) > MAX_REQUEST_BYTES:
            _emit({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "request too large"}})
            continue
        stripped = line.strip()
        if not stripped:
            continue
        try:
            msg = json.loads(stripped, object_pairs_hook=hologram._reject_duplicate_keys, parse_constant=hologram._reject_constant)
        except (ValueError, hologram.SheetError, RecursionError):
            _emit({"jsonrpc": "2.0", "id": None,
                   "error": {"code": -32700, "message": "parse error"}})
            continue
        is_notification = isinstance(msg, dict) and "id" not in msg
        try:
            result = _handle(msg, state)
        except _RpcError as exc:
            if is_notification:
                continue
            _emit({"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) and _valid_id(msg.get("id")) else None,
                   "error": {"code": exc.code, "message": exc.message}})
            continue
        except Exception:
            if is_notification:
                continue
            _emit({"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) and _valid_id(msg.get("id")) else None,
                   "error": {"code": -32603, "message": "internal error"}})
            continue
        if is_notification:
            continue
        _emit({"jsonrpc": "2.0", "id": msg.get("id"), "result": result})


def main(argv=None):
    """`--workdir DIR`: the folder the server may write in (else CONSTRUCT_MCP_WORKDIR; neither: read-only)."""
    global _WORKDIR
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--workdir" in argv:
        i = argv.index("--workdir")
        if i + 1 < len(argv):
            _WORKDIR = argv[i + 1]
    serve()


if __name__ == "__main__":
    main()
