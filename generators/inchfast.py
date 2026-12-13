"""Built to Last — US inch fasteners, Unified coarse (UNC) threads.
Run: blender -b generators/studio.blend --python generators/inchfast.py
Tables in INCHES (converted to mm for geometry, metres in Blender):
  ASME B18.2.1 hex cap screws (Grade 5, zinc), ASME B18.3 socket head cap screws (alloy, black oxide),
  ASME B18.6.3 hex machine screw nuts (#4-#10) + ASME B18.2.2 finished hex nuts (1/4-1/2),
  ASME B18.21.1 SAE (narrow) and USS (wide) flat washers.
Unified thread form = 60 deg ISO 68-1 basic profile, pitch = 1/TPI.
"""
import bpy, os, sys, math, json, bmesh, time, traceback
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
NAME = "inchfast"
IN = 25.4
MM = 0.001

# size label: (major dia in, TPI)
UNC = {"#4": (0.112, 40), "#6": (0.138, 32), "#8": (0.164, 32), "#10": (0.190, 24),
       "1/4": (0.250, 20), "5/16": (0.3125, 18), "3/8": (0.375, 16), "7/16": (0.4375, 14), "1/2": (0.500, 13)}

# ASME B18.2.1 hex cap screws: F basic, F min, G max, G min, H basic, H max, H min, LT (L<=6in)
HCS = {"1/4": ("7/16", 0.4375, 0.428, 0.505, 0.488, "5/32", 0.163, 0.150, 0.750),
       "5/16": ("1/2", 0.500, 0.489, 0.577, 0.557, "13/64", 0.211, 0.195, 0.875),
       "3/8": ("9/16", 0.5625, 0.551, 0.650, 0.628, "15/64", 0.243, 0.226, 1.000),
       "1/2": ("3/4", 0.750, 0.736, 0.866, 0.840, "5/16", 0.323, 0.302, 1.250)}
HCS_LENGTHS = [0.5, 0.75, 1.0, 1.5, 2.0]
HCS_WF_T = 0.015            # washer face thickness used for the model (in)

# ASME B18.3 SHCS: A max, A min, H max, H min, J (hex key, label, value), T min, LT
SHCS = {"#4": (0.183, 0.176, 0.112, 0.108, "3/32", 3 / 32, 0.051, 0.750),
        "#6": (0.226, 0.218, 0.138, 0.134, "7/64", 7 / 64, 0.064, 0.750),
        "#8": (0.270, 0.262, 0.164, 0.159, "9/64", 9 / 64, 0.077, 0.875),
        "#10": (0.312, 0.303, 0.190, 0.185, "5/32", 5 / 32, 0.090, 0.875),
        "1/4": (0.375, 0.365, 0.250, 0.244, "3/16", 3 / 16, 0.120, 1.000)}
SHCS_LENGTHS = [0.25, 0.375, 0.5, 0.75, 1.0]

# nuts: F label, F basic, G max, H label, H basic, standard
NUTS = {"#4": ("1/4", 0.250, 0.354, "3/32", 3 / 32, "B18.6.3"),
        "#6": ("5/16", 0.3125, 0.442, "7/64", 7 / 64, "B18.6.3"),
        "#8": ("11/32", 0.34375, 0.486, "1/8", 0.125, "B18.6.3"),
        "#10": ("3/8", 0.375, 0.530, "1/8", 0.125, "B18.6.3"),
        "1/4": ("7/16", 0.4375, 0.505, "7/32", 7 / 32, "B18.2.2"),
        "5/16": ("1/2", 0.500, 0.577, "17/64", 17 / 64, "B18.2.2"),
        "3/8": ("9/16", 0.5625, 0.650, "21/64", 21 / 64, "B18.2.2"),
        "7/16": ("11/16", 0.6875, 0.794, "3/8", 0.375, "B18.2.2"),
        "1/2": ("3/4", 0.750, 0.866, "7/16", 7 / 16, "B18.2.2")}

# washers (ASME B18.21.1 Type A): ID label, ID, OD label, OD, T label, T
SAE = {"1/4": ("9/32", 0.28125, "5/8", 0.625, "1/16 (16 ga)", 0.0625),
       "5/16": ("11/32", 0.34375, "11/16", 0.6875, "1/16 (16 ga)", 0.0625),
       "3/8": ("13/32", 0.40625, "13/16", 0.8125, "1/16 (16 ga)", 0.0625),
       "1/2": ("17/32", 0.53125, "1-1/16", 1.0625, "3/32 (13 ga)", 0.09375)}
USS = {"1/4": ("5/16", 0.3125, "3/4", 0.750, "1/16 (16 ga)", 0.0625),
       "5/16": ("3/8", 0.375, "7/8", 0.875, "5/64 (14 ga)", 0.078125),
       "3/8": ("7/16", 0.4375, "1", 1.000, "5/64 (14 ga)", 0.078125),
       "1/2": ("9/16", 0.5625, "1-3/8", 1.375, "7/64 (12 ga)", 0.109375)}

LEN_LABEL = {0.25: "1/4", 0.375: "3/8", 0.5: "1/2", 0.75: "3/4", 1.0: "1", 1.5: "1-1/2", 2.0: "2"}

U_UNC = {"label": "Engineering ToolBox — Unified UNC/UNF thread sizes and pitches",
         "url": "https://www.engineeringtoolbox.com/unified-screw-threads-unc-unf-d_1809.html"}
SRC_HCS = [{"label": "Tanner Bolt — Grade 5/8 hex cap screw dimensions (ASME B18.2.1: F, G, H, LT)",
            "url": "https://cdn2.shopify.com/s/files/1/0056/7856/3437/files/CapScrewgr5-8.pdf"},
           {"label": "Aspen Fasteners — 1/4-20 Grade 5 zinc hex cap screw (3 radial lines 120° apart, washer face)",
            "url": "https://www.aspenfasteners.com/1-4-20-x-3-hex-head-cap-screws-bolts-unc-coarse-thread-grade-5-steel-zinc/"},
           U_UNC]
SRC_SHCS = [{"label": "Tanner Bolt — Alloy socket head cap screw dimensions (ASME B18.3: A, H, J, T, LT)",
             "url": "https://cdn2.shopify.com/s/files/1/0056/7856/3437/files/Socketscapalloy.pdf"},
            {"label": "AMES — Socket head cap screw notes (plain or knurled head, full-thread rule)",
             "url": "https://amesweb.info/Fasteners/Screws/Socket-Head-Cap-Screw-Dimensions.aspx"},
            U_UNC]
SRC_NUT_MS = [{"label": "Engineers Edge — Hexagon machine screw nuts (ANSI B18.6.3)",
               "url": "https://www.engineersedge.com/hardware/hexagon_machine_screw_nuts_14062.htm"}, U_UNC]
SRC_NUT_FH = [{"label": "Tanner Bolt — Finished hex nut dimensions (ASME B18.2.2)",
               "url": "https://cdn2.shopify.com/s/files/1/0056/7856/3437/files/Nutsfingr2galvss.pdf"},
              {"label": "AFT Fasteners — Finished hex nut dimensions",
               "url": "https://www.aftfasteners.com/finished-hex-nuts-dimensions-technical-information/"}, U_UNC]
SRC_SAE = [{"label": "Tanner Bolt — SAE flat washers (ASME B18.21.1-2009)",
            "url": "https://www.tannerbolt.com/media/akeneo_connector/WashersSAE.pdf"},
           {"label": "engineering.com — SAE and USS washer size chart",
            "url": "https://www.engineering.com/washer-sizes-chart-of-sae-and-uss-dimensions/"}]
SRC_USS = [{"label": "Tanner Bolt — USS flat washers (ASME B18.21.1-2009)",
            "url": "https://cdn2.shopify.com/s/files/1/0056/7856/3437/files/WashersUSS.pdf"},
           {"label": "engineering.com — SAE and USS washer size chart",
            "url": "https://www.engineering.com/washer-sizes-chart-of-sae-and-uss-dimensions/"}]


def im(x, frac=None):
    """'7/16 in (11.11 mm)' style string."""
    a = frac if frac else ("%.3f" % x).rstrip("0").rstrip(".")
    return f"{a} in ({x * IN:.2f} mm)"

def sl(s):
    return s.replace("#", "").replace("/", "_")

def mat_zinc():
    return G['material']("InchZincPlated", (0.72, 0.75, 0.79), 1.0, 0.30)

def nonmanifold(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    n = sum(1 for e in bm.edges if not e.is_manifold); bm.free(); return n

def add_box_radial(bm, ang, r0, r1, w, z0, z1):
    ca, sa = math.cos(ang), math.sin(ang)
    def P(r, t, z): return bm.verts.new((r * ca - t * sa, r * sa + t * ca, z))
    v = [P(r0, -w / 2, z0), P(r1, -w / 2, z0), P(r1, w / 2, z0), P(r0, w / 2, z0),
         P(r0, -w / 2, z1), P(r1, -w / 2, z1), P(r1, w / 2, z1), P(r0, w / 2, z1)]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([v[i] for i in f])

def thread_len(L, LT, P):
    """Returns (Lt from tip, full?) — full thread if nominal length <= LT."""
    if L <= LT + 1e-9: return L - 2 * P, True
    return LT, False

# ---------------- builders (mm) ----------------
def build_hcs(size, Lin):
    din, tpi = UNC[size]; Flab, F, Fmin, Gmax, Gmin, Hlab, Hmax, Hmin, LT = HCS[size]
    d = din * IN; P = IN / tpi; L = Lin * IN
    s = F * IN; e = Gmin * IN; k = 0.5 * (Hmax + Hmin) * IN
    dw = Fmin * IN; c = HCS_WF_T * IN
    N = 72
    Lt, full = thread_len(Lin, LT, P / IN)
    Lt = Lt * IN if not full else L - 2 * P
    bm = bmesh.new()
    rfun, rmaj, rmin = G['ext_thread'](d, P, L, Lt, N)
    G['helix_surface'](bm, P, 0.0, L, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    bm.faces.new(list(reversed(bot)))
    hexr = lambda j: min(G['hex_r'](s, j, N), e / 2)
    rc = 0.475 * s; t30 = math.tan(math.radians(30))
    zch = lambda j: L + k - max(0.0, hexr(j) - rc) * t30
    specs = [lambda j: (dw / 2 - 0.25 * c, L), lambda j: (dw / 2, L + 0.25 * c),
             lambda j: (dw / 2, L + c), lambda j: (hexr(j), L + c),
             lambda j: (hexr(j), zch(j)), lambda j: (rc, L + k)]
    G['add_rings'](bm, top, specs, N, close_center=L + k)
    # Grade 5: three raised radial lines, 120 deg apart (separate closed shells seated 0.02 mm into the top face)
    for i in range(3):
        add_box_radial(bm, math.radians(90 + 120 * i), 0.10 * s, 0.40 * s, 0.055 * s, L + k - 0.02, L + k + 0.15)
    for v in bm.verts: v.co *= MM; v.co.z -= L * MM
    o = G['finish'](bm, f"HCS_{sl(size)}x{Lin}", mat_zinc())
    return o, dict(P=P, full=full, Lt=(LT if not full else None), k=k)

def build_shcs(size, Lin):
    din, tpi = UNC[size]; Amax, Amin, Hmax, Hmin, Jlab, J, T, LT = SHCS[size]
    d = din * IN; P = IN / tpi; L = Lin * IN
    dk = Amax * IN; k = Hmax * IN; s = J * IN; t = T * IN
    full = Lin <= LT + 1e-9
    Lt = L - 2 * P if full else LT * IN
    N = 48 if d <= 5 else 72
    bm = bmesh.new()
    rfun, rmaj, rmin = G['ext_thread'](d, P, L, Lt, N)
    G['helix_surface'](bm, P, 0.0, L, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    bm.faces.new(list(reversed(bot)))
    c1 = 0.035 * dk; c2 = 0.06 * dk
    depth = t + 0.12 * k
    cone = (s / 2) * 0.6
    hr = G['hex_r']
    specs = [lambda j: (dk / 2 - c1, L), lambda j: (dk / 2, L + c1),
             lambda j: (dk / 2, L + k - c2), lambda j: (dk / 2 - c2, L + k),
             lambda j: (hr(s, j, N) * 1.06, L + k), lambda j: (hr(s, j, N), L + k - 0.06 * s),
             lambda j: (hr(s, j, N), L + k - depth)]
    G['add_rings'](bm, top, specs, N, close_center=L + k - depth - cone)
    for v in bm.verts: v.co *= MM; v.co.z -= L * MM
    o = G['finish'](bm, f"SHCS_{sl(size)}x{Lin}", G['mat_black_oxide']())
    return o, dict(P=P, full=full)

def build_nut(size):
    din, tpi = UNC[size]; Flab, F, Gmax, Hlab, H, std = NUTS[size]
    d = din * IN; P = IN / tpi; s = F * IN; m = H * IN; e = Gmax * IN
    N = 48 if d <= 5 else 72
    Hh = 0.866025 * P
    rmaj = d / 2 + 0.02 * P; rmin = d / 2 - 5 * Hh / 8 + 0.02 * P
    prof = (rmin, rmin, rmaj, rmaj)
    rcs = 0.54 * d; tn = math.tan(math.radians(60))
    def rfun(z, kk):
        return max(prof[kk], rcs - z * tn, rcs - (m - z) * tn)
    bm = bmesh.new()
    G['helix_surface'](bm, P, 0.0, m, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, m, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    hexr = lambda j: min(G['hex_r'](s, j, N), e / 2)
    rc = 0.49 * s; t30 = math.tan(math.radians(30))
    zb = lambda j: max(0.0, hexr(j) - rc) * t30
    specs = [lambda j: (rc, 0.0), lambda j: (hexr(j), zb(j)),
             lambda j: (hexr(j), m - zb(j)), lambda j: (rc, m)]
    last = G['add_rings'](bm, bot, specs, N)
    for j in range(N):
        try: bm.faces.new((last[j], last[(j + 1) % N], top[(j + 1) % N], top[j]))
        except ValueError: pass
    for v in bm.verts: v.co *= MM
    return G['finish'](bm, f"NUT_{sl(size)}", mat_zinc()), dict(P=P)

def build_washer(d1, d2, h, name):
    N = 96; e = 0.18 * h; r1 = d1 / 2; r2 = d2 / 2
    bm = bmesh.new(); first = []
    for j in range(N):
        th = 2 * math.pi * j / N
        first.append(bm.verts.new((r1 * math.cos(th), r1 * math.sin(th), 0)))
    specs = [lambda j: (r2 - e, 0), lambda j: (r2, e), lambda j: (r2, h - e), lambda j: (r2 - e, h),
             lambda j: (r1 + 0.6 * e, h), lambda j: (r1, h - 0.6 * e)]
    last = G['add_rings'](bm, first, specs, N)
    for j in range(N):
        bm.faces.new((last[j], last[(j + 1) % N], first[(j + 1) % N], first[j]))
    for v in bm.verts: v.co *= MM
    return G['finish'](bm, name, mat_zinc())

# ---------------- runners ----------------
def out(o, slug, rest, elev, azim):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest=rest, elev=elev, azim=azim)

def thread_str(size):
    din, tpi = UNC[size]
    return f"{size}-{tpi} UNC (major Ø {din:.4g} in / {din * IN:.2f} mm, pitch {IN / tpi:.3f} mm)"

def main():
    G['gpu_setup'](); t0 = time.time()
    entries = []; problems = []

    for size in HCS:
        for Lin in HCS_LENGTHS:
            try:
                G['clear_scene_objects']()
                o, i = build_hcs(size, Lin)
                nm = nonmanifold(o)
                if nm: problems.append(f"hcs {size}x{Lin}: {nm} non-manifold edges")
                ll = LEN_LABEL[Lin]; tpi = UNC[size][1]
                slug = f"inchfast-hcs-{sl(size)}-{tpi}x{sl(ll)}"
                out(o, slug, "side", 20, -30)
                Flab, F, Fmin, Gmax, Gmin, Hlab, Hmax, Hmin, LT = HCS[size]
                entries.append({
                    "slug": slug, "name": f"{size}-{tpi} × {ll} in hex cap screw (Grade 5)",
                    "family": "Hex cap screws (inch)", "standard": "ASME B18.2.1 / SAE J429 Grade 5", "category": "Hardware",
                    "key": f"{size}-{tpi} UNC · {ll} in ({Lin * IN:.1f} mm) long · {Flab} in wrench",
                    "keywords": f"{size} {size}-{tpi} hex bolt hex cap screw grade 5 zinc unc coarse inch sae {ll} inch tap bolt",
                    "summary": f"Finished hex cap screw, {size}-{tpi} UNC, {ll} in long, "
                               f"{'threaded to within ~2 pitches of the head' if i['full'] else f'partially threaded ({LT:g} in thread)'}. "
                               "60° Unified helical thread with chamfered point, hex head with 30° top chamfer, washer face, "
                               "and the three raised radial lines that mark Grade 5. Zinc-plated medium-carbon steel.",
                    "specs": [["Thread", thread_str(size)], ["Length (under head)", im(Lin, ll)],
                              ["Width across flats F", im(F, Flab)], ["Width across corners G (min–max)", f"{Gmin:.3f}–{Gmax:.3f} in ({Gmin * IN:.2f}–{Gmax * IN:.2f} mm)"],
                              ["Head height H", f"{Hlab} in ({Hmin:.3f}–{Hmax:.3f} in / {Hmin * IN:.2f}–{Hmax * IN:.2f} mm)"],
                              ["Thread length LT (L ≤ 6 in)", "full (L ≤ LT)" if i['full'] else im(LT)],
                              ["Washer face (modelled)", f"Ø ≈ F min {Fmin:.3f} in ({Fmin * IN:.2f} mm), {HCS_WF_T} in ({HCS_WF_T * IN:.2f} mm) thick"],
                              ["Grade / finish", "SAE J429 Grade 5, zinc plated; 3 radial head lines"],
                              ["Origin", "Underside of head (bearing face)"]],
                    "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
                    "orbit": "0deg 80deg auto", "sources": SRC_HCS,
                    "reference": "ASME B18.2.1 hex cap screw table: F basic, G min (rounded corners), mean of H min/max, LT = 2D + 1/4 in; "
                                 "thread to Unified 60° basic profile (pitch 1/TPI). Washer-face size approximated (F min dia., 0.015 in).",
                })
            except Exception:
                problems.append(f"hcs {size}x{Lin}: " + traceback.format_exc())

    for size in SHCS:
        for Lin in SHCS_LENGTHS:
            try:
                G['clear_scene_objects']()
                o, i = build_shcs(size, Lin)
                nm = nonmanifold(o)
                if nm: problems.append(f"shcs {size}x{Lin}: {nm} non-manifold edges")
                ll = LEN_LABEL[Lin]; tpi = UNC[size][1]
                Amax, Amin, Hmax, Hmin, Jlab, J, T, LT = SHCS[size]
                slug = f"inchfast-shcs-{sl(size)}-{tpi}x{sl(ll)}"
                out(o, slug, "side", 20, -30)
                entries.append({
                    "slug": slug, "name": f"{size}-{tpi} × {ll} in socket head cap screw",
                    "family": "Socket head cap screws (inch)", "standard": "ASME B18.3 / ASTM A574", "category": "Hardware",
                    "key": f"{size}-{tpi} UNC · {ll} in ({Lin * IN:.2f} mm) long · {Jlab} in hex key",
                    "keywords": f"{size} {size}-{tpi} allen bolt socket head cap screw shcs black oxide alloy inch unc {ll} inch",
                    "summary": f"Hexagon socket head cap screw, {size}-{tpi} UNC, {ll} in long, "
                               f"{'fully threaded' if i['full'] else f'partially threaded ({LT:g} in thread)'}. "
                               "True 60° Unified helical thread, chamfered head edges, drill-point socket bottom; plain (unknurled) head, "
                               "which the standard allows. Black-oxide alloy steel.",
                    "specs": [["Thread", thread_str(size)], ["Length (under head)", im(Lin, ll)],
                              ["Head diameter A (max)", im(Amax)], ["Head height H (max)", im(Hmax)],
                              ["Hex socket J", im(J, Jlab)], ["Key engagement T (min)", im(T)],
                              ["Thread length LT", "full (L ≤ LT)" if i['full'] else im(LT)],
                              ["Material", "Alloy steel (ASTM A574), black oxide"], ["Origin", "Underside of head (bearing face)"]],
                    "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
                    "orbit": "0deg 80deg auto", "sources": SRC_SHCS,
                    "reference": "ASME B18.3 inch SHCS table: A max, H max, J, T min, LT (fully threaded when L ≤ LT); "
                                 "thread to Unified 60° basic profile.",
                })
            except Exception:
                problems.append(f"shcs {size}x{Lin}: " + traceback.format_exc())

    for size in NUTS:
        try:
            G['clear_scene_objects']()
            o, i = build_nut(size)
            nm = nonmanifold(o)
            if nm: problems.append(f"nut {size}: {nm} non-manifold edges")
            Flab, F, Gmax, Hlab, H, std = NUTS[size]; tpi = UNC[size][1]
            slug = f"inchfast-nut-{sl(size)}-{tpi}"
            out(o, slug, "upright", 34, -28)
            ms = std == "B18.6.3"
            entries.append({
                "slug": slug, "name": f"{size}-{tpi} {'hex machine screw nut' if ms else 'finished hex nut'}",
                "family": "Hex nuts (inch)", "standard": f"ASME {std}", "category": "Hardware",
                "key": f"{size}-{tpi} UNC · {Flab} in AF · {Hlab} in thick",
                "keywords": f"{size} {size}-{tpi} hex nut inch unc zinc {'machine screw nut' if ms else 'finished hex nut grade 5'}",
                "summary": f"{'Hexagon machine screw nut' if ms else 'Finished hex nut'}, {size}-{tpi} UNC internal thread modelled as a true helix, "
                           "30° chamfers on both faces and countersunk thread entries. Zinc-plated steel.",
                "specs": [["Thread", thread_str(size)], ["Width across flats F", im(F, Flab)],
                          ["Width across corners G (max)", im(Gmax)], ["Thickness H", im(H, Hlab)],
                          ["Wrench size", f"{Flab} in"], ["Standard", f"ASME {std}"]],
                "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
                "orbit": "20deg 55deg auto", "sources": SRC_NUT_MS if ms else SRC_NUT_FH,
                "reference": f"ASME {std} basic F and H, corners clipped at G max; thread to Unified 60° basic profile."
                             + (" Sizes below 1/4 in are machine screw nuts (B18.6.3), as B18.2.2 starts at 1/4 in." if ms else ""),
            })
        except Exception:
            problems.append(f"nut {size}: " + traceback.format_exc())

    for kind, T, src, desc in (("sae", SAE, SRC_SAE, "SAE (narrow) pattern"), ("uss", USS, SRC_USS, "USS (wide) pattern")):
        for size, (idl, idv, odl, odv, tl, tv) in T.items():
            try:
                G['clear_scene_objects']()
                o = build_washer(idv * IN, odv * IN, tv * IN, f"W_{kind}_{sl(size)}")
                nm = nonmanifold(o)
                if nm: problems.append(f"washer {kind} {size}: {nm} non-manifold edges")
                slug = f"inchfast-washer-{kind}-{sl(size)}"
                out(o, slug, "upright", 38, -25)
                entries.append({
                    "slug": slug, "name": f"{size} in {kind.upper()} flat washer",
                    "family": "Flat washers (inch)", "standard": "ASME B18.21.1 Type A (" + kind.upper() + ")", "category": "Hardware",
                    "key": f"ID {idl} · OD {odl} · {tl.split(' ')[0]} in thick",
                    "keywords": f"{size} inch flat washer {kind} {'narrow' if kind == 'sae' else 'wide'} zinc type a plain washer",
                    "summary": f"Plain flat washer, {desc}, for {size} in bolts. Stamped edge rounding on the die side. Zinc-plated steel.",
                    "specs": [["Bolt size", f"{size} in ({UNC[size][0] * IN:.2f} mm)"], ["Inside diameter", im(idv, idl)],
                              ["Outside diameter", im(odv, odl)], ["Thickness (nominal)", f"{tl} = {tv:.4f} in ({tv * IN:.2f} mm)"],
                              ["Pattern", desc]],
                    "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
                    "orbit": "20deg 50deg auto", "sources": src,
                    "reference": "ASME B18.21.1 Type A plain washer nominal ID, OD and gauge thickness.",
                })
            except Exception:
                problems.append(f"washer {kind} {size}: " + traceback.format_exc())

    G['save_catalog'](NAME, entries)
    G['mark_done'](NAME, {"ok": len(entries), "problems": problems, "secs": round(time.time() - t0, 1),
                          "tris": {e_["slug"]: e_["tris"] for e_ in entries}})

try:
    main()
except Exception:
    G['mark_done'](NAME, {"error": traceback.format_exc()})
