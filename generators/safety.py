"""Built to Last - Fire & life-safety family (prefix "safety-").
Run: blender -b generators/studio.blend --python generators/safety.py
All parts built in millimetres and scaled to metres. Every overall dimension comes from the
manufacturer / distributor spec sheet cited in the model's catalog entry; small details
(fillets, wall thicknesses, boss sizes) are proportioned to fit inside those envelopes.
No brand names, logos or trade dress; only ISO 7010-style safety pictograms.
"""
import bpy, os, sys, math, json, bmesh, traceback
from mathutils import Vector, Matrix

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "safety"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
IN = 25.4
TAU = 2 * math.pi
RAD = math.radians

# ------------------------------------------------------------------ materials
def mat(name, rgb, metal, rough, trans=0.0, ior=1.5, alpha=1.0):
    m = G['material']("SAF_" + name, rgb, metal, rough)
    b = m.node_tree.nodes["Principled BSDF"]
    for key in ("Transmission Weight", "Transmission"):
        if key in b.inputs:
            b.inputs[key].default_value = trans; break
    if "IOR" in b.inputs: b.inputs["IOR"].default_value = ior
    return m

MDEF = dict(
    red=((0.50, 0.012, 0.010), 0.0, 0.30),          # red enamel / powder coat (extinguisher shells)
    redpc=((0.42, 0.012, 0.012), 0.0, 0.42),        # red polycarbonate (alarm devices)
    chrome=((0.86, 0.86, 0.87), 1.0, 0.12),         # chrome-plated brass / anodized valve
    alu=((0.78, 0.79, 0.80), 1.0, 0.30),            # brushed aluminium
    zinc=((0.66, 0.67, 0.68), 1.0, 0.35),           # zinc-plated / stainless strap
    rubber=((0.018, 0.018, 0.018), 0.0, 0.62),      # hose
    blackp=((0.02, 0.02, 0.022), 0.0, 0.35),        # black plastic
    label=((0.80, 0.78, 0.70), 0.0, 0.40),          # blank instruction label (no text)
    white=((0.82, 0.82, 0.80), 0.0, 0.38),          # white powder coat / thermoplastic
    dial=((0.90, 0.90, 0.88), 0.0, 0.25),
    gauge_g=((0.02, 0.30, 0.06), 0.0, 0.35),
    gauge_r=((0.55, 0.02, 0.02), 0.0, 0.35),
    bronze=((0.62, 0.38, 0.17), 1.0, 0.32),         # cast bronze sprinkler frame
    brass=((0.78, 0.58, 0.28), 1.0, 0.28),
    glass=((1.0, 1.0, 1.0), 0.0, 0.03, 1.0, 1.5),
    bulbred=((0.95, 0.05, 0.03), 0.0, 0.03, 1.0, 1.5),
    acrylic=((1.0, 1.0, 1.0), 0.0, 0.02, 1.0, 1.49),
    lens=((0.97, 0.97, 0.97), 0.0, 0.12, 0.9, 1.49),
    exitred=((0.65, 0.01, 0.01), 0.0, 0.35),        # red legend film
    led=((0.95, 0.85, 0.55), 0.0, 0.30),
    ledg=((0.05, 0.55, 0.08), 0.0, 0.2),
    ledr=((0.70, 0.03, 0.02), 0.0, 0.2),
    isogreen=((0.017, 0.21, 0.085), 0.0, 0.40),     # ISO 3864 safety green (~RAL 6032)
    isowhite=((0.88, 0.88, 0.86), 0.0, 0.40),
    yellow=((0.85, 0.62, 0.02), 0.0, 0.45),
)
ORDER = list(MDEF.keys())
MI = {k: i for i, k in enumerate(ORDER)}
MATS = {}
def M_():
    if not MATS:
        for k, v in MDEF.items():
            MATS[k] = mat(k, *v)
    return MATS

# ------------------------------------------------------------------ transforms
def T(x, y, z): return Matrix.Translation((x, y, z))
ROTX90 = Matrix.Rotation(RAD(90), 4, 'X')    # local z -> world -y, local y -> world z
ROTY_90 = Matrix.Rotation(RAD(-90), 4, 'Y')  # local z -> world -x, local x -> world z
ROTY90 = Matrix.Rotation(RAD(90), 4, 'Y')    # local z -> world +x, local x -> world -z
ROTX180 = Matrix.Rotation(RAD(180), 4, 'X')  # local z -> world -z
ROTXm90 = Matrix.Rotation(RAD(-90), 4, 'X')  # local z -> world +y
I4 = Matrix.Identity(4)
FRONT = ROTX90                                # wall items: local (x, y) = world (x, z); local z = out of wall (-y)

def P(M, p): return M @ Vector(p)

# ------------------------------------------------------------------ primitives (all closed shells)
def lathe(bm, rows, N=64, M=I4, closed=False, mfun=None):
    """rows: (r, z, mk); r may be callable (j, th)->r; r<=0 -> pole.  Band i->i+1 gets rows[i] material.
    Open ends that are not poles are capped with an n-gon."""
    rings = []
    for (r, z, mk) in rows:
        if not callable(r) and r <= 1e-9:
            rings.append([bm.verts.new(P(M, (0, 0, z)))]); continue
        ring = []
        for j in range(N):
            th = TAU * j / N
            rr = r(j, th) if callable(r) else r
            ring.append(bm.verts.new(P(M, (rr * math.cos(th), rr * math.sin(th), z))))
        rings.append(ring)
    n = len(rows)
    pairs = list(range(n - 1)) + ([n - 1] if closed else [])
    for i in pairs:
        a = rings[i]; b = rings[(i + 1) % n]; mk = rows[i][2]
        for j in range(N):
            th = TAU * (j + 0.5) / N
            k = mfun(mk, th, 0.5 * (rows[i][1] + rows[(i + 1) % n][1])) if mfun else mk
            try:
                if len(a) == 1 and len(b) == 1: continue
                if len(a) == 1: f = bm.faces.new((a[0], b[(j + 1) % N], b[j]))
                elif len(b) == 1: f = bm.faces.new((a[j], a[(j + 1) % N], b[0]))
                else: f = bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))
                f.material_index = MI[k]
            except ValueError:
                pass
    if not closed:
        for idx in (0, n - 1):
            if len(rings[idx]) > 1:
                f = bm.faces.new(rings[idx]); f.material_index = MI[rows[idx][2]]
    return rings

def rr_pts(w, h, r, seg=6, cx=0.0, cy=0.0):
    r = max(0.25, min(r, w / 2 - 0.05, h / 2 - 0.05))
    pts = []
    for (ccx, ccy, a0) in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for k in range(seg + 1):
            a = RAD(a0 + 90 * k / seg)
            pts.append((cx + ccx + r * math.cos(a), cy + ccy + r * math.sin(a)))
    return pts

def _sec_ring(bm, M, s, seg):
    z, w, h, r = s[:4]; cx = s[4] if len(s) > 4 else 0.0; cy = s[5] if len(s) > 5 else 0.0
    return [bm.verts.new(P(M, (x, y, z))) for (x, y) in rr_pts(w, h, r, seg, cx, cy)]

def _bridge(bm, a, b, mk):
    n = len(a)
    for j in range(n):
        try:
            f = bm.faces.new((a[j], a[(j + 1) % n], b[(j + 1) % n], b[j])); f.material_index = MI[mk]
        except ValueError:
            pass

def loft(bm, secs, mk, M=I4, seg=6, mks=None):
    """Closed solid lofted through rounded-rectangle sections (z, w, h, r[, cx, cy]) along local z."""
    rings = [_sec_ring(bm, M, s, seg) for s in secs]
    for i in range(len(rings) - 1):
        _bridge(bm, rings[i], rings[i + 1], mks[i] if mks else mk)
    for ring in (rings[0], rings[-1]):
        f = bm.faces.new(ring); f.material_index = MI[mk]

def ringloop(bm, secs, mk, M=I4, seg=6, mks=None):
    """Closed (torus-like) solid through a cyclic list of rounded-rect sections: frames, trims, doors."""
    rings = [_sec_ring(bm, M, s, seg) for s in secs]
    n = len(rings)
    for i in range(n):
        _bridge(bm, rings[i], rings[(i + 1) % n], mks[i] if mks else mk)

def cup(bm, outer, inner, mk, M=I4, seg=6, mk_in=None):
    """Open box: outer secs rim->bottom, inner secs rim->bottom (same seg)."""
    ro = [_sec_ring(bm, M, s, seg) for s in outer]
    ri = [_sec_ring(bm, M, s, seg) for s in inner]
    for i in range(len(ro) - 1): _bridge(bm, ro[i], ro[i + 1], mk)
    for i in range(len(ri) - 1): _bridge(bm, ri[i], ri[i + 1], mk_in or mk)
    _bridge(bm, ro[0], ri[0], mk)
    f = bm.faces.new(ro[-1]); f.material_index = MI[mk]
    f = bm.faces.new(ri[-1]); f.material_index = MI[mk_in or mk]

def prism(bm, pts, z0, z1, mk, M=I4):
    """Extrude a simple 2D polygon (local x, y) from z0 to z1."""
    a = [bm.verts.new(P(M, (x, y, z0))) for x, y in pts]
    b = [bm.verts.new(P(M, (x, y, z1))) for x, y in pts]
    n = len(pts)
    fs = [bm.faces.new(a), bm.faces.new(list(reversed(b)))]
    for i in range(n):
        j = (i + 1) % n
        fs.append(bm.faces.new((a[i], a[j], b[j], b[i])))
    for f in fs: f.material_index = MI[mk]

def box(bm, x0, x1, y0, y1, z0, z1, mk, M=I4):
    prism(bm, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, mk, M)

def catmull(pts, n=8):
    P_ = [Vector(p) for p in pts]
    P_ = [P_[0] * 2 - P_[1]] + P_ + [P_[-1] * 2 - P_[-2]]
    out = []
    for i in range(1, len(P_) - 2):
        p0, p1, p2, p3 = P_[i - 1], P_[i], P_[i + 1], P_[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P_[-2])
    return out

def sweep(bm, path, r, mk, N=16, cap=True):
    Pp = [Vector(p) for p in path]
    n = len(Pp)
    Tn = []
    for i in range(n):
        d = (Pp[min(i + 1, n - 1)] - Pp[max(i - 1, 0)]); Tn.append(d.normalized())
    nrm = Tn[0].orthogonal().normalized()
    rings = []
    for i in range(n):
        if i > 0:
            ax = Tn[i - 1].cross(Tn[i])
            if ax.length > 1e-9:
                ang = Tn[i - 1].angle(Tn[i])
                nrm = (Matrix.Rotation(ang, 3, ax.normalized()) @ nrm).normalized()
        b = Tn[i].cross(nrm)
        rr = r(i) if callable(r) else r
        rings.append([bm.verts.new(Pp[i] + rr * (math.cos(TAU * k / N) * nrm + math.sin(TAU * k / N) * b)) for k in range(N)])
    for i in range(n - 1): _bridge(bm, rings[i], rings[i + 1], mk)
    if cap:
        for ring in (rings[0], rings[-1]):
            f = bm.faces.new(ring); f.material_index = MI[mk]

def torus(bm, R, r, mk, M=I4, nu=40, nv=10, a0=0.0, a1=TAU):
    full = abs(a1 - a0 - TAU) < 1e-6
    nn = nu if full else nu + 1
    rings = []
    for i in range(nn):
        u = a0 + (a1 - a0) * i / nu
        c = Vector((R * math.cos(u), R * math.sin(u), 0))
        d = Vector((math.cos(u), math.sin(u), 0))
        rings.append([bm.verts.new(P(M, c + r * (math.cos(TAU * k / nv) * d + math.sin(TAU * k / nv) * Vector((0, 0, 1))))) for k in range(nv)])
    for i in range(nn if full else nn - 1):
        _bridge(bm, rings[i], rings[(i + 1) % nn], mk)
    if not full:
        for ring in (rings[0], rings[-1]):
            f = bm.faces.new(ring); f.material_index = MI[mk]

def strip_poly(path, t):
    """Offset a 2D polyline by +-t/2 (mitred) -> closed polygon."""
    n = len(path); L = []; R = []
    for i in range(n):
        p = Vector(path[i])
        if i == 0: d = (Vector(path[1]) - p).normalized(); nrm = Vector((-d.y, d.x)); s = 1
        elif i == n - 1: d = (p - Vector(path[i - 1])).normalized(); nrm = Vector((-d.y, d.x)); s = 1
        else:
            d0 = (p - Vector(path[i - 1])).normalized(); d1 = (Vector(path[i + 1]) - p).normalized()
            n0 = Vector((-d0.y, d0.x)); n1 = Vector((-d1.y, d1.x)); nrm = (n0 + n1).normalized()
            s = 1 / max(0.3, nrm.dot(n0))
        L.append(tuple(p + nrm * (t / 2) * s)); R.append(tuple(p - nrm * (t / 2) * s))
    return L + list(reversed(R))

def arc(cx, cy, r, a0, a1, n):
    return [(cx + r * math.cos(RAD(a0 + (a1 - a0) * k / n)), cy + r * math.sin(RAD(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]

def bar(bm, path, t, w, mk, d=(1, 0), origin=(0, 0, 0), w0=None):
    """Flat bar: 2D path (u along horizontal dir d, v = z), thickness t, width w across."""
    du = Vector((d[0], d[1], 0)).normalized(); dw = Vector((-du.y, du.x, 0))
    o = Vector(origin)
    M = Matrix(((du.x, dw.x, 0, o.x), (du.y, dw.y, 0, o.y), (0, 0, 1, o.z), (0, 0, 0, 1)))
    # prism local: x=u, y=w, z=v  -> need polygon in (u, v) extruded along w
    poly = strip_poly(path, t)
    a = [bm.verts.new(M @ Vector((u, -w / 2 if w0 is None else w0, v))) for u, v in poly]
    b = [bm.verts.new(M @ Vector((u, w / 2 if w0 is None else w0 + w, v))) for u, v in poly]
    n = len(poly)
    fs = [bm.faces.new(a), bm.faces.new(list(reversed(b)))]
    for i in range(n):
        j = (i + 1) % n; fs.append(bm.faces.new((a[i], a[j], b[j], b[i])))
    for f in fs: f.material_index = MI[mk]

def hexr(af, th):
    a = (th % (math.pi / 3)) - math.pi / 6
    return (af / 2) / math.cos(a)

# ------------------------------------------------------------------ output helpers
def to_object(bm, name):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    for v in bm.verts: v.co *= MM
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    mats = M_()
    for k in ORDER: me.materials.append(mats[k])
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=RAD(25))
    except Exception: pass
    return o, nonman

def nonmanifold(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    n = sum(1 for e in bm.edges if not e.is_manifold); bm.free(); return n

def apply_bool(o, cutter, op='DIFFERENCE'):
    m = o.modifiers.new('b', 'BOOLEAN'); m.operation = op; m.object = cutter; m.solver = 'EXACT'
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear(); old = o.data; o.data = me; bpy.data.meshes.remove(old)
    bpy.data.objects.remove(cutter, do_unlink=True)
    return o

def dims_mm(o):
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return [round((max(v[i] for v in bb) - min(v[i] for v in bb)) / MM, 1) for i in range(3)]

def out(o, slug, elev=22, azim=-35):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    # render-only scale: keep the bounding radius ~0.16 m so the camera (placed from the bbox radius)
    # stays inside the studio backdrop; larger radii put the camera outside it and render black.
    rad = 0.5 * Vector(o.dimensions).length
    k = min(1.0, 0.16 / rad) if rad > 0 else 1.0
    o.scale = (k, k, k); bpy.context.view_layer.update()
    pth = os.path.join(ROOT, "thumbs", slug + ".jpg")
    try:
        G['frame_and_render'](o, pth, elev=elev, azim=azim, samples=64)
        img = bpy.data.images.load(pth); px = img.pixels[:]; mx = max(max(px[0::4]), max(px[1::4])); bpy.data.images.remove(img)
        print("THUMB", slug, round(k, 3), round(mx, 3), flush=True)
        if mx < 0.05:
            sc = bpy.context.scene; sc.cycles.use_denoising = False
            try: G['frame_and_render'](o, pth, elev=elev, azim=azim, samples=160)
            finally: sc.cycles.use_denoising = True
    finally:
        o.scale = (1, 1, 1); o.location = (0, 0, 0); o.rotation_euler = (0, 0, 0); bpy.context.view_layer.update()

# ------------------------------------------------------------------ portable extinguishers
def ext_valve(bm, zv, s, Lh, handle_dir=(1, 0), gauge=True, valve_mk="chrome"):
    """Squeeze-grip valve on the cylinder collar. zv = collar top. Returns dict of key heights."""
    N = 48
    # hex nut + body + top boss
    lathe(bm, [(0, zv - 1.0, valve_mk), (lambda j, th: hexr(34 * s, th), zv - 1.0, valve_mk),
               (lambda j, th: hexr(34 * s, th), zv + 9 * s, valve_mk), (12.5 * s, zv + 9.5 * s, valve_mk),
               (12.5 * s, zv + 44 * s, valve_mk), (11 * s, zv + 50 * s, valve_mk), (0, zv + 52 * s, valve_mk)], N=N)
    du = Vector((handle_dir[0], handle_dir[1], 0)).normalized(); dw = Vector((-du.y, du.x, 0))
    zh = zv + 22 * s
    # carry handle (fixed)
    hp = [(4 * s, zh)] + [(Lh - 28 * s, zh - 2 * s)] + [(Lh - 28 * s + 18 * s * math.sin(RAD(a)), zh - 2 * s - 18 * s * (1 - math.cos(RAD(a))))
                                                        for a in (20, 45, 70, 90)]
    bar(bm, hp, 5 * s, 20 * s, valve_mk, d=handle_dir)
    # actuating lever (pivots on the valve top)
    zp = zv + 50.5 * s
    lp = [(-12 * s, zp - 4 * s), (0, zp + 2.5 * s), (14 * s, zp + 5.5 * s), (30 * s, zp + 3.5 * s), (Lh - 12 * s, zp - 10 * s), (Lh - 2.5 * s, zp - 9 * s)]
    bar(bm, lp, 5 * s, 18 * s, valve_mk, d=handle_dir)
    # pivot pin
    pc = du * (6 * s)
    pin_axis_M = Matrix(((du.x, 0, dw.x, 0), (du.y, 0, dw.y, 0), (0, 1, 0, 0), (0, 0, 0, 1)))   # local x->du, y->up, z->dw
    lathe(bm, [(0, -12 * s, "zinc"), (2.2 * s, -12 * s, "zinc"), (2.2 * s, 12 * s, "zinc"), (0, 12 * s, "zinc")], N=16,
          M=Matrix.Translation((pc.x, pc.y, zp)) @ pin_axis_M)
    # ring (locking) pin through handle and lever ears + pull ring
    rc = du * (26 * s); zr = zv + 38 * s
    lathe(bm, [(0, -17 * s, "zinc"), (1.8 * s, -17 * s, "zinc"), (1.8 * s, 13 * s, "zinc"), (1.2 * s, 14 * s, "zinc"), (0, 14 * s, "zinc")], N=12,
          M=Matrix.Translation((rc.x, rc.y, zr)) @ pin_axis_M)
    rp = rc - dw * (17 * s + 1.5 * s)
    Mr = Matrix.Translation((rp.x, rp.y, zr - 12 * s)) @ Matrix(((du.x, 0, dw.x, 0), (du.y, 0, dw.y, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    torus(bm, 12 * s, 1.5 * s, "zinc", M=Mr, nu=36, nv=8)
    # tamper seal (plastic tie through the pin ring)
    torus(bm, 5 * s, 0.6 * s, "yellow", M=Matrix.Translation((rp.x, rp.y, zr - 1 * s)) @ Matrix.Rotation(RAD(90), 4, 'Z') @
          Matrix(((du.x, 0, dw.x, 0), (du.y, 0, dw.y, 0), (0, 1, 0, 0), (0, 0, 0, 1))), nu=20, nv=6)
    zg = zv + 27 * s
    if gauge:
        Mg = T(0, 0, zg) @ FRONT          # gauge faces front (-y)
        lathe(bm, [(0, 0, "chrome"), (6 * s, 0, "chrome"), (6 * s, 16 * s, "chrome"), (14 * s, 16 * s, "chrome"), (14.5 * s, 17.5 * s, "chrome"),
                   (14.5 * s, 26 * s, "chrome"), (14 * s, 27 * s, "chrome"), (12.5 * s, 27 * s, "chrome"), (12.2 * s, 26 * s, "dial"), (0, 26 * s, "dial")], N=48, M=Mg)
        def sector(r0, r1, a0, a1, n=10):
            return [(r1 * math.cos(RAD(a0 + (a1 - a0) * k / n)), r1 * math.sin(RAD(a0 + (a1 - a0) * k / n))) for k in range(n + 1)] + \
                   [(r0 * math.cos(RAD(a1 - (a1 - a0) * k / n)), r0 * math.sin(RAD(a1 - (a1 - a0) * k / n))) for k in range(n + 1)]
        prism(bm, sector(7.5 * s, 10.5 * s, 60, 120), 25.9 * s, 26.35 * s, "gauge_g", Mg)
        prism(bm, sector(7.5 * s, 10.5 * s, 120, 160), 25.9 * s, 26.35 * s, "gauge_r", Mg)
        prism(bm, sector(7.5 * s, 10.5 * s, 20, 60), 25.9 * s, 26.35 * s, "gauge_r", Mg)
        prism(bm, [(-0.5 * s, 0), (0.5 * s, 0), (0.25 * s, 10 * s), (-0.25 * s, 10 * s)], 26.3 * s, 26.6 * s, "blackp", Mg @ Matrix.Rotation(RAD(-5), 4, 'Z'))
        lathe(bm, [(0, 26.2 * s, "blackp"), (1.4 * s, 26.2 * s, "blackp"), (1.4 * s, 26.9 * s, "blackp"), (0, 26.9 * s, "blackp")], N=12, M=Mg)
    return dict(zh=zh, zp=zp, zg=zg, zo=zv + 30 * s, top=zp + 5.5 * s + 2.5 * s)

def ext_cylinder(bm, R, zc, hc, rcol, hz, mk="red", label=None, bot_r=9.0, N=96):
    a_end = math.acos(rcol / R)
    z_neck = zc - hc
    z_sh = z_neck - hz * math.sin(a_end)
    rows = [(0, 4.0, mk), (R * 0.55, 2.6, mk), (R - bot_r, 0.0, mk)]
    for k in range(1, 6):
        a = RAD(90 * k / 6); rows.append((R - bot_r + bot_r * math.sin(a), bot_r - bot_r * math.cos(a), mk))
    rows.append((R, bot_r, mk))
    if label:
        rows += [(R, label[0], mk), (R, label[1], mk)]
    rows.append((R, z_sh, mk))
    for k in range(1, 13):
        a = a_end * k / 12
        rows.append((R * math.cos(a), z_sh + hz * math.sin(a), mk if k < 12 else "chrome"))
    rows += [(rcol, zc - 1.5, "chrome"), (rcol - 1.5, zc, "chrome"), (0, zc, "chrome")]
    mfun = None
    if label:
        def mfun(m, th, z):
            d = abs(((th - RAD(270)) + math.pi) % TAU - math.pi)
            return "label" if (m == mk and label[0] < z < label[1] and d < RAD(80)) else m
    lathe(bm, rows, N=N, mfun=mfun)
    return z_sh

def build_abc(D, H, W, hose):
    """Stored-pressure ABC dry chemical extinguisher, front (gauge, label) facing -y, handle toward +x."""
    bm = bmesh.new()
    R = D / 2
    s = 1.0 if D > 95 else 0.82
    Hv = 58 * s
    zc = H - Hv
    zlab = (0.24 * zc, 0.70 * zc)
    ext_cylinder(bm, R, zc, 9 * s, 19 * s, 0.5 * R, label=zlab)
    if hose:
        Lh = W - (R + 20)
    else:
        Lh = 86.0
    v = ext_valve(bm, zc, s, Lh, (1, 0), gauge=True)
    zo = v["zo"]
    Mo = T(0, 0, zo) @ ROTY_90           # outlet boss toward -x
    if hose:
        lathe(bm, [(0, 0, "chrome"), (8 * s, 0, "chrome"), (8 * s, 26 * s, "chrome"), (9.5 * s, 26 * s, "zinc"), (9.5 * s, 50 * s, "zinc"),
                   (8 * s, 51 * s, "zinc"), (0, 51 * s, "zinc")], N=32, M=Mo)
        zclip = 0.36 * H
        xh = -(R + 12)
        path = catmull([(-50 * s, 0, zo), (-64 * s, 0, zo - 8), (xh + 2, 0, zo - 48), (xh, 0, zo - 110), (xh, 0, zclip + 34)], n=10)
        sweep(bm, path, 8.0, "rubber", N=16)
        # nozzle (ferrule + tapered nozzle) hanging in the clip
        Mn = T(xh, 0, zclip + 36) @ ROTX180
        lathe(bm, [(0, 0, "zinc"), (9.5, 0, "zinc"), (9.5, 16, "zinc"), (10.5, 16.5, "blackp"), (10.5, 30, "blackp"), (6.5, 76, "blackp"),
                   (5.5, 78, "blackp"), (3.8, 78, "rubber"), (3.8, 75, "rubber"), (0, 75, "rubber")], N=32, M=Mn)
        # retaining strap + nozzle clip
        lathe(bm, [(R - 0.6, zclip, "zinc"), (R + 1.2, zclip, "zinc"), (R + 1.2, zclip + 14, "zinc"), (R - 0.6, zclip + 14, "zinc")], N=96, closed=True)
        box(bm, -R - 1.5, xh + 7, -6, 6, zclip + 1, zclip + 13, "zinc")
        torus(bm, 11.5, 1.6, "zinc", M=T(xh, 0, zclip + 7), nu=32, nv=8)
    else:
        lathe(bm, [(0, 0, "chrome"), (8 * s, 0, "chrome"), (8 * s, 24 * s, "chrome"), (8.5 * s, 25 * s, "blackp"), (8.5 * s, 34 * s, "blackp"),
                   (5.5 * s, 56 * s, "blackp"), (4.5 * s, 57 * s, "blackp"), (3 * s, 57 * s, "rubber"), (3 * s, 54 * s, "rubber"), (0, 54 * s, "rubber")], N=32, M=Mo)
    return bm, dict(R=R, Lh=Lh, top=v["top"])

def build_co2(D, H, W):
    """5 lb CO2: steel cylinder, chrome brass valve, rigid discharge tube to a swivel horn stored beside the cylinder."""
    bm = bmesh.new()
    R = D / 2; s = 1.0
    Hv = 58
    zc = H - Hv
    ext_cylinder(bm, R, zc, 10, 17, 0.62 * R, label=(0.24 * zc, 0.66 * zc), bot_r=16)
    v = ext_valve(bm, zc, s, 92, (0, -1), gauge=False)
    # safety burst-disc nut (rear)
    lathe(bm, [(0, 0, "chrome"), (lambda j, th: hexr(14, th), 0, "chrome"), (lambda j, th: hexr(14, th), 22, "chrome"), (0, 22, "chrome")],
          N=24, M=T(0, 0, zc + 20) @ ROTXm90)
    zo = v["zo"]
    lathe(bm, [(0, 0, "chrome"), (8, 0, "chrome"), (8, 22, "chrome"), (0, 22, "chrome")], N=24, M=T(0, 0, zo) @ ROTY_90)
    xa = -(W - R - 31.75)              # horn axis x so that overall width = W
    zt = zo - 62                       # horn throat (swivel) height
    path = catmull([(-18, 0, zo), (-34, 0, zo), (xa + 10, 0, zo - 8), (xa, 0, zt + 26), (xa, 0, zt + 8)], n=10)
    sweep(bm, path, 6.5, "alu", N=16)
    lathe(bm, [(0, 0, "chrome"), (lambda j, th: hexr(19, th), 0, "chrome"), (lambda j, th: hexr(19, th), 12, "chrome"), (0, 12, "chrome")],
          N=36, M=T(xa, 0, zt + 10) @ ROTX180)
    Lhn = 205.0
    Mh = T(xa, 0, zt) @ ROTX180
    lathe(bm, [(0, 0, "blackp"), (11, 0, "blackp"), (11, 18, "blackp"), (31.75, Lhn, "blackp"), (31.75, Lhn + 3, "blackp"),
               (29.6, Lhn + 3, "blackp"), (8.0, 20, "blackp"), (0, 20, "blackp")], N=64, M=Mh)
    # horn holder: strap around the cylinder, bracket and ring around the horn
    zs = zt - 120
    rh = 11 + (31.75 - 11) * (zt - zs - 18) / (Lhn - 18)
    lathe(bm, [(R - 0.6, zs - 7, "zinc"), (R + 1.2, zs - 7, "zinc"), (R + 1.2, zs + 7, "zinc"), (R - 0.6, zs + 7, "zinc")], N=96, closed=True)
    box(bm, -R - 1.0, xa + rh + 1, -6, 6, zs - 6, zs + 6, "zinc")
    torus(bm, rh + 2.0, 1.8, "zinc", M=T(xa, 0, zs), nu=40, nv=8)
    return bm, dict(R=R, xa=xa)

# ------------------------------------------------------------------ extinguisher wall hook
def build_hook():
    t = 2.7; W = 50.8
    path = [(t / 2, 50.8)] + [(t / 2, 6.0)] + arc(6.0, 6.0, 6.0 - t / 2, 180, 270, 5)[1:] + \
           [(21.75 + t / 2 - (6.0 - t / 2), t / 2)] + arc(21.75 + t / 2 - (6.0 - t / 2), 6.0, 6.0 - t / 2, 270, 360, 5)[1:] + [(23.9, 14.29)]
    bm = bmesh.new()
    bar(bm, path, t, W, "blackp", d=(0, -1))
    o, _ = to_object(bm, "safety-hook")
    holes = [(0, 40.0, 9.53), (-14.0, 22.0, 6.35), (14.0, 22.0, 6.35)]
    for (x, z, d) in holes:
        cb = bmesh.new()
        lathe(cb, [(0, -6, "blackp"), (d / 2, -6, "blackp"), (d / 2, 6, "blackp"), (0, 6, "blackp")], N=32, M=T(x, 0, z) @ ROTX90)
        for vv in cb.verts: vv.co *= MM
        me = bpy.data.meshes.new("cut"); cb.to_mesh(me); cb.free()
        c = bpy.data.objects.new("cut", me); bpy.context.scene.collection.objects.link(c)
        apply_bool(o, c)
    for p in o.data.polygons: p.material_index = MI["blackp"]; p.use_smooth = True
    try: o.data.set_sharp_from_angle(angle=RAD(25))
    except Exception: pass
    return o, nonmanifold(o)

# ------------------------------------------------------------------ semi-recessed extinguisher cabinet
def build_ext_cabinet():
    bm = bmesh.new(); M = FRONT
    tw, th_, td = 9.5 * IN, 24 * IN, 6 * IN          # tub W x H x D
    ow, oh = 13.5 * IN, 28.5 * IN                     # outside trim
    proj = 3.5 * IN                                   # projection from wall (door face)
    zt = proj - 9.5                                   # trim front face; door 9.5 mm thick in front of it
    back = -(td - proj)                               # tub back, inside the wall
    tt = 1.5
    cup(bm, [(zt - 0.2, tw, th_, 3), (back, tw, th_, 3)], [(zt - 0.2, tw - 2 * tt, th_ - 2 * tt, 2), (back + tt, tw - 2 * tt, th_ - 2 * tt, 2)],
        "white", M)
    ringloop(bm, [(0, ow, oh, 25), (zt - 12, ow, oh, 25), (zt - 3.2, ow - 8, oh - 8, 21), (zt, ow - 22, oh - 22, 14),
                  (zt, tw - 1.0, th_ - 1.0, 2.6), (0, tw - 1.0, th_ - 1.0, 2.6)], "white", M)
    dw, dh = tw + 6, th_ + 6
    ringloop(bm, [(zt, dw, dh, 3), (proj, dw, dh, 3), (proj, dw - 36, dh - 36, 2), (zt, dw - 36, dh - 36, 2)], "white", M)
    loft(bm, [(zt + 3, dw - 32, dh - 32, 2), (zt + 6, dw - 32, dh - 32, 2)], "glass", M)
    # pull handle on the latch stile
    xs = dw / 2 - 9
    path = catmull([(xs, -proj - 0.5, -45), (xs, -proj - 16, -38), (xs, -proj - 16, 38), (xs, -proj - 0.5, 45)], n=6)
    path = [(p.x, p.y, p.z) for p in path]
    sweep(bm, path, 4.0, "chrome", N=12)
    # piano hinge on the left stile
    lathe(bm, [(0, -dh / 2 + 6, "chrome"), (3.2, -dh / 2 + 6, "chrome"), (3.2, dh / 2 - 6, "chrome"), (0, dh / 2 - 6, "chrome")], N=16,
          M=T(-dw / 2 - 1.5, -proj + 4.5, 0))
    return bm, dict(tw=tw, th=th_, td=td, ow=ow, oh=oh, proj=proj)

# ------------------------------------------------------------------ smoke alarm
def build_smoke():
    D = 5.58 * IN; Hh = 1.99 * IN; R = D / 2
    rows = [(0, 0, "white"), (R - 4, 0, "white"), (R, 3, "white"), (R, 13.5, "white"), (R - 1.1, 14.3, "white"), (R - 1.1, 15.3, "white"),
            (R, 16.0, "white"), (R - 0.4, 22, "white"), (R - 3.0, 28, "white"), (R - 8, 33, "white"), (R - 16, 36.6, "white"), (50, 38.0, "white"),
            (33, 38.0, "white"), (31.5, 39.0, "white")]
    slot = lambda j, th: 30.0 - (2.2 if ((th / TAU * 24) % 1.0) < 0.45 else 0.0)
    rows += [(30.0, 40.2, "white"), (slot, 40.6, "white"), (slot, 46.6, "white"), (30.0, 47.0, "white"), (28.5, 49.4, "white"),
             (22, Hh, "white"), (0, Hh, "white")]
    bm = bmesh.new()
    lathe(bm, rows, N=144)
    loft(bm, [(37.2, 24, 12, 4, 0, -41.5), (39.8, 23, 11, 3.5, 0, -41.5)], "white")          # test / silence button
    lathe(bm, [(0, 37.4, "ledr"), (2.2, 37.4, "ledr"), (2.2, 38.6, "ledr"), (1.4, 39.4, "ledr"), (0, 39.6, "ledr")], N=16, M=T(0, 41.5, 0))
    return bm, dict(D=D, H=Hh)

# ------------------------------------------------------------------ manual pull station
def build_pull():
    H = 5.5 * IN; W = 4 * IN; D = 1.4375 * IN
    bm = bmesh.new(); M = FRONT
    loft(bm, [(0, W, H, 8), (26, W, H, 8), (29.5, W - 4, H - 4, 6.5), (30.2, W - 6, H - 6, 5.5)], "redpc", M)
    loft(bm, [(30.0, 66, 28, 4, 0, 38), (31.4, 65, 27, 3.6, 0, 38)], "redpc", M)              # push-in panel (dual action)
    loft(bm, [(29.5, 72, 20, 6, 0, 8), (33.5, 72, 20, 6, 0, 8), (D, 69, 17, 5, 0, 8)], "redpc", M)   # pull-down handle
    loft(bm, [(29.8, 72, 4, 1.5, 0, -3.5), (30.4, 72, 4, 1.5, 0, -3.5)], "blackp", M)         # handle shadow gap
    lathe(bm, [(0, 28, "chrome"), (6.5, 28, "chrome"), (6.5, 31.5, "chrome"), (6.0, 32.2, "chrome"), (0, 32.2, "chrome")], N=32,
          M=M @ T(0, -46, 0))                                                                   # reset key lock
    box(bm, -0.7, 0.7, -2.6, 2.6, 32.0, 32.5, "blackp", M @ T(0, -46, 0))
    return bm, dict(H=H, W=W, D=D)

# ------------------------------------------------------------------ wall horn / strobe
def build_horn_strobe():
    L = 142.0; W = 119.0; D = 64.0
    bm = bmesh.new(); M = FRONT
    loft(bm, [(0, W, L, 10), (50, W, L, 10), (56, W - 6, L - 6, 8), (58, W - 9, L - 9, 6.5)], "redpc", M)
    loft(bm, [(57.6, 66, 30, 3, 0, 36), (58.6, 66, 30, 3, 0, 36)], "white", M)                # reflector
    lathe(bm, [(0, -20, "glass"), (1.6, -20, "glass"), (1.6, 20, "glass"), (0, 20, "glass")], N=12, M=M @ T(0, 36, 59.6) @ ROTY90)  # xenon tube
    loft(bm, [(57.5, 72, 36, 6, 0, 36), (61.5, 70, 34, 6, 0, 36), (D, 64, 28, 5, 0, 36)], "lens", M)   # strobe lens
    for k in range(6):
        y = -12 - 9 * k
        loft(bm, [(57.8, 78, 3.6, 1.6, 0, y), (58.25, 78, 3.6, 1.6, 0, y)], "blackp", M)      # horn grille slots
    return bm, dict(L=L, W=W, D=D)

# ------------------------------------------------------------------ sprinklers
def npt_half_thread(bm, L=13.0):
    """1/2-14 NPT external taper thread, small end at z=0, with 11 mm water way."""
    Pt = IN / 14
    h = 0.8 * Pt
    rmaj0 = (0.75843 * IN + h) / 2                                 # E0 (small-end pitch dia) + thread height
    rmin0 = rmaj0 - h
    N = 48
    saved = G['PH']; G['PH'] = (0.0, 0.038, 0.5, 0.538)           # NPT: crest/root flats ~0.038 P, 0.8 P deep
    try:
        def rfun(z, k):
            tp = z / 32.0
            r = (rmaj0, rmaj0, rmin0, rmin0)[k] + tp
            r = min(r, rmin0 - 0.25 + z)                            # 45 deg lead chamfer
            u = (z - (L - 1.2 * Pt)) / (1.2 * Pt)
            if u > 0:
                u = min(1, u); u = u * u * (3 - 2 * u)
                r = max(r, rmin0 + tp + h * u)
            return r
        G['helix_surface'](bm, Pt, 0.0, L, N, rfun)
        G['weld'](bm, Pt * 1e-4)
    finally:
        G['PH'] = saved
    eps = Pt * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    rb = 5.5
    ib = [bm.verts.new((rb * math.cos(math.atan2(v.co.y, v.co.x)), rb * math.sin(math.atan2(v.co.y, v.co.x)), 0.0)) for v in bot]
    it = [bm.verts.new((rb * math.cos(math.atan2(v.co.y, v.co.x)), rb * math.sin(math.atan2(v.co.y, v.co.x)), L)) for v in top]
    _bridge(bm, bot, ib, "brass"); _bridge(bm, ib, it, "brass"); _bridge(bm, it, top, "brass")
    for f in bm.faces: f.material_index = MI["brass"]
    return rmaj0

def build_sprinkler(upright):
    bm = bmesh.new()
    L = 13.0
    npt_half_thread(bm, L)
    flat = lambda j, th: min(13.0, 11.1 / max(1e-6, abs(math.sin(th))))
    zb = L + 9.5
    lathe(bm, [(0, L - 0.6, "bronze"), (flat, L - 0.6, "bronze"), (flat, L + 7.0, "bronze"), (11.0, L + 8.5, "bronze"), (7.0, zb, "bronze"), (0, zb, "bronze")], N=72)
    lathe(bm, [(0, zb - 0.3, "brass"), (5.0, zb - 0.3, "brass"), (5.0, zb + 1.6, "brass"), (3.6, zb + 2.2, "brass"), (0, zb + 2.2, "brass")], N=32)  # cap/button
    zb0 = zb + 2.0; zb1 = zb0 + 20.0                                     # 5 mm x 20 mm glass bulb
    lathe(bm, [(0, zb0, "bulbred"), (1.0, zb0 + 0.3, "bulbred"), (1.8, zb0 + 1.3, "bulbred"), (2.5, zb0 + 3.5, "bulbred"), (2.5, zb1 - 3.5, "bulbred"),
               (1.8, zb1 - 1.2, "bulbred"), (1.0, zb1 - 0.3, "bulbred"), (0, zb1, "bulbred")], N=24)
    lathe(bm, [(0, zb1 - 0.4, "brass"), (2.6, zb1 - 0.4, "brass"), (2.6, 50.5, "brass"), (0, 50.5, "brass")], N=24)        # load screw
    lathe(bm, [(0, 46.0, "bronze"), (4.0, 46.0, "bronze"), (4.8, 47.0, "bronze"), (4.8, 51.5, "bronze"), (0, 51.5, "bronze")], N=32)  # frame boss
    for sx in (1, -1):
        arm = catmull([(sx * 10.8, 0, L + 5.0), (sx * 12.2, 0, L + 14), (sx * 12.0, 0, 37.5), (sx * 8.8, 0, 44.2), (sx * 3.0, 0, 48.6)], n=6)
        sweep(bm, arm, lambda i: 2.6, "bronze", N=12)
    if upright:
        Rd = 33.0 / 2
        rim = lambda j, th: Rd - (3.6 if ((th / TAU * 20 + 0.5) % 1.0) < 0.3 else 0.0)
        rows = [(0, 57.0, "bronze"), (4.0, 56.95, "bronze"), (8.0, 56.5, "bronze"), (12.0, 55.5, "bronze"), (rim, 54.0, "bronze"),
                (rim, 52.8, "bronze"), (12.0, 54.3, "bronze"), (8.0, 55.3, "bronze"), (4.8, 55.6, "bronze"), (4.8, 51.3, "bronze"), (0, 51.3, "bronze")]
    else:
        Rd = 25.0 / 2
        rim = lambda j, th: Rd - (3.4 if ((th / TAU * 16 + 0.5) % 1.0) < 0.28 else 0.0)
        rows = [(0, 57.0, "bronze"), (8.6, 57.0, "bronze"), (rim, 56.8, "bronze"), (rim, 55.6, "bronze"), (8.6, 55.6, "bronze"),
                (4.8, 55.6, "bronze"), (4.8, 51.3, "bronze"), (0, 51.3, "bronze")]
    lathe(bm, rows, N=160)
    if not upright:                                   # pendent: inlet up, deflector down
        for v in bm.verts: v.co.z = 57.0 - v.co.z
    return bm, dict(Rd=Rd)

# ------------------------------------------------------------------ edge-lit exit sign
def exit_letters(s=19.05, H=152.4):
    """Block capitals E X I T, 6 in high with 3/4 in stroke. Returns list of polygons (x, y)."""
    wE, wX, wT, g = 66.0, 76.0, 72.0, 17.0
    total = wE + wX + s + wT + 3 * g
    x = -total / 2; polys = []
    R = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    polys += [R(x, 0, x + s, H), R(x, H - s, x + wE, H), R(x, H / 2 - s / 2, x + wE * 0.86, H / 2 + s / 2), R(x, 0, x + wE, s)]
    x += wE + g
    wd = s * 1.32                                      # horizontal width of a diagonal stroke ~ s perpendicular
    polys += [[(x, 0), (x + wd, 0), (x + wX, H), (x + wX - wd, H)], [(x + wX - wd, 0), (x + wX, 0), (x + wd, H), (x, H)]]
    x += wX + g
    polys += [R(x, 0, x + s, H)]
    x += s + g
    polys += [R(x, H - s, x + wT, H), R(x + wT / 2 - s / 2, 0, x + wT / 2 + s / 2, H - s + 0.5)]
    return polys, total

def build_exit():
    Wt = 13.0 * IN; Ht = (11 + 1 / 8) * IN; Dc = 3.0 * IN; Dh = 1.75 * IN; tp = 0.375 * IN
    bm = bmesh.new()
    zc0 = Ht - 15.0                                              # canopy
    loft(bm, [(zc0, 120.0, Dc, 10), (Ht - 2.0, 120.0, Dc, 10), (Ht, 117.0, Dc - 3, 8.5)], "alu")
    lathe(bm, [(0, Ht - 75 + 30, "alu"), (9.5, Ht - 75 + 30, "alu"), (9.5, zc0 + 1, "alu"), (0, zc0 + 1, "alu")], N=32)       # stem
    zh0 = Ht - 75.0; zh1 = zh0 + 40.0                            # header housing (extruded aluminium)
    Mh = T(-Wt / 2, 0, (zh0 + zh1) / 2) @ ROTY90
    loft(bm, [(0, 40.0, Dh, 8), (Wt, 40.0, Dh, 8)], "alu", Mh)
    pw = Wt - 19.0; ph = zh0 + 6.0
    loft(bm, [(-tp / 2, pw, ph, 3.0, 0, ph / 2), (tp / 2, pw, ph, 3.0, 0, ph / 2)], "acrylic", FRONT)
    polys, total = exit_letters()
    y0 = (zh0 - 152.4) / 2
    for poly in polys:
        prism(bm, [(x, y + y0) for x, y in poly], tp / 2 - 0.1, tp / 2 + 0.35, "exitred", FRONT)
    return bm, dict(W=Wt, H=Ht, Dc=Dc, Dh=Dh, tp=tp, pw=pw, ph=ph, letters=total)

# ------------------------------------------------------------------ emergency twin-head light
def build_emergency():
    W = (9 + 5 / 16) * IN; H = (4 + 9 / 16) * IN; D = (2 + 7 / 8) * IN
    bm = bmesh.new(); M = FRONT
    loft(bm, [(0, W, H, 14), (40, W, H, 14), (46, W - 6, H - 6, 11.5), (48, W - 10, H - 10, 9.5)], "white", M)
    for sx in (-1, 1):
        Mc = M @ T(sx * 78.0, 12.0, 0)
        lathe(bm, [(0, 44, "white"), (31.0, 44, "white"), (31.0, 50.5, "white"), (29.0, 52.0, "white"), (0, 52.0, "white")], N=64, M=Mc)
        lathe(bm, [(0, 40, "white"), (26.0, 40, "white"), (26.0, 66, "white"), (24.5, 70, "white"), (21.8, 71.0, "white"),
                   (21.0, 71.1, "lens"), (14.0, 72.4, "lens"), (0, D, "lens")], N=64, M=Mc)
        for k in range(3):
            a = RAD(90 + 120 * k)
            lathe(bm, [(0, 68.0, "led"), (2.6, 68.0, "led"), (2.6, 70.0, "led"), (0, 70.0, "led")], N=12, M=Mc @ T(8 * math.cos(a), 8 * math.sin(a), 0))
    loft(bm, [(47.0, 13, 8, 2, 0, -30), (50.5, 12, 7, 1.8, 0, -30)], "redpc", M)           # push-to-test switch
    lathe(bm, [(0, 47.0, "ledg"), (2.5, 47.0, "ledg"), (2.5, 48.6, "ledg"), (1.4, 49.8, "ledg"), (0, 50.1, "ledg")], N=16, M=M @ T(0, -14, 0))
    return bm, dict(W=W, H=H, D=D)

# ------------------------------------------------------------------ ISO 7010 style decals
def e003(bm, cx, cy, z, size, M):
    loft(bm, [(z, size, size, size * 0.04, cx, cy), (z + 0.3, size, size, size * 0.04, cx, cy)], "isogreen", M)
    a = size * 0.40; b = size * 0.14
    cross = [(cx + b, cy + b), (cx + a, cy + b), (cx + a, cy - b), (cx + b, cy - b), (cx + b, cy - a), (cx - b, cy - a),
             (cx - b, cy - b), (cx - a, cy - b), (cx - a, cy + b), (cx - b, cy + b), (cx - b, cy + a), (cx + b, cy + a)]
    prism(bm, cross, z + 0.25, z + 0.5, "isowhite", M)

def e010(bm, cx, cy, z, size, M):
    loft(bm, [(z, size, size, size * 0.04, cx, cy), (z + 0.3, size, size, size * 0.04, cx, cy)], "isogreen", M)
    k = size * 0.031; hx, hy = cx - size * 0.05, cy - size * 0.03
    heart = []
    for i in range(56):
        t = TAU * i / 56
        heart.append((hx + k * 16 * math.sin(t) ** 3, hy + k * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))))
    prism(bm, heart, z + 0.25, z + 0.5, "isowhite", M)
    kb = size * 0.017
    bolt = [(6, 16), (-8, -1), (1, -1), (-6, -19), (10, 3), (1, 3), (9, 16)]
    prism(bm, [(hx + kb * x, hy + kb * y) for x, y in bolt], z + 0.45, z + 0.7, "isogreen", M)
    c = (cx + size * 0.31, cy + size * 0.31); a = size * 0.11; b = size * 0.04
    prism(bm, [(c[0] + b, c[1] + b), (c[0] + a, c[1] + b), (c[0] + a, c[1] - b), (c[0] + b, c[1] - b), (c[0] + b, c[1] - a), (c[0] - b, c[1] - a),
               (c[0] - b, c[1] - b), (c[0] - a, c[1] - b), (c[0] - a, c[1] + b), (c[0] - b, c[1] + b), (c[0] - b, c[1] + a), (c[0] + b, c[1] + a)],
          z + 0.25, z + 0.5, "isowhite", M)

# ------------------------------------------------------------------ first-aid wall cabinet
def build_first_aid():
    W = 9.75 * IN; H = 12.0 * IN; D = 3.25 * IN
    bm = bmesh.new(); M = FRONT
    loft(bm, [(0, W - 4, H - 4, 4), (66, W - 4, H - 4, 4)], "white", M)                       # body
    loft(bm, [(65, W, H, 5), (77, W, H, 5), (79, W - 4, H - 4, 3)], "white", M)                # lid / door
    lathe(bm, [(0, -H / 2 + 12, "zinc"), (3.2, -H / 2 + 12, "zinc"), (3.2, H / 2 - 12, "zinc"), (0, H / 2 - 12, "zinc")], N=16,
          M=T(-W / 2 - 1.2, -67.0, 0))                                                          # piano hinge
    loft(bm, [(78.5, 16, 42, 5, W / 2 - 22, 0), (D, 14, 40, 4, W / 2 - 22, 0)], "blackp", M)   # snap latch tab
    e003(bm, 0, 40, 78.9, 110, M)
    return bm, dict(W=W, H=H, D=D)

# ------------------------------------------------------------------ AED wall cabinet
def build_aed():
    W = 16.0 * IN; H = 14.625 * IN; D = 8.375 * IN
    bm = bmesh.new(); M = FRONT
    dz0 = D - 18.0
    cup(bm, [(dz0, W - 4, H - 4, 6), (0, W - 4, H - 4, 6)], [(dz0, W - 6.4, H - 6.4, 5), (1.2, W - 6.4, H - 6.4, 5)], "white", M)
    wy = -40.0; ww, wh = 330.0, 230.0
    ringloop(bm, [(dz0, W, H, 6), (D - 2, W, H, 6), (D, W - 4, H - 4, 4), (D, ww, wh, 6, 0, wy), (dz0, ww, wh, 6, 0, wy)], "white", M)
    loft(bm, [(D - 8, ww + 6, wh + 6, 7, 0, wy), (D - 5, ww + 6, wh + 6, 7, 0, wy)], "acrylic", M)    # window
    hx = (W / 2 + ww / 2) / 2
    loft(bm, [(D - 0.5, 22, 92, 6, hx, wy), (D + 9, 20, 90, 5, hx, wy)], "blackp", M)  # pull handle
    for zz in (-110, 110):
        lathe(bm, [(0, zz - 25, "zinc"), (4.0, zz - 25, "zinc"), (4.0, zz + 25, "zinc"), (0, zz + 25, "zinc")], N=16, M=T(-W / 2 - 2.5, -(dz0 + 6), 0))
    top_band_c = (H / 2 + (wy + wh / 2)) / 2
    e010(bm, 0, top_band_c, D, 80.0, M)
    return bm, dict(W=W, H=H, D=D, ww=ww, wh=wh)

# ------------------------------------------------------------------ catalog
S = {
    "abc25": {"label": "Stored-pressure 2.5 lb ABC extinguisher spec sheet (14.26 in high, 3.25 in cylinder, 100 psi)", "url": "https://argo.webstaurantstore.com/documents/specsheets/kidde_pro_25_specsheet.pdf"},
    "abc5": {"label": "5 lb ABC stored-pressure extinguisher spec sheet (16 3/8 in H, 7 1/4 in W, 4 1/4 in dia)", "url": "https://www.webstaurantstore.com/documents/specsheets/4725abc.pdf"},
    "abc5b": {"label": "5 lb ABC extinguisher datasheet (16.375 in H, 7.25 in W, 4.25 in dia; anodized aluminium valve)", "url": "https://www.qrfs.com/content/attachments/Datasheet_BFE5ABC.pdf"},
    "abc10": {"label": "10 lb ABC tall stored-pressure extinguisher spec sheet (21 in H, 7 3/4 in W, 5 1/8 in dia)", "url": "https://www.webstaurantstore.com/documents/specsheets/47210abc.pdf"},
    "co2a": {"label": "5 lb CO2 extinguisher product data sheet (17.0 in H, 5.25 in cylinder, 850 psi)", "url": "https://firealarm.com/wp-content/uploads/2025/11/KL_PDS_Pro5CD-M-4_466180.pdf"},
    "co2b": {"label": "5 lb CO2 extinguisher with tube and horn (17 3/4 in H, 8 1/4 in W, 5 1/4 in D)", "url": "https://www.webstaurantstore.com/amerex-322-5-lb-carbon-dioxide-bc-fire-extinguisher-with-tube-and-horn-1712-ul-rating-5b-c/62B1712.html"},
    "hook": {"label": "5 lb extinguisher wall bracket (2 x 1 x 2 in, 9/16 in hook, 3/4 in depth, 2x 1/4 + 1x 3/8 in holes)", "url": "https://www.uline.com/Product/Detail/H-5932/Fire-Protection/Fire-Extinguisher-Bracket-5-lb-Standard-Wall-Mount"},
    "cab": {"label": "Semi-recessed cabinet catalog (10 lb tub 9 1/2 x 24 x 6 in, trim 13 1/2 x 28 1/2 in, 3 1/2 in depth)", "url": "https://www.webstaurantstore.com/documents/specsheets/472a116.pdf"},
    "cab2": {"label": "Semi-recessed 10 lb cabinet (3 in projection, rolled-edge trim, piano hinge, acrylic window)", "url": "https://www.uline.com/Product/Detail/H-5800/Fire-Protection/Fire-Extinguisher-Cabinet-Semi-Recessed-10-lb"},
    "smoke": {"label": "Hard-wired smoke alarm spec sheet (5.58 in dia x 1.99 in high)", "url": "https://cdn.shopify.com/s/files/1/0932/8060/files/SMI100-AC_SpecSheet.pdf"},
    "pull": {"label": "Manual pull station data sheet (5 1/2 x 4 x 1 7/16 in, Lexan, single/dual action)", "url": "https://s3.amazonaws.com/sdepot.com/lit/BRK001/PSDA_DS.pdf"},
    "horn": {"label": "Wall horn/strobe data sheet (5.6 x 4.7 x 2.5 in incl. lens; 4x4 / double-gang box)", "url": "https://s3.amazonaws.com/s3-absupply-net/pdf/System-Sensor-P2R-Notification-Device-data-sheet.pdf"},
    "tfp151": {"label": "K5.6 standard response upright/pendent data sheet (5 mm bulb, 2-1/4 in / 57.2 mm, 7/16 in make-in, 155 F/68 C = red)", "url": "https://www.hedestoker.dk/files/TFP151-11-2021.pdf"},
    "f1fr": {"label": "K5.6 glass-bulb upright/pendent data sheet (2 1/4 in length; 1 in pendent and 1 3/8 in upright figure callouts)", "url": "https://irp.cdn-website.com/2e69e278/files/uploaded/Reliable+5.6k+QR+GB+Model+F1FR56.pdf"},
    "npt": {"label": "ASME B1.20.1 NPT table: 1/2-14 NPT, OD 0.840 in, taper 1:16, L2 0.5337 in", "url": "https://en.wikipedia.org/wiki/National_pipe_thread"},
    "exit": {"label": "Edge-lit LED exit sign (13 in W x 11 1/8 in H, 3 in overall / 1 3/4 in depth, 6 in letters x 3/4 in stroke)", "url": "https://www.zoro.com/lithonia-lighting-edge-lit-exit-sign-silver-1-faces-led-universal-mount-not-battery-powered-edg-1-r-m6/i/G1747961/"},
    "exit2": {"label": "Edge-lit exit sign spec sheet (6 in characters, 3/4 in stroke; extruded aluminium housing, steel canopy)", "url": "https://lsicorp.com/lighting/wp-content/uploads/sites/2/CRELX-Specsheet-072026.pdf"},
    "exit3": {"label": "Edge-lit exit sign (UV-stabilised clear acrylic edge-lit panel, 3/8 in)", "url": "https://www.webstaurantstore.com/lavex-industrial-single-face-aluminum-clear-recessed-led-exit-sign-with-edge-lighting-and-green-lettering-ac-only/6951REDGCB.html"},
    "emerg": {"label": "Dual-head thermoplastic LED emergency light (9 5/16 W x 4 9/16 H x 2 7/8 D in)", "url": "https://www.webstaurantstore.com/cls-white-low-profile-dual-head-thermoplastic-led-emergency-light-with-battery-backup-02-emw/69502EMW.html"},
    "fa": {"label": "25-person metal first-aid cabinet (12 x 9.75 x 3.25 in, steel)", "url": "https://www.lawsonproducts.com/products/25-person-medium-metal-smartcompliance-cabinet-without-medications-1690284"},
    "aed": {"label": "Standard surface-mount AED wall cabinet (16 W x 14 5/8 H x 8 3/8 D in, white powder coat, window, recessed handle)", "url": "https://www.webstaurantstore.com/standard-surface-mount-aed-wall-cabinet/479AMP16SQB.html"},
    "iso7010": {"label": "ISO 7010 safe-condition signs (green square; E001 exit, E003 first aid)", "url": "https://en.wikipedia.org/wiki/ISO_7010"},
}

def fin(x): return f"{x / IN:.2f} in"

def models():
    L = []
    def add(slug, build, name, std, key, kw, summary, specs, src, ref, elev=22, azim=-35, orbit="20deg 70deg auto"):
        L.append(dict(slug=slug, build=build, name=name, std=std, key=key, kw=kw, summary=summary, specs=specs, src=src, ref=ref,
                      elev=elev, azim=azim, orbit=orbit))
    for (lb, D, H, W, hose, src, ul) in ((2.5, 82.55, 362.2, None, False, ["abc25"], "1-A:10-B:C"),
                                        (5, 107.95, 415.925, 184.15, True, ["abc5", "abc5b"], "3-A:40-B:C"),
                                        (10, 130.175, 533.4, 196.85, True, ["abc10"], "4-A:80-B:C")):
        tag = str(lb).replace(".", "_")
        specs = [["Agent", "Monoammonium phosphate (ABC) dry chemical"], ["Capacity", f"{lb} lb"],
                 ["Overall height", f"{H:.1f} mm ({fin(H)})"], ["Cylinder diameter", f"{D:.1f} mm ({fin(D)})"]]
        if W: specs.append(["Overall width (handle to hose)", f"{W:.1f} mm ({fin(W)})"])
        specs += [["Valve", "Squeeze-grip, metal lever/handle, ring pin + tamper seal, pressure gauge"],
                  ["Discharge", "Hose + nozzle, stored in a clip" if hose else "Nozzle on valve (no hose)"],
                  ["Origin", "Cylinder base at z=0; gauge/label face -Y"]]
        add(f"safety-abc-{tag}lb", (lambda D=D, H=H, W=W, hose=hose: build_abc(D, H, W or 0, hose)), f"{lb} lb ABC dry chemical extinguisher",
            "Spec basis: manufacturer spec sheet (stored-pressure ABC)", f"{lb} lb ABC · H {H:.0f} mm · Ø{D:.1f} mm cylinder",
            f"fire extinguisher {lb} lb abc dry chemical stored pressure monoammonium phosphate gauge pin hose nozzle",
            f"Stored-pressure multipurpose dry chemical extinguisher ({lb} lb class). Red cylinder with a blank instruction label, squeeze-grip valve "
            f"with carry handle, lever, pivot pin, ring pin with tamper seal and a pressure gauge with green operable arc"
            + (", plus discharge hose and nozzle held in a strap clip." if hose else ", with a short nozzle straight on the valve."),
            specs, src, "Overall height, width and cylinder diameter from the cited spec sheet; valve parts proportioned to fit.")
    add("safety-co2-5lb", lambda: build_co2(133.35, 450.85, 209.55), "5 lb CO2 extinguisher with horn", "Spec basis: 5 lb CO2 spec sheets",
        "5 lb CO2 · H 451 mm · Ø133 mm · W 210 mm", "co2 carbon dioxide fire extinguisher 5 lb horn bc electrical",
        "Carbon dioxide extinguisher, 5 lb class (850 psi). Red steel cylinder, chrome-plated brass squeeze-grip valve with ring pin and burst-disc nut, "
        "rigid discharge tube to a swivel horn stored upright beside the cylinder in a strap holder. No gauge (CO2 units are checked by weight).",
        [["Agent", "Carbon dioxide, 5 lb"], ["Overall height", "450.9 mm (17.75 in)"], ["Cylinder diameter", "133.4 mm (5.25 in)"],
         ["Overall width (incl. horn)", "209.6 mm (8.25 in)"], ["Operating pressure", "850 psi"], ["Origin", "Cylinder base at z=0; handle toward -Y, horn on -X"]],
        ["co2b", "co2a"], "Height/width from the tube-and-horn 5 lb CO2 listing; cylinder diameter and pressure from the 5 lb CO2 data sheet.")
    add("safety-ext-hook", build_hook, "Extinguisher wall hook (5 lb)", "Spec basis: 5 lb standard wall bracket", "50.8 × 50.8 mm · 14.3 mm hook · 19 mm throat",
        "fire extinguisher hook bracket wall mount j hook 5 lb", "Stamped, powder-coated steel J-hook that the extinguisher valve neck hangs on: 2 in square back plate "
        "with two 1/4 in and one 3/8 in screw holes, 3/4 in throat and 9/16 in lip.",
        [["Overall", "2 W × 1 D × 2 H in"], ["Hook height", "14.3 mm (9/16 in)"], ["Throat depth", "19.05 mm (3/4 in)"], ["Holes", "2 × Ø6.35 mm, 1 × Ø9.53 mm"],
         ["Sheet", "2.7 mm steel, black powder coat"], ["Origin", "Wall plane y=0, bottom of hook at z=0"]], ["hook"], "Dimensions from the bracket listing.", elev=18, azim=-50)
    add("safety-ext-cabinet-semi", build_ext_cabinet, "Semi-recessed extinguisher cabinet (10 lb)", "Spec basis: 10 lb semi-recessed cabinet catalog",
        "Tub 241 × 610 × 152 mm · trim 343 × 724 mm · 89 mm projection", "fire extinguisher cabinet semi recessed 10 lb full glass door rolled trim",
        "Semi-recessed steel cabinet for a 10 lb extinguisher: 22 ga tub set 2 1/2 in into the wall, radius-corner rolled trim projecting 3 1/2 in, "
        "full-glass door with chrome pull and piano hinge. White powder coat; empty.",
        [["Tub (W × H × D)", "9 1/2 × 24 × 6 in"], ["Outside trim", "13 1/2 × 28 1/2 in"], ["Projection from wall", "3 1/2 in (88.9 mm)"],
         ["Recess depth", "2 1/2 in (63.5 mm)"], ["Door", "Full glass, chrome pull, piano hinge"], ["Origin", "Wall plane y=0, cabinet centre at z=0"]],
        ["cab", "cab2"], "Tub, trim and depth from the 10 lb semi-recessed row of the cited catalog.", elev=12, azim=-35)
    add("safety-smoke-alarm", build_smoke, "Ceiling smoke alarm", "Spec basis: hard-wired residential smoke alarm",
        "Ø141.7 × 50.5 mm", "smoke alarm detector ceiling ionization photoelectric hardwired test button",
        "Round ceiling smoke alarm: mounting base, cover with seam line, slotted sensing-chamber cage, test/silence button and alarm LED. White ABS.",
        [["Diameter", "141.7 mm (5.58 in)"], ["Height", "50.5 mm (1.99 in)"], ["Origin", "Mounting face at z=0, alarm faces +Z (rotate 180° for ceiling)"]],
        ["smoke"], "Diameter and height from the cited spec sheet.", elev=48, azim=-30)
    add("safety-pull-station", build_pull, "Fire alarm manual pull station", "Spec basis: dual-action manual station data sheet",
        "139.7 × 101.6 × 36.5 mm", "fire alarm pull station manual call point dual action red",
        "Dual-action manual pull station (push the upper panel, then pull the handle down) with reset key lock. Red polycarbonate; no printed legend.",
        [["Height", "139.7 mm (5 1/2 in)"], ["Width", "101.6 mm (4 in)"], ["Depth", "36.5 mm (1 7/16 in)"], ["Mounting", "Single-gang / surface back box"],
         ["Origin", "Wall plane y=0, centre"]], ["pull"], "Overall size from the cited data sheet.", elev=14, azim=-32)
    add("safety-horn-strobe", build_horn_strobe, "Wall horn/strobe", "Spec basis: wall horn/strobe data sheet", "142 × 119 × 64 mm",
        "horn strobe fire alarm notification appliance wall red", "Wall-mount fire alarm horn/strobe: red housing, clear prismatic strobe lens over a white "
        "reflector and xenon tube, and horn grille slots. Plain (unmarked) cover.",
        [["Height", "142 mm (5.6 in)"], ["Width", "119 mm (4.7 in)"], ["Depth incl. lens", "64 mm (2.5 in)"], ["Mounting", "4 × 4 in or double-gang box"],
         ["Origin", "Wall plane y=0, centre"]], ["horn"], "Body including lens from the cited data sheet.", elev=14, azim=-32)
    for up in (False, True):
        kind = "upright" if up else "pendent"
        add(f"safety-sprinkler-{kind}", (lambda up=up: build_sprinkler(up)), f"K5.6 {kind} sprinkler, 68 °C red bulb",
            "Spec basis: K5.6 standard-response sprinkler data sheets · ASME B1.20.1 1/2-14 NPT", f"K5.6 · 1/2 NPT · 57 mm · 5 mm red bulb", f"fire sprinkler head {kind} k5.6 1/2 npt 155f 68c red glass bulb standard response",
            f"Standard-response {kind} spray sprinkler: bronze frame with two arms, 5 mm × 20 mm red (155 °F / 68 °C) glass bulb, load screw, "
            f"{'33 mm umbrella deflector with 20 tines' if up else '25 mm flat deflector with 16 tines'} and a true 1/2-14 NPT taper thread.",
            [["K-factor", "5.6 gpm/psi½ (80 metric)"], ["Thread", "1/2-14 NPT, 1:16 taper (modelled helix)"], ["Overall length", "57 mm (2 1/4 in)"],
             ["Nominal make-in", "11.1 mm (7/16 in)"], ["Bulb", "5 mm, red = 155 °F / 68 °C"], ["Deflector", "Ø33 mm" if up else "Ø25 mm"],
             ["Origin", "Thread end at z=0, deflector up" if up else "Deflector at z=0, thread up"]],
            ["tfp151", "f1fr", "npt"], "Length, make-in, bulb size and colour code from the TFP151-type data sheet; deflector diameter from the figure callouts; NPT per ASME B1.20.1.",
            elev=12, azim=-30)
    add("safety-exit-sign-edge-lit", build_exit, "Edge-lit LED exit sign (red EXIT)", "Spec basis: edge-lit LED exit sign listings (6 in × 3/4 in legend)",
        "330 × 283 mm · 6 in letters", "exit sign edge lit led red letters acrylic panel ceiling mount emergency",
        "Ceiling-mount edge-lit LED exit sign: brushed aluminium canopy, stem and header housing holding a clear acrylic blade with red EXIT legend "
        "(6 in letters, 3/4 in stroke). Single face, no chevrons fitted.",
        [["Overall width", "330.2 mm (13 in)"], ["Overall height", "282.6 mm (11 1/8 in)"], ["Canopy depth", "76.2 mm (3 in)"],
         ["Housing depth", "44.5 mm (1 3/4 in)"], ["Panel", "9.5 mm (3/8 in) clear acrylic"], ["Letters", "152.4 mm high, 19.05 mm stroke"],
         ["Origin", "Panel bottom at z=0, ceiling plane at z=282.6 mm"]], ["exit", "exit2", "exit3"],
        "Overall size, depths and legend size from the cited listings.", elev=10, azim=-28)
    add("safety-emergency-light-twin", build_emergency, "Twin-head LED emergency light", "Spec basis: dual-head thermoplastic emergency light",
        "236.5 × 115.9 × 73.0 mm", "emergency light twin head battery backup led egress wall",
        "Wall/ceiling emergency light with two adjustable round LED heads (3 LEDs each), push-to-test switch and charge indicator. White 5VA thermoplastic.",
        [["Width", "236.5 mm (9 5/16 in)"], ["Height", "115.9 mm (4 9/16 in)"], ["Depth", "73.0 mm (2 7/8 in)"], ["Battery", "3.6 V NiCd, 90 min"],
         ["Origin", "Wall plane y=0, centre"]], ["emerg"], "Overall size from the cited listing.", elev=14, azim=-30)
    add("safety-first-aid-cabinet", build_first_aid, "Wall first-aid cabinet (25 person)", "Spec basis: 25-person metal cabinet · ISO 7010 E003 sign",
        "247.7 × 304.8 × 82.6 mm", "first aid kit cabinet wall metal 25 person ansi green cross",
        "Steel wall-mount first-aid cabinet with piano-hinged lid, snap latch and an ISO 7010 E003 first-aid sign (white cross on safety green).",
        [["Width", "247.7 mm (9.75 in)"], ["Height", "304.8 mm (12 in)"], ["Depth", "82.6 mm (3.25 in)"], ["Material", "Steel, white powder coat"],
         ["Origin", "Wall plane y=0, centre"]], ["fa", "iso7010"], "Cabinet size from the cited listing.", elev=14, azim=-30)
    add("safety-aed-cabinet", build_aed, "AED wall cabinet", "Spec basis: standard surface-mount AED cabinet · AED safe-condition sign",
        "406.4 × 371.5 × 212.7 mm", "aed cabinet defibrillator wall surface mount window",
        "Surface-mount steel cabinet for an AED (not included): white powder coat, large clear window, recessed-style pull handle, barrel hinges and a "
        "green AED sign (heart, lightning bolt and cross).",
        [["Width", "406.4 mm (16 in)"], ["Height", "371.5 mm (14 5/8 in)"], ["Depth", "212.7 mm (8 3/8 in)"], ["Window", "330 × 230 mm acrylic"],
         ["Origin", "Wall plane y=0, centre"]], ["aed", "iso7010"], "Overall size from the cited listing; window and sign proportioned to the door.", elev=14, azim=-32)
    return L

def run():
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True); os.makedirs(os.path.join(ROOT, "thumbs"), exist_ok=True)
    M_()
    only = os.environ.get("SAFETY_ONLY")
    entries = []; report = []
    for m in models():
        slug = m["slug"]
        if only and slug not in only.split(","): continue
        try:
            G['clear_scene_objects']()
            res = m["build"]()
            if isinstance(res[0], bpy.types.Object):
                o, nonman = res
            else:
                bm, info = res
                o, nonman = to_object(bm, slug)
            o.name = slug
            dx, dy, dz = dims_mm(o)
            out(o, slug, elev=m["elev"], azim=m["azim"])
            tris = G['tri_count'](o)
            entries.append({
                "slug": slug, "name": m["name"], "family": "Fire & life safety", "standard": m["std"], "category": "Safety",
                "key": m["key"], "keywords": m["kw"], "summary": m["summary"],
                "specs": m["specs"] + [["Modelled size (X × Y × Z)", f"{dx} × {dy} × {dz} mm"]], "tris": tris,
                "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": m["orbit"],
                "sources": [S[k] for k in m["src"]][:3], "reference": m["ref"],
            })
            report.append(dict(slug=slug, tris=tris, nonmanifold_edges=nonman, size_mm=[dx, dy, dz]))
            print("BUILT", slug, tris, nonman, dx, dy, dz, flush=True)
        except Exception:
            tb = traceback.format_exc(); print(tb)
            report.append(dict(slug=slug, error=tb))
    if not only: G['save_catalog'](NAME, entries)
    return report

try:
    rep = run()
    G['mark_done'](NAME, {"ok": True, "models": rep})
except Exception:
    tb = traceback.format_exc(); print(tb)
    G['mark_done'](NAME, {"ok": False, "error": tb})
