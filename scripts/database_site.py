"""The construct database as a browsable site (`python3 scripts/database.py site --out FOLDER`): one self-contained
index (search, filters, every single construct as a card, every world as a toggle that opens to its members) and each
entry's own page built with `construct build`, to turn and examine. The output is not part of the repository.

Standard library only; the index loads nothing from other hosts (its fonts fall back to the system's).
"""

import concurrent.futures
import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _maker(e):
    m = (e.get("made_with") or {}).get("model")
    return e.get("author") or "", m or ""


def _card(e, folder, kind, page, still_dir, out, world=None):
    """One card's data: what the index shows and where its still and page are."""
    still = None
    for s in e.get("stills") or []:
        src = Path(folder) / s
        if src.is_file():
            dest = out / still_dir / s
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            still = (still_dir / s).as_posix()
            break
    author, model = _maker(e)
    place = e.get("place")
    return {
        "id": e["id"], "kind": kind, "title": e.get("title") or e["id"], "author": author, "model": model,
        "tier": (e.get("made_with") or {}).get("tier"), "rounds": (e.get("made_with") or {}).get("rounds"),
        "verdict": e.get("verdict"), "scores": e.get("scores"), "licence": e.get("licence"),
        "training": e.get("training"), "category": e.get("category"), "group": e.get("group"), "curation": e.get("curation"),
        "period": (e.get("period") or {}).get("label"), "from": (e.get("period") or {}).get("from"),
        "to": (e.get("period") or {}).get("to"),
        "place": [place["latitude"], place["longitude"]] if place else None,
        "featured": bool(e.get("featured")), "still": still, "page": page, "world": world,
        "photos": len(e.get("photos") or []), "sources": len(e.get("sources") or []), "notes": e.get("notes"),
    }


def collect(db, out):
    """(singles, worlds, jobs): the cards, the worlds with their members, and the pages to build (scene, out dir)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import database as dbm
    singles, worlds, jobs = [], [], []
    by_id = {}
    for f in dbm.entries(db):
        e = json.loads((f / "entry.json").read_text(encoding="utf-8"))
        page = "pages/%s/construct.html" % f.name
        c = _card(e, f, "construct", page, Path("stills") / f.name, out)
        singles.append(c)
        by_id[f.name] = c
        jobs.append((f / "scene.json", out / "pages" / f.name))
    for w in dbm.worlds(db):
        e = json.loads((w / "entry.json").read_text(encoding="utf-8"))
        page = "pages/worlds/%s/construct.html" % w.name
        wc = _card(e, w, "world", page, Path("stills") / "worlds" / w.name, out)
        jobs.append((w / "world.json", out / "pages" / "worlds" / w.name))
        members = []
        for r in e.get("members") or []:
            ref = r.get("entry")
            if ref and ref.startswith("../../"):
                c = dict(by_id.get(ref[6:]) or {"id": r["id"], "title": r["title"]}, placements=r.get("placements"),
                         shared=True, world=w.name)
            elif ref:
                mf = w / ref
                me = json.loads((mf / "entry.json").read_text(encoding="utf-8"))
                mpage = "pages/worlds/%s/%s/construct.html" % (w.name, ref)
                c = _card(me, mf, "member", mpage, Path("stills") / "worlds" / w.name / ref, out, world=w.name)
                c["placements"] = r.get("placements")
                jobs.append((mf / "scene.json", out / "pages" / "worlds" / w.name / ref))
            else:
                continue
            if r.get("note"):
                c["member_note"] = r["note"]
            members.append(c)
        wc["members"] = members
        wc["summary"] = e.get("notes")
        worlds.append(wc)
    return singles, worlds, jobs


def build_pages(jobs, workers=4, log=sys.stdout):
    """`construct build` for each page (in parallel); only construct.html is kept. Returns {out dir: error}."""
    failed = {}

    def one(job):
        scene, dest = job
        # a world's page holds its members: it is as new as the newest file in its folder
        newest = max((f.stat().st_mtime for f in scene.parent.rglob("*.json")), default=0) \
            if scene.name == "world.json" else scene.stat().st_mtime
        if (dest / "construct.html").is_file() and (dest / "construct.html").stat().st_mtime >= newest:
            return dest, None
        dest.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([sys.executable, "-m", "construct_hologram", "build", str(scene), "--out", str(dest)],
                           cwd=ROOT, capture_output=True, text=True)
        for name in ("geometry.json", "audit.json", "audit.txt"):
            (dest / name).unlink(missing_ok=True)
        ok = (dest / "construct.html").is_file()
        return dest, None if ok else (r.stderr or r.stdout).strip().splitlines()[-1:] or ["no page"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for i, (dest, err) in enumerate(pool.map(one, jobs), 1):
            log.write("[%d/%d] %s %s\n" % (i, len(jobs), "/".join(dest.parts[-3:]),
                                          "ok" if not err else "FAILED: %s" % err[0][:160]))
            log.flush()
            if err:
                failed[str(dest)] = err[0]
    return failed


def write_index(out, singles, worlds, built=True):
    groups = json.loads((ROOT / "construct_hologram" / "database-entry.schema.json").read_text(encoding="utf-8"))[
        "properties"]["group"]["enum"]
    singles = sorted(singles, key=lambda c: c["title"].casefold())
    data = json.dumps({"singles": singles, "worlds": worlds, "groups": groups, "built": built}, ensure_ascii=False)
    data = data.replace("</", "<\\/")
    sections = []
    for i, group in enumerate(groups):
        count = sum(c.get("group") == group for c in singles)
        sections.append('<section id="group-%d"><h2>%s <span id="gn-%d">%d</span></h2>'
                        '<div class="grid" id="cards-%d"></div></section>' % (i, html.escape(group), i, count, i))
    n_members = sum(len(w["members"]) for w in worlds)
    page = INDEX.replace("{{DATA}}", data).replace("{{GROUPS}}", "".join(sections)).replace("{{COUNTS}}", html.escape(
        "%d constructs · %d worlds · %d world members" % (len(singles), len(worlds), n_members)))
    (out / "index.html").write_text(page, encoding="utf-8")


def main(db, out, pages=True, jobs=4):
    out.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(out / "stills", ignore_errors=True)   # copied again below: none left from a removed entry
    singles, worlds, page_jobs = collect(db, out)
    keep = {str(dest) for _, dest in page_jobs}
    for page in sorted((out / "pages").rglob("construct.html"), reverse=True) if (out / "pages").is_dir() else []:
        if str(page.parent) not in keep:   # an entry no longer in the database: its page goes
            shutil.rmtree(page.parent, ignore_errors=True)
    failed = build_pages(page_jobs, jobs) if pages else {}
    if failed:
        for c in singles + [m for w in worlds for m in w["members"]] + worlds:
            if c.get("page") and str(out / Path(c["page"]).parent) in failed:
                c["page_error"] = failed[str(out / Path(c["page"]).parent)]
    write_index(out, singles, worlds, built=pages)
    sys.stdout.write("wrote %s: %d constructs, %d worlds%s\n" % (out / "index.html", len(singles), len(worlds),
                     ", %d pages failed to build" % len(failed) if failed else ""))
    return 0


INDEX = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Construct database</title>
<meta name="description" content="Every construct that passes Construct's checks, with its honest record.">
<style>
:root {
  color-scheme: dark;
  --c-bg: #07060a; --c-bg-2: #0c0b11; --c-bg-3: #13121a; --c-rule: #2b2735; --c-rule-soft: #1b1922;
  --c-ink: #eeeaf3; --c-ink-2: #ada6b9; --c-ink-3: #8a839b;
  --c-violet: #d16bd0; --c-violet-ink: #eaa9e9; --c-violet-dim: #5d2f63; --c-light: #e9dcf3;
  --p-verified: #d9f7ff; --p-supplied: #73ff9e; --p-traced: #709eff; --p-inferred: #ffb84d; --p-size-verified: #40e0ff;
  --f-display: 'Instrument Serif', 'Iowan Old Style', 'Palatino Linotype', Georgia, serif;
  --f-sans: 'IBM Plex Sans', system-ui, -apple-system, 'Segoe UI', sans-serif;
  --f-mono: 'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --fs-label: 0.75rem; --fs-micro: 0.6875rem; --track-label: 0.14em; --track-wide: 0.3em;
  --gutter: clamp(16px, 3.4vw, 48px); --hair: 1px solid var(--c-rule); --hair-soft: 1px solid var(--c-rule-soft);
  --radius: 2px; --ease: cubic-bezier(0.45, 0, 0.2, 1); --t-fast: 140ms; --t-med: 320ms;
}
* { box-sizing: border-box; }
html, body { margin: 0; background: var(--c-bg); color: var(--c-ink); font-family: var(--f-sans); }
body { background-image: linear-gradient(var(--c-rule-soft) 1px, transparent 1px), linear-gradient(90deg, var(--c-rule-soft) 1px, transparent 1px);
  background-size: 48px 48px; background-attachment: fixed; min-height: 100vh; }
a { color: var(--c-violet-ink); }
.wrap { max-width: 1440px; margin: 0 auto; padding: 0 var(--gutter); }
header.top { position: sticky; top: 0; z-index: 5; background: rgba(7, 6, 10, 0.92); backdrop-filter: blur(8px); border-bottom: var(--hair); }
header.top .wrap { display: flex; align-items: center; gap: 18px; height: 56px; }
.mark { font-family: var(--f-mono); font-size: var(--fs-label); letter-spacing: var(--track-wide); text-transform: uppercase; color: var(--c-ink); }
.mark b { color: var(--c-violet); font-weight: 500; }
.counts { margin-left: auto; font-family: var(--f-mono); font-size: var(--fs-micro); color: var(--c-ink-3); letter-spacing: var(--track-label); text-transform: uppercase; }
.hero { padding: 56px 0 28px; }
.eyebrow { font-family: var(--f-mono); font-size: var(--fs-label); letter-spacing: var(--track-wide); text-transform: uppercase; color: var(--c-violet-ink); }
h1 { font-family: var(--f-display); font-weight: 400; font-size: clamp(2.4rem, 1.5rem + 3.4vw, 4.6rem); line-height: 1.05; margin: 12px 0 14px; }
.lead { color: var(--c-ink-2); max-width: 66ch; font-size: 1.08rem; line-height: 1.6; margin: 0; }
.controls { position: sticky; top: 56px; z-index: 4; background: rgba(7, 6, 10, 0.92); backdrop-filter: blur(8px); border-bottom: var(--hair-soft); padding: 14px 0; }
.controls .wrap { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
input[type=search] { flex: 1 1 280px; background: var(--c-bg-2); border: var(--hair); color: var(--c-ink); padding: 10px 12px; font: inherit; border-radius: var(--radius); outline: none; }
input[type=search]:focus { border-color: var(--c-violet); }
select { background: var(--c-bg-2); border: var(--hair); color: var(--c-ink-2); padding: 9px 10px; font-family: var(--f-mono); font-size: var(--fs-micro); letter-spacing: 0.08em; text-transform: uppercase; border-radius: var(--radius); }
.seg { display: inline-flex; border: var(--hair); border-radius: var(--radius); overflow: hidden; }
.seg button { background: transparent; color: var(--c-ink-3); border: 0; padding: 9px 12px; font-family: var(--f-mono); font-size: var(--fs-micro); letter-spacing: var(--track-label); text-transform: uppercase; cursor: pointer; }
.seg button + button { border-left: var(--hair); }
.seg button[aria-pressed=true] { color: var(--c-ink); background: var(--c-violet-dim); }
h2 { font-family: var(--f-mono); font-weight: 400; font-size: var(--fs-label); letter-spacing: var(--track-wide); text-transform: uppercase; color: var(--c-ink-2); margin: 40px 0 16px; display: flex; gap: 12px; align-items: baseline; }
h2 span { color: var(--c-ink-3); }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 14px; }
.card { background: var(--c-bg-2); border: var(--hair); border-radius: var(--radius); overflow: hidden; display: flex; flex-direction: column; cursor: pointer;
  transition: border-color var(--t-fast) var(--ease), transform var(--t-fast) var(--ease); position: relative; }
.card:hover, .card:focus-visible { border-color: var(--c-violet); transform: translateY(-2px); outline: none; }
.card .img { aspect-ratio: 16 / 10; background: #000 center / cover no-repeat; position: relative; border-bottom: var(--hair-soft); }
.card .img.none { display: grid; place-items: center; color: var(--c-ink-3); font-family: var(--f-mono); font-size: var(--fs-micro); letter-spacing: var(--track-label); text-transform: uppercase;
  background: repeating-linear-gradient(135deg, var(--c-bg-2) 0 8px, var(--c-bg-3) 8px 16px); }
.badges { position: absolute; top: 8px; left: 8px; right: 8px; display: flex; gap: 6px; flex-wrap: wrap; }
.badge { font-family: var(--f-mono); font-size: 0.625rem; letter-spacing: 0.12em; text-transform: uppercase; padding: 3px 6px; border: 1px solid currentColor; background: rgba(7, 6, 10, 0.78); border-radius: var(--radius); }
.v-outstanding { color: var(--p-supplied); } .v-good { color: var(--p-size-verified); } .v-improve { color: var(--p-inferred); } .v-none { color: var(--c-ink-3); }
.s-progress { color: var(--p-inferred); } .s-curation { color: var(--c-ink-2); } .s-shared { color: var(--p-traced); } .s-featured { color: var(--c-violet-ink); } .s-nc { color: var(--c-ink-2); }
.card .body { padding: 12px 14px 14px; display: flex; flex-direction: column; gap: 6px; flex: 1; }
.card h3 { margin: 0; font-weight: 500; font-size: 1rem; line-height: 1.3; }
.meta { font-family: var(--f-mono); font-size: var(--fs-micro); color: var(--c-ink-3); letter-spacing: 0.04em; line-height: 1.55; }
.meta b { color: var(--c-ink-2); font-weight: 400; }
.meta .k { color: var(--c-ink-3); text-transform: uppercase; letter-spacing: var(--track-label); margin-right: 6px; }
details.world { background: var(--c-bg-2); border: var(--hair); border-radius: var(--radius); margin-bottom: 14px; }
details.world[open] { border-color: var(--c-violet-dim); }
details.world > summary { list-style: none; display: grid; grid-template-columns: 200px 1fr auto; gap: 18px; padding: 12px; cursor: pointer; align-items: center; }
details.world > summary::-webkit-details-marker { display: none; }
details.world > summary .img { aspect-ratio: 16 / 10; background: #000 center / cover no-repeat; border: var(--hair-soft); }
details.world > summary h3 { margin: 0 0 6px; font-family: var(--f-display); font-weight: 400; font-size: 1.6rem; }
.toggle { font-family: var(--f-mono); font-size: var(--fs-micro); letter-spacing: var(--track-label); text-transform: uppercase; color: var(--c-ink-2); border: var(--hair); padding: 8px 12px; border-radius: var(--radius); white-space: nowrap; }
details.world[open] .toggle { color: var(--c-ink); background: var(--c-violet-dim); }
.toggle::before { content: '+ '; } details.world[open] .toggle::before { content: '\2212  '; }
.world-body { padding: 4px 12px 16px; border-top: var(--hair-soft); }
.world-actions { display: flex; gap: 10px; margin: 12px 0 14px; flex-wrap: wrap; }
.btn { font-family: var(--f-mono); font-size: var(--fs-micro); letter-spacing: var(--track-label); text-transform: uppercase; color: var(--c-ink); background: transparent; border: 1px solid var(--c-violet); padding: 8px 12px; border-radius: var(--radius); cursor: pointer; text-decoration: none; }
.btn:hover { background: var(--c-violet-dim); }
.empty { color: var(--c-ink-3); font-family: var(--f-mono); font-size: var(--fs-label); padding: 24px 0; }
.viewer { position: fixed; inset: 0; z-index: 20; background: rgba(3, 2, 6, 0.94); display: none; grid-template-rows: auto 1fr; }
.viewer.on { display: grid; }
.viewer .bar { display: flex; gap: 14px; align-items: center; padding: 10px var(--gutter); border-bottom: var(--hair); }
.viewer .bar h3 { margin: 0; font-weight: 500; font-size: 1rem; }
.viewer .bar .meta { margin-left: 8px; }
.viewer .bar .sp { margin-left: auto; display: flex; gap: 10px; }
.viewer iframe { width: 100%; height: 100%; border: 0; background: #000; }
.viewer .missing { display: grid; place-items: center; color: var(--c-ink-3); font-family: var(--f-mono); }
footer { color: var(--c-ink-3); font-size: var(--fs-micro); font-family: var(--f-mono); padding: 48px 0; border-top: var(--hair-soft); margin-top: 48px; line-height: 1.7; }
@media (max-width: 720px) { details.world > summary { grid-template-columns: 1fr; } .counts { display: none; } }
</style>
</head>
<body>
<header class="top"><div class="wrap"><span class="mark">CONSTR<b>V</b>CT &nbsp;/&nbsp; database</span><span class="counts">{{COUNTS}}</span></div></header>
<div class="wrap hero">
  <div class="eyebrow">Mockup · every construct that passes the checks</div>
  <h1>The construct database</h1>
  <p class="lead">Single constructs stay single; worlds stay worlds, each a toggle that opens to its members. Every card
  carries its record (who made it, with which model, the critic's verdict, the licence, when and where it stands); open
  one to turn and examine the construct itself.</p>
</div>
<div class="controls"><div class="wrap">
  <input id="q" type="search" placeholder="Search titles, makers, models, places…" autocomplete="off">
  <div class="seg" role="group" aria-label="Show">
    <button data-kind="all" aria-pressed="true">All</button><button data-kind="construct" aria-pressed="false">Constructs</button><button data-kind="world" aria-pressed="false">Worlds</button>
  </div>
  <select id="verdict" aria-label="Verdict"></select>
  <select id="licence" aria-label="Licence"></select>
  <select id="category" aria-label="Category"></select>
  <select id="sort" aria-label="Sort"><option value="title">A to Z</option><option value="verdict">By verdict</option><option value="period">By period</option><option value="added">Featured first</option></select>
</div></div>
<main class="wrap">
  <section id="worlds-sec"><h2>Worlds <span id="wn"></span></h2><div id="worlds"></div></section>
  <div id="singles-sec">{{GROUPS}}</div>
  <footer>Constructs are CC BY 4.0 unless an entry says otherwise (the NetLogo runs are CC BY-NC-SA 3.0, not for training; Stortorget is CC BY-SA 4.0). Reference photographs keep their own licences. Generated by <code>scripts/database.py site</code>.</footer>
</main>
<div class="viewer" id="viewer" role="dialog" aria-modal="true" aria-label="Construct">
  <div class="bar"><h3 id="v-title"></h3><span class="meta" id="v-meta"></span><span class="sp"><a class="btn" id="v-open" target="_blank" rel="noopener">Open in a tab</a><button class="btn" id="v-close">Close · Esc</button></span></div>
  <div id="v-frame"></div>
</div>
<script id="data" type="application/json">{{DATA}}</script>
<script>
(function () {
  const D = JSON.parse(document.getElementById('data').textContent);
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  const VORDER = { outstanding: 0, good: 1, improve: 2 };
  const all = D.singles.concat(D.worlds.flatMap((w) => w.members.filter((m) => !m.shared)));
  function fill(sel, label, values) {
    sel.innerHTML = '<option value="">' + label + '</option>' + values.map((v) => '<option>' + esc(v) + '</option>').join('');
  }
  const uniq = (xs) => Array.from(new Set(xs.filter((x) => x))).sort();
  fill($('verdict'), 'Any verdict', uniq(all.concat(D.worlds).map((c) => c.verdict)).concat(['no verdict']));
  fill($('licence'), 'Any licence', uniq(all.concat(D.worlds).map((c) => c.licence)));
  fill($('category'), 'Any category', uniq(all.map((c) => c.category)));
  let kind = 'all';
  document.querySelectorAll('.seg button').forEach((b) => b.addEventListener('click', () => {
    kind = b.dataset.kind;
    document.querySelectorAll('.seg button').forEach((x) => x.setAttribute('aria-pressed', x === b ? 'true' : 'false'));
    render();
  }));
  ['q', 'verdict', 'licence', 'category', 'sort'].forEach((id) => $(id).addEventListener('input', render));
  function year(y) { return y == null ? '' : y < 0 ? (-y) + ' BC' : String(y); }
  function place(p) { return p ? (Math.abs(p[0]).toFixed(3) + (p[0] >= 0 ? ' N' : ' S') + ', ' + Math.abs(p[1]).toFixed(3) + (p[1] >= 0 ? ' E' : ' W')) : ''; }
  function badges(c) {
    const b = [];
    b.push('<span class="badge v-' + (c.verdict || 'none') + '">' + esc(c.verdict || 'no verdict') + '</span>');
    if (c.curation) b.push('<span class="badge s-curation" title="' + esc(c.curation.note || '') + '">curated ' + esc(c.curation.verdict) + '</span>');
    if (c.shared) b.push('<span class="badge s-shared">also single</span>');
    if (c.featured) b.push('<span class="badge s-featured">in the gallery</span>');
    if (c.training === false) b.push('<span class="badge s-nc">not for training</span>');
    return '<div class="badges">' + b.join('') + '</div>';
  }
  function meta(c) {
    const rows = [];
    const maker = [c.author, c.model].filter((x) => x).join(' · ');
    if (maker) rows.push('<span class="k">by</span><b>' + esc(maker) + '</b>');
    const made = [c.tier, c.rounds != null ? c.rounds + ' rounds' : ''].filter((x) => x).join(', ');
    if (made) rows.push('<span class="k">made</span>' + esc(made));
    if (c.licence) rows.push('<span class="k">licence</span>' + esc(c.licence));
    if (c.period) rows.push('<span class="k">period</span>' + esc(c.period));
    if (c.place) rows.push('<span class="k">place</span>' + esc(place(c.place)));
    if (c.placements > 1) rows.push('<span class="k">placed</span>' + c.placements + ' times');
    if (c.member_note) rows.push('<span class="k">note</span>' + esc(c.member_note));
    return rows.join('<br>');
  }
  function card(c) {
    const img = c.still ? '<div class="img" style="background-image:url(\'' + esc(c.still) + '\')">' : '<div class="img none">' + (c.page ? 'no still' : 'no scene yet');
    return '<article class="card" tabindex="0" data-key="' + esc(key(c)) + '">' + img + badges(c) + '</div>' +
      '<div class="body"><h3>' + esc(c.title) + '</h3><div class="meta">' + meta(c) + '</div></div></article>';
  }
  const index = {};
  function key(c) { return (c.world ? c.world + '/' : '') + c.kind + '/' + c.id; }
  all.concat(D.worlds).concat(D.worlds.flatMap((w) => w.members)).forEach((c) => { index[key(c)] = c; });
  function text(c) { return [c.title, c.author, c.model, c.period, c.category, c.licence, c.verdict, c.id, place(c.place)].join(' ').toLowerCase(); }
  function keep(c) {
    const q = $('q').value.trim().toLowerCase();
    if (q && !q.split(/\s+/).every((t) => text(c).includes(t))) return false;
    const v = $('verdict').value;
    if (v && (v === 'no verdict' ? c.verdict : c.verdict !== v)) return false;
    if ($('licence').value && c.licence !== $('licence').value) return false;
    if ($('category').value && c.category !== $('category').value) return false;
    return true;
  }
  function sorted(xs) {
    const s = $('sort').value;
    const by = {
      title: (a, b) => a.title.localeCompare(b.title),
      verdict: (a, b) => (VORDER[a.verdict] ?? 9) - (VORDER[b.verdict] ?? 9) || a.title.localeCompare(b.title),
      period: (a, b) => (a.from ?? 99999) - (b.from ?? 99999) || a.title.localeCompare(b.title),
      added: (a, b) => (b.featured - a.featured) || a.title.localeCompare(b.title),
    }[s];
    return xs.slice().sort(by);
  }
  const openWorlds = new Set();
  function render() {
    const singles = kind === 'world' ? [] : D.singles.filter(keep);
    D.groups.forEach((group, i) => {
      const total = D.singles.filter((c) => c.group === group).length;
      const matches = sorted(singles.filter((c) => c.group === group));
      $('cards-' + i).innerHTML = matches.map(card).join('') || '<div class="empty">No construct matches.</div>';
      $('gn-' + i).textContent = matches.length + ' of ' + total;
    });
    $('singles-sec').style.display = kind === 'world' ? 'none' : '';
    const q = $('q').value.trim();
    const worlds = kind === 'construct' ? [] : sorted(D.worlds).map((w) => {
      const members = sorted(w.members.filter(keep));
      return { w: w, members: members, hit: keep(w) || members.length > 0 };
    }).filter((x) => x.hit);
    $('worlds').innerHTML = worlds.map((x) => {
      const w = x.w;
      const img = w.still ? '<div class="img" style="background-image:url(\'' + esc(w.still) + '\')"></div>' : '<div class="img"></div>';
      const open = openWorlds.has(w.id) || (q && x.members.length) ? ' open' : '';
      return '<details class="world" data-world="' + esc(w.id) + '"' + open + '><summary>' + img +
        '<div><h3>' + esc(w.title) + '</h3><div class="meta">' + meta(w) + '<br><span class="k">members</span>' + w.members.length +
        ' · <span class="v-' + (w.verdict || 'none') + '">' + esc(w.verdict || 'no world verdict') + '</span></div></div>' +
        '<span class="toggle">' + w.members.length + ' members</span></summary><div class="world-body">' +
        (w.summary ? '<p class="meta">' + esc(w.summary) + '</p>' : '') +
        '<div class="world-actions"><button class="btn" data-open="' + esc(key(w)) + '">Examine the whole world</button></div>' +
        '<div class="grid">' + (x.members.map(card).join('') || '<div class="empty">No member matches.</div>') + '</div></div></details>';
    }).join('') || '<div class="empty">No world matches.</div>';
    $('wn').textContent = worlds.length + ' of ' + D.worlds.length;
    $('worlds-sec').style.display = kind === 'construct' ? 'none' : '';
    document.querySelectorAll('details.world').forEach((d) => d.addEventListener('toggle', () => {
      if (d.open) openWorlds.add(d.dataset.world); else openWorlds.delete(d.dataset.world);
    }));
  }
  function show(c) {
    $('v-title').textContent = c.title;
    $('v-meta').innerHTML = [c.author && c.model ? esc(c.author + ' · ' + c.model) : esc(c.author || c.model || ''), esc(c.verdict || ''), esc(c.licence || '')].filter((x) => x).join(' &nbsp;/&nbsp; ');
    const f = $('v-frame');
    if (c.page && D.built && !c.page_error) {
      f.innerHTML = '<iframe src="' + esc(c.page) + '" title="' + esc(c.title) + '" allow="fullscreen"></iframe>';
      $('v-open').href = c.page; $('v-open').style.display = '';
    } else {
      f.innerHTML = '<div class="missing">' + (c.page_error ? 'The page did not build: ' + esc(c.page_error) : c.page ? 'Pages were not built (site --no-pages).' : 'No scene yet: this member has not been started.') + '</div>';
      $('v-open').style.display = 'none';
    }
    f.style.height = '100%'; f.style.display = 'grid';
    $('viewer').classList.add('on');
    $('v-close').focus();
  }
  function hide() { $('viewer').classList.remove('on'); $('v-frame').innerHTML = ''; }
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-open]');
    if (b) { show(index[b.dataset.open]); return; }
    const c = e.target.closest('.card');
    if (c) show(index[c.dataset.key]);
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') hide();
    if (e.key === 'Enter' && document.activeElement.classList.contains('card')) show(index[document.activeElement.dataset.key]);
  });
  $('v-close').addEventListener('click', hide);
  render();
})();
</script>
</body>
</html>
"""
