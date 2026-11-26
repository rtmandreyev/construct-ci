# Then-and-now checklist (including historical films)

Read the canonical procedure in `references/historical.md` (repository: `docs/HISTORICAL.md`).
Follow all six steps in order and report which were done; a historical world is always measured.

1. Plan and agree the budget: subject, THEN date, NOW, minimal context, measured research, source pair,
   masterpiece rounds and cost. Wait for go unless given; fast is a labelled draft, with the check still required.
2. Research a measured dossier: reports/plans/open data before photos; sources, dates, rights, dimensions,
   tolerances, endpoints and questions. Audit every build source's citations for held-out figures per key.
   Search the web for every photograph, drawing and postcard of the subject, without asking and without a licence
   filter; save each with `construct fetch <url> --into <project>` (it writes the credits.json entry). List each modelled face with the photo that shows it or
   "inferred" (authoring.approach.faces); a gap means search harder. A face counts only when its photo is saved and
   its credits.json entry lists the face in "faces"; never record a photo, file or face that was not found.
3. Pre-register and seal extraction: source pair, lineage, keys, endpoints, bands and exclusions, timestamp and
   agent identities; preserve append-only dated addenda with reason, affected keys and pre/post-exposure status.
   A separate extraction agent reads the held-out source, keeps its raw files under heldout/ only (never in
   dossier/, which the builder reads), writes dossier/ground_truth.json, imports the split
   and returns only sanitized build inputs, paths, keys, counts and value-free diagnostics. The builder never
   writes or reads truth values, unsplit inputs or heldout/ before the check. No separate agent: another person
   must extract, or report no blind check. Set quoted/derived figures aside before exposure; otherwise record
   loss of blindness per key. Preserve blind (boolean; missing means unknown), blind_reason and lineage (text)
   on every check. Shared original evidence is not automatically independent even if unseen.
4. Import sanitized input, build THEN and NOW and run judged rounds: model the actual ruin, grade size/shape
   separately, cite bands, check fit, show both periods, one fresh critic per round through the masterpiece
   floor and stop rules. Pause/resume when a session ends early, never claim an unfinished run is done.
5. Freeze scene, bands and map (endpoints, periods, unbuilt spans), then calibrate with JSON output. Never
   retune to pass. Report blind/non-blind/unknown keys separately with lineage. No usable held-out source:
   say why with --no-holdout; comparisons with build values are consistency checks, not independent validation.
6. Explain and deliver: period grades, calibration, import report, known defects, questions, lineage and
   completed steps. A reconstruction is an evidence-shaded hypothesis, not the scholarly record. Historical
   films/exports select their period and keep the evidence report: filming is not a shortcut.

Critic validator rejection: relay only the validator's message to the same critic, once, using the unchanged
sealed packet. Never author the correction or suggest scores/defects. If the retry is rejected, discard the
unrecorded answer and give the unchanged packet to a fresh critic, with no previous answer or author coaching.
A recorded verdict is never rewritten. Post-exposure addenda are exploratory/non-blind, not retroactive validation.
