"""Built to Last — seals family: AS568 O-rings + SAE J1508 Type F worm-drive hose clamps.
Run: blender -b generators/studio.blend --python generators/seals.py
"""
import bpy, os, sys, math, json, bmesh, traceback
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
NAME = "seals"
IN = 25.4

# ---------------- AS568 table (inch): dash -> (ID, ID tol, CS, CS tol) ----------------
# -0xx from efunda AS568 table; -1xx/-2xx/-3xx from Greene Tweed AS568 sizing PDF (IDs cross-checked).
AS568 = {
    6: (0.114, .005, .070, .003), 8: (0.176, .005, .070, .003), 10: (0.239, .005, .070, .003),
    11: (0.301, .005, .070, .003), 12: (0.364, .005, .070, .003), 13: (0.426, .005, .070, .003),
    14: (0.489, .005, .070, .003), 16: (0.614, .009, .070, .003), 18: (0.739, .009, .070, .003),
    20: (0.864, .009, .070, .003), 22: (0.989, .010, .070, .003), 24: (1.114, .010, .070, .003),
    26: (1.239, .011, .070, .003), 30: (1.614, .013, .070, .003),
    110: (0.362, .005, .103, .003), 111: (0.424, .005, .103, .003), 112: (0.487, .005, .103, .003),
    113: (0.549, .007, .103, .003), 114: (0.612, .009, .103, .003), 116: (0.737, .009, .103, .003),
    118: (0.862, .010, .103, .003), 120: (0.987, .010, .103, .003), 122: (1.112, .010, .103, .003),
    124: (1.237, .012, .103, .003), 126: (1.362, .012, .103, .003), 130: (1.612, .015, .103, .003),
    210: (0.734, .010, .139, .004), 211: (0.796, .010, .139, .004), 212: (0.859, .010, .139, .004),
    214: (0.984, .010, .139, .004), 216: (1.109, .012, .139, .004), 218: (1.234, .012, .139, .004),
    220: (1.359, .012, .139, .004), 222: (1.484, .015, .139, .004), 224: (1.734, .015, .139, .004),
    226: (1.984, .018, .139, .004), 230: (2.484, .020, .139, .004),
    325: (1.475, .015, .210, .005), 326: (1.600, .015, .210, .005), 328: (1.850, .015, .210, .005),
    330: (2.100, .018, .210, .005), 332: (2.350, .018, .210, .005), 334: (2.600, .020, .210, .005),
    336: (2.850, .020, .210, .005), 338: (3.100, .024, .210, .005),
}
SRC_ORING = [
    {"label": "Greene Tweed — AS568 standard O-ring sizing (PDF)", "url": "https://www.gtweed.com/wp-content/uploads/AS568-standard-o-ring-sizing.pdf"},
    {"label": "eFunda — AS568 O-ring size table", "url": "https://www.efunda.com/designstandards/oring/oring_as568.cfm"},
    {"label": "Global O-Ring — AS568 series cross-sections", "url": "https://www.globaloring.com/as568-size-chart/"},
]

def mat_nbr(): return G['material']("NBR70Black", (0.018, 0.018, 0.02), 0.0, 0.52)

def build_oring(dash):
    ID, idt, CS, cst = AS568[dash]
    idm = ID * IN; w = CS * IN
    Rm = idm / 2 + w / 2; r = w / 2
    nm = 24
    N = max(64, min(192, int(round(2 * math.pi * Rm / (w * 0.32)))))
    N -= N % 4
    bm = bmesh.new()
    V = []
    for i in range(N):
        a = 2 * math.pi * i / N; ca, sa = math.cos(a), math.sin(a)
        row = []
        for k in range(nm):
            b = 2 * math.pi * k / nm
            rr = Rm + r * math.cos(b); z = r * math.sin(b)
            row.append(bm.verts.new((rr * ca * 1e-3, rr * sa * 1e-3, z * 1e-3)))
        V.append(row)
    for i in range(N):
        for k in range(nm):
            bm.faces.new((V[i][k], V[(i + 1) % N][k], V[(i + 1) % N][(k + 1) % nm], V[i][(k + 1) % nm]))
    o = G['finish'](bm, f"AS568-{dash:03d}", mat_nbr())
    return o, dict(ID=ID, idt=idt, CS=CS, cst=cst, idm=idm, w=w)

# ---------------- worm-drive hose clamp (SAE J1508 Type F, 1/2" band) ----------------
# SAE size -> (min dia in, max dia in) from Zoro hose clamp size chart
CLAMPS = {6: (3/8, 7/8), 8: (7/16, 1.0), 10: (1/2, 1 + 1/8), 12: (1/2, 1.25), 16: (3/4, 1.5),
          20: (3/4, 1.75), 24: (1.0, 2.0), 28: (1.25, 2.25), 32: (1.5, 2.5)}
FR = {3/8: "3/8", 7/16: "7/16", 1/2: "1/2", 7/8: "7/8", 1.0: "1", 1 + 1/8: "1-1/8", 1.25: "1-1/4", 3/4: "3/4",
      1.5: "1-1/2", 1.75: "1-3/4", 2.0: "2", 2.25: "2-1/4", 2.5: "2-1/2"}
BW = 12.7        # band width (1/2")
BT = 0.56        # band thickness (0.022")
GAP = 0.05
HEX = 7.94       # 5/16" across flats
HL = 18.0        # housing length along band (representative)
HWO = 16.5       # housing outer width (DIN 3017 12 mm data: <= 18 mm)
HH = 9.3         # housing outer height above hose
HT = 0.8         # housing sheet thickness
SD = 6.4; SP = 2.1   # worm screw major dia, pitch (representative)
SLOT_L = 1.1; SLOT_V = (3.35, 9.35)
SRC_CLAMP = [
    {"label": "Zoro — Hose clamp size chart (SAE sizes; Type F 1/2\" band, 5/16\" hex)", "url": "https://www.zoro.com/resourcehub/hose-clamp-size-chart/"},
    {"label": "Zoro — SAE 6 worm-gear clamp spec (1/2\" band, 0.022\" thick, 5/16\" slotted hex)", "url": "https://www.zoro.com/zoro-select-hose-clamp-12-to-78-in-sae-6-ss-pk10-5306/i/G1832582/"},
    {"label": "12 mm DIN 3017 worm-drive clamp data sheet (housing width/height)", "url": "https://cdn.shopify.com/s/files/1/0269/1311/2141/files/worm-din3017-12mm.pdf"},
]

def hull_path(R, a, step=0.3):
    """Closed CCW polyline: convex hull of circle radius R and segment y=R, x in [-a, a]."""
    d = math.hypot(a, R)
    thR = math.atan2(R, a) - math.acos(R / d)
    thL = math.pi - thR
    pts = []
    def seg(p, q):
        L = math.hypot(q[0] - p[0], q[1] - p[1]); n = max(1, int(L / step))
        for i in range(n): t = i / n; pts.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    seg((a, R), (-a, R))
    seg((-a, R), (R * math.cos(thL), R * math.sin(thL)))
    arc = (thR + 2 * math.pi) - thL; n = max(8, int(arc * R / step))
    for i in range(n):
        t = thL + arc * i / n; pts.append((R * math.cos(t), R * math.sin(t)))
    seg((R * math.cos(thR), R * math.sin(thR)), (a, R))
    return pts

def resample(pts, step):
    n = len(pts); cum = [0.0]
    for i in range(n):
        p, q = pts[i], pts[(i + 1) % n]; cum.append(cum[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    per = cum[-1]; m = int(per / step); out = []; j = 0
    for k in range(m):
        s = per * k / m
        while cum[j + 1] < s: j += 1
        p, q = pts[j], pts[(j + 1) % n]; t = (s - cum[j]) / max(1e-9, cum[j + 1] - cum[j])
        out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out

def smooth(pts, w, it):
    n = len(pts)
    for _ in range(it):
        pts = [(sum(pts[(i + k) % n][0] for k in range(-w, w + 1)) / (2 * w + 1),
                sum(pts[(i + k) % n][1] for k in range(-w, w + 1)) / (2 * w + 1)) for i in range(n)]
    return pts

class Path:
    def __init__(self, pts, x0, y0):
        # rotate so start is the point nearest (x0, y0) on the flat top under the housing
        i0 = min(range(len(pts)), key=lambda i: math.hypot(pts[i][0] - x0, pts[i][1] - y0))
        self.p = pts[i0:] + pts[:i0]; n = len(self.p)
        self.cum = [0.0]
        for i in range(n):
            a, b = self.p[i], self.p[(i + 1) % n]; self.cum.append(self.cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        self.per = self.cum[-1]; self.n = n
    def at(self, u):
        u = u % self.per
        lo, hi = 0, self.n
        while hi - lo > 1:
            m = (lo + hi) // 2
            if self.cum[m] <= u: lo = m
            else: hi = m
        a, b = self.p[lo], self.p[(lo + 1) % self.n]; t = (u - self.cum[lo]) / max(1e-9, self.cum[lo + 1] - self.cum[lo])
        x = a[0] + (b[0] - a[0]) * t; y = a[1] + (b[1] - a[1]) * t
        # tangent via neighbours
        pa = self.p[(lo - 1) % self.n]; pb = self.p[(lo + 2) % self.n]
        dx, dy = pb[0] - pa[0], pb[1] - pa[1]; L = math.hypot(dx, dy)
        return x, y, dy / L, -dx / L      # point, outward normal

def smoothstep(e0, e1, x):
    t = min(1, max(0, (x - e0) / (e1 - e0))); return t * t * (3 - 2 * t)

def build_band(bm, path, u_end, slots):
    per = path.per; lift = BT + GAP
    off = lambda u: lift * smoothstep(per - 6.0, per - 0.3, u)
    # u breakpoints
    bps = set(); u = 0.0
    while u < u_end: bps.add(round(u, 4)); u += 0.7
    bps.add(round(u_end, 4))
    edges = []
    for (s0, s1) in slots: edges += [s0, s1]
    bps = [b for b in bps if all(abs(b - e) > 0.18 for e in edges)] + edges
    bps = sorted(set(round(b, 4) for b in bps))
    vs = [0.0, SLOT_V[0], SLOT_V[1], BW]
    nu, nv = len(bps), len(vs)
    B = []; T = []
    for u in bps:
        x, y, nx, ny = path.at(u); o = off(u)
        rb = []; rt = []
        for v in vs:
            rb.append(bm.verts.new(((x + nx * o), (y + ny * o), v)))
            rt.append(bm.verts.new(((x + nx * (o + BT)), (y + ny * (o + BT)), v)))
        B.append(rb); T.append(rt)
    si = 0
    def is_hole(i, j):
        if j != 1: return False
        m = 0.5 * (bps[i] + bps[i + 1])
        return any(s0 <= m <= s1 for (s0, s1) in slots)
    def solid(i, j):
        return 0 <= i < nu - 1 and 0 <= j < nv - 1 and not is_hole(i, j)
    for i in range(nu - 1):
        for j in range(nv - 1):
            if not solid(i, j): continue
            bm.faces.new((B[i][j], B[i][j + 1], B[i + 1][j + 1], B[i + 1][j]))
            bm.faces.new((T[i][j], T[i + 1][j], T[i + 1][j + 1], T[i][j + 1]))
            if not solid(i - 1, j): bm.faces.new((B[i][j], T[i][j], T[i][j + 1], B[i][j + 1]))
            if not solid(i + 1, j): bm.faces.new((B[i + 1][j], B[i + 1][j + 1], T[i + 1][j + 1], T[i + 1][j]))
            if not solid(i, j - 1): bm.faces.new((B[i][j], B[i + 1][j], T[i + 1][j], T[i][j]))
            if not solid(i, j + 1): bm.faces.new((B[i][j + 1], T[i][j + 1], T[i + 1][j + 1], B[i + 1][j + 1]))
    return off

def build_housing(bm, R, a):
    hw = HWO / 2; iw = hw - HT; rc = 2.4; rci = rc - HT; H = HH; Hi = HH - HT
    def arc(cx, cy, r, a0, a1, n=6):
        return [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]
    outer = [(-hw, 0.0)] + arc(-hw + rc, H - rc, rc, math.pi, math.pi / 2) + arc(hw - rc, H - rc, rc, math.pi / 2, 0) + [(hw, 0.0)]
    inner = [(iw, 0.0)] + arc(iw - rci, Hi - rci, rci, 0, math.pi / 2) + arc(-iw + rci, Hi - rci, rci, math.pi / 2, math.pi) + [(-iw, 0.0)]
    prof = outer + inner        # (w, h) closed loop
    rings = []
    for s in (-a, a):
        rings.append([bm.verts.new((s, R + h, BW / 2 + w)) for (w, h) in prof])
    n = len(prof)
    for k in range(n):
        bm.faces.new((rings[0][k], rings[0][(k + 1) % n], rings[1][(k + 1) % n], rings[1][k]))
    f0 = bm.faces.new(rings[0]); f1 = bm.faces.new(list(reversed(rings[1])))
    bmesh.ops.triangulate(bm, faces=[f0, f1])

def build_screw(bm, R, a, ys, x_off):
    """Worm screw along +x; tip at x=-a-0.5, head starts at x=a+x_off."""
    N = 40; P = SP; d = SD
    L = math.ceil((2 * a + 0.5 + x_off) / P) * P + 0.25 * P
    x_tip = a + x_off - L
    sub = bmesh.new()
    rfun, rmaj, rmin = G['ext_thread'](d, P, L, L - 1.7 * P, N)
    G['helix_surface'](sub, P, 0.0, L, N, rfun)
    G['weld'](sub, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](sub, 0.0, N, eps); top = G['ring_at'](sub, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    sub.faces.new(list(reversed(bot)))
    hl = 2.6
    specs = [lambda j: (G['hex_r'](HEX, j, N), L), lambda j: (G['hex_r'](HEX, j, N), L + hl)]
    G['add_rings'](sub, top, specs, N, close_center=L + hl)
    # slotted top: two half-hex prisms (slot 1.2 mm wide, 1.6 mm deep)
    Rc = HEX / math.sqrt(3); hexp = [(Rc * math.cos(math.radians(60 * k)), Rc * math.sin(math.radians(60 * k))) for k in range(6)]
    def clip(poly, sgn, c=0.6):
        out = []; n = len(poly)
        f = lambda p: sgn * p[0] - c
        for i in range(n):
            p, q = poly[i], poly[(i + 1) % n]
            if f(p) >= 0: out.append(p)
            if (f(p) >= 0) != (f(q) >= 0):
                t = f(p) / (f(p) - f(q)); out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
        return out
    for sgn in (1, -1):
        poly = clip(hexp, sgn)
        z0, z1 = L + hl - 0.02, L + hl + 1.6
        lo = [sub.verts.new((x, y, z0)) for (x, y) in poly]; hi = [sub.verts.new((x, y, z1)) for (x, y) in poly]
        m = len(poly)
        sub.faces.new(list(reversed(lo))); sub.faces.new(hi)
        for k in range(m): sub.faces.new((lo[k], lo[(k + 1) % m], hi[(k + 1) % m], hi[k]))
    bmesh.ops.recalc_face_normals(sub, faces=sub.faces)
    # local (X,Y,Z) -> world (x=-a-0.5+Z, y=ys+Y, z=BW/2+X)
    me = bpy.data.meshes.new("tmp_screw"); sub.to_mesh(me); sub.free()
    for v in me.vertices:
        X, Y, Z = v.co
        v.co = (x_tip + Z, ys + Y, BW / 2 + X)
    bm.from_mesh(me); bpy.data.meshes.remove(me)

def build_clamp(sae):
    dmin, dmax = CLAMPS[sae]
    D = 0.5 * (dmin + dmax) * IN; R = D / 2; a = HL / 2
    pts = smooth(resample(hull_path(R, a), 0.3), 4, 3)
    path = Path(pts, a - 1.0, R)
    per = path.per
    tail = math.pi * (dmax * IN - D)
    u_end = per + 2 * a - 1.0 + tail + 4.0
    slots = []; u = 0.42 * per
    while u + SLOT_L < u_end - 3.0: slots.append((round(u, 4), round(u + SLOT_L, 4))); u += SP
    bm = bmesh.new()
    off = build_band(bm, path, u_end, slots)
    build_housing(bm, R, a)
    ys = R + 2 * BT + GAP + SD / 2 + 0.03
    # head clearance: band top under head bottom (flat down at ys - HEX/2)
    hb = ys - HEX / 2; x_off = 0.6
    for _ in range(40):
        ok = True
        for k in range(0, 43):
            x = a + x_off + k * 0.1
            # find band top at this x on top side (search path)
            best = None
            for uu in [per - 12 + 0.1 * q for q in range(120)]:
                px, py, nx, ny = path.at(uu)
                if abs(px - x) < 0.08 and py > 0:
                    top = py + ny * (off(uu) + BT); best = top if best is None else max(best, top)
            if best is not None and best > hb - 0.1: ok = False; break
        if ok or x_off > 4.0: break
        x_off += 0.2
    build_screw(bm, R, a, ys, x_off)
    for v in bm.verts: v.co *= 1e-3
    # rotate so housing faces the default camera (about z)
    rot = math.radians(-148); c, s = math.cos(rot), math.sin(rot)
    for v in bm.verts:
        x, y, z = v.co; v.co = (c * x - s * y, s * x + c * y, z)
    o = G['finish'](bm, f"WormClamp_SAE{sae}", G['mat_stainless']())
    return o, dict(D=D, dmin=dmin, dmax=dmax, x_off=x_off, nslots=len(slots), tail=tail)

def manifold(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    ok = all(e.is_manifold for e in bm.edges); bm.free(); return ok

def main():
    G['gpu_setup']()
    entries = []; report = {"oring": [], "clamp": [], "nonmanifold": []}
    for dash in AS568:
        G['clear_scene_objects']()
        o, i = build_oring(dash)
        slug = f"seals-as568-{dash:03d}"
        if not manifold(o): report["nonmanifold"].append(slug)
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=52, azim=-30, samples=32)
        odm = i['idm'] + 2 * i['w']
        entries.append({
            "slug": slug, "name": f"AS568-{dash:03d} O-ring", "family": "O-rings (AS568)",
            "standard": "SAE AS568 (ARP568)", "category": "Hardware",
            "key": f"ID {i['ID']:.3f}\" ({i['idm']:.2f} mm) × CS {i['CS']:.3f}\" ({i['w']:.2f} mm)",
            "keywords": f"o-ring oring as568 -{dash:03d} {dash:03d} dash nbr nitrile buna-n 70 durometer seal gasket {i['idm']:.1f}mm",
            "summary": f"Standard AS568 dash -{dash:03d} O-ring at nominal actual size, modelled as an exact torus "
                       f"(inside diameter {i['idm']:.2f} mm, round cross-section {i['w']:.2f} mm). Black nitrile (NBR) 70 Shore A.",
            "specs": [["Dash number", f"-{dash:03d}"], ["Inside diameter", f"{i['ID']:.3f}\" ± {i['idt']:.3f}\" ({i['idm']:.2f} mm)"],
                      ["Cross-section W", f"{i['CS']:.3f}\" ± {i['cst']:.3f}\" ({i['w']:.2f} mm)"],
                      ["Outside diameter", f"{i['ID'] + 2 * i['CS']:.3f}\" ({odm:.2f} mm)"],
                      ["Material", "Nitrile rubber (NBR), 70 Shore A, black"], ["Origin", "Ring centre, mid-plane"]],
            "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": "20deg 50deg auto", "sources": SRC_ORING,
            "reference": "AS568 actual ID and cross-section with tolerances (Greene Tweed AS568 sizing chart; -0xx also eFunda).",
        })
        report["oring"].append(slug)
    for sae in CLAMPS:
        G['clear_scene_objects']()
        o, i = build_clamp(sae)
        slug = f"seals-worm-clamp-sae{sae}"
        if not manifold(o): report["nonmanifold"].append(slug)
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=34, azim=-38, samples=40)
        rng = f"{FR[i['dmin']]}\"–{FR[i['dmax']]}\""
        entries.append({
            "slug": slug, "name": f"SAE {sae} worm-drive hose clamp", "family": "Worm-drive hose clamps",
            "standard": "SAE J1508 Type F", "category": "Hardware",
            "key": f"SAE {sae} · {rng} ({i['dmin'] * IN:.0f}–{i['dmax'] * IN:.0f} mm) · 1/2\" band · 5/16\" hex",
            "keywords": f"hose clamp worm drive worm gear jubilee clip sae {sae} type f stainless 1/2 band 5/16 hex perforated",
            "summary": f"SAE size {sae} worm-drive hose clamp ({rng} range), shown closed at {i['D']:.1f} mm, near mid-range, "
                       "with the free end overlapping the band. Slotted 1/2\" stainless band, a formed housing and a slotted 5/16\" hex worm screw.",
            "specs": [["SAE size", str(sae)], ["Clamping range", f"{rng} ({i['dmin'] * IN:.1f}–{i['dmax'] * IN:.1f} mm)"],
                      ["Modelled closed diameter", f"{i['D']:.1f} mm"], ["Band", "1/2\" (12.7 mm) × 0.022\" (0.56 mm), slotted"],
                      ["Screw", "5/16\" (7.94 mm) slotted hex head worm screw"],
                      ["Housing", f"≈ {HL:.0f} × {HWO} × {HH} mm (L × W × H above hose)"],
                      ["Material", "Stainless steel band, housing and screw"]],
            "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": "20deg 55deg auto", "sources": SRC_CLAMP,
            "reference": "SAE size ranges from the Zoro SAE chart; 1/2\" × 0.022\" slotted band and 5/16\" slotted hex from a stocked SAE worm-gear clamp spec; "
                         "housing envelope sized within the 12 mm DIN 3017 data sheet (≤18 mm wide, ~11 mm high). "
                         "Slot pitch (2.1 mm), worm-thread profile and housing length are representative and not from a standard.",
        })
        report["clamp"].append([slug, i['x_off'], i['nslots'], G['tri_count'](o)])
    G['save_catalog'](NAME, entries)
    report["count"] = len(entries)
    G['mark_done'](NAME, report)

try:
    main()
except Exception:
    G['mark_done'](NAME, {"error": traceback.format_exc()})
