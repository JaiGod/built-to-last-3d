"""Built to Last - beverage packaging (family prefix "bev-", category Packaging).
Run: blender -b generators/studio.blend --python generators/beverage.py
Aluminium cans (Crown / Ball / Nomoq published can specs), PET bottles with a 28 mm PCO 1881 finish
(T 27.4 mm, pitch 2.7 mm, 650 deg single-start thread, 17 mm finish), glass wine and beer bottles
(supplier drawings / listings) with cork and 26 mm crown finishes. Built in mm, scaled to metres.
No brands, logos or labels.
"""
import bpy, os, sys, math, json, bmesh, traceback
from mathutils import Vector
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "beverage"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
TAU = 2 * math.pi
IN = 25.4

# ------------------------------------------------------------------ materials
def mat(name, rgb, metal, rough, trans=0.0, ior=1.5):
    m = G['material']("BEV_" + name, rgb, metal, rough)
    b = m.node_tree.nodes["Principled BSDF"]
    for key in ("Transmission Weight", "Transmission"):
        if key in b.inputs:
            b.inputs[key].default_value = trans; break
    if "IOR" in b.inputs: b.inputs["IOR"].default_value = ior
    return m

MATS = {}
def M():
    if MATS: return MATS
    MATS.update(
        alu_body=mat("CanBodyAluminium", (0.86, 0.86, 0.87), 1.0, 0.24),
        alu_end=mat("CanEndAluminium", (0.78, 0.78, 0.79), 1.0, 0.34),
        alu_tab=mat("TabAluminium", (0.80, 0.80, 0.81), 1.0, 0.30),
        pet=mat("ClearPET", (0.93, 0.96, 0.97), 0.0, 0.04, 1.0, 1.57),
        glass_green=mat("AntiqueGreenGlass", (0.09, 0.20, 0.035), 0.0, 0.02, 1.0, 1.52),
        glass_flint=mat("FlintGlass", (0.94, 0.97, 0.96), 0.0, 0.02, 1.0, 1.52),
        glass_amber=mat("AmberGlass", (0.36, 0.12, 0.015), 0.0, 0.02, 1.0, 1.52),
        crown=mat("CrownTinplate", (0.74, 0.74, 0.73), 1.0, 0.26),
        liner=mat("CrownLinerCompound", (0.55, 0.56, 0.57), 0.0, 0.6),
        cap=mat("CapHDPEWhite", (0.88, 0.88, 0.86), 0.0, 0.45),
    )
    return MATS

# ------------------------------------------------------------------ math helpers
def sstep(t):
    t = min(1.0, max(0.0, t)); return t * t * (3 - 2 * t)

def lerp(a, b, t): return a + (b - a) * t

def bezier(P, n):
    out = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        out.append((u**3 * P[0][0] + 3*u*u*t * P[1][0] + 3*u*t*t * P[2][0] + t**3 * P[3][0],
                    u**3 * P[0][1] + 3*u*u*t * P[1][1] + 3*u*t*t * P[2][1] + t**3 * P[3][1]))
    return out

def catmull(pts, sub=6):
    """Smooth polyline through 2D points (centripetal Catmull-Rom: no overshoot/cusps), endpoints kept."""
    q = [tuple(pts[0])]
    for p in pts[1:]:
        L = math.dist(q[-1], p)
        if L > 10.0:                         # pin long straight runs near their ends
            a0 = q[-1]
            for f in (2.5 / L, 1 - 2.5 / L): q.append((lerp(a0[0], p[0], f), lerp(a0[1], p[1], f)))
        if L > 1e-9: q.append(tuple(p))
    pts = q
    P = [(2 * pts[0][0] - pts[1][0], 2 * pts[0][1] - pts[1][1])] + pts + [(2 * pts[-1][0] - pts[-2][0], 2 * pts[-1][1] - pts[-2][1])]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i-1], P[i], P[i+1], P[i+2]
        t0 = 0.0
        t1 = t0 + max(1e-6, math.dist(p0, p1)) ** 0.5
        t2 = t1 + max(1e-6, math.dist(p1, p2)) ** 0.5
        t3 = t2 + max(1e-6, math.dist(p2, p3)) ** 0.5
        for s_ in range(sub):
            t = t1 + (t2 - t1) * s_ / sub
            def L(a, b, ta, tb): return tuple(((tb - t) * a[k] + (t - ta) * b[k]) / (tb - ta) for k in range(2))
            A1 = L(p0, p1, t0, t1); A2 = L(p1, p2, t1, t2); A3 = L(p2, p3, t2, t3)
            B1 = L(A1, A2, t0, t2); B2 = L(A2, A3, t1, t3)
            out.append(L(B1, B2, t1, t2))
    out.append(pts[-1])
    return out

def resample(poly, n):
    """Resample a 2D polyline to n+1 points equally spaced by arc length."""
    L = [0.0]
    for i in range(1, len(poly)):
        L.append(L[-1] + math.dist(poly[i], poly[i-1]))
    out = []; k = 1
    for i in range(n + 1):
        s = L[-1] * i / n
        while k < len(L) - 1 and L[k] < s: k += 1
        t = (s - L[k-1]) / max(1e-12, L[k] - L[k-1])
        out.append((lerp(poly[k-1][0], poly[k][0], t), lerp(poly[k-1][1], poly[k][1], t)))
    return out

def ring(N, r, z, phase=0.0):
    """r: float or f(theta)->r ; z: float or f(theta)->z."""
    pts = []
    for j in range(N):
        th = TAU * j / N + phase
        rr = r(th) if callable(r) else r
        zz = z(th) if callable(z) else z
        pts.append((rr * math.cos(th), rr * math.sin(th), zz))
    return pts

def prof_rows(N, prof):
    """prof: list of (r, z); r==0 -> pole (tuple)."""
    rows = []
    for r, z in prof:
        if not callable(r) and r <= 1e-9: rows.append((0.0, 0.0, z))
        else: rows.append(ring(N, r, z))
    return rows

# ------------------------------------------------------------------ mesh builder
class Builder:
    def __init__(s):
        s.bm = bmesh.new(); s.keys = []
    def mi(s, k):
        if k not in s.keys: s.keys.append(k)
        return s.keys.index(k)
    def strip(s, rows, mk, closed=False):
        """rows: list; each row = list of N points or a single 3-tuple pole. mk: key or list per band."""
        V = []
        for r in rows:
            if isinstance(r, tuple): V.append([s.bm.verts.new(r)])
            else: V.append([s.bm.verts.new(p) for p in r])
        nb = len(V) if closed else len(V) - 1
        for i in range(nb):
            a, b = V[i], V[(i + 1) % len(V)]
            k = mk if isinstance(mk, str) else mk[i]; m = s.mi(k)
            if len(a) == 1 and len(b) == 1: continue
            if len(a) == 1:
                N = len(b)
                for j in range(N):
                    try: f = s.bm.faces.new((a[0], b[(j + 1) % N], b[j])); f.material_index = m
                    except ValueError: pass
            elif len(b) == 1:
                N = len(a)
                for j in range(N):
                    try: f = s.bm.faces.new((a[j], a[(j + 1) % N], b[0])); f.material_index = m
                    except ValueError: pass
            else:
                N = len(a)
                for j in range(N):
                    try: f = s.bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j])); f.material_index = m
                    except ValueError: pass
        return V

def offset_rows(rows, tfun):
    """Inward offset of a surface given as rows ordered so du x dv points outward. tfun(k, p)->thickness."""
    n = len(rows); out = []
    def P(k, j):
        r = rows[k]
        return Vector(r) if isinstance(r, tuple) else Vector(r[j % len(r)])
    normals = []
    for k in range(n):
        r = rows[k]
        if isinstance(r, tuple):
            normals.append(None); continue
        N = len(r); nr = []
        for j in range(N):
            du = P(k, j + 1) - P(k, j - 1)
            dv = P(min(k + 1, n - 1), j) - P(max(k - 1, 0), j)
            nv = du.cross(dv)
            nr.append(nv.normalized() if nv.length > 1e-12 else Vector((0, 0, 0)))
        normals.append(nr)
    for k in range(n):
        r = rows[k]
        if isinstance(r, tuple):
            nb = normals[k + 1] if k + 1 < n and normals[k + 1] else normals[k - 1]
            sz = sum(v.z for v in nb)
            nz = 1.0 if sz > 0 else -1.0
            t = tfun(k, Vector(r))
            out.append((r[0], r[1], r[2] - nz * t))
        else:
            out.append([tuple(Vector(p) - normals[k][j] * tfun(k, Vector(p))) for j, p in enumerate(r)])
    return out

def to_object(B, name):
    bm = B.bm
    for v in bm.verts: v.co *= MM
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    mats = M()
    for k in B.keys: me.materials.append(mats[k])
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o, nonman

def dims(o):
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return [(max(v[i] for v in bb) - min(v[i] for v in bb)) / MM for i in range(3)]

# ================================================================== CANS
def can_rows(c, N):
    R = c["D"] / 2; H = c["H"]; rs = c["stand"] / 2; dome = c["dome"]
    rp = c["plug"] / 2 + 0.12                      # outside of necked wall at the plug gauge
    rseam = c["plug"] / 2 + 1.2                    # double seam outside radius (2 x ~1.1 mm seam thickness)
    prof = []
    # domed bottom (spherical cap) -> standing ring -> lower chime -> body
    rd = rs - 1.9; h = dome - 3.0; Rs = (rd * rd + h * h) / (2 * h)
    prof.append((0.0, dome))
    for i in range(1, 9):
        r = rd * i / 8
        prof.append((r, dome - (Rs - math.sqrt(Rs * Rs - r * r))))
    prof += [(rs - 1.35, 1.45), (rs - 0.85, 0.55), (rs - 0.4, 0.12), (rs, 0.0), (rs + 0.45, 0.12), (rs + 0.9, 0.5)]
    zb = 1.05 * (R - rs) + 1.6
    for p in bezier([(rs + 0.9, 0.5), (rs + 0.45 * (R - rs) + 0.9, 0.42 * zb), (R, 0.55 * zb), (R, zb)], 10)[1:]:
        prof.append(p)
    zn0 = H - c["neck_h"]; zn1 = H - 3.2
    prof.append((R, zn0))
    for i in range(1, 15):
        u = i / 14
        prof.append((rp + (R - rp) * (1 - sstep(u)), zn0 + (zn1 - zn0) * u))
    # double seam
    c["_iseam"] = len(prof)
    prof += [(rp + 0.08, H - 2.75), (rseam - 0.3, H - 2.5), (rseam, H - 2.2), (rseam, H - 0.5),
             (rseam - 0.15, H - 0.12), (rseam - 0.45, H), (rseam - 1.0, H - 0.08)]
    # end: chuck wall, countersink, centre panel
    rc0 = rseam - 1.25; pr = c["panel_r"]; rcs = pr + 0.55; ud = 6.35
    zp = H - 5.3
    prof += [(rc0, H - 0.6), (lerp(rc0, rcs + 0.55, 0.5), H - 2.9), (rcs + 0.55, H - 5.2),
             (rcs + 0.25, H - 6.15), (rcs - 0.05, H - ud), (rcs - 0.4, H - 6.15), (pr, H - 5.45), (pr - 0.3, zp)]
    body_bands = len(prof)
    return prof, zp, rseam

def teardrop(sc):
    pts = []
    for i in range(160):
        t = TAU * i / 160
        x = 13.0 * sc + 8.6 * sc * math.cos(t)
        y = 7.6 * sc * math.sin(t) * (1 + 0.18 * math.cos(t))
        pts.append((x, y))
    return pts

def build_can(c):
    N = 128
    B = Builder()
    prof, zp, rseam = can_rows(c, N)
    rows = prof_rows(N, prof)
    nprof = len(rows)
    # centre panel rows with the score line of a stay-on-tab opening (0.25 mm deep groove)
    pr = c["panel_r"] - 0.3
    sc = c["panel_r"] / 23.5
    td = teardrop(sc)
    def groove(x, y):
        if x < 3.0 * sc or x > 23 * sc or abs(y) > 10 * sc: return 0.0
        d = min(math.hypot(x - px, y - py) for px, py in td)
        return 0.25 * math.exp(-(d / 0.33) ** 2)
    nr = int(pr / 0.42)
    for i in range(1, nr):
        r = pr * (1 - i / nr)
        pts = []
        for j in range(N):
            th = TAU * j / N; x = r * math.cos(th); y = r * math.sin(th)
            pts.append((x, y, zp - groove(x, y)))
        rows.append(pts)
    rows.append((0.0, 0.0, zp))
    mk = ["alu_body" if i < c["_iseam"] - 1 else "alu_end" for i in range(len(rows) - 1)]
    B.strip(rows, mk)
    # rivet
    B.strip(prof_rows(32, [(0.0, zp + 1.75), (1.2, zp + 1.75), (1.6, zp + 1.55), (1.7, zp + 1.2), (1.7, zp - 0.05), (0.0, zp - 0.05)]), "alu_tab")
    # stay-on tab: outline + finger hole, contours sampled on rays from the hole centre
    cx = -7.8 * sc; z0 = zp + 0.45; z1 = zp + 1.4; NT = 72
    seg0, seg1, w = -7.9 * sc, -0.1 * sc, 6.6 * sc
    def in_outer(x, y):
        xs = min(max(x, seg0), seg1)
        return math.hypot(x - xs, y) <= w
    def in_hole(x, y):
        return (abs((x - cx) / (3.9 * sc)) ** 4 + abs(y / (3.0 * sc)) ** 4) <= 1
    def ray(fn, th):
        lo, hi = 0.0, 30.0
        for _ in range(40):
            mid = 0.5 * (lo + hi)
            if fn(cx + mid * math.cos(th), mid * math.sin(th)): lo = mid
            else: hi = mid
        return lo
    outer = []; inner = []
    for j in range(NT):
        th = TAU * j / NT
        ro = ray(in_outer, th); ri = ray(in_hole, th)
        outer.append((cx + ro * math.cos(th), ro * math.sin(th)))
        inner.append((cx + ri * math.cos(th), ri * math.sin(th)))
    rim = 0.35
    tab_rows = [
        [(x, y, z0 + 0.2) for x, y in inner],
        [(x, y, z1 - 0.15) for x, y in inner],
        [(lerp(x, xo, 0.12), lerp(y, yo, 0.12), z1) for (x, y), (xo, yo) in zip(inner, outer)],
        [(lerp(xo, x, 0.06), lerp(yo, y, 0.06), z1) for (x, y), (xo, yo) in zip(inner, outer)],
        [(x, y, z1 - rim) for x, y in outer],
        [(x, y, z0 + rim) for x, y in outer],
        [(lerp(xo, x, 0.06), lerp(yo, y, 0.06), z0) for (x, y), (xo, yo) in zip(inner, outer)],
        [(lerp(x, xo, 0.12), lerp(y, yo, 0.12), z0) for (x, y), (xo, yo) in zip(inner, outer)],
    ]
    B.strip(tab_rows, "alu_tab", closed=True)
    return B, dict(zp=zp, rseam=rseam)

# ================================================================== PCO 1881 finish (PET)
PCO = dict(T=27.4, E=25.0, I=21.7, H=17.0, P=2.7, travel=650.0, ledge=33.0)
def pco_thread(th, d, ds=2.0, travel=650.0, h=1.2, half_root=0.95, half_crest=0.4, inner=False):
    """Profile height (0..1) of the single-start right-hand thread at angle th, depth d below the finish top."""
    phi0 = (-th) % TAU
    best = 0.0
    trav = math.radians(travel); ramp = math.radians(45)
    for m in range(3):
        phi = phi0 + TAU * m
        if phi > trav: break
        dc = ds + PCO["P"] * phi / TAU
        dz = abs(d - dc)
        p = 1.0 if dz <= half_crest else sstep((half_root - dz) / (half_root - half_crest))
        env = sstep(min(phi / ramp, (trav - phi) / ramp))
        best = max(best, p * env)
    # three vent slots interrupt the thread
    for s in range(3):
        a = (th - (0.35 + s * TAU / 3) + math.pi) % TAU - math.pi
        best *= sstep((abs(a) - 0.06) / 0.05)
    return best

def pco_outer(zt):
    """Outer profile of the finish from just below the support ledge up to the lip top, as (r|f, z)."""
    out = []
    D = lambda d: zt - d
    out += [(12.6, D(18.6)), (12.6, D(17.75)), (13.3, D(17.0)), (16.05, D(17.0)), (16.5, D(16.6)), (16.5, D(15.8)),
            (16.05, D(15.4)), (12.95, D(15.4)), (12.45, D(14.9)), (12.45, D(11.45)),
            (13.75, D(11.15)), (13.85, D(10.8)), (13.85, D(10.35)), (12.6, D(8.9)), (12.5, D(8.4))]
    d = 8.05
    while d > 0.95:
        out.append(((lambda dd: (lambda th: 12.5 + 1.2 * pco_thread(th, dd)))(d), D(d)))
        d -= 0.15
    out += [(12.5, D(0.8)), (12.35, D(0.28)), (12.0, D(0.0)), (11.2, D(0.0)), (10.95, D(0.12)), (10.85, D(0.45))]
    return out

def pet_bottle(N, body_rows, zt, t_body=0.38, t_base=0.6, base_z=6.0):
    """body_rows: outer rows from bottom pole up to below the finish. Adds finish, bore and inner wall."""
    neck = prof_rows(N, pco_outer(zt))
    outer = body_rows + neck
    nb = len(body_rows)
    bore = prof_rows(N, [(10.85, zt - 1.2), (10.85, zt - 17.0), (10.9, zt - 19.0)])
    # inner wall: offset of body rows (up to the shoulder below the ledge)
    kcut = nb - 1
    while kcut > 0 and (isinstance(outer[kcut], tuple) or outer[kcut][0][2] > zt - 21.5): kcut -= 1
    tf = lambda k, p: t_base if p.z < base_z else t_body
    off = offset_rows(outer[:kcut + 2], tf)[:kcut + 1]
    rows = outer + bore + list(reversed(off))
    B = Builder(); B.strip(rows, "pet")
    return B

def petaloid_rows(N, R, zjoin):
    foot = [(0, 4.5), (8, 4.1), (16, 2.7), (24, 0.95), (29, 0.15), (33, 0.0), (37, 0.45), (42, 2.5), (47, 7.2),
            (51, 14.0), (53.8, 24.0), (54.8, 34.0), (55.0, 45.0)]
    valley = [(0, 4.5), (8, 4.8), (16, 6.2), (24, 8.6), (30, 11.2), (36, 14.6), (41, 18.5), (45.5, 23.0),
              (49.5, 28.5), (52.6, 34.5), (54.4, 40.0), (55.0, 45.0)]
    sc = R / 55.0
    foot = [(r * sc, z * zjoin / 45.0) for r, z in foot]; valley = [(r * sc, z * zjoin / 45.0) for r, z in valley]
    ns = 34
    F = resample(catmull(foot, 8), ns); Vv = resample(catmull(valley, 8), ns)
    f = lambda th: 0.5 + 0.5 * math.tanh(3.0 * (math.cos(5 * th) + 0.55))
    rows = [(0.0, 0.0, F[0][1])]
    for i in range(1, ns + 1):
        a, b = F[i], Vv[i]
        pts = []
        for j in range(N):
            th = TAU * j / N; w = f(th)
            r = lerp(b[0], a[0], w); z = lerp(b[1], a[1], w)
            pts.append((r * math.cos(th), r * math.sin(th), z))
        rows.append(pts)
    return rows

def build_pet_2l():
    N = 100; R = 55.0; zt = 315.0
    rows = petaloid_rows(N, R, 45.0)
    prof = [(R, 47.0), (R, 120.0), (R, 205.0)]
    sh = bezier([(R, 205.0), (R, 246.0), (17.0, 268.0), (12.6, zt - 18.6 - 2.0)], 18)
    prof += sh[1:]
    rows += prof_rows(N, prof)
    return pet_bottle(N, rows, zt, t_base=0.6, base_z=20.0), dict(D=2 * R, H=zt)

def build_pet_1l():
    N = 96; R = 3.52 * IN / 2; zt = 8.86 * IN
    base = [(0.0, 6.0), (10, 5.6), (20, 4.4), (28, 2.6), (33, 0.9), (36, 0.12), (38, 0.0), (40.5, 0.4), (42.6, 1.7),
            (44.0, 3.8), (R, 6.5)]
    prof = list(base)
    def grooves(z, centres, hw=3.0, depth=2.0):
        g = 0.0
        for zc in centres:
            u = abs(z - zc) / hw
            if u < 1: g = max(g, 0.5 * (1 + math.cos(math.pi * u)))
        return R - depth * g
    z = 8.0
    while z <= 59.0:
        prof.append((grooves(z, (16, 27, 38, 49)), z)); z += 1.5
    prof += [(R, 62.0), (R, 100.0), (R, 138.2)]          # 3.0 in plain label panel
    z = 140.0
    while z <= 150.0:
        prof.append((grooves(z, (145,)), z)); z += 1.5
    sh = bezier([(R, 151.0), (R, 172.0), (16.0, 190.0), (12.6, zt - 18.6 - 1.5)], 16)
    prof += sh
    rows = prof_rows(N, prof)
    return pet_bottle(N, rows, zt, t_base=0.5, base_z=6.0), dict(D=2 * R, H=zt)

def build_pco_cap(N=240):
    """28 mm PCO 1881 closure: 31.5 mm OD x 15.4 mm, knurled skirt, slit tamper band, inner thread and plug seal."""
    def knurl(th):
        j = int(round(th / TAU * N)) % N
        return 15.75 - (0.32 if j % 3 == 2 else 0.0)
    prof = [(0.0, 15.4), (12.5, 15.4), (14.6, 15.25), (15.3, 14.9), (15.62, 14.35)]
    for z in (14.1, 9.6, 5.3):
        prof.append((knurl, z))
    prof += [(15.72, 5.05), (15.75, 4.8), (15.2, 4.65), (15.2, 4.3), (15.6, 4.15), (15.6, 0.45), (15.4, 0.05), (15.0, 0.0),
             (13.7, 0.0), (13.45, 0.25), (13.4, 4.4), (13.95, 5.0)]
    z = 5.3
    while z <= 13.05:
        d = 14.2 - z
        prof.append(((lambda dd: (lambda th: 13.95 - 1.15 * pco_thread(th, dd, ds=3.35, travel=540.0)))(d), z))
        z += 0.15
    prof += [(13.95, 13.6), (13.6, 14.2), (11.0, 14.2), (10.95, 13.9), (10.95, 11.7), (10.6, 11.2), (10.1, 11.25),
             (9.8, 11.7), (9.8, 13.9), (9.5, 14.2), (0.0, 14.2)]
    B = Builder(); B.strip(prof_rows(N, prof), "cap")
    return B, dict(D=31.5, H=15.4)

# ================================================================== glass
def cork_finish(zt, lip_r, bore_r=9.25):
    D = lambda d: zt - d
    return [(13.5, D(13.5)), (13.5, D(9.0)), (lip_r - 0.4, D(8.4)), (lip_r, D(7.6)), (lip_r, D(1.4)),
            (lip_r - 0.25, D(0.5)), (lip_r - 0.85, D(0.06)), (lip_r - 1.6, D(0.0)), (bore_r + 0.55, D(0.0)),
            (bore_r + 0.1, D(0.3)), (bore_r, D(0.9))]

def crown_finish(zt):
    D = lambda d: zt - d
    return [(12.3, D(14.4)), (12.6, D(13.2)), (13.0, D(12.6)), (13.0, D(10.4)), (12.4, D(9.6)), (11.7, D(9.0)),
            (11.6, D(6.4)), (12.2, D(5.6)), (13.15, D(4.6)), (13.15, D(1.6)), (12.8, D(0.6)), (12.1, D(0.08)),
            (11.2, D(0.0)), (9.5, D(0.0)), (8.85, D(0.2)), (8.55, D(0.7))]

def glass_bottle(N, prof_outer, bore_prof, zcut, key, t=2.8):
    outer = prof_rows(N, catmull(prof_outer, 2))
    kcut = len(outer) - 1
    while kcut > 0 and (isinstance(outer[kcut], tuple) or outer[kcut][0][2] > zcut): kcut -= 1
    off = offset_rows(outer[:kcut + 2], lambda k, p: t)[:kcut + 1]
    rows = outer + prof_rows(N, bore_prof) + list(reversed(off))
    B = Builder(); B.strip(rows, key)
    return B

def build_bordeaux(key):
    H = 301.5; R = 76.5 / 2; pd = 17.1; pr = 48.5 / 2
    base = [(0.0, pd), (8, pd - 0.6), (15, pd - 2.6), (20, pd - 6.0), (pr, 5.0), (26.5, 1.6), (29.5, 0.0), (33.2, 0.5),
            (36.4, 2.2), (37.9, 5.0), (R, 9.0)]
    prof = base + [(R, 60.0), (R, 120.0), (R, 167.1)]
    prof += bezier([(R, 167.1), (R, 186.0), (20.0, 196.0), (15.0, 206.0)], 10)[1:]
    prof += [(14.4, 240.0), (13.8, 270.0)] + cork_finish(H, 28.8 / 2)
    bore = [(9.25, H - 45.0), (10.5, H - 60.0), (10.5, 214.0)]
    return glass_bottle(96, prof, bore, 212.0, key), dict(D=2 * R, H=H, punt=pd, bore=18.5, lip=28.8)

def build_burgundy(key):
    H = 296.0; R = 81.0 / 2; pd = 16.0; pr = 53.5 / 2
    base = [(0.0, pd), (9, pd - 0.6), (16, pd - 2.6), (22, pd - 6.0), (pr, 5.0), (28.8, 1.6), (31.5, 0.0), (35.2, 0.5),
            (38.5, 2.2), (40.1, 5.0), (R, 9.0)]
    prof = base + [(R, 60.0), (R, 115.0)]
    prof += bezier([(R, 115.0), (R, 160.0), (18.0, 192.0), (14.75, 222.0)], 14)[1:]
    prof += [(14.2, 255.0), (13.7, 276.0)] + cork_finish(H, 28.9 / 2)
    bore = [(9.25, H - 45.0), (10.5, H - 60.0), (10.6, 226.0)]
    return glass_bottle(96, prof, bore, 224.0, key), dict(D=2 * R, H=H, punt=pd, bore=18.5, lip=28.9)

def crown_rows(N, crimped):
    """Crown cork: 32.1 mm OD, 6.0 mm high, 21 flutes, 0.2 mm tinplate, sealing liner. z=0 at skirt edge."""
    def skirt(z):
        u = 1 - z / 4.6
        if crimped:
            rb = lerp(13.75, 14.35, sstep(u / 0.8)) - (0.45 * sstep((u - 0.85) / 0.15))
            A = 0.35 * sstep(u / 0.5)
        else:
            rb = lerp(13.75, 15.4, sstep(u)); A = 0.65 * sstep(u / 0.7)
        return lambda th: rb + A * math.cos(21 * th)
    prof = [(0.0, 6.0), (11.8, 6.0), (12.6, 5.92), (13.3, 5.55), (13.65, 4.95)]
    for z in (4.6, 4.0, 3.3, 2.6, 1.9, 1.3, 0.8, 0.4, 0.12, 0.0):
        prof.append((skirt(z), z))
    return prof_rows(N, prof)

def build_crown_standalone():
    N = 168
    outer = crown_rows(N, False)
    tf = lambda k, p: -0.7 if (p.z > 5.7 and math.hypot(p.x, p.y) < 11.9) else -0.2
    inner = offset_rows(outer, tf)
    B = Builder()
    nk = len(outer)
    keys = ["crown"] * (nk - 1) + ["crown"] + ["liner" if i < 1 else "crown" for i in range(nk - 1)]
    rows = outer + list(reversed(inner))
    mk = []
    for i in range(len(rows) - 1):
        mk.append("liner" if i >= len(rows) - 3 else "crown")
    B.strip(rows, mk)
    return B, dict(D=32.1, H=6.0)

def add_crimped_crown(B, zt):
    N = 168
    outer = crown_rows(N, True)
    zoff = zt + 0.6 - 6.0
    outer = [(r[0], r[1], r[2] + zoff) if isinstance(r, tuple) else [(x, y, z + zoff) for x, y, z in r] for r in outer]
    tf = lambda k, p: -0.7 if (p.z > zoff + 5.7 and math.hypot(p.x, p.y) < 11.9) else -0.2
    inner = offset_rows(outer, tf)
    rows = outer + list(reversed(inner))
    mk = ["liner" if i >= len(rows) - 3 else "crown" for i in range(len(rows) - 1)]
    B.strip(rows, mk)

def build_longneck(key, D, label):
    H = 9.0 * IN; R = D / 2
    base = [(0.0, 3.0), (10, 2.7), (18, 1.6), (22.5, 0.5), (24.5, 0.0), (27.0, 0.25), (29.0, 1.4), (30.0, 3.4), (R, 6.0)]
    prof = base + [(R, 20.0), (R, 70.0), (R, 125.0)]
    prof += bezier([(R, 125.0), (R, 148.0), (15.0, 152.0), (14.2, 172.0)], 12)[1:]
    prof += [(13.3, 195.0)] + crown_finish(H)
    bore = [(8.55, H - 18.0), (9.6, H - 30.0), (10.2, 178.0)]
    B = glass_bottle(96, prof, bore, 176.0, key)
    add_crimped_crown(B, H)
    return B, dict(D=D, H=H, label=label)

def build_steinie(key):
    H = 174.0; R = 70.5 / 2
    base = [(0.0, 3.5), (12, 3.1), (22, 1.8), (27, 0.4), (29.5, 0.0), (32.0, 0.3), (34.2, 1.6), (35.0, 3.8), (R, 6.0)]
    prof = base + [(R, 20.0), (R, 60.0), (R, 92.0)]
    prof += bezier([(R, 92.0), (R, 122.0), (15.0, 128.0), (14.0, 146.0)], 12)[1:]
    prof += crown_finish(H)
    bore = [(8.55, H - 18.0), (9.6, H - 24.0), (10.0, 150.0)]
    B = glass_bottle(96, prof, bore, 148.0, key)
    add_crimped_crown(B, H)
    return B, dict(D=2 * R, H=H)

# ================================================================== catalogue data
S = {
 "c12": {"label": "Crown — 12 oz/355 mL standard can (211 dia, 413 / 122.22 mm high)", "url": "https://crowncork.com/beverage-packaging/products/beverage-cans/12oz-355ml-standard"},
 "c16": {"label": "Crown — 16 oz/473 mL standard can (211 dia, 157.23 mm high)", "url": "https://www.crowncork.com/beverage-packaging/products/beverage-cans/16oz-473ml-standard"},
 "csl": {"label": "Crown — 12 oz/355 mL CrownSleek can (58 mm dia, 156.59 mm high)", "url": "https://www.crowncork.com/beverage-packaging/products/beverage-cans/12oz-355ml-crownsleek"},
 "cslim": {"label": "Crown — 250 mL slim can (53 mm dia, 133 mm high)", "url": "https://www.crowncork.com/beverage-packaging/products/beverage-cans/83oz-250ml-slim"},
 "c330": {"label": "Crown — 330 mL standard can (66 mm dia, 115.2 mm high)", "url": "https://www.crowncork.com/beverage-packaging/products/beverage-cans/113oz-330ml-standard"},
 "c500": {"label": "Crown — 500 mL standard can (66 mm dia, 168 mm high)", "url": "https://www.crowncork.com/beverage-packaging/products/beverage-cans/169oz-500ml-standard"},
 "b211": {"label": "Ball 12 oz standard 211 body drawing (neck plug 2.063 in, flange 2.227 in, base 1.900 in, dome 0.420 in)", "url": "https://cdn.shopify.com/s/files/1/2284/5853/files/12oz_Standard_211_Body-Diameter_Cans.pdf"},
 "seam": {"label": "Ball standard CDL 202 double-seam spec (seam height ~0.098 in, thickness)", "url": "https://cdn.shopify.com/s/files/1/2284/5853/files/Ball_STD_CDL_220_Seam_Specs.pdf"},
 "n250": {"label": "Nomoq 250 mL slim can spec (53.4 / neck plug 50.0 / stand 46.1 mm)", "url": "https://help.nomoq.com/hubfs/Product%20Specifications/04_5_1_53_250_1_01_en.pdf?hsLang=en"},
 "nsl": {"label": "Nomoq 58 mm sleek can spec (neck plug 52.4, neck 10 mm, stand 46.0 mm)", "url": "https://help.nomoq.com/hubfs/Product%20Specifications/04_5_1_58_330_1_02_en.pdf?hsLang=en"},
 "n500": {"label": "Nomoq 500 mL standard can spec (66.3 / neck 20 mm / stand 48.3 mm)", "url": "https://help.nomoq.com/hubfs/Product%20Specifications/04_5_1_66_500_1_06_en.pdf?hsLang=en"},
 "end": {"label": "US 6460723 — 202 beverage end (centre panel 1.850 in, chuck wall, countersink)", "url": "https://patents.google.com/patent/US6460723"},
 "pco1": {"label": "PCO 1881 finish data (T 27.40, E ~25.0, I ~21.7, height 17.0 mm)", "url": "https://bottlepreform.com/?p=4936"},
 "pco2": {"label": "Bottle-top threads: PCO 1881 OD 27.4 mm, pitch 2.7 mm", "url": "http://www.imajeenyus.com/mechanical/20120508_bottle_top_threads/index.shtml"},
 "pco3": {"label": "ISBT PCO 1881 announcement (650 deg thread travel)", "url": "https://www.packaginginsights.com/news/new-bericap-neck-finish-according-to-new-isbts-pco-1881.html"},
 "capa": {"label": "PCO 1881 (GME 32.04) closure — 31.5 mm dia x 15.4 mm", "url": "https://product-catalogue.alpla.com/product/caps/pco1881-gme3204-mogador"},
 "w1l": {"label": "1 L (34 oz) PET water bottle, 28 mm PCO: 8.86 in tall, 3.52 in dia, 3.0 in label panel", "url": "https://www.berlinpackaging.com/34-oz-clear-pet-plastic-water-bottles-4691b28-b/"},
 "w2l": {"label": "Two-litre bottle: 300–330 mm tall, 100–120 mm dia", "url": "https://en.wikipedia.org/wiki/Two-liter_bottle"},
 "bord": {"label": "750 mL Bordeaux (claret) cork-finish drawing 17189G2: H 301.5, Ø76.5, finish 28.8/27, bore 18.5", "url": "https://www.berlinpackaging.com/content/tech/317252-K.pdf"},
 "burg": {"label": "750 mL Burgundy cork-finish drawing: H 296, Ø81, finish 28.9/27, bore 18.5", "url": "https://www.berlinpackaging.com/content/tech/302649-K.pdf"},
 "wine": {"label": "Wine bottle — 18.5 mm bore at the mouth widening to 21 mm", "url": "https://en.wikipedia.org/wiki/Wine_bottle"},
 "ln_a": {"label": "12 oz amber crown longneck: 9.0 in tall, 2.402 in base, 3.75 in label panel", "url": "https://www.waterloocontainer.com/product/beer-amber-crown-12oz-2/"},
 "ln_f": {"label": "12 oz flint crown longneck: 9.0 in tall, 2.382 in base, 3.857 in label panel", "url": "https://www.waterloocontainer.com/product/beer-flint-crown-12oz/"},
 "stein": {"label": "Steinie 0.33 L bottle: 174 mm tall, 70.5 mm dia", "url": "https://de.wikipedia.org/wiki/Steinieflasche"},
 "kron": {"label": "Crown cork (DIN EN 17177): 32.1 mm OD, 6.0 mm high, 21 teeth, 0.20 mm sheet, 26.75 mm ID", "url": "https://de.wikipedia.org/wiki/Kronkorken"},
}

CANS = [
 dict(slug="bev-can-12oz-standard", name="12 oz (355 mL) standard beverage can", D=2.6035 * IN, H=122.22, plug=52.4, neck_h=0.72 * IN,
      stand=1.900 * IN, dome=0.420 * IN, panel_r=23.5, end="202", code="211 × 413", vol="355 mL (12 US fl oz)", src=["c12", "b211", "seam"],
      kw="12 oz soda can beer can 355 ml standard 211 202 aluminium beverage can"),
 dict(slug="bev-can-16oz-standard", name="16 oz (473 mL) standard beverage can", D=2.6035 * IN, H=157.23, plug=52.4, neck_h=0.72 * IN,
      stand=1.900 * IN, dome=0.420 * IN, panel_r=23.5, end="202", code="211 × 603", vol="473 mL (16 US fl oz)", src=["c16", "b211", "seam"],
      kw="16 oz tallboy pounder can 473 ml beer can 211 202 aluminium"),
 dict(slug="bev-can-12oz-sleek", name="12 oz (355 mL) sleek beverage can", D=58.0, H=156.59, plug=52.4, neck_h=10.0,
      stand=46.0, dome=0.420 * IN * 46.0 / 48.26, panel_r=23.5, end="202", code="204.5 × 602", vol="355 mL (12 US fl oz)", src=["csl", "nsl", "seam"],
      kw="sleek can 12 oz 355 ml seltzer can 58 mm aluminium"),
 dict(slug="bev-can-250ml-slim", name="250 mL slim beverage can", D=53.4, H=134.0, plug=50.0, neck_h=8.0,
      stand=46.1, dome=0.420 * IN * 46.1 / 48.26, panel_r=23.5 * 50.8 / 52.4, end="200", code="202 × 504.5", vol="250 mL (8.4 US fl oz)", src=["cslim", "n250"],
      kw="slim can 250 ml energy drink can 8.4 oz 53 mm 200 end aluminium"),
 dict(slug="bev-can-330ml-standard", name="330 mL standard beverage can (EU)", D=2.6035 * IN, H=115.2, plug=52.4, neck_h=0.72 * IN,
      stand=1.900 * IN, dome=0.420 * IN, panel_r=23.5, end="202", code="211 × 408.5", vol="330 mL", src=["c330", "b211", "seam"],
      kw="330 ml can europe soft drink can 66 mm standard aluminium"),
 dict(slug="bev-can-500ml-standard", name="500 mL standard beverage can", D=66.3, H=168.0, plug=52.4, neck_h=20.0,
      stand=48.3, dome=0.420 * IN, panel_r=23.5, end="202", code="211 × 610", vol="500 mL (16.9 US fl oz)", src=["c500", "n500", "seam"],
      kw="500 ml can 16.9 oz beer can energy drink 66 mm aluminium"),
]

def models():
    L = []
    for c in CANS:
        L.append(dict(slug=c["slug"], name=c["name"], build=(lambda c=c: build_can(c)), kind="can", c=c,
                      family="Aluminium beverage cans",
                      standard=f"Can industry {c['code']} (dia × height, 1/16 in) · {c['end']} end",
                      key=f"Ø{c['D']:.1f} × {c['H']:.2f} mm · {c['end']} end · {c['vol']}",
                      kw=c["kw"], src=c["src"],
                      summary=f"Plain two-piece aluminium beverage can, {c['vol']}: domed bottom with standing ring, die-necked shoulder, "
                              f"double seam and a {c['end']} stay-on-tab end with countersink, score line, rivet and tab. Unprinted.",
                      specs=[["Volume", c["vol"]], ["Body diameter", f"{c['D']:.1f} mm"], ["Height (seamed)", f"{c['H']:.2f} mm"],
                             ["Neck plug diameter", f"{c['plug']:.1f} mm"], ["Neck height", f"{c['neck_h']:.1f} mm"],
                             ["Standing ring diameter", f"{c['stand']:.1f} mm"], ["Dome depth", f"{c['dome']:.1f} mm"],
                             ["End", f"{c['end']} (stay-on tab)"], ["Size code", c["code"]]],
                      reference="Height and diameter from the can maker's product page; neck, standing ring and dome from the cited body drawing/spec; "
                                "seam height ≈2.5 mm and 202 end centre panel Ø47 mm from the seam spec and US 6460723.",
                      orbit="20deg 70deg auto", thumb=dict(elev=32, azim=-30)))
    L.append(dict(slug="bev-pet-water-1l-pco1881", name="1 L PET water bottle, 28 mm PCO 1881 finish", build=build_pet_1l, kind="pet",
                  family="PET beverage bottles", standard="ISBT PCO 1881 (28 mm) neck finish",
                  key="Ø89.4 × 225 mm · 1 L · 28 mm PCO 1881", kw="1 liter water bottle pet 34 oz 1881 neck still water plastic bottle",
                  src=["w1l", "pco1", "pco2"],
                  summary="Clear 1 L still-water PET bottle: push-up base with standing ring, circumferential stiffening ribs, plain 3 in label panel, "
                          "domed shoulder and a PCO 1881 finish with a real 650° single-start thread, vent slots, tamper-evidence bead and support ledge. Hollow 0.4 mm wall.",
                  specs=[["Capacity", "1 L (33.8 US fl oz)"], ["Height", "225.0 mm (8.86 in)"], ["Diameter", "89.4 mm (3.52 in)"],
                         ["Label panel", "76 mm (3.0 in)"], ["Finish", "PCO 1881: T 27.4, E 25.0, bore 21.7, height 17.0 mm"],
                         ["Thread", "single start, 2.7 mm pitch, 650° travel, 3 vent slots"], ["Support ledge", "Ø33 mm"]],
                  reference="Bottle height/diameter/label panel from the supplier listing; PCO 1881 T/E/I/H, pitch and travel from the cited finish data. "
                            "Support-ledge Ø33 and TE-bead Ø27.7 are typical values (not on a drawing this session).",
                  orbit="20deg 75deg auto", thumb=dict(elev=26, azim=-30)))
    L.append(dict(slug="bev-pet-soda-2l-petaloid", name="2 L PET soda bottle (petaloid base), PCO 1881", build=build_pet_2l, kind="pet",
                  family="PET beverage bottles", standard="ISBT PCO 1881 (28 mm) neck finish",
                  key="Ø110 × 315 mm · 2 L · 5-foot petaloid · PCO 1881", kw="2 liter soda bottle pet petaloid base carbonated soft drink 1881",
                  src=["w2l", "pco1", "pco3"],
                  summary="Clear 2 L carbonated-soft-drink PET bottle with a five-foot petaloid base, straight label panel, ogive shoulder and a PCO 1881 finish "
                          "(real 650° thread, vent slots, tamper bead, support ledge). Hollow 0.4 mm wall.",
                  specs=[["Capacity", "2 L"], ["Height", "315 mm"], ["Diameter", "110 mm"], ["Base", "5-foot petaloid (pressure-resistant)"],
                         ["Finish", "PCO 1881: T 27.4, E 25.0, bore 21.7, height 17.0 mm"], ["Thread", "single start, 2.7 mm pitch, 650° travel"]],
                  reference="Overall size is the midpoint of the published 2 L range (300–330 mm × 100–120 mm); finish per the cited PCO 1881 data.",
                  orbit="20deg 75deg auto", thumb=dict(elev=26, azim=-30)))
    L.append(dict(slug="bev-cap-pco1881-28mm", name="28 mm PCO 1881 tamper-evident screw cap", build=build_pco_cap, kind="cap",
                  family="Closures", standard="ISBT PCO 1881 / CETIE GME 32.04 closure",
                  key="Ø31.5 × 15.4 mm · fits 28 mm PCO 1881", kw="bottle cap 28mm pco 1881 soda cap water cap tamper evident closure",
                  src=["capa", "pco2", "pco3"],
                  summary="Short-height 28 mm PET-bottle closure: knurled skirt, slit tamper-evidence band, internal single-start thread with vent slots "
                          "and a plug seal under the top. Generic white polyolefin.",
                  specs=[["Outside diameter", "31.5 mm"], ["Height", "15.4 mm"], ["Thread", "internal, 2.7 mm pitch, single start"],
                         ["Tamper band", "slit band below the skirt"], ["Seal", "inner plug ring into the 21.7 mm bore"]],
                  reference="Diameter and height from the closure catalogue; thread matched to the PCO 1881 neck.",
                  orbit="30deg 60deg auto", thumb=dict(elev=40, azim=-25)))
    L.append(dict(slug="bev-wine-bordeaux-750ml-green", name="750 mL Bordeaux wine bottle, cork finish (antique green)",
                  build=lambda: build_bordeaux("glass_green"), kind="glass", family="Glass bottles", standard="Cork mouth finish, 18.5 mm bore",
                  key="Ø76.5 × 301.5 mm · 750 mL · 18.5 mm cork bore", kw="bordeaux wine bottle claret 750 ml cork green glass punt",
                  src=["bord", "wine"],
                  summary="Straight-sided, high-shouldered 750 mL Bordeaux (claret) bottle in antique-green glass: punted base, long neck and a cork "
                          "finish with an 18.5 mm bore widening to 21 mm. Hollow, ~2.8 mm wall.",
                  specs=[["Capacity", "750 mL"], ["Height", "301.5 mm"], ["Body diameter", "76.5 mm"], ["Finish", "cork, lip Ø28.8 / neck Ø27 mm"],
                         ["Bore", "18.5 mm at mouth → 21 mm"], ["Punt", "≈17 mm deep, Ø48.5 mm"]],
                  reference="Height, diameter, finish and bore from the supplier drawing; punt and shoulder read from the drawing's secondary dimensions.",
                  orbit="15deg 75deg auto", thumb=dict(elev=26, azim=-30)))
    for key, slug, nm in (("glass_flint", "bev-wine-burgundy-750ml-flint", "flint"), ("glass_green", "bev-wine-burgundy-750ml-green", "antique green")):
        L.append(dict(slug=slug, name=f"750 mL Burgundy wine bottle, cork finish ({nm})", build=(lambda key=key: build_burgundy(key)), kind="glass",
                      family="Glass bottles", standard="Cork mouth finish, 18.5 mm bore",
                      key="Ø81 × 296 mm · 750 mL · 18.5 mm cork bore", kw=f"burgundy wine bottle 750 ml cork {nm} glass pinot chardonnay",
                      src=["burg", "wine"],
                      summary=f"750 mL Burgundy bottle in {nm} glass: wide body with long sloping shoulders, shallow punt and a cork finish (18.5 mm bore). Hollow, ~2.8 mm wall.",
                      specs=[["Capacity", "750 mL"], ["Height", "296 mm"], ["Body diameter", "81 mm"], ["Finish", "cork, lip Ø28.9 / neck Ø27 mm"],
                             ["Bore", "18.5 mm at mouth → 21 mm"], ["Punt", "≈16 mm deep, Ø53.5 mm"]],
                      reference="Height, diameter, finish and bore from the supplier drawing (same bottle sold in flint and antique green); punt/shoulder from secondary dims.",
                      orbit="15deg 75deg auto", thumb=dict(elev=26, azim=-30)))
    for key, slug, nm, D, lab, sk in (("glass_amber", "bev-beer-longneck-12oz-amber", "amber", 2.402 * IN, 3.75, "ln_a"),
                                      ("glass_flint", "bev-beer-longneck-12oz-flint", "flint", 2.382 * IN, 3.857, "ln_f")):
        L.append(dict(slug=slug, name=f"12 oz longneck beer bottle with crown cap ({nm})", build=(lambda key=key, D=D, lab=lab: build_longneck(key, D, lab)),
                      kind="glass", family="Glass bottles", standard="26 mm crown finish (DIN EN 17177 crown)",
                      key=f"Ø{D:.1f} × 228.6 mm · 12 oz · 26 mm crown", kw=f"longneck beer bottle 12 oz 355 ml {nm} glass crown cap pry off",
                      src=[sk, "kron"],
                      summary=f"12 oz (355 mL) {nm}-glass longneck: flat-bottom base with bearing ring, {lab:g} in label panel, rounded shoulder, long tapered neck and a "
                              "26 mm pry-off crown finish, closed with a crimped 21-flute crown and liner.",
                      specs=[["Capacity", "355 mL (12 US fl oz)"], ["Height", "228.6 mm (9.0 in)"], ["Diameter", f"{D:.1f} mm"],
                             ["Label panel", f"{lab:g} in"], ["Finish", "26 mm crown (pry-off)"], ["Closure", "crown, 21 flutes, crimped"]],
                      reference="Height, diameter and label panel from the supplier listing; crown cap from DIN EN 17177 data. Finish bead/bore are typical crown-finish proportions.",
                      orbit="15deg 75deg auto", thumb=dict(elev=26, azim=-30)))
    L.append(dict(slug="bev-beer-steinie-330ml-amber", name="330 mL Steinie (Euro short-neck) beer bottle with crown", build=lambda: build_steinie("glass_amber"),
                  kind="glass", family="Glass bottles", standard="26 mm crown finish (DIN EN 17177 crown)",
                  key="Ø70.5 × 174 mm · 330 mL · 26 mm crown", kw="steinie 330 ml beer bottle stubby euro short neck amber crown",
                  src=["stein", "kron"],
                  summary="0.33 L Steinie: squat amber-glass European beer bottle with a short neck and 26 mm crown finish, closed with a crimped crown.",
                  specs=[["Capacity", "330 mL"], ["Height", "174 mm"], ["Diameter", "70.5 mm"], ["Fill height", "≈153 mm"],
                         ["Finish", "26 mm crown"], ["Closure", "crown, 21 flutes"]],
                  reference="Height and diameter from the Steinie bottle article; crown cap from DIN EN 17177 data.",
                  orbit="15deg 70deg auto", thumb=dict(elev=26, azim=-30)))
    L.append(dict(slug="bev-crown-cap-26mm", name="26 mm crown cap (bottle cap)", build=build_crown_standalone, kind="cap",
                  family="Closures", standard="DIN EN 17177 crown cork (26 mm finish)",
                  key="Ø32.1 × 6.0 mm · 21 flutes · 0.20 mm sheet", kw="crown cap bottle cap beer cap pry off 26 mm 21 teeth",
                  src=["kron"],
                  summary="Unapplied pry-off crown cork: 0.20 mm tinplate shell with 21 flutes flaring to 32.1 mm and a sealing liner disc inside. Plain, unprinted.",
                  specs=[["Outside diameter", "32.1 mm"], ["Height", "6.0 mm"], ["Flutes", "21"], ["Sheet thickness", "0.20 mm"],
                         ["Inside diameter", "26.75 mm (26 mm finish)"]],
                  reference="All dimensions from DIN EN 17177 values quoted in the cited article.",
                  orbit="30deg 55deg auto", thumb=dict(elev=42, azim=-25)))
    return L

# ================================================================== run
def run():
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True); os.makedirs(os.path.join(ROOT, "thumbs"), exist_ok=True)
    M()
    only = os.environ.get("BEV_ONLY")
    entries = []; report = []
    for m in models():
        slug = m["slug"]
        if only and slug not in only.split(","): continue
        G['clear_scene_objects']()
        B, info = m["build"]()
        o, nonman = to_object(B, slug)
        dx, dy, dz = dims(o)
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        th = m["thumb"]
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=th["elev"], azim=th["azim"], samples=64)
        tris = G['tri_count'](o)
        specs = list(m["specs"]) + [["Modelled size", f"Ø{max(dx, dy):.1f} × {dz:.1f} mm"], ["Origin", "Standing plane at z=0, axis +Z"]]
        entries.append({
            "slug": slug, "name": m["name"], "family": m["family"], "standard": m["standard"], "category": "Packaging",
            "key": m["key"], "keywords": m["kw"], "summary": m["summary"], "specs": specs, "tris": tris,
            "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": m["orbit"],
            "sources": [S[k] for k in m["src"]][:3], "reference": m["reference"],
        })
        report.append(dict(slug=slug, tris=tris, nonmanifold_edges=nonman, size_mm=[round(dx, 2), round(dy, 2), round(dz, 2)]))
        print("BUILT", slug, tris, nonman, round(dx, 2), round(dy, 2), round(dz, 2), flush=True)
    if not only: G['save_catalog'](NAME, entries)
    return report

try:
    rep = run()
    G['mark_done'](NAME, {"ok": True, "models": rep})
except Exception:
    tb = traceback.format_exc(); print(tb)
    G['mark_done'](NAME, {"ok": False, "error": tb})
