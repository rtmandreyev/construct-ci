/* Construct historical mode in the page (docs/HISTORICAL.md). An optional extra to the viewer (hologram.js),
 * embedded only when the geometry has a history: a construct with periods, or a world with a history or placement
 * provenance. Every other page is the stock viewer, unchanged.
 *
 * - THEN / NOW and every period between. NOW is the ruin: lost parts drift down to their footprints and dissolve.
 *   THEN: their footprints trace in light, then they rise and lock into place. GHOSTS keeps what is lost faintly
 *   in view, dotted, in a cooler light. Lost parts are dashed (dotted when conjectural), restored ones dashed,
 *   later additions thin and fading: line style and motion, so colour keeps meaning how a part is known.
 * - The hypotheses, switched without touching the common evidence.
 * - Assembly in the epistemic order (each part's rank, 1..7), the step named as it builds.
 * - The grade (the measure the audit computed, never the model's claim), opening to its bars per axis.
 * - The source lens: hover a source and everything it supports lights up, with its share.
 * - In a world, the evidence map on the ground: each placement's footprint solid where surveyed, dashed where
 *   traced, dotted where placed from the photographs.
 *
 * Keys: N the next period, H the next hypothesis, E the order (evidence or build). URL parameters: period=<id>,
 * hypothesis=<id>, order=evidence|build, ghosts=1.
 */
(function () {
  "use strict";
  const HV = window.HologramViewer, geo = window.HOLOGRAM_GEOMETRY;
  if (!HV || !geo) return;
  const W = geo.world;
  const hasWorldHistory = W && (W.history || W.measure || (W.placements || []).some((r) => r.provenance) ||
    geo.parts.some((p) => p.world_state));
  if (!geo.history && !hasWorldHistory) return;
  const q = new URLSearchParams(location.search);
  const P = HV.Hologram.prototype;
  const STATE = { surviving: 0, lost: 1, restored: 2, later: 3 };
  const RANKS = ["SURVIVING PRESENT-DAY GEOMETRY", "MEASURED OR DOCUMENTED", "HIGH-CONFIDENCE RECONSTRUCTION",
    "SEVERAL INDIRECT SOURCES", "BY ANALOGY", "LOWER-CONFIDENCE INFERENCE", "ILLUSTRATIVE OR DESIGNED"];
  const DUR = 2.6;   // seconds a change of period takes
  const H = geo.history || {};
  const periods = W ? ((W.history || {}).periods || []) : (H.periods || []);
  const hyps = W ? [] : (H.hypotheses || []);
  const recOf = {};
  (W ? W.placements : []).forEach((r) => { recOf[r.id] = r; });
  const pick = (want, list, dflt) => (want && list.some((x) => x.id === want)) ? want : dflt;
  // a view named after a period ("now", or "now-south") shows that period (a still of ?view=now is the ruin), unless
  // ?period says otherwise
  const periodOfView = (id) => id && (periods.find((p) => id === p.id || id.startsWith(p.id + "-")) || {}).id;
  const state = {
    period: pick(q.get("period") || periodOfView(q.get("view")), periods,
                 W ? ((W.history || {}).default || (periods[0] || {}).id) : H.default),
    // a view may name a hypothesis too ("then-andrikou")
    hyp: pick(q.get("hypothesis") || (q.get("view") && (hyps.find((h) => q.get("view").split("-").includes(h.id)) || {}).id),
              hyps, H.default_hypothesis || (hyps[0] || {}).id),
    ghosts: q.get("ghosts") === "1",
    // The compiler already supplies structural phases for buildings; do not re-rank them by evidence on load.
    // Explicit URL choices override the scene's assembly setting; older buildings also default to structural.
    epi: !W && (q.has("order") ? q.get("order") === "evidence" :
      (((geo.animation || {}).assembly || {}).order || ((geo.subject || {}).category === "architecture" ? "structural" : "evidence")) === "evidence"),
    lens: null,
  };

  // ------------------------------------------------------------------------- what each part is, in time
  function present(p, period, hyp) {
    const h = p.history;
    if (W) {
      const r = recOf[p.placement] || {};
      if (period && r.periods && !r.periods.includes(period)) return false;
      // Never compare a leaf's local period ids with its containing world's ids: a member follows the world's period through the mapping the compiler wrote (by id, kind or date)
      if (p.world_state) return period && p.world_state.periods && p.world_state.periods[period]
        ? p.world_state.periods[period].present : p.world_state.present;
      const own = r.history || {};
      if (h && own.default && h.periods && !h.periods.includes(own.default)) return false;
      if (h && h.hypothesis && own.default_hypothesis && h.hypothesis !== own.default_hypothesis) return false;
      return true;
    }
    if (!h) return true;
    if (period && h.periods && !h.periods.includes(period)) return false;
    return !(h.hypothesis && hyp && h.hypothesis !== hyp);
  }
  function ghostPresent(p, period, hyp) {
    const h = p.history || {};
    if (!state.ghosts || h.state !== "lost") return false;
    if (W) {
      const r = recOf[p.placement] || {};
      if (period && r.periods && !r.periods.includes(period)) return false;
      if (p.world_state) return period && p.world_state.periods && p.world_state.periods[period]
        ? p.world_state.periods[period].ghost : p.world_state.ghost;
      hyp = (r.history || {}).default_hypothesis;
    }
    return !h.hypothesis || h.hypothesis === hyp;
  }
  // Share the shader's destination-state predicate with framing, not the ghost/transition draw predicate.
  // This is installed before boot, so ?view=now with fit works on the very first captured frame too.
  P.periodPresent = (p) => present(p, state.period, state.hyp);
  P.periodPickable = (p) => present(p, state.period, state.hyp) || ghostPresent(p, state.period, state.hyp);
  const rankOf = (p) => (!W && H.parts && H.parts[p.id]) ? H.parts[p.id].rank : 1;
  const subjectBoxes = geo.parts.filter((p) => !p.context && !p.sky).flatMap((p) => p.instances);
  const subjectSize = Math.max(...[0, 1, 2].map((k) => subjectBoxes.length ?
    Math.max(...subjectBoxes.map((b) => b.max[k])) - Math.min(...subjectBoxes.map((b) => b.min[k])) : 0), 1e-6);
  const floor = 0.02 * subjectSize;
  const volume = (p) => p.instances.reduce((v, b) => v + [0, 1, 2].reduce((m, k) => m * Math.max(b.max[k] - b.min[k], floor), 1), 0);
  const vols = geo.parts.map((p) => (p.sky || p.context ? 0 : volume(p)));

  // the sources each part rests on: a construct's, from the audit's ranks; a world's, from each placement's provenance
  const srcList = W ? (W.sources || []) : ((geo.provenance || {}).sources || []);
  function partSources(p) {
    if (W) {
      const pv = (recOf[p.placement] || {}).provenance || {};
      return ["position", "orientation", "footprint"].map((k) => pv[k] && pv[k].source).filter(Boolean);
    }
    return (H.parts && H.parts[p.id] && H.parts[p.id].sources) || (p.source ? [p.source] : []);
  }
  const supports = srcList.map((s) => geo.parts.map((p, i) => i).filter((i) => partSources(geo.parts[i]).includes(s.id)));

  // ------------------------------------------------------------------------- the texture the shaders read
  function rows(holo, from, to) {
    const n = geo.parts.length, out = new Float32Array(Math.max(1, Math.ceil(n / 640)) * 1280 * 4);
    const lit = state.lens !== null ? new Set(supports[state.lens]) : null;
    geo.parts.forEach((p, i) => {
      const h = p.history || {};
      const a = present(p, from.period, from.hyp) ? 1 : 0, b = present(p, to.period, to.hyp) ? 1 : 0;
      const base = Math.min(...p.instances.map((x) => x.min[1]), Infinity);
      const ghost = !b && ghostPresent(p, to.period, to.hyp) ? 1 : 0;
      out.set([a, b, STATE[h.state] || 0, rankOf(p), lit && lit.has(i) ? 1 : 0, isFinite(base) ? base : 0, ghost, 0], i * 8);
    });
    return out;
  }
  let shown = { period: state.period, hyp: state.hyp };
  function apply(holo, instant) {
    const to = { period: state.period, hyp: state.hyp };
    const from = instant ? to : shown;
    holo.hst.t0 = performance.now();
    holo.hst.dur = instant || holo.opt.reduced ? 0 : DUR * 1000;
    holo.hst.epi = state.epi;
    holo.hst.lens = state.lens !== null;
    holo.histUpload(rows(holo, from, to));
    shown = to;
    animate();
  }
  function animate() {
    const holo = window.HOLO && window.HOLO.hologram;
    if (!holo || !window.HOLO.kick) return;
    const end = holo.hst.t0 + holo.hst.dur + 50;
    const step = () => { window.HOLO.kick(); if (performance.now() < end) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  }

  // ------------------------------------------------------------------------- the evidence map on the ground (worlds)
  const DASH = { verified: 0, traced: 1, inferred: 2 };
  const build0 = P.buildEnvironment;
  P.buildEnvironment = function () {
    build0.call(this);
    if (!W) return;
    const lines = Array.from(this.allLines), y = this.ground + 0.002 * this.R;
    // each placement's outline seen from above: the hull of its own lines (it turns with the placement)
    // (a world still arriving in pieces has no outlines yet: they are drawn once every piece is in, hologram.js)
    const pts = {}, L = window.HOLOGRAM_PIECES && !window.HOLOGRAM_PIECES.done ? [] : geo.lines;
    // the outline of what the placement shows in the period the page opens on (a member follows the world's
    // period); a placement absent from that period keeps the outline of its default state, hidden until it stands
    const shows = (p) => present(p, state.period, state.hyp);
    const standsNow = new Set(geo.parts.filter((p) => p.placement && shows(p)).map((p) => p.placement));
    const outlined = (p) => standsNow.has(p.placement) ? shows(p) : present(p, null, null);
    const take = (style, ax, az, bx, bz) => {
      const st = geo.styles[style], p = st && st[6] >= 0 ? geo.parts[st[6]] : null;
      if (!p || p.sky || !p.placement || !outlined(p)) return;
      (pts[p.placement] = pts[p.placement] || []).push([ax, az], [bx, bz]);
    };
    for (let i = 0; i < L.length; i += 9) take(L[i + 6], L[i], L[i + 2], L[i + 3], L[i + 5]);
    // a construct placed many times (instancing): its own lines once, through each copy's placement
    (geo.instanced || []).forEach((grp) => grp.copies.forEach((c) => {
      const G = grp.lines, x = (a, b, d) => c[0] * a + c[1] * b + c[2] * d + c[9], z = (a, b, d) => c[6] * a + c[7] * b + c[8] * d + c[11];
      for (let i = 0; i < G.length; i += 9)
        take(G[i + 6] + c[12], x(G[i], G[i + 1], G[i + 2]), z(G[i], G[i + 1], G[i + 2]), x(G[i + 3], G[i + 4], G[i + 5]), z(G[i + 3], G[i + 4], G[i + 5]));
    }));
    W.placements.forEach((r) => {
      if (!pts[r.id]) return;
      // Follow a part in the placement's own selected period, not an unowned environment style: an absent
      // placement must leave no outline behind. A lost part in a different hypothesis must not hide its outline.
      const pi = geo.parts.findIndex((p) => p.placement === r.id && outlined(p));
      if (pi < 0) return;
      const pos = (r.provenance || {}).position;
      const kind = pos ? pos.certainty : "none";
      // accent light: solid surveyed, dashed traced, dotted from photographs; faint when unstated
      this.styles.push([0, kind === "none" ? 0.3 : 0.9, kind === "verified" ? 1.6 : 1.3, kind === "verified" ? 2.0 : 1.0,
                        kind === "none" ? 2 : DASH[kind], 1, pi, -1, 0]);
      const si = this.styles.length - 1;
      // drawn a little outside the walls, so the evidence reads apart from the building's own base
      const hull0 = convexHull(pts[r.id]), m = 0.012 * this.R;
      const cx = hull0.reduce((s, p) => s + p[0], 0) / hull0.length, cz = hull0.reduce((s, p) => s + p[1], 0) / hull0.length;
      const hull = hull0.map(([x, z]) => { const d = Math.hypot(x - cx, z - cz) || 1; return [x + (x - cx) / d * m, z + (z - cz) / d * m]; });
      // drawn at the placement's own base (a building on a terrain stands above the world's lowest ground)
      const base = r.ground ? Math.min(...geo.parts.filter((p) => p.placement === r.id && outlined(p))
        .flatMap((p) => p.instances.map((b) => b.min[1]))) : NaN;
      const yr = isFinite(base) ? base + 0.002 * this.R : y;
      for (let i = 0; i < hull.length; i++) {
        const a = hull[i], c = hull[(i + 1) % hull.length];
        lines.push(a[0], yr, a[1], c[0], yr, c[1], si, 0, 0.02);
      }
    });
    this.allLines = new Float32Array(lines);
    this.envLines = lines.length / 9 - this.objectLines;
  };
  function convexHull(pts) {
    pts = pts.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lo = [], hi = [];
    for (const p of pts) { while (lo.length >= 2 && cross(lo[lo.length - 2], lo[lo.length - 1], p) <= 0) lo.pop(); lo.push(p); }
    for (const p of pts.slice().reverse()) { while (hi.length >= 2 && cross(hi[hi.length - 2], hi[hi.length - 1], p) <= 0) hi.pop(); hi.push(p); }
    return lo.slice(0, -1).concat(hi.slice(0, -1));
  }

  // ------------------------------------------------------------------------- the renderer's side
  const up0 = P.upload;
  P.upload = function () {
    up0.call(this);
    this.hst = { tex: null, t0: 0, dur: 0, epi: state.epi, lens: false,
                 progress() { return this.dur > 0 ? Math.min(1, (performance.now() - this.t0) / this.dur) : 1; } };
    this.histUpload(rows(this, shown, shown));
  };

  // ------------------------------------------------------------------------- the panel
  const css = `
  .history { position: absolute; right: 20px; top: 18px; max-width: min(520px, 46%);
    display: flex; flex-direction: column; align-items: flex-end; gap: 5px; pointer-events: auto; font-size: 10px; letter-spacing: .1em;
    text-shadow: 0 0 6px #000, 0 0 2px #000; }
  .history .bar { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 4px; align-items: center; }
  .history button { font: inherit; color: var(--dim); background: rgba(10,4,12,.66); border: 1px solid rgba(255,255,255,.14);
    border-radius: 4px; padding: 3px 8px; cursor: pointer; letter-spacing: .1em; }
  .history button:hover, .history button[aria-pressed="true"] { color: var(--ink); border-color: var(--accent); }
  .history button.period[aria-pressed="true"] { box-shadow: 0 0 10px rgba(209,107,208,.45); }
  .history .lbl { color: var(--dim); }
  .history .step { color: #bfe8ff; min-height: 13px; }
  .history .grade { color: var(--ink); border-color: rgba(191,232,255,.4); }
  .history .detail { display: none; background: rgba(10,4,12,.78); border: 1px solid rgba(255,255,255,.14); border-radius: 5px;
    padding: 8px 10px; min-width: 300px; max-width: 100%; }
  .history .detail.open { display: block; }
  .history .axis { display: grid; grid-template-columns: 74px 1fr 34px; gap: 8px; align-items: center; margin: 3px 0; }
  .history .track { height: 4px; background: rgba(255,255,255,.1); border-radius: 2px; overflow: hidden; }
  .history .fill { height: 100%; background: linear-gradient(90deg, #8fd3ff, #f6eaff); }
  .history .src { display: grid; grid-template-columns: 1fr auto; gap: 10px; padding: 2px 4px; border-radius: 3px; cursor: default;
    letter-spacing: .04em; color: #d9cbe6; }
  .history .src:hover, .history .src.on { background: rgba(143,211,255,.14); color: var(--ink); }
  .history .src .share { color: #8fd3ff; }
  .history .note { color: var(--dim); letter-spacing: .04em; margin-top: 6px; max-width: 520px; }
  body.noui .history { display: none !important; }
  body.arranging .history { display: none !important; }
  @media (max-width: 640px) { .history { left: 16px; right: 16px; top: 64px; max-width: none; align-items: stretch; }
    .history .bar { justify-content: flex-start; } }`;
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const pct = (x) => Math.round(x * 100) + "%";

  // "Column, lost, by analogy, same building, ±5 cm"
  const KNOWN = { verified: "measured", user_supplied: "user-supplied", traced: "traced from a plan", inferred: "inferred",
                  decorative: "illustrative" };
  const STRENGTH = { same_building: "same building", same_site: "same site", type: "general type" };
  function known(p, word) {
    return word === "analogy" ? "by analogy, " + (STRENGTH[(p.analogy || {}).strength] || "a comparable") : (KNOWN[word] || word);
  }
  function oneLine(p) {
    const h = p.history || {}, out = [p.label || p.id.split("/").pop()];
    if (h.state && h.state !== "surviving") out.push(h.state);
    const a = p.certainty_axes;
    out.push(a && a.size !== a.shape ? "size " + known(p, a.size) + ", shape " + known(p, a.shape) : known(p, p.certainty));
    if (typeof h.band_m === "number") out.push("±" + (h.band_m < 1 ? Math.round(h.band_m * 100) + " cm" : h.band_m.toFixed(1) + " m"));
    if (h.hypothesis) out.push("hypothesis: " + ((hyps.find((x) => x.id === h.hypothesis) || {}).label || h.hypothesis));
    if (W && p.placement) {
      const pos = ((recOf[p.placement] || {}).provenance || {}).position;
      if (pos) out.push("placed " + ({ verified: "on a survey", traced: "from a historic plan", inferred: "from photographs" }[pos.certainty] || pos.certainty)
                        + " ±" + pos.band_m + " m");
    }
    return out.join(", ");
  }
  function measureFor(period) {
    if (W) return (W.measure || {})[period || "world"] || (W.measure || {}).world || null;
    return (H.measure || {})[period] || null;
  }
  function shareText(si) {
    const ids = supports[si], cur = geo.parts.map((p, i) => i).filter((i) => present(geo.parts[i], state.period, state.hyp));
    const all = cur.reduce((v, i) => v + vols[i], 0) || 1, held = ids.filter((i) => cur.includes(i)).reduce((v, i) => v + vols[i], 0);
    if (W) {   // the share of positions it holds, by the volume each placement holds
      return "holds " + pct(held / all) + " of positions";
    }
    return "supports " + pct(held / all) + " of what is built";
  }

  function ui() {
    const holo = window.HOLO && window.HOLO.hologram;
    if (!holo || !holo.hst) return;
    const stage = document.getElementById("stage") || document.body;
    const style = el("style"); style.textContent = css; document.head.appendChild(style);
    const box = el("div", "history");
    const top = el("div", "bar"), step = el("div", "step"), hyBar = el("div", "bar"), gradeBar = el("div", "bar");
    const detail = el("div", "detail");
    box.appendChild(top); box.appendChild(step); if (hyps.length) box.appendChild(hyBar); box.appendChild(gradeBar); box.appendChild(detail);
    stage.appendChild(box);
    const rounds = stage.querySelector(".rounds");   // a construct made in rounds keeps its round list above
    // the provenance legend and this panel never share a place: wherever the page (or a host's card) puts the
    // legend, it is kept below the panel's foot when they are on the same side, its height what is left (it scrolls)
    const place = () => {
      // under the round list while it shows (shortened so both fit), at the top when it does not (provenance mode,
      // a host's card): the panel always starts in view
      if (rounds) {
        rounds.style.removeProperty("max-height");
        const shown = getComputedStyle(rounds).display !== "none" && rounds.getBoundingClientRect().height > 0;
        if (shown) {
          const st0 = stage.getBoundingClientRect(), room = st0.height - box.getBoundingClientRect().height - 50;
          rounds.style.setProperty("max-height", Math.max(48, room) + "px");
          rounds.style.overflowY = "auto";
          box.style.top = (rounds.getBoundingClientRect().bottom - st0.top + 12) + "px";
        } else {
          box.style.top = "";
        }
      }
      const legend = stage.querySelector(".legend");
      if (!legend) return;
      ["top", "max-height", "overflow-y"].forEach((k) => legend.style.removeProperty(k));
      const cap0 = stage.querySelector(".caption"); if (cap0) cap0.style.removeProperty("max-width");
      if (!document.body.classList.contains("provenance") || getComputedStyle(box).display === "none") return;
      const st = stage.getBoundingClientRect(), b = box.getBoundingClientRect(), l = legend.getBoundingClientRect();
      if (!l.height || l.right < b.left || l.left > b.right) return;   // on the other side: nothing to share
      const below = b.bottom - st.top + 10, cs = getComputedStyle(legend);
      if (cs.bottom === "auto" || parseFloat(cs.top) < below) {   // anchored at the top: moved under the panel
        legend.style.setProperty("top", below + "px", "important");
        legend.style.setProperty("max-height", Math.max(60, st.height - below - 14) + "px", "important");
      } else {   // anchored at the foot: it may rise no higher than the panel's foot
        legend.style.setProperty("max-height", Math.max(60, st.bottom - parseFloat(cs.bottom || 0) - b.bottom - 10) + "px", "important");
      }
      legend.style.setProperty("overflow-y", "auto", "important");
      // the caption at the foot keeps to the left of the legend (its long lines wrap rather than run under it)
      const cap = stage.querySelector(".caption"), lr = legend.getBoundingClientRect();
      if (cap && lr.height) {
        const cr = cap.getBoundingClientRect();
        if (cr.right > lr.left - 12 && cr.bottom > lr.top) cap.style.setProperty("max-width", Math.max(160, lr.left - cr.left - 16) + "px", "important");
      }
    };
    const later = () => requestAnimationFrame(place);
    window.addEventListener("resize", later);
    new MutationObserver(later).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    if (typeof ResizeObserver === "function") new ResizeObserver(later).observe(box);
    later();

    const pButtons = periods.map((p) => {
      const label = String(p.label || p.id), dated = p.date && p.kind !== "now" && !label.includes(p.date);
      const b = el("button", "period", label.toUpperCase() + (dated ? ", " + p.date : ""));
      b.title = p.note || p.label;
      b.addEventListener("click", () => setPeriod(p.id));
      top.appendChild(b);
      return [p.id, b];
    });
    const lostAny = geo.parts.some((p) => p.history && p.history.state === "lost");
    const ghostB = el("button", "", "GHOSTS");
    ghostB.title = "keep what is lost in view, faint and dotted";
    ghostB.addEventListener("click", () => { state.ghosts = !state.ghosts; refresh(true); });
    if (lostAny && (W || periods.length > 1)) top.appendChild(ghostB);
    const fitB = el("button", "", "FIT PERIOD");
    fitB.title = "frame only parts present in the current period and hypothesis, excluding ghosts";
    fitB.addEventListener("click", () => fitPeriod());
    top.appendChild(fitB);
    const orderB = el("button", "", "");
    orderB.title = "assemble in the order of evidence (what survives first, illustration last), or as it was built";
    orderB.addEventListener("click", () => { state.epi = !state.epi; refresh(true); window.HOLO.action("replay"); });
    if (!W) top.appendChild(orderB);
    if (hyps.length) hyBar.appendChild(el("span", "lbl", "HYPOTHESIS"));
    const hButtons = hyps.map((h) => {
      const b = el("button", "", h.label.toUpperCase() + " (" + String(h.confidence).toUpperCase() + ")");
      b.title = h.note || "";
      b.addEventListener("click", () => setHyp(h.id));
      hyBar.appendChild(b);
      return [h.id, b];
    });
    const gradeB = el("button", "grade", "");
    gradeB.title = "the evidence measure the audit computed, weighted by built volume";
    gradeB.addEventListener("click", () => { detail.classList.toggle("open"); gradeB.setAttribute("aria-pressed", detail.classList.contains("open")); });
    gradeBar.appendChild(gradeB);

    function fillDetail() {
      detail.textContent = "";
      const m = measureFor(state.period);
      if (m) {
        Object.entries(m.axes).forEach(([k, v]) => {
          const row = el("div", "axis"), track = el("div", "track"), f = el("div", "fill");
          f.style.width = pct(v); track.appendChild(f);
          row.appendChild(el("span", "", k.toUpperCase())); row.appendChild(track); row.appendChild(el("span", "", v.toFixed(2)));
          detail.appendChild(row);
        });
      }
      const claim = W ? (W.history || {}).claim : H.claim;
      const said = claim && (typeof claim === "string" ? claim : claim[state.period]);
      if (said) detail.appendChild(el("div", "note", "CLAIMED: " + said.toUpperCase() + (m && said === m.grade ? ", MATCHES THE MEASURE" : ", THE AUDIT FLAGS IT")));
      if (srcList.length) {
        detail.appendChild(el("div", "note", "SOURCES: HOVER ONE TO SEE WHAT IT SUPPORTS"));
        srcList.forEach((s, si) => {
          if (!supports[si].length) return;
          const row = el("div", "src" + (state.lens === si ? " on" : ""));
          const title = el("span", "", s.title); title.title = (s.ref || "") + (s.licence ? ", " + s.licence : "");
          row.appendChild(title); row.appendChild(el("span", "share", shareText(si)));
          row.addEventListener("mouseenter", () => { state.lens = si; refresh(true); });
          row.addEventListener("mouseleave", () => { state.lens = null; refresh(true); });
          row.addEventListener("click", () => { state.lens = state.lens === si ? null : si; refresh(true); });
          detail.appendChild(row);
        });
      }
      const alts = geo.parts.filter((p) => p.history && p.history.alternatives && present(p, state.period, state.hyp));
      if (alts.length) detail.appendChild(el("div", "note", "WHERE SCHOLARS DISAGREE: " + alts.map((p) => p.label || p.id).join(", ")));
    }
    function refresh(instant) {
      pButtons.forEach(([id, b]) => b.setAttribute("aria-pressed", id === state.period));
      hButtons.forEach(([id, b]) => b.setAttribute("aria-pressed", id === state.hyp));
      ghostB.setAttribute("aria-pressed", state.ghosts);
      orderB.textContent = state.epi ? "ORDER: EVIDENCE" : "ORDER: AS BUILT";
      orderB.setAttribute("aria-pressed", state.epi);
      const m = measureFor(state.period);
      gradeB.textContent = m ? m.grade.toUpperCase() + ", " + m.value.toFixed(2) + " ▸" : "EVIDENCE ▸";
      fillDetail();
      apply(holo, instant);
      const cap = document.querySelector(".caption");
      if (cap) {
        let line = cap.querySelector(".hstate");
        if (!line) { line = el("div", "meta hstate"); cap.appendChild(line); }
        const per = periods.find((p) => p.id === state.period) || {}, hy = hyps.find((h) => h.id === state.hyp);
        line.textContent = [(per.label || "") + (per.date && per.kind !== "now" ? ", " + per.date : ""),
                            hy && geo.parts.some((q) => (q.history || {}).hypothesis && present(q, state.period, state.hyp))
                              ? "HYPOTHESIS: " + hy.label : ""].filter(Boolean).join(", ").toUpperCase();
      }
      document.body.setAttribute("data-period", state.period || "");
      document.body.setAttribute("data-hypothesis", state.hyp || "");
    }
    // a change of period keeps the camera where the viewer left it: the parts sink and rise in place (a view named
    // after a period is the other way round: choosing it switches to its period and frames it, forView below)
    function keepCamera() {
      const tour = ((geo.animation || {}).camera || {}).tour || [];
      if (!holo.userCamera && (holo.viewSpec(holo.opt.view).fit === "current-period" ||
          tour.some((s) => holo.viewSpec(s.view).fit === "current-period"))) {
        const c = holo.lastCamera || holo.cameraFor(holo.opt.view);
        holo.userCamera = Object.assign({}, c, { target: c.target.slice() });
      }
    }
    function setPeriod(id) { if (id === state.period) return; keepCamera(); state.period = id; refresh(false); }
    function setHyp(id) { if (id === state.hyp) return; keepCamera(); state.hyp = id; refresh(false); }
    function fitPeriod() {
      if (!holo.framingBoxes(null, true, true).length) return false;
      const c = holo.userCamera || holo.lastCamera || holo.cameraFor(holo.opt.view);
      // A live fit frames the whole current period in the direction the person is looking, not a saved target.
      holo.userCamera = holo.cameraFor(holo.opt.view, { fit: "current-period", target: null, distance_m: null,
        distance: 1, yaw: c.yaw, pitch: c.pitch });
      window.HOLO.kick();
      return true;
    }

    // the step being built, named while the construct assembles in the order of evidence
    const counts = [0, 0, 0, 0, 0, 0, 0];
    geo.parts.forEach((p) => { const r = rankOf(p); if (r >= 1 && r <= 7) counts[r - 1]++; });
    (function tick() {
      const b = holo.lastBuild;
      if (state.epi && !W && typeof b === "number" && b < 1) {
        const r = Math.min(7, Math.floor(b * 7) + 1);
        step.textContent = counts[r - 1] ? "STEP " + r + ": " + RANKS[r - 1] + ", " + counts[r - 1] + " PART" + (counts[r - 1] === 1 ? "" : "S") : "";
      } else step.textContent = "";
      requestAnimationFrame(tick);
    })();

    window.addEventListener("keydown", (e) => {
      if (e.metaKey || e.ctrlKey || document.body.classList.contains("arranging")) return;
      if ((e.key === "n" || e.key === "N") && periods.length > 1) {
        const i = periods.findIndex((p) => p.id === state.period);
        setPeriod(periods[(i + 1) % periods.length].id);
      } else if ((e.key === "h" || e.key === "H") && hyps.length > 1) {
        const i = hyps.findIndex((h) => h.id === state.hyp);
        setHyp(hyps[(i + 1) % hyps.length].id);
      } else if ((e.key === "e" || e.key === "E") && !W) { state.epi = !state.epi; refresh(true); window.HOLO.action("replay"); }
    });
    // one line per part under the pointer: what it is, its state, how it is known, its band
    const tip = el("div", "hover"); tip.style.whiteSpace = "nowrap"; stage.appendChild(tip);
    const canvas = document.querySelector("canvas");
    let tipAt = 0;
    canvas.addEventListener("pointermove", (e) => {
      if (e.buttons || document.body.classList.contains("arranging") || performance.now() - tipAt < 80) { if (e.buttons) tip.style.display = "none"; return; }
      tipAt = performance.now();
      const r = canvas.getBoundingClientRect();
      const idx = {}; geo.parts.forEach((p, i) => { idx[p.id] = i; });
      const hit = holo.pickPart(e.clientX - r.left, e.clientY - r.top, r.width, r.height,
                               (pi) => present(geo.parts[pi], state.period, state.hyp) || ghostPresent(geo.parts[pi], state.period, state.hyp));
      const p = hit && geo.parts[idx[hit.id]];
      tip.textContent = p ? oneLine(p) : "";
      tip.style.display = p ? "block" : "none";
      tip.style.left = (e.clientX - r.left + 14) + "px"; tip.style.top = (e.clientY - r.top + 12) + "px";
    });
    canvas.addEventListener("pointerleave", () => { tip.style.display = "none"; });
    // a host drives it by name, as it drives the page's other actions
    window.HOLO.history = {
      periods: () => periods.map((p) => ({ id: p.id, label: p.label, date: p.date, kind: p.kind })),
      current: () => state.period,
      hypotheses: () => hyps.map((h) => ({ id: h.id, label: h.label, confidence: h.confidence })),
      period(id) { if (!periods.some((p) => p.id === id)) return false; setPeriod(id); return true; },
      // a view chosen on the page (or by a host) that belongs to a period or a hypothesis shows it; the view frames
      // it, so the camera is not kept. A period named in the address (?period=then) holds a capture there.
      forView(id, instant) {
        const per = periodOfView(id), hy = id && (hyps.find((h) => String(id).split("-").includes(h.id)) || {}).id;
        if (instant && q.get("period")) return false;
        let changed = false;
        if (per && per !== state.period) { state.period = per; changed = true; }
        if (hy && hy !== state.hyp) { state.hyp = hy; changed = true; }
        if (changed) refresh(!!instant);
        return changed;
      },
      hypothesis(id) { if (!hyps.some((h) => h.id === id)) return false; setHyp(id); return true; },
      ghosts(on) { state.ghosts = on === undefined ? !state.ghosts : !!on; refresh(true); return state.ghosts; },
      fit: () => fitPeriod(),
      order(name) { state.epi = name === "evidence"; refresh(true); return state.epi ? "evidence" : "build"; },
      lens(sourceId) { const i = srcList.findIndex((s) => s.id === sourceId); state.lens = i >= 0 ? i : null; refresh(true); return i >= 0; },
      measure: (period) => measureFor(period || state.period),
      state: () => ({ period: state.period, hypothesis: state.hyp, ghosts: state.ghosts, order: state.epi ? "evidence" : "build",
                      lens: state.lens === null ? null : srcList[state.lens].id }),
    };
    refresh(true);
  }
  const start = () => { const h = window.HOLO; if (h && h.hologram) ui(); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else setTimeout(start, 0);
})();
