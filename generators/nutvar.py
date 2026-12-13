"""Built to Last - nut variants (run in background Blender with studio.blend).

Families (all dims in mm from the published tables cited in SOURCES; scaled to metres):
  * DIN 985 prevailing-torque nylon-insert lock nuts (ISO 10511 is the thinner ISO successor)
  * ISO 4035 / DIN 439 thin (jam) nuts
  * DIN 1587 domed cap (acorn) nuts, high type
  * DIN 6923 / ISO 4161-type hex flange nuts with serrated bearing face
Internal threads are true ISO 68-1 helices (same method as btl_hardware.build_nut).
Origin: centre of the bearing face, nut standing upright on +Z.
"""
import bpy, os, sys, math, json, bmesh, time, traceback

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "nutvar"
G = {}
exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
helix_surface = G['helix_surface']; weld = G['weld']; ring_at = G['ring_at']
add_rings = G['add_rings']; hex_r = G['hex_r']; fmt = G['fmt']; finish = G['finish']
MM = 0.001
T30 = math.tan(math.radians(30))

# ---------------- tables (mm) ----------------
# DIN 985: d -> (P, s, h, m_min)        (Westfield Fasteners DIN 985 table)
NYLOCK = {3: (0.5, 5.5, 4, 2.4), 4: (0.7, 7, 5, 2.9), 5: (0.8, 8, 5, 3.2), 6: (1.0, 10, 6, 4),
          8: (1.25, 13, 8, 5.5), 10: (1.5, 17, 10, 6.5), 12: (1.75, 19, 12, 8), 14: (2.0, 22, 14, 9.5),
          16: (2.0, 24, 16, 10.5), 18: (2.5, 27, 18.5, 13), 20: (2.5, 30, 20, 14), 22: (2.5, 32, 22, 15),
          24: (3.0, 36, 24, 15)}
# ISO 10511 (thin successor) for comparison: d -> (s, h_max)
ISO10511 = {3: (5.5, 3.9), 4: (7, 5.0), 5: (8, 5.0), 6: (10, 6.0), 8: (13, 6.76), 10: (16, 8.56), 12: (18, 10.23),
            14: (21, 11.32), 16: (24, 12.42), 20: (30, 14.9), 24: (36, 17.8)}
# ISO 4035: d -> (P, s, m_max)
JAM = {3: (0.5, 5.5, 1.8), 4: (0.7, 7, 2.2), 5: (0.8, 8, 2.7), 6: (1.0, 10, 3.2), 8: (1.25, 13, 4),
       10: (1.5, 16, 5), 12: (1.75, 18, 6), 14: (2.0, 21, 7), 16: (2.0, 24, 8), 18: (2.5, 27, 9),
       20: (2.5, 30, 10), 22: (2.5, 34, 11), 24: (3.0, 36, 12)}
DIN439_S = {10: 17, 12: 19, 14: 22, 22: 32}      # older DIN 439 spanner sizes where they differ
# DIN 1587 (2014): d -> (P, dk_max, h, m_max, x_max or None, s, t_min)
ACORN = {4: (0.7, 6.5, 8, 4.1, 1.4, 7, 5.26), 5: (0.8, 7.5, 10, 5.4, 1.6, 8, 7.21),
         6: (1.0, 9.5, 12, 6, 2.0, 10, 7.71), 8: (1.25, 12.5, 15, 8.5, 2.5, 13, 10.7),
         10: (1.5, 15, 18, 10, 3.0, 16, 12.7), 12: (1.75, 17, 22, 11.7, None, 18, 15.7),
         14: (2.0, 20, 25, 13, None, 21, 17.7), 16: (2.0, 23, 28, 16, None, 24, 20.6),
         18: (2.5, 26, 32, 18.7, None, 27, 24.6), 20: (2.5, 28, 34, 19.7, None, 30, 25.6),
         22: (2.5, 33, 39, 22.7, None, 34, 28.6), 24: (3.0, 34, 42, 23.5, None, 36, 30.5)}
# DIN 6923: d -> (P, c_min, dc_max, dw_min, m_max, s, r_max)
FLANGE = {5: (0.8, 1.0, 11.8, 9.8, 5, 8, 0.3), 6: (1.0, 1.1, 14.2, 12.2, 6, 10, 0.36),
          8: (1.25, 1.2, 17.9, 15.8, 8, 13, 0.48), 10: (1.5, 1.5, 21.8, 19.6, 10, 15, 0.6),
          12: (1.75, 1.8, 26, 23.8, 12, 18, 0.72), 14: (2.0, 2.1, 29.9, 27.6, 14, 21, 0.88),
          16: (2.0, 2.4, 34.5, 31.9, 16, 24, 0.96), 20: (2.5, 3.0, 42.8, 39.9, 20, 30, 1.2)}

SOURCES = {
    "nylock": [{"label": "Westfield Fasteners - DIN 985 nylon insert nut table", "url": "https://westfieldfasteners.co.uk/Standards/Nut-HexNy-M.html"},
               {"label": "ISO 10511:1997 sample (Table 1, thin nylon-insert nuts)", "url": "https://cdn.standards.iteh.ai/samples/18580/3c6637cfdcd44b2d82aaa7e9dd0beecc/ISO-10511-1997.pdf"},
               {"label": "fasten.it - DIN EN ISO 10511 table", "url": "https://fasten.it/Norms/Norm/DIN_EN_ISO_10511"}],
    "jam": [{"label": "fasten.it - DIN EN ISO 4035 thin nut table", "url": "https://fasten.it/Norms/Norm/DIN_EN_ISO_4035"}],
    "acorn": [{"label": "fasten.it - DIN 1587 domed cap nut table", "url": "https://fasten.it/en/norms/norm/din_1587"}],
    "flange": [{"label": "Westfield Fasteners - DIN 6923 serrated flange nut table", "url": "https://www.westfieldfasteners.co.uk/Standards/Nut-HexFlgSerr-M.html"}],
}

ZINC = G['material']("ZincPlatedSteel", (0.70, 0.72, 0.76), 1.0, 0.30)
A2 = G['material']("StainlessA2", (0.60, 0.59, 0.57), 1.0, 0.26)
NYLON = G['material']("NylonInsertNatural", (0.86, 0.84, 0.78), 0.0, 0.42)


# ---------------- helpers ----------------
def int_thread(d, P, cs_bot=True, cs_top_z=None, runout_top=None):
    H = 0.866025 * P
    rmaj = d / 2 + 0.02 * P; rmin = d / 2 - 5 * H / 8 + 0.02 * P
    prof = (rmin, rmin, rmaj, rmaj)          # internal thread: crest at minor dia
    rcs = 0.54 * d; tn = math.tan(math.radians(60))   # 120 deg countersink
    def rfun(z, k):
        r = prof[k]
        if runout_top is not None:            # thread runs out to a plain bore of minor dia
            zt, x = runout_top
            u = (zt - z) / x
            if u < 1:
                u = max(0.0, u); u = u * u * (3 - 2 * u)
                r = min(r, rmin + (rmaj - rmin) * u)
        if cs_bot: r = max(r, rcs - z * tn)
        if cs_top_z is not None: r = max(r, rcs - (cs_top_z - z) * tn)
        return r
    return rfun, rmaj, rmin, rcs

def threaded_core(d, P, zhi, N, **kw):
    rfun, rmaj, rmin, rcs = int_thread(d, P, **kw)
    bm = bmesh.new()
    helix_surface(bm, P, 0.0, zhi, N, rfun)
    weld(bm, P * 1e-4)
    eps = P * 1e-3
    bot = ring_at(bm, 0.0, N, eps); top = ring_at(bm, zhi, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    return bm, bot, top, rmaj, rmin, rcs

def hexband(s, N, z0, z1, rc0, rc1):
    """30 deg chamfered hex prism from z0 to z1; rc0/rc1 = chamfer circle radii."""
    return [lambda j: (rc0, z0), lambda j: (hex_r(s, j, N), z0 + (hex_r(s, j, N) - rc0) * T30),
            lambda j: (hex_r(s, j, N), z1 - (hex_r(s, j, N) - rc1) * T30), lambda j: (rc1, z1)]

def bridge(bm, a, b, N):
    for j in range(N):
        try: bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))
        except ValueError: pass

def circle(bm, r, z, N):
    return [bm.verts.new((r * math.cos(2 * math.pi * j / N), r * math.sin(2 * math.pi * j / N), z)) for j in range(N)]

def to_m(bm):
    for v in bm.verts: v.co *= MM

def is_manifold(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    ok = all(e.is_manifold for e in bm.edges); bm.free(); return ok

def nseg(d): return 48 if d <= 5 else 72


# ---------------- builders ----------------
def build_nylock(dn):
    P, s, h, m = NYLOCK[dn]; d = dn; N = nseg(d)
    bm, bot, top, rmaj, rmin, rcs = threaded_core(d, P, m, N, cs_bot=True, cs_top_z=m)
    rc = 0.475 * s
    rcol = 0.46 * s                    # crimped collar (not specified by DIN 985; ~0.92 s typical)
    w = max(0.35, 0.06 * s)            # collar wall / lip thickness
    rbore = rcol - w
    rny = rmin - 0.02 * d              # nylon bore slightly under thread minor dia
    rlip = rbore - 0.40 * (rbore - rny)
    specs = hexband(s, N, 0.0, m, rc, rc) + [
        lambda j: (rcol, m), lambda j: (rcol, h - 0.6 * w), lambda j: (rcol - 0.25 * w, h - 0.12 * w),
        lambda j: (rcol - 0.6 * w, h), lambda j: (rlip + 0.2 * w, h), lambda j: (rlip, h - 0.3 * w),
        lambda j: (rlip, h - w), lambda j: (rbore, h - w), lambda j: (rbore, m)]
    last = add_rings(bm, bot, specs, N)
    bridge(bm, last, top, N)
    # nylon ring (separate closed shell, material slot 1)
    g = 0.01; z0 = m + g; z1 = h - w - g; ch = min(0.25 * (rbore - rny), 0.2 * (z1 - z0))
    nv0 = len(bm.verts)
    first = circle(bm, rny, z0, N)
    nspecs = [lambda j: (rbore - g, z0), lambda j: (rbore - g, z1), lambda j: (rny + ch, z1), lambda j: (rny, z1 - ch)]
    last = add_rings(bm, first, nspecs, N)
    bridge(bm, last, first, N)
    bm.verts.ensure_lookup_table()
    nyl = set(bm.verts[i] for i in range(nv0, len(bm.verts)))
    for f in bm.faces:
        if f.verts[0] in nyl: f.material_index = 1
    to_m(bm)
    o = finish(bm, f"DIN985_M{fmt(dn)}", ZINC)
    o.data.materials.append(NYLON)
    return o, dict(P=P, s=s, h=h, m=m, nylon_h=round(z1 - z0, 2), collar=round(2 * rcol, 2))

def build_jam(dn):
    P, s, m = JAM[dn]; d = dn; N = nseg(d)
    bm, bot, top, rmaj, rmin, rcs = threaded_core(d, P, m, N, cs_bot=True, cs_top_z=m)
    rc = 0.475 * s
    last = add_rings(bm, bot, hexband(s, N, 0.0, m, rc, rc), N)
    bridge(bm, last, top, N)
    to_m(bm)
    return finish(bm, f"ISO4035_M{fmt(dn)}", ZINC), dict(P=P, s=s, m=m)

def build_acorn(dn):
    P, dk, h, m, x, s, t = ACORN[dn]; d = dn; N = nseg(d)
    x = x if x else 2 * P
    bm, bot, top, rmaj, rmin, rcs = threaded_core(d, P, t, N, cs_bot=True, runout_top=(t, x))
    R = dk / 2; zc = h - R
    rc0 = 0.475 * s; rc1 = max(rc0, R)
    specs = hexband(s, N, 0.0, m, rc0, rc1)
    if rc1 - R > 0.02: specs.append(lambda j: (R, m))
    if zc - m > 0.05: specs.append(lambda j: (R, zc))
    for a in range(10, 90, 10):
        ar = math.radians(a)
        specs.append((lambda rr, zz: (lambda j: (rr, zz)))(R * math.cos(ar), zc + R * math.sin(ar)))
    add_rings(bm, bot, specs, N, close_center=h)
    add_rings(bm, top, [], N, close_center=t + rmin / math.tan(math.radians(59)))   # 118 deg drill point
    to_m(bm)
    return finish(bm, f"DIN1587_M{fmt(dn)}", A2), dict(P=P, dk=dk, h=h, m=m, s=s, t=t, wall=round(h - t - rmin / math.tan(math.radians(59)), 2))

def build_flange(dn):
    P, c, dc, dw, m, s, rr = FLANGE[dn]; d = dn; N = 144
    bm, bot, top, rmaj, rmin, rcs = threaded_core(d, P, m, N, cs_bot=True, cs_top_z=m)
    teeth = 24 if d <= 6 else (36 if d <= 12 else 48); k = N // teeth
    dep = max(0.12, 0.025 * d)        # serration depth (not specified by DIN 6923)
    zt = lambda j: dep * ((j % k) / (k - 1))    # ratchet ramp, steep drop: resists loosening
    r1 = rcs + 0.15 * d; r2 = dw / 2
    rc = 0.475 * s; tc = math.tan(math.radians(30))
    zcone = lambda j: c + (dc / 2 - hex_r(s, j, N)) * tc
    specs = [lambda j: (r1, zt(j)), lambda j: (r2, zt(j)), lambda j: (dc / 2, min(0.5 * c, rr + dep)),
             lambda j: (dc / 2, c), lambda j: (hex_r(s, j, N), zcone(j)),
             lambda j: (hex_r(s, j, N), m - (hex_r(s, j, N) - rc) * T30), lambda j: (rc, m)]
    last = add_rings(bm, bot, specs, N)
    bridge(bm, last, top, N)
    to_m(bm)
    return finish(bm, f"DIN6923_M{fmt(dn)}", ZINC), dict(P=P, c=c, dc=dc, dw=dw, m=m, s=s, teeth=teeth, dep=round(dep, 2))


# ---------------- catalog entries ----------------
def entry(slug, name, family, standard, key, keywords, summary, specs, o, src, ref):
    return {"slug": slug, "name": name, "family": family, "standard": standard, "category": "Hardware",
            "key": key, "keywords": keywords, "summary": summary, "specs": specs, "tris": G['tri_count'](o),
            "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "20deg 55deg auto",
            "sources": SOURCES[src], "reference": ref}

def e_nylock(dn, o, i):
    M = f"M{fmt(dn)}"; slug = f"nutvar-nylock-m{fmt(dn)}"
    iso = ISO10511.get(dn)
    specs = [["Thread", f"{M} × {fmt(i['P'])} (coarse)"], ["Width across flats s", f"{fmt(i['s'])} mm"],
             ["Width across corners", f"{i['s'] / math.cos(math.pi / 6):.2f} mm"],
             ["Overall height h", f"{fmt(i['h'])} mm"], ["Hex (metal) height m min", f"{fmt(i['m'])} mm"],
             ["Nylon insert height (modelled)", f"{fmt(i['nylon_h'])} mm"], ["Wrench size", f"{fmt(i['s'])} mm"]]
    if iso: specs.append(["ISO 10511 thin equivalent", f"s {fmt(iso[0])} mm, h {fmt(iso[1])} mm max"])
    specs.append(["Origin", "Centre of bearing face"])
    return entry(slug, f"{M} nylon-insert lock nut", "Nylon-insert lock nuts", "DIN 985 (ISO 10511 successor)",
                 f"{M}×{fmt(i['P'])} · {fmt(i['s'])} mm AF · h {fmt(i['h'])} mm",
                 f"{M.lower()} nyloc nylock lock nut locknut prevailing torque nylon insert din 985 iso 10511 self-locking",
                 f"Prevailing-torque hex lock nut, {M} coarse thread, with the natural nylon ring held by a crimped collar above "
                 f"the hex; the ring bore is slightly under the thread minor diameter so the bolt forms its own thread. "
                 f"True ISO 68-1 helical thread through the steel hex. Zinc-plated steel (class 8).",
                 specs, o, "nylock",
                 "DIN 985 s, h, m (Westfield table); ISO 10511 thin values listed for comparison; collar diameter ~0.92 s is not standardised.")

def e_jam(dn, o, i):
    M = f"M{fmt(dn)}"; slug = f"nutvar-jam-m{fmt(dn)}"
    specs = [["Thread", f"{M} × {fmt(i['P'])} (coarse)"], ["Width across flats s", f"{fmt(i['s'])} mm"],
             ["Width across corners", f"{i['s'] / math.cos(math.pi / 6):.2f} mm"], ["Height m", f"{fmt(i['m'])} mm"],
             ["Wrench size", f"{fmt(i['s'])} mm"]]
    if dn in DIN439_S: specs.append(["DIN 439 (old) wrench size", f"{DIN439_S[dn]} mm"])
    specs.append(["Origin", "Centre of bearing face"])
    return entry(slug, f"{M} thin jam nut", "Thin jam nuts", "ISO 4035 / DIN 439-B",
                 f"{M}×{fmt(i['P'])} · {fmt(i['s'])} mm AF · {fmt(i['m'])} mm thin",
                 f"{M.lower()} jam nut thin nut lock nut check nut iso 4035 din 439 half nut",
                 f"Thin (jam) hexagon nut, {M} coarse thread, about half the height of a regular nut; used to lock a full nut "
                 "or on adjusters. True ISO 68-1 helical thread, 30° chamfers and 120° countersinks on both faces. Zinc-plated steel (class 04).",
                 specs, o, "jam", "ISO 4035 nominal s and m (max); thread to ISO 68-1 basic profile.")

def e_acorn(dn, o, i):
    M = f"M{fmt(dn)}"; slug = f"nutvar-acorn-m{fmt(dn)}"
    specs = [["Thread", f"{M} × {fmt(i['P'])} (coarse)"], ["Width across flats s", f"{fmt(i['s'])} mm"],
             ["Overall height h", f"{fmt(i['h'])} mm"], ["Hex height m", f"{fmt(i['m'])} mm"],
             ["Dome diameter dk", f"{fmt(i['dk'])} mm"], ["Thread depth t (min)", f"{fmt(i['t'])} mm"],
             ["Wall above drill point (modelled)", f"{fmt(i['wall'])} mm"], ["Origin", "Centre of bearing face"]]
    return entry(slug, f"{M} domed cap (acorn) nut", "Acorn cap nuts", "DIN 1587",
                 f"{M}×{fmt(i['P'])} · {fmt(i['s'])} mm AF · h {fmt(i['h'])} mm",
                 f"{M.lower()} acorn nut cap nut dome nut domed hex din 1587 blind stainless a2",
                 f"High-type domed cap nut, {M}: hex body with a one-piece dome that covers the bolt end. Blind threaded hole "
                 "(true ISO 68-1 helix) running out to a plain drilled bore with a 118° drill point. A2 stainless steel.",
                 specs, o, "acorn", "DIN 1587 (2014) dk max, h, m max, s, t min; thread to ISO 68-1 basic profile.")

def e_flange(dn, o, i):
    M = f"M{fmt(dn)}"; slug = f"nutvar-flange-m{fmt(dn)}"
    specs = [["Thread", f"{M} × {fmt(i['P'])} (coarse)"], ["Width across flats s", f"{fmt(i['s'])} mm"],
             ["Flange diameter dc", f"{fmt(i['dc'])} mm"], ["Bearing dia dw (min)", f"{fmt(i['dw'])} mm"],
             ["Overall height m", f"{fmt(i['m'])} mm"], ["Flange thickness c (min)", f"{fmt(i['c'])} mm"],
             ["Serrations (modelled)", f"{i['teeth']} ratchet teeth, {fmt(i['dep'])} mm deep"],
             ["Origin", "Centre of bearing face (serration tips)"]]
    return entry(slug, f"{M} serrated hex flange nut", "Hex flange nuts", "DIN 6923 / ISO 4161",
                 f"{M}×{fmt(i['P'])} · {fmt(i['s'])} mm AF · Ø{fmt(i['dc'])} flange",
                 f"{M.lower()} flange nut serrated whiz nut hex flange din 6923 iso 4161 locking",
                 f"Hexagon nut with an integral conical washer flange, {M}; ratchet serrations on the bearing face bite into the "
                 "joint to resist loosening. True ISO 68-1 helical thread. Zinc-plated steel (class 8). "
                 "Serration count and depth are not set by DIN 6923 and are representative.",
                 specs, o, "flange", "DIN 6923 c, dc, dw, m, s (Westfield table); thread to ISO 68-1 basic profile.")


FAMILIES = [("nylock", NYLOCK, build_nylock, e_nylock, 38),
            ("jam", JAM, build_jam, e_jam, 38),
            ("acorn", ACORN, build_acorn, e_acorn, 26),
            ("flange", FLANGE, build_flange, e_flange, 30)]

t0 = time.time(); entries = []; report = {"ok": [], "nonmanifold": [], "errors": []}
only = os.environ.get("NUTVAR_ONLY")   # e.g. "nylock:8,acorn:8" for quick tests
try:
    for fam, table, build, mk, elev in FAMILIES:
        for dn in table:
            if only and f"{fam}:{dn}" not in only.split(","): continue
            try:
                G['clear_scene_objects']()
                o, info = build(dn)
                slug = f"nutvar-{fam}-m{fmt(dn)}"
                if not is_manifold(o): report["nonmanifold"].append(slug)
                G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
                G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=elev, azim=-28)
                entries.append(mk(dn, o, info)); report["ok"].append([slug, G['tri_count'](o)])
                print("done", slug, G['tri_count'](o), flush=True)
            except Exception:
                report["errors"].append([f"{fam}:{dn}", traceback.format_exc()])
                print(traceback.format_exc(), flush=True)
            if not only: G['save_catalog']("nut-variants", entries)
    if not only: G['save_catalog']("nut-variants", entries)
except Exception:
    report["fatal"] = traceback.format_exc()
report["secs"] = round(time.time() - t0, 1); report["count"] = len(entries)
G['mark_done'](NAME, report)
