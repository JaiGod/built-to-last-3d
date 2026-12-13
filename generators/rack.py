"""Built to Last - 19-inch rack family (run in background Blender: blender -b studio.blend --python rack.py).

EIA-310-E geometry used throughout (mm):
  1U = 44.45; panel height = 44.45*n - 0.794; panel width 482.6; mounting-hole centres 465.1 apart (x = +/-232.55);
  hole pattern per U at 6.35 / 22.225 / 38.1 from the U boundary (12.7-15.875-15.875 spacing); min opening 450.
Models: 4-post open frame racks 42U/24U/12U, 2-post 42U relay rack, 1U-4U blank panels, 1U/2U vented panels,
1U 24-port keystone patch panel, 1U brush panel, 2U D-ring cable manager, 1U/2U vented cantilever shelves,
M6 cage nut, M6x16 pan-head rack screw, generic 1U server chassis 700 mm deep.
Built in millimetres, scaled to metres. Front of every rack item faces -Y.
"""
import bpy, os, sys, math, json, bmesh, traceback
from mathutils import Vector

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "rack"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
CUR = [0]

U = 44.45
HOLE_X = 232.55
HOLE_OFFS = (6.35, 22.225, 38.1)
PANEL_W = 482.6
def panel_h(n): return 44.45 * n - 0.794
PZ0 = 0.397          # panel bottom sits 1/64" above the U boundary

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

def circle_pts(cu, cv, r, N=16):
    return [(cu + r * math.cos(2 * math.pi * k / N), cv + r * math.sin(2 * math.pi * k / N)) for k in range(N)]

def stadium_pts(cu, cv, length, width, N=6, vertical=False):
    r = width / 2; h = max(0.0, length / 2 - r); pts = []
    for k in range(N + 1):
        th = -math.pi / 2 + math.pi * k / N; pts.append((h + r * math.cos(th), r * math.sin(th)))
    for k in range(N + 1):
        th = math.pi / 2 + math.pi * k / N; pts.append((-h + r * math.cos(th), r * math.sin(th)))
    if vertical: return [(cu - y, cv + x) for x, y in pts]
    return [(cu + x, cv + y) for x, y in pts]

def sweep(bm, path, r, N=10):
    path = [Vector(p) for p in path]; rings = []; pu = None; pw = None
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

def loop_strip(bm, x0, x1, path):
    """Closed loop of rectangular-section strip: path = closed list of (y,z) centre-line points of the
    strip's inner/outer faces given as pairs [(yz_in, yz_out), ...]; strip spans x0..x1."""
    n = len(path); R = []
    for (pi, po) in path:
        R.append([bm.verts.new((x0, pi[0], pi[1])), bm.verts.new((x0, po[0], po[1])),
                  bm.verts.new((x1, po[0], po[1])), bm.verts.new((x1, pi[0], pi[1]))])
    fs = []
    for i in range(n):
        a = R[i]; b = R[(i + 1) % n]
        for k in range(4):
            kk = (k + 1) % 4; fs.append(bm.faces.new((a[k], a[kk], b[kk], b[k])))
    _mark(fs)

# ------------------------------------------------------------------ object helpers
def bm_obj(bm, name):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o

def append_mesh(bm, me, mi):
    vm = [bm.verts.new(Vector(v.co)) for v in me.vertices]
    for p in me.polygons:
        try:
            f = bm.faces.new([vm[i] for i in p.vertices]); f.material_index = mi
        except ValueError:
            pass

def holed(bm, mi, build_solid, build_cutters):
    """Build a solid and a set of cutters in their own bmeshes, boolean-difference (EXACT), append to bm."""
    a = bmesh.new(); build_solid(a); bmesh.ops.recalc_face_normals(a, faces=a.faces)
    c = bmesh.new(); build_cutters(c); bmesh.ops.recalc_face_normals(c, faces=c.faces)
    oa = bm_obj(a, "solid_tmp"); oc = bm_obj(c, "cut_tmp")
    m = oa.modifiers.new('b', 'BOOLEAN'); m.operation = 'DIFFERENCE'; m.object = oc; m.solver = 'EXACT'
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(oa.evaluated_get(dg))
    append_mesh(bm, me, mi)
    bpy.data.objects.remove(oa, do_unlink=True); bpy.data.objects.remove(oc, do_unlink=True)
    bpy.data.meshes.remove(me)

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

# ------------------------------------------------------------------ materials
def M_POWDER(): return G['material']("BlackPowderCoat", (0.016, 0.016, 0.018), 0.0, 0.55)
def M_ZINC(): return G['material']("ZincPlatedSteel", (0.70, 0.71, 0.73), 1.0, 0.33)
def M_PLASTIC(): return G['material']("DarkGreyPlastic", (0.035, 0.036, 0.04), 0.0, 0.45)
def M_NYLON(): return G['material']("BlackNylonBristle", (0.008, 0.008, 0.009), 0.0, 0.85)
def M_LED(): return G['material']("GreenLED", (0.05, 0.75, 0.15), 0.0, 0.25)

# ------------------------------------------------------------------ EIA helpers
def eia_hole_z(z0, n):
    return [z0 + u * U + o for u in range(n) for o in HOLE_OFFS]

def ear_slot_cutters(c, h, y0, y1, x_list=(-HOLE_X, HOLE_X)):
    """Two M6 clearance slots per ear (6.6 x 10 mm obround), at the outermost EIA holes of the span."""
    n = round((h + 0.794) / U)
    zs = (6.35 - PZ0, n * U - 6.35 - PZ0)
    for x in x_list:
        for z in zs:
            prism(c, stadium_pts(x, z, 10.0, 6.6), 'y', y0, y1)

def flat_panel(bm, h, depth_ret, t=1.52, extra_cut=None, ret_half=222.25):
    """Formed 16 ga panel: face (y 0..t) + top/bottom returns; slots in the ears (+ optional extra cut-outs)."""
    def solid(a):
        CUR[0] = 0
        box(a, -PANEL_W / 2, PANEL_W / 2, 0, t, 0, h)
    def cuts(c):
        ear_slot_cutters(c, h, -2, t + 2)
        if extra_cut: extra_cut(c)
    holed(bm, 0, solid, cuts)
    CUR[0] = 0
    if depth_ret > t:
        box(bm, -ret_half, ret_half, t, depth_ret, 0, t)
        box(bm, -ret_half, ret_half, t, depth_ret, h - t, h)

# ------------------------------------------------------------------ racks
def rail_profile(xi, xw, yf, web, lip, t):
    """C rail for +x side, mounting flange at y=yf..yf+t (front face yf), web going +y."""
    return [(xi, yf), (xw, yf), (xw, yf + web), (xw - lip, yf + web), (xw - lip, yf + web - t),
            (xw - t, yf + web - t), (xw - t, yf + t), (xi, yf + t)]

def mirror_pts(pts, sx, sy):
    q = [(sx * x, sy * y) for x, y in pts]
    return list(reversed(q)) if sx * sy < 0 else q

def four_post(n, W, H, D, md, hf, t, style, web=60.0):
    bm = bmesh.new()
    z0 = hf if style == "frame" else (H - n * U) / 2
    if style == "frame":
        zr0, zr1 = hf, H - hf
    else:
        zr0, zr1 = 6.35, H - 50.8
    xw = 256.0 if style == "frame" else W / 2 - 6.35
    yf = -md / 2
    def rails(a):
        CUR[0] = 0
        base = rail_profile(225.0, xw, yf, web, 16.0, t)
        for sx in (1, -1):
            for sy in (1, -1):
                prism(a, mirror_pts(base, sx, sy), 'z', zr0, zr1)
    def cuts(c):
        for z in eia_hole_z(z0, n):
            for sx in (1, -1):
                for sy in (1, -1):
                    x = sx * HOLE_X; y = sy * (md / 2)
                    box(c, x - 4.75, x + 4.75, y - 6, y + 6, z - 4.75, z + 4.75)
    holed(bm, 0, rails, cuts)
    CUR[0] = 0
    if style == "frame":
        fl = 40.0
        for zb in (0.0, H - hf):
            for sx in (1, -1):        # side members along depth (C channel, open inward)
                pr = [(W / 2 - fl, zb), (W / 2, zb), (W / 2, zb + hf), (W / 2 - fl, zb + hf), (W / 2 - fl, zb + hf - t),
                      (W / 2 - t, zb + hf - t), (W / 2 - t, zb + t), (W / 2 - fl, zb + t)]
                prism(bm, [(sx * x, z) for x, z in pr], 'y', -D / 2, D / 2)
            for sy in (1, -1):        # front / rear cross members
                pr = [(D / 2 - fl, zb), (D / 2, zb), (D / 2, zb + hf), (D / 2 - fl, zb + hf), (D / 2 - fl, zb + hf - t),
                      (D / 2 - t, zb + hf - t), (D / 2 - t, zb + t), (D / 2 - fl, zb + t)]
                prism(bm, [(sy * y, z) for y, z in pr], 'x', -(W / 2 - fl), W / 2 - fl)
    else:
        ta = 6.35; leg = 50.8; Lb = md + 304.8
        for sx in (1, -1):            # welded 1/4" base angles
            pr = [(W / 2 - leg, 0), (W / 2, 0), (W / 2, leg), (W / 2 - ta, leg), (W / 2 - ta, ta), (W / 2 - leg, ta)]
            prism(bm, [(sx * x, z) for x, z in pr], 'y', -Lb / 2, Lb / 2)
            # top side ties along depth
            box(bm, sx * (W / 2 - ta), sx * (W / 2 - ta - 38.1), -md / 2 + web, md / 2 - web, H - 50.8, H - 50.8 + ta)
        for sy in (1, -1):            # top cross channels capping the rails
            y0 = sy * md / 2; y1 = sy * (md / 2 - web)
            yy0, yy1 = min(y0, y1), max(y0, y1)
            box(bm, -W / 2, W / 2, yy0, yy1, H - t, H)
            box(bm, -W / 2, W / 2, yy0, yy0 + t, H - 50.8, H - t)
            box(bm, -W / 2, W / 2, yy1 - t, yy1, H - 50.8, H - t)
        # lower cross ties between the base angles
        for sy in (1, -1):
            yc = sy * (md / 2 - web / 2)
            box(bm, -(W / 2 - leg), W / 2 - leg, yc - 19, yc + 19, 0, ta)
    return finalize(bm, f"rack4post{n}", [M_POWDER()])

def two_post(n, W, H, D, chan, t):
    bm = bmesh.new()
    z0 = 88.9; zc0 = 76.2; zc1 = H - 4.0
    xw = W / 2
    def chans(a):
        CUR[0] = 0
        pr = [(225.0, -chan / 2), (xw, -chan / 2), (xw, chan / 2), (225.0, chan / 2), (225.0, chan / 2 - t),
              (xw - t, chan / 2 - t), (xw - t, -chan / 2 + t), (225.0, -chan / 2 + t)]
        for sx in (1, -1):
            prism(a, mirror_pts(pr, sx, 1), 'z', zc0, zc1)
    def cuts(c):
        for z in eia_hole_z(z0, n):
            for sx in (1, -1):
                prism(c, circle_pts(sx * HOLE_X, z, 2.0, 12), 'y', -chan / 2 - 3, chan / 2 + 3)
    holed(bm, 0, chans, cuts)
    CUR[0] = 0
    for sx in (1, -1):                # base feet: L angle + saddle plate the channel bolts onto
        pr = [(xw - 76.2, 0), (xw, 0), (xw, 76.2), (xw - t, 76.2), (xw - t, t), (xw - 76.2, t)]
        prism(bm, [(sx * x, z) for x, z in pr], 'y', -D / 2, D / 2)
        box(bm, sx * (xw - t), sx * (xw - 76.2), -chan / 2, chan / 2, 76.2 - t, 76.2)
        box(bm, sx * (xw - t), sx * (xw - 76.2), -D / 2, -D / 2 + t, t, 76.2 - t)
        box(bm, sx * (xw - t), sx * (xw - 76.2), D / 2 - t, D / 2, t, 76.2 - t)
    # bottom cross channel (open upward) between feet
    xa = xw - 76.2
    box(bm, -xa, xa, -chan / 2, chan / 2, 0, t)
    box(bm, -xa, xa, -chan / 2, -chan / 2 + t, t, 76.2)
    box(bm, -xa, xa, chan / 2 - t, chan / 2, t, 76.2)
    # top cross member: plate + two stiffening flanges between the channels
    box(bm, -xw, xw, -chan / 2, chan / 2, H - t, H)
    box(bm, -225.0, 225.0, -chan / 2, -chan / 2 + t, H - 38.1, H - t)
    box(bm, -225.0, 225.0, chan / 2 - t, chan / 2, H - 38.1, H - t)
    return finalize(bm, f"rack2post{n}", [M_POWDER()])

# ------------------------------------------------------------------ panels
def blank(n):
    bm = bmesh.new(); h = panel_h(n)
    flat_panel(bm, h, 9.5)
    return finalize(bm, f"blank{n}u", [M_POWDER()])

def vented(n):
    bm = bmesh.new(); h = panel_h(n)
    rows = [h / 2] if n == 1 else [h * 0.29, h * 0.71]
    sl = 25.0 if n == 1 else 28.0
    def vents(c):
        for zc in rows:
            k = 0; x = -198.0
            while x <= 198.01:
                prism(c, stadium_pts(x, zc, sl, 4.5, N=4, vertical=True), 'y', -2, 3.6)
                x += 9.0
    flat_panel(bm, h, 9.5, extra_cut=vents)
    return finalize(bm, f"vented{n}u", [M_POWDER()])

KEY_W, KEY_H = 14.5, 16.0
def keystone_x():
    xs = []; pitch = 17.0; gap = 8.0; gw = 6 * pitch
    x0 = -(4 * gw + 3 * gap) / 2 + pitch / 2
    for g in range(4):
        for i in range(6): xs.append(x0 + g * (gw + gap) + i * pitch)
    return xs

def patch_panel():
    bm = bmesh.new(); h = panel_h(1)
    zc = h / 2 + 2.0
    def ports(c):
        for x in keystone_x():
            box(c, x - KEY_W / 2 - 0.2, x + KEY_W / 2 + 0.2, -2, 3.6, zc - KEY_H / 2 - 0.2, zc + KEY_H / 2 + 0.2)
        for g in range(4):            # write-on label windows are printed, not cut: none
            pass
    flat_panel(bm, h, 10.0, extra_cut=ports)
    return finalize(bm, "patch24", [M_POWDER()])

def brush_panel():
    bm = bmesh.new(); h = panel_h(1); zc = h / 2; ow, oh = 400.0, 20.0
    def slot(c):
        box(c, -ow / 2, ow / 2, -2, 3.6, zc - oh / 2, zc + oh / 2)
    flat_panel(bm, h, 9.5, extra_cut=slot)
    # brush strips: metal-backed nylon bristle bands behind the face, meeting at the centre line
    CUR[0] = 1
    for s in (1, -1):
        box(bm, -ow / 2 - 6, ow / 2 + 6, 1.52, 4.5, zc + s * 0.15, zc + s * (oh / 2 + 6))
    CUR[0] = 0
    for s in (1, -1):
        box(bm, -ow / 2 - 6, ow / 2 + 6, 4.5, 6.0, zc + s * (oh / 2 - 1), zc + s * (oh / 2 + 6))
    return finalize(bm, "brush1u", [M_POWDER(), M_NYLON()])

def dring_manager():
    bm = bmesh.new(); h = panel_h(2); zc = h / 2
    cw, ch = 38.1, 50.8
    def cut(c):
        for x in (-150.0, -50.0, 50.0, 150.0):
            box(c, x - cw / 2, x + cw / 2, -2, 3.6, zc - ch / 2, zc + ch / 2)
    flat_panel(bm, h, 9.5, extra_cut=cut)
    # five D-rings 3" high x 2" deep, 3 mm steel strip 12.7 mm wide
    th = 3.0; ringH = 76.2; ringD = 50.8; a = ringH / 2
    CUR[0] = 0
    for x in (-200.0, -100.0, 0.0, 100.0, 200.0):
        path = []; NS = 20
        for k in range(NS + 1):       # half-ellipse front; closing segment = straight back leg on the face
            ph = math.pi * k / NS
            outer = (-ringD * math.sin(ph), zc + a * math.cos(ph))
            inner = (-th - (ringD - 2 * th) * math.sin(ph), zc + (a - th) * math.cos(ph))
            path.append((inner, outer))
        loop_strip(bm, x - 6.35, x + 6.35, path)
    return finalize(bm, "dring2u", [M_POWDER()])

def shelf(n, depth, iw=435.0, t=1.52):
    bm = bmesh.new(); h = 43.2 if n == 1 else 88.0
    xi = iw / 2; xo = xi + t
    def tray(a):
        CUR[0] = 0
        box(a, -xi, xi, 0, depth, 0, t)
    def vents(c):
        nrows = 4 if n == 1 else 6
        pitchy = (depth - 40) / nrows
        for r in range(nrows):
            yc = 20 + pitchy * (r + 0.5)
            x = -198.0
            while x <= 198.01:
                pts = stadium_pts(yc, x, 40.0, 5.0, N=4)      # (y,x) pairs, long along depth
                prism(c, [(xx, yy) for yy, xx in pts], 'z', -2, t + 2)
                x += 12.0
    holed(bm, 0, tray, vents)
    CUR[0] = 0
    rear = 15.0 if n == 1 else 20.0; knee = 83.0 if n == 1 else 135.0
    for sx in (1, -1):
        pr = [(0, 0), (depth, 0), (depth, rear), (knee, h), (0, h)]
        prism(bm, pr, 'x', sx * xi, sx * xo)
    box(bm, -xi, xi, 0, t, t, 12.0)                  # front lip
    box(bm, -xi, xi, depth - t, depth, t, 12.0)      # rear lip
    def ears(a):
        CUR[0] = 0
        for sx in (1, -1):
            box(a, sx * xo, sx * PANEL_W / 2, 0, t, 0, h)
    def ecut(c):
        ear_slot_cutters(c, panel_h(n), -2, t + 2)
    holed(bm, 0, ears, ecut)
    return finalize(bm, f"shelf{n}u", [M_POWDER()])

# ------------------------------------------------------------------ fasteners
def crossr(th, R, w):
    p = th % (math.pi / 2); f = min(p, math.pi / 2 - p)
    return R / math.cos(f) if f <= math.atan2(w, R) else w / math.sin(f)

def screw_m6x16():
    d, P, L = 6.0, 1.0, 16.0; dk, k = 12.0, 4.6; mrec = 6.9
    N = 72; Lt = L - 2 * P
    bm = bmesh.new()
    rfun, rmaj, rmin = G['ext_thread'](d, P, L, Lt, N)
    G['helix_surface'](bm, P, 0.0, L, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    bm.faces.new(list(reversed(bot)))
    R = mrec / 2; w = 0.95
    specs = [lambda j: (dk / 2 - 0.25, L), lambda j: (dk / 2, L + 0.25), lambda j: (dk / 2, L + 1.9),
             lambda j: (5.75, L + 2.9), lambda j: (5.15, L + 3.7), lambda j: (4.4, L + 4.25),
             lambda j: (3.95, L + k - 0.08),
             lambda j: (crossr(2 * math.pi * j / N, R, w), L + k),
             lambda j: (crossr(2 * math.pi * j / N, R * 0.45, w * 0.75), L + k - 2.3)]
    G['add_rings'](bm, top, specs, N, close_center=L + k - 3.3)
    for v in bm.verts: v.co.z -= L
    return finalize(bm, "screwM6x16", [M_ZINC()])

def sq_r(s, j, N):
    th = 2 * math.pi * j / N
    a = ((th + math.pi / 4) % (math.pi / 2)) - math.pi / 4
    return (s / 2) / math.cos(a)

def cage_nut_m6():
    d, P = 6.0, 1.0; s, m = 12.2, 4.0
    N = 72; H = 0.866025 * P
    rmaj = d / 2 + 0.02 * P; rmin = d / 2 - 5 * H / 8 + 0.02 * P
    prof = (rmin, rmin, rmaj, rmaj); rcs = 0.54 * d; tn = math.tan(math.radians(60))
    def rfun(z, kk):
        return max(prof[kk], rcs - z * tn, rcs - (m - z) * tn)
    bm = bmesh.new()
    G['helix_surface'](bm, P, 0.0, m, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, m, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    last = G['add_rings'](bm, bot, [lambda j: (sq_r(s, j, N), 0.0), lambda j: (sq_r(s, j, N), m)], N)
    for j in range(N):
        bm.faces.new((last[j], last[(j + 1) % N], top[(j + 1) % N], top[j]))
    for v in bm.verts: v.co.z -= m          # nut occupies z -4..0 (front face = z 0)
    # spring-steel cage, 0.5 mm: side straps, rear hooks, front bearing plates, collar walls + snap wings
    CUR[0] = 0; ct = 0.5; hy = 4.0
    for sx in (1, -1):
        box(bm, sx * 6.1, sx * 6.6, -hy, hy, -m, 0.0)                 # strap along nut side
        box(bm, sx * 4.6, sx * 6.6, -hy, hy, -m - ct, -m)              # hook over nut back
        box(bm, sx * 4.1, sx * 6.6, -hy, hy, 0.0, ct)                  # bearing plate under rail
        pr = [(4.1, ct), (4.6, ct), (4.6, 2.5), (6.4, 2.5), (6.4, 2.8), (4.6, 3.1), (4.1, 3.1)]
        prism(bm, [(sx * x, z) for x, z in (pr if sx > 0 else list(reversed(pr)))], 'y', -hy, hy)
    return finalize(bm, "cagenutM6", [M_ZINC()])

# ------------------------------------------------------------------ 1U server
def server_1u(depth=700.0):
    bm = bmesh.new(); W, Hc = 437.0, 43.0; xb = W / 2
    CUR[0] = 0
    box(bm, -xb, xb, 0, depth, 0, Hc)
    def ears(a):
        CUR[0] = 0
        for sx in (1, -1):
            box(a, sx * xb, sx * PANEL_W / 2, 0, 2.0, 0, Hc)
    def ecut(c):
        ear_slot_cutters(c, panel_h(1), -2, 4)
    holed(bm, 0, ears, ecut)
    # 4 x 3.5" hot-swap carriers (101.6 mm drive width), latch handles, activity/status LEDs
    x0 = -214.0; cw = 101.6; gap = 2.0; zc0 = (Hc - 26.1) / 2
    for i in range(4):
        xa = x0 + i * (cw + gap); xbb = xa + cw
        CUR[0] = 1
        box(bm, xa, xbb, -1.5, 0, zc0, zc0 + 26.1)
        box(bm, xa + 6, xa + 70, -4.0, -1.5, zc0 + 3, zc0 + 9)          # release lever
        for k in range(5):                                             # vent ribs on carrier face
            xx = xa + 74 + k * 4.5
            box(bm, xx, xx + 2.0, -2.5, -1.5, zc0 + 4, zc0 + 22)
        CUR[0] = 2
        prism(bm, circle_pts(xa + 90, zc0 + 23.5, 1.0, 10), 'y', -2.0, -1.5)
    # control panel strip at right: power + reset buttons, LEDs
    xr = x0 + 4 * (cw + gap)
    CUR[0] = 1
    box(bm, xr, xb - 1.0, -1.0, 0, 4, Hc - 4)
    prism(bm, circle_pts(xr + 7, Hc - 10, 3.0, 16), 'y', -3.0, -1.0)
    prism(bm, circle_pts(xr + 7, 10, 1.6, 12), 'y', -2.0, -1.0)
    CUR[0] = 2
    prism(bm, circle_pts(xr + 7, Hc / 2, 1.0, 10), 'y', -1.6, -1.0)
    # rear: redundant PSU (54.5 x 40.25 module face), handle, C14 inlet; IO; low-profile slot bracket
    CUR[0] = 3
    px1 = xb - 3.0; px0 = px1 - 54.5; pz0 = 1.4; pz1 = pz0 + 40.25
    box(bm, px0, px1, depth, depth + 2.0, pz0, pz1)
    CUR[0] = 1
    box(bm, px0 + 8, px0 + 32, depth + 2.0, depth + 3.0, pz0 + 10, pz0 + 30)                    # C14 inlet surround
    sweep(bm, [(px1 - 8, depth + 2, pz0 + 6), (px1 - 8, depth + 16, pz0 + 10), (px1 - 8, depth + 16, pz1 - 10),
               (px1 - 8, depth + 2, pz1 - 6)], 2.2, N=10)
    for i, xa in enumerate((-200.0, -182.0)):        # 2 x RJ45
        box(bm, xa, xa + 16.0, depth, depth + 1.0, 14, 27.5)
    for i, xa in enumerate((-160.0, -145.0)):        # 2 x USB-A
        box(bm, xa, xa + 13.0, depth, depth + 1.0, 16, 22)
    box(bm, -125.0, -94.0, depth, depth + 1.0, 14, 26)      # VGA
    CUR[0] = 0
    box(bm, -60.0, 60.0, depth, depth + 0.8, 20.0, 38.4)    # horizontal expansion slot cover
    return finalize(bm, "server1u", [M_POWDER(), M_PLASTIC(), M_LED(), M_ZINC()])

# ------------------------------------------------------------------ run
SRC = {
    "eia": {"label": "RackSolutions - EIA-310 definition (1U 1.75 in, 1/2-5/8-5/8 in hole pattern, 465.1 mm hole spacing, 450 mm opening)",
            "url": "https://www.racksolutions.com/news/data-center-optimization/eia-310-definition/"},
    "ru": {"label": "Rack unit - panel height h = 44.45n - 0.794 mm", "url": "https://handwiki.org/wiki/Rack_unit"},
    "st42": {"label": "42U adjustable 4-post open rack spec (78 x 22.5 x 31.5 in, 73.5 in mount height, 2 mm steel)",
             "url": "https://www.cdw.ca/product/startech.com-42u-adjustable-4-post-open-server-rack-cabinet-black/620967"},
    "st12": {"label": "12U 4-post open frame rack datasheet (25.5 x 22.5 x 31.5 in, 18.3-39.4 in depth, square holes)",
             "url": "https://media.startech.com/cms/pdfs/4postrack12_datasheet.pdf"},
    "dc4r": {"label": "Open frame 4-post rack DC4R series (24U: 48.12 x 20.50 in, 24-36 in depth, 12 ga rails, 1/4 in base angles, RAL9005)",
             "url": "https://www.hammfg.com/dci/products/open-frame/dc4r"},
    "2p": {"label": "2-post relay rack spec sheet (42U: 78.62 x 20.25 x 15.00 in, 4 mm steel, 10-32 tapped)",
           "url": "https://cdn.shopify.com/s/files/1/0020/4433/0057/files/2Post-Rack-Official-Spec-2018.pdf"},
    "r2p": {"label": "2-post rack datasheet (3 in channel depth, EIA universal spacing)",
            "url": "https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/8897/R2P-Datasheet.pdf"},
    "pbfs": {"label": "Steel blank panels - 16 ga formed steel, 4 mounting points 1U-5U, RAL9005",
             "url": "https://www.hammfg.com/product/pbfs"},
    "ks": {"label": "Keystone module face 14.5 x 16.0 mm", "url": "https://en.wikipedia.org/wiki/Keystone_module"},
    "kp24": {"label": "24-port blank keystone patch panel datasheet (483 x 45 x 10 mm, SPCC steel)",
             "url": "https://downloads.trendnet.com/TC-KP24/datasheet/UK_datasheet_TC-KP24_(v1.0R).pdf"},
    "brush": {"label": "1U brush panel datasheet (482.6 x 44 x 9.5 mm, nylon brush, SPCC)",
              "url": "https://img-en.fs.com//file/datasheet/cmh-b1u-datasheet.pdf"},
    "dring": {"label": "2RU cable management panel: five rings 3 in H x 2 in D, four 1.5 x 2 in cutouts",
              "url": "https://www.legrand.us/network-infrastructure/racks-and-physical-support/rack-cable-management/cable-management-panel-five-horizontal-distribution-rings-3-in-h-x-2-in-d-four-1-5-in-x-2-in-cutouts-2-rack-units-3-5-in-x-19-in-black/p/808044916"},
    "sh1": {"label": "1U vented cantilever shelf datasheet (10 in deep, 435 mm internal width, 43.2 mm, SPCC)",
            "url": "https://www.mouser.com/datasheet/3/6177/1/cabshelfv1u_datasheet.pdf"},
    "sh1b": {"label": "1U 10 in rack shelf datasheet (16 gauge SPCC)", "url": "https://media.startech.com/cms/pdfs/cabshelf1u10_datasheet.pdf"},
    "sh2": {"label": "2U 16 in vented cantilever shelf datasheet (88 mm high, 16 in deep, SPCC)",
            "url": "https://www.mouser.com/datasheet/3/6177/1/cabshelfv_datasheet.pdf"},
    "cage": {"label": "M6 snap-in (cage) nuts for 0.375-0.38 in square holes (Wd 0.52 in, head ht 0.25 in, 1.7-2.6 mm panel)",
             "url": "https://www.mcmaster.com/products/snap-in-nuts/thread-size~m6/"},
    "cage2": {"label": "M6 cage nut datasheet (9.53 mm square cut-out, 13.72 mm wide, 1.83-2.64 mm panel, zinc plated)",
              "url": "https://nonprod.docs.rs-online.com/1c63/0900766b815835f2.pdf"},
    "iso7045": {"label": "DIN EN ISO 7045 pan head cross-recess screw table (M6: dk 12, k 4.6, H3 recess m 6.9)",
                "url": "https://fasten.it/norms/norm/din_en_iso_7045"},
    "srv": {"label": "1U chassis spec (437 x 43 mm, 4 x 3.5 in hot-swap bays, PSU 54.5 x 40.25 mm)",
            "url": "https://www.supermicro.com/products/chassis/1U/815/SC815TQC-R706CB"},
}

def S(*keys): return [SRC[k] for k in keys]

def render_and_export(o, slug, elev=22, azim=-35):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    rad = 0.5 * Vector(o.dimensions).length
    if rad > 0.15:                       # thumbnail only: shrink to the studio's working size (~0.12 m radius)
        o.scale = (0.12 / rad,) * 3
    G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=elev, azim=azim)
    o.scale = (1, 1, 1)

def entry(o, slug, name, std, key, kw, summ, specs, src, ref, orbit="-30deg 72deg auto"):
    return {"slug": slug, "name": name, "family": "19-inch rack & accessories", "standard": std, "category": "Computer",
            "key": key, "keywords": kw, "summary": summ, "specs": specs, "tris": G['tri_count'](o),
            "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": orbit, "sources": src, "reference": ref}

def run():
    E = []; nonman = {}
    def done(o, nm, slug, e, elev=22, azim=-35):
        render_and_export(o, slug, elev, azim); nonman[slug] = nm; E.append(e)

    only = os.environ.get("RACK_ONLY", "")
    def want(s): return (not only) or any(s.startswith(p) for p in only.split(","))

    # ---- 4-post racks
    for n, W, H, D, md, hf, t, style, srcs, extra in (
            (42, 571.5, 1981.2, 800.1, 736.6, 57.15, 2.0, "frame", ("st42", "eia"), "23.5-41 in adjustable"),
            (24, 520.7, 1222.2, 1066.8, 762.0, 77.7, 2.66, "angles", ("dc4r", "eia"), "24-36 in adjustable"),
            (12, 571.5, 647.7, 800.1, 736.6, 57.15, 2.0, "frame", ("st12", "eia"), "18.3-39.4 in adjustable")):
        slug = f"rack-4post-{n}u"
        if not want(slug): continue
        G['clear_scene_objects']()
        o, nm = four_post(n, W, H, D, md, hf, t, style)
        e = entry(o, slug, f"{n}U 4-post open frame rack", "EIA-310-E 19-inch",
                  f"{n}U · {W:.0f} W × {H:.0f} H mm · square holes · {md:.0f} mm rail depth",
                  f"{n}u 4 post open frame server rack 19 inch eia-310 square hole cage nut network rack",
                  f"Four-post open-frame 19-inch rack, {n}U of square-hole (9.5 mm) mounting rails punched to the EIA-310 "
                  f"1/2-5/8-5/8 in pattern at 465.1 mm centres. Modelled with the rails set to {md:.0f} mm front-to-rear "
                  f"({extra} on the real rack). Black powder-coated steel.",
                  [["Rack units", f"{n}U ({n * U:.1f} mm of rail)"], ["Overall height", f"{H:.1f} mm"],
                   ["Overall width", f"{W:.1f} mm"],
                   ["Base depth", f"{D:.1f} mm"], ["Rail depth (modelled)", f"{md:.1f} mm ({extra})"],
                   ["Mounting holes", "9.5 mm square, 465.1 mm centres, 3 per U"],
                   ["Material", f"{t:g} mm steel, black powder coat"],
                   ["Origin", "Floor, centre of rack; front faces -Y"]],
                  S(*srcs), "Overall size from the cited manufacturer sheet; rail hole positions from EIA-310-E. "
                  "Channel flange widths and foot pads are modelled estimates.")
        done(o, nm, slug, e, elev=18, azim=-32)

    slug = "rack-2post-42u"
    if want(slug):
        G['clear_scene_objects']()
        o, nm = two_post(42, 514.35, 1996.9, 381.0, 76.2, 4.0)
        done(o, nm, slug, entry(o, slug, "42U 2-post relay rack", "EIA-310-E 19-inch",
             "42U · 1997 H × 514 W × 381 D mm · 3 in channel · tapped holes",
             "42u 2 post relay rack telecom rack open frame 19 inch eia-310 10-32 tapped",
             "Two-post relay rack with 3 in (76.2 mm) deep channel uprights tapped 10-32 on both flanges to the EIA-310 "
             "universal pattern, bolted to L-angle feet and tied by a bottom channel and top member. Black powder-coated 4 mm steel.",
             [["Rack units", "42U"], ["Overall height", "1996.9 mm (78.62 in)"], ["Overall width", "514.4 mm (20.25 in)"],
              ["Base depth", "381 mm (15 in)"], ["Channel depth", "76.2 mm (3 in)"],
              ["Mounting holes", "10-32 tapped (Ø4.0 mm bore modelled), 465.1 mm centres"],
              ["Material", "4 mm steel, black powder coat"], ["Origin", "Floor, centre of rack; front faces -Y"]],
             S("2p", "r2p", "eia"), "Overall size from the 2-post rack spec sheet; channel depth from the R2P datasheet; "
             "hole pattern from EIA-310-E. Foot and top-member profiles are modelled estimates."), elev=18, azim=-32)

    # ---- blank panels
    for n in (1, 2, 3, 4):
        slug = f"rack-blank-{n}u"
        if not want(slug): continue
        G['clear_scene_objects']()
        o, nm = blank(n); h = panel_h(n)
        done(o, nm, slug, entry(o, slug, f"{n}U blank filler panel", "EIA-310-E 19-inch",
             f"482.6 × {h:.2f} mm · 16 ga steel · 4 M6 slots",
             f"{n}u blank panel filler panel rack blanking plate 19 inch",
             f"Formed 16-gauge steel blanking panel, {n}U, with top and bottom returns and four M6 clearance slots on the "
             "EIA hole positions. Closes unused rack space so cold air can't bypass the equipment. Black powder coat.",
             [["Height", f"{h:.2f} mm (44.45×{n} − 0.794)"], ["Width", "482.6 mm"], ["Thickness", "1.52 mm (16 ga)"],
              ["Return depth", "9.5 mm"], ["Mounting slots", "4 × 6.6 × 10 mm at 465.1 mm centres"],
              ["Origin", "Front face, bottom edge, centre"]],
             S("pbfs", "ru", "eia"), "Height formula and hole centres from EIA-310; gauge and 4-point mounting from the "
             "blank panel spec; return depth and slot length are modelled estimates.", "-25deg 75deg auto"), elev=20, azim=-28)

    for n in (1, 2):
        slug = f"rack-vented-{n}u"
        if not want(slug): continue
        G['clear_scene_objects']()
        o, nm = vented(n); h = panel_h(n)
        done(o, nm, slug, entry(o, slug, f"{n}U vented blank panel", "EIA-310-E 19-inch",
             f"482.6 × {h:.2f} mm · 4.5 mm vent slots at 9 mm pitch",
             f"{n}u vented panel perforated blank rack vent plate 19 inch",
             f"{n}U formed-steel filler panel with {'one row' if n == 1 else 'two rows'} of 4.5 mm obround vent slots "
             "for passive airflow, plus four M6 mounting slots. Black powder coat.",
             [["Height", f"{h:.2f} mm"], ["Width", "482.6 mm"], ["Thickness", "1.52 mm (16 ga)"],
              ["Vents", f"{'45' if n == 1 else '90'} × 4.5 mm obround slots, 9 mm pitch"],
              ["Mounting slots", "4 × 6.6 × 10 mm"], ["Origin", "Front face, bottom edge, centre"]],
             S("pbfs", "ru", "eia"), "Panel envelope from EIA-310; vent pattern is a modelled generic layout.",
             "-25deg 75deg auto"), elev=20, azim=-28)

    slug = "rack-patch-panel-24-keystone-1u"
    if want(slug):
        G['clear_scene_objects']()
        o, nm = patch_panel()
        done(o, nm, slug, entry(o, slug, "1U 24-port blank keystone patch panel", "EIA-310-E / keystone",
             "482.6 × 43.66 × 10 mm · 24 keystone ports",
             "24 port patch panel keystone cat6 cat5e 1u blank unloaded rj45",
             "Unloaded flat patch panel with 24 keystone openings in four groups of six, sized for the 14.5 × 16.0 mm "
             "keystone jack face (Cat6 jacks snap in). Black powder-coated steel.",
             [["Ports", "24 keystone (4 × 6)"], ["Opening", "14.9 × 16.4 mm (14.5 × 16.0 mm keystone face + clearance)"],
              ["Port pitch", "17 mm, 8 mm between groups"], ["Height", "43.66 mm (1U)"], ["Depth", "10 mm"],
              ["Origin", "Front face, bottom edge, centre"]],
             S("kp24", "ks", "eia"), "Envelope from the patch panel datasheet; keystone face size from the keystone standard "
             "module; port pitch is a modelled layout.", "-25deg 75deg auto"), elev=20, azim=-28)

    slug = "rack-brush-panel-1u"
    if want(slug):
        G['clear_scene_objects']()
        o, nm = brush_panel()
        done(o, nm, slug, entry(o, slug, "1U brush cable pass-through panel", "EIA-310-E 19-inch",
             "482.6 × 43.66 × 9.5 mm · 400 × 20 mm brush slot",
             "1u brush panel cable pass through brush strip rack grommet airflow",
             "1U steel panel with a 400 × 20 mm cable slot closed by two opposing nylon bristle strips, so cables pass "
             "through while air leakage is limited. Bristle mass is modelled as a solid band.",
             [["Height", "43.66 mm (1U)"], ["Width", "482.6 mm"], ["Depth", "9.5 mm"],
              ["Brush", "Nylon, two strips meeting on centre line"], ["Origin", "Front face, bottom edge, centre"]],
             S("brush", "eia"), "Envelope and brush material from the brush panel datasheet; slot size is a modelled estimate.",
             "-25deg 75deg auto"), elev=20, azim=-28)

    slug = "rack-dring-cable-manager-2u"
    if want(slug):
        G['clear_scene_objects']()
        o, nm = dring_manager()
        done(o, nm, slug, entry(o, slug, "2U horizontal D-ring cable manager", "EIA-310-E 19-inch",
             "482.6 × 88.1 mm · 5 rings 76.2 H × 50.8 D mm · 4 pass-throughs",
             "2u cable manager d ring horizontal cable management panel rack",
             "2U steel panel carrying five D-shaped cable rings (3 in high, 2 in deep) with four 1.5 × 2 in pass-through "
             "cut-outs between them for routing patch cords to the rear. Black powder coat.",
             [["Height", "88.11 mm (2U)"], ["Width", "482.6 mm"], ["Rings", "5 × 76.2 H × 50.8 D mm, 3 × 12.7 mm strip"],
              ["Cut-outs", "4 × 38.1 × 50.8 mm"], ["Origin", "Front face, bottom edge, centre"]],
             S("dring", "eia", "ru"), "Ring and cut-out sizes from the cable management panel listing; strip section is a "
             "modelled estimate.", "-35deg 70deg auto"), elev=24, azim=-35)

    for n, depth, srcs in ((1, 250.0, ("sh1", "sh1b", "eia")), (2, 406.4, ("sh2", "sh1", "eia"))):
        slug = f"rack-shelf-vented-{n}u"
        if not want(slug): continue
        G['clear_scene_objects']()
        o, nm = shelf(n, depth)
        hh = 43.2 if n == 1 else 88.0
        done(o, nm, slug, entry(o, slug, f"{n}U vented cantilever shelf, {depth / 25.4:.0f} in deep", "EIA-310-E 19-inch",
             f"482.6 W × {hh:g} H × {depth:g} D mm · 435 mm inside width",
             f"{n}u cantilever shelf vented rack shelf tray 19 inch {depth / 25.4:.0f} inch",
             f"Front-mount (cantilever) shelf, {n}U, {depth:g} mm deep, 16-gauge cold-rolled steel tray with "
             "slotted vents, tapered side gussets and front/rear lips. Black powder coat.",
             [["Height", f"{hh:g} mm ({n}U)"], ["Width", "482.6 mm over ears, 435 mm inside"],
              ["Depth", f"{depth:g} mm"], ["Capacity (ref. product)", "20 kg" if n == 1 else "22.6 kg"],
              ["Material", "1.52 mm (16 ga) SPCC steel"], ["Origin", "Front face of ears, bottom, centre"]],
             S(*srcs), "Size and capacity from the cited shelf datasheets; vent pattern and gusset shape are modelled estimates.",
             "-35deg 65deg auto"), elev=26, azim=-35)

    slug = "rack-cage-nut-m6"
    if want(slug):
        G['clear_scene_objects']()
        o, nm = cage_nut_m6()
        done(o, nm, slug, entry(o, slug, "M6 cage nut (9.5 mm square hole)", "EIA-310 square hole / ISO 68-1 M6",
             "M6×1 · 13.2 mm wide · fits 9.5 mm square holes, 1.7–2.6 mm rail",
             "m6 cage nut rack nut square hole server rack captive nut snap in",
             "Square M6 nut with a true helical ISO 68-1 internal thread, held in a spring-steel cage whose two "
             "snap wings pass through the rail's 9.5 mm square hole. Zinc-plated steel.",
             [["Thread", "M6 × 1"], ["Width", "13.2 mm"], ["Nut", "12.2 mm square × 4 mm"],
              ["Hole", "9.5 mm square"], ["Rail thickness", "1.7–2.6 mm"], ["Origin", "Nut front face, thread axis = Z"]],
             S("cage", "cage2"), "Width, hole and panel range from the cage nut tables; cage sheet details are modelled.",
             "20deg 60deg auto"), elev=32, azim=-30)

    slug = "rack-screw-m6x16"
    if want(slug):
        G['clear_scene_objects']()
        o, nm = screw_m6x16()
        done(o, nm, slug, entry(o, slug, "M6 × 16 pan head rack screw", "ISO 7045",
             "M6×1 · L 16 mm · Ø12 × 4.6 mm pan head · H3 recess",
             "m6 rack screw m6x16 pan head phillips cage nut screw iso 7045",
             "Cross-recessed pan head machine screw, M6 × 16, the usual partner for rack cage nuts. Thread is the true "
             "ISO 68-1 helix. Zinc-plated steel.",
             [["Thread", "M6 × 1"], ["Length", "16 mm"], ["Head Ø dk", "12 mm"], ["Head height k", "4.6 mm"],
              ["Recess", "Cross H3, m ≈ 6.9 mm"], ["Origin", "Underside of head"]],
             S("iso7045"), "ISO 7045 nominal dimensions; thread to ISO 68-1 basic profile; recess shape simplified.",
             "0deg 75deg auto"), elev=20, azim=-30)

    slug = "rack-server-1u-700mm"
    if want(slug):
        G['clear_scene_objects']()
        o, nm = server_1u(700.0)
        done(o, nm, slug, entry(o, slug, "Generic 1U server chassis, 700 mm deep", "EIA-310-E 19-inch 1U",
             "437 W × 43 H × 700 D mm · 4 × 3.5 in hot-swap bays",
             "1u server chassis rackmount server 19 inch 4 bay hot swap",
             "Unbranded 1U rack server: 437 × 43 mm chassis, 700 mm deep, with rack ears, four 3.5 in hot-swap drive "
             "carriers, control buttons/LEDs, and at the rear a 54.5 × 40.25 mm hot-swap PSU, network/USB/VGA ports and "
             "a horizontal expansion-slot cover.",
             [["Chassis", "437 × 43 × 700 mm"], ["Width over ears", "482.6 mm"], ["Drive bays", "4 × 3.5 in hot-swap"],
              ["PSU face", "54.5 × 40.25 mm"], ["Origin", "Front face of ears, bottom, centre"]],
             S("srv", "eia"), "Width, height, bay count and PSU face from the 1U chassis spec; 700 mm depth per the generic "
             "brief; port positions are modelled.", "-30deg 70deg auto"), elev=24, azim=-35)

    return E, nonman

try:
    E, nonman = run()
    if not os.environ.get("RACK_ONLY"):
        G['save_catalog'](NAME, E)
    else:
        json.dump(E, open(os.path.join(ROOT, "generators", "logs", NAME + "_partial.json"), "w", encoding="utf-8"), indent=1)
    G['mark_done'](NAME, {"ok": True, "count": len(E), "nonmanifold": nonman, "tris": {e["slug"]: e["tris"] for e in E}})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
