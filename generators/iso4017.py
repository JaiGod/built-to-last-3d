"""Built to Last — ISO 4017 hexagon head screws, fully threaded (DIN 933 successor).
Run: blender -b generators/studio.blend --python generators/iso4017.py
Dimensions (mm) from ISO 4017 Table 1 (product grade A for e and dw):
  d: (P, s, k, e_min, dw_min, c_max, c_min, a_max)
"""
import bpy, os, sys, math, json, bmesh, time, traceback
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
NAME = "iso4017"
MM = 0.001

T4017 = {
    3: (0.5, 5.5, 2.0, 6.01, 4.57, 0.40, 0.15, 1.5),
    4: (0.7, 7, 2.8, 7.66, 5.88, 0.40, 0.15, 2.1),
    5: (0.8, 8, 3.5, 8.79, 6.88, 0.50, 0.15, 2.4),
    6: (1.0, 10, 4.0, 11.05, 8.88, 0.50, 0.15, 3.0),
    8: (1.25, 13, 5.3, 14.38, 11.63, 0.60, 0.15, 4.0),
    10: (1.5, 16, 6.4, 17.77, 14.63, 0.60, 0.15, 4.5),
    12: (1.75, 18, 7.5, 20.03, 16.63, 0.60, 0.15, 5.3),
    16: (2.0, 24, 10.0, 26.75, 22.49, 0.80, 0.20, 6.0),
    20: (2.5, 30, 12.5, 33.53, 28.19, 0.80, 0.20, 7.5),
    24: (3.0, 36, 15.0, 39.98, 33.61, 0.80, 0.20, 9.0),
}
LENGTHS = {
    3: [6, 8, 10, 12, 16, 20], 4: [8, 10, 12, 16, 20, 25, 30], 5: [10, 12, 16, 20, 25, 30, 40],
    6: [10, 12, 16, 20, 25, 30, 40, 50, 60], 8: [16, 20, 25, 30, 40, 50, 60, 80],
    10: [20, 25, 30, 40, 50, 60, 80, 100], 12: [25, 30, 40, 50, 60, 80, 100],
    16: [40, 50, 60, 80, 100], 20: [50, 60, 80, 100], 24: [60, 80, 100],
}
SOURCES = [
    {"label": "Westfield Fasteners — ISO 4017 hexagon head screw table (s, k, e, dw, c, a)",
     "url": "https://westfieldfasteners.co.uk/Standards/ScrewBolt-HexHd4017-M-THRfull.pdf"},
    {"label": "BOLTS open library — ISO 4017 dimensions", "url": "https://boltsparts.github.io/en/parts/standards/ISO4017.html"},
    {"label": "Engineers Edge — ISO hex head screw (ISO 4014/4017)", "url": "https://engineersedge.com/iso_hex_head_screw.htm"},
]

def mat_zinc():
    return G['material']("ZincPlatedSteel88", (0.70, 0.735, 0.78), 1.0, 0.30)

def build(dn, L):
    P, s, k, e, dw, cmax, cmin, amax = T4017[dn]
    d = dn
    c = 0.5 * (cmax + cmin)
    N = 48 if d <= 5 else 72                     # divisible by 6: hex corners on vertices
    Lt = L - 2 * P                                # full thread, ~2P runout under the head
    bm = bmesh.new()
    rfun, rmaj, rmin = G['ext_thread'](d, P, L, Lt, N)
    G['helix_surface'](bm, P, 0.0, L, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    bm.faces.new(list(reversed(bot)))
    hexr = lambda j: min(G['hex_r'](s, j, N), e / 2)   # corners slightly rounded to e_min
    rc = 0.475 * s                                      # 30 deg top chamfer circle ~ 0.95 s
    t30 = math.tan(math.radians(30))
    zch = lambda j: L + k - max(0.0, hexr(j) - rc) * t30
    specs = [
        lambda j: (dw / 2 - 0.25 * c, L),               # bearing (washer) face annulus
        lambda j: (dw / 2, L + 0.25 * c),
        lambda j: (dw / 2, L + c),                      # washer face height c
        lambda j: (hexr(j), L + c),                     # hex underside shoulder
        lambda j: (hexr(j), zch(j)),                    # hex flats up to chamfer
        lambda j: (rc, L + k),                          # 30 deg chamfer to top face
    ]
    G['add_rings'](bm, top, specs, N, close_center=L + k)
    for v in bm.verts: v.co *= MM; v.co.z -= L * MM
    o = G['finish'](bm, f"ISO4017_M{dn}x{L}", mat_zinc())
    bm2 = bmesh.new(); bm2.from_mesh(o.data)
    nonman = sum(1 for ed in bm2.edges if not ed.is_manifold); bm2.free()
    return o, dict(P=P, s=s, k=k, e=e, dw=dw, c=c, a=amax), nonman

def main():
    G['gpu_setup'](); t0 = time.time()
    entries = []; problems = []
    for dn in T4017:
        for L in LENGTHS[dn]:
            try:
                G['clear_scene_objects']()
                o, i, nm = build(dn, L)
                if nm: problems.append(f"M{dn}x{L}: {nm} non-manifold edges")
                slug = f"iso4017-m{dn}x{L}"
                G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
                G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="side", elev=20, azim=-30)
                P = i["P"]
                entries.append({
                    "slug": slug, "name": f"M{dn} × {L} hex head screw (fully threaded)",
                    "family": "Hex head screws", "standard": "ISO 4017 / DIN 933", "category": "Hardware",
                    "key": f"M{dn}×{G['fmt'](P)} · L {L} mm · {G['fmt'](i['s'])} mm AF · head {G['fmt'](i['k'])} mm",
                    "keywords": f"m{dn} hex set screw hexagon head bolt fully threaded din 933 iso 4017 {L}mm zinc 8.8 tap bolt",
                    "summary": f"Hexagon head screw threaded to the head, M{dn} coarse thread, {L} mm long. "
                               "True ISO 68-1 helical thread with chamfered tip and a short runout under the head; "
                               "hex head with 30° top chamfer and a washer face. Zinc-plated steel, property class 8.8.",
                    "specs": [["Thread", f"M{dn} × {G['fmt'](P)} (coarse)"], ["Length (under head) l", f"{L} mm"],
                              ["Width across flats s", f"{G['fmt'](i['s'])} mm"], ["Width across corners e (min)", f"{G['fmt'](i['e'])} mm"],
                              ["Head height k", f"{G['fmt'](i['k'])} mm"], ["Washer face dia. dw (min)", f"{G['fmt'](i['dw'])} mm"],
                              ["Washer face height c", f"{i['c']:.3g} mm"], ["Unthreaded under head a (max)", f"{G['fmt'](i['a'])} mm"],
                              ["Material", "Steel, class 8.8, zinc plated"], ["Origin", "Underside of head (bearing face)"]],
                    "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
                    "orbit": "0deg 80deg auto", "sources": SOURCES,
                    "reference": "ISO 4017 Table 1 nominal s, k; grade A minimums for e and dw; mean of c min/max; thread to ISO 68-1 basic profile.",
                })
            except Exception:
                problems.append(f"M{dn}x{L}: " + traceback.format_exc())
    G['save_catalog'](NAME, entries)
    G['mark_done'](NAME, {"ok": len(entries), "problems": problems, "secs": round(time.time() - t0, 1),
                          "tris": {e_["slug"]: e_["tris"] for e_ in entries}})

try:
    main()
except Exception:
    G['mark_done'](NAME, {"error": traceback.format_exc()})
