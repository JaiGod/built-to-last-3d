"""Built to Last - Gym / strength equipment family generator (prefix gym-).
Run:  blender -b generators/studio.blend --python generators/gym.py
Geometry is built in millimetres and scaled to metres at the end (1 unit = 1 m).
Sources for every dimension are listed in SRC and quoted per catalog entry.
"""
import os, sys, math, json, traceback, time
try:
    import bpy, bmesh
    from mathutils import Vector, Matrix
    HAVE_BPY = True
except ImportError:
    HAVE_BPY = False

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "gym"
TAU = 2 * math.pi
G = {}
RHO_STEEL = 7.85e-6   # kg / mm^3

SRC = {
    "wiki_bar": {"label": "Wikipedia - Barbell (IWF bar: 2.2 m, 28 mm grip, 1.31 m grip section, 50 mm sleeves, 910 mm grip marks; women's 2.01 m, 25 mm, no centre knurl; plate colours)", "url": "https://en.wikipedia.org/wiki/Barbell"},
    "eleiko_m": {"label": "Eleiko IWF competition bar 20 kg men - product sheet (2200 mm, 50 mm sleeve, 415 mm loadable sleeve, 30 mm flange)", "url": "https://cdn.shopify.com/s/files/1/0262/8157/4456/files/3060446_product-sheet-eleiko-iwf-weightlifting-competition-bar-20-kg-men.pdf"},
    "eleiko_w": {"label": "Eleiko IWF training bar 15 kg women - product sheet (2010 mm, 50 mm sleeve, 320 mm loadable sleeve, 30 mm flange)", "url": "https://cdn.shopify.com/s/files/1/0262/8157/4456/files/3060763_product-sheet-eleiko-iwf-weightlifting-training-bar-15-kg-women.pdf"},
    "bumper": {"label": "Rogue KG competition plates (IWF) - 450 mm, 66/55/42/29 mm thick, 50.4 mm opening", "url": "https://www.roguefitness.com/ca/rogue-kg-competition-plates-iwf"},
    "change": {"label": "Rogue KG change plates (IWF) - 5 kg 230x26 mm, 2.5 kg 210x19 mm, 50.4 mm opening", "url": "https://www.roguefitness.com/ca/rogue-kg-change-plates"},
    "ipf_d": {"label": "Rogue calibrated KG steel plates - product guide (diameters, colours, 50.4 mm hole)", "url": "https://support.roguefitness.com/hc/en-us/articles/47270686348052-Product-Guide-Rogue-Calibrated-KG-Steel-Plates"},
    "ipf_t": {"label": "Garage Gym Reviews - calibrated plate widths 25 kg 27 mm, 20 kg 22.5 mm, 15/10 kg 21 mm", "url": "https://www.garagegymreviews.com/rogue-calibrated-steel-powerlifting-plates-in-depth-review"},
    "ipf_small": {"label": "Mirafit calibrated steel plates - 5 kg 17 mm, 2.5 kg 12.4 mm, 1.25 kg 10 mm thick", "url": "https://mirafit.co.uk/mirafit-calibrated-steel-weight-plates.html"},
    "ipf_col": {"label": "Eleiko IPF powerlifting discs - 2.5 kg black, 5 kg white, small increments chromed", "url": "https://eleiko.com/en/p/eleiko-ipf-powerlifting-competition-discs/49"},
    "collar": {"label": "Eleiko IWF competition collars - product sheet (2.5 kg each, 50 mm bore, 180 mm outer, 40 mm wide)", "url": "https://cdn.shopify.com/s/files/1/0262/8157/4456/files/3002404_product-sheet-eleiko-iwf-competition-barbell-collars-pair_1.pdf"},
    "spring": {"label": "Decathlon - Olympic barbell spring collars 50 mm (spring steel, fits 2 in sleeves)", "url": "https://www.decathlon.co.uk/p/mp/olympic-barbell-spring-collars-50mm/3a275654-29d1-4c58-98e4-64f0c71bb088/c249"},
    "kb_rogue": {"label": "Rogue competition kettlebells - product guide (282 mm tall, 208 mm wide, 140 mm base, 33 mm handle, colours)", "url": "https://support.roguefitness.com/hc/en-us/articles/47340007410708-Product-Guide-Rogue-Competition-Kettlebells"},
    "kb_bos": {"label": "Bells of Steel competition kettlebells (280 x 210 mm, window 120 x 60 mm, 35 mm handle, body colours)", "url": "https://bellsofsteel.us/products/competition-kettlebells"},
    "kb_eleiko": {"label": "Eleiko competition kettlebell - product sheet (280 mm height, same size for all weights)", "url": "https://cdn.shopify.com/s/files/1/0262/8157/4456/files/product-sheet-competition-kettlebell_Dec_2022.pdf"},
    "db_rogue": {"label": "Rogue KG rubber hex dumbbells - 35 mm handle for 7.5-60 kg", "url": "https://www.roguefitness.com/gb/rubber-hex-dumbbells-eu"},
    "db_dec": {"label": "Decathlon 10 kg hex dumbbell - 35 mm knurled steel handle, rubber-coated cast iron head", "url": "https://www.decathlon.ie/p/328364-weight-training-crosstraining-hex-dumbbell-10-kg-black.html"},
}
def S(*keys): return [SRC[k] for k in keys]

# ------------------------------------------------------------------ materials
def lin(c):  # sRGB 0-1 -> linear
    return tuple((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)

def mat(name, srgb, metallic, rough):
    return G['material'](name, lin(srgb), metallic, rough)

KNURL_IMG = None
def knurl_image():
    """256x256 tangent-space normal map: 8x8 diamond knurl pyramids (90-degree knurl)."""
    global KNURL_IMG
    if KNURL_IMG: return KNURL_IMG
    import numpy as np
    n = 256; k = 8
    y, x = np.mgrid[0:n, 0:n] / n * k
    def tri(t): return np.abs((t % 1.0) - 0.5) * 2  # 1 at groove, 0 at peak... invert below
    a = 1 - tri(x + y); b = 1 - tri(x - y)
    h = np.minimum(a, b)                       # diamond pyramids between two helical groove sets
    h = np.clip(h * 1.4, 0, 1)
    gy, gx = np.gradient(h)
    s = 5.0
    nx = -gx * s; ny = -gy * s; nz = np.ones_like(h)
    L = np.sqrt(nx * nx + ny * ny + nz * nz)
    rgba = np.zeros((n, n, 4), np.float32)
    rgba[..., 0] = nx / L * 0.5 + 0.5; rgba[..., 1] = ny / L * 0.5 + 0.5; rgba[..., 2] = nz / L * 0.5 + 0.5; rgba[..., 3] = 1
    img = bpy.data.images.new("gym_knurl_nrm", n, n, alpha=False)
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    KNURL_IMG = img
    return img

def knurl_mat(name, srgb, rough):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*lin(srgb), 1); b.inputs["Metallic"].default_value = 1.0
    b.inputs["Roughness"].default_value = rough
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = knurl_image()
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return m

# ------------------------------------------------------------------ mesh builders (mm)
def lathe(prof, N, uv_tile=None, closed=True):
    """Revolve a profile around Z. prof = [(r, z, mat_index_of_segment_starting_here), ...].
    closed=True: profile is a closed loop (ring solids).  closed=False: open path whose first/last
    points lie on the axis (r == 0) -> poles.  uv_tile(mm) = knurl texture tile length (u wraps an integer count)."""
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    rings = []
    for (r, z, mi) in prof:
        if r <= 1e-9:
            rings.append(bm.verts.new((0, 0, z)))
        else:
            rings.append([bm.verts.new((r * math.cos(TAU * j / N), r * math.sin(TAU * j / N), z)) for j in range(N)])
    M = len(prof)
    segs = range(M) if closed else range(M - 1)
    for i in segs:
        i1 = (i + 1) % M
        A, B = rings[i], rings[i1]; mi = prof[i][2]
        rA = prof[i][0]; rB = prof[i1][0]
        ku = 1
        if uv_tile:
            rr = max(rA, rB, 1e-3)
            ku = max(1, round(TAU * rr / uv_tile))
        def uv(j, z): return (ku * j / N, z / uv_tile if uv_tile else z * 0.01)
        for j in range(N):
            j1 = (j + 1) % N
            if isinstance(A, list) and isinstance(B, list):
                vs = [A[j], A[j1], B[j1], B[j]]; uvs = [uv(j, prof[i][1]), uv(j + 1, prof[i][1]), uv(j + 1, prof[i1][1]), uv(j, prof[i1][1])]
            elif isinstance(A, list):
                vs = [A[j], A[j1], B]; uvs = [uv(j, prof[i][1]), uv(j + 1, prof[i][1]), uv(j + 0.5, prof[i1][1])]
            else:
                vs = [A, B[j1], B[j]]; uvs = [uv(j + 0.5, prof[i][1]), uv(j + 1, prof[i1][1]), uv(j, prof[i1][1])]
            try:
                f = bm.faces.new(vs)
            except ValueError:
                continue
            f.material_index = mi
            for lp, t in zip(f.loops, uvs): lp[uvl].uv = t
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm

def sweep(path, radii, mats, nseg=16, cap=True):
    """Tube along polyline path (list of Vector, mm). radii[i], mats[i] per path point (segment uses start point)."""
    bm = bmesh.new(); bm.loops.layers.uv.new("UVMap")
    P = [Vector(p) for p in path]; n = len(P)
    T = []
    for i in range(n):
        if i == 0: t = P[1] - P[0]
        elif i == n - 1: t = P[-1] - P[-2]
        else: t = (P[i + 1] - P[i]).normalized() + (P[i] - P[i - 1]).normalized()
        T.append(t.normalized())
    ref = Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0))
    U = (ref - T[0] * ref.dot(T[0])).normalized()
    rings = []
    for i in range(n):
        if i > 0:
            U = (U - T[i] * U.dot(T[i])).normalized()      # parallel transport
        V = T[i].cross(U)
        rings.append([bm.verts.new(P[i] + (U * math.cos(TAU * j / nseg) + V * math.sin(TAU * j / nseg)) * radii[i]) for j in range(nseg)])
    for i in range(n - 1):
        for j in range(nseg):
            j1 = (j + 1) % nseg
            f = bm.faces.new((rings[i][j], rings[i][j1], rings[i + 1][j1], rings[i + 1][j])); f.material_index = mats[i]
    if cap:
        for k, ring in ((0, rings[0]), (n - 1, rings[-1])):
            c = bm.verts.new(P[k] + T[k] * (-radii[k] * 0.35 if k == 0 else radii[k] * 0.35))
            for j in range(nseg):
                f = bm.faces.new((ring[j], ring[(j + 1) % nseg], c)); f.material_index = mats[k]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm

def arc_pts(c, r, a0, a1, n, plane="xz"):
    out = []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        if plane == "xz": out.append(Vector((c[0] + r * math.cos(a), 0, c[1] + r * math.sin(a))))
        else: out.append(Vector((c[0] + r * math.cos(a), c[1] + r * math.sin(a), 0)))
    return out

def nonmanifold(bm): return sum(1 for e in bm.edges if not e.is_manifold)

def bm_volume(bm):
    return abs(bm.calc_volume(signed=False))

def to_obj(bm, name, mats, xf=None):
    if xf is not None: bmesh.ops.transform(bm, matrix=xf, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for v in bm.verts: v.co *= 0.001
    o = G['finish'](bm, name, mats[0])
    for m in mats[1:]: o.data.materials.append(m)
    return o

def boolean_union(a, b):
    md = a.modifiers.new("U", 'BOOLEAN'); md.operation = 'UNION'; md.object = b; md.solver = 'EXACT'
    try: md.material_mode = 'INDEX'
    except Exception: pass
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = a; a.select_set(True)
    bpy.ops.object.modifier_apply(modifier=md.name)
    me = b.data; bpy.data.objects.remove(b, do_unlink=True)
    if me.users == 0: bpy.data.meshes.remove(me)
    return a

def obj_stats(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    nm = nonmanifold(bm); vol = bm_volume(bm) * 1e9; bm.free()
    return nm, vol

def smooth(o):
    for p in o.data.polygons: p.use_smooth = True
    try: o.data.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass

ROT_X_TO_AXIS = Matrix.Rotation(math.radians(90), 4, 'Y') if HAVE_BPY else None   # lathe Z axis -> X axis
ROT_Y_AXIS = Matrix.Rotation(math.radians(-90), 4, 'X') if HAVE_BPY else None     # lathe Z axis -> -Y... (plate faces Y)

# ------------------------------------------------------------------ barbells
def build_bar(slug, women):
    L = 2010.0 if women else 2200.0
    grip_d = 25.0 if women else 28.0
    sleeve_len = 320.0 if women else 415.0
    rs = 25.0; rg = grip_d / 2; rf = 32.0          # sleeve, grip, flange radius
    a_in = 655.0                                    # 1310 mm between inner collars
    a_fl = a_in + 30.0                              # 30 mm flange
    a_end = L / 2
    assert abs(a_fl + sleeve_len - a_end) < 0.01, (a_fl + sleeve_len, a_end)
    CH, KN, ST, CAP = 0, 1, 2, 3                    # chrome smooth, knurl, flange steel, end cap
    # zones on the shaft (positive side), knurl on/off
    zones = []   # list of (a_start, a_end, mat)
    cuts = [0.0]
    if not women: cuts += [60.0]
    cuts += [210.0, 452.5, 457.5, 640.0, a_in - 0.6]
    def shaft_mat(a0, a1):
        m = (a0 + a1) / 2
        if not women and m < 60: return KN
        if 210 < m < 452.5 or 457.5 < m < 640: return KN
        return CH
    half = []   # (r, z, mat_of_segment_starting_here) from centre (z=0) to the + end pole
    for k in range(len(cuts) - 1):
        half.append((rg, cuts[k], shaft_mat(cuts[k], cuts[k + 1])))
    half += [(rg, a_in - 0.6, CH), (rg + 0.6, a_in, ST), (rf - 1.0, a_in, ST), (rf, a_in + 1.0, ST), (rf, a_fl - 1.0, ST),
             (rf - 1.0, a_fl, ST), (rs + 0.8, a_fl, CH), (rs, a_fl + 0.8, CH),
             (rs, a_end - 1.5, CH), (rs - 1.5, a_end, CAP), (19.0, a_end, CAP), (18.0, a_end - 1.0, CAP), (0.0, a_end - 1.0, CAP)]
    n = len(half)
    prof = []
    for k in range(n - 1):                     # mirrored side: full[k] = mirror(half[n-1-k]); segment k mirrors half segment n-2-k
        r, z, _ = half[n - 1 - k]
        prof.append((r, -z, half[n - 2 - k][2]))
    prof += half
    N = 48
    bm = lathe(prof, N, uv_tile=12.8, closed=False)
    mats = [mat("gym_chrome", (0.80, 0.80, 0.82), 1.0, 0.16), knurl_mat("gym_knurl_chrome", (0.74, 0.74, 0.76), 0.38),
            mat("gym_flange_steel", (0.62, 0.62, 0.64), 1.0, 0.30), mat("gym_endcap", (0.35, 0.35, 0.37), 1.0, 0.35)]
    nm = nonmanifold(bm)
    o = to_obj(bm, slug, mats, xf=ROT_X_TO_AXIS)
    smooth(o)
    return o, nm

# ------------------------------------------------------------------ plates
def face_loop(top, T_half_bot=None):
    """top: list of (r, z, mat) from bore edge to outer edge on the +z face (z>0).
    Returns closed loop: top face inner->outer, then mirrored bottom outer->inner. Bore segment uses mat of last."""
    bot = [(r, -z, m) for (r, z, m) in reversed(top)]
    # segment materials on bottom: segment from bot[i] to bot[i+1] mirrors top segment (n-2-i)
    n = len(top); loop = list(top)
    for i in range(n):
        src = n - 2 - i
        m = top[src][2] if src >= 0 else top[0][2]
        loop.append((bot[i][0], bot[i][1], m))
    return loop

def bumper_profile(D, T, hole=50.4, change=False):
    R = D / 2; r0 = hole / 2; t = T / 2
    HUB, STEEL, RUB, BORE = 0, 1, 2, 0
    if change:
        rh = r0 + 13.0; rr = R - 9.0; f = 3.0
        top = [(r0, t - 1.0, HUB), (r0 + 1.0, t, HUB), (rh, t, RUB), (rh + 2.0, t - 1.0, RUB), (rr - 2.0, t - 1.0, RUB),
               (rr, t, RUB), (R - f, t, RUB), (R - f * 0.3, t - f * 0.3, RUB), (R, t - f, RUB)]
    else:
        rh = r0 + 22.0; ri = 100.0; rr = R - 38.0; f = 7.0
        top = [(r0, t - 1.0, HUB), (r0 + 1.0, t, HUB), (rh, t, HUB), (rh, t - 0.6, STEEL), (ri, t - 0.6, STEEL), (ri + 1.5, t - 1.5, RUB),
               (rr - 3.0, t - 1.5, RUB), (rr, t, RUB), (R - f, t, RUB), (R - f * 0.3, t - f * 0.3, RUB), (R, t - f, RUB)]
    loop = face_loop(top)
    return loop

def ipf_profile(D, T, d, hole=50.4):
    """Calibrated steel plate: raised hub + raised rim at full width T, field recessed by d per side."""
    R = D / 2; r0 = hole / 2; t = T / 2
    PAINT, BARE = 0, 1
    if D >= 400: rh, rim = 62.0, 20.0
    elif D >= 300: rh, rim = 58.0, 16.0
    elif D >= 200: rh, rim = 46.0, 11.0
    else: rh, rim = 40.0, 8.0
    c = min(1.5, T * 0.08)
    fd = max(d, 0.0); s = max(fd, 0.01)
    top = [(r0, t - c, BARE), (r0 + c, t, PAINT), (rh, t, PAINT)]
    if fd > 0.05:
        top += [(rh + s, t - fd, PAINT), (R - rim - s, t - fd, PAINT)]
    top += [(R - rim, t, PAINT), (R - c, t, PAINT), (R, t - c, PAINT)]
    loop = face_loop(top)
    # bore faces bare steel: segment from last bottom point (r0, -(t-c)) to first point -> material of last entry
    loop[-1] = (loop[-1][0], loop[-1][1], BARE)
    return loop, dict(rh=rh, rim=rim)

def solve_ipf(D, T, mass):
    lo, hi = 0.0, T / 2 - 3.0
    def vol(d):
        bm = lathe(ipf_profile(D, T, d)[0], 64); v = bm_volume(bm); bm.free(); return v
    if vol(0.0) * RHO_STEEL <= mass: return 0.0, vol(0.0) * RHO_STEEL
    for _ in range(40):
        m = 0.5 * (lo + hi)
        if vol(m) * RHO_STEEL > mass: lo = m
        else: hi = m
    d = 0.5 * (lo + hi)
    return d, vol(d) * RHO_STEEL

def plate_obj(slug, loop, mats, N=128):
    bm = lathe(loop, N)
    nm = nonmanifold(bm); vol = bm_volume(bm)
    o = to_obj(bm, slug, mats, xf=Matrix.Rotation(math.radians(90), 4, 'X'))   # axis -> Y, plate stands on edge
    smooth(o)
    return o, nm, vol

# ------------------------------------------------------------------ collars
def build_comp_collar(slug):
    """2.5 kg competition collar. Body OD solved so steel mass (body + clamp screw/lever) = 2.5 kg."""
    rb = 25.0; W = 40.0
    STEEL, DARK, BALL = 0, 1, 2
    def body_loop(Ro):
        return [(rb + 0.8, 0.0, STEEL), (Ro - 1.5, 0.0, STEEL), (Ro, 1.5, STEEL), (Ro, 13.0, STEEL), (Ro - 1.0, 14.0, STEEL),
                (Ro - 7.0, 14.0, STEEL), (Ro - 8.0, 15.0, STEEL), (Ro - 8.0, W - 1.2, STEEL), (Ro - 9.2, W, STEEL),
                (rb + 0.8, W, STEEL), (rb, W - 0.8, DARK), (rb, 0.8, STEEL)]
    def lever_bm(Ro):
        # clamp screw boss (radial, +X) on the narrow band, lever arm, ball knob; envelope radius 90 mm (180 mm spec)
        zc = (15.0 + W) / 2
        b1 = lathe([(0, Ro - 14.0, STEEL), (12.0, Ro - 14.0, STEEL), (12.0, Ro + 6.0, STEEL), (11.0, Ro + 7.0, STEEL), (0, Ro + 7.0, STEEL)], 32, closed=False)
        bmesh.ops.transform(b1, matrix=Matrix.Translation((0, 0, zc)) @ Matrix.Rotation(math.radians(90), 4, 'Y'), verts=b1.verts)
        phi0 = math.asin(0.65)                     # arm (r 6.5) meets the 20 mm ball knob centred at r = 80
        prof2 = [(0, Ro + 5.0, DARK), (6.5, Ro + 5.0, DARK)]
        for k in range(13):
            ph = phi0 + (math.pi - phi0) * k / 12
            prof2.append((10.0 * math.sin(ph) if k < 12 else 0.0, 80.0 - 10.0 * math.cos(ph), BALL))
        b2 = lathe(prof2, 32, closed=False)         # lever arm + ball knob as one solid of revolution
        bmesh.ops.transform(b2, matrix=Matrix.Translation((0, 0, zc)) @ Matrix.Rotation(math.radians(90), 4, 'Y'), verts=b2.verts)
        return [b1, b2]
    target = 2.5
    lo, hi = 45.0, 80.0
    lev_vol = None
    for _ in range(40):
        Ro = 0.5 * (lo + hi)
        bm = lathe(body_loop(Ro), 96); v = bm_volume(bm); bm.free()
        parts = lever_bm(Ro); lv = sum(bm_volume(p) for p in parts) - math.pi * 12 ** 2 * 6.0 - math.pi * 6.5 ** 2 * 2.0; [p.free() for p in parts]
        if (v + lv) * RHO_STEEL > target: hi = Ro
        else: lo = Ro
    Ro = 0.5 * (lo + hi)
    mats = [mat("gym_collar_steel", (0.72, 0.72, 0.73), 1.0, 0.24), mat("gym_black_oxide", (0.06, 0.06, 0.065), 1.0, 0.45),
            mat("gym_knob_black", (0.03, 0.03, 0.03), 0.0, 0.35)]
    o = to_obj(lathe(body_loop(Ro), 96), slug, mats)
    for i, p in enumerate(lever_bm(Ro)):
        po = to_obj(p, slug + f"_p{i}", mats)
        boolean_union(o, po)
    smooth(o)
    return o, dict(Ro=Ro, D=2 * Ro)

def build_spring_clip(slug):
    """50 mm spring clip: 3 close-wound coils of 5 mm spring steel wire; both legs leave the coil
    tangentially (torsion-spring legs), cross over each other and carry PVC grips."""
    wd = 5.0; rw = wd / 2; Rc = 24.0 + rw            # relaxed bore 48 mm (interference on the 50 mm sleeve)
    turns = 3.0; pitch = wd * 1.08
    WIRE, GRIP = 0, 1
    th0 = 0.0; th1 = TAU * turns - math.radians(60)
    LEG = 82.0; G0 = 36.0
    def grip_r(s):
        if s < G0: return rw
        if s < G0 + 2.0: return 6.0
        if s > LEG - 2.0: return 6.0
        return 7.0
    pts, rad = [], []
    P0 = Vector((Rc * math.cos(th0), Rc * math.sin(th0), 0.0)); T0 = Vector((-math.sin(th0), math.cos(th0), 0.0))
    legs = [LEG, LEG - 2.0, G0 + 2.0, G0, G0 - 0.5, 30.0, 24.0, 18.0, 12.0, 6.0, 2.0]
    for s_ in legs:
        pts.append(P0 - T0 * s_); rad.append(grip_r(s_))
    n = int(turns * 72) + 12
    for i in range(n + 1):
        th = th0 + (th1 - th0) * i / n
        z = pitch * (th - th0) / TAU
        pts.append(Vector((Rc * math.cos(th), Rc * math.sin(th), z))); rad.append(rw)
    zend = pitch * (th1 - th0) / TAU
    P1 = Vector((Rc * math.cos(th1), Rc * math.sin(th1), zend)); T1 = Vector((-math.sin(th1), math.cos(th1), 0.0))
    for s_ in reversed(legs):
        pts.append(P1 + T1 * s_); rad.append(grip_r(s_))
    mts = [WIRE] * len(pts)
    for i in range(len(pts) - 1):
        if rad[i] > rw + 0.1 and rad[i + 1] > rw + 0.1: mts[i] = GRIP
        elif rad[i] > rw + 0.1 or rad[i + 1] > rw + 0.1: mts[i] = GRIP
    mts[-1] = GRIP; mts[0] = GRIP
    bm = sweep(pts, rad, mts, nseg=16)
    nm = nonmanifold(bm)
    mats = [mat("gym_spring_steel", (0.70, 0.70, 0.72), 1.0, 0.28), mat("gym_pvc_grip_red", (0.62, 0.06, 0.05), 0.0, 0.55)]
    o = to_obj(bm, slug, mats)
    smooth(o)
    return o, nm, dict(Rc=Rc, wd=wd, pitch=pitch)

# ------------------------------------------------------------------ kettlebell
def build_kettlebell(slug, rgb):
    """Competition kettlebell: all weights share one shell (280 mm tall, 210 mm wide, 140 mm base,
    35 mm handle, 120 x 60 mm window). Ball centre solved from base 140 mm and window height 60 mm."""
    Rb = 105.0; rbase = 70.0
    zc = math.sqrt(Rb ** 2 - rbase ** 2)            # ball centre above flat base (78.3 mm)
    rh = 17.5; H = 280.0; zt = H - rh                # handle centreline top
    xh = 60.0 + rh                                   # 120 mm inner window -> horn centreline x
    BODY, HANDLE = 0, 1
    zb = 1.5
    prof = [(0, 0.0, BODY), (rbase - 2.0, 0.0, BODY), (math.sqrt(Rb ** 2 - (zc - zb) ** 2), zb, BODY)]
    a_start = math.asin((zb - zc) / Rb)
    for i in range(1, 49):
        a = a_start + (math.pi / 2 - a_start) * i / 48
        r = Rb * math.cos(a); z = zc + Rb * math.sin(a)
        prof.append((max(r, 0.0) if i < 48 else 0.0, z, BODY))
    ball = lathe(prof, 96, closed=False)
    nm_ball = nonmanifold(ball)
    rb_corner = 42.0
    zhorn0 = zc + 30.0                               # tube end fully buried inside the ball
    path = []
    for i in range(6):
        path.append(Vector((xh, 0, zhorn0 + (zt - rb_corner - zhorn0) * i / 5)))
    path += arc_pts((xh - rb_corner, zt - rb_corner), rb_corner, 0.0, math.pi / 2, 12)[1:]
    for i in range(1, 8):
        x = (xh - rb_corner) - 2 * (xh - rb_corner) * i / 8
        path.append(Vector((x, 0, zt)))
    path += arc_pts((-(xh - rb_corner), zt - rb_corner), rb_corner, math.pi / 2, math.pi, 12)
    for i in range(1, 6):
        path.append(Vector((-xh, 0, zt - rb_corner - (zt - rb_corner - zhorn0) * i / 5)))
    hb = sweep(path, [rh] * len(path), [HANDLE] * len(path), nseg=32)
    mats = [mat(f"gym_kb_paint_{slug}", rgb, 0.0, 0.42), mat("gym_kb_handle_steel", (0.55, 0.55, 0.56), 1.0, 0.38)]
    o = to_obj(ball, slug, mats)
    h = to_obj(hb, slug + "_h", mats)
    boolean_union(o, h)
    smooth(o)
    return o, dict(zc=zc, window_h=(zt - rh) - (zc + Rb), xh=xh)

# ------------------------------------------------------------------ hex dumbbell
def build_hex_dumbbell(slug):
    """10 kg rubber hex dumbbell: 35 mm knurled handle, hex heads 120 mm across flats x 66 mm."""
    AF = 120.0; HL = 66.0; GL = 130.0; rg = 17.5
    RUB, KN, CH = 0, 1, 2
    mats = [mat("gym_rubber_black", (0.035, 0.035, 0.035), 0.0, 0.72), knurl_mat("gym_knurl_chrome", (0.74, 0.74, 0.76), 0.38),
            mat("gym_chrome", (0.80, 0.80, 0.82), 1.0, 0.16)]
    rc = AF / 2 / math.cos(math.pi / 6)               # circumradius
    objs = []
    for sgn in (-1, 1):
        bm = bmesh.new()
        x0 = sgn * GL / 2; x1 = sgn * (GL / 2 + HL)
        ring0 = [bm.verts.new((x0, rc * math.cos(TAU * k / 6), rc * math.sin(TAU * k / 6))) for k in range(6)]
        ring1 = [bm.verts.new((x1, rc * math.cos(TAU * k / 6), rc * math.sin(TAU * k / 6))) for k in range(6)]
        for k in range(6):
            bm.faces.new((ring0[k], ring0[(k + 1) % 6], ring1[(k + 1) % 6], ring1[k]))
        bm.faces.new(ring0); bm.faces.new(list(reversed(ring1)))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=6.0, segments=4, profile=0.5, affect='EDGES', clamp_overlap=True)
        for f in bm.faces: f.material_index = RUB
        objs.append(to_obj(bm, slug + f"_head{sgn}", mats))
    # handle: lathe along Z then rotate to X; collars of chrome where it enters the heads
    a = GL / 2 + 8.0
    prof = [(0, -a, CH), (rg, -a, CH), (rg, -GL / 2 + 6.0, KN), (rg, GL / 2 - 6.0, CH), (rg, a, CH), (0, a, CH)]
    hb = lathe(prof, 48, uv_tile=12.8, closed=False)
    h = to_obj(hb, slug, mats, xf=Matrix.Rotation(math.radians(90), 4, 'Y'))
    for ob in objs: boolean_union(h, ob)
    # hex vertices at 0,60,..deg in YZ -> a flat already faces -Z (rests on a flat, as designed)
    smooth(h)
    return h, dict(AF=AF, HL=HL, GL=GL, L=GL + 2 * HL)

# ------------------------------------------------------------------ catalog helpers
def entry(slug, name, family, standard, key, keywords, summary, specs, o, sources, reference, orbit="20deg 65deg auto"):
    return {"slug": slug, "name": name, "family": family, "standard": standard, "category": "Sports",
            "key": key, "keywords": keywords, "summary": summary, "specs": specs, "tris": G['tri_count'](o),
            "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": orbit, "sources": sources, "reference": reference}

def export_glb(o, path):
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format='GLB', export_apply=True)

def render_thumb(o, path, target=0.24, **kw):
    """Export happens at true scale before this; for big objects scale down temporarily for the studio render."""
    bpy.context.view_layer.update()
    dims = max(o.dimensions)
    s = 1.0
    if dims > 0.35:
        s = target / dims; o.scale = (s, s, s); bpy.context.view_layer.update()
    G['frame_and_render'](o, path, **kw)
    o.scale = (1, 1, 1); bpy.context.view_layer.update()

def fmtkg(x): return ("%g" % x).replace(".", "_")

# ------------------------------------------------------------------ jobs
BUMPERS = [(25, 66.0, (0.78, 0.03, 0.03), "red"), (20, 55.0, (0.02, 0.20, 0.70), "blue"),
           (15, 42.0, (0.98, 0.72, 0.00), "yellow"), (10, 29.0, (0.02, 0.48, 0.14), "green")]
CHANGE = [(5, 230.0, 26.0, (0.92, 0.92, 0.90), "white"), (2.5, 210.0, 19.0, (0.78, 0.03, 0.03), "red")]
IPF = [(25, 450.0, 27.0, (0.78, 0.03, 0.03), "red", "ipf_t"), (20, 450.0, 22.5, (0.02, 0.20, 0.70), "blue", "ipf_t"),
       (15, 400.0, 21.0, (0.98, 0.72, 0.00), "yellow", "ipf_t"), (10, 325.0, 21.0, (0.02, 0.48, 0.14), "green", "ipf_t"),
       (5, 228.0, 17.0, (0.92, 0.92, 0.90), "white", "ipf_small"), (2.5, 190.0, 12.4, (0.05, 0.05, 0.055), "black", "ipf_small"),
       (1.25, 160.0, 10.0, None, "chrome", "ipf_small")]
KBS = [(8, (0.95, 0.35, 0.58), "pink"), (12, (0.10, 0.50, 0.88), "blue"), (16, (0.98, 0.74, 0.00), "yellow"),
       (24, (0.02, 0.48, 0.14), "green"), (32, (0.78, 0.03, 0.03), "red")]

def run(only=""):
    entries, info, errors = [], {}, []
    jobs = [("bar", False), ("bar", True)] + [("bumper", b) for b in BUMPERS] + [("change", c) for c in CHANGE] + \
           [("ipf", p) for p in IPF] + [("collar", None), ("spring", None)] + [("kb", k) for k in KBS] + [("db", None)]
    for kind, arg in jobs:
        t0 = time.time(); slug = "?"
        try:
            G['clear_scene_objects']()
            rest = dict(elev=24, azim=-38)
            if kind == "bar":
                women = arg
                slug = "gym-iwf-bar-women-15kg" if women else "gym-iwf-bar-men-20kg"
                if only and only not in slug: continue
                o, nm = build_bar(slug, women)
                if women:
                    e = entry(slug, "IWF women's weightlifting bar, 15 kg", "Barbells", "IWF Technical & Competition Rules (women's bar)",
                              "2010 mm · Ø25 mm grip · Ø50 mm sleeves · 15 kg",
                              "barbell olympic bar women 15kg iwf weightlifting 25mm",
                              "Olympic weightlifting bar to the IWF women's specification: 25 mm shaft with two knurled grip zones and smooth "
                              "grip marks, no centre knurl, 30 mm flanges and 320 mm loadable 50 mm sleeves with recessed end caps. Chrome finish; knurl is a diamond normal map.",
                              [["Length", "2010 mm"], ["Mass", "15 kg"], ["Grip diameter", "25 mm"], ["Sleeve diameter", "50 mm"],
                               ["Between inner collars", "1310 mm"], ["Flange width", "30 mm"], ["Loadable sleeve", "320 mm"],
                               ["Grip marks", "5 mm smooth rings, 910 mm apart (centre-to-centre 910 mm)"], ["Centre knurl", "none"],
                               ["Origin", "Bar centre, axis = X"]],
                              o, S("wiki_bar", "eleiko_w"),
                              "Length, grip and sleeve diameters and 1.31 m grip section from the IWF figures (Wikipedia summary); 320 mm sleeve and 30 mm flange from the Eleiko product sheet. "
                              "Knurl zone ends and the 64 mm flange diameter are proportioned, not specified.", orbit="25deg 70deg auto")
                else:
                    e = entry(slug, "IWF men's weightlifting bar, 20 kg", "Barbells", "IWF Technical & Competition Rules (men's bar)",
                              "2200 mm · Ø28 mm grip · Ø50 mm sleeves · 20 kg",
                              "barbell olympic bar men 20kg iwf weightlifting 28mm knurl",
                              "Olympic weightlifting bar to the IWF men's specification: 28 mm shaft with centre knurl, two knurled grip zones with "
                              "smooth grip marks 910 mm apart, 30 mm flanges and 415 mm loadable 50 mm sleeves with recessed end caps. Chrome finish; knurl is a diamond normal map.",
                              [["Length", "2200 mm"], ["Mass", "20 kg"], ["Grip diameter", "28 mm"], ["Sleeve diameter", "50 mm"],
                               ["Between inner collars", "1310 mm"], ["Flange width", "30 mm"], ["Loadable sleeve", "415 mm"],
                               ["Grip marks", "5 mm smooth rings, 910 mm apart"], ["Centre knurl", "120 mm"], ["Origin", "Bar centre, axis = X"]],
                              o, S("wiki_bar", "eleiko_m"),
                              "Length, 28 mm grip, 50 mm sleeves, 1.31 m grip section and 910 mm grip marks from the IWF figures (Wikipedia summary); 415 mm sleeve and 30 mm flange from the Eleiko product sheet. "
                              "Centre-knurl width, knurl zone ends and the 64 mm flange diameter are proportioned, not specified.", orbit="25deg 70deg auto")
                rest = dict(elev=16, azim=-6)
            elif kind == "bumper":
                kg, T, rgb, cname = arg
                slug = f"gym-iwf-bumper-{fmtkg(kg)}kg"
                if only and only not in slug: continue
                mats = [mat("gym_hub_chrome", (0.82, 0.82, 0.84), 1.0, 0.14), mat("gym_insert_steel", (0.72, 0.72, 0.74), 1.0, 0.22),
                        mat(f"gym_rubber_{cname}", rgb, 0.0, 0.62)]
                o, nm, vol = plate_obj(slug, bumper_profile(450.0, T), mats)
                e = entry(slug, f"IWF competition bumper plate, {kg} kg ({cname})", "Bumper plates", "IWF competition disc (450 mm, colour-coded)",
                          f"Ø450 mm · {T:g} mm thick · Ø50.4 mm hub · {kg} kg {cname}",
                          f"bumper plate {kg}kg {cname} iwf olympic weightlifting competition disc rubber 450mm",
                          f"Competition bumper disc in the IWF {cname} colour for {kg} kg: solid rubber body with raised outer rim, a steel face insert and a chrome-plated "
                          "steel hub sized for 50 mm sleeves. No lettering or logos.",
                          [["Mass", f"{kg} kg"], ["Diameter", "450 mm"], ["Thickness", f"{T:g} mm"], ["Hub opening", "50.4 mm"],
                           ["Colour", f"{cname} (IWF code)"], ["Origin", "Plate centre, axis = Y"]],
                          o, S("bumper", "wiki_bar"),
                          "Diameter, thickness and 50.4 mm opening from a commercial IWF competition plate listing; IWF colour code from the IWF plate table. Hub, insert and rim proportions are representative.",
                          orbit="35deg 75deg auto")
            elif kind == "change":
                kg, D, T, rgb, cname = arg
                slug = f"gym-iwf-change-plate-{fmtkg(kg)}kg"
                if only and only not in slug: continue
                mats = [mat("gym_hub_chrome", (0.82, 0.82, 0.84), 1.0, 0.14), mat("gym_insert_steel", (0.72, 0.72, 0.74), 1.0, 0.22),
                        mat(f"gym_rubber_{cname}", rgb, 0.0, 0.62)]
                o, nm, vol = plate_obj(slug, bumper_profile(D, T, change=True), mats)
                e = entry(slug, f"IWF change plate, {kg:g} kg ({cname})", "Bumper plates", "IWF change disc (colour-coded)",
                          f"Ø{D:g} mm · {T:g} mm thick · Ø50.4 mm hub · {kg:g} kg {cname}",
                          f"change plate fractional {kg:g}kg {cname} iwf weightlifting rubber coated",
                          f"Small IWF change disc ({kg:g} kg, {cname}): rubber-coated metal centre with an exposed chrome hub and a slightly raised rim.",
                          [["Mass", f"{kg:g} kg"], ["Diameter", f"{D:g} mm"], ["Thickness", f"{T:g} mm"], ["Hub opening", "50.4 mm"],
                           ["Colour", f"{cname} (IWF code)"], ["Origin", "Plate centre, axis = Y"]],
                          o, S("change", "wiki_bar"),
                          "Diameter, thickness and opening from a commercial IWF change-plate listing; IWF colour code (5 kg white, 2.5 kg red).", orbit="35deg 75deg auto")
            elif kind == "ipf":
                kg, D, T, rgb, cname, tsrc = arg
                slug = f"gym-ipf-steel-plate-{fmtkg(kg)}kg"
                if only and only not in slug: continue
                d, mcalc = solve_ipf(D, T, kg)
                loop, pinfo = ipf_profile(D, T, d)
                paint = mat("gym_chrome", (0.80, 0.80, 0.82), 1.0, 0.16) if rgb is None else mat(f"gym_powder_{cname}", rgb, 0.0, 0.38)
                mats = [paint, mat("gym_bare_steel", (0.58, 0.58, 0.60), 1.0, 0.30)]
                o, nm, vol = plate_obj(slug, loop, mats)
                info[slug + "_recess"] = round(d, 2); info[slug + "_mass"] = round(vol * RHO_STEEL, 3)
                e = entry(slug, f"IPF calibrated steel plate, {kg:g} kg ({cname})", "Calibrated steel plates", "IPF calibrated disc (colour-coded)",
                          f"Ø{D:g} mm · {T:g} mm wide · Ø50.4 mm hole · {kg:g} kg {cname}",
                          f"calibrated steel plate powerlifting ipf {kg:g}kg {cname} disc thin",
                          f"Thin calibrated steel powerlifting disc ({kg:g} kg, {cname}): raised hub and rim at full width with a recessed field. "
                          f"The recess ({d:.2f} mm per face) is solved so the modelled steel volume weighs {kg:g} kg at 7.85 g/cm³.",
                          [["Mass", f"{kg:g} kg (model {vol * RHO_STEEL:.2f} kg)"], ["Diameter", f"{D:g} mm"], ["Width at hub/rim", f"{T:g} mm"],
                           ["Field recess", f"{d:.2f} mm per face (solved)"], ["Centre hole", "50.4 mm"], ["Colour", f"{cname} (IPF code)"],
                           ["Origin", "Plate centre, axis = Y"]],
                          o, S("ipf_d", tsrc) + (S("ipf_col") if kg <= 5 else []),
                          "Diameter, hole and colour from the calibrated-plate product guide; width from the cited plate measurements; field recess derived from mass. Hub and rim widths representative.",
                          orbit="35deg 75deg auto")
            elif kind == "collar":
                slug = "gym-competition-collar-2_5kg"
                if only and only not in slug: continue
                o, d = build_comp_collar(slug)
                nm, vol = obj_stats(o)
                info[slug + "_D"] = round(d["D"], 1); info[slug + "_mass"] = round(vol * RHO_STEEL, 3)
                e = entry(slug, "Competition barbell collar, 2.5 kg", "Barbell collars", "IWF/IPF competition collar (2.5 kg)",
                          f"2.5 kg · Ø50 mm bore · 40 mm wide · Ø{d['D']:.0f} mm body",
                          "competition collar 2.5kg barbell lock clamp iwf ipf",
                          "Calibrated 2.5 kg competition collar for 50 mm sleeves: steel ring with a plate-side clamping flange, a radial clamp-screw boss and a lever "
                          f"with ball knob reaching the 180 mm envelope. Body diameter ({d['D']:.0f} mm) is solved so the steel weighs 2.5 kg.",
                          [["Mass", f"2.5 kg (model {vol * RHO_STEEL:.2f} kg)"], ["Bore", "50 mm"], ["Width", "40 mm"], ["Lever envelope", "Ø180 mm"],
                           ["Body diameter", f"{d['D']:.1f} mm (derived)"], ["Origin", "Plate-side face centre, axis = Z"]],
                          o, S("collar", "wiki_bar"),
                          "Bore, width, mass and 180 mm overall diameter from the IWF competition collar product sheet; body diameter derived from mass. Lever layout representative (no brand mechanism copied).",
                          orbit="30deg 55deg auto")
                rest = dict(elev=40, azim=-30)
            elif kind == "spring":
                slug = "gym-spring-clip-50mm"
                if only and only not in slug: continue
                o, nm, d = build_spring_clip(slug)
                e = entry(slug, "Spring clip collar, 50 mm", "Barbell collars", "Fits 50 mm Olympic sleeves",
                          "Ø48 mm relaxed bore · 5 mm wire · 3 coils · PVC grips",
                          "spring clip collar 50mm olympic barbell spring steel",
                          "Classic spring-steel clip for 50 mm sleeves: three close-wound coils with a relaxed bore just under 50 mm so it grips the sleeve, and two handles "
                          "with PVC grips that are squeezed together to open it.",
                          [["Fits", "50 mm (2 in) sleeves"], ["Relaxed bore", "48 mm"], ["Wire", "5 mm spring steel"], ["Coils", "3"],
                           ["Origin", "Coil axis = Z"]],
                          o, S("spring"),
                          "Sleeve fit and spring-steel material from the cited listing; wire gauge, coil count and handle length are representative of common spring clips (no published spec found).",
                          orbit="30deg 45deg auto")
                rest = dict(elev=55, azim=-20)
            elif kind == "kb":
                kg, rgb, cname = arg
                slug = f"gym-competition-kettlebell-{kg}kg"
                if only and only not in slug: continue
                o, d = build_kettlebell(slug, rgb)
                nm, vol = obj_stats(o)
                info[slug + "_window_h"] = round(d["window_h"], 1)
                e = entry(slug, f"Competition kettlebell, {kg} kg ({cname})", "Kettlebells", "Competition (girevoy) kettlebell, uniform size",
                          f"280 mm tall · Ø210 mm · Ø35 mm handle · {kg} kg {cname}",
                          f"kettlebell competition girevoy {kg}kg {cname} steel",
                          f"Steel competition kettlebell in the {cname} colour for {kg} kg. Every competition bell shares the same outside size; "
                          "heavier bells have less internal cavity. Flat 140 mm base, 120 x 60 mm window, bare steel handle.",
                          [["Mass", f"{kg} kg"], ["Height", "280 mm"], ["Body diameter", "210 mm"], ["Base diameter", "140 mm"],
                           ["Handle diameter", "35 mm"], ["Window", "120 mm wide x 60 mm high"], ["Colour", f"{cname}"], ["Origin", "Base centre"]],
                          o, S("kb_eleiko", "kb_bos", "kb_rogue"),
                          "Height and uniform sizing from the competition kettlebell product sheet; width, window and handle from Bells of Steel specs; 140 mm base from Rogue. Horn bend radius representative.",
                          orbit="20deg 70deg auto")
            elif kind == "db":
                slug = "gym-hex-dumbbell-10kg"
                if only and only not in slug: continue
                o, d = build_hex_dumbbell(slug)
                nm, vol = obj_stats(o)
                e = entry(slug, "Rubber hex dumbbell, 10 kg", "Dumbbells", "Commercial rubber hex dumbbell",
                          f"10 kg · {d['L']:.0f} mm long · {d['AF']:.0f} mm AF heads · Ø35 mm handle",
                          "hex dumbbell 10kg rubber hexagon knurled handle",
                          "Fixed 10 kg dumbbell with rubber-encased cast-iron hexagonal heads (they don't roll) and a 35 mm knurled steel handle. "
                          "Head size derived from mass: cast iron core plus 5 mm rubber shell.",
                          [["Mass", "10 kg"], ["Handle diameter", "35 mm"], ["Grip length", f"{d['GL']:.0f} mm"],
                           ["Head", f"{d['AF']:.0f} mm across flats x {d['HL']:.0f} mm"], ["Overall length", f"{d['L']:.0f} mm"], ["Origin", "Handle centre, axis = X"]],
                          o, S("db_rogue", "db_dec"),
                          "35 mm handle and rubber-coated cast iron construction from the cited listings; head size computed for 10 kg (iron 7.2 g/cm³, rubber 1.3 g/cm³); 130 mm grip length representative.",
                          orbit="25deg 65deg auto")
                rest = dict(elev=28, azim=-35)
            export_glb(o, os.path.join(ROOT, "models", slug + ".glb"))
            render_thumb(o, os.path.join(ROOT, "thumbs", slug + ".jpg"), **rest)
            nm2, _ = obj_stats(o)
            info[slug + "_nonmanifold"] = nm2; info[slug + "_tris"] = e["tris"]; info[slug + "_sec"] = round(time.time() - t0, 1)
            info[slug + "_dims_mm"] = [round(x * 1000, 1) for x in o.dimensions]
            entries.append(e)
            print("DONE", slug, e["tris"], "nonmanifold", nm2, flush=True)
        except Exception:
            errors.append(slug + ": " + traceback.format_exc())
            print(errors[-1], flush=True)
    return entries, info, errors

def main():
    exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
    G['gpu_setup']()
    only = os.environ.get("GYM_ONLY", "")
    entries, info, errors = run(only)
    if not only:
        G['save_catalog'](NAME, entries)
    else:
        with open(os.path.join(ROOT, "generators", "logs", NAME + ".partial.json"), "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=1)
    G['mark_done'](NAME, {"n": len(entries), "info": info, "errors": errors})

if HAVE_BPY and __name__ == "__main__":
    try:
        main()
    except Exception:
        try:
            with open(os.path.join(ROOT, "generators", "logs", NAME + ".done.json"), "w") as f:
                json.dump({"fatal": traceback.format_exc()}, f)
        except Exception:
            pass
        raise
