"""Built to Last — standardised hand tools (family prefix "tool").

Run in background Blender:  blender -b generators/studio.blend --python generators/tool.py
Optional env BTL_TOOL_SUBSET="hexkey-2.5,spanner-13,s12-17,s6-6" builds only those (test mode, no catalog write).

Families and dimension sources (all mm):
  * ISO 2936 hexagon socket screw keys (L keys): s, e, l1 (standard series), l2
      amesweb.info hex key chart (ISO 2936:2001) / fasten.it DIN ISO 2936.
  * DIN 3113 form A / ISO 3318 combination spanners: jaw thickness, head widths, ring thickness, length
      Würth/RECA distributor catalogue table "Ring-Maulschlüssel DIN 3113, 15° abgewinkelt".
  * 1/2" and 1/4" drive 6-point sockets DIN 3124 / ISO 2725-1: L, D1 (nut end), D2 (drive end)
      Bahco distributor datasheets (RS / chipdip), cross-checked with Hoffmann 642220-24 and Facom S.17H.
      Female square per ISO 1174-1 Table 2 (s2, e2 min, l2 min).
Geometry not tabulated in the standards (bend radius of keys, spanner shank width/I-beam recess,
throat relief, socket wall step position, hex bore depth) is stated as such in each entry.
"""
import bpy, os, sys, math, json, bmesh, traceback, time
from mathutils import Vector, Matrix

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "tool"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
fmt = G['fmt']

SUBSET = [s for s in os.environ.get("BTL_TOOL_SUBSET", "").split(",") if s]
T0 = time.time()

# ---------------------------------------------------------------- tables
# ISO 2936 : s -> (e_min, e_max, l1 standard, l2)
HEXKEY = {1.5: (1.63, 1.68, 46.5, 15.5), 2: (2.18, 2.25, 52, 18), 2.5: (2.75, 2.82, 58.5, 20.5),
          3: (3.31, 3.39, 66, 23), 4: (4.44, 4.53, 74, 29), 5: (5.58, 5.67, 85, 33),
          6: (6.71, 6.81, 96, 38), 8: (8.97, 9.09, 108, 44), 10: (11.23, 11.37, 122, 50)}
# DIN 3113 A : SW -> (jaw thickness, jaw head width, ring thickness, ring head width, overall length)
SPANNER = {6: (3.4, 14.2, 5.1, 10, 100), 7: (3.6, 16.2, 5.5, 11.2, 110), 8: (3.8, 18.2, 5.9, 12.8, 120),
           9: (4, 20.2, 6.3, 14.3, 130), 10: (4.3, 22.1, 6.9, 15.4, 140), 11: (4.5, 24.1, 7.3, 16.9, 150),
           12: (4.9, 26.1, 7.7, 18.3, 160), 13: (5.2, 28.1, 7.9, 19.6, 170), 14: (5.5, 30.1, 8.7, 21.4, 180),
           15: (5.8, 32.1, 9.1, 22.7, 190), 16: (6.1, 34.1, 9.6, 24.1, 200), 17: (6.4, 36.1, 9.8, 25.6, 210),
           18: (6.8, 38, 10.4, 27.2, 220), 19: (7, 40, 11, 28.6, 232), 21: (7.4, 44, 12, 31.5, 250),
           22: (8.2, 46, 12.6, 33, 260), 24: (8.5, 50, 13.6, 36.5, 280)}
# sockets : SW -> (L, D1 nut end, D2 drive end)
SOCK12 = {8: (38, 12.9, 22.0), 9: (38, 14.2, 22.0), 10: (38, 15.4, 22.0), 11: (38, 16.6, 22.0),
          12: (38, 17.9, 22.0), 13: (38, 19.1, 22.0), 14: (38, 20.4, 22.0), 15: (38, 21.6, 22.0),
          16: (38, 22.9, 22.0), 17: (38, 24.1, 23.0), 18: (38, 25.4, 23.5), 19: (38, 26.6, 24.0),
          21: (39, 29.1, 25.0), 22: (39, 30.4, 25.5), 24: (41, 32.9, 26.5)}
SOCK6 = {4: (24.7, 6.8, 11.9), 4.5: (24.7, 7.4, 11.9), 5: (24.7, 8.1, 11.9), 5.5: (24.7, 8.7, 11.9),
         6: (24.7, 9.3, 11.9), 7: (24.7, 10.8, 11.9), 8: (24.7, 11.9, 11.9), 9: (24.7, 13.4, 12.4),
         10: (24.7, 14.5, 13.0), 11: (24.7, 15.9, 14.1), 12: (24.7, 16.9, 15.0), 13: (24.7, 18.0, 15.6),
         14: (24.7, 19.6, 16.0)}
# ISO 1174-1 female square: drive -> (s2 (mid of 6.41..6.63 / 12.76..13.03), e2 used, l2 min depth, d3 min hole)
FSQ = {"6.3": (6.52, 8.9, 8.0, 2.5), "12.5": (12.9, 17.6, 16.0, 6.0)}

SRC = {
    "hexkey": [{"label": "AMES — Hex socket screw key chart (ISO 2936:2001)", "url": "https://amesweb.info/Tools/Hexagon-Socket-Screw-Key-Chart.aspx"},
               {"label": "fasten.it — DIN ISO 2936 dimension table", "url": "https://fasten.it/en/norms/norm/din_iso_2936"}],
    "spanner": [{"label": "RECA/Würth catalogue ch. 5 — Ring-Maulschlüssel DIN 3113, 15° (table)", "url": "https://www.reca.co.at/de/wp-content/uploads/sites/6/2021/09/Kapitel-05-Handwerkzeuge.pdf"},
                {"label": "RS datasheet — 18 mm combination spanner DIN 3113 form A / ISO 3318 (cross-check)", "url": "https://docs.rs-online.com/8224/A700000015004733.pdf"}],
    "s12": [{"label": "RS / Bahco datasheet — 1/2\" metric sockets DIN 3124 / ISO 2725 (L, D1, D2)", "url": "https://nonprod.docs.rs-online.com/b08f/0900766b805a05b7.pdf"},
            {"label": "Hoffmann 642220-24 — 1/2\" 6-point socket 24 mm, DIN 3124 (D 32, L 41)", "url": "https://www.hoffmann-group.com/US/en/hus/p/642220-24"},
            {"label": "ISO 1174-1:2011 sample — female square drive dimensions", "url": "https://cdn.standards.iteh.ai/samples/53384/d588552bc440487cbe360ba1203df93f/ISO-1174-1-2011.pdf"}],
    "s6": [{"label": "Bahco 6700SM datasheet — 1/4\" metric hexagon sockets (L, D1, D2)", "url": "https://static.chipdip.ru/lib/319/DOC031319307.pdf"},
           {"label": "RS listing — 1/4\" 6 mm 6-point socket, 24.7 mm long", "url": "https://uk.rs-online.com/web/p/sockets/5094173"},
           {"label": "ISO 1174-1:2011 sample — female square drive dimensions", "url": "https://cdn.standards.iteh.ai/samples/53384/d588552bc440487cbe360ba1203df93f/ISO-1174-1-2011.pdf"}],
}

def mat_key(): return G['material']("HexKeyBlackOxide", (0.05, 0.05, 0.055), 1.0, 0.45)
def mat_satin(): return G['material']("SatinChromeCrV", (0.50, 0.50, 0.51), 1.0, 0.33)
def mat_polish(): return G['material']("PolishedChromeCrV", (0.58, 0.58, 0.59), 1.0, 0.13)

# ---------------------------------------------------------------- helpers
def obj_from_bm(bm, name, mat=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    if mat: me.materials.append(mat)
    return o

def prism(poly, z0, z1, name="cutter"):
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, z0)) for x, y in poly]
    hi = [bm.verts.new((x, y, z1)) for x, y in poly]
    n = len(poly)
    bm.faces.new(list(reversed(lo))); bm.faces.new(hi)
    for i in range(n):
        bm.faces.new((lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i]))
    return obj_from_bm(bm, name)

def disc(cx, cy, r, z0, z1, N=96, name="disc"):
    return prism([(cx + r * math.cos(2 * math.pi * i / N), cy + r * math.sin(2 * math.pi * i / N)) for i in range(N)], z0, z1, name)

def bake_mod(o):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear(); old = o.data; o.data = me
    if old.users == 0: bpy.data.meshes.remove(old)

def boolean(o, cutter, op):
    m = o.modifiers.new("b", "BOOLEAN"); m.operation = op; m.object = cutter
    try: m.solver = 'EXACT'
    except Exception: pass
    bake_mod(o)
    cme = cutter.data; bpy.data.objects.remove(cutter, do_unlink=True)
    if cme.users == 0: bpy.data.meshes.remove(cme)

def manifold(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    ok = all(e.is_manifold for e in bm.edges) and len(bm.edges) > 0
    bm.free(); return ok

def finalize(o, mat, scale=0.001):
    o.data.transform(Matrix.Scale(scale, 4))
    o.data.materials.clear(); o.data.materials.append(mat)
    for p in o.data.polygons: p.use_smooth = True
    try: o.data.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o

def smooth(u):
    u = min(1.0, max(0.0, u)); return u * u * (3 - 2 * u)

# ---------------------------------------------------------------- ISO 2936 hex key
def build_hexkey(s):
    emin, emax, l1, l2 = HEXKEY[s]
    e = 0.5 * (emin + emax)
    R = s / math.sqrt(3)                       # sharp circumradius
    rc = (R - e / 2) / (1 / math.sin(math.radians(60)) - 1)   # corner radius giving mean e
    prof = []
    for k in range(6):
        a = math.radians(60 * k)
        cc = R - rc / math.sin(math.radians(60))
        for da in (-30, 0, 30):
            b = a + math.radians(da)
            prof.append((cc * math.cos(a) + rc * math.cos(b), cc * math.sin(a) + rc * math.sin(b)))
    eh = e / 2                                 # in-plane half width (corners lie in the bend plane)
    r_in = 1.0 * s                             # inner bend radius (not tabulated; typical forming radius)
    Rc = r_in + eh
    ch = 0.12 * s                              # end chamfer
    # path samples: (point, tangent, scale)
    path = []
    E1 = Vector((l1 - eh, 0, 0)); t1 = Vector((-1, 0, 0))
    path.append((E1, t1, 1 - 2 * ch / s)); path.append((E1 + t1 * ch, t1, 1.0))
    C = Vector((Rc, Rc, 0)); NA = 18
    for i in range(NA + 1):
        a = math.radians(-90 - 90 * i / NA)
        p = C + Rc * Vector((math.cos(a), math.sin(a), 0))
        t = Vector((math.sin(a), -math.cos(a), 0))   # direction of travel (decreasing angle)
        path.append((p, t, 1.0))
    E2 = Vector((0, l2 - eh, 0)); t2 = Vector((0, 1, 0))
    path.append((E2 - t2 * ch, t2, 1.0)); path.append((E2, t2, 1 - 2 * ch / s))
    bm = bmesh.new(); rings = []
    for p, t, k in path:
        n = Vector((-t.y, t.x, 0)); z = Vector((0, 0, 1))
        rings.append([bm.verts.new(p + n * (u * k) + z * (v * k)) for u, v in prof])
    M = len(prof)
    for a, b in zip(rings[:-1], rings[1:]):
        for j in range(M):
            bm.faces.new((a[j], a[(j + 1) % M], b[(j + 1) % M], b[j]))
    for ring, p in ((rings[0], path[0][0]), (rings[-1], path[-1][0])):
        c = bm.verts.new(p)
        for j in range(M): bm.faces.new((ring[j], ring[(j + 1) % M], c))
    o = obj_from_bm(bm, f"ISO2936_{fmt(s)}")
    return finalize(o, mat_key()), dict(e=e, rc=rc, r_in=r_in)

# ---------------------------------------------------------------- DIN 3113 combination spanner
def build_spanner(sw):
    to, Bo, tr, Br, L = SPANNER[sw]
    th = math.radians(15)
    xo = -L / 2 + Bo / 2; xr = L / 2 - Br / 2
    Rb = 0.5 * Br / th; x0 = xr - Br / 2 - 0.5 * Br - 0.6
    def bend(co):
        x, y, z = co
        if x <= x0: return Vector((x, y, z))
        s = x - x0; phi = min(s / Rb, th)
        px = x0 + (Rb - z) * math.sin(phi); pz = Rb - (Rb - z) * math.cos(phi)
        if s > Rb * th:
            rem = s - Rb * th; px += rem * math.cos(th); pz += rem * math.sin(th)
        return Vector((px, y, pz))
    # --- shank loft (I-beam section) from open-head centre to ring centre
    wa, wb = 0.38 * Bo, 0.50 * Br
    ta, tb = 0.97 * to, 0.90 * tr
    NS = 64
    bm = bmesh.new(); secs = []
    for i in range(NS + 1):
        u = i / NS; x = xo + (xr - xo) * u
        w = wa + (wb - wa) * u; t = ta + (tb - ta) * u
        dr = 0.13 * t * smooth((u - 0.22) / 0.07) * smooth((0.80 - u) / 0.07)
        hr = 0.27 * w; dl = 0.10 * t + dr; c = 0.10 * t
        h = t / 2; W = w / 2
        sec = [(W, -h + c), (W, h - c), (W - c, h), (hr + dl, h), (hr, h - dr), (-hr, h - dr), (-hr - dl, h),
               (-W + c, h), (-W, h - c), (-W, -h + c), (-W + c, -h), (-hr - dl, -h), (-hr, -h + dr),
               (hr, -h + dr), (hr + dl, -h), (W - c, -h)]
        secs.append([bm.verts.new(bend((x, y, z))) for y, z in sec])
    M = 16
    for a, b in zip(secs[:-1], secs[1:]):
        for j in range(M): bm.faces.new((a[j], a[(j + 1) % M], b[(j + 1) % M], b[j]))
    bm.faces.new(list(reversed(secs[0]))); bm.faces.new(secs[-1])
    body = obj_from_bm(bm, f"DIN3113_{sw}")
    # --- heads
    head_o = disc(xo, 0, Bo / 2, -to / 2, to / 2, 96, "openhead")
    head_r = disc(xr, 0, Br / 2, -tr / 2, tr / 2, 96, "ringhead")
    for v in head_r.data.vertices: v.co = bend(v.co)
    boolean(body, head_o, 'UNION'); boolean(body, head_r, 'UNION')
    # --- open jaw slot, axis 15 deg to shank, opening away from the shank
    rb = 0.18 * sw; a0 = -0.62 * sw; a1 = Bo
    pts = []
    for k in range(7):                                   # rounded throat bottom corners
        ang = math.radians(180 + 90 * k / 6); pts.append((a0 + rb + rb * math.cos(ang), -sw / 2 + rb + rb * math.sin(ang)))
    pts += [(a1, -sw / 2), (a1, sw / 2)]
    for k in range(7):
        ang = math.radians(90 + 90 * k / 6); pts.append((a0 + rb + rb * math.cos(ang), sw / 2 - rb + rb * math.sin(ang)))
    ax = Vector((-math.cos(th), math.sin(th))); pe = Vector((-ax.y, ax.x))
    poly = [(xo + ax.x * a + pe.x * b, ax.y * a + pe.y * b) for a, b in pts]
    poly.reverse()
    boolean(body, prism(poly, -to * 2, to * 2, "slot"), 'DIFFERENCE')
    # --- 12-point ring bore
    swc = sw + 0.1; star = []
    for k in range(12):
        a = math.radians(30 * k); star.append((xr + swc / math.sqrt(3) * math.cos(a), swc / math.sqrt(3) * math.sin(a)))
        a = math.radians(30 * k + 15); r = (swc / 2) / math.cos(math.radians(15)); star.append((xr + r * math.cos(a), r * math.sin(a)))
    bore = prism(star, -tr * 2, tr * 2, "bore")
    for v in bore.data.vertices: v.co = bend(v.co)
    boolean(body, bore, 'DIFFERENCE')
    # --- forged edge round
    ok_before = manifold(body)
    backup = body.data.copy()
    bv = body.modifiers.new("bv", "BEVEL"); bv.width = min(0.35, 0.06 * to); bv.segments = 2
    bv.limit_method = 'ANGLE'; bv.angle_limit = math.radians(35)
    bake_mod(body)
    bevelled = True
    if not manifold(body) and ok_before:
        old = body.data; body.data = backup; bpy.data.meshes.remove(old); bevelled = False
    else:
        bpy.data.meshes.remove(backup)
    return finalize(body, mat_satin()), dict(wa=wa, wb=wb, bevel=bevelled)

# ---------------------------------------------------------------- DIN 3124 socket
def build_socket(drive, sw, L, D1, D2):
    s2, e2, Ls, d3 = FSQ[drive]
    N = 72
    a = s2 / 2
    rcq = (a * math.sqrt(2) - e2 / 2) / (math.sqrt(2) - 1)
    def sq_r(j, scale=1.0):
        th = 2 * math.pi * j / N
        dx, dy = abs(math.cos(th)), abs(math.sin(th))
        rf = a / max(dx, dy); px, py = rf * dx, rf * dy
        if px > a - rcq and py > a - rcq:
            cx = cy = a - rcq; dc = dx * cx + dy * cy
            rf = dc + math.sqrt(max(0.0, dc * dc - (cx * cx + cy * cy) + rcq * rcq))
        return rf * scale
    swc = sw + 0.08
    hexr = lambda j: G['hex_r'](swc, j, N)
    e = swc / math.cos(math.pi / 6)
    Hd = 0.5 * sw + (4.5 if drive == "12.5" else 3.0)   # hex bore depth (Facom L1 values fit 0.5*SW+4.5)
    zhb = L - Hd
    rh = d3 / 2
    co = 0.5 if drive == "12.5" else 0.35                # outer edge chamfers
    rcs = e / 2 + (0.3 if drive == "12.5" else 0.15)     # 120 deg entry countersink
    tan60 = math.tan(math.radians(60))
    zt0 = Ls + 1.0; zt1 = zt0 + abs(D2 - D1) / 2
    circ = lambda r: (lambda j: r)
    def P(j, r, z):
        t = 2 * math.pi * j / N
        return (r * math.cos(t), r * math.sin(t), z)
    loops = [
        lambda j: P(j, sq_r(j, 1.07), 0.0),
        lambda j: P(j, D2 / 2 - co, 0.0),
        lambda j: P(j, D2 / 2, co),
        lambda j: P(j, D2 / 2, zt0),
        lambda j: P(j, D1 / 2, zt1 if abs(D2 - D1) > 0.05 else zt0 + 0.5),
        lambda j: P(j, D1 / 2, L - co),
        lambda j: P(j, D1 / 2 - co, L),
        lambda j: P(j, rcs, L),
        lambda j: P(j, hexr(j), L - (rcs - hexr(j)) / tan60),
        lambda j: P(j, hexr(j), zhb),
        lambda j: P(j, rh, zhb),
        lambda j: P(j, rh, Ls),
        lambda j: P(j, sq_r(j), Ls),
        lambda j: P(j, sq_r(j), 0.5),
    ]
    bm = bmesh.new()
    V = [[bm.verts.new(f(j)) for j in range(N)] for f in loops]
    K = len(V)
    for i in range(K):
        A = V[i]; B = V[(i + 1) % K]
        for j in range(N):
            bm.faces.new((A[j], A[(j + 1) % N], B[(j + 1) % N], B[j]))
    o = obj_from_bm(bm, f"DIN3124_{drive}_{fmt(sw)}")
    return finalize(o, mat_polish()), dict(Hd=Hd, Ls=Ls, s2=s2, e=e)

# ---------------------------------------------------------------- run
def out(slug, o, elev, azim, lens=85):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="upright", elev=elev, azim=azim, lens=lens)

def want(key):
    return (not SUBSET) or key in SUBSET

entries = []; errors = []; nonmanifold = []

for s in HEXKEY:
    key = f"hexkey-{fmt(s)}"
    if not want(key): continue
    try:
        G['clear_scene_objects']()
        o, info = build_hexkey(s)
        if not manifold(o): nonmanifold.append(key)
        emin, emax, l1, l2 = HEXKEY[s]
        slug = f"tool-hexkey-iso2936-{fmt(s).replace('.', '_')}"
        out(slug, o, 62, -20)
        entries.append({
            "slug": slug, "name": f"{fmt(s)} mm hex key (L-shaped Allen key)", "family": "Hex keys (L-shaped)",
            "standard": "ISO 2936 / DIN ISO 2936", "category": "Tools",
            "key": f"s {fmt(s)} mm · l1 {fmt(l1)} × l2 {fmt(l2)} mm",
            "keywords": f"allen key {fmt(s)}mm hex key l key iso 2936 din 911 hexagon socket screw key",
            "summary": f"L-shaped hexagon socket screw key, {fmt(s)} mm across flats, standard-series arm lengths "
                       f"from ISO 2936. Slightly rounded hex corners (across-corners within the e tolerance), "
                       "formed 90° bend and chamfered ends. Black-oxide alloy steel.",
            "specs": [["Across flats s", f"{fmt(s)} mm"], ["Across corners e", f"{fmt(emin)}–{fmt(emax)} mm (modelled {info['e']:.2f})"],
                      ["Long arm l1", f"{fmt(l1)} mm"], ["Short arm l2", f"{fmt(l2)} mm"],
                      ["Inner bend radius", f"{fmt(round(info['r_in'], 2))} mm (typical, not tabulated)"],
                      ["Fits", "ISO 4762 / ISO 10642 socket screws with s = " + fmt(s) + " mm"]],
            "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": "20deg 40deg auto", "sources": SRC["hexkey"],
            "reference": "ISO 2936:2001 table — s, e, l1 (standard series), l2. Bend radius and end chamfer are typical forming values (not tabulated).",
        })
    except Exception:
        errors.append(key + ": " + traceback.format_exc())

for sw in SPANNER:
    key = f"spanner-{sw}"
    if not want(key): continue
    try:
        G['clear_scene_objects']()
        o, info = build_spanner(sw)
        if not manifold(o): nonmanifold.append(key)
        to, Bo, tr, Br, L = SPANNER[sw]
        slug = f"tool-spanner-din3113-{sw}"
        out(slug, o, 58, -18)
        entries.append({
            "slug": slug, "name": f"{sw} mm combination spanner", "family": "Combination spanners",
            "standard": "DIN 3113 form A / ISO 3318 / ISO 7738", "category": "Tools",
            "key": f"{sw} mm · L {fmt(L)} mm · ring Ø{fmt(Br)} × {fmt(tr)} · jaw {fmt(Bo)} × {fmt(to)} mm",
            "keywords": f"{sw}mm combination spanner wrench ring open end din 3113 iso 3318 12 point chrome vanadium",
            "summary": f"Combination spanner for {sw} mm hexagon heads: open jaw angled 15° to the shank, 12-point ring "
                       "cranked 15° out of plane, I-beam shank with a recessed web on both faces. Satin-chrome chrome-vanadium steel, no markings.",
            "specs": [["Width across flats", f"{sw} mm"], ["Overall length", f"{fmt(L)} mm"],
                      ["Open-end head width / thickness", f"{fmt(Bo)} / {fmt(to)} mm"],
                      ["Ring head width / thickness", f"{fmt(Br)} / {fmt(tr)} mm"],
                      ["Jaw angle", "15° to shank"], ["Ring offset", "15°, 12-point bore"],
                      ["Material", "Chrome-vanadium steel, satin chrome"]],
            "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": "10deg 35deg auto", "sources": SRC["spanner"],
            "reference": "Head widths, thicknesses and length from the DIN 3113 (15°) distributor table; shank width/I-beam recess and throat relief are proportioned from those head sizes (not tabulated).",
        })
    except Exception:
        errors.append(key + ": " + traceback.format_exc())

for drive, table, label, src in (("12.5", SOCK12, "1/2\"", "s12"), ("6.3", SOCK6, "1/4\"", "s6")):
    for sw, (L, D1, D2) in table.items():
        key = f"{src}-{fmt(sw)}"
        if not want(key): continue
        try:
            G['clear_scene_objects']()
            o, info = build_socket(drive, sw, L, D1, D2)
            if not manifold(o): nonmanifold.append(key)
            slug = f"tool-socket-{'12_5' if drive == '12.5' else '6_3'}-{fmt(sw).replace('.', '_')}"
            out(slug, o, 38, -28)
            entries.append({
                "slug": slug, "name": f"{fmt(sw)} mm socket, {label} drive, 6-point", "family": f"{label} drive sockets",
                "standard": "DIN 3124 / ISO 2725-1 (drive ISO 1174-1)", "category": "Tools",
                "key": f"{fmt(sw)} mm 6-pt · {label} ({drive} mm) square · L {fmt(L)} · Ø{fmt(D1)} / Ø{fmt(D2)} mm",
                "keywords": f"{fmt(sw)}mm socket {label} drive 6 point hex socket din 3124 iso 2725 ratchet chrome vanadium",
                "summary": f"Standard-length 6-point socket for {fmt(sw)} mm hexagon heads on a {label} square drive. "
                           "Hex bore with 120° entry countersink, through hole, ISO 1174 female square with lead-in. Polished chrome, no markings.",
                "specs": [["Width across flats", f"{fmt(sw)} mm (6-point)"], ["Drive", f"{label} = {drive} mm female square"],
                          ["Overall length L", f"{fmt(L)} mm"], ["Nut-end diameter D1", f"{fmt(D1)} mm"],
                          ["Drive-end diameter D2", f"{fmt(D2)} mm"], ["Hex bore depth", f"{fmt(info['Hd'])} mm"],
                          ["Square depth", f"{fmt(info['Ls'])} mm (ISO 1174-1 l2 min)"]],
                "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
                "orbit": "20deg 50deg auto", "sources": SRC[src],
                "reference": "L, D1, D2 from the manufacturer's DIN 3124 table; female square s2/e2/l2 from ISO 1174-1; hex bore depth 0.5·SW + const (fits published L1 values) and step position are modelling choices.",
            })
        except Exception:
            errors.append(key + ": " + traceback.format_exc())

if not SUBSET and entries:
    G['save_catalog']("hand-tools", entries)
G['mark_done'](NAME, {"n": len(entries), "errors": errors, "nonmanifold": nonmanifold, "subset": SUBSET,
                      "secs": round(time.time() - T0, 1), "slugs": [e["slug"] for e in entries],
                      "tris": [e["tris"] for e in entries]})
