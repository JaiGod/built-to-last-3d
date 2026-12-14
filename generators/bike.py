"""Built to Last - Bicycle family generator (tyres on rims, valves, chains, BB cup, QR skewers, handlebars).
Run:  blender -b generators/studio.blend --python generators/bike.py
All geometry is built in millimetres and scaled to metres at the end (1 unit = 1 m).
Dimensions come from ISO 5775 / ETRTO sizing (via Sheldon Brown, Park Tool), ISO 9633 cycle-chain tables,
BSA 1.370"x24 TPI bottom-bracket thread, DT Swiss 5 mm QR data and published handlebar diameter standards.
Values that no standard fixes (nut shapes, lever shape, rim wall thicknesses) are labelled "typical" in the catalog.
"""
import os, sys, math, json, time, traceback
import bpy, bmesh
from mathutils import Vector, Matrix

ROOT = os.environ.get("BTL_ROOT", r"C:\Users\jaine\OneDrive\built-to-last-3d")
NAME = "bike"
ONLY = os.environ.get("BIKE_ONLY", "")
TAU = 2 * math.pi
IN = 25.4
MM = 0.001
G = {}

# ----------------------------------------------------------------------------------------------
# sources (all opened this session)
SRC = {
    "sheldon_tire": {"label": "Sheldon Brown - Tire sizing (ISO/ETRTO bead seat diameters)", "url": "https://www.sheldonbrown.com/tire-sizing.html"},
    "park_fit": {"label": "Park Tool - Tire, wheel and inner tube fit standards", "url": "https://www.parktool.com/en-us/blog/repair-help/tire-wheel-and-inner-tube-fit-standards"},
    "conti_etrto": {"label": "Continental - Tire/rim combinations per ETRTO", "url": "https://www.continental-tires.com/tire-knowledge/tire-rim-combinations-etrto-standards/"},
    "presta": {"label": "Wikipedia - Presta valve (6 mm stem, 6V1 body, 5V2 tip)", "url": "https://en.wikipedia.org/wiki/Presta_valve"},
    "schrader": {"label": "Wikipedia - Schrader valve (8 mm stem)", "url": "https://en.wikipedia.org/wiki/Schrader_valve"},
    "valvethread": {"label": "Threading Tools Guide - bicycle valve threads (Schrader 7.7 mm x 32, Presta rim bore 6.5 mm)", "url": "https://threadingtoolsguide.com/en/?p=8799"},
    "iso9633": {"label": "ISO 9633:2001 Cycle chains - Table 1 (081 C / 082 C)", "url": "https://cdn.standards.iteh.ai/samples/23532/453a19f1116949d1932b9444b8c54516/ISO-9633-2001.pdf"},
    "iwis081": {"label": "iwis - roller chain 081 data sheet", "url": "https://iwis.com/en-en/print-product/3349"},
    "gremlin_chain": {"label": "BikeGremlin - Bicycle drive chain dimension standards", "url": "https://bike.bikegremlin.com/3555/bicycle-drive-chain-dimension-standards/"},
    "sheldon_bb": {"label": "Sheldon Brown - Threaded bottom bracket crib sheet (BSA 1.370\" x 24 tpi)", "url": "https://www.sheldonbrown.com/cribsheet-bottombrackets.html"},
    "wheels_bsa": {"label": "Wheels Manufacturing - BSA tech (68/73 mm shells, LH drive-side cup)", "url": "https://wheelsmfg.com/bsa-tech"},
    "park_bbt9": {"label": "Park Tool BBT-9 - 16-notch external cups, 44-45 mm / 42.7 mm", "url": "https://www.parktool.com/en-us/product/bottom-bracket-tool-bbt-9"},
    "mr2437": {"label": "Enduro MR 2437 external BB bearing 24 x 37 x 7 mm", "url": "https://99bikes.com.au/products/enduro-mr-2437-llu-llb-a5-abec-5-radial-bb-brng-24-x-37-x-7mm"},
    "dt_qr": {"label": "DT Swiss RWS 5 mm - M5 x 0.8 thread, 22 mm thread length", "url": "https://dtswiss.com/en/products/hubs-rws/rws/5-mm"},
    "riv_qr": {"label": "Rivendell - QR skewers (173 mm listed length for 135 mm spacing)", "url": "https://rivbike.com/products/quick-release-skewers-shimano"},
    "crc_qr": {"label": "Chain Reaction Cycles - Quick release buying guide (5 mm, two springs)", "url": "https://hub.chainreactioncycles.com/buying-guides/wheels-and-tyres/quick-releases-buying-guide/"},
    "sheldon_bar": {"label": "Sheldon Brown - Handlebar & stem dimension crib sheet", "url": "https://www.sheldonbrown.com/cribsheet-handlebars.html"},
    "gremlin_bar": {"label": "BikeGremlin - Bicycle handlebar dimension standards (25.4/31.8/35, 22.2 grip)", "url": "https://bike.bikegremlin.com/3784/bicycle-handlebar-dimension-standards/"},
}

# ----------------------------------------------------------------------------------------------
# generic mesh helpers
def mat(name, rgb, metal, rough):
    return G['material'](name, rgb, metal, rough)

def M_RUBBER(): return mat("BikeTyreRubber", (0.022, 0.022, 0.024), 0.0, 0.72)
def M_ALU(): return mat("BikeAluSatin", (0.78, 0.78, 0.79), 1.0, 0.30)
def M_ALU_BLACK(): return mat("BikeAluBlackAnod", (0.030, 0.030, 0.034), 0.55, 0.38)
def M_STEEL(): return mat("BikeSteelNickel", (0.70, 0.70, 0.68), 1.0, 0.26)
def M_STEEL_DARK(): return mat("BikeSteelGrey", (0.30, 0.30, 0.31), 1.0, 0.36)
def M_BRASS(): return mat("BikeValveBrass", (0.80, 0.62, 0.32), 1.0, 0.30)
def M_SEAL(): return mat("BikeSealBlack", (0.015, 0.015, 0.017), 0.0, 0.55)
def M_ALU_POL(): return mat("BikeAluPolished", (0.86, 0.86, 0.87), 1.0, 0.18)

def lathe(bm, prof, N, closed=True, th0=0.0, rmod=None):
    """Revolve profile [(a, r), ...] about Z: vertex = (r cos t, r sin t, a). r == 0 -> pole.
    rmod(i, j, r) -> r lets single rings be modulated (knurls, notches). Returns rows, face dict[(i,j)]."""
    rows = []
    for i, (a, r) in enumerate(prof):
        if r < 1e-9:
            v = bm.verts.new((0.0, 0.0, a)); rows.append([v] * N)
        else:
            row = []
            for j in range(N):
                t = th0 + TAU * j / N
                rr = rmod(i, j, r) if rmod else r
                row.append(bm.verts.new((rr * math.cos(t), rr * math.sin(t), a)))
            rows.append(row)
    faces = {}
    M = len(prof)
    for i in range(M if closed else M - 1):
        A = rows[i]; B = rows[(i + 1) % M]
        for j in range(N):
            j2 = (j + 1) % N
            q = []
            for v in (A[j], A[j2], B[j2], B[j]):
                if v not in q: q.append(v)
            if len(q) >= 3:
                faces[(i, j)] = bm.faces.new(q)
    return rows, faces

def signed_vol(faces):
    s = 0.0
    for f in faces:
        vs = [v.co for v in f.verts]
        for k in range(1, len(vs) - 1):
            s += vs[0].dot(vs[k].cross(vs[k + 1]))
    return s / 6.0

def orient(bm, faces, positive=True):
    fl = list(faces)
    if (signed_vol(fl) > 0) != positive:
        bmesh.ops.reverse_faces(bm, faces=fl)

def nonmanifold_count(bm):
    return sum(1 for e in bm.edges if not e.is_manifold)

def part_to_mesh(bm, mi, recalc=True):
    """Finish one part: optional normal recalc, set material index, return a temporary mesh."""
    if recalc:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.material_index = mi
    me = bpy.data.meshes.new("tmp_part"); bm.to_mesh(me); bm.free()
    return me

def assemble(name, parts, mats, xform=None):
    """parts: list of temp meshes (material indices already set). Returns (object, nonmanifold_edges)."""
    bm = bmesh.new()
    for me in parts:
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    if xform is not None:
        bmesh.ops.transform(bm, matrix=xform, verts=bm.verts)
    nm = nonmanifold_count(bm)
    for v in bm.verts: v.co *= MM
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    for m in mats: me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(25))
    except Exception:
        pass
    return o, nm

def boolean_diff(me_target, me_cutter):
    """Exact/manifold boolean difference using a temporary object pair; returns a new mesh."""
    ot = bpy.data.objects.new("bool_t", me_target); oc = bpy.data.objects.new("bool_c", me_cutter)
    sc = bpy.context.scene.collection; sc.objects.link(ot); sc.objects.link(oc)
    oc.hide_render = True
    md = ot.modifiers.new("cut", 'BOOLEAN'); md.operation = 'DIFFERENCE'; md.object = oc
    used = None
    for solver in ('MANIFOLD', 'EXACT'):
        try:
            md.solver = solver; used = solver; break
        except Exception:
            continue
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    res = bpy.data.meshes.new_from_object(ot.evaluated_get(dg))
    bpy.data.objects.remove(ot); bpy.data.objects.remove(oc)
    bpy.data.meshes.remove(me_target); bpy.data.meshes.remove(me_cutter)
    return res, used

def add_cyl(bm, r, z0, z1, seg, mtx):
    """Closed cylinder along local Z from z0 to z1, transformed by mtx."""
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r, radius2=r,
                                depth=(z1 - z0), matrix=mtx @ Matrix.Translation((0, 0, (z0 + z1) / 2)))
    return ret

# rotation that maps local Z (lathe axis) onto world X, local Y onto world Z (cyclic permutation)
ROT_Z_TO_X = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))

# ----------------------------------------------------------------------------------------------
# helical thread (uses btl_hardware.helix_surface; ISO 68-1 60deg form)
def threaded_rod(bm, d, P, L, N, tip_chamfer=True, top_relief=0.0, top_chamfer=False):
    """External thread surface from z=0 (tip) to z=L, both end rings open. Returns (bot_ring, top_ring)."""
    H = 0.866025 * P
    rmaj = d / 2; rmin = d / 2 - 5 * H / 8
    prof = (rmaj, rmaj, rmin, rmin)
    rtip = rmin - 0.04 * d
    def rfun(z, k):
        r = prof[k]
        if tip_chamfer: r = min(r, rtip + z)
        if top_chamfer: r = min(r, rtip + (L - z))
        if top_relief > 0 and z > L - top_relief: r = rmin
        return r
    G['helix_surface'](bm, P, 0.0, L, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    return bot, top, rmaj, rmin

def bridge(bm, A, B):
    N = len(A)
    for j in range(N):
        try: bm.faces.new((A[j], A[(j + 1) % N], B[(j + 1) % N], B[j]))
        except ValueError: pass

def cap_center(bm, ring, z):
    c = bm.verts.new((0, 0, z)); N = len(ring)
    for j in range(N):
        try: bm.faces.new((ring[j], ring[(j + 1) % N], c))
        except ValueError: pass

# ----------------------------------------------------------------------------------------------
# TYRES ON RIMS
# ETRTO width-BSD, inner rim width chosen inside the 1.45-2.0 x guideline (Sheldon Brown / Park Tool)
TYRES = [
    # slug,          title,                     W,  BSD, wi, kind,  tread,   rim,     spokes, valve
    ("bike-tyre-700x25c", "700x25c road tyre on 17C rim", 25, 622, 17, "road", "slick", "double", 32, "presta"),
    ("bike-tyre-700x28c", "700x28c road tyre on 19C rim", 28, 622, 19, "road", "slick", "double", 32, "presta"),
    ("bike-tyre-700x32c", "700x32c road/touring tyre on 19C rim", 32, 622, 19, "road", "slick", "double", 32, "presta"),
    ("bike-tyre-700x40c", "700x40c gravel tyre on 21C rim", 40, 622, 21, "road", "gravel", "double", 32, "presta"),
    ("bike-tyre-29x2_3", "29 x 2.3 MTB tyre on 30 mm rim", 58, 622, 30, "mtb", "mtb", "double", 32, "presta"),
    ("bike-tyre-27_5x2_25", "27.5 x 2.25 MTB tyre on 30 mm rim", 57, 584, 30, "mtb", "mtb", "double", 32, "presta"),
    ("bike-tyre-26x2_1", "26 x 2.1 MTB tyre on 28 mm rim", 54, 559, 28, "mtb", "mtb", "double", 32, "schrader"),
    ("bike-tyre-20x1_75", "20 x 1.75 BMX/kids tyre on 25 mm rim", 47, 406, 25, "kid", "kid", "single", 36, "schrader"),
    ("bike-tyre-16x1_95", "16 x 1.95 kids tyre on 25 mm rim", 50, 305, 25, "kid", "kid", "single", 28, "schrader"),
]
INCH_NAME = {622: "700C / 29\"", 584: "27.5\" / 650B", 559: "26\" MTB", 406: "20\"", 305: "16\""}

# knob layouts: list of (u_start, u_len, row_start, row_len); tread band rows = nt, circumferential period = per
PATTERNS = {
    "mtb": dict(per=4, nt=16, knobs=[(0, 1, 0, 3), (0, 1, 5, 2), (0, 1, 9, 2), (0, 1, 13, 3),
                                    (2, 1, 3, 2), (2, 1, 7, 2), (2, 1, 11, 2)]),
    "kid": dict(per=4, nt=12, knobs=[(0, 1, 0, 2), (0, 1, 4, 4), (0, 1, 10, 2),
                                    (2, 1, 2, 2), (2, 1, 8, 2)]),
    "gravel": dict(per=4, nt=14, knobs=[(0, 1, 2, 2), (0, 1, 6, 2), (0, 1, 10, 2),
                                       (2, 1, 0, 2), (2, 1, 4, 2), (2, 1, 8, 2), (2, 1, 12, 2)]),
}

def rim_geom(R0, wi, rim):
    """Return dict of rim dims (mm). Hook height / wall thickness are typical values, not standardised."""
    ft = 2.2 if wi <= 21 else 2.5          # hook flange thickness
    if rim == "single":
        ft = 1.8
    hh = 6.0 if rim == "double" else 5.5   # flange height above bead seat
    wd = 3.5                               # centre well depth
    sw = 3.5                               # bead-seat shelf width
    depth = 22.0 if wi <= 21 else 23.0     # total section height (double wall)
    return dict(ft=ft, hh=hh, wd=wd, sw=sw, depth=depth)

def rim_profile(R0, wi, g, rim):
    ft, hh, wd, sw = g['ft'], g['hh'], g['wd'], g['sw']
    a_in = wi / 2; a_out = wi / 2 + ft
    right = [(0.0, R0 - wd), (a_in - sw - 1.6, R0 - wd), (a_in - sw - 0.2, R0 - 0.45), (a_in - sw + 0.5, R0),
             (a_in, R0), (a_in, R0 + hh - 2.3), (a_in - 0.85, R0 + hh - 1.3), (a_in - 0.75, R0 + hh - 0.55),
             (a_in + 0.15, R0 + hh), (a_out - 0.55, R0 + hh)]
    # rounded outer top corner
    for k in range(1, 3):
        t = k / 3 * math.pi / 2
        right.append((a_out - 0.55 + 0.55 * math.sin(t), R0 + hh - 0.55 + 0.55 * math.cos(t)))
    if rim == "double":
        Rb = R0 + hh - g['depth']
        bc = 4.5
        right.append((a_out, R0 - 4.0))
        right.append((a_out - 0.6, Rb + bc))           # slight taper toward the spoke bed
        cx = a_out - 0.6 - bc; cz = Rb + bc
        for k in range(1, 4):
            t = k / 4 * math.pi / 2
            right.append((cx + bc * math.cos(t), cz - bc * math.sin(t)))
        right.append((cx, Rb))
        right.append((0.0, Rb))
        g['Rb'] = Rb
    else:
        ts = 1.8
        right.append((a_out, R0 - 1.2))
        right.append((a_out - 0.9, R0 - 2.6))
        right.append((a_in - sw - 1.6 + 0.9, R0 - wd - ts))
        right.append((0.0, R0 - wd - ts))
        g['Rb'] = R0 - wd - ts
    left = [(-a, r) for (a, r) in reversed(right[1:-1])]
    return right + left

def cavity_profile(R0, wi, g):
    a = wi / 2 + g['ft'] - 1.3
    r0 = g['Rb'] + 2.0; r1 = R0 - g['wd'] - 1.2
    if r1 - r0 < 3.0: return None
    c = 1.4
    pts = []
    corners = [(a - c, r1 - c, 0), (-(a - c), r1 - c, 90), (-(a - c), r0 + c, 180), (a - c, r0 + c, 270)]
    for (ca, cr, start) in corners:
        for k in range(3):
            t = math.radians(start + 90 * k / 2)
            pts.append((ca + c * math.cos(t), cr + c * math.sin(t)))
    return pts  # counter-clockwise in (a, r)

def build_rim(R0, wi, rim, Nrim, spokes, valve):
    g = rim_geom(R0, wi, rim)
    bm = bmesh.new()
    prof = rim_profile(R0, wi, g, rim)
    _, fo = lathe(bm, prof, Nrim, closed=True)
    orient(bm, fo.values(), True)
    cav = cavity_profile(R0, wi, g) if rim == "double" else None
    if cav:
        _, fc = lathe(bm, cav, Nrim, closed=True)
        orient(bm, fc.values(), False)     # void: normals point into the cavity
    me_rim = bpy.data.meshes.new("rim"); bm.to_mesh(me_rim); bm.free()
    # cutters: spoke holes in the spoke bed (alternately offset), one valve hole through both walls
    bc = bmesh.new()
    Rb = g['Rb']
    hole_r = 2.25                       # nipple hole (typical 4.5 mm)
    vr = 3.25 if valve == "presta" else 4.25   # 6.5 mm Presta / 8.5 mm Schrader rim bore
    off = 1.6 if rim == "double" else 0.0
    for k in range(spokes):
        th = TAU * k / spokes
        m = Matrix.Rotation(th, 4, 'Z') @ Matrix.Translation((0, 0, off * (1 if k % 2 else -1))) @ Matrix.Rotation(math.pi / 2, 4, 'Y')
        # cylinder local Z -> radial X; span r from Rb-3 to Rb+wall+1
        z1 = (Rb + 3.2) if rim == "double" else (R0 - g['wd'] + 1.0)
        add_cyl(bc, hole_r, Rb - 3.0, z1, 16, m)
    th = TAU * 0.5 / spokes
    m = Matrix.Rotation(th, 4, 'Z') @ Matrix.Rotation(math.pi / 2, 4, 'Y')
    add_cyl(bc, vr, Rb - 3.0, R0 + 0.5, 20, m)
    me_cut = bpy.data.meshes.new("cut"); bc.to_mesh(me_cut); bc.free()
    res, solver = boolean_diff(me_rim, me_cut)
    g['solver'] = solver; g['hole_r'] = hole_r; g['valve_r'] = vr
    return res, g

def ellipse_tire(R0, W, H, wi, g, t, bw):
    a = W / 2
    Pa = wi / 2 + g['ft'] + 0.4; Pr = R0 + g['hh'] + 0.3
    D = R0 + H - Pr
    k = 1 - (Pa / a) ** 2
    b = D / (1 + math.sqrt(k))
    rc = R0 + H - b
    phiP = math.pi - math.asin(Pa / a)
    return a, b, rc, phiP

def build_tyre(slug, W, BSD, wi, tread, rim, N):
    R0 = BSD / 2
    g = rim_geom(R0, wi, rim)
    pat = PATTERNS.get(tread)
    kh = {"mtb": 3.2 if W >= 58 else 3.0, "kid": 2.2, "gravel": 1.2}.get(tread, 0.0)
    H = W - 0.6 * kh                          # casing height; knobs bring the tread to ~R0 + W
    t = 2.2 if tread in ("slick",) else (2.6 if tread == "gravel" else 3.4)   # casing + tread thickness
    bw = 3.0 if W <= 32 else 4.0
    a, b, rc, phiP = ellipse_tire(R0, W, H, wi, g, t, bw)
    phiT = {"slick": 0.85, "gravel": 0.95, "mtb": 1.12, "kid": 1.05}[tread]
    nt = pat['nt'] if pat else 14
    ns = 4
    pts = []
    # right bead (toe -> heel -> up the hook wall)
    pts += [(wi / 2 - bw, R0 + 0.05), (wi / 2 - 0.15, R0 + 0.05), (wi / 2 - 0.15, R0 + g['hh'] - 2.6)]
    def E(phi): return (a * math.sin(phi), rc + b * math.cos(phi))
    for i in range(ns): pts.append(E(phiP + (phiT - phiP) * i / ns))
    t_start = len(pts)
    for i in range(nt): pts.append(E(phiT - 2 * phiT * i / nt))
    t_end = len(pts)
    for i in range(ns + 1): pts.append(E(-phiT + (phiT - phiP) * i / ns))
    pts += [(-(wi / 2 - 0.15), R0 + g['hh'] - 2.6), (-(wi / 2 - 0.15), R0 + 0.05), (-(wi / 2 - bw), R0 + 0.05)]
    # inner casing (concentric ellipse) from left toe up over to right toe
    ai, bi = a - t, b - t
    xq = wi / 2 - bw
    phiQ = math.pi - math.asin(min(0.99, xq / ai))
    rq = rc + bi * math.cos(phiQ)
    if rq < R0 + 1.0:
        rq = R0 + 1.0
    ni = 6
    pts.append((-xq, (R0 + 0.05 + rq) / 2))
    for i in range(ni + 1):
        phi = -phiQ + 2 * phiQ * i / ni
        x, r = ai * math.sin(phi), rc + bi * math.cos(phi)
        if i in (0, ni): r = max(r, rq)
        pts.append((x, r))
    pts.append((xq, (R0 + 0.05 + rq) / 2))
    bm = bmesh.new()
    rows, faces = lathe(bm, pts, N, closed=True, th0=0.0)
    orient(bm, faces.values(), True)
    knobs = 0
    if pat:
        per = pat['per']
        bm.normal_update()
        for j0 in range(0, N, per):
            for (u0, ul, r0_, rl) in pat['knobs']:
                region = []
                for du in range(ul):
                    for dr in range(rl):
                        f = faces.get((t_start + r0_ + dr, (j0 + u0 + du) % N))
                        if f is not None: region.append(f)
                if not region: continue
                nrm = Vector()
                for f in region: nrm += f.normal
                nrm.normalize()
                ret = bmesh.ops.extrude_face_region(bm, geom=region)
                bmesh.ops.delete(bm, geom=region, context='FACES')
                nv = [e for e in ret['geom'] if isinstance(e, bmesh.types.BMVert)]
                cen = sum((v.co for v in nv), Vector()) / len(nv)
                for v in nv:
                    d = v.co - cen
                    d -= nrm * d.dot(nrm)
                    v.co = cen + d * 0.86 + nrm * kh
                knobs += 1
    info = dict(a=a, b=b, rc=rc, H=H, kh=kh, knobs=knobs, OD=2 * (rc + b + kh))
    return bm, info

def job_tyre(spec):
    slug, title, W, BSD, wi, kind, tread, rim, spokes, valve = spec
    R0 = BSD / 2
    circ = math.pi * (BSD + 2 * W)
    if tread == "slick":
        N = 256
    else:
        N = int(round(circ / 6.0 / 4)) * 4
    Nrim = 128 if BSD >= 500 else 112
    me_rim, g = build_rim(R0, wi, rim, Nrim, spokes, valve)
    for p in me_rim.polygons: p.material_index = 1
    bmt, info = build_tyre(slug, W, BSD, wi, tread, rim, N)
    me_t = part_to_mesh(bmt, 0, recalc=True)
    rim_mat = M_ALU() if kind in ("road", "kid") else M_ALU_BLACK()
    # wheel axis local Z -> world X, upright wheel
    o, nm = assemble(slug, [me_t, me_rim], [M_RUBBER(), rim_mat], xform=ROT_Z_TO_X)
    OD = info['OD']
    infl = f"{W}-{BSD}"
    trd = {"slick": "slick (no tread pattern, as on most road tyres)", "gravel": "low, closely spaced gravel knobs",
           "mtb": "alternating centre / transition / shoulder knobs", "kid": "block knobs"}[tread]
    specs = [["ISO / ETRTO size", f"{infl} ({INCH_NAME[BSD]})"], ["Bead seat diameter (BSD)", f"{BSD} mm"],
             ["Tyre section width", f"{W} mm"], ["Approx. outside diameter", f"{OD:.0f} mm (BSD + 2 x width, nominal)"],
             ["Rim inner width", f"{wi} mm hooked"], ["Rim", ("double-wall box section" if rim == "double" else "single-wall")
              + f", {g['hh']:.1f} mm hook flange (typical)"],
             ["Spoke holes", f"{spokes} x Ø{2 * g['hole_r']:.1f} mm"], ["Valve hole", f"Ø{2 * g['valve_r']:.1f} mm ({valve.capitalize()})"],
             ["Tread", trd + (f", {info['kh']:.1f} mm knobs" if info['kh'] else "")], ["Origin", "Wheel centre, axle along X"]]
    e = dict(slug=slug, name=title, family="Bicycle tyres on rims", standard="ISO 5775 / ETRTO " + infl, category="Bicycle",
             key=f"ETRTO {infl} · BSD {BSD} mm · rim {wi} mm inner · ~{OD:.0f} mm OD",
             keywords=f"bicycle tire tyre rim wheel etrto {infl} {BSD} bsd {INCH_NAME[BSD]} {tread} {kind} clincher",
             summary=f"{title}: a clincher tyre seated on a hooked {('double-wall' if rim == 'double' else 'single-wall')} aluminium rim. "
                     f"Bead seat diameter {BSD} mm per ISO 5775; inner rim width {wi} mm keeps the tyre within the 1.45-2x width guideline. "
                     f"Rim has {spokes} drilled spoke holes and a {valve.capitalize()} valve hole; spokes, hub and tube are not modelled. Generic {trd} tread, no branding.",
             specs=specs, sources=[SRC["sheldon_tire"], SRC["park_fit"], SRC["conti_etrto"]],
             reference="BSD from ISO 5775 (Sheldon Brown table); outside radius = rim radius + tyre width (Sheldon Brown); "
                       "rim width from the 1.45-2.0 x guideline; valve bores 6.5 / 8.5 mm. Hook height, wall thickness and tread layout are typical, not standardised.",
             orbit="-35deg 75deg auto")
    return o, nm, e, dict(N=N, Nrim=Nrim, solver=g['solver'], knobs=info['knobs'], OD=round(OD, 1)), \
        dict(rest="upright", elev=26, azim=-52)

# ----------------------------------------------------------------------------------------------
# VALVE STEMS
def build_valve(kind):
    parts = []
    N = 40 if kind == "presta" else 48
    # rubber tube patch + collar (base of an inner tube), z = 0 bottom
    bm = bmesh.new()
    if kind == "presta":
        prof = [(0, 0), (0, 8.5), (0.5, 9.5), (1.3, 9.2), (1.7, 5.2), (2.4, 4.4), (6.5, 4.0), (7.0, 3.6), (7.0, 0)]
    else:
        prof = [(0, 0), (0, 10.5), (0.5, 11.5), (1.3, 11.2), (1.8, 6.6), (2.6, 5.6), (10.0, 5.0), (10.6, 4.4), (10.6, 0)]
    _, f = lathe(bm, [(a, r) for (a, r) in prof], N, closed=False)
    parts.append(part_to_mesh(bm, 0))
    info = {}
    if kind == "presta":
        # body: 6V1 (6 x 0.8) thread, z 2 .. 44 ; 5V2 tip thread (5.2 x 1.058) z 44 .. 49.5; plunger + lock nut
        bm = bmesh.new()
        z0, L = 2.0, 42.0
        bot, top, rmaj, rmin = threaded_rod(bm, 6.0, 0.8, L, N, tip_chamfer=True, top_chamfer=True)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, z0))
        bm.faces.new(list(reversed(bot)))
        # top of body: shoulder in to 5.2 tip thread is a separate shell; close the body flat
        last = G['add_rings'](bm, top, [lambda j: (rmin - 0.1, z0 + L + 0.3)], N, close_center=z0 + L + 0.3)
        parts.append(part_to_mesh(bm, 1))
        bm = bmesh.new()
        Lt = 5.5
        bot, top, rmaj2, rmin2 = threaded_rod(bm, 5.2, 1.058, Lt, N, tip_chamfer=True, top_chamfer=True)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, z0 + L - 0.2))
        bm.faces.new(list(reversed(bot)))
        G['add_rings'](bm, top, [lambda j: (rmin2 - 0.35, z0 + L - 0.2 + Lt + 0.35), lambda j: (1.6, z0 + L - 0.2 + Lt + 0.35)], N,
                       close_center=z0 + L - 0.2 + Lt + 0.35)
        parts.append(part_to_mesh(bm, 1))
        ztop = z0 + L - 0.2 + Lt + 0.35
        # plunger (thin valve stem) with knurled lock nut and tip
        bm = bmesh.new()
        prof = [(ztop - 0.5, 0), (ztop - 0.5, 1.0), (ztop + 6.5, 1.0), (ztop + 6.9, 1.25), (ztop + 7.6, 1.25), (ztop + 7.9, 0)]
        lathe(bm, prof, 24, closed=False)
        parts.append(part_to_mesh(bm, 1))
        bm = bmesh.new()
        zn = ztop + 1.5
        prof = [(zn, 1.0), (zn, 2.0), (zn + 0.3, 2.3), (zn + 2.2, 2.3), (zn + 2.5, 2.0), (zn + 2.5, 1.0)]
        lathe(bm, prof, 48, closed=True, rmod=lambda i, j, r: r - (0.18 if (i in (2, 3) and j % 2) else 0.0))
        parts.append(part_to_mesh(bm, 1))
        # knurled rim lock nut on the 6V1 body (typical 10 mm OD x 4.5 mm)
        bm = bmesh.new()
        zr = 8.0
        prof = [(zr, rmaj - 0.05), (zr, 4.4), (zr + 0.4, 5.0), (zr + 4.1, 5.0), (zr + 4.5, 4.4), (zr + 4.5, rmaj - 0.05)]
        lathe(bm, prof, 72, closed=True, rmod=lambda i, j, r: r - (0.25 if (i in (2, 3) and j % 2) else 0.0))
        parts.append(part_to_mesh(bm, 2))
        info = dict(body="6V1 6 x 0.8", tip="5V2 5.2 x 1.058", top=round(ztop + 7.9, 1))
        mats = [M_RUBBER(), M_STEEL(), M_ALU_BLACK()]
    else:
        bm = bmesh.new()
        z0, L = 2.0, 33.0
        P = IN / 32
        bot, top, rmaj, rmin = threaded_rod(bm, 7.7, P, L, N, tip_chamfer=True, top_chamfer=True)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, z0))
        bm.faces.new(list(reversed(bot)))
        zt = z0 + L
        # top end: chamfer, mouth of the bore, core floor and central core pin (recessed)
        G['add_rings'](bm, top, [lambda j: (rmin - 0.15, zt + 0.25), lambda j: (2.65, zt + 0.25), lambda j: (2.65, zt - 4.0),
                                 lambda j: (0.65, zt - 4.0), lambda j: (0.65, zt - 0.9)], N, close_center=zt - 0.75)
        parts.append(part_to_mesh(bm, 1))
        info = dict(thread="7.7 mm x 32 tpi", top=round(zt + 0.25, 1))
        mats = [M_RUBBER(), M_BRASS()]
    return parts, mats, info

def job_valve(kind):
    parts, mats, info = build_valve(kind)
    slug = f"bike-valve-{kind}"
    o, nm = assemble(slug, parts, mats)
    if kind == "presta":
        e = dict(slug=slug, name="Presta valve stem (inner-tube valve)", family="Bicycle valves", standard="Presta / Sclaverand (6V1 body, 5V2 tip)",
                 category="Bicycle", key="Ø6 mm stem · 6V1 (6 x 0.8) body thread · 5V2 tip · 6.5 mm rim bore",
                 keywords="presta valve stem french sclaverand inner tube 6mm road bike valve lock nut",
                 summary="Presta valve as it sits on an inner tube: rubber tube patch, Ø6 mm stem with the 6V1 (6 x 0.8 mm) body thread, the 5V2 tip thread "
                         "the dust cap screws onto, the thin plunger with its knurled lock nut, and a knurled rim nut. Cap removed. Fits a 6.5 mm rim hole.",
                 specs=[["Stem diameter", "6 mm"], ["Body thread", "6V1 - 6 x 0.80 mm (helical, modelled)"], ["Tip thread", "5V2 - 5.2 x 1.058 mm (12-24 tpi)"],
                        ["Rim hole", "6.5 mm"], ["Height above tube", f"{info['top']:.0f} mm (typical 40 mm class stem)"],
                        ["Nuts", "Knurled rim nut and plunger lock nut, typical sizes"], ["Origin", "Base of the tube patch, stem along +Z"]],
                 sources=[SRC["presta"], SRC["valvethread"], SRC["park_fit"]],
                 reference="Wikipedia Presta valve: 6 mm stem, 6V1 body 6 x 0.80 mm, 5V2 tip 5.2 x 1.058 mm; Presta rim bore 6.5 mm. Nut and plunger shapes typical.",
                 orbit="20deg 70deg auto")
    else:
        e = dict(slug=slug, name="Schrader valve stem (inner-tube valve)", family="Bicycle valves", standard="Schrader / American valve (8V1)",
                 category="Bicycle", key="Ø8 mm class stem · 7.7 mm x 32 tpi thread · 8.5 mm rim bore",
                 keywords="schrader valve stem american car valve inner tube 8mm mtb bmx kids bike valve",
                 summary="Schrader valve as moulded into an inner tube: rubber tube patch and collar, brass stem with the 7.7 mm x 32 tpi external thread "
                         "(same as car valves) and the spring-loaded core pin recessed in the mouth. Cap removed. Fits an 8.5 mm rim hole.",
                 specs=[["Stem diameter", "8 mm class (7.7 mm thread major)"], ["Thread", "7.7 mm x 32 tpi (8V1), helical, modelled"],
                        ["Rim hole", "8.5 mm"], ["Height above tube", f"{info['top']:.0f} mm"], ["Core", "Recessed centre pin"],
                        ["Origin", "Base of the tube patch, stem along +Z"]],
                 sources=[SRC["schrader"], SRC["valvethread"], SRC["park_fit"]],
                 reference="Wikipedia Schrader valve: 8 mm stem; Threading Tools Guide: external thread 7.7 mm x 32; Park Tool: 8.5 mm (11/32\") rim hole.",
                 orbit="20deg 70deg auto")
    return o, nm, e, info, dict(rest="upright", elev=22, azim=-35)

# ----------------------------------------------------------------------------------------------
# CHAINS (ISO 9633 table 1)
CHAINS = {
    # p, d1 roller, b1 inner width, d2 pin, h2 inner plate, h3 outer plate, b4 pin length max, plate t
    "081": dict(p=12.7, d1=7.75, b1=3.30, d2=3.66, h2=9.9, h3=9.9, b4=10.2, t=1.0, prot=0.55),
    "082": dict(p=12.7, d1=7.75, b1=2.38, d2=3.66, h2=8.7, h3=8.7, b4=7.4, t=1.0, prot=0.40),
}

def plate_template(p, h, t, hole_r, waist):
    """Figure-8 link plate in XY (centres at x=0 and x=p), thickness along +Z from 0 to t. Returns (coords, faces)."""
    R = h / 2
    def ytop(x):
        c1 = math.sqrt(max(R * R - x * x, 0.0)); c2 = math.sqrt(max(R * R - (x - p) ** 2, 0.0))
        k = (R - waist) / (p / 2) ** 2
        par = waist + k * (x - p / 2) ** 2
        return max(c1, c2, min(par, R))
    outline = []
    nt = 18
    for i in range(nt + 1):
        x = p * i / nt; outline.append((x, ytop(x)))
    for i in range(1, 12):
        a = math.pi / 2 - math.pi * i / 12; outline.append((p + R * math.cos(a), R * math.sin(a)))
    for i in range(nt + 1):
        x = p - p * i / nt; outline.append((x, -ytop(x)))
    for i in range(1, 12):
        a = -math.pi / 2 - math.pi * i / 12; outline.append((R * math.cos(a), R * math.sin(a)))
    bm = bmesh.new()
    edges = []
    def loop(pts):
        vs = [bm.verts.new((x, y, 0)) for (x, y) in pts]
        for i in range(len(vs)): edges.append(bm.edges.new((vs[i], vs[(i + 1) % len(vs)])))
    loop(outline)
    hs = 20
    for cx in (0.0, p):
        loop([(cx + hole_r * math.cos(TAU * i / hs), hole_r * math.sin(TAU * i / hs)) for i in range(hs)])
    bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=edges)
    faces = list(bm.faces)
    ret = bmesh.ops.extrude_face_region(bm, geom=faces)
    nv = [e for e in ret['geom'] if isinstance(e, bmesh.types.BMVert)]
    for v in nv: v.co.z += t
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    coords = [tuple(v.co) for v in bm.verts]
    bm.verts.index_update()
    fl = [[v.index for v in f.verts] for f in bm.faces]
    nm = nonmanifold_count(bm)
    bm.free()
    return coords, fl, nm

def lathe_template(prof, N, closed):
    bm = bmesh.new()
    lathe(bm, prof, N, closed=closed)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    coords = [tuple(v.co) for v in bm.verts]; bm.verts.index_update()
    fl = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    return coords, fl

def stamp(bm, tmpl, mtx):
    coords, fl = tmpl[0], tmpl[1]
    vs = [bm.verts.new(mtx @ Vector(c)) for c in coords]
    for f in fl: bm.faces.new([vs[i] for i in f])

def build_chain(code, nlinks=20):
    c = CHAINS[code]
    p, d1, b1, d2, h2, h3, b4, t = c['p'], c['d1'], c['b1'], c['d2'], c['h2'], c['h3'], c['b4'], c['t']
    bush_r = 2.6
    inner = plate_template(p, h2, t, bush_r, 0.37 * h2)
    outer = plate_template(p, h3, t, d2 / 2, 0.36 * h3)
    rw = b1 - 0.12
    roller = lathe_template([(-rw / 2, bush_r + 0.05), (-rw / 2, d1 / 2 - 0.3), (-rw / 2 + 0.3, d1 / 2), (rw / 2 - 0.3, d1 / 2),
                             (rw / 2, d1 / 2 - 0.3), (rw / 2, bush_r + 0.05)], 28, True)
    bl = b1 + 2 * t
    bush = lathe_template([(-bl / 2, 3.69 / 2), (-bl / 2, bush_r), (bl / 2, bush_r), (bl / 2, 3.69 / 2)], 20, True)
    y_out = b1 / 2 + t + 0.05            # inner face of outer plate
    pl = 2 * (y_out + t + c['prot'])      # pin length
    pr = d2 / 2
    pin = lathe_template([(-pl / 2, 0), (-pl / 2, pr * 0.72), (-pl / 2 + 0.25, pr * 1.04), (-pl / 2 + 0.55, pr),
                          (pl / 2 - 0.55, pr), (pl / 2 - 0.25, pr * 1.04), (pl / 2, pr * 0.72), (pl / 2, 0)], 20, False)
    # templates built along Z (pins/rollers) or in XY with thickness on Z (plates) -> world: chain along X, pins along Y
    RX = Matrix.Rotation(-math.pi / 2, 4, 'X')    # local Z -> world +Y, local Y -> world Z
    bmP = bmesh.new(); bmI = bmesh.new(); bmR = bmesh.new()
    n_in = nlinks // 2; n_out = nlinks - n_in
    for i in range(n_in):
        x0 = 2 * i * p
        for side in (-1, 1):
            y0 = (b1 / 2) if side > 0 else (-b1 / 2 - t)
            stamp(bmI, inner, Matrix.Translation((x0, y0, 0)) @ RX)
        for k in (0, 1):
            stamp(bmR, roller, Matrix.Translation((x0 + k * p, 0, 0)) @ RX)
            stamp(bmI, bush, Matrix.Translation((x0 + k * p, 0, 0)) @ RX)
    for i in range(n_out):
        x0 = (2 * i + 1) * p
        for side in (-1, 1):
            y0 = y_out if side > 0 else (-y_out - t)
            stamp(bmP, outer, Matrix.Translation((x0, y0, 0)) @ RX)
        for k in (0, 1):
            stamp(bmP, pin, Matrix.Translation((x0 + k * p, 0, 0)) @ RX)
    # RX maps template +Z thickness to +Y?  Rotation(-90,X): (x,y,z)->(x, z, -y)  => thickness z -> +Y, plate y -> -Z (symmetric)
    parts = []
    if code == "081":
        parts = [part_to_mesh(bmP, 0, False), part_to_mesh(bmI, 0, False), part_to_mesh(bmR, 0, False)]
        mats = [M_STEEL()]
    else:
        parts = [part_to_mesh(bmP, 0, False), part_to_mesh(bmI, 1, False), part_to_mesh(bmR, 1, False)]
        mats = [M_STEEL(), M_STEEL_DARK()]
    return parts, mats, dict(pin_len=round(pl, 2), inner_link_w=round(b1 + 2 * t, 2), plate_nm=inner[2] + outer[2])

def job_chain(code):
    c = CHAINS[code]
    parts, mats, info = build_chain(code)
    if code == "081":
        slug = "bike-chain-half-x-eighth-20l"
        name = "Single-speed chain 1/2\" x 1/8\" (20 links)"
        e_std = "ISO 9633 081 C (ISO 606 081) - 1/2\" x 1/8\""
        kw = "bicycle chain single speed 1/2 x 1/8 bmx fixie track coaster brake 081 iso 9633"
        summ = ("Twenty-link straight run of single-speed bicycle chain (10 inner + 10 outer links): figure-8 plates, rollers, bushings and riveted pins "
                "at ISO 9633 081 C dimensions. Ends at an outer link (bare pin). The industrial ISO 606 08B-1 chain is a different, wider chain; "
                "1/2\" x 1/8\" cycle chain is ISO 9633 081.")
    else:
        slug = "bike-chain-half-x-3-32-20l"
        name = "Derailleur chain 1/2\" x 3/32\" (20 links)"
        e_std = "ISO 9633 082 C type II - 1/2\" x 3/32\""
        kw = "bicycle chain derailleur 3/32 6 7 8 speed 082 iso 9633 narrow"
        summ = ("Twenty-link straight run of 3/32\" derailleur chain (6/7/8-speed class) at ISO 9633 082 C type II dimensions: 8.7 mm plates, "
                "2.38 mm inner width, 7.75 mm rollers, 3.66 mm pins. Nickel outer plates, grey inner links; shift ramps not modelled.")
    o, nm = assemble(slug, parts, mats)
    specs = [["Pitch", "12.7 mm (1/2\")"], ["Inner width b1", f"{c['b1']} mm min"], ["Roller diameter d1", f"{c['d1']} mm"],
             ["Pin diameter d2", f"{c['d2']} mm"], ["Plate height", f"{c['h2']} mm"], ["Plate thickness", f"{c['t']} mm"],
             ["Width over pins", f"{info['pin_len']} mm (ISO max {c['b4']} mm)"], ["Segment", "20 links = 254 mm"],
             ["Origin", "Centre of first roller, chain along +X, pins along Y"]]
    e = dict(slug=slug, name=name, family="Bicycle chains", standard=e_std, category="Bicycle",
             key=f"p 12.7 · b1 {c['b1']} · roller {c['d1']} · pin {c['d2']} · {info['pin_len']} mm wide",
             keywords=kw, summary=summ, specs=specs,
             sources=[SRC["iso9633"], SRC["iwis081"] if code == "081" else SRC["gremlin_chain"], SRC["gremlin_chain"] if code == "081" else SRC["iso9633"]],
             reference=f"ISO 9633:2001 Table 1, chain {code} C: pitch 12.7, roller 7.75, pin 3.66, bush bore 3.69, plate depth {c['h2']}, width over pins max {c['b4']}; plate thickness 1.0 mm (iwis 081).",
             orbit="15deg 60deg auto")
    return o, nm, e, info, dict(rest="upright", elev=40, azim=-25)

# ----------------------------------------------------------------------------------------------
# BSA BOTTOM-BRACKET CUP (external-bearing, drive side, left-hand thread)
def build_bb_cup():
    N = 160
    d = 1.370 * IN; P = IN / 24.0
    Lt = 12.5
    bm = bmesh.new()
    bot, top, rmaj, rmin = threaded_rod(bm, d, P, Lt, N, tip_chamfer=True, top_relief=1.0)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, -Lt))
    Rn, Rm = 44.5 / 2, 42.7 / 2
    def notch(j):
        k = j % 10
        return Rm if k in (4, 5, 6) else Rn
    Hh = 12.6
    zb = Hh - 7.0
    specs = [lambda j: (notch(j), 0.0), lambda j: (notch(j), Hh - 0.7), lambda j: (Rm - 0.5, Hh),
             lambda j: (18.5 + 0.6, Hh), lambda j: (18.5, Hh - 0.4), lambda j: (18.5, zb), lambda j: (15.0, zb),
             lambda j: (15.0, -Lt + 0.4)]
    last = G['add_rings'](bm, top, specs, N)
    bridge(bm, last, bot)
    cup = part_to_mesh(bm, 0)
    # 24 x 37 x 7 bearing: outer race, inner race, rubber seal
    parts = [cup]
    bm = bmesh.new()
    lathe(bm, [(zb, 16.6), (zb, 18.2), (zb + 0.3, 18.5), (zb + 6.7, 18.5), (zb + 7.0, 18.2), (zb + 7.0, 16.6)], 96, closed=True)
    lathe(bm, [(zb, 12.0), (zb, 14.2), (zb + 7.0, 14.2), (zb + 7.0, 12.3), (zb + 6.7, 12.0)], 96, closed=True)
    parts.append(part_to_mesh(bm, 1))
    bm = bmesh.new()
    lathe(bm, [(zb + 0.4, 14.2), (zb + 0.4, 16.6), (zb + 6.6, 16.6), (zb + 6.6, 14.2)], 96, closed=True)
    parts.append(part_to_mesh(bm, 2))
    # mirror X for the left-hand (drive-side) thread
    return parts, dict(d=round(d, 3), P=round(P, 4), Lt=Lt, Hh=Hh)

def job_bb():
    parts, info = build_bb_cup()
    slug = "bike-bb-cup-bsa68-drive"
    mirror = Matrix.Scale(-1, 4, Vector((1, 0, 0)))
    o, nm = assemble(slug, parts, [M_ALU_BLACK(), M_STEEL(), M_SEAL()], xform=mirror)
    # mirrored geometry: recompute normals per island
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free()
    e = dict(slug=slug, name="BSA 68 mm bottom bracket cup (drive side, 24 mm spindle)", family="Bicycle bottom brackets",
             standard="BSA / English / ISO 1.370\" x 24 TPI, 68 mm shell", category="Bicycle",
             key="1.370\" x 24 TPI left-hand · 16 notches 44.5/42.7 mm · 24x37x7 bearing",
             keywords="bottom bracket cup bsa english threaded 68mm 1.370 x 24 tpi external bearing hollowtech 24mm drive side left hand",
             summary="Drive-side external-bearing cup for a BSA (English) threaded 68 mm shell: 1.370\" x 24 TPI left-hand helical thread (modelled), "
                     "16-notch wrench flats for the standard external-cup tool, and a 24 x 37 x 7 mm sealed bearing. Black anodised aluminium, no branding.",
             specs=[["Thread", "1.370\" (34.80 mm) x 24 TPI, left-hand (drive side)"], ["Shell", "68 mm BSA"], ["Thread length", f"{info['Lt']} mm (typical)"],
                    ["Tool interface", "16 notches, Ø44.5 mm over / Ø42.7 mm in notch"], ["Bearing", "24 x 37 x 7 mm (MR2437 class)"],
                    ["Spindle", "24 mm"], ["Origin", "Shell face (flange underside), thread toward -Z"]],
             sources=[SRC["sheldon_bb"], SRC["park_bbt9"], SRC["mr2437"]],
             reference="Sheldon Brown: BSA 1.370\" x 24 tpi (34.8 x 1.06 mm), 68 mm shell, fixed (drive) cup left-threaded; Park BBT-9: 16 notches, 44-45 mm / 42.7 mm; "
                       "Enduro MR2437 24 x 37 x 7 bearing. Housing height and sleeve bore are typical.",
             orbit="25deg 60deg auto")
    return o, nm, e, info, dict(rest="upright", elev=30, azim=-30)

# ----------------------------------------------------------------------------------------------
# QR SKEWERS
def sweep_tube(bm, path, rad, nseg=10):
    """Closed tube along a polyline (parallel-transport frames), with flat end caps."""
    T = []
    for i in range(len(path)):
        a = path[max(i - 1, 0)]; b = path[min(i + 1, len(path) - 1)]
        T.append((b - a).normalized())
    ref = Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0))
    nrm = (ref - T[0] * ref.dot(T[0])).normalized()
    rings = []
    for i, pnt in enumerate(path):
        if i > 0:
            nrm = (nrm - T[i] * nrm.dot(T[i])).normalized()
        bi = T[i].cross(nrm)
        rings.append([bm.verts.new(pnt + (nrm * math.cos(TAU * k / nseg) + bi * math.sin(TAU * k / nseg)) * rad) for k in range(nseg)])
    for i in range(len(rings) - 1):
        bridge(bm, rings[i], rings[i + 1])
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])

def spring_path(z0, z1, r_big, r_small, coils, big_at_z0=True, n_per=36):
    pts = []
    n = int(coils * n_per)
    for i in range(n + 1):
        s = i / n
        r = (r_big + (r_small - r_big) * s) if big_at_z0 else (r_small + (r_big - r_small) * s)
        th = TAU * coils * s
        pts.append(Vector((r * math.cos(th), r * math.sin(th), z0 + (z1 - z0) * s)))
    return pts

def build_qr(OLD, Lr):
    td = 5.0                                 # dropout thickness (typical)
    zn = 11.0                                # nut clamp face
    zh = zn + OLD + 2 * td                   # head clamp face
    parts = []
    # rod with M5 x 0.8 thread (22 mm) at the tip, z = 0 .. Lr
    bm = bmesh.new()
    Nt = 32; P = 0.8
    rfun, rmaj, rmin = G['ext_thread'](5.0, P, Lr, 22.0, Nt)
    Lh = 22.0 + 2 * P
    G['helix_surface'](bm, P, 0.0, Lh, Nt, rfun); G['weld'](bm, P * 1e-4)
    bot = G['ring_at'](bm, 0.0, Nt, P * 1e-3); top = G['ring_at'](bm, Lh, Nt, P * 1e-3)
    bm.faces.new(list(reversed(bot)))
    G['add_rings'](bm, top, [lambda j: (2.5, Lr - 0.4), lambda j: (2.1, Lr)], Nt, close_center=Lr)
    parts.append(part_to_mesh(bm, 0))
    # adjusting nut (fluted, closed end), clamp face at z = zn
    bm = bmesh.new()
    prof = [(-4.8, 0), (-4.5, 3.6), (-3.6, 6.6), (-2.6, 8.3), (-1.8, 8.6), (8.4, 8.6), (9.4, 7.8), (zn, 7.4), (zn, 2.6), (-1.2, 2.6), (-1.2, 0)]
    lathe(bm, prof, 80, closed=False, rmod=lambda i, j, r: r - (0.55 if (i in (4, 5) and (j % 4) in (2, 3)) else 0.0))
    parts.append(part_to_mesh(bm, 1))
    # two conical springs, small end toward the hub
    bm = bmesh.new()
    sweep_tube(bm, spring_path(zn + td + 0.6, zn + td + 12.6, 6.4, 3.4, 4.0, True), 0.5)
    sweep_tube(bm, spring_path(zh - td - 12.6, zh - td - 0.6, 6.4, 3.4, 4.0, False), 0.5)
    parts.append(part_to_mesh(bm, 2))
    # cam head body
    bm = bmesh.new()
    prof = [(zh, 2.6), (zh, 7.6), (zh + 1.0, 8.6), (zh + 5.0, 9.2), (zh + 16.0, 9.2), (zh + 18.0, 8.0), (zh + 19.2, 5.0), (zh + 19.6, 0)]
    lathe(bm, [(zh + 1.5, 0), (zh + 1.5, 2.6)] + prof[0:], 72, closed=False)
    parts.append(part_to_mesh(bm, 1))
    # lever (closed position: lies across the axle, curving toward the wheel)
    bm = bmesh.new()
    path = []; ns = 26
    for i in range(ns + 1):
        s = i / ns
        path.append((Vector((0.0, 4.0 + 56.0 * s, zh + 13.0 - 10.0 * s ** 1.7)), s))
    rings = []
    for i, (pnt, s) in enumerate(path):
        a = path[max(i - 1, 0)][0]; b = path[min(i + 1, ns)][0]
        T = (b - a).normalized()
        X = Vector((1, 0, 0)); Nn = T.cross(X).normalized()
        w = (12.0 + 6.0 * s ** 0.8) / 2
        th = (7.0 - 3.6 * s) / 2
        if s > 0.9:                           # round the paddle tip
            f = math.sqrt(max(0.0, 1 - ((s - 0.9) / 0.1) ** 2)) * 0.85 + 0.15
            w *= f; th *= (0.6 + 0.4 * f)
        ring = []
        nsec = 16
        for k in range(nsec):
            ang = TAU * k / nsec
            cx, cy = math.cos(ang), math.sin(ang)
            ex = 2.0 / 6.0
            sx = math.copysign(abs(cx) ** ex, cx); sy = math.copysign(abs(cy) ** ex, cy)
            ring.append(bm.verts.new(pnt + X * (w * sx) + Nn * (th * sy)))
        rings.append(ring)
    for i in range(len(rings) - 1): bridge(bm, rings[i], rings[i + 1])
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    parts.append(part_to_mesh(bm, 1))
    return parts, dict(zn=zn, zh=zh, clamp_gap=OLD + 2 * td)

def job_qr(OLD):
    Lr = 173.0 if OLD == 135 else 138.0
    parts, info = build_qr(OLD, Lr)
    slug = f"bike-qr-skewer-{OLD}"
    o, nm = assemble(slug, parts, [M_STEEL(), M_ALU_BLACK(), M_STEEL_DARK()], xform=ROT_Z_TO_X)
    pos = "front" if OLD == 100 else "rear"
    e = dict(slug=slug, name=f"Quick-release skewer, {OLD} mm {pos} hub", family="Bicycle quick-release skewers",
             standard=f"5 mm QR, {OLD} mm over-locknut spacing", category="Bicycle",
             key=f"Ø5 mm rod · M5 x 0.8 x 22 mm thread · {Lr:.0f} mm rod · {OLD} mm hub",
             keywords=f"quick release skewer qr {OLD}mm {pos} wheel 5mm m5 cam lever hub axle bicycle",
             summary=f"External-cam quick-release skewer for a {OLD} mm {pos} hub, shown closed: Ø5 mm steel rod with a helical M5 x 0.8 thread over 22 mm, "
                     "fluted adjusting nut, the two conical springs (small end toward the hub) and an aluminium cam head with a curved lever.",
             specs=[["Hub spacing (OLD)", f"{OLD} mm"], ["Rod", f"Ø5 mm x {Lr:.0f} mm"], ["Thread", "M5 x 0.8, 22 mm long (modelled helix)"],
                    ["Clamp gap shown", f"{info['clamp_gap']:.0f} mm (hub + 2 x 5 mm dropouts)"], ["Springs", "2 x conical, 1 mm wire (typical)"],
                    ["Nut / lever", "Typical shapes, Ø17 mm nut, ~60 mm lever"], ["Origin", "Rod tip, rod along +X, lever toward +Z"]],
             sources=[SRC["dt_qr"], SRC["riv_qr"], SRC["crc_qr"]],
             reference="DT Swiss 5 mm QR: M5 x 0.8, 22 mm thread; Rivendell: 173 mm listed length for 135 mm spacing (front rod set 35 mm over 100 mm by the same allowance); "
                       "CRC: 5 mm skewers with two springs. Nut, head and lever shapes are typical, not standardised.",
             orbit="-30deg 65deg auto")
    return o, nm, e, info, dict(rest="upright", elev=28, azim=-24)

# ----------------------------------------------------------------------------------------------
# STRAIGHT HANDLEBARS
def smooth(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)

def build_bar(Dc, width=400.0):
    Dg = 22.2
    if Dc <= 25.4: Wc, Ltp, t, tc = 55.0, 14.0, 1.8, 1.8
    elif Dc <= 31.8: Wc, Ltp, t, tc = 70.0, 55.0, 1.8, 2.0
    else: Wc, Ltp, t, tc = 80.0, 60.0, 1.8, 2.0
    def rout(z):
        u = abs(z)
        s = smooth(Wc / 2, Wc / 2 + Ltp, u)
        return Dc / 2 + (Dg / 2 - Dc / 2) * s
    def wall(z):
        u = abs(z); s = smooth(Wc / 2, Wc / 2 + Ltp, u)
        return tc + (t - tc) * s
    zs = [0.0]
    for k in range(1, 4): zs.append(Wc / 2 * k / 4)
    for k in range(0, 13): zs.append(Wc / 2 + Ltp * k / 12)
    zg = Wc / 2 + Ltp
    for k in range(1, 4): zs.append(zg + (width / 2 - 0.6 - zg) * k / 4)
    zs = sorted(set(round(z, 4) for z in zs if z < width / 2 - 0.6))
    half = width / 2
    outer = [(z, rout(z)) for z in zs]
    outer = [(-z, r) for (z, r) in reversed(outer[1:])] + outer
    prof = [(-half, Dg / 2 - 0.6), (-half + 0.6, Dg / 2)] + outer + [(half - 0.6, Dg / 2), (half, Dg / 2 - 0.6)]
    inner = [(z, rout(z) - wall(z)) for (z, _) in outer]
    prof += [(half, Dg / 2 - t + 0.3), (half - 0.3, Dg / 2 - t)] + list(reversed(inner)) + [(-half + 0.3, Dg / 2 - t), (-half, Dg / 2 - t + 0.3)]
    bm = bmesh.new()
    lathe(bm, [(a, r) for (a, r) in prof], 64, closed=True)
    return [part_to_mesh(bm, 0)], dict(Wc=Wc, Ltp=Ltp, t=t, tc=tc)

def job_bar(Dc):
    parts, info = build_bar(Dc)
    tag = {25.4: "25_4", 31.8: "31_8", 35.0: "35"}[Dc]
    slug = f"bike-bar-flat-400-{tag}"
    m = M_ALU_POL() if Dc <= 25.4 else M_ALU_BLACK()
    o, nm = assemble(slug, parts, [m], xform=ROT_Z_TO_X)
    nm_std = {25.4: "25.4 mm (1\") ISO standard clamp", 31.8: "31.8 mm (1-1/4\") oversized clamp", 35.0: "35 mm (1-3/8\") clamp"}[Dc]
    e = dict(slug=slug, name=f"Straight flat handlebar, 400 mm, {Dc:g} mm clamp", family="Bicycle handlebars",
             standard=f"{nm_std}, 22.2 mm grip", category="Bicycle",
             key=f"400 mm wide · Ø{Dc:g} mm clamp · Ø22.2 mm grips · 0° rise/sweep",
             keywords=f"handlebar flat bar straight {Dc:g}mm clamp 22.2mm grip 400mm mtb city bmx kids bike bar",
             summary=f"Zero-rise, zero-sweep straight handlebar 400 mm wide: Ø{Dc:g} mm stem-clamp section {info['Wc']:.0f} mm wide, "
                     f"tapering over {info['Ltp']:.0f} mm to the standard Ø22.2 mm grip/control diameter, hollow tube with open ends. Aluminium, no graphics.",
             specs=[["Width", "400 mm"], ["Clamp diameter", f"{Dc:g} mm"], ["Grip diameter", "22.2 mm (7/8\")"],
                    ["Clamp section", f"{info['Wc']:.0f} mm (typical)"], ["Taper length", f"{info['Ltp']:.0f} mm each side (typical)"],
                    ["Wall", f"{info['tc']} mm clamp / {info['t']} mm grip (typical)"], ["Rise / sweep", "0 / 0°"], ["Origin", "Bar centre, bar along X"]],
             sources=[SRC["sheldon_bar"], SRC["gremlin_bar"]],
             reference="Sheldon Brown / BikeGremlin: flat-bar grip area 22.2 mm; clamp 25.4 (ISO), 31.8 (oversized), 35 mm. Clamp-section width, taper and wall thickness are typical.",
             orbit="-20deg 70deg auto")
    return o, nm, e, info, dict(rest="upright", elev=30, azim=-20)

# ----------------------------------------------------------------------------------------------
def tri_count(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)

def render_scaled(o, path, rest):
    """Thumbnail only: shrink big objects so they sit inside the small studio backdrop."""
    rad = 0.5 * o.dimensions.length          # bounding-sphere radius (m)
    saved = o.matrix_world.copy()
    if rad > 0.16:                           # keep the camera inside the studio sweep (wall at y = -1.1 m)
        s = 0.16 / rad
        o.scale = (s, s, s)
        bpy.context.view_layer.update()
    G['frame_and_render'](o, path, **rest)
    o.matrix_world = saved
    bpy.context.view_layer.update()

def jobs():
    J = []
    for spec in TYRES: J.append((spec[0], lambda s=spec: job_tyre(s)))
    J.append(("bike-valve-presta", lambda: job_valve("presta")))
    J.append(("bike-valve-schrader", lambda: job_valve("schrader")))
    J.append(("bike-chain-half-x-eighth-20l", lambda: job_chain("081")))
    J.append(("bike-chain-half-x-3-32-20l", lambda: job_chain("082")))
    J.append(("bike-bb-cup-bsa68-drive", job_bb))
    J.append(("bike-qr-skewer-100", lambda: job_qr(100)))
    J.append(("bike-qr-skewer-135", lambda: job_qr(135)))
    TAGS = {25.4: "25_4", 31.8: "31_8", 35.0: "35"}
    for Dc in (25.4, 31.8, 35.0): J.append(("bike-bar-flat-400-" + TAGS[Dc], lambda D=Dc: job_bar(D)))
    return J

def main():
    exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
    G['ROOT'] = ROOT
    if not os.environ.get("BIKE_NOGPU"):
        G['gpu_setup']()
    else:
        sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
    entries, info, errors = [], {}, []
    for slug, fn in jobs():
        if ONLY and not any(k in slug for k in ONLY.split(",")): continue
        t0 = time.time()
        try:
            G['clear_scene_objects']()
            o, nm, e, inf, rest = fn()
            e["tris"] = tri_count(o)
            e["glb"] = f"models/{slug}.glb"; e["thumb"] = f"thumbs/{slug}.jpg"
            assert e["slug"] == slug, (e["slug"], slug)
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            if not os.environ.get("BIKE_NORENDER"):
                render_scaled(o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest)
            d = o.dimensions
            info[slug] = dict(nonmanifold=nm, tris=e["tris"], dims_mm=[round(d.x * 1000, 1), round(d.y * 1000, 1), round(d.z * 1000, 1)],
                              sec=round(time.time() - t0, 1), **{k: v for k, v in inf.items() if isinstance(v, (int, float, str))})
            entries.append({k: e[k] for k in ("slug", "name", "family", "standard", "category", "key", "keywords", "summary", "specs",
                                              "tris", "glb", "thumb", "orbit", "sources", "reference")})
            print("DONE", slug, info[slug], flush=True)
        except Exception:
            errors.append(slug + ": " + traceback.format_exc())
            print(errors[-1], flush=True)
    if not ONLY:
        G['save_catalog'](NAME, entries)
    else:
        with open(os.path.join(ROOT, "generators", "logs", NAME + ".partial.json"), "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=1)
    G['mark_done'](NAME, {"n": len(entries), "info": info, "errors": errors})

if __name__ == "__main__":
    try:
        main()
    except Exception:
        try:
            with open(os.path.join(ROOT, "generators", "logs", NAME + ".done.json"), "w") as f:
                json.dump({"fatal": traceback.format_exc()}, f)
        except Exception:
            pass
        raise
