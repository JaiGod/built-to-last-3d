"""Built to Last - Logistics family (run in background Blender: blender -b studio.blend --python logistics.py).

Models (all built in millimetres, scaled to metres):
  ISO 668 freight containers 1CC (20 ft), 1AA (40 ft), 1AAA (40 ft high cube)
  55 US gal (208 L) UN 1A1 tight-head steel drum
  5 US gal HDPE open-head pail with wire bail and lid
  1000 L IBC tote (galvanised cage, steel pallet, DN50 valve, 150 mm fill cap)
  VDA 4500 RL-KLT 3147 / 4147 / 6147 / 6280 small load carriers
Sources are listed per model in the catalog entries.
"""
import bpy, os, sys, math, json, bmesh, traceback
from mathutils import Vector

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "logistics"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
CUR = [0]          # current material index for new faces

# ------------------------------------------------------------------ primitives
def _mark(fs):
    for f in fs: f.material_index = CUR[0]

def box(bm, x0, x1, y0, y1, z0, z1):
    x0, x1 = min(x0, x1), max(x0, x1); y0, y1 = min(y0, y1), max(y0, y1); z0, z1 = min(z0, z1), max(z0, z1)
    c = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    v = [bm.verts.new(p) for p in c]
    F = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    _mark([bm.faces.new([v[i] for i in f]) for f in F])

def P3(axis, u, v, a):
    if axis == 'z': return (u, v, a)
    if axis == 'x': return (a, u, v)
    return (u, a, v)

def prism(bm, pts, axis, a0, a1):
    b = [bm.verts.new(P3(axis, u, v, a0)) for u, v in pts]
    t = [bm.verts.new(P3(axis, u, v, a1)) for u, v in pts]
    n = len(pts); fs = [bm.faces.new(b), bm.faces.new(list(reversed(t)))]
    for i in range(n):
        j = (i + 1) % n; fs.append(bm.faces.new((b[i], b[j], t[j], t[i])))
    _mark(fs)

def stadium_pts(cu, cv, length, width, N=8):
    r = width / 2; h = max(0.0, length / 2 - r); pts = []
    for k in range(N + 1):
        th = -math.pi / 2 + math.pi * k / N; pts.append((cu + h + r * math.cos(th), cv + r * math.sin(th)))
    for k in range(N + 1):
        th = math.pi / 2 + math.pi * k / N; pts.append((cu - h + r * math.cos(th), cv + r * math.sin(th)))
    return pts

def tube(bm, p0, p1, r, N=12):
    p0 = Vector(p0); p1 = Vector(p1); d = (p1 - p0).normalized()
    a = Vector((1, 0, 0)) if abs(d.x) < 0.9 else Vector((0, 1, 0))
    u = d.cross(a).normalized(); w = d.cross(u)
    R0 = []; R1 = []
    for j in range(N):
        th = 2 * math.pi * j / N; o = (u * math.cos(th) + w * math.sin(th)) * r
        R0.append(bm.verts.new(p0 + o)); R1.append(bm.verts.new(p1 + o))
    fs = [bm.faces.new(list(reversed(R0))), bm.faces.new(R1)]
    for j in range(N):
        k = (j + 1) % N; fs.append(bm.faces.new((R0[j], R0[k], R1[k], R1[j])))
    _mark(fs)

def sweep(bm, path, r, N=10):
    path = [Vector(p) for p in path]; rings = []; pu = None
    for i, p in enumerate(path):
        if i == 0: t = path[1] - path[0]
        elif i == len(path) - 1: t = path[-1] - path[-2]
        else: t = path[i + 1] - path[i - 1]
        t.normalize()
        if pu is None:
            a = Vector((1, 0, 0)) if abs(t.x) < 0.9 else Vector((0, 1, 0)); u = t.cross(a).normalized()
        else:
            u = pu - t * pu.dot(t)
            if u.length < 0.3: u = pw - t * pw.dot(t)
            u.normalize()
        w = t.cross(u); pu = u; pw = w
        rings.append([bm.verts.new(p + (u * math.cos(2 * math.pi * j / N) + w * math.sin(2 * math.pi * j / N)) * r) for j in range(N)])
    fs = [bm.faces.new(list(reversed(rings[0]))), bm.faces.new(rings[-1])]
    for a, b in zip(rings, rings[1:]):
        for j in range(N):
            k = (j + 1) % N; fs.append(bm.faces.new((a[j], a[k], b[k], b[j])))
    _mark(fs)

def lathe(bm, prof, N, cx=0.0, cy=0.0):
    """prof: list of (r, z); first and last points must have r == 0 (closed solid of revolution)."""
    rings = []
    for r, z in prof:
        if r < 1e-9: rings.append([bm.verts.new((cx, cy, z))])
        else: rings.append([bm.verts.new((cx + r * math.cos(2 * math.pi * j / N), cy + r * math.sin(2 * math.pi * j / N), z)) for j in range(N)])
    fs = []
    for a, b in zip(rings, rings[1:]):
        if len(a) == 1 and len(b) == 1: continue
        for j in range(N):
            k = (j + 1) % N
            if len(a) == 1: fs.append(bm.faces.new((a[0], b[k], b[j])))
            elif len(b) == 1: fs.append(bm.faces.new((a[j], a[k], b[0])))
            else: fs.append(bm.faces.new((a[j], a[k], b[k], b[j])))
    _mark(fs)

def cyl_z(bm, cx, cy, r, z0, z1, N=32):
    lathe(bm, [(0, z0), (r, z0), (r, z1), (0, z1)], N, cx, cy)

def rr_pts(a, b, rc, seg):
    rc = max(0.5, min(rc, a - 0.05, b - 0.05)); pts = []
    for cx, cy, st in ((a - rc, b - rc, 0), (-(a - rc), b - rc, 90), (-(a - rc), -(b - rc), 180), (a - rc, -(b - rc), 270)):
        for k in range(seg + 1):
            th = math.radians(st + 90 * k / seg); pts.append((cx + rc * math.cos(th), cy + rc * math.sin(th)))
    return pts

def loft_rr(bm, prof, L, W, rc, seg=4, cx=0.0, cy=0.0):
    """Stacked rounded-rectangle rings; prof = [(inset_x, inset_y, z)]; capped at both ends."""
    rings = []
    for ix, iy, z in prof:
        pts = rr_pts(L / 2 - ix, W / 2 - iy, rc - min(ix, iy), seg)
        rings.append([bm.verts.new((cx + x, cy + y, z)) for x, y in pts])
    n = len(rings[0]); fs = [bm.faces.new(list(reversed(rings[0]))), bm.faces.new(rings[-1])]
    for a, b in zip(rings, rings[1:]):
        for j in range(n):
            k = (j + 1) % n; fs.append(bm.faces.new((a[j], a[k], b[k], b[j])))
    _mark(fs)

def corr_line(length, pitch, of, sl, inf, depth):
    """Trapezoidal corrugation centre line: (s, d) with d=0 outer flat, d=-depth inner flat."""
    n = int(length // pitch); m = (length - n * pitch) / 2
    pts = [(0.0, 0.0)]
    for k in range(n):
        s0 = m + k * pitch
        pts += [(s0 + of, 0.0), (s0 + of + sl, -depth), (s0 + of + sl + inf, -depth), (s0 + pitch, 0.0)]
    pts.append((length, 0.0))
    out = []
    for p in pts:
        if not out or abs(p[0] - out[-1][0]) > 1e-6 or abs(p[1] - out[-1][1]) > 1e-6: out.append(p)
    return out

def corr_sheet(bm, line, t, mapfn, axis, a0, a1):
    """Thicken a corrugation line by t (inwards) and extrude; mapfn(s, d) -> (u, v) in prism plane."""
    outer = [mapfn(s, d) for s, d in line]
    inner = [mapfn(s, d - t) for s, d in reversed(line)]
    prism(bm, outer + inner, axis, a0, a1)

# ------------------------------------------------------------------ object helpers
def bm_obj(bm, name):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o

def apply_bool(o, cutter, op='DIFFERENCE'):
    m = o.modifiers.new('b', 'BOOLEAN'); m.operation = op; m.object = cutter; m.solver = 'EXACT'
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear(); old = o.data; o.data = me; bpy.data.meshes.remove(old)
    bpy.data.objects.remove(cutter, do_unlink=True)
    return o

def append_mesh(bm, me, mi, xf=lambda v: v, flip=False):
    vm = [bm.verts.new(xf(Vector(v.co))) for v in me.vertices]
    for p in me.polygons:
        ids = list(p.vertices)
        if flip: ids.reverse()
        try:
            f = bm.faces.new([vm[i] for i in ids]); f.material_index = mi
        except ValueError:
            pass

def finalize(bm, name, mats):
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    for v in bm.verts: v.co *= MM
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    for m in mats: me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o, nm

def studio_scaled(o):
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    ctr = sum(bb, Vector()) / 8; rad = max((v - ctr).length for v in bb)
    k = max(1.0, rad / 0.12); saved = []
    for nm in ("Backdrop", "Key", "Fill", "Rim"):
        ob = bpy.data.objects.get(nm)
        if not ob: continue
        rec = (ob, ob.location.copy(), ob.scale.copy(), None, None)
        if ob.type == 'LIGHT':
            d = ob.data; rec = (ob, ob.location.copy(), ob.scale.copy(), getattr(d, "size", None), d.energy)
            if hasattr(d, "size"): d.size *= k
            if d.type != 'SUN': d.energy *= k * k
        ob.location *= k; ob.scale *= k; saved.append(rec)
    cam = bpy.context.scene.camera; ce = cam.data.clip_end; cam.data.clip_end = max(ce, 1000.0, 100.0 * rad)
    def restore():
        for ob, loc, sc, size, en in saved:
            ob.location = loc; ob.scale = sc
            if ob.type == 'LIGHT':
                if size is not None: ob.data.size = size
                ob.data.energy = en
        cam.data.clip_end = ce
    return restore

def out(o, slug, elev=24, azim=-38):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    # render-only: scale the object down to ~0.3 m so the shared studio lights it normally (framing is scale-independent)
    big = max(o.dimensions); k = min(1.0, 0.3 / big) if big > 0 else 1.0
    o.scale = (k, k, k); bpy.context.view_layer.update()
    try:
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=elev, azim=azim)
        pth = os.path.join(ROOT, "thumbs", slug + ".jpg")
        img = bpy.data.images.load(pth); px = img.pixels[:]; mx = max(px[0::97]); bpy.data.images.remove(img)
        if mx < 0.05:     # NaN shading wiped out by the denoiser -> render once more without denoising
            print("DBG black frame, re-render without denoiser", slug)
            sc = bpy.context.scene; sc.cycles.use_denoising = False; sc.cycles.samples = 128
            try: G['frame_and_render'](o, pth, elev=elev, azim=azim, samples=160)
            finally: sc.cycles.use_denoising = True
        cam = bpy.context.scene.camera
        print("DBG", slug, k, tuple(o.dimensions), tuple(cam.location), cam.data.clip_start, cam.data.clip_end, len(o.data.vertices),
              any(v.co.x != v.co.x for v in o.data.vertices))
    finally:
        o.scale = (1, 1, 1); o.location = (0, 0, 0); bpy.context.view_layer.update()

def dims_mm(o):
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return [round((max(v[i] for v in bb) - min(v[i] for v in bb)) * 1000, 1) for i in range(3)]

mat = G['material']

# ------------------------------------------------------------------ ISO 668 containers
SRC_CONT = [
    {"label": "GDV / Uni Hamburg — Container specification (ISO 668 external dims 6058 / 12192 × 2438 × 2591 / 2896 mm)",
     "url": "https://epub.sub.uni-hamburg.de/epub/volltexte/2018/78453/pdf/17038_Update_Container_Specification_engl_sRGB.pdf"},
    {"label": "Wikipedia — ISO 668 (1AAA 12192 × 2438 × 2896 mm)", "url": "https://en.wikipedia.org/wiki/ISO_668"},
    {"label": "HZ Containers — ISO 1161 corner casting 178 × 162 × 118 mm",
     "url": "https://hz-containers.com/en/technical-information/corner-castings-technical-documentation/"},
]
SRC_20 = {"label": "SeaCube — 20' dry spec sheet (fork pockets 360 × 115 mm at 2080 mm centres, door 2340 × 2280 mm)",
          "url": "https://seacubecontainers.com/wp-content/uploads/SeaCube-20-Dry-Standard-Specs.pdf"}
SRC_40 = {"label": "40' dry container technical specification (1.6 mm side panels, ≥20 mm roof corrugation, 2 locking bars per door, 34 mm cams)",
          "url": "https://www.andrew.cmu.edu/course/48-205-gutschow/archive06/documents/projects/phase1/40%20ft%20Container%20Specs.pdf"}
SRC_CORR = {"label": "SHIPPED — 20DV ISO container technical drawings (side-wall corrugation 278 pitch / 72 / 68 / 36 mm)",
            "url": "https://shipped.com/tech/20DV2_ISO_shipping_container_techincal_drawings_specifications_SHIPPED.pdf"}
SRC_CAST = {"label": "Wikipedia (archived) — Corner casting: oval top aperture 124.5 × 63.5 mm",
            "url": "https://webcf.waybackmachine.org/web/20211015075718/https://en.wikipedia.org/wiki/Corner_casting"}

CL, CW, CH = 178.0, 162.0, 118.0      # ISO 1161 corner fitting

def casting_mesh():
    """One corner fitting, local box x[-178,0] y[-162,0] z[-118,0]; apertures on +x (end), +y (side), +z (top)."""
    bm = bmesh.new(); CUR[0] = 0
    box(bm, -CL, 0, -CW, 0, -CH, 0)
    o = bm_obj(bm, "cast")
    bc = bmesh.new()
    prism(bc, stadium_pts(-89, -81, 124.5, 63.5), 'z', -32, 5)                 # top aperture (twistlock), long axis along container
    prism(bc, stadium_pts(-89, -59, 78.0, 63.5), 'y', -30, 5)                  # side aperture
    prism(bc, stadium_pts(-81, -62, 63.5, 51.0), 'x', -30, 5)                  # end aperture
    c = bm_obj(bc, "cut")
    apply_bool(o, c)
    me = o.data.copy(); bpy.data.objects.remove(o, do_unlink=True)
    return me

def build_container(L, H, Hdoor, fork, paint_rgb, label):
    W2 = 1219.0
    bm = bmesh.new()
    P, CAST, GALV, UNDER, SEAL = 0, 1, 2, 3, 4
    mats = [mat(f"ContainerPaint_{label}", paint_rgb, 0.25, 0.52), mat(f"ContainerCast_{label}", tuple(c * 0.85 for c in paint_rgb), 0.3, 0.55),
            mat("GalvanisedSteel", (0.62, 0.63, 0.62), 1.0, 0.38), mat("BitumenUnderside", (0.025, 0.025, 0.027), 0.0, 0.75),
            mat("DoorGasketEPDM", (0.02, 0.02, 0.02), 0.0, 0.85)]
    # corner castings
    for sx in (0, 1):
        for sy in (0, 1):
            for sz in (0, 1):
                def xf(v, sx=sx, sy=sy, sz=sz):
                    return Vector((L + v.x if sx else -v.x, W2 + v.y if sy else -W2 - v.y, H + v.z if sz else -v.z))
                append_mesh(bm, CASTING_ME, CAST, xf, flip=((sx + sy + sz) % 2 == 0))
    CUR[0] = P
    zr0, zr1 = 12.5, 174.5          # bottom side rail
    xa, xb = CL, L - CL
    pockets = [L / 2 - 1040.0, L / 2 + 1040.0] if fork else []
    # bottom side rails (C channel, 4.5 mm) split around fork pockets
    for s in (1, -1):
        Cp = [(1217, zr0), (1217, zr1), (1169, zr1), (1169, zr1 - 4.5), (1212.5, zr1 - 4.5), (1212.5, zr0 + 4.5), (1169, zr0 + 4.5), (1169, zr0)]
        Cp = [(y * s, z) for y, z in Cp]
        if s < 0: Cp = list(reversed(Cp))
        segs = [xa]
        for c in pockets: segs += [c - 186, c + 186]
        segs.append(xb)
        for i in range(0, len(segs), 2):
            prism(bm, [(y, z) for y, z in Cp], 'x', segs[i], segs[i + 1])  # (u,v)=(y,z)
        for c in pockets:
            box(bm, c - 186, c + 186, s * 1169, s * 1217, 139.5, zr1)
    # fork pockets: 360 x 115 mm openings, 6 mm plate tunnels across the base
    CUR[0] = P
    for c in pockets:
        box(bm, c - 186, c + 186, -1217, 1217, 127.5, 133.5)
        box(bm, c - 186, c + 186, -1217, 1217, 6.5, 12.5)
        box(bm, c - 186, c - 180, -1217, 1217, 12.5, 127.5)
        box(bm, c + 180, c + 186, -1217, 1217, 12.5, 127.5)
    # cross members + floor (underside, bitumen coated)
    CUR[0] = UNDER
    x = xa + 140
    while x < xb - 140:
        if all(abs(x - c) > 230 for c in pockets): box(bm, x - 22.5, x + 22.5, -1169, 1169, 52.5, 170)
        x += 280
    box(bm, 60, L - 170, -1169, 1169, 170, 198)
    CUR[0] = P
    # front sill and front top end rail
    box(bm, 3, 150, -1057, 1057, zr0, zr1)
    box(bm, 3, 80, -1057, 1057, H - 75, H - 10)
    # top side rails (60 x 60 tube)
    for s in (1, -1): box(bm, xa, xb, s * 1156, s * 1216, H - 70, H - 10)
    # front corner posts (6 mm pressed angle)
    for s in (1, -1):
        A = [(3, 1216), (153, 1216), (153, 1210), (9, 1210), (9, 1066), (3, 1066)]
        A = [(x, y * s) for x, y in A]
        if s < 0: A = list(reversed(A))
        prism(bm, A, 'z', CH, H - CH)
    # rear corner posts (box section)
    for s in (1, -1): box(bm, L - 178, L - 3, s * 1062, s * 1216, CH, H - CH)
    # corrugated side walls: 1.6 mm, pitch 278, outer flat 72, inner flat 68, depth 36
    zw0, zw1 = zr1, H - 70
    line = corr_line(xb - 153, 278, 72, 69, 68, 36)
    for s in (1, -1):
        corr_sheet(bm, line, 1.6, lambda sv, d, s=s: (153 + sv, s * (1210 + d)), 'z', zw0, zw1)
    # front end wall (vertical corrugations)
    line = corr_line(2 * 1066, 278, 72, 69, 68, 36)
    corr_sheet(bm, line, 1.6, lambda sv, d: (9 - d, -1066 + sv), 'z', zw0, zw1)
    # roof: 2.0 mm, transverse corrugations ~20 mm deep
    line = corr_line(L - 170 - 80, 300, 112, 20, 148, 20)
    corr_sheet(bm, line, 2.0, lambda sv, d: (80 + sv, H - 12 + d), 'y', -1156, 1156)
    # rear frame: door sill and header
    box(bm, L - 170, L - 60, -1062, 1062, zr0, 200)
    box(bm, L - 170, L - 60, -1062, 1062, Hdoor, H - 10)
    # doors: two leaves, 50 mm frame + corrugated 1.6 mm panel, EPDM gasket line
    zd0, zd1 = 205, Hdoor - 5
    bars = []
    for s in (1, -1):
        ya, yb = s * 3, s * 1060
        lo, hi = min(ya, yb), max(ya, yb)
        CUR[0] = P
        box(bm, L - 110, L - 60, lo, lo + 60, zd0, zd1)
        box(bm, L - 110, L - 60, hi - 60, hi, zd0, zd1)
        box(bm, L - 110, L - 60, lo + 60, hi - 60, zd0, zd0 + 60)
        box(bm, L - 110, L - 60, lo + 60, hi - 60, zd1 - 60, zd1)
        pw = (hi - 60) - (lo + 60)
        line = corr_line(pw, 278, 72, 69, 68, 36)
        corr_sheet(bm, line, 1.6, lambda sv, d, lo=lo: (L - 64 + d, lo + 60 + sv), 'z', zd0 + 60, zd1 - 60)
        CUR[0] = SEAL
        box(bm, L - 112, L - 108, lo - 1, hi + 1, zd0 - 4, zd0)
        box(bm, L - 112, L - 108, lo - 1, hi + 1, zd1, zd1 + 4)
        # locking bar positions (2 per leaf)
        for f in (0.30, 0.74):
            bars.append((s, s * (3 + f * 1057)))
        # hinges: 4 per leaf on the outer edge
        CUR[0] = GALV
        for zh in (420, (zd0 + zd1) * 0.38, (zd0 + zd1) * 0.66, zd1 - 260):
            box(bm, L - 64, L - 52, s * 940, s * 1068, zh - 50, zh + 50)            # strap on door
            cyl_z(bm, L - 40, s * 1082, 20, zh - 60, zh + 60, 20)                   # knuckle
            cyl_z(bm, L - 40, s * 1082, 9, zh - 80, zh + 80, 12)                    # pin
            box(bm, L - 40, L - 3, s * 1070, s * 1100, zh - 40, zh + 40)            # lug welded to post
    # locking bars, cams, keepers, guides, handles
    zh = 1150.0
    for s, yb in bars:
        CUR[0] = GALV
        xb_ = L - 38
        cyl_z(bm, xb_, yb, 13.5, 120, H - 50, 20)                       # 27 mm locking bar tube
        for zc0, zc1 in ((120, 185), (H - 115, H - 50)):
            cyl_z(bm, xb_, yb, 17, zc0, zc1, 20)                        # 34 mm cam
            box(bm, xb_, xb_ + 24, yb - 9, yb + 9, zc0 + 8, zc1 - 8)    # cam nose
            # cam keeper (U bracket) welded to sill / header
            box(bm, L - 60, L - 14, yb - 42, yb - 26, zc0 - 5, zc1 + 5)
            box(bm, L - 60, L - 14, yb + 26, yb + 42, zc0 - 5, zc1 + 5)
            zk = zc1 + 5 if zc1 > H / 2 else zc0 - 15
            box(bm, L - 60, L - 14, yb - 42, yb + 42, zk, zk + 10)
        for zg in (520, (zd0 + zd1) / 2 + 250, zd1 - 380):
            box(bm, L - 60, L - 36, yb - 26, yb + 26, zg - 22, zg + 22)  # bar guide bracket
        # handle: hub + lever pointing toward the hinge side, retainer on door
        d = s
        box(bm, L - 40, L - 16, yb - 22, yb + 22, zh - 35, zh + 35)
        box(bm, L - 30, L - 18, yb, yb + d * 340, zh - 14, zh + 14)
        box(bm, L - 60, L - 14, yb + d * 300, yb + d * 345, zh - 38, zh - 16)
        box(bm, L - 60, L - 14, yb + d * 300, yb + d * 345, zh + 16, zh + 38)
    o, nm = finalize(bm, f"ISO668_{label}", mats)
    return o, nm

# ------------------------------------------------------------------ 55 gal drum
SRC_DRUM = [
    {"label": "The Cary Company — 55 gal tight-head steel drum, UN1A1, 2\" & 3/4\" NPT (OD 23.468\", height 34.75\", ID 22.5\")",
     "url": "https://www.thecarycompany.com/55-gallon-tight-head-steel-drum-26w54t"},
    {"label": "Wikipedia — Drum (container): rolling hoops, chimes, 2\" DN50 and 3/4\" DN20 bungs on opposite sides",
     "url": "https://en.wikipedia.org/wiki/Drum_(container)"},
]

def build_drum():
    bm = bmesh.new(); BODY, ZN = 0, 1
    mats = [mat("DrumEnamelBlue", (0.02, 0.06, 0.16), 0.35, 0.42), mat("ZincPlug", (0.66, 0.66, 0.64), 1.0, 0.33)]
    H = 34.75 * 25.4; RO = 23.468 * 25.4 / 2; RB = 22.5 * 25.4 / 2 + 1.0   # 882.65, 298.04, 286.75
    prof = [(0, 10), (272, 10), (279, 5), (283, 0), (RO - 7, 0), (RO, 6), (RO, 14), (RO - 5, 20), (RB, 26)]
    for zc in (H / 3, 2 * H / 3):                                       # two rolling hoops
        prof += [(RB, zc - 24), (RB + 5, zc - 14), (RO, zc - 4), (RO, zc + 4), (RB + 5, zc + 14), (RB, zc + 24)]
    prof += [(RB, H - 26), (RO - 5, H - 20), (RO, H - 14), (RO, H - 6), (RO - 7, H), (283, H), (279, H - 5), (272, H - 10), (0, H - 10)]
    CUR[0] = BODY; lathe(bm, prof, 128)
    zt = H - 12
    # 2" bung (left) and 3/4" bung (right) on opposite sides of the top head
    CUR[0] = BODY; cyl_z(bm, -215, 0, 42, zt - 2, zt + 4, 40)            # embossed flange collar
    CUR[0] = ZN;   cyl_z(bm, -215, 0, 33, zt + 4, zt + 7, 40)            # 2" plug face
    box(bm, -239, -191, -6, 6, zt + 7, zt + 10.5)                       # plug wrench bar
    CUR[0] = BODY; cyl_z(bm, 215, 0, 22, zt - 2, zt + 4, 28)
    CUR[0] = ZN;   cyl_z(bm, 215, 0, 16, zt + 4, zt + 7, 28)
    box(bm, 205, 225, -4, 4, zt + 7, zt + 10)
    return finalize(bm, "Drum55", mats), dict(H=H, OD=2 * RO)

# ------------------------------------------------------------------ 5 gal pail
SRC_PAIL = [
    {"label": "U.S. Plastic Corp. — 5 gal HDPE pail (14.5\" tall, 11.91\" top OD, 10.33\" bottom OD, 0.075\" wall, wire bail)",
     "url": "https://www.usplastic.com/catalog/item.aspx?itemid=43951"},
]

def build_pail():
    bm = bmesh.new(); HD, LID, WIRE, GRIP = 0, 1, 2, 3
    mats = [mat("HDPE_White", (0.86, 0.86, 0.83), 0.0, 0.48), mat("HDPE_LidWhite", (0.83, 0.83, 0.80), 0.0, 0.42),
            mat("ZincWire", (0.66, 0.66, 0.64), 1.0, 0.35), mat("PP_GripBlack", (0.03, 0.03, 0.03), 0.0, 0.6)]
    H = 14.5 * 25.4; Rt = 11.91 * 25.4 / 2; Rb = 10.33 * 25.4 / 2; t = 0.075 * 25.4
    rw = lambda z: Rb + (Rt - 5.0 - Rb) * (z / 345.0)                   # tapered body wall
    prof = [(0, 6), (Rb - 9, 6), (Rb - 5, 0), (Rb - 1.5, 0), (Rb, 4)]
    for z in (40, 120, 200, 280, 320):
        prof.append((rw(z), z))
    prof += [(rw(330), 330), (Rt - 2, 332), (Rt - 2, 337), (rw(339), 339),          # stacking ring
             (rw(345), 345), (Rt, 347), (Rt, 352), (Rt - 3.5, 354), (Rt - 3.5, 359), (Rt, 361), (Rt, H - 2.5), (Rt - 2.5, H),
             (rw(345) - t - 0.5, H), (rw(345) - t, H - 3)]
    for z in (320, 200, 120, 40):
        prof.append((rw(z) - t, z))
    prof += [(Rb - t - 4, 9.5), (0, 9.5)]
    CUR[0] = HD; lathe(bm, prof, 96)
    # lid (snap-on, tear-strip skirt) resting on the rim
    lid = [(0, H + 0.2), (Rt - 6, H + 0.2), (Rt - 6, H - 4), (Rt + 0.8, H - 4), (Rt + 0.8, H - 20), (Rt + 3.2, H - 20),
           (Rt + 3.2, H + 2.5), (Rt + 1, H + 4.6), (Rt - 14, H + 4.6), (Rt - 17, H + 8), (Rt - 27, H + 8), (Rt - 30, H + 4.6), (0, H + 4.6)]
    CUR[0] = LID; lathe(bm, lid, 96)
    # bail ears moulded into the body, bail raised, grip
    CUR[0] = HD
    ze = 335.0
    for s in (1, -1):
        box(bm, -13, 13, s * (rw(ze) - 3), s * (Rt + 7), ze - 14, ze + 10)
    CUR[0] = WIRE
    Rh = Rt + 9; path = [Vector((0, -(Rt - 6), ze)), Vector((0, -Rh, ze))]
    for k in range(1, 40):
        th = math.pi * k / 40; path.append(Vector((0, -Rh * math.cos(th), ze + Rh * math.sin(th))))
    path += [Vector((0, Rh, ze)), Vector((0, Rt - 6, ze))]
    sweep(bm, path, 2.0, 10)
    CUR[0] = GRIP
    tube(bm, (0, -55, ze + Rh), (0, 55, ze + Rh), 11, 20)
    return finalize(bm, "Pail5", mats), dict(H=H)

# ------------------------------------------------------------------ IBC
SRC_IBC = [
    {"label": "Tanks Direct — 1000 L IBC: 1200 × 1000 × 1160 mm, 50 mm butterfly valve (S60×6), 150 mm top fill cap",
     "url": "https://www.tanks-direct.co.uk/black-1000-litre-ibc/p1523"},
    {"label": "IBC product sheet — 1200 × 1000 × 1160 mm, galvanised tubular cage, 2\" drain valve, 6\" cap",
     "url": "https://global-uploads.webflow.com/5a1d3d77673619000126a918/5e2ec32a86f41765442dfdd9_ibc-new-product-sheet-ps.pdf"},
]

def build_ibc():
    bm = bmesh.new(); BOT, GAL, VALVE, CAP = 0, 1, 2, 3
    mats = [mat("HDPE_IBC_Natural", (0.88, 0.88, 0.84), 0.0, 0.32), mat("GalvanisedSteel", (0.62, 0.63, 0.62), 1.0, 0.38),
            mat("PP_ValveBlack", (0.035, 0.035, 0.035), 0.0, 0.55), mat("HDPE_CapWhite", (0.8, 0.8, 0.78), 0.0, 0.45)]
    # galvanised steel pallet: deck tray, 9 feet, 3 runners (4-way fork entry)
    CUR[0] = GAL
    box(bm, -600, 600, -500, 500, 120, 150)
    for x in (-525, 0, 525):
        for y in (-425, 0, 425):
            box(bm, x - 75, x + 75, y - 75, y + 75, 20, 120)
    for y in (-425, 0, 425): box(bm, -600, 600, y - 75, y + 75, 0, 20)
    # HDPE bottle (rounded box) on the deck
    CUR[0] = BOT
    Rz = 45.0; prof = []
    for k in range(6):
        ph = math.radians(90 * k / 5); prof.append((Rz - Rz * math.sin(ph), Rz - Rz * math.sin(ph), 150 + Rz - Rz * math.cos(ph)))
    for k in range(6):
        ph = math.radians(90 - 90 * k / 5); prof.append((Rz - Rz * math.sin(ph), Rz - Rz * math.sin(ph), 1118 - Rz + Rz * math.cos(ph)))
    bb = bmesh.new(); CUR[0] = BOT
    loft_rr(bb, prof, 1160, 960, 80, 5)
    ob = bm_obj(bb, "bottle"); bc = bmesh.new(); box(bc, 480, 700, -115, 115, 172, 350)   # moulded valve recess (sump)
    apply_bool(ob, bm_obj(bc, "bcut")); append_mesh(bm, ob.data, BOT); bpy.data.objects.remove(ob, do_unlink=True)
    # outlet boss + DN50 butterfly valve in the recess on the 1000 mm end (+X), inside the 1200 mm footprint
    tube(bm, (470, 0, 250), (502, 0, 250), 66, 32)
    CUR[0] = VALVE
    tube(bm, (500, 0, 250), (548, 0, 250), 58, 32)          # valve body
    tube(bm, (548, 0, 250), (576, 0, 250), 30, 32)          # S60x6 outlet stub
    tube(bm, (576, 0, 250), (597, 0, 250), 38, 32)          # screw cap
    tube(bm, (524, 0, 300), (524, 0, 320), 14, 16)          # stem boss
    box(bm, 512, 596, -12, 12, 320, 332)                    # lever handle
    # fill neck and 150 mm screw cap with grip ribs
    CUR[0] = BOT; cyl_z(bm, 0, 0, 92, 1110, 1128, 48)
    CUR[0] = CAP; cyl_z(bm, 0, 0, 100, 1126, 1152, 48)
    for k in range(24):
        th = 2 * math.pi * k / 24; c, s_ = math.cos(th), math.sin(th)
        tube(bm, (99 * c, 99 * s_, 1128), (99 * c, 99 * s_, 1150), 4, 6)
    CUR[0] = BOT; cyl_z(bm, 0, 0, 22, 1150, 1156, 16)        # vent plug
    # galvanised tubular cage (outer 1200 x 1000, top at 1160)
    CUR[0] = GAL
    r = 10.0; X = 590.0; Y = 490.0; zb, zt = 162.0, 1150.0
    levels = [zb, 360, 557, 755, 952, zt]
    for z in levels:
        for p0, p1 in (((-X, -Y, z), (X, -Y, z)), ((-X, Y, z), (X, Y, z)), ((-X, -Y, z), (-X, Y, z))):
            tube(bm, p0, p1, r)
        if z == zb:   # front bottom rail split around the valve
            tube(bm, (X, -Y, z), (X, -110, z), r); tube(bm, (X, 110, z), (X, Y, z), r)
        else:
            tube(bm, (X, -Y, z), (X, Y, z), r)
    for k in range(7):
        x = -X + 2 * X * k / 6
        for y in (-Y, Y): tube(bm, (x, y, zb), (x, y, zt), r)
    for k in range(1, 5):
        y = -Y + 2 * Y * k / 5
        tube(bm, (-X, y, zb), (-X, y, zt), r)
        tube(bm, (X, y, levels[1] if abs(y) < 200 else zb), (X, y, zt), r)
    for x in (-260, 260): tube(bm, (x, -Y, zt), (x, Y, zt), r)
    return finalize(bm, "IBC1000", mats), {}

# ------------------------------------------------------------------ VDA KLT
SRC_KLT = [
    {"label": "Dräxlmaier — Summary of standard containers (RL-KLT outer/inner dims and tare)",
     "url": "https://www.draexlmaier.com/fileadmin/Supplier_Portal_New/Documents/SLC/Logistic/EN/Container/Summary_Standard_Containers_English.pdf"},
    {"label": "Schoeller Allibert — VDA RL-KLT 3147 300×200×147", "url": "https://www.schoellerallibert.com/products/4170004"},
    {"label": "IPL Schoeller — VDA RL-KLT 4147 400×300×147", "url": "https://www.iplschoeller.com/products/4171004-vda-rl-klt-4147-400x300x147"},
]
KLT = [("3147", 297, 198, 147, 243, 163, 130, 0.57), ("4147", 396, 297, 147, 345, 260, 130, 1.08),
       ("6147", 594, 396, 148, 544, 359, 130, 1.87), ("6280", 594, 396, 280, 541, 360, 262, 2.67)]

def build_klt(L, W, H, Li, Wi, Hi):
    bm = bmesh.new(); CUR[0] = 0
    mats = [mat("PP_KLT_Grey", (0.30, 0.33, 0.36), 0.0, 0.55)]
    wx, wy = (L - Li) / 2, (W - Wi) / 2; zf = H - Hi
    prof = [(6, 6, 0), (6, 6, 7), (2, 2, 11), (0, 0, 14), (0, 0, H - 9), (1.2, 1.2, H - 7.5), (1.2, 1.2, H - 3.5), (0, 0, H - 2), (0, 0, H),
            (4, 4, H), (4, 4, H - 5), (wx - 1, wy - 1, H - 5), (wx, wy, H - 8), (wx, wy, zf + 5), (wx + 5, wy + 5, zf)]
    loft_rr(bm, prof, L, W, 10, 4)
    o = bm_obj(bm, "klt")
    bc = bmesh.new()
    gl, gh = (78, 26) if L < 300 else (120, 32)
    zc = H - 12 - gh / 2 - 6
    prism(bc, stadium_pts(0, zc, gl, gh, 10), 'x', -L / 2 - 5, L / 2 + 5)        # hand grips in both short walls
    apply_bool(o, bm_obj(bc, "kcut"))
    bm2 = bmesh.new(); append_mesh(bm2, o.data, 0); bpy.data.objects.remove(o, do_unlink=True)
    return finalize(bm2, "KLT", mats), dict(wx=wx, wy=wy, zf=zf, grip=(gl, gh))

# ------------------------------------------------------------------ run
def entry(slug, name, family, standard, key, keywords, summary, specs, o, sources, reference, orbit="25deg 65deg auto"):
    return {"slug": slug, "name": name, "family": family, "standard": standard, "category": "Logistics",
            "key": key, "keywords": keywords, "summary": summary, "specs": specs, "tris": G['tri_count'](o),
            "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": orbit, "sources": sources, "reference": reference}

def main():
    global CASTING_ME
    entries = []; report = {}
    G['clear_scene_objects']()
    CASTING_ME = casting_mesh()
    CASTING_ME.use_fake_user = True
    ONLY = os.environ.get("LOG_ONLY", "")
    CONT = [("logistics-iso-container-20ft", "20 ft standard ISO freight container", "1CC", 6058.0, 2591.0, 2478.0, True, (0.24, 0.25, 0.25), "20ft"),
            ("logistics-iso-container-40ft", "40 ft standard ISO freight container", "1AA", 12192.0, 2591.0, 2478.0, False, (0.34, 0.26, 0.15), "40ft"),
            ("logistics-iso-container-40ft-high-cube", "40 ft high-cube ISO freight container", "1AAA", 12192.0, 2896.0, 2783.0, False, (0.07, 0.10, 0.13), "40HC")]
    for slug, nm_, code, L, H, Hd, fork, rgb, lab in CONT:
        if ONLY and ONLY not in slug: continue
        G['clear_scene_objects']()
        (o, nm) = build_container(L, H, Hd, fork, rgb, lab)
        d = dims_mm(o); report[slug] = dict(dims=d, nonmanifold=nm, tris=G['tri_count'](o))
        out(o, slug, elev=18, azim=-36)
        ft = "20 ft" if L < 7000 else "40 ft"
        specs = [["ISO type", f"{code} ({ft}{' high cube' if H > 2600 else ''})"],
                 ["External length", f"{L:g} mm"], ["External width", "2438 mm"], ["External height", f"{H:g} mm"],
                 ["Corner castings", "8 × ISO 1161, 178 × 162 × 118 mm, top aperture 124.5 × 63.5 mm"],
                 ["Side / front walls", "1.6 mm trapezoidal corrugation, 278 mm pitch, 36 mm deep"],
                 ["Roof", "2.0 mm, transverse corrugation 20 mm deep"],
                 ["Doors", "2 leaves, 4 locking bars Ø27 mm with Ø34 mm cams + keepers, 8 hinges"],
                 ["Door opening height (approx.)", f"{Hd - 198:g} mm"]]
        if fork: specs.append(["Forklift pockets", "2 × 360 × 115 mm at 2080 mm centres"])
        srcs = SRC_CONT[:2] + [SRC_20 if fork else SRC_40, SRC_CORR]
        entries.append(entry(slug, nm_, "ISO freight containers", "ISO 668 / ISO 1496-1 / ISO 1161",
            f"{L:g} × 2438 × {H:g} mm · {code}",
            f"shipping container intermodal conex {ft.replace(' ', '')} {'high cube hc 9ft6' if H > 2600 else 'dry van 8ft6'} iso 668 {code} corrugated steel",
            f"General-purpose steel dry freight container to ISO 668 type {code}, exterior at exact standard size. Modelled with the real trapezoidal "
            f"side/front corrugation, shallow-ribbed roof, eight ISO 1161 corner castings with apertures, double rear doors with four locking bars, "
            f"cams, cam keepers, handles and hinges{', and the two forklift pockets of a 20 ft box' if fork else ''}. Plain painted steel, no markings.",
            specs, o, srcs,
            "External dims: ISO 668 (GDV container spec / Wikipedia). Corner fittings 178×162×118 mm (ISO 1161), top aperture 124.5×63.5 mm; "
            "side/end apertures modelled at 63.5 mm width (nominal). Corrugation 278/72/68/36 mm from 20DV drawings; panel gauges, cam OD and "
            "locking-bar count from the 40' technical spec; fork pockets from the SeaCube 20' spec. Locking-bar tube Ø27 mm and hinge/keeper details are typical, not standard-defined.",
            orbit="-35deg 70deg auto"))
    if not ONLY or "drum" in ONLY:
        G['clear_scene_objects']()
        (o, nm), info = build_drum(); slug = "logistics-steel-drum-55gal-tight-head"
        report[slug] = dict(dims=dims_mm(o), nonmanifold=nm, tris=G['tri_count'](o)); out(o, slug, elev=28, azim=-30)
        entries.append(entry(slug, "55 US gal (208 L) tight-head steel drum", "Drums & pails", "UN 1A1 / ANSI MH2 (spec basis: manufacturer sheet)",
            "Ø596 × 883 mm · 2\" + 3/4\" NPT bungs",
            "55 gallon drum 208 litre barrel oil drum steel tight head closed head un 1a1 bung",
            "Closed-head (tight-head) carbon-steel drum with rolled top and bottom chimes, two rolling hoops and recessed heads; "
            "a 2\" and a 3/4\" threaded bung with zinc plugs sit on opposite sides of the top head. Painted steel, no labels.",
            [["Nominal capacity", "55 US gal / 208 L"], ["Outside diameter", "596.1 mm (23.468\")"], ["Outside height", "882.7 mm (34.75\")"],
             ["Inside diameter", "571.5 mm (22.5\")"], ["Openings", "2\" NPT + 3/4\" NPT bungs"], ["Rolling hoops", "2"],
             ["Gauge (typical)", "18/22/18 (top/body/bottom)"], ["UN marking (typical)", "UN 1A1/X1.4/300"]],
            o, SRC_DRUM, "Dimensions from The Cary Company spec for a UN-rated tight-head drum; hoop/chime profile and bung radius (215 mm from centre) are typical, not standard-defined.",
            orbit="20deg 65deg auto"))
    if not ONLY or "pail" in ONLY:
        G['clear_scene_objects']()
        (o, nm), info = build_pail(); slug = "logistics-hdpe-pail-5gal"
        report[slug] = dict(dims=dims_mm(o), nonmanifold=nm, tris=G['tri_count'](o)); out(o, slug, elev=22, azim=-30)
        entries.append(entry(slug, "5 US gal HDPE bucket with lid and bail", "Drums & pails", "Spec basis: 5 gal open-head HDPE pail (manufacturer sheet)",
            "Ø302.5 top / Ø262.4 base × 368 mm",
            "5 gallon bucket pail hdpe plastic lid handle bail 19 litre hardware store bucket",
            "Tapered open-head HDPE pail with stacking ring, lid-locking hoops, snap-on lid, moulded bail ears and a zinc wire bail with plastic grip (shown raised). "
            "Wall thickness 1.9 mm as specified.",
            [["Nominal capacity", "5 US gal (18.9 L)"], ["Height", "368.3 mm (14.5\")"], ["Top OD", "302.5 mm (11.91\")"],
             ["Bottom OD", "262.4 mm (10.33\")"], ["Wall", "1.9 mm (0.075\")"], ["Handle", "Wire bail with plastic grip"]],
            o, SRC_PAIL, "Body dims from the U.S. Plastic Corp. 5 gal pail sheet; rim hoop and lid skirt profile are typical.", orbit="25deg 60deg auto"))
    if not ONLY or "ibc" in ONLY:
        G['clear_scene_objects']()
        (o, nm), info = build_ibc(); slug = "logistics-ibc-tote-1000l"
        report[slug] = dict(dims=dims_mm(o), nonmanifold=nm, tris=G['tri_count'](o)); out(o, slug, elev=22, azim=-35)
        entries.append(entry(slug, "1000 L IBC tote (caged, on steel pallet)", "IBC totes", "UN 31HA1 composite IBC (spec basis: manufacturer sheets)",
            "1200 × 1000 × 1160 mm · DN50 valve · 150 mm cap",
            "ibc tote 1000 litre 275 gallon intermediate bulk container cage pallet water tank",
            "Composite intermediate bulk container: blow-moulded HDPE bottle in a galvanised tubular steel cage on a four-way galvanised steel pallet, "
            "with a 2\" (DN50) butterfly drain valve, S60×6 outlet and screw cap, and a 150 mm screw fill cap on top.",
            [["Capacity", "1000 L"], ["Overall L × W × H", "1200 × 1000 × 1160 mm"], ["Outlet", "DN50 butterfly valve, S60×6 thread + cap"],
             ["Fill opening", "150 mm (6\") screw cap"], ["Cage", "Galvanised Ø20 mm tubes (typical)"], ["Empty weight (typical)", "58–64 kg"]],
            o, SRC_IBC, "Overall size, valve and cap sizes from the two manufacturer sheets; cage tube spacing, bottle radii and pallet layout are typical.",
            orbit="-30deg 65deg auto"))
    for code, L, W, H, Li, Wi, Hi, tare in KLT:
        slug = f"logistics-vda-rl-klt-{code}"
        if ONLY and ONLY not in slug: continue
        G['clear_scene_objects']()
        (o, nm), info = build_klt(L, W, H, Li, Wi, Hi)
        report[slug] = dict(dims=dims_mm(o), nonmanifold=nm, tris=G['tri_count'](o)); out(o, slug, elev=30, azim=-32)
        entries.append(entry(slug, f"VDA RL-KLT {code} small load carrier", "KLT stacking crates", "VDA 4500 (RL-KLT)",
            f"{L} × {W} × {H} mm outside · {Li} × {Wi} × {Hi} mm inside",
            f"klt rl-klt {code} vda 4500 euro crate stacking bin automotive small load carrier tote box polypropylene",
            f"VDA 4500 RL-KLT {code} small load carrier with a smooth (single-wall) base: stacking foot, stepped stacking rim and hand grips in both short walls. "
            "Polypropylene, plain grey, no label plates or markings.",
            [["Outside L × W × H", f"{L} × {W} × {H} mm"], ["Inside L × W × H", f"{Li} × {Wi} × {Hi} mm"],
             ["Footprint module", f"{'300 × 200' if L < 300 else ('400 × 300' if L < 500 else '600 × 400')} mm"],
             ["Tare (typical)", f"{tare} kg"], ["Material", "PP"]],
            o, SRC_KLT, "Outer/inner dimensions and tare from the Dräxlmaier standard-container summary; grip slot size and rim profile are typical.",
            orbit="25deg 60deg auto"))
    G['save_catalog'](NAME, entries)
    return report

if os.environ.get('LOG_NO_MAIN'):
    pass
else:
  try:
    rep = main()
    G['mark_done'](NAME, {"ok": True, "report": rep})
  except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
