"""Built to Last - standardised kitchen containers (family prefix "kitchen").
Gastronorm stainless pans (EN 631-1), US aluminium sheet pans (wire-in-rim),
glass canning jars (regular 70 mm / wide 86 mm mouth) with two-piece lids.
Geometry is built in millimetres as pure-Python ring surfaces (closed, manifold),
then converted to Blender meshes scaled to metres. Origin = bottom centre.
"""
import math, os, json, time, traceback

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "kitchen"
IN = 25.4

# =====================================================================
#  generic 2D helpers
# =====================================================================
def _n(v):
    l = math.hypot(v[0], v[1]); return (v[0] / l, v[1] / l)

def fillet(pts, radii, nseg=8):
    """pts: list of (x,y). radii: {index: radius}. Returns polyline with arcs."""
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        R = radii.get(i, 0)
        p0, p1, p2 = pts[i - 1], pts[i], pts[i + 1]
        if R <= 0:
            out.append(p1); continue
        u1 = _n((p0[0] - p1[0], p0[1] - p1[1])); u2 = _n((p2[0] - p1[0], p2[1] - p1[1]))
        c = max(-1, min(1, u1[0] * u2[0] + u1[1] * u2[1])); th = math.acos(c)
        if th > math.pi - 1e-3 or th < 1e-3:
            out.append(p1); continue
        L1 = math.hypot(p0[0] - p1[0], p0[1] - p1[1]); L2 = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        td = R / math.tan(th / 2); lim = 0.45 * min(L1, L2)
        if td > lim: td = lim; R = td * math.tan(th / 2)
        t1 = (p1[0] + u1[0] * td, p1[1] + u1[1] * td); t2 = (p1[0] + u2[0] * td, p1[1] + u2[1] * td)
        bis = _n((u1[0] + u2[0], u1[1] + u2[1])); h = R / math.sin(th / 2)
        cc = (p1[0] + bis[0] * h, p1[1] + bis[1] * h)
        a1 = math.atan2(t1[1] - cc[1], t1[0] - cc[0]); a2 = math.atan2(t2[1] - cc[1], t2[0] - cc[0])
        da = a2 - a1
        while da > math.pi: da -= 2 * math.pi
        while da < -math.pi: da += 2 * math.pi
        for k in range(nseg + 1):
            a = a1 + da * k / nseg
            out.append((cc[0] + R * math.cos(a), cc[1] + R * math.sin(a)))
    out.append(pts[-1])
    # drop near-duplicates
    res = [out[0]]
    for p in out[1:]:
        if math.hypot(p[0] - res[-1][0], p[1] - res[-1][1]) > 1e-4: res.append(p)
    return res

def offset(pts, dist):
    """Offset an open polyline to its left side by dist (miter)."""
    n = len(pts); segn = []
    for i in range(n - 1):
        d = _n((pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])); segn.append((-d[1], d[0]))
    out = []
    for i in range(n):
        if i == 0: nn = segn[0]; m = 1
        elif i == n - 1: nn = segn[-1]; m = 1
        else:
            a, b = segn[i - 1], segn[i]; nn = _n((a[0] + b[0], a[1] + b[1]))
            m = 1 / max(0.3, nn[0] * a[0] + nn[1] * a[1])
        out.append((pts[i][0] + nn[0] * dist * m, pts[i][1] + nn[1] * dist * m))
    return out

def arc(c, r, a0, a1, n):
    return [(c[0] + r * math.cos(a0 + (a1 - a0) * k / n), c[1] + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]

# =====================================================================
#  ring surfaces
# =====================================================================
class Mesh:
    def __init__(self): self.v = []; self.f = []; self.m = []
    def ring(self, pts):
        i0 = len(self.v); self.v.extend(pts); return list(range(i0, i0 + len(pts)))
    def strip(self, rings, closed=False, mat=0):
        k = len(rings)
        for i in range(k if closed else k - 1):
            A = rings[i]; B = rings[(i + 1) % k]; N = len(A)
            for j in range(N):
                self.f.append((A[j], A[(j + 1) % N], B[(j + 1) % N], B[j])); self.m.append(mat)
    def ngon(self, ring, mat=0, rev=False):
        self.f.append(tuple(reversed(ring)) if rev else tuple(ring)); self.m.append(mat)
    def apex(self, ring, p, mat=0):
        c = len(self.v); self.v.append(p); N = len(ring)
        for j in range(N):
            self.f.append((ring[j], ring[(j + 1) % N], c)); self.m.append(mat)
    def check(self):
        E = {}
        for f in self.f:
            for i in range(len(f)):
                e = tuple(sorted((f[i], f[(i + 1) % len(f)]))); E[e] = E.get(e, 0) + 1
        bad = sum(1 for c in E.values() if c != 2)
        return bad == 0, bad
    def tris(self): return sum(len(f) - 2 for f in self.f)

def rr_pts(a, b, r, M, z):
    assert r > 0.05 and a > r and b > r, (a, b, r)
    cs = [((a - r), (b - r), 0.0), (-(a - r), (b - r), 0.5 * math.pi),
          (-(a - r), -(b - r), math.pi), ((a - r), -(b - r), 1.5 * math.pi)]
    out = []
    for cx, cy, a0 in cs:
        for k in range(M + 1):
            t = a0 + 0.5 * math.pi * k / M
            out.append((cx + r * math.cos(t), cy + r * math.sin(t), z))
    return out

def rr_area(a, b, r): return 4 * a * b - (4 - math.pi) * r * r

def sweep_rr(mesh, prof, a, b, r0, M, closed=False, caps=True, mat=0):
    rings = [mesh.ring(rr_pts(a + d, b + d, r0 + d, M, z)) for (d, z) in prof]
    mesh.strip(rings, closed=closed, mat=mat)
    if caps and not closed:
        mesh.ngon(rings[0], mat); mesh.ngon(rings[-1], mat)
    return rings

def circ(r, z, N, rmod=None):
    out = []
    for j in range(N):
        th = 2 * math.pi * j / N
        rr = r if rmod is None else rmod(th)
        out.append((rr * math.cos(th), rr * math.sin(th), z))
    return out

# =====================================================================
#  1. Gastronorm pans (EN 631-1)
# =====================================================================
GN = {  # size: (length, width) outer at rim, mm
    "1/1": (530, 325), "2/3": (354, 325), "1/2": (325, 265), "1/3": (325, 176),
    "1/4": (265, 162), "1/6": (176, 162), "1/9": (176, 108)}
GN_DEPTHS = {"1/1": [20, 40, 65, 100, 150], "2/3": [20, 40, 65, 100, 150], "1/2": [20, 40, 65, 100, 150],
             "1/3": [20, 40, 65, 100, 150], "1/4": [20, 40, 65, 100, 150], "1/6": [40, 65, 100, 150],
             "1/9": [65, 100, 150]}
# Blanco stainless GN catalogue nominal capacities (litres)
GN_CAP = {("1/1", 40): 5.1, ("1/1", 65): 8.5, ("1/1", 100): 13.3, ("1/1", 150): 20.0,
          ("1/2", 40): 2.3, ("1/2", 65): 3.8, ("1/2", 100): 6.0, ("1/2", 150): 8.9,
          ("1/4", 65): 1.7, ("1/4", 100): 2.7, ("1/4", 150): 4.0,
          ("2/3", 40): 3.3, ("2/3", 65): 5.4, ("2/3", 100): 8.5, ("2/3", 150): 12.7,
          ("1/3", 40): 1.4, ("1/3", 65): 2.4, ("1/3", 100): 3.8, ("1/3", 150): 5.5,
          ("1/6", 65): 1.0, ("1/6", 100): 1.6, ("1/6", 150): 2.2, ("1/9", 65): 0.6, ("1/9", 100): 0.9}
GN_T = 0.8          # sheet thickness (Tournus: 8/10 mm for GN up to 1/1)
GN_FLANGE = 12.5    # (outer - clear opening)/2 = (530-505)/2 (Blanco "Lichte Weite")
GN_R0 = 28.0        # plan corner radius of the clear opening
GN_DRAFT = math.radians(4.0)

def gn_profile(H):
    t = GN_T; tan = math.tan(GN_DRAFT)
    fb = 4.0 if H <= 20 else (6.0 if H <= 40 else 9.0)
    top = H - t / 2
    pts = []
    if H >= 40:   # stacking shoulder (Blanco: "umlaufende Stapelschulter ab 40 mm")
        zs = H - 12.0; step = 2.5
        wall_top = (-step, zs - step)
        dc = wall_top[0] - tan * (wall_top[1] - t / 2)
        core = [(dc, t / 2), wall_top, (0.0, zs), (0.0, top)]
        rad = {1: fb, 2: 3.0, 3: 3.0, 4: 2.0}
    else:
        dc = -tan * (top - t / 2)
        core = [(dc, t / 2), (0.0, top)]
        rad = {1: fb, 2: 2.0}
    dstart = dc - fb - 3.0
    pts = [(dstart, t / 2)] + core + [(9.5, top)]
    mid = fillet(pts, rad, 8)
    rb = 2.6
    curl = arc((9.5, top - rb), rb, math.pi / 2, math.radians(-150), 14)[1:]
    mid = mid + curl
    A = offset(mid, t / 2); B = offset(mid, -t / 2)
    prof = A + list(reversed(B))
    return prof, A, dstart

def build_gn(size, H, M=10):
    L, W = GN[size]
    a = L / 2 - GN_FLANGE; b = W / 2 - GN_FLANGE
    prof, inner, dstart = gn_profile(H)
    assert GN_R0 + min(d for d, z in prof) > 0.5
    me = Mesh(); sweep_rr(me, prof, a, b, GN_R0, M)
    # brim volume from inner (upper) surface: z from bottom to flange
    vol = 0.0
    seq = [p for p in inner if p[1] <= H - GN_T + 1e-6]
    for (d0, z0), (d1, z1) in zip(seq, seq[1:]):
        if z1 <= z0: continue
        A0 = rr_area(a + d0, b + d0, GN_R0 + d0); A1 = rr_area(a + d1, b + d1, GN_R0 + d1)
        vol += 0.5 * (A0 + A1) * (z1 - z0)
    return me, dict(L=L, W=W, H=H, open=(L - 2 * GN_FLANGE, W - 2 * GN_FLANGE), brim_l=vol / 1e6)

# =====================================================================
#  2. US aluminium sheet pans, wire-in-rim
# =====================================================================
SHEET = {  # key: (label, outer L in, outer W in, height in, gauge, thickness mm)
    "full": ("Full", 25.625, 17.75, 1.0, 18, 1.02),
    "half": ("Half", 17.75, 12.875, 1.0, 18, 1.02),
    "quarter": ("Quarter", 13.0, 9.5, 1.0, 19, 0.91)}
SHEET_INSET = ((13.0 - 11.75) / 2 + (9.5 - 8.125) / 2) / 2 * IN   # top-to-bottom inset per side
SHEET_R0 = 30.0
WIRE_D = 4.0

def sheet_profile(Hmm, t):
    rc = WIRE_D / 2 + 0.05 + t / 2            # sheet mid-radius around the wire
    C = (-(rc + t / 2), Hmm - (rc + t / 2))
    dcv = -SHEET_INSET
    al = math.radians(20)
    for _ in range(30):                        # solve wall angle so wall meets bottom at dcv
        n = (math.cos(al), -math.sin(al))
        Wp = (C[0] - rc * n[0], C[1] - rc * n[1])
        al = math.atan2(Wp[0] - dcv, Wp[1] - t / 2)
    n = (math.cos(al), -math.sin(al)); Wp = (C[0] - rc * n[0], C[1] - rc * n[1])
    fb = 6.0
    dstart = dcv - fb - 3
    mid = fillet([(dstart, t / 2), (dcv, t / 2), Wp], {1: fb}, 8)
    a0 = math.atan2(Wp[1] - C[1], Wp[0] - C[0])
    curl = arc(C, rc, a0, a0 - math.radians(300), 26)[1:]
    mid = mid + curl
    A = offset(mid, t / 2); B = offset(mid, -t / 2)
    return A + list(reversed(B)), C, math.degrees(al)

def build_sheet(key, M=10):
    lab, Li, Wi, Hi, ga, t = SHEET[key]
    L = Li * IN; W = Wi * IN; Hm = Hi * IN
    a = L / 2; b = W / 2
    prof, C, al = sheet_profile(Hm, t)
    me = Mesh(); sweep_rr(me, prof, a, b, SHEET_R0, M, mat=0)
    wp = [(C[0] + WIRE_D / 2 * math.cos(2 * math.pi * k / 12), C[1] + WIRE_D / 2 * math.sin(2 * math.pi * k / 12)) for k in range(12)]
    sweep_rr(me, wp, a, b, SHEET_R0, M, closed=True, mat=1)
    return me, dict(L=L, W=W, H=Hm, t=t, ga=ga, wall=al, bottom=(L - 2 * SHEET_INSET, W - 2 * SHEET_INSET))

# =====================================================================
#  3. Glass canning jars + two-piece lids
# =====================================================================
MOUTH = {  # band OD, jar mouth ID (McMaster 3231T5x), finish name
    "regular": dict(band=2.75 * IN, mid=2.375 * IN, finish="70-450", nominal=70),
    "wide": dict(band=3.375 * IN, mid=2.9375 * IN, finish="86-450", nominal=86)}
JARS = [  # slug part, mouth, label, glass height mm, body dia mm, oz, source key
    ("regular-half-pint", "regular", "Half-pint (8 oz)", 3.88 * IN, 2.63 * IN, 8, "rm8"),
    ("regular-pint", "regular", "Pint (16 oz)", 5.14 * IN, 3.01 * IN, 16, "rm16"),
    ("regular-quart", "regular", "Quart (32 oz)", 6.5 * IN - 3.0, 3.75 * IN, 32, "rm32"),
    ("wide-half-pint", "wide", "Half-pint (8 oz)", 2.5 * IN, 3.5 * IN, 8, "wm8"),
    ("wide-pint", "wide", "Pint (16 oz)", 4.625 * IN, 3.5 * IN, 16, "wm16"),
    ("wide-quart", "wide", "Quart (32 oz)", 6.5 * IN - 3.0, 3.875 * IN, 32, "wm32")]
THREAD_P = IN / 6      # approx. 6 threads per inch (modelled; see reference note)
THREAD_H = 1.3

def smooth(u): u = max(0, min(1, u)); return u * u * (3 - 2 * u)

def build_jar(mouth, H, Db, N=128):
    mo = MOUTH[mouth]
    T = mo["band"] - 2.0; E = T - 2 * THREAD_H; ID = mo["mid"]
    Rc, Rr, Ri, Rb = T / 2, E / 2, ID / 2, Db / 2
    me = Mesh(); P = THREAD_P
    zf0 = H - 15.0
    hr = 0.11 * Db
    # ---------- outer surface: base centre -> heel -> body -> shoulder ----------
    o = []
    o += [(r, 2.5) for r in (2.0,)]
    o += [(Rb - hr - 6, 2.0), (Rb - hr - 3, 0.0), (Rb - hr, 0.0)]
    o += arc((Rb - hr, hr), hr, -math.pi / 2, 0, 8)[1:]
    sh = max(5.0, min(28.0, abs(Rb - Rr) * 1.5 + 4))
    zsh = zf0 - sh
    for k in range(0, 13):
        u = k / 12; o.append((Rb + (Rr - Rb) * smooth(u), zsh + sh * u))
    rings = []
    rings.append(me.ring(circ(o[0][0], o[0][1], N)))
    for r, z in o[1:]:
        rings.append(me.ring(circ(r, z, N)))
    # ---------- threaded finish ----------
    zs, ze = H - 11.5, H - 2.6
    def prof(f):  # thread section 0..1 over one pitch; 1 = crest
        f = f % 1.0
        if f < 0.18: return 1.0
        if f < 0.45: return 1 - smooth((f - 0.18) / 0.27)
        if f < 0.73: return 0.0
        return smooth((f - 0.73) / 0.27)
    z = zf0 + 0.3; dz = 0.25
    while z < H - 1.7:
        ramp = min(smooth((z - zs) / (0.6 * P)), smooth((ze - z) / (0.6 * P)))
        def rmod(th, z=z, ramp=ramp):
            if ramp <= 0: return Rr
            return Rr + THREAD_H * ramp * prof((z - th / (2 * math.pi) * P) / P)
        rings.append(me.ring(circ(Rr, z, N, rmod)))
        z += dz
    # ---------- rim and inner surface ----------
    rim = [(Rr, H - 1.2), (Rr - 0.4, H - 0.3), (Rr - 1.2, H), (Ri + 1.2, H), (Ri + 0.4, H - 0.3), (Ri, H - 1.5)]
    wall = 2.8; base = 5.5
    inner = [(Ri, zf0 - 1.0)]
    zsh_i = zsh - 1.5
    for k in range(1, 13):
        u = k / 12; inner.append((Ri + (Rb - wall - Ri) * smooth(u), (zf0 - 1.0) + (zsh_i - (zf0 - 1.0)) * u))
    hri = max(2.0, hr - wall * 0.5)
    inner += arc((Rb - wall - hri, base + hri), hri, 0, -math.pi / 2, 8)[1:]
    inner += [((Rb - wall - hri) * 0.5, base + 0.5), (2.0, base + 0.8)]
    for r, z in rim + inner:
        rings.append(me.ring(circ(r, z, N)))
    me.strip(rings, mat=0)
    me.apex(rings[0], (0, 0, 2.5), 0)
    me.apex(rings[-1], (0, 0, base + 0.8), 0)
    # inner volume to brim
    vol = 0.0; seq = [(Ri, H - 1.5)] + inner
    seq = list(reversed(seq))
    for (r0, z0), (r1, z1) in zip(seq, seq[1:]):
        vol += math.pi * 0.5 * (r0 * r0 + r1 * r1) * (z1 - z0)
    # ---------- flat lid (tinplate + sealing compound ring) ----------
    z0 = H + 0.05
    rp = Ri - 4.0; Rl = Rc - 0.5
    lid = [(rp, z0 + 1.2), (rp + 1.5, z0 + 0.6), (Rl - 1.0, z0 + 0.6), (Rl, z0 - 0.2), (Rl, z0 - 1.0),
           (Rl - 0.4, z0 - 1.0), (Rl - 0.4, z0 + 0.2), (Rr + 0.3, z0 + 0.2), (Rr, z0), (Ri - 0.3, z0),
           (Ri - 0.6, z0 + 0.2), (rp + 1.2, z0 + 0.2), (rp - 0.4, z0 + 0.8)]
    lr = [me.ring(circ(r, z, N)) for r, z in lid]
    for i in range(len(lr) - 1):
        r0_, z0_ = lid[i]; r1_, z1_ = lid[i + 1]
        comp = (z0_ <= z0 + 0.21 and z1_ <= z0 + 0.21 and min(r0_, r1_) >= Ri - 0.7 and max(r0_, r1_) <= Rr + 0.4)
        me.strip([lr[i], lr[i + 1]], mat=2 if comp else 1)
    me.apex(lr[0], (0, 0, z0 + 1.2), 1)
    me.apex(lr[-1], (0, 0, z0 + 0.8), 1)
    # ---------- screw band (knurled skirt) ----------
    hb = 13.0; rin = Ri - 2.0; Rbd = mo["band"] / 2; zt = z0 + 1.35; zl = z0 + 0.65
    knurl = lambda th: Rbd + 0.18 * math.cos(th * N / 2)
    band = [(rin, zl), (rin, zt - 0.2), (rin + 0.3, zt), (Rbd - 1.0, zt), (Rbd, zt - 1.0, True),
            (Rbd, zt - hb + 1.0, True), (Rbd - 0.6, zt - hb), (Rc + 0.15, zt - hb), (Rc + 0.15, zl - 0.3),
            (Rc - 0.6, zl)]
    br = []
    for p in band:
        if len(p) == 3: br.append(me.ring(circ(p[0], p[1], N, knurl)))
        else: br.append(me.ring(circ(p[0], p[1], N)))
    me.strip(br, closed=True, mat=1)
    return me, dict(T=T, E=E, ID=ID, band=mo["band"], H=H, Db=Db, cap_ml=vol / 1000.0, overall=zt)

# =====================================================================
#  sources
# =====================================================================
S_GN = {
    "blanco": {"label": "Blanco GN containers catalogue - outer size, clear opening (Lichte Weite), depths, capacities", "url": "https://www.esmeyer-shop.de/out/pictures/wysiwigpro/blanco-gn-behaelter-d.pdf"},
    "wiki": {"label": "Wikipedia - Gastronorm sizes (EN 631-1)", "url": "https://en.wikipedia.org/wiki/Gastronorm"},
    "ggm23": {"label": "GGM Gastro - stainless GN 2/3 pans 20/40/200 mm", "url": "https://www.ggmgastro.com/en-ie-eur/kitchenware/basic-equipment/gastronomy-food-ice-cream-und-dough-containers/gn-container/gn-container-stainless-steel/gn-2-3"},
    "ggm14": {"label": "GGM Gastro - stainless GN 1/4 pan, 40 mm, 162 x 265 mm", "url": "https://www.ggmgastro.com/en-gb-gbp/1-piece-stainless-steel-gastronorm-pan-gn-1-4-height-40-mm-gbh1440"},
    "ggm13": {"label": "GGM Gastro - stainless GN 1/3 pan, 40 mm", "url": "https://www.ggmgastro.com/en-gb-gbp/1-piece-stainless-steel-gastronorm-pan-gn-1-3-height-40-mm-gbh1340"},
    "ggm1320": {"label": "GGM Gastro - stainless GN 1/3 pan, 20 mm", "url": "https://www.ggmgastro.com/en-gb-eur/1-piece-stainless-steel-gastronorm-pan-gn-1-3-height-20-mm-gbh1320"},
    "gl16": {"label": "Gastroland - GN 1/6 stainless tray, 40 mm", "url": "https://gastroland.fr/en/gn-1-6-stainless-steel-gastro-tray/204-gn-1-6-stainless-steel-gastronorm-tray-full-h-40-mm-3701666002830.html"},
    "steph": {"label": "Stephensons - stainless gastronorm range (incl. GN 1/9 150 mm)", "url": "https://www.stephensons.com/kitchen-equipment/gastronorm/stainless-steel-gastronorm"},
}
S_SHEET = {
    "full": [{"label": "KaTom - full size bun/sheet pan 17 3/4 x 25 5/8 in, 18 ga aluminium", "url": "https://www.katom.com/241-SP182618.html"},
             {"label": "WebstaurantStore - wire-in-rim full sheet pan 18 x 26 in, 18 ga", "url": "https://www.webstaurantstore.com/bakers-lane-full-size-18-gauge-18-x-26-wire-in-rim-aluminum-bun-pan-sheet-pan/176BUNFULL18.html"}],
    "half": [{"label": "WebstaurantStore - half size 18 ga wire-in-rim pan, 12 7/8 x 17 3/4 in", "url": "https://www.webstaurantstore.com/chicago-metallic-40850-half-size-18-gauge-aluminum-sheet-pan-wire-in-rim-13-x-18/32640850.html"},
             {"label": "WebstaurantStore - half size 18 ga, galvanized rod in beaded rim, 1 in high", "url": "https://www.webstaurantstore.com/vollrath-5303-wear-ever-heavy-duty-half-size-aluminum-bun-sheet-pan-18-gauge-wire-in-rim-13-x-18/9365303.html"}],
    "quarter": [{"label": "WebstaurantStore - quarter size 9 1/2 x 13 x 1 in, bottom 8 1/8 x 11 3/4 in, 19 ga", "url": "https://www.webstaurantstore.com/quarter-size-19-gauge-wire-in-rim-aluminum-bun-sheet-pan/407BUNQRTR.html"}],
}
S_JAR = {
    "mc": {"label": "McMaster-Carr - canning jars: lid OD 2 3/4 / 3 3/8 in, mouth ID 2 3/8 / 2 15/16 in, sizes", "url": "https://www.mcmaster.com/products/mason-jars/"},
    "rm8": {"label": "Uline spec sheet - 8 oz jar, 70-450 finish, 3.88 in H x 2.63 in dia", "url": "https://img.uline.com/is/content/uline/RS-17490pdf"},
    "rm16": {"label": "Uline spec sheet - 16 oz jar, 70-450 finish, 5.14 in H x 3.01 in dia", "url": "https://img.uline.com/is/content/uline/RS-17491pdf"},
    "wm8": {"label": "Uline - 8 oz wide-mouth canning jar, 2 1/2 in H (2 5/8 with lid)", "url": "https://www.uline.com/Product/Detail/S-19401/Canning-Jars/Ball-Wide-Mouth-Canning-Jars-8-oz"},
    "wm16": {"label": "Uline - 16 oz wide-mouth canning jar, 4 5/8 in H (4 3/4 with lid)", "url": "https://www.uline.com/product/detail/s-19402/jars-jugs-and-bottles/16-oz-wide-mouth-canning-jars"},
    "wm32": {"label": "WebstaurantStore - 32 oz wide-mouth quart: 6 1/2 in H, max dia 3 7/8 in", "url": "https://www.webstaurantstore.com/choice-32-oz-quart-wide-mouth-glass-canning-mason-jar-with-silver-metal-lid-and-band-pack/40732OZWMCJ.html"},
}
S_JAR["rm32"] = S_JAR["mc"]

def gn_sources(size, H):
    s = [S_GN["blanco"], S_GN["wiki"]]
    extra = {("2/3", 20): "ggm23", ("2/3", 40): "ggm23", ("1/4", 40): "ggm14", ("1/3", 40): "ggm13",
             ("1/3", 20): "ggm1320", ("1/6", 40): "gl16", ("1/9", 150): "steph"}.get((size, H))
    if extra: s.append(S_GN[extra])
    return s

# =====================================================================
#  Blender part
# =====================================================================
def to_object(me, name, mats):
    import bpy, bmesh
    bm = bmesh.new()
    V = [bm.verts.new((x * 0.001, y * 0.001, z * 0.001)) for (x, y, z) in me.v]
    for f, mi in zip(me.f, me.m):
        face = bm.faces.new([V[i] for i in f]); face.material_index = mi
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    man = all(e.is_manifold for e in bm.edges)
    mesh = bpy.data.meshes.new(name); bm.to_mesh(mesh); bm.free()
    o = bpy.data.objects.new(name, mesh); bpy.context.scene.collection.objects.link(o)
    for m in mats: mesh.materials.append(m)
    for p in mesh.polygons: p.use_smooth = True
    try: mesh.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o, man

def glass_material():
    import bpy
    m = bpy.data.materials.get("SodaLimeGlass")
    if m: return m
    m = bpy.data.materials.new("SodaLimeGlass"); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.90, 0.97, 0.94, 1)
    b.inputs["Roughness"].default_value = 0.03
    b.inputs["IOR"].default_value = 1.52
    for k in ("Transmission Weight", "Transmission"):
        if k in b.inputs: b.inputs[k].default_value = 1.0; break
    return m

def main():
    import bpy
    G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
    G['gpu_setup']()
    mat = G['material']
    m_ss = mat("SatinStainless18_10", (0.63, 0.62, 0.60), 1.0, 0.30)
    m_al = mat("SheetAluminium3004", (0.82, 0.82, 0.81), 1.0, 0.36)
    m_wire = mat("GalvanizedWire", (0.55, 0.56, 0.57), 1.0, 0.45)
    m_tin = mat("TinplateSteel", (0.78, 0.78, 0.77), 1.0, 0.22)
    m_comp = mat("PlastisolCompound", (0.55, 0.20, 0.10), 0.0, 0.6)
    m_glass = glass_material()
    only = os.environ.get("BTL_ONLY", "")
    entries = []; report = []
    t0 = time.time()

    sc = bpy.context.scene; bd = bpy.data.objects.get("Backdrop")
    bd_scale = tuple(bd.scale) if bd else None
    print("CAM clip_end", sc.camera.data.clip_end, "backdrop dims", tuple(bd.dimensions) if bd else None)
    def out(o, slug, elev, azim):
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        size = max(o.dimensions)
        sc.camera.data.clip_end = 1000.0
        if bd is not None:   # grow the sweep for objects bigger than the studio was laid out for
            k = max(1.0, size / 0.12)
            bd.scale = tuple(s * k for s in bd_scale)
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=elev, azim=azim)
        if bd is not None: bd.scale = bd_scale

    # ---- GN pans
    for size, depths in GN_DEPTHS.items():
        for H in depths:
            slug = "kitchen-gn-%s-%d" % (size.replace("/", "-"), H)
            if only and not any(x in slug for x in only.split(",")): continue
            G['clear_scene_objects']()
            me, info = build_gn(size, H)
            o, man = to_object(me, slug, [m_ss])
            out(o, slug, 30, -35)
            tr = G['tri_count'](o); report.append((slug, tr, man))
            cap = GN_CAP.get((size, H))
            specs = [["GN size", "GN " + size], ["Outer size (rim)", "%d x %d mm" % (info["L"], info["W"])],
                     ["Depth", "%d mm" % H], ["Clear opening", "%d x %d mm" % info["open"]],
                     ["Flange", "12.5 mm, rolled-under bead"], ["Sheet", "0.8 mm stainless 18/10"],
                     ["Brim volume (model)", "%.2f L" % info["brim_l"]]]
            if cap: specs.append(["Nominal capacity (catalogue)", "%.1f L" % cap])
            if H >= 40: specs.append(["Stacking shoulder", "yes (anti-jam, from 40 mm deep)"])
            specs.append(["Origin", "Bottom centre"])
            entries.append({
                "slug": slug, "name": "GN %s gastronorm pan, %d mm deep" % (size, H),
                "family": "Gastronorm pans", "standard": "EN 631-1 (Gastronorm)", "category": "Kitchen",
                "key": "GN %s - %d x %d x %d mm - 0.8 mm stainless" % (size, info["L"], info["W"], H),
                "keywords": "gastronorm gn %s %dmm hotel pan steam table pan bain marie stainless en 631" % (size, H),
                "summary": "Stainless steel Gastronorm container, GN %s, %d mm deep. Modelled as a 0.8 mm sheet with the 12.5 mm flat flange and rolled-under bead, %sgently drafted walls (4 deg), radiused plan corners and a radiused bottom edge." % (size, H, "anti-jam stacking shoulder, " if H >= 40 else ""),
                "specs": specs, "tris": tr, "glb": "models/%s.glb" % slug, "thumb": "thumbs/%s.jpg" % slug,
                "orbit": "30deg 60deg auto", "sources": gn_sources(size, H),
                "reference": "EN 631-1 outer sizes; clear opening (outer - 25 mm), depth range and capacities from the Blanco GN catalogue; sheet 0.8 mm per Tournus. Wall draft, corner and bead radii are approximations chosen to match the catalogue capacities.",
            })
    # ---- sheet pans
    for key in SHEET:
        slug = "kitchen-sheet-pan-%s" % key
        if only and not any(x in slug for x in only.split(",")): continue
        G['clear_scene_objects']()
        me, info = build_sheet(key)
        o, man = to_object(me, slug, [m_al, m_wire])
        out(o, slug, 38, -32)
        tr = G['tri_count'](o); report.append((slug, tr, man))
        lab = SHEET[key][0]
        entries.append({
            "slug": slug, "name": "%s sheet pan, aluminium, wire-in-rim" % lab,
            "family": "Sheet pans (US bun pans)", "standard": "US foodservice sheet-pan sizes (full 18x26, half 13x18, quarter 9x13 in nominal)",
            "category": "Kitchen",
            "key": "%s - %.3g x %.4g x %g in - %d ga aluminium" % (lab, SHEET[key][1], SHEET[key][2], SHEET[key][3], info["ga"]),
            "keywords": "sheet pan bun pan %s size baking tray aluminum wire in rim rolled rim commercial" % key,
            "summary": "%s-size commercial aluminium sheet pan with flared sides and a beaded rim rolled around a steel reinforcing wire (the wire is modelled inside the curl)." % lab,
            "specs": [["Size", lab], ["Outer (rim)", "%g x %g in (%.0f x %.0f mm)" % (SHEET[key][1], SHEET[key][2], info["L"], info["W"])],
                      ["Height", "%g in (%.1f mm)" % (SHEET[key][3], info["H"])],
                      ["Bottom", "%.0f x %.0f mm" % info["bottom"]], ["Gauge", "%d ga (%.2f mm)" % (info["ga"], info["t"])],
                      ["Rim", "Beaded, rolled around %.0f mm steel wire" % WIRE_D], ["Side flare", "%.0f deg from vertical" % info["wall"]],
                      ["Origin", "Bottom centre"]],
            "tris": tr, "glb": "models/%s.glb" % slug, "thumb": "thumbs/%s.jpg" % slug,
            "orbit": "30deg 55deg auto", "sources": S_SHEET[key],
            "reference": "Outer sizes and gauge from distributor spec pages; top-to-bottom inset from the quarter pan's published bottom size (11 3/4 x 8 1/8 in), applied to all three. Wire diameter and corner radius are approximations.",
        })
    # ---- jars
    for part, mouth, lab, H, Db, oz, sk in JARS:
        slug = "kitchen-canning-jar-" + part
        if only and not any(x in slug for x in only.split(",")): continue
        G['clear_scene_objects']()
        me, info = build_jar(mouth, H, Db)
        o, man = to_object(me, slug, [m_glass, m_tin, m_comp])
        out(o, slug, 18, -30)
        tr = G['tri_count'](o); report.append((slug, tr, man))
        mo = MOUTH[mouth]
        srcs = [S_JAR[sk]] + ([S_JAR["mc"]] if sk != "rm32" else [])
        entries.append({
            "slug": slug, "name": "%s-mouth canning jar, %s, with lid and band" % (mouth.capitalize(), lab.lower()),
            "family": "Glass canning jars", "standard": "%s threaded jar finish (%d mm closures), two-piece lid" % (mo["finish"], mo["nominal"]),
            "category": "Kitchen",
            "key": "%s %d oz - %.0f mm tall x %.0f mm dia - %d mm band" % (mouth.capitalize(), oz, info["overall"], Db, mo["nominal"]),
            "keywords": "canning jar mason jar %s mouth %s %d oz glass preserving jar lid band %s" % (mouth, lab.lower(), oz, mo["finish"]),
            "summary": "Plain (unembossed) soda-lime glass canning jar, %s mouth, %s, with a helical continuous-thread finish, a flat tinplate lid with sealing-compound ring and a knurled screw band." % (mouth, lab.lower()),
            "specs": [["Capacity", "%d US fl oz nominal (model brim %.0f ml)" % (oz, info["cap_ml"])],
                      ["Glass height", "%.1f mm (%.2f in)" % (H, H / IN)], ["Body diameter", "%.1f mm (%.2f in)" % (Db, Db / IN)],
                      ["Finish", mo["finish"]], ["Band OD", "%.1f mm" % mo["band"]], ["Mouth ID", "%.1f mm" % info["ID"]],
                      ["Glass thread", "approx. 6 TPI, 1.3 mm deep, ~2 turns"], ["Lid", "Flat tinplate disc + plastisol sealing ring"],
                      ["Origin", "Bottom centre"]],
            "tris": tr, "glb": "models/%s.glb" % slug, "thumb": "thumbs/%s.jpg" % slug,
            "orbit": "15deg 75deg auto", "sources": srcs,
            "reference": "Height and diameter from distributor spec sheets; band OD and mouth ID from McMaster-Carr. Thread pitch/depth, glass wall thickness and shoulder shape are approximations (no published 450-finish drawing found).",
        })
        print("JAR", slug, info)
    name = NAME + ("-partial" if only else "")
    if not only:
        G['save_catalog']("kitchen-standard", entries)
    G['mark_done'](name, {"ok": True, "count": len(entries), "secs": round(time.time() - t0, 1),
                          "report": report})

if __name__ == "__main__":
    try:
        import bpy  # noqa
        try:
            main()
        except Exception:
            import bpy
            G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
            nm = NAME + ("-partial" if os.environ.get("BTL_ONLY") else "")
            G['mark_done'](nm, {"ok": False, "error": traceback.format_exc()})
            raise
    except ImportError:
        pass
