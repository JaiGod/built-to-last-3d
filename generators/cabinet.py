"""Built to Last - 32 mm-system cabinet hardware family.
Run: blender -b generators/studio.blend --python generators/cabinet.py [-- slug-filter ...]
Concealed 35 mm cup hinges + mounting plates, 45 mm ball-bearing drawer slides, shelf pins,
15 mm cam lock + connecting bolt, fluted dowels, 1/4"-20 tee nut, cabinet leveller, bar pulls + M4 screws.
Built in mm, scaled to metres. Dimensions and sources are listed in each catalog entry."""
import bpy, os, sys, math, json, bmesh, time, traceback
from mathutils import Vector, Matrix
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "cabinet"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
MM = 0.001
pi = math.pi
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

# ---------------- materials ----------------
def M(name, rgb, met, rough): return G['material'](name, rgb, met, rough)
def m_nickel(): return M("NickelPlatedSteel", (0.72, 0.71, 0.68), 1.0, 0.22)
def m_zamak(): return M("NickelPlatedZincAlloy", (0.68, 0.68, 0.67), 1.0, 0.30)
def m_zinc(): return M("ZincPlatedSteel", (0.76, 0.77, 0.80), 1.0, 0.33)
def m_bluezinc(): return M("BlueZincSlideSteel", (0.70, 0.73, 0.78), 1.0, 0.30)
def m_ss(): return M("BrushedStainless304", (0.63, 0.62, 0.60), 1.0, 0.30)
def m_black(): return M("BlackAcetal", (0.02, 0.02, 0.022), 0.0, 0.45)
def m_nylon(): return M("BlackNylonPad", (0.03, 0.03, 0.03), 0.0, 0.6)
def m_beech(): return M("KilnDriedBeech", (0.62, 0.42, 0.25), 0.0, 0.72)
def m_chrome(): return M("BearingBall", (0.78, 0.78, 0.79), 1.0, 0.12)

# ---------------- mesh helpers ----------------
def to_obj(bm, name, mat):
    for v in bm.verts: v.co *= MM
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    return o

def lathe(prof, N, name, mat, solid=False):
    """prof: list of (r,z) or callables j->(r,z). solid=True: first/last points lie on the axis."""
    bm = bmesh.new(); rings = []
    pts = prof
    if solid:
        c0 = bm.verts.new((0, 0, pts[0][1])); c1 = bm.verts.new((0, 0, pts[-1][1])); pts = pts[1:-1]
    for p in pts:
        ring = []
        for j in range(N):
            r, z = p(j) if callable(p) else p
            th = 2 * pi * j / N
            ring.append(bm.verts.new((r * math.cos(th), r * math.sin(th), z)))
        rings.append(ring)
    K = len(rings)
    for i in range(K if not solid else K - 1):
        a = rings[i]; b = rings[(i + 1) % K]
        for j in range(N):
            bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))
    if solid:
        for j in range(N):
            bm.faces.new((c0, rings[0][(j + 1) % N], rings[0][j]))
            bm.faces.new((c1, rings[-1][j], rings[-1][(j + 1) % N]))
    return to_obj(bm, name, mat)

def prism(poly, z0, z1, name, mat):
    bm = bmesh.new()
    b = [bm.verts.new((x, y, z0)) for x, y in poly]; t = [bm.verts.new((x, y, z1)) for x, y in poly]
    n = len(poly)
    bm.faces.new(list(reversed(b))); bm.faces.new(t)
    for i in range(n): bm.faces.new((b[i], b[(i + 1) % n], t[(i + 1) % n], t[i]))
    return to_obj(bm, name, mat)

def box(x0, x1, y0, y1, z0, z1, name="box", mat=None):
    return prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, name, mat or m_zinc())

def cyl(r, z0, z1, n=32, name="cyl", mat=None):
    return lathe([(0, z0), (r, z0), (r, z1), (0, z1)], n, name, mat or m_zinc(), solid=True)

def xform(o, loc=(0, 0, 0), rot=(0, 0, 0)):
    mt = Matrix.Translation(Vector(loc) * MM) @ (Matrix.Rotation(rot[2], 4, 'Z') @ Matrix.Rotation(rot[1], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X'))
    o.data.transform(mt); o.data.update(); return o

def remap(o, m3):
    o.data.transform(Matrix(m3).to_4x4()); o.data.update(); return o
UVW_X = [[0, 0, 1], [1, 0, 0], [0, 1, 0]]     # x=w, y=u, z=v   (det +1)
XZ_Y = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]     # x=u, y=-w, z=v  (det +1)

def boolean(o, cutters, op='DIFFERENCE'):
    if not cutters: return o
    for c in cutters:
        md = o.modifiers.new("b", 'BOOLEAN'); md.operation = op; md.solver = 'EXACT'; md.object = c
        c.hide_render = True
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear(); old = o.data; o.data = me
    bpy.data.meshes.remove(old)
    for c in cutters:
        d = c.data; bpy.data.objects.remove(c, do_unlink=True); bpy.data.meshes.remove(d)
    return o

def join(parts, name):
    bpy.ops.object.select_all(action='DESELECT')
    for p in parts: p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active; o.name = name; o.data.name = name
    return o

def finish_obj(o, angle=25):
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data); bm.free()
    for p in o.data.polygons: p.use_smooth = True
    try: o.data.set_sharp_from_angle(angle=math.radians(angle))
    except Exception: pass
    return o

def clean(o, dist=2e-5):
    """weld boolean slivers (dist in metres) and drop zero-area faces"""
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=dist)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data); bm.free(); return o

def nonmanifold(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    n = sum(1 for e in bm.edges if not e.is_manifold); bm.free(); return n

def extrude2d(outer, holes, z0, z1, name, mat):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '2D'; cu.fill_mode = 'BOTH'
    for loop in [outer] + list(holes):
        sp = cu.splines.new('POLY'); sp.points.add(len(loop) - 1)
        for i, (x, y) in enumerate(loop): sp.points[i].co = (x * MM, y * MM, 0, 1)
        sp.use_cyclic_u = True
    cu.extrude = (z1 - z0) * MM / 2
    co = bpy.data.objects.new(name + "_c", cu); bpy.context.scene.collection.objects.link(co)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(co.evaluated_get(dg))
    bpy.data.objects.remove(co, do_unlink=True); bpy.data.curves.remove(cu)
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    for v in bm.verts: v.co.z += (z0 + z1) / 2 * MM
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    me.materials.clear(); me.materials.append(mat)
    return o

def circ(cx, cy, r, n=32, a0=0.0):
    return [(cx + r * math.cos(a0 + 2 * pi * i / n), cy + r * math.sin(a0 + 2 * pi * i / n)) for i in range(n)]

def rrect(x0, x1, y0, y1, r, n=6):
    """rounded rectangle, CCW; r scalar or (bl, br, tr, tl)"""
    rs = r if isinstance(r, (tuple, list)) else (r, r, r, r)
    pts = []
    for (cx, cy, a0, rr) in ((x0 + rs[0], y0 + rs[0], 180, rs[0]), (x1 - rs[1], y0 + rs[1], 270, rs[1]),
                             (x1 - rs[2], y1 - rs[2], 0, rs[2]), (x0 + rs[3], y1 - rs[3], 90, rs[3])):
        if rr <= 0:
            pts.append((cx, cy)); continue
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n); pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts

def hull(points):
    P = sorted(set((round(x, 6), round(y, 6)) for x, y in points))
    def cross(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo = []; up = []
    for p in P:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    for p in reversed(P):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0: up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]

def stadium(x0, x1, yc, h, n=12):
    """slot from x0 to x1 (overall), height h, centred on yc"""
    r = h / 2
    pts = [(x1 - r + r * math.cos(-pi / 2 + pi * k / n), yc + r * math.sin(-pi / 2 + pi * k / n)) for k in range(n + 1)]
    pts += [(x0 + r + r * math.cos(pi / 2 + pi * k / n), yc + r * math.sin(pi / 2 + pi * k / n)) for k in range(n + 1)]
    return pts

def sphere(c, r, mat, u=10, v=6):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=r)
    for vv in bm.verts: vv.co += Vector(c)
    return to_obj(bm, "ball", mat)

def render(o, path, **kw):
    """export is done first at true scale; long parts are scaled down only for the thumbnail"""
    dims = o.dimensions; mx = max(dims)
    s = 1.0
    if mx > 0.2:
        s = 0.2 / mx; o.scale = (s, s, s); bpy.context.view_layer.update()
    G['frame_and_render'](o, path, **kw)
    o.scale = (1, 1, 1); bpy.context.view_layer.update()

# =====================================================================
# 1. Concealed 35 mm cup hinges (110 deg, clip-on, 48/6 cup screw pattern)
# =====================================================================
HINGE_SRC = [
    {"label": "Titus Ø35 concealed hinges catalogue (11.5 mm cup drilling depth, 48 mm cup screw interaxis, K 3–5 mm, 32 mm / 37 mm plate line, cranks 0 / 9 / 15–18)", "url": "https://www.titustekform.com.au/file/open/17_86709d5c86bf8/stat/ConcealedHinges.pdf"},
    {"label": "Häfele 23T9-16 — 110° hinge, Ø35 cup, drilling patterns 45/9.5 and 48/6, plates 0/2/4 mm", "url": "https://files.hafele.co.uk/CatalogFiles/www/23T9-16.pdf"},
    {"label": "Grass Tiomos 110 — overlay / cranking K0, K9.5, K19", "url": "https://cdn.shopify.com/s/files/1/0616/3624/7751/files/Grass_Tiomos_110.pdf"},
]
PLATE_SRC = [
    {"label": "Titus Ø35 concealed hinges catalogue (plate line 37 mm, 32 mm hole spacing, plate heights 0/2/3/9/18 mm, Ø6.3 Euro screws)", "url": "https://www.titustekform.com.au/file/open/17_86709d5c86bf8/stat/ConcealedHinges.pdf"},
    {"label": "Blum hinge mounting plates (0 mm and 3 mm plates, 32 / 37 mm, ±2 mm height adjustment)", "url": "https://www.blum.org.uk/pdf/31220551-cat.pdf"},
    {"label": "Häfele 23T9-52 — cruciform 4-point plate, 0 / 2 mm, worm-screw height adjustment", "url": "https://files.hafele.co.uk/CatalogFiles/www/23T9-52.pdf"},
]
HINGES = {
    "full-overlay": dict(crank=0.0, nice="Full overlay", ov="door covers the side panel (≈13–18 mm overlay)"),
    "half-overlay": dict(crank=9.5, nice="Half overlay", ov="two doors share one panel (≈4–9 mm overlay each)"),
    "inset": dict(crank=19.0, nice="Inset", ov="door sits inside the carcase opening"),
}
CUP_D = 35.0; CUP_DEPTH = 11.5; SCREW_PITCH = 48.0; SCREW_OFF = 6.0

def build_hinge(crank):
    parts = []
    # cup: deep-drawn steel pot, axis along +X, mouth at x=0 (door back face), bottom 11.5 mm into the door
    R = CUP_D / 2
    cup = lathe([(0, -CUP_DEPTH), (15.6, -CUP_DEPTH), (16.9, -CUP_DEPTH + 0.5), (R, -CUP_DEPTH + 1.9), (R, 0.3),
                 (16.3, 0.3), (16.3, -CUP_DEPTH + 2.2), (15.2, -CUP_DEPTH + 1.2), (0, -CUP_DEPTH + 1.2)], 96, "cup", m_nickel(), solid=True)
    xform(cup, rot=(0, pi / 2, 0)); parts.append(cup)
    # flange with the two screw tabs (48 mm apart, offset 6 mm toward the arm side = -Y)
    outline = hull(circ(0, 0, 19.6, 96) + circ(-SCREW_OFF, SCREW_PITCH / 2, 5.0, 32) + circ(-SCREW_OFF, -SCREW_PITCH / 2, 5.0, 32))
    holes = [circ(0, 0, 16.3, 96), circ(-SCREW_OFF, SCREW_PITCH / 2, 2.1, 24), circ(-SCREW_OFF, -SCREW_PITCH / 2, 2.1, 24)]
    fl = extrude2d(outline, holes, 0.0, 1.0, "flange", m_nickel()); remap(fl, UVW_X); parts.append(fl)
    # cup pivot pins (along Z, ends buried in the cup wall)
    C1 = (-5.0, 8.0); C2 = (-3.5, -7.0)
    for (x, y) in (C1, C2):
        h = math.sqrt(16.9 ** 2 - y ** 2)
        p = cyl(1.5, -h, h, 20, "pin", m_nickel()); xform(p, (x, y, 0)); parts.append(p)
    # arm: pressed steel channel lying on the mounting plate; panel line yp, plate rail 10 mm
    yp = -12.5 + crank; Hr = 10.0
    yw1 = yp - Hr - 1.5; yw0 = yp - Hr; ywb = yp - 3.0
    web = extrude2d(rrect(4.0, 72.0, -8.0, 8.0, (1.0, 7.0, 7.0, 1.0), 8), [], -yw0, -yw1, "web", m_nickel()); remap(web, XZ_Y); parts.append(web)
    for z0, z1 in ((6.5, 8.0), (-8.0, -6.5)):
        wall = extrude2d(rrect(1.5, 72.0, yw1, ywb, (0.5, 0.5, 6.0, 3.0), 8), [], z0, z1, "wall", m_nickel()); parts.append(wall)
    A1 = (5.0, yp - 8.0); A2 = (10.0, yp - 4.5)
    for (x, y) in (A1, A2):
        p = cyl(1.5, -8.6, 8.6, 20, "apin", m_nickel()); xform(p, (x, y, 0)); parts.append(p)
        for zz in (8.0, -8.6):
            rv = cyl(2.3, zz, zz + 0.6, 20, "rivet", m_nickel()); xform(rv, (x, y, 0)); parts.append(rv)
    # crossed four-bar links
    def link(Pa, Pb, z0, z1):
        return extrude2d(hull(circ(Pa[0], Pa[1], 2.5, 20) + circ(Pb[0], Pb[1], 2.5, 20)), [], z0, z1, "link", m_nickel())
    parts += [link(C1, A1, 4.6, 5.8), link(C1, A1, -5.8, -4.6), link(C2, A2, -2.2, 2.2)]
    # adjustment screws on top of the arm (side adjust front, depth adjust rear)
    for x in (24.0, 46.0):
        hd = lathe([(0, 0), (4.0, 0), (4.0, 0.7), (3.4, 1.5), (2.2, 1.9), (0, 1.9)], 40, "adj", m_nickel(), solid=True)
        cr = [box(-0.45, 0.45, -3.0, 3.0, 1.0, 3.0), box(-3.0, 3.0, -0.45, 0.45, 1.0, 3.0)]
        boolean(hd, cr)
        xform(hd, rot=(pi / 2, 0, 0)); xform(hd, (x, yw1 + 0.1, 0)); parts.append(hd)
    # clip release lever at the rear of the arm
    lev = extrude2d(rrect(56.0, 73.0, -7.5, 7.5, (0.5, 6.0, 6.0, 0.5), 8), [], -(yw1 + 0.2), -(yw1 - 2.0), "lever", m_nickel())
    remap(lev, XZ_Y); parts.append(lev)
    rib = box(68.0, 70.5, yw1 - 3.0, yw1 - 1.8, -6.0, 6.0, "rib", m_nickel()); parts.append(rib)
    o = join(parts, "hinge")
    return finish_obj(o, 30)

def build_plate(h):
    Hr = 10.0 + h
    wings = extrude2d(rrect(31.0, 43.0, -24.0, 24.0, 5.5, 8), [circ(37.0, 16.0, 3.25, 32), circ(37.0, -16.0, 3.25, 32)], 0.0, 2.0, "wings", m_zamak())
    cb = []
    for y in (16.0, -16.0):
        c = cyl(4.4, 1.3, 3.0, 32); xform(c, (37.0, y, 0)); cb.append(c)
    boolean(wings, cb)
    rail = extrude2d(rrect(17.0, 57.0, -6.4, 6.4, 1.5, 6), [], 0.0, Hr, "rail", m_zamak())
    cuts = [box(16.0, 20.5, -7.0, 7.0, Hr - 2.5, Hr + 1.0), box(51.0, 53.0, -7.0, 7.0, Hr - 1.5, Hr + 1.0)]
    pk = cyl(3.8, Hr - 1.5, Hr + 1.0, 40); xform(pk, (37.0, 0, 0)); cuts.append(pk)
    boolean(rail, cuts)
    ecc = cyl(3.5, Hr - 1.6, Hr - 0.3, 40, "ecc", m_zinc())
    boolean(ecc, [box(-4.0, 4.0, -0.45, 0.45, Hr - 1.0, Hr + 1.0)])
    xform(ecc, (37.0, 0.0, 0))
    o = join([wings, rail, ecc], "plate")
    return finish_obj(o, 30)

def run_hinges(entries, emit):
    for key, hp in HINGES.items():
        slug = f"cabinet-hinge-35mm-110-{key}"
        if ARGS and not any(a in slug for a in ARGS): continue
        G['clear_scene_objects'](); o = build_hinge(hp['crank'])
        emit(slug, o, {
            "name": f"35 mm concealed cup hinge, 110°, {hp['nice'].lower()}, clip-on",
            "family": "Concealed cup hinges", "standard": "32 mm system / Euro hinge: Ø35 cup, 48/6 cup screw pattern, 37 mm plate line",
            "key": f"Ø35 × 11.5 mm cup · screws 48 mm apart, 6 mm offset · 110° · crank {hp['crank']:g} mm",
            "keywords": f"concealed hinge euro hinge cup hinge 35mm 110 degree clip on {key.replace('-', ' ')} kitchen cabinet door hinge blind hinge 48/6",
            "summary": f"Nickel-plated steel concealed cabinet-door hinge, {hp['nice'].lower()} ({hp['ov']}): Ø35 mm drawn cup 11.5 mm deep with a two-tab flange for chipboard screws "
                       f"48 mm apart, a crossed four-bar linkage on riveted pins, and a clip-on arm with side- and depth-adjustment screws and a rear release lever. Shown closed, as installed.",
            "specs": [["Cup", "Ø35 mm, 11.5 mm drilling depth"], ["Cup screw pattern", "48 mm apart, offset 6 mm from cup centre (48/6)"],
                      ["Cup boring distance K", "3–5 mm from door edge"], ["Opening angle", "110°"], ["Arm crank", f"{hp['crank']:g} mm ({hp['nice']})"],
                      ["Mounting", "Clips onto a 32 mm-system plate on the 37 mm line"], ["Door thickness", "≈15–22 mm"],
                      ["Material", "Nickel-plated steel"], ["Origin", "Cup centre at the door's back face; cup axis +X, arm toward +X"]],
            "orbit": "30deg 60deg auto", "sources": HINGE_SRC,
            "reference": "Cup Ø35, 11.5 mm depth, 48/6 screw pattern, K and 37 mm plate line from the Titus and Häfele catalogues; cranks from the Grass table. "
                         "Arm length (≈70 mm), arm width (16 mm) and link layout are proportioned to sit on a 10 mm plate rail on the 37 mm line (not published)."},
            elev=26, azim=-40)
    for h in (0, 3):
        slug = f"cabinet-hinge-plate-{h}mm"
        if ARGS and not any(a in slug for a in ARGS): continue
        G['clear_scene_objects'](); o = build_plate(h)
        emit(slug, o, {
            "name": f"Clip-on hinge mounting plate, {h} mm, cruciform",
            "family": "Concealed cup hinges", "standard": "32 mm system: 2 × Euro screw holes 32 mm apart on the 37 mm line",
            "key": f"{h} mm plate · holes 32 mm apart · 37 mm from the carcase front",
            "keywords": f"hinge mounting plate {h}mm cruciform clip plate euro hinge base plate 32mm system 37mm cabinet",
            "summary": f"Die-cast, nickel-plated cruciform base plate for clip-on concealed hinges ({h} mm plate height): two wings with counterbored holes for Ø6.3 mm Euro screws "
                       "32 mm apart, a rail the hinge arm clips onto (front hook and rear catch), and an eccentric screw for ±2 mm height adjustment.",
            "specs": [["Plate height", f"{h} mm"], ["Hole spacing", "32 mm (vertical)"], ["Hole line", "37 mm from carcase front edge"],
                      ["Screws", "2 × Ø6.3 mm Euro screws (Ø5 drill)"], ["Height adjustment", "±2 mm (eccentric)"],
                      ["Rail", f"40 × 12.8 × {10 + h} mm"], ["Material", "Nickel-plated zinc die-casting"],
                      ["Origin", "Carcase front edge on the side-panel face; X = depth, Y = vertical"]],
            "orbit": "35deg 55deg auto", "sources": PLATE_SRC,
            "reference": "32 mm hole spacing, 37 mm line, 0/3 mm heights and Ø6.3 Euro screws from the Titus/Blum catalogues; wing and rail outline proportioned to match the hinge arm (not published)."},
            elev=34, azim=-35)

# =====================================================================
# 2. 45 mm full-extension ball-bearing drawer slides (3-member, closed)
# =====================================================================
SLIDE_SRC = [
    {"label": "45 kg ball-bearing slide data sheet — 46 mm × 12.7 mm, lengths 250–750 mm, travel, L2 and hole table", "url": "https://cdn.shopify.com/s/files/1/1403/2071/files/DS53000.pdf"},
    {"label": "45 mm series full-extension ball-bearing slides (travel 254.4–507.8 mm, Ø4.5 × 9.5 slots, 100 lb)", "url": "https://zoro.com/static/cms/enhanced_pdf/Charles McMurray Co_DTCxxCATALOGxxBBxx316da5.pdf"},
    {"label": "Fulterer FR 5000 — 45.7 mm high, 12.8 mm build-in width, zinc-plated steel, full extension", "url": "https://www.fulterer.com/sites/default/files/product-sheets/EN_EU/FR_5000_SMT_20220926_EN_EU.pdf"},
]
SLIDES = {  # L: (travel, cabinet holes [(x, kind)], drawer holes)
    250: (254, [(35, 's'), (227, 'r')], [(10, 's'), (138, 'r')]),
    300: (305, [(35, 's'), (259, 'r')], [(10, 's'), (138, 'r'), (252, 'r')]),
    350: (356, [(35, 's'), (259, 'r')], [(10, 's'), (138, 'r'), (302, 'r')]),
    400: (406, [(35, 's'), (259, 'r'), (355, 'r')], [(10, 's'), (138, 'r'), (330, 'r')]),
    450: (457, [(35, 's'), (259, 'r'), (387, 'r')], [(10, 's'), (138, 'r'), (330, 'r'), (402, 'r')]),
    500: (508, [(35, 's'), (259, 'r'), (451, 'r')], [(10, 's'), (138, 'r'), (202, 'r'), (362, 'r')]),  # sheet's 442 hole (x=452) falls inside the Ø8 access hole at 451
}
# cross-sections in (y, z): y = 0 cabinet side ... 12.7 drawer side, z = height (45 mm)
P_OUT = [(0, -22.5), (11.5, -22.5), (11.5, -19.6), (10.5, -19.6), (10.5, -21.5), (1.0, -21.5), (1.0, 21.5), (10.5, 21.5),
         (10.5, 19.6), (11.5, 19.6), (11.5, 22.5), (0, 22.5)]
P_MID = [(1.6, -17.5), (10.0, -17.5), (10.0, -15.2), (9.0, -15.2), (9.0, -16.5), (2.6, -16.5), (2.6, 16.5), (9.0, 16.5),
         (9.0, 15.2), (10.0, 15.2), (10.0, 17.5), (1.6, 17.5)]
P_IN = [(4.0, -12.5), (11.7, -12.5), (11.7, -14.0), (12.7, -14.0), (12.7, 14.0), (11.7, 14.0), (11.7, 12.5), (4.0, 12.5),
        (4.0, 11.5), (11.7, 11.5), (11.7, -11.5), (4.0, -11.5)]

def web_hole(x, kind, y0, y1, d=4.5):
    poly = stadium(x - 4.75, x + 4.75, 0.0, d) if kind == 's' else circ(x, 0.0, d / 2, 24)
    c = extrude2d(poly, [], -y1, -y0, "hole", m_zinc()); remap(c, XZ_Y); return c

def build_slide(L, cab, drw):
    outer = extrude2d(P_OUT, [], 0, L, "outer", m_bluezinc()); remap(outer, UVW_X)
    mid = extrude2d(P_MID, [], 2, L - 6, "mid", m_bluezinc()); remap(mid, UVW_X)
    inner = extrude2d(P_IN, [], 0, L - 4, "inner", m_bluezinc()); remap(inner, UVW_X)
    boolean(outer, [web_hole(x, k, -0.5, 1.5) for x, k in cab])
    boolean(mid, [web_hole(x, 'r', 1.0, 3.2, 8.0) for x, k in cab])
    boolean(inner, [web_hole(x, 'r', 11.2, 13.2, 8.0) for x, k in cab] + [web_hole(x, k, 11.2, 13.2) for x, k in drw])
    for m in (outer, mid, inner): clean(m)
    parts = [outer, mid, inner]
    Lc = 0.28 * L; pitch = 6.0; n = int(Lc / pitch)
    for (c0, zc, zb) in ((0.50 * L, 19.5, (17.8, 21.2)), (0.12 * L, 14.5, (12.8, 16.2))):
        for s in (1, -1):
            z0, z1 = sorted((s * zb[0], s * zb[1]))
            parts.append(box(c0, c0 + Lc, 6.2, 6.8, z0, z1, "cage", m_zinc()))
            for i in range(n):
                parts.append(sphere((c0 + pitch * (i + 0.5), 6.5, s * zc), 1.98, m_chrome()))
    lev = extrude2d(rrect(24.0, 66.0, -5.0, 5.0, (2.0, 4.5, 4.5, 2.0), 6), [], -11.7, -7.5, "lever", m_black()); remap(lev, XZ_Y)
    parts.append(lev)
    for x in (30.0, 60.0):
        rv = lathe([(0, -0.6), (2.2, -0.6), (2.2, 0.2), (1.6, 0.7), (0, 0.85)], 24, "rivet", m_zinc(), solid=True)
        xform(rv, rot=(-pi / 2, 0, 0)); xform(rv, (x, 12.7, 0)); parts.append(rv)
    o = join(parts, "slide")
    return finish_obj(o, 30)

def run_slides(entries, emit):
    for L, (trav, cab, drw) in SLIDES.items():
        slug = f"cabinet-drawer-slide-45mm-{L}"
        if ARGS and not any(a in slug for a in ARGS): continue
        G['clear_scene_objects'](); o = build_slide(L, cab, drw)
        inch = L / 25.4
        emit(slug, o, {
            "name": f"45 mm full-extension ball-bearing drawer slide, {L} mm",
            "family": "Ball-bearing drawer slides", "standard": "45 mm series side-mount slide, 12.7 mm (1/2\") side clearance, 3-member full extension",
            "key": f"{L} mm closed · 45 × 12.7 mm · {trav} mm travel · 45 kg/pair",
            "keywords": f"drawer slide drawer runner ball bearing full extension 45mm {L}mm {round(inch)} inch side mount telescopic 3 section 12.7mm 1/2 inch kitchen",
            "summary": f"Three-member telescopic drawer slide, {L} mm long closed: cabinet member, intermediate and drawer member rolled from zinc-plated steel, "
                       f"running on two pairs of recirculating-free ball rows in steel retainers, with a black lever disconnect on the drawer member. Full extension to {trav} mm. Shown closed.",
            "specs": [["Closed length", f"{L} mm"], ["Drawer member length L2", f"{L - 4} mm"], ["Travel", f"{trav} mm (full extension)"],
                      ["Height × thickness", "45 × 12.7 mm (½\" side space)"], ["Load", "45 kg (100 lb) per pair"],
                      ["Members", "3 (cabinet, intermediate, drawer)"], ["Balls", "Ø4 mm steel, 4 rows in retainers"],
                      ["Cabinet member holes", ", ".join(f"{'Ø4.5×9.5 slot' if k == 's' else 'Ø4.5'} @ {x}" for x, k in cab) + " mm"],
                      ["Drawer member holes", ", ".join(f"{'Ø4.5×9.5 slot' if k == 's' else 'Ø4.5'} @ {x}" for x, k in drw) + " mm"],
                      ["Screws", "M4 or #8 pan / flat head"], ["Material", "Cold-rolled steel, zinc plated"],
                      ["Origin", "Front bottom corner line of the cabinet member, length along +X, web against the cabinet at y = 0"]],
            "orbit": "60deg 70deg auto", "sources": SLIDE_SRC,
            "reference": "Height (45 mm series, 46 mm on one sheet), 12.7 mm thickness, travel and L2 from the cited data sheets; hole positions are the sheet's A–F values, "
                         "assigned to the cabinet member from a 35 mm front slot and to the drawer member from a 10 mm front slot (my reading of the drawing); a drawer hole that would fall inside a cabinet-screw access hole is omitted. Sheet gauges (1.0 mm) and race layout proportioned."},
            elev=26, azim=62)

# =====================================================================
# 3. Shelf pins
# =====================================================================
PIN_SRC = {
    "5": [{"label": "Richelieu 5 mm flat spoon shelf support — spoon 45/64\" long × 17/64\" wide, nickel-plated steel", "url": "https://woodcraft.com/products/shelf-support-pin-flat-spoon-style-nickel-5mm-25-pack-richelieu"},
          {"label": "5 mm steel spoon shelf support — 9.5 mm stem", "url": "https://wurthlac.com/product/139641/5mm-Steel-Shelf-Support-Spoon-Nickel-Finish"}],
    "q": [{"label": "1/4\" flat spoon shelf support — spoon 7/8\" long × 23/64\" wide, nickel-plated steel", "url": "https://woodcraft.com/products/hafele-shelf-supports-flat-spoon-style-nickel-1-4-25-pack"},
          {"label": "1/4\" steel spoon shelf support — 9.5 mm stem", "url": "https://wurthlac.com/product/139639/1-4-Steel-Spoon-Shelf-Support-Nickel-Finish"}],
}
def build_shelfpin(d, Ls, W, T=1.6):
    R = d / 2
    stem = lathe([(0, -9.5), (R - 0.45, -9.5), (R, -9.05), (R, 0.6), (0, 0.6)], 40, "stem", m_nickel(), solid=True)
    xform(stem, rot=(0, pi / 2, 0))
    sh = extrude2d(rrect(-W / 2, W / 2, -R - 1.2, R, (1.5, 1.5, 0.3, 0.3), 6), [], 0.0, 1.0, "shoulder", m_nickel()); remap(sh, UVW_X)
    tongue_pts = [(0.5, -W / 2)] + [(Ls - W / 2 + W / 2 * math.cos(-pi / 2 + pi * k / 16), W / 2 * math.sin(-pi / 2 + pi * k / 16)) for k in range(17)] + [(0.5, W / 2)]
    tg = extrude2d(tongue_pts, [], R - T, R, "tongue", m_nickel())
    o = join([stem, sh, tg], "shelfpin")
    return finish_obj(o, 30)

def run_pins(entries, emit):
    for key, d, Ls, W, nm, kw in (("5mm", 5.0, 17.9, 6.7, "5 mm", "5mm"), ("1-4in", 6.35, 22.2, 9.1, "1/4\"", "1/4 inch 6.35mm")):
        slug = f"cabinet-shelf-pin-{key}"
        if ARGS and not any(a in slug for a in ARGS): continue
        G['clear_scene_objects'](); o = build_shelfpin(d, Ls, W)
        std = ("32 mm system Ø5 mm" if d == 5 else "Ø1/4\" (6.35 mm)") + " shelf-pin holes"
        emit(slug, o, {
            "name": f"{nm} spoon shelf support pin",
            "family": "Shelf supports", "standard": std,
            "key": f"Ø{d:g} × 9.5 mm stem · spoon {Ls:g} × {W:g} mm",
            "keywords": f"shelf pin shelf support peg spoon {kw} adjustable shelf cabinet bookcase line boring",
            "summary": f"Nickel-plated steel spoon-style shelf support for {nm} line-bored holes: a Ø{d:g} mm stem 9.5 mm long with a chamfered tip, a back shoulder that "
                       f"bears on the cabinet side, and a flat {Ls:g} mm spoon whose top is level with the top of the stem so the shelf sits flat.",
            "specs": [["Stem", f"Ø{d:g} × 9.5 mm"], ["Spoon length", f"{Ls:g} mm"], ["Spoon width", f"{W:g} mm"], ["Spoon thickness", "1.6 mm"],
                      ["Hole", f"Ø{d:g} mm, ≥10 mm deep"], ["Material", "Nickel-plated steel"], ["Origin", "Stem axis at the panel face; spoon toward +X"]],
            "orbit": "30deg 60deg auto", "sources": PIN_SRC["5" if d == 5 else "q"],
            "reference": "Stem diameter and 9.5 mm stem length, spoon length and width from the cited listings; spoon thickness and shoulder proportioned."},
            elev=32, azim=-40)

# =====================================================================
# 4. 15 mm cam lock + connecting bolt
# =====================================================================
CAM_SRC = [
    {"label": "Häfele Minifix 15 housing 262.25.533 — Ø15 drill, rim Ø16.5, 12.5 (+0.5) mm drilling depth, A = 8 mm, 16 mm panels", "url": "https://www.dkhardware.com/hafele-26225533-connector-housing-minifix-15-8-mm-125-mm-05-mm-16-mm-nickel-plated-nickel-plated-product-6530899.html"},
    {"label": "15 mm cam dowel — 12.5 mm drilling depth, 16 mm+ boards", "url": "https://www.bunnings.co.nz/hafele-15mm-cam-dowel-minifix-8-pack_p0413636"},
]
BOLT_SRC = [
    {"label": "Häfele 262.27.920 connecting bolt for Minifix 15 — B = 24 mm, Ø5 mm drill, 8 mm thread, Ø8 mm bolt hole", "url": "https://homedecorhardware.com/hf-262-27-920.html"},
    {"label": "Minifix 15 complete set — bolt Ø8 drilling, thread length 8 mm", "url": "https://www.hwt-pro.com/en/furniture-fittings/ersatzteile-ikea/haefele-furniture-connector-complete-set-minifix-15-mm-eccentric-connector-for-furniture-1006279"},
]
def build_cam():
    body = lathe([(0, -12.0), (7.0, -12.0), (7.5, -11.5), (7.5, 0.0), (8.25, 0.0), (8.25, 0.35), (8.1, 0.5), (0, 0.5)], 96, "cam", m_zamak(), solid=True)
    mouth = cyl(3.8, 0.0, 10.0, 40); xform(mouth, rot=(0, pi / 2, 0)); xform(mouth, (2.5, 0, -8.0))
    ch = cyl(5.0, -11.4, -4.6, 48); xform(ch, (-0.5, 0, 0))
    slot = box(-6.5, 6.5, -0.55, 0.55, -2.2, 1.0)
    crs = box(-0.6, 0.6, -3.8, 3.8, -2.6, 1.0)
    arrow = prism([(4.4, -0.9), (6.3, 0.0), (4.4, 0.9)], 0.3, 1.0, "arrow", m_zinc())
    boolean(body, [mouth, ch, slot, crs, arrow])
    return finish_obj(body, 30)

def thread_shank(d, P, L, Lt, N):
    bm = bmesh.new()
    rfun, rmaj, rmin = G['ext_thread'](d, P, L, Lt, N)
    G['helix_surface'](bm, P, 0.0, L, N, rfun); G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    bm.faces.new(list(reversed(bot)))
    return bm, top, rmaj, rmin

def build_bolt():
    N = 48; L = 9.0
    bm, top, rmaj, rmin = thread_shank(6.0, 2.0, L, 6.0, N)
    specs = [lambda j: (3.5, L), lambda j: (3.5, 28.0), lambda j: (2.3, 29.5), lambda j: (2.3, 30.5),
             lambda j: (3.65, 31.8), lambda j: (3.65, 34.4), lambda j: (3.1, 35.3)]
    G['add_rings'](bm, top, specs, N, close_center=35.3)
    o = to_obj(bm, "bolt", m_zinc())
    boolean(o, [box(-0.45, 0.45, -2.6, 2.6, 34.0, 36.0), box(-2.6, 2.6, -0.45, 0.45, 34.0, 36.0)])
    return finish_obj(o, 30), (rmaj, rmin)

def run_cam(entries, emit):
    slug = "cabinet-cam-lock-15mm"
    if not ARGS or any(a in slug for a in ARGS):
        G['clear_scene_objects'](); o = build_cam()
        emit(slug, o, {
            "name": "15 mm cam lock connector housing (with rim)", "family": "Knock-down fittings", "standard": "Ø15 mm eccentric cam connector (Minifix-15 type), 32 mm system",
            "key": "Ø15 body · Ø16.5 × 0.5 rim · 12.5 mm bore · bolt axis 8 mm deep",
            "keywords": "cam lock cam connector minifix 15mm eccentric cam knock down fitting flat pack furniture connector housing",
            "summary": "Nickel-plated zinc die-cast cam housing for flat-pack furniture: a Ø15 mm body that drops into a 12.5 mm deep bore with a 0.5 mm rim, a side mouth for the "
                       "connecting bolt 8 mm below the panel face, an eccentric chamber that draws the bolt head in as it turns, and a combined slot / PZ2 drive with an arrow mark.",
            "specs": [["Housing", "Ø15 mm"], ["Rim", "Ø16.5 × 0.5 mm"], ["Bore", "Ø15 × 12.5 (+0.5) mm"], ["Bolt axis depth A", "8 mm (16 mm board)"],
                      ["Bolt mouth", "Ø7.6 mm"], ["Drive", "Slot + PZ2"], ["Panel thickness", "≥16 mm (from 12 mm)"],
                      ["Material", "Zinc alloy, nickel plated"], ["Origin", "Centre of the bore at the panel face; bolt enters from +X"]],
            "orbit": "35deg 60deg auto", "sources": CAM_SRC,
            "reference": "Bore Ø15, rim Ø16.5 × 0.5, 12.5 mm drilling depth and A = 8 mm from the cited Häfele listing; the internal eccentric chamber is simplified (the real cam is a spiral ramp)."},
            elev=40, azim=-30)
    slug = "cabinet-cam-bolt-24mm"
    if not ARGS or any(a in slug for a in ARGS):
        G['clear_scene_objects'](); o, (rmaj, rmin) = build_bolt()
        emit(slug, o, {
            "name": "Cam lock connecting bolt, B = 24 mm", "family": "Knock-down fittings", "standard": "Connecting bolt for Ø15 mm cam housings, drilling distance B = 24 mm",
            "key": "35 mm long · 8 mm screw-in thread for Ø5 hole · Ø7 shank · head centre 24 mm from panel",
            "keywords": "cam bolt connecting bolt cam dowel minifix bolt 24mm knock down fitting flat pack furniture screw-in bolt",
            "summary": "Zinc-plated turned-steel connecting bolt for 15 mm cam housings: a coarse screw-in thread for a Ø5 mm hole, a Ø7 mm shank that passes through the Ø8 mm "
                       "edge bore, and a necked head that the cam grabs 24 mm from the panel face, with a cross drive for screwing it in.",
            "specs": [["Screw-in thread", f"Coarse special thread, Ø{2 * rmaj:.1f} mm, 2 mm pitch, for Ø5 mm hole"], ["Thread length", "≈8 mm (+1 mm run-out)"],
                      ["Shank", "Ø7 mm (Ø8 mm bolt hole)"], ["Head", "Ø7.3 mm, centre 24 mm above the panel face"], ["Overall length", "35.3 mm"],
                      ["Drive", "Cross slot on head"], ["Material", "Steel, zinc plated"], ["Origin", "Thread tip on axis; bolt along +Z"]],
            "orbit": "0deg 80deg auto", "sources": BOLT_SRC,
            "reference": "B = 24 mm, Ø5 pilot, 8 mm thread and Ø8 bolt hole from the Häfele listing; shank, neck and head diameters proportioned to that bore and the Ø15 housing (not published)."},
            rest="side", elev=20, azim=-30)

# =====================================================================
# 5. Fluted dowels
# =====================================================================
DOWEL_SRC = [
    {"label": "Ostermann REDOCOL fluted beech dowels — Ø8 ±0.2, 30/35/40 mm, chamfer ≈1.6 mm at 60°, 20 grooves, DIN 68150", "url": "https://web.ostermann.eu/mamdata/PDF_Daten/Technische_Merkblaetter/Verbindungstechnik/Riffelduebel/REDOCOL_Riffelduebel_EN.pdf"},
    {"label": "Würth serrated beech dowel 8 × 30 (chamfered both ends, 8–10 % moisture, 1,055 pcs/kg)", "url": "https://eshop.wuerth.de/Serrated-dowel-DWL-WO-BEECH-1KG-8X30/090700830.sku/en/US/EUR"},
    {"label": "Würth serrated beech dowel 10 × 40 (chamfered both ends, 490 pcs/kg)", "url": "https://eshop.wuerth.de/Serrated-dowel-DWL-WO-BEECH-1KG-10X40/090701040.sku/en/US/EUR"},
]
def build_dowel(d, L, nfl=20, depth=0.35):
    R = d / 2; ch = d / 5; re = R - ch * math.tan(math.radians(30)); sub = 8; N = nfl * sub
    def fl(j):
        u = (j % sub) / sub
        return R - depth * math.sin(pi * u / 0.375) if u < 0.375 else R
    prof = [(0, 0), (re - 0.25, 0), (re, 0.2), lambda j: (fl(j), ch), lambda j: (fl(j), L - ch), (re, L - 0.2), (re - 0.25, L), (0, L)]
    o = lathe(prof, N, "dowel", m_beech(), solid=True)
    return finish_obj(o, 35), dict(ch=ch, re=re)

def run_dowels(entries, emit):
    for d, L, pk, dep in ((8, 30, 1055, 0.35), (10, 40, 490, 0.4)):
        slug = f"cabinet-dowel-{d}x{L}"
        if ARGS and not any(a in slug for a in ARGS): continue
        G['clear_scene_objects'](); o, inf = build_dowel(d, L, 20, dep)
        vol = pi * (d / 2) ** 2 * L / 1000.0
        emit(slug, o, {
            "name": f"Fluted beech dowel {d} × {L} mm", "family": "Wood dowels", "standard": "DIN 68150 fluted (multi-groove) dowel",
            "key": f"Ø{d} × {L} mm · 20 flutes · {inf['ch']:.1f} mm chamfers",
            "keywords": f"dowel pin wood dowel fluted grooved multigroove beech {d}mm {d}x{L} {L}mm joinery 32mm system carcase",
            "summary": f"Kiln-dried beech joinery dowel, Ø{d} × {L} mm, with 20 straight glue flutes that let air and surplus glue escape, and 60° chamfers on both ends to start it in the hole.",
            "specs": [["Diameter", f"{d} mm (±0.2)"], ["Length", f"{L} mm (±1)"], ["Flutes", "20 straight, ≈0.4 mm deep"], ["End chamfer", f"≈{inf['ch']:.1f} mm at 60°"],
                      ["Drill", f"Ø{d} mm, {L // 2 + 1} mm each side"], ["Wood", "Beech, 8–10 % moisture"],
                      ["Pieces per kg (supplier)", f"≈{pk}"], ["Solid volume", f"{vol:.2f} cm³"], ["Origin", "One end face on axis; length along +Z"]],
            "orbit": "0deg 75deg auto", "sources": DOWEL_SRC,
            "reference": "Diameter, length, chamfer (~d/5, 60°) and 20-groove fluting from the Ostermann sheet; 10 × 40 size from Würth. Flute depth proportioned. Pieces/kg cross-checks the volume (beech ≈0.7 g/cm³)."},
            rest="side", elev=24, azim=-30)

# =====================================================================
# 6. 1/4"-20 four-prong tee nut
# =====================================================================
TNUT_SRC = [{"label": "1/4\"-20 four-prong tee nut — 0.305\" barrel, 7/16\" barrel height, 3/4\" base, 5/16\" drill, zinc-plated steel", "url": "https://www.zoro.com/zoro-select-t-nut-14-20-4-prongs-pk100-tnuti0250-4-100p/i/G3381883/"}]
def build_tnut():
    d = 6.35; P = 1.27; H = 11.1; tf = 1.2; Rf = 9.525; Rb = 3.875; N = 48
    Ht = 0.866025 * P
    rmaj = d / 2 + 0.02 * P; rmin = d / 2 - 5 * Ht / 8 + 0.02 * P
    prof = (rmin, rmin, rmaj, rmaj); tn = math.tan(math.radians(60))
    def rfun(z, k): return max(prof[k], 3.6 - z * tn, 3.45 - (H - z) * tn)
    bm = bmesh.new()
    G['helix_surface'](bm, P, 0.0, H, N, rfun); G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, H, N, eps)
    assert len(bot) == N and len(top) == N
    specs = [lambda j: (3.75, 0.0), lambda j: (Rf - 0.4, 0.0), lambda j: (Rf, 0.4), lambda j: (Rf, tf), lambda j: (Rb + 0.6, tf),
             lambda j: (Rb, tf + 0.6), lambda j: (Rb, H - 0.3), lambda j: (Rb - 0.3, H)]
    last = G['add_rings'](bm, bot, specs, N)
    for j in range(N):
        bm.faces.new((last[j], last[(j + 1) % N], top[(j + 1) % N], top[j]))
    parts = [to_obj(bm, "tnut", m_zinc())]
    for k in range(4):
        pr = extrude2d([(-1.6, 0.0), (1.6, 0.0), (1.6, tf + 4.4), (0.0, tf + 6.4), (-1.6, tf + 4.4)], [], Rf - 1.2, Rf, "prong", m_zinc())
        remap(pr, UVW_X); xform(pr, rot=(0, 0, pi / 4 + k * pi / 2)); parts.append(pr)
    o = join(parts, "tnut")
    return finish_obj(o, 30)

def run_tnut(entries, emit):
    slug = "cabinet-tee-nut-1-4-20"
    if ARGS and not any(a in slug for a in ARGS): return
    G['clear_scene_objects'](); o = build_tnut()
    emit(slug, o, {
        "name": "1/4\"-20 four-prong tee nut", "family": "Threaded inserts", "standard": "1/4\"-20 UNC internal thread (60° unified form), 4-prong T-nut",
        "key": "1/4\"-20 · Ø19 mm (3/4\") flange · Ø7.75 barrel · 11.1 mm tall · 5/16\" drill",
        "keywords": "tee nut t-nut t nut 1/4-20 four prong hammer in insert wood furniture leg leveler",
        "summary": "Zinc-plated steel tee nut for wood: a 3/4\" flange with four prongs that bite into the board, a 0.305\" barrel that hammers into a 5/16\" hole, and a true helical 1/4\"-20 UNC thread inside.",
        "specs": [["Thread", "1/4\"-20 UNC (Ø6.35 × 1.27 mm)"], ["Flange", "Ø19.05 mm (3/4\") × 1.2 mm"], ["Barrel", "Ø7.75 mm (0.305\")"],
                  ["Overall height", "11.1 mm (7/16\")"], ["Prongs", "4, ≈6.4 mm"], ["Drill", "5/16\" (7.9 mm)"], ["Material", "Steel, zinc plated"],
                  ["Origin", "Thread axis at the flange underside; barrel toward +Z"]],
        "orbit": "30deg 60deg auto", "sources": TNUT_SRC,
        "reference": "Barrel Ø0.305\", 7/16\" height, 3/4\" base and 5/16\" drill from the cited listing; thread to the 60° unified profile; flange thickness and prong length proportioned."},
        elev=34, azim=-30)

# =====================================================================
# 7. Cabinet leveller (3/8"-16 swivel leveller, 2")
# =====================================================================
LEV_SRC = [{"label": "Lee Valley cabinet leveller feet — 3/8\"-16 thread, 2\"/3\" length, 1 1/2\" metal cowl, nylon pad, integral hex + top slot", "url": "https://www.leevalley.com/en-us/shop/hardware/feet/levellers/40045-cabinet-leveller-feet"}]
def build_leveler():
    d = 9.525; P = 25.4 / 16; N = 64; Lthr = 43.45; s = 14.2875; hh = 6.35
    bm, top, rmaj, rmin = thread_shank(d, P, Lthr, Lthr - 2 * P, N)
    rc = 0.49 * s; t30 = math.tan(math.radians(30)); hr = G['hex_r']
    zb = lambda j: (hr(s, j, N) - rc) * t30
    specs = [lambda j: (rc, Lthr), lambda j: (hr(s, j, N), Lthr + zb(j)), lambda j: (hr(s, j, N), Lthr + hh - zb(j)),
             lambda j: (rc, Lthr + hh), lambda j: (4.2, Lthr + hh), lambda j: (4.2, Lthr + hh + 2.35)]
    G['add_rings'](bm, top, specs, N, close_center=Lthr + hh + 2.35)
    stud = to_obj(bm, "stud", m_zinc())
    xform(stud, rot=(pi, 0, 0)); xform(stud, (0, 0, 62.8))
    try:
        boolean(stud, [box(-6.0, 6.0, -0.8, 0.8, 62.8 - 2.5, 64.0)])
    except Exception as e:
        print("slot boolean failed:", e)
    pad = lathe([(0, 0), (17.5, 0), (18.0, 0.5), (18.0, 3.0), (0, 3.0)], 96, "pad", m_nylon(), solid=True)
    cowl = lathe([(0, 2.8), (19.05, 2.8), (19.05, 4.0), (18.3, 5.6), (15.5, 8.4), (11.0, 10.9), (6.5, 12.0), (0, 12.0)], 96, "cowl", m_zinc(), solid=True)
    o = join([stud, pad, cowl], "leveler")
    return finish_obj(o, 30)

def run_leveler(entries, emit):
    slug = "cabinet-leveler-3-8-16-2in"
    if ARGS and not any(a in slug for a in ARGS): return
    G['clear_scene_objects'](); o = build_leveler()
    emit(slug, o, {
        "name": "Cabinet leveller foot, 3/8\"-16 × 2\"", "family": "Levellers", "standard": "3/8\"-16 UNC swivel leveller (60° unified thread)",
        "key": "3/8\"-16 × 2\" stud · Ø38 mm (1 1/2\") cowl · 9/16\" hex · top slot",
        "keywords": "cabinet leveler leveller foot levelling foot glide swivel 3/8-16 2 inch adjustable foot kitchen cabinet base leveling",
        "summary": "Swivel cabinet leveller: a 2\" zinc-plated 3/8\"-16 stud with a true helical thread, an integral hex just above the cowl and a screwdriver slot on top so it can be "
                   "adjusted from inside the cabinet, on a 1 1/2\" metal cowl with a nylon floor pad.",
        "specs": [["Thread", "3/8\"-16 UNC (Ø9.53 × 1.59 mm)"], ["Stud length above cowl", "50.8 mm (2\")"], ["Cowl", "Ø38.1 mm (1 1/2\") steel"],
                  ["Pad", "Nylon, Ø36 × 3 mm"], ["Hex", "9/16\" across flats"], ["Adjust", "Hex near cowl or top screwdriver slot"],
                  ["Typical use", "Into a 3/8\"-16 tee nut or panel bracket"], ["Origin", "Floor contact, centre of the pad"]],
        "orbit": "20deg 70deg auto", "sources": LEV_SRC,
        "reference": "Thread, 2\" length, 1 1/2\" cowl, nylon pad, integral hex and top slot from the cited listing; hex size (standard 3/8\" nut AF), pad and cowl profile proportioned."},
        elev=20, azim=-30)

# =====================================================================
# 8. Stainless bar pulls + M4 screws
# =====================================================================
PULL_SRC = [
    {"label": "Lee Valley stainless steel bar handles — 96 → 136 mm, 128 → 168 mm, Ø12 mm, 35 mm projection, 10 mm base", "url": "https://www.leevalley.com/en-us/shop/hardware/handles/cabinet/46331-stainless-steel-bar-handles"},
    {"label": "Hettich bar handle 128 mm, Ø12 × 35 mm, stainless — 8 mm thread depth", "url": "https://shop.hettich.com/tn_FR/ProDecor-Griffkollektion/Stilwelt-NEW-MODERN/Stangengriff-Salvia%2C-Bohrabstand-128-mm%2C-L-188-mm%2C-H-35-mm%2C-%C3%B8-12-mm%2C-Edelstahl-geb%C3%BCrstet/p/9071005"},
    {"label": "Bar handle 128 mm, 168 × 35 mm, Ø12, M4 mounting screws", "url": "https://www.dkhardware.com/hafele-15599016-bar-handle-steel-1-3-8-5-1-32-128-6-5-8-168-x-35-mm-m4-cosmopolitan-collection-brushed-nickel--product-8180539.html"},
]
SCREW_SRC = [{"label": "fasten.it — DIN EN ISO 7045 pan head screws (M4: dk 8, k 3.1, PH2)", "url": "https://fasten.it/norms/norm/din_en_iso_7045"}]

def build_pan_screw(L=25):
    P = 0.7; dk = 8.0; k = 3.1; N = 48
    bm, top, rmaj, rmin = thread_shank(4.0, P, L, L - 2 * P, N)
    specs = [lambda j: (dk / 2 - 0.25, L), lambda j: (dk / 2, L + 0.25), lambda j: (dk / 2, L + k * 0.45),
             lambda j: (dk / 2 - 0.35, L + k * 0.78), lambda j: (dk / 2 - 0.9, L + k * 0.95), lambda j: (dk / 2 - 1.5, L + k)]
    G['add_rings'](bm, top, specs, N, close_center=L + k)
    for v in bm.verts: v.co.z -= L
    o = to_obj(bm, "screw", m_ss())
    cone = lathe([(0, k - 2.4), (1.25, k - 0.6), (1.25, k + 1.0), (0, k + 1.0)], 24, "pcone", m_ss(), solid=True)
    boolean(o, [box(-0.5, 0.5, -2.2, 2.2, k - 1.9, k + 1.0), box(-2.2, 2.2, -0.5, 0.5, k - 1.9, k + 1.0), cone])
    return finish_obj(o, 30)

def build_pull(cc, Ltot, panel=19.0, screw_L=25):
    bar = lathe([(0, 0), (4.6, 0), (5.6, 0.35), (6.0, 1.2), (6.0, Ltot - 1.2), (5.6, Ltot - 0.35), (4.6, Ltot), (0, Ltot)], 48, "bar", m_ss(), solid=True)
    xform(bar, rot=(0, pi / 2, 0)); xform(bar, (-Ltot / 2, 0, 29.0))
    parts = [bar]
    for sx in (-1, 1):
        post = lathe([(0, 8.95), (1.65, 8.0), (1.65, 0.0), (4.6, 0.0), (5.0, 0.4), (5.0, 29.0), (0, 29.0)], 40, "post", m_ss(), solid=True)
        xform(post, (sx * cc / 2, 0, 0)); parts.append(post)
        if screw_L:
            sc = build_pan_screw(screw_L)
            xform(sc, rot=(pi, 0, 0)); xform(sc, (sx * cc / 2, 0, -panel)); parts.append(sc)
    o = join(parts, "pull")
    return finish_obj(o, 30)

def run_pulls(entries, emit):
    for cc, Ltot in ((96, 136), (128, 168)):
        slug = f"cabinet-bar-pull-{cc}mm"
        if ARGS and not any(a in slug for a in ARGS): continue
        G['clear_scene_objects'](); o = build_pull(cc, Ltot)
        emit(slug, o, {
            "name": f"Stainless bar pull, {cc} mm centres, with M4 screws", "family": "Cabinet pulls", "standard": "32 mm-system hole centres; M4 mounting thread",
            "key": f"{cc} mm centres · {Ltot} × 35 mm · Ø12 bar · 2 × M4 × 25",
            "keywords": f"bar pull cabinet handle drawer pull t bar {cc}mm centres {Ltot}mm stainless steel kitchen handle m4 screw",
            "summary": f"Brushed stainless bar pull: a Ø12 mm bar {Ltot} mm long with eased ends on two Ø10 mm posts at {cc} mm centres, 35 mm projection, each post tapped M4 "
                       f"8 mm deep. Includes two M4 × 25 pan-head screws positioned as installed through a 19 mm door or drawer front (the front itself is not modelled).",
            "specs": [["Hole centres", f"{cc} mm"], ["Overall length", f"{Ltot} mm"], ["Bar", "Ø12 mm"], ["Projection", "35 mm"],
                      ["Posts", "Ø10 mm"], ["Mounting thread", "M4, 8 mm deep (Ø3.3 tap drill shown)"], ["Screws", "2 × ISO 7045 M4 × 25 pan head, PH2"],
                      ["Front thickness", "19 mm (for 25 mm screws)"], ["Material", "Brushed stainless steel"], ["Origin", "Mounting face, midway between the posts"]],
            "orbit": "20deg 65deg auto", "sources": PULL_SRC + SCREW_SRC,
            "reference": "Centres, length, Ø12 bar, 35 mm projection and 10 mm posts from Lee Valley; 8 mm thread depth from Hettich; M4 from the cited listing; screw head per ISO 7045."},
            elev=28, azim=-32)
    slug = "cabinet-pull-screw-m4x25"
    if not ARGS or any(a in slug for a in ARGS):
        G['clear_scene_objects'](); o = build_pan_screw(25)
        emit(slug, o, {
            "name": "M4 × 25 pan head screw (pull / knob screw)", "family": "Cabinet pulls", "standard": "ISO 7045 (cross recess H, PH2)",
            "key": "M4 × 0.7 · 25 mm · Ø8 × 3.1 mm head · PH2",
            "keywords": "m4 x 25 pan head screw handle screw pull screw knob screw iso 7045 din 7985 phillips cabinet",
            "summary": "Stainless M4 × 25 pan head screw with a PH2 cross recess, the standard fixing for cabinet pulls through a 19 mm front; true ISO 68-1 helical thread.",
            "specs": [["Thread", "M4 × 0.7"], ["Length", "25 mm"], ["Head", "Ø8.0 × 3.1 mm"], ["Recess", "PH2"], ["Material", "A2 stainless"],
                      ["Origin", "Underside of head (bearing face); thread toward -Z"]],
            "orbit": "0deg 80deg auto", "sources": SCREW_SRC,
            "reference": "Head dk 8 / k 3.1 and PH2 from the ISO 7045 table; thread to ISO 68-1."},
            rest="side", elev=20, azim=-30)

# =====================================================================
try:
    t0 = time.time(); G['gpu_setup']()
    entries = []; errors = {}; nm = {}
    def emit(slug, o, ent, **rk):
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        tris = G['tri_count'](o); nm[slug] = nonmanifold(o)
        render(o, os.path.join(ROOT, "thumbs", slug + ".jpg"), **rk)
        e = {"slug": slug}; e.update(ent)
        e.update({"category": "Hardware", "tris": tris, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg"})
        order = ["slug", "name", "family", "standard", "category", "key", "keywords", "summary", "specs", "tris", "glb", "thumb", "orbit", "sources", "reference"]
        entries.append({k: e[k] for k in order if k in e})
        print("DONE", slug, tris, "nonmanifold", nm[slug], flush=True)
    for fn in (run_hinges, run_slides, run_pins, run_cam, run_dowels, run_tnut, run_leveler, run_pulls):
        try:
            fn(entries, emit)
        except Exception:
            errors[fn.__name__] = traceback.format_exc(); print(errors[fn.__name__], flush=True)
    cat = os.path.join(ROOT, "catalog", NAME + ".json")
    if ARGS and os.path.exists(cat):
        old = {e['slug']: e for e in json.load(open(cat, encoding="utf-8"))}
        for e in entries: old[e['slug']] = e
        entries = list(old.values())
    G['save_catalog'](NAME, entries)
    G['mark_done'](NAME, {"ok": not errors, "count": len(entries), "secs": round(time.time() - t0), "nonmanifold": nm,
                          "tris": {e['slug']: e['tris'] for e in entries}, "errors": errors})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
    raise
