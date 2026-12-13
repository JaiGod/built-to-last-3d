"""Built to Last — standard connectors family (prefix conn-, category Electronics).
Run: blender -b generators/studio.blend --python generators/connectors.py
Units: built in mm, exported in metres. Local frame while building: x = width, y = up, z = mating axis
(mating face toward +z). Cable/panel items are rotated so the mating face looks toward -Y (camera side).
"""
import bpy, os, sys, math, json, bmesh, traceback
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "connectors"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
cos, sin, pi = math.cos, math.sin, math.pi

# ---------------- materials ----------------
def mat(name, rgb, metal, rough, transmission=0.0, ior=1.45):
    m = bpy.data.materials.get(name)
    if m: return m
    m = G['material'](name, rgb, metal, rough)
    b = m.node_tree.nodes["Principled BSDF"]
    if transmission > 0:
        for k in ("Transmission Weight", "Transmission"):
            if k in b.inputs:
                b.inputs[k].default_value = transmission; break
        b.inputs["IOR"].default_value = ior
    return m

def NICKEL(): return mat("Conn_NickelPlatedSteel", (0.70, 0.69, 0.66), 1.0, 0.28)
def TIN():    return mat("Conn_TinPlated", (0.78, 0.78, 0.77), 1.0, 0.38)
def GOLD():   return mat("Conn_GoldPlating", (1.0, 0.766, 0.336), 1.0, 0.22)
def SILVER(): return mat("Conn_SilverPlating", (0.90, 0.90, 0.88), 1.0, 0.18)
def ZINC():   return mat("Conn_SatinNickelZinc", (0.62, 0.62, 0.60), 1.0, 0.36)
def PVC():    return mat("Conn_BlackPVC", (0.022, 0.022, 0.024), 0.0, 0.62)
def PBT():    return mat("Conn_BlackPBT", (0.030, 0.030, 0.032), 0.0, 0.42)
def NYLON():  return mat("Conn_NaturalNylon66", (0.88, 0.85, 0.74), 0.0, 0.55)
def CLEAR():  return mat("Conn_ClearPolycarbonate", (0.93, 0.95, 0.96), 0.0, 0.06, 1.0, 1.58)
def GREY():   return mat("Conn_GreyPVCJacket", (0.30, 0.32, 0.35), 0.0, 0.55)
def WIRE(name, rgb): return mat("Conn_Wire_" + name, rgb, 0.0, 0.5)

# ---------------- profiles ----------------
def rrect(w, h, r, n=6):
    r = max(1e-3, min(r, w / 2 - 1e-4, h / 2 - 1e-4))
    pts = []
    for cx, cy, a0 in ((w/2-r, h/2-r, 0), (-w/2+r, h/2-r, 90), (-w/2+r, -h/2+r, 180), (w/2-r, -h/2+r, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n); pts.append((cx + r * cos(a), cy + r * sin(a)))
    return pts

def circle(r, n=48):
    return [(r * cos(2 * pi * i / n), r * sin(2 * pi * i / n)) for i in range(n)]

def rect(x0, x1, y0, y1):
    return [(x1, y1), (x0, y1), (x0, y0), (x1, y0)]

def chamf_bottom(w, h, cx, cy):   # trapezoid: bottom corners chamfered (HDMI A, Micro-B)
    return [(w/2, h/2), (-w/2, h/2), (-w/2, -h/2+cy), (-w/2+cx, -h/2), (w/2-cx, -h/2), (w/2, -h/2+cy)]

def chamf_top(w, h, c):           # IEC C13/C14 outline: earth side corners chamfered
    return [(w/2, h/2-c), (w/2-c, h/2), (-w/2+c, h/2), (-w/2, h/2-c), (-w/2, -h/2), (w/2, -h/2)]

def dp_outline(w, h, c):          # DisplayPort: one chamfered corner
    return [(w/2, h/2), (-w/2, h/2), (-w/2, -h/2), (w/2-c, -h/2), (w/2, -h/2+c)]

def TH(N, *polys):
    """Uniform angles plus the exact corner angles of the given polygons (so corners stay sharp)."""
    a = [2 * pi * i / N for i in range(N)]
    for p in polys:
        for x, y in p:
            t = math.atan2(y, x) % (2 * pi)
            k = min(range(len(a)), key=lambda i: min(abs(a[i] - t), 2 * pi - abs(a[i] - t)))
            a[k] = t
    return sorted(set(round(t, 9) for t in a))

def rs(poly, th):
    """Ray-sample a convex (star-shaped) polygon around the origin at angles th."""
    out = []
    n = len(poly)
    for t in th:
        dx, dy = cos(t), sin(t); best = None
        for i in range(n):
            (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
            ex, ey = x2 - x1, y2 - y1
            den = dx * ey - dy * ex
            if abs(den) < 1e-12: continue
            s = (x1 * ey - y1 * ex) / den
            u = (x1 * dy - y1 * dx) / den
            if s > 0 and -1e-9 <= u <= 1 + 1e-9:
                best = s if best is None else min(best, s)
        out.append((best * dx, best * dy))
    return out

# ---------------- mesh builders (mm) ----------------
def ring(poly, z, dx=0.0, dy=0.0): return [(x + dx, y + dy, z) for x, y in poly]

def loft(bm, secs, cap0=True, cap1=True, wrap=False):
    V = [[bm.verts.new(p) for p in s] for s in secs]
    n = len(V[0]); m = len(V)
    for i in range(m if wrap else m - 1):
        a = V[i]; b = V[(i + 1) % m]
        for j in range(n):
            bm.faces.new((a[j], a[(j + 1) % n], b[(j + 1) % n], b[j]))
    if not wrap:
        if cap0: bm.faces.new(list(reversed(V[0])))
        if cap1: bm.faces.new(V[-1])

def prism(bm, poly, z0, z1, dx=0.0, dy=0.0):
    loft(bm, [ring(poly, z0, dx, dy), ring(poly, z1, dx, dy)])

def box(bm, c, s, r=0.05, n=2):
    prism(bm, rrect(s[0], s[1], r, n), c[2] - s[2] / 2, c[2] + s[2] / 2, c[0], c[1])

def boxz(bm, x0, x1, y0, y1, z0, z1, r=0.05):
    box(bm, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0), r)

def revolve(bm, rz, n=48, dx=0.0, dy=0.0, wrap=False, cap0=True, cap1=True):
    loft(bm, [ring(circle(r, n), z, dx, dy) for r, z in rz], cap0=cap0, cap1=cap1, wrap=wrap)

def onaxis(bm, axis, fn):
    """Build with fn() in the default z-extrusion frame, then swap so the extrusion runs along `axis`."""
    bm.verts.ensure_lookup_table(); n0 = len(bm.verts)
    fn()
    bm.verts.ensure_lookup_table()
    for v in bm.verts[n0:]:
        x, y, z = v.co
        if axis == 'y': v.co = (x, z, y)
        elif axis == 'x': v.co = (z, y, x)

def boxy(bm, x0, x1, y0, y1, z0, z1, r=0.05):   # box rounded about the Y axis (vertical pins/legs)
    onaxis(bm, 'y', lambda: boxz(bm, x0, x1, z0, z1, y0, y1, r))

def mk(build):
    b = bmesh.new(); build(b); return b

def _obj(bm, name):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me)
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    return o

def cut(bm, cutters):
    """Boolean DIFFERENCE (exact solver) of closed cutter meshes from a closed part."""
    o = _obj(bm, "tmpPart"); bm.free()
    cos_ = []
    for i, c in enumerate(cutters):
        oc = _obj(c, "tmpCut%d" % i); c.free(); cos_.append(oc)
        md = o.modifiers.new("b%d" % i, 'BOOLEAN'); md.operation = 'DIFFERENCE'; md.object = oc
        try: md.solver = 'EXACT'
        except Exception: pass
    dg = bpy.context.evaluated_depsgraph_get()
    oe = o.evaluated_get(dg); me = oe.to_mesh()
    nb = bmesh.new(); nb.from_mesh(me); oe.to_mesh_clear()
    for x in [o] + cos_:
        d = x.data; bpy.data.objects.remove(x, do_unlink=True); bpy.data.meshes.remove(d)
    return nb

class Mdl:
    def __init__(s): s.parts = []
    def add(s, bm, m): s.parts.append((bm, m)); return bm
    def new(s, m):
        b = bmesh.new(); s.parts.append((b, m)); return b

def finalize(M, name, rotate=True):
    out = bmesh.new(); mats = []
    for bm, m in M.parts:
        if m not in mats: mats.append(m)
        mi = mats.index(m)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for f in bm.faces: f.material_index = mi
        me = bpy.data.meshes.new("tmpJoin"); bm.to_mesh(me); bm.free()
        out.from_mesh(me); bpy.data.meshes.remove(me)
    for v in out.verts:
        x, y, z = v.co
        v.co = (x * MM, -z * MM, y * MM) if rotate else (x * MM, y * MM, z * MM)
    nonman = sum(1 for e in out.edges if len(e.link_faces) != 2)
    me = bpy.data.meshes.new(name); out.to_mesh(me); out.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    for m in mats: me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o, nonman

def overmold(M, secs, n=6, m=None):
    """secs: list of (w, h, r, z) rounded-rect sections for a moulded strain relief."""
    b = M.new(m or PVC())
    loft(b, [ring(rrect(w, h, r, n), z) for w, h, r, z in secs])

def cable(M, r, z0, z1, m=None, dx=0.0, dy=0.0):
    revolve(M.new(m or PVC()), [(r, z0), (r, z1)], 40, dx, dy)

# ================= models =================
def usb_a_plug():
    M = Mdl()
    o, i = rrect(12.0, 4.5, 0.55, 4), rrect(11.4, 3.9, 0.25, 4)
    sh = mk(lambda b: loft(b, [ring(o, -3.0), ring(o, 11.75), ring(i, 11.75), ring(i, -2.7)]))
    wins = [mk(lambda b, x=x, y=y: boxz(b, x - 1.0, x + 1.0, y - 0.6, y + 0.6, 7.0, 9.0, 0.02))
            for x in (-3.5, 3.5) for y in (2.1, -2.1)]
    M.add(cut(sh, wins), NICKEL())
    box(M.new(PBT()), (0, -0.975, 5.5), (11.3, 1.9, 11.5), 0.15)
    for x, z1 in ((-3.5, 10.9), (-1.0, 10.4), (1.0, 10.4), (3.5, 10.9)):
        boxz(M.new(GOLD()), x - 0.5, x + 0.5, -0.06, 0.06, 2.0, z1, 0.02)
    overmold(M, [(15.6, 7.6, 1.6, 0.6), (15.6, 7.6, 1.6, -17.0), (11.0, 6.6, 2.6, -21.5), (5.2, 5.2, 2.59, -25.0)])
    cable(M, 2.0, -24.0, -50.0)
    return M

def usb_a_receptacle():
    M = Mdl()
    o, i = rrect(13.1, 5.72, 0.5, 4), rrect(12.5, 5.12, 0.3, 4)
    M.add(mk(lambda b: loft(b, [ring(o, 0.0), ring(o, 14.0), ring(i, 14.0), ring(i, 0.3)])), TIN())
    p = M.new(PBT())
    prism(p, rrect(12.44, 5.06, 0.28, 4), 0.3, 2.4)
    box(p, (0, 0.97, 7.9), (11.0, 1.84, 11.0), 0.15)
    for x in (-3.5, -1.0, 1.0, 3.5):
        boxz(M.new(GOLD()), x - 0.5, x + 0.5, -0.03, 0.09, 5.0, 12.8, 0.02)
    yb = -2.86
    for sx in (-1, 1):
        boxy(M.new(TIN()), sx * 6.55 - 0.15, sx * 6.55 + 0.15, yb - 3.0, yb + 0.6, 6.2, 7.8, 0.02)
    for x in (-3.5, -1.0, 1.0, 3.5):
        boxy(M.new(TIN()), x - 0.3, x + 0.3, yb - 3.0, -1.8, 1.05, 1.35, 0.02)
    return M

def usbc_plug():
    M = Mdl()
    o, i = rrect(8.25, 2.4, 1.2, 8), rrect(7.75, 1.9, 0.95, 8)
    M.add(mk(lambda b: loft(b, [ring(o, -2.0), ring(o, 6.65), ring(i, 6.65), ring(i, -1.7)])), NICKEL())
    io, ii = rrect(7.72, 1.87, 0.93, 8), rrect(6.95, 1.15, 0.4, 8)
    M.add(mk(lambda b: loft(b, [ring(io, -1.6), ring(io, 6.05), ring(ii, 6.05), ring(ii, 0.5)])), PBT())
    for k in range(12):
        x = (k - 5.5) * 0.5
        for y in (0.53, -0.53):
            boxz(M.new(GOLD()), x - 0.125, x + 0.125, y - 0.07, y + 0.07, 3.6, 5.4, 0.02)
    overmold(M, [(12.0, 6.6, 1.8, 0.2), (12.0, 6.6, 1.8, -17.0), (8.0, 5.2, 2.2, -21.0), (4.4, 4.4, 2.19, -24.0)])
    cable(M, 1.9, -23.0, -50.0)
    return M

def usbc_receptacle():
    M = Mdl()
    o, i = rrect(8.94, 3.26, 1.63, 8), rrect(8.34, 2.56, 1.28, 8)
    M.add(mk(lambda b: loft(b, [ring(o, 0.0), ring(o, 7.35), ring(i, 7.35), ring(i, 0.3)])), NICKEL())
    p = M.new(PBT())
    prism(p, rrect(8.3, 2.52, 1.25, 8), 0.3, 1.15)
    box(p, (0, 0, 3.875), (6.69, 0.70, 5.45), 0.12)
    for k in range(12):
        x = (k - 5.5) * 0.5
        for y in (0.37, -0.37):
            boxz(M.new(GOLD()), x - 0.125, x + 0.125, y - 0.02, y + 0.02, 4.6, 6.3, 0.01)
    yb = -1.63
    for sx in (-1, 1):
        for z in (1.6, 5.8):
            boxy(M.new(NICKEL()), sx * 4.32 - 0.15, sx * 4.32 + 0.15, yb - 1.4, yb + 0.5, z - 0.5, z + 0.5, 0.02)
    for k in range(12):
        x = (k - 5.5) * 0.5
        boxz(M.new(TIN()), x - 0.13, x + 0.13, yb, yb + 0.15, -0.9, 0.4, 0.02)
    return M

def micro_b_plug():
    M = Mdl()
    po, pi_ = chamf_bottom(6.85, 1.8, 0.75, 0.55), chamf_bottom(6.45, 1.4, 0.62, 0.42)
    th = TH(64, po, pi_)
    o, i = rs(po, th), rs(pi_, th)
    M.add(mk(lambda b: loft(b, [ring(o, -1.5), ring(o, 5.4), ring(i, 5.4), ring(i, -1.2)])), NICKEL())
    box(M.new(PBT()), (0, -0.415, 1.85), (5.0, 0.53, 6.1), 0.08)
    for k in range(5):
        x = (k - 2) * 0.65
        boxz(M.new(GOLD()), x - 0.15, x + 0.15, -0.18, -0.08, 2.2, 4.9, 0.02)
    overmold(M, [(10.6, 6.0, 1.6, 0.3), (10.6, 6.0, 1.6, -15.0), (6.8, 4.6, 2.0, -19.0), (3.6, 3.6, 1.79, -21.5)])
    cable(M, 1.6, -21.0, -45.0)
    return M

def hdmi_plug():
    M = Mdl()
    po, pi_ = chamf_bottom(13.9, 4.45, 1.6, 1.3), chamf_bottom(13.3, 3.85, 1.48, 1.18)
    th = TH(96, po, pi_); o, i = rs(po, th), rs(pi_, th)
    M.add(mk(lambda b: loft(b, [ring(o, -2.5), ring(o, 9.5), ring(i, 9.5), ring(i, -2.2)])), NICKEL())
    pio, sl = chamf_bottom(13.26, 3.81, 1.47, 1.17), rrect(10.6, 1.9, 0.2, 3)
    th2 = TH(96, pio); a, s = rs(pio, th2), rs(sl, th2)
    M.add(mk(lambda b: loft(b, [ring(a, -2.0), ring(a, 8.8), ring(s, 8.8), ring(s, 1.0)])), PBT())
    for k in range(10):
        x = (k - 4.5) * 1.0
        boxz(M.new(GOLD()), x - 0.175, x + 0.175, 0.81, 0.95, 6.0, 8.4, 0.02)
    for k in range(9):
        x = (k - 4) * 1.0
        boxz(M.new(GOLD()), x - 0.175, x + 0.175, -0.95, -0.81, 6.0, 8.4, 0.02)
    overmold(M, [(21.0, 11.0, 2.2, 0.3), (21.0, 11.0, 2.2, -24.0), (12.0, 8.0, 3.0, -29.0), (7.6, 7.6, 3.79, -32.0)])
    cable(M, 3.6, -31.0, -60.0)
    return M

def hdmi_receptacle():
    M = Mdl()
    po, pi_ = chamf_bottom(14.5, 5.05, 1.62, 1.3), chamf_bottom(14.0, 4.55, 1.5, 1.2)
    th = TH(96, po, pi_); o, i = rs(po, th), rs(pi_, th)
    M.add(mk(lambda b: loft(b, [ring(o, 0.0), ring(o, 11.0), ring(i, 11.0), ring(i, 0.3)])), NICKEL())
    p = M.new(PBT())
    prism(p, chamf_bottom(13.95, 4.5, 1.48, 1.18), 0.3, 1.6)
    box(p, (0, 0, 5.95), (10.3, 1.45, 8.7), 0.12)
    for k in range(10):
        x = (k - 4.5) * 1.0
        boxz(M.new(GOLD()), x - 0.15, x + 0.15, 0.70, 0.77, 7.0, 10.0, 0.01)
    for k in range(9):
        x = (k - 4) * 1.0
        boxz(M.new(GOLD()), x - 0.15, x + 0.15, -0.77, -0.70, 7.0, 10.0, 0.01)
    yb = -2.525
    for sx in (-1, 1):
        for z in (2.5, 8.5):
            boxy(M.new(NICKEL()), sx * 7.1 - 0.15, sx * 7.1 + 0.15, yb - 2.4, yb + 0.6, z - 0.7, z + 0.7, 0.02)
    for k in range(10):
        x = (k - 4.5) * 1.0
        boxz(M.new(TIN()), x - 0.15, x + 0.15, yb, yb + 0.15, -1.2, 0.4, 0.02)
    for k in range(9):
        x = (k - 4) * 1.0
        boxz(M.new(TIN()), x - 0.15, x + 0.15, yb, yb + 0.15, -2.4, -1.4, 0.02)
    return M

def displayport_plug():
    M = Mdl()
    po, pi_ = dp_outline(15.94, 4.60, 1.8), dp_outline(15.34, 4.0, 1.55)
    th = TH(96, po, pi_); o, i = rs(po, th), rs(pi_, th)
    sh = mk(lambda b: loft(b, [ring(o, -2.5), ring(o, 8.8), ring(i, 8.8), ring(i, -2.2)]))
    wins = [mk(lambda b, x=x: boxz(b, x - 0.75, x + 0.75, 1.6, 2.8, 6.2, 8.2, 0.02)) for x in (-5.4, 5.4)]
    M.add(cut(sh, wins), NICKEL())
    pio, sl = dp_outline(15.30, 3.96, 1.53), rrect(12.6, 1.9, 0.2, 3)
    th2 = TH(96, pio); a, s = rs(pio, th2), rs(sl, th2)
    M.add(mk(lambda b: loft(b, [ring(a, -2.0), ring(a, 8.2), ring(s, 8.2), ring(s, 1.0)])), PBT())
    for k in range(10):
        boxz(M.new(GOLD()), -4.75 + k - 0.15, -4.75 + k + 0.15, 0.81, 0.95, 5.8, 8.2, 0.02)
        boxz(M.new(GOLD()), -4.25 + k - 0.15, -4.25 + k + 0.15, -0.95, -0.81, 5.8, 8.2, 0.02)
    for x in (-5.4, 5.4):   # spring latch hooks rising through the shell windows
        b = M.new(NICKEL())
        loft(b, [ring(rrect(1.2, 0.3, 0.05, 2), 2.0, x, 2.05), ring(rrect(1.2, 0.3, 0.05, 2), 6.4, x, 2.25),
                 ring(rrect(1.2, 0.9, 0.1, 2), 7.3, x, 2.55), ring(rrect(1.2, 0.3, 0.05, 2), 8.0, x, 2.25)])
    overmold(M, [(19.5, 9.6, 2.2, 0.3), (19.5, 9.6, 2.2, -27.0), (11.0, 8.0, 3.0, -32.0), (6.6, 6.6, 3.29, -35.0)])
    box(M.new(PVC()), (0, 4.95, -9.0), (6.0, 0.7, 8.0), 0.3, 4)   # latch release button
    cable(M, 3.0, -34.0, -60.0)
    return M

T568B = [("WhiteOrange", (0.95, 0.80, 0.62)), ("Orange", (0.92, 0.36, 0.05)), ("WhiteGreen", (0.78, 0.92, 0.76)),
         ("Blue", (0.08, 0.20, 0.72)), ("WhiteBlue", (0.76, 0.82, 0.96)), ("Green", (0.08, 0.50, 0.16)),
         ("WhiteBrown", (0.86, 0.76, 0.64)), ("Brown", (0.36, 0.19, 0.08))]

def modular_plug(npos, ncont, width, length, cable_poly, wires, latch_z):
    """FCC 68.500 / IEC 60603-7 style modular plug. Contacts on top, latch underneath."""
    M = Mdl()
    body = mk(lambda b: prism(b, rrect(width, 6.6, 0.5, 4), 0.0, length))
    cw = width - 1.48
    cuts = [mk(lambda b: boxz(b, -cw / 2, cw / 2, -2.95, 1.95, -1.0, length - 2.0, 0.3))]
    for k in range(npos):
        x = (k - (npos - 1) / 2) * 1.02
        cuts.append(mk(lambda b, x=x: boxz(b, x - 0.33, x + 0.33, 1.0, 3.6, length - 8.6, length + 1.0, 0.02)))
    M.add(cut(body, cuts), CLEAR())
    first = (npos - ncont) // 2
    for k in range(first, first + ncont):
        x = (k - (npos - 1) / 2) * 1.02
        boxz(M.new(GOLD()), x - 0.15, x + 0.15, 1.05, 3.05, length - 8.0, length - 1.0, 0.02)
    # cable jacket inside the rear cavity + fanned conductors
    b = M.new(GREY()); loft(b, [ring(cable_poly, -40.0, 0, -0.5), ring(cable_poly, 5.0, 0, -0.5)])
    for k, (nm, rgb) in enumerate(wires):
        kk = first + k
        x = (kk - (npos - 1) / 2) * 1.02
        b = M.new(WIRE(nm, rgb))
        c = circle(0.42, 12)
        loft(b, [ring(c, 4.0, x * 0.4, -0.45), ring(c, 5.5, x * 0.45, -0.3), ring(c, 9.0, x, 0.75), ring(c, length - 2.2, x, 0.75)])
    # cantilever latch (catch projection 1.4 mm -> 8.0 mm overall height)
    zf, zs1, zs0, zt = latch_z
    secs = [(3.3, zf, -3.0), (3.3, zf - 2.8, -3.65), (3.3, zs1 + 0.1, -3.95), (6.0, zs1, -4.0),
            (6.0, zs0, -4.2), (3.3, zs0 - 0.1, -4.22), (3.3, zt, -4.25)]
    b = M.new(CLEAR())
    loft(b, [ring(rrect(w, 0.9, 0.25, 2), z, 0, y) for w, z, y in secs])
    return M

def rj45_plug():
    return modular_plug(8, 8, 11.68, 22.48, circle(2.1, 32), T568B, (21.6, 16.4, 13.6, 8.0))

def rj11_plug():
    wires = [("Black", (0.03, 0.03, 0.03)), ("Red", (0.75, 0.05, 0.04)), ("GreenRJ11", (0.08, 0.5, 0.16)), ("Yellow", (0.9, 0.75, 0.05))]
    return modular_plug(6, 4, 9.65, 13.34, rrect(5.08, 2.54, 1.2, 6), wires, (12.6, 9.0, 7.0, 2.0))

def rj45_jack():
    M = Mdl()
    W, H, D = 15.9, 13.4, 21.3
    ow, oy0, oh = 11.91, 2.9, 6.83          # opening (datum W) and height
    nw, nd = 6.30, 1.6                      # latch notch
    hb = mk(lambda b: boxz(b, -W / 2, W / 2, 0.0, H, 0.0, D, 0.4))
    cuts = [mk(lambda b: boxz(b, -ow / 2, ow / 2, oy0, oy0 + oh, 4.3, D + 1, 0.3)),
            mk(lambda b: boxz(b, -nw / 2, nw / 2, oy0 - nd, oy0 + 0.5, 6.0, D + 1, 0.1))]
    M.add(cut(hb, cuts), PBT())
    for k in range(8):   # 0.457 mm wire contacts sloping down from the front
        x = (k - 3.5) * 1.02
        b = M.new(GOLD()); c = circle(0.2286, 10)
        loft(b, [ring(c, 18.5, x, oy0 + oh + 0.3), ring(c, 17.5, x, oy0 + oh - 0.4), ring(c, 8.0, x, oy0 + oh - 2.8),
                 ring(c, 5.5, x, oy0 + oh + 0.5)])
    for k in range(8):   # PCB pins, two staggered rows
        x = (k - 3.5) * 1.02; z = 3.0 if k % 2 == 0 else 5.54
        boxy(M.new(TIN()), x - 0.22, x + 0.22, -3.3, 1.0, z - 0.22, z + 0.22, 0.05)
    for sx in (-1, 1):   # plastic locating pegs
        b = M.new(PBT())
        onaxis(b, 'y', lambda: revolve(b, [(1.0, -2.8), (1.6, -2.3), (1.6, 0.3)], 32, sx * 5.715, 9.0))
    return M

def trs_plug():
    M = Mdl()
    revolve(M.new(NICKEL()), [(1.75, -3.0), (1.75, 4.9), (1.68, 5.0)])
    revolve(M.new(PBT()), [(1.72, 4.98), (1.72, 5.82)])
    revolve(M.new(NICKEL()), [(1.68, 5.8), (1.75, 5.9), (1.75, 8.6), (1.68, 8.7)])
    revolve(M.new(PBT()), [(1.30, 8.68), (1.30, 9.62)])
    revolve(M.new(NICKEL()), [(1.30, 9.6), (1.75, 10.3), (1.75, 12.0), (1.65, 12.6), (1.42, 13.2), (1.05, 13.65),
                              (0.55, 13.92), (0.12, 14.0)])
    revolve(M.new(PVC()), [(2.7, 0.0), (3.0, -0.4), (3.0, -13.0), (2.7, -15.0), (2.2, -19.0), (2.0, -21.0)])
    cable(M, 1.5, -20.0, -45.0)
    return M

def trs_jack():
    M = Mdl()
    po = rect(-3.0, 3.0, -2.5, 2.5)
    th = TH(64, po); o, i = rs(po, th), rs(circle(1.8, 64), th)
    M.add(mk(lambda b: loft(b, [ring(o, 0.0), ring(o, 11.4), ring(i, 11.4), ring(i, 1.0)])), PBT())
    revolve(M.new(PBT()), [(2.5, 11.3), (2.5, 13.3), (2.4, 13.4), (1.8, 13.4), (1.8, 11.3)], 64, wrap=True)
    boxz(M.new(TIN()), -0.4, 0.4, -1.8, -1.5, 3.0, 9.5, 0.05)      # tip spring finger
    boxz(M.new(TIN()), 1.2, 1.6, -1.2, 1.2, 6.0, 8.0, 0.05)        # ring contact
    for x, z in ((0.0, 1.0), (2.4, 5.0), (-2.4, 8.5)):
        boxy(M.new(TIN()), x - 0.5, x + 0.5, -2.5 - 3.0, -2.0, z - 0.15, z + 0.15, 0.03)
    return M

def barrel_plug():
    M = Mdl()
    revolve(M.new(NICKEL()), [(2.75, -4.0), (2.75, 9.3), (2.62, 9.5), (2.45, 9.5), (2.45, -4.0)], 48, wrap=True)
    revolve(M.new(PBT()), [(2.42, -4.0), (2.42, 8.9), (1.42, 8.9), (1.42, -4.0)], 48, wrap=True)
    revolve(M.new(NICKEL()), [(1.40, -4.0), (1.40, 9.0), (1.05, 9.0), (1.05, -4.0)], 48, wrap=True)
    revolve(M.new(PVC()), [(3.6, 0.0), (4.5, -1.0), (4.5, -16.0), (3.4, -19.0), (2.4, -24.0), (2.0, -26.0)])
    cable(M, 1.9, -25.0, -55.0)
    return M

def barrel_jack():
    M = Mdl()
    ay = 6.5
    po = rect(-4.5, 4.5, -ay, 11.0 - ay)
    th = TH(64, po); o, i = rs(po, th), rs(circle(3.2, 64), th)
    M.add(mk(lambda b: loft(b, [ring(o, 0.0, 0, ay), ring(o, 14.4, 0, ay), ring(i, 14.4, 0, ay), ring(i, 5.4, 0, ay)])), PBT())
    revolve(M.new(NICKEL()), [(1.0, 4.0), (1.0, 13.5), (0.8, 13.8), (0.4, 13.95)], 32, 0, ay)
    boxz(M.new(TIN()), -1.0, 1.0, ay - 3.2, ay - 2.8, 6.5, 12.5, 0.05)   # sleeve spring
    boxy(M.new(TIN()), -1.5, 1.5, -3.5, 1.5, 0.7, 1.1, 0.05)              # pin 1 (centre pin)
    boxy(M.new(TIN()), -1.5, 1.5, -3.5, 1.5, 10.5, 10.9, 0.05)            # pin 2 (sleeve)
    boxy(M.new(TIN()), 4.5, 4.9, -3.5, 1.5, 5.5, 8.5, 0.05)               # pin 3 (switch)
    return M

C13_FACE = (24.0, 15.5, 4.5)
LN_Y, E_Y = -1.0, 3.0

def iec_c13():
    M = Mdl()
    w, h, c = C13_FACE
    front = mk(lambda b: prism(b, chamf_top(w, h, c), -16.0, 0.0))
    holes = [mk(lambda b, x=x, y=y: boxz(b, x - 1.2, x + 1.2, y - 2.3, y + 2.3, -12.0, 1.0, 0.2))
             for x, y in ((-7.0, LN_Y), (7.0, LN_Y), (0.0, E_Y))]
    M.add(cut(front, holes), PVC())
    for x, y in ((-7.0, LN_Y), (7.0, LN_Y), (0.0, E_Y)):
        for sx in (-1, 1):
            boxz(M.new(TIN()), x + sx * 0.95 - 0.15, x + sx * 0.95 + 0.15, y - 2.0, y + 2.0, -11.5, -3.5, 0.05)
    overmold(M, [(29.0, 21.0, 4.0, -15.5), (29.0, 21.0, 4.0, -33.0), (15.0, 12.0, 5.0, -41.0), (9.0, 9.0, 4.49, -45.0)])
    cable(M, 3.6, -44.0, -80.0)
    return M

def iec_c14():
    M = Mdl()
    w, h, c = C13_FACE
    rp = chamf_top(w + 0.5, h + 0.5, c + 0.25)
    fl = mk(lambda b: prism(b, rrect(31.0, 23.0, 1.5, 4), 0.0, 2.6))
    M.add(cut(fl, [mk(lambda b: prism(b, rp, -1.0, 3.6))]), PBT())
    bd = mk(lambda b: prism(b, rrect(27.2, 19.6, 0.8, 4), -22.0, 0.0))
    M.add(cut(bd, [mk(lambda b: prism(b, rp, -13.0, 1.0))]), PBT())
    for x, y in ((-7.0, LN_Y), (7.0, LN_Y), (0.0, E_Y)):
        b = M.new(NICKEL())
        loft(b, [ring(rrect(2.0, 4.0, 0.25, 3), -13.5, x, y), ring(rrect(2.0, 4.0, 0.25, 3), -2.6, x, y),
                 ring(rrect(1.4, 3.4, 0.25, 3), -2.0, x, y)])
        boxz(M.new(TIN()), x - 0.4, x + 0.4, y - 3.15, y + 3.15, -30.0, -21.5, 0.05)   # 6.3 x 0.8 tab
    for sy in (-1, 1):   # snap-in barbs
        b = M.new(PBT())
        yb = sy * 9.8
        loft(b, [ring(rrect(8.0, 0.2, 0.05, 2), -9.0, 0, yb + sy * 0.05), ring(rrect(8.0, 1.6, 0.1, 2), -3.2, 0, yb + sy * 0.75),
                 ring(rrect(8.0, 0.2, 0.05, 2), -3.0, 0, yb + sy * 0.05)])
    return M

XLR_PINS = ((-3.9, 2.25), (3.9, 2.25), (0.0, -4.5))   # pins 1, 2, 3 seen from the male mating face

def xlr_male():
    M = Mdl()
    sh = mk(lambda b: revolve(b, [(9.5, -44.0), (9.5, -0.4), (9.2, 0.0), (8.1, 0.0), (8.1, -12.0)], 64))
    cuts = [mk(lambda b: boxz(b, -1.1, 1.1, 7.6, 8.8, -11.0, 1.0, 0.1)),     # key slot
            mk(lambda b: boxz(b, -1.6, 1.6, 8.2, 10.2, -6.0, -3.0, 0.1))]    # latch window
    M.add(cut(sh, cuts), ZINC())
    revolve(M.new(PBT()), [(8.06, -12.0), (8.06, -10.0)], 64)
    for x, y in XLR_PINS:
        revolve(M.new(SILVER()), [(0.8, -10.5), (0.8, -2.3), (0.6, -1.7), (0.2, -1.5)], 24, x, y)
    revolve(M.new(PVC()), [(9.0, -43.0), (9.0, -48.0), (7.2, -58.0), (5.2, -70.0), (4.0, -82.0)], 64)
    cable(M, 3.25, -81.0, -105.0)
    return M

def xlr_female():
    M = Mdl()
    ins = mk(lambda b: revolve(b, [(7.6, 0.0), (7.9, -0.3), (7.9, -12.0)], 64))
    holes = [mk(lambda b, x=x, y=y: revolve(b, [(0.95, 1.0), (0.95, -9.0)], 24, -x, y)) for x, y in XLR_PINS]
    M.add(cut(ins, holes), PBT())
    boxz(M.new(PBT()), -0.9, 0.9, 7.7, 8.4, -10.5, -0.5, 0.1)          # key rib
    for x, y in XLR_PINS:
        revolve(M.new(SILVER()), [(0.85, -9.0), (0.85, -1.2), (0.6, -1.2), (0.6, -9.0)], 24, -x, y, wrap=True)
    boxz(M.new(NICKEL()), -1.0, 1.0, 7.8, 8.55, -6.0, -5.0, 0.05)        # latch tooth
    revolve(M.new(ZINC()), [(8.6, -10.5), (9.3, -10.6), (9.5, -11.0), (9.5, -44.0)], 64)
    box(M.new(NICKEL()), (0, 9.65, -15.0), (4.0, 0.8, 6.0), 0.35, 4)    # latch push button
    revolve(M.new(PVC()), [(9.0, -43.0), (9.0, -48.0), (7.2, -58.0), (5.2, -70.0), (4.0, -82.0)], 64)
    cable(M, 3.25, -81.0, -105.0)
    return M

def jst_xh_housing(n):
    M = Mdl()
    C = 2.5 * n + 2.3; T = 4.1; Hh = 7.75
    hb = mk(lambda b: boxz(b, -C / 2, C / 2, -T / 2, T / 2, 0.0, Hh, 0.15))
    cuts = []
    xs = [(k - (n - 1) / 2) * 2.5 for k in range(n)]
    for x in xs:
        cuts.append(mk(lambda b, x=x: boxz(b, x - 0.95, x + 0.95, -1.25, 1.35, 1.2, Hh + 1.0, 0.1)))
        cuts.append(mk(lambda b, x=x: boxz(b, x - 0.55, x + 0.55, -0.55, 0.55, -1.0, 1.5, 0.05)))
    M.add(cut(hb, cuts), NYLON())
    b = M.new(NYLON())   # locking ramp on the front face
    loft(b, [ring(rrect(2.0, 0.1, 0.03, 1), 2.4, 0, -T / 2 - 0.0), ring(rrect(2.0, 0.7, 0.05, 1), 4.4, 0, -T / 2 - 0.3),
             ring(rrect(2.0, 0.7, 0.05, 1), 4.6, 0, -T / 2 - 0.3)])
    cols = [("Red", (0.75, 0.05, 0.04)), ("Black", (0.03, 0.03, 0.03)), ("Yellow", (0.9, 0.75, 0.05)), ("Blue", (0.08, 0.2, 0.72))]
    for k, x in enumerate(xs):
        boxz(M.new(TIN()), x - 0.75, x + 0.75, -0.95, 0.95, 1.4, 6.8, 0.1)
        nm, rgb = cols[k % len(cols)]
        revolve(M.new(WIRE(nm, rgb)), [(0.7, 6.0), (0.7, 20.0)], 24, x, 0.1)
    return M

def jst_xh_header(n):
    M = Mdl()
    W = 2.5 * n + 2.4; D = 5.75; H = 7.0
    p = M.new(NYLON())
    boxz(p, -W / 2, W / 2, -D / 2, D / 2, 0.0, 1.4, 0.1)                      # base
    boxz(p, -W / 2, W / 2, D / 2 - 0.8, D / 2, 1.3, H, 0.1)                   # rear wall
    fw = mk(lambda b: boxz(b, -W / 2, W / 2, -D / 2, -D / 2 + 0.85, 1.3, H, 0.1))   # front wall
    M.add(cut(fw, [mk(lambda b: boxz(b, -1.2, 1.2, -D / 2 - 1, -D / 2 + 2, 3.7, 6.2, 0.05))]), NYLON())
    for k in range(n):
        x = (k - (n - 1) / 2) * 2.5
        b = M.new(TIN())
        loft(b, [ring(rrect(0.64, 0.64, 0.05, 1), -3.4, x, 0), ring(rrect(0.64, 0.64, 0.05, 1), 5.7, x, 0),
                 ring(rrect(0.3, 0.3, 0.05, 1), 6.1, x, 0)])
    return M

def dupont_1p():
    M = Mdl()
    s = 2.54
    hb = mk(lambda b: boxz(b, -s / 2, s / 2, -s / 2, s / 2, 0.0, 14.0, 0.12))
    cuts = [mk(lambda b: boxz(b, -0.95, 0.95, -0.95, 0.95, -0.5, 13.0, 0.05)),
            mk(lambda b: boxz(b, -0.5, 0.5, -0.5, 0.5, 12.5, 14.5, 0.02)),
            mk(lambda b: boxz(b, -0.5, 0.5, 0.7, 1.6, 7.0, 9.5, 0.02))]
    M.add(cut(hb, cuts), PBT())
    boxz(M.new(TIN()), -0.8, 0.8, -0.8, 0.8, 5.0, 12.4, 0.1)
    boxz(M.new(TIN()), -0.4, 0.4, 0.8, 1.05, 7.4, 9.0, 0.03)     # retention lance
    revolve(M.new(TIN()), [(0.85, 1.0), (0.85, 4.8)], 24)
    revolve(M.new(WIRE("Red", (0.75, 0.05, 0.04))), [(0.7, -18.0), (0.7, 2.5)], 24)
    return M

# ================= catalog =================
S = {
 "usbwiki": {"label": "Wikipedia — USB hardware (connector dimension table)", "url": "https://en.wikipedia.org/wiki/USB_hardware"},
 "usbac": {"label": "Access Communications — USB connector dimensions", "url": "https://www.accesscomms.com.au/usb-connector-dimensions/"},
 "usbc": {"label": "Wikipedia — USB-C (receptacle 8.34 × 2.56 × 6.20 mm)", "url": "https://en.wikipedia.org/wiki/USB-C"},
 "hdmi": {"label": "Electronics Notes — HDMI connector types (Type A 13.9 × 4.45 / 14 × 4.55 mm)", "url": "https://www.electronics-notes.com/articles/audio-video/hdmi/hdmi-connectors.php"},
 "hdmicui": {"label": "Same Sky HD05-19-TH-TR HDMI Type A receptacle (14.5 mm wide)", "url": "https://cuidevices.com/product/interconnect/connectors/hdmi-connectors/hd05-19-th-tr"},
 "dp": {"label": "Wikipedia — DisplayPort (16.10 × 4.76 × 8.88 mm, 20 pins)", "url": "https://en.wikipedia.org/wiki/DisplayPort"},
 "dpmolex": {"label": "Molex DisplayPort interconnect datasheet (0.50 mm pitch, dual latch)", "url": "https://www.tti.com/content/dam/ttiinc/manufacturers/molex/doc/molex-displayport-interconnect-system-datasheet-specification.pdf"},
 "mod": {"label": "Wikipedia — Modular connector (8P 11.68 × 8.00 × 22.48 mm, 1.02 mm pitch)", "url": "https://en.wikipedia.org/wiki/Modular_connector"},
 "ieee": {"label": "IEEE 802.3 liaison — FCC/TIA modular plug & jack figures", "url": "https://www.ieee802.org/3/minutes/jul03/2003-066a_IEEE802-3_Liaison_rev1_att2.pdf"},
 "phone": {"label": "Wikipedia — Phone connector (3.5 mm, ~15 mm long)", "url": "https://en.wikipedia.org/wiki/Phone_connector_(audio)"},
 "sj": {"label": "Same Sky SJ-353x 3.5 mm jack drawing", "url": "https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/368/SJ-353xNGS.pdf"},
 "coax": {"label": "Wikipedia — Coaxial power connector (IEC 60130-10 Type A 5.5/2.1)", "url": "https://en.wikipedia.org/wiki/Coaxial_power_connector"},
 "pj002": {"label": "DigiKey — PJ-002A power jack (5.5 mm OD, 9.5 mm mating length)", "url": "https://www.digikey.ca/en/products/detail/cui-devices/PJ-002A/96962"},
 "pjds": {"label": "PJ-002A datasheet (Ø2.0 mm centre pin, 9.0 mm insertion depth)", "url": "https://scl.engr.uconn.edu/courses/f2015-ece3411/preliminaries/DC_Power_Jack_Datasheet.pdf"},
 "iec": {"label": "Wikipedia — IEC 60320 (C13/C14 pin spacing 14 mm / 4 mm)", "url": "https://en.wikipedia.org/wiki/IEC_320"},
 "c14rs": {"label": "RS — C14 chassis plug, depth 32.5 mm, cut-out 19.8 × 27.4 mm", "url": "https://hkcn.rs-online.com/web/p/iec-connectors/3118031"},
 "schurter": {"label": "Schurter 1061 C14 inlet datasheet (6.3 × 0.8 mm tabs)", "url": "https://www.schurter.com/pdf/english/typ_1061.pdf"},
 "xlr": {"label": "Wikipedia — XLR connector (IEC 61076-2-103, pin 1/2/3 roles)", "url": "https://en.wikipedia.org/wiki/XLR_connector"},
 "xlrth": {"label": "Thomann — 3-pin XLR cable connector, 82 × 19 mm", "url": "https://www.thomannmusic.com/amphenol_ac3f.htm"},
 "jst": {"label": "JST XH connector datasheet (2.5 mm pitch, XHP & B#B-XH-A tables)", "url": "https://pcb.mit.edu/labs/lab_01_KiCAD/eXH.pdf"},
 "jst2": {"label": "JST XH datasheet (Arrow copy) — XHP-n A/B/C table", "url": "https://static6.arrow.com/aropdfconversion/1248257e9fc7b70c137bd836a2a561c241878792/exh-h.pdf"},
 "dupont": {"label": "ProtoSupplies — 2.54 mm 1-pin housing, 14 × 2.54 mm", "url": "https://protosupplies.com/product/2-54mm-housing-1p/"},
 "pololu": {"label": "Pololu 1900 — 0.1\" crimp housing 1×1", "url": "https://www.pololu.com/product/1900"},
}

def E(slug, name, family, std, key, kw, summary, specs, src, ref, orbit="25deg 65deg auto"):
    return dict(slug=slug, name=name, family=family, standard=std, category="Electronics", key=key, keywords=kw,
                summary=summary, specs=specs, sources=[S[k] for k in src], reference=ref, orbit=orbit)

MODELS = [
 (usb_a_plug, True, E("conn-usb-a-plug", "USB Type-A plug (USB 2.0) with overmold", "USB connectors", "USB 2.0 Standard-A",
   "Shell 12.0 × 4.5 mm · 11.75 mm mating length", "usb a plug cable male usb 2.0 standard-a connector",
   "USB Standard-A cable plug: nickel-plated steel shell 12.0 × 4.5 mm, black insulator with four gold contacts (VBUS/GND longer than D−/D+ so power mates first), latch windows, moulded strain relief and Ø4 mm cable stub.",
   [["Shell outside", "12.0 × 4.5 mm"], ["Mating length", "11.75 mm (min)"], ["Contacts", "4 (1 VBUS, 2 D−, 3 D+, 4 GND)"], ["Contact pitch", "3.5 / 1.0 mm from centre"], ["Cable", "Ø4.0 mm stub"]],
   ["usbwiki", "usbac"], "Plug face from the USB hardware dimension table (12.0 × 4.5, min length 11.75); overmold and contact layout are typical, not from a single drawing.")),
 (usb_a_receptacle, True, E("conn-usb-a-receptacle", "USB Type-A receptacle, PCB right-angle", "USB connectors", "USB 2.0 Standard-A",
   "Opening 12.5 × 5.12 mm · 14 mm deep", "usb a receptacle socket female pcb through hole right angle port",
   "Through-hole USB Standard-A receptacle: tin-plated shell with 12.5 × 5.12 mm opening, black tongue with four gold contacts underneath, two shell mounting legs and four signal pins.",
   [["Opening", "12.5 × 5.12 mm"], ["Shell outside", "13.1 × 5.72 mm"], ["Shell depth", "14.0 mm"], ["Tongue", "11.0 × 1.84 mm"], ["Mounting", "2 shell legs + 4 pins"]],
   ["usbwiki", "usbac"], "Opening from the USB hardware table; housing depth ~14 mm per Access Communications; leg/pin placement typical.")),
 (usbc_plug, True, E("conn-usb-c-plug", "USB Type-C plug with overmold", "USB connectors", "USB Type-C (24-pin)",
   "Shell 8.25 × 2.4 mm · 6.65 mm mating length", "usb c type-c plug cable male 24 pin reversible",
   "Reversible USB Type-C cable plug: 8.25 × 2.40 mm stadium-shaped nickel shell, insulator with two rows of 12 gold contacts at 0.5 mm pitch, moulded overmold and Ø3.8 mm cable stub.",
   [["Shell outside", "8.25 × 2.40 mm"], ["Mating length", "6.65 mm (spec min 6.51)"], ["Contacts", "2 × 12 @ 0.5 mm"], ["Overmold", "12.0 × 6.6 mm"], ["Cable", "Ø3.8 mm"]],
   ["usbwiki", "usbac", "usbc"], "Plug outline 8.25 × 2.4 and min length 6.51 (Wikipedia table), 6.65 insertion (Access Communications).")),
 (usbc_receptacle, True, E("conn-usb-c-receptacle", "USB Type-C receptacle, PCB horizontal", "USB connectors", "USB Type-C (24-pin)",
   "Opening 8.34 × 2.56 × 6.2 mm", "usb c type-c receptacle socket female pcb smd port",
   "Horizontal USB Type-C receptacle: nickel shell with 8.34 × 2.56 mm opening, 6.2 mm deep, centre tongue (6.69 × 0.70 mm) with 12 gold pads per side, four through-hole shell legs and 12 SMT tails.",
   [["Opening", "8.34 × 2.56 mm"], ["Opening depth", "6.20 mm"], ["Tongue", "6.69 × 0.70 mm"], ["Pads", "2 × 12 @ 0.5 mm"], ["Shell outside", "8.94 × 3.26 × 7.35 mm"]],
   ["usbc", "usbwiki"], "Opening and depth from the USB-C / USB hardware tables; tongue per Type-C receptacle interface; shell length and footprint typical.")),
 (micro_b_plug, True, E("conn-micro-usb-b-plug", "Micro-USB B plug with overmold", "USB connectors", "USB 2.0 Micro-B",
   "Shell 6.85 × 1.8 mm trapezoid", "micro usb b plug cable male phone charger 5 pin",
   "Micro-USB B cable plug: 6.85 × 1.80 mm trapezoidal nickel shell, insulator with five gold contacts at 0.65 mm pitch, moulded overmold and Ø3.2 mm cable stub.",
   [["Shell outside", "6.85 × 1.80 mm"], ["Mating length", "5.4 mm (min)"], ["Contacts", "5 @ 0.65 mm"], ["Cable", "Ø3.2 mm"]],
   ["usbwiki"], "Plug outline and min length from the USB hardware table; chamfer size and overmold typical.")),
 (hdmi_plug, True, E("conn-hdmi-a-plug", "HDMI Type A plug with overmold", "HDMI connectors", "HDMI Type A (19-pin)",
   "Shell 13.9 × 4.45 mm", "hdmi type a plug cable male 19 pin full size",
   "Full-size HDMI Type A plug: 13.9 × 4.45 mm nickel shell with chamfered lower corners, insulator slot with 19 gold contacts (10 upper, 9 lower, 0.5 mm staggered pitch), overmold and Ø7.2 mm cable.",
   [["Shell outside", "13.9 × 4.45 mm"], ["Contacts", "19 (10 + 9)"], ["Contact pitch", "1.0 mm per row, 0.5 mm staggered"], ["Overmold", "21 × 11 mm"], ["Cable", "Ø7.2 mm"]],
   ["hdmi"], "Outline from Electronics Notes (13.9 × 4.45 plug); chamfer size, mating length and overmold approximate.")),
 (hdmi_receptacle, True, E("conn-hdmi-a-receptacle", "HDMI Type A receptacle, PCB", "HDMI connectors", "HDMI Type A (19-pin)",
   "Opening 14.0 × 4.55 mm · 14.5 mm wide", "hdmi type a receptacle socket female pcb port",
   "HDMI Type A board receptacle: nickel shell 14.5 mm wide with a 14.0 × 4.55 mm opening, centre tongue with 19 gold contacts, four shell legs and 19 SMT tails in two rows.",
   [["Opening", "14.0 × 4.55 mm"], ["Shell width", "14.5 mm"], ["Contacts", "19"], ["Depth", "11.0 mm (approx.)"]],
   ["hdmi", "hdmicui"], "Opening from Electronics Notes; 14.5 mm body width from Same Sky HD05-19-TH-TR; depth and tongue approximate.")),
 (displayport_plug, True, E("conn-displayport-plug", "DisplayPort plug (latching) with overmold", "DisplayPort connectors", "VESA DisplayPort (20-pin)",
   "Shell ≈15.9 × 4.6 mm · one chamfered corner", "displayport dp plug cable male 20 pin latch",
   "Full-size DisplayPort plug: asymmetric shell with one chamfered corner, insulator with 20 gold contacts at 0.5 mm staggered pitch, two spring latch hooks through the shell and a release button on the overmold.",
   [["Mates", "Receptacle 16.10 × 4.76 × 8.88 mm"], ["Plug shell", "15.94 × 4.60 mm"], ["Contacts", "20 @ 0.5 mm"], ["Latch", "Dual hook, push-button release"]],
   ["dp", "dpmolex"], "Shell sized from the 16.10 × 4.76 receptacle (Wikipedia) less clearance; 0.5 mm pitch and dual latch from the Molex datasheet; chamfer size approximate.")),
 (rj45_plug, True, E("conn-rj45-plug", "RJ45 8P8C modular plug, clear", "Modular connectors", "IEC 60603-7 / TIA-568 (8P8C)",
   "11.68 × 8.00 × 22.48 mm · 1.02 mm pitch", "rj45 8p8c ethernet plug clear crimp cat5e cat6 t568b",
   "Clear polycarbonate 8P8C plug: 11.68 mm wide, 6.6 mm insertion height plus a 1.4 mm latch catch (8.00 mm overall), eight gold blades at 1.02 mm pitch in slots, T568B-coloured conductors fanned out of a slim Ø4.2 mm patch-cable jacket.",
   [["Width", "11.68 mm"], ["Height", "8.00 mm (6.60 body + latch)"], ["Length", "22.48 mm"], ["Contacts", "8 @ 1.02 mm"], ["Wiring", "T568B"], ["Latch catch", "1.4 mm"]],
   ["mod", "ieee"], "Body dims from Wikipedia's modular connector table; 1.397 mm catch projection from the FCC figures in the IEEE liaison PDF.")),
 (rj45_jack, True, E("conn-rj45-jack", "RJ45 8P8C jack, PCB right-angle (tab down)", "Modular connectors", "IEC 60603-7 / FCC 68.500",
   "Opening 11.91 × 6.83 mm · 15.9 × 13.4 × 21.3 mm", "rj45 jack socket 8p8c ethernet pcb through hole unshielded",
   "Unshielded through-hole RJ45 jack: black housing with the 11.91 × 6.83 mm plug opening and latch notch, eight Ø0.457 mm gold wire contacts, eight pins in two staggered rows and two plastic locating pegs.",
   [["Opening width", "11.91 mm"], ["Opening height", "6.83 mm"], ["Contact wire", "Ø0.457 mm"], ["Contacts", "8 @ 1.02 mm"], ["Housing", "15.9 × 13.4 × 21.3 mm (typical)"]],
   ["ieee", "mod"], "Opening and contact-wire size from the FCC jack figure (IEEE liaison PDF); housing envelope and PCB pattern typical.")),
 (rj11_plug, True, E("conn-rj11-plug", "RJ11 6P4C modular plug, clear", "Modular connectors", "FCC 68.500 (6P4C)",
   "9.65 mm wide · 6.6 mm · flat 4-wire cord", "rj11 6p4c telephone plug phone line clear crimp",
   "Clear 6-position plug loaded with four contacts (RJ11/RJ14 style) on flat 2.54 × 5.08 mm telephone cordage with black, red, green and yellow conductors.",
   [["Width", "9.65 mm"], ["Insertion height", "6.60 mm"], ["Length", "13.34 mm"], ["Positions / contacts", "6 / 4"], ["Cordage", "2.54 × 5.08 mm flat"]],
   ["ieee", "mod"], "6-position plug width 9.652 mm and flat cordage section from the FCC figures; length from Wikipedia's table.")),
 (trs_plug, True, E("conn-trs-3_5-plug", "3.5 mm TRS stereo plug with overmold", "Audio connectors", "IEC 60130-8 / JIS C 6560",
   "Ø3.5 mm · 14 mm shaft", "3.5mm aux headphone jack plug stereo trs mini jack",
   "3.5 mm stereo (tip-ring-sleeve) plug: nickel-plated tip, ring and sleeve separated by black insulators, detent groove behind the tip, moulded body and Ø3 mm cable.",
   [["Diameter", "3.5 mm"], ["Shaft length", "14 mm"], ["Contacts", "Tip L, Ring R, Sleeve GND"], ["Body", "Ø6.0 mm"]],
   ["phone"], "Diameter and ~15 mm overall length from Wikipedia; contact zone lengths approximate.")),
 (trs_jack, True, E("conn-trs-3_5-jack", "3.5 mm stereo jack, PCB right-angle", "Audio connectors", "IEC 60130-8",
   "6.0 × 5.0 × 13.4 mm · Ø3.6 hole", "3.5mm audio jack socket headphone pcb through hole",
   "Board-mount 3.5 mm stereo jack: black housing 6.0 mm wide with Ø5 mm front nozzle and Ø3.6 mm bore, tin-plated spring contacts and three solder pins.",
   [["Hole", "Ø3.6 mm"], ["Body", "6.0 × 5.0 × 11.4 mm"], ["Nozzle", "Ø5.0 × 2.0 mm"], ["Pins", "3"]],
   ["sj", "phone"], "Bore, width and length from Same Sky SJ-353x drawing values; pin positions approximate.")),
 (barrel_plug, True, E("conn-barrel-5_5x2_1-plug", "5.5 × 2.1 mm DC barrel plug", "DC power connectors", "IEC 60130-10 Type A",
   "Ø5.5 OD / Ø2.1 ID · 9.5 mm", "dc barrel plug 5.5x2.1 power jack plug adapter arduino",
   "Straight DC power plug: Ø5.5 mm outer sleeve, insulator, Ø2.1 mm inner contact, 9.5 mm mating length, moulded grip and Ø3.8 mm cable.",
   [["Outer diameter", "5.5 mm"], ["Inner diameter", "2.1 mm"], ["Mating length", "9.5 mm"], ["Grip", "Ø9.0 mm"]],
   ["coax", "pj002"], "5.5/2.1 per IEC 60130-10 Type A (Wikipedia); 9.5 mm mating length from PJ-002A.")),
 (barrel_jack, True, E("conn-barrel-5_5x2_1-jack", "5.5 × 2.1 mm DC barrel jack, PCB", "DC power connectors", "IEC 60130-10 Type A",
   "9.0 × 11.0 × 14.4 mm · Ø2.0 pin", "dc power jack barrel socket pcb 5.5mm 2.1mm through hole",
   "Right-angle through-hole DC jack: black housing 9.0 × 11.0 × 14.4 mm, Ø6.4 mm bore 9.0 mm deep, Ø2.0 mm centre pin, sleeve spring and three solder lugs.",
   [["Body", "9.0 × 11.0 × 14.4 mm"], ["Centre pin", "Ø2.0 mm"], ["Insertion depth", "9.0 mm"], ["Terminals", "3 (pin, sleeve, switch)"]],
   ["pjds", "pj002", "coax"], "Centre pin and insertion depth from the PJ-002A datasheet; body envelope typical PJ-002A.")),
 (iec_c13, True, E("conn-iec-c13", "IEC 60320 C13 cord connector", "Mains connectors", "IEC 60320-1 C13",
   "Face 24 × 15.5 mm · pins 14 / 4 mm", "iec c13 kettle lead power cord computer monitor cable",
   "10 A appliance connector (C13): keyed face with the earth-side corners chamfered, three socket openings with tin-plated spring contacts, black PVC moulding and Ø7.2 mm mains cable.",
   [["Line–neutral spacing", "14 mm"], ["Earth offset", "4 mm"], ["Face", "24 × 15.5 mm (approx.)"], ["Rating", "10 A 250 V"]],
   ["iec", "c14rs"], "Contact spacing from IEC 60320 (Wikipedia); face sized to fit a 27.4 × 19.8 mm-cut-out C14 inlet; exact face outline approximate.")),
 (iec_c14, True, E("conn-iec-c14", "IEC 60320 C14 panel inlet (snap-in)", "Mains connectors", "IEC 60320-1 C14",
   "Cut-out 27.4 × 19.8 mm · depth 32.5 mm", "iec c14 inlet chassis power socket panel mount",
   "Snap-in C14 appliance inlet: flange, body for a 27.4 × 19.8 mm panel cut-out, recess with three nickel-plated pins (14 mm / 4 mm spacing), snap barbs and 6.3 × 0.8 mm quick-connect tabs; 32.5 mm deep.",
   [["Panel cut-out", "27.4 × 19.8 mm"], ["Depth", "32.5 mm"], ["Pins", "2.0 × 4.0 mm, 14 / 4 mm spacing"], ["Terminals", "6.3 × 0.8 mm tabs"]],
   ["c14rs", "iec", "schurter"], "Cut-out and depth from RS listing; pin spacing from IEC 60320; tab size from Schurter 1061.")),
 (xlr_male, True, E("conn-xlr3-male", "XLR 3-pin male cable connector", "Audio connectors", "IEC 61076-2-103",
   "Ø19 × 82 mm · Ø1.6 mm pins", "xlr 3 pin male plug microphone cable balanced audio",
   "3-pin XLR male cable plug: Ø19 mm satin zinc shell with key slot and latch window, black insert with three silver-plated Ø1.6 mm pins (1 shield, 2 hot, 3 cold), boot and Ø6.5 mm mic cable.",
   [["Shell", "Ø19 mm"], ["Overall", "82 mm"], ["Pins", "3 × Ø1.6 mm"], ["Pin roles", "1 shield · 2 hot · 3 cold"], ["Cable", "Ø6.5 mm"]],
   ["xlr", "xlrth"], "82 × 19 mm envelope from Thomann listing; pin layout approximate.")),
 (xlr_female, True, E("conn-xlr3-female", "XLR 3-pin female cable connector", "Audio connectors", "IEC 61076-2-103",
   "Ø19 × 82 mm · latching", "xlr 3 pin female socket microphone cable balanced audio",
   "3-pin XLR female cable socket: black insert with three silver-plated socket contacts, key rib, spring latch tooth and push button, Ø19 mm satin zinc shell, boot and Ø6.5 mm cable.",
   [["Shell", "Ø19 mm"], ["Overall", "82 mm"], ["Contacts", "3 sockets"], ["Latch", "Push-button release"]],
   ["xlr", "xlrth"], "82 × 19 mm envelope from Thomann listing; insert/key details approximate.")),
]
for n in (2, 3, 4):
    MODELS.append((lambda n=n: jst_xh_housing(n), False, E(f"conn-jst-xh-housing-{n}p", f"JST XH {n}-pin crimp housing (XHP-{n})", "JST XH (2.5 mm)",
        "JST XH (XHP)", f"{2.5*n+2.3:g} × 4.1 × 7.75 mm · 2.5 mm pitch", f"jst xh xhp-{n} housing connector 2.5mm {n} pin battery balance",
        f"{n}-way XH crimp housing in natural nylon 66 with locking ramp, tin-plated crimp terminals and wire stubs. Note: XH pitch is 2.50 mm, not 2.54 mm.",
        [["Pitch", "2.50 mm"], ["Width", f"{2.5*n+2.3:g} mm"], ["Circuits", str(n)], ["Material", "Nylon 66, UL94V-0"]],
        ["jst", "jst2"], "Width C = 2.5n + 2.3 from the XHP table; thickness and height from the drawing callouts (approx.).", "25deg 55deg auto")))
for n in (2, 3, 4):
    MODELS.append((lambda n=n: jst_xh_header(n), False, E(f"conn-jst-xh-header-{n}p", f"JST XH {n}-pin PCB header (B{n}B-XH-A)", "JST XH (2.5 mm)",
        "JST XH (B#B-XH-A)", f"{2.5*n+2.4:g} × 5.75 mm · 0.64 mm posts", f"jst xh header b{n}b-xh-a pcb connector 2.5mm {n} pin",
        f"Top-entry {n}-way XH header: nylon base with rear wall and front locking wall, {n} tin-plated 0.64 mm square posts at 2.50 mm pitch, 3.4 mm below the board.",
        [["Pitch", "2.50 mm"], ["Length B", f"{2.5*n+2.4:g} mm"], ["Depth", "5.75 mm"], ["Post", "0.64 mm square"], ["Tail", "3.4 mm"]],
        ["jst", "jst2"], "B = 2.5n + 2.4, 5.75 mm depth, 0.64 posts and 3.4 mm tail from the JST XH datasheet.", "25deg 55deg auto")))
MODELS.append((dupont_1p, True, E("conn-dupont-1p-female", "Dupont 2.54 mm 1-pin female housing", "Pin-header jumpers",
    "0.1\" (2.54 mm) crimp housing", "2.54 × 2.54 × 14 mm", "dupont jumper wire female housing 2.54mm 0.1 inch breadboard",
    "Single-way 0.1\" crimp housing (black), with tin-plated female terminal, retention lance in the side window and a red wire stub.",
    [["Section", "2.54 × 2.54 mm"], ["Length", "14 mm"], ["Mates", "0.64 mm square header pin"]],
    ["dupont", "pololu"], "Section and length from ProtoSupplies listing.")))

# ================= run =================
def main():
    entries, report = [], {}
    for build, rot, meta in MODELS:
        slug = meta["slug"]
        try:
            G['clear_scene_objects']()
            o, nonman = finalize(build(), slug, rotate=rot)
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=24, azim=-38)
            dims = [round(d * 1000, 2) for d in o.dimensions]
            e = dict(meta); e["tris"] = sum(len(p.vertices) - 2 for p in o.data.polygons)
            e["glb"] = f"models/{slug}.glb"; e["thumb"] = f"thumbs/{slug}.jpg"
            entries.append(e)
            report[slug] = {"tris": e["tris"], "nonmanifold_edges": nonman, "bbox_mm": dims}
        except Exception:
            report[slug] = {"error": traceback.format_exc()}
        print(slug, report[slug], flush=True)
    G['save_catalog'](NAME, entries)
    return report

try:
    rep = main()
    G['mark_done'](NAME, {"ok": True, "report": rep})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
