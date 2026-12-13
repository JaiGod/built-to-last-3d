"""Built to Last — PC hardware family (prefix pchw-, category Computer).
Run: blender -b generators/studio.blend --python generators/pchw.py
Units: built in mm (z up), exported in metres. Every object is a set of closed shells joined into one mesh.
"""
import bpy, os, sys, math, json, bmesh, traceback
from mathutils import Vector, Matrix
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "pchw"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
cos, sin, pi = math.cos, math.sin, math.pi
ONLY = os.environ.get("PCHW_ONLY", "")

# ---------------- materials ----------------
def mat(name, rgb, metal, rough):
    m = bpy.data.materials.get(name)
    return m if m else G['material'](name, rgb, metal, rough)

def ALU():      return mat("PC_CastAluminium", (0.62, 0.63, 0.64), 1.0, 0.48)
def ALU_AN():   return mat("PC_AnodisedAluminium", (0.36, 0.37, 0.39), 1.0, 0.40)
def STEEL():    return mat("PC_StainlessCover", (0.66, 0.66, 0.64), 1.0, 0.24)
def ZINC():     return mat("PC_ZincPlatedScrew", (0.70, 0.70, 0.68), 1.0, 0.30)
def PCB_G():    return mat("PC_SolderMaskGreen", (0.025, 0.16, 0.06), 0.0, 0.32)
def PCB_K():    return mat("PC_SolderMaskBlack", (0.012, 0.012, 0.014), 0.0, 0.55)
def GOLD():     return mat("PC_GoldPlating", (1.0, 0.766, 0.336), 1.0, 0.22)
def EPOXY():    return mat("PC_EpoxyMouldCompound", (0.025, 0.025, 0.028), 0.0, 0.68)
def CERAMIC():  return mat("PC_CeramicCapacitor", (0.52, 0.42, 0.30), 0.0, 0.45)
def SOLDER():   return mat("PC_TinSolder", (0.78, 0.78, 0.77), 1.0, 0.35)
def PBT():      return mat("PC_BlackPBT", (0.030, 0.030, 0.032), 0.0, 0.42)
def FANPL():    return mat("PC_BlackFanPlastic", (0.028, 0.028, 0.030), 0.0, 0.50)
def CARD():     return mat("PC_CardPlasticBlack", (0.018, 0.018, 0.020), 0.0, 0.72)
def SLIDER():   return mat("PC_WhitePOM", (0.80, 0.80, 0.78), 0.0, 0.40)
def POWDER():   return mat("PC_BlackPowderCoat", (0.030, 0.030, 0.032), 0.4, 0.55)
def WIRE():     return mat("PC_BlackWireGrille", (0.05, 0.05, 0.055), 0.8, 0.35)
def RUBBER():   return mat("PC_BlackRubber", (0.02, 0.02, 0.02), 0.0, 0.8)
def SLEEVE():   return mat("PC_BlackBraidSleeve", (0.025, 0.025, 0.028), 0.0, 0.7)
def BRASS():    return mat("PC_NickelPin", (0.70, 0.69, 0.66), 1.0, 0.28)

# ---------------- profiles ----------------
def rrect(w, h, r, n=4):
    r = max(1e-3, min(r, w / 2 - 1e-4, h / 2 - 1e-4))
    pts = []
    for cx, cy, a0 in ((w/2-r, h/2-r, 0), (-w/2+r, h/2-r, 90), (-w/2+r, -h/2+r, 180), (w/2-r, -h/2+r, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n); pts.append((cx + r * cos(a), cy + r * sin(a)))
    return pts

def circle(r, n=48, a0=0.0):
    return [(r * cos(a0 + 2 * pi * i / n), r * sin(a0 + 2 * pi * i / n)) for i in range(n)]

def hexagon(af):
    R = af / 2 / cos(pi / 6)
    return [(R * cos(pi / 6 + i * pi / 3), R * sin(pi / 6 + i * pi / 3)) for i in range(6)]

def chamf_top(w, h, c):
    return [(w/2, h/2-c), (w/2-c, h/2), (-w/2+c, h/2), (-w/2, h/2-c), (-w/2, -h/2), (w/2, -h/2)]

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

def boxz(bm, x0, x1, y0, y1, z0, z1, r=0.05, n=2):
    prism(bm, rrect(x1 - x0, y1 - y0, r, n), z0, z1, (x0 + x1) / 2, (y0 + y1) / 2)

def revolve(bm, rz, n=48, dx=0.0, dy=0.0, cap0=True, cap1=True):
    loft(bm, [ring(circle(r, n), z, dx, dy) for r, z in rz], cap0=cap0, cap1=cap1)

def onaxis(bm, axis, fn):
    """Build with fn() in the z-extrusion frame, then remap so the extrusion runs along `axis`.
    'x': (x,y,z)->(z,y,x)   'y': (x,y,z)->(x,z,y)"""
    bm.verts.ensure_lookup_table(); n0 = len(bm.verts)
    fn()
    bm.verts.ensure_lookup_table()
    for v in bm.verts[n0:]:
        x, y, z = v.co
        if axis == 'y': v.co = (x, z, y)
        elif axis == 'x': v.co = (z, y, x)
    if axis in ('x', 'y'):   # odd permutation flips winding; recalc later in finalize
        pass

def tube(bm, p0, p1, r, n=10):
    """Closed cylinder between two points."""
    p0 = Vector(p0); p1 = Vector(p1); d = p1 - p0; L = d.length
    q = d.normalized().to_track_quat('Z', 'Y'); R = q.to_matrix()
    secs = []
    for z in (0.0, L):
        secs.append([tuple(p0 + R @ Vector((x, y, z))) for x, y in circle(r, n)])
    loft(bm, secs)

def torus(bm, R, r, z, nmaj=96, nmin=6, dx=0.0, dy=0.0):
    secs = []
    for i in range(nmaj):
        a = 2 * pi * i / nmaj
        secs.append([((R + r * cos(b)) * cos(a) + dx, (R + r * cos(b)) * sin(a) + dy, z + r * sin(b))
                     for b in [2 * pi * k / nmin for k in range(nmin)]])
    loft(bm, secs, wrap=True)

def mk(build):
    b = bmesh.new(); build(b); return b

def _obj(bm, name):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me)
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    return o

def cut(bm, cutters):
    """Boolean DIFFERENCE (exact) of a set of closed cutter shells (merged into one object) from a closed part."""
    if not cutters: return bm
    o = _obj(bm, "tmpPart"); bm.free()
    cb = bmesh.new()
    for c in cutters:
        bmesh.ops.recalc_face_normals(c, faces=c.faces)
        me = bpy.data.meshes.new("tmpC"); c.to_mesh(me); c.free(); cb.from_mesh(me); bpy.data.meshes.remove(me)
    oc = _obj(cb, "tmpCut"); cb.free()
    md = o.modifiers.new("b", 'BOOLEAN'); md.operation = 'DIFFERENCE'; md.object = oc
    try: md.solver = 'EXACT'
    except Exception: pass
    try: md.use_self = True
    except Exception: pass
    dg = bpy.context.evaluated_depsgraph_get()
    oe = o.evaluated_get(dg); me = oe.to_mesh()
    nb = bmesh.new(); nb.from_mesh(me); oe.to_mesh_clear()
    for x in (o, oc):
        d = x.data; bpy.data.objects.remove(x, do_unlink=True); bpy.data.meshes.remove(d)
    return nb

class Mdl:
    def __init__(s): s.parts = []
    def add(s, bm, m): s.parts.append((bm, m)); return bm
    def new(s, m):
        b = bmesh.new(); s.parts.append((b, m)); return b

def finalize(M, name):
    out = bmesh.new(); mats = []
    for bm, m in M.parts:
        if m not in mats: mats.append(m)
        mi = mats.index(m)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for f in bm.faces: f.material_index = mi
        me = bpy.data.meshes.new("tmpJoin"); bm.to_mesh(me); bm.free()
        out.from_mesh(me); bpy.data.meshes.remove(me)
    for v in out.verts: v.co = v.co * MM
    nonman = sum(1 for e in out.edges if len(e.link_faces) != 2)
    me = bpy.data.meshes.new(name); out.to_mesh(me); out.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    for m in mats: me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o, nonman

def hole_z(x, y, d, z0, z1, n=20):
    return mk(lambda b: revolve(b, [(d / 2, z0), (d / 2, z1)], n, x, y))

def hole_x(y, z, d, x0, x1, n=20):
    return mk(lambda b: onaxis(b, 'x', lambda: revolve(b, [(d / 2, x0), (d / 2, x1)], n, z, y)))

def hole_y(x, z, d, y0, y1, n=20):
    return mk(lambda b: onaxis(b, 'y', lambda: revolve(b, [(d / 2, y0), (d / 2, y1)], n, x, z)))

def screw_head_z(M, x, y, z, d, h, up=True, m=None):
    """Pan/low head screw (Torx-style recess suggested by a shallow cross-free dimple ring)."""
    s = 1 if up else -1
    revolve(M.new(m or ZINC()), [(d / 2, z), (d / 2, z + s * h * 0.6), (d / 2 * 0.8, z + s * h)], 20, x, y)

# ================= SATA connector block (drive side) =================
SATA_P = 1.27
def sata_block(M, x0, y_face, z0, ncont, w, h=5.6, depth=6.5):
    """Drive-side SATA segment: shroud open toward +y with a contact tongue (contacts at 1.27 mm pitch)."""
    sh = mk(lambda b: boxz(b, x0, x0 + w, y_face - depth, y_face, z0, z0 + h, 0.3))
    sh = cut(sh, [mk(lambda b: boxz(b, x0 + 0.8, x0 + w - 0.8, y_face - depth + 1.2, y_face + 1, z0 + 0.8, z0 + h - 0.8, 0.2))])
    M.add(sh, PBT())
    tz0 = z0 + h / 2 - 0.25; tz1 = tz0 + 1.1
    boxz(M.new(PBT()), x0 + 1.4, x0 + w - 1.4, y_face - depth + 1.0, y_face - 0.4, tz0, tz1, 0.1)
    span = (ncont - 1) * SATA_P; xc = x0 + w / 2
    for i in range(ncont):
        x = xc - span / 2 + i * SATA_P
        boxz(M.new(GOLD()), x - 0.3, x + 0.3, y_face - 4.6, y_face - 0.6, tz1, tz1 + 0.06, 0.02)

# ================= 3.5" HDD (SFF-8301) =================
def hdd35():
    M = Mdl()
    W, L, H = 101.6, 147.0, 26.1
    hc = 25.4                    # top of cast base; 0.7 mm steel cover on top
    base = mk(lambda b: boxz(b, -W/2, W/2, 0, L, 0, hc, 1.2, 3))
    cuts = []
    cuts.append(mk(lambda b: boxz(b, -44.0, 44.0, 20.0, 141.0, -1, 2.2, 2.0, 3)))      # PCB pocket
    cuts.append(mk(lambda b: boxz(b, -24.0, 26.0, 135.0, L + 1, -1, 8.2, 0.6, 2)))     # rear connector notch
    for y in (41.28, 41.28 + 44.45, 41.28 + 76.20):                                    # bottom 6-32 holes
        for x in (-(W/2 - 3.18), W/2 - 3.18):
            cuts.append(hole_z(x, y, 2.85, -1, 5.0))
    for y in (28.5, 28.5 + 60.0, 28.5 + 101.6):                                        # side 6-32 holes
        cuts.append(hole_x(y, 6.35, 2.85, -W/2 - 1, -W/2 + 4.5))
        cuts.append(hole_x(y, 6.35, 2.85, W/2 - 4.5, W/2 + 1))
    M.add(cut(base, cuts), ALU())
    # stainless top cover with raised spindle boss and screws
    cov = mk(lambda b: boxz(b, -W/2 + 1.0, W/2 - 1.0, 1.0, L - 1.0, hc, H, 1.0, 3))
    M.add(cov, STEEL())
    screw_head_z(M, 0, 52, H, 4.6, 0.5)            # spindle clamp screw
    screw_head_z(M, 30.0, 118.0, H, 4.6, 0.5)      # actuator pivot screw
    for x, y in ((-46, 6), (46, 6), (-46, 141), (46, 141), (-46, 74), (46, 74)):
        screw_head_z(M, x, y, H, 3.6, 0.4)
    revolve(M.new(PBT()), [(1.0, H), (1.0, H + 0.02)], 16, -30, 128)                                # breather hole seal
    # bottom PCB (components inward) with test pads
    boxz(M.new(PCB_G()), -43.6, 43.6, 20.4, 140.6, 0.6, 2.2, 1.6, 3)
    for i in range(12):
        x = -30 + (i % 6) * 9.0; y = 60 + (i // 6) * 7.0
        revolve(M.new(GOLD()), [(0.6, 0.6), (0.6, 0.56)], 12, x, y)
    # SATA data (7) + power (15), faces at the rear end
    sata_block(M, -23.0, L, 1.8, 7, 11.7)
    sata_block(M, -23.0 + 11.7 + 2.4, L, 1.8, 15, 24.4)
    return M

# ================= 2.5" drives (SFF-8201) =================
def drive25(height, hdd):
    M = Mdl()
    W, L, H = 69.85, 100.45, height
    split = 4.5 if not hdd else H - 0.6
    base = mk(lambda b: boxz(b, -W/2, W/2, 0, L, 0, split, 1.0, 3))
    cuts = [mk(lambda b: boxz(b, -24.0, 20.0, L - 6.0, L + 1, -1, 5.0, 0.5, 2))]       # connector recess
    if hdd:
        cuts.append(mk(lambda b: boxz(b, -28.5, 28.5, 22.0, L - 5.0, -1, 1.7, 1.5, 3)))  # PCB pocket
    for y in (14.0, 90.6):
        cuts.append(hole_x(y, 3.0, 2.5, -W/2 - 1, -W/2 + (2.5 if hdd else 2.0)))
        cuts.append(hole_x(y, 3.0, 2.5, W/2 - (2.5 if hdd else 2.0), W/2 + 1))
        for x in (-(W/2 - 4.07), W/2 - 4.07):
            cuts.append(hole_z(x, y, 2.5, -1, 2.0 if not hdd else 3.0))
    M.add(cut(base, cuts), ALU() if hdd else ALU_AN())
    if hdd:
        boxz(M.new(STEEL()), -W/2 + 0.8, W/2 - 0.8, 0.8, L - 0.8, split, H, 0.8, 3)
        screw_head_z(M, -2.0, 38.0, H, 3.4, 0.3)
        screw_head_z(M, 18.0, 78.0, H, 3.4, 0.3)
        for x, y in ((-31.5, 4), (31.5, 4), (-31.5, 96.5), (31.5, 96.5)):
            screw_head_z(M, x, y, H, 2.8, 0.3)
        boxz(M.new(PCB_G()), -28.1, 28.1, 22.4, L - 5.4, 0.6, 1.7, 1.2, 3)
        for i in range(10):
            revolve(M.new(GOLD()), [(0.5, 0.6), (0.5, 0.56)], 12, -20 + (i % 5) * 7.0, 50 + (i // 5) * 6.0)
    else:
        top = mk(lambda b: boxz(b, -W/2, W/2, 0, L, split, H, 1.0, 3))
        top = cut(top, [mk(lambda b: boxz(b, -W/2 + 3.0, W/2 - 3.0, 3.0, L - 3.0, H - 0.15, H + 1, 1.0, 3))])  # label recess
        M.add(top, PBT())
    sata_block(M, -23.0, L, 0.6, 7, 11.7, 4.0, 5.6)
    sata_block(M, -23.0 + 11.7 + 2.4, L, 0.6, 15, 24.4, 4.0, 5.6)
    return M

def ssd25(): return drive25(7.0, False)
def hdd25(): return drive25(9.5, True)

# ================= M.2 modules =================
def m2_pin_y(n): return 6.125 + (n - 62.5) * 0.25      # M key (pins 59-66) centred 6.125 mm off the card centreline

def m2_outline(L, keys):
    """Card outline in XY (x from the edge connector at 0 to the far end at L)."""
    pts = [(0.0, -11.0), (L, -11.0), (L, -1.75)]
    for i in range(1, 16):
        a = -pi / 2 - pi * i / 16                         # half-moon (D3.5) cut into the far end
        pts.append((L + 1.75 * cos(a), 1.75 * sin(a)))
    pts += [(L, 1.75), (L, 11.0), (0.0, 11.0)]
    for yc in sorted(keys, reverse=True):                 # key notches, walking down the connector edge
        w, d = 1.2, 4.0
        pts += [(0.0, yc + w / 2), (d - w / 2, yc + w / 2)]
        for i in range(1, 8):
            a = pi / 2 - pi * i / 8
            pts.append((d - w / 2 + (w / 2) * cos(a), yc + (w / 2) * sin(a)))
        pts += [(d - w / 2, yc - w / 2), (0.0, yc - w / 2)]
    return pts

def chip(M, x0, x1, y0, y1, z0, h, m=None):
    boxz(M.new(m or EPOXY()), x0, x1, y0, y1, z0, z0 + h, 0.25, 2)

def passive(M, x, y, z0, l=1.0, w=0.5, h=0.5):
    """0402-size chip capacitor along x: ceramic body with tinned end caps."""
    boxz(M.new(CERAMIC()), x - l / 2 + 0.2, x + l / 2 - 0.2, y - w / 2, y + w / 2, z0, z0 + h, 0.03, 1)
    for s_ in (-1, 1):
        xa, xb = (x + l / 2 - 0.2, x + l / 2) if s_ > 0 else (x - l / 2, x - l / 2 + 0.2)
        boxz(M.new(SOLDER()), xa, xb, y - w / 2, y + w / 2, z0, z0 + h, 0.03, 1)

M2_LAYOUT = {   # (x0, x1, y0, y1, height) packages; t = 0.8 PCB top
    30:  [("ctrl", 5.2, 13.2, -4.0, 4.0, 1.1), ("nand", 14.6, 26.6, -8.0, 7.0, 1.3)],
    42:  [("ctrl", 5.2, 14.2, -4.5, 4.5, 1.1), ("nand", 16.0, 34.0, -6.0, 6.0, 1.3)],
    60:  [("ctrl", 5.4, 15.4, -5.0, 5.0, 1.1), ("dram", 17.0, 24.5, -6.5, 6.5, 1.0), ("nand", 27.0, 45.0, -6.0, 6.0, 1.3)],
    80:  [("ctrl", 5.6, 17.6, -6.0, 6.0, 1.1), ("dram", 19.5, 27.0, -6.5, 6.5, 1.0), ("nand", 31.0, 49.0, -6.0, 6.0, 1.3),
          ("nand", 53.0, 71.0, -6.0, 6.0, 1.3)],
    110: [("ctrl", 5.6, 17.6, -6.0, 6.0, 1.1), ("dram", 19.5, 27.0, -6.5, 6.5, 1.0), ("nand", 30.0, 48.0, -6.0, 6.0, 1.3),
          ("nand", 50.0, 68.0, -6.0, 6.0, 1.3), ("nand", 70.0, 88.0, -6.0, 6.0, 1.3)],
}

def m2(L, keys=("M",)):
    M = Mdl()
    T = 0.8
    ky = [{"M": 6.125, "B": -5.625}[k] for k in keys]
    removed = set()
    if "M" in keys: removed |= set(range(59, 67))
    if "B" in keys: removed |= set(range(12, 20))
    prism(M.new(PCB_K()), m2_outline(L, ky), 0.0, T)
    # plated ground pad around the half-moon (D5.5 outer), top and bottom
    for z0, z1 in ((T, T + 0.035), (-0.035, 0.0)):
        pts = [(L - 2.75 * cos(a), 2.75 * sin(a)) for a in [-pi / 2 + pi * i / 24 for i in range(25)]]
        pts += [(L - 1.75 * cos(a), 1.75 * sin(a)) for a in [pi / 2 - pi * i / 24 for i in range(25)]]
        prism(M.new(GOLD()), pts, z0, z1)
    # edge fingers: 0.35 mm wide, odd pins on top, even pins underneath (0.5 mm pitch per side)
    for n in range(1, 76):
        if n in removed: continue
        y = m2_pin_y(n)
        top = (n % 2 == 1)
        x1 = 2.5 if top else 3.0
        z0, z1 = (T, T + 0.03) if top else (-0.03, 0.0)
        boxz(M.new(GOLD()), 0.55, x1, y - 0.175, y + 0.175, z0, z1, 0.02, 1)
    # packages (single-sided, within the S3 1.5 mm top limit)
    for kind, x0, x1, y0, y1, h in M2_LAYOUT[L]:
        chip(M, x0, x1, y0, y1, T, h)
    if L == 110:   # power-loss-protection polymer capacitors (enterprise 22110 boards)
        for x0 in (91.0, 99.0):
            for yc in (-5.0, 5.0):
                boxz(M.new(EPOXY()), x0, x0 + 7.3, yc - 2.15, yc + 2.15, T, T + 1.4, 0.4, 2)
                boxz(M.new(SOLDER()), x0 - 0.2, x0 + 0.6, yc - 1.2, yc + 1.2, T, T + 0.5, 0.05)
    # PMIC + decoupling passives near the connector
    chip(M, 4.6, 7.6 if L == 30 else 4.6 + 3.0, 6.0, 9.0, T, 0.8)
    xs = [4.8 + 1.4 * i for i in range(6 if L > 30 else 5)]
    for i, x in enumerate(xs):
        passive(M, x, -8.6 if i % 2 == 0 else -9.6, T)
    c = M2_LAYOUT[L][0]
    for i in range(4):
        passive(M, c[1] + 1.0 + 1.6 * i, c[3] - 1.0, T)
    return M

# ================= SD / microSD =================
def sd_card():
    M = Mdl()
    W, L, T = 24.0, 32.0, 2.1
    c = 4.0                                     # 45 deg corner chamfer at the insertion end
    out = [(-W/2, 0.3), (-W/2 + 0.3, 0), (W/2 - 0.3, 0), (W/2, 0.3), (W/2, L - c), (W/2 - c, L),
           (-W/2 + 0.3, L), (-W/2, L - 0.3)]
    body = mk(lambda b: prism(b, out, 0.0, T))
    cuts = [mk(lambda b: boxz(b, -W/2 + 1.5, W/2 - 1.5, 1.2, L - 9.5, T - 0.1, T + 1, 0.6, 2))]  # label recess
    cuts.append(mk(lambda b: boxz(b, -W/2 - 1, -W/2 + 1.0, 16.0, 26.0, 0.35, T - 0.35, 0.1, 1)))   # write-protect channel
    pins = []                                   # contact windows on the underside, 2.5 mm pitch (pin 9 under the chamfer)
    for i in range(9):
        x = -9.6 + 2.45 * i
        ytop = L - 1.0 - (2.6 if i == 8 else 0.0)
        pins.append((x, ytop))
        cuts.append(mk(lambda b, x=x, ytop=ytop: boxz(b, x - 1.0, x + 1.0, ytop - 5.6, ytop, -1, 0.35, 0.15, 2)))
    M.add(cut(body, cuts), CARD())
    for x, ytop in pins:
        boxz(M.new(GOLD()), x - 0.85, x + 0.85, ytop - 5.3, ytop - 0.3, 0.32, 0.35, 0.05, 1)
    # write-protect slider (unlocked position, toward the contacts)
    boxz(M.new(SLIDER()), -W/2 - 0.05, -W/2 + 0.95, 22.0, 25.6, 0.45, T - 0.45, 0.15, 2)
    return M

def microsd_card():
    M = Mdl()
    W, L, T = 11.0, 15.0, 1.0
    out = [(-W/2, 0.4), (-W/2 + 0.4, 0), (W/2 - 0.4, 0), (W/2, 0.4),           # grip end (y=0)
           (W/2, 6.4), (W/2 - 0.9, 6.9), (W/2 - 0.9, 7.9), (W/2 - 0.5, 8.6),    # side notch / step
           (W/2 - 0.5, L - 0.3), (W/2 - 0.8, L), (-W/2 + 0.3, L), (-W/2, L - 0.3)]
    body = mk(lambda b: prism(b, out, 0.0, T))
    cuts = [mk(lambda b: boxz(b, -W/2 + 0.8, W/2 - 1.6, 2.2, L - 1.2, T - 0.06, T + 1, 0.3, 2))]   # label recess
    cuts.append(mk(lambda b: boxz(b, -W/2 + 1.0, W/2 - 1.0, 0.25, 1.4, T - 0.12, T + 1, 0.3, 2)))  # grip ridge recess
    M.add(cut(body, cuts), CARD())
    for i in range(8):                          # 8 contacts on the underside, 1.1 mm pitch
        x = -3.85 + 1.1 * i
        y1 = L - 0.8; y0 = y1 - (3.3 if i in (3, 4) else 3.0)
        boxz(M.new(GOLD()), x - 0.4, x + 0.4, y0, y1, -0.02, 0.0, 0.05, 1)
    return M

# ================= DIMM (288-pin) =================
def dimm(gen):
    """PCB in the XZ plane (x along 133.35 mm, z up from the contact edge), thickness along y."""
    M = Mdl()
    Lm, Hm, T = 133.35, 31.25, 1.27
    p1, pN = 5.95, 126.65                       # first / last contact centres from the pin-1 end
    key = p1 + (64.6 if gen == 4 else 62.9)     # key notch centre
    xc = Lm / 2
    def zb(x):                                   # DDR4: curved contact edge (centre contacts ~0.5 mm longer)
        if gen != 4: return 0.0
        u = min(1.0, abs(x - xc) / 62.0)
        return 0.5 * u * u
    ch = 1.25; kw = 1.0; kd = 4.0; lr = 1.5; lz = 16.1
    pts = []
    # bottom edge, left to right (z = zb), with chamfers and key notch
    pts.append((0.0, ch + zb(0)))
    pts.append((ch, zb(ch)))
    xs = [ch + i * (key - kw / 2 - ch) / 24 for i in range(1, 25)]
    pts += [(x, zb(x)) for x in xs]
    pts += [(key - kw / 2, kd - kw / 2)]
    for i in range(1, 8):
        a = pi - pi * i / 8
        pts.append((key + (kw / 2) * cos(a), kd - kw / 2 + (kw / 2) * sin(a)))
    pts += [(key + kw / 2, kd - kw / 2), (key + kw / 2, zb(key + kw / 2))]
    xs = [key + kw / 2 + i * (Lm - ch - key - kw / 2) / 24 for i in range(1, 24)]
    pts += [(x, zb(x)) for x in xs]
    pts.append((Lm - ch, zb(Lm - ch)))
    pts.append((Lm, ch + zb(Lm)))
    # right end with latch notch (semicircle R1.5)
    pts.append((Lm, lz - lr))
    for i in range(1, 12):
        a = -pi / 2 - pi * i / 12
        pts.append((Lm + lr * cos(a), lz + lr * sin(a)))
    pts += [(Lm, lz + lr), (Lm, Hm - 0.5), (Lm - 0.5, Hm), (0.5, Hm), (0.0, Hm - 0.5), (0.0, lz + lr)]
    for i in range(1, 12):
        a = pi / 2 - pi * i / 12
        pts.append((lr * cos(a), lz + lr * sin(a)))
    pts.append((0.0, lz - lr))
    # remove the duplicate-in-notch arc direction issue: arc of key notch built explicitly above
    pcb = M.new(PCB_G())
    onaxis(pcb, 'y', lambda: prism(pcb, pts, -T / 2, T / 2))
    # contacts: 0.6 mm wide, 0.85 mm pitch, both faces (pads skip the key slot)
    n = int(round((pN - p1) / 0.85))
    for i in range(n + 1):
        x = p1 + i * 0.85
        if abs(x - key) < 0.6: continue
        z0 = zb(x) + 0.6; z1 = zb(x) + 4.3
        for s in (-1, 1):
            y0, y1 = (T / 2, T / 2 + 0.03) if s > 0 else (-T / 2 - 0.03, -T / 2)
            b = M.new(GOLD())
            onaxis(b, 'y', lambda b=b, x=x, y0=y0, y1=y1, z0=z0, z1=z1: boxz(b, x - 0.3, x + 0.3, z0, z1, y0, y1, 0.02, 1))
    # DRAM packages on the front face (x8, 8 per rank) — 7.5 x 11 mm FBGA, 1.2 mm tall
    yf = -T / 2
    cxs = [14.5, 28.5, 42.5, 56.5, 77.0, 91.0, 105.0, 119.0] if gen == 4 else [12.5, 26.0, 39.5, 53.0, 82.5, 96.0, 109.5, 123.0]
    for cx in cxs:
        b = M.new(EPOXY())
        onaxis(b, 'y', lambda b=b, cx=cx: boxz(b, cx - 3.75, cx + 3.75, 12.0, 23.0, yf - 1.2, yf, 0.3, 2))
    small = []
    if gen == 4:
        small.append((97.0, 7.5, 2.0, 3.0, 0.9))                   # SPD EEPROM
    else:
        small.append((xc, 15.5, 5.0, 5.0, 0.9))                   # PMIC (above the key notch)
        small.append((xc - 7.0, 9.0, 2.0, 2.0, 0.6))              # SPD hub
        for i in range(4):                                         # PMIC inductors
            small.append((xc + 5.0 + (i % 2) * 3.6, 21.0 + (i // 2) * 3.6, 3.0, 3.0, 1.2))
    for cx, cz, w, h, t in small:
        b = M.new(EPOXY())
        onaxis(b, 'y', lambda b=b, cx=cx, cz=cz, w=w, h=h, t=t: boxz(b, cx - w / 2, cx + w / 2, cz - h / 2, cz + h / 2, yf - t, yf, 0.15, 2))
    for i in range(16):                                            # decoupling capacitors row
        cx = 10.0 + i * 7.6
        if abs(cx - xc) < 6: continue
        b = M.new(CERAMIC())
        onaxis(b, 'y', lambda b=b, cx=cx: boxz(b, cx - 0.5, cx + 0.5, 8.4, 8.9, yf - 0.5, yf, 0.05, 1))
    return M

# ================= case fans =================
def fan_rotor(M, r_hub, r_tip, z0, z1, zb0, zb1, nb=7, m=None, sweep=0.28):
    m = m or FANPL()
    revolve(M.new(m), [(r_hub - 0.8, z0), (r_hub, z0 + 0.8), (r_hub, z1)], 64)
    hgt = zb1 - zb0; zc = (zb0 + zb1) / 2; Tb = 1.3; npts = 9; ns = 12
    for k in range(nb):
        th0 = 2 * pi * k / nb
        secs = []
        for i in range(ns):
            t = i / (ns - 1)
            r = (r_hub - 0.8) + t * (r_tip - r_hub + 0.8)
            dth = (2 * pi / nb) * (0.44 - 0.06 * t)
            thc = th0 + sweep * t
            chord = Vector((r * 2 * dth, hgt)); dvec = chord.normalized(); nrm = Vector((-dvec.y, dvec.x))
            upper, lower = [], []
            for j in range(npts):
                u = -1 + 2 * j / (npts - 1)
                s = u * dth * r; z = zc + u * hgt / 2 - 0.10 * hgt * (1 - u * u)
                tt = Tb * (0.35 + 0.65 * math.sqrt(max(0.0, 1 - u * u))) / 2
                for sgn, lst in ((1, upper), (-1, lower)):
                    ss = s + sgn * nrm.x * tt; zz = z + sgn * nrm.y * tt
                    a = thc + ss / r
                    lst.append((r * cos(a), r * sin(a), zz))
            secs.append(upper + list(reversed(lower)))
        loft(M.new(m), secs)

FANS = {  # size: (hole spacing, bore dia, hub dia)
    80: (71.5, 76.5, 31.0), 92: (82.5, 88.0, 35.0), 120: (105.0, 115.5, 40.0), 140: (124.5, 135.5, 45.0),
}

def case_fan(S):
    M = Mdl()
    hs, bore, hub = FANS[S]
    D = 25.0; ft = 3.5; rb = bore / 2
    for z0, z1 in ((0.0, ft), (D - ft, D)):
        fl = mk(lambda b, z0=z0, z1=z1: prism(b, rrect(S, S, 4.0 if S <= 92 else 5.0, 4), z0, z1))
        cuts = [mk(lambda b, z0=z0, z1=z1: revolve(b, [(rb, z0 - 1), (rb, z1 + 1)], 128))]
        for sx in (-1, 1):
            for sy in (-1, 1):
                cuts.append(hole_z(sx * hs / 2, sy * hs / 2, 4.3, z0 - 1, z1 + 1, 20))
        M.add(cut(fl, cuts), FANPL())
    # venturi shroud and hole bosses between the flanges
    sh = M.new(FANPL())
    loft(sh, [ring(circle(rb + 1.6, 128), ft - 0.01), ring(circle(rb + 1.6, 128), D - ft + 0.01),
              ring(circle(rb, 128), D - ft + 0.01), ring(circle(rb, 128), ft - 0.01)], wrap=True)
    for sx in (-1, 1):
        for sy in (-1, 1):
            b = M.new(FANPL())
            cx, cy = sx * hs / 2, sy * hs / 2
            loft(b, [ring(circle(3.6, 20), ft - 0.01, cx, cy), ring(circle(3.6, 20), D - ft + 0.01, cx, cy),
                     ring(circle(2.15, 20), D - ft + 0.01, cx, cy), ring(circle(2.15, 20), ft - 0.01, cx, cy)], wrap=True)
    # motor mount (outlet side) with 4 struts to the frame
    r_m = hub / 2 + 1.0
    revolve(M.new(FANPL()), [(r_m, D - ft + 0.5), (r_m, D)], 64)
    for k in range(4):
        a = pi / 4 + k * pi / 2
        b = M.new(FANPL())
        r0, r1 = r_m - 1.0, rb + 1.0
        p = [(r0 * cos(a) - 1.3 * sin(a), r0 * sin(a) + 1.3 * cos(a)), (r0 * cos(a) + 1.3 * sin(a), r0 * sin(a) - 1.3 * cos(a)),
             (r1 * cos(a) + 1.3 * sin(a), r1 * sin(a) - 1.3 * cos(a)), (r1 * cos(a) - 1.3 * sin(a), r1 * sin(a) + 1.3 * cos(a))]
        prism(b, list(reversed(p)), D - ft + 0.3, D - 0.2)
    # rotor: hub cup + 7 blades
    fan_rotor(M, hub / 2, rb - 1.2, 1.2, D - ft - 0.2, 4.5, D - ft - 2.5)
    return M

# ================= ATX PSU =================
def atx_psu():
    M = Mdl()
    W, Dp, H = 150.0, 140.0, 86.0           # x width, y depth (rear face at y=0), z height
    body = mk(lambda b: boxz(b, -W/2, W/2, 0, Dp, 0, H, 1.5, 3))
    cuts = []
    # 120 mm fan opening in the top face
    fx, fy = 0.0, 70.0
    cuts.append(hole_z(fx, fy, 118.0, H - 24.0, H + 1, 128))
    # rear honeycomb vent
    af, pitch = 5.0, 6.2
    for row in range(12):
        for col in range(13):
            x = -W/2 + 10.0 + col * pitch + (pitch / 2 if row % 2 else 0)
            z = 11.0 + row * pitch * 0.866
            if x > 10.0: continue
            cuts.append(mk(lambda b, x=x, z=z: onaxis(b, 'y', lambda: prism(b, hexagon(af), -1.0, 6.0, x, z))))
    # C14 inlet cut-out (27.4 x 19.8) and rocker-switch cut-out, rear mounting holes (6-32)
    cx, cz = 38.0, 58.0
    cuts.append(mk(lambda b: onaxis(b, 'y', lambda: prism(b, rrect(27.4, 19.8, 1.0, 3), -1.0, 18.0, cx, cz))))
    sx, sz = 40.0, 22.0
    cuts.append(mk(lambda b: onaxis(b, 'y', lambda: prism(b, rrect(13.0, 19.0, 0.6, 2), -1.0, 14.0, sx, sz))))
    for x, z in ((-W/2 + 6.0, 6.0), (-W/2 + 6.0, H - 6.0), (W/2 - 6.0, H - 6.0), (W/2 - 30.0, 6.0)):
        cuts.append(hole_y(x, z, 2.85, -1.0, 6.0))
    # front cable exit
    cuts.append(hole_y(-30.0, 20.0, 22.0, Dp - 6.0, Dp + 1, 40))
    M.add(cut(body, cuts), POWDER())
    # C14 inlet: flange, recess with three pins (14 mm L-N, 4 mm earth offset)
    rp = chamf_top(24.5, 16.0, 4.75)
    def c14face(b):
        prism(b, rrect(31.0, 23.0, 1.5, 4), -2.6, 0.0, cx, cz)
    fl = mk(lambda b: onaxis(b, 'y', lambda: c14face(b)))
    fl = cut(fl, [mk(lambda b: onaxis(b, 'y', lambda: prism(b, rp, -4.0, 1.0, cx, cz)))])
    M.add(fl, PBT())
    bd = mk(lambda b: onaxis(b, 'y', lambda: prism(b, rrect(27.2, 19.6, 0.8, 4), 0.0, 17.0, cx, cz)))
    bd = cut(bd, [mk(lambda b: onaxis(b, 'y', lambda: prism(b, rp, -1.0, 11.0, cx, cz)))])
    M.add(bd, PBT())
    for px, pz in ((-7.0, -1.0), (7.0, -1.0), (0.0, 3.0)):
        b = M.new(BRASS())
        onaxis(b, 'y', lambda b=b, px=px, pz=pz: boxz(b, cx + px - 1.0, cx + px + 1.0, cz + pz - 2.0, cz + pz + 2.0, 1.0, 11.5, 0.25, 2))
    # rocker switch: bezel + tilted rocker
    bz = mk(lambda b: onaxis(b, 'y', lambda: prism(b, rrect(15.0, 21.0, 0.8, 2), -2.0, 0.0, sx, sz)))
    bz = cut(bz, [mk(lambda b: onaxis(b, 'y', lambda: prism(b, rrect(11.6, 17.6, 0.4, 2), -3.0, 1.0, sx, sz)))])
    M.add(bz, PBT())
    rk = M.new(PBT())
    loft(rk, [[(sx - 5.6, y, sz + zz) for (y, zz) in [(-0.4, 8.6), (-1.6, 0.0), (-0.4, -8.6)]] + [(sx - 5.6, 3.0, -8.6 + sz), (sx - 5.6, 3.0, 8.6 + sz)],
              [(sx + 5.6, y, sz + zz) for (y, zz) in [(-0.4, 8.6), (-1.6, 0.0), (-0.4, -8.6)]] + [(sx + 5.6, 3.0, -8.6 + sz), (sx + 5.6, 3.0, 8.6 + sz)]])
    boxz(M.new(PBT()), sx - 5.8, sx + 5.8, 0.0, 12.0, sz - 8.8, sz + 8.8, 0.3, 2)    # switch body behind panel
    # fan: rotor inside the opening + wire grille flush with the top face
    rot = Mdl(); fan_rotor(rot, 20.0, 57.0, H - 22.0, H - 4.0, H - 19.0, H - 6.5)
    for bm_, m_ in rot.parts:
        bm_.verts.ensure_lookup_table()
        for v in bm_.verts: v.co.x += fx; v.co.y += fy
        M.add(bm_, m_)
    revolve(M.new(FANPL()), [(24.0, H - 24.0), (24.0, H - 22.5)], 64, fx, fy)    # motor frame disc
    for k in range(4):
        a = pi / 4 + k * pi / 2
        tube(M.new(FANPL()), (fx + 22.0 * cos(a), fy + 22.0 * sin(a), H - 23.2), (fx + 59.5 * cos(a), fy + 59.5 * sin(a), H - 23.2), 1.2, 8)
    wr = 0.8
    for R in (8.0, 14.0, 20.0, 26.0, 32.0, 38.0, 44.0, 50.0, 56.0):
        torus(M.new(WIRE()), R, wr, H - wr, 96 if R > 20 else 48, 6, fx, fy)
    torus(M.new(WIRE()), 59.6, 1.0, H - 0.5, 128, 6, fx, fy)
    for k in range(4):
        a = k * pi / 2
        tube(M.new(WIRE()), (fx + 7.0 * cos(a), fy + 7.0 * sin(a), H - wr * 2.6), (fx + 59.6 * cos(a), fy + 59.6 * sin(a), H - wr * 2.6), wr, 6)
    revolve(M.new(WIRE()), [(5.0, H - 2.2), (5.0, H - 0.8)], 24, fx, fy)
    for x, y in ((fx - 52.5, fy - 52.5), (fx + 52.5, fy - 52.5), (fx - 52.5, fy + 52.5), (fx + 52.5, fy + 52.5)):
        screw_head_z(M, x, y, H, 5.6, 1.4)
    # side-panel screws (6-32 pan heads)
    for y in (8.0, Dp - 8.0):
        for z in (8.0, H - 8.0):
            for s in (-1, 1):
                b = M.new(ZINC())
                onaxis(b, 'x', lambda b=b, y=y, z=z, s=s: revolve(b, [(2.9, s * W / 2), (2.9, s * (W / 2 + 0.9)), (2.2, s * (W / 2 + 1.5))], 20, z, y))
    # front grommet + braided cable bundle stub
    b = M.new(RUBBER())
    onaxis(b, 'y', lambda: loft(b, [ring(circle(r, 40), y, -30.0, 20.0) for r, y in
                                    ((12.5, Dp - 1.5), (12.5, Dp + 2.5), (8.0, Dp + 2.5), (8.0, Dp - 1.5))], wrap=True))
    b = M.new(SLEEVE())
    onaxis(b, 'y', lambda: revolve(b, [(7.8, Dp - 2.0), (7.8, Dp + 40.0)], 32, -30.0, 20.0))
    return M

# ================= catalog =================
S = {
 "sff8301": {"label": "SNIA SFF-8301 rev 1.6 — 3.5\" form factor (Table 4-1: 147 × 101.6 × 26.1, 95.25/44.45/41.28/76.20, 28.50, 6.35)",
             "url": "https://git.applefritter.com/Macintosh-HW/Reference_Design_Library/raw/branch/main/3.5%20Hard%20Drive%2050-pin%20SCSI%20PCB/docs/references/SFF-8301-Specification-for-Form-Factor-of-3.5-Disk-Drives-v1.6-March-16-2010.pdf"},
 "hgst": {"label": "HGST 3.5\" drive spec — hole locations (28.5 / 60.0 / 41.6 side holes, 6-32 UNC)", "url": "https://Manualslib.com/manual/574143/Hitachi-Hds723020bla642.html?page=36"},
 "wd6_32": {"label": "Western Digital 3.5\" mounting note (6-32 UNC-2B, SFF-8300 A6/A7/A13)", "url": "https://support.wdc.com/images/kb/2579-771970-A03.pdf"},
 "sff8201": {"label": "SNIA SFF-8201 rev 3.4 — 2.5\" form factor (69.85 × 100.45, heights 7.0/9.5, M3, 4.07, 61.72, 14.00, 90.60, 3.00)",
             "url": "https://members.snia.org/document/dl/25851"},
 "sata": {"label": "Wikipedia — SATA (7-pin data, 15-pin power, 1.27 mm pitch)", "url": "https://en.wikipedia.org/wiki/SATA"},
 "m2spec": {"label": "PCI-SIG M.2 spec excerpt — 22 mm width, 0.8 mm PCB, D3.5 mounting notch, D5.5 plated pad, 0.5 mm pitch, key offsets 6.125 / 5.625",
            "url": "https://myriad.splitkb.com/assets/pdf/m2_spec.pdf"},
 "m2wiki": {"label": "Wikipedia — M.2 (lengths, S1–S3 component heights, key pin ranges, 75 positions)", "url": "https://en.wikipedia.org/wiki/M.2"},
 "sdwiki": {"label": "Wikipedia — SD card sizes (32 × 24 × 2.1, microSD 15 × 11 × 1.0, write-protect slider)", "url": "https://www.wikiwand.com/en/SDHC"},
 "sdking": {"label": "Kingston industrial SD datasheet (L 32, W 24, T 2.1 mm)", "url": "https://www.mouser.com/catalog/specsheets/Kingston_4900298A_SDIT_8_to_64GB_2.pdf"},
 "ddr4": {"label": "Micron DDR4 UDIMM datasheet — module dimensions (133.35 × 31.25, 0.85 pitch, 5.95, 64.6/56.1, 126.65, 1.25 × 45°)",
          "url": "https://pdf.elecfans.com/MICRON/MTA18ASF1G72AZ-2G1A1.html"},
 "ddr4b": {"label": "Micron DDR4 UDIMM core datasheet — Figure 1 module dimensions", "url": "https://static6.arrow.com/aropdfconversion/4c2702c2d7d96589e789bdab969c93fc5002046d/ddr4_udimm_core.pdf"},
 "ddr5": {"label": "Micron DDR5 DIMM core datasheet — module dimensions (133.35 × 31.25, 1.27 PCB, 62.9/57.8, PMIC above notch)",
          "url": "https://www.mouser.com/datasheet/2/671/ddr5_rdimm_core-3310292.pdf"},
 "dimmwiki": {"label": "Wikipedia — DIMM (288 pins, 133.35 mm, 31.25 mm height for DDR4/DDR5)", "url": "https://en.wikipedia.org/wiki/DIMM"},
 "kingston5": {"label": "Kingston DDR5 overview (key notch moved vs DDR4, on-module PMIC)", "url": "https://media.kingston.com/kingston/articles/MKF_954-DDR5-Collateral_us.pdf"},
 "fanwiki": {"label": "Wikipedia — Computer fan (hole spacing 71.5 / 82.5 / 105 / 124.5 mm, 25 mm thickness)", "url": "https://en.wikipedia.org/wiki/Computer_fan"},
 "atxwiki": {"label": "Wikipedia — ATX (PSU 150 × 86 × 140 mm per ATX12V design guide, 4-screw rear mounting)", "url": "https://en.wikipedia.org/wiki/ATX"},
 "c14rs": {"label": "RS — C14 chassis inlet, cut-out 19.8 × 27.4 mm", "url": "https://hkcn.rs-online.com/web/p/iec-connectors/3118031"},
}

def E(slug, name, family, std, key, kw, summary, specs, src, ref, orbit="25deg 60deg auto", elev=26, azim=-38):
    return dict(slug=slug, name=name, family=family, standard=std, category="Computer", key=key, keywords=kw,
                summary=summary, specs=specs, sources=[S[k] for k in src], reference=ref, orbit=orbit), (elev, azim)

MODELS = []
def add(fn, meta): MODELS.append((fn, meta))

add(hdd35, E("pchw-hdd-3_5in", "3.5\" hard disk drive (SATA, 26.1 mm)", "Storage drives", "SFF-8301 (3.5\" form factor)",
    "147 × 101.6 × 26.1 mm · 6-32 UNC holes", "3.5 inch hdd hard drive hard disk sata desktop sff-8301 mounting holes 6-32",
    "Generic 3.5-inch desktop hard drive: cast aluminium base with stainless top cover, bottom PCB in its pocket, SATA data + power connectors at the rear, "
    "6 bottom and 6 side 6-32 UNC mounting holes in the SFF-8301 pattern.",
    [["Length A2", "147.0 mm (max)"], ["Width A3", "101.6 mm"], ["Height A1", "26.1 mm (max)"],
     ["Bottom holes", "95.25 mm apart, 3.18 mm in from sides; 41.28 / +44.45 / +76.20 mm"],
     ["Side holes", "6.35 mm up; 28.5 / 88.5 / 130.1 mm from front"], ["Thread", "6-32 UNC-2B"],
     ["Connectors", "SATA 7-pin data + 15-pin power (1.27 mm pitch)"]],
    ["sff8301", "hgst", "wd6_32", "sata"],
    "SFF-8301 Table 4-1 (A1–A13) for envelope and hole pattern; side-hole spacing 28.5/60.0/41.6 from the HGST drawing. Hole positions are measured from the front "
    "(non-connector) face. SATA connector placement and cover screw layout are typical, not from a single drawing.", elev=28, azim=-140))
add(ssd25, E("pchw-ssd-2_5in-7mm", "2.5\" SATA SSD, 7 mm", "Storage drives", "SFF-8201 (2.5\" form factor, 7.0 mm)",
    "100.45 × 69.85 × 7.0 mm · M3 holes", "2.5 inch ssd solid state drive sata 7mm laptop sff-8201 m3",
    "Generic 7 mm 2.5-inch SATA SSD: anodised aluminium tray with plastic top shell and label recess, SATA data + power at the rear, "
    "M3 side holes (3.0 mm up) and bottom holes (61.72 mm apart) at 14.0 / 90.6 mm.",
    [["Length A6", "100.45 mm (max)"], ["Width A4", "69.85 mm"], ["Height A1", "7.00 mm"],
     ["Side holes", "M3, 3.00 mm up, at 14.00 / 90.60 mm"], ["Bottom holes", "M3, 61.72 mm apart, 4.07 mm in"],
     ["Max screw penetration", "2.0 mm (A1 ≤ 7 mm)"], ["Connectors", "SATA 7 + 15 pin"]],
    ["sff8201", "sata"], "SFF-8201 Table 3-1 (A1, A4, A6, A23, A28, A29, A38, A50–A53). Hole positions measured from the front face; connector placement typical.",
    elev=28, azim=-140))
add(hdd25, E("pchw-hdd-2_5in-9_5mm", "2.5\" laptop hard drive, 9.5 mm", "Storage drives", "SFF-8201 (2.5\" form factor, 9.5 mm)",
    "100.45 × 69.85 × 9.5 mm · M3 holes", "2.5 inch hdd laptop notebook hard drive 9.5mm sata sff-8201",
    "Generic 9.5 mm 2.5-inch notebook hard drive: aluminium base, stainless cover with spindle and actuator screws, PCB underneath, SATA at the rear, "
    "M3 side and bottom holes per SFF-8201.",
    [["Length", "100.45 mm (max)"], ["Width", "69.85 mm"], ["Height", "9.50 mm"], ["Side holes", "M3, 3.00 mm up, 14.00 / 90.60 mm"],
     ["Bottom holes", "M3, 61.72 mm apart"], ["Max screw penetration", "3.0 mm (A1 > 7 mm)"]],
    ["sff8201", "sata"], "SFF-8201 Table 3-1; cover screw layout and connector placement typical.", elev=28, azim=-140))

for L in (30, 42, 60, 80, 110):
    add((lambda L=L: m2(L)), E(f"pchw-m2-22{L}-m-key", f"M.2 22{L} NVMe SSD (M key)", "M.2 SSDs", f"PCI-SIG M.2 Type 22{L}-S3-M",
        f"22 × {L} × 0.8 mm PCB · M key · S3", f"m.2 m2 22{L} nvme ssd m key pcie ngff {L}mm",
        f"Single-sided M.2 22{L} module: 0.8 mm board with a D3.5 half-moon screw notch and D5.5 plated pad, 0.5 mm-pitch gold fingers "
        "(odd pins top, even pins bottom), M-key notch 6.125 mm off centre, and generic controller / NAND"
        + (" / DRAM" if L >= 60 else "") + (" packages plus power-loss capacitors." if L == 110 else " packages."),
        [["Width", "22.0 mm"], ["Length", f"{L}.0 mm"], ["PCB", "0.8 mm"], ["Key", "M (pins 59–66), 6.125 mm from centre"],
         ["Mounting", "D3.5 half-moon, D5.5 plated pad"], ["Component height", "≤ 1.5 mm top (S3)"], ["Contacts", "0.5 mm pitch per side, 75 positions"]],
        ["m2spec", "m2wiki"], "M.2 spec card-outline figures (width, thickness, mounting hole, pad pitch, key tables). Chip sizes and layout are generic, not copied from any product.",
        orbit="20deg 50deg auto", elev=38, azim=-30))
add((lambda: m2(80, ("B", "M"))), E("pchw-m2-2280-bm-key", "M.2 2280 SATA SSD (B+M key)", "M.2 SSDs", "PCI-SIG M.2 Type 2280-S3-B-M",
    "22 × 80 × 0.8 mm PCB · B+M keys", "m.2 m2 2280 sata ssd b+m key ngff b key m key",
    "M.2 2280 SATA-style module with both B and M key notches (B key 5.625 mm and M key 6.125 mm either side of centre), half-moon screw notch and generic packages.",
    [["Width", "22.0 mm"], ["Length", "80.0 mm"], ["Keys", "B (pins 12–19) + M (pins 59–66)"], ["PCB", "0.8 mm"]],
    ["m2spec", "m2wiki"], "M.2 key tables (B: Q 5.625, M: V 6.125) and card outline; packages generic.", orbit="20deg 50deg auto", elev=38, azim=-30))
add(sd_card, E("pchw-sd-card", "SD memory card (full size)", "Memory cards", "SD Association SD (full size)",
    "32 × 24 × 2.1 mm", "sd card sdhc sdxc memory card camera write protect",
    "Full-size SD card: 45° corner chamfer at the insertion end, label recess, nine recessed gold contacts on the back and a white write-protect slider on the left edge.",
    [["Length", "32.0 mm"], ["Width", "24.0 mm"], ["Thickness", "2.1 mm"], ["Contacts", "9"], ["Write protect", "sliding tab, left edge"]],
    ["sdwiki", "sdking"], "Outer size from SD Association figures (Wikipedia, Kingston datasheet). Chamfer, contact window and slider dimensions are typical.",
    orbit="15deg 55deg auto", elev=40, azim=35))
add(microsd_card, E("pchw-microsd-card", "microSD memory card", "Memory cards", "SD Association microSD",
    "15 × 11 × 1.0 mm", "microsd micro sd tf card memory card phone",
    "microSD card with the stepped side notch, label recess, grip ridge at the back end and 8 gold contacts underneath.",
    [["Length", "15.0 mm"], ["Width", "11.0 mm"], ["Thickness", "1.0 mm"], ["Contacts", "8"]],
    ["sdwiki"], "Outer size from SD Association figures (Wikipedia). Side-notch and contact geometry are typical.", orbit="15deg 55deg auto", elev=40, azim=-25))
add((lambda: dimm(4)), E("pchw-ddr4-udimm", "DDR4 UDIMM memory module (288-pin)", "Memory modules", "JEDEC DDR4 288-pin UDIMM",
    "133.35 × 31.25 mm · 0.85 mm pitch", "ddr4 ram dimm udimm desktop memory stick 288 pin",
    "Desktop DDR4 unbuffered DIMM: 133.35 mm board, curved contact edge, key notch 64.6 mm from the first contact, 1.25 × 45° edge chamfers, latch notches, "
    "eight x8 DRAM packages, SPD EEPROM and decoupling capacitors.",
    [["Length", "133.35 mm"], ["Height", "31.25 mm"], ["Pins", "288 (0.85 mm pitch)"], ["Key notch", "64.6 mm from pin 1 (≈3.9 mm off centre)"],
     ["Edge chamfer", "1.25 × 45°"], ["Contacts", "first/last at 5.95 / 126.65 mm"]],
    ["ddr4", "ddr4b", "dimmwiki"], "Micron DDR4 UDIMM module-dimension figures. Latch-notch size/height, DRAM placement and the 0.5 mm edge curvature are typical.",
    orbit="10deg 75deg auto", elev=18, azim=-28))
add((lambda: dimm(5)), E("pchw-ddr5-udimm", "DDR5 UDIMM memory module (288-pin)", "Memory modules", "JEDEC DDR5 288-pin UDIMM",
    "133.35 × 31.25 mm · 0.85 mm pitch", "ddr5 ram dimm udimm desktop memory stick 288 pin pmic",
    "Desktop DDR5 unbuffered DIMM: 133.35 mm board with the DDR5 key position (62.9 mm from the first contact), on-module PMIC with inductors above the notch, "
    "SPD hub, eight x8 DRAM packages and decoupling capacitors.",
    [["Length", "133.35 mm"], ["Height", "31.25 mm"], ["PCB", "1.27 mm"], ["Pins", "288 (0.85 mm pitch)"], ["Key notch", "62.9 mm from pin 1"],
     ["Power", "on-module PMIC (5 V input on PC modules)"]],
    ["ddr5", "dimmwiki", "kingston5"], "Micron DDR5 module-dimension figure (62.9 / 57.8 split, 1.27 PCB); PMIC/SPD-hub roles from Kingston. Component sizes and placement typical.",
    orbit="10deg 75deg auto", elev=18, azim=-28))
for Sz in (80, 92, 120, 140):
    hs = FANS[Sz][0]
    add((lambda Sz=Sz: case_fan(Sz)), E(f"pchw-fan-{Sz}mm", f"{Sz} mm case fan, 25 mm thick", "Case fans", f"{Sz} × {Sz} × 25 mm axial fan",
        f"{Sz} × {Sz} × 25 mm · holes {hs:g} mm apart", f"{Sz}mm case fan pc cooling fan axial {Sz} x 25 computer",
        f"Generic {Sz} mm axial PC case fan: square frame with front and rear flanges, venturi shroud, four Ø4.3 screw holes on {hs:g} mm centres, "
        "7-blade swept rotor and a 4-strut motor mount on the outlet side.",
        [["Size", f"{Sz} × {Sz} mm"], ["Thickness", "25 mm"], ["Hole spacing", f"{hs:g} mm"], ["Holes", "Ø4.3 mm (fan screw)"], ["Blades", "7"], ["Struts", "4"]],
        ["fanwiki"], "Frame size, thickness and hole spacing from the computer-fan size table; bore, hub and blade geometry typical.",
        orbit="25deg 50deg auto", elev=42, azim=-30))
add(atx_psu, E("pchw-atx-psu", "ATX power supply (150 × 86 × 140 mm)", "Power supplies", "ATX12V PSU design guide (ATX form factor)",
    "150 × 86 × 140 mm · 120 mm fan · C14 inlet", "atx psu power supply unit pc computer 120mm fan c14",
    "Generic ATX power supply: black powder-coated steel housing, 120 mm fan with wire grille, honeycomb rear vent, IEC C14 inlet in a 27.4 × 19.8 mm cut-out, "
    "rocker switch, four 6-32 rear mounting holes and a grommeted cable bundle at the front.",
    [["Width", "150 mm"], ["Height", "86 mm"], ["Depth", "140 mm"], ["Inlet", "IEC 60320 C14"], ["Fan", "120 mm"], ["Mounting", "4 × 6-32 on the rear face"]],
    ["atxwiki", "c14rs"], "Envelope from the ATX12V design guide (via Wikipedia); C14 cut-out from RS. Rear hole positions, vent and switch layout are typical, not from a specific unit.",
    orbit="35deg 60deg auto", elev=28, azim=-35))

# ================= run =================
def main():
    entries, report = [], {}
    for build, (meta, (elev, azim)) in MODELS:
        slug = meta["slug"]
        if ONLY and slug not in ONLY.split(","): continue
        try:
            G['clear_scene_objects']()
            o, nonman = finalize(build(), slug)
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=elev, azim=azim)
            dims = [round(d * 1000, 2) for d in o.dimensions]
            e = dict(meta); e["tris"] = sum(len(p.vertices) - 2 for p in o.data.polygons)
            e["glb"] = f"models/{slug}.glb"; e["thumb"] = f"thumbs/{slug}.jpg"
            entries.append(e)
            report[slug] = {"tris": e["tris"], "nonmanifold_edges": nonman, "bbox_mm": dims}
        except Exception:
            report[slug] = {"error": traceback.format_exc()}
        print(slug, report[slug], flush=True)
    if not ONLY:
        G['save_catalog'](NAME, entries)
    return report

try:
    rep = main()
    G['mark_done'](NAME, {"ok": True, "report": rep})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
