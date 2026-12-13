"""Built to Last — AISC structural steel shapes (1 m long sections).
Dimensions: AISC Shapes Database v16 (d, bf, tw, tf, k / fillet radius), pipe to ASME B36.10.
Run: blender -b generators/studio.blend --python generators/steel.py
"""
import bpy, os, sys, math, json, bmesh, traceback
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
NAME = "steel"
IN = 25.4            # mm per inch
LEN = 1000.0         # mm
SEG = 8              # segments per 90 deg fillet

# W shapes: d, bf, tw, tf, r (fillet = kdes - tf), nominal lb/ft
W = [("W4x13", 4.16, 4.06, 0.280, 0.345, 0.25, 13), ("W6x9", 5.90, 3.94, 0.170, 0.215, 0.25, 9),
     ("W6x15", 5.99, 5.99, 0.230, 0.260, 0.25, 15), ("W8x10", 7.89, 3.94, 0.170, 0.205, 0.30, 10),
     ("W8x18", 8.14, 5.25, 0.230, 0.330, 0.30, 18), ("W8x31", 8.00, 8.00, 0.285, 0.435, 0.394, 31),
     ("W10x12", 9.87, 3.96, 0.190, 0.210, 0.30, 12), ("W10x22", 10.2, 5.75, 0.240, 0.360, 0.30, 22),
     ("W10x33", 9.73, 7.96, 0.290, 0.435, 0.50, 33), ("W12x14", 11.9, 3.97, 0.200, 0.225, 0.30, 14),
     ("W12x26", 12.2, 6.49, 0.230, 0.380, 0.30, 26), ("W12x40", 11.9, 8.01, 0.295, 0.515, 0.505, 40),
     ("W14x22", 13.7, 5.00, 0.230, 0.335, 0.40, 22), ("W14x30", 13.8, 6.73, 0.270, 0.385, 0.40, 30),
     ("W14x48", 13.8, 8.03, 0.340, 0.595, 0.595, 48), ("W16x26", 15.7, 5.50, 0.250, 0.345, 0.402, 26),
     ("W16x40", 16.0, 7.00, 0.305, 0.505, 0.402, 40), ("W18x35", 17.7, 6.00, 0.300, 0.425, 0.402, 35),
     ("W18x50", 18.0, 7.50, 0.355, 0.570, 0.402, 50), ("W21x44", 20.7, 6.50, 0.350, 0.450, 0.50, 44),
     ("W24x55", 23.6, 7.01, 0.395, 0.505, 0.505, 55)]
# C channels: d, bf, tw, tf(avg), kdes, lb/ft   (flange inner face slope 2:12)
C = [("C3x4.1", 3, 1.41, 0.170, 0.273, 0.688, 4.1), ("C4x5.4", 4, 1.58, 0.184, 0.296, 0.750, 5.4),
     ("C6x8.2", 6, 1.92, 0.200, 0.343, 0.813, 8.2), ("C8x11.5", 8, 2.26, 0.220, 0.390, 0.938, 11.5),
     ("C10x15.3", 10, 2.60, 0.240, 0.436, 1.00, 15.3), ("C12x20.7", 12, 2.94, 0.282, 0.501, 1.13, 20.7)]
# Equal angles: label, leg b, t, fillet r, lb/ft
L = [("L2x2x1/4", 2, 0.25, 0.25, 3.19), ("L3x3x1/4", 3, 0.25, 0.375, 4.9),
     ("L4x4x3/8", 4, 0.375, 0.375, 9.8), ("L6x6x1/2", 6, 0.5, 0.5, 19.6)]
# Square HSS: label, B, t nominal, t design (0.93 t), lb/ft
HSS = [("HSS2x2x1/4", 2, 0.25, 0.233, 5.41), ("HSS4x4x1/4", 4, 0.25, 0.233, 12.21),
       ("HSS6x6x3/8", 6, 0.375, 0.349, 27.48)]
# Pipe: label, NPS text, OD, wall, lb/ft
PIPE = [("Pipe2-1/2STD", "2-1/2", 2.875, 0.203, 5.79), ("Pipe4STD", "4", 4.500, 0.237, 10.79)]

SRC_W = [{"label": "beamdimensions.com — AISC W-shape dimensions (d, bf, tf, tw, fillet r)", "url": "https://beamdimensions.com/database/American/AISC/W_shapes/"},
         {"label": "Sugar Steel — wide flange beam dimension table", "url": "https://sugarsteel.com/wp-content/uploads/WideFlangeBeamsFull.pdf"}]
SRC_C = [{"label": "beamdimensions.com — AISC American standard channels", "url": "https://beamdimensions.com/database/American/AISC/American_standard_channels/"},
         {"label": "AMES — Steel C channel sizes", "url": "https://amesweb.info/Profiles/Steel-C-Channel-Sizes.aspx"}]
SRC_L = [{"label": "beamdimensions.com — AISC equal-leg angles", "url": "https://beamdimensions.com/database/American/AISC/Equal_angles/"},
         {"label": "Engineering ToolBox — steel angles, equal legs", "url": "https://engineeringtoolbox.com/steel-angles-d_1322.html"}]
SRC_HSS = [{"label": "AISC Modern Steel — HSS design wall thickness = 0.93 × nominal", "url": "https://www.aisc.org/globalassets/modern-steel/archives/2005/07/2005v07_spec_hss.pdf"}]
SRC_P = [{"label": "Engineering ToolBox — ASME B36.10 steel pipe dimensions", "url": "https://engineeringtoolbox.com/steel-pipes-dimensions-d_43.html"}]

def arc(cx, cy, r, a0, a1, n=SEG):
    span = a1 - a0
    k = max(2, int(round(n * abs(span) / (math.pi / 2))))
    return [(cx + r * math.cos(a0 + span * i / k), cy + r * math.sin(a0 + span * i / k)) for i in range(k + 1)]

def dedupe(pts, eps=1e-6):
    out = []
    for p in pts:
        if not out or (abs(p[0] - out[-1][0]) > eps or abs(p[1] - out[-1][1]) > eps): out.append(p)
    if abs(out[0][0] - out[-1][0]) < eps and abs(out[0][1] - out[-1][1]) < eps: out.pop()
    return out

def area(pts):
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))

def prof_w(d, bf, tw, tf, r):
    h = tw / 2
    right = [(bf / 2, 0), (bf / 2, tf), (h + r, tf)] + arc(h + r, tf + r, r, -math.pi / 2, -math.pi) \
          + arc(h + r, d - tf - r, r, math.pi, math.pi / 2) + [(bf / 2, d - tf), (bf / 2, d)]
    left = [(-y, z) for (y, z) in reversed(right)]
    pts = dedupe(right + left)
    return [(y, z) for (y, z) in pts]

def prof_c(d, bf, tw, tf, k):
    s = math.sqrt(1 + 1 / 36)
    r = (tw / 6 + k - tf - bf / 12) / (s - 1 / 6)
    cx, cy = tw + r, k
    nx, ny = (1 / 6) / s, 1 / s
    ttoe = tf - bf / 12
    a_line = math.atan2(-ny, -nx)          # tangent point on sloped flange face
    bot = [(0, 0), (bf, 0), (bf, ttoe)] + arc(cx, cy, r, a_line, -math.pi)
    top = [(y, d - z) for (y, z) in reversed(bot)]
    pts = dedupe(bot + top)
    # shift so web centre-line-ish: keep back of web at y=0, then centre bbox in y
    return [(y - bf / 2, z) for (y, z) in pts], r, ttoe, tf + (bf / 2 - tw) / 6

def prof_l(b, t, r):
    pts = [(0, 0), (b, 0), (b, t), (t + r, t)] + arc(t + r, t + r, r, -math.pi / 2, -math.pi) + [(t, b), (0, b)]
    return dedupe(pts)

def rsq(B, rad):
    h = B / 2 - rad; pts = []
    for (cx, cy, a0) in ((h, -h, -math.pi / 2), (h, h, 0), (-h, h, math.pi / 2), (-h, -h, math.pi)):
        pts += arc(cx, cy, rad, a0, a0 + math.pi / 2)[:-1] if rad > 0 else [(cx, cy)]
    return pts

def ear_clip(pts):
    """Triangulate a simple CCW polygon; returns index triples."""
    idx = list(range(len(pts))); tris = []
    def cross(o, a, b): return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
    def inside(p, a, b, c):
        return cross(a, b, p) >= -1e-12 and cross(b, c, p) >= -1e-12 and cross(c, a, p) >= -1e-12
    guard = 0
    while len(idx) > 3 and guard < 100000:
        guard += 1; n = len(idx); best = None
        for i in range(n):
            ia, ib, ic = idx[i - 1], idx[i], idx[(i + 1) % n]
            a, b, c = pts[ia], pts[ib], pts[ic]
            if cross(a, b, c) <= 1e-12: continue
            if any(inside(pts[j], a, b, c) for j in idx if j not in (ia, ib, ic)): continue
            # prefer the fattest ear to avoid slivers
            l = max((a[0]-b[0])**2+(a[1]-b[1])**2, (b[0]-c[0])**2+(b[1]-c[1])**2, (c[0]-a[0])**2+(c[1]-a[1])**2)
            q = cross(a, b, c) / l
            if best is None or q > best[0]: best = (q, i, (ia, ib, ic))
        if best is None: raise RuntimeError("ear clip failed")
        tris.append(best[2]); idx.pop(best[1])
    tris.append(tuple(idx))
    return tris

def solid_mesh(name, pts_in, mat):
    pts = [(y * IN, z * IN) for (y, z) in pts_in]
    bm = bmesh.new()
    a = [bm.verts.new((0, y, z)) for (y, z) in pts]
    b = [bm.verts.new((LEN, y, z)) for (y, z) in pts]
    n = len(pts)
    for i in range(n):
        bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    if area(pts) < 0: raise RuntimeError("profile not CCW")
    for (i, j, k) in ear_clip(pts):
        bm.faces.new((b[i], b[j], b[k])); bm.faces.new((a[k], a[j], a[i]))
    return finish_mesh(bm, name, mat)

def hollow_mesh(name, outer_in, inner_in, mat):
    assert len(outer_in) == len(inner_in)
    O = [(y * IN, z * IN) for (y, z) in outer_in]; I = [(y * IN, z * IN) for (y, z) in inner_in]
    bm = bmesh.new(); n = len(O)
    o0 = [bm.verts.new((0, y, z)) for (y, z) in O]; o1 = [bm.verts.new((LEN, y, z)) for (y, z) in O]
    i0 = [bm.verts.new((0, y, z)) for (y, z) in I]; i1 = [bm.verts.new((LEN, y, z)) for (y, z) in I]
    for j in range(n):
        k = (j + 1) % n
        bm.faces.new((o0[j], o0[k], o1[k], o1[j]))
        bm.faces.new((i0[k], i0[j], i1[j], i1[k]))
        bm.faces.new((o0[k], o0[j], i0[j], i0[k]))
        bm.faces.new((o1[j], o1[k], i1[k], i1[j]))
    return finish_mesh(bm, name, mat)

def finish_mesh(bm, name, mat):
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4], quad_method='FIXED', ngon_method='EAR_CLIP')
    bm.normal_update()
    man = all(e.is_manifold for e in bm.edges)
    capA = sum(f.calc_area() for f in bm.faces if abs(f.normal.x) > 0.99) / 2   # mm2 per cap
    man = (man, round(capA, 1))
    for v in bm.verts: v.co *= 0.001
    o = G['finish'](bm, name, mat)
    for poly in o.data.polygons:          # end caps are planar: flat shade so long cap triangles don't streak
        if abs(poly.normal.x) > 0.99: poly.use_smooth = False
    return o, man

def mat():
    return G['material']("MillScaleSteel", (0.085, 0.088, 0.095), 0.55, 0.58)

def slugify(s):
    return "steel-" + s.lower().replace("/", "_").replace(".", "_").replace("-", "_")

def frac(x):
    return {0.25: "1/4", 0.375: "3/8", 0.5: "1/2"}.get(x, "%g" % x)

def render_big(o, path):
    from mathutils import Vector
    size = max(o.dimensions)
    k = max(1.0, size / 0.3)
    sc = bpy.context.scene; cam = sc.camera
    saved = {}
    bd = bpy.data.objects.get("Backdrop")
    if bd: saved["bd"] = (bd.scale.copy(), bd.location.copy()); bd.scale = bd.scale * k
    for n in ("Key", "Fill", "Rim"):
        L_ = bpy.data.objects.get(n)
        if L_:
            saved[n] = (L_.location.copy(), L_.data.energy)
            L_.location = L_.location * k; L_.data.energy = L_.data.energy * k * k
    ce = cam.data.clip_end; cam.data.clip_end = max(1000, 50 * size)
    try:
        G['frame_and_render'](o, path, rest="upright", elev=20, azim=-70)
    finally:
        cam.data.clip_end = ce
        if bd: bd.scale, bd.location = saved["bd"]
        for n in ("Key", "Fill", "Rim"):
            if n in saved:
                L_ = bpy.data.objects[n]; L_.location, L_.data.energy = saved[n]

def out(o, slug, entry, man, area_in2):
    entry["_A"] = area_in2 * 645.16
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    render_big(o, os.path.join(ROOT, "thumbs", slug + ".jpg"))
    plf = area_in2 * 3.4028   # 490 lb/ft3 steel
    kgm = area_in2 * 645.16e-6 * 7850
    entry["specs"] += [["Modelled area", f"{area_in2:.2f} in² ({area_in2 * 645.16:.0f} mm²)"],
                       ["Modelled weight", f"{plf:.1f} lb/ft ({kgm:.1f} kg/m)"],
                       ["Model length", "1 m (1000 mm) — rescale along X for any length"],
                       ["Origin", "One end face; X runs along the member"]]
    entry.update({"slug": slug, "category": "Building", "tris": G['tri_count'](o), "glb": f"models/{slug}.glb",
                  "thumb": f"thumbs/{slug}.jpg", "orbit": "40deg 65deg auto"})
    return entry, man

def main():
    entries = []; report = []
    M = mat()
    for (lab, d, bf, tw, tf, r, plf) in W:
        G['clear_scene_objects']()
        pts = prof_w(d, bf, tw, tf, r)
        o, man = solid_mesh(lab, pts, M)
        slug = slugify(lab)
        e = {"name": f"{lab} wide-flange beam (1 m section)", "family": "Structural steel shapes",
             "standard": "AISC Shapes Database v16 / ASTM A6 (W-shape)",
             "key": f"d {d:g}\" × bf {bf:g}\" · tw {tw:g}\" · tf {tf:g}\" · {plf} lb/ft",
             "keywords": f"{lab.lower()} w beam wide flange i-beam h-beam steel aisc structural column girder",
             "summary": f"Hot-rolled {lab} wide-flange (W) beam modelled as a 1 m (1000 mm) length to AISC v16 dimensions, including the web-to-flange root fillets (r = kdes − tf = {r:g}\"). Mill-scale carbon steel; scale it along its X axis for any length.",
             "specs": [["Depth d", f"{d:g} in ({d * IN:.1f} mm)"], ["Flange width bf", f"{bf:g} in ({bf * IN:.1f} mm)"],
                       ["Web thickness tw", f"{tw:g} in ({tw * IN:.2f} mm)"], ["Flange thickness tf", f"{tf:g} in ({tf * IN:.2f} mm)"],
                       ["Root fillet r", f"{r:g} in ({r * IN:.2f} mm)"], ["Nominal weight", f"{plf} lb/ft"]],
             "sources": SRC_W, "reference": "AISC Steel Construction Manual / Shapes Database v16.0, W-shape dimensions (d, bf, tw, tf, kdes)."}
        e, man = out(o, slug, e, man, area(pts)); entries.append(e); report.append((slug, man, e["tris"], round(e["_A"], 1)))
    for (lab, d, bf, tw, tf, k, plf) in C:
        G['clear_scene_objects']()
        pts, r, ttoe, troot = prof_c(d, bf, tw, tf, k)
        o, man = solid_mesh(lab, pts, M)
        slug = slugify(lab)
        e = {"name": f"{lab} American standard channel (1 m section)", "family": "Structural steel shapes",
             "standard": "AISC Shapes Database v16 / ASTM A6 (C-shape)",
             "key": f"d {d:g}\" × bf {bf:g}\" · tw {tw:g}\" · tf {tf:g}\" avg · {plf} lb/ft",
             "keywords": f"{lab.lower()} c channel american standard channel steel aisc structural sloped flange",
             "summary": f"Hot-rolled {lab} American standard channel, 1 m (1000 mm) long, with the 2:12 (16.7%) tapered inner flange faces and web root fillets sized so the fillet ends at the AISC k distance ({k:g}\"). Mill-scale carbon steel; rescale along X for length.",
             "specs": [["Depth d", f"{d:g} in ({d * IN:.1f} mm)"], ["Flange width bf", f"{bf:g} in ({bf * IN:.1f} mm)"],
                       ["Web thickness tw", f"{tw:g} in ({tw * IN:.2f} mm)"], ["Avg. flange thickness tf", f"{tf:g} in ({tf * IN:.2f} mm)"],
                       ["Flange slope", "2 in 12 (16.67%)"], ["k (design)", f"{k:g} in"],
                       ["Modelled root fillet", f"{r:.3f} in"], ["Flange thickness at toe", f"{ttoe:.3f} in"],
                       ["Nominal weight", f"{plf} lb/ft"]],
             "sources": SRC_C, "reference": "AISC Shapes Database v16.0, C-shape dimensions (d, bf, tw, tf, kdes); tf is the average flange thickness at bf/2 with a 16.67% taper."}
        e, man = out(o, slug, e, man, area(pts)); entries.append(e); report.append((slug, man, e["tris"], round(e["_A"], 1)))
    for (lab, b, t, r, plf) in L:
        G['clear_scene_objects']()
        pts = prof_l(b, t, r)
        pts_c = [(y - b / 2, z) for (y, z) in pts]
        o, man = solid_mesh(lab, pts_c, M)
        slug = slugify(lab)
        e = {"name": f"{b}\" × {b}\" × {frac(t)}\" equal-leg angle (1 m section)", "family": "Structural steel shapes",
             "standard": "AISC Shapes Database v16 / ASTM A6 (L-shape)",
             "key": f"{b}\" × {b}\" legs · {frac(t)}\" thick · {plf} lb/ft",
             "keywords": f"{lab.lower()} angle iron equal leg angle steel aisc structural l-shape lintel bracket",
             "summary": f"Hot-rolled {lab} equal-leg angle, 1 m (1000 mm) long, with the inside root fillet (r = k − t = {r:g}\"). Mill-scale carbon steel; rescale along X for length.",
             "specs": [["Leg length", f"{b} in ({b * IN:.1f} mm)"], ["Thickness t", f"{frac(t)} in ({t * IN:.2f} mm)"],
                       ["Root fillet r", f"{r:g} in ({r * IN:.2f} mm)"], ["Nominal weight", f"{plf} lb/ft"]],
             "sources": SRC_L, "reference": "AISC Shapes Database v16.0, L-shape dimensions (b, t, kdes)."}
        e, man = out(o, slug, e, man, area(pts)); entries.append(e); report.append((slug, man, e["tris"], round(e["_A"], 1)))
    for (lab, B, tn, td, plf) in HSS:
        G['clear_scene_objects']()
        Opts = [(y, z + B / 2) for (y, z) in rsq(B, 2 * td)]
        Ipts = [(y, z + B / 2) for (y, z) in rsq(B - 2 * td, td)]
        o, man = hollow_mesh(lab, Opts, Ipts, M)
        slug = slugify(lab)
        A = area(Opts) - area(Ipts)
        e = {"name": f"HSS {B}×{B}×{frac(tn)} square tube (1 m section)", "family": "Structural steel shapes",
             "standard": "AISC Shapes Database v16 / ASTM A500 (square HSS)",
             "key": f"{B}\" × {B}\" · {frac(tn)}\" nominal wall ({td}\" design) · {plf} lb/ft",
             "keywords": f"{lab.lower()} hss square tube structural tubing steel aisc a500 hollow section",
             "summary": f"Cold-formed square hollow structural section {B}×{B}×{frac(tn)}, 1 m (1000 mm) long, modelled with the AISC design wall thickness (0.93 × nominal = {td}\") and outside corner radius 2t ({2 * td:.3f}\"). Mill-finish carbon steel; rescale along X for length.",
             "specs": [["Outside size", f"{B} × {B} in ({B * IN:.1f} mm)"], ["Nominal wall", f"{frac(tn)} in"],
                       ["Design wall t (0.93 × nominal)", f"{td} in ({td * IN:.2f} mm)"],
                       ["Outside corner radius", f"{2 * td:.3f} in (2t)"], ["Inside corner radius", f"{td} in (1t)"],
                       ["Nominal weight", f"{plf} lb/ft"]],
             "sources": SRC_HSS + [{"label": "Engineering ToolBox — square HSS", "url": "https://www.engineeringtoolbox.com/square-hollow-structural-sections-hss-d_1478.html"}],
             "reference": "AISC Shapes Database v16.0 square HSS; design wall = 0.93 t (AISC 360 B4.2); corner radius 2t."}
        e, man = out(o, slug, e, man, A); entries.append(e); report.append((slug, man, e["tris"], round(e["_A"], 1)))
    for (lab, nps, OD, wt, plf) in PIPE:
        G['clear_scene_objects']()
        N = 72
        Opts = [(OD / 2 * math.cos(2 * math.pi * j / N), OD / 2 + OD / 2 * math.sin(2 * math.pi * j / N)) for j in range(N)]
        Ipts = [((OD / 2 - wt) * math.cos(2 * math.pi * j / N), OD / 2 + (OD / 2 - wt) * math.sin(2 * math.pi * j / N)) for j in range(N)]
        o, man = hollow_mesh(lab, Opts, Ipts, M)
        slug = "steel-pipe" + ("2_1_2" if nps == "2-1/2" else nps) + "-std"
        A = math.pi / 4 * (OD ** 2 - (OD - 2 * wt) ** 2)
        e = {"name": f"Pipe {nps} STD round structural pipe (1 m section)", "family": "Structural steel shapes",
             "standard": "AISC Shapes Database v16 (Pipe STD) / ASTM A53 Gr. B, ASME B36.10 Sch 40",
             "key": f"NPS {nps} · OD {OD}\" · wall {wt}\" (STD / Sch 40) · {plf} lb/ft",
             "keywords": f"pipe {nps} std schedule 40 round hss steel pipe column bollard a53 aisc",
             "summary": f"NPS {nps} standard-weight (Schedule 40) steel pipe used as a structural round section, 1 m (1000 mm) long, plain square-cut ends. Black mill-finish carbon steel; rescale along X for length.",
             "specs": [["Outside diameter", f"{OD} in ({OD * IN:.1f} mm)"], ["Wall (nominal)", f"{wt} in ({wt * IN:.2f} mm)"],
                       ["Inside diameter", f"{OD - 2 * wt:.3f} in"], ["Nominal weight", f"{plf} lb/ft"]],
             "sources": SRC_P, "reference": "ASME B36.10M standard-weight wall; AISC Shapes Database v16.0 Pipe STD."}
        e, man = out(o, slug, e, man, A); entries.append(e); report.append((slug, man, e["tris"], round(e["_A"], 1)))
    for e in entries: e.pop("_A", None)
    G['save_catalog'](NAME, entries)
    return report

try:
    rep = main()
    G['mark_done'](NAME, {"ok": True, "n": len(rep), "report": rep})
except Exception:
    G['mark_done'](NAME, {"ok": False, "tb": traceback.format_exc()})
