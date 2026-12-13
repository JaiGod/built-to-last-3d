"""Built to Last — US residential wiring devices, plates and boxes (family prefix "wiring").
Run: blender -b generators/studio.blend --python generators/wiring.py
Geometry built in millimetres (inch dims x 25.4), scaled to metres before export.
Basis: NEMA WD 6 configurations (5-15, 5-20), NEMA WD 1 / UL 514 device & box practice,
manufacturer dimensional drawings (sources per entry). No brands or logos are modelled.
Device frame while building: x = width, y = long axis (up), z = out of the wall.
Devices, plates and wall boxes are then turned so the face looks toward -Y (the camera).
"""
import bpy, os, sys, math, json, bmesh, time, traceback
from mathutils import Vector, Matrix

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "wiring"
G = {}
exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
material = G['material']
ONLY = os.environ.get("WIRING_ONLY", "")
IN = 25.4
pi = math.pi

MATS = {
    'pw':     lambda: material("WiringThermoplasticWhite", (0.86, 0.86, 0.83), 0.0, 0.33),
    'pi':     lambda: material("WiringThermoplasticIvory", (0.80, 0.73, 0.58), 0.0, 0.33),
    'zinc':   lambda: material("WiringZincPlatedSteelStrap", (0.66, 0.67, 0.68), 1.0, 0.38),
    'brass':  lambda: material("WiringBrassTerminal", (0.80, 0.62, 0.32), 1.0, 0.30),
    'nickel': lambda: material("WiringNickelTerminal", (0.76, 0.76, 0.75), 1.0, 0.28),
    'green':  lambda: material("WiringGreenGroundScrew", (0.07, 0.36, 0.12), 0.7, 0.35),
    'fiber':  lambda: material("WiringFibreRetainer", (0.82, 0.78, 0.66), 0.0, 0.85),
    'pvc':    lambda: material("WiringPVCBoxBlue", (0.04, 0.20, 0.60), 0.0, 0.45),
    'galv':   lambda: material("WiringGalvanizedSteel", (0.62, 0.64, 0.66), 1.0, 0.45),
    'nail':   lambda: material("WiringBrightSteelNail", (0.55, 0.55, 0.55), 1.0, 0.40),
    'led':    lambda: material("WiringLEDLensGreen", (0.10, 0.65, 0.20), 0.0, 0.15),
    'cord':   lambda: material("WiringPVCCordWhite", (0.88, 0.88, 0.86), 0.0, 0.50),
    'blade':  lambda: material("WiringNickelPlatedBrassBlade", (0.78, 0.76, 0.70), 1.0, 0.25),
    'copper': lambda: material("WiringCopper", (0.85, 0.45, 0.25), 1.0, 0.30),
}
def M(k): return MATS[k]()

# ------------------------------------------------------------ 2D shapes (CCW)
def rrect(w, h, r=0.0, seg=4, cx=0.0, cy=0.0):
    r = min(r, w / 2 - 1e-4, h / 2 - 1e-4)
    if r <= 0:
        return [(cx - w/2, cy - h/2), (cx + w/2, cy - h/2), (cx + w/2, cy + h/2), (cx - w/2, cy + h/2)]
    pts = []
    for (sx, sy, a0) in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
        ccx = cx + sx * (w/2 - r); ccy = cy + sy * (h/2 - r)
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    return pts

def circ(r, N=48, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(2*pi*j/N), cy + r * math.sin(2*pi*j/N)) for j in range(N)]

def clipcirc(D, ylo, yhi, N=72, cx=0.0, cy=0.0):
    R = D / 2; pts = []
    for j in range(N):
        a = 2*pi*j/N; x = R * math.cos(a); y = min(max(R * math.sin(a), ylo), yhi)
        p = (cx + x, cy + y)
        if not pts or (abs(pts[-1][0]-p[0]) + abs(pts[-1][1]-p[1])) > 1e-4: pts.append(p)
    return pts

def octagon(apothem, N=8, rot=pi/8):
    R = apothem / math.cos(pi / N)
    return [(R * math.cos(rot + 2*pi*k/N), R * math.sin(rot + 2*pi*k/N)) for k in range(N)]

def ring(pts2, z): return [(x, y, z) for (x, y) in pts2]

# ------------------------------------------------------------ 3D primitives into a bmesh
def loft(bm, rings, cap=True):
    R = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(R[0])
    for i in range(len(R) - 1):
        for j in range(n):
            try: bm.faces.new((R[i][j], R[i][(j+1) % n], R[i+1][(j+1) % n], R[i+1][j]))
            except ValueError: pass
    if cap:
        bm.faces.new(list(reversed(R[0]))); bm.faces.new(R[-1])
    return R

def prism(bm, pts, z0, z1): loft(bm, [ring(pts, z0), ring(pts, z1)])

def cube(bm, x0, x1, y0, y1, z0, z1): prism(bm, rrect(x1-x0, y1-y0, cx=(x0+x1)/2, cy=(y0+y1)/2), z0, z1)

def lathe(bm, prof, N, xf):
    rings = []
    for (r, h) in prof:
        if r < 1e-9: rings.append([bm.verts.new(xf(0.0, 0.0, h))])
        else: rings.append([bm.verts.new(xf(r, 2*pi*j/N, h)) for j in range(N)])
    for k in range(len(rings) - 1):
        a, c = rings[k], rings[k+1]
        for j in range(N):
            if len(a) == 1 and len(c) == 1: continue
            if len(a) == 1: vs = (a[0], c[(j+1) % N], c[j])
            elif len(c) == 1: vs = (a[j], a[(j+1) % N], c[0])
            else: vs = (a[j], a[(j+1) % N], c[(j+1) % N], c[j])
            try: bm.faces.new(vs)
            except ValueError: pass
    if len(rings[0]) > 1: bm.faces.new(list(reversed(rings[0])))
    if len(rings[-1]) > 1: bm.faces.new(rings[-1])

def axf(cx, cy, cz, axis, sgn):
    """local lathe frame -> world; h runs along the axis in direction sgn."""
    if axis == 'z': return lambda r, th, h: (cx + r*math.cos(th), cy + r*math.sin(th), cz + sgn*h)
    if axis == 'x': return lambda r, th, h: (cx + sgn*h, cy + r*math.cos(th), cz + r*math.sin(th))
    return lambda r, th, h: (cx + r*math.cos(th), cy + sgn*h, cz + r*math.sin(th))

def cyl(bm, r, cx, cy, z0, z1, N=40, axis='z'):
    if axis == 'z': lathe(bm, [(0, z0), (r, z0), (r, z1), (0, z1)], N, axf(cx, cy, 0, 'z', 1))
    elif axis == 'x': lathe(bm, [(0, z0), (r, z0), (r, z1), (0, z1)], N, axf(0, cx, cy, 'x', 1))
    else: lathe(bm, [(0, z0), (r, z0), (r, z1), (0, z1)], N, axf(cx, 0, cy, 'y', 1))

# ------------------------------------------------------------ objects / booleans / assembly
def mk(fn, name="tmp"):
    bm = bmesh.new(); fn(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    return o

def rm(o):
    me = o.data; bpy.data.objects.remove(o, do_unlink=True)
    if me and me.users == 0: bpy.data.meshes.remove(me)

def boolop(o, cutters, op='DIFFERENCE'):
    if not cutters: return o
    for c in cutters:
        md = o.modifiers.new("b", "BOOLEAN"); md.operation = op; md.object = c
        try: md.solver = 'EXACT'
        except Exception: pass
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    old = o.data; o.modifiers.clear(); o.data = me
    if old.users == 0: bpy.data.meshes.remove(old)
    for c in cutters: rm(c)
    return o

def cutters(fns): return [mk(f) for f in fns]

class Asm:
    def __init__(self): self.bm = bmesh.new(); self.keys = []
    def mi(self, k):
        if k not in self.keys: self.keys.append(k)
        return self.keys.index(k)
    def add(self, o, key, xf=None):
        me = o.data; i = self.mi(key)
        vm = [self.bm.verts.new(xf(v.co) if xf else v.co) for v in me.vertices]
        for p in me.polygons:
            try: f = self.bm.faces.new([vm[j] for j in p.vertices]); f.material_index = i
            except ValueError: pass
        rm(o)
    def addf(self, fn, key, xf=None): self.add(mk(fn), key, xf)
    def finish(self, name, turn=True):
        bm = self.bm
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        nm = sum(1 for e in bm.edges if not e.is_manifold)
        for v in bm.verts:
            x, y, z = v.co
            if turn: v.co = Vector((x, -z, y))       # face (+z) -> -Y, long axis -> +Z
            v.co *= 0.001
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for k in self.keys: me.materials.append(M(k))
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        for p in me.polygons: p.use_smooth = True
        try: me.set_sharp_from_angle(angle=math.radians(25))
        except Exception: pass
        return o, nm

# ------------------------------------------------------------ hardware bits
def slot_head(A, cx, cy, cz, axis, sgn, r, h, key, slot=True, sq=False):
    """Binding / pan head screw head on axis through (cx,cy,cz), growing in direction sgn."""
    prof = [(0, 0), (r, 0), (r, h*0.55), (r*0.82, h*0.88), (r*0.5, h), (0, h)]
    head = mk(lambda bm: lathe(bm, prof, 40, axf(cx, cy, cz, axis, sgn)))
    if slot:
        sw = max(0.6, 0.22 * r); sd = 0.45 * h
        if axis == 'z':
            c = mk(lambda bm: cube(bm, cx - r - 1, cx + r + 1, cy - sw/2, cy + sw/2,
                                   cz + sgn*(h - sd) if sgn > 0 else cz - h - 1, cz + h + 1 if sgn > 0 else cz - (h - sd)))
        else:  # axis x, slot runs along z
            x0 = cx + sgn*(h - sd); x1 = cx + sgn*(h + 1)
            c = mk(lambda bm: cube(bm, min(x0, x1), max(x0, x1), cy - sw/2, cy + sw/2, cz - r - 1, cz + r + 1))
        boolop(head, [c])
    A.add(head, key)

def hex_head(A, cx, cy, cz, sgn, af, h, flange_r, key):
    """Green hex-washer-head ground screw on an x axis."""
    A.addf(lambda bm: lathe(bm, [(0, 0), (flange_r, 0), (flange_r, 0.8), (0, 0.8)], 40, axf(cx, cy, cz, 'x', sgn)), key)
    hx = [(af/2/math.cos(pi/6) * math.cos(pi/6 + k*pi/3), af/2/math.cos(pi/6) * math.sin(pi/6 + k*pi/3)) for k in range(6)]
    def f(bm):
        loft(bm, [[(cx + sgn*w, cy + u, cz + v) for (u, v) in hx] for w in (0.6, h)])
    o = mk(f)
    sw = 0.9; x0 = cx + sgn*(h - 1.0); x1 = cx + sgn*(h + 1)
    c = mk(lambda bm: cube(bm, min(x0, x1), max(x0, x1), cy - sw/2, cy + sw/2, cz - af, cz + af))
    boolop(o, [c]); A.add(o, key)

def yoke(A, L, ear_w, bw, bL, holes_plate, t=1.07):
    """Steel mounting strap ends: neck under body end + plaster ears with 6-32 mounting slots."""
    for sg in (1, -1):
        y0 = bL/2 - 6; y1 = bL/2 + 2; nw = bw/2 - 1.5
        pts = [(-nw, y0), (nw, y0), (nw, y1), (ear_w/2, y1), (ear_w/2, L/2 - 1.5), (ear_w/2 - 1.5, L/2),
               (-ear_w/2 + 1.5, L/2), (-ear_w/2, L/2 - 1.5), (-ear_w/2, y1), (-nw, y1)]
        if sg < 0: pts = [(x, -y) for (x, y) in reversed(pts)]
        o = mk(lambda bm: prism(bm, pts, 0, t))
        cs = [mk(lambda bm: prism(bm, rrect(3.8, 6.4, 1.9, 6, 0, sg * 83.3/2), -1, t + 1))]
        for hy in holes_plate:
            if hy * sg > 0: cs.append(mk(lambda bm, hy=hy: cyl(bm, 1.42, 0, hy, -1, t + 1, 24)))
        boolop(o, cs); A.add(o, 'zinc')
        # captive 6-32 mounting screw + fibre retainer
        yy = sg * 83.3/2
        slot_head(A, 0, yy, t, 'z', 1, 3.3, 2.2, 'zinc')
        A.addf(lambda bm: cyl(bm, 1.75, 0, yy, -19.0, t + 0.2, 24), 'zinc')
        A.addf(lambda bm: cube(bm, -3.6, 3.6, yy - 3.6, yy + 3.6, -0.7, -0.05), 'fiber')

def ground_tab(A, bL, t=1.07):
    yb = -(bL/2 + 0.3)
    A.addf(lambda bm: cube(bm, 3.0, 15.0, yb - t, yb, -10.0, 0.5), 'zinc')
    # hex-washer ground screw, axis -y
    cx, cz = 9.0, -5.2
    def fl(bm): lathe(bm, [(0, 0), (4.4, 0), (4.4, 0.8), (0, 0.8)], 40, axf(cx, yb - t, cz, 'y', -1))
    A.addf(fl, 'green')
    hx = [(3.175/math.cos(pi/6) * math.cos(pi/6 + k*pi/3), 3.175/math.cos(pi/6) * math.sin(pi/6 + k*pi/3)) for k in range(6)]
    o = mk(lambda bm: loft(bm, [[(cx + u, yb - t - w, cz + v) for (u, v) in hx] for w in (0.6, 3.4)]))
    c = mk(lambda bm: cube(bm, cx - 4, cx + 4, yb - t - 5, yb - t - 2.4, cz - 0.45, cz + 0.45))
    boolop(o, [c]); A.add(o, 'green')

def terminal(A, side, yc, bw, key, zc=-10.0):
    x0 = side * (bw/2 - 0.3); x1 = side * (bw/2 + 0.8)
    A.addf(lambda bm: cube(bm, min(x0, x1), max(x0, x1), yc - 6.5, yc + 6.5, zc - 7, zc + 7), key)
    slot_head(A, x1, yc, zc, 'x', side, 4.2, 2.4, key)
    # 8-32 shank into body
    A.addf(lambda bm: lathe(bm, [(0, 0), (2.0, 0), (2.0, 6), (0, 6)], 24, axf(x1, yc, zc, 'x', -side)), key)

def outlet_cuts(yc, kind):
    """NEMA 5-15R / 5-20R slot cutters for one outlet, ground hole down. Slot = WD 6 blade + clearance."""
    yb = yc + 4.5; z0, z1 = -4.0, 8.0
    fs = [lambda bm: prism(bm, rrect(2.0, 7.4, 0.5, 3, 6.35, yb), z0, z1),      # line (hot)
          lambda bm: prism(bm, rrect(2.0, 8.9, 0.5, 3, -6.35, yb), z0, z1),     # neutral (wide)
          lambda bm: prism(bm, clipcirc(5.0, -1.9, 2.5, 48, 0, yc - 7.4), z0, z1)]   # ground, flat side down
    if kind == '20':
        fs.append(lambda bm: prism(bm, rrect(9.0, 2.0, 0.5, 3, -6.35 - 4.0, yb), z0, z1))  # T arm
    return cutters(fs)

def chamfer_top(pts, d):
    """shrink a convex-ish CCW outline by d (approx, via centroid scaling per axis)."""
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    cx = (max(xs) + min(xs)) / 2; cy = (max(ys) + min(ys)) / 2
    w = max(xs) - min(xs); h = max(ys) - min(ys)
    sx = (w - 2*d) / w; sy = (h - 2*d) / h
    return [(cx + (x - cx) * sx, cy + (y - cy) * sy) for (x, y) in pts]

FT = 5.6     # face height above strap (0.22 in) — flush with a 0.215 in deep plate

# ------------------------------------------------------------ receptacles
def build_receptacle(kind):
    A = Asm()
    if kind in ('15', '20'):
        L, ear, bw, bL, bd = 106.7, 44.1, 34.3, 70.4, 30.5
        plate_holes = []
    elif kind == 'deco':
        L, ear, bw, bL, bd = 106.7, 44.1, 34.3, 71.1, 25.4
        plate_holes = [48.4, -48.4]
    else:  # gfci
        L, ear, bw, bL, bd = 106.9, 42.9, 36.3, 68.9, 27.2
        plate_holes = [48.4, -48.4]
    # back body with rear draft and back-wire holes
    body = mk(lambda bm: loft(bm, [ring(rrect(bw - 1.6, bL - 1.6, 2.5), -bd), ring(rrect(bw, bL, 3), -bd + 1.6),
                                    ring(rrect(bw, bL, 3), -5.5)]))
    if kind in ('15', '20'):
        bw_holes = [lambda bm, x=x, y=y: cyl(bm, 1.1, x, y, -bd - 1, -bd + 7, 20) for x in (-8, 8) for y in (-24, -16, 16, 24)]
        boolop(body, cutters(bw_holes))
    A.add(body, 'pw')
    # front housing + faces
    base = rrect(bw, bL, 3)
    if kind in ('15', '20'):
        face = mk(lambda bm: prism(bm, base, -6.0, 2.2))
        pads = [mk(lambda bm, yc=yc: loft(bm, [ring(clipcirc(33.5, -13.95, 13.95, 72, 0, yc), 2.0),
                                              ring(clipcirc(33.5, -13.95, 13.95, 72, 0, yc), FT - 0.4),
                                              ring(chamfer_top(clipcirc(33.5, -13.95, 13.95, 72, 0, yc), 0.4), FT)]))
                for yc in (19.45, -19.45)]
        boolop(face, pads, 'UNION')
        boolop(face, outlet_cuts(19.45, kind) + outlet_cuts(-19.45, kind))
        A.add(face, 'pw')
        # centre strap bridge with tapped 6-32 plate-screw hole
        br = mk(lambda bm: prism(bm, rrect(9.5, 10.9, 0.6), 2.1, 3.0))
        boolop(br, [mk(lambda bm: cyl(bm, 1.42, 0, 0, 1, 4, 24))]); A.add(br, 'zinc')
    else:
        fw, fh = (32.8, 66.3) if kind == 'deco' else (32.6, 66.1)
        fo = rrect(fw, fh, 1.2)
        face = mk(lambda bm: loft(bm, [ring(base, -6.0), ring(base, 2.2), ring(fo, 2.2), ring(fo, FT - 0.4),
                                       ring(chamfer_top(fo, 0.4), FT)]))
        ycs = (19.45, -19.45) if kind == 'deco' else (20.5, -20.5)
        cs = outlet_cuts(ycs[0], '15') + outlet_cuts(ycs[1], '15')
        if kind == 'gfci':
            cs += cutters([lambda bm: prism(bm, rrect(15.0, 7.2, 1.8, 4, 0, 4.6), FT - 2.0, FT + 1),
                           lambda bm: prism(bm, rrect(15.0, 7.2, 1.8, 4, 0, -4.6), FT - 2.0, FT + 1),
                           lambda bm: cyl(bm, 1.2, 12.0, 0, FT - 2.0, FT + 1, 24)])
        boolop(face, cs); A.add(face, 'pw')
        if kind == 'gfci':
            for yb in (4.6, -4.6):    # TEST (upper) / RESET (lower) push buttons
                A.addf(lambda bm, yb=yb: loft(bm, [ring(rrect(14.0, 6.2, 1.5, 4, 0, yb), FT - 2.2),
                                                    ring(rrect(14.0, 6.2, 1.5, 4, 0, yb), FT + 0.2),
                                                    ring(rrect(13.4, 5.6, 1.2, 4, 0, yb), FT + 0.5)]), 'pw')
            A.addf(lambda bm: lathe(bm, [(0, FT - 2.2), (1.1, FT - 2.2), (1.1, FT - 0.3), (0.7, FT), (0, FT)], 24,
                                    axf(12.0, 0, 0, 'z', 1)), 'led')
    yoke(A, L, ear, bw, bL, plate_holes)
    # side terminals: line = brass on the narrow-slot side (+x), neutral = silver (-x)
    ty = (19.45, -19.45) if kind != 'gfci' else (20.0, -20.0)
    for yc in ty:
        terminal(A, 1, yc, bw, 'brass'); terminal(A, -1, yc, bw, 'nickel')
    ground_tab(A, bL)
    o, nm = A.finish("wiring_recept_" + kind)
    return o, nm, dict(L=L, ear=ear, bw=bw, bL=bL, bd=bd)

# ------------------------------------------------------------ switches
def build_toggle():
    A = Asm()
    L, ear, bw, bL, bd = 102.9, 33.4, 24.0, 55.5, 22.8
    A.addf(lambda bm: loft(bm, [ring(rrect(bw - 1.4, bL - 1.4, 2.5), -bd), ring(rrect(bw, bL, 3), -bd + 1.4),
                                ring(rrect(bw, bL, 3), -5.5)]), 'pw')
    collar_b = rrect(9.6, 22.4, 3.0); collar_t = rrect(9.0, 21.8, 2.7)
    front = mk(lambda bm: loft(bm, [ring(rrect(bw, bL, 3), -6.0), ring(rrect(bw, bL, 3), 1.8),
                                    ring(collar_b, 1.8), ring(collar_b, 4.8), ring(collar_t, 5.1)]))
    boolop(front, [mk(lambda bm: prism(bm, rrect(6.9, 14.0, 2.0), 2.4, 7))]); A.add(front, 'pw')
    # lever: pivots at z=2.5, tilted 22 deg toward +y (ON), tip 15.9 mm (0.63 in) above strap
    a = math.radians(22); d = Vector((0, math.sin(a), math.cos(a))); vp = Vector((0, math.cos(a), -math.sin(a)))
    P0 = Vector((0, 0, 1.0)); Ltot = (15.9 - 1.0) / math.cos(a)
    secs = [(0.0, 6.0, 4.4, 1.2), (Ltot - 2.0, 5.2, 3.6, 1.2), (Ltot - 0.6, 4.8, 3.1, 1.2), (Ltot, 3.6, 2.0, 0.9)]
    def lev(bm):
        loft(bm, [[tuple(P0 + d * t + Vector((u, 0, 0)) + vp * v) for (u, v) in rrect(w, hh, rr, 3)] for (t, w, hh, rr) in secs])
    A.addf(lev, 'pw')
    yoke(A, L, ear, bw, bL, [60.3/2, -60.3/2])
    for yc in (14.0, -14.0): terminal(A, 1, yc, bw, 'brass')
    ground_tab(A, bL)
    o, nm = A.finish("wiring_toggle")
    return o, nm, dict(L=L, ear=ear, bw=bw, bL=bL, bd=bd)

def build_rocker():
    A = Asm()
    L, ear, bw, bL, bd = 103.2, 33.3, 23.8, 55.5, 29.0
    A.addf(lambda bm: loft(bm, [ring(rrect(bw - 1.4, bL - 1.4, 2.5), -bd), ring(rrect(bw, bL, 3), -bd + 1.4),
                                ring(rrect(bw, bL, 3), 0.5)]), 'pw')
    fo = rrect(32.7, 66.2, 1.2)
    fr = mk(lambda bm: loft(bm, [ring(fo, 1.07), ring(fo, FT - 0.4), ring(chamfer_top(fo, 0.4), FT)]))
    boolop(fr, [mk(lambda bm: prism(bm, rrect(29.8, 63.2, 0.9), 2.6, FT + 1))]); A.add(fr, 'pw')
    # paddle, rocked 2.5 deg (lower end proud = ON position shown)
    tilt = Matrix.Rotation(math.radians(2.5), 4, 'X'); piv = Vector((0, 0, 3.9))
    xf = lambda co: piv + tilt @ (Vector(co) - piv)
    pad = rrect(29.0, 62.4, 0.8)
    A.addf(lambda bm: loft(bm, [ring(pad, 2.9), ring(pad, 4.6), ring(chamfer_top(pad, 0.5), 5.0)]), 'pw', xf)
    yoke(A, L, ear, bw, bL, [48.4, -48.4])
    for yc in (14.0, -14.0): terminal(A, 1, yc, bw, 'brass')
    ground_tab(A, bL)
    o, nm = A.finish("wiring_rocker")
    return o, nm, dict(L=L, ear=ear, bw=bw, bL=bL, bd=bd)

# ------------------------------------------------------------ plug
def build_plug():
    A = Asm()
    # molded cord-end body: face at z=0, blades toward +z
    A.addf(lambda bm: loft(bm, [ring(rrect(20.0, 17.0, 6.0, 6), -27.0), ring(rrect(26.0, 22.0, 6.5, 6), -20.0),
                                ring(rrect(30.5, 25.4, 6.5, 6), -6.0), ring(rrect(30.5, 25.4, 6.5, 6), -0.8),
                                ring(rrect(29.3, 24.2, 5.9, 6), 0.0)]), 'cord')
    # flexing strain relief with grooves, then SJT 16/3 cord stub (OD 8.5)
    prof = [(0, -24.0), (7.4, -24.0)]
    z = -27.0
    for k in range(5):
        rr = 7.2 - 0.45 * k
        prof += [(rr, z), (rr, z - 2.6), (rr - 0.7, z - 3.0), (rr - 0.7, z - 3.6), (rr - 0.25, z - 4.0)]
        z -= 4.0
    prof += [(4.6, z - 1.0), (0, z - 1.0)]
    A.addf(lambda bm: lathe(bm, prof, 48, axf(0, 0, 0, 'z', 1)), 'cord')
    A.addf(lambda bm: cyl(bm, 4.25, 0, 0, -110.0, z + 1.0, 40), 'cord')
    # blades: 0.06 in thick, line 1/4 in, neutral 5/16 in, 1/2 in centres, 5/8 in exposed
    yb = 4.5
    for (x, w) in ((-6.35, 6.35), (6.35, 7.94)):
        def bl(bm, x=x, w=w):
            T = 1.52
            loft(bm, [ring(rrect(T, w, cx=x, cy=yb), -4.0), ring(rrect(T, w, cx=x, cy=yb), 15.9 - 1.4),
                      ring(rrect(T * 0.75, w - 1.6, cx=x, cy=yb), 15.9)])
        A.addf(bl, 'blade')
    # round ground pin 3/16 in, 1/8 in longer, 15/32 in from blade line
    A.addf(lambda bm: lathe(bm, [(0, -4.0), (2.38, -4.0), (2.38, 19.1 - 1.6), (1.9, 19.1 - 0.5), (1.2, 19.1), (0, 19.1)],
                            40, axf(0, yb - 11.9, 0, 'z', 1)), 'blade')
    o, nm = A.finish("wiring_plug", turn=False)
    return o, nm, {}

# ------------------------------------------------------------ wall plates
def build_plate(gangs, size, kinds, key):
    W1, H, Dp = {'std': (2.75*IN, 4.50*IN, 0.215*IN), 'midway': (3.13*IN, 4.88*IN, 0.26*IN)}[size]
    W = W1 + (gangs - 1) * 1.81 * IN
    wall = 0.07 * IN; rc = 1.6
    A = Asm()
    outer = mk(lambda bm: loft(bm, [ring(rrect(W, H, rc, 4), 0.0), ring(rrect(W, H, rc, 4), 0.9),
                                    ring(rrect(W - 1.0, H - 1.0, rc, 4), Dp * 0.55),
                                    ring(rrect(W - 2.6, H - 2.6, rc, 4), Dp - 0.45),
                                    ring(rrect(W - 4.2, H - 4.2, rc, 4), Dp)]))
    cav = mk(lambda bm: loft(bm, [ring(rrect(W - 2*wall, H - 2*wall, 1.0, 4), -1.0),
                                  ring(rrect(W - 2*wall, H - 2*wall, 1.0, 4), 0.9),
                                  ring(rrect(W - 2*wall - 3.6, H - 2*wall - 3.6, 1.0, 4), Dp - wall)]))
    cs = [cav]
    gx = [(g - (gangs - 1) / 2) * 1.81 * IN for g in range(gangs)]
    def csk(x, y):
        return lambda bm: lathe(bm, [(0, -1), (1.85, -1), (1.85, Dp - 1.7), (3.6, Dp + 0.05), (3.6, Dp + 1), (0, Dp + 1)],
                                32, axf(x, y, 0, 'z', 1))
    for x, k in zip(gx, kinds):
        if k == 'duplex':
            for yc in (1.531*IN/2, -1.531*IN/2):
                cs.append(mk(lambda bm, yc=yc: prism(bm, clipcirc(1.343*IN, -1.125*IN/2, 1.125*IN/2, 72, x, yc), -1, Dp + 1)))
            cs.append(mk(csk(x, 0)))
        elif k == 'toggle':
            cs.append(mk(lambda bm: prism(bm, rrect(0.401*IN, 0.925*IN, 1.2, 4, x, 0), -1, Dp + 1)))
            for ys in (2.375*IN/2, -2.375*IN/2): cs.append(mk(csk(x, ys)))
        elif k == 'decorator':
            cs.append(mk(lambda bm: prism(bm, rrect(1.31*IN, 2.63*IN, 1.0, 4, x, 0), -1, Dp + 1)))
            for ys in (3.81*IN/2, -3.81*IN/2): cs.append(mk(csk(x, ys)))
        else:  # blank: screws to the box ears at 3-9/32 in
            for ys in (3.281*IN/2, -3.281*IN/2): cs.append(mk(csk(x, ys)))
    boolop(outer, cs); A.add(outer, key)
    o, nm = A.finish(f"wiring_plate_{gangs}g_{size}")
    return o, nm, dict(W=W, H=H, Dp=Dp, wall=wall)

# ------------------------------------------------------------ boxes
def build_pvc_box(gangs):
    W, H, D = (2.25*IN, 3.75*IN, 2.875*IN) if gangs == 1 else (4.0*IN, 3.75*IN, 3.0*IN)
    t = 2.5
    A = Asm()
    shell = mk(lambda bm: loft(bm, [ring(rrect(W - 1.5, H - 1.5, 3.0, 4), -D), ring(rrect(W, H, 3.0, 4), -D + 6),
                                    ring(rrect(W, H, 3.0, 4), 0.0)]))
    cav = mk(lambda bm: loft(bm, [ring(rrect(W - 2*t - 1.2, H - 2*t - 1.2, 1.5, 4), -D + t),
                                  ring(rrect(W - 2*t, H - 2*t, 1.5, 4), 1.0)]))
    boolop(shell, [cav])
    gx = [(g - (gangs - 1) / 2) * 1.81 * IN for g in range(gangs)]
    bosses = []
    for x in gx:
        for sg in (1, -1):
            yc = sg * 3.281*IN/2; r = 3.8; yw = sg * (H/2 - t + 0.8)
            arc = [(x + r * math.cos(a), yc + sg * r * math.sin(a)) for a in [pi + pi * k / 12 for k in range(13)]]
            pts = arc + [(x + r, yw), (x - r, yw)]
            if sg < 0: pts = list(reversed(pts))
            bosses.append(mk(lambda bm, pts=pts: loft(bm, [ring(pts, -26.0), ring(pts, -1.0)])))
    # nail sleeves on the stud side (-x); front of box stands 1/2 in proud of the stud for drywall
    for sg in (1, -1):
        y0, y1 = sorted((sg * (H/2 - 16), sg * (H/2 - 4)))
        bosses.append(mk(lambda bm, y0=y0, y1=y1: cube(bm, -W/2 - 9.0, -W/2 + 1.0, y0, y1, -0.5*IN - 22.0, -3.0)))
        bosses.append(mk(lambda bm, y0=y0, y1=y1: cube(bm, -W/2 - 2.0, -W/2 + 1.0, y0, y1, -D + 8, -0.5*IN)))
    boolop(shell, bosses, 'UNION')
    cs = []
    for x in gx:
        for sg in (1, -1):
            cs.append(mk(lambda bm, x=x, sg=sg: cyl(bm, 1.42, x, sg * 3.281*IN/2, -20.0, 1.0, 24)))   # 6-32 pilot
    # push-out wire-entry tabs (U-slot cut, hinged at the back) in top and bottom walls
    tabx = [x + s * 12.0 for x in gx for s in (-1, 1)] if gangs == 1 else [x + s * 9.5 for x in gx for s in (-1, 1)]
    for sg in (1, -1):
        yy0, yy1 = sorted((sg * (H/2 - t - 1), sg * (H/2 + 1)))
        for cx in tabx:
            zf = -D + 22.0
            for (a0, a1, b0, b1) in ((cx - 5.4, cx - 4.6, -D + 5.5, zf), (cx + 4.6, cx + 5.4, -D + 5.5, zf),
                                     (cx - 5.4, cx + 5.4, zf - 0.8, zf)):
                cs.append(mk(lambda bm, a0=a0, a1=a1, b0=b0, b1=b1: cube(bm, a0, a1, yy0, yy1, b0, b1)))
    boolop(shell, cs); A.add(shell, 'pvc')
    # captive nails (8d common: 0.131 in x 2-1/2 in), driven at 20 deg toward the stud
    a = math.radians(20); dvec = Vector((-math.cos(a), 0, -math.sin(a)))
    for sg in (1, -1):
        yc = sg * (H/2 - 10)
        Hn = Vector((-W/2 - 1.0, yc, -5.0))
        def nail(bm, Hn=Hn):
            xf = lambda r, th, h: tuple(Hn + dvec * h + Vector((0, r * math.cos(th), 0)) +
                                        Vector((-dvec.z, 0, dvec.x)) * (r * math.sin(th)))
            lathe(bm, [(0, -1.2), (3.6, -1.2), (3.6, 0), (1.66, 0), (1.66, 2.5*IN - 4), (0, 2.5*IN)], 24, xf)
        A.addf(nail, 'nail')
    o, nm = A.finish(f"wiring_pvcbox_{gangs}g")
    vol = None
    return o, nm, dict(W=W, H=H, D=D, t=t)

def ko_ring(cx, cy, cz, axis, sgn, r):
    """score ring of a knockout: shallow annular groove from the outside face."""
    return lambda bm: lathe(bm, [(r - 0.35, -1.0), (r + 0.35, -1.0), (r + 0.35, 0.75), (r - 0.35, 0.75)], 64,
                             axf(cx, cy, cz, axis, sgn))

def ko_side(cx, cy, cz, nx, ny, r):
    """groove on a vertical wall whose outward normal is (nx,ny,0); groove depth 0.75 into the wall."""
    n = Vector((nx, ny, 0)).normalized(); u = Vector((-ny, nx, 0)).normalized(); w = Vector((0, 0, 1))
    C = Vector((cx, cy, cz))
    def f(bm):
        xf = lambda rr, th, h: tuple(C - n * h + u * (rr * math.cos(th)) + w * (rr * math.sin(th)))
        lathe(bm, [(r - 0.35, -1.0), (r + 0.35, -1.0), (r + 0.35, 0.75), (r - 0.35, 0.75)], 64, xf)
    return f

KO12 = 0.875 * IN / 2; KO34 = 1.109 * IN / 2

def build_square_box():
    S, D, t = 4.0*IN, 1.5*IN, 1.6
    A = Asm()
    sh = mk(lambda bm: prism(bm, rrect(S, S, 6.35, 6), 0.0, D))
    cav = mk(lambda bm: prism(bm, rrect(S - 2*t, S - 2*t, 6.35 - t, 6), t, D + 1))
    boolop(sh, [cav])
    adds = [mk(lambda bm: cyl(bm, 4.2, 0, 0, t - 0.2, t + 1.0, 32))]         # ground-screw boss
    for s in (1, -1):                                                         # cover-screw ears
        adds.append(mk(lambda bm, s=s: cube(bm, *sorted((s*36.5, s*48.5)), *sorted((s*36.5, s*48.5)), D - 1.6, D - 0.05)))
    boolop(sh, adds, 'UNION')
    cs = [mk(lambda bm: cyl(bm, 2.0, 0, 0, -1, t + 2, 24)),                    # 10-32 ground hole
          mk(lambda bm: cyl(bm, 1.75, 42.5, 42.5, D - 3, D + 1, 24)),          # 8-32 cover screws
          mk(lambda bm: cyl(bm, 1.75, -42.5, -42.5, D - 3, D + 1, 24)),
          mk(lambda bm: cyl(bm, 2.2, 36.0, 0, -1, t + 1, 24)),                 # mounting holes
          mk(lambda bm: cyl(bm, 2.2, -36.0, 0, -1, t + 1, 24))]
    for (x, y, r) in ((24, 24, KO12), (-24, -24, KO12), (-24, 24, KO34), (24, -24, KO34)):
        cs.append(mk(ko_ring(x, y, 0.0, 'z', 1, r)))
    for (nx, ny) in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        for s in (-25.0, 25.0):
            cx = nx * S/2 + (-ny) * s; cy = ny * S/2 + nx * s
            cs.append(mk(ko_side(cx, cy, D/2, nx, ny, KO34)))
    boolop(sh, cs); A.add(sh, 'galv')
    o, nm = A.finish("wiring_4sq", turn=False)
    return o, nm, dict(S=S, D=D, t=t)

def build_octagon_box():
    F, D, t = 4.0*IN, 1.5*IN, 1.6
    A = Asm()
    sh = mk(lambda bm: prism(bm, octagon(F/2), 0.0, D))
    cav = mk(lambda bm: prism(bm, octagon(F/2 - t), t, D + 1))
    boolop(sh, [cav])
    adds = [mk(lambda bm: cyl(bm, 4.2, -22, -14, t - 0.2, t + 1.0, 32))]
    for s in (1, -1):   # fixture ears, 3-1/2 in on centre
        adds.append(mk(lambda bm, s=s: prism(bm, rrect(11.5, 12.0, 3.0, 4, s*44.25, 0), D - 1.6, D - 0.05)))
    boolop(sh, adds, 'UNION')
    cs = [mk(lambda bm: cyl(bm, 2.0, -22, -14, -1, t + 2, 24))]
    for s in (1, -1): cs.append(mk(lambda bm, s=s: cyl(bm, 1.75, s*44.45, 0, D - 3, D + 1, 24)))   # 8-32 tapped
    for (x, y, r) in ((0, 0, KO12), (0, 30, KO12), (0, -30, KO12), (30, 0, KO34), (-30, 0, KO34)):
        cs.append(mk(ko_ring(x, y, 0.0, 'z', 1, r)))
    for k in (1, 3, 5, 7):     # 3/4 in KOs on the four diagonal flats
        a = k * pi / 4; nx, ny = math.cos(a), math.sin(a)
        cs.append(mk(ko_side(nx * F/2, ny * F/2, D/2, nx, ny, KO34)))
    boolop(sh, cs); A.add(sh, 'galv')
    o, nm = A.finish("wiring_4oct", turn=False)
    return o, nm, dict(F=F, D=D, t=t)

# ------------------------------------------------------------ sources
S = {
 'wiki':  {"label": "Wikipedia — NEMA connector (1-15/5-15 blade & pin dimensions, 5-20 T-slot)", "url": "https://en.wikipedia.org/wiki/NEMA_connector"},
 'w5820': {"label": "Leviton W5820 (5-20R) dimensional drawing — 4.20 in strap, 3.27 in mounting, 1.74 in ears, 1.20 in body depth", "url": "https://leviton.com/content/dam/leviton/residential/product_documents/dimensional_drawing/w5820-dimensional-drawing-RS-en-leviton.pdf"},
 '16292': {"label": "Leviton 16292 decorator duplex drawing — 1.53 in outlet spacing, 3.81 in plate screws, 1.29 × 2.61 in face", "url": "https://www.leviton.com/content/dam/leviton/commercial-industrial/product_documents/dimensional_drawing/CATSTD-16292-00X-D01.pdf"},
 'w5325': {"label": "Leviton W5325 decorator receptacle drawing", "url": "https://frpublish.leviton.com/content/dam/leviton/residential/product_documents/dimensional_drawing/Leviton%20W5325%20Dimension%20Data.pdf"},
 'gfta2': {"label": "Leviton GFTA2 GFCI dimensional drawing", "url": "https://leviton.com/content/dam/leviton/residential/product_documents/dimensional_drawing/GFTA2_dimensional_drawing.pdf"},
 'gf15':  {"label": "Eaton GF15V GFCI receptacle — 4.19 × 1.69 in", "url": "https://www.eaton.com/us/en-us/skuPage.GF15V.html"},
 '1224':  {"label": "Leviton 1224 toggle switch drawing — 4.05 in strap, 2.37 in plate screws, 0.63 in toggle", "url": "https://leviton.com/content/dam/leviton/commercial-industrial/product_documents/dimensional_drawing/CATSTD-01224-000-D01.PDF"},
 'w5601': {"label": "Leviton W5601 decorator switch drawing — 1.29 × 2.61 in paddle frame, 3.28 in mounting", "url": "https://www.leviton.com/content/dam/leviton/residential/product_documents/none/Leviton-W5601-Decora-Weather-Resistant-Switches-Dimensional-Drawing.pdf"},
 'arch':  {"label": "Archtoolbox — faceplate sizes and openings (toggle 0.401 × 0.925, duplex 1.343 × 1.125, decorator 1.310 × 2.630 in)", "url": "https://archtoolbox.com/electrical-faceplate-types-and-dimensions"},
 'q1289': {"label": "Leviton wallplate size guide Q-1289 (standard / midway depth, +1.81 in per gang)", "url": "https://frpublish.leviton.com/content/dam/leviton/commercial-industrial/product_documents/solution_sheets/Wallplate%20Size%20Guide%20Q-1289.pdf"},
 '80703': {"label": "Standard duplex plate listing — 2.750 × 4.500 × 0.215 in, 1.343 × 1.125 in cutout", "url": "https://www.stoneway.com/LEVITON-WIRING-DEVICES-80703-W-Leviton-80703-W-1-Gang-Standard-Size-Duplex-Receptacle-Wallplate-Device-Mount-Thermoplastic-Nylon-White/p2292530"},
 'sp826': {"label": "2-gang plate SP826W — 4.56 × 4.5 in, 0.07 in wall", "url": "https://www.legrand.us/p/print/SP826W.pdf"},
 'b118':  {"label": "Gexpro — 1-gang nail-on PVC box, 18 cu in, 2-7/8 in deep", "url": "https://www.gexpro.com/p/17349/carlon/switch-outlet-box-with-captive-nails-1-gang-2-7-8-deep-non-metallic/034481100256/b118a"},
 'gb18':  {"label": "1-gang 18 cu in new-work PVC box listing", "url": "https://www.gardnerbender.com/en/p/BOX-NS18N"},
 'b232':  {"label": "Crescent — 2-gang new-work PVC box, 32 cu in, 3-3/4 × 4 × 3 in", "url": "https://www.crescentelectric.com/product/162666/two-gang-nail-on-new-work-outlet-box-volume-32-cubic-inches-length-3-34-inches-width-4-inches-d-25655f73"},
 '4sq':   {"label": "Gexpro — 4 in square box 1-1/2 in deep, 21 cu in, 8 × 3/4 side + 2 × 1/2 & 2 × 3/4 bottom KOs", "url": "https://gexpro.com/p/22749/appleton/4-square-box-drawn-1-1-2-depth-1-2-and-3-4-knockouts-steel/687855500963/4s3-4-dr"},
 '4oct':  {"label": "Gexpro — 4 in octagon box 1-1/2 in deep, 15.5 cu in, 4 × 3/4 side + 3 × 1/2 & 2 × 3/4 bottom KOs", "url": "https://gexpro.com/p/21710/appleton/4-octagon-box-1-1-2-deep-3-4-kos-steel/687855750108/4o-3-4"},
 'ears':  {"label": "Octagon box with fixture ears 3-1/2 in O.C.", "url": "https://www.southwire.com/electrical-components/steel-boxes-covers-accessories/4-octagon-box-3-1-2-deep-drawn-w-t-bar-slots-and-fixture-ears3-1-2-o-c-/p/54181-TBAR"},
 'ko':    {"label": "NEMA Bulletin 71 — knockout diameters (1/2 trade 0.875 in, 3/4 trade 1.109 in nominal)", "url": "https://www.nema.org/Technical/Documents/Bull_71_reaffirmed_12_15_11.pdf"},
}
FAM_D = "Wiring devices"; FAM_P = "Wall plates"; FAM_B = "Electrical boxes"
CAT = "Electrical"

def ent(slug, name, fam, std, key, kw, summ, specs, src, ref, orbit="20deg 75deg auto"):
    return {"slug": slug, "name": name, "family": fam, "standard": std, "category": CAT, "key": key,
            "keywords": kw, "summary": summ, "specs": specs, "tris": 0, "glb": f"models/{slug}.glb",
            "thumb": f"thumbs/{slug}.jpg", "orbit": orbit, "sources": [S[k] for k in src], "reference": ref}

DEV_VIEW = dict(elev=16, azim=-34)

def job_recept(kind):
    o, nm, i = build_receptacle(kind)
    if kind == '15':
        e = ent("wiring-receptacle-5-15r-duplex", "NEMA 5-15R duplex receptacle (15 A 125 V)", FAM_D, "NEMA WD 6 5-15R / UL 498",
                "Two 5-15R outlets on 1.531 in centres · 4.20 in strap · 6-32 screws 3-9/32 in",
                "outlet receptacle duplex 5-15r 15 amp 125v wall socket us",
                "Standard US duplex grounding receptacle: two round 5-15R faces (wide neutral slot left, ground hole down), steel strap with plaster ears, captive 6-32 mounting screws, brass line and silver neutral side terminals, back-wire holes and a green ground screw.",
                [["Configuration", "NEMA 5-15R ×2"], ["Rating", "15 A, 125 V"], ["Strap length", "4.20 in (106.7 mm)"],
                 ["Mounting screws", "6-32 on 3-9/32 in (83.3 mm)"], ["Face", "Ø1.32 in clipped to 1.10 in, on 1.531 in centres"],
                 ["Body", "1.35 × 2.77 in, 1.20 in behind strap"], ["Slots", "line 0.29 in, neutral 0.35 in, 1/2 in apart; ground 15/32 in below"]],
                ['wiki', 'w5820', '16292'], "Slot layout from NEMA WD 6 5-15 blade geometry (via Wikipedia) plus clearance; strap/body from Leviton W5820 drawing; outlet spacing 1.531 in.")
    elif kind == '20':
        e = ent("wiring-receptacle-5-20r-duplex", "NEMA 5-20R duplex receptacle (20 A 125 V)", FAM_D, "NEMA WD 6 5-20R / UL 498",
                "T-slot neutral accepts 5-15P and 5-20P · 4.20 in strap · 1.20 in deep",
                "outlet receptacle duplex 5-20r 20 amp t slot kitchen",
                "20 A duplex receptacle: as the 5-15R but each neutral slot is a sideways T so it accepts the 5-20P's turned neutral blade as well as 15 A plugs.",
                [["Configuration", "NEMA 5-20R ×2"], ["Rating", "20 A, 125 V"], ["Strap length", "4.20 in (106.7 mm)"],
                 ["Ear width", "1.74 in (44.1 mm)"], ["Mounting screws", "6-32 on 3-9/32 in"], ["Body depth", "1.20 in behind strap"],
                 ["T-slot arm", "reaches 0.58 in outboard of neutral slot (5-20P blade 1/2 in from line blade)"]],
                ['w5820', 'wiki', '16292'], "Leviton W5820 (5-20R) drawing for strap, ears and body; T-slot from WD 6 5-20P blade position (Wikipedia).")
    elif kind == 'deco':
        e = ent("wiring-receptacle-5-15r-decorator", "Decorator (rectangular face) 5-15R duplex receptacle", FAM_D, "NEMA WD 6 5-15R / NEMA WD 1 decorator opening",
                "1.29 × 2.61 in face · outlets 1.53 in apart · plate screws 3.81 in",
                "decora decorator receptacle rectangular outlet 5-15r",
                "Duplex receptacle with the rectangular decorator face that fits the 1.31 × 2.63 in plate opening; tapped plate-screw holes in the strap ends at 3.81 in.",
                [["Face", "1.29 × 2.61 in (32.8 × 66.3 mm)"], ["Outlet spacing", "1.53 in"], ["Plate screws", "6-32 tapped, 3.81 in"],
                 ["Mounting screws", "6-32 on 3-9/32 in"], ["Body", "1.35 × 2.80 in, 1.00 in behind strap"]],
                ['16292', 'w5325', 'wiki'], "Leviton 16292 / W5325 decorator receptacle drawings; slots per WD 6 5-15.")
    else:
        e = ent("wiring-receptacle-gfci-5-15r", "GFCI receptacle, 15 A decorator face", FAM_D, "UL 943 / NEMA WD 6 5-15R",
                "1.28 × 2.60 in face · 1.43 in body · TEST / RESET buttons · LED",
                "gfci gfi ground fault receptacle outlet bathroom kitchen test reset",
                "Ground-fault circuit-interrupter receptacle body: decorator face with two 5-15R outlets, TEST and RESET buttons and a status LED; wider, deeper body than a plain receptacle, line/load side terminals.",
                [["Face", "1.28 × 2.60 in"], ["Body", "1.43 × 2.71 in, 1.07 in behind strap"], ["Strap length", "4.21 in"],
                 ["Ear width", "1.69 in"], ["Plate screws", "3.81 in"], ["Mounting screws", "6-32 on 3.27 in"]],
                ['gfta2', 'gf15', 'wiki'], "Leviton GFTA2 GFCI drawing (face, body, strap) and Eaton GF15V (4.19 × 1.69 in). Internal electronics not modelled.")
    return o, nm, e, DEV_VIEW

def job_toggle():
    o, nm, i = build_toggle()
    e = ent("wiring-switch-toggle-single-pole", "Single-pole toggle switch, 15 A", FAM_D, "UL 20 / NEMA WD 1",
            "4.05 in strap · 0.63 in toggle · plate screws 2.375 in",
            "light switch toggle single pole 15a 120v",
            "Standard toggle light switch shown ON: oval bushing collar, tapered lever, steel strap with tapped plate-screw holes 2-3/8 in apart, two brass terminal screws and a green ground screw.",
            [["Strap length", "4.05 in (102.9 mm)"], ["Ear width", "1.31 in"], ["Body", "0.95 × 2.19 in, 0.90 in deep"],
             ["Toggle", "0.63 in above strap"], ["Plate screws", "6-32 on 2.375 in"], ["Mounting screws", "6-32 on 3-9/32 in"]],
            ['1224', 'arch'], "Leviton 1224 toggle switch drawing; plate opening 0.401 × 0.925 in from Archtoolbox.")
    return o, nm, e, DEV_VIEW

def job_rocker():
    o, nm, i = build_rocker()
    e = ent("wiring-switch-rocker-decorator", "Decorator rocker switch, single pole", FAM_D, "UL 20 / NEMA WD 1 decorator opening",
            "1.29 × 2.61 in paddle frame · 4.06 in strap · plate screws 3.81 in",
            "rocker switch decora paddle light switch",
            "Rocker (paddle) light switch in the decorator format, paddle rocked to ON; frame fits the 1.31 × 2.63 in decorator opening.",
            [["Face frame", "1.29 × 2.61 in"], ["Strap", "4.06 in long, 1.31 in ears"], ["Body", "0.94 in wide, 1.14 in deep"],
             ["Plate screws", "3.81 in"], ["Mounting screws", "6-32 on 3-9/32 in"]],
            ['w5601', '16292'], "Leviton W5601 and 16292 decorator drawings.")
    return o, nm, e, DEV_VIEW

def job_plug():
    o, nm, i = build_plug()
    e = ent("wiring-plug-5-15p-molded", "NEMA 5-15P molded cord plug with cord stub", FAM_D, "NEMA WD 6 5-15P / UL 817",
            "Blades 0.06 × 1/4 & 5/16 in, 5/8 in long, 1/2 in apart · Ø3/16 in ground pin",
            "plug cord end 5-15p three prong grounded power cord",
            "Molded grounding plug on a short SJT 16/3 cord stub: polarized blades (wide neutral), round ground pin 1/8 in longer than the blades, flexing strain relief. Blade geometry is the WD 6 standard; the molded body shape is representative (it is not standardized).",
            [["Line blade", "0.250 × 0.060 in"], ["Neutral blade", "0.312 × 0.060 in"], ["Blade length", "5/8 in"],
             ["Blade spacing", "1/2 in centres"], ["Ground pin", "Ø3/16 in, 15/32 in from blade line, 3/4 in long"],
             ["Cord", "OD 8.5 mm (SJT 16/3)"]],
            ['wiki'], "Blade and pin geometry from NEMA WD 6 (Wikipedia NEMA connector). Body envelope is a typical molded cord end, not a standard dimension.",
            orbit="30deg 60deg auto")
    return o, nm, e, dict(elev=28, azim=-35)

PLATE_TXT = {'duplex': ("duplex receptacle", "two 1.343 × 1.125 in duplex openings on 1.531 in centres, centre screw"),
             'toggle': ("toggle switch", "0.401 × 0.925 in toggle opening, screws 2-3/8 in apart"),
             'decorator': ("decorator / rocker", "1.31 × 2.63 in decorator opening, screws 3.81 in apart"),
             'blank': ("blank", "no opening; screws to the box ears at 3-9/32 in")}

def job_plate(g, size, kind):
    key = 'pw' if size == 'std' else 'pi'
    o, nm, i = build_plate(g, size, [kind] * g, key)
    sname = "standard" if size == 'std' else "midway (preferred)"
    t, desc = PLATE_TXT[kind]
    slug = f"wiring-plate-{g}g-{'std' if size == 'std' else 'midway'}-{kind}"
    W, H, Dp = i['W'] / IN, i['H'] / IN, i['Dp'] / IN
    e = ent(slug, f"{g}-gang {t} wall plate, {sname} size", FAM_P, "NEMA WD 6 wallplate dimensions",
            f"{W:.2f} × {H:.2f} × {Dp:.3f} in · {g}-gang {t}",
            f"wall plate cover switch plate outlet cover {t} {g} gang {sname} thermoplastic nylon",
            f"{sname.capitalize()} {g}-gang thermoplastic wall plate, {'white' if key == 'pw' else 'ivory'}: {desc}, countersunk for 6-32 oval-head screws, hollow back with 0.07 in wall.",
            [["Size", f"{W:.2f} × {H:.2f} in ({i['W']:.1f} × {i['H']:.1f} mm)"], ["Depth", f"{Dp:.3f} in"],
             ["Gang spacing", "1.81 in"] if g > 1 else ["Gangs", "1"], ["Openings", desc], ["Wall", "0.07 in nominal"]],
            ['arch', 'q1289', '80703' if g == 1 else 'sp826'],
            "Archtoolbox opening sizes; Leviton Q-1289 sizes/depths (midway = standard + 0.375 in, +1.81 in per gang); plate listings.")
    return o, nm, e, dict(elev=24, azim=-30)

def job_pvc(g):
    o, nm, i = build_pvc_box(g)
    if g == 1:
        e = ent("wiring-box-pvc-1g-18cuin", "1-gang PVC new-work box, 18 cu in", FAM_B, "UL 514C / NEC 314",
                "2-1/4 × 3-3/4 × 2-7/8 in · 18 cu in · captive nails",
                "electrical box outlet box switch box single gang new work pvc nail on 18 cubic inch",
                "Nail-on non-metallic device box for new construction: tapered body, 6-32 device-screw bosses at 3-9/32 in, push-out wire-entry tabs and two captive nails in sleeves set 1/2 in back for drywall.",
                [["Size", "2.25 × 3.75 in, 2.875 in deep"], ["Volume", "18 cu in (rated)"], ["Device screws", "6-32 on 3-9/32 in"],
                 ["Mounting", "2 captive 8d nails, 1/2 in setback"], ["Material", "PVC"]],
                ['b118', 'gb18'], "Box dimensions from 18 cu in nail-on box listings (2-1/4 × 3-3/4 × 2-7/8 in).", orbit="25deg 70deg auto")
    else:
        e = ent("wiring-box-pvc-2g-32cuin", "2-gang PVC new-work box, 32 cu in", FAM_B, "UL 514C / NEC 314",
                "4 × 3-3/4 × 3 in · 32 cu in · gangs 1.81 in apart",
                "electrical box two gang double new work pvc nail on 32 cubic inch",
                "Two-gang nail-on PVC device box: four 6-32 device bosses (gangs 1.81 in apart), push-out wire-entry tabs and captive nails.",
                [["Size", "4.00 × 3.75 in, 3.00 in deep"], ["Volume", "32 cu in (rated)"], ["Device screws", "6-32 on 3-9/32 in, gangs 1.81 in"],
                 ["Mounting", "2 captive 8d nails"], ["Material", "PVC"]],
                ['b232', 'q1289'], "Crescent listing for 2-gang 32 cu in box (3-3/4 × 4 × 3 in).", orbit="25deg 70deg auto")
    return o, nm, e, dict(elev=22, azim=-40)

def job_sq():
    o, nm, i = build_square_box()
    e = ent("wiring-box-steel-4sq-1-5in", "4 in square steel box, 1-1/2 in deep", FAM_B, "UL 514A / NEC 314.16 (21.0 cu in)",
            "4 × 4 × 1-1/2 in · 21 cu in · 8 × 3/4 side KOs",
            "4 inch square box junction box steel galvanized 1900 box knockouts",
            "Drawn galvanized steel junction box: rounded corners, eight 3/4 in side knockouts, two 1/2 and two 3/4 in bottom knockouts (score rings shown), 8-32 cover ears, 10-32 ground hole on a raised boss.",
            [["Size", "4.00 × 4.00 × 1.50 in"], ["Volume", "21.0 cu in"], ["Side KOs", "8 × 3/4 in (Ø1.109 in)"],
             ["Bottom KOs", "2 × 1/2 in (Ø0.875) + 2 × 3/4 in"], ["Wall", "1.6 mm (16 ga)"]],
            ['4sq', 'ko'], "Gexpro/Appleton 4S3/4-DR listing for KO layout and volume; KO diameters per NEMA Bulletin 71.",
            orbit="20deg 40deg auto")
    return o, nm, e, dict(elev=48, azim=-30)

def job_oct():
    o, nm, i = build_octagon_box()
    e = ent("wiring-box-steel-4oct-1-5in", "4 in octagon steel ceiling box, 1-1/2 in deep", FAM_B, "UL 514A / NEC 314.16 (15.5 cu in)",
            "4 in octagon × 1-1/2 in · 15.5 cu in · fixture ears 3-1/2 in",
            "octagon box ceiling box light fixture box steel galvanized",
            "Drawn galvanized steel octagon box for ceiling fixtures: two 8-32 tapped fixture ears 3-1/2 in on centre, four 3/4 in side knockouts on the diagonal flats, three 1/2 and two 3/4 in bottom knockouts.",
            [["Size", "4 in across flats × 1.50 in"], ["Volume", "15.5 cu in (NEC rating)"], ["Fixture ears", "8-32, 3-1/2 in O.C."],
             ["Side KOs", "4 × 3/4 in"], ["Bottom KOs", "3 × 1/2 + 2 × 3/4 in"]],
            ['4oct', 'ears', 'ko'], "Gexpro/Appleton 4O-3/4 listing; Southwire fixture ears 3-1/2 in O.C.; KO diameters per NEMA Bulletin 71.",
            orbit="20deg 40deg auto")
    return o, nm, e, dict(elev=48, azim=-30)

def jobs():
    J = [("wiring-receptacle-5-15r-duplex", lambda: job_recept('15')),
         ("wiring-receptacle-5-20r-duplex", lambda: job_recept('20')),
         ("wiring-receptacle-5-15r-decorator", lambda: job_recept('deco')),
         ("wiring-receptacle-gfci-5-15r", lambda: job_recept('gfci')),
         ("wiring-switch-toggle-single-pole", job_toggle),
         ("wiring-switch-rocker-decorator", job_rocker),
         ("wiring-plug-5-15p-molded", job_plug)]
    for size in ('std', 'midway'):
        for k in ('duplex', 'toggle', 'decorator', 'blank'):
            J.append((f"wiring-plate-1g-{size}-{k}", lambda size=size, k=k: job_plate(1, size, k)))
    for k in ('duplex', 'toggle', 'decorator', 'blank'):
        J.append((f"wiring-plate-2g-std-{k}", lambda k=k: job_plate(2, 'std', k)))
    J += [("wiring-box-pvc-1g-18cuin", lambda: job_pvc(1)), ("wiring-box-pvc-2g-32cuin", lambda: job_pvc(2)),
          ("wiring-box-steel-4sq-1-5in", job_sq), ("wiring-box-steel-4oct-1-5in", job_oct)]
    return J

def bbox_mm(o):
    xs = [v.co.x for v in o.data.vertices]; ys = [v.co.y for v in o.data.vertices]; zs = [v.co.z for v in o.data.vertices]
    return [round((max(a) - min(a)) * 1000, 2) for a in (xs, ys, zs)]

def main():
    t0 = time.time(); entries = []; errors = []; report = []
    only = set(s for s in ONLY.split(",") if s)
    for slug, fn in jobs():
        if only and slug not in only: continue
        try:
            G['clear_scene_objects']()
            o, nm, e, view = fn()
            assert e['slug'] == slug, (e['slug'], slug)
            e['tris'] = G['tri_count'](o)
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="upright", **view)
            entries.append(e); report.append([slug, e['tris'], nm, bbox_mm(o)])
            print("OK", slug, e['tris'], "nonmanifold", nm, flush=True)
        except Exception:
            errors.append([slug, traceback.format_exc()]); print("FAIL", slug, traceback.format_exc(), flush=True)
    if not only:
        G['save_catalog'](NAME, entries)
    G['mark_done'](NAME, {"secs": round(time.time() - t0, 1), "count": len(entries), "report": report, "errors": errors})

try:
    main()
except Exception:
    G['mark_done'](NAME, {"fatal": traceback.format_exc()})
