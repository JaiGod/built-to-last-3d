"""Built to Last - surface-mount (SMD) passive, discrete and IC packages (family prefix "smd").
Run: blender -b generators/studio.blend --python generators/smd.py
Geometry built in millimetres, scaled to metres (x0.001). Origin: centre of the package outline on the
seating plane (PCB top surface), z up. Every dimension comes from the datasheets / JEDEC-based outline
drawings listed in each catalog entry's sources. No part markings or brands (pin-1 dimples, laser dots and
polarity bands only).
"""
import bpy, os, sys, math, json, bmesh, time, traceback
from mathutils import Vector

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "smd"
G = {}
exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
material = G['material']
ONLY = os.environ.get("SMD_ONLY", "")

def fm(x):
    return "%g" % round(x, 3)

# ---------------------------------------------------------------- materials
def M(key):
    return {
        'epoxy':    lambda: material("SmdMoldCompoundBlack", (0.012, 0.012, 0.013), 0.0, 0.62),
        'overcoat': lambda: material("SmdResistorOvercoatBlack", (0.010, 0.010, 0.011), 0.0, 0.42),
        'alumina':  lambda: material("SmdAluminaSubstrateWhite", (0.80, 0.79, 0.75), 0.0, 0.55),
        'tin':      lambda: material("SmdMatteTinPlating", (0.76, 0.76, 0.74), 1.0, 0.33),
        'ceramic':  lambda: material("SmdMLCCCeramicTan", (0.36, 0.24, 0.12), 0.0, 0.62),
        'band':     lambda: material("SmdPolarityBandGrey", (0.62, 0.62, 0.60), 0.0, 0.50),
        'laser':    lambda: material("SmdLaserMarkDot", (0.11, 0.11, 0.115), 0.0, 0.80),
    }[key]()

# ---------------------------------------------------------------- builder
class B:
    def __init__(self):
        self.bm = bmesh.new(); self.keys = []
    def mi(self, key):
        if key not in self.keys: self.keys.append(key)
        return self.keys.index(key)
    def face(self, vs, key):
        try:
            f = self.bm.faces.new(vs); f.material_index = self.mi(key); return f
        except ValueError:
            return None
    def v(self, co):
        return self.bm.verts.new(co)
    def finish(self, name):
        bm = self.bm
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        nm = sum(1 for e in bm.edges if not e.is_manifold)
        # re-centre: XY centre of the overall outline, z = 0 stays the seating plane
        xs = [v.co.x for v in bm.verts]; ys = [v.co.y for v in bm.verts]
        cx = (min(xs) + max(xs)) / 2; cy = (min(ys) + max(ys)) / 2
        for v in bm.verts:
            v.co.x -= cx; v.co.y -= cy; v.co *= 0.001
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for k in self.keys: me.materials.append(M(k))
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        for p in me.polygons: p.use_smooth = True
        try: me.set_sharp_from_angle(angle=math.radians(25))
        except Exception: pass
        return o, nm

def loft(b, rings, key, cap=True):
    R = [[b.v(p) for p in r] for r in rings]
    n = len(R[0])
    for i in range(len(R) - 1):
        for j in range(n):
            b.face((R[i][j], R[i][(j + 1) % n], R[i + 1][(j + 1) % n], R[i + 1][j]), key)
    if cap:
        b.face(list(reversed(R[0])), key); b.face(R[-1], key)
    return R

def rrect(w, h, r=0.0, seg=3, cx=0.0, cy=0.0):
    if r <= 0:
        return [(cx - w/2, cy - h/2), (cx + w/2, cy - h/2), (cx + w/2, cy + h/2), (cx - w/2, cy + h/2)]
    pts = []
    for (sx, sy, a0) in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
        ccx = cx + sx * (w/2 - r); ccy = cy + sy * (h/2 - r)
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    return pts

def rring(x0, x1, y0, y1, r, z, seg=3):
    w = x1 - x0; h = y1 - y0
    r = min(r, 0.49 * w, 0.49 * h)
    return [(x, y, z) for (x, y) in rrect(w, h, r, seg, (x0 + x1) / 2, (y0 + y1) / 2)]

def box(b, x0, x1, y0, y1, z0, z1, key, r=0.0):
    loft(b, [rring(x0, x1, y0, y1, r, z0), rring(x0, x1, y0, y1, r, z1)], key)

def cyl(b, cx, cy, rad, z0, z1, key, N=32):
    r0 = [(cx + rad * math.cos(2 * math.pi * j / N), cy + rad * math.sin(2 * math.pi * j / N), z0) for j in range(N)]
    r1 = [(x, y, z1) for (x, y, _) in r0]
    loft(b, [r0, r1], key)

def xblock(b, x0, x1, w, h, zc, r, key, rnd0=0.0, rnd1=0.0, seg=3):
    """Block along x with rounded-rectangle (y,z) section; optional rounded end edges."""
    def sec(x, d):
        ww = w - 2 * d; hh = h - 2 * d
        rr = max(min(r - 0.5 * d, 0.45 * ww, 0.45 * hh), 0.35 * min(r, 0.45 * ww, 0.45 * hh))
        return [(x, y, z) for (y, z) in rrect(ww, hh, rr, seg, 0.0, zc)]
    rings = []
    if rnd0 > 0:
        for k in range(seg + 1):
            t = (math.pi / 2) * k / seg
            rings.append(sec(x0 + rnd0 * (1 - math.cos(t)), rnd0 * (1 - math.sin(t))))
    else:
        rings.append(sec(x0, 0.0))
    if rnd1 > 0:
        for k in range(seg, -1, -1):
            t = (math.pi / 2) * k / seg
            rings.append(sec(x1 - rnd1 * (1 - math.cos(t)), rnd1 * (1 - math.sin(t))))
    else:
        rings.append(sec(x1, 0.0))
    loft(b, rings, key)

def extrude_y(b, poly, y0, y1, key):
    loft(b, [[(x, y0, z) for (x, z) in poly], [(x, y1, z) for (x, z) in poly]], key)

def sweep(b, pts, widths, thick, W, key):
    """Rectangular-section strip along a polyline. W = width direction (perpendicular to path)."""
    W = Vector(W).normalized(); P = [Vector(p) for p in pts]; n = len(P)
    rings = []
    for i in range(n):
        if i == 0: t = P[1] - P[0]
        elif i == n - 1: t = P[-1] - P[-2]
        else: t = (P[i + 1] - P[i]).normalized() + (P[i] - P[i - 1]).normalized()
        t.normalize(); Tn = t.cross(W).normalized()
        w = widths[i] / 2; c = thick / 2
        rings.append([tuple(P[i] + W * sx * w + Tn * sy * c) for (sx, sy) in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
    loft(b, rings, key)

def dedup(pts, tol=1e-5):
    out = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, out[-1]) > tol: out.append(p)
    return out

# ---------------------------------------------------------------- lead forms (local 2D: u = outward, z)
def gull(xb, xtip, zp, c, Lf, din, sh=None, r=None):
    """Gull-wing lead centreline: leaves body side (u=xb) at height zp, bends down, foot of flat length Lf
    ending at u=xtip on the seating plane (bottom of lead at z=0)."""
    zf = c / 2; dz = zp - zf; Lh = xtip - xb
    if r is None: r = max(0.6 * c, min(0.25, 1.2 * c))
    if sh is None: sh = max(0.03, 0.12 * Lh)
    def tot(phi, r, sh, Lf):
        return sh + 2 * r * math.sin(phi) + max(0.0, dz - 2 * r * (1 - math.cos(phi))) / math.tan(phi) + Lf
    lo, hi = math.radians(25), math.radians(86)
    for _ in range(40):
        if tot(hi, r, sh, Lf) <= Lh: break
        if r > 0.6 * c + 1e-6: r = max(0.6 * c, r * 0.85)
        elif sh > 0.02: sh = max(0.02, sh * 0.7)
        else:
            Lf = Lf - (tot(hi, r, sh, Lf) - Lh) - 1e-4; break
    if tot(lo, r, sh, Lf) < Lh:
        sh += Lh - tot(lo, r, sh, Lf); phi = lo
    else:
        for _ in range(60):
            m = (lo + hi) / 2
            if tot(m, r, sh, Lf) > Lh: lo = m
            else: hi = m
        phi = (lo + hi) / 2
    pts = [(xb - din, zp), (xb, zp), (xb + sh, zp)]
    c1 = (xb + sh, zp - r)
    for k in range(1, 5):
        t = phi * k / 4
        pts.append((c1[0] + r * math.sin(t), c1[1] + r * math.cos(t)))
    P = pts[-1]
    s = max(0.0, dz - 2 * r * (1 - math.cos(phi))) / math.sin(phi)
    Q = (P[0] + s * math.cos(phi), P[1] - s * math.sin(phi))
    c2 = (Q[0] + r * math.sin(phi), Q[1] + r * math.cos(phi))
    for k in range(5):
        u = phi * (1 - k / 4)
        pts.append((c2[0] - r * math.sin(u), c2[1] - r * math.cos(u)))
    pts.append((xtip, zf))
    return dedup(pts), dict(phi=math.degrees(phi), r=r, sh=sh, Lf=Lf)

def jlead(xb, xo, zj, c, Lf, din):
    """DO-214 style C-bend terminal: exits body end at zj, runs down the end face, folds under the body."""
    xv = xo - c / 2
    r = min(0.9 * c + 0.05, 0.8 * (xv - xb), 0.45 * zj)
    pts = [(xb - din, zj), (xb, zj), (xv - r, zj)]
    for k in range(1, 5):
        t = (math.pi / 2) * k / 4
        pts.append((xv - r + r * math.sin(t), zj - r + r * math.cos(t)))
    pts.append((xv, c / 2 + r))
    for k in range(1, 5):
        u = (math.pi / 2) * k / 4
        pts.append((xv - r + r * math.cos(u), c / 2 + r - r * math.sin(u)))
    pts.append((xo - Lf, c / 2))
    return dedup(pts)

def place(pts2, side, off):
    if side == '+x': return [(u, off, z) for (u, z) in pts2], (0, 1, 0)
    if side == '-x': return [(-u, off, z) for (u, z) in pts2], (0, 1, 0)
    if side == '+y': return [(off, u, z) for (u, z) in pts2], (1, 0, 0)
    if side == '-y': return [(off, -u, z) for (u, z) in pts2], (1, 0, 0)

def add_lead(b, pts2, side, off, width, c, key='tin', wfun=None):
    P, W = place(pts2, side, off)
    ws = [wfun(u) if wfun else width for (u, z) in pts2]
    sweep(b, P, ws, c, W, key)

# ---------------------------------------------------------------- moulded bodies
def body_rings(x0, x1, y0, y1, z0, zpl, z1, dlo, dhi, r, cham=None, etop=None, seg=3):
    """Moulded body with draft below/above the parting line, eased top edge, optional pin-1 bevel
    cham=(side, h) where side in '-x','+x','-y','+y'."""
    tl, th = math.tan(math.radians(dlo)), math.tan(math.radians(dhi))
    if etop is None: etop = min(0.05, 0.06 * (z1 - z0))
    dp = min(0.02, 0.1 * (z1 - z0))
    zs = [z0, zpl - dp, zpl + dp]
    if cham and cham[1] > etop: zs.append(z1 - cham[1])
    zs += [z1 - etop, z1]
    zs = sorted(set(round(z, 6) for z in zs))
    rings = []
    for z in zs:
        if z < zpl - dp: ins = (zpl - dp - z) * tl
        elif z <= zpl + dp: ins = 0.0
        else: ins = (z - zpl - dp) * th
        if abs(z - z1) < 1e-6: ins += etop
        ex = {'-x': 0, '+x': 0, '-y': 0, '+y': 0}
        if cham:
            ex[cham[0]] = max(0.0, z - (z1 - cham[1]))
        rings.append(rring(x0 + ins + ex['-x'], x1 - ins - ex['+x'], y0 + ins + ex['-y'], y1 - ins - ex['+y'], r, z, seg))
    return rings

def make_cutter(name, cx, cy, rad, z0, z1, N=40):
    tb = B(); cyl(tb, cx, cy, rad, z0, z1, 'epoxy', N)
    me = bpy.data.meshes.new(name); tb.bm.to_mesh(me); tb.bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o

def dimple_cutter(name, cx, cy, d, depth, ztop):
    """Shallow spherical-cap ejector-pin style dimple (pin-1 indicator)."""
    rad = d / 2; R = (rad * rad + depth * depth) / (2 * depth)
    zc = ztop - depth + R
    tb = B(); N = 40; rings = []
    nlat = 6
    for i in range(nlat + 1):
        a = math.asin(min(1.0, rad / R)) * i / nlat
        rr = R * math.sin(a); z = zc - R * math.cos(a)
        if i == 0: continue
        rings.append([(cx + rr * math.cos(2 * math.pi * j / N), cy + rr * math.sin(2 * math.pi * j / N), z) for j in range(N)])
    top = [(x, y, ztop + 0.5) for (x, y, _) in rings[-1]]
    rings.append(top)
    bottom = tb.v((cx, cy, ztop - depth))
    R0 = loft(tb, rings, 'epoxy', cap=False)
    for j in range(N):
        tb.face((bottom, R0[0][(j + 1) % N], R0[0][j]), 'epoxy')
    tb.face(R0[-1], 'epoxy')
    me = bpy.data.meshes.new(name); tb.bm.to_mesh(me); tb.bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o

def body_into(b, rings, key, dimples=()):
    """Loft a body; subtract pin-1 dimples (cx, cy, d, depth) with an exact boolean; append to b."""
    if not dimples:
        loft(b, rings, key); return
    tb = B(); loft(tb, rings, key)
    me = bpy.data.meshes.new("tmpbody"); tb.bm.to_mesh(me); tb.bm.free()
    body = bpy.data.objects.new("tmpbody", me); bpy.context.scene.collection.objects.link(body)
    ztop = max(p[2] for p in rings[-1])
    cutters = []
    for i, (cx, cy, d, depth) in enumerate(dimples):
        cu = make_cutter(f"dimple{i}", cx, cy, d / 2, ztop - depth, ztop + 0.5, 40); cutters.append(cu)
        md = body.modifiers.new(f"b{i}", "BOOLEAN"); md.operation = 'DIFFERENCE'; md.object = cu
        try: md.solver = 'EXACT'
        except Exception: pass
    dg = bpy.context.evaluated_depsgraph_get()
    bme = bpy.data.meshes.new_from_object(body.evaluated_get(dg))
    vm = [b.v(v.co.copy()) for v in bme.vertices]
    for p in bme.polygons: b.face([vm[i] for i in p.vertices], key)
    for o in [body] + cutters: bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.meshes.remove(bme)

def band_top(b, x0, x1, y0, y1, ztop, key='band', t=0.006):
    box(b, x0, x1, y0, y1, ztop - 0.0005, ztop + t, key)

# ---------------------------------------------------------------- sources
REN = "https://www.renesas.com/package-image/pdf/outdrawing/"
S = {
 'res': [{"label": "Yageo RC_L general-purpose chip resistors datasheet - Table 1 dimensions (L, W, H, I1, I2) and construction", "url": "https://www.mouser.com/datasheet/2/447/PYu_RC_Group_51_RoHS_L_11-1984063.pdf"}],
 'mlcc': [{"label": "KEMET X7R commercial MLCC datasheet - dimensions table (L, W, bandwidth B) and thickness codes", "url": "https://docs.rs-online.com/9d72/0900766b8144b59e.pdf"}],
 'mlcc0201': [{"label": "Murata GRM033 (0201 / 0603M) MLCC datasheet - L 0.6, W 0.3, T 0.3, e 0.1-0.2 mm", "url": "https://www.mouser.com/datasheet/2/281/1/GRM033R60J333KE01_01A-1981823.pdf"}],
 'sod123': [{"label": "MCC SOD-123 package outline (A 1.00-1.35, D 3.55-3.85, D1 2.55-2.85, E 1.50-1.75)", "url": "https://www.mccsemi.com/pdf/productpackaging/M-SOD-123-A-Rev5.pdf"}],
 'sod323': [{"label": "NXP SOD323 (SC-76) package outline", "url": "https://style.nxp.com/docs/en/package-information/SOD323.pdf"}],
 'sod523': [{"label": "MCC SOD-523 package outline", "url": "https://cdn.mccsemi.com/pdf/productpackaging/M-SOD-523-A-Rev5.pdf"}],
 'sma': [{"label": "Vishay SMA (DO-214AC) case outline", "url": "https://www.vishay.com/docs/95400/sma.pdf"}],
 'smb': [{"label": "Vishay SMB (DO-214AA) case outline", "url": "https://www.vishay.com/docs/95401/smb.pdf"}],
 'smc': [{"label": "Vishay SMC (DO-214AB) case outline", "url": "https://www.vishay.com/docs/95402/smc.pdf"}],
 'sot23': [{"label": "MCC SOT-23 package outline (TO-236AB)", "url": "https://cdn.mccsemi.com/pdf/productpackaging/M-SOT-23-A-Rev5.pdf"},
           {"label": "NXP SOT23 (TO-236AB) package information", "url": "https://www.nxp.com/docs/en/package-information/SOT23.pdf"}],
 'sot235': [{"label": "Alpha & Omega SOT23-5 package outline (D 2.9, E 2.8, E1 1.6 BSC, e 0.95)", "url": "https://aosmd.com/sites/default/files/res/packaging_information/SOT23_5.pdf"}],
 'sot236': [{"label": "Alpha & Omega SOT23-6 package outline", "url": "https://aosmd.com/sites/default/files/res/packaging_information/SOT23_6.pdf"}],
 'sot223': [{"label": "Vishay SOT-223 case outline", "url": "https://www.vishay.com/docs/91363/sot223.pdf"}],
 'sot89': [{"label": "onsemi SOT-89 (case 528AB) package drawing", "url": "https://www.onsemi.com/download/package-drawing/pdf/528ab.pdf"}],
 'dpak': [{"label": "Vishay TO-252AA (DPAK) case outline", "url": "https://www.vishay.com/docs/64424/to252aa.pdf"}],
 'd2pak': [{"label": "Diodes Inc. TO263AB (D2PAK) package outline", "url": "https://www.diodes.com/assets/Package-Files/TO263AB%20(D2PAK).pdf"}],
 'soic8': [{"label": "Renesas M8.15 - 8-lead SOIC, JEDEC MS-012-AA", "url": REN + "m8.15.pdf"}],
 'soic14': [{"label": "Renesas M14.15 - 14-lead SOIC (MS-012 family)", "url": REN + "m14.15.pdf"},
            {"label": "Renesas M8.15 - MS-012 common dimensions", "url": REN + "m8.15.pdf"}],
 'soic16': [{"label": "onsemi SOIC-16 case 751B (9.90 x 3.90 x 1.37 mm body, 1.27 mm pitch)", "url": "https://www.onsemi.com/download/package-drawing/pdf/751b-05.pdf"},
            {"label": "Renesas M16.15 - 16-lead SOIC, JEDEC MS-012-AC", "url": REN + "m16.15.pdf"},
            {"label": "Renesas M8.15 - MS-012 common dimensions", "url": REN + "m8.15.pdf"}],
 'tssop8': [{"label": "Renesas M8.173 - 8-lead TSSOP, JEDEC MO-153-AC", "url": REN + "m8.173.pdf"}],
 'tssop14': [{"label": "Renesas M14.173 - 14-lead TSSOP, JEDEC MO-153-AB-1", "url": REN + "m14.173.pdf"}],
 'tssop16': [{"label": "Renesas M16.173 - 16-lead TSSOP, JEDEC MO-153", "url": REN + "m16.173.pdf"}],
 'tssop20': [{"label": "Renesas M20.173 - 20-lead TSSOP, JEDEC MO-153", "url": REN + "m20.173.pdf"}],
 'tssop28': [{"label": "Renesas M28.173 - 28-lead TSSOP, JEDEC MO-153", "url": REN + "m28.173.pdf"}],
 'ssop28': [{"label": "Renesas M28.209 - 28-lead SSOP, JEDEC MO-150-AH", "url": REN + "m28.209.pdf"}],
 'qsop16': [{"label": "Renesas M16.15A - 16-lead 0.150\" shrink small outline (QSOP)", "url": REN + "m16.15a.pdf"}],
 'msop8': [{"label": "Renesas M8.118 - 8-lead MSOP, JEDEC MO-187-AA", "url": REN + "m8.118.pdf"}],
 'msop10': [{"label": "Renesas M10.118 - 10-lead MSOP, JEDEC MO-187-BA", "url": REN + "m10.118.pdf"}],
 'qfn16': [{"label": "Renesas L16.3x3 - 16-lead 3 x 3 mm QFN", "url": REN + "l16.3x3.pdf"}],
 'qfn20': [{"label": "Renesas L20.4x4 - 20-lead 4 x 4 mm QFN", "url": REN + "l20.4x4.pdf"}],
 'qfn24': [{"label": "Renesas L24.4x4 - 24-lead 4 x 4 mm QFN", "url": REN + "l24.4x4.pdf"}],
 'qfn32': [{"label": "Renesas L32.5x5 - 32-lead 5 x 5 mm QFN", "url": REN + "l32.5x5.pdf"}],
 'qfn48': [{"label": "Renesas L48.7x7 - 48-lead 7 x 7 mm QFN", "url": REN + "l48.7x7.pdf"}],
 'tqfp32': [{"label": "Renesas Q32.7x7 - 32-lead TQFP, JEDEC MS-026ABA", "url": REN + "q32.7x7.pdf"}],
 'tqfp44': [{"label": "Renesas Q44.10x10A - 44-lead 10 x 10 mm TQFP, JEDEC MS-026ACB", "url": REN + "q44.10x10a.pdf"}],
 'tqfp64': [{"label": "Renesas Q64.10x10 - 64-lead TQFP, JEDEC MS-026ACD", "url": REN + "q64.10x10.pdf"}],
 'lqfp48': [{"label": "Renesas Q48.7x7A - 48-lead LQFP, JEDEC MS-026BBC (lead thickness 0.09-0.20)", "url": REN + "q48.7x7a.pdf"}],
}
F_RES = "SMD chip resistors"; F_CAP = "SMD ceramic capacitors (MLCC)"; F_DIO = "SMD diode packages"
F_TR = "SMD transistor & power packages"; F_IC = "SMD integrated-circuit packages"

def entry(slug, name, fam, std, key, kw, summary, specs, src, ref, orbit="25deg 60deg auto"):
    return {"slug": slug, "name": name, "family": fam, "standard": std, "category": "Electronics",
            "key": key, "keywords": kw, "summary": summary, "specs": specs + [["Origin", "Centre of package outline on the seating plane (PCB surface)"]],
            "tris": 0, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": orbit,
            "sources": src, "reference": ref}

# ---------------------------------------------------------------- chip resistors
# code: (metric, L, W, H, I1 top, I2 bottom, rated power W)
RES = {"0201": ("0603M", 0.60, 0.30, 0.23, 0.10, 0.15, "1/20"), "0402": ("1005M", 1.00, 0.50, 0.35, 0.20, 0.25, "1/16"),
       "0603": ("1608M", 1.60, 0.80, 0.45, 0.25, 0.25, "1/10"), "0805": ("2012M", 2.00, 1.25, 0.50, 0.35, 0.35, "1/8"),
       "1206": ("3216M", 3.10, 1.60, 0.55, 0.45, 0.40, "1/4"), "1210": ("3225M", 3.10, 2.60, 0.55, 0.45, 0.50, "1/2"),
       "2010": ("5025M", 5.00, 2.50, 0.55, 0.60, 0.50, "3/4"), "2512": ("6332M", 6.35, 3.10, 0.55, 0.60, 0.50, "1")}

def build_res(code):
    met, L, W, H, I1, I2, pw = RES[code]
    b = B()
    t = min(0.035, max(0.012, 0.06 * H))     # electrode + Ni/Sn plating build-up
    toc = 1.6 * t                            # overcoat thickness
    xe = L / 2; xs = xe - t; xit = xe - I1; xib = xe - I2
    zs0 = t; zs1 = H - toc; ztt = zs1 + t
    rr = 0.6 * t; segs = 3
    for sgn in (1, -1):
        poly = [(xib, 0.0)]
        for k in range(segs + 1):                     # rounded lower outer corner
            a = -math.pi / 2 + (math.pi / 2) * k / segs
            poly.append((xe - rr + rr * math.cos(a), rr + rr * math.sin(a)))
        for k in range(segs + 1):                     # rounded upper outer corner
            a = (math.pi / 2) * k / segs
            poly.append((xe - rr + rr * math.cos(a), ztt - rr + rr * math.sin(a)))
        poly += [(xit, ztt), (xit, zs1), (xs, zs1), (xs, zs0), (xib, zs0)]
        extrude_y(b, [(sgn * x, z) for (x, z) in poly], -W / 2, W / 2, 'tin')
    wi = 0.012 * W
    box(b, -(xs + t / 2), xs + t / 2, -W / 2 + wi, W / 2 - wi, zs0, zs1, 'alumina')
    m = 0.05 * W; xo = xit + 0.3 * I1; yo = W / 2 - wi - m; ro = 0.08 * W
    loft(b, [rring(-xo, xo, -yo, yo, ro, zs1), rring(-xo, xo, -yo, yo, ro, H - 0.45 * toc),
             rring(-xo + 0.5 * toc, xo - 0.5 * toc, -yo + 0.5 * toc, yo - 0.5 * toc, ro, H)], 'overcoat')
    o, nm = b.finish("RES" + code)
    slug = f"smd-res-{code}"
    e = entry(slug, f"{code} ({met[:-1]} metric) thick-film chip resistor", F_RES, f"EIA {code} / IEC {met[:-1]} chip size (Yageo RC series dimensions)",
              f"{fm(L)} × {fm(W)} × {fm(H)} mm · top band {fm(I1)} / bottom band {fm(I2)} mm",
              f"chip resistor {code} {met[:-1]} metric smd smt thick film rc{code} surface mount resistor",
              f"Generic {code} thick-film chip resistor at datasheet nominal size: white alumina substrate (visible on the sides and underside), black protective overcoat on top, "
              "and wrap-around matte-tin terminations covering the top band, end face and bottom pad. No value marking.",
              [["Size code", f"{code} (inch) / {met[:-1]} (metric)"], ["Length L", f"{fm(L)} mm"], ["Width W", f"{fm(W)} mm"], ["Height H", f"{fm(H)} mm"],
               ["Top termination I1", f"{fm(I1)} mm"], ["Bottom termination I2", f"{fm(I2)} mm"], ["Typical rating", f"{pw} W (70 °C)"],
               ["Construction", "Alumina substrate, glass-protected resistive layer, epoxy overcoat, Ni barrier + matte Sn terminations"]],
              S['res'], f"Yageo RC_L Table 1 nominal values for RC{code}; power rating is the series' standard value.", "20deg 60deg auto")
    return o, nm, e, dict(elev=34, azim=-32)

# ---------------------------------------------------------------- MLCCs
# code: (metric, L, W, T(representative), band B, source key)
MLCC = {"0201": ("0603M", 0.60, 0.30, 0.30, 0.15, 'mlcc0201'), "0402": ("1005M", 1.00, 0.50, 0.50, 0.30, 'mlcc'),
        "0603": ("1608M", 1.60, 0.80, 0.80, 0.35, 'mlcc'), "0805": ("2012M", 2.00, 1.25, 1.25, 0.50, 'mlcc'),
        "1206": ("3216M", 3.20, 1.60, 1.60, 0.50, 'mlcc'), "1210": ("3225M", 3.20, 2.50, 2.50, 0.50, 'mlcc'),
        "1812": ("4532M", 4.50, 3.20, 2.50, 0.60, 'mlcc'), "2220": ("5750M", 5.70, 5.00, 2.30, 0.60, 'mlcc')}

def build_mlcc(code):
    met, L, W, T, Bw, sk = MLCC[code]
    b = B()
    ep = 0.012 + 0.008 * T                    # termination build-up proud of ceramic
    rt = 0.12 * min(W, T)
    xblock(b, L / 2 - Bw, L / 2, W, T, T / 2, rt, 'tin', rnd1=rt)
    xblock(b, -L / 2, -L / 2 + Bw, W, T, T / 2, rt, 'tin', rnd0=rt)
    xblock(b, -(L / 2 - 0.5 * Bw), L / 2 - 0.5 * Bw, W - 2 * ep, T - 2 * ep, T / 2, rt, 'ceramic')
    o, nm = b.finish("MLCC" + code)
    slug = f"smd-mlcc-{code}"
    lim = {"0201": "e 0.1-0.2 mm", "0402": "B 0.30 ±0.10", "0603": "B 0.35 ±0.15", "0805": "B 0.50 ±0.25", "1206": "B 0.50 ±0.25",
           "1210": "B 0.50 ±0.25", "1812": "B 0.60 ±0.35", "2220": "B 0.60 ±0.35"}[code]
    e = entry(slug, f"{code} ({met[:-1]} metric) multilayer ceramic chip capacitor", F_CAP, f"EIA {code} / IEC {met[:-1]} MLCC chip size",
              f"{fm(L)} × {fm(W)} × {fm(T)} mm · end bands {fm(Bw)} mm",
              f"mlcc ceramic capacitor {code} {met[:-1]} metric smd chip cap x7r c0g x5r decoupling",
              f"Generic {code} multilayer ceramic chip capacitor: tan sintered ceramic body with five-sided matte-tin end terminations "
              f"(end face plus bands on top, bottom and both sides). Thickness shown is a representative {fm(T)} mm; real parts vary with capacitance and voltage. No markings (MLCCs are unmarked).",
              [["Size code", f"{code} (inch) / {met[:-1]} (metric)"], ["Length L", f"{fm(L)} mm"], ["Width W", f"{fm(W)} mm"],
               ["Thickness T", f"{fm(T)} mm (representative; varies by value)"], ["Termination band", f"{fm(Bw)} mm ({lim})"],
               ["Terminations", "Cu/Ni barrier, matte Sn, five-sided"]],
              S[sk], ("Murata GRM033 drawing: L 0.6±0.03, W 0.3±0.03, T 0.3±0.03, e 0.1-0.2." if code == "0201" else
                      f"KEMET dimension table for EIA {code}; T chosen inside the datasheet's thickness-code range for this size."), "20deg 60deg auto")
    return o, nm, e, dict(elev=30, azim=-32)

# ---------------------------------------------------------------- small diodes
def build_sod(kind):
    b = B()
    if kind == "sod123":
        Lb, Wb, A, A1, Hd, bw, c, Lf = 2.70, 1.60, 1.17, 0.05, 3.70, 0.55, 0.15, 0.30
        zp = A1 + 0.42 * (A - A1)
        body_into(b, body_rings(-Lb / 2, Lb / 2, -Wb / 2, Wb / 2, A1, zp, A, 6, 6, 0.10), 'epoxy')
        for side in ('+x', '-x'):
            pts, info = gull(Lb / 2, Hd / 2, zp, c, Lf, 0.4)
            add_lead(b, pts, side, 0.0, bw, c)
        band_top(b, -Lb / 2 + 0.25, -Lb / 2 + 0.25 + 0.45, -Wb / 2 + 0.2, Wb / 2 - 0.2, A)
        slug = "smd-sod-123"; nm_ = "SOD-123"; std = "SOD-123 (JEDEC-style 2-lead small outline diode)"
        key = "2.7 × 1.6 × 1.17 mm body · 3.7 mm over leads"
        specs = [["Body length D1", "2.70 mm (2.55-2.85)"], ["Overall length D", "3.70 mm (3.55-3.85)"], ["Body width E", "1.60 mm (1.50-1.75)"],
                 ["Height A", "1.17 mm (1.00-1.35)"], ["Lead width b", "0.55 mm (0.45-0.65)"], ["Lead thickness c", "0.15 mm (0.08-0.25)"],
                 ["Foot length", f"{fm(info['Lf'])} mm (L1 0.15-0.45)"], ["Polarity", "Band = cathode"]]
        ref = "MCC SOD-123 outline: A 1.00-1.35, A1 0-0.15, b 0.45-0.65, c 0.08-0.25, D 3.55-3.85, D1 2.55-2.85, E 1.50-1.75, L1 0.15-0.45 mm."
        sk = 'sod123'
    elif kind == "sod323":
        Lb, Wb, A, A1, Hd, bw, c, Lf = 1.70, 1.25, 0.95, 0.03, 2.50, 0.32, 0.15, 0.25
        zp = A1 + 0.40 * (A - A1)
        body_into(b, body_rings(-Lb / 2, Lb / 2, -Wb / 2, Wb / 2, A1, zp, A, 6, 6, 0.08), 'epoxy')
        for side in ('+x', '-x'):
            pts, info = gull(Lb / 2, Hd / 2, zp, c, Lf, 0.3)
            add_lead(b, pts, side, 0.0, bw, c)
        band_top(b, -Lb / 2 + 0.15, -Lb / 2 + 0.15 + 0.30, -Wb / 2 + 0.15, Wb / 2 - 0.15, A)
        slug = "smd-sod-323"; nm_ = "SOD-323 (SC-76)"; std = "SOD-323 / SC-76"
        key = "1.7 × 1.25 × 0.95 mm body · 2.5 mm over leads"
        specs = [["Body length D", "1.70 mm (1.6-1.8)"], ["Overall length HD", "2.50 mm (2.3-2.7)"], ["Body width E", "1.25 mm (1.15-1.35)"],
                 ["Height A", "0.95 mm (0.8-1.1)"], ["Lead width bp", "0.32 mm (0.25-0.40)"], ["Lead thickness c", "0.15 mm (0.10-0.25)"],
                 ["Foot length Lp", f"{fm(info['Lf'])} mm (0.15-0.25)"], ["Polarity", "Band = cathode"]]
        ref = "NXP SOD323 outline: A 0.8-1.1, A1 ≤0.05, bp 0.25-0.40, c 0.10-0.25, D 1.6-1.8, E 1.15-1.35, HD 2.3-2.7, Lp 0.15-0.25 mm."
        sk = 'sod323'
    else:  # sod523 - flat leads
        Lb, Wb, A, Dt, bw, c = 1.20, 0.80, 0.58, 1.60, 0.30, 0.13
        body_into(b, body_rings(-Lb / 2, Lb / 2, -Wb / 2, Wb / 2, 0.02, 0.15, A, 2, 6, 0.06), 'epoxy')
        box(b, Lb / 2 - 0.25, Dt / 2, -bw / 2, bw / 2, 0.0, c, 'tin', r=0.02)
        box(b, -Dt / 2, -(Lb / 2 - 0.25), -bw / 2, bw / 2, 0.0, c, 'tin', r=0.02)
        band_top(b, -Lb / 2 + 0.1, -Lb / 2 + 0.1 + 0.22, -Wb / 2 + 0.1, Wb / 2 - 0.1, A)
        slug = "smd-sod-523"; nm_ = "SOD-523 (SC-79)"; std = "SOD-523 / SC-79"
        key = "1.2 × 0.8 × 0.58 mm body · 1.6 mm over flat leads"
        specs = [["Body length D1", "1.20 mm (1.10-1.30)"], ["Overall length D", "1.60 mm (1.50-1.70)"], ["Body width E", "0.80 mm (0.75-0.85)"],
                 ["Height A", "0.58 mm (0.50-0.65)"], ["Terminal width b", "0.30 mm (0.25-0.35)"], ["Terminal thickness c", "0.13 mm (0.08-0.20)"],
                 ["Polarity", "Band = cathode"]]
        ref = "MCC SOD-523 outline: A 0.50-0.65, b 0.25-0.35, c 0.08-0.20, D 1.50-1.70, D1 1.10-1.30, E 0.75-0.85 mm."
        sk = 'sod523'
    o, nm = b.finish(slug)
    e = entry(slug, f"{nm_} small-signal diode package", F_DIO, std, key,
              f"{kind} {nm_.lower()} diode smd schottky zener switching package cathode band",
              f"Generic {nm_} two-terminal diode package (switching, Schottky and Zener diodes): black epoxy body with grey cathode band, "
              f"tin-plated {'flat terminals under the body ends' if kind == 'sod523' else 'leads formed down to the seating plane'}. No type marking.",
              specs, S[sk], ref, "15deg 60deg auto")
    return o, nm, e, dict(elev=32, azim=-30)

DO214 = {  # kind: (name, jedec, overall, body L, body W, A, term width, c, foot)
    "sma": ("SMA", "DO-214AC", 5.10, 4.25, 2.67, 2.13, 1.45, 0.23, 1.14),
    "smb": ("SMB", "DO-214AA", 5.40, 4.32, 3.62, 2.29, 2.08, 0.23, 1.14),
    "smc": ("SMC", "DO-214AB", 7.94, 6.86, 5.90, 2.34, 3.05, 0.23, 1.14)}

def build_do214(kind):
    nm_, jd, Lo, Lb, Wb, A, tw, c, Lf = DO214[kind]
    b = B()
    zb = 0.10; zj = 0.45 * A
    body_into(b, body_rings(-Lb / 2, Lb / 2, -Wb / 2, Wb / 2, zb, zj, A, 6, 7, 0.15, etop=0.08), 'epoxy')
    for side in ('+x', '-x'):
        add_lead(b, jlead(Lb / 2, Lo / 2, zj, c, Lf, 0.6), side, 0.0, tw, c)
    tu = math.tan(math.radians(7)) * (A - zj) + 0.08
    band_top(b, -Lb / 2 + tu + 0.25, -Lb / 2 + tu + 0.25 + 0.16 * Lb, -Wb / 2 + tu + 0.2, Wb / 2 - tu - 0.2, A)
    o, nm = b.finish(nm_)
    slug = f"smd-{kind}-{jd.lower()}"
    lim = {"sma": ("4.93-5.28", "3.99-4.50", "2.54-2.79", "1.98-2.29", "1.25-1.65"),
           "smb": ("5.21-5.59", "4.06-4.57", "3.30-3.94", "2.13-2.44", "1.95-2.20"),
           "smc": ("7.75-8.13", "6.60-7.11", "5.59-6.22", "2.06-2.62", "2.90-3.20")}[kind]
    e = entry(slug, f"{nm_} ({jd}) power diode package", F_DIO, f"JEDEC {jd} ({nm_})",
              f"{fm(Lo)} × {fm(Wb)} × {fm(A)} mm · {fm(tw)} mm C-bend terminals",
              f"{kind} {jd.lower()} do214 diode rectifier tvs schottky smd power package cathode band",
              f"Generic {nm_} / {jd} moulded diode package used for rectifiers, Schottky and TVS diodes: black epoxy body with draft, grey cathode band, "
              "and two tin-plated terminals that leave the ends of the body, run down the end faces and fold under the body (C-bend). No type marking.",
              [["Overall length", f"{fm(Lo)} mm ({lim[0]})"], ["Body length", f"{fm(Lb)} mm ({lim[1]})"], ["Body width", f"{fm(Wb)} mm ({lim[2]})"],
               ["Height", f"{fm(A)} mm ({lim[3]})"], ["Terminal width", f"{fm(tw)} mm ({lim[4]})"], ["Terminal thickness", "0.23 mm (0.152-0.305)"],
               ["Foot under body", f"{fm(Lf)} mm (0.76-1.52)"], ["Standoff", "0.10 mm (0-0.20)"], ["Polarity", "Band = cathode"]],
              S[kind], f"Vishay {nm_} case outline min/max values; nominal mid-range values used.", "15deg 60deg auto")
    return o, nm, e, dict(elev=30, azim=-30)

# ---------------------------------------------------------------- SOT-23 family
def build_sot23(n):
    b = B()
    if n == 3:
        D, E1, HE, A, A1, bw, c, L = 2.92, 1.30, 2.37, 1.00, 0.05, 0.40, 0.13, 0.40
        pins = [('-y', -0.95), ('-y', 0.95), ('+y', 0.0)]
    else:
        D, E1, HE, A1 = 2.90, 1.60, 2.80, 0.05
        A = 0.95 if n == 5 else 1.15
        bw, c, L = 0.40, 0.13, 0.40
        pins = [('-y', -0.95), ('-y', 0.0), ('-y', 0.95), ('+y', 0.95)] + ([('+y', -0.95)] if n == 5 else [('+y', 0.0), ('+y', -0.95)])
    zp = A1 + 0.42 * (A - A1)
    body_into(b, body_rings(-D / 2, D / 2, -E1 / 2, E1 / 2, A1, zp, A, 8, 8, 0.06), 'epoxy')
    for (side, x) in pins:
        pts, info = gull(E1 / 2, HE / 2, zp, c, L, 0.3)
        add_lead(b, pts, side, x, bw, c)
    o, nm = b.finish(f"SOT23_{n}")
    slug = f"smd-sot-23-{n}"
    if n == 3:
        std = "JEDEC TO-236AB (SOT-23)"; src = S['sot23']
        specs = [["Leads", "3 (2 + 1)"], ["Body length D", "2.92 mm (2.80-3.04)"], ["Body width E", "1.30 mm (1.20-1.40)"],
                 ["Overall width HE", "2.37 mm (2.10-2.64)"], ["Height A", "1.00 mm (0.90-1.15)"], ["Standoff A1", "0.05 mm (0.01-0.10)"],
                 ["Lead width b", "0.40 mm (0.30-0.50)"], ["Lead thickness c", "0.13 mm (0.08-0.18)"], ["Pitch e / e1", "0.95 / 1.90 mm"],
                 ["Foot length L", f"{fm(info['Lf'])} mm (0.30-0.50)"]]
        ref = "MCC SOT-23 outline min/max (A 0.90-1.15, D 2.80-3.04, E 1.20-1.40, E1 2.10-2.64, b 0.30-0.50, c 0.08-0.18, L 0.30-0.50); NXP SOT23 nominal D 2.9, E 1.3, A 1.0."
        nm_ = "SOT-23-3 (TO-236AB)"
    else:
        std = "JEDEC MO-178 (SOT-23-%d)" % n; src = S['sot235'] if n == 5 else S['sot236']
        a2 = "0.90" if n == 5 else "1.10"
        specs = [["Leads", f"{n} ({3} + {n - 3})"], ["Body length D", "2.90 mm"], ["Body width E1", "1.60 mm"], ["Overall width E", "2.80 mm"],
                 ["Height A", f"{fm(A)} mm (A1 0.05 + A2 {a2})"], ["Lead width b", "0.40 mm (0.30-0.50)"], ["Lead thickness c", "0.13 mm (0.08-0.20)"],
                 ["Pitch e / e1", "0.95 / 1.90 mm"], ["Foot length L", f"{fm(info['Lf'])} mm (0.30-0.60)"]]
        ref = f"Alpha & Omega SOT23-{n} outline nominal values (D 2.90, E 2.80, E1 1.60, A2 {a2}, b 0.40, c 0.127, L 0.30-0.60)."
        nm_ = f"SOT-23-{n}"
    e = entry(slug, f"{nm_} small-outline transistor package", F_TR, std,
              f"{fm(D)} × {fm(E1)} mm body · {fm(HE)} mm over leads · 0.95 mm pitch",
              f"sot-23 sot23 sot-23-{n} {'to-236 transistor mosfet bjt' if n == 3 else 'sc-74a ldo regulator op-amp logic'} smd package gull wing",
              f"Generic {nm_} plastic package with {n} gull-wing leads: black moulded body with draft and a parting line, tin-plated leads formed down to the seating plane. No marking.",
              specs, src, ref, "15deg 60deg auto")
    return o, nm, e, dict(elev=34, azim=-30)

def build_sot223():
    b = B()
    D, E1, H, A, A1, bw, btab, c, L, e = 6.50, 3.50, 7.00, 1.65, 0.06, 0.75, 3.05, 0.30, 1.00, 2.30
    zp = A1 + 0.40 * (A - A1)
    body_into(b, body_rings(-D / 2, D / 2, -E1 / 2, E1 / 2, A1, zp, A, 7, 7, 0.08), 'epoxy')
    for x in (-e, 0.0, e):
        pts, info = gull(E1 / 2, H / 2, zp, c, L, 0.5)
        add_lead(b, pts, '-y', x, bw, c)
    pts, info = gull(E1 / 2, H / 2, zp, c, L, 0.5)
    add_lead(b, pts, '+y', 0.0, btab, c)
    o, nm = b.finish("SOT223")
    slug = "smd-sot-223"
    en = entry(slug, "SOT-223 (TO-261AA) power transistor / regulator package", F_TR, "JEDEC TO-261AA (SOT-223)",
               "6.5 × 3.5 × 1.65 mm body · 7.0 mm over leads · 3.05 mm tab lead",
               "sot-223 sot223 to-261 ldo regulator 1117 power transistor smd tab package",
               "Generic SOT-223 package (LDO regulators, medium-power transistors): black moulded body, three 0.75 mm gull-wing leads at 2.30 mm pitch on one side "
               "and the wide heat-spreading tab lead (3.05 mm) on the other. No marking.",
               [["Body length D", "6.50 mm (6.30-6.70)"], ["Body width E", "3.50 mm (3.30-3.70)"], ["Overall width H", "7.00 mm (6.71-7.29)"],
                ["Height A", "1.65 mm (1.55-1.80)"], ["Lead width B", "0.75 mm (0.65-0.85)"], ["Tab lead width B1", "3.05 mm (2.95-3.15)"],
                ["Lead thickness C", "0.30 mm (0.25-0.35)"], ["Pitch e / e1", "2.30 / 4.60 mm"], ["Foot length L", f"{fm(info['Lf'])} mm (≥ 0.91)"]],
               S['sot223'], "Vishay SOT-223 case outline min/max; nominal mid-range values.", "15deg 60deg auto")
    return o, nm, en, dict(elev=34, azim=-30)

def build_sot89():
    b = B()
    D, E, A, c, e, Ll, bo, bc, tabw, tabp = 4.50, 2.50, 1.50, 0.40, 1.50, 1.40, 0.42, 0.47, 1.60, 0.45
    body_into(b, body_rings(-D / 2, D / 2, -E / 2, E / 2, 0.01, 0.45, A, 3, 6, 0.08), 'epoxy')
    for (x, w) in ((-e, bo), (0.0, bc), (e, bo)):
        box(b, x - w / 2, x + w / 2, -E / 2 - Ll, -E / 2 + 0.6, 0.0, c, 'tin', r=0.03)
    # heat-spreader tab: under the body, joined to the centre lead, protruding from the opposite edge
    loft(b, [rring(-tabw / 2, tabw / 2, -E / 2 + 0.3, E / 2 + tabp, 0.15, 0.0005), rring(-tabw / 2, tabw / 2, -E / 2 + 0.3, E / 2 + tabp, 0.15, c - 0.0005)], 'tin')
    o, nm = b.finish("SOT89")
    slug = "smd-sot-89"
    en = entry(slug, "SOT-89 (TO-243AA) power transistor package", F_TR, "JEDEC TO-243AA (SOT-89 / SC-62)",
               "4.5 × 2.5 × 1.5 mm body · 4.35 mm overall · 1.5 mm pitch",
               "sot-89 sot89 to-243 sc-62 transistor regulator 78l05 smd power package flat lead",
               "Generic SOT-89 package: black moulded body sitting on the seating plane, three flat tin-plated leads at 1.5 mm pitch along one edge, "
               "with the wider centre lead joined to a heat-spreader tab under the body that protrudes from the opposite edge. No marking.",
               [["Body length D", "4.50 mm (4.40-4.60)"], ["Body width E", "2.50 mm (2.40-2.60)"], ["Overall incl. leads/tab H", "4.35 mm (4.25-4.45)"],
                ["Height A", "1.50 mm (1.40-1.60)"], ["Outer lead width b", "0.42 mm (0.32-0.52)"], ["Centre lead width b1", "0.47 mm (0.37-0.57)"],
                ["Tab width D2", "1.60 mm (1.40-1.80)"], ["Lead thickness c", "0.40 mm (0.30-0.50)"], ["Lead length L", "1.40 mm (1.10-1.50)"],
                ["Tab protrusion", "0.45 mm (L5 0.20-0.60)"], ["Pitch e", "1.50 mm"]],
               S['sot89'], "onsemi case 528AB min/max values; nominal mid-range values used.", "15deg 60deg auto")
    return o, nm, en, dict(elev=36, azim=-28)

def build_dpak(big):
    b = B()
    if not big:   # TO-252AA
        E, D, A, c2, tabw, tabL, tabp, c, bw, b2, pitch, Htot, Lf, zp, stub = 6.50, 6.10, 2.28, 0.55, 5.20, 4.40, 1.00, 0.53, 0.76, 0.95, 2.28, 9.90, 1.59, 1.00, 0.80
    else:         # TO-263AB
        E, D, A, c2, tabw, tabL, tabp, c, bw, b2, pitch, Htot, Lf, zp, stub = 10.16, 9.00, 4.45, 1.30, 7.50, 6.75, 1.40, 0.50, 0.81, 1.27, 2.54, 15.24, 2.29, 1.80, 1.00
    # body centred at y=0; tab at +y, leads toward -y
    body_into(b, body_rings(-E / 2, E / 2, -D / 2, D / 2, 0.03, zp, A, 4, 5, 0.25, etop=0.12), 'epoxy')
    ch = 0.6 if big else 0.4
    y0 = D / 2 - tabL; y1 = D / 2 + tabp
    poly = [(-tabw / 2, y0), (tabw / 2, y0), (tabw / 2, y1 - ch), (tabw / 2 - ch, y1), (-tabw / 2 + ch, y1), (-tabw / 2, y1 - ch)]
    loft(b, [[(x, y, 0.0) for (x, y) in poly], [(x, y, c2) for (x, y) in poly]], 'tin')
    tip = Htot - D / 2 - tabp           # distance from centre to lead tips
    shl = 1.0 if not big else 1.40
    for x in (-pitch, pitch):
        pts, info = gull(D / 2, tip, zp, c, Lf, 0.8, sh=0.3 * (tip - D / 2) - 0.2)
        add_lead(b, pts, '-y', x, bw, c, wfun=lambda u, D=D, shl=shl: b2 if u <= D / 2 + shl else bw)
    box(b, -b2 / 2, b2 / 2, -D / 2 - stub, -D / 2 + 0.8, zp - c / 2, zp + c / 2, 'tin')
    o, nm = b.finish("D2PAK" if big else "DPAK")
    if not big:
        slug = "smd-dpak-to-252"
        en = entry(slug, "DPAK (TO-252AA) power package", F_TR, "JEDEC TO-252AA (DPAK)",
                   "6.5 × 6.1 × 2.28 mm body · 9.9 mm overall · 5.2 mm tab",
                   "dpak to-252 to252 mosfet regulator power transistor smd tab heatsink package",
                   "Generic DPAK surface-mount power package: black moulded body, solderable tin-plated copper tab exposed underneath and protruding at the back, "
                   "two gull-wing leads at 2.28 mm from centre and the trimmed centre-lead stub. No marking.",
                   [["Body width E", "6.50 mm (6.35-6.73)"], ["Body length D", "6.10 mm (5.97-6.22)"], ["Height A", "2.28 mm (2.18-2.38)"],
                    ["Overall length H", "9.90 mm (9.40-10.41)"], ["Tab width b3", "5.20 mm (4.95-5.46)"], ["Tab thickness c2", "0.55 mm (0.46-0.89)"],
                    ["Tab protrusion L3", "1.00 mm (0.89-1.27)"], ["Lead width b / b2", "0.76 / 0.95 mm"], ["Lead thickness c", "0.53 mm (0.46-0.61)"],
                    ["Foot length L", "1.59 mm (1.40-1.78)"], ["Pitch e / e1", "2.28 / 4.56 mm"]],
                   S['dpak'], "Vishay TO-252AA case outline min/max; nominal mid-range values used.", "-30deg 55deg auto")
    else:
        slug = "smd-d2pak-to-263"
        en = entry(slug, "D2PAK (TO-263AB) power package", F_TR, "JEDEC TO-263AB (D2PAK)",
                   "10.16 × 9.0 × 4.45 mm body · 15.24 mm overall · 2.54 mm pitch",
                   "d2pak to-263 to263 ddpak mosfet regulator power transistor smd tab heatsink package",
                   "Generic D2PAK surface-mount power package (the SMD version of TO-220): black moulded body, thick tin-plated copper tab exposed underneath and "
                   "protruding at the back, two gull-wing leads at 2.54 mm pitch with wide shoulders and the trimmed centre-lead stub. No marking.",
                   [["Body width E", "10.16 mm (9.66-10.66)"], ["Body length D", "9.00 mm (8.39-9.65)"], ["Height A", "4.45 mm (4.07-4.82)"],
                    ["Overall length H", "15.24 mm (14.61-15.87)"], ["Tab thickness c2", "1.30 mm (1.143-1.65)"], ["Exposed tab E1 × D1", "7.50 × 6.75 mm"],
                    ["Lead width b / shoulder b2", "0.81 / 1.27 mm"], ["Lead thickness c", "0.50 mm (0.356-0.73)"], ["Foot length L", "2.29 mm (1.78-2.79)"],
                    ["Pitch e", "2.54 mm"]],
                   S['d2pak'], "Diodes Inc. TO263AB outline min/max; nominal mid-range values used (tab protrusion 1.4 mm inside L1/L2 limits).", "-30deg 55deg auto")
    return o, nm, en, dict(elev=34, azim=-30)

# ---------------------------------------------------------------- dual-row gull-wing ICs
# key: (family label, pins, D, E1, E, A1, A, e, b, c, L, dimple d, chamfer h, src, jedec, name)
DUAL = {
 "soic-8":   ("SOIC", 8, 4.90, 3.90, 6.00, 0.175, 1.55, 1.27, 0.41, 0.22, 0.70, 0.8, 0.35, 'soic8', "JEDEC MS-012-AA", "SOIC-8 (150 mil)"),
 "soic-14":  ("SOIC", 14, 8.65, 3.90, 6.00, 0.175, 1.55, 1.27, 0.41, 0.22, 0.70, 0.8, 0.35, 'soic14', "JEDEC MS-012-AB", "SOIC-14 (150 mil)"),
 "soic-16":  ("SOIC", 16, 9.90, 3.90, 6.00, 0.175, 1.55, 1.27, 0.41, 0.22, 0.70, 0.8, 0.35, 'soic16', "JEDEC MS-012-AC", "SOIC-16 (150 mil)"),
 "tssop-8":  ("TSSOP", 8, 3.00, 4.40, 6.40, 0.10, 1.00, 0.65, 0.25, 0.15, 0.60, 0.6, 0.0, 'tssop8', "JEDEC MO-153-AC", "TSSOP-8 (4.4 mm)"),
 "tssop-14": ("TSSOP", 14, 5.00, 4.40, 6.40, 0.10, 1.00, 0.65, 0.25, 0.15, 0.60, 0.6, 0.0, 'tssop14', "JEDEC MO-153-AB-1", "TSSOP-14 (4.4 mm)"),
 "tssop-16": ("TSSOP", 16, 5.00, 4.40, 6.40, 0.10, 1.00, 0.65, 0.25, 0.15, 0.60, 0.6, 0.0, 'tssop16', "JEDEC MO-153", "TSSOP-16 (4.4 mm)"),
 "tssop-20": ("TSSOP", 20, 6.50, 4.40, 6.40, 0.10, 1.00, 0.65, 0.25, 0.15, 0.60, 0.6, 0.0, 'tssop20', "JEDEC MO-153", "TSSOP-20 (4.4 mm)"),
 "tssop-28": ("TSSOP", 28, 9.70, 4.40, 6.40, 0.10, 1.00, 0.65, 0.25, 0.15, 0.60, 0.6, 0.0, 'tssop28', "JEDEC MO-153", "TSSOP-28 (4.4 mm)"),
 "ssop-28":  ("SSOP", 28, 10.20, 5.30, 7.80, 0.10, 1.85, 0.65, 0.30, 0.17, 0.75, 0.8, 0.0, 'ssop28', "JEDEC MO-150-AH", "SSOP-28 (5.3 mm)"),
 "qsop-16":  ("QSOP", 16, 4.89, 3.90, 6.02, 0.175, 1.60, 0.635, 0.25, 0.18, 0.65, 0.6, 0.0, 'qsop16', "0.150\" QSOP (JEDEC MO-137 style)", "QSOP-16 (150 mil)"),
 "msop-8":   ("MSOP", 8, 3.00, 3.00, 4.90, 0.10, 0.95, 0.65, 0.30, 0.15, 0.55, 0.5, 0.0, 'msop8', "JEDEC MO-187-AA", "MSOP-8"),
 "msop-10":  ("MSOP", 10, 3.00, 3.00, 4.90, 0.10, 0.95, 0.50, 0.22, 0.15, 0.55, 0.5, 0.0, 'msop10', "JEDEC MO-187-BA", "MSOP-10"),
}
DUAL_REF = {
 "soic-8": "Renesas M8.15 (MS-012-AA): A 1.35-1.75, A1 0.10-0.25, b 0.33-0.51, c 0.19-0.25, D 4.80-5.00, E 3.80-4.00, H 5.80-6.20, L 0.40-1.27, e 1.27.",
 "soic-14": "Renesas M14.15: D 8.65 ±0.10, E 3.90 ±0.10, H 6.00, A ≤1.75, A1 0.10-0.25, b 0.41 ±0.10, c 0.19-0.25, h 0.35×45°, L 0.40-1.27.",
 "soic-16": "onsemi case 751B body 9.90 × 3.90 × 1.37 mm, 1.27 pitch (MS-012-AC per Renesas M16.15); other dims as MS-012 (Renesas M8.15).",
 "tssop-8": "Renesas M8.173 (MO-153-AC): D 3.0, E1 4.40 ±0.10, E 6.40, A ≤1.20, b 0.25 +0.05/-0.06, c 0.09-0.20, L 0.60 ±0.15.",
 "tssop-14": "Renesas M14.173 (MO-153-AB-1): D 5.00 ±0.10, E1 4.40 ±0.10, E 6.40 ±0.10, A ≤1.20, L 0.60 ±0.15.",
 "tssop-16": "Renesas M16.173 (MO-153): A ≤1.20, A1 0.05-0.15, A2 0.80-1.05, b 0.19-0.30, c 0.09-0.20, D 5.00 ±0.10, E1 4.40 ±0.10, E 6.40, L 0.60 ±0.15.",
 "tssop-20": "Renesas M20.173 (MO-153): D 6.50 ±0.10, E1 4.40 ±0.10, E 6.40, A ≤1.20, b 0.25, L 0.60 ±0.15.",
 "tssop-28": "Renesas M28.173 (MO-153): D 9.70 ±0.10, E1 4.40 ±0.10, E 6.40, A ≤1.20, L 0.60 ±0.15.",
 "ssop-28": "Renesas M28.209 (MO-150-AH): A ≤2.00, A1 ≥0.05, A2 1.65-1.85, b 0.22-0.38, c 0.09-0.25, D 9.90-10.50, E 5.00-5.60, H 7.40-8.20, L 0.55-0.95.",
 "qsop-16": "Renesas M16.15A: D 4.80-4.98, E 3.81-3.99, H 5.84-6.20, A ≤1.73, A1 0.10-0.25, b 0.20-0.31, c 0.102-0.249, e 0.635, L 0.41-0.89.",
 "msop-8": "Renesas M8.118 (MO-187-AA): A ≤1.10, A1 0.10 ±0.05, A2 0.85 ±0.10, b 0.25-0.36, c 0.09-0.20, D 3.0, E1 3.0, E 4.9, L 0.55 ±0.15.",
 "msop-10": "Renesas M10.118 (MO-187-BA): A ≤1.10, A1 0.10, A2 0.85, b 0.18-0.27, c 0.09-0.20, D 3.0, E1 3.0, E 4.9, e 0.50, L 0.55 ±0.15.",
}

def build_dual(k):
    fl, n, D, E1, E, A1, A, e, bw, c, L, dd, h, sk, jd, nm_ = DUAL[k]
    b = B()
    zp = A1 + 0.42 * (A - A1)
    half = n // 2
    ins = max(0.55, 0.9 * dd)
    dimp = [(-E1 / 2 + ins, D / 2 - ins, dd, 0.06 if A < 1.2 else 0.08)]
    rings = body_rings(-E1 / 2, E1 / 2, -D / 2, D / 2, A1, zp, A, 10, 10, 0.10, cham=('-x', h) if h > 0 else None)
    body_into(b, rings, 'epoxy', dimp)
    for side, sgn in (('-x', 1), ('+x', -1)):
        for i in range(half):
            y = sgn * ((half - 1) / 2 - i) * e
            pts, info = gull(E1 / 2, E / 2, zp, c, L, min(0.5, 0.3 * E1 / 2))
            add_lead(b, pts, side, y, bw, c)
    o, nm = b.finish(k)
    slug = f"smd-{k}"
    specs = [["Leads", f"{n} (2 rows of {half})"], ["Pitch e", f"{fm(e)} mm"], ["Body length D", f"{fm(D)} mm"], ["Body width E1", f"{fm(E1)} mm"],
             ["Overall width E", f"{fm(E)} mm"], ["Height A", f"{fm(A)} mm"], ["Standoff A1", f"{fm(A1)} mm"], ["Lead width b", f"{fm(bw)} mm"],
             ["Lead thickness c", f"{fm(c)} mm"], ["Foot length L", f"{fm(info['Lf'])} mm"], ["Pin 1", "Flat-bottomed moulded dimple" + (f", {fm(h)} mm × 45° body bevel on pin-1 side" if h > 0 else "")]]
    en = entry(slug, f"{nm_} small-outline IC package", F_IC, jd,
               f"{n} leads · {fm(e)} mm pitch · {fm(D)} × {fm(E1)} mm body · {fm(E)} mm over leads",
               f"{k} {fl.lower()}{n} {fl.lower()}-{n} ic chip smd gull wing small outline {jd.lower()} surface mount package",
               f"Generic {n}-lead {fl} integrated-circuit package at JEDEC nominal size: black moulded body with draft above and below the parting line, "
               f"pin-1 dimple{' and pin-1 side bevel' if h > 0 else ''}, and tin-plated gull-wing leads formed down to the seating plane. No markings.",
               specs, S[sk], DUAL_REF[k], "20deg 55deg auto")
    return o, nm, en, dict(elev=38, azim=-30)

# ---------------------------------------------------------------- QFN (sawn, exposed pad)
QFN = {  # key: (pins, D, A, b, L, EP, src)
 "qfn-16-3x3": (16, 3.0, 0.90, 0.23, 0.40, 1.50, 'qfn16'), "qfn-20-4x4": (20, 4.0, 0.90, 0.25, 0.60, 2.10, 'qfn20'),
 "qfn-24-4x4": (24, 4.0, 0.90, 0.23, 0.40, 2.10, 'qfn24'), "qfn-32-5x5": (32, 5.0, 0.90, 0.23, 0.40, 3.10, 'qfn32'),
 "qfn-48-7x7": (48, 7.0, 0.90, 0.23, 0.40, 4.30, 'qfn48')}

def build_qfn(k):
    n, D, A, bw, L, EP, sk = QFN[k]
    b = B(); e = 0.50; A1 = 0.02; A3 = 0.20; per = n // 4
    box(b, -D / 2, D / 2, -D / 2, D / 2, A1, A, 'epoxy')
    eps = 0.004
    for i in range(per):
        o_ = ((per - 1) / 2 - i) * e
        box(b, -D / 2 - eps, -D / 2 + L, o_ - bw / 2, o_ + bw / 2, 0.0, A3, 'tin')     # left, pin 1 at top
        box(b, -o_ - bw / 2, -o_ + bw / 2, -D / 2 - eps, -D / 2 + L, 0.0, A3, 'tin')   # bottom
        box(b, D / 2 - L, D / 2 + eps, -o_ - bw / 2, -o_ + bw / 2, 0.0, A3, 'tin')     # right
        box(b, o_ - bw / 2, o_ + bw / 2, D / 2 - L, D / 2 + eps, 0.0, A3, 'tin')       # top
    ch = 0.3 if EP >= 2 else 0.2
    poly = [(-EP / 2, -EP / 2), (EP / 2, -EP / 2), (EP / 2, EP / 2), (-EP / 2 + ch, EP / 2), (-EP / 2, EP / 2 - ch)]
    loft(b, [[(x, y, 0.0) for (x, y) in poly], [(x, y, A3) for (x, y) in poly]], 'tin')
    dr = 0.15 if D <= 3 else (0.2 if D <= 5 else 0.3)
    cyl(b, -D / 2 + 0.25 + 2 * dr, D / 2 - 0.25 - 2 * dr, dr, A - 0.002, A + 0.004, 'laser')
    o, nm = b.finish(k)
    slug = f"smd-{k}"
    en = entry(slug, f"QFN-{n} {fm(D)} × {fm(D)} mm quad flat no-lead package", F_IC, "JEDEC MO-220 style QFN (sawn, exposed pad)",
               f"{n} pads · 0.5 mm pitch · {fm(D)} × {fm(D)} × {fm(A)} mm · {fm(EP)} mm exposed pad",
               f"qfn{n} qfn-{n} mlf vqfn {fm(D)}x{fm(D)} quad flat no lead exposed pad thermal pad ic smd mo-220",
               f"Generic {n}-terminal QFN, {fm(D)} × {fm(D)} mm: square sawn black body with vertical sides, {per} tin-plated terminals per side flush with the "
               f"underside and the sawn edges, a {fm(EP)} mm exposed thermal pad with pin-1 chamfer, and a laser-etched pin-1 dot. No other markings.",
               [["Terminals", f"{n} ({per} per side) + exposed pad"], ["Pitch e", "0.50 mm"], ["Body D × E", f"{fm(D)} × {fm(D)} mm"],
                ["Height A", f"{fm(A)} mm (0.80-1.00)"], ["Standoff A1", "0.02 mm (0-0.05)"], ["Lead-frame thickness A3", "0.20 mm REF"],
                ["Terminal width b", f"{fm(bw)} mm"], ["Terminal length L", f"{fm(L)} mm"], ["Exposed pad D2 × E2", f"{fm(EP)} × {fm(EP)} mm (±0.15)"]],
               S[sk], {"qfn-16-3x3": "Renesas L16.3x3: A 0.90 ±0.10, A1 0-0.05, A3 0.20 REF, b 0.23 (0.18-0.30), e 0.50, L 0.40 ±0.10, exposed pad 1.50 ±0.15.",
                       "qfn-20-4x4": "Renesas L20.4x4: A 0.90 ±0.10, A1 0-0.05, A3 0.2 REF, b 0.25 +0.05/-0.07, D/E 4.00 ±0.05, D2/E2 2.10 ±0.15, e 0.50, L 0.6 +0.15/-0.25.",
                       "qfn-24-4x4": "Renesas L24.4x4: A 0.90 ±0.10, A1 0-0.05, A3 0.20 REF, b 0.23 +0.07/-0.05, D2/E2 2.10 ±0.15, e 0.50, L 0.40 ±0.10.",
                       "qfn-32-5x5": "Renesas L32.5x5: A 0.90 ±0.1, A1 0-0.05, A3 0.20 REF, b 0.23, D/E 5.00 ±0.05, D2/E2 3.10 ±0.15, e 0.50, L 0.40 ±0.10.",
                       "qfn-48-7x7": "Renesas L48.7x7: A 0.90 ±0.1, A1 0-0.05, A3 0.2, b 0.23 +0.07/-0.05, D/E 7.00, exposed pad 4.30 ±0.15, e 0.50, L 0.40 ±0.1."}[k],
               "20deg 55deg auto")
    return o, nm, en, dict(elev=40, azim=-30)

# ---------------------------------------------------------------- TQFP / LQFP
QFP = {  # key: (pins, D1 body, D overall, A1, A, e, b, c, L, dimple d, src, jedec, label)
 "tqfp-32": (32, 7.0, 9.0, 0.10, 1.10, 0.80, 0.37, 0.15, 0.60, 0.8, 'tqfp32', "JEDEC MS-026ABA", "TQFP"),
 "tqfp-44": (44, 10.0, 12.0, 0.10, 1.10, 0.80, 0.37, 0.15, 0.60, 1.0, 'tqfp44', "JEDEC MS-026ACB", "TQFP"),
 "tqfp-64": (64, 10.0, 12.0, 0.10, 1.10, 0.50, 0.22, 0.15, 0.60, 1.0, 'tqfp64', "JEDEC MS-026ACD", "TQFP"),
 "lqfp-48": (48, 7.0, 9.0, 0.10, 1.50, 0.50, 0.22, 0.15, 0.60, 0.8, 'lqfp48', "JEDEC MS-026BBC", "LQFP")}
QFP_REF = {
 "tqfp-32": "Renesas Q32.7x7 (MS-026ABA): A ≤1.20, A1 0.05-0.15, A2 0.95-1.05, b 0.30-0.45, D/E 8.90-9.10, D1/E1 6.90-7.10, e 0.80, L 0.45-0.75; c per MS-026 0.09-0.20.",
 "tqfp-44": "Renesas Q44.10x10A (MS-026ACB): A ≤1.20, A1 0.05-0.15, A2 1.00 ±0.05, b 0.37 +0.08/-0.07, D/E 12.00, D1/E1 10.00, e 0.80, L 0.60 ±0.15 (modelled without the optional exposed pad).",
 "tqfp-64": "Renesas Q64.10x10 (MS-026ACD): A ≤1.20, A1 0.05-0.15, A2 0.95-1.05, b 0.17-0.27, D/E 11.90-12.10, D1/E1 9.90-10.10, e 0.50, L 0.45-0.75.",
 "lqfp-48": "Renesas Q48.7x7A (MS-026BBC): A ≤1.60, A1 0.10 ±0.05, A2 1.40 ±0.05, b 0.22 ±0.05, c 0.09-0.20, D/E 9.00, D1/E1 7.00, e 0.50, L 0.60 ±0.15."}

def build_qfp(k):
    n, D1, D, A1, A, e, bw, c, L, dd, sk, jd, lab = QFP[k]
    b = B(); per = n // 4
    zp = A1 + 0.45 * (A - A1)
    ins = 0.5 + 0.9 * dd
    rings = body_rings(-D1 / 2, D1 / 2, -D1 / 2, D1 / 2, A1, zp, A, 12, 12, 0.25, etop=0.04)
    body_into(b, rings, 'epoxy', [(-D1 / 2 + ins, D1 / 2 - ins, dd, 0.07)])
    for i in range(per):
        o_ = ((per - 1) / 2 - i) * e
        pts, info = gull(D1 / 2, D / 2, zp, c, L, 0.4)
        add_lead(b, pts, '-x', o_, bw, c)     # pin 1 top of the left side, counter-clockwise
        add_lead(b, pts, '-y', -o_, bw, c)
        add_lead(b, pts, '+x', -o_, bw, c)
        add_lead(b, pts, '+y', o_, bw, c)
    o, nm = b.finish(k)
    slug = f"smd-{k}"
    nm_ = f"{lab}-{n} {fm(D1)} × {fm(D1)} mm"
    en = entry(slug, f"{nm_} quad flat package", F_IC, jd,
               f"{n} leads · {fm(e)} mm pitch · {fm(D1)} mm body · {fm(D)} mm over leads · {fm(A)} mm tall",
               f"{k} {lab.lower()}{n} {lab.lower()} {n} quad flat pack qfp gull wing microcontroller ic smd ms-026 {fm(D1)}x{fm(D1)}",
               f"Generic {n}-lead {lab} ({'1.0 mm' if lab == 'TQFP' else '1.4 mm'} body thickness) at JEDEC nominal size: square black moulded body with 12° draft "
               f"and eased corners, pin-1 dimple, and {per} tin-plated gull-wing leads per side formed down to the seating plane. No markings.",
               [["Leads", f"{n} ({per} per side)"], ["Pitch e", f"{fm(e)} mm"], ["Body D1 × E1", f"{fm(D1)} × {fm(D1)} mm"], ["Overall D × E", f"{fm(D)} × {fm(D)} mm"],
                ["Height A", f"{fm(A)} mm (A1 {fm(A1)} + A2 {fm(A - A1)})"], ["Lead width b", f"{fm(bw)} mm"], ["Lead thickness c", f"{fm(c)} mm"],
                ["Foot length L", f"{fm(info['Lf'])} mm"], ["Lead length L1", f"{fm((D - D1) / 2)} mm"], ["Pin 1", "Flat-bottomed moulded dimple, top-left corner"]],
               S[sk], QFP_REF[k], "25deg 55deg auto")
    return o, nm, en, dict(elev=42, azim=-30)

# ---------------------------------------------------------------- run
def jobs():
    J = []
    for c in RES: J.append((f"smd-res-{c}", lambda c=c: build_res(c)))
    for c in MLCC: J.append((f"smd-mlcc-{c}", lambda c=c: build_mlcc(c)))
    J.append(("smd-sod-123", lambda: build_sod("sod123"))); J.append(("smd-sod-323", lambda: build_sod("sod323")))
    J.append(("smd-sod-523", lambda: build_sod("sod523")))
    for k in DO214: J.append((f"smd-{k}-{DO214[k][1].lower()}", lambda k=k: build_do214(k)))
    for n in (3, 5, 6): J.append((f"smd-sot-23-{n}", lambda n=n: build_sot23(n)))
    J.append(("smd-sot-223", build_sot223)); J.append(("smd-sot-89", build_sot89))
    J.append(("smd-dpak-to-252", lambda: build_dpak(False))); J.append(("smd-d2pak-to-263", lambda: build_dpak(True)))
    for k in DUAL: J.append((f"smd-{k}", lambda k=k: build_dual(k)))
    for k in QFN: J.append((f"smd-{k}", lambda k=k: build_qfn(k)))
    for k in QFP: J.append((f"smd-{k}", lambda k=k: build_qfp(k)))
    return J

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
            dims = [round(d * 1000, 3) for d in o.dimensions]
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="upright", **view)
            entries.append(e); report.append([slug, e['tris'], nm, dims])
            print("OK", slug, e['tris'], "nonmanifold", nm, dims, flush=True)
        except Exception:
            errors.append([slug, traceback.format_exc()]); print("FAIL", slug, traceback.format_exc(), flush=True)
    if not only:
        G['save_catalog'](NAME, entries)     # test runs (SMD_ONLY) never write a catalog file
    G['mark_done'](NAME, {"secs": round(time.time() - t0, 1), "count": len(entries), "report": report, "errors": errors})

try:
    main()
except Exception:
    G['mark_done'](NAME, {"fatal": traceback.format_exc()})
