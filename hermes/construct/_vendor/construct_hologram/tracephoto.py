"""The pixel tracer: a photo on a clean background read into a `construct-trace`, deterministically.

    construct trace-photo dossier/photos/front.jpg --out traces/body.json [--points 120] [--threshold 235]
                          [--flood 8 --neutral 20] [--max-side 1200] [--mask mask.png]

The object is told from its background by its alpha (a cut-out product image), by a threshold (a plain white
background: any channel darker than it is the object), or by a flood from the border that steps only between
neighbours closer than `--flood` per channel and, with `--neutral`, only into near-grey pixels (a grey gradient
behind a coloured object). Holes are filled, the largest piece is kept, its boundary followed (Moore neighbours)
and resampled to `--points` points, denser where the edge turns. The trace records the photo it was read from
(`photo`: its file and sha256) and how (`tracer`: this tool, its version and every parameter), so `check
--verify-traces` can read it again and say when the outline was changed by hand. A photo on a busy background
needs a model's trace instead (references/tracing.md).

Standard library only: PNG is decoded here (zlib); JPEG, GIF and WebP through the headless browser the review
already drives (a canvas's pixels). Ported from a tracer that read four guitars' bodies (numpy and Pillow there).
"""

import base64
import hashlib
import json
import math
import struct
import zlib
from collections import deque
from pathlib import Path

from . import png as png_mod

TOOL, VERSION = "trace-photo", 1
DEFAULTS = {"points": 120, "threshold": 235, "flood": None, "neutral": None, "max_side": 1200}


class TraceError(Exception):
    pass


# ---------------------------------------------------------------------------- pixels

def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def decode_png(data):
    """(width, height, RGBA bytes) of a non-interlaced PNG (grey, RGB, palette, with or without alpha; 8 or 16 bits,
    and 1, 2 or 4 bits for grey and palette); None for one this reader does not take (the browser reads those)."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos, idat, plte, trns, head = 8, [], None, None, None
    while pos + 8 <= len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            plte = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
        pos += 12 + n
    if not head:
        return None
    w, h, depth, ctype, _, _, interlace = head
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if interlace or channels is None or depth not in (1, 2, 4, 8, 16) or (depth < 8 and ctype not in (0, 3)):
        return None
    try:
        raw = zlib.decompress(b"".join(idat))
    except zlib.error:
        return None
    bpp = max(1, channels * depth // 8)
    stride = (w * channels * depth + 7) // 8
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        f = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        if f == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif f == 3:
            for x in range(stride):
                line[x] = (line[x] + ((line[x - bpp] if x >= bpp else 0) + prev[x]) // 2) & 255
        elif f == 4:
            for x in range(stride):
                line[x] = (line[x] + _paeth(line[x - bpp] if x >= bpp else 0, prev[x], prev[x - bpp] if x >= bpp else 0)) & 255
        rows.append(line)
        prev = line
    out = bytearray(w * h * 4)
    scale = 255 // ((1 << depth) - 1) if depth < 8 else 1
    for y, line in enumerate(rows):
        for x in range(w):
            if depth == 16:
                vals = [line[(x * channels + c) * 2] for c in range(channels)]
            elif depth == 8:
                vals = list(line[x * channels:(x + 1) * channels])
            else:
                bit = x * depth
                v = (line[bit // 8] >> (8 - depth - bit % 8)) & ((1 << depth) - 1)
                vals = [v if ctype == 3 else v * scale]
            if ctype == 0:
                r = g = b = vals[0]
                a = 0 if trns and len(trns) >= 2 and depth <= 8 and vals[0] == (trns[1] * (scale if depth < 8 else 1)) else 255
            elif ctype == 2:
                r, g, b = vals
                a = 255
            elif ctype == 3:
                k = vals[0]
                r, g, b = plte[3 * k:3 * k + 3] if plte and 3 * k + 3 <= len(plte) else (0, 0, 0)
                a = trns[k] if trns and k < len(trns) else 255
            elif ctype == 4:
                r = g = b = vals[0]
                a = vals[1]
            else:
                r, g, b, a = vals
            o = 4 * (y * w + x)
            out[o:o + 4] = bytes((r, g, b, a))
    return w, h, bytes(out)


def shrink(w, h, rgba, k):
    """The image scaled by k <= 1, each pixel the average of the source pixels it covers (deterministic)."""
    if k >= 1.0:
        return w, h, rgba
    nw, nh = max(1, int(w * k)), max(1, int(h * k))
    out = bytearray(nw * nh * 4)
    for ny in range(nh):
        y0, y1 = ny * h // nh, max(ny * h // nh + 1, (ny + 1) * h // nh)
        for nx in range(nw):
            x0, x1 = nx * w // nw, max(nx * w // nw + 1, (nx + 1) * w // nw)
            acc, n = [0, 0, 0, 0], 0
            for y in range(y0, y1):
                base = 4 * (y * w)
                for x in range(x0, x1):
                    o = base + 4 * x
                    acc[0] += rgba[o]
                    acc[1] += rgba[o + 1]
                    acc[2] += rgba[o + 2]
                    acc[3] += rgba[o + 3]
                    n += 1
            o = 4 * (ny * nw + nx)
            out[o:o + 4] = bytes(round(v / n) for v in acc)
    return nw, nh, bytes(out)


def _browser_pixels(path, max_side):
    """(width, height, scaled width, scaled height, RGBA) of an image the browser can read, drawn at most max_side
    pixels a side."""
    from . import render
    import tempfile
    if not render.find_browser():
        raise TraceError("%s is not a PNG this reader takes: reading it needs a Chromium-family browser (Chrome, "
                         "Chromium, Edge or Brave; HOLOGRAM_CHROME points to one), and none was found" % path)
    with tempfile.TemporaryDirectory(prefix="construct-trace-") as tmp:
        page = Path(tmp) / "pixels.html"
        page.write_text("<!doctype html><title>pixels</title><body data-ready=1></body>", encoding="utf-8")
        b = render.Browser(320, 240, 1.0)
        try:
            b.open(page.as_uri())
            got = b.evaluate(
                "(async () => { const im = new Image(); im.src = %s; await im.decode();"
                " const w = im.naturalWidth, h = im.naturalHeight, k = Math.min(1, %d / Math.max(w, h));"
                " const c = document.createElement('canvas'); c.width = Math.max(1, Math.floor(w * k));"
                " c.height = Math.max(1, Math.floor(h * k)); const g = c.getContext('2d');"
                " g.imageSmoothingQuality = 'high'; g.drawImage(im, 0, 0, c.width, c.height);"
                " const d = g.getImageData(0, 0, c.width, c.height).data; let s = '';"
                " for (let i = 0; i < d.length; i += 32768) s += String.fromCharCode.apply(null, d.subarray(i, i + 32768));"
                " return [w, h, c.width, c.height, btoa(s)]; })()" % (json.dumps(Path(path).resolve().as_uri()), max_side),
                timeout=120)
        finally:
            b.close()
    if not isinstance(got, list) or len(got) != 5:
        raise TraceError("the browser could not read %s as an image" % path)
    return got[0], got[1], got[2], got[3], base64.b64decode(got[4])


def pixels(path, max_side):
    """(width, height, scaled width, scaled height, RGBA, decoder) of a photo, scaled to at most max_side a side."""
    data = Path(path).read_bytes()
    got = decode_png(data)
    if got:
        w, h, rgba = got
        k = min(1.0, max_side / max(w, h))
        sw, sh, small = shrink(w, h, rgba, k)
        return w, h, sw, sh, small, "png"
    w, h, sw, sh, rgba = _browser_pixels(path, max_side)
    return w, h, sw, sh, rgba, "browser"


# ---------------------------------------------------------------------------- the mask

def _border(w, h):
    for x in range(w):
        yield x
        yield (h - 1) * w + x
    for y in range(h):
        yield y * w
        yield y * w + w - 1


def _flood_background(w, h, rgba, tol, neutral):
    bg = bytearray(w * h)
    q = deque()
    for i in _border(w, h):
        if not bg[i]:
            bg[i] = 1
            q.append(i)
    while q:
        i = q.popleft()
        o = 4 * i
        r, g, b = rgba[o], rgba[o + 1], rgba[o + 2]
        x, y = i % w, i // w
        for j in ((i + 1) if x + 1 < w else -1, (i - 1) if x > 0 else -1, (i + w) if y + 1 < h else -1,
                  (i - w) if y > 0 else -1):
            if j < 0 or bg[j]:
                continue
            p = 4 * j
            r2, g2, b2 = rgba[p], rgba[p + 1], rgba[p + 2]
            if abs(r2 - r) < tol and abs(g2 - g) < tol and abs(b2 - b) < tol and \
                    (neutral is None or max(r2, g2, b2) - min(r2, g2, b2) < neutral):
                bg[j] = 1
                q.append(j)
    return bg


def mask(w, h, rgba, threshold=235, flood=None, neutral=None):
    """(mask as bytes of 0/1, how it was told): the object's largest piece with its holes filled."""
    alpha = rgba[3::4]
    if min(alpha) < 128:   # a cut-out product image: its transparency is the outline
        m, how = bytearray(1 if a >= 128 else 0 for a in alpha), "alpha"
    elif flood:
        bg = _flood_background(w, h, rgba, flood, neutral)
        m, how = bytearray(1 - v for v in bg), "flood"
    else:
        m = bytearray(w * h)
        for i in range(w * h):
            o = 4 * i
            if rgba[o] < threshold or rgba[o + 1] < threshold or rgba[o + 2] < threshold:
                m[i] = 1
        how = "threshold"
    # fill holes: the background is what the border reaches through pixels that are not the object
    outside = bytearray(w * h)
    q = deque()
    for i in _border(w, h):
        if not m[i] and not outside[i]:
            outside[i] = 1
            q.append(i)
    while q:
        i = q.popleft()
        x, y = i % w, i // w
        for j in ((i + 1) if x + 1 < w else -1, (i - 1) if x > 0 else -1, (i + w) if y + 1 < h else -1,
                  (i - w) if y > 0 else -1):
            if j >= 0 and not m[j] and not outside[j]:
                outside[j] = 1
                q.append(j)
    solid = bytearray(1 - v for v in outside)
    # the largest 8-connected piece
    seen, best = bytearray(w * h), []
    for start in range(w * h):
        if not solid[start] or seen[start]:
            continue
        comp, q = [], deque([start])
        seen[start] = 1
        while q:
            i = q.popleft()
            comp.append(i)
            x, y = i % w, i // w
            for dy in (-1, 0, 1):
                ny = y + dy
                if ny < 0 or ny >= h:
                    continue
                for dx in (-1, 0, 1):
                    nx = x + dx
                    if 0 <= nx < w:
                        j = ny * w + nx
                        if solid[j] and not seen[j]:
                            seen[j] = 1
                            q.append(j)
        if len(comp) > len(best):
            best = comp
    out = bytearray(w * h)
    for i in best:
        out[i] = 1
    return bytes(out), how


def boundary(w, h, m):
    """Moore-neighbour tracing, clockwise, from the top-left object pixel: [(x, y)]."""
    start = next((i for i in range(w * h) if m[i]), None)
    if start is None:
        raise TraceError("no object found: the whole photo reads as background (try a higher --threshold, or --flood)")
    nb = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]   # (dy, dx)
    cur = (start // w, start % w)
    first, path, back = cur, [cur], 6
    for _ in range(8 * w * h):
        for k in range(8):
            d = (back + 1 + k) % 8
            p = (cur[0] + nb[d][0], cur[1] + nb[d][1])
            if 0 <= p[0] < h and 0 <= p[1] < w and m[p[0] * w + p[1]]:
                back, cur = (d + 4) % 8, p
                break
        if cur == first:
            break
        path.append(cur)
    return [(x, y) for y, x in path]


def resample(pts, n):
    """n points along the closed path, weighted towards turns (arc length plus turning, smoothed over neighbours so
    pixel stairs are not corners)."""
    m = len(pts)
    if m < 3:
        raise TraceError("the object is too small to trace (%d boundary pixels)" % m)
    seg = [math.dist(pts[i], pts[(i + 1) % m]) for i in range(m)]
    ang = []
    for i in range(m):
        ax, ay = pts[(i + 1) % m][0] - pts[i][0], pts[(i + 1) % m][1] - pts[i][1]
        bx, by = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
        ang.append(abs(math.atan2(ax * by - ay * bx, ax * bx + ay * by)))
    k = 8
    smooth = [sum(ang[(i + j) % m] for j in range(-k, k + 1)) / (2 * k + 1) for i in range(m)]
    mean = sum(seg) / m
    wgt = [seg[i] + 6.0 * smooth[i] * mean for i in range(m)]
    cum = [0.0]
    for v in wgt:
        cum.append(cum[-1] + v)
    out, i = [], 0
    for s in range(n):
        t = cum[-1] * s / n
        while i + 1 < m and cum[i + 1] <= t:
            i += 1
        out.append([int(round(pts[i][0])), int(round(pts[i][1]))])
    return out


# ---------------------------------------------------------------------------- the trace

def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def trace(photo, points=None, threshold=None, flood=None, neutral=None, max_side=None, mask_out=None,
          reference=None, photo_name=None):
    """The construct-trace document for a photo, and a line saying what was found."""
    p = dict(DEFAULTS)
    p.update({k: v for k, v in (("points", points), ("threshold", threshold), ("flood", flood),
                                 ("neutral", neutral), ("max_side", max_side)) if v is not None})
    if not 12 <= p["points"] <= 400:
        raise TraceError("--points: 12 to 400")
    w, h, sw, sh, rgba, decoder = pixels(photo, p["max_side"])
    m, how = mask(sw, sh, rgba, p["threshold"], p["flood"], p["neutral"])
    if mask_out:
        Path(mask_out).write_bytes(png_mod.encode_rows(sw, sh, bytes(255 * v for v in m for _ in range(3))))
    kx, ky = w / sw, h / sh
    outline = [[int(round(x * kx)), int(round(y * ky))] for x, y in resample(boundary(sw, sh, m), p["points"])]
    ref = dict(reference or {})
    ref.setdefault("id", "ref-photo")
    ref.setdefault("title", "photo, traced by its pixels")
    doc = {"format": "construct-trace", "version": 1, "reference": ref, "image": {"width": w, "height": h},
           "outline": outline, "features": {},
           "photo": {"file": photo_name or str(photo), "sha256": sha256_file(photo)},
           "tracer": {"tool": TOOL, "version": VERSION, "points": p["points"], "threshold": p["threshold"],
                      "flood": p["flood"], "neutral": p["neutral"], "max_side": p["max_side"], "mask": how,
                      "decoder": decoder}}
    xs = [i % sw for i in range(sw * sh) if m[i]]
    ys = [i // sw for i in range(sw * sh) if m[i]]
    said = "%d points; the object %dx%d px of %dx%d (told by %s)" % (
        p["points"], round((max(xs) - min(xs) + 1) * kx), round((max(ys) - min(ys) + 1) * ky), w, h, how)
    return doc, said


def retrace(doc, photo):
    """The outline trace-photo gives this photo again with the trace's recorded parameters."""
    t = doc.get("tracer") or {}
    again, _ = trace(photo, points=t.get("points"), threshold=t.get("threshold"), flood=t.get("flood"),
                     neutral=t.get("neutral"), max_side=t.get("max_side"))
    return again["outline"]


def _seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def outline_gap(a, b):
    """The largest distance, in pixels, from a point of either closed outline to the other outline."""
    def one(pts, poly):
        n = len(poly)
        return max(min(_seg_dist(p, poly[i], poly[(i + 1) % n]) for i in range(n)) for p in pts)
    return max(one(a, b), one(b, a))


def main(args, out):
    photo = Path(args.photo)
    if not photo.is_file():
        out.write("trace-photo: no such photo %s\n" % photo)
        return 1
    # the photo as the project names it: its path relative to the trace's folder's project, when it is inside
    name = str(photo)
    try:
        here = Path(args.out).resolve().parent
        for root in (here, here.parent, here.parent.parent):
            if photo.resolve().is_relative_to(root):
                name = photo.resolve().relative_to(root).as_posix()
                break
    except (OSError, ValueError):
        pass
    try:
        doc, said = trace(photo, args.points, args.threshold, args.flood, args.neutral, args.max_side, args.mask,
                          reference={"id": args.id, "title": args.title, **({"view": args.view} if args.view else {})},
                          photo_name=name)
    except TraceError as exc:
        out.write("trace-photo: %s\n" % exc)
        return 1
    target = Path(args.out)
    if target.exists() and not args.force:
        out.write("trace-photo: %s exists (--force replaces it)\n" % target)
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    out.write("%s: %s\n" % (target, said))
    if args.mask:
        out.write("mask: %s (white is the object: check it by eye)\n" % args.mask)
    return 0
