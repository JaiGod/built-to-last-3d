"""Built to Last — ASTM B88 copper water tube (Types L and M) and ASME B16.22 wrought-copper solder fittings.
Run in background:  blender -b generators/studio.blend --python generators/copper.py
Tables in inches; geometry built in mm, scaled to metres at the end.
"""
import bpy, os, sys, math, json, bmesh, time, traceback
from mathutils import Vector, Matrix
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
NAME = "copper"
IN = 25.4
SIZES = ["1/2", "3/4", "1"]
SL = {"1/2": "0_5", "3/4": "0_75", "1": "1"}

# ASTM B88 tube: OD, wall Type L, wall Type M (in)
TUBE = {"1/2": (0.625, 0.040, 0.028), "3/4": (0.875, 0.045, 0.032), "1": (1.125, 0.050, 0.035)}
# ASME B16.22 minimum cup depth (CDA Copper Tube Handbook Table 10)
CUP = {"1/2": 0.500, "3/4": 0.750, "1": 0.910}
CLR = 0.004                      # diametral solder clearance modelled (CDA Table 10 range 0.001-0.010 in)
WW = {s: TUBE[s][0] - 2 * TUBE[s][1] for s in SIZES}   # waterway = Type L tube ID
# fitting body OD from manufacturer sheets (overall width of 1/2 SR elbow; tee widths)
FOD = {"1/2": 0.70, "3/4": 0.94, "1": 1.21}
# coupling with stop: overall length, socket depth (distributor table)
COUP = {"1/2": (1 + 1/16, 0.5), "3/4": (1 + 9/16, 0.75), "1": (1 + 15/16, 15/16)}
# flush cap: overall length, socket depth (distributor table)
CAP = {"1/2": (5/8, 0.5), "3/4": (7/8, 0.75), "1": (1 + 1/16, 29/32)}
# short-radius 90 elbow: centre-to-face, body OD (manufacturer sheets)
EL90 = {"1/2": (1.24 - 0.35, 0.70), "1": (1.91, 1.21)}
# tee: centre-to-face, body OD, overall height (manufacturer CAD sheets)
TEE = {"1/2": (0.79, 0.69, 1.13), "3/4": (1.21, 0.94, 1.68), "1": (1.51, 1.21, 2.11)}
# ASME B1.20.1 NPT: TPI, E1, L1, L2
NPT = {"1/2": (14, 0.77843, 0.320, 0.5337), "3/4": (14, 0.98887, 0.339, 0.5457), "1": (11.5, 1.23863, 0.400, 0.6828)}
# male adapter C x MNPT: overall length, socket depth (distributor); hex AF (3/4 from mfr sheet, others same clearance over pipe OD)
MA = {"1/2": (1 + 3/32, 0.5, 15/16), "3/4": (1.5, 0.75, 1.125), "1": (1 + 11/16, 29/32, 1 + 7/16)}
MA_HEX_LEN = 0.25
# female adapter C x FNPT: overall length, socket depth (distributor); hex AF (3/4 from mfr sheet, others same clearance)
FA = {"1/2": (1 + 3/8, 0.5, 1 + 3/16), "3/4": (1.75, 0.75, 1.40), "1": (2.0, 29/32, 1 + 11/16)}
PIPE_OD = {"1/2": 0.840, "3/4": 1.050, "1": 1.315}

S_B88 = [{"label": "Engineering ToolBox — ASTM B88 copper water tube dimensions (Types K, L, M)", "url": "https://engineeringtoolbox.com/astm-copper-tubes-d_779.html"},
         {"label": "Copper Development Association — Copper Tube Handbook, standard tube types", "url": "https://www.copper.org/applications/plumbing/cth/standard-tubes/cth_1stand_type.php"}]
S_CUP = {"label": "CDA Copper Tube Handbook Table 10 — tube OD and fitting cup depth per size", "url": "https://copper.org/applications/plumbing/cth/technical-data/tables/cth_table10.php"}
S_COUP = {"label": "McMaster-Carr — copper solder-joint couplings with center stop (length, socket depth)", "url": "https://www.mcmaster.com/products/solder-joint-tube-couplings/"}
S_CAP = {"label": "McMaster-Carr — copper solder-joint tube caps (length, socket depth)", "url": "https://www.mcmaster.com/products/metal-solder-joint-tube-caps/"}
S_ADP = {"label": "McMaster-Carr — copper solder × NPT adapters (length, socket depth)", "url": "https://www.mcmaster.com/products/solder-joint-socket-weld-tube-adapters/"}
S_EL12 = {"label": "Wrot copper 1/2 C×C short-radius 90° elbow spec sheet (overall 1.24 × 1.24 × 0.70 in)", "url": "https://assets.unilogcorp.com/267/ITEM/DOC/Streamline_W01622_Specification_Sheet.pdf"}
S_EL1 = {"label": "Wrot copper 1×3/4 C×C short-radius 90° elbow CAD sheet (1-in leg centre-to-face 1.91 in)", "url": "https://res.cloudinary.com/dzhpkjoqj/TradeService/MuellerIndustries-MuellerStreamlineCo_00942_1_CAD.pdf"}
S_EL1b = {"label": "Wrot copper 1 in street 90° elbow CAD sheet (cup-leg centre-to-face 1.97 in, body Ø 1.21 in)", "url": "https://res.cloudinary.com/dzhpkjoqj/TradeService/MuellerIndustries-MuellerStreamlineCo_00949_1_CAD.pdf"}
S_TEE = {"1/2": {"label": "Wrot copper 1/2 C×C×C tee CAD sheet", "url": "https://res.cloudinary.com/dzhpkjoqj/TradeService/MuellerIndustries-MuellerStreamlineCo_00200_1_CAD.pdf"},
         "3/4": {"label": "Wrot copper 3/4 C×C×C tee CAD sheet", "url": "https://res.cloudinary.com/dzhpkjoqj/TradeService/MuellerIndustries-MuellerStreamlineCo_00201_1_CAD.pdf"},
         "1": {"label": "Wrot copper 1 C×C×C tee CAD sheet", "url": "https://res.cloudinary.com/dzhpkjoqj/TradeService/MuellerIndustries-MuellerStreamlineCo_00179_1_CAD.pdf"}}
S_MAHEX = {"label": "Wrot copper 3/4 C×MPT male adapter CAD sheet (hex 1.13 in, thread 0.63 in, hex 0.25 in)", "url": "https://res.cloudinary.com/dzhpkjoqj/TradeService/MuellerIndustries-MuellerStreamlineCo_00203_1_CAD.pdf"}
S_FAHEX = {"label": "Wrot copper C×FPT female adapter CAD sheet (3/4 FPT hex 1.40 in)", "url": "https://res.cloudinary.com/dzhpkjoqj/TradeService/MuellerIndustries-MuellerStreamlineCo_00204_1_CAD.pdf"}
S_NPT = {"label": "ASME B1.20.1 NPT thread dimensions table", "url": "https://www.chicagotube.com/products-2/valves-fittings/asme-standard-taper-pipe-thread-dimensions/"}


def mat_cu():
    return G['material']("Copper_Wrought_Satin", (0.955, 0.637, 0.538), 1.0, 0.30)


def fr(x):
    w = int(x + 1e-9); f = x - w
    if f < 1e-6: return f"{w}"
    for d in (2, 4, 8, 16, 32):
        n = round(f * d)
        if abs(n / d - f) < 1e-4:
            g = math.gcd(n, d); n //= g; dd = d // g
            return f"{w}-{n}/{dd}" if w else f"{n}/{dd}"
    return f"{x:.3f}"


def ins(x):
    return f"{x:.3f} in ({x * IN:.1f} mm)"


# ---------------- geometry helpers (mm) ----------------
def ring(bm, r, z, N):
    return [bm.verts.new((r * math.cos(2 * math.pi * j / N), r * math.sin(2 * math.pi * j / N), z)) for j in range(N)]


def bridge(bm, a, b, N):
    for j in range(N):
        try: bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))
        except ValueError: pass


def fan(bm, rg, z, N):
    c = bm.verts.new((0, 0, z))
    for j in range(N):
        try: bm.faces.new((rg[j], rg[(j + 1) % N], c))
        except ValueError: pass


def lathe_loop(bm, prof, N):
    rings = [ring(bm, r, z, N) for r, z in prof]
    for i in range(len(rings)):
        bridge(bm, rings[i], rings[(i + 1) % len(rings)], N)


def lathe_solid(bm, prof, N):
    rings = [ring(bm, r, z, N) for r, z in prof]
    for i in range(len(rings) - 1):
        bridge(bm, rings[i], rings[i + 1], N)
    fan(bm, rings[0], prof[0][1], N); fan(bm, rings[-1], prof[-1][1], N)


def obj_from_bm(bm, name, d=None):
    if d is not None:
        rot = Vector(d).normalized().to_track_quat('Z', 'Y').to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=rot, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    return o


def boolean_build(base, unions, cuts):
    for i, o in enumerate(unions):
        m = base.modifiers.new(f"u{i}", 'BOOLEAN'); m.operation = 'UNION'; m.object = o; m.solver = 'EXACT'
    for i, o in enumerate(cuts):
        m = base.modifiers.new(f"d{i}", 'BOOLEAN'); m.operation = 'DIFFERENCE'; m.object = o; m.solver = 'EXACT'
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(base.evaluated_get(dg))
    for o in [base] + unions + cuts:
        bpy.data.objects.remove(o, do_unlink=True)
    bm = bmesh.new(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    return bm


def finalize(bm, name, weld=2e-3):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=weld)
    for v in bm.verts: v.co *= 0.001
    manifold = all(e.is_manifold for e in bm.edges)
    o = G['finish'](bm, name, mat_cu())
    return o, manifold


def dims(size):
    od = TUBE[size][0]
    return dict(cup_r=(od + CLR) / 2 * IN, ww_r=WW[size] / 2 * IN, R=FOD[size] / 2 * IN)


# ---------------- builders ----------------
def build_tube(size, typ, L_in=24.0):
    od, wl, wm = TUBE[size]; w = wl if typ == "L" else wm
    ro = od / 2 * IN; ri = (od / 2 - w) * IN; L = L_in * IN
    bm = bmesh.new(); lathe_loop(bm, [(ri, 0), (ro, 0), (ro, L), (ri, L)], 96)
    return finalize(bm, f"cu_tube_{typ}_{size}", weld=1e-4)


def build_coupling(size):
    d = dims(size); L, dep = [v * IN for v in COUP[size]]
    cr, R = d['cup_r'], d['R']; h = L / 2; c = 0.35; ci = 0.35
    g = 0.5 * (L - 2 * dep)               # half width of rolled stop
    gd = 0.45                               # rolled groove depth (outside) / bead height (inside)
    prof = [(R - c, -h), (R, -h + c), (R, -g), (R - gd, -0.25 * g), (R - gd, 0.25 * g), (R, g), (R, h - c), (R - c, h),
            (cr + ci, h), (cr, h - ci), (cr, g), (cr - gd, 0.25 * g), (cr - gd, -0.25 * g), (cr, -g), (cr, -h + ci), (cr + ci, -h)]
    bm = bmesh.new(); lathe_loop(bm, prof, 72)
    return finalize(bm, f"cu_coupling_{size}", weld=1e-4)


def build_cap(size):
    d = dims(size); L, dep = [v * IN for v in CAP[size]]
    cr, R = d['cup_r'], d['R']; c = 0.35; ci = 0.35; rc = 1.2
    prof = [(cr, dep), (cr, ci), (cr + ci, 0), (R - c, 0), (R, c), (R, L - rc)]
    for k in range(1, 7):
        a = math.radians(90 * k / 6)
        prof.append((R - rc + rc * math.cos(a), L - rc + rc * math.sin(a)))
    bm = bmesh.new(); lathe_solid(bm, prof, 72)
    return finalize(bm, f"cu_cap_{size}", weld=1e-4)


def build_elbow90(size, N=64, nb=28):
    d = dims(size); CF = EL90[size][0] * IN; R = EL90[size][1] / 2 * IN
    dep = CUP[size] * IN; cr, wr = d['cup_r'], d['ww_r']
    Rb = CF - dep; c = 0.35; ci = 0.35; sh = cr - wr
    # stations along leg 1 from face (x=CF) to bend start (x=Rb): (distance from face, r_out, r_in)
    leg = [(0, R - c, cr + ci), (c, R, cr), (dep, R, cr)]
    arcL = Rb * math.pi / 2
    st = []
    for s, ro, ri in leg:
        st.append((Vector((CF - s, 0, 0)), Vector((-1, 0, 0)), ro, ri))
    for k in range(nb + 1):
        a = math.radians(-90 - 90 * k / nb)
        p = Vector((Rb + Rb * math.cos(a), Rb + Rb * math.sin(a), 0))
        t = Vector((-math.sin(a), math.cos(a), 0)) * -1
        sk = arcL * min(k, nb - k) / nb
        ri = wr + (cr - wr) * max(0.0, 1.0 - sk / sh)          # 45-deg tube stop shoulder at the cup bottom
        st.append((p, t, R, ri))
    for s, ro, ri in reversed(leg):
        st.append((Vector((0, CF - s, 0)), Vector((0, 1, 0)), ro, ri))
    Z = Vector((0, 0, 1))
    bm = bmesh.new(); outs = []; inns = []
    for p, t, ro, ri in st:
        n2 = t.normalized().cross(Z)
        oring = []; iring = []
        for j in range(N):
            th = 2 * math.pi * j / N
            dv = n2 * math.cos(th) + Z * math.sin(th)
            oring.append(bm.verts.new(p + dv * ro)); iring.append(bm.verts.new(p + dv * ri))
        outs.append(oring); inns.append(iring)
    for i in range(len(st) - 1):
        bridge(bm, outs[i], outs[i + 1], N); bridge(bm, inns[i], inns[i + 1], N)
    bridge(bm, outs[0], inns[0], N); bridge(bm, outs[-1], inns[-1], N)
    o, mf = finalize(bm, f"cu_elbow90_{size}", weld=1e-4)
    return (o, mf), dict(CF=CF / IN, R=R / IN, Rb=Rb / IN, dep=dep / IN)


def socket_cutter(name, dvec, zb, zf, cr, ci, N):
    prof = [(cr, zb), (cr, zf - ci), (cr + ci, zf), (cr + ci + 1.0, zf + 1.0)]
    bm = bmesh.new(); lathe_solid(bm, prof, N)
    return obj_from_bm(bm, name, dvec)


def cyl(name, dvec, z0, z1, r, N):
    bm = bmesh.new(); lathe_solid(bm, [(r, z0), (r, z1)], N)
    return obj_from_bm(bm, name, dvec)


def hub(name, dvec, z0, z1, R, c, N):
    bm = bmesh.new(); lathe_solid(bm, [(R, z0), (R, z1 - c), (R - c, z1)], N)
    return obj_from_bm(bm, name, dvec)


def build_tee(size, var=0):
    d = dims(size); CF, OD, H = TEE[size]; CF *= IN; R = OD / 2 * IN
    dep = CUP[size] * IN; cr, wr = d['cup_r'], d['ww_r']
    N = 64 + 8 * var; kk = (0.999, 0.997, 0.995, 0.993)[var]; c = 0.35
    X = Vector((1, 0, 0)); Y = Vector((0, 1, 0))
    bm = bmesh.new(); lathe_solid(bm, [(R - c, -CF), (R, -CF + c), (R, CF - c), (R - c, CF)], N)
    base = obj_from_bm(bm, "run", X)
    unions = [hub("branch", Y, 0, CF, R * kk, c, N)]
    cuts = [socket_cutter(f"sock{i}", dv, CF - dep, CF, cr, 0.35, N) for i, dv in enumerate([X, -X, Y])]
    cuts.append(cyl("runbore", X, -(CF - dep + 0.5), CF - dep + 0.5, wr, N))
    cuts.append(cyl("brbore", Y, 0, CF - dep + 0.5, wr * kk, N))
    bm = boolean_build(base, unions, cuts)
    o, mf = finalize(bm, f"cu_tee_{size}")
    return (o, mf), dict(CF=CF / IN, OD=OD, H=H, dep=dep / IN)


def npt_helix(bm, P, Lt, N, rfun):
    old = G['PH']; G['PH'] = (0.0, 0.038, 0.5, 0.538)    # NPT 60deg form, h = 0.8P, small flats
    try:
        G['helix_surface'](bm, P, 0.0, Lt, N, rfun)
    finally:
        G['PH'] = old
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, Lt, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    return bot, top


def build_ma(size):
    """Male adapter C x MNPT. z=0 solder-cup face (opening -z), thread tip at z=L (+z)."""
    d = dims(size); L, dep, s = MA[size]; L *= IN; dep *= IN; s *= IN
    tpi, E1, L1, L2 = NPT[size]; P = IN / tpi; E0 = (E1 - L1 / 16.0) * IN
    Lt = L2 * IN + 1.2 * P; zt0 = L - Lt; hl = MA_HEX_LEN * IN; zh0 = zt0 - hl
    cr, wr, R = d['cup_r'], d['ww_r'], d['R']; N = 96; c = 0.35; ci = 0.35
    hh = 0.4 * P
    def rfun(zl, k):
        z = zl + zt0; dtip = L - z
        rp = E0 / 2 + dtip / 32.0
        crest, root = rp + hh, rp - hh
        r = (crest, crest, root, root)[k]
        r = min(r, E0 / 2 - 1.3 * hh + dtip)                 # 45 deg tip chamfer
        u = min(1.0, zl / (1.5 * P)); f = 1 - u * u * (3 - 2 * u)
        return max(r, root + (crest - root) * f)               # thread vanish at the hex
    bm = bmesh.new()
    bot, top = npt_helix(bm, P, Lt, N, rfun)
    for v in bm.verts: v.co.z += zt0
    rc = 0.49 * s; t30 = math.tan(math.radians(30)); hr = lambda j: G['hex_r'](s, j, N)
    zb = lambda j: (hr(j) - rc) * t30
    specs = [lambda j: (wr + ci, L), lambda j: (wr, L - ci), lambda j: (wr, dep + (cr - wr)), lambda j: (cr, dep),
             lambda j: (cr, ci), lambda j: (cr + ci, 0), lambda j: (R - c, 0), lambda j: (R, c),
             lambda j: (R, zh0 - (rc - R)), lambda j: (rc, zh0), lambda j: (hr(j), zh0 + zb(j)),
             lambda j: (hr(j), zt0 - zb(j)), lambda j: (rc, zt0)]
    last = G['add_rings'](bm, top, specs, N)
    bridge(bm, last, bot, N)
    o, mf = finalize(bm, f"cu_male_adapter_{size}", weld=1e-4)
    return (o, mf), dict(L=L / IN, dep=dep / IN, s=s / IN, Lt=Lt / IN, tpi=tpi, E0=E0 / IN)


def build_fa(size):
    """Female adapter C x FNPT. z=0 solder-cup face (opening -z), thread mouth at z=L (+z)."""
    d = dims(size); L, dep, s = FA[size]; L *= IN; dep *= IN; s *= IN
    tpi, E1, L1, L2 = NPT[size]; P = IN / tpi; E1 *= IN
    Lt = L2 * IN; zt0 = L - Lt; hl = Lt + 0.06 * IN; zh0 = L - hl
    cr, wr, R = d['cup_r'], d['ww_r'], d['R']; N = 96; c = 0.35; ci = 0.35
    hh = 0.4 * P; rcs = E1 / 2 + hh + 0.25 * P; tn = math.tan(math.radians(60))
    def rfun(zl, k):
        z = zl + zt0
        rp = E1 / 2 - (L - z) / 32.0
        r = (rp - hh, rp - hh, rp + hh, rp + hh)[k]
        r = min(r, rp - hh + zl * 0.6)                         # thread fades to minor dia at inner end
        return max(r, rcs - (L - z) * tn)                      # 120 deg countersink at the mouth
    bm = bmesh.new()
    bot, top = npt_helix(bm, P, Lt, N, rfun)
    for v in bm.verts: v.co.z += zt0
    rc = 0.49 * s; t30 = math.tan(math.radians(30)); hr = lambda j: G['hex_r'](s, j, N)
    zb = lambda j: (hr(j) - rc) * t30
    specs = [lambda j: (rc, L), lambda j: (hr(j), L - zb(j)), lambda j: (hr(j), zh0 + zb(j)), lambda j: (rc, zh0),
             lambda j: (R, zh0 - (rc - R)), lambda j: (R, c), lambda j: (R - c, 0), lambda j: (cr + ci, 0),
             lambda j: (cr, ci), lambda j: (cr, dep), lambda j: (wr, dep + (cr - wr)), lambda j: (wr, zt0)]
    last = G['add_rings'](bm, top, specs, N)
    bridge(bm, last, bot, N)
    o, mf = finalize(bm, f"cu_female_adapter_{size}", weld=1e-4)
    return (o, mf), dict(L=L / IN, dep=dep / IN, s=s / IN, Lt=Lt / IN, tpi=tpi, hl=hl / IN)


# ---------------- run ----------------
def entry(slug, name, key, kw, summary, specs, o, sources, reference, standard, family="Copper pipe & solder fittings"):
    return {"slug": slug, "name": name, "family": family, "standard": standard, "category": "Plumbing",
            "key": key, "keywords": kw, "summary": summary, "specs": specs, "tris": G['tri_count'](o),
            "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "25deg 60deg auto",
            "sources": sources, "reference": reference}


def out(o, slug, rest="upright", elev=28, azim=-35):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    bpy.context.view_layer.update()
    mx = max(o.dimensions)
    if mx > 0.15:                                  # long items: shrink only for the thumbnail render
        k = 0.15 / mx; o.scale = (k, k, k); bpy.context.view_layer.update()
    G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest=rest, elev=elev, azim=azim)
    o.scale = (1, 1, 1)


def cup_specs(size, dep):
    return [["Tube OD accepted", ins(TUBE[size][0])], ["Cup Ø (modelled)", ins(TUBE[size][0] + CLR)],
            ["Cup depth (modelled / B16.22 min)", f"{dep:.3f} in / {CUP[size]:.3f} in"], ["Waterway Ø", ins(WW[size])]]


def run(only=None):
    entries = []; report = {}
    jobs = [("tube", s, t) for t in ("L", "M") for s in SIZES]
    jobs += [(k, s, None) for k in ("coupling", "el90", "tee", "cap", "ma", "fa") for s in SIZES]
    jobs = [j for j in jobs if not (j[0] == "el90" and j[1] not in EL90)]
    if only: jobs = [j for j in jobs if (j[0], j[1]) in only]
    for kind, size, typ in jobs:
        G['clear_scene_objects']()
        sl = SL[size]
        try:
            od = TUBE[size][0]
            if kind == "tube":
                (o, mf) = build_tube(size, typ); w = TUBE[size][1 if typ == "L" else 2]
                slug = f"copper-tube-type{typ.lower()}-{sl}in-2ft"
                out(o, slug, rest="side", elev=24, azim=-62)
                e = entry(slug, f"{size} in Type {typ} copper tube, 2 ft",
                          f"OD {od:.3f} in · wall {w:.3f} in · 24 in long",
                          f"copper pipe tube type {typ.lower()} {size} inch astm b88 water line hard drawn sweat",
                          f"{size} in nominal ASTM B88 Type {typ} seamless copper water tube cut to a 2 ft (609.6 mm) length with square ends. "
                          f"Actual OD is 1/8 in over nominal; Type {typ} {'is the thicker, general-purpose wall' if typ == 'L' else 'is the thinner wall used for domestic water lines'}.",
                          [["Nominal size", f"{size} in"], ["Outside diameter", ins(od)], ["Wall thickness", ins(w)],
                           ["Inside diameter", ins(od - 2 * w)], ["Length", "24 in (609.6 mm)"], ["Temper", "Drawn (hard), C12200 copper"],
                           ["Origin", "Centre of one end face, tube axis +Z"]],
                          o, S_B88, f"ASTM B88 Type {typ} OD and nominal wall.", f"ASTM B88 Type {typ}")
            elif kind == "coupling":
                (o, mf) = build_coupling(size); L, dep = COUP[size]
                slug = f"copper-coupling-{sl}in"; out(o, slug, elev=34, azim=-30)
                e = entry(slug, f"{size} in copper coupling with stop", f"C × C · L {fr(L)} in · Ø {FOD[size]:.2f} in",
                          f"copper coupling sweat solder {size} inch c x c rolled stop wrot b16.22",
                          f"Wrought-copper sweat coupling joining two {size} in tubes: two solder cups separated by a rolled tube stop "
                          "(the groove you can see outside is the dimple that forms the stop inside).",
                          [["Overall length", ins(L)], ["Body OD", ins(FOD[size])]] + cup_specs(size, dep) + [["Stop", "Rolled (dimpled) centre stop"], ["Origin", "Coupling centre on axis"]],
                          o, [S_COUP, S_CUP, S_EL12], "Length and socket depth from distributor table; cup depth per ASME B16.22 (CDA Table 10).", "ASME B16.22")
            elif kind == "cap":
                (o, mf) = build_cap(size); L, dep = CAP[size]
                slug = f"copper-cap-{sl}in"; out(o, slug, elev=38, azim=-30)
                e = entry(slug, f"{size} in copper tube cap", f"C · L {fr(L)} in · Ø {FOD[size]:.2f} in",
                          f"copper cap end cap sweat solder {size} inch wrot b16.22 stub out",
                          f"Wrought-copper flush end cap for {size} in tube: one solder cup and a flat end wall with a rounded rim.",
                          [["Overall length", ins(L)], ["Body OD", ins(FOD[size])], ["End wall", ins(L - dep)]] + cup_specs(size, dep) +
                          [["Origin", "Cup face centre, closed end +Z"]],
                          o, [S_CAP, S_CUP], "Length and socket depth from distributor table; cup per ASME B16.22.", "ASME B16.22")
            elif kind == "el90":
                for var in range(3):
                    G['clear_scene_objects']()
                    (o, mf), i = build_elbow90(size, N=64 + 8 * var)
                    if mf: break
                slug = f"copper-elbow90-{sl}in"; out(o, slug, elev=40, azim=-25)
                srcs = [S_EL12, S_CUP] if size == "1/2" else [S_EL1, S_EL1b, S_CUP]
                note = "" if size == "1/2" else " Centre-to-face taken from the 1-in leg of the matching short-radius 1×3/4 elbow sheet (the 1×1 sheet could not be retrieved); cross-checked against the 1-in street elbow's cup leg (1.97 in)."
                e = entry(slug, f"{size} in copper 90° elbow", f"C × C · centre-to-face {i['CF']:.2f} in · Ø {i['R'] * 2:.2f} in",
                          f"copper 90 degree elbow ell sweat solder {size} inch short radius c x c wrot b16.22",
                          f"Short-radius wrought-copper 90° elbow for {size} in tube: straight solder cups on both legs and a tight bent body.",
                          [["Centre to face", ins(i['CF'])], ["Laying length", ins(i['CF'] - i['dep'])], ["Body OD", ins(i['R'] * 2)],
                           ["Bend centreline radius", ins(i['Rb'])]] + cup_specs(size, i['dep']) + [["Origin", "Intersection of centrelines"]],
                          o, srcs, "Overall/centre-to-face dims from manufacturer sheet; cup depth per ASME B16.22." + note, "ASME B16.22")
            elif kind == "tee":
                for var in range(4):
                    G['clear_scene_objects']()
                    (o, mf), i = build_tee(size, var)
                    if mf: break
                slug = f"copper-tee-{sl}in"; out(o, slug, elev=40, azim=-25)
                e = entry(slug, f"{size} in copper tee", f"C × C × C · L {2 * i['CF']:.2f} in · H {i['H']:.2f} in",
                          f"copper tee sweat solder {size} inch equal tee c x c x c wrot b16.22",
                          f"Equal wrought-copper tee for {size} in tube: three solder cups on a through run with a branch.",
                          [["Overall length", ins(2 * i['CF'])], ["Overall height", ins(i['H'])], ["Centre to face", ins(i['CF'])],
                           ["Body OD", ins(i['OD'])]] + cup_specs(size, i['dep']) + [["Origin", "Intersection of centrelines"]],
                          o, [S_TEE[size], S_CUP], "Length/height/OD from manufacturer CAD sheet; cup depth per ASME B16.22.", "ASME B16.22")
            elif kind == "ma":
                (o, mf), i = build_ma(size); tpi, E1, L1, L2 = NPT[size]
                slug = f"copper-male-adapter-{sl}in"; out(o, slug, elev=30, azim=-35)
                e = entry(slug, f"{size} in copper male adapter", f"C × {size}-{fr(tpi)} MNPT · L {fr(i['L'])} in · hex {fr(i['s'])} in",
                          f"copper male adapter mpt mip mnpt sweat solder {size} inch c x m thread",
                          f"Wrought-copper adapter from a {size} in solder cup to a male NPT thread, with a wrench hex. "
                          "The thread is a true helical 60° NPT form on a 1:16 taper (pitch Ø E0 at the tip per ASME B1.20.1).",
                          [["Overall length", ins(i['L'])], ["Hex across flats", ins(i['s'])], ["Hex length", ins(MA_HEX_LEN)],
                           ["Thread", f"{size}-{fr(tpi)} NPT (external)"], ["Pitch Ø at tip E0", ins(i['E0'])],
                           ["Effective thread L2", ins(L2)], ["Modelled thread length", ins(i['Lt'])]] + cup_specs(size, i['dep']) +
                          [["Origin", "Cup face centre, thread end +Z"]],
                          o, [S_ADP, S_MAHEX, S_NPT], "Length/socket from distributor table; 3/4 hex per manufacturer sheet, 1/2 and 1 hex sized with the same clearance over the pipe-thread OD; NPT per ASME B1.20.1.",
                          "ASME B16.22 / ASME B1.20.1")
            else:
                (o, mf), i = build_fa(size); tpi, E1, L1, L2 = NPT[size]
                slug = f"copper-female-adapter-{sl}in"; out(o, slug, elev=48, azim=-30)
                e = entry(slug, f"{size} in copper female adapter", f"C × {size}-{fr(tpi)} FNPT · L {fr(i['L'])} in · hex {fr(i['s'])} in",
                          f"copper female adapter fpt fip fnpt sweat solder {size} inch c x f thread",
                          f"Wrought-copper adapter from a {size} in solder cup to a female NPT thread inside a wrench hex. "
                          "The internal thread is a true helical 60° NPT form on a 1:16 taper with pitch Ø E1 at the face.",
                          [["Overall length", ins(i['L'])], ["Hex across flats", ins(i['s'])], ["Hex length", ins(i['hl'])],
                           ["Thread", f"{size}-{fr(tpi)} NPT (internal)"], ["Pitch Ø at face E1", ins(E1)], ["Effective thread L2", ins(L2)]] +
                          cup_specs(size, i['dep']) + [["Origin", "Cup face centre, thread end +Z"]],
                          o, [S_ADP, S_FAHEX, S_NPT], "Length/socket from distributor table; 3/4 hex per manufacturer sheet, 1/2 and 1 hex sized with the same clearance over the pipe-thread OD; NPT per ASME B1.20.1.",
                          "ASME B16.22 / ASME B1.20.1")
            entries.append(e); report[slug] = {"tris": e["tris"], "manifold": mf}
            print("OK", slug, e["tris"], mf, flush=True)
        except Exception:
            report[f"{kind}-{size}-{typ}"] = {"error": traceback.format_exc()}
            print("FAIL", kind, size, traceback.format_exc(), flush=True)
    return entries, report


try:
    G['gpu_setup'](); t = time.time()
    only = None
    if os.environ.get("CU_ONLY"):
        only = [tuple(x.split(":")) for x in os.environ["CU_ONLY"].split(",")]
    entries, report = run(only)
    if not only:
        G['save_catalog']("copper", entries)
    G['mark_done'](NAME, {"ok": True, "n": len(entries), "secs": round(time.time() - t, 1), "report": report})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
