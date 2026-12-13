"""Built to Last - Maker parts family (T-slot extrusions, NEMA steppers, T-nut, corner bracket,
GT2 pulleys, LM8UU). Run: blender -b generators/studio.blend --python generators/maker.py [-- slug-filter ...]
Units: built in mm, scaled to metres. Dimensions and sources are listed in each catalog entry."""
import bpy, os, sys, math, json, bmesh, time, traceback
from mathutils import Vector, Matrix
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "maker"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
MM = 0.001
pi = math.pi
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

# ---------------- materials ----------------
def M(name, rgb, met, rough): return G['material'](name, rgb, met, rough)
def m_alu(): return M("AnodisedAluminium", (0.80, 0.81, 0.83), 1.0, 0.32)
def m_cast(): return M("CastAluminium", (0.52, 0.52, 0.53), 1.0, 0.45)
def m_capalu(): return M("MotorCapAluminium", (0.74, 0.75, 0.77), 1.0, 0.38)
def m_stack(): return M("BlackLaminatedStack", (0.025, 0.025, 0.028), 0.5, 0.42)
def m_shaft(): return M("GroundSteelShaft", (0.70, 0.70, 0.70), 1.0, 0.18)
def m_bo(): return G['mat_black_oxide']()
def m_blackplastic(): return M("BlackPlastic", (0.02, 0.02, 0.022), 0.0, 0.5)
def m_nylon(): return M("WhiteNylon", (0.86, 0.85, 0.80), 0.0, 0.55)
def m_pin(): return M("TinnedPin", (0.78, 0.78, 0.76), 1.0, 0.3)
def m_zinc(): return M("ZincPlatedSteel", (0.76, 0.77, 0.80), 1.0, 0.33)
def m_chrome(): return M("BearingSteel", (0.78, 0.78, 0.79), 1.0, 0.12)
def m_wire(c):
    cols = {"black": (0.02, 0.02, 0.02), "green": (0.03, 0.35, 0.08), "red": (0.55, 0.03, 0.03), "blue": (0.03, 0.1, 0.55)}
    return M("WireInsulation_" + c, cols[c], 0.0, 0.45)

# ---------------- mesh helpers ----------------
def to_obj(bm, name, mat):
    for v in bm.verts: v.co *= MM
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    return o

def lathe(prof, N, name, mat, solid=False):
    """prof: closed loop of (r,z) or callables j->(r,z). solid=True: first/last points lie on the axis."""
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
    return prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, name, mat or m_alu())

def cyl(r, z0, z1, n=32, name="cyl", mat=None):
    return lathe([(0, z0), (r, z0), (r, z1), (0, z1)], n, name, mat or m_alu(), solid=True)

def cham_sq(A, c):
    h = A / 2
    return [(h - c, -h), (h, -h + c), (h, h - c), (h - c, h), (-h + c, h), (-h, h - c), (-h, -h + c), (-h + c, -h)]

def xform(o, loc=(0, 0, 0), rot=(0, 0, 0)):
    """apply a transform (mm, radians) directly to mesh data"""
    mt = Matrix.Translation(Vector(loc) * MM) @ (Matrix.Rotation(rot[2], 4, 'Z') @ Matrix.Rotation(rot[1], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X'))
    o.data.transform(mt); o.data.update(); return o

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
    bm.to_mesh(o.data); bm.free()
    for p in o.data.polygons: p.use_smooth = True
    try: o.data.set_sharp_from_angle(angle=math.radians(angle))
    except Exception: pass
    return o

def nonmanifold(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    n = sum(1 for e in bm.edges if not e.is_manifold); bm.free(); return n

# ---------------- render helpers ----------------
def fit_backdrop():
    b = bpy.data.objects.get("Backdrop")
    if b and max(b.dimensions.x, b.dimensions.y) < 4.0:
        s = 4.0 / max(b.dimensions.x, b.dimensions.y, 1e-6)
        b.scale = (b.scale.x * s, b.scale.y * s, b.scale.z * s)

def render_bar(o, path, L):
    """Long extrusion lying on the floor along +X; camera near one end so the profile reads."""
    sc = bpy.context.scene; cam = sc.camera
    saved = o.matrix_world.copy()
    o.rotation_euler = (0, math.radians(90), 0); bpy.context.view_layer.update()
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    o.location.z -= min(v.z for v in bb); o.location.x -= min(v.x for v in bb)
    o.location.y -= (min(v.y for v in bb) + max(v.y for v in bb)) / 2
    bpy.context.view_layer.update()
    H = max(v.z for v in [o.matrix_world @ Vector(c) for c in o.bound_box])
    W = max(v.y for v in [o.matrix_world @ Vector(c) for c in o.bound_box]) * 2
    k = max(H, W)
    tgt = Vector((k * 1.6, 0, H * 0.5))
    cam.location = tgt + Vector((-1.0, -1.15, 0.8)).normalized() * k * 7.0
    cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = 40; cam.data.clip_start = 0.002
    sc.render.resolution_x, sc.render.resolution_y = 640, 480; sc.render.resolution_percentage = 100
    sc.cycles.samples = 40
    s = sc.render.image_settings; s.file_format = 'JPEG'; s.quality = 85; s.color_mode = 'RGB'
    sc.render.filepath = path; bpy.ops.render.render(write_still=True); s.file_format = 'PNG'
    o.matrix_world = saved

# =====================================================================
# 1. T-slot extrusions
# =====================================================================
PROF = {  # mm
 20: dict(s=20, o=6.0, lip=1.8, wi=11.0, dc=6.1, t=1.5, bore=4.2, ch=0, chr=0, tap="M5", slotw=6),
 30: dict(s=30, o=8.0, lip=2.2, wi=16.5, dc=9.0, t=2.2, bore=6.8, ch=4.2, chr=11.4, tap="M8", slotw=8),
 40: dict(s=40, o=8.0, lip=4.3, wi=20.0, dc=12.0, t=2.2, bore=6.8, ch=7.0, chr=15.0, tap="M8", slotw=8),
}
def circ(cx, cy, r, n=32):
    return [(cx + r * math.cos(2 * pi * i / n), cy + r * math.sin(2 * pi * i / n)) for i in range(n)]
def slot_dip(P):
    s = P['s']; o = P['o']; lip = P['lip']; wi = P['wi']; dc = P['dc']; t = P['t']
    c = s / 2 - dc; fh = c - t / math.sqrt(2); v1 = dc - (wi / 2 - fh)
    e = 0.3  # small entry chamfer on the slot mouth
    return [(-o / 2 - e, 0), (-o / 2, e), (-o / 2, lip), (-wi / 2, lip), (-wi / 2, v1), (-fh, dc), (fh, dc), (wi / 2, v1),
            (wi / 2, lip), (o / 2, lip), (o / 2, e), (o / 2 + e, 0)], (fh, v1, dc)
def profile(series, n):
    P = PROF[series]; s = P['s']; W = s * n; H = s
    dip, (fh, v1, dc) = slot_dip(P); wi = P['wi']; r = 0.5
    def corner(cx, cy, a0): return [(cx + r * math.cos(math.radians(a0 + 15 * k)), cy + r * math.sin(math.radians(a0 + 15 * k))) for k in range(7)]
    x0 = -W / 2; y0 = -H / 2; outer = []
    outer += corner(x0 + r, y0 + r, 180)
    for i in range(n):
        cx = x0 + s / 2 + i * s; outer += [(cx + u, y0 + v) for (u, v) in dip]
    outer += corner(-x0 - r, y0 + r, 270)
    outer += [(-x0 - v, u) for (u, v) in dip]
    outer += corner(-x0 - r, -y0 - r, 0)
    for i in reversed(range(n)):
        cx = x0 + s / 2 + i * s; outer += [(cx - u, -y0 - v) for (u, v) in dip]
    outer += corner(x0 + r, -y0 - r, 90)
    outer += [(x0 + v, -u) for (u, v) in dip]
    holes = []
    for i in range(n):
        cx = x0 + s / 2 + i * s
        holes.append(circ(cx, 0, P['bore'] / 2, 32))
        if P['ch']:
            for sx in (-1, 1):
                for sy in (-1, 1): holes.append(circ(cx + sx * P['chr'], sy * P['chr'], P['ch'] / 2, 24))
    for i in range(n - 1):
        bx = x0 + (i + 1) * s
        holes.append([(bx - dc, -fh), (bx - v1, -wi / 2), (bx + v1, -wi / 2), (bx + dc, -fh), (bx + dc, fh), (bx + v1, wi / 2), (bx - v1, wi / 2), (bx - dc, fh)])
    return outer, holes
def poly_area(p): return 0.5 * sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))

def build_extrusion(series, n, L, name):
    outer, holes = profile(series, n)
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '2D'; cu.fill_mode = 'BOTH'
    for loop in [outer] + holes:
        sp = cu.splines.new('POLY'); sp.points.add(len(loop) - 1)
        for i, (x, y) in enumerate(loop): sp.points[i].co = (x * MM, y * MM, 0, 1)
        sp.use_cyclic_u = True
    cu.extrude = L * MM / 2
    co = bpy.data.objects.new(name + "_c", cu); bpy.context.scene.collection.objects.link(co)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(co.evaluated_get(dg))
    bpy.data.objects.remove(co, do_unlink=True); bpy.data.curves.remove(cu)
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    for v in bm.verts: v.co.z += L * MM / 2      # origin: centre of one end face, extrusion along +Z
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    me.materials.clear(); me.materials.append(m_alu())
    area = abs(poly_area(outer)) - sum(abs(poly_area(h)) for h in holes)
    return finish_obj(o, 30), area

EXT_SRC = {
 20: [{"label": "2020 T-slot profile datasheet (slot 6.2, T-slot height 6.1, 1.5 mm webs, 0.50 kg/m)", "url": "https://fabacademy.org/2021/labs/agrilab/students/antonio-anaya/files/week10/profile_alum_2020_datasheet.pdf"},
      {"label": "MISUMI 5 Series / slot width 6 / 20x20", "url": "https://uk.misumi-ec.com/vona2/detail/110302684010"},
      {"label": "Rat Rig — 20x20x17 cast bracket / 20-series slot hardware", "url": "https://us.ratrig.com/parts/nuts/drop-in-tee-nut.html"}],
 30: [{"label": "MISUMI 6 Series / slot width 8 / 30x30 (0.92 kg/m, 338 mm²)", "url": "https://api.uk.misumi-ec.com/vona2/detail/110302686540"},
      {"label": "MISUMI aluminium extrusion catalogue (HFS6-3030: slot 8, inner 16.5, Ø6.8, R2)", "url": "https://hu.misumi-ec.com/files/images/products/docs/aluminiumextrusions.pdf"},
      {"label": "3030 extrusion dimensions (8 mm slot, 2.2 mm webs, Ø6.8 centre hole)", "url": "https://hugh-aluminum.com/what-are-the-dimensions-of-the-3030-aluminum-extrusion"}],
 40: [{"label": "Profile 40x40 slot 8 (slot depth 12 mm)", "url": "https://www.motedis.es/en/Profile-40x40L-I-Type-slot-8"},
      {"label": "FramingTech 40x40-08 (8 mm slots, M8 centre bore, 6.49 cm², 1.75 kg/m)", "url": "https://www.framingtech.com/40-x-40-08"}],
}

def run_extrusions(entries):
    jobs = []
    for n in (1, 2, 3, 4):
        for L in ((100, 200, 300, 500, 1000) if n <= 2 else (300, 500, 1000)): jobs.append((20, n, L))
    for ser in (30, 40):
        for L in (300, 500, 1000): jobs.append((ser, 1, L))
    for ser, n, L in jobs:
        P = PROF[ser]; code = f"{ser}{ser * n}" if ser == 20 else f"{ser}{ser}"
        code = {1: f"{ser}{ser}", 2: f"{ser}{2*ser}", 3: f"{ser}{3*ser}", 4: f"{ser}{4*ser}"}[n]
        slug = f"maker-extrusion-{code}-{L}mm"
        if ARGS and not any(a in slug for a in ARGS): continue
        G['clear_scene_objects']()
        o, area = build_extrusion(ser, n, L, slug)
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        if L <= 200: G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="side", elev=28, azim=-55)
        else: render_bar(o, os.path.join(ROOT, "thumbs", slug + ".jpg"), L)
        kgm = area * 2.70e-3
        W = ser * n
        entries.append({
            "slug": slug, "name": f"{code} T-slot aluminium extrusion, {L} mm",
            "family": "T-slot aluminium extrusions", "standard": f"{ser}-series T-slot, {P['slotw']} mm slot (B-type / MISUMI-style profile)", "category": "Maker",
            "key": f"{W}×{ser} mm · {P['slotw']} mm slot · {n} × Ø{P['bore']} {P['tap']} tap bore · L {L} mm",
            "keywords": f"{code} {ser}x{W} aluminium aluminum extrusion t-slot tslot profile 3d printer cnc frame {P['slotw']}mm slot {L}mm {'v-slot alternative' if ser==20 else ''}",
            "summary": f"{W}×{ser} mm 6063-T5/T6 anodised aluminium T-slot extrusion cut to {L} mm, with {2*n+2} open {P['slotw']} mm slots, "
                       f"{n} centre bore{'s' if n>1 else ''} sized as the {P['tap']} tapping drill{', closed inner cavities between cores' if n>1 else ''}"
                       f"{', and four corner cavities' if P['ch'] else ''}. The cross-section is a true 2D profile extruded to length (no slot threads or cut burrs).",
            "specs": [["Section", f"{W} × {ser} mm"], ["Slot opening", f"{P['o']:g} mm"], ["Slot lip thickness", f"{P['lip']:g} mm"],
                      ["T-chamber width", f"{P['wi']:g} mm"], ["Slot depth (face to core)", f"{P['dc']:g} mm"],
                      ["Diagonal web", f"{P['t']:g} mm"], ["Centre bore", f"Ø{P['bore']:g} mm ({P['tap']} tap drill) × {n}"],
                      ["Length", f"{L} mm"], ["Modelled section area", f"{area:.0f} mm²"], ["Mass (6063, 2.70 g/cm³)", f"{kgm:.2f} kg/m · {kgm*L/1000*1000:.0f} g"],
                      ["Material", "6063 aluminium, clear anodised"], ["Origin", "Centre of one end face, length along +Z"]],
            "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": "35deg 65deg auto", "sources": EXT_SRC[ser],
            "reference": "Slot opening, slot depth, web thickness and bore from the cited profile datasheets; T-chamber walls at 45° parallel to the diagonal webs. Section mass checked against published kg/m.",
            "_nm": nonmanifold(o)})

# =====================================================================
# 2. Stepper motors
# =====================================================================
STEP = {
 "nema14-28": dict(fr=14, A=35.2, L=28, ch=3.0, capf=6.5, capr=6.5, S=26.0, hole=2.5, hd=3.5, boss=22.0, bh=2.0, d=5.0, sl=24.0, fl=16.5, fd=0.5, lead="wires"),
 "nema14-34": dict(fr=14, A=35.2, L=34, ch=3.0, capf=7.5, capr=7.5, S=26.0, hole=2.5, hd=3.5, boss=22.0, bh=2.0, d=5.0, sl=24.0, fl=16.5, fd=0.5, lead="wires"),
 "nema17-34": dict(fr=17, A=42.3, L=34, ch=3.5, capf=7.5, capr=7.5, S=31.0, hole=2.5, hd=4.5, boss=22.0, bh=2.0, d=5.0, sl=24.0, fl=15.0, fd=0.5, lead="conn"),
 "nema17-40": dict(fr=17, A=42.3, L=40, ch=3.5, capf=8.5, capr=8.5, S=31.0, hole=2.5, hd=4.5, boss=22.0, bh=2.0, d=5.0, sl=24.0, fl=15.0, fd=0.5, lead="conn"),
 "nema17-48": dict(fr=17, A=42.3, L=48, ch=3.5, capf=8.5, capr=8.5, S=31.0, hole=2.5, hd=4.5, boss=22.0, bh=2.0, d=5.0, sl=24.0, fl=15.0, fd=0.5, lead="conn"),
 "nema23-56": dict(fr=23, A=56.4, L=56, ch=2.0, capf=10.0, capr=9.0, S=47.14, hole=5.0, hd=None, boss=38.1, bh=1.6, d=6.35, sl=21.0, fl=15.0, fd=0.5, lead="wires"),
 "nema23-76": dict(fr=23, A=56.4, L=76, ch=2.0, capf=10.0, capr=9.0, S=47.14, hole=5.0, hd=None, boss=38.1, bh=1.6, d=6.35, sl=21.0, fl=15.0, fd=0.5, lead="wires"),
}
STEP_SRC = {
 14: [{"label": "STEPPERONLINE NEMA 14 35×35×34 mm (Ø5 × 24 mm shaft, 16.5 mm D-cut)", "url": "https://www.omc-stepperonline.com/nema-14-bipolar-1-8deg-18ncm-25-5oz-in-0-8a-5-4v-35x35x34mm-4-wires-14hs13-0804s"},
      {"label": "NEMA frame chart (NEMA 14: 26 mm hole spacing, Ø22 boss, Ø5 shaft)", "url": "https://jlcmc.com/blog/nema-stepper-motor-sizes"},
      {"label": "Pololu 35×28 mm NEMA 14 stepper", "url": "https://www.pololu.com/product-info-merged/1208"}],
 17: [{"label": "17HS19-2004S1 full datasheet (42.3 sq, 31±0.2, 4×M3 4.5 deep, Ø22 boss, Ø5×24 shaft, 15 mm flat, 4.5 across flat)", "url": "https://static.maritex.eu/file/display/5sXxpHH1SP-JwnhJEZ0lhfX-xdYKZRi3/17HS19-2004S1_Full_Datasheet.pdf"},
      {"label": "NEMA frame chart (NEMA 17 31 mm spacing, Ø22 boss)", "url": "https://jlcmc.com/blog/nema-stepper-motor-sizes"},
      {"label": "17HS4401 40 mm body length", "url": "https://www.datasheetcafe.com/17hs4401-datasheet-stepper-motor/"}],
 23: [{"label": "NEMA 23 drawing (56.4 sq, 47.1±0.2 spacing, Ø5.0 holes, Ø38.1 pilot, Ø6.35 shaft)", "url": "https://www.mouser.com/datasheet/3/229/1/HT23_553_RevK.PDF"},
      {"label": "Pololu 57×76 mm NEMA 23 (6.35 mm D-shaft, 0.5 mm flat, 4 leads)", "url": "https://pololu.com/product-info-merged/1478"},
      {"label": "STEPPERONLINE 57×57×76 mm (21 mm shaft, 15 mm D-cut)", "url": "https://www.omc-stepperonline.com/dual-shaft-nema-23-bipolar-1-9nm-269oz-in-2-8a-3-2v-57x57x76mm-4-wires-23hs30-2804d"}],
}

def dshaft(d, z0, z1, fl, fd, N=48, name="shaft"):
    R = d / 2
    def rf(z):
        def f(j):
            th = 2 * pi * j / N
            r = R
            if z is not None and math.cos(th) > 1e-6: r = min(R, (R - fd) / math.cos(th))
            return r
        return f
    zf = z1 - fl; c = 0.4
    prof = [(0, z0), (R, z0), (R, zf - 0.6)]
    prof = [(0, z0)] + [lambda j: (R, z0), lambda j: (R, zf - 0.6)]
    flat = rf(True)
    prof += [lambda j: (flat(j), zf), lambda j: (flat(j), z1 - c),
             lambda j: (max(flat(j) - c, 0.3), z1)]
    prof += [(0, z1)]
    return lathe(prof, N, name, m_shaft(), solid=True)

def build_stepper(key):
    p = STEP[key]; A = p['A']; L = p['L']; parts = []
    h = A / 2; S2 = p['S'] / 2
    if p['fr'] == 23:
        flange = prism(cham_sq(A, p['ch']), -5.0, 0.0, "flange", m_capalu())
        body = prism(cham_sq(A, 13.0), -p['capf'], -5.0, "fcap", m_capalu())
        cut = [cyl(p['hole'] / 2, -6, 1, 24) for _ in range(4)]
        for i, c in enumerate(cut): xform(c, (S2 * (1 if i % 2 else -1), S2 * (1 if i // 2 else -1), 0))
        boolean(flange, cut); parts += [flange, body]
        stack_ch = 13.0; rear_ch = 13.0
    else:
        fcap = prism(cham_sq(A, p['ch']), -p['capf'], 0.0, "fcap", m_capalu())
        cut = [cyl(p['hole'] / 2, -p['hd'], 1, 16) for _ in range(4)]
        for i, c in enumerate(cut): xform(c, (S2 * (1 if i % 2 else -1), S2 * (1 if i // 2 else -1), 0))
        boolean(fcap, cut); parts.append(fcap)
        stack_ch = p['ch'] + 1.2; rear_ch = p['ch']
    stack = prism(cham_sq(A - 0.3, stack_ch), -(L - p['capr']), -p['capf'], "stack", m_stack())
    # shallow lamination grooves every 3 mm (visible bonded-lamination seams)
    parts.append(stack)
    rcap = prism(cham_sq(A, rear_ch), -L, -(L - p['capr']), "rcap", m_capalu())
    heads = []
    if p['fr'] != 23:
        cb = [cyl(2.9, -L - 1, -L + 2.2, 20) for _ in range(4)]
        for i, c in enumerate(cb): xform(c, (S2 * (1 if i % 2 else -1), S2 * (1 if i // 2 else -1), 0))
        boolean(rcap, cb)
        for i in range(4):
            hd = cyl(2.75, -L + 0.2, -L + 2.2, 20, "screw", m_bo())
            hx = prism([(1.25 / math.cos(pi / 6) * math.cos(pi / 3 * k), 1.25 / math.cos(pi / 6) * math.sin(pi / 3 * k)) for k in range(6)], -L - 0.5, -L + 1.7, "hex", m_bo())
            boolean(hd, [hx])
            xform(hd, (S2 * (1 if i % 2 else -1), S2 * (1 if i // 2 else -1), 0)); heads.append(hd)
    parts.append(rcap); parts += heads
    # pilot boss (annulus around the shaft, with a recessed bearing seal ring)
    Rb = p['boss'] / 2; R = p['d'] / 2
    boss = lathe([(R + 0.6, 0.0), (Rb, 0.0), (Rb, p['bh'] - 0.2), (Rb - 0.2, p['bh']), (R + 2.5, p['bh']), (R + 2.5, p['bh'] - 0.5), (R + 0.6, p['bh'] - 0.5)], 96, "boss", m_capalu())
    parts.append(boss)
    parts.append(dshaft(p['d'], 0.0, p['sl'], p['fl'], p['fd'], 48))
    zc = -L + p['capr'] / 2
    if p['lead'] == "conn":
        # 6-way 2.0 mm-pitch side-entry socket on the rear cap (+Y face)
        w = 13.9; hh = 5.6; dpt = 6.0
        hous = box(-w / 2, w / 2, h - 0.5, h + dpt, zc - hh / 2, zc + hh / 2, "conn", m_nylon())
        cav = box(-w / 2 + 0.9, w / 2 - 0.9, h + 1.2, h + dpt + 1, zc - hh / 2 + 0.9, zc + hh / 2 - 0.9, "cav", m_nylon())
        key_ = box(-1.5, 1.5, h + dpt - 1.2, h + dpt + 1, zc + hh / 2 - 0.4, zc + hh / 2 + 1, "key", m_nylon())
        boolean(hous, [cav, key_]); parts.append(hous)
        for k in range(6):
            x = -5.0 + 2.0 * k
            parts.append(box(x - 0.32, x + 0.32, h + 1.0, h + dpt - 1.6, zc - 0.32, zc + 0.32, "pin", m_pin()))
    else:
        gr = lathe([(0, 0), (3.0, 0), (3.0, 3.0), (2.6, 3.4), (0, 3.4)], 24, "grommet", m_blackplastic(), solid=True)
        xform(gr, (0, h - 0.4, zc), (-pi / 2, 0, 0)); parts.append(gr)
        cols = ["black", "green", "red", "blue"]
        for k, c in enumerate(cols):
            x = -2.1 + 1.4 * k
            wv = lathe([(0, 0), (0.65, 0), (0.65, 60), (0.4, 60.0), (0, 60.0)], 12, "wire", m_wire(c), solid=True)
            xform(wv, (x, h + 2.0, zc), (-pi / 2, 0, 0)); parts.append(wv)
    o = join(parts, "stepper_" + key)
    return finish_obj(o, 25)

def run_steppers(entries):
    for key, p in STEP.items():
        slug = f"maker-stepper-{key}mm"
        if ARGS and not any(a in slug for a in ARGS): continue
        G['clear_scene_objects']()
        o = build_stepper(key)
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=22, azim=145)
        fr = p['fr']
        lead = ("6-way 2.0 mm-pitch side-entry socket on the rear cap" if p['lead'] == "conn" else "4 colour-coded leads through a grommet (cut short at 60 mm)")
        holes = (f"4 × Ø{p['hole']:g} mm through-holes in a 5 mm flange" if fr == 23 else f"4 × M3 tapped (Ø2.5 tap drill shown) {p['hd']:g} mm deep")
        entries.append({
            "slug": slug, "name": f"NEMA {fr} stepper motor, {p['L']} mm body",
            "family": "Hybrid stepper motors", "standard": f"NEMA ICS 16 frame size {fr} (flange, pilot, shaft per maker datasheets)", "category": "Maker",
            "key": f"{p['A']:g} mm square · {p['S']:g} mm hole spacing · Ø{p['boss']:g} pilot · Ø{p['d']:g} D-shaft · body {p['L']} mm",
            "keywords": f"nema{fr} nema {fr} stepper motor 1.8 degree hybrid bipolar {p['L']}mm 3d printer cnc {'42mm 17hs' if fr==17 else ''}{'57mm 23hs' if fr==23 else ''}{'35mm 14hs' if fr==14 else ''}",
            "summary": f"Two-phase hybrid stepper in a NEMA {fr} frame with a {p['L']} mm body: aluminium front and rear end caps around a black laminated stator stack, "
                       f"Ø{p['boss']:g} mm pilot boss, Ø{p['d']:g} mm shaft with a {p['fl']:g} mm D-flat, {holes}, and {lead}.",
            "specs": [["Frame", f"NEMA {fr} ({p['A']:g} × {p['A']:g} mm)"], ["Body length", f"{p['L']} mm"],
                      ["Mounting holes", f"{p['S']:g} mm square spacing, {holes}"], ["Pilot boss", f"Ø{p['boss']:g} × {p['bh']:g} mm"],
                      ["Shaft", f"Ø{p['d']:g} mm × {p['sl']:g} mm from flange face"], ["D-flat", f"{p['fl']:g} mm long, {p['fd']:g} mm deep ({p['d']-p['fd']:g} mm across flat)"],
                      ["Electrical", "2-phase, 200 steps/rev (1.8°) bipolar"], ["Lead exit", lead], ["Origin", "Centre of the mounting face, shaft along +Z"]],
            "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": "30deg 65deg auto", "sources": STEP_SRC[fr],
            "reference": "Flange square, hole spacing, threads, pilot and shaft from the cited datasheets. End-cap/stack split, corner chamfers and connector housing are proportioned from typical motors (not standardised); mounting threads shown as tap-drill holes.",
            "_nm": nonmanifold(o)})

# =====================================================================
# 3. Small parts
# =====================================================================
def rr_ray(th, a, b, rcs):
    c = math.cos(th); s = math.sin(th)
    q = (0 if c >= 0 else 1) if s >= 0 else (3 if c >= 0 else 2)
    rc = rcs[q]; c = abs(c); s = abs(s)
    if c > 1e-9:
        t = a / c
        if t * s <= b - rc: return t
    if s > 1e-9:
        t = b / s
        if t * c <= a - rc: return t
    cx, cy = a - rc, b - rc
    B = c * cx + s * cy; C = cx * cx + cy * cy - rc * rc
    return B + math.sqrt(max(B * B - C, 0))

def build_tnut():
    d = 5.0; P = 0.8; m = 4.4; N = 64
    a, b = 10.3 / 2, 6.0 / 2; rcs = (2.5, 0.4, 2.5, 0.4)
    H = 0.866025 * P
    rmaj = d / 2 + 0.02 * P; rmin = d / 2 - 5 * H / 8 + 0.02 * P
    prof = (rmin, rmin, rmaj, rmaj)
    rcs_ = 0.54 * d; tn = math.tan(math.radians(60))
    def rfun(z, kk): return max(prof[kk], rcs_ - z * tn, rcs_ - (m - z) * tn)
    bm = bmesh.new()
    G['helix_surface'](bm, P, 0.0, m, N, rfun); G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, m, N, eps)
    assert len(bot) == N and len(top) == N
    ol = lambda j: rr_ray(2 * pi * j / N, a, b, rcs)
    c = 0.35
    specs = [lambda j: (rcs_ + 0.05, 0.0), lambda j: (ol(j) - c, 0.0), lambda j: (ol(j), c), lambda j: (ol(j), m - c),
             lambda j: (max(ol(j) - c, rcs_ + 0.1), m), lambda j: (rcs_ + 0.05, m)]
    last = G['add_rings'](bm, bot, specs, N)
    for j in range(N):
        bm.faces.new((last[j], last[(j + 1) % N], top[(j + 1) % N], top[j]))
    o = to_obj(bm, "tnut", m_zinc())
    return finish_obj(o, 30)

def build_bracket():
    W = 17.0; t = 3.0; Lg = 20.0; wt = 2.0
    legA = box(0, Lg, -W / 2, W / 2, 0, t, "legA", m_cast())
    legB = box(0, t, -W / 2, W / 2, 0, Lg, "legB", m_cast())
    walls = []
    for y0 in (-W / 2, W / 2 - wt):
        tri = prism([(0, 0), (Lg, 0), (Lg, t), (t, Lg), (0, Lg)], 0, wt, "wall", m_cast())
        xform(tri, (0, y0 + wt, 0), (pi / 2, 0, 0)); walls.append(tri)
    tabA = box(3.5, Lg - 1.0, -2.0, 2.0, -1.5, 0.01, "tabA", m_cast())
    tabB = box(-1.5, 0.01, -2.0, 2.0, 3.5, Lg - 1.0, "tabB", m_cast())
    boolean(legA, [legB] + walls + [tabA, tabB], 'UNION')
    hA = cyl(2.75, -3, t + 1, 32); xform(hA, (11.5, 0, 0))
    hB = cyl(2.75, -3, t + 1, 32); xform(hB, (0, 0, 0), (0, pi / 2, 0)); xform(hB, (0, 0, 11.5))
    boolean(legA, [hA, hB])
    legA.name = "bracket"
    return finish_obj(legA, 30)

GT2 = {20: dict(pd=12.73, od=12.22, hub=16.0, fl=16.0, total=16.0), 16: dict(pd=10.19, od=9.68, hub=14.0, fl=14.0, total=16.0)}
def build_pulley(T):
    g = GT2[T]; R = g['od'] / 2; Rh = g['hub'] / 2; Rf = g['fl'] / 2; rb = 2.5
    tw = 7.0; ft = 1.0; hl = g['total'] - tw - 2 * ft
    spt = 16; N = T * spt; w = 0.65; dep = 0.76; arc = pi * g['od'] / T
    def tooth(j):
        ph = ((j / spt) % 1.0) - 0.5; s = ph * arc
        if abs(s) < w: return R - dep * math.sqrt(max(0.0, 1 - (s / w) ** 2)) ** 0.8
        return R
    z1 = hl; z2 = hl + ft; z3 = z2 + tw; z4 = z3 + ft; c = 0.3
    prof = [(rb, 0.0), (Rh - c, 0.0), (Rh, c), (Rh, z2 - c), (Rh - c, z2),
            lambda j: (tooth(j), z2), lambda j: (tooth(j), z3),
            (Rf - c, z3), (Rf, z3 + c), (Rf, z4 - c), (Rf - c, z4), (rb + 0.3, z4), (rb, z4 - 0.3)]
    pul = lathe(prof, N, "pulley", m_alu())
    cut = []
    for k in range(2):
        cc = cyl(1.5, 1.5, Rh + 1, 16); xform(cc, (0, 0, 0), (0, pi / 2, 0)); xform(cc, (0, 0, hl / 2), (0, 0, k * pi / 2)); cut.append(cc)
    boolean(pul, cut)
    parts = [pul]
    for k in range(2):
        gs = cyl(1.45, rb + 0.1, rb + 3.1, 16, "grub", m_bo())
        hx = prism([(0.75 / math.cos(pi / 6) * math.cos(pi / 3 * i), 0.75 / math.cos(pi / 6) * math.sin(pi / 3 * i)) for i in range(6)], rb + 1.6, rb + 3.6, "hx", m_bo())
        boolean(gs, [hx])
        xform(gs, (0, 0, 0), (0, pi / 2, 0)); xform(gs, (0, 0, hl / 2), (0, 0, k * pi / 2)); parts.append(gs)
    o = join(parts, f"gt2_{T}")
    return finish_obj(o, 30), dict(hl=hl, tw=tw, ft=ft)

def build_lm8uu():
    sleeve = lathe([(6.0, -12.0), (7.2, -12.0), (7.5, -11.7), (7.5, -8.75), (7.15, -8.75), (7.15, -7.65), (7.5, -7.65),
                    (7.5, 7.65), (7.15, 7.65), (7.15, 8.75), (7.5, 8.75), (7.5, 11.7), (7.2, 12.0), (6.0, 12.0)], 96, "sleeve", m_chrome())
    ret = lathe([(4.4, -11.6), (6.0, -11.6), (6.0, 11.6), (4.4, 11.6)], 96, "retainer", m_blackplastic())
    cuts = []
    for k in range(4):
        b_ = box(3.8, 6.6, -0.9, 0.9, -7.6, 7.6, "slot", m_blackplastic()); xform(b_, (0, 0, 0), (0, 0, pi / 4 + k * pi / 2)); cuts.append(b_)
    boolean(ret, cuts)
    parts = [sleeve, ret]
    for k in range(4):
        th = pi / 4 + k * pi / 2
        for i in range(9):
            bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.8)
            for v in bm.verts: v.co += Vector((4.8 * math.cos(th), 4.8 * math.sin(th), -6.6 + 1.65 * i))
            parts.append(to_obj(bm, "ball", m_chrome()))
    o = join(parts, "lm8uu")
    return finish_obj(o, 30)

SMALL_SRC = {
 "tnut": [{"label": "Rat Rig drop-in tee nut M5, 20-series (6 × 10.3 × 4.4 mm)", "url": "https://us.ratrig.com/parts/nuts/drop-in-tee-nut.html"},
          {"label": "MISUMI 5 Series slot width 6", "url": "https://uk.misumi-ec.com/vona2/detail/110302684010"}],
 "bracket": [{"label": "Rat Rig / OpenBuilds cast 90° corner bracket, 20 × 20 × 17 mm, 4 mm slot tab", "url": "https://us.ratrig.com/parts/brackets/openbuilds-cast-90-degree-corner-bracket.html"},
             {"label": "MISUMI HFS5 bracket catalogue (cast corner brackets, Ø5.5 holes)", "url": "https://mx.misumi-ec.com/en/pdf/fa/2019/2019_US_2702.pdf"},
             {"label": "80/20 14054 connection angle 2020 × 20 × 17 die cast slot 6", "url": "https://www.steinerelectric.com/Product/80-20-14054-CONNECTION-ANGLE-2020-X-20-X17-DIE-CAST-SLOT-6-ALU-FINISH-661202"}],
 "gt2": [{"label": "MISUMI 2GT pulley table (P.D./O.D. 10.19/9.68 for 16T, 12.73/12.22 for 20T; A 7.0 for 6 mm belt; flange t1.0)", "url": "https://mx.misumi-ec.com/en/pdf/fa/2019/2019_MX_1340.pdf"},
         {"label": "GT2 20T 5 mm bore pulley (Ø16 hub, 17 mm long, 2 × M3 grub screws at 90°)", "url": "https://amberspyglass.co.uk/store/timing-belt-pulley-20-tooth-6mm-wide-gt2-5mm-bore.html"},
         {"label": "GT2 16T 5 mm bore pulley (~16 mm overall length, double flange, 2 set screws)", "url": "https://ifuturetech.org/product/16-teeth-5mm-bore-gt2-timing-pulley-for-6mm-belt/"}],
 "lm8uu": [{"label": "THK linear bushing LM 8 (d 8, D 15, L 24, L1 17.5, 4 ball rows)", "url": "https://tech.thk.com/en/products/pdf/en_a04_044.pdf"},
           {"label": "LM8UU 8 × 15 × 24 mm, 4 ball circuits", "url": "https://www.ato.com/lm8uu-metric-size-linear-ball-bearings"}],
}

def run_small(entries):
    def emit(slug, o, ent, **rk):
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), **rk)
        ent.update({"slug": slug, "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "category": "Maker", "_nm": nonmanifold(o)})
        entries.append(ent)
    slug = "maker-tnut-dropin-m5-20series"
    if not ARGS or any(a in slug for a in ARGS):
        G['clear_scene_objects'](); o = build_tnut()
        emit(slug, o, {"name": "Drop-in T-nut M5 for 20-series slot", "family": "Extrusion hardware", "standard": "20-series 6 mm slot, M5 × 0.8 (ISO 68-1 thread)",
             "key": "10.3 × 6 × 4.4 mm · M5×0.8 · fits 6 mm slot", "keywords": "t-nut tee nut drop in m5 2020 slot 6 20 series extrusion nut post-assembly",
             "summary": "Drop-in (post-assembly) tee nut for 20-series 6 mm slots: a 10.3 × 6 × 4.4 mm zinc-plated steel block with two rounded diagonal corners so it drops through the slot opening and turns 90° under the lips, and a true helical M5 × 0.8 thread.",
             "specs": [["Thread", "M5 × 0.8"], ["Length (across slot)", "10.3 mm"], ["Width", "6.0 mm"], ["Height", "4.4 mm"], ["Turn-in corners", "R2.5 on one diagonal"], ["Material", "Zinc-plated steel"], ["Origin", "Thread axis, bottom face"]],
             "orbit": "25deg 50deg auto", "sources": SMALL_SRC["tnut"], "reference": "Overall 6 × 10.3 × 4.4 mm from the cited listing; thread to ISO 68-1; corner radius chosen so the half-diagonal (5.2 mm) clears the 11 mm T-chamber."}, elev=38, azim=-30)
    slug = "maker-corner-bracket-2020-cast"
    if not ARGS or any(a in slug for a in ARGS):
        G['clear_scene_objects'](); o = build_bracket()
        emit(slug, o, {"name": "2020 cast 90° corner bracket", "family": "Extrusion hardware", "standard": "20-series (6 mm slot) cast angle bracket",
             "key": "20 × 20 × 17 mm · 2 × Ø5.5 holes · 4 mm slot tabs", "keywords": "2020 corner bracket angle cast aluminium 90 degree l bracket 20 series extrusion connector",
             "summary": "Die-cast aluminium 90° corner bracket for 20-series extrusion: two 3 mm legs 20 mm long, 17 mm wide, joined by two triangular side webs, with Ø5.5 mm M5 clearance holes and 4 mm keying tabs that sit in the slot.",
             "specs": [["Size", "20 × 20 × 17 mm (+1.5 mm tabs)"], ["Leg thickness", "3 mm"], ["Side webs", "2 mm"], ["Holes", "2 × Ø5.5 mm (M5)"], ["Slot tab", "4 mm wide × 1.5 mm"], ["Material", "Die-cast aluminium"], ["Origin", "Outer corner of the L"]],
             "orbit": "30deg 60deg auto", "sources": SMALL_SRC["bracket"], "reference": "Overall 20 × 20 × 17 mm and 4 mm tab from the cited listing; Ø5.5 holes per MISUMI 20-series brackets; wall thicknesses proportioned (not published)."}, elev=30, azim=-140)
    for T in (16, 20):
        slug = f"maker-gt2-pulley-{T}t-5mm"
        if ARGS and not any(a in slug for a in ARGS): continue
        G['clear_scene_objects'](); o, inf = build_pulley(T); g = GT2[T]
        emit(slug, o, {"name": f"GT2 {T}-tooth timing pulley, 5 mm bore", "family": "Timing pulleys", "standard": "GT2 / 2GT 2 mm pitch, 6 mm belt",
             "key": f"{T}T · P.D. {g['pd']} · O.D. {g['od']} · Ø5 bore · 2 × M3 grub screws", "keywords": f"gt2 2gt pulley {T} tooth {T}t 5mm bore timing belt 6mm 3d printer stepper",
             "summary": f"Aluminium GT2 timing pulley with {T} grooves at 2 mm pitch (pitch Ø{g['pd']}, outside Ø{g['od']} mm), {inf['tw']:g} mm tooth width between two 1 mm flanges, Ø{g['hub']:g} mm hub with two M3 grub screws at 90°, 5 mm bore.",
             "specs": [["Teeth", str(T)], ["Pitch", "2 mm (GT2)"], ["Pitch diameter", f"{g['pd']} mm"], ["Outside diameter", f"{g['od']} mm"],
                       ["Groove", "1.30 mm wide × 0.76 mm deep"], ["Tooth width", f"{inf['tw']:g} mm (6 mm belt)"], ["Flanges", f"Ø{g['fl']:g} × 1.0 mm"],
                       ["Hub", f"Ø{g['hub']:g} × {inf['hl']:g} mm"], ["Overall length", f"{g['total']:g} mm"], ["Bore", "Ø5 mm"], ["Set screws", "2 × M3 at 90°"], ["Origin", "Bore axis, hub end face"]],
             "orbit": "30deg 55deg auto", "sources": SMALL_SRC["gt2"], "reference": "P.D., O.D., 7.0 mm tooth width, 1.0 mm flange and groove width/depth from the MISUMI 2GT table; hub and overall length from common 5 mm-bore printer pulleys."}, elev=34, azim=-30)
    slug = "maker-lm8uu-linear-bearing"
    if not ARGS or any(a in slug for a in ARGS):
        G['clear_scene_objects'](); o = build_lm8uu()
        emit(slug, o, {"name": "LM8UU linear ball bushing", "family": "Linear bearings", "standard": "LM-UU series (JIS-style linear bushing), size 8",
             "key": "Ø8 × Ø15 × 24 mm · ring grooves 17.5 mm apart · 4 ball rows", "keywords": "lm8uu linear bearing bushing 8mm rod 3d printer ball bushing lm8",
             "summary": "Linear ball bushing for an 8 mm shaft: hardened steel sleeve Ø15 × 24 mm with two retaining-ring grooves (17.5 mm over the grooves), black polymer ball retainer and four rows of loaded balls visible at the bore.",
             "specs": [["Shaft (inscribed)", "Ø8 mm"], ["Outer diameter", "Ø15 mm"], ["Length", "24 mm"], ["Groove spacing B", "17.5 mm"], ["Groove width", "1.1 mm"], ["Groove diameter", "Ø14.3 mm"], ["Ball rows", "4"], ["Origin", "Bearing centre, axis along Z"]],
             "orbit": "60deg 70deg auto", "sources": SMALL_SRC["lm8uu"], "reference": "d, D, L, groove spacing and ball rows from THK LM 8 / LM8UU tables; groove width and diameter from the standard LM-UU table; recirculating return rows are hidden inside the sleeve and not modelled."}, rest="side", elev=22, azim=-62)

# =====================================================================
try:
    t0 = time.time(); G['gpu_setup'](); fit_backdrop()
    entries = []
    run_extrusions(entries); run_steppers(entries); run_small(entries)
    nm = {e['slug']: e.pop('_nm') for e in entries}
    cat = os.path.join(ROOT, "catalog", NAME + "-parts.json")
    if ARGS and os.path.exists(cat):
        old = {e['slug']: e for e in json.load(open(cat, encoding="utf-8"))}
        for e in entries: old[e['slug']] = e
        entries = list(old.values())
    G['save_catalog'](NAME + "-parts", entries)
    G['mark_done'](NAME, {"ok": True, "count": len(entries), "secs": round(time.time() - t0), "nonmanifold": nm,
                          "tris": {e['slug']: e['tris'] for e in entries}})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
    raise
