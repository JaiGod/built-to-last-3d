"""Built to Last — measuring & layout tools (family prefix "measure-").

Run in background Blender:  blender -b generators/studio.blend --python generators/measure.py
Optional env BTL_MEASURE_SUBSET="rule-150,caliper-150" builds only those keys (test mode, no catalog write).

Every graduation is placed at its exact nominal position (k * 1 mm, k * 0.5 mm, vernier k * 0.98 mm,
micrometer thimble k * 7.2 deg); engraving is modelled as black-filled inlay geometry (closed boxes and
font-mesh numerals) sitting 0.02 mm proud of the face, so it stays crisp at any zoom.

Dimension sources (mm unless noted) — all looked up 2026-12-13:
  * Stainless rules: Mitutoyo 182 wide rigid rules (150x19, 300x25, 450x30, 600x30, thickness 3/64" = 1.19);
    edge layout (upper edge 1 mm, lower edge 0.5 mm) from Hoffmann/BMI 461630 stainless rules.
  * Vernier calipers: Mitutoyo 530 series table (150 mm: L 229, a 40, b 21, c 17, d 16; 200 mm: L 288, a 50,
    b 24.5, c 20.5, d 16); 0.02 mm vernier = 50 divisions over 49 mm.
  * Outside micrometer 0-25 mm: Mitutoyo 103-137 (L 30.3, a 2.8, b 9, c 28; spindle/anvil 6.35; scale dia 18;
    0.5 mm spindle pitch, 50-division thimble).
  * Combination square: 12"/300 mm blade 1" x 3/32", head 3 5/8" long (McMaster 2107A23 listing);
    cast-iron head with vial, scriber, reversible lock bolt (RS 0218493 listing).
  * Try square DIN 875: blade 150 x 20 x 5, stock 100 x 20 (RS 3006449 listing).
  * Tape 7.5 m x 25 mm blade (Draper datasheet); 7.5 m case 87 x 87 (Klein listing); case width fits a 90x90x50 pack (Extol).
  * 24 in box level: 610 x 64 x 30, 3 vials, 0.5 mm/m (Klein 93524 datasheet).
  * Feeler set: 20 blades 0.05-1.00 mm in 0.05 steps, 1/2" wide (Global Industrial), 100 mm long, DIN 2275 (RS 0642057 Vogel).
"""
import bpy, os, sys, math, json, bmesh, traceback, time
from mathutils import Vector, Matrix

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "measure"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
fmt = G['fmt']
SUBSET = [s for s in os.environ.get("BTL_MEASURE_SUBSET", "").split(",") if s]
T0 = time.time()
TAU = 2 * math.pi

# ------------------------------------------------------------------ materials
def M_(name, rgb, met, rough, trans=0.0, ior=1.45):
    m = G['material'](name, rgb, met, rough)
    if trans > 0:
        b = m.node_tree.nodes["Principled BSDF"]
        for k in ("Transmission Weight", "Transmission"):
            if k in b.inputs:
                b.inputs[k].default_value = trans; break
        if "IOR" in b.inputs: b.inputs["IOR"].default_value = ior
    return m

def mat_stainless(): return M_("MeasStainlessSatinB", (0.40, 0.40, 0.39), 1.0, 0.36)
def mat_chrome(): return M_("MeasSatinChromeB", (0.46, 0.46, 0.47), 1.0, 0.25)
def mat_ink(): return M_("MeasEngraveInkB", (0.004, 0.004, 0.004), 0.0, 0.92)
def mat_red(): return M_("MeasRedInk", (0.55, 0.02, 0.02), 0.0, 0.5)
def mat_white(): return M_("MeasWhitePrint", (0.85, 0.85, 0.83), 0.0, 0.5)
def mat_carbide(): return M_("MeasCarbide", (0.22, 0.22, 0.23), 1.0, 0.3)
def mat_enamel(): return M_("MeasGreyHammerEnamelB", (0.045, 0.05, 0.055), 0.1, 0.6)
def mat_wrinkle(): return M_("MeasBlackWrinkleEnamel", (0.025, 0.025, 0.027), 0.1, 0.75)
def mat_blackox(): return M_("MeasBlackOxide", (0.05, 0.05, 0.055), 1.0, 0.45)
def mat_toolsteel(): return M_("MeasGroundToolSteelB", (0.38, 0.38, 0.39), 1.0, 0.35)
def mat_tape(): return M_("MeasTapeYellowCoat", (0.80, 0.58, 0.04), 0.0, 0.35)
def mat_case(): return M_("MeasCaseABS", (0.10, 0.10, 0.11), 0.0, 0.45)
def mat_rubber(): return M_("MeasRubberTPR", (0.02, 0.02, 0.02), 0.0, 0.85)
def mat_steelclip(): return M_("MeasSpringSteelClip", (0.45, 0.45, 0.46), 1.0, 0.3)
def mat_alu(): return M_("MeasAluminiumMillB", (0.55, 0.56, 0.57), 1.0, 0.35)
def mat_glass(): return M_("MeasVialAcrylic", (0.95, 0.97, 0.97), 0.0, 0.03, trans=1.0, ior=1.49)
def mat_liquid(): return M_("MeasVialLiquid", (0.55, 0.85, 0.08), 0.0, 0.05, trans=0.85, ior=1.36)
def mat_bubble(): return M_("MeasVialBubble", (0.92, 0.95, 0.85), 0.0, 0.1)
def mat_spring(): return M_("MeasBrightSpringSteelC", (0.30, 0.30, 0.32), 1.0, 0.38)
def mat_zinc(): return M_("MeasZincPlateB", (0.50, 0.51, 0.52), 1.0, 0.4)

# ------------------------------------------------------------------ geometry helpers (mm)
def flat(ox=0.0, oy=0.0, oz=0.0, rot=0.0):
    c, s = math.cos(rot), math.sin(rot)
    return lambda u, v, w: (ox + u * c - v * s, oy + u * s + v * c, oz + w)

def hexa(bm, M, u0, u1, v0, v1, w0, w1):
    P = [(u0, v0, w0), (u1, v0, w0), (u1, v1, w0), (u0, v1, w0),
         (u0, v0, w1), (u1, v0, w1), (u1, v1, w1), (u0, v1, w1)]
    V = [bm.verts.new(M(*p)) for p in P]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([V[i] for i in f])

def box(bm, x0, x1, y0, y1, z0, z1):
    hexa(bm, lambda u, v, w: (u, v, w), x0, x1, y0, y1, z0, z1)

def dedupe(pts, eps=1e-6):
    out = []
    for p in pts:
        if not out or (abs(p[0] - out[-1][0]) > eps or abs(p[1] - out[-1][1]) > eps): out.append(p)
    while len(out) > 2 and abs(out[0][0] - out[-1][0]) < eps and abs(out[0][1] - out[-1][1]) < eps: out.pop()
    return out

def prism(bm, pts, e0, e1, M=lambda a, b, e: (a, b, e)):
    pts = dedupe(pts); n = len(pts)
    bot = [bm.verts.new(M(p[0], p[1], e0)) for p in pts]
    top = [bm.verts.new(M(p[0], p[1], e1)) for p in pts]
    bm.faces.new(bot); bm.faces.new(top)
    for i in range(n):
        bm.faces.new((bot[i], bot[(i + 1) % n], top[(i + 1) % n], top[i]))

def prism_holes(bm, outer, holes, e0, e1, M=lambda a, b, e: (a, b, e)):
    loops = [dedupe(outer)] + [dedupe(h) for h in holes]
    rings = []
    for e in (e0, e1):
        edges = []; R = []
        for lp in loops:
            vs = [bm.verts.new(M(p[0], p[1], e)) for p in lp]
            for i in range(len(vs)): edges.append(bm.edges.new((vs[i], vs[(i + 1) % len(vs)])))
            R.append(vs)
        bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=edges)
        rings.append(R)
    for lb, lt in zip(rings[0], rings[1]):
        n = len(lb)
        for i in range(n):
            bm.faces.new((lb[i], lb[(i + 1) % n], lt[(i + 1) % n], lt[i]))

def fillet_poly(pts, radii, seg=6):
    out = []; n = len(pts)
    for i in range(n):
        P = Vector(pts[i]); A = Vector(pts[i - 1]); B = Vector(pts[(i + 1) % n])
        r = radii[i] if isinstance(radii, (list, tuple)) else radii
        if r <= 0: out.append((P.x, P.y)); continue
        u1 = (A - P).normalized(); u2 = (B - P).normalized()
        ang = math.acos(max(-1.0, min(1.0, u1.dot(u2))))
        t = r / math.tan(ang / 2)
        C = P + (u1 + u2).normalized() * (r / math.sin(ang / 2))
        p1 = P + u1 * t; p2 = P + u2 * t
        a1 = math.atan2(p1.y - C.y, p1.x - C.x); a2 = math.atan2(p2.y - C.y, p2.x - C.x)
        d = a2 - a1
        while d > math.pi: d -= TAU
        while d < -math.pi: d += TAU
        for k in range(seg + 1):
            a = a1 + d * k / seg; out.append((C.x + r * math.cos(a), C.y + r * math.sin(a)))
    return out

def rrect(x0, x1, y0, y1, r, seg=6):
    return fillet_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r, seg)

def circle(cx, cy, r, N=32, a0=0.0):
    return [(cx + r * math.cos(a0 + TAU * i / N), cy + r * math.sin(a0 + TAU * i / N)) for i in range(N)]

def revolve(bm, M, prof, N=32, cap0=True, cap1=True, knurl=None):
    """prof: list of (u, r). M(u, a, b) maps axial u and cross-section (a, b) to world."""
    rings = []
    for i, (u, r) in enumerate(prof):
        amp = knurl[i] if knurl else 0.0
        ring = []
        for j in range(N):
            th = TAU * j / N
            rr = r + (amp if j % 2 == 0 else -amp)
            ring.append(bm.verts.new(M(u, rr * math.cos(th), rr * math.sin(th))))
        rings.append(ring)
    for a, b in zip(rings[:-1], rings[1:]):
        for j in range(N):
            bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))
    for cap, ring, (u, r) in ((cap0, rings[0], prof[0]), (cap1, rings[-1], prof[-1])):
        if cap:
            c = bm.verts.new(M(u, 0.0, 0.0))
            for j in range(N):
                bm.faces.new((ring[j], ring[(j + 1) % N], c))

def revolve_loop(bm, M, loop, N=32):
    rings = []
    for (u, r) in loop:
        rings.append([bm.verts.new(M(u, r * math.cos(TAU * j / N), r * math.sin(TAU * j / N))) for j in range(N)])
    n = len(rings)
    for i in range(n):
        a = rings[i]; b = rings[(i + 1) % n]
        for j in range(N):
            bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))

def ellipsoid(bm, cx, cy, cz, rx, ry, rz, N=20, V=10):
    prof = [(-math.cos(math.pi * k / V), math.sin(math.pi * k / V)) for k in range(1, V)]
    revolve(bm, lambda u, a, b: (cx + u * rx, cy + a * ry, cz + b * rz), prof, N)
    # caps of revolve sit at u of first/last ring; pull them to the poles
    # (revolve put fan centres at the first/last ring u; move them)
    # find the two most recent centre verts: they are the last two verts created
    bm.verts.ensure_lookup_table()
    c0 = bm.verts[-(N * 0) - 2]; c1 = bm.verts[-1]
    c0.co = Vector((cx - rx, cy, cz)); c1.co = Vector((cx + rx, cy, cz))

AX = lambda u, a, b: (u, a, b)                 # axis along +X
def AXIS_Y(ox, oy, oz): return lambda u, a, b: (ox + a, oy + u, oz + b)
def AXIS_Z(ox, oy, oz): return lambda u, a, b: (ox + a, oy + b, oz + u)
def AXIS_X(ox, oy, oz): return lambda u, a, b: (ox + u, oy + a, oz + b)

# ------------------------------------------------------------------ engraved text (font mesh, cached)
FONT = None
_GLY = {}
def glyphs(s):
    global FONT
    if s in _GLY: return _GLY[s]
    if FONT is None: FONT = bpy.data.fonts.load("<builtin>")
    cu = bpy.data.curves.new("txt", "FONT"); cu.body = s; cu.font = FONT
    cu.size = 1.0; cu.extrude = 0.5; cu.resolution_u = 3
    ob = bpy.data.objects.new("txt", cu); bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.verts.index_update()
    verts = [v.co.copy() for v in bm.verts]
    faces = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    bpy.data.objects.remove(ob, do_unlink=True); bpy.data.curves.remove(cu); bpy.data.meshes.remove(me)
    xs = [v.x for v in verts]; ys = [v.y for v in verts]; zs = [v.z for v in verts]
    g = (verts, faces, (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))
    _GLY[s] = g
    return g

def text(bm, M, s, h, u, v, w0, w1, ha='c'):
    verts, faces, (x0, x1, y0, y1, z0, z1) = glyphs(s)
    g0 = glyphs("0")[2]
    k = h / (g0[3] - g0[2])
    ox = {'c': -(x0 + x1) / 2, 'l': -x0, 'r': -x1}[ha]
    oy = -(g0[2] + g0[3]) / 2
    vs = [bm.verts.new(M(u + (p.x + ox) * k, v + (p.y + oy) * k, w0 + (p.z - z0) / (z1 - z0) * (w1 - w0))) for p in verts]
    for f in faces:
        try: bm.faces.new([vs[i] for i in f])
        except ValueError: pass
    return (x1 - x0) * k

# ------------------------------------------------------------------ object plumbing
def bm_to_obj(bm, name, mat):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    if mat: me.materials.append(mat)
    return o

def boolean(o, cutters, op='DIFFERENCE'):
    for c in cutters:
        m = o.modifiers.new("b", "BOOLEAN"); m.operation = op; m.object = c
        try: m.solver = 'EXACT'
        except Exception: pass
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear(); old = o.data; o.data = me
    if old.users == 0: bpy.data.meshes.remove(old)
    for c in cutters:
        cme = c.data; bpy.data.objects.remove(c, do_unlink=True)
        if cme.users == 0: bpy.data.meshes.remove(cme)
    return o

def cutter(fn, *a):
    bm = bmesh.new(); fn(bm, *a); return bm_to_obj(bm, "cut", None)

class Parts:
    def __init__(s): s.objs = []
    def add(s, bm, name, mat):
        if len(bm.verts) == 0: bm.free(); return None
        o = bm_to_obj(bm, name, mat); s.objs.append(o); return o
    def obj(s, o): s.objs.append(o); return o
    def join(s, name):
        bpy.ops.object.select_all(action='DESELECT')
        for o in s.objs: o.select_set(True)
        bpy.context.view_layer.objects.active = s.objs[0]
        if len(s.objs) > 1: bpy.ops.object.join()
        o = bpy.context.view_layer.objects.active; o.name = name; o.data.name = name
        return o

def finalize(o, rotX=0.0):
    Mx = Matrix.Scale(0.001, 4)
    if rotX: Mx = Matrix.Rotation(math.radians(rotX), 4, 'X') @ Mx
    o.data.transform(Mx)
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data); bm.free()
    for p in o.data.polygons: p.use_smooth = True
    try: o.data.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    o.location = (0, 0, 0); o.rotation_euler = (0, 0, 0); o.scale = (1, 1, 1)
    return o

def nonmanifold_edges(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    n = sum(1 for e in bm.edges if not e.is_manifold); bm.free(); return n

def size_of(o):
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return [max(v[i] for v in bb) - min(v[i] for v in bb) for i in range(3)]

def render(o, path, elev=30, azim=-35, lens=85, focus=None, maxdim=0.22, res=(640, 480), samples=48):
    """Thumbnail only: object temporarily scaled down when > 0.35 m; optional focus=(f0, f1) on x-range."""
    sc = bpy.context.scene; cam = sc.camera
    saved = o.matrix_world.copy()
    bpy.context.view_layer.update()
    big = max(size_of(o))
    s = maxdim / big if big > 0.25 else 1.0
    o.scale = (s, s, s)
    bpy.context.view_layer.update()
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    o.location.z -= min(v.z for v in bb)
    bpy.context.view_layer.update()
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    lo = Vector([min(v[i] for v in bb) for i in range(3)]); hi = Vector([max(v[i] for v in bb) for i in range(3)])
    if focus:
        x0 = lo.x + focus[0] * (hi.x - lo.x); x1 = lo.x + focus[1] * (hi.x - lo.x)
        lo.x, hi.x = x0, x1
    ctr = (lo + hi) / 2; rad = (hi - lo).length / 2
    o.location.x -= ctr.x; o.location.y -= ctr.y; ctr.x = 0; ctr.y = 0
    bpy.context.view_layer.update()
    cam.data.lens = lens
    fov = 2 * math.atan(cam.data.sensor_width / (2 * lens)) * (res[1] / res[0])
    dist = rad / math.sin(fov / 2) * 1.05
    e, a = math.radians(elev), math.radians(azim)
    cam.location = ctr + Vector((math.cos(e) * math.sin(-a), -math.cos(e) * math.cos(a), math.sin(e))) * dist
    cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.clip_start = dist * 0.01; cam.data.clip_end = dist * 20
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    sc.cycles.samples = samples
    st = sc.render.image_settings; st.file_format = 'JPEG'; st.quality = 88; st.color_mode = 'RGB'
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    st.file_format = 'PNG'
    o.matrix_world = saved
    bpy.context.view_layer.update()

# ------------------------------------------------------------------ sources
SRC = {
    "rule": [{"label": "Mitutoyo 182 wide rigid rules datasheet (widths, 3/64\" thickness)", "url": "https://res.cloudinary.com/iwh/image/upload/q_auto,g_center/assets/1/26/Mitutoyo182_Wide_Rigid_Rules-Datasheet.pdf"},
             {"label": "Farnell — Mitutoyo steel rules datasheet (182-111/131/151/171 metric wide rigid)", "url": "https://www.farnell.com/datasheets/2000093.pdf"},
             {"label": "Hoffmann/BMI 461630 stainless rule — 1 mm upper edge, 1/2 mm lower edge", "url": "https://www.hoffmann-group.com/US/en/hus/p/461630-600"}],
    "caliper": [{"label": "Mitutoyo 530 series vernier calipers — dimension table (L, a, b, c, d)", "url": "https://cdn.shopify.com/s/files/1/0808/8462/9830/files/MITUTOYO_530_series.pdf"},
                {"label": "Mitutoyo 530-312 datasheet (0-150 mm, 0.02 mm)", "url": "https://www.tester.co.uk/files/get/download/id/10253/mitutoyo-series-530-vernier-caliper-530-312-datasheet.pdf"},
                {"label": "Accu — How to read vernier calipers (0.02 mm: 50 divisions over 49 mm)", "url": "https://accu-components.com/p/445-how-to-read-vernier-calipers"}],
    "micrometer": [{"label": "Mitutoyo catalogue section B — 103-137 dimensions (L 30.3, a 2.8, b 9, c 28)", "url": "https://www.mitutoyo.com/webfoo/wp-content/uploads/B_section.pdf"},
                   {"label": "Mitutoyo 103-137 datasheet (spindle ø6.35, scale ø18, 175 g)", "url": "https://static.raptorsupplies.com/catalog/product/datasheet/mitutoyo-103-137.pdf"},
                   {"label": "McMaster-Carr — 103-137 listing (1\" throat, 1/4\" spindle & anvil)", "url": "https://www.mcmaster.com/mitutoyo-103-137-micrometers"}],
    "combo": [{"label": "McMaster-Carr 2107A23 — 12\" combination square (blade 1\" x 3/32\", head 3 5/8\")", "url": "https://www.mcmaster.com/product/2107A23/"},
              {"label": "RS 0218493 — 300 mm combination square (cast-iron head, vial, scriber, reversible lock bolt)", "url": "https://uk.rs-online.com/web/p/combination-squares/0218493"}],
    "try": [{"label": "RS 3006449 — 150 mm DIN 875 try square (blade 150x20x5, stock 100, 20 mm)", "url": "https://de.rs-online.com/web/p/anschlagwinkel/3006449"},
            {"label": "RS 3048437 — 150 x 100 mm engineer's try square, DIN 875/2", "url": "https://uk.rs-online.com/web/p/engineers-squares/3048437"}],
    "tape": [{"label": "Draper/Yesss datasheet — 7.5 m x 25 mm tape, metric graduations", "url": "https://cdn.yesss.co.uk/documents/489113_03_75882_Datasheet_10b7bce5cbc30133be2f58cee7c24ac8.pdf"},
             {"label": "Klein Tools — 7.5 m tape measure, case 8.7 x 8.7 cm", "url": "https://www.kleintools.com/catalog/tape-measures/tape-measure-75-meter-magnetic-double-hook"},
             {"label": "Extol 3147 — 7.5 m x 25 mm tape, packed 9 x 9 x 5 cm", "url": "https://extoltools.com/product/3147-retractable-tape-measure-7-5-m-tape-width-25-mm/"}],
    "level": [{"label": "Klein Tools 93524 datasheet — 24 in box beam level, 61 x 6.4 x 3 cm, 3 vials", "url": "https://data.kleintools.com/sites/all/product_assets/documents/brochures/klein/kleintools_datasheet_93524.pdf"}],
    "feeler": [{"label": "Global Industrial — 20-blade metric feeler set 0.05-1.00 mm, 1/2\" blades", "url": "https://www.globalindustrial.com/p/20-piece-metric-steel-feeler-gage-poc-kitassortment-12-inch-x-5-inch-blades"},
               {"label": "RS 0642057 — Vogel 411007 feeler gauge 0.05-1 mm, 20 blades, 100 mm, DIN 2275", "url": "https://uk.rs-online.com/web/p/feeler-gauges/0642057"}],
}

INK_W0, INK_W1 = -0.03, 0.02   # inlay depth below / proud of the face (mm)

# ------------------------------------------------------------------ 1. stainless rules
RULES = {150: 19, 300: 25, 450: 30, 600: 30}
RULE_T = 1.19   # 3/64 in

def build_rule(L):
    W = RULES[L]; T = RULE_T
    P = Parts()
    st = bmesh.new(); box(st, 0, L, 0, W, 0, T)
    P.add(st, "rule", mat_stainless())
    ink = bmesh.new(); Mt = flat(oz=T)
    for k in range(1, L):                       # upper edge: 1 mm
        ln = 6.0 if k % 10 == 0 else (4.5 if k % 5 == 0 else 3.0)
        hexa(ink, Mt, k - 0.075, k + 0.075, W - ln, W - 0.04, INK_W0, INK_W1)
    for k in range(1, 2 * L):                   # lower edge: 0.5 mm
        mm = k / 2
        ln = 5.0 if k % 20 == 0 else (3.8 if k % 10 == 0 else (2.8 if k % 2 == 0 else 1.8))
        hexa(ink, Mt, mm - 0.06, mm + 0.06, 0.04, ln, INK_W0, INK_W1)
    h = 3.0 if W < 25 else 3.6
    yc = W - 6.0 - 1.2 - h / 2
    for k in range(10, L, 10):
        text(ink, Mt, str(k), h, k, yc, INK_W0, INK_W1)
    text(ink, Mt, "mm", h * 0.6, 1.2, yc - h * 0.2, INK_W0, INK_W1, ha='l')
    text(ink, Mt, "1/2", h * 0.6, 1.2, 5.0 + 0.8 + h * 0.3, INK_W0, INK_W1, ha='l')
    P.add(ink, "ink", mat_ink())
    o = P.join(f"Rule_{L}")
    return finalize(o), dict(W=W, T=T)

# ------------------------------------------------------------------ 2. vernier calipers
CAL = {150: dict(Lt=229, a=40, b=21, c=17, d=16, mass=143, R=23.46),
       200: dict(Lt=288, a=50, b=24.5, c=20.5, d=16, mass=180, R=47.82)}

def build_caliper(rng):
    p = CAL[rng]; a, b, d, R = p['a'], p['b'], p['d'], p['R']
    xb = p['Lt'] - 12.0; tb = 3.5; ts = tb + 1.4
    P = Parts()
    # fixed jaw + beam (one outline), depth-rod groove cut in the back face
    fixed = [(-1.5, -a), (0, -a + 1.5), (0, 0), (xb, 0), (xb, d), (3, d), (4, d + b * 0.667), (3, d + b * 0.93),
             (0.8, d + b), (0, d + b - 1), (0, d + b - 6), (-3, d + b - 11), (-12, d + 2), (-12, -4), (-5, -a + 4)]
    bm = bmesh.new(); prism(bm, fixed, 0, tb)
    beam = bm_to_obj(bm, "beam", mat_stainless())
    boolean(beam, [cutter(box, 0.5, xb + 1, 6.8, 10.2, -1, 1.0)])
    P.obj(beam)
    # moving jaws
    st = bmesh.new()
    lower = [(R + 1.5, -a), (R + 5, -a + 4), (R + 14, -3), (R + 14, -0.3), (R, -0.3), (R, -a + 1.5)]
    prism(st, lower, 0, tb)
    upper = [(R - 3, d + 0.3), (R + 14, d + 0.3), (R + 14, d + 2.5), (R + 3, d + b - 11), (R, d + b - 6), (R, d + b - 1),
             (R - 0.8, d + b), (R - 3, d + b * 0.93), (R - 4, d + b * 0.667)]
    prism(st, upper, 0, tb)
    # thumb grip under the slider, with ribs
    prism(st, fillet_poly([(R + 16, -2.5), (R + 32, -2.5), (R + 30, -8), (R + 18, -8)], [0, 0, 2, 2], 4), -1.5, ts)
    for i in range(5):
        x = R + 19.5 + i * 2.2
        box(st, x - 0.4, x + 0.4, -7.6, -2.5, ts - 0.1, ts + 0.45)
    # depth rod (moves with the slider, protrudes R past the beam end)
    box(st, R + 3, xb + R, 7.0, 10.0, 0.08, 0.92)
    P.add(st, "jaws", mat_stainless())
    # slider housing: box minus beam channel minus scale window
    bm = bmesh.new(); box(bm, R + 0.6, R + 70, -3, d + 3, -1.5, ts)
    sl = bm_to_obj(bm, "slider", mat_stainless())
    boolean(sl, [cutter(box, R - 1, R + 71, -0.25, d + 0.25, -0.25, tb + 0.2),
                 cutter(box, R - 1, R + 71, 6.0, d - 0.8, tb + 0.1, ts + 1)])
    P.obj(sl)
    # lock screw (knurled head, axis +Y on the top edge)
    ks = bmesh.new()
    revolve(ks, AXIS_Y(R + 52, d + 3, tb / 2), [(-0.5, 1.6), (1.2, 1.6), (1.2, 3.3), (5.5, 3.3), (6.0, 2.8)], 40,
            knurl=[0, 0, 0.18, 0.18, 0])
    P.add(ks, "lockscrew", mat_stainless())
    # graduations
    ink = bmesh.new()
    Mb = flat(oz=tb)
    for k in range(0, rng + 51):
        ln = 5.0 if k % 10 == 0 else (3.5 if k % 5 == 0 else 2.5)
        hexa(ink, Mb, k - 0.06, k + 0.06, 6.0, 6.0 + ln, INK_W0, INK_W1)
        if k % 10 == 0:
            text(ink, Mb, str(k // 10), 2.5, k, 6.0 + 5.0 + 0.7 + 1.25, INK_W0, INK_W1)
    text(ink, Mb, "mm", 2.0, xb - 6, 6.0 + 5.0 + 0.7 + 1.25, INK_W0, INK_W1)
    Mv = flat(oz=ts)
    for i in range(51):
        x = R + 0.98 * i
        ln = 3.0 if i % 5 == 0 else 2.0
        hexa(ink, Mv, x - 0.06, x + 0.06, 6.0 - ln, 5.96, INK_W0, INK_W1)
        if i % 5 == 0:
            text(ink, Mv, str(i // 5), 2.0, x, 6.0 - 3.0 - 0.6 - 1.0, INK_W0, INK_W1)
    text(ink, Mv, "0.02mm", 2.0, R + 61, 1.4, INK_W0, INK_W1)
    P.add(ink, "ink", mat_ink())
    o = P.join(f"Caliper_{rng}")
    return finalize(o), dict(xb=xb, tb=tb)

# ------------------------------------------------------------------ 3. outside micrometer 0-25 mm
def build_micrometer(R=7.38):
    P = Parts()
    rs = 6.35 / 2
    XZ = lambda a, b, e: (a, e, b)               # profile in (x, z), extruded along y
    # C-frame (inner opening 30.3 = 2.8 anvil + 25 travel + 2.5; throat depth 28 from axis; thickness 9)
    outer = [(-11.8, 6), (-2.8, 6), (-2.8, -28), (27.5, -28), (27.5, 7.5), (39.5, 7.5), (39.5, -37), (-11.8, -37)]
    rad = [2.5, 1.5, 6, 6, 1.5, 2.5, 15, 15]
    fr = bmesh.new(); prism(fr, fillet_poly(outer, rad, 8), -4.5, 4.5, XZ)
    revolve(fr, AXIS_X(0, 0, 0), [(26.3, 4.2), (27.6, 4.2)], 32)              # spindle bush in the throat
    revolve(fr, AXIS_X(0, 0, 0), [(39.3, 6.0), (43.5, 6.0)], 40)              # barrel
    revolve(fr, AXIS_Z(33.5, 0, 0), [(7.0, 3.0), (10.2, 3.0)], 24)            # clamp collar
    prism(fr, fillet_poly([(32.4, 0), (34.6, 0), (34.6, -10), (32.4, -10)], [0, 0, 1.0, 1.0], 4), 8.6, 9.8)  # clamp lever
    P.add(fr, "frame", mat_enamel())
    stl = bmesh.new()
    revolve(stl, AXIS_X(0, 0, 0), [(-8.0, rs), (-1.0, rs)], 32)              # anvil body
    revolve(stl, AXIS_X(0, 0, 0), [(R + 1.0, rs), (47.0, rs)], 32)           # spindle body
    P.add(stl, "spindle", mat_stainless())
    cb = bmesh.new()
    revolve(cb, AXIS_X(0, 0, 0), [(-1.0, rs), (0.0, rs)], 32)                # carbide faces
    revolve(cb, AXIS_X(0, 0, 0), [(R, rs), (R + 1.0, rs)], 32)
    P.add(cb, "carbide", mat_carbide())
    # sleeve + thimble + ratchet
    xs0 = 45.0; xt = xs0 + R
    ch = bmesh.new()
    revolve(ch, AXIS_X(0, 0, 0), [(43.3, 7.0), (xs0 + 26.5, 7.0)], 64)
    revolve(ch, AXIS_X(0, 0, 0), [(xt, 7.35), (xt + 3.5, 9.0), (xt + 30, 9.0), (xt + 30, 9.0), (xt + 44, 9.0), (xt + 44.6, 8.4)], 100,
            knurl=[0, 0, 0, 0.12, 0.12, 0])
    revolve(ch, AXIS_X(0, 0, 0), [(xt + 44.4, 5.0), (xt + 46, 6.3), (xt + 59, 6.3), (xt + 60, 5.2)], 48, knurl=[0, 0.25, 0.25, 0])
    P.add(ch, "barrel", mat_chrome())
    ink = bmesh.new()
    def Mcyl(r, x0=0.0, rref=None):
        rr0 = rref or r
        return lambda u, v, w: (x0 + u, -(r + w) * math.cos(v / rr0), (r + w) * math.sin(v / rr0))
    Ms = Mcyl(7.0, xs0)
    hexa(ink, Ms, -0.8, 26.3, -0.07, 0.07, INK_W0, INK_W1)                 # datum line
    for k in range(26):                                                    # 1 mm above datum
        ln = 3.0 if k % 5 == 0 else 2.2
        hexa(ink, Ms, k - 0.07, k + 0.07, 0.0, ln, INK_W0, INK_W1)
        if k % 5 == 0: text(ink, Ms, str(k), 2.0, k, 3.0 + 0.6 + 1.0, INK_W0, INK_W1)
    for k in range(25):                                                    # 0.5 mm below datum
        hexa(ink, Ms, k + 0.43, k + 0.57, -2.2, 0.0, INK_W0, INK_W1)
    # thimble: 50 divisions (0.5 mm pitch / 50 = 0.01 mm); line n0 on the datum
    n0 = int(round(R * 100)) % 50
    def Mth(ang0):
        def f(u, v, w):
            x = xt + u
            r = 7.35 + (u / 3.5) * 1.65 if u < 3.5 else 9.0
            ang = ang0 + v / 9.0
            return (x, -(r + w) * math.cos(ang), (r + w) * math.sin(ang))
        return f
    for n in range(50):
        ang = (n - n0) * TAU / 50
        M = Mth(ang)
        ln = 2.6 if n % 5 == 0 else 1.6
        hexa(ink, M, 0.05, 3.5, -0.06, 0.06, INK_W0, INK_W1)
        hexa(ink, M, 3.5, 3.5 + ln, -0.06, 0.06, INK_W0, INK_W1)
        if n % 5 == 0: text(ink, M, str(n), 1.7, 3.5 + 2.6 + 1.6, 0.0, INK_W0, INK_W1 + 0.02)
    P.add(ink, "ink", mat_ink())
    wp = bmesh.new()
    Mf = lambda u, v, w: (u, -4.5 - w, v)
    text(wp, Mf, "0-25mm", 2.6, 6.0, -32.4, INK_W0, INK_W1)
    text(wp, Mf, "0.01mm", 2.6, 22.0, -32.4, INK_W0, INK_W1)
    P.add(wp, "print", mat_white())
    o = P.join("Micrometer_0_25")
    return finalize(o), dict(R=R, n0=n0)

# ------------------------------------------------------------------ 4. combination square 300 mm
def build_combo():
    P = Parts()
    BL, BW, BT = 300.0, 25.4, 2.38      # 12 in x 1 in x 3/32 in (metric-graduated 300 mm blade)
    x0 = -200.0
    bm = bmesh.new(); box(bm, x0, x0 + BL, 0, BW, -BT / 2, BT / 2)
    blade = bm_to_obj(bm, "blade", mat_chrome())
    boolean(blade, [cutter(box, x0 - 1, x0 + BL + 1, BW / 2 - 1.6, BW / 2 + 1.6, -BT / 2 - 1, -BT / 2 + 0.8)])
    P.obj(blade)
    ink = bmesh.new(); Mt = flat(oz=BT / 2)
    for k in range(1, 300):
        ln = 6.0 if k % 10 == 0 else (4.5 if k % 5 == 0 else 3.0)
        hexa(ink, Mt, x0 + k - 0.075, x0 + k + 0.075, BW - ln, BW - 0.04, INK_W0, INK_W1)
        if k % 10 == 0: text(ink, Mt, str(k), 3.2, x0 + k, BW - 6 - 1.0 - 1.6, INK_W0, INK_W1)
    for k in range(1, 600):
        mm = k / 2
        ln = 5.0 if k % 20 == 0 else (3.8 if k % 10 == 0 else (2.8 if k % 2 == 0 else 1.8))
        hexa(ink, Mt, x0 + mm - 0.06, x0 + mm + 0.06, 0.04, ln, INK_W0, INK_W1)
    P.add(ink, "ink", mat_ink())
    # head: 92 mm (3 5/8 in) long, 90 deg face at x=0, 45 deg face at the far end
    HT = 22.0
    bm = bmesh.new(); prism(bm, fillet_poly([(0, -35), (57, -35), (92, 0), (92, 22), (0, 22)], [2, 3, 2, 1.5, 1.5], 4), -HT / 2, HT / 2)
    head = bm_to_obj(bm, "head", mat_wrinkle())
    def slot(b): box(b, -1, 93, -0.3, 30, -BT / 2 - 0.12, BT / 2 + 0.12)
    def window(b): prism(b, rrect(24, 58, -19, -9, 4.99, 8), -HT, HT)
    def scr(b): revolve(b, AXIS_Y(12, 0, 0), [(-36, 2.6), (-8, 2.6)], 24)
    boolean(head, [cutter(slot), cutter(window), cutter(scr)])
    P.obj(head)
    # vial (axis parallel to the blade) seen through the window
    gl = bmesh.new(); revolve(gl, AXIS_X(0, -14, 0), [(21, 4.5), (61, 4.5)], 32); P.add(gl, "vial", mat_glass())
    lq = bmesh.new(); revolve(lq, AXIS_X(0, -14, 0), [(21.5, 4.1), (60.5, 4.1)], 32); P.add(lq, "liquid", mat_liquid())
    bb = bmesh.new(); ellipsoid(bb, 41, -14 + 4.1 - 1.3, 0, 5.0, 1.2, 2.6); P.add(bb, "bubble", mat_bubble())
    rg = bmesh.new()
    for xc in (41 - 3.6, 41 + 3.6):
        revolve_loop(rg, AXIS_X(0, -14, 0), [(xc - 0.2, 4.5), (xc + 0.2, 4.5), (xc + 0.2, 4.62), (xc - 0.2, 4.62)], 32)
    P.add(rg, "vialrings", mat_ink())
    # scriber (knurled cap just proud of the head bottom) and lock bolt nut on the grooved side
    sc = bmesh.new()
    revolve(sc, AXIS_Y(12, 0, 0), [(-34, 2.3), (-9, 2.3)], 20)
    revolve(sc, AXIS_Y(12, 0, 0), [(-36.6, 3.2), (-36.2, 3.6), (-34.2, 3.6), (-33.8, 2.6)], 30, knurl=[0, 0.15, 0.15, 0])
    revolve(sc, AXIS_Z(46, 12.7, 0), [(-HT / 2 - 0.8, 7.2), (-HT / 2 + 0.2, 7.2)], 40)
    revolve(sc, AXIS_Z(46, 12.7, 0), [(-HT / 2 - 7.5, 7.0), (-HT / 2 - 7.0, 7.7), (-HT / 2 - 1.3, 7.7), (-HT / 2 - 0.8, 7.0)], 48,
            knurl=[0, 0.2, 0.2, 0])
    P.add(sc, "hardware", mat_blackox())
    o = P.join("CombinationSquare_300")
    return finalize(o, rotX=90), dict(BL=BL, BW=BW, BT=BT)

# ------------------------------------------------------------------ 5. try square 150 x 100
def build_try():
    P = Parts()
    bm = bmesh.new(); prism(bm, fillet_poly([(0, 0), (100, 0), (100, 20), (0, 20)], [1, 1, 1, 0], 3), -10, 10)
    stock = bm_to_obj(bm, "stock", mat_blackox())
    boolean(stock, [cutter(box, -1, 20.02, 2, 21, -2.55, 2.55),
                    cutter(lambda b: revolve(b, AXIS_Z(20, 20, 0), [(-11, 1.6), (11, 1.6)], 20))])
    P.obj(stock)
    bl = bmesh.new(); box(bl, 0, 20, 2, 150, -2.5, 2.5); P.add(bl, "blade", mat_toolsteel())
    rv = bmesh.new()
    for x in (6.0, 14.0):
        revolve(rv, AXIS_Z(x, 10, 0), [(-10.6, 2.0), (-10.3, 2.4), (10.3, 2.4), (10.6, 2.0)], 20)
    P.add(rv, "rivets", mat_toolsteel())
    o = P.join("TrySquare_150")
    return finalize(o, rotX=90), {}

# ------------------------------------------------------------------ 6. tape measure 7.5 m x 25 mm, 300 mm drawn out
def build_tape():
    P = Parts()
    CW, CH, CD = 87.0, 87.0, 44.0        # case body; TPR side pads bring width to 47
    zb = 10.0                            # blade underside at the centre line
    RAD = 30.0; BTH = 0.15; HW = 12.5
    ztop = lambda y: zb + BTH + (RAD - math.sqrt(RAD * RAD - y * y))
    bm = bmesh.new(); prism(bm, fillet_poly([(0, 0), (CW, 0), (CW, CH), (0, CH)], [6, 10, 22, 16], 8), -CD / 2, CD / 2,
                            lambda a, b, e: (a, e, b))
    case = bm_to_obj(bm, "case", mat_case())
    boolean(case, [cutter(box, -1, 9, -14, 14, zb - 3, zb + 4.5)])
    P.obj(case)
    rb = bmesh.new()
    for s in (-1, 1):
        prism(rb, fillet_poly([(5, 5), (CW - 5, 5), (CW - 5, CH - 5), (5, CH - 5)], [4, 7, 18, 12], 8),
              s * (CD / 2 - 0.5), s * (CD / 2 + 1.5), lambda a, b, e: (a, e, b))
    prism(rb, fillet_poly([(-2.0, 17), (1, 17), (1, 30), (-2.0, 30)], [0.8, 0, 0, 0.8], 3), -21, 21, lambda a, b, e: (a, e, b))   # bumper
    P.add(rb, "rubber", mat_rubber())
    hw = bmesh.new()
    prism(hw, fillet_poly([(-3.5, 34), (1, 34), (1, 52), (-3.5, 52)], [1.5, 0, 0, 1.5], 4), -7, 7, lambda a, b, e: (a, e, b))  # lock
    revolve(hw, AXIS_Y(43.5, 0, 43.5), [(-CD / 2 - 2.5, 6.0), (-CD / 2 - 1.0, 6.0)], 32)                                    # screw boss cap
    P.add(hw, "lock", mat_rubber())
    clip = bmesh.new()
    prism(clip, fillet_poly([(32, 16), (54, 16), (54, 76), (32, 76)], [3, 3, 0, 0], 4), CD / 2 + 2.5, CD / 2 + 4.0, lambda a, b, e: (a, e, b))
    box(clip, 32, 54, CD / 2 - 1, CD / 2 + 4.0, 74.5, 76)
    P.add(clip, "clip", mat_steelclip())
    # blade: curved cross-section (R30), 300 mm from case mouth to hook face, runs 6 mm into the case
    N = 24
    top = [(-HW + 2 * HW * i / N, ztop(-HW + 2 * HW * i / N)) for i in range(N + 1)]
    sec = [(y, z - BTH) for (y, z) in top] + [(y, z) for (y, z) in reversed(top)]
    bl = bmesh.new(); prism(bl, sec, -300.0, 6.0, lambda a, b, e: (e, a, b))
    P.add(bl, "blade", mat_tape())
    ink = bmesh.new(); red = bmesh.new()
    Mc = lambda u, v, w: (u, v, ztop(v) + w)
    for dmm in range(21, 300):
        x = -300.0 + dmm
        ln = 7.0 if dmm % 10 == 0 else (5.0 if dmm % 5 == 0 else 3.5)
        hexa(ink, Mc, x - 0.11, x + 0.11, HW - ln, HW - 0.05, INK_W0, INK_W1)
        hexa(ink, Mc, x - 0.11, x + 0.11, -HW + 0.05, -HW + ln, INK_W0, INK_W1)
        if dmm % 10 == 0:
            tgt = red if dmm % 100 == 0 else ink
            text(tgt, Mc, str(dmm // 10), 5.0, x - 0.8, 0.0, INK_W0, INK_W1 + 0.02, ha='r')
    P.add(ink, "ink", mat_ink()); P.add(red, "red", mat_red())
    # end hook: riveted tab (follows the blade curve) + 1.0 mm lip with ears
    hk = bmesh.new()
    tab_top = [(-11 + 22 * i / 16, ztop(-11 + 22 * i / 16) + 0.95) for i in range(17)]
    tsec = [(y, z - 0.9) for (y, z) in tab_top] + list(reversed(tab_top))
    prism(hk, tsec, -300.0, -279.0, lambda a, b, e: (e, a, b))
    prism(hk, fillet_poly([(-14.5, zb - 9.5), (14.5, zb - 9.5), (14.5, ztop(12.5) + 0.95), (-14.5, ztop(12.5) + 0.95)], [3, 3, 0, 0], 4),
          -300.0, -299.0, lambda a, b, e: (e, a, b))
    for yy in (-6.0, 6.0):
        revolve(hk, AXIS_Z(-287.0, yy, ztop(yy) + 0.9), [(0.0, 1.6), (0.35, 1.5), (0.55, 1.0)], 20)
    P.add(hk, "hook", mat_steelclip())
    o = P.join("Tape_7_5m")
    return finalize(o), dict(case=(CW, CH, CD + 3))

# ------------------------------------------------------------------ 7. 24 in box level
def build_level():
    P = Parts()
    L, H, Wd = 610.0, 64.0, 30.0; cap = 8.5; wall = 1.8
    bm = bmesh.new(); prism(bm, rrect(-Wd / 2, Wd / 2, 0, H, 1.2, 3), cap - 0.5, L - cap + 0.5, lambda a, b, e: (e, a, b))
    body = bm_to_obj(bm, "body", mat_alu())
    cx = L / 2; zc = 33.0
    cuts = [cutter(box, cap - 1, L - cap + 1, -Wd / 2 + wall, Wd / 2 - wall, 2.2, H - 2.2),
            cutter(lambda b: prism(b, rrect(cx - 30, cx + 30, zc - 11, zc + 11, 10.99, 10), -20, 20, lambda a, c, e: (a, e, c))),
            cutter(lambda b: prism(b, rrect(cx - 22, cx + 22, -5.5, 5.5, 5.49, 8), H - 5, H + 5)),
            cutter(lambda b: revolve(b, AXIS_Y(52.0, 0, zc), [(-20, 16), (20, 16)], 48)),
            cutter(lambda b: revolve(b, AXIS_Y(L - 52.0, 0, zc), [(-20, 16), (20, 16)], 48))]
    boolean(body, cuts)
    P.obj(body)
    rb = bmesh.new()
    for x0, x1 in ((0, cap), (L - cap, L)):
        prism(rb, rrect(-Wd / 2, Wd / 2, 0, H, 3.0, 4), x0, x1, lambda a, b, e: (e, a, b))
    P.add(rb, "endcaps", mat_rubber())
    mounts = bmesh.new(); gl = bmesh.new(); lq = bmesh.new(); bub = bmesh.new(); rg = bmesh.new()
    iw = Wd / 2 - wall
    # level vial (axis X) at the centre
    for xm in (cx - 34, cx + 26): box(mounts, xm, xm + 8, -iw, iw, 2.2, H - 2.2)
    revolve(gl, AXIS_X(0, 0, zc), [(cx - 28, 6.5), (cx + 28, 6.5)], 40)
    revolve(lq, AXIS_X(0, 0, zc), [(cx - 27.5, 6.0), (cx + 27.5, 6.0)], 40)
    ellipsoid(bub, cx, 0, zc + 6.0 - 1.6, 4.6, 2.8, 1.5)
    for xc in (cx - 4.6, cx + 4.6):
        revolve_loop(rg, AXIS_X(0, 0, zc), [(xc - 0.25, 6.5), (xc + 0.25, 6.5), (xc + 0.25, 6.65), (xc - 0.25, 6.65)], 40)
    # two plumb vials (axis Z) near the ends; bubble rests at the top end with the level lying flat
    for xv in (52.0, L - 52.0):
        box(mounts, xv - 10, xv + 10, -iw, iw, 2.2, 11.0)
        box(mounts, xv - 10, xv + 10, -iw, iw, 55.0, H - 2.2)
        revolve(gl, AXIS_Z(xv, 0, 0), [(11.0, 6.5), (55.0, 6.5)], 40)
        revolve(lq, AXIS_Z(xv, 0, 0), [(11.5, 6.0), (54.5, 6.0)], 40)
        ellipsoid(bub, xv, 0, 0, 1.0, 1.0, 1.0)
        bub.verts.ensure_lookup_table()
        for v in bub.verts[-(20 * 9 + 2):]:
            v.co = Vector((xv + (v.co.x - xv) * 2.6, v.co.y * 2.6, 54.5 - 4.6 + v.co.z * 4.6))
        for zz in (zc - 4.6, zc + 4.6):
            revolve_loop(rg, AXIS_Z(xv, 0, 0), [(zz - 0.25, 6.5), (zz + 0.25, 6.5), (zz + 0.25, 6.65), (zz - 0.25, 6.65)], 40)
    P.add(mounts, "mounts", mat_case())
    P.add(gl, "vials", mat_glass()); P.add(lq, "liquid", mat_liquid()); P.add(bub, "bubbles", mat_bubble())
    P.add(rg, "vialrings", mat_ink())
    o = P.join("BoxLevel_24in")
    return finalize(o), dict(L=L, H=H, W=Wd)

# ------------------------------------------------------------------ 8. feeler gauge set 0.05-1.00 mm (20 blades)
FEELER = [round(0.05 * i, 2) for i in range(1, 21)]
def build_feeler():
    P = Parts()
    W = 12.7; r = W / 2; Lb = 100.0
    def blade_outline():
        pts = [(r * math.cos(a), r * math.sin(a)) for a in [math.pi / 2 + math.pi * k / 16 for k in range(17)]]
        tip = Lb - 2 * r
        pts += [(tip + r * math.cos(a), r * math.sin(a)) for a in [-math.pi / 2 + math.pi * k / 16 for k in range(17)]]
        return pts
    hole = list(reversed(circle(0, 0, 2.6, 20)))
    base = blade_outline()
    th0 = -15.0; dth = 165.0 / 19
    cov = 0.8
    z = cov
    bl = bmesh.new(); ink = bmesh.new()
    for i, t in enumerate(FEELER):
        ang = math.radians(th0 + i * dth)
        c, s = math.cos(ang), math.sin(ang)
        rot = lambda p: (p[0] * c - p[1] * s, p[0] * s + p[1] * c)
        prism_holes(bl, [rot(p) for p in base], [[rot(p) for p in hole]], z, z + t)
        lab = f"{t:.2f}"
        text(ink, flat(oz=z + t, rot=ang), lab, 3.0, 72.0, -2.2, -min(0.03, t * 0.4), INK_W1)
        z += t
    P.add(bl, "blades", mat_spring()); P.add(ink, "ink", mat_ink())
    stack = z
    # holder: two cover plates at 180 deg + rear spacer, pivot screw + knurled thumb nut
    hz = bmesh.new()
    cpts = [(-x, -y) for (x, y) in
            ([(8.0 * math.cos(a), 8.0 * math.sin(a)) for a in [math.pi / 2 + math.pi * k / 16 for k in range(17)]] +
             [(95.0 + 8.0 * math.cos(a), 8.0 * math.sin(a)) for a in [-math.pi / 2 + math.pi * k / 16 for k in range(17)]])]
    chole = list(reversed(circle(0, 0, 2.6, 20)))
    prism_holes(hz, cpts, [chole], 0.0, cov)
    prism_holes(hz, cpts, [chole], stack, stack + cov)
    box(hz, -96.0, -88.0, -7.2, 7.2, cov - 0.01, stack + 0.01)
    P.add(hz, "covers", mat_zinc())
    sw = bmesh.new()
    revolve(sw, AXIS_Z(0, 0, 0), [(-3.6, 2.5), (stack + cov + 0.2, 2.5)], 24)
    revolve(sw, AXIS_Z(0, 0, 0), [(stack + cov, 5.5), (stack + cov + 1.2, 5.5), (stack + cov + 2.0, 4.6), (stack + cov + 2.3, 3.0)], 32)
    revolve(sw, AXIS_Z(0, 0, 0), [(-4.0, 5.2), (-3.6, 6.0), (-0.4, 6.0), (0.0, 5.2)], 40, knurl=[0, 0.25, 0.25, 0])
    P.add(sw, "pivot", mat_blackox())
    o = P.join("FeelerSet_20")
    return finalize(o), dict(stack=stack)

# ------------------------------------------------------------------ run
def out(slug, o, **kw):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    render(o, os.path.join(ROOT, "thumbs", slug + ".jpg"), **kw)

def want(key): return (not SUBSET) or key in SUBSET

entries = []; errors = []; nm = {}

def common(slug, o, name, family, standard, key, keywords, summary, specs, orbit, src, reference):
    return {"slug": slug, "name": name, "family": family, "standard": standard, "category": "Tools", "key": key,
            "keywords": keywords, "summary": summary, "specs": specs, "tris": G['tri_count'](o),
            "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": orbit, "sources": SRC[src],
            "reference": reference}

JOBS = []
for L in RULES: JOBS.append(("rule-%d" % L, L))
for r in CAL: JOBS.append(("caliper-%d" % r, r))
JOBS += [("micrometer-0-25", None), ("combo-300", None), ("try-150", None), ("tape-7_5m", None), ("level-24in", None), ("feeler-20", None)]

for key, arg in JOBS:
    if not want(key): continue
    try:
        G['clear_scene_objects']()
        if key.startswith("rule"):
            L = arg; o, info = build_rule(L); slug = f"measure-rule-{L}mm"
            out(slug, o, elev=40, azim=-30, lens=85, focus=(0.0, min(1.0, 70.0 / L)))
            entries.append(common(slug, o, f"{L} mm stainless steel rule", "Steel rules", "Rigid rule, EC/EG class-style metric graduation",
                f"{L} × {info['W']} × {info['T']} mm · 1 mm / 0.5 mm",
                f"steel rule ruler {L}mm stainless metric engineer's rule scale {L//10}cm",
                f"Rigid stainless rule, {L} mm long, end-reading. The upper edge carries 1 mm graduations (5 and 10 mm lines longer, numbered every 10 mm), "
                "the lower edge 0.5 mm graduations. Every line is modelled at its exact nominal position as a black-filled engraving.",
                [["Length", f"{L} mm"], ["Width", f"{info['W']} mm"], ["Thickness", "1.19 mm (3/64 in)"],
                 ["Upper edge", "1 mm, numbered every 10 mm"], ["Lower edge", "0.5 mm"], ["Line width", "0.15 mm / 0.12 mm"],
                 ["Material", "Stainless steel, satin"]],
                "0deg 35deg auto", "rule",
                "Width and thickness from the Mitutoyo 182 wide rigid rule table (150×19, 300×25, 450×30, 600×30, 3/64 in); edge graduation layout as Hoffmann/BMI 461630. Line lengths (3/4.5/6 mm) are typical engraving proportions, not tabulated."))
        elif key.startswith("caliper"):
            rng = arg; p = CAL[rng]; o, info = build_caliper(rng); slug = f"measure-vernier-caliper-{rng}mm"
            out(slug, o, elev=50, azim=-15, lens=85, focus=(0.0, 0.45))
            entries.append(common(slug, o, f"0–{rng} mm vernier caliper, 0.02 mm", "Vernier calipers", "ISO 13385-1 type vernier caliper",
                f"L {p['Lt']} mm · jaws {p['a']} / {p['b']} mm · 0.02 mm vernier",
                f"vernier caliper {rng}mm 0.02 slide caliper calliper depth gauge inside outside jaws",
                f"Stainless vernier caliper, 0–{rng} mm. Main scale in 1 mm, vernier of 50 divisions over 49 mm (0.02 mm), outside and inside jaws, "
                f"flat depth rod in a back-face groove, top lock screw and thumb grip. The slider is set to a reading of {p['R']:.2f} mm, so the vernier line "
                f"{int(round((p['R'] % 1) / 0.02))} coincides with a main-scale line and the depth rod stands out by exactly that amount.",
                [["Range", f"0–{rng} mm"], ["Resolution", "0.02 mm (50 div / 49 mm)"], ["Overall length L", f"{p['Lt']} mm"],
                 ["Outside jaw depth a", f"{p['a']} mm"], ["Inside jaw length b", f"{p['b']} mm"], ["Beam width d", f"{p['d']} mm"],
                 ["Beam thickness", "3.5 mm (proportioned)"], ["Mass (ref.)", f"{p['mass']} g"], ["Shown reading", f"{p['R']:.2f} mm"]],
                "0deg 30deg auto", "caliper",
                "L, a, b, d from the Mitutoyo 530-series table (letters read as overall length, outside jaw depth, inside jaw length, beam width); vernier per the 0.02 mm convention. Beam/slider thickness and jaw outline are proportioned, not tabulated."))
        elif key.startswith("micrometer"):
            o, info = build_micrometer(); slug = "measure-outside-micrometer-0-25mm"
            out(slug, o, elev=14, azim=-22, lens=85)
            entries.append(common(slug, o, "0–25 mm outside micrometer, 0.01 mm", "Outside micrometers", "DIN 863-1 / ISO 3611 type outside micrometer",
                "0–25 mm · ø6.35 spindle · 0.5 mm pitch · 50-div thimble",
                "outside micrometer 0-25mm 0.01mm screw gauge thimble sleeve ratchet",
                "Outside micrometer with C-frame, ø6.35 mm carbide-faced anvil and spindle, sleeve scale (1 mm above the datum, 0.5 mm below) and a 50-division thimble. "
                f"Set to 7.38 mm: the 7 mm line is exposed, the 7.5 mm line is still covered, and thimble line {info['n0']} sits on the datum.",
                [["Range", "0–25 mm"], ["Graduation", "0.01 mm"], ["Spindle / anvil", "ø6.35 mm, carbide faces"],
                 ["Spindle pitch", "0.5 mm (50 thimble divisions)"], ["Frame opening", "30.3 mm"], ["Anvil protrusion", "2.8 mm"],
                 ["Throat depth", "28 mm from axis"], ["Frame thickness", "9 mm"], ["Thimble", "ø18 mm"], ["Shown reading", "7.38 mm"]],
                "0deg 75deg auto", "micrometer",
                "L 30.3, a 2.8, b 9, c 28 from the Mitutoyo 103-137 table (read as frame opening, anvil protrusion, frame thickness, throat depth); ø6.35 spindle and ø18 scale from the datasheet. Ratchet and frame outer outline are proportioned."))
        elif key.startswith("combo"):
            o, info = build_combo(); slug = "measure-combination-square-300mm"
            out(slug, o, elev=20, azim=-22, lens=85, focus=(0.4, 1.0))
            entries.append(common(slug, o, "300 mm combination square", "Squares", "Combination square (Fed. Spec. GGG-R-791 type)",
                "blade 300 × 25.4 × 2.38 mm · head 92 mm · 90°/45°",
                "combination square 300mm 12 inch try square mitre 45 degree spirit level scriber grooved blade",
                "Combination square with a hardened, grooved 300 mm blade (1 mm graduations numbered every 10 mm on one edge, 0.5 mm on the other) "
                "and a cast-iron head with 90° and 45° faces, a spirit vial, a stored scriber and a knurled lock nut.",
                [["Blade", "300 × 25.4 × 2.38 mm (12 × 1 × 3/32 in)"], ["Graduations", "1 mm / 0.5 mm"], ["Head length", "92 mm (3 5/8 in)"],
                 ["Faces", "90° and 45°"], ["Head", "cast iron, black wrinkle finish"], ["Extras", "vial, scriber, reversible lock bolt"]],
                "0deg 75deg auto", "combo",
                "Blade section and head length from the McMaster 2107A23 listing; feature set from RS 0218493. Head height (57 mm) and thickness (22 mm) are proportioned."))
        elif key.startswith("try"):
            o, info = build_try(); slug = "measure-try-square-150mm"
            out(slug, o, elev=18, azim=-30, lens=85)
            entries.append(common(slug, o, "150 × 100 mm try square", "Squares", "DIN 875 (engineer's square with stock)",
                "blade 150 × 20 × 5 mm · stock 100 × 20 × 20 mm",
                "try square engineers square 150mm din 875 machinist square stock blade",
                "Engineer's try square: ground tool-steel blade 150 × 20 × 5 mm set into a black-oxide stock 100 × 20 mm and riveted, with a relief hole in the inside corner.",
                [["Blade", "150 × 20 × 5 mm"], ["Stock", "100 × 20 × 20 mm"], ["Standard", "DIN 875"], ["Corner relief", "ø3.2 mm"]],
                "0deg 75deg auto", "try",
                "Blade and stock sizes from the RS 3006449 DIN 875 listing; rivet positions and corner relief are modelling choices."))
        elif key.startswith("tape"):
            o, info = build_tape(); slug = "measure-tape-7_5m"
            out(slug, o, elev=40, azim=-35, lens=85, focus=(0.3, 1.0))
            entries.append(common(slug, o, "7.5 m tape measure, 25 mm blade", "Tape measures", "EC class II style tape (metric)",
                "case 87 × 87 × 47 mm · blade 25 mm · 300 mm drawn out",
                "tape measure 7.5m 25ft tape rule retractable 25mm blade hook",
                "Pocket tape with ABS case, rubber side pads, front lock, belt clip and an end hook riveted to a curved 25 mm steel blade. "
                "300 mm of blade is drawn out, graduated in mm on both edges with cm numbers (10 and 20 cm in red), measured from the hook face.",
                [["Length", "7.5 m"], ["Blade width", "25 mm, curved (R30 section)"], ["Case", "87 × 87 × 47 mm"],
                 ["Shown", "300 mm drawn out"], ["Graduation", "1 mm both edges, cm numbered"], ["Hook", "1.0 mm lip, 2 rivets"]],
                "10deg 60deg auto", "tape",
                "Blade size from the Draper 7.5 m × 25 mm datasheet; case 87 × 87 mm from the Klein 7.5 m tape and width within the Extol 90 × 90 × 50 mm pack. Blade curvature, hook and overmold shapes are proportioned."))
        elif key.startswith("level"):
            o, info = build_level(); slug = "measure-box-level-24in"
            out(slug, o, elev=20, azim=-25, lens=85, focus=(0.0, 0.55))
            entries.append(common(slug, o, "24 in (610 mm) box beam level", "Spirit levels", "Box-section spirit level, 0.5 mm/m vials",
                "610 × 64 × 30 mm · 3 vials",
                "spirit level box level 24 inch 600mm 610mm bubble level plumb vial aluminium",
                "Aluminium box-section level with rubber end caps, a central level vial (side and top read) and two plumb vials near the ends, each in a window through both walls.",
                [["Length", "610 mm (24 in)"], ["Profile", "64 × 30 mm box, 1.8 mm walls"], ["Vials", "3 (1 level, 2 plumb)"],
                 ["Accuracy (ref.)", "0.5 mm/m"], ["Material", "aluminium, rubber end caps"]],
                "10deg 65deg auto", "level",
                "Overall length, height, width and vial count from the Klein 93524 datasheet; wall thickness, window and vial sizes are proportioned."))
        elif key.startswith("feeler"):
            o, info = build_feeler(); slug = "measure-feeler-gauge-set-0_05-1mm"
            out(slug, o, elev=48, azim=-10, lens=85)
            entries.append(common(slug, o, "Feeler gauge set 0.05–1.00 mm, 20 blades", "Feeler gauges", "DIN 2275 style feeler gauge set",
                "20 blades · 0.05–1.00 mm in 0.05 steps · 100 × 12.7 mm",
                "feeler gauge set 0.05 1.00 mm 20 blades thickness gauge spark plug valve clearance",
                "Twenty spring-steel blades from 0.05 to 1.00 mm in 0.05 mm steps, each at its true thickness and etched with its size, fanned out on a pivot screw between plated cover plates.",
                [["Blades", "20: " + ", ".join(f"{t:.2f}" for t in FEELER) + " mm"], ["Blade size", "100 × 12.7 mm"],
                 ["Stack", f"{info['stack'] - 0.8:.2f} mm total"], ["Material", "hardened spring steel"]],
                "0deg 40deg auto", "feeler",
                "Thickness series and 1/2 in width from the Global Industrial 20-piece metric set; 100 mm length and DIN 2275 from the Vogel 411007 listing. Holder shape is proportioned."))
        nm[key] = nonmanifold_edges(o)
    except Exception:
        errors.append(key + ": " + traceback.format_exc())

if not SUBSET and entries:
    G['save_catalog'](NAME, entries)
G['mark_done'](NAME, {"n": len(entries), "errors": errors, "nonmanifold": nm, "subset": SUBSET,
                      "secs": round(time.time() - T0, 1), "slugs": [e["slug"] for e in entries],
                      "tris": [e["tris"] for e in entries]})
