"""Built to Last — cutting tools family ("cutting-" prefix).

DIN 338 type N jobber twist drills, DIN 371 / DIN 376 spiral-point machine taps,
DIN 6527 L four-flute solid-carbide end mills.  Geometry is built in pure Python
(mm), welded, checked for closed 2-manifold topology, then handed to Blender.
Tools stand with the cutting tip at z=0 and the shank toward +z.
"""
import math, os, sys, json
try:
    import bpy  # noqa
    IN_BLENDER = (os.name == "nt")
except Exception:
    IN_BLENDER = False

# ----------------------------------------------------------------- tables (mm)
# DIN 338 jobber series: d: (l1 overall, l2 flute)
DRILLS = [(1, 34, 12), (1.5, 40, 18), (2, 49, 24), (2.5, 57, 30), (3, 61, 33), (3.3, 65, 36),
          (4, 75, 43), (4.2, 75, 43), (5, 86, 52), (6, 93, 57), (6.8, 109, 69), (8, 117, 75),
          (8.5, 117, 75), (10, 133, 87), (10.2, 133, 87), (12, 151, 101), (13, 151, 101)]
TAP_DRILL_FOR = {2.5: "M3", 3.3: "M4", 4.2: "M5", 5: "M6", 6.8: "M8", 8.5: "M10", 10.2: "M12"}
# taps: d: (P, l1, l2 thread length, d1 shank, a square, l square, standard)
TAPS = [(3, 0.5, 56, 9, 3.5, 2.7, 5, "DIN 371"), (4, 0.7, 63, 12, 4.5, 3.4, 6, "DIN 371"),
        (5, 0.8, 70, 13, 6.0, 4.9, 8, "DIN 371"), (6, 1.0, 80, 15, 6.0, 4.9, 8, "DIN 371"),
        (8, 1.25, 90, 18, 8.0, 6.2, 9, "DIN 371"), (10, 1.5, 100, 20, 10.0, 8.0, 11, "DIN 371"),
        (12, 1.75, 110, 23, 9.0, 7.0, 10, "DIN 376")]
TAP_DRILL = {3: 2.5, 4: 3.3, 5: 4.2, 6: 5.0, 8: 6.8, 10: 8.5, 12: 10.2}
# DIN 6527 L end mills: d1: (d2 shank, l1, l2 cut, shank length (DIN 6535 HA), corner chamfer)
ENDMILLS = [(3, 6, 57, 8, 36, 0.13), (4, 6, 57, 11, 36, 0.13), (6, 6, 57, 13, 36, 0.1),
            (8, 8, 63, 19, 36, 0.2), (10, 10, 72, 22, 40, 0.3), (12, 12, 83, 26, 45, 0.3)]

SRC = {
    "din338": [{"label": "RS / Rapid datasheet — DIN 338 jobber drill table (l1, l2 per diameter)",
                "url": "https://static.rapidonline.com/pdf/06-4891_v1.pdf"},
               {"label": "Hoffmann Group — HSS jobber drill DIN 338 type N (118° point, 34/12 mm for Ø1)",
                "url": "https://www.hoffmann-group.com/MY/en/hmy/Mono-machining/HSS-drills/HSS-jobber-drill-Precision-roll-forged-N/p/114020"}],
    "tap": [{"label": "RUKO catalogue (Farnell datasheet) — DIN 371 / DIN 376 form B machine taps, L1/L2/shank",
             "url": "https://www.farnell.com/datasheets/2787589.pdf"},
            {"label": "Threading Tools Guide — tap shank diameter × square (DIN 371 / DIN 376), DIN 10 squares",
             "url": "https://threadingtoolsguide.com/en/blog/which-tool-holder-is-suitable-for-which-tap"}],
    "em": [{"label": "Hoffmann Group — solid carbide end mill DIN 6527 Ø6 (57/13 mm, 30° helix, recess Ø5.8, 0.1 mm chamfer)",
            "url": "https://cdn.hoffmann-group.com/dsh/en-GB/dsh_en-gb_664410.pdf"},
           {"label": "Hoffmann Group — DIN 6527 end mill Ø12 (83/26 mm, 0.3 mm chamfer); same series Ø3/8/10",
            "url": "https://www.hoffmann-group.com/US/en/hus/p/202299-12"},
           {"label": "Fabory — end mill DIN 6527 L Ø4, 4 flutes (shank 6, 57/11 mm)",
            "url": "https://www.fabory.com/en/promat-end-mill-din-6527-l-type-nf-nominal-diameter-4-mm/p/0H565080"}],
}

def fmt(x): return "%g" % x
def sstep(t):
    t = min(1.0, max(0.0, t)); return t * t * (3 - 2 * t)
def lin(a, b, n):
    return [a + (b - a) * i / (n - 1) for i in range(n)] if n > 1 else [a]

# ----------------------------------------------------------------- mesh core
class Mesh:
    def __init__(self):
        self.v = []; self.f = []; self.key = {}
    def add(self, p):
        k = (round(p[0] * 1e5), round(p[1] * 1e5), round(p[2] * 1e5))
        i = self.key.get(k)
        if i is None:
            i = len(self.v); self.v.append(tuple(p)); self.key[k] = i
        return i
    def face(self, idx):
        out = []
        for i in idx:
            if not out or out[-1] != i: out.append(i)
        while len(out) > 1 and out[0] == out[-1]: out.pop()
        if len(set(out)) == len(out) and len(out) >= 3: self.f.append(out)

    def cleanup(self):
        # drop duplicate faces (same vertex set) pairwise — both copies are degenerate slivers
        seen = {}
        for i, f in enumerate(self.f):
            seen.setdefault(tuple(sorted(f)), []).append(i)
        drop = set()
        for k, l in seen.items():
            if len(l) > 1: drop.update(l)
        self.f = [f for i, f in enumerate(self.f) if i not in drop]
        used = sorted({i for f in self.f for i in f})
        remap = {o: n for n, o in enumerate(used)}
        self.v = [self.v[o] for o in used]
        self.f = [[remap[i] for i in f] for f in self.f]

    def check(self):
        E = {}
        for fi, f in enumerate(self.f):
            for a, b in zip(f, f[1:] + f[:1]):
                E.setdefault((min(a, b), max(a, b)), []).append(fi)
        bad = sum(1 for l in E.values() if len(l) != 2)
        return bad, len(E)

    def orient(self):
        """Make winding consistent (BFS) and outward (positive signed volume)."""
        E = {}
        for fi, f in enumerate(self.f):
            for a, b in zip(f, f[1:] + f[:1]):
                E.setdefault((min(a, b), max(a, b)), []).append(fi)
        done = [False] * len(self.f)
        for s in range(len(self.f)):
            if done[s]: continue
            done[s] = True; st = [s]
            while st:
                fi = st.pop(); f = self.f[fi]
                for a, b in zip(f, f[1:] + f[:1]):
                    for g in E[(min(a, b), max(a, b))]:
                        if g == fi or done[g]: continue
                        h = self.f[g]
                        same = any(x == a and y == b for x, y in zip(h, h[1:] + h[:1]))
                        if same: self.f[g] = h[::-1]
                        done[g] = True; st.append(g)
        vol = 0.0
        for f in self.f:
            p0 = self.v[f[0]]
            for i in range(1, len(f) - 1):
                p1 = self.v[f[i]]; p2 = self.v[f[i + 1]]
                vol += (p0[0] * (p1[1] * p2[2] - p1[2] * p2[1]) - p0[1] * (p1[0] * p2[2] - p1[2] * p2[0])
                        + p0[2] * (p1[0] * p2[1] - p1[1] * p2[0])) / 6
        if vol < 0: self.f = [f[::-1] for f in self.f]
        return abs(vol)

    def tris(self): return sum(len(f) - 2 for f in self.f)

def column_grid(m, cols):
    """cols: list (around the axis) of equal-length point lists; ends may be shared poles."""
    n = len(cols); M = len(cols[0])
    I = [[m.add(p) for p in c] for c in cols]
    for i in range(M - 1):
        for j in range(n):
            k = (j + 1) % n
            m.face([I[j][i], I[k][i], I[k][i + 1], I[j][i + 1]])

def pol(r, th, z): return (r * math.cos(th), r * math.sin(th), z)

def dense_angles(angles, maxgap):
    a = sorted(x % (2 * math.pi) for x in angles)
    out = []
    for x in a:
        if not out or x - out[-1] > 1e-4: out.append(x)
    if 2 * math.pi - out[-1] + out[0] < 1e-4: out.pop()
    res = []
    for i, x in enumerate(out):
        y = out[(i + 1) % len(out)] + (2 * math.pi if i == len(out) - 1 else 0)
        res.append(x)
        n = int(math.ceil((y - x) / maxgap))
        for q in range(1, n): res.append(x + (y - x) * q / n)
    return [x % (2 * math.pi) for x in res]

# ----------------------------------------------------------------- twist drill
def build_drill(d, l1, l2):
    R = d / 2; hw = 0.09 * d                      # web 0.18 d
    c = 0.02 * d + 0.01                            # body clearance (radial)
    mw = 0.075 * d + 0.05; am = mw / R             # margin width
    aL = math.radians(70); al = math.acos(hw / R); phn = math.pi - al
    k0 = 1 / math.tan(math.radians(59)); tr = math.tan(math.radians(12))
    beta = math.radians(30); ch = R / math.tan(beta)   # helix: theta = z / ch
    # material-frame columns over one half
    half = []
    for t in lin(0, 1, 15)[:-1]:                   # lip (straight cutting face)
        psi = al * (1 - (1 - t) ** 1.8); half.append(("lip", phn + psi))
    for u in lin(0, 1, 11)[1:-1]:                  # heel
        s = 1 - (1 - u) ** 1.8; half.append(("heel", phn - s * (phn - aL)))
    for a in lin(aL, am + math.radians(1.5), 7): half.append(("clr", a))
    half += [("mar", am), ("mar", am / 2), ("mar", 0.0)]
    cols_def = [(kind, a) for kind, a in half] + [(kind, a + math.pi) for kind, a in half]
    cols_def.sort(key=lambda x: x[1])

    def body(kind, ph):
        p = ph % math.pi
        if kind == "mar": return R
        if kind == "clr": return R - c
        if kind == "heel":
            s = (phn - p) / (phn - aL); f = 0.6 * (1 - math.sqrt(max(0, 1 - s * s))) + 0.4 * s * s
            return hw + (R - c - hw) * f
        return min(R, hw / math.cos(p - phn))
    def kpt(kind, ph):
        p = ph % math.pi
        if kind in ("mar", "clr"): return k0 + tr * p
        if kind == "heel": return k0 + tr * aL * sstep((p - phn) / (aL - phn))
        return k0
    zs0 = R * k0
    zs = R * (k0 + tr * aL) + 0.15 * d
    Lr = 0.8 * d
    dz = ch * math.radians(4)
    nh = max(4, int(math.ceil((l2 - Lr - zs) / dz)))
    zh = lin(zs, l2 - Lr, nh + 1)[1:]
    zr = lin(l2 - Lr, l2, 7)[1:]
    chs = 0.04 * d + 0.05
    cols = []
    for kind, ph in cols_def:
        rm = body(kind, ph); k = kpt(kind, ph); zm = rm * k
        pts = [(0.0, 0.0)]
        for q in (0.2, 0.4, 0.6, 0.8, 1.0): pts.append((rm * q, rm * q * k))
        for z in lin(zm, zs, 4)[1:]: pts.append((rm, z))
        for z in zh: pts.append((rm, z))
        for z in zr:
            t = sstep((z - (l2 - Lr)) / Lr)
            pts.append((R if kind == "mar" else max(rm, hw + (R - c - hw) * t), z))
        pts += [(R, l2 + c), (R, l1 - chs), (R - chs, l1), (0.0, l1)]
        col = []
        for r, z in pts:
            th = ph + min(max(z - zs0, 0.0), l2 - zs0) / ch
            col.append(pol(r, th, z))
        cols.append(col)
    m = Mesh(); column_grid(m, cols); m.cleanup()
    info = dict(web=2 * hw, margin=mw, lead=2 * math.pi * ch)
    return m, info

# ----------------------------------------------------------------- end mill
def build_endmill(d, dsh, l1, l2, lsh, chm):
    R = d / 2; Rs = dsh / 2; core = 0.29 * d
    a1 = 0.05 * d / R; aL = math.radians(22); eps = math.radians(0.4); sec = math.pi / 2
    t1 = math.tan(math.radians(8)); t2 = math.tan(math.radians(15))
    dish = math.tan(math.radians(2)); te = math.tan(math.radians(8))
    ch = R / math.tan(math.radians(30))
    r_a1 = R - R * a1 * t1; r_hl = r_a1 - R * (aL - a1) * t2
    one = [("p", 0.0), ("p", a1 / 2), ("p", a1)]
    for a in lin(a1, aL, 5)[1:]: one.append(("s", a))
    for u in lin(0, 1, 16)[1:]:
        one.append(("f", aL + (sec - eps - aL) * u))
    cols_def = [(k, a + q * sec) for q in range(4) for k, a in one]
    def body(kind, ph):
        p = ph % sec
        if kind == "p": return R - R * p * t1
        if kind == "s": return r_a1 - R * (p - a1) * t2
        s = (p - aL) / (sec - eps - aL)
        return core + (r_hl - core) * max(0.0, math.cos(s * math.pi / 2)) ** 1.6
    def u_rel(kind, ph):
        p = ph % sec
        if kind in ("p", "s"): return p
        s = (p - aL) / (sec - eps - aL); return aL * (1 - sstep(s))
    def zend(r, kind, ph): return (R - r) * dish + r * te * u_rel(kind, ph)
    rneck = 0.967 * R if dsh <= d + 1e-9 else 0.95 * R
    Lr = 0.35 * d
    zov = l1 - lsh                                  # overhang (shank begins)
    ang = math.radians(30) if Rs - rneck > 0.2 else math.radians(45)
    zcone = zov - (Rs - rneck) / math.tan(ang)
    zs = max(zend(R, k, a) for k, a in cols_def) + 0.25 + chm
    dz = ch * math.radians(4)
    nh = max(3, int(math.ceil((l2 - Lr - zs) / dz)))
    zh = lin(zs, l2 - Lr, nh + 1)[1:]
    zr = lin(l2 - Lr, l2, 6)[1:]
    chs = 0.04 * dsh + 0.2
    cols = []
    for kind, ph in cols_def:
        rm = body(kind, ph)
        c = chm * min(1.0, max(0.15, (rm - 0.8 * R) / (0.15 * R)))
        rA = rm - c; zA = zend(rA, kind, ph)
        pts = [(0.0, zend(0, kind, ph))]
        for q in (0.25, 0.5, 0.75, 1.0): pts.append((rA * q, zend(rA * q, kind, ph)))
        pts.append((rm, zA + c))
        for z in lin(zA + c, zs, 4)[1:]: pts.append((rm, z))
        for z in zh: pts.append((rm, z))
        for z in zr:
            t = sstep((z - (l2 - Lr)) / Lr)
            pts.append((max(rm, core + (min(R, rneck + 0.02 * d) - core) * t) if kind == "f" else rm, z))
        pts += [(rneck, l2 + max(0.05, (R - rneck) * 1.2 + 0.02 * d)), (rneck, zcone), (Rs, zov),
                (Rs, l1 - chs), (Rs - chs, l1), (0.0, l1)]
        col = []
        for r, z in pts:
            th = ph + min(max(z, 0.0), l2) / ch
            col.append(pol(r, th, z))
        cols.append(col)
    m = Mesh(); column_grid(m, cols); m.cleanup()
    return m, dict(core=2 * core, neck=2 * rneck, lead=2 * math.pi * ch)

# ----------------------------------------------------------------- machine tap
PH = (0.0, 1 / 8, 7 / 16, 11 / 16)

def build_tap(dn, P, l1, l2, d1, a, lsq):
    d = dn; R = d / 2; H = 0.866025 * P
    rmaj = R; rmin = R - 5 * H / 8
    prof = (rmaj, rmaj, rmin, rmin)
    rc0 = R - 0.65 * P; Lc = 4.5 * P               # form B chamfer: 4.5 threads
    core = 0.22 * d; NF = 3; sec = 2 * math.pi / NF
    aL = math.radians(55); eps = math.radians(0.5)
    GN = math.radians(26); ramp = math.radians(7); Lsp = Lc + 2.5 * P
    Rbig = 1.12 * R
    # columns
    ang = []
    for q in range(NF):
        b = q * sec
        ang += [b + x for x in lin(0, aL, 29)]
        ang += [b + aL + (sec - eps - aL) * u for u in lin(0, 1, 17)[1:]]
    R1 = d1 / 2; ac = math.acos(min(1.0, a / d1))
    for q in range(4):
        n = q * math.pi / 2 + math.radians(15)
        ang += [n, n - ac, n + ac, n + math.pi / 4]
    thetas = dense_angles(ang, math.radians(3.5))
    sqn = math.radians(15)

    def flute(th, z):
        p = th % sec
        if p > sec - eps - 1e-9: return core
        if p > aL:
            s = (p - aL) / (sec - eps - aL)
            return core + (Rbig - core) * max(0.0, math.cos(s * math.pi / 2)) ** 1.6
        g = GN * (1 - z / Lsp) if z < Lsp else -1.0
        if g < 0: return 9e9
        return core + (Rbig - core) * 2.0 * min(1.0, max(0.0, (p - g) / ramp))
    def rthread(z, k):
        r = prof[k]
        r = min(r, rc0 + (rmaj - rc0) * z / Lc)
        u = (z - (l2 - 1.5 * P)) / (1.5 * P)
        if u > 0: r = rmin + (r - rmin) * (1 - sstep(u))
        return r
    def rfun(z, k, th): return min(rthread(z, k), flute(th, z))

    m = Mesh()
    t0 = -2; t1 = int(math.ceil(l2 / P)) + 2
    rows = [(t, k) for t in range(t0, t1) for k in range(4)]
    N = len(thetas)
    V = []
    for (t, k) in rows:
        row = []
        for th in thetas:
            z = (t + PH[k] + th / (2 * math.pi)) * P
            zc = min(max(z, 0.0), l2)
            row.append(m.add(pol(rfun(zc, k, th), th, zc)))
        V.append(row)
    for i in range(len(V) - 5):
        for j in range(N):
            a_ = V[i][j]; b_ = V[i + 1][j]
            if j < N - 1: c_ = V[i + 1][j + 1]; d_ = V[i][j + 1]
            else: c_ = V[i + 5][0]; d_ = V[i + 4][0]
            m.face([a_, d_, c_, b_])
    bot = [m.add(pol(rfun(0.0, 0, th), th, 0.0)) for th in thetas]
    top = [m.add(pol(rfun(l2, 0, th), th, l2)) for th in thetas]
    # tip face
    cpt = m.add((0.0, 0.0, 0.0))
    for j in range(N): m.face([bot[j], bot[(j + 1) % N], cpt])
    # neck / shank / square
    rN = min(rmin * 0.97, R1)
    zfe = l2 + 0.35 * l2; zfr = zfe + 0.4 * d
    zc0 = max(zfr + 0.5, 1.75 * l2)
    def sq(th):
        loc = ((th - sqn + math.pi / 4) % (math.pi / 2)) - math.pi / 4
        return min(R1, (a / 2) / math.cos(loc))
    rings = []
    rings.append(lambda th: (min(rN, flute(th, 99)), l2 + (rmin - rN) + 0.05))
    rings.append(lambda th: (min(rN, flute(th, 99)), zfe))
    for t in lin(0, 1, 6)[1:]:
        rings.append(lambda th, t=t: (min(rN, max(flute(th, 99), core + (rN - core) * sstep(t))), zfe + (zfr - zfe) * t))
    zsh = zc0
    if R1 > rN + 1e-6:
        rings.append(lambda th: (rN, zc0))
        zsh = zc0 + (R1 - rN) / math.tan(math.radians(30))
    zsq = l1 - lsq; chq = 0.06 * a + 0.1
    rings += [lambda th: (R1, zsh), lambda th: (R1, zsq), lambda th: (sq(th), zsq + 0.25),
              lambda th: (sq(th), l1 - chq), lambda th: (sq(th) - chq, l1)]
    prev = top
    for f in rings:
        cur = []
        for th in thetas:
            r, z = f(th); cur.append(m.add(pol(r, th, z)))
        for j in range(N):
            m.face([prev[j], prev[(j + 1) % N], cur[(j + 1) % N], cur[j]])
        prev = cur
    cp = m.add((0.0, 0.0, l1))
    for j in range(N): m.face([prev[j], prev[(j + 1) % N], cp])
    m.cleanup()
    return m, dict(rmin=rmin, Lc=Lc, core=2 * core, neck=2 * rN)

# ----------------------------------------------------------------- jobs
def jobs():
    out = []
    for d, l1, l2 in DRILLS:
        out.append(("drill", (d, l1, l2)))
    for t in TAPS: out.append(("tap", t))
    for e in ENDMILLS: out.append(("em", e))
    return out

def build(kind, p):
    if kind == "drill": return build_drill(*p)
    if kind == "tap": return build_tap(*p[:7])
    return build_endmill(*p)

if not IN_BLENDER:
    for kind, p in jobs():
        m, info = build(kind, p)
        bad, ne = m.check(); vol = m.orient()
        print(kind, p[0], "verts", len(m.v), "tris", m.tris(), "badEdges", bad, "vol", round(vol, 2))

# ================================================================= Blender run
def blender_main():
    import bpy, bmesh, traceback
    ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
    NAME = "cutting"
    G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
    G['gpu_setup']()
    only = os.environ.get("BTL_ONLY")            # optional comma list of slugs (test runs)
    entries = []; report = {"ok": [], "errors": []}
    hss = G['material']("HSS_BrightGround", (0.66, 0.66, 0.67), 1.0, 0.24)
    tin = G['material']("TiN_Coated_HSSE", (0.86, 0.63, 0.24), 1.0, 0.30)
    carb = G['material']("Carbide_Uncoated", (0.47, 0.48, 0.50), 1.0, 0.33)
    for kind, p in jobs():
        try:
            if kind == "drill":
                d, l1, l2 = p; slug = "cutting-din338-drill-%smm" % fmt(d).replace(".", "_")
            elif kind == "tap":
                slug = "cutting-%s-tap-m%d" % (p[7].replace(" ", "").lower(), p[0])
            else:
                slug = "cutting-din6527-endmill-%dmm" % p[0]
            if only and slug not in only.split(","): continue
            G['clear_scene_objects']()
            m, info = build(kind, p)
            m.orient()
            bm = bmesh.new()
            vs = [bm.verts.new((x * 0.001, y * 0.001, z * 0.001)) for x, y, z in m.v]
            for f in m.f: bm.faces.new([vs[i] for i in f])
            manifold = all(e.is_manifold for e in bm.edges) and all(not e.is_boundary for e in bm.edges)
            mat = hss if kind == "drill" else (tin if kind == "tap" else carb)
            o = G['finish'](bm, slug, mat)
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="side", elev=22, azim=-32)
            tris = G['tri_count'](o)
            if kind == "drill":
                use = TAP_DRILL_FOR.get(d)
                e = {"slug": slug, "name": "Ø%s mm HSS jobber drill" % fmt(d), "family": "Twist drills (jobber)",
                     "standard": "DIN 338 type N", "category": "Tools",
                     "key": "Ø%s × %g mm · flutes %g mm · 118° point" % (fmt(d), l1, l2),
                     "keywords": "twist drill bit %smm jobber din 338 hss metal drill 118 degree%s" % (fmt(d), (" tap drill " + use) if use else ""),
                     "summary": "Jobber-length HSS twist drill, Ø%s mm, to the DIN 338 length table. Modelled with two right-hand ~30° helical flutes, "
                                "straight cutting lips on a 118° point with 12° lip relief, ground margins with body clearance behind them, "
                                "flute run-out and a plain cylindrical shank%s." % (fmt(d), (". Standard tap drill for " + use) if use else ""),
                     "specs": [["Diameter d", "%s mm" % fmt(d)], ["Overall length l1", "%g mm" % l1], ["Flute length l2", "%g mm" % l2],
                               ["Point angle", "118°"], ["Helix", "≈30° right-hand (type N)"], ["Flutes", "2"],
                               ["Shank", "Cylindrical, Ø%s mm" % fmt(d)], ["Web / margin (modelled)", "%.2f / %.2f mm" % (info['web'], info['margin'])],
                               ["Material", "HSS, bright ground"]] + ([["Tap drill for", use]] if use else []) + [["Origin", "Drill point (tip) at 0, shank up"]],
                     "sources": SRC["din338"],
                     "reference": "DIN 338 jobber series l1/l2 table (RS/Rapid datasheet); 118° point and type N per Hoffmann DIN 338 type N listing. Web 0.18 d, margin and body clearance are typical proportions, not tabulated."}
            elif kind == "tap":
                dn, P, l1, l2, d1, a, lsq, std = p
                e = {"slug": slug, "name": "M%d × %s machine tap (spiral point)" % (dn, fmt(P)), "family": "Machine taps",
                     "standard": "%s form B" % std, "category": "Tools",
                     "key": "M%d×%s · l1 %g mm · thread %g mm · shank Ø%s / □%s" % (dn, fmt(P), l1, l2, fmt(d1), fmt(a)),
                     "keywords": "tap m%d machine tap thread tapping spiral point gun nose %s hsse tin through hole" % (dn, std.lower().replace(" ", "")),
                     "summary": "Straight-flute spiral-point (gun-nose) machine tap for through holes, M%d coarse. Three flutes, true helical ISO 68-1 thread with a 4.5-thread form B chamfer, "
                                "neck with flute run-out, %s shank Ø%s mm and DIN 10 square drive. TiN-coated HSS-E." % (dn, "reinforced" if std == "DIN 371" else "reduced (overflow)", fmt(d1)),
                     "specs": [["Thread", "M%d × %s (coarse, right-hand)" % (dn, fmt(P))], ["Overall length l1", "%g mm" % l1],
                               ["Thread length l2", "%g mm" % l2], ["Shank d1", "%s mm" % fmt(d1)], ["Square a × length", "%s × %g mm" % (fmt(a), lsq)],
                               ["Chamfer", "Form B, 4.5 threads + spiral point"], ["Flutes", "3, straight"], ["Tap drill", "%s mm" % fmt(TAP_DRILL[dn])],
                               ["Material", "HSS-E, TiN coated"], ["Origin", "Tap tip at 0, square up"]],
                     "sources": SRC["tap"],
                     "reference": "%s L1/L2/shank from RUKO DIN 371 / DIN 376 form B tables; shank × square per DIN 371/376 (Threading Tools Guide). Square lengths per DIN 10 nominal; neck, core and gun-nose proportions typical." % std}
            else:
                d, dsh, l1, l2, lsh, chm = p
                e = {"slug": slug, "name": "Ø%d mm 4-flute carbide end mill" % d, "family": "End mills (solid carbide)",
                     "standard": "DIN 6527 L", "category": "Tools",
                     "key": "Ø%d × %g mm · cut %g mm · shank Ø%d h6" % (d, l1, l2, dsh),
                     "keywords": "end mill %dmm 4 flute carbide din 6527 milling cutter cnc square end slot drill" % d,
                     "summary": "Long-series solid-carbide square end mill, Ø%d mm, four right-hand 30° helical flutes with primary/secondary peripheral relief, "
                                "relieved end teeth with 2° dish, %s mm corner chamfer, %s and a plain h6 shank (DIN 6535 HA)." % (d, fmt(chm), "stepped neck to a Ø6 shank" if dsh > d else "relieved neck"),
                     "specs": [["Cutting Ø d1", "%d mm" % d], ["Shank Ø d2", "%d mm (h6)" % dsh], ["Overall length l1", "%g mm" % l1],
                               ["Cutting length l2", "%g mm" % l2], ["Flutes", "4, 30° right-hand helix"], ["Corner chamfer", "%s mm × 45°" % fmt(chm)],
                               ["Neck Ø (modelled)", "%.2f mm" % info['neck']], ["Material", "Micro-grain carbide, uncoated"], ["Origin", "End face at 0, shank up"]],
                     "sources": SRC["em"],
                     "reference": "DIN 6527 L d1/d2/l1/l2 per Hoffmann & Fabory DIN 6527 listings; shank lengths DIN 6535 HA; core 0.58 d and relief angles typical."}
            e.update({"tris": tris, "glb": "models/%s.glb" % slug, "thumb": "thumbs/%s.jpg" % slug, "orbit": "0deg 80deg auto"})
            entries.append(e); report["ok"].append([slug, tris, manifold])
        except Exception:
            report["errors"].append([kind, str(p[0]), traceback.format_exc()])
    if not only:
        G['save_catalog'](NAME, entries)
    report["count"] = len(entries)
    G['mark_done'](NAME, report)

if IN_BLENDER:
    try:
        blender_main()
    except Exception:
        import traceback
        with open(os.path.join(r"C:\Users\jaine\OneDrive\built-to-last-3d", "generators", "logs", "cutting.done.json"), "w") as f:
            json.dump({"fatal": traceback.format_exc()}, f)
