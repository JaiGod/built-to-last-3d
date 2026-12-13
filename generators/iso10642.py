"""Built to Last — ISO 10642 hexagon socket countersunk (flat) head screws, 90 deg head.
Run: blender -b generators/studio.blend --python generators/iso10642.py
Dimensions: ISO 10642:2020 table (fasten.it), thread ISO 68-1 basic profile (helpers in btl_hardware.py).
Origin: z=0 at the flat top of the head (flush with the part surface); screw extends toward -z.
Nominal length l is OVERALL length including the head.
"""
import bpy, os, sys, math, json, bmesh, time, traceback
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "iso10642"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
fmt = G['fmt']; MM = 0.001

# d: (P, b, dk theoretical max, dk actual min, k max, s nom, t min)  -- ISO 10642:2020
T = {
    3: (0.5, 18, 6.72, 5.54, 1.86, 2, 1.1),
    4: (0.7, 20, 8.96, 7.53, 2.48, 2.5, 1.4),
    5: (0.8, 22, 11.20, 9.43, 3.1, 3, 1.75),
    6: (1.0, 24, 13.44, 11.34, 3.72, 4, 2.2),
    8: (1.25, 28, 17.92, 15.24, 4.96, 5, 2.9),
    10: (1.5, 32, 22.4, 19.22, 6.2, 6, 3.5),
    12: (1.75, 36, 26.88, 23.12, 7.44, 8, 4.3),
    16: (2.0, 48, 33.6, 29.01, 8.8, 10, 4.8),
    20: (2.5, 60, 40.32, 35.04, 10.16, 12, 5.6),
}
LENGTHS = {3: [6, 8, 10, 12, 16, 20], 4: [8, 10, 12, 16, 20, 25], 5: [10, 12, 16, 20, 25, 30],
           6: [12, 16, 20, 25, 30, 40], 8: [16, 20, 25, 30, 40, 50], 10: [20, 25, 30, 40, 50],
           12: [25, 30, 40, 50, 60], 16: [30, 40, 50, 60], 20: [40, 50, 60]}
SOURCES = [
    {"label": "fasten.it — DIN EN ISO 10642 dimension table", "url": "https://fasten.it/norms/norm/din_en_iso_10642"},
    {"label": "Westfield Fasteners — ISO 10642 countersunk socket screw dimensions (PDF)", "url": "https://westfieldfasteners.co.uk/Standards/ScrewBolt-SHCsk-M.pdf"},
]

def build(dn, L):
    P, b, dk, dkmin, k, s, t = T[dn]
    d = dn
    Ls = L - k                          # length from tip to where the 90 deg cone meets the major diameter
    # thread length from tip: full thread (with runout under the head) unless the shank exceeds b by > 3P
    full = (Ls - b) <= 3 * P
    Lt = (Ls - 1.5 * P) if full else b
    N = 48 if d <= 5 else 72
    bm = bmesh.new()
    rfun, rmaj, rmin = G['ext_thread'](d, P, Ls, Lt, N)
    G['helix_surface'](bm, P, 0.0, Ls, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, Ls, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    bm.faces.new(list(reversed(bot)))
    ztop = Ls + k
    # head: 90 deg cone r(z) = dk/2 - (ztop - z); a narrow cylindrical land replaces the sharp theoretical edge,
    # so the actual head diameter sits between dk actual min and dk theoretical max.
    da = dk - 0.35 * (dk - dkmin)       # actual head diameter
    ra = da / 2
    zl = ztop - (dk / 2 - ra)           # where the cone reaches the land
    ce = 0.12 * (dk / 2 - ra)           # small top-edge break
    hr = lambda j: G['hex_r'](s, j, N)
    depth = 1.15 * t                    # socket depth (t is the minimum key engagement)
    cone = (s / 2) * 0.6                # drill-point bottom of the socket
    specs = [
        lambda j: (rmaj + 0.04 * P, Ls + 0.04 * P),    # tiny under-head fillet step into the cone
        lambda j: (ra, zl),
        lambda j: (ra, ztop - ce),
        lambda j: (ra - ce, ztop),
        lambda j: (hr(j) * 1.06, ztop),
        lambda j: (hr(j), ztop - 0.06 * s),
        lambda j: (hr(j), ztop - depth),
    ]
    G['add_rings'](bm, top, specs, N, close_center=ztop - depth - cone)
    assert ztop - depth - cone > Ls - 0.5, "socket breaks through"
    for v in bm.verts:
        v.co *= MM; v.co.z -= ztop * MM
    o = G['finish'](bm, f"ISO10642_M{fmt(dn)}x{L}", G['mat_black_oxide']())
    bm2 = bmesh.new(); bm2.from_mesh(o.data)
    nonman = sum(1 for e in bm2.edges if not e.is_manifold); bm2.free()
    return o, dict(P=P, b=b, dk=dk, dkmin=dkmin, da=da, k=k, s=s, t=t, full=full, Ls=Ls, nonman=nonman)

def run():
    entries = []; report = []
    for dn in T:
        for L in LENGTHS[dn]:
            G['clear_scene_objects']()
            o, info = build(dn, L)
            slug = f"iso10642-m{fmt(dn)}x{L}"
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="side", elev=20, azim=-30)
            P = info["P"]; tris = G['tri_count'](o)
            report.append([slug, tris, info["nonman"]])
            thread_txt = "fully threaded" if info["full"] else f"partially threaded ({fmt(info['b'])} mm thread length b)"
            entries.append({
                "slug": slug, "name": f"M{fmt(dn)} × {L} countersunk socket screw",
                "family": "Countersunk socket screws", "standard": "ISO 10642 / DIN 7991 (90° head)", "category": "Hardware",
                "key": f"M{fmt(dn)}×{fmt(P)} · L {L} mm overall · Ø{fmt(info['dk'])} head · {fmt(info['s'])} mm hex key",
                "keywords": f"m{fmt(dn)} countersunk flat head allen screw csk iso 10642 din 7991 {L}mm socket 90 degree black oxide",
                "summary": f"Hexagon socket countersunk (flat) head screw, M{fmt(dn)} coarse thread, {L} mm overall length "
                           f"including the 90° head, {thread_txt}. True ISO 68-1 helical thread with chamfered tip and runout, "
                           "narrow cylindrical land at the head edge, drill-point hex socket. Black-oxide alloy steel, class 10.9.",
                "specs": [["Thread", f"M{fmt(dn)} × {fmt(P)} (coarse)"],
                          ["Length l (overall, incl. head)", f"{L} mm"],
                          ["Head angle", "90°"],
                          ["Head diameter dk (theoretical max)", f"{fmt(info['dk'])} mm"],
                          ["Head diameter dk (actual min)", f"{fmt(info['dkmin'])} mm"],
                          ["Modelled head diameter", f"{info['da']:.2f} mm"],
                          ["Head height k (max)", f"{fmt(info['k'])} mm"],
                          ["Hex socket s", f"{fmt(info['s'])} mm"],
                          ["Socket depth t (min)", f"{fmt(info['t'])} mm"],
                          ["Thread length b", "full" if info['full'] else f"{fmt(info['b'])} mm"],
                          ["Property class / finish", "10.9 / black oxide"],
                          ["Origin", "Flat top of head (flush with part surface), shank toward −Z"]],
                "tris": tris, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
                "orbit": "0deg 80deg auto", "sources": SOURCES,
                "reference": "ISO 10642:2020 table (P, b, dk theoretical max / actual min, k max, s, t min); thread to ISO 68-1 basic profile.",
            })
    return entries, report

t0 = time.time()
try:
    entries, report = run()
    G['save_catalog']("iso10642-countersunk", entries)
    G['mark_done'](NAME, {"ok": True, "count": len(entries), "secs": round(time.time() - t0, 1), "report": report})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
