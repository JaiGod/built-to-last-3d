"""Built to Last — ISO 7380-1 hexagon socket button head screws (background Blender run).
Dimensions (mm) from ISO 7380-1 tables as published by fasten.it (DIN EN ISO 7380-1) and
Westfield Fasteners (ISO 7380-1 data sheet). Thread: ISO 68-1 basic profile via btl_hardware.ext_thread.
Origin: bearing face (underside of head) at z=0, thread toward -z.
"""
import bpy, os, sys, math, json, bmesh, traceback
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "iso7380"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
fmt = G['fmt']

# d: (P, dk max, k max, s nom, t min, rf max, rf min, b ref)   ISO 7380-1
BH = {
    3: (0.5, 5.7, 1.65, 2, 1.04, 3.70, 3.30, 18),
    4: (0.7, 7.6, 2.2, 2.5, 1.3, 4.60, 4.20, 20),
    5: (0.8, 9.5, 2.75, 3, 1.56, 5.75, 5.25, 22),
    6: (1.0, 10.5, 3.3, 4, 2.08, 6.15, 5.65, 24),
    8: (1.25, 14.0, 4.4, 5, 2.6, 7.95, 7.45, 28),
    10: (1.5, 17.5, 5.5, 6, 3.12, 9.80, 9.20, 32),
    12: (1.75, 21.0, 6.6, 8, 4.16, 11.20, 10.50, 36),
    16: (2.0, 28.0, 8.8, 10, 5.2, 15.30, 14.50, 44),
}
LENGTHS = {3: [6, 8, 10, 12, 16, 20, 25], 4: [6, 8, 10, 12, 16, 20, 25, 30], 5: [8, 10, 12, 16, 20, 25, 30],
           6: [10, 12, 16, 20, 25, 30, 40], 8: [12, 16, 20, 25, 30, 40], 10: [16, 20, 25, 30, 40],
           12: [20, 25, 30, 40], 16: [25, 30, 40, 50]}
SOURCES = [
    {"label": "fasten.it — DIN EN ISO 7380-1 dimension table", "url": "https://fasten.it/en/norms/norm/din_en_iso_7380-1"},
    {"label": "Westfield Fasteners — ISO 7380-1 button head socket screw data sheet", "url": "https://westfieldfasteners.co.uk/Standards/ScrewBolt-SHBtn-M.pdf"},
    {"label": "Engineers Edge — ISO 7380 socket button head size table", "url": "https://engineersedge.com/iso_socket_button_head.htm"},
]

def build_bhcs(dn, L):
    P, dk, k, s, t, rfmax, rfmin, bref = BH[dn]
    d = dn; R = (rfmax + rfmin) / 2; a = dk / 2
    N = 48 if d <= 5 else 72
    Lt = L - 2 * P                       # threaded to the head (ISO 7380-1 screws are normally fully threaded)
    bm = G['bmesh'].new()
    rfun, rmaj, rmin = G['ext_thread'](d, P, L, Lt, N)
    G['helix_surface'](bm, P, 0.0, L, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    bm.faces.new(list(reversed(bot)))
    # --- head profile: short cylindrical edge + spherical crown of radius rf (top clipped at k) ---
    c1 = 0.015 * dk
    hmin = max(0.08 * k, 2 * c1)
    root = math.sqrt(R * R - a * a)
    hnat = k - R + root
    if hnat >= hmin: he = hnat; zc = k - R
    else: he = hmin; zc = he - root
    zdome = lambda r: min(k, zc + math.sqrt(max(R * R - r * r, 0.0)))
    rflat = math.sqrt(max(R * R - (k - zc) ** 2, 0.0)) if zc + R > k else 0.0
    rin = 0.70 * s                                   # inner end of circular dome rings (outside socket mouth)
    specs = [lambda j: (a - c1, L), lambda j: (a, L + c1), lambda j: (a, L + he)]
    ndome = 12
    radii = [a - (a - rin) * (i / ndome) ** 0.85 for i in range(1, ndome + 1)]
    if rflat > rin * 1.02 and rflat < a: radii.append(rflat)
    radii = sorted(set(round(r, 6) for r in radii), reverse=True)
    for r in radii:
        specs.append((lambda rr: (lambda j: (rr, L + zdome(rr))))(r))
    hr = lambda j: G['hex_r'](s, j, N)
    depth = t + 0.10 * k                             # socket wall depth from top (t is the minimum key engagement)
    cone = (s / 2) * 0.6                             # 118-deg drill point below the broached hex
    specs += [
        lambda j: (hr(j) * 1.08, L + zdome(hr(j) * 1.08)),
        lambda j: (hr(j), L + zdome(hr(j) * 1.08) - 0.07 * s),
        lambda j: (hr(j), L + k - depth),
    ]
    G['add_rings'](bm, top, specs, N, close_center=L + k - depth - cone)
    for v in bm.verts: v.co *= MM; v.co.z -= L * MM
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    o = G['finish'](bm, f"ISO7380_M{fmt(dn)}x{L}", G['mat_black_oxide']())
    return o, dict(P=P, dk=dk, k=k, s=s, t=t, rf=R, b=bref, nonmanifold=nm)

try:
    only = os.environ.get("BTL_ONLY")
    entries = []; bad = []
    for dn in BH:
        for L in LENGTHS[dn]:
            slug = f"iso7380-m{fmt(dn)}x{L}"
            if only and slug not in only.split(","): continue
            G['clear_scene_objects']()
            o, info = build_bhcs(dn, L)
            if info["nonmanifold"]: bad.append([slug, info["nonmanifold"]])
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="side", elev=20, azim=-30)
            P = info["P"]
            entries.append({
                "slug": slug, "name": f"M{fmt(dn)} × {L} button head socket screw",
                "family": "Button head socket screws", "standard": "ISO 7380-1", "category": "Hardware",
                "key": f"M{fmt(dn)}×{fmt(P)} · L {L} mm · head Ø{fmt(info['dk'])} × {fmt(info['k'])} mm · {fmt(info['s'])} mm hex key",
                "keywords": f"m{fmt(dn)} button head bhcs iso 7380 allen socket dome low profile {L}mm black oxide",
                "summary": f"Hexagon socket button head screw, M{fmt(dn)} coarse thread, {L} mm long, threaded to the head. "
                           "Low domed head (spherical crown to ISO 7380-1 rf) with a short cylindrical edge; true ISO 68-1 helical thread, "
                           "chamfered tip, chamfered socket mouth and drill-point socket bottom. Black-oxide alloy steel, class 10.9.",
                "specs": [["Thread", f"M{fmt(dn)} × {fmt(P)} (coarse)"], ["Length (under head)", f"{L} mm"],
                          ["Head diameter dk", f"{fmt(info['dk'])} mm"], ["Head height k", f"{fmt(info['k'])} mm"],
                          ["Dome radius rf", f"{info['rf']:.2f} mm"], ["Hex socket s", f"{fmt(info['s'])} mm"],
                          ["Socket depth t (min)", f"{fmt(info['t'])} mm"], ["Thread", "Full (to head)"],
                          ["Property class", "10.9, black oxide"], ["Origin", "Underside of head (bearing face)"]],
                "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
                "orbit": "0deg 80deg auto", "sources": SOURCES,
                "reference": "ISO 7380-1 Table 1 (dk max, k max, s nom, t min, rf mean); thread to ISO 68-1 basic profile.",
            })
    if not only:
        G['save_catalog']("iso7380-button-head", entries)
    G['mark_done'](NAME, {"ok": True, "count": len(entries), "nonmanifold": bad,
                          "tris": {e["slug"]: e["tris"] for e in entries}})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
