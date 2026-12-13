"""Built to Last — PVC Schedule 40 pipe (ASTM D1785) and socket fittings (ASTM D2466).
Run in background:  blender -b generators/studio.blend --python generators/pvc.py
All tables in inches; geometry built in mm, scaled to metres at the end.
"""
import bpy, os, sys, math, json, bmesh, time, traceback
from mathutils import Vector, Matrix
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
NAME = "pvc"
IN = 25.4

SIZES = ["1/2", "3/4", "1", "1-1/4", "1-1/2", "2"]
SLUG = {"1/2": "0_5", "3/4": "0_75", "1": "1", "1-1/4": "1_25", "1-1/2": "1_5", "2": "2", "3": "3", "4": "4"}

# ASTM D1785 Schedule 40: OD, minimum wall (in)
PIPE = {"1/2": (0.840, 0.109), "3/4": (1.050, 0.113), "1": (1.315, 0.133), "1-1/4": (1.660, 0.140),
        "1-1/2": (1.900, 0.145), "2": (2.375, 0.154), "3": (3.500, 0.216), "4": (4.500, 0.237)}
# ASTM D2466 Table 1 tapered sockets: A entrance dia, B bottom dia, C min depth, D waterway dia,
# E min socket wall, F min body wall (in)
SOCK = {"1/2": (0.848, 0.836, 0.688, 0.578, 0.109, 0.136), "3/4": (1.058, 1.046, 0.719, 0.740, 0.113, 0.141),
        "1": (1.325, 1.310, 0.875, 0.990, 0.133, 0.166), "1-1/4": (1.670, 1.655, 0.938, 1.335, 0.140, 0.175),
        "1-1/2": (1.912, 1.894, 1.094, 1.564, 0.145, 0.181), "2": (2.387, 2.369, 1.156, 2.021, 0.154, 0.193)}
# Manufacturer Sch 40 dimension sheet (industry part-number series 429/406/417/401/447/435), inches
COUP = {"1/2": (1+19/32, 1+3/32, 3/32), "3/4": (2+3/32, 1+5/16, 3/32), "1": (2+1/8, 1+9/16, 1/8),
        "1-1/4": (2+11/32, 2.0, 3/32), "1-1/2": (2+5/8, 2+7/32, 1/8), "2": (2+7/8, 2.75, 1/8)}      # L, M, N
EL90 = {"1/2": (1/2, 1.25, 1+1/16), "3/4": (1/2, 1.5, 1+5/16), "1": (11/16, 1+13/16, 1+5/8),
        "1-1/4": (1+1/32, 2+7/32, 1+31/32), "1-1/2": (1.0, 2+5/16, 2.25), "2": (1+9/32, 2+21/32, 2.75)}  # G, H, M
EL45 = {"1/2": (1.0, 1/4, 1+3/16), "3/4": (1+5/16, 5/16, 1+5/16), "1": (1+13/32, 9/32, 1+5/8),
        "1-1/4": (1+5/8, 3/8, 1+31/32), "1-1/2": (1.75, 7/16, 2+7/32), "2": (2.0, 5/8, 2.75)}       # H, J, M
TEE = {"1/2": (1/2, 1.25, 2.5, 1+1/16), "3/4": (9/16, 1+9/16, 3+1/8, 1+5/16), "1": (11/16, 1.75, 3.5, 1+5/8),
       "1-1/4": (7/8, 2+1/8, 4.25, 1+15/16), "1-1/2": (1+1/16, 2+3/8, 4.75, 2+7/32), "2": (1+5/16, 2+11/16, 5+3/8, 2+23/32)}  # G, H, L, M
CAP = {"1/2": (1+3/32, 1+1/32), "3/4": (1+5/16, 1+5/16), "1": (1+9/16, 1+9/16), "1-1/4": (1+31/32, 1.75),
       "1-1/2": (2.25, 1+7/8), "2": (2+23/32, 2+1/32)}                                            # M, W
FA = {"1/2": (1+9/16, 1+3/32, 1/8), "3/4": (1+13/16, 1+5/16, 1/8), "1": (2+7/32, 1+5/8, 9/32),
      "1-1/4": (2+9/32, 1+31/32, 1/16), "1-1/2": (2+5/16, 2+7/32, 3/32), "2": (2.5, 2.75, 1/8)}    # L, M, N
# ASME B1.20.1 NPT: TPI, E1 (pitch dia at hand-tight plane), L1, L2
NPT = {"1/2": (14, 0.77843, 0.320, 0.5337), "3/4": (14, 0.98887, 0.339, 0.5457), "1": (11.5, 1.23863, 0.400, 0.6828),
       "1-1/4": (11.5, 1.58338, 0.420, 0.7068), "1-1/2": (11.5, 1.82234, 0.420, 0.7235), "2": (11.5, 2.29627, 0.436, 0.7565)}

SRC_PIPE = [{"label": "Engineering ToolBox — ASTM D1785 Sch 40/80 PVC pipe dimensions", "url": "https://engineeringtoolbox.com/pvc-cpvc-pipes-dimensions-d_795.html"},
            {"label": "ASTM D1785-15 (preview) — PVC pipe Schedules 40, 80, 120", "url": "https://cdn.standards.iteh.ai/samples/91983/dc7ba115c3a34e3bb77160a817a41c53/ASTM-D1785-15.pdf"}]
SRC_SOCK = {"label": "ASTM D2466-23 (preview) — Table 1 tapered sockets", "url": "https://cdn.standards.iteh.ai/samples/115891/0d2d083d0605409182d9788a12d6b13d/ASTM-D2466-23.pdf"}
SRC_FIT = {"label": "Sch 40 PVC fittings dimension sheet (distributor PDF)", "url": "https://punchout.hipco.com/images/additional/PVCSCH40FITTINGS.pdf"}
SRC_TEE = {"label": "Sch 40 PVC tee submittal (G/H/L/M definitions)", "url": "https://cdn11.bigcommerce.com/s-h7xitcpvze/content/products/specifications/PVC40TS05.pdf"}
SRC_NPT = {"label": "ASME B1.20.1 NPT thread dimensions table", "url": "https://www.chicagotube.com/products-2/valves-fittings/asme-standard-taper-pipe-thread-dimensions/"}


def mat_pvc():
    return G['material']("PVC_White_Satin", (0.86, 0.86, 0.84), 0.0, 0.36)


def fr(x):
    """inches -> readable fraction string"""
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


def hub(name, d, z0, z1, R, c, N):
    bm = bmesh.new(); lathe_solid(bm, [(R, z0), (R, z1 - c), (R - c, z1)], N)
    return obj_from_bm(bm, name, d)


def cyl(name, d, z0, z1, R, N):
    bm = bmesh.new(); lathe_solid(bm, [(R, z0), (R, z1)], N)
    return obj_from_bm(bm, name, d)


def socket_cutter(name, d, zb, zf, A, B, ci, N):
    """tapered socket from bottom zb (dia B) to face zf (dia A) with entrance bevel ci; extends 1 mm past face"""
    ra = lambda z: B / 2 + (A / 2 - B / 2) * (z - zb) / (zf - zb)
    prof = [(B / 2, zb), (ra(zf - ci), zf - ci), (ra(zf) + ci, zf), (ra(zf) + ci + 1.0, zf + 1.0)]
    bm = bmesh.new(); lathe_solid(bm, prof, N)
    return obj_from_bm(bm, name, d)


def sphere(name, R, N):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=N, v_segments=N // 2, radius=R)
    return obj_from_bm(bm, name)


def boolean_build(name, base, unions, cuts):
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


def finalize(bm, name):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-3)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=2e-3)
    for v in bm.verts: v.co *= 0.001
    manifold = all(e.is_manifold for e in bm.edges)
    o = G['finish'](bm, name, mat_pvc())
    return o, manifold


def segs(size):
    return 64 if size in ("1/2", "3/4", "1") else 96


# ---------------- builders ----------------
def build_pipe(size, L_in=24.0):
    OD, w = PIPE[size]; ro = OD / 2 * IN; ri = (OD / 2 - w) * IN; L = L_in * IN
    N = 64 if OD < 2 else 128
    bm = bmesh.new(); lathe_loop(bm, [(ri, 0), (ro, 0), (ro, L), (ri, L)], N)
    return finalize(bm, f"pvc_pipe_{size}")


def build_coupling(size):
    A, B, C, D, E, F = [v * IN for v in SOCK[size]]
    L, M, Ng = [v * IN for v in COUP[size]]
    N = segs(size); c = 0.6; ci = 0.6
    h = L / 2; n = Ng / 2; R = M / 2
    prof = [(R - c, -h), (R, -h + c), (R, h - c), (R - c, h), (A / 2 + ci, h), (A / 2, h - ci), (B / 2, n),
            (D / 2, n), (D / 2, -n), (B / 2, -n), (A / 2, -h + ci), (A / 2 + ci, -h)]
    bm = bmesh.new(); lathe_loop(bm, prof, N)
    return finalize(bm, f"pvc_coupling_{size}"), dict(S=(L - Ng) / 2 / IN)


def build_cap(size):
    A, B, C, D, E, F = [v * IN for v in SOCK[size]]
    M, W = [v * IN for v in CAP[size]]
    S = (COUP[size][0] - COUP[size][2]) / 2 * IN
    N = segs(size); c = 0.6; ci = 0.6; R = M / 2; rc = 2.0
    prof = [(B / 2, -S), (A / 2, -ci), (A / 2 + ci, 0), (R - c, 0), (R, -c), (R, -W + rc)]
    for k in range(1, 7):
        a = math.radians(90 * k / 6)
        prof.append((R - rc + rc * math.cos(a), -W + rc - rc * math.sin(a)))
    bm = bmesh.new(); lathe_solid(bm, prof, N)
    return finalize(bm, f"pvc_cap_{size}"), dict(S=S / IN, end=(W - S) / IN)


def build_elbow(size, angle, var=0):
    A, B, C, D, E, F = [v * IN for v in SOCK[size]]
    if angle == 90:
        Gl, H, M = [v * IN for v in EL90[size]]
        dirs = [Vector((1, 0, 0)), Vector((0, 1, 0))]
    else:
        H, Gl, M = [v * IN for v in EL45[size]]
        dirs = [Vector((1, 0, 0)), Vector((math.cos(math.radians(135)), math.sin(math.radians(135)), 0))]
    N = segs(size) + 8 * var; R = M / 2; kk = (0.999, 0.997, 0.995, 0.993)[var]
    base = sphere("core", R, N)
    unions = [hub(f"hub{i}", d, 0, H, R * kk, 0.6, N) for i, d in enumerate(dirs)]
    cuts = [socket_cutter(f"sock{i}", d, Gl, H, A, B, 0.6, N) for i, d in enumerate(dirs)]
    cuts += [cyl(f"bore{i}", d, 0, Gl + 0.5, D / 2 * kk, N) for i, d in enumerate(dirs)]
    cuts.append(sphere("ww", D / 2, N))
    bm = boolean_build("el", base, unions, cuts)
    return finalize(bm, f"pvc_elbow{angle}_{size}"), dict(G=Gl / IN, H=H / IN, M=M / IN, S=(H - Gl) / IN)


def build_tee(size, var=0):
    A, B, C, D, E, F = [v * IN for v in SOCK[size]]
    Gl, H, L, M = [v * IN for v in TEE[size]]
    N = segs(size) + 8 * var; R = M / 2; kk = (0.999, 0.997, 0.995, 0.993)[var]
    X = Vector((1, 0, 0)); Y = Vector((0, 1, 0))
    bm = bmesh.new(); lathe_solid(bm, [(R - 0.6, -H), (R, -H + 0.6), (R, H - 0.6), (R - 0.6, H)], N)
    base = obj_from_bm(bm, "run", X)
    unions = [hub("branch", Y, 0, H, R * kk, 0.6, N)]
    cuts = [socket_cutter(f"sock{i}", d, Gl, H, A, B, 0.6, N) for i, d in enumerate([X, -X, Y])]
    cuts.append(cyl("runbore", X, -(Gl + 0.5), Gl + 0.5, D / 2, N))
    cuts.append(cyl("brbore", Y, 0, Gl + 0.5, D / 2 * kk, N))
    bm = boolean_build("tee", base, unions, cuts)
    return finalize(bm, f"pvc_tee_{size}"), dict(G=Gl / IN, H=H / IN, M=M / IN, S=(H - Gl) / IN)


def build_fa(size):
    """Female adapter, socket x FNPT. z=0 socket face (opening -z), thread face at z=L (+z)."""
    A, B, C, D, E, F = [v * IN for v in SOCK[size]]
    L, M, Ng = [v * IN for v in FA[size]]
    tpi, E1, L1, L2 = NPT[size]
    P = IN / tpi; E1 *= IN
    S = (COUP[size][0] - COUP[size][2]) / 2 * IN
    zt0 = S + Ng; Lt = L - zt0
    N = 96; R = M / 2; c = 0.6; ci = 0.6
    hh = 0.4 * P
    rcs = E1 / 2 + hh + 0.25 * P
    tn = math.tan(math.radians(60))
    def rfun(zl, k):
        z = zl + zt0
        rp = E1 / 2 - (L - z) / 32.0           # 1:16 taper on diameter
        r = (rp - hh, rp - hh, rp + hh, rp + hh)[k]
        r = min(r, rp - hh + zl * 0.6)          # thread fades out to minor dia at inner end (tap chamfer runout)
        return max(r, rcs - (L - z) * tn)
    oldPH = G['PH']; G['PH'] = (0.0, 0.038, 0.5, 0.538)  # NPT 60deg form, h = 0.8P, small flats
    bm = bmesh.new()
    try:
        G['helix_surface'](bm, P, 0.0, Lt, N, rfun)
    finally:
        G['PH'] = oldPH
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, Lt, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    for v in bm.verts: v.co.z += zt0
    specs = [lambda j: (R - c, L), lambda j: (R, L - c), lambda j: (R, c), lambda j: (R - c, 0),
             lambda j: (A / 2 + ci, 0), lambda j: (A / 2, ci), lambda j: (B / 2, S), lambda j: (D / 2, S),
             lambda j: (D / 2, zt0)]
    last = G['add_rings'](bm, top, specs, N)
    bridge(bm, last, bot, N)
    return finalize(bm, f"pvc_fa_{size}"), dict(S=S / IN, Lt=Lt / IN, tpi=tpi, P=P)


# ---------------- run ----------------
def entry(slug, name, key, kw, summary, specs, o, sources, reference, standard):
    return {"slug": slug, "name": name, "family": "PVC Schedule 40 pipe & fittings", "standard": standard,
            "category": "Plumbing", "key": key, "keywords": kw, "summary": summary, "specs": specs,
            "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": "25deg 60deg auto", "sources": sources, "reference": reference}


def out(o, slug, rest="upright", elev=28, azim=-35):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest=rest, elev=elev, azim=azim)


def sock_specs(size, S):
    A, B, C, D, E, F = SOCK[size]
    return [["Socket entrance Ø (A)", ins(A)], ["Socket bottom Ø (B)", ins(B)],
            ["Socket depth (modelled / D2466 min C)", f"{S:.3f} in / {C:.3f} in"], ["Waterway Ø (D)", ins(D)]]


def run(only=None):
    entries = []; report = {}
    jobs = [("pipe", s) for s in PIPE] + [(k, s) for k in ("coupling", "el90", "el45", "tee", "cap", "fa") for s in SIZES]
    if only: jobs = [j for j in jobs if j in only]
    for kind, size in jobs:
        G['clear_scene_objects']()
        sl = SLUG[size]
        try:
            if kind == "pipe":
                (o, mf) = build_pipe(size); OD, w = PIPE[size]
                slug = f"pvc-pipe-sch40-{sl}in-2ft"
                out(o, slug, rest="side", elev=22, azim=-58)
                e = entry(slug, f"{size} in Schedule 40 PVC pipe, 2 ft", f"OD {OD:.3f} in · wall {w:.3f} in min · 24 in long",
                          f"pvc pipe schedule 40 sch40 {size} inch white plumbing d1785",
                          f"{size} in nominal Schedule 40 PVC pressure pipe cut to a 2 ft (609.6 mm) length with square, unbevelled ends. "
                          "Outside diameter and minimum wall per ASTM D1785; white PVC 1120.",
                          [["Nominal size", f"{size} in"], ["Outside diameter", ins(OD)], ["Wall (minimum)", ins(w)],
                           ["Inside diameter (at min wall)", ins(OD - 2 * w)], ["Length", "24 in (609.6 mm)"],
                           ["Ends", "Square cut, no bevel"], ["Origin", "Centre of one end face, pipe axis +Z"]],
                          o, SRC_PIPE, "ASTM D1785 Table (Schedule 40 OD and minimum wall).", "ASTM D1785 Schedule 40")
            elif kind == "coupling":
                (o, mf), i = build_coupling(size); L, M, Ng = COUP[size]
                slug = f"pvc-coupling-sch40-{sl}in"; out(o, slug, elev=34, azim=-30)
                e = entry(slug, f"{size} in PVC Sch 40 coupling", f"slip × slip · L {fr(L)} in · hub Ø {fr(M)} in",
                          f"pvc coupling sch40 {size} inch socket slip solvent weld d2466",
                          f"Socket × socket coupling for {size} in Sch 40 pipe: two tapered solvent-weld sockets with a centre pipe stop. "
                          "Socket diameters from ASTM D2466, length/hub OD from a Sch 40 fitting dimension sheet.",
                          [["Overall length L", ins(L)], ["Hub OD M", ins(M)], ["Centre stop N", ins(Ng)]] + sock_specs(size, i["S"]) +
                          [["Origin", "Coupling centre on axis"]],
                          o, [SRC_SOCK, SRC_FIT], "ASTM D2466 Table 1 sockets; L/M/N from Sch 40 dimension sheet (part series 429).", "ASTM D2466 Schedule 40")
            elif kind in ("el90", "el45"):
                ang = 90 if kind == "el90" else 45
                for var in range(4):
                    G['clear_scene_objects']()
                    (o, mf), i = build_elbow(size, ang, var)
                    if mf: break
                slug = f"pvc-elbow{ang}-sch40-{sl}in"; out(o, slug, elev=40, azim=-25)
                lay = "G" if ang == 90 else "J"
                e = entry(slug, f"{size} in PVC Sch 40 {ang}° elbow", f"slip × slip · centre-to-face {fr(i['H'])} in · hub Ø {fr(i['M'])} in",
                          f"pvc {ang} degree elbow ell sch40 {size} inch socket slip solvent weld",
                          f"{ang}° socket × socket elbow for {size} in Sch 40 pipe, with tapered solvent-weld sockets, waterway bore and the rounded back of a moulded short-turn ell.",
                          [["Centre to face H", ins(i['H'])], [f"Laying length {lay} (centre to socket bottom)", ins(i['G'])], ["Hub OD M", ins(i['M'])]] +
                          sock_specs(size, i["S"]) + [["Origin", "Intersection of centrelines"]],
                          o, [SRC_SOCK, SRC_FIT], f"ASTM D2466 Table 1 sockets; H/{lay}/M from Sch 40 dimension sheet (part series {'406' if ang == 90 else '417'}).", "ASTM D2466 Schedule 40")
            elif kind == "tee":
                for var in range(4):
                    G['clear_scene_objects']()
                    (o, mf), i = build_tee(size, var)
                    if mf: break
                L = TEE[size][2]
                slug = f"pvc-tee-sch40-{sl}in"; out(o, slug, elev=40, azim=-25)
                e = entry(slug, f"{size} in PVC Sch 40 tee", f"slip × slip × slip · L {fr(L)} in · hub Ø {fr(i['M'])} in",
                          f"pvc tee sch40 {size} inch socket slip solvent weld d2466 equal tee",
                          f"Equal socket tee for {size} in Sch 40 pipe: three tapered solvent-weld sockets and a through waterway with branch.",
                          [["Overall length L", ins(L)], ["Centre to face H", ins(i['H'])], ["Laying length G", ins(i['G'])], ["Hub OD M", ins(i['M'])]] +
                          sock_specs(size, i["S"]) + [["Origin", "Intersection of centrelines"]],
                          o, [SRC_SOCK, SRC_FIT, SRC_TEE], "ASTM D2466 Table 1 sockets; G/H/L/M from Sch 40 dimension sheet (part series 401).", "ASTM D2466 Schedule 40")
            elif kind == "cap":
                (o, mf), i = build_cap(size); M, W = CAP[size]
                slug = f"pvc-cap-sch40-{sl}in"; out(o, slug, elev=38, azim=-30)
                e = entry(slug, f"{size} in PVC Sch 40 cap", f"slip · overall {fr(W)} in · Ø {fr(M)} in",
                          f"pvc cap end cap sch40 {size} inch socket slip solvent weld",
                          f"Socket end cap for {size} in Sch 40 pipe with a flat, solid end wall and rounded bottom edge. Socket per ASTM D2466.",
                          [["Overall length W", ins(W)], ["OD M", ins(M)], ["End wall thickness", ins(i['end'])]] + sock_specs(size, i["S"]) +
                          [["Origin", "Socket face centre, opening +Z"]],
                          o, [SRC_SOCK, SRC_FIT], "ASTM D2466 Table 1 sockets; M/W from Sch 40 dimension sheet (part series 447); socket depth as series 429 coupling.", "ASTM D2466 Schedule 40")
            else:
                (o, mf), i = build_fa(size); L, M, Ng = FA[size]; tpi, E1, L1, L2 = NPT[size]
                slug = f"pvc-female-adapter-sch40-{sl}in"; out(o, slug, elev=48, azim=-30)
                e = entry(slug, f"{size} in PVC Sch 40 female adapter", f"slip × {size}-{fr(tpi)} FNPT · L {fr(L)} in",
                          f"pvc female adapter fpt fipt npt sch40 {size} inch socket thread",
                          f"Socket × female NPT adapter for {size} in Sch 40 pipe. Internal thread is a true helical 60° NPT form on a 1:16 taper "
                          "(pitch diameter E1 at the face per ASME B1.20.1); socket per ASTM D2466.",
                          [["Overall length L", ins(L)], ["Hub OD M", ins(M)], ["Thread", f"{size}-{fr(tpi)} NPT (internal)"],
                           ["Pitch Ø at face E1", ins(E1)], ["Hand-tight engagement L1", ins(L1)], ["Effective thread L2", ins(L2)],
                           ["Modelled thread length", ins(i['Lt'])]] + sock_specs(size, i["S"]) + [["Origin", "Socket face centre, thread end +Z"]],
                          o, [SRC_SOCK, SRC_FIT, SRC_NPT], "ASTM D2466 sockets; L/M/N from Sch 40 dimension sheet (series 435); NPT per ASME B1.20.1.", "ASTM D2466 Schedule 40 / ASME B1.20.1")
            entries.append(e); report[slug] = {"tris": e["tris"], "manifold": mf}
            print("OK", slug, e["tris"], mf, flush=True)
        except Exception:
            report[f"{kind}-{size}"] = {"error": traceback.format_exc()}
            print("FAIL", kind, size, traceback.format_exc(), flush=True)
    return entries, report


try:
    G['gpu_setup'](); t = time.time()
    only = None
    if os.environ.get("PVC_ONLY"):
        only = [tuple(x.split(":")) for x in os.environ["PVC_ONLY"].split(",")]
    entries, report = run(only)
    if not only:
        G['save_catalog']("pvc-sch40", entries)
    G['mark_done'](NAME, {"ok": True, "n": len(entries), "secs": round(time.time() - t, 1), "report": report})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
