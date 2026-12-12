"""Footprints: place a world's constructs on surveyed building outlines (docs/HISTORICAL.md).

The agent fetches the data (a cadastre's footprints, a city's LOD2 model) and hands Construct the file; Construct
stays offline. Each matched placement gets:

- its position from the footprint's centre (the construct's own plan centre set on it), `verified` with the data
  as its source and the data's stated accuracy as its band;
- its orientation from the footprint's long axis (the facing along that axis is kept from the placement's yaw, or
  is the nearer of the two), with a band from the accuracy over the footprint's length;
- a check of the construct's own plan against the footprint: within the band, its footprint is verified too; outside
  it, the report says by how much, and nothing is claimed.

Input: a GeoJSON FeatureCollection of Polygon or MultiPolygon features (longitude/latitude, or projected metres such
as UTM), or a CityJSON file (its objects' ground surfaces, or the outline of all their vertices). Local frame: x east,
z south, y up, from the world's origin.
"""

import json
import math
from pathlib import Path

A_WGS84 = 6378137.0
E2_WGS84 = 6.69437999014e-3


class FootprintError(ValueError):
    """Data that cannot be read, or placements that cannot be matched."""


# ---------------------------------------------------------------------------- reading the data

def _rings_geojson(geom):
    t = (geom or {}).get("type")
    if t == "Polygon":
        return [geom["coordinates"][0]]
    if t == "MultiPolygon":
        return [poly[0] for poly in geom["coordinates"]]
    raise FootprintError("a footprint is a Polygon or MultiPolygon, not %r" % t)


def read(path, key=None):
    """{name: {"outline": [(x, y), ...], "height": h or None, "projected": bool}} from GeoJSON or CityJSON."""
    try:
        doc = json.loads(Path(path).read_text())
    except (OSError, ValueError) as exc:
        raise FootprintError("cannot read %s: %s" % (path, exc))
    out = {}
    if doc.get("type") == "CityJSON":
        tr = doc.get("transform") or {"scale": [1, 1, 1], "translate": [0, 0, 0]}
        sc, tl = tr["scale"], tr["translate"]
        verts = [[v[k] * sc[k] + tl[k] for k in range(3)] for v in doc.get("vertices", [])]
        objs = doc.get("CityObjects", {})

        def gather(oid, seen):
            if oid in seen or oid not in objs:
                return [], []
            seen.add(oid)
            o = objs[oid]
            ground, every = [], []
            for g in o.get("geometry", []):
                sem = g.get("semantics") or {}
                surfaces = sem.get("surfaces", [])
                values = sem.get("values")
                bounds = g.get("boundaries", [])
                shells = bounds if g.get("type") == "Solid" else [bounds] if g.get("type") in ("MultiSurface", "CompositeSurface") else []
                for si, shell in enumerate(shells):
                    for fi, face in enumerate(shell):
                        ring = [verts[i] for i in face[0]]
                        every.extend(ring)
                        v = None
                        try:
                            v = values[si][fi] if g.get("type") == "Solid" else values[fi]
                        except (TypeError, IndexError):
                            pass
                        if v is not None and v < len(surfaces) and surfaces[v].get("type") == "GroundSurface":
                            ground.extend(ring)
            for ch in o.get("children", []):
                g2, e2 = gather(ch, seen)
                ground += g2
                every += e2
            return ground, every
        for oid, o in objs.items():
            if o.get("parents"):
                continue
            ground, every = gather(oid, set())
            if not every:
                continue
            pts = ground or every
            name = str((o.get("attributes") or {}).get(key, oid)) if key else oid
            zs = [p[2] for p in every]
            out[name] = {"outline": _hull([(p[0], p[1]) for p in pts]), "height": max(zs) - min(zs),
                         "base": min(zs), "projected": True, "ground": bool(ground)}
        return out
    if doc.get("type") != "FeatureCollection":
        raise FootprintError("expected a GeoJSON FeatureCollection or a CityJSON file")
    for i, f in enumerate(doc.get("features", [])):
        name = (f.get("properties") or {}).get(key) if key else f.get("id", (f.get("properties") or {}).get("id", i))
        if name is None:
            continue
        rings = _rings_geojson(f.get("geometry"))
        pts = [(float(c[0]), float(c[1])) for r in rings for c in r]
        projected = any(abs(x) > 180 or abs(y) > 90 for x, y in pts)
        h = (f.get("properties") or {}).get("height")
        out[str(name)] = {"outline": _hull(pts) if len(rings) > 1 else _open(pts), "height": h if isinstance(h, (int, float)) else None,
                          "projected": projected}
    return out


def _open(pts):
    return pts[:-1] if len(pts) > 1 and pts[0] == pts[-1] else pts


def _hull(pts):
    pts = sorted({(float(p[0]), float(p[1])) for p in pts})   # [x, z] lists (from JSON) as well as tuples
    if len(pts) <= 2:
        return pts
    cross = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


# ---------------------------------------------------------------------------- geometry

def to_local(outline, origin, projected):
    """Data coordinates to the world's local metres: (x east, z south). origin: (lon, lat) or projected (x, y)."""
    if projected:
        return [(x - origin[0], -(y - origin[1])) for x, y in outline]
    lon0, lat0 = origin
    phi = math.radians(lat0)
    s = math.sin(phi)
    m = A_WGS84 * (1 - E2_WGS84) / (1 - E2_WGS84 * s * s) ** 1.5    # metres per radian north
    n = A_WGS84 / math.sqrt(1 - E2_WGS84 * s * s)                   # metres per radian east, at the equator of the parallel
    return [(math.radians(x - lon0) * n * math.cos(phi), -math.radians(y - lat0) * m) for x, y in outline]


def centroid(poly):
    a = cx = cz = 0.0
    for (x0, z0), (x1, z1) in zip(poly, poly[1:] + poly[:1]):
        c = x0 * z1 - x1 * z0
        a += c
        cx += (x0 + x1) * c
        cz += (z0 + z1) * c
    if abs(a) < 1e-12:
        return (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)), 0.0
    return (cx / (3 * a), cz / (3 * a)), abs(a) / 2


def min_rect(poly, centre=False):
    """The smallest rectangle around a polygon: (length, width, angle of the long side in degrees, from +x towards
    +z), by rotating calipers on its hull; with `centre`, also the rectangle's centre (x, z)."""
    hull = _hull(poly)
    best = None
    for (x0, z0), (x1, z1) in zip(hull, hull[1:] + hull[:1]):
        ang = math.atan2(z1 - z0, x1 - x0)
        c, s = math.cos(ang), math.sin(ang)
        us = [x * c + z * s for x, z in hull]
        vs = [-x * s + z * c for x, z in hull]
        w, h = max(us) - min(us), max(vs) - min(vs)
        if best is None or w * h < best[0]:
            mu, mv = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
            best = (w * h, w, h, ang, (mu * c - mv * s, mu * s + mv * c))
    if best is None:
        raise FootprintError("a footprint needs at least three corners")
    _, w, h, ang, mid = best
    if h > w:
        w, h, ang = h, w, ang + math.pi / 2
    deg = math.degrees(ang) % 180.0
    return (w, h, deg, mid) if centre else (w, h, deg)


def _yaw_dir(yaw):
    """Where a construct's +x axis points in the world after a yaw (degrees about +y): an angle from +x towards +z."""
    from . import scene as scene_mod
    v = scene_mod._mul(scene_mod._rot([0.0, yaw, 0.0]), (1.0, 0.0, 0.0))
    return math.degrees(math.atan2(v[2], v[0]))


def _diff(a, b):
    return (a - b + 180.0) % 360.0 - 180.0


# ---------------------------------------------------------------------------- placing

def _construct_plan(p, base_dir, resolver):
    """The construct's own plan: its xz box (centre, length along x, depth along z) and height."""
    from . import scene as scene_mod, world as world_mod
    path = (resolver or world_mod.default_resolver)(p["construct"], base_dir)
    src = world_mod._read_scene(path)
    g = world_mod.compile_world(src, Path(path).parent, resolver) if world_mod.is_world(src) else scene_mod.compile_scene(src)
    b = g["bounds"]
    # its plan: the lines of its mass (what stands on the footprint; towers and roofs may overhang), else of all of it,
    # seen from above, and the smallest rectangle around them
    L, S, P = g["lines"], g["styles"], g["parts"]
    mass = {i for i, q in enumerate(P) if q.get("role") == "mass"}
    keep = lambda i: not mass or (S[int(L[i + 6])][6] in mass)
    pts = [(L[i + k], L[i + k + 2]) for i in range(0, len(L), 9) if keep(i) for k in (0, 3)]
    length, width, axis, mid = min_rect(pts, centre=True)
    return {"centre": mid, "length": length, "width": width, "axis": axis,
            "height": b["max"][1] - b["min"][1], "base": b["min"][1]}


def ground_sampler(doc, base_dir, terrain, resolver=None):
    """The height of a terrain placement's surface at (x, z) in the world, from its triangles (finding 40: buildings
    on a measured slope floated over it or sank into it). Returns a function (x, z) -> y or None outside."""
    from . import world as world_mod
    if terrain not in {p.get("id") for p in doc.get("placements", [])}:
        raise FootprintError("no placement %r to stand on (the terrain's placement id)" % terrain)
    only = dict(doc, placements=[p for p in doc["placements"] if p.get("id") == terrain])
    only.pop("animation", None)
    g = world_mod.compile_world(only, str(base_dir), solid=True, resolver=resolver) if resolver else \
        world_mod.compile_world(only, str(base_dir), solid=True)
    F, tris = g["fills"], []
    for i in range(0, len(F) - 14, 15):
        tris.append(((F[i], F[i + 1], F[i + 2]), (F[i + 5], F[i + 6], F[i + 7]), (F[i + 10], F[i + 11], F[i + 12])))
    if not tris:
        raise FootprintError("placement %r has no surface to stand on" % terrain)

    def at(x, z):
        best = None
        for a, b, c in tris:
            d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(d) < 1e-12:
                continue
            u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
            v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
            w = 1 - u - v
            if min(u, v, w) < -1e-9:
                continue
            y = u * a[1] + v * b[1] + w * c[1]
            best = y if best is None else max(best, y)   # the top surface, not a skirt below it
        return best
    return at


def place(doc, base_dir, data, matches, source, band, certainty="verified", origin=None, yaw_offset=0.0,
          resolver=None, ground=None):
    """Place the matched placements on their footprints. Returns (the new world, a report)."""
    import copy
    doc = copy.deepcopy(doc)
    by_id = {p["id"]: p for p in doc["placements"]}
    missing = [k for k in matches if k not in by_id]
    if missing:
        raise FootprintError("no placement %s in the world" % ", ".join(map(repr, missing)))
    absent = [v for v in matches.values() if v not in data]
    if absent:
        near = sorted(data)[:12]
        raise FootprintError("no footprint %s in the data (it has %s%s)" % (
            ", ".join(map(repr, absent)), ", ".join(near), ", ..." if len(data) > 12 else ""))
    projected = {data[v]["projected"] for v in matches.values()}
    if len(projected) > 1:
        raise FootprintError("the matched footprints mix longitude/latitude and projected metres")
    projected = projected.pop()
    rep = {"placed": [], "notes": [], "source": source, "band_m": band}
    if origin is None:
        if not projected and doc.get("origin"):
            origin = (doc["origin"]["lon"], doc["origin"]["lat"])
        else:
            first = data[next(iter(matches.values()))]["outline"]
            origin = tuple(sum(p[k] for p in first) / len(first) for k in (0, 1))
            if not projected:
                doc["origin"] = {"lat": round(origin[1], 7), "lon": round(origin[0], 7)}
                rep["notes"].append("the world had no origin: set to the first footprint's centre (%.7f, %.7f)"
                                    % (origin[1], origin[0]))
            else:
                rep["notes"].append("projected data: the world's origin is the first footprint's centre, data "
                                    "coordinates (%.3f, %.3f); pass --origin to set it" % origin)
    rep["origin"] = list(origin)
    height_at = ground_sampler(doc, base_dir, ground, resolver) if ground else None
    for pid, fname in matches.items():
        p = by_id[pid]
        if "on" in p or "sky" in p:
            raise FootprintError("placement %r stands on another or in the sky: a footprint places what stands on the "
                                 "ground" % pid)
        f = data[fname]
        poly = to_local(f["outline"], origin, projected)
        _, area = centroid(poly)
        length, width, axis, (cx, cz) = min_rect(poly, centre=True)
        plan = _construct_plan(p, base_dir, resolver)
        own_dir = plan["axis"]      # the construct's long axis in its own frame, before its yaw
        cur = p.get("yaw", 0.0) - yaw_offset
        cands = []
        for flip in (0.0, 180.0):
            target = axis + flip
            # find the yaw that turns own_dir onto target: _yaw_dir is linear in yaw with slope ±1
            slope = _diff(_yaw_dir(1.0), _yaw_dir(0.0))
            yaw = (target - own_dir - _yaw_dir(0.0)) / (1.0 if slope > 0 else -1.0)
            yaw = (yaw + 180.0) % 360.0 - 180.0
            cands.append(yaw)
        yaw = min(cands, key=lambda y: abs(_diff(y, cur)))
        yaw = round(yaw + yaw_offset, 3)
        from . import scene as scene_mod
        r = scene_mod._rot([0.0, yaw, 0.0])
        c = scene_mod._mul(r, (plan["centre"][0], 0.0, plan["centre"][1]))
        at = [round(cx - c[0], 4), (p.get("at") or [0, 0, 0])[1], round(cz - c[2], 4)]
        own_len, own_wid = plan["length"], plan["width"]
        d_len, d_wid = own_len - length, own_wid - width
        fits = abs(d_len) <= band * 2 and abs(d_wid) <= band * 2      # two edges, each within the band
        band_deg = round(math.degrees(math.atan2(2 * band, max(length, 1e-6))), 2)
        square = width > 0 and length / width < 1.1
        pv = dict(p.get("provenance") or {})
        if "tier" not in pv:
            pv["tier"] = "fabric"
            rep["notes"].append("%s: tier set to fabric (the default); a landmark says so" % pid)
        pv["position"] = {"certainty": certainty, "source": source, "band_m": band,
                          "note": "the centre of footprint %s" % fname}
        # a near-square footprint fixes no axis: the facing is inferred, and an inferred axis cites no dataset (check
        # would call that an under-claim)
        pv["orientation"] = {"certainty": certainty if not square else "inferred",
                             **({"source": source} if not square else {}),
                             "band_deg": band_deg if not square else 45.0,
                             "note": ("the footprint's long axis; the facing along it from the earlier yaw" if not square
                                      else "a near-square footprint fixes no axis: the facing is the earlier yaw's")}
        if square:
            yaw = round(p.get("yaw", 0.0), 3)
            at = [round(cx - scene_mod._mul(scene_mod._rot([0.0, yaw, 0.0]), (plan["centre"][0], 0.0, plan["centre"][1]))[0], 4),
                  at[1], round(cz - scene_mod._mul(scene_mod._rot([0.0, yaw, 0.0]), (plan["centre"][0], 0.0, plan["centre"][1]))[2], 4)]
        if fits:
            pv["footprint"] = {"certainty": certainty, "source": source, "band_m": band,
                               "note": "the construct's plan matches footprint %s within the band" % fname}
        else:
            pv.pop("footprint", None)
        if height_at is not None:   # it stands on the terrain: the lowest point of the surface under its footprint
            hs = [h for h in (height_at(x, z) for x, z in list(poly) + [(cx, cz)]) if h is not None]
            if hs:
                at[1] = round(min(hs), 4)
                p["ground"] = {"on": ground, "height_m": at[1],
                               "note": "the lowest point of %s's surface under footprint %s" % (ground, fname)}
            else:
                rep["notes"].append("%s: footprint %s lies outside %s's surface; left at its height" % (pid, fname, ground))
        p["at"], p["yaw"], p["provenance"] = at, yaw, pv
        row = {"placement": pid, "footprint": fname, "at": at, "yaw": yaw, "area_m2": round(area, 2),
               "footprint_m": [round(length, 3), round(width, 3)], "construct_m": [round(own_len, 3), round(own_wid, 3)],
               "misfit_m": [round(d_len, 3), round(d_wid, 3)], "fits": fits}
        if f.get("height") is not None:
            row["height_data_m"] = round(f["height"], 3)
            row["height_construct_m"] = round(plan["height"], 3)
        rep["placed"].append(row)
    return doc, rep


def add_source(doc, sid, title, ref=None, rights="permitted", licence=None):
    srcs = doc.setdefault("sources", [])
    if any(s["id"] == sid for s in srcs):
        return
    s = {"id": sid, "kind": "dataset", "title": title, "rights": rights}
    if ref:
        s["ref"] = ref
    if licence:
        s["licence"] = licence
    srcs.append(s)


def place_file(world_path, data_path, matches, key=None, source=None, band=None, certainty="verified", origin=None,
               yaw_offset=0.0, source_title=None, source_ref=None, rights="permitted", licence=None, resolver=None,
               ground=None):
    from . import world as world_mod
    # the world file as written, never world.load's view of it: that adds the run's round history (rounds.with_history),
    # which would then be baked into the world written back
    doc = json.loads(Path(world_path).read_text(encoding="utf-8"))
    if not matches:
        raise FootprintError("say which footprint each placement stands on: --match placement=feature")
    if source_title:
        add_source(doc, source, source_title, source_ref, rights, licence)
    if not any(s.get("id") == source for s in doc.get("sources", [])):
        raise FootprintError("the world has no source %r: add it, or pass --source-title (and --source-ref, --licence)" % source)
    data = read(data_path, key)
    doc, rep = place(doc, str(Path(world_path).parent), data, matches, source, band, certainty,
                     tuple(origin) if origin else None, yaw_offset, resolver, ground)
    errs = world_mod.validate(doc)
    if errs:
        raise FootprintError("the placed world does not validate:\n" + "\n".join(errs))
    return doc, rep


def format_report(rep):
    out = ["footprints: %d placed from %s (band %g m)" % (len(rep["placed"]), rep["source"], rep["band_m"])]
    for r in rep["placed"]:
        line = "  %s on %s: at (%.2f, %.2f), yaw %.1f; footprint %.2f x %.2f m, construct %.2f x %.2f m" % (
            r["placement"], r["footprint"], r["at"][0], r["at"][2], r["yaw"], r["footprint_m"][0], r["footprint_m"][1],
            r["construct_m"][0], r["construct_m"][1])
        line += " (fits)" if r["fits"] else " (misfit %+.2f / %+.2f m: its footprint is not claimed)" % tuple(r["misfit_m"])
        if "height_data_m" in r:
            line += "; height %.2f m in the data, %.2f m built" % (r["height_data_m"], r["height_construct_m"])
        out.append(line)
    out += ["  note: " + n for n in rep["notes"]]
    return out
