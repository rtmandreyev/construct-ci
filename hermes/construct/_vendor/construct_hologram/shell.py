"""Shell closure: whether the outside sees into a construct through a gap in its shell (1.4).

A slit between two walls that should meet shows the inside (the Frauenkirche's corner stair towers, 4 Dec 2026: full-
height slots with the galleries behind them, which no check and no critic saw). This module finds such gaps from the
geometry alone, with no names: in every period, the construct's filled surfaces (glass included: a pane closes its
window) are set into a voxel lattice, and air is looked at from about two hundred directions all around (every 5
degrees at eye level and from 25 degrees up, every 10 degrees from 20 degrees below, every 15 degrees from 55 degrees
up, and straight down; nothing is seen from under the ground). Air that at most SEEN of them see is inner air; inner
air joined to a core no direction sees (an inside: a nave, a cabin, a body) is enclosed; a direction that sees
enclosed air looks through a gap in the shell (and so do 36 more, every 10 degrees from 10 degrees below, which only
look). Where its rays enter the enclosed air, cells that touch are one leak (a few rays alone join the leak beside
them), reported with where it is (height, plan position), from which yaws it shows (the viewer's yaw: 0 the front, 90
the right side, as the page's camera), its size and the parts on each side of it: both measured on the triangles at
its mouth, the narrowest place across the ray on the way in.

A recess (a niche, a notch, a porch) is seen into all along and has no hidden core, so it is not a leak. An opening is
declared, never guessed: a part with "opening" (door, window, arcade, vent, hatch) frames one, so does a part that
moves on a joint (an opened lid), and a facade's own openings are declared by its shape. What such parts frame is
their boxes and the box round those that touch (two jambs under a head, the curbs of a hatch). The rays that passed
through it into the inside look through the declared opening and are listed apart, as declared; the rays that did not
are a leak of their own, even right beside a declared opening (a slit at the corner of a declared lattice, an open
storey above it: the Kyoto machiya fault test of 6 Dec 2026), unless a part at the leak's own mouth is declared (a
door beside its jamb). The lattice's cell sets the size limit, and it is reported: a ray needs free cells between the
cells a gap's two sides mark, so the check finds gaps from SMALLEST cells across (about the construct's longest side
/ CELLS each); a narrower gap may close.

Standard library only: the lattice is held as Python integers, one bit a cell, a whole slab of cells one integer, so a
direction's sweep is a few hundred integer operations. The result is cached by the scene's hash.
"""
import hashlib
import json
import math
import os
import re
import tempfile
import time
from pathlib import Path

from . import scene as scene_mod

CELLS = 320          # lattice cells along the construct's longest side
MARGIN = 4           # cells of open air around the construct (the bottom margin is the ground)
CORE = 2             # an inside has hidden air this many cells clear of everything else
SEEN = 12            # air seen by at most this many directions is inner air
RINGS = ((0, 5), (25, 5), (-20, 10), (55, 15))   # (pitch of the viewer, yaw step), degrees; and straight down: the
                                                 # directions that say what air is inner
LOOK = ((-10, 10),)  # viewers who only look for gaps (inner air is what RINGS say): from just below the eaves, a slot
                     # between two roofs (Hydrogen's pagoda, 6 Dec 2026)
EYE, EYE_SHARE = 1.0, 0.3   # a level or rising ray that finds a gap enters at this height over the construct's foot or
                            # higher (metres; a share of its height for a small object): nobody looks from under a car
VERSION = 4          # of the method: a cached result from another version is not read (3: declared openings frame
                     # only the rays through them; sizes measured at the mouth; 4: terrain bodies, courts, open
                     # shapes' mouths, eye height over the ground, seam gaps need both members)
SMALLEST = 2.5       # cells: the narrowest gap the check finds (measured: a slit seen square-on from 2 cells, a slot
                     # between two sloped roofs from 2.3; test_shell keeps it)
MAX_SITES = 40       # leaks reported at most a period (the rest counted)
MOUTH_MIN = 4        # cells: the narrowest mouth that frames rays (across it, in its plane)
MOUTH_CROSS = 0.34   # a ray crosses an open shape's mouth (and is framed by it) when it is this steep to its plane
COURT, COURT_M = 8, 2.0   # air over a gap's mouth open to the sky this wide (cells, and metres) reads as a court
GROUP = 3            # cells: entry cells this near (in blocks of this many, touching) are one leak
FRAGMENT = 40        # entry cells: a leak with fewer joins a bigger one of its kind within a metre
ENTRY_CAP = 6000     # entry cells read at most per direction (a wide-open shell has many)
_EPS = 1.2345e-4


def directions(rings=RINGS):
    """[(yaw, pitch, ray direction)]: the viewer stands toward (sin yaw cos pitch, sin pitch, cos yaw cos pitch), as
    the page's camera; the ray travels the other way."""
    out = []
    for pitch, step in rings:
        for yaw in range(0, 360, step):
            a, e = math.radians(yaw), math.radians(pitch)
            out.append((yaw, pitch, (-math.sin(a) * math.cos(e), -math.sin(e), -math.cos(a) * math.cos(e))))
    out.append((0, 90, (0.0, -1.0, 0.0)))
    return out


# ---------------------------------------------------------------------------- the lattice

class _Lattice:
    """Cells (i along x, j along z, k along y); a column (i, j) is one integer, bit k a cell holding a surface."""

    def __init__(self, tris, lo, hi, h):
        self.h, self.lo, self.hi = h, lo, hi
        self.o = [lo[a] - MARGIN * h for a in range(3)]
        self.ni = int(math.ceil((hi[0] - lo[0]) / h)) + 2 * MARGIN
        self.nj = int(math.ceil((hi[2] - lo[2]) / h)) + 2 * MARGIN
        nk = int(math.ceil((hi[1] - lo[1]) / h)) + 2 * MARGIN
        self.W = (nk + 7) // 8 * 8   # a column's bits, whole bytes; above the margin is open air too
        self.occ = [0] * (self.ni * self.nj)
        for t in tris:
            self._mark(t)

    def fill(self, tris):
        """A closed piece's inside, solid: cells whose centres the parity of vertical rays puts inside it (a thick
        wall is not a hollow whose sealed air could pass for an inside)."""
        h, o = self.h, self.o
        hits = {}
        for t in tris:
            c = [((p[0] - o[0]) / h, (p[2] - o[2]) / h, (p[1] - o[1]) / h) for p in t]   # across x, z; along y
            (a0, b0, _), (a1, b1, _), (a2, b2, _) = c
            if abs((a1 - a0) * (b2 - b0) - (a2 - a0) * (b1 - b0)) < 1e-12:
                continue
            blo, bhi = min(b0, b1, b2), max(b0, b1, b2)
            for bb in range(int(math.floor(blo - 0.5 - _EPS)) + 1, int(math.floor(bhi - 0.5 - _EPS)) + 1):
                bc = bb + 0.5 + _EPS
                xs = []
                for (pa, pb, pd), (qa, qb, qd) in ((c[0], c[1]), (c[1], c[2]), (c[2], c[0])):
                    if (pb <= bc) != (qb <= bc):
                        s = (bc - pb) / (qb - pb)
                        xs.append((pa + s * (qa - pa), pd + s * (qd - pd)))
                if len(xs) != 2:
                    continue
                (ea, ed), (fa, fd) = sorted(xs)
                for aa in range(int(math.floor(ea - 0.5 - _EPS)) + 1, int(math.floor(fa - 0.5 - _EPS)) + 1):
                    ac = aa + 0.5 + _EPS
                    hits.setdefault((aa, bb), []).append(ed + (fd - ed) * (ac - ea) / (fa - ea) if fa > ea else ed)
        for (i, j), ds in hits.items():
            if len(ds) % 2 or not (0 <= i < self.ni and 0 <= j < self.nj):
                continue
            ds.sort()
            m = 0
            for z0, z1 in zip(ds[0::2], ds[1::2]):
                k0, k1 = max(int(math.ceil(z0 - 0.5)), 0), min(int(math.floor(z1 - 0.5)), self.W - 1)
                if k1 >= k0:
                    m |= ((1 << (k1 - k0 + 1)) - 1) << k0
            self.occ[i * self.nj + j] |= m

    def declared(self, boxes, pad=1, courts=(), mouths=(), own=()):
        """What declared openings frame, as slab sets (i-slabs, j-slabs) for `framing`: each box and the box round
        each set of boxes that touch, `pad` cells round; a court's boxes carried up to the sky (rays from above only);
        an open shape's mouths [(box, axis of its normal)] (rays that cross the mouth, not along it)."""
        self.frames = {}
        if boxes:
            self.frames["base"] = self._slabs(_hulls(boxes, self.h), pad)
        if courts:
            top = self.hi[1] + MARGIN * self.h
            self.frames["court"] = self._slabs([(lo, [hi[0], top, hi[2]]) for lo, hi in _hulls(courts, self.h)], pad)
        for ax in (0, 1, 2):   # a mouth frames the rays through it: one too small to look through (a handrail's
            # end, a stem) frames nothing, and none is padded
            mine = [([v - self.h * (b == ax) for b, v in enumerate(lo)], [v + self.h * (b == ax) for b, v in enumerate(hi)])
                    for (lo, hi), a in mouths if a == ax and
                    min(hi[b] - lo[b] for b in range(3) if b != ax) >= MOUTH_MIN * self.h]   # a cell thick each
            # way across the mouth: a steep ray steps two cells a slab
            if mine:
                self.frames["mouth%d" % ax] = self._slabs(mine, 0)
        self.frames = {k: v for k, v in self.frames.items() if v is not None}
        self.own = self._slabs(own, 1) if own and any(k.startswith("mouth") for k in self.frames) else None
        self._combos = {}

    def framing(self, r, mouths=False):
        """The slab sets of what declared openings frame for a ray going `r` (with `mouths`: what open shapes' mouths
        frame), or None."""
        keys = tuple(k for k in sorted(self.frames) if (not mouths and (k == "base" or (k == "court" and r[1] < -0.05)))
                     or (mouths and k.startswith("mouth") and abs(r[int(k[-1])]) >= MOUTH_CROSS))
        if not keys:
            return None
        if keys not in self._combos:
            sets = [self.frames[k] for k in keys]
            self._combos[keys] = tuple([_or(*(x[lay][n] for x in sets)) for n in range(len(sets[0][lay]))]
                                       for lay in (0, 1))
        return self._combos[keys]

    def _slabs(self, boxes, pad):
        h, o, W, WB, ni, nj = self.h, self.o, self.W, self.W // 8, self.ni, self.nj
        cols = {}

        def span(a, top):
            return (max(0, int(math.floor((lo[a] - o[a]) / h)) - pad),
                    min(top - 1, int(math.floor((hi[a] - o[a]) / h)) + pad))
        for lo, hi in boxes:
            (i0, i1), (j0, j1), (k0, k1) = span(0, ni), span(2, nj), span(1, W)
            if i1 < i0 or j1 < j0 or k1 < k0:
                continue
            m = ((1 << (k1 - k0 + 1)) - 1) << k0
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    cols[i * nj + j] = cols.get(i * nj + j, 0) | m
        if not cols:
            return None
        zero = bytes(WB)
        Di = [int.from_bytes(b"".join(cols[i * nj + j].to_bytes(WB, "little") if i * nj + j in cols else zero
                                      for j in range(nj)), "little") for i in range(ni)]
        return (Di, _transpose(Di, nj, W))

    def open_sky(self, p, side):
        """Whether the air over p is open to the sky across `side` x `side` columns (a court, or a roof missing)."""
        i, j, k = self.cell(p)

        def clear(ii, jj):
            return 0 <= ii < self.ni and 0 <= jj < self.nj and not self.occ[ii * self.nj + jj] >> (k + 1)
        step = max(1, side // 4)
        for oi in range(-side + 1, 1, step):   # any such square of open columns with p in it (p by a wall too)
            for oj in range(-side + 1, 1, step):
                if all(clear(i + oi + a, j + oj + b) for a in range(side) for b in range(side)):
                    return True
        return False

    def cell(self, p):
        return (int((p[0] - self.o[0]) / self.h), int((p[2] - self.o[2]) / self.h), int((p[1] - self.o[1]) / self.h))

    def centre(self, i, j, k):
        h = self.h
        return (self.o[0] + (i + 0.5) * h, self.o[1] + (k + 0.5) * h, self.o[2] + (j + 0.5) * h)

    def _set(self, i, j, k):
        if 0 <= i < self.ni and 0 <= j < self.nj and 0 <= k < self.W:
            self.occ[i * self.nj + j] |= 1 << k

    def _mark(self, t):
        """Every cell a ray along x, y or z through the cell centres crosses the triangle in, and its corners' cells
        (a triangle smaller than a cell)."""
        h, o = self.h, self.o
        c = [((p[0] - o[0]) / h, (p[1] - o[1]) / h, (p[2] - o[2]) / h) for p in t]
        for x, y, z in c:
            self._set(int(math.floor(x)), int(math.floor(z)), int(math.floor(y)))
        for ax in (0, 1, 2):
            if ax == 0:
                pts = [(q[2], q[1], q[0]) for q in c]   # across: z (j), y (k); along: x (i)
            elif ax == 1:
                pts = [(q[0], q[2], q[1]) for q in c]   # across: x (i), z (j); along: y (k)
            else:
                pts = [(q[0], q[1], q[2]) for q in c]   # across: x (i), y (k); along: z (j)
            (a0, b0, _), (a1, b1, _), (a2, b2, _) = pts
            if abs((a1 - a0) * (b2 - b0) - (a2 - a0) * (b1 - b0)) < 1e-12:
                continue
            blo, bhi = min(b0, b1, b2), max(b0, b1, b2)
            for bb in range(int(math.floor(blo - 0.5 - _EPS)) + 1, int(math.floor(bhi - 0.5 - _EPS)) + 1):
                bc = bb + 0.5 + _EPS
                xs = []
                for (pa, pb, pd), (qa, qb, qd) in ((pts[0], pts[1]), (pts[1], pts[2]), (pts[2], pts[0])):
                    if (pb <= bc) != (qb <= bc):
                        s = (bc - pb) / (qb - pb)
                        xs.append((pa + s * (qa - pa), pd + s * (qd - pd)))
                if len(xs) != 2:
                    continue
                (ea, ed), (fa, fd) = sorted(xs)
                for aa in range(int(math.floor(ea - 0.5 - _EPS)) + 1, int(math.floor(fa - 0.5 - _EPS)) + 1):
                    ac = aa + 0.5 + _EPS
                    d = int(math.floor(ed + (fd - ed) * (ac - ea) / (fa - ea) if fa > ea else ed))
                    if ax == 0:
                        self._set(d, aa, bb)
                    elif ax == 1:
                        self._set(aa, bb, d)
                    else:
                        self._set(aa, d, bb)

    def slabs(self):
        """Free cells as i-slabs (bit k + W * j) and j-slabs (bit k + W * i). The bottom margin is ground."""
        W, WB, ni, nj = self.W, self.W // 8, self.ni, self.nj
        full, ground = (1 << W) - 1, (1 << MARGIN) - 1
        self.free = [full & ~c & ~ground for c in self.occ]
        colb = [f.to_bytes(WB, "little") for f in self.free]
        Fi = [int.from_bytes(b"".join(colb[i * nj:(i + 1) * nj]), "little") for i in range(ni)]
        Fj = [int.from_bytes(b"".join(colb[i * nj + j] for i in range(ni)), "little") for j in range(nj)]
        return Fi, Fj

    def low(self, n_other):
        """Cells of a slab below eye height (EYE metres over the ground, or EYE_SHARE of the height over it if less;
        the ground is the construct's foot unless it stands on y 0 with foundations under it): no level or rising ray
        starts there."""
        base = getattr(self, "ground", self.lo[1])
        lift = min(EYE, EYE_SHARE * (self.hi[1] - base))
        k = int(math.ceil((base + lift - self.o[1]) / self.h))
        if k <= MARGIN:
            return 0
        col = (1 << min(k, self.W)) - 1
        return int.from_bytes(col.to_bytes(self.W // 8, "little") * n_other, "little")

    def open_air(self, n_other):
        """Cells of a slab always in the open: its first and last MARGIN columns and the air above the construct."""
        W = self.W
        full = (1 << W) - 1
        kt = min(W, int(math.ceil((self.hi[1] - self.o[1]) / self.h)) + 1)
        above = int.from_bytes((full & ~((1 << kt) - 1)).to_bytes(W // 8, "little") * n_other, "little")
        side = 0
        col = full & ~((1 << MARGIN) - 1)
        for j in list(range(MARGIN)) + list(range(n_other - MARGIN, n_other)):
            side |= col << (j * W)
        return above | side


def _or(*xs):
    out = 0
    for x in xs:
        out |= x
    return out


def _hulls(boxes, tol):
    """The boxes, and the box round each set of them that touch (within `tol`): what declared parts frame together."""
    boxes = [([float(v) for v in lo], [float(v) for v in hi]) for lo, hi in boxes]
    n = len(boxes)
    up = list(range(n))

    def root(a):
        while up[a] != a:
            up[a] = up[up[a]]
            a = up[a]
        return a
    order = sorted(range(n), key=lambda a: boxes[a][0][0])
    for x, a in enumerate(order):   # sweep along x: only boxes that overlap in x can touch
        for b in order[x + 1:]:
            if boxes[b][0][0] > boxes[a][1][0] + tol:
                break
            if all(boxes[a][0][k] - tol <= boxes[b][1][k] and boxes[b][0][k] - tol <= boxes[a][1][k] for k in (1, 2)):
                up[root(a)] = root(b)
    groups = {}
    for a in range(n):
        groups.setdefault(root(a), []).append(boxes[a])
    out = list(boxes)
    for g in groups.values():
        if len(g) > 1:
            out.append(([min(b[0][k] for b in g) for k in range(3)], [max(b[1][k] for b in g) for k in range(3)]))
    return out


def _transpose(slabs, n_to, W):
    """j-slabs (slab j, chunk i) <-> i-slabs (slab i, chunk j), whole columns at a time."""
    WB = W // 8
    bs = [s.to_bytes(n_to * WB, "little") for s in slabs]
    return [int.from_bytes(b"".join(x[i * WB:(i + 1) * WB] for x in bs), "little") for i in range(n_to)]


def _sh(x, n):
    return x << n if n >= 0 else x >> -n


def _sweep(F, order, dj, dk, W, air, low=0):
    """(slab, cells the outside sees along the ray, the shift from the previous slab) slab by slab: a ray moves dj
    columns and dk cells a slab. Stepping across, it must find free every cell of the box between where it was and
    where it is (in both slabs), so it never slips between two cells that touch at a corner."""
    if low:   # level and rising rays come from eye height or above, never from the ground under a body
        air &= ~low
    V = F[order[0]] & ~low
    yield order[0], V, 0
    for s in range(1, len(order)):
        idx, prev = order[s], order[s - 1]
        oj = round(s * dj) - round((s - 1) * dj)
        ok = round(s * dk) - round((s - 1) * dk)
        shift = oj * W + ok
        A, B = F[idx], F[prev]
        G = A & B
        sg = 1 if ok >= 0 else -1
        for a in ((0, 1) if oj else (0,)):
            for b in range(abs(ok) + 1):
                off = a * oj * W + b * sg
                if off:
                    G &= _sh(A, off) & _sh(B, off)
        V = (_sh(V, shift) & G) | (air & A)
        yield idx, V, shift


def _add(C, V):
    """A 4-bit counter of bit planes, saturating into C[4]."""
    carry = V
    for p in range(4):
        x = C[p]
        C[p] = x ^ carry
        carry = x & carry
    C[4] |= carry


def _at_least(C, K):
    """Cells whose count is at least K (K < 16)."""
    ge, eq = 0, -1
    for p in (3, 2, 1, 0):
        if (K >> p) & 1:
            eq &= C[p]
        else:
            ge |= eq & C[p]
            eq &= ~C[p]
    return ge | eq | C[4]


def _erode(S, W):
    """Cells whose six neighbours are in the set too."""
    n = len(S)
    return [S[i] & (S[i - 1] if i else 0) & (S[i + 1] if i + 1 < n else 0) & (S[i] << 1) & (S[i] >> 1) &
            (S[i] << W) & (S[i] >> W) for i in range(n)]


def _bits(x):
    """Set bit positions of an integer, fast for wide ones."""
    s = bin(x)[:1:-1]
    return [m.start() for m in re.finditer("1", s)]


def _seal(lat, rings, timing):
    """(free i-slabs, free j-slabs, enclosed i-slabs, enclosed j-slabs, directions): pass one."""
    t0 = time.time()
    Fi, Fj = lat.slabs()
    W, ni, nj = lat.W, lat.ni, lat.nj
    Ai, Aj = lat.open_air(nj), lat.open_air(ni)
    Li, Lj = lat.low(nj), lat.low(ni)
    dirs = directions(rings)
    counted = len(dirs)
    dirs += [d for d in directions(LOOK) if d[1] != 90]
    Ci = [[0] * 5 for _ in range(ni)]
    Cj = [[0] * 5 for _ in range(nj)]
    plans = []
    for n_dir, (yaw, pitch, r) in enumerate(dirs):
        if abs(r[0]) < 1e-9 and abs(r[2]) < 1e-9:   # straight down: above each column's highest surface
            full = (1 << W) - 1
            for i in range(ni):
                acc = 0
                for j in range(nj):
                    acc |= (full & ~((1 << (full & ~lat.free[i * nj + j]).bit_length()) - 1)) << (j * W)
                _add(Ci[i], acc)
            plans.append(None)
            continue
        if abs(r[0]) >= abs(r[2]):
            order = list(range(ni)) if r[0] > 0 else list(range(ni - 1, -1, -1))
            p = ("i", order, r[2] / abs(r[0]), r[1] / abs(r[0]))
        else:
            order = list(range(nj)) if r[2] > 0 else list(range(nj - 1, -1, -1))
            p = ("j", order, r[0] / abs(r[2]), r[1] / abs(r[2]))
        plans.append(p)
        if n_dir >= counted:
            continue
        F, A, C = (Fi, Ai, Ci) if p[0] == "i" else (Fj, Aj, Cj)
        for idx, V, _ in _sweep(F, p[1], p[2], p[3], W, A):   # every ray: what air is open is not a viewpoint
            _add(C[idx], V)
    timing["seen"] = time.time() - t0
    t0 = time.time()
    planes = [_transpose([Cj[j][p] for j in range(nj)], ni, W) for p in range(5)]
    for i in range(ni):   # add the j-slab counts into the i-slabs
        c, carry = Ci[i], 0
        for p in range(4):
            x, y = c[p], planes[p][i]
            c[p] = x ^ y ^ carry
            carry = (x & y) | (carry & (x ^ y))
        c[4] |= carry | planes[4][i]
    full = (1 << (nj * W)) - 1
    inner, hidden = [], []
    for i in range(ni):
        C = Ci[i]
        seen = C[0] | C[1] | C[2] | C[3] | C[4]
        inner.append(Fi[i] & ~_at_least(C, SEEN + 1) & full & ~Ai)
        hidden.append(Fi[i] & ~seen & full & ~Ai)
    # an inside: inner air joined to hidden air CORE cells clear of everything else
    core = hidden
    for _ in range(CORE):
        core = _erode(core, W)
    # grown through inner air a cell clear of every surface (a seam narrower than that does not join a pocket outside
    # to the inside: the rays could not see through it either), then one cell more, to the surfaces
    thick = _erode(inner, W)
    R = core
    while True:
        changed = False
        for i in list(range(ni)) + list(range(ni - 1, -1, -1)):
            x = R[i]
            y = (x | (x << 1) | (x >> 1) | (x << W) | (x >> W) | (R[i - 1] if i else 0) |
                 (R[i + 1] if i + 1 < ni else 0)) & thick[i]
            if y != x:
                R[i] = y
                changed = True
        if not changed:
            break
    R = [(R[i] | (R[i] << 1) | (R[i] >> 1) | (R[i] << W) | (R[i] >> W) | (R[i - 1] if i else 0) |
          (R[i + 1] if i + 1 < ni else 0)) & inner[i] for i in range(ni)]
    Rj = _transpose(R, nj, W)
    lat.inner = inner   # air few directions see: a gap's mouth is where a ray coming in reaches it
    timing["enclosed"] = time.time() - t0
    return Fi, Fj, Ai, Aj, Li, Lj, R, Rj, dirs, plans


def _scan(lat, rings, timing):
    """Pass two: for each direction, the cells where its rays first enter enclosed air."""
    Fi, Fj, Ai, Aj, Li, Lj, Ri, Rj, dirs, plans = _seal(lat, rings, timing)
    t0 = time.time()
    W = lat.W
    found = []
    if not any(Ri):
        timing["entries"] = time.time() - t0
        return found, Ri
    for (yaw, pitch, r), p in zip(dirs, plans):
        if p is None:
            continue
        lay, order, dj, dk = p
        F, A, R, L = (Fi, Ai, Ri, Li) if lay == "i" else (Fj, Aj, Rj, Lj)
        dec = lat.framing(r) if hasattr(lat, "frames") else None
        D = None if dec is None else dec[0] if lay == "i" else dec[1]
        dm = lat.framing(r, True) if hasattr(lat, "frames") else None
        M = None if dm is None else dm[0] if lay == "i" else dm[1]
        Pin = getattr(lat, "own", None)   # the open shapes' own boxes: a mouth frames only what comes in inside them
        Pin = None if Pin is None else Pin[0] if lay == "i" else Pin[1]
        through = 0   # rays that have crossed an open shape's mouth
        L = L if r[1] >= -1e-9 else 0
        cells, been = [], 0   # been: rays that have entered enclosed air before (only the first entry counts)
        framed = 0   # rays that have passed through what a declared opening frames
        for idx, V, shift in _sweep(F, order, dj, dk, W, A, L):
            before = _sh(been, shift)
            inside = V & R[idx]
            entry = inside & ~before
            been = before | inside
            if D is not None:
                framed = (_sh(framed, shift) & V) | (V & D[idx])
            if M is not None:
                through = (_sh(through, shift) & V) | (V & M[idx])
            if entry:
                mine = (entry & through & Pin[idx]) if M is not None and Pin is not None else 0
                for b in _bits(entry):
                    c, k = divmod(b, W)
                    f = ((framed | mine) >> b) & 1
                    cells.append((idx, c, k, f) if lay == "i" else (c, idx, k, f))
                    if len(cells) >= ENTRY_CAP:
                        break
            if len(cells) >= ENTRY_CAP:
                break
        if cells:
            found.append((yaw, pitch, r, cells, p))
    timing["entries"] = time.time() - t0
    return found, Ri


# ---------------------------------------------------------------------------- triangles and parts

def _tri_dist2(p, t):
    """Squared distance from p to triangle t."""
    q = _tri_closest(p, t)
    return sum((p[i] - q[i]) ** 2 for i in range(3))


def _tri_closest(p, t):
    """The point of triangle t nearest p."""
    a, b, c = t
    ab = [b[i] - a[i] for i in range(3)]
    ac = [c[i] - a[i] for i in range(3)]
    ap = [p[i] - a[i] for i in range(3)]
    d1, d2 = sum(ab[i] * ap[i] for i in range(3)), sum(ac[i] * ap[i] for i in range(3))
    if d1 <= 0 and d2 <= 0:
        q = a
    else:
        bp = [p[i] - b[i] for i in range(3)]
        d3, d4 = sum(ab[i] * bp[i] for i in range(3)), sum(ac[i] * bp[i] for i in range(3))
        cp = [p[i] - c[i] for i in range(3)]
        d5, d6 = sum(ab[i] * cp[i] for i in range(3)), sum(ac[i] * cp[i] for i in range(3))
        vc, vb, va = d1 * d4 - d3 * d2, d5 * d2 - d1 * d6, d3 * d6 - d5 * d4
        if d3 >= 0 and d4 <= d3:
            q = b
        elif d6 >= 0 and d5 <= d6:
            q = c
        elif vc <= 0 and d1 >= 0 and d3 <= 0:
            v = d1 / (d1 - d3)
            q = [a[i] + v * ab[i] for i in range(3)]
        elif vb <= 0 and d2 >= 0 and d6 <= 0:
            w = d2 / (d2 - d6)
            q = [a[i] + w * ac[i] for i in range(3)]
        elif va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
            w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
            q = [b[i] + w * (c[i] - b[i]) for i in range(3)]
        else:
            den = 1.0 / (va + vb + vc)
            v, w = vb * den, vc * den
            q = [a[i] + ab[i] * v + ac[i] * w for i in range(3)]
    return q


class _Parts:
    """Which part's surface is nearest a point: buckets of triangles."""

    def __init__(self, tris, owner, ids, cell):
        self.tris, self.owner, self.ids, self.s = tris, owner, ids, max(cell, 1e-6)
        self.b = {}
        for n, t in enumerate(tris):
            lo = [int(math.floor(min(p[a] for p in t) / self.s)) for a in range(3)]
            hi = [int(math.floor(max(p[a] for p in t) / self.s)) for a in range(3)]
            if (hi[0] - lo[0] + 1) * (hi[1] - lo[1] + 1) * (hi[2] - lo[2] + 1) > 4096:
                self.b.setdefault("big", []).append(n)
                continue
            for x in range(lo[0], hi[0] + 1):
                for y in range(lo[1], hi[1] + 1):
                    for z in range(lo[2], hi[2] + 1):
                        self.b.setdefault((x, y, z), []).append(n)

    def nearest(self, p, reach=2):
        key = [int(math.floor(p[a] / self.s)) for a in range(3)]
        cand = set(self.b.get("big", []))
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                for dz in range(-reach, reach + 1):
                    cand.update(self.b.get((key[0] + dx, key[1] + dy, key[2] + dz), ()))
        best, who = None, None
        for n in cand:
            d = _tri_dist2(p, self.tris[n])
            if best is None or d < best:
                best, who = d, self.ids[self.owner[n]]
        return who

    def closest(self, p, reach=2):
        """The nearest point of any surface near p, or None."""
        key = [int(math.floor(p[a] / self.s)) for a in range(3)]
        cand = set(self.b.get("big", []))
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                for dz in range(-reach, reach + 1):
                    cand.update(self.b.get((key[0] + dx, key[1] + dy, key[2] + dz), ()))
        best, at = None, None
        for n in cand:
            q = _tri_closest(p, self.tris[n])
            d = sum((p[i] - q[i]) ** 2 for i in range(3))
            if best is None or d < best:
                best, at = d, q
        return at

    def hit(self, p, d, t0, t1):
        """The nearest t in [t0, t1] where the ray p + t d crosses a triangle near p + t1 d, or None."""
        q = [p[a] + d[a] * 0.5 * (t0 + t1) for a in range(3)]
        key = [int(math.floor(q[a] / self.s)) for a in range(3)]
        cand = set(self.b.get("big", []))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    cand.update(self.b.get((key[0] + dx, key[1] + dy, key[2] + dz), ()))
        best = None
        for n in cand:
            a, b, c = self.tris[n]
            e1 = [b[i] - a[i] for i in range(3)]
            e2 = [c[i] - a[i] for i in range(3)]
            pv = (d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0])
            det = sum(e1[i] * pv[i] for i in range(3))
            if abs(det) < 1e-12:
                continue
            tv = [p[i] - a[i] for i in range(3)]
            u = sum(tv[i] * pv[i] for i in range(3)) / det
            if u < -1e-9 or u > 1 + 1e-9:
                continue
            qv = (tv[1] * e1[2] - tv[2] * e1[1], tv[2] * e1[0] - tv[0] * e1[2], tv[0] * e1[1] - tv[1] * e1[0])
            v = sum(d[i] * qv[i] for i in range(3)) / det
            if v < -1e-9 or u + v > 1 + 1e-9:
                continue
            t = sum(e2[i] * qv[i] for i in range(3)) / det
            if t0 <= t <= t1 and (best is None or t < best):
                best = t
        return best


# ---------------------------------------------------------------------------- leaks

def _arc(yaws):
    """The smallest arc of yaws that holds them all: (from, to), degrees, clockwise from `from`."""
    ys = sorted(set(y % 360 for y in yaws))
    if len(ys) == 1:
        return ys[0], ys[0]
    gaps = [((ys[(n + 1) % len(ys)] - ys[n]) % 360, n) for n in range(len(ys))]
    g, n = max(gaps)
    return ys[(n + 1) % len(ys)], ys[n]


def _sites(lat, found, R, parts, openings, h, mouths=None):
    """Entry cells of every direction, grouped into leaks: cells that touch (in blocks of GROUP cells) and came in
    alike (through what a declared opening frames, or not) are one leak, so a slit beside a declared lattice is a leak
    of its own; a fragment (a few rays) joins the leak of its kind beside it. Each leak is measured at its mouth: the
    narrowest place across the ray that came in, traced back toward the viewer through the cells its sweep passed;
    its width and length there, on the triangles, and the parts on each side. Leaks between the same parts a metre
    apart are one (an eave open on four sides), and so is what came in through one declared opening."""
    W = lat.W
    span = max(lat.hi[a] - lat.lo[a] for a in range(3))

    def state(i, j, k):   # 0 surface or ground, 1 enclosed, 2 open
        if not (0 <= i < lat.ni and 0 <= j < lat.nj) or k >= W:
            return 2
        if k < 0 or not (lat.free[i * lat.nj + j] >> k) & 1:
            return 0
        return 1 if (R[i] >> (j * W + k)) & 1 else 2

    def inside(p):
        return 0 <= (p[0] - lat.o[0]) / h < lat.ni and 0 <= (p[2] - lat.o[2]) / h < lat.nj and \
            (p[1] - lat.o[1]) / h < W

    def run(p, d, cap, exact):
        """Metres from p along d to the first surface (on its triangles, when `exact` and they are found), or None
        when the way is open (it leaves the lattice) or longer than `cap`."""
        t, step = 0.0, 0.5 * h
        while t <= cap + h:
            t += step
            x = (p[0] + d[0] * t, p[1] + d[1] * t, p[2] + d[2] * t)
            if not inside(x):
                return None
            if state(*lat.cell(x)) == 0:
                hit = parts.hit(p, d, max(0.0, t - 2 * h), t + h) if exact else None
                got = hit if hit is not None else t - 0.5 * step
                return got if got <= cap else None
        return None

    def frame(r):
        side = (r[2], 0.0, -r[0])   # across the ray, level; and across both
        n = math.hypot(side[0], side[2]) or 1.0
        side = (side[0] / n, 0.0, side[2] / n)
        up = (r[1] * side[2] - r[2] * side[1], r[2] * side[0] - r[0] * side[2], r[0] * side[1] - r[1] * side[0])
        n = math.sqrt(sum(v * v for v in up)) or 1.0
        return side, tuple(v / n for v in up)

    def across(pb, r, wide, exact):
        """The narrowest free way across the ray at pb: (axis, run along it, run back, width), or None."""
        got = None
        side, up = frame(r)
        tries = [side, up]
        if exact:   # and square to the nearest surface (a slit at a slant), across the ray
            q = parts.closest(pb)
            if q is not None:
                v = [q[a] - pb[a] for a in range(3)]
                dot = sum(v[a] * r[a] for a in range(3))
                v = [v[a] - dot * r[a] for a in range(3)]
                n = math.sqrt(sum(x * x for x in v))
                if n > 1e-9:
                    tries.append(tuple(x / n for x in v))
        for ax in tries:
            a1 = run(pb, ax, wide, exact)
            if a1 is None:
                continue
            a2 = run(pb, (-ax[0], -ax[1], -ax[2]), wide - a1, exact)
            if a2 is None:
                continue
            if a1 + a2 < wide:
                wide, got = a1 + a2, (ax, a1, a2, a1 + a2)
        return got

    def narrowest(cell, r, plan):
        """(point, axis, run along it, run back, width): the place, stepping back out along the ray that entered
        `cell` (the very cells its sweep went through), where the free way across the ray is narrowest (found on the
        lattice, measured on the triangles); None when there is no such place."""
        lay, order, dj, dk = plan
        idx, c, k = (cell[0], cell[1], cell[2]) if lay == "i" else (cell[1], cell[0], cell[2])
        n = len(order)
        se = idx if order[0] == 0 else n - 1 - idx
        best, wide, path = None, span, []
        for sn in range(se, -1, -1):
            cc, kk = c - (round(se * dj) - round(sn * dj)), k - (round(se * dk) - round(sn * dk))
            at = (order[sn], cc, kk) if lay == "i" else (cc, order[sn], kk)
            pb = lat.centre(*at)
            if not (0 <= at[0] < lat.ni and 0 <= at[1] < lat.nj and 0 <= kk < W) or \
                    not all(lat.lo[a] - h <= pb[a] <= lat.hi[a] + h for a in range(3)):
                break
            if state(*at) == 0:
                continue
            path.append(pb)
            got = across(pb, r, wide, False)
            if got:
                wide, best = got[3], len(path) - 1
        if best is None:
            return None
        mouth = None
        for pb in path[max(0, best - 2):best + 3]:
            got = across(pb, r, mouth[4] if mouth else 2 * wide + 2 * h, True)
            if got and (mouth is None or got[3] < mouth[4]):
                mouth = (pb,) + got
        return mouth

    blocks = {}
    for d, (yaw, pitch, r, cells, _) in enumerate(found):
        for c in cells:
            blocks.setdefault((c[0] // GROUP, c[1] // GROUP, c[2] // GROUP, c[3]), {}).setdefault(d, []).append(c[:3])
    seen, out = set(), []
    for key in blocks:
        if key in seen:
            continue
        comp, stack = [], [key]
        seen.add(key)
        while stack:
            kk = stack.pop()
            comp.append(kk)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        nb = (kk[0] + dx, kk[1] + dy, kk[2] + dz, kk[3])
                        if nb in blocks and nb not in seen:
                            seen.add(nb)
                            stack.append(nb)
        per = {}
        for kk in comp:
            for d, cs in blocks[kk].items():
                per.setdefault(d, []).extend(cs)
        out.append((per, key[3]))
    out.sort(key=lambda pf: -sum(len(c) for c in pf[0].values()))
    # a fragment (a few rays: few cells, or three directions at most) joins the biggest leak of its kind whose cells
    # come within a metre of it
    q = max(GROUP, int(round(1.0 / h)))
    near, kept = {}, []
    for per, framed in out:
        n = sum(len(c) for c in per.values())
        coarse = {(c[0] // q, c[1] // q, c[2] // q) for cs in per.values() for c in cs}
        if n < FRAGMENT or len(per) <= 3:
            keys = ((b[0] + dx, b[1] + dy, b[2] + dz, framed) for b in coarse
                    for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1))
            to = next((near[k] for k in keys if k in near), None)
            if to is not None:
                for d, cs in per.items():
                    kept[to][0].setdefault(d, []).extend(cs)
                continue
        for b in coarse:
            near.setdefault(b + (framed,), len(kept))
        kept.append((per, framed))
    out = kept
    counted = {True: 0, False: 0}

    def measure(framed):   # the mouths of the leaks listed (and of the first declared ones) are measured
        counted[framed] += 1
        return counted[framed] <= (12 if framed else MAX_SITES)

    sites = []
    for per, framed in out:
        cells = {c for cs in per.values() for c in cs}
        ys = sorted(lat.centre(*c)[1] for c in cells)
        xs = [lat.centre(*c)[0] for c in cells]
        zs = [lat.centre(*c)[2] for c in cells]
        best = max(per, key=lambda d: len(per[d]))
        yaw, pitch, r, _, plan = found[best]
        # the gap's size where it is narrowest, measured on the triangles; its two sides the parts beside it
        mid = sorted(per[best], key=lambda c: c[2])[len(per[best]) // 2]
        p0 = lat.centre(*mid)
        mouth = narrowest(mid, r, plan) if measure(framed) else None
        left = right = through = gap = length = None
        if mouth:
            pb, ax, a1, a2, width = mouth
            for e in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)):   # how far it runs: along the plan's axes or
                if abs(sum(e[a] * ax[a] for a in range(3))) > 0.7:         # up, across its width, closed at both ends
                    continue
                l1, l2 = run(pb, e, span, True), run(pb, tuple(-v for v in e), span, True)
                if l1 is not None and l2 is not None and l1 + l2 > (length or 0):
                    length = round(l1 + l2, 3)
            e1 = tuple(pb[a] + ax[a] * (a1 + 0.25 * h) for a in range(3))
            e2 = tuple(pb[a] - ax[a] * (a2 + 0.25 * h) for a in range(3))
            left, right = sorted((parts.nearest(e1) or "", parts.nearest(e2) or ""))
            left, right = left or None, right or None
            gap = [round(pb[a] + ax[a] * (a1 - a2) / 2, 2) for a in range(3)]
        else:   # no narrow place found (a gap as wide as the construct): the width of the rays that came in
            side, _ = frame(r)
            rows = {}
            for c in per[best]:
                pc = lat.centre(*c)
                rows.setdefault(c[2], []).append(pc[0] * side[0] + pc[2] * side[2])
            widths = sorted(max(v) - min(v) + h for v in rows.values())
            width = widths[len(widths) // 2]
        for st_ in range(1, 8 * (lat.ni + lat.nj + W)):
            pc = (p0[0] + r[0] * st_ * h * 0.5, p0[1] + r[1] * st_ * h * 0.5, p0[2] + r[2] * st_ * h * 0.5)
            st = state(*lat.cell(pc))
            if st == 0:
                through = parts.nearest(pc)
                break
            if st == 2 and st_ > 4:
                break
        opening = None
        if framed:   # its rays came in through what a declared opening frames: name the one the middle ray crossed
            every = dict(mouths or {}, **openings)   # a mouth names what came in through it, never a side
            opening = _framing(openings, p0, r, h) or _framing(mouths or {}, p0, r, h) or \
                next((x for x in (left, right) if x in openings), None) or \
                min(openings or every, key=lambda pid: min(math.dist(p0, [(lo[a] + hi[a]) / 2 for a in range(3)])
                                                           for lo, hi in (openings or every)[pid]), default=None)
        # seen from above into air open to the sky: a court (or a roof missing), listed apart, never silently passed
        # (nor passed for a declared part beside it: Sagrada's trench by a lancet facade)
        court = not opening and pitch > 0 and lat.open_sky(gap or p0, max(COURT, int(math.ceil(COURT_M / h))))
        if not opening and not court and (left in openings or right in openings):   # a door beside its jamb
            opening = left if left in openings else right
        yaws = [found[d][0] for d in per if found[d][1] != 90]
        frm, to = _arc(yaws) if yaws else (0, 0)
        sites.append({"height_m": [round(ys[0] - lat.lo[1], 3), round(ys[-1] - lat.lo[1], 3)],
                      "y": [round(ys[0], 2), round(ys[-1], 2)],
                      "at": gap or [round(sum(xs) / len(xs), 2), round(sum(ys) / len(ys), 2), round(sum(zs) / len(zs), 2)],
                      "box": [[round(min(xs), 2), round(ys[0], 2), round(min(zs), 2)],
                              [round(max(xs), 2), round(ys[-1], 2), round(max(zs), 2)]],
                      "width_m": round(width, 4), "length_m": length, "yaw": [frm, to], "views": len(per),
                      "_dirs": set(per),
                      "pitches": sorted({found[d][1] for d in per}),
                      "best": {"yaw": yaw, "pitch": pitch}, "cells": len(cells),
                      "left": left, "right": right, "through": through, "opening": opening, "court": court})
    # what came in through one declared opening (or openings a metre apart) is listed once: its biggest part, with
    # every view and cell
    # every view and cell; and a leak between the same parts as a bigger one a metre away is that leak (an eave open
    # on four sides)
    out = []
    reach = max(1.0, 4 * h)

    def near(m, st):
        return all(m["box"][0][a] - reach <= st["box"][1][a] and st["box"][0][a] - reach <= m["box"][1][a]
                   for a in range(3))
    for st in sites:
        o = st["opening"]
        if o is not None:
            m = next((m for m in out if m["opening"] is not None and (m["opening"] == o or near(m, st))), None)
        else:
            sides = {st["left"], st["right"]} - {None}
            m = next((m for m in out if m["opening"] is None and m["court"] == st["court"] and
                      sides & {m["left"], m["right"]} and near(m, st)), None)
        if m is None:
            out.append(st)
            continue
        lo = [min(m["box"][0][a], st["box"][0][a]) for a in range(3)]
        hi = [max(m["box"][1][a], st["box"][1][a]) for a in range(3)]
        m["box"] = [lo, hi]
        m["y"] = [lo[1], hi[1]]
        m["height_m"] = [min(m["height_m"][0], st["height_m"][0]), max(m["height_m"][1], st["height_m"][1])]
        m["cells"] += st["cells"]
        m["pitches"] = sorted(set(m["pitches"]) | set(st["pitches"]))
        m["_dirs"] |= st["_dirs"]
    for st in out:
        dirs = st.pop("_dirs")
        st["views"] = len(dirs)
        yaws = [found[d][0] for d in dirs if found[d][1] != 90]
        st["yaw"] = list(_arc(yaws)) if yaws else [0, 0]
    return out


def _framing(openings, p, r, h):
    """The declared part whose box the ray to p crossed nearest p (traced back toward the viewer), or None."""
    best, who = None, None
    for pid, boxes in openings.items():
        for lo, hi in boxes:
            t0, t1, ok = 0.0, math.inf, True
            for k in range(3):
                a, b, d = lo[k] - 2 * h, hi[k] + 2 * h, -r[k]
                if abs(d) < 1e-12:
                    if not a <= p[k] <= b:
                        ok = False
                        break
                    continue
                u, v = (a - p[k]) / d, (b - p[k]) / d
                t0, t1 = max(t0, min(u, v)), min(t1, max(u, v))
                if t0 > t1:
                    ok = False
                    break
            if ok and (best is None or t0 < best):
                best, who = t0, pid
    return who


def _ground(ext):
    """The ground's height under a construct: y 0 when it stands there with foundations under it (at least three
    quarters of its height above), else its foot."""
    lo, hi = ext
    return 0.0 if lo[1] < 0.0 < hi[1] and hi[1] >= 3.0 * -lo[1] else lo[1]


def _opening_boxes(scene_parts, geo_parts, prefix="", courts=None):
    """{part id: [(min, max)]} of the parts that frame a declared opening: "opening", a joint, a facade's openings;
    the ids of courts ("opening": "court") go into `courts`."""
    by_id = {p.get("id"): p for p in scene_parts}
    out = {}
    for gp in geo_parts:
        pid = gp["id"]
        sp = by_id.get(pid[len(prefix):] if prefix and pid.startswith(prefix) else pid) or {}
        shape = sp.get("shape") or {}
        declared = sp.get("opening") in scene_mod.OPENINGS or (gp.get("joint", -1) is not None and gp.get("joint", -1) >= 0) \
            or (shape.get("type") == "facade")
        if declared:
            out[pid] = [(b["min"], b["max"]) for b in gp.get("instances", [])]
            if sp.get("opening") == "court" and courts is not None:
                courts.add(pid)
    return out


def _mouths(tris):
    """The open ends of one part's surface (a tube, a cylinder, a cone or a lathe left open): each loop of edges only
    one triangle has, as (box, axis of its normal)."""
    from . import printing
    edges = {}
    for t in tris:
        ks = [printing._key(q) for q in t]
        if ks[0] == ks[1] or ks[1] == ks[2] or ks[0] == ks[2]:
            continue
        for a, b in ((0, 1), (1, 2), (2, 0)):
            e = (ks[a], ks[b]) if ks[a] < ks[b] else (ks[b], ks[a])
            edges[e] = edges.get(e, 0) + 1
    nb = {}
    for (u, v), n in edges.items():
        if n == 1:
            nb.setdefault(u, []).append(v)
            nb.setdefault(v, []).append(u)
    out, seen = [], set()
    for start in nb:
        if start in seen:
            continue
        loop, stack = [], [start]
        seen.add(start)
        while stack:   # the loop's vertices, in order where they form a ring
            u = stack.pop()
            loop.append(u)
            for v in nb[u]:
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        if len(loop) < 3:
            continue
        n = [0.0, 0.0, 0.0]   # Newell's normal of the ring
        for k, u in enumerate(loop):
            v = loop[(k + 1) % len(loop)]
            n[0] += (u[1] - v[1]) * (u[2] + v[2])
            n[1] += (u[2] - v[2]) * (u[0] + v[0])
            n[2] += (u[0] - v[0]) * (u[1] + v[1])
        ax = max(range(3), key=lambda a: abs(n[a]))
        out.append((([min(q[a] for q in loop) for a in range(3)], [max(q[a] for q in loop) for a in range(3)]), ax))
    return out


OPEN_SHAPES = ("tube",)   # shapes whose open ends are their own declared mouths, for what comes in through them into
# their own inside (a tube worm's tube, a jet's core). Not a lathe, an open cylinder or a cone: those are tyres, rims,
# decks and hoods as often as pipes, and their ends excused real wheel wells when tried (7 Dec): declare those
# with "opening": "vent"


def leaks(tris, owner, ids, openings, cells=CELLS, rings=RINGS, extent=None, courts=(), open_parts=(), ground=None):
    """The leaks of one shell: `tris` world-frame triangles, `owner` the index into `ids` of each, `openings` from
    _opening_boxes (`courts` the ids among them that are courts), `open_parts` the owner indices of open shapes
    (their ends are mouths), `ground` the height of the ground (default: the foot), `extent` the box that sets the
    lattice (default: the triangles'). Returns (sites, info)."""
    timing = {}
    t0 = time.time()
    if not tris:
        return [], {"cell_m": None, "seconds": 0.0, "note": "no surfaces"}
    if extent is None:
        pts = [p for t in tris for p in t]
        extent = ([min(p[a] for p in pts) for a in range(3)], [max(p[a] for p in pts) for a in range(3)])
    lo, hi = extent
    size = max(hi[a] - lo[a] for a in range(3))
    if size <= 0:
        return [], {"cell_m": None, "seconds": 0.0, "note": "no extent"}
    h = size / cells
    lat = _Lattice(tris, lo, hi, h)
    lat.ground = lo[1] if ground is None else min(max(ground, lo[1]), hi[1])
    from . import printing
    by_part = {}
    for t, o in zip(tris, owner):
        by_part.setdefault(o, []).append(t)
    for group in by_part.values():
        for piece in printing._pieces(group):
            if printing._is_closed(piece):
                lat.fill(piece)
    base = [b for pid, bx in openings.items() if pid not in courts for b in bx]
    mouths, named, own = [], {}, []
    for o in open_parts:
        if o in by_part:
            got = _mouths(by_part[o])
            mouths += got
            if got:
                named[ids[o]] = [bx for bx, _ in got]
                for piece in printing._pieces(by_part[o]):   # each copy's own box
                    pts = [q for t in piece for q in t]
                    own.append(([min(q[a] for q in pts) for a in range(3)], [max(q[a] for q in pts) for a in range(3)]))
    timing["lattice"] = time.time() - t0
    lat.declared(base, courts=[b for pid in courts for b in openings.get(pid, [])], mouths=mouths, own=own)
    found, R = _scan(lat, rings, timing)
    inside = any(R)
    t1 = time.time()
    sites = []
    if found:
        sites = _sites(lat, found, R, _Parts(tris, owner, ids, 4 * h), openings, h, named)
    timing["sites"] = time.time() - t1
    return sites, {"cell_m": round(h, 4), "seconds": round(time.time() - t0, 2), "inside": inside,
                   "timing": {k: round(v, 2) for k, v in timing.items()}}


# ---------------------------------------------------------------------------- a construct

def _site_parts(parts):
    """The indices of the parts that are the site, not the shell: context, role ground, and a `terrain` or `globe`
    shape that is the ground (it spans the plan of everything else, is flat beside it and nothing stands lower, or it
    is alone). A terrain
    or globe that bounds a body (the Volkswagen Samba's 32 body panels) is a surface like any other."""
    def box(p):
        ins = p.get("instances") or []
        if not ins:
            return None
        return ([min(b["min"][a] for b in ins) for a in range(3)], [max(b["max"][a] for b in ins) for a in range(3)])
    site = {n for n, p in enumerate(parts) if p.get("context") or p.get("role") == "ground"}
    land = [n for n, p in enumerate(parts) if n not in site and p.get("shape") in ("terrain", "globe")]
    rest = [box(p) for n, p in enumerate(parts) if n not in site and n not in land]
    rest = [b for b in rest if b]
    if not rest:
        return site | set(land)
    lo = [min(b[0][a] for b in rest) for a in range(3)]
    hi = [max(b[1][a] for b in rest) for a in range(3)]
    for n in land:
        b = box(parts[n])
        if b is None:
            site.add(n)
            continue
        plan = max(b[1][0] - b[0][0], b[1][2] - b[0][2])
        spans = all(b[1][a] - b[0][a] >= 0.9 * (hi[a] - lo[a]) for a in (0, 2))
        if spans and b[1][1] - b[0][1] <= 0.25 * plan and b[0][1] <= lo[1] + 0.01 * (hi[1] - lo[1]):
            site.add(n)
    return site


def _surfaces(geometry, keep=None):
    """(triangles, owner part index, part ids, extent) from a compiled geometry: every filled surface in the parts
    `keep` names (all when None), but the site's (`_site_parts`: a building on it is closed below by the lattice's
    ground)."""
    f, styles, parts = geometry["fills"], geometry["styles"], geometry["parts"]
    site = _site_parts(parts)
    stride = 3 * len(geometry.get("fill_fields") or "xyzsp")
    vs = len(geometry.get("fill_fields") or "xyzsp")
    tris, own = [], []
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for n in range(0, len(f), stride):
        pi = int(styles[int(f[n + 3])][6])
        p = parts[pi]
        if pi in site or (keep is not None and p["id"] not in keep):
            continue
        t = ((f[n], f[n + 1], f[n + 2]), (f[n + vs], f[n + vs + 1], f[n + vs + 2]),
             (f[n + 2 * vs], f[n + 2 * vs + 1], f[n + 2 * vs + 2]))
        tris.append(t)
        own.append(pi)
        for q in t:
            for a in range(3):
                lo[a], hi[a] = min(lo[a], q[a]), max(hi[a], q[a])
    return tris, own, [p["id"] for p in parts], (lo, hi)


def check(scene, cells=CELLS, geometry=None):
    """Shell closure of a scene, every period. {"cell_m", "seconds", "leaks": [...], "declared": [...],
    "more": n not listed, "periods": [...]}; each leak has its period, where it is, its width, the yaws it shows
    from, the parts on each side, the part seen through it."""
    from . import history
    t0 = time.time()
    g = geometry or scene_mod.compile_scene(scene, solid=True)
    periods = history.period_ids(scene) if history.is_historical(scene) else [None]
    hyp = history.default_hypothesis(scene) if history.is_historical(scene) else None
    courts = set()
    openings = _opening_boxes(scene.get("parts", []), g["parts"], courts=courts)
    open_parts = {n for n, p in enumerate(g["parts"]) if p.get("shape") in OPEN_SHAPES}
    out = {"leaks": [], "declared": [], "courts": [], "more": 0, "periods": [], "cell_m": None}
    for per in periods:
        keep = None
        if per is not None:
            keep = {p["id"] for p in scene["parts"] if history.in_state(scene, p, per, hyp)}
        tris, own, ids, ext = _surfaces(g, keep)
        sites, info = leaks(tris, own, ids, openings, cells, extent=ext, courts=courts, open_parts=open_parts,
                            ground=_ground(ext))
        out["cell_m"] = info.get("cell_m") if out["cell_m"] is None else out["cell_m"]
        out["periods"].append(dict(info, period=per))
        for s in sites:
            s["period"] = per
        dec = [s for s in sites if s["opening"]]
        und = [s for s in sites if not s["opening"] and not s.get("court")]
        out["declared"] += dec
        out["courts"] += [s for s in sites if not s["opening"] and s.get("court")][:MAX_SITES]
        out["more"] += max(0, len(und) - MAX_SITES)
        out["leaks"] += und[:MAX_SITES]
    out["seconds"] = round(time.time() - t0, 2)
    out["smallest_m"] = round(SMALLEST * out["cell_m"], 4) if out["cell_m"] else None
    out["inside"] = any(p.get("inside") for p in out["periods"])   # whether it has an inside of its own at all
    return out


def smallest(res):
    """The narrowest gap a result could find, metres (from its cell)."""
    return res.get("smallest_m") or (SMALLEST * res["cell_m"] if res.get("cell_m") else None)


def _cache_dir():
    return Path(os.environ.get("CONSTRUCT_SHELL_CACHE") or Path(tempfile.gettempdir(), "construct-shell"))


def cached(scene, cells=CELLS):
    """check(), kept by the hash of what the surfaces are made of (the parts, the periods, the seed; never the
    authoring a round rewrites), the method's version and cells: a check of an unchanged construct is instant."""
    shape = {k: scene.get(k) for k in ("format", "seed", "parts", "history")}   # what the surfaces are made of
    key = hashlib.sha256(("%s|%d|%d|%d|%s|%s" % (scene_mod.canonical_sha256(shape), VERSION, cells, SEEN, RINGS, LOOK))
                         .encode()).hexdigest()[:40]
    path = _cache_dir() / ("%s.json" % key)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    res = check(scene, cells)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp%d" % os.getpid())
        tmp.write_text(json.dumps(res), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass
    return res


def same_site(site, sites, reach=1.0):
    """Whether a site (one found before) is among `sites`: the same period, within `reach` metres."""
    return any(s.get("period") == site.get("period") and
               all(abs(s["at"][a] - site["at"][a]) <= reach + 0.5 * (s["box"][1][a] - s["box"][0][a]) for a in range(3))
               for s in sites)


def side_name(yaw):
    """The side of the construct a viewer at this yaw faces: front (0), right (90), back (180), left (270)."""
    names = ("front", "front-right", "right", "back-right", "back", "back-left", "left", "front-left")
    return names[int(((yaw % 360) + 22.5) // 45) % 8]


def describe(s):
    """One line for a leak."""
    frm, to = s["yaw"]
    yaws = ("yaw %d" % frm) if frm == to else ("yaws %d to %d" % (frm, to))
    sides = " | ".join(x for x in (s.get("left"), s.get("right")) if x) or "no part found beside it"
    what = "air open to the sky (a court, or a roof missing)" if s.get("court") else "a gap"
    size = "%.2g m wide" % s["width_m"]
    if s.get("length_m") and s["length_m"] > s["width_m"]:
        size += " and %.2g m long" % s["length_m"]
    return ("%s%s about %s, %.1f to %.1f m up, at x %.1f z %.1f, seen from %s (%s, %d view%s): between %s, "
            "showing %s inside" % ("%s: " % s["period"] if s.get("period") else "", what, size, s["height_m"][0],
                                   s["height_m"][1], s["at"][0], s["at"][2], yaws, side_name(s["best"]["yaw"]),
                                   s["views"], "" if s["views"] == 1 else "s", sides, s.get("through") or "the inside"))


# ---------------------------------------------------------------------------- a world

PAIR_FINER = 2.5   # a pair is checked at twice the cells when the finer member's own cell is this much finer
TOUCH = 0.05   # metres: placements whose boxes come this close touch (a terrace of houses, a building in pieces)


def _memo(key, fn):
    """fn() kept in the cache folder under `key` (a JSON-able result)."""
    path = _cache_dir() / ("%s.json" % hashlib.sha256(key.encode()).hexdigest()[:40])
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    res = fn()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp%d" % os.getpid())
        tmp.write_text(json.dumps(res), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass
    return res


def _shape_key(scene):
    return scene_mod.canonical_sha256({k: scene.get(k) for k in ("format", "seed", "parts", "history")})


def _xf_site(site, xf):
    s = dict(site)
    s["at"] = [round(v, 2) for v in xf.p(site["at"])]
    lo, hi = xf.box(site["box"][0], site["box"][1])
    s["box"] = [[round(v, 2) for v in lo], [round(v, 2) for v in hi]]
    return s


def _near(p, box, pad):
    return all(box[0][a] - pad <= p[a] <= box[1][a] + pad for a in range(3))


def _at_seam(site, box, pad, reach):
    """Whether a site lies at a seam: its point is in the contact box (`pad` round it), or the ray that finds it,
    traced back toward the viewer for `reach` metres, passes through that box (an open side seen through)."""
    if _near(site["at"], box, pad):
        return True
    a, e = math.radians(site["best"]["yaw"]), math.radians(site["best"]["pitch"])
    d = (math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e))   # toward the viewer
    t0, t1 = 0.0, reach
    for k in range(3):
        lo, hi, p = box[0][k] - pad, box[1][k] + pad, site["at"][k]
        if abs(d[k]) < 1e-12:
            if not lo <= p <= hi:
                return False
            continue
        u, v = (lo - p) / d[k], (hi - p) / d[k]
        t0, t1 = max(t0, min(u, v)), min(t1, max(u, v))
        if t0 > t1:
            return False
    return True


def world(doc, base_dir, g, resolver=None, cells=CELLS):
    """Shell closure of a world's members: each construct placed (its own check, cached by its hash, moved into the
    world), and across the seams of members that form one building (the same "building", or boxes that touch: a
    terrace, a building in pieces): the two checked as one shell, and a gap at the seam reported once, by the pair.
    `g` is the world compiled (world.compile_world). Returns {"members": {placement: {"leaks", "declared", "more",
    "construct"}}, "seams": [...], "cell_m", "seconds"}."""
    from . import history, world as world_mod
    t0 = time.time()
    resolve = resolver or world_mod.default_resolver
    recs = [r for r in g["world"]["placements"] if r.get("kind") == "construct" and "sky" not in r]
    boxes, groundish = {}, set()
    for p in g["parts"]:
        pl = p.get("placement")
        if not pl:
            continue
        for b in p["instances"]:
            lo, hi = boxes.setdefault(pl, [[math.inf] * 3, [-math.inf] * 3])
            for a in range(3):
                lo[a], hi[a] = min(lo[a], b["min"][a]), max(hi[a], b["max"][a])
    by_pl = {}
    for p in g["parts"]:
        by_pl.setdefault(p.get("placement"), []).append(p)
    for pl, ps in by_pl.items():   # the site: what everything stands on is not one building with it
        if ps and all(p.get("role") == "ground" or p.get("shape") in ("terrain", "globe") for p in ps):
            groundish.add(pl)
    hosts = {r["on"].partition("/")[0] for r in recs if r.get("on") and "/" not in r["on"]}
    groundish |= hosts
    tagged = {p["id"]: p.get("building") for p in doc.get("placements", [])}
    scenes, out, seams, whole = {}, {"members": {}, "seams": [], "cell_m": None}, [], {}

    def member(r):
        if r["id"] not in scenes:
            path = resolve(r["construct"], base_dir)
            scenes[r["id"]] = world_mod._read_scene(path)
        return scenes[r["id"]]

    def xf_of(r):
        return world_mod._Xf(world_mod._yaw_rot(r.get("yaw", 0.0), r.get("rotate")), r.get("scale", 1.0), r["at"])

    ids = [r["id"] for r in recs if r["id"] in boxes]
    rec = {r["id"]: r for r in recs}
    pairs = []
    for n, a in enumerate(ids):
        for b in ids[n + 1:]:
            if tagged.get(a) and tagged.get(a) == tagged.get(b):
                pairs.append((a, b))
            elif a not in groundish and b not in groundish and not tagged.get(a) and not tagged.get(b) and \
                    all(boxes[a][0][k] - TOUCH <= boxes[b][1][k] and boxes[b][0][k] - TOUCH <= boxes[a][1][k] for k in range(3)):
                pairs.append((a, b))
    zones = {}   # placement -> [contact boxes]
    for a, b in pairs:
        z = [[max(boxes[a][0][k], boxes[b][0][k]) for k in range(3)], [min(boxes[a][1][k], boxes[b][1][k]) for k in range(3)]]
        zones.setdefault(a, []).append(((a, b), z))
        zones.setdefault(b, []).append(((a, b), z))
    for pl in ids:
        if pl in groundish:
            continue
        try:
            sc = member(rec[pl])
        except Exception:   # noqa: BLE001 (world check reports a member it cannot read)
            continue
        if sc.get("format") not in scene_mod.FORMATS:
            continue
        res = cached(sc, cells)
        xf = xf_of(rec[pl])
        pad = max(1.0, 4 * (res.get("cell_m") or 0.0))
        keep = [_xf_site(s, xf) for s in res["leaks"] + res.get("courts", [])]
        whole[pl] = (list(keep), res.get("inside", True))
        reach = math.dist(boxes[pl][0], boxes[pl][1])
        keep = [s for s in keep if not any(_at_seam(s, z, pad, reach) for _, z in zones.get(pl, []))]
        out["members"][pl] = {"construct": rec[pl]["construct"], "leaks": keep, "more": res.get("more", 0),
                              "declared": len(res["declared"]), "cell_m": res.get("cell_m")}
    for a, b in pairs:
        try:
            sa, sb = member(rec[a]), member(rec[b])
        except Exception:   # noqa: BLE001
            continue
        if sa.get("format") not in scene_mod.FORMATS or sb.get("format") not in scene_mod.FORMATS:
            continue
        ra, rb = rec[a], rec[b]
        # the pair's lattice: the union's, or finer (up to twice the cells) when one member is much smaller and its
        # own check ran at a much finer cell (a radio on a table)
        size = max(max(boxes[a][1][k], boxes[b][1][k]) - min(boxes[a][0][k], boxes[b][0][k]) for k in range(3))
        fine = [m["cell_m"] for m in (out["members"].get(a), out["members"].get(b)) if m and m.get("cell_m")]
        need = size / min(fine) if fine else cells
        pair_cells = 2 * cells if need >= PAIR_FINER * cells else cells
        key = "pair|%d|%d|%s|%s|%s|%s" % (VERSION, pair_cells, _shape_key(sa), json.dumps([ra["at"], ra.get("yaw"), ra.get("rotate"),
                                                                                        ra.get("scale")]),
                                           _shape_key(sb), json.dumps([rb["at"], rb.get("yaw"), rb.get("rotate"), rb.get("scale")]))
        z = [[max(boxes[a][0][k], boxes[b][0][k]) for k in range(3)], [min(boxes[a][1][k], boxes[b][1][k]) for k in range(3)]]

        def run(sa=sa, sb=sb, ra=ra, rb=rb, z=z, a=a, b=b, pc=pair_cells):
            tris, own, names, opens, courts, open_parts = [], [], [], {}, set(), set()
            for pl, sc, r in ((a, sa, ra), (b, sb, rb)):
                sel = history.select(sc) if history.is_historical(sc) else sc
                gg = scene_mod.compile_scene(sel, solid=True)
                xf = xf_of(r)
                t, o, nm, _ = _surfaces(gg)
                base = len(names)
                names += ["%s/%s" % (pl, x) for x in nm]
                tris += [tuple(tuple(xf.p(list(q))) for q in tri) for tri in t]
                own += [base + x for x in o]
                open_parts |= {base + n for n, p in enumerate(gg["parts"]) if p.get("shape") in OPEN_SHAPES}
                mine = set()
                for pid, bx in _opening_boxes(sel.get("parts", []), gg["parts"], courts=mine).items():
                    opens["%s/%s" % (pl, pid)] = [xf.box(lo, hi) for lo, hi in bx]
                courts |= {"%s/%s" % (pl, pid) for pid in mine}
            ext = ([min(boxes[a][0][k], boxes[b][0][k]) for k in range(3)],
                   [max(boxes[a][1][k], boxes[b][1][k]) for k in range(3)])
            sites, info = leaks(tris, own, names, opens, pc, extent=ext, courts=courts, open_parts=open_parts,
                                ground=_ground(ext))
            pad = max(1.0, 4 * (info.get("cell_m") or 0.0))

            def seam(s):
                return _at_seam(s, z, pad, math.dist(*ext))
            return {"leaks": [s for s in sites if not s["opening"] and seam(s)],
                    "declared": sum(1 for s in sites if s["opening"] and seam(s)),
                    "cell_m": info.get("cell_m")}

        res = _memo(key, run)
        kept = []
        for s in res["leaks"]:
            who = {x.partition("/")[0] for x in (s.get("left"), s.get("right")) if x}
            mine = next(iter(who)) if s.get("left") and s.get("right") and len(who) == 1 else None
            own_cell = (out["members"].get(mine) or {}).get("cell_m") if mine else None
            if mine and whole.get(mine, ([], False))[1] and own_cell and size / cells >= PAIR_FINER * own_cell:
                # a gap between one member's own parts, the member has an inside of its own and its own check
                # looks much closer than the pair can: it is that member's, judged at its own resolution (the Braun
                # on Villa Savoye's table: a slit only the coarser pair lattice showed); listed under the member when
                # its own check finds it there (Stortorget's stalls beside the Christmas tree), else not at all. Two
                # houses of a terrace keep their seam gaps (Dresden's: a side closed by the neighbour only)
                own = [x for x in whole[mine][0] if same_site(x, [s])]
                m = out["members"].get(mine)
                if m is not None:
                    m["leaks"] += [x for x in own if not same_site(x, m["leaks"], reach=0.0)]
                continue
            s["seam"] = [a, b]
            kept.append(s)
        out["seams"] += [{"pair": [a, b], "leaks": kept[:MAX_SITES], "declared": res["declared"],
                          "cell_m": res["cell_m"]}]
    out["seconds"] = round(time.time() - t0, 2)
    return out
