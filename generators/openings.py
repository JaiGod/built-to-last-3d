"""Built to Last — US doors, windows and ADA grab bars ("openings" family).
Run:  blender -b generators/studio.blend --python generators/openings.py [-- slug1 slug2 ...]
Every governing dimension comes from the sources in SRC (looked up Dec 2026).
Geometry is authored in inches and scaled to metres (1 in = 0.0254 m).
Axes (Blender): X = across the opening, Y = through the wall (-Y exterior / push side, +Y interior / swing side),
Z = up. Origin = bottom centre of the rough opening (floor / rough sill), on the wall centreline for doors,
on the sheathing (nail-fin) plane for windows and the patio door, on the wall face for grab bars.
"""
import bpy, os, sys, math, json, bmesh, traceback, time
from mathutils import Vector

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "openings"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
IN = 0.0254
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
HIRES = "hires" in ARGS
ONLY = [a for a in ARGS if a != "hires"]

SRC = {
    "trimlite": {"label": "Trimlite 36x80 prehung interior door — 1-3/8 in slab, 37-1/2 x 81-5/8 in unit, 3 x 3-1/2 in hinges, 2-3/8 in backset, 4-9/16 in jamb",
                 "url": "https://build.com/trimlite-3068mhcrocrh1d4916/s1851840"},
    "thd_ro": {"label": "Prehung door install guide — rough opening = door + 2 in wide and + 2-1/4 in high; 4-9/16 in jamb for 2x4 walls",
               "url": "https://images.thdstatic.com/catalog/pdfImages/59/59f4f955-9b9e-516b-bdc8-6d264f99dce6.pdf"},
    "hinge": {"label": "EngineerFix — hinge placement (top 5–7 in, bottom 10–11 in) and 3-1/2 in hinges for 1-3/8 in doors",
              "url": "https://engineerfix.com/where-to-put-door-hinges-proper-placement-and-spacing/"},
    "bc6p": {"label": "BC Millwork — 6-panel 6'8\" moulded door: panel widths, 3-3/4 in centre stile, 4-3/8 in outer stile",
             "url": "https://www.millwork.bc.com/wp-content/uploads/2024/02/M-6P-SM-BC-68_1-2-24.pdf"},
    "lowes_int": {"label": "Lowe's interior door spec sheet — bottom rail ~8.4–10.9 in, lock rail 6.75 in, 1-3/8 in thickness",
                  "url": "https://pdf.lowes.com/productdocuments/81cfada2-7b43-491d-a1e2-0ba03bdf7e1e/62565856.pdf"},
    "mastercraft": {"label": "Primed steel 6-panel exterior door data — 1-3/4 in slab, RO 38-1/4 x 82 in, 4-9/16 in frame, 2-3/4 in backset",
                    "url": "https://detroitmi.gov/sites/detroitmi.localhost/files/hdc-submitted-materials/2020-08/9%20Mastercraft%C2%AE%20Primed%20Steel%206-Panel%20Exterior%20Door.pdf"},
    "masonite_ext": {"label": "Lowe's — inswing primed steel prehung entry door, common 36 x 80 in, actual 37-1/2 x 81-5/8 in",
                     "url": "https://www.lowes.com/pd/Masonite-Right-Hand-Inswing-Primed-Steel-Prehung-Entry-Door-with-Insulating-Core-Common-36-in-x-80-in-Actual-37-5-in-x-81-625-in/1000054301"},
    "allegion": {"label": "Allegion — standard hinge and lock spacing (intermediate hinge equally spaced)",
                 "url": "https://kc.allegion.com/kb/article/what-are-the-standard-hinge-and-lock-spacing-for-doors-and-frames"},
    "pella_spd": {"label": "Pella 150 Series sliding patio door ADM — 4-1/2 in frame, 5-0/6-8 frame 59-1/2 x 79-1/2 in, glass formulas",
                  "url": "https://media.pella.com/professional/adm/Vinyl150/Pella-150Series_SlidingDoor.pdf"},
    "jw_spd": {"label": "Lowe's — vinyl sliding patio door, common 60 x 80 in, actual 59-1/2 x 79-1/2 in",
               "url": "https://www.lowes.com/pd/JELD-WEN-Clear-Glass-White-Vinyl-Left-Hand-Sliding-Double-Door-Sliding-Patio-Door-Common-60-in-x-80-in-Actual-59-5-in-x-79-5-in/1001228858"},
    "pella_dh": {"label": "Pella 150 Series double-hung ADM — 3-1/4 in frame, 2-0/3-0 frame 23-1/2 x 35-1/2 in, glass formulas, 3/4 in IG",
                 "url": "https://media.pella.com/professional/adm/Vinyl150/Pella-150Series_DoubleHung.pdf"},
    "jw_dh": {"label": "Lowe's — vinyl hung window, rough opening 24 x 36 in, actual 23-1/2 x 35-1/2 in",
              "url": "https://www.lowes.com/pd/JELD-WEN-V2500-Vinyl-Double-Pane-Double-Strength-Single-Hung-Window-Rough-Opening-24-in-x-36-in-Actual-23-5-in-x-35-5-in/5000000211"},
    "pella_cm": {"label": "Lowe's — vinyl new-construction casement 29-1/2 x 47-1/2 in x 3-1/4 in jamb",
                 "url": "https://lowes.com/pd/Pella-250-Series-29-1-2-in-x-47-1-2-in-x-3-1-4-in-Jamb-1-lite-White-Vinyl-New-Construction-Left-Hinge-Casement-Window-Full-Screen-Included/5015241349"},
    "jw_guide": {"label": "JELD-WEN window sizing guide — rough opening vs frame size, casement egress deductions",
                 "url": "https://edge.sitecorecloud.io/jeldwencanada1-jeldwen-p523-e8d9/media/Project/JeldWen/JeldWenCanada/Articles/Documents-Video/Consumer-Size-Guides/DF_Window_sizing_guide_Mar-2022_1.pdf"},
    "pella_sw": {"label": "Pella 150 Series sliding window ADM — 2-11/16 in frame, 4-0/2-0 frame 47-1/2 x 23-1/2 in, glass formulas",
                 "url": "https://media.pella.com/professional/adm/Vinyl150/Pella-150Series_SlidingWindow.pdf"},
    "ada609": {"label": "2010 ADA Standards §609 — grab bar Ø1-1/4 to 2 in, 1-1/2 in wall clearance, 250 lbf",
               "url": "https://www.corada.com/documents/2010ADAStandards/609?highlight=609"},
    "bobrick": {"label": "Concealed-mount grab bar technical data — 3-1/8 in 11-ga flanges, 3-1/4 in snap covers, 18-ga Type 304 tube",
                "url": "https://www.bobrick.com/wp-content/uploads/B-5806_td.pdf"},
    "b6806": {"label": "1-1/2 in diameter 18-ga satin stainless grab bar, nominal length excludes flanges",
              "url": "https://www.webstaurantstore.com/bobrick-b-6806-series-36-handicapped-restroom-grab-bar/179B6806X36.html"},
}

def fin(x):
    from fractions import Fraction
    neg = x < 0; x = abs(x)
    w = int(x + 1e-9); f = Fraction(x - w).limit_denominator(16)
    if f == 1: w += 1; f = 0
    s = f"{w}" if f == 0 else (f"{w}-{f.numerator}/{f.denominator}" if w else f"{f.numerator}/{f.denominator}")
    return ("-" if neg else "") + s

# ======================================================================
#  Materials
# ======================================================================
def mat(key):
    M = G['material']
    if key == "skin": return M("Primed hardboard door skin", (0.86, 0.86, 0.84), 0.0, 0.62)
    if key == "trim": return M("Primed pine jamb and casing", (0.90, 0.90, 0.88), 0.0, 0.5)
    if key == "steel": return M("Primed steel door skin", (0.82, 0.82, 0.80), 0.2, 0.45)
    if key == "nickel": return M("Satin nickel hardware", (0.66, 0.64, 0.60), 1.0, 0.3)
    if key == "hinge": return M("Satin nickel plated steel hinge", (0.62, 0.60, 0.56), 1.0, 0.33)
    if key == "alu": return M("Mill aluminium", (0.78, 0.78, 0.76), 1.0, 0.35)
    if key == "oak": return M("Oak threshold cap", (0.52, 0.36, 0.21), 0.0, 0.5)
    if key == "rubber": return M("Black EPDM weatherstrip", (0.03, 0.03, 0.03), 0.0, 0.8)
    if key == "vinyl": return M("White rigid PVC (vinyl)", (0.90, 0.90, 0.88), 0.0, 0.32)
    if key == "spacer": return M("IG spacer (aluminium)", (0.55, 0.55, 0.55), 1.0, 0.4)
    if key == "lockwhite": return M("White painted die-cast zinc", (0.93, 0.93, 0.91), 0.0, 0.35)
    if key == "ss": return M("Satin stainless steel Type 304", (0.64, 0.63, 0.61), 1.0, 0.25)
    if key == "glass":
        m = bpy.data.materials.get("Clear float glass")
        if m: return m
        m = bpy.data.materials.new("Clear float glass"); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.86, 0.93, 0.91, 1)
        b.inputs["Roughness"].default_value = 0.02; b.inputs["IOR"].default_value = 1.52
        for nm in ("Transmission Weight", "Transmission"):
            if nm in b.inputs: b.inputs[nm].default_value = 1.0; break
        return m
    raise KeyError(key)

# ======================================================================
#  Mesh builder (inches)
# ======================================================================
class MB:
    def __init__(s):
        s.bm = bmesh.new(); s.keys = []
    def mi(s, key):
        if key not in s.keys: s.keys.append(key)
        return s.keys.index(key)
    def face(s, vs, key):
        f = s.bm.faces.new(vs); f.material_index = s.mi(key); return f

def loft(mb, stations, key, cap=True, closed_loop=False):
    rings = [[mb.bm.verts.new(p) for p in st] for st in stations]
    n = len(rings[0]); R = len(rings)
    for i in range(R if closed_loop else R - 1):
        a, b = rings[i], rings[(i + 1) % R]
        for j in range(n):
            mb.face((a[j], a[(j + 1) % n], b[(j + 1) % n], b[j]), key)
    if cap and not closed_loop:
        mb.face(rings[0][::-1], key); mb.face(rings[-1], key)

def box(mb, x0, x1, y0, y1, z0, z1, key):
    q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    loft(mb, [[(x, y, z0) for x, y in q], [(x, y, z1) for x, y in q]], key)

def prism_x(mb, poly_yz, x0, x1, key):
    loft(mb, [[(x0, y, z) for y, z in poly_yz], [(x1, y, z) for y, z in poly_yz]], key)

def prism_y(mb, poly_xz, y0, y1, key):
    loft(mb, [[(x, y0, z) for x, z in poly_xz], [(x, y1, z) for x, z in poly_xz]], key)

def rect_sweep(mb, xL, xR, zB, zT, prof, key, widths=None, base=None):
    """Mitred closed ring (vinyl frame / sash / IG spacer): profile (u inward from the outer edge, y)
    swept round the rectangle. widths={'L','R','B','T'} stretch inner points of a profile drawn for `base`."""
    def us(u, side):
        if widths is None or u <= base / 2: return u
        return u + (widths[side] - base)
    st = []
    for (u, v) in prof:
        st.append([(xL + us(u, 'L'), v, zB + us(u, 'B')), (xR - us(u, 'R'), v, zB + us(u, 'B')),
                   (xR - us(u, 'R'), v, zT - us(u, 'T')), (xL + us(u, 'L'), v, zT - us(u, 'T'))])
    loft(mb, st, key, closed_loop=True)

def u_frame(mb, xin, zb, ztop, prof, key, s=1, vsign=1, v0=0.0, sides="LRT"):
    """Three-sided mitred trim (casing, stop, brickmould). prof=(u,v): u away from the opening edge
    (s=+1 outward, s=-1 projecting into the opening), y = v0 + vsign*v."""
    P = [(u, v0 + vsign * v) for u, v in prof]
    if "L" in sides:
        loft(mb, [[(-xin - s * u, y, zb) for u, y in P], [(-xin - s * u, y, ztop + s * u) for u, y in P]], key)
    if "R" in sides:
        loft(mb, [[(xin + s * u, y, zb) for u, y in P], [(xin + s * u, y, ztop + s * u) for u, y in P]], key)
    if "T" in sides:
        loft(mb, [[(-xin - s * u, y, ztop + s * u) for u, y in P], [(xin + s * u, y, ztop + s * u) for u, y in P]], key)

def basis(ax):
    a = Vector(ax).normalized()
    t = Vector((0, 0, 1)) if abs(a.z) < 0.9 else Vector((1, 0, 0))
    e1 = a.cross(t).normalized(); e2 = a.cross(e1).normalized()
    return a, e1, e2

def lathe(mb, prof, c, ax, n, key, closed=False):
    """Revolve (r, h) profile about axis ax through c. Open profiles must start and end on the axis (r=0)."""
    a, e1, e2 = basis(ax); c = Vector(c)
    rings = []
    for r, h in prof:
        if r < 1e-9: rings.append([mb.bm.verts.new(c + a * h)])
        else:
            rings.append([mb.bm.verts.new(c + a * h + (e1 * math.cos(2 * math.pi * j / n) + e2 * math.sin(2 * math.pi * j / n)) * r) for j in range(n)])
    R = len(rings)
    for i in range(R if closed else R - 1):
        A, B = rings[i], rings[(i + 1) % R]
        if len(A) == 1 and len(B) == 1: continue
        if len(A) == 1:
            for j in range(n): mb.face((A[0], B[(j + 1) % n], B[j]), key)
        elif len(B) == 1:
            for j in range(n): mb.face((A[j], A[(j + 1) % n], B[0]), key)
        else:
            for j in range(n): mb.face((A[j], A[(j + 1) % n], B[(j + 1) % n], B[j]), key)

def cyl(mb, c, ax, r, h0, h1, n, key, ch=0.0):
    if ch > 0:
        prof = [(0, h0), (r - ch, h0), (r, h0 + ch), (r, h1 - ch), (r - ch, h1), (0, h1)]
    else:
        prof = [(0, h0), (r, h0), (r, h1), (0, h1)]
    lathe(mb, prof, c, ax, n, key)

def sweep(mb, path, section, key, up=(0, 0, 1)):
    P = [Vector(p) for p in path]; upv = Vector(up); st = []
    for i in range(len(P)):
        t = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        sd = t.cross(upv).normalized(); u2 = sd.cross(t).normalized()
        k = 1.0
        if 0 < i < len(P) - 1:
            t0 = (P[i] - P[i - 1]).normalized(); t1 = (P[i + 1] - P[i]).normalized()
            k = 1.0 / max(0.5, math.cos(t0.angle(t1) / 2))
        st.append([tuple(P[i] + sd * a * k + u2 * b) for a, b in section])
    loft(mb, st, key)

def rrect_sec(w, h, r, seg=3):
    pts = []
    for cx, cy, a0 in ((w / 2 - r, -h / 2 + r, -90), (w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg); pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts

def circ_sec(r, n=32):
    return [(r * math.cos(2 * math.pi * j / n), r * math.sin(2 * math.pi * j / n)) for j in range(n)]

def slab(mb, x0, x1, z0, z1, yc, T, panels, prof, key):
    """Door slab as a closed solid whose two faces are height fields: raised/moulded panels are
    recessed by depth prof(s) where s = distance in from the panel edge (mitred corners)."""
    xs = [x0, x1]; zs = [z0, z1]
    for (a, b, c, d) in panels:
        for sv, _ in prof:
            xs += [a + sv, b - sv]; zs += [c + sv, d - sv]
    def ded(L):
        out = []
        for v in sorted(L):
            if not out or v - out[-1] > 1e-5: out.append(v)
        return out
    xs = ded(xs); zs = ded(zs)
    def pd(sv):
        if sv <= 1e-9: return 0.0
        for i in range(len(prof) - 1):
            s0, d0 = prof[i]; s1, d1 = prof[i + 1]
            if sv <= s1 + 1e-9: return d0 + (d1 - d0) * (sv - s0) / (s1 - s0)
        return prof[-1][1]
    def info(x, z):
        for p in panels:
            sx = min(x - p[0], p[1] - x); sz = min(z - p[2], p[3] - z)
            if sx > -1e-6 and sz > -1e-6: return pd(min(sx, sz)), abs(sx - sz)
        return 0.0, 0.0
    nx, nz = len(xs), len(zs)
    D = [[info(xs[i], zs[j]) for j in range(nz)] for i in range(nx)]
    F = [[mb.bm.verts.new((xs[i], yc + T / 2 - D[i][j][0], zs[j])) for j in range(nz)] for i in range(nx)]
    B = [[mb.bm.verts.new((xs[i], yc - T / 2 + D[i][j][0], zs[j])) for j in range(nz)] for i in range(nx)]
    for i in range(nx - 1):
        for j in range(nz - 1):
            k = lambda a, b: D[a][b][1]
            diag_ac = k(i, j) + k(i + 1, j + 1) <= k(i + 1, j) + k(i, j + 1)
            for V in (F, B):
                a, b, c, d = V[i][j], V[i + 1][j], V[i + 1][j + 1], V[i][j + 1]
                if diag_ac: mb.face((a, b, c), key); mb.face((a, c, d), key)
                else: mb.face((a, b, d), key); mb.face((b, c, d), key)
    for i in range(nx - 1):
        for j in (0, nz - 1):
            mb.face((F[i][j], F[i + 1][j], B[i + 1][j], B[i][j]), key)
    for j in range(nz - 1):
        for i in (0, nx - 1):
            mb.face((F[i][j], F[i][j + 1], B[i][j + 1], B[i][j]), key)

def make_obj(mb, name):
    bm = mb.bm
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    for v in bm.verts: v.co *= IN
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    for k in mb.keys: me.materials.append(mat(k))
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o, nm

# ======================================================================
#  Door hardware
# ======================================================================
def hinge(mb, zc, H, xp, yp, x_edge, x_jamb, y_back, r):
    n = 5; g = 0.03; seg = (H - (n - 1) * g) / n
    for k in range(n):
        z0 = zc - H / 2 + k * (seg + g)
        cyl(mb, (xp, yp, 0), (0, 0, 1), r, z0, z0 + seg, 24, "hinge", ch=0.02)
    for sgn in (1, -1):    # button tips
        cyl(mb, (xp, yp, 0), (0, 0, 1), r * 0.8, zc + sgn * H / 2, zc + sgn * (H / 2 + 0.1), 24, "hinge", ch=0.03) if sgn > 0 else \
            cyl(mb, (xp, yp, 0), (0, 0, 1), r * 0.8, zc - H / 2 - 0.1, zc - H / 2, 24, "hinge", ch=0.03)
    lw = 0.09
    box(mb, x_edge - 0.015, x_edge + lw, y_back + 0.12, yp, zc - H / 2, zc + H / 2, "hinge")   # door leaf (mortised)
    box(mb, x_jamb - lw, x_jamb + 0.015, y_back + 0.12, yp, zc - H / 2, zc + H / 2, "hinge")   # jamb leaf

def lever(mb, xc, zc, yface, sg, key="nickel"):
    ax = (0, sg, 0)
    lathe(mb, [(0, 0), (1.25, 0), (1.25, 0.16), (1.12, 0.33), (0.9, 0.38), (0, 0.38)], (xc, yface, zc), ax, 48, key)
    lathe(mb, [(0, 0.3), (0.44, 0.3), (0.44, 0.55), (0.36, 1.3), (0.42, 1.95), (0, 1.95)], (xc, yface, zc), ax, 32, key)
    ya = yface + sg * 1.65
    path = [(xc + 0.25, ya, zc), (xc - 1.0, ya, zc), (xc - 2.5, ya, zc), (xc - 3.7, ya, zc),
            (xc - 4.15, ya - sg * 0.08, zc), (xc - 4.45, ya - sg * 0.3, zc), (xc - 4.6, ya - sg * 0.6, zc)]
    sweep(mb, path, rrect_sec(0.42, 0.62, 0.15), key)

def deadbolt(mb, xc, zc, y_ext, y_int, key="nickel"):
    # exterior keyed cylinder (toward -Y)
    lathe(mb, [(0, 0), (1.125, 0), (1.125, 0.2), (0.75, 0.75), (0.62, 1.0), (0, 1.0)], (xc, y_ext, zc), (0, -1, 0), 48, key)
    box(mb, xc - 0.04, xc + 0.04, y_ext - 1.02, y_ext - 0.95, zc - 0.35, zc + 0.3, "rubber")   # keyway
    # interior thumbturn (toward +Y)
    lathe(mb, [(0, 0), (1.125, 0), (1.125, 0.18), (1.0, 0.38), (0, 0.38)], (xc, y_int, zc), (0, 1, 0), 48, key)
    lathe(mb, [(0, 0.3), (0.3, 0.3), (0.3, 0.7), (0, 0.7)], (xc, y_int, zc), (0, 1, 0), 24, key)
    box(mb, xc - 0.18, xc + 0.18, y_int + 0.55, y_int + 1.05, zc - 0.7, zc + 0.7, key)

def door_slab_panels(W, rows=((9.5, 29.5), (36.25, 60.75), (64.875, 75.625))):
    PW = {24: 5.9375, 28: 7.9375, 30: 8.9375, 32: 9.9375, 36: 11.9375}[W]
    st = (W - 2 * PW - 3.75) / 2
    cols = ((st, st + PW), (st + PW + 3.75, st + 2 * PW + 3.75))
    return [(a, b, c, d) for (a, b) in cols for (c, d) in rows], PW, st

MOULD = [(0, 0), (0.1, 0.05), (0.22, 0.17), (0.32, 0.22), (0.45, 0.22), (1.45, 0.08), (1.55, 0.06)]
STEELP = [(0, 0), (0.08, 0.04), (0.32, 0.24), (0.45, 0.24), (1.3, 0.1), (1.4, 0.08)]
CASING = [(0, 0), (0, 0.375), (0.06, 0.44), (0.19, 0.47), (0.5, 0.53), (1.45, 0.6875), (1.9, 0.6875), (2.1, 0.62), (2.25, 0.48), (2.25, 0)]
BRICKM = [(0, 0), (0, 0.95), (0.15, 1.1), (0.5, 1.25), (1.2, 1.25), (1.7, 1.1), (2.0, 0.8), (2.0, 0)]

def interior_door(W, style):
    mb = MB()
    T = 1.375; J = 4.5625; jt = 0.625; gap = 0.125; tg = 0.125; UH = 81.625
    fg = UH - jt - tg - 80.0                  # 7/8 in floor clearance under the slab
    UW = W + 2 * gap + 2 * jt; xin = W / 2 + gap; zhead = fg + 80 + tg
    yd1 = J / 2 - 0.125; yd0 = yd1 - T; yc = (yd0 + yd1) / 2
    skin = "skin"
    panels = door_slab_panels(W)[0] if style == "6panel" else []
    slab(mb, -W / 2, W / 2, fg, fg + 80, yc, T, [(p[0] - W / 2, p[1] - W / 2, p[2] + fg, p[3] + fg) for p in panels], MOULD, skin)
    # split jamb: halves meet under the stop (tongue-and-groove seam is hidden by the stop)
    ys = yd0 - 0.6
    for (y0, y1) in ((-J / 2, ys - 0.01), (ys + 0.01, J / 2)):
        box(mb, -UW / 2, -xin, y0, y1, 0, UH, "trim"); box(mb, xin, UW / 2, y0, y1, 0, UH, "trim")
        box(mb, -xin, xin, y0, y1, zhead, UH, "trim")
    # colonial stop 7/16 x 1-1/4, mitred, door closes against it
    stop = [(0, yd0 - 1.25), (0.3, yd0 - 1.25), (0.4375, yd0 - 1.1), (0.4375, yd0), (0, yd0)]
    u_frame(mb, xin, 0, zhead, stop, "trim", s=-1)
    # 2-1/4 in colonial casing both faces, 3/16 in reveal
    for vs, v0 in ((1, J / 2), (-1, -J / 2)):
        u_frame(mb, xin + 0.1875, 0, zhead + 0.1875, CASING, "trim", s=1, vsign=vs, v0=v0)
    # three 3-1/2 in butt hinges: top 7 in from slab top, bottom 11 in from slab bottom, middle centred
    H = 3.5; zt = fg + 80 - 7 - H / 2; zb = fg + 11 + H / 2; hz = [zb, (zb + zt) / 2, zt]
    for z in hz:
        hinge(mb, z, H, -W / 2 - gap / 2, yd1 + 0.06, -W / 2, -xin, yd0, 0.25)
    # passage lever set at 36 in, 2-3/8 in backset
    xl = W / 2 - 2.375; zl = 36.0
    lever(mb, xl, zl, yd1, 1); lever(mb, xl, zl, yd0, -1)
    box(mb, W / 2 - 0.02, W / 2 + 0.03, yc - 0.5, yc + 0.5, zl - 1.125, zl + 1.125, "nickel")      # latch faceplate
    box(mb, W / 2 + 0.03, W / 2 + 0.11, yc - 0.3, yc + 0.3, zl - 0.45, zl + 0.45, "nickel")         # latch bolt
    box(mb, xin - 0.03, xin + 0.02, yc - 0.625, yc + 0.625, zl - 1.375, zl + 1.375, "nickel")       # strike
    return mb, dict(T=T, J=J, UW=UW, UH=UH, fg=fg, hz=hz, zhead=zhead)

def exterior_door():
    mb = MB(); W = 36
    T = 1.75; J = 4.5625; jt = 0.625; gap = 0.125; tg = 0.125; UH = 81.625
    fg = UH - jt - tg - 80.0
    UW = W + 2 * gap + 2 * jt; xin = W / 2 + gap; zhead = fg + 80 + tg
    yd1 = J / 2 - 0.125; yd0 = yd1 - T; yc = (yd0 + yd1) / 2
    panels = door_slab_panels(W)[0]
    slab(mb, -W / 2, W / 2, fg, fg + 80, yc, T, [(p[0] - W / 2, p[1] - W / 2, p[2] + fg, p[3] + fg) for p in panels], STEELP, "steel")
    # aluminium sill (sloped to the exterior, drip nose) + adjustable threshold cap + door sweep
    sill = [(J / 2 + 0.03, 0.0), (J / 2 + 0.03, 0.45), (0.3, 0.55), (-J / 2, 0.3), (-J / 2 - 1.1, 0.1),
            (-J / 2 - 1.1, -0.45), (-J / 2 - 0.95, -0.45), (-J / 2 - 0.95, 0.0)]
    prism_x(mb, sill, -UW / 2, UW / 2, "alu")
    box(mb, -xin, xin, 0.2, J / 2 - 0.05, 0.45, 0.75, "oak")
    box(mb, -W / 2 + 0.1, W / 2 - 0.1, yd0 + 0.1, yd0 + 1.1, 0.75, fg + 0.05, "rubber")
    # frame: legs on the sill, head jamb, rabbeted stop (1-1/4 in jamb stock) with compression weatherstrip
    box(mb, -UW / 2, -xin, -J / 2, J / 2, 0.3, UH, "trim"); box(mb, xin, UW / 2, -J / 2, J / 2, 0.3, UH, "trim")
    box(mb, -xin, xin, -J / 2, J / 2, zhead, UH, "trim")
    stop = [(0, -J / 2), (0.625, -J / 2), (0.625, yd0 - 0.12), (0, yd0 - 0.12)]
    u_frame(mb, xin, 0.55, zhead, stop, "trim", s=-1)
    ws = [(0.06, yd0 - 0.12), (0.42, yd0 - 0.12), (0.42, yd0), (0.06, yd0)]
    u_frame(mb, xin, 0.75, zhead, ws, "rubber", s=-1)
    # brickmould on the exterior face
    u_frame(mb, xin + 0.1875, 0.3, zhead + 0.1875, BRICKM, "trim", s=1, vsign=-1, v0=-J / 2)
    # three 4 in hinges (inswing: knuckles on the interior face)
    H = 4.0; zt = fg + 80 - 7 - H / 2; zb = fg + 11 + H / 2; hz = [zb, (zb + zt) / 2, zt]
    for z in hz:
        hinge(mb, z, H, -W / 2 - gap / 2, yd1 + 0.07, -W / 2, -xin, yd0, 0.28)
    # entry lever at 36 in + deadbolt 5-1/2 in above, 2-3/4 in backset
    xl = W / 2 - 2.75; zl = 36.0; zd = zl + 5.5
    lever(mb, xl, zl, yd1, 1); lever(mb, xl, zl, yd0, -1)
    deadbolt(mb, xl, zd, yd0, yd1)
    for z, h in ((zl, 1.125), (zd, 1.125)):
        box(mb, W / 2 - 0.02, W / 2 + 0.03, yc - 0.5, yc + 0.5, z - h, z + h, "nickel")
        box(mb, xin - 0.03, xin + 0.02, yc - 0.625, yc + 0.625, z - 1.375, z + 1.375, "nickel")
    return mb, dict(T=T, J=J, UW=UW, UH=UH, fg=fg, hz=hz)

# ======================================================================
#  Windows / patio door
# ======================================================================
def ig_unit(mb, x0, x1, z0, z1, yc, tp=0.098, ov=0.75):
    box(mb, x0, x1, yc - ov / 2, yc - ov / 2 + tp, z0, z1, "glass")
    box(mb, x0, x1, yc + ov / 2 - tp, yc + ov / 2, z0, z1, "glass")
    rect_sweep(mb, x0 + 0.02, x1 - 0.02, z0 + 0.02, z1 - 0.02,
               [(0, yc - ov / 2 + tp + 0.005), (0.3, yc - ov / 2 + tp + 0.005), (0.3, yc + ov / 2 - tp - 0.005), (0, yc + ov / 2 - tp - 0.005)], "spacer")

def sash_prof(base, y0, y1):
    return [(0, y0), (0, y1), (base - 0.3, y1), (base, y1 - 0.25), (base, y0 + 0.15), (base - 0.12, y0)]

def nail_fin(mb, xL, xR, zB, zT):
    rect_sweep(mb, xL, xR, zB, zT, [(-1.25, -0.06), (-1.25, 0.0), (0.12, 0.0), (0.12, -0.06)], "vinyl")

def dh_window(N, M):
    mb = MB(); FW = N - 0.5; FH = M - 0.5; z0 = 0.25
    xL, xR, zB, zT = -FW / 2, FW / 2, z0, z0 + FH
    nail_fin(mb, xL, xR, zB, zT)
    frame = [(0, -1.375), (0, 1.875), (1.25, 1.875), (1.25, 1.55), (0.55, 1.55), (0.55, 0.3), (0.85, 0.3),
             (0.85, 0.12), (0.55, 0.12), (0.55, -1.05), (1.25, -1.05), (1.25, -1.375)]
    rect_sweep(mb, xL, xR, zB, zT, frame, "vinyl")
    se = 0.6; base = 3.125 - se; mid = z0 + FH / 2
    # upper sash (exterior track) and lower sash (interior track)
    uy0, uy1 = -0.97, 0.07; ly0, ly1 = 0.35, 1.45
    rect_sweep(mb, xL + se, xR - se, mid - 0.5, zT - se, sash_prof(base, uy0, uy1), "vinyl",
               widths={'L': base, 'R': base, 'T': base, 'B': 1.375}, base=base)
    rect_sweep(mb, xL + se, xR - se, zB + se, mid + 0.5, sash_prof(base, ly0, ly1), "vinyl",
               widths={'L': base, 'R': base, 'B': 3.25 - se, 'T': 1.25}, base=base)
    agw = FW - 5.25; agh = FH / 2 - 3
    vu = (mid + 0.875, zT - 3.125); vl = (zB + 3.25, mid - 0.75)
    for (a, b), yy in ((vu, (uy0 + uy1) / 2), (vl, (ly0 + ly1) / 2)):
        c = (a + b) / 2; ig_unit(mb, -agw / 2, agw / 2, c - agh / 2, c + agh / 2, yy)
    # sash lock(s) on the lower meeting rail + keepers on the upper sash; tilt latches; lift rail
    nl = 1 if N < 33 else 2
    xs = [0.0] if nl == 1 else [-FW / 4, FW / 4]
    for x in xs:
        box(mb, x - 1.125, x + 1.125, 0.55, 1.4, mid + 0.5, mid + 0.95, "lockwhite")
        lathe(mb, [(0, 0), (0.4, 0), (0.4, 0.18), (0, 0.18)], (x - 0.4, 0.97, mid + 0.95), (0, 0, 1), 24, "lockwhite")
        box(mb, x - 0.55, x + 1.15, 0.85, 1.1, mid + 1.0, mid + 1.13, "lockwhite")
        box(mb, x - 0.8, x + 0.8, uy1, uy1 + 0.3, mid + 0.52, mid + 0.86, "lockwhite")
    for sg in (-1, 1):
        x = sg * (FW / 2 - se - 0.9)
        box(mb, x - 0.45, x + 0.45, 0.6, 1.3, mid + 0.5, mid + 0.68, "vinyl")
    box(mb, -2.0, 2.0, ly1 - 0.05, ly1 + 0.3, zB + se + 1.0, zB + se + 1.45, "vinyl")
    return mb, dict(FW=FW, FH=FH, agw=agw, agh=agh, vgw=FW - 6.25, vgh=FH / 2 - 4, locks=nl)

def casement_window(N=36, M=48):
    mb = MB(); FW = N - 0.5; FH = M - 0.5; z0 = 0.25
    xL, xR, zB, zT = -FW / 2, FW / 2, z0, z0 + FH
    nail_fin(mb, xL, xR, zB, zT)
    frame = [(0, -1.375), (0, 1.875), (1.25, 1.875), (1.25, 1.45), (0.75, 1.45), (0.75, -0.9), (1.25, -0.9), (1.25, -1.375)]
    rect_sweep(mb, xL, xR, zB, zT, frame, "vinyl")
    se = 0.8; base = 3.0 - se; sy0, sy1 = -0.8, 1.2
    rect_sweep(mb, xL + se, xR - se, zB + se, zT - se, sash_prof(base, sy0, sy1), "vinyl")
    vgw = FW - 6.0; vgh = FH - 6.0
    ig_unit(mb, -vgw / 2 - 0.5, vgw / 2 + 0.5, z0 + 3.0 - 0.5, zT - 3.0 + 0.5, (sy0 + sy1) / 2)
    # roto operator on the interior sill (hinge side = left viewed from inside) with folding crank
    xo = xL + 6.5
    cover = [(1.0, z0 + 0.3), (2.55, z0 + 0.3), (2.7, z0 + 0.5), (2.6, z0 + 1.35), (2.3, z0 + 1.6), (1.0, z0 + 1.6)]
    prism_x(mb, cover, xo - 3.0, xo + 3.0, "lockwhite")
    cyl(mb, (xo + 1.5, 0, z0 + 0.95), (0, 1, 0), 0.42, 2.6, 3.05, 32, "lockwhite", ch=0.06)
    box(mb, xo + 1.5, xo + 4.6, 2.85, 3.15, z0 + 0.73, z0 + 1.17, "lockwhite")
    cyl(mb, (xo + 4.35, 0, z0 + 0.95), (0, 1, 0), 0.3, 3.1, 4.0, 24, "lockwhite", ch=0.08)
    # multipoint lock handle on the latch jamb
    zm = z0 + FH / 2
    box(mb, xR - 1.2, xR - 0.5, 1.875, 2.2, zm - 1.2, zm + 1.2, "lockwhite")
    box(mb, xR - 1.05, xR - 0.65, 2.2, 2.5, zm - 2.6, zm + 0.3, "lockwhite")
    return mb, dict(FW=FW, FH=FH, vgw=vgw, vgh=vgh)

def slider_window(N=48, M=24):
    mb = MB(); FW = N - 0.5; FH = M - 0.5; z0 = 0.25
    xL, xR, zB, zT = -FW / 2, FW / 2, z0, z0 + FH
    rect_sweep(mb, xL, xR, zB, zT, [(-1.25, -0.06), (-1.25, 0.0), (0.12, 0.0), (0.12, -0.06)], "vinyl")
    frame = [(0, -1.125), (0, 1.5625), (1.0, 1.5625), (1.0, 1.3), (0.5, 1.3), (0.5, 0.2), (0.75, 0.2), (0.75, 0.05),
             (0.5, 0.05), (0.5, -0.85), (1.0, -0.85), (1.0, -1.125)]
    rect_sweep(mb, xL, xR, zB, zT, frame, "vinyl")
    se = 0.55; sw = (FW - 2 * se) / 2 + 0.6; base = 1.6
    agw = FW / 2 - 2.25; agh = FH - 4.3125; vgw = agw - 1.1875; vgh = agh - 1.25
    # X = sliding sash, interior track, left as viewed from outside (x<0); O = fixed, exterior track
    X = (xL + se, xL + se + sw, 0.25, 1.2, {'L': 1.6, 'R': 1.8875, 'T': 2.1, 'B': 2.3625})
    O = (xR - se - sw, xR - se, -0.8, 0.15, {'L': 1.8875, 'R': 1.6, 'T': 2.1, 'B': 2.3625})
    for (a, b, y0, y1, w) in (X, O):
        rect_sweep(mb, a, b, zB + se, zT - se, sash_prof(base, y0, y1), "vinyl", widths=w, base=base)
        gx0 = a + w['L']; gx1 = b - w['R']; gz0 = zB + se + w['B']; gz1 = zT - se - w['T']
        cx = (gx0 + gx1) / 2; cz = (gz0 + gz1) / 2
        ig_unit(mb, cx - agw / 2, cx + agw / 2, cz - agh / 2, cz + agh / 2, (y0 + y1) / 2)
    # latch on the sliding sash interlock stile
    xi = X[1] - 0.95; zm = z0 + FH / 2
    box(mb, xi - 0.35, xi + 0.35, 1.2, 1.55, zm - 0.9, zm + 0.9, "lockwhite")
    box(mb, xi - 0.2, xi + 0.2, 1.55, 1.8, zm - 0.15, zm + 0.6, "lockwhite")
    box(mb, X[0] + 0.3, X[0] + 0.75, 1.2, 1.45, zm - 2.0, zm + 2.0, "vinyl")       # finger pull
    return mb, dict(FW=FW, FH=FH, agw=agw, agh=agh, vgw=vgw, vgh=vgh)

def patio_door():
    mb = MB(); FW = 59.5; FH = 79.5; z0 = 0.0
    xL, xR, zB, zT = -FW / 2, FW / 2, z0, z0 + FH
    nail_fin(mb, xL, xR, zB, zT)
    frame = [(0, -1.4375), (0, 3.0625), (1.125, 3.0625), (1.125, 2.75), (0.5, 2.75), (0.5, -1.15), (1.125, -1.15), (1.125, -1.4375)]
    rect_sweep(mb, xL, xR, zB, zT, frame, "vinyl")
    for yr in (1.65, -0.15):   # roller track ribs on the sill
        box(mb, xL + 0.5, xR - 0.5, yr - 0.08, yr + 0.08, 0.45, 0.85, "alu")
    pw = (FW - 1.0) / 2 + 0.625; base = 1.75
    X = (xL + 0.5, xL + 0.5 + pw, 0.85, 2.45, {'L': 1.75, 'R': 1.9375, 'T': 2.0, 'B': 3.425})
    O = (xR - 0.5 - pw, xR - 0.5, -0.95, 0.65, {'L': 1.9375, 'R': 1.75, 'T': 2.0, 'B': 3.425})
    agw = FW / 2 - 2.5625; agh = FH - 5.875
    pz0, pz1 = 0.85, FH - 0.6
    for (a, b, y0, y1, w) in (X, O):
        rect_sweep(mb, a, b, pz0, pz1, sash_prof(base, y0, y1), "vinyl", widths=w, base=base)
        gx0 = a + w['L']; gx1 = b - w['R']; gz0 = pz0 + w['B']; gz1 = pz1 - w['T']
        cx = (gx0 + gx1) / 2; cz = (gz0 + gz1) / 2
        ig_unit(mb, cx - agw / 2, cx + agw / 2, cz - agh / 2, cz + agh / 2, (y0 + y1) / 2, tp=0.157)
    # handle set on the sliding panel lock stile (interior D-pull + thumb latch, exterior flush pull)
    xs = X[0] + 0.875; zh = 36.0
    box(mb, xs - 0.55, xs + 0.55, 2.45, 2.7, zh - 3.75, zh + 3.75, "lockwhite")
    path = [(xs, 2.6, zh - 3.2), (xs, 3.35, zh - 2.9), (xs, 3.6, zh - 2.3), (xs, 3.6, zh + 2.3), (xs, 3.35, zh + 2.9), (xs, 2.6, zh + 3.2)]
    sweep(mb, path, rrect_sec(0.5, 0.62, 0.2), "lockwhite", up=(1, 0, 0))
    box(mb, xs - 0.15, xs + 0.15, 2.7, 3.0, zh + 3.9, zh + 4.6, "lockwhite")
    box(mb, xs - 0.5, xs + 0.5, 0.6, 0.85, zh - 3.0, zh + 3.0, "lockwhite")
    box(mb, xs - 0.3, xs + 0.3, 0.35, 0.6, zh - 1.5, zh + 1.5, "lockwhite")
    return mb, dict(FW=FW, FH=FH, agw=agw, agh=agh, vgw=FW / 2 - 3.5625, vgh=FH - 6.875)

# ======================================================================
#  ADA grab bar
# ======================================================================
def grab_bar(L):
    mb = MB(); r = 0.75; clr = 1.5; yb = clr + r; R = 1.5
    path = [(-L / 2, 0.06, 0), (-L / 2, yb - R, 0)]
    for k in range(1, 12):
        a = math.radians(180 - 90 * k / 12)
        path.append((-L / 2 + R + R * math.cos(a), yb - R + R * math.sin(a), 0))
    path += [(-L / 2 + R, yb, 0), (L / 2 - R, yb, 0)]
    for k in range(1, 12):
        a = math.radians(90 - 90 * k / 12)
        path.append((L / 2 - R + R * math.cos(a), yb - R + R * math.sin(a), 0))
    path += [(L / 2, yb - R, 0), (L / 2, 0.06, 0)]
    sweep(mb, path, circ_sec(r, 32), "ss")
    for x in (-L / 2, L / 2):
        cyl(mb, (x, 0, 0), (0, 1, 0), 1.5625, 0.0, 0.125, 48, "ss")          # 3-1/8 in 11-ga flange plate
        lathe(mb, [(0.78, 0.0), (1.625, 0.0), (1.625, 0.15), (1.52, 0.38), (1.25, 0.56), (0.95, 0.625), (0.78, 0.625)],
              (x, 0, 0), (0, 1, 0), 48, "ss", closed=True)                     # 3-1/4 in snap cover, 5/8 in deep
    return mb, dict(L=L, OD=2 * r, clr=clr, proj=clr + 2 * r)

# ======================================================================
#  Output
# ======================================================================
def entry(slug, name, family, standard, key, keywords, summary, specs, o, sources, reference, orbit="200deg 75deg auto"):
    return {"slug": slug, "name": name, "family": family, "standard": standard, "category": "Building",
            "key": key, "keywords": keywords, "summary": summary, "specs": specs, "tris": G['tri_count'](o),
            "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": orbit,
            "sources": sources, "reference": reference}

def out(o, slug, elev=24, azim=-35, flip=True):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    sc = o.scale.copy(); rot = o.rotation_euler.copy()
    if flip: o.rotation_euler.z = math.pi
    bpy.context.view_layer.update()
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    ctr = sum(bb, Vector()) / 8; rad = max((v - ctr).length for v in bb)
    k = max(1.0, rad / 0.12); o.scale = sc / k
    bpy.context.view_layer.update()
    try:
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=elev, azim=azim)
        if HIRES and slug in ("openings-window-dh-36x48", "openings-int-door-6panel-36x80", "openings-window-casement-36x48", "openings-ext-door-6panel-36x80", "openings-window-slider-48x24", "openings-patio-slider-60x80"):
            G['frame_and_render'](o, os.path.join(ROOT, "generators", "logs", "openings_hr_" + slug + ".jpg"), elev=elev, azim=azim, res=(1920, 1440), samples=32)
    finally:
        o.scale = sc; o.rotation_euler = rot

NM = {}
def build(mb, slug):
    o, nm = make_obj(mb, slug); NM[slug] = nm; return o

def jobs():
    J = []
    for style in ("flush", "6panel"):
        for W in (24, 28, 30, 32, 36):
            slug = f"openings-int-door-{style}-{W}x80"
            def f(W=W, style=style, slug=slug):
                mb, i = interior_door(W, style); o = build(mb, slug); out(o, slug)
                sty = "flush hollow-core" if style == "flush" else "six-panel moulded hollow-core"
                sp = [["Slab", f"{W} × 80 × 1-3/8 in ({sty})"],
                      ["Unit (outside of jambs)", f"{fin(i['UW'])} × {fin(i['UH'])} in"],
                      ["Rough opening", f"{W + 2} × 82-1/4 in"],
                      ["Jamb", "4-9/16 in split jamb (2x4 wall + 1/2 in drywall), 5/8 in stock"],
                      ["Stop", "7/16 × 1-1/4 in colonial, mitred"],
                      ["Casing", "2-1/4 × 11/16 in colonial, both faces, 3/16 in reveal"],
                      ["Hinges", "3 × 3-1/2 in butts — top 7 in from top, bottom 11 in from bottom, middle centred"],
                      ["Lever", "Passage lever at 36 in AFF, 2-3/8 in backset, 2-1/8 in bore (covered by rose)"],
                      ["Clearances", "1/8 in sides and top, 7/8 in under slab"],
                      ["Handing", "Left-hand (hinges left, viewed from push side)"],
                      ["Origin", "Floor, centre of opening, wall centreline; door swings to +Y"]]
                if style == "6panel":
                    _, pw, st = door_slab_panels(W)
                    sp.insert(1, ["Panels", f"2 × {fin(pw)} in wide columns, 3-3/4 in centre stile, {fin(st)} in outer stiles"])
                    srcs = [SRC["trimlite"], SRC["thd_ro"], SRC["bc6p"]]
                    ref = ("Unit size, hinge size and backset from the Trimlite 36x80 listing; rough opening and jamb width from the prehung "
                           "install guide; panel widths and stiles from the BC Millwork 6'8\" six-panel table; rail heights proportioned to "
                           "published rail sizes (bottom rail 9-1/2 in, lock rail 6-3/4 in); hinge spacing per EngineerFix/Allegion.")
                else:
                    srcs = [SRC["trimlite"], SRC["thd_ro"], SRC["hinge"]]
                    ref = ("Unit size, hinge size and backset from the Trimlite 36x80 listing (unit = slab + 1-1/2 in wide); rough opening "
                           "(door + 2 in / + 2-1/4 in) and 4-9/16 in jamb from the prehung install guide; hinge placement per EngineerFix.")
                return entry(slug, f"{W} × 80 in pre-hung interior door — {'flush' if style == 'flush' else 'six-panel'}",
                             "Interior pre-hung doors", "US stock sizes (2068–3068), 1-3/8 in slab",
                             f"{W}×80×1-3/8 in slab · unit {fin(i['UW'])}×81-5/8 · RO {W + 2}×82-1/4 in",
                             f"prehung interior door {W} inch {W}x80 {'flush slab hollow core' if style == 'flush' else 'six panel 6-panel colonist moulded'} split jamb casing hinges lever {W // 12}{W % 12}68",
                             f"A {W} in × 80 in {sty} interior door pre-hung in a 4-9/16 in split jamb with colonial stop and 2-1/4 in casing on both faces. "
                             "Three 3-1/2 in butt hinges and a generic passage lever at 36 in with 2-3/8 in backset; primed white finish, no brand.",
                             sp, o, srcs, ref, orbit="200deg 80deg auto")
            J.append((slug, f))
    slug = "openings-ext-door-6panel-36x80"
    def fe(slug=slug):
        mb, i = exterior_door(); o = build(mb, slug); out(o, slug, flip=False)
        return entry(slug, "36 × 80 in pre-hung exterior door — six-panel steel", "Exterior pre-hung doors",
                     "US 3068 entry door, 1-3/4 in slab",
                     "36×80×1-3/4 in steel slab · unit 37-1/2×81-5/8 · RO 38-1/4×82 in",
                     "exterior entry door steel six panel 6-panel prehung 36x80 3068 inswing brickmould sill deadbolt",
                     "Inswing six-panel embossed steel entry door, 1-3/4 in thick, pre-hung in a 4-9/16 in rabbeted wood frame with "
                     "compression weatherstrip, sloped aluminium sill with adjustable threshold cap, and brickmould on the exterior. "
                     "Three 4 in hinges, generic lever at 36 in plus deadbolt 5-1/2 in above, 2-3/4 in backset.",
                     [["Slab", "36 × 80 × 1-3/4 in steel skins, six embossed panels"], ["Unit (outside of frame)", f"{fin(i['UW'])} × {fin(i['UH'])} in"],
                      ["Rough opening", "38-1/4 × 82 in"], ["Frame", "4-9/16 in jamb, rabbeted stop with weatherstrip"],
                      ["Sill", "Sloped aluminium with drip nose, adjustable oak threshold cap, door sweep"],
                      ["Exterior trim", "Brickmould 2 × 1-1/4 in"], ["Hinges", "3 × 4 in butts (inswing)"],
                      ["Lockset", "Lever at 36 in + deadbolt at 41-1/2 in AFF, 2-3/4 in backset"],
                      ["Origin", "Rough sill, centre of opening, wall centreline; swings in (+Y)"]],
                     o, [SRC["mastercraft"], SRC["masonite_ext"], SRC["allegion"]],
                     "Slab thickness, rough opening, frame width and backset from the steel six-panel door data sheet; actual unit size "
                     "37-1/2 × 81-5/8 in from the 36x80 inswing steel listing; hinge spacing per Allegion (centre hinge equally spaced).",
                     orbit="20deg 80deg auto")
    J.append((slug, fe))
    slug = "openings-patio-slider-60x80"
    def fp(slug=slug):
        mb, i = patio_door(); o = build(mb, slug); out(o, slug)
        return entry(slug, "60 × 80 in vinyl sliding patio door (XO)", "Sliding patio doors", "US 5-0/6-8 vinyl sliding door",
                     "Frame 59-1/2×79-1/2×4-1/2 in · 2 panels · 3/4 in IG",
                     "sliding patio door 60x80 5068 vinyl glass slider xo tempered insulated glass",
                     "Two-panel vinyl sliding patio door: interior sliding panel (X) and exterior fixed panel (O) in a 4-1/2 in welded "
                     "frame with nail fin and aluminium roller tracks, tempered insulating glass, and a generic D-pull handle set. Screen not modelled.",
                     [["Frame", "59-1/2 × 79-1/2 in, 4-1/2 in deep"], ["Configuration", "XO viewed from exterior (sliding panel interior track)"],
                      ["Actual glass (per panel)", f"{fin(i['agw'])} × {fin(i['agh'])} in"],
                      ["Visible glass (per panel)", f"{fin(i['vgw'])} × {fin(i['vgh'])} in"],
                      ["Glazing", "3/4 in insulating glass, 4 mm tempered lites"], ["Handle", "Generic, centred at 36 in"],
                      ["Origin", "Bottom centre of opening, nail-fin (sheathing) plane"]],
                     o, [SRC["pella_spd"], SRC["jw_spd"]],
                     "Frame size, frame depth and glass formulas (AGW = FW/2 − 2-9/16, AGH = FH − 5-7/8) from the vinyl sliding door ADM; "
                     "59-1/2 × 79-1/2 in actual size confirmed by the 60x80 retail listing.")
    J.append((slug, fp))
    for (N, M) in ((24, 36), (24, 48), (30, 48), (36, 48), (36, 60)):
        slug = f"openings-window-dh-{N}x{M}"
        def fw(N=N, M=M, slug=slug):
            mb, i = dh_window(N, M); o = build(mb, slug); out(o, slug)
            return entry(slug, f"{N} × {M} in vinyl double-hung window", "Vinyl double-hung windows", "US new-construction vinyl window, nail fin",
                         f"RO {N}×{M} · frame {fin(i['FW'])}×{fin(i['FH'])}×3-1/4 in",
                         f"double hung window vinyl {N}x{M} {N}{M} nail fin sash lock insulated glass",
                         f"White vinyl double-hung window for a {N} × {M} in rough opening: 3-1/4 in welded frame with nail fin, two sliding sashes "
                         f"with 3/4 in insulating glass, {i['locks']} cam sash lock{'s' if i['locks'] > 1 else ''}, tilt latches and a lift rail.",
                         [["Rough opening", f"{N} × {M} in"], ["Frame", f"{fin(i['FW'])} × {fin(i['FH'])} in, 3-1/4 in deep"],
                          ["Nail fin", "1-1/4 in, 1-3/8 in back from the exterior face"],
                          ["Actual glass (per sash)", f"{fin(i['agw'])} × {fin(i['agh'])} in"],
                          ["Visible glass (per sash)", f"{fin(i['vgw'])} × {fin(i['vgh'])} in"],
                          ["Glazing", "3/4 in IG, 2.5 mm annealed lites"], ["Locks", f"{i['locks']} cam lock(s) on meeting rail"],
                          ["Origin", "Bottom centre of rough opening, sheathing plane (fin); interior +Y"]],
                         o, [SRC["pella_dh"], SRC["jw_dh"]],
                         "Frame = RO − 1/2 in (actual 23-1/2 × 35-1/2 for a 24 × 36 RO); 3-1/4 in frame, fin position and glass formulas "
                         "(AGW = FW − 5-1/4, AGH = FH/2 − 3, VGW = FW − 6-1/4, VGH = FH/2 − 4) from the vinyl double-hung ADM.")
        J.append((slug, fw))
    slug = "openings-window-casement-36x48"
    def fc(slug=slug):
        mb, i = casement_window(); o = build(mb, slug); out(o, slug)
        return entry(slug, "36 × 48 in vinyl casement window", "Vinyl casement windows", "US new-construction vinyl window, nail fin",
                     "RO 36×48 · frame 35-1/2×47-1/2×3-1/4 in",
                     "casement window vinyl 36x48 3040 crank operator nail fin insulated glass",
                     "White vinyl casement window for a 36 × 48 in rough opening: 3-1/4 in frame with nail fin, single outswing sash with 3/4 in "
                     "insulating glass, roto operator with folding crank on the interior sill and a lock handle on the latch jamb.",
                     [["Rough opening", "36 × 48 in"], ["Frame", "35-1/2 × 47-1/2 in, 3-1/4 in deep"],
                      ["Visible glass", f"{fin(i['vgw'])} × {fin(i['vgh'])} in"], ["Glazing", "3/4 in IG"],
                      ["Hardware", "Roto operator + folding crank, single lever lock"],
                      ["Origin", "Bottom centre of rough opening, sheathing plane (fin); interior +Y"]],
                     o, [SRC["pella_cm"], SRC["jw_guide"], SRC["pella_dh"]],
                     "Frame size and 3-1/4 in jamb from the 29-1/2 × 47-1/2 × 3-1/4 in casement listing (frame = RO − 1/2 in); "
                     "rough-opening practice from the JELD-WEN sizing guide; sightlines matched to the same 3-1/4 in vinyl frame family.")
    J.append((slug, fc))
    slug = "openings-window-slider-48x24"
    def fs(slug=slug):
        mb, i = slider_window(); o = build(mb, slug); out(o, slug)
        return entry(slug, "48 × 24 in vinyl sliding window (XO)", "Vinyl sliding windows", "US new-construction vinyl window, nail fin",
                     "RO 48×24 · frame 47-1/2×23-1/2×2-11/16 in",
                     "sliding window slider vinyl 48x24 4020 xo horizontal slider nail fin",
                     "White vinyl horizontal sliding window for a 48 × 24 in rough opening: 2-11/16 in frame with nail fin, one sliding and one "
                     "fixed sash with 3/4 in insulating glass, latch on the interlock and a finger pull.",
                     [["Rough opening", "48 × 24 in"], ["Frame", "47-1/2 × 23-1/2 in, 2-11/16 in deep"],
                      ["Actual glass (per sash)", f"{fin(i['agw'])} × {fin(i['agh'])} in"],
                      ["Visible glass (per sash)", f"{fin(i['vgw'])} × {fin(i['vgh'])} in"],
                      ["Configuration", "XO viewed from exterior"], ["Origin", "Bottom centre of rough opening, sheathing plane (fin); interior +Y"]],
                     o, [SRC["pella_sw"]],
                     "Frame size (4-0/2-0 = 47-1/2 × 23-1/2), 2-11/16 in frame depth, RO = frame + 1/2 in and glass formulas "
                     "(AGW = FW/2 − 2-1/4, AGH = FH − 4-5/16, VG = AG − 1-3/16 / − 1-1/4) from the vinyl sliding window ADM.")
    J.append((slug, fs))
    for L in (18, 24, 36, 42):
        slug = f"openings-grab-bar-{L}"
        def fg(L=L, slug=slug):
            mb, i = grab_bar(L); o = build(mb, slug); out(o, slug, elev=22, azim=-30)
            return entry(slug, f"{L} in ADA grab bar (Ø1-1/2 in)", "ADA grab bars", "2010 ADA Standards §609",
                         f"{L} in c/c flanges · Ø1-1/2 in · 1-1/2 in wall clearance",
                         f"grab bar ada {L} inch stainless 1-1/2 diameter bathroom toilet shower safety rail concealed flange",
                         f"Straight {L} in grab bar: Ø1-1/2 in 18-ga satin stainless tube with return bends to concealed 3-1/8 in flanges and "
                         "snap-on covers, giving the ADA-required 1-1/2 in clearance to the wall.",
                         [["Nominal length", f"{L} in (flange centre to centre)"], ["Overall length", f"{fin(L + 3.25)} in incl. flange covers"],
                          ["Tube", "Ø1-1/2 in OD, 18 ga (0.048 in) Type 304, satin"], ["Wall clearance", "1-1/2 in (ADA 609.3)"],
                          ["Projection from wall", f"{fin(i['proj'])} in"], ["Flanges", "3-1/8 in 11-ga plate + 3-1/4 in × 5/8 in snap cover"],
                          ["Mounting height", "33–36 in AFF to top of gripping surface (ADA 609.4)"],
                          ["Origin", "Wall face, bar centre, tube centreline"]],
                         o, [SRC["ada609"], SRC["bobrick"], SRC["b6806"]],
                         "Diameter range, 1-1/2 in clearance and mounting height from ADA §609; flange plate, snap cover and tube gauge from "
                         "commercial concealed-mount grab bar data; nominal length excludes flanges per the 1-1/2 in bar listing.",
                         orbit="200deg 70deg auto")
        J.append((slug, fg))
    return J

def main():
    t0 = time.time(); G['gpu_setup']()
    entries = []; errs = []
    catp = os.path.join(ROOT, "catalog", NAME + ".json")
    old = {}
    if ONLY and os.path.exists(catp):
        old = {e["slug"]: e for e in json.load(open(catp, encoding="utf-8"))}
    for slug, f in jobs():
        if ONLY and slug not in ONLY:
            if slug in old: entries.append(old[slug])
            continue
        try:
            G['clear_scene_objects']()
            entries.append(f()); print("OK", slug, flush=True)
        except Exception:
            errs.append(slug + ": " + traceback.format_exc()); print(errs[-1], flush=True)
    G['save_catalog'](NAME, entries)
    return {"n": len(entries), "errors": errs, "secs": round(time.time() - t0, 1), "nonmanifold": NM,
            "tris": {e["slug"]: e["tris"] for e in entries}}

try:
    info = main()
except Exception:
    info = {"fatal": traceback.format_exc()}
G['mark_done'](NAME, info)
