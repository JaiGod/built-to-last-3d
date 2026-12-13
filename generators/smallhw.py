"""Built to Last — small hardware: split lock washers, large washers, dowel pins, set screws.
Run: blender -b generators/studio.blend --python generators/smallhw.py [-- test]
All table values in mm (sources listed per family below); Blender units = metres.
"""
import bpy, os, sys, math, json, bmesh, time, traceback
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "smallhw"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
fmt = G['fmt']
TEST = "test" in sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else False

# ---------------- tables ----------------
# DIN 127 form B: d: (d1 min, d1 max, d2 max, s, b, h min, h max)
DIN127B = {3: (3.1, 3.4, 6.2, 0.8, 1.3, 1.6, 1.9), 4: (4.1, 4.4, 7.6, 0.9, 1.5, 1.8, 2.1),
           5: (5.1, 5.4, 9.2, 1.2, 1.8, 2.4, 2.8), 6: (6.1, 6.5, 11.8, 1.6, 2.5, 3.2, 3.8),
           8: (8.1, 8.5, 14.8, 2.0, 3.0, 4.0, 4.7), 10: (10.2, 10.7, 18.1, 2.2, 3.5, 4.4, 5.2),
           12: (12.2, 12.7, 21.1, 2.5, 4.0, 5.0, 5.9), 14: (14.2, 14.7, 24.1, 3.0, 4.5, 6.0, 7.1),
           16: (16.2, 17.0, 27.4, 3.5, 5.0, 7.0, 8.3), 18: (18.2, 19.0, 29.4, 3.5, 5.0, 7.0, 8.3),
           20: (20.2, 21.2, 33.6, 4.0, 6.0, 8.0, 9.4), 22: (22.5, 23.5, 35.9, 4.0, 6.0, 8.0, 9.4),
           24: (24.5, 25.5, 40.0, 5.0, 7.0, 10.0, 11.8)}
# ISO 7093-1: d: (d1 nominal=min, d2 nominal=max, h nominal)
ISO7093 = {3: (3.2, 9, 0.8), 4: (4.3, 12, 1.0), 5: (5.3, 15, 1.0), 6: (6.4, 18, 1.6), 8: (8.4, 24, 2.0),
           10: (10.5, 30, 2.5), 12: (13, 37, 3.0), 14: (15, 44, 3.0), 16: (17, 50, 3.0),
           18: (19, 56, 4.0), 20: (21, 60, 4.0)}
# ISO 8734: d: (c, lengths modelled)
ISO8734 = {2: (0.35, [6, 10, 16]), 3: (0.5, [8, 12, 20, 30]), 4: (0.63, [10, 16, 20, 30]),
           5: (0.8, [12, 20, 30, 40]), 6: (1.2, [16, 20, 30, 40]), 8: (1.6, [20, 30, 40, 60]),
           10: (2.0, [30, 50, 80])}
# Set screws: d: (P, s, e min, t min short, t min long, dp max (4026), dz max (4029))
SETSCR = {3: (0.5, 1.5, 1.733, 1.2, 2.0, 2.0, 1.4), 4: (0.7, 2.0, 2.303, 1.5, 2.5, 2.5, 2.0),
          5: (0.8, 2.5, 2.873, 2.0, 3.0, 3.5, 2.5), 6: (1.0, 3.0, 3.443, 2.0, 3.5, 4.0, 3.0),
          8: (1.25, 4.0, 4.583, 3.0, 5.0, 5.5, 5.0), 10: (1.5, 5.0, 5.723, 4.0, 6.0, 7.0, 6.0)}
SET_LENGTHS = {3: [4, 6, 10], 4: [5, 8, 12], 5: [6, 10, 16], 6: [8, 12, 20], 8: [10, 16, 25], 10: [12, 20, 30]}

SRC = {
    "din127": [{"label": "fasten.it — DIN 127 spring lock washer dimension table (form B)", "url": "https://fasten.it/norms/norm/din_127"},
               {"label": "Westfield Fasteners — DIN 127 B spring washer table", "url": "https://www.westfieldfasteners.co.uk/Standards/Washer-SprgRec-M.html"}],
    "iso7093": [{"label": "fasten.it — DIN EN ISO 7093-1 large washer dimension table", "url": "https://fasten.it/norms/norm/din_en_iso_7093-1"},
                {"label": "ISO 7093-1:2000 sample pages (iTeh)", "url": "https://cdn.standards.iteh.ai/samples/13677/a0dc4c7265a048bcb627747f4d7cadf2/ISO-7093-1-2000.pdf"}],
    "iso8734": [{"label": "ISO 8734:1997 sample pages, Table 1 (iTeh)", "url": "https://cdn.standards.iteh.ai/samples/20002/ba95529de6a64437ac7454e14dbd2ef6/ISO-8734-1997.pdf"},
                {"label": "fasten.it — DIN EN ISO 8734 dimension table", "url": "https://fasten.it/norms/norm/din_en_iso_8734"},
                {"label": "Miniature Bearings Australia — dowel pin data (chamfer c × 15°)", "url": "https://minibearings.com.au/products/1-5x10-chamfered-end-dowel-dp0150103041/data?view=data"}],
    "iso4026": [{"label": "fasten.it — DIN EN ISO 4026 flat point set screw table", "url": "https://fasten.it/norms/norm/din_en_iso_4026"},
                {"label": "Westfield Fasteners — ISO 4026 flat point grub screw table", "url": "https://westfieldfasteners.co.uk/Standards/ScrewBolt-GrubFlat-M.pdf"}],
    "iso4029": [{"label": "fasten.it — DIN EN ISO 4029 cup point set screw table", "url": "https://fasten.it/norms/norm/din_en_iso_4029"},
                {"label": "Westfield Fasteners — ISO 4026 grub screw table (shared socket s, e, t)", "url": "https://westfieldfasteners.co.uk/Standards/ScrewBolt-GrubFlat-M.pdf"}],
}

def mat_zinc(): return G['material']("ZincPlatedSteel2", (0.56, 0.58, 0.62), 1.0, 0.36)
def mat_spring_zinc(): return G['material']("SpringSteelZinc2", (0.52, 0.54, 0.58), 1.0, 0.34)
def mat_bright(): return G['material']("BrightHardenedSteel", (0.63, 0.63, 0.64), 1.0, 0.16)

def manifold_ok(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    ok = all(e.is_manifold for e in bm.edges)
    bad = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free(); return ok, bad

def ring(bm, r, z, N, phase=0.0):
    out = []
    for j in range(N):
        th = 2 * math.pi * (j + phase) / N
        out.append(bm.verts.new((r * math.cos(th), r * math.sin(th), z)))
    return out

def lathe(profile, N, name, mat, close_bottom=True, close_top=True):
    """profile: list of (r, z) from bottom to top; r=0 points become poles."""
    bm = bmesh.new()
    rings = []
    for (r, z) in profile:
        if r <= 1e-9: rings.append([bm.verts.new((0, 0, z))])
        else: rings.append(ring(bm, r, z, N))
    for a, b in zip(rings, rings[1:]):
        for j in range(N):
            if len(a) == 1: bm.faces.new((a[0], b[j], b[(j + 1) % N]))
            elif len(b) == 1: bm.faces.new((a[j], a[(j + 1) % N], b[0]))
            else: bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))
    if len(rings[0]) > 1 and close_bottom: bm.faces.new(list(reversed(rings[0])))
    if len(rings[-1]) > 1 and close_top: bm.faces.new(rings[-1])
    for v in bm.verts: v.co *= MM
    return G['finish'](bm, name, mat)

# ---------------- builders ----------------
def build_lock_washer(dn):
    d1min, d1max, d2max, s, b, hmin, hmax = DIN127B[dn]
    ri = (d1min + d1max) / 4.0
    ro = ri + b
    h = (hmin + hmax) / 2.0
    rise = h - s                        # axial offset accumulated over the turn
    rm = (ri + ro) / 2
    gap = max(0.35, 0.45 * s)           # split width (arc length at mean radius)
    gang = gap / rm
    span = 2 * math.pi - gang
    ch = 0.12 * min(s, b)               # rolled-edge chamfer
    sec = [(ri + ch, 0), (ro - ch, 0), (ro, ch), (ro, s - ch), (ro - ch, s), (ri + ch, s), (ri, s - ch), (ri, ch)]
    M = max(96, int(48 + dn * 6))
    bm = bmesh.new(); rows = []
    for i in range(M + 1):
        u = i / M; th = gang / 2 + span * u; z0 = rise * u
        rows.append([bm.verts.new((r * math.cos(th), r * math.sin(th), z0 + z)) for (r, z) in sec])
    K = len(sec)
    for a, c in zip(rows, rows[1:]):
        for k in range(K):
            bm.faces.new((a[k], a[(k + 1) % K], c[(k + 1) % K], c[k]))
    bm.faces.new(list(reversed(rows[0]))); bm.faces.new(rows[-1])
    for v in bm.verts: v.co *= MM
    o = G['finish'](bm, f"DIN127B_M{dn}", mat_spring_zinc())
    return o, dict(d1=2 * ri, d2=2 * ro, s=s, b=b, h=h, d2max=d2max, d1min=d1min, d1max=d1max, hmin=hmin, hmax=hmax)

def build_large_washer(dn):
    d1, d2, h = ISO7093[dn]
    N = 128; e = 0.15 * h; r1 = d1 / 2; r2 = d2 / 2
    prof = [(r1 + 0.5 * e, 0), (r2 - e, 0), (r2, e), (r2, h - e * 0.4), (r2 - e * 0.4, h), (r1, h)]
    bm = bmesh.new()
    rings = [ring(bm, r, z, N) for (r, z) in prof]
    rings.append(ring(bm, r1, 0.5 * e, N))
    for idx in range(len(rings)):
        a = rings[idx]; c = rings[(idx + 1) % len(rings)]
        for j in range(N):
            bm.faces.new((a[j], a[(j + 1) % N], c[(j + 1) % N], c[j]))
    for v in bm.verts: v.co *= MM
    o = G['finish'](bm, f"ISO7093_M{dn}", mat_zinc())
    return o, dict(d1=d1, d2=d2, h=h)

def build_dowel(d, L, c):
    R = d / 2
    t15 = math.tan(math.radians(15))
    prof = [(0, 0), (R - c * t15, 0), (R - 0.15 * c * t15, 0.85 * c), (R, c * 1.05)]
    # crowned end: spherical crown of radius ~ d, blended into the cylinder
    Rc = d; hc = Rc - math.sqrt(Rc * Rc - R * R)
    zc = L - Rc                         # sphere centre on axis
    a0 = math.asin(R / Rc)
    f = 0.06 * d                        # small blend between cylinder and crown
    prof.append((R, L - hc - f))
    n = 10
    for i in range(n + 1):
        a = a0 * (1 - i / n)
        r = Rc * math.sin(a); z = zc + Rc * math.cos(a)
        if i == 0: r -= 0.012 * d; z += 0.0
        if r < 1e-6: prof.append((0, L))
        else: prof.append((r, z))
    N = 48 if d <= 4 else 64
    o = lathe(prof, N, f"ISO8734_{d}x{L}", mat_bright())
    for v in o.data.vertices: v.co.z -= L * MM / 2
    return o, dict(c=c, hc=hc)

def build_set_screw(dn, L, kind):
    P, s, emin, tshort, tlong, dp, dz = SETSCR[dn]
    d = dn; N = 48 if d <= 5 else 72
    H = 0.866025 * P
    rmaj = d / 2; rmin = d / 2 - 5 * H / 8
    prof = (rmaj, rmaj, rmin, rmin)
    short = L <= 1.25 * d
    t = tshort if short else tlong
    rpt = (dp if kind == "flat" else dz) / 2
    rtop = rmin - 0.04 * d
    def rfun(z, k):
        r = prof[k]
        r = min(r, rpt + z)              # 45 deg point chamfer
        r = min(r, rtop + (L - z))       # 45 deg chamfer on socket end
        return r
    bm = bmesh.new()
    G['helix_surface'](bm, P, 0.0, L, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    hr = G['hex_r']
    cone = (s / 2) * 0.6
    specs = [lambda j: (hr(s, j, N) * 1.06, L), lambda j: (hr(s, j, N), L - 0.06 * s),
             lambda j: (hr(s, j, N), L - t)]
    G['add_rings'](bm, top, specs, N, close_center=L - t - cone)
    cup = None
    if kind == "flat":
        bm.faces.new(list(reversed(bot)))
    else:
        rc = rpt * 0.72                    # cup rim inner edge
        cdepth = rc / math.tan(math.radians(59))   # ~118 deg included cup
        G['add_rings'](bm, bot, [lambda j: (rc, 0.0)], N, close_center=cdepth)
        cup = dict(rc=rc, depth=cdepth)
    for v in bm.verts: v.co *= MM; v.co.z -= L * MM
    o = G['finish'](bm, f"ISO40{'26' if kind == 'flat' else '29'}_M{dn}x{L}", G['mat_black_oxide']())
    return o, dict(P=P, s=s, e=emin, t=t, dp=dp, dz=dz, short=short, cup=cup)

# ---------------- runners ----------------
def out(slug):
    return os.path.join(ROOT, "models", slug + ".glb"), os.path.join(ROOT, "thumbs", slug + ".jpg")

def finish_model(o, slug, rest, elev, azim, problems):
    ok, bad = manifold_ok(o)
    if not ok: problems.append(f"{slug}: {bad} non-manifold edges")
    glb, jpg = out(slug)
    G['export_glb'](o, glb)
    G['frame_and_render'](o, jpg, rest=rest, elev=elev, azim=azim)
    return G['tri_count'](o)

def run(problems):
    E = []
    lw = [8] if TEST else list(DIN127B)
    for dn in lw:
        G['clear_scene_objects'](); o, i = build_lock_washer(dn)
        slug = f"smallhw-din127b-m{dn}"
        tris = finish_model(o, slug, "upright", 42, -30, problems)
        E.append({"slug": slug, "name": f"M{dn} split spring lock washer", "family": "Split lock washers",
                  "standard": "DIN 127 form B", "category": "Hardware",
                  "key": f"Ø{fmt(round(i['d1'],2))} / Ø{fmt(round(i['d2'],2))} · {fmt(i['b'])} × {fmt(i['s'])} mm section",
                  "keywords": f"m{dn} spring washer split lock washer helical din 127 b grower washer",
                  "summary": f"Helical split spring lock washer for M{dn}, square (flat) ends. Rectangular {fmt(i['b'])} × {fmt(i['s'])} mm section "
                             f"wound as one turn whose ends are offset axially to the free height, with the real narrow split. Zinc-plated spring steel.",
                  "specs": [["Bolt size", f"M{dn}"], ["Inner diameter d1", f"{fmt(i['d1min'])}–{fmt(i['d1max'])} mm"],
                            ["Outer diameter d2 (max)", f"{fmt(i['d2max'])} mm"], ["Section width b", f"{fmt(i['b'])} mm"],
                            ["Thickness s", f"{fmt(i['s'])} mm"], ["Free height h", f"{fmt(i['hmin'])}–{fmt(i['hmax'])} mm"],
                            ["Material", "Spring steel, zinc plated"]],
                  "tris": tris, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "20deg 50deg auto",
                  "sources": SRC["din127"],
                  "reference": "DIN 127 (10/1987) form B table; modelled d1 = mean of d1 min/max, d2 = d1 + 2b, free height = mean of h min/max."})
    lg = [8] if TEST else list(ISO7093)
    for dn in lg:
        G['clear_scene_objects'](); o, i = build_large_washer(dn)
        slug = f"smallhw-iso7093-m{dn}"
        tris = finish_model(o, slug, "upright", 40, -25, problems)
        E.append({"slug": slug, "name": f"M{dn} large (fender) washer", "family": "Large washers",
                  "standard": "ISO 7093-1 / DIN 9021", "category": "Hardware",
                  "key": f"Ø{fmt(i['d1'])} / Ø{fmt(i['d2'])} × {fmt(i['h'])} mm",
                  "keywords": f"m{dn} large washer fender washer penny washer iso 7093 din 9021 wide",
                  "summary": f"Plain washer, large series (outer diameter about 3 × d), for M{dn}. Stamped with a rolled edge on the die side. Zinc-plated steel, 200 HV grade A.",
                  "specs": [["Bolt size", f"M{dn}"], ["Inner diameter d1", f"{fmt(i['d1'])} mm"], ["Outer diameter d2", f"{fmt(i['d2'])} mm"],
                            ["Thickness h", f"{fmt(i['h'])} mm"], ["Material", "Steel, zinc plated"]],
                  "tris": tris, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "20deg 50deg auto",
                  "sources": SRC["iso7093"], "reference": "ISO 7093-1:2000 nominal dimensions (product grade A)."})
    dw = {6: (1.2, [30])} if TEST else ISO8734
    for d, (c, Ls) in dw.items():
        for L in Ls:
            G['clear_scene_objects'](); o, i = build_dowel(d, L, c)
            slug = f"smallhw-iso8734-{d}x{L}"
            tris = finish_model(o, slug, "side", 22, -32, problems)
            E.append({"slug": slug, "name": f"Ø{d} × {L} mm dowel pin", "family": "Dowel pins",
                      "standard": "ISO 8734 (DIN 6325)", "category": "Hardware",
                      "key": f"Ø{d} m6 · {L} mm long · c {fmt(c)} mm",
                      "keywords": f"dowel pin {d}mm {d}x{L} parallel pin hardened ground iso 8734 din 6325 locating pin",
                      "summary": f"Hardened and ground parallel (dowel) pin, Ø{d} mm m6, {L} mm long. One end has the c × 15° lead-in chamfer, the other end is crowned. Bright hardened steel.",
                      "specs": [["Diameter d", f"{d} mm (m6)"], ["Length l", f"{L} mm"], ["Chamfer c", f"{fmt(c)} mm × 15°"],
                                ["Other end", "Crowned (radius ≈ d)"], ["Material", "Hardened steel, bright, 550–650 HV"]],
                      "tris": tris, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "0deg 80deg auto",
                      "sources": SRC["iso8734"],
                      "reference": "ISO 8734:1997 Table 1 (d, c, nominal lengths); crown radius taken ≈ d as an approximation."})
    for kind in ("flat", "cup"):
        std = "ISO 4026 / DIN 913" if kind == "flat" else "ISO 4029 / DIN 916"
        code = "iso4026" if kind == "flat" else "iso4029"
        fam = "Set screws (flat point)" if kind == "flat" else "Set screws (cup point)"
        sz = {5: [10]} if TEST else SET_LENGTHS
        for dn, Ls in sz.items():
            for L in Ls:
                G['clear_scene_objects'](); o, i = build_set_screw(dn, L, kind)
                slug = f"smallhw-{code}-m{dn}x{L}"
                tris = finish_model(o, slug, "side", 26, 142, problems)
                pt = (f"flat point Ø{fmt(i['dp'])} mm" if kind == "flat" else f"cup point Ø{fmt(i['dz'])} mm")
                E.append({"slug": slug, "name": f"M{dn} × {L} set screw, {kind} point", "family": fam,
                          "standard": std, "category": "Hardware",
                          "key": f"M{dn}×{fmt(i['P'])} · L {L} mm · {fmt(i['s'])} mm hex key · {pt}",
                          "keywords": f"m{dn} grub screw set screw {kind} point hex socket {std.lower()} {L}mm",
                          "summary": f"Hexagon socket set screw (grub screw), M{dn} coarse thread, {L} mm long, {pt}. "
                                     "Full-length true ISO 68-1 helical thread, 45° chamfers, drill-point socket bottom. Black-oxide alloy steel, 45H.",
                          "specs": [["Thread", f"M{dn} × {fmt(i['P'])} (coarse)"], ["Length l", f"{L} mm"],
                                    ["Hex socket s", f"{fmt(i['s'])} mm"], ["Socket depth t (min)", f"{fmt(i['t'])} mm"],
                                    ["Point", pt], ["Origin", "Socket end face"], ["Material", "Alloy steel 45H, black oxide"]],
                          "tris": tris, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "0deg 80deg auto",
                          "sources": SRC[code],
                          "reference": f"{std.split(' /')[0]} table (P, d{'p' if kind == 'flat' else 'z'} max, s, e min, t min); "
                                       "the shorter t min used for l ≤ 1.25·d; thread to ISO 68-1 basic profile."})
    return E

t0 = time.time(); problems = []
try:
    entries = run(problems)
    if not TEST: G['save_catalog'](NAME, entries)
    G['mark_done'](NAME, {"ok": True, "test": TEST, "n": len(entries), "secs": round(time.time() - t0, 1),
                          "problems": problems, "tris": {e["slug"]: e["tris"] for e in entries}})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc(), "problems": problems})
