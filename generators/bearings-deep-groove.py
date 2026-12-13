"""Built to Last — metric deep groove ball bearings (shielded ZZ and sealed 2RS).

Boundary dimensions d x D x B and r_s min follow ISO 15 (radial bearings, boundary dimensions)
as tabulated by bearing makers/distributors (sources in SRC below). Edge radii are drawn at
1.4 x r_s min, which lies between r_s min and r_s max of ISO 582.
Internal proportions (land diameters, ball size, groove conformity) use typical published
ratios for single-row deep groove bearings: ball dia ~0.58 x section height, raceway groove
radius 0.53 x ball dia. The balls are hidden behind the shields/seals and are not modelled.

Origin: centre of the bearing. Axis: +Z (bearing lies flat). Units: metres (built in mm).
"""
import math, os, sys, json, time, traceback

# ---------------- table (mm): designation -> (d, D, B, r_s min) ----------------
SIZES = [
    ("623", 3, 10, 4, 0.15), ("624", 4, 13, 5, 0.2), ("625", 5, 16, 5, 0.3), ("626", 6, 19, 6, 0.3),
    ("627", 7, 22, 7, 0.3), ("608", 8, 22, 7, 0.3), ("609", 9, 24, 7, 0.3),
    ("6800", 10, 19, 5, 0.3), ("6801", 12, 21, 5, 0.3), ("6802", 15, 24, 5, 0.3), ("6803", 17, 26, 5, 0.3),
    ("6804", 20, 32, 7, 0.3), ("6805", 25, 37, 7, 0.3), ("6806", 30, 42, 7, 0.3),
    ("6900", 10, 22, 6, 0.3), ("6901", 12, 24, 6, 0.3), ("6902", 15, 28, 7, 0.3), ("6903", 17, 30, 7, 0.3),
    ("6904", 20, 37, 9, 0.3), ("6905", 25, 42, 9, 0.3), ("6906", 30, 47, 9, 0.3),
    ("6000", 10, 26, 8, 0.3), ("6001", 12, 28, 8, 0.3), ("6002", 15, 32, 9, 0.3), ("6003", 17, 35, 10, 0.3),
    ("6004", 20, 42, 12, 0.6), ("6005", 25, 47, 12, 0.6), ("6006", 30, 55, 13, 1.0),
    ("6200", 10, 30, 9, 0.6), ("6201", 12, 32, 10, 0.6), ("6202", 15, 35, 11, 0.6), ("6203", 17, 40, 12, 0.6),
    ("6204", 20, 47, 14, 1.0), ("6205", 25, 52, 15, 1.0), ("6206", 30, 62, 16, 1.0),
    ("6300", 10, 35, 11, 0.6), ("6301", 12, 37, 12, 1.0), ("6302", 15, 42, 13, 1.0), ("6303", 17, 47, 14, 1.0),
    ("6304", 20, 52, 15, 1.1), ("6305", 25, 62, 17, 1.1),
]
SEALED = {"608", "625", "626", "6000", "6001", "6200", "6201", "6202", "6203", "6204"}

SERIES = {"62": ("Miniature", "ISO 15 diameter series 2 (miniature 62x / 60x)"),
          "68": ("Thin section", "ISO 15 dimension series 18"), "69": ("Thin section", "ISO 15 dimension series 19"),
          "60": ("Extra light", "ISO 15 dimension series 10"), "62s": ("Light", "ISO 15 dimension series 02"),
          "63": ("Medium", "ISO 15 dimension series 03")}

SRC_MINI = [{"label": "NSK — Miniature ball bearings catalog (d, D, B, r min)",
             "url": "https://www.nsk.com/content/dam/nsk/am/en_us/documents/bearings-americas/Miniature%20Ball%20Bearings.pdf"},
            {"label": "Kinex — Miniature single row deep groove ball bearings (dimension table)",
             "url": "https://www.kinex.sk/products/miniature-single-row-deep-groove-ball-bearings/"}]
SRC_THIN = [{"label": "igus — Ball bearing dimension table (6800/6900 series d x D x B)",
             "url": "https://www.igus.co.uk/ball-bearings/wiki/ball-bearing-dimension-table"},
            {"label": "6000/6200/6300/6800/6900 dimension table incl. r min (PDF)",
             "url": "https://cdn.shopify.com/s/files/1/0263/9193/7069/files/6000-6200-6300-6800-6900-NR.pdf"}]
SRC_STD = [{"label": "Miki Pulley — Ball bearing standard dimensions table (excerpt from JIS B 1512 / ISO 15)",
            "url": "https://www.mikipulley.co.jp/en/resources/standards-bearing-mounting-dimensions"},
           {"label": "6000/6200/6300/6800/6900 dimension table incl. r min (PDF)",
            "url": "https://cdn.shopify.com/s/files/1/0263/9193/7069/files/6000-6200-6300-6800-6900-NR.pdf"},
           {"label": "igus — Ball bearing dimension table",
            "url": "https://www.igus.co.uk/ball-bearings/wiki/ball-bearing-dimension-table"}]


def series_of(des):
    if len(des) == 3: return "62"
    p = des[:2]
    return "62s" if p == "62" else p


def sources_for(des):
    s = series_of(des)
    if s == "62": return SRC_MINI
    if s in ("68", "69"): return SRC_THIN
    return SRC_STD


# ---------------- 2D profile helpers (r, z) in mm ----------------
def fillet_poly(pts):
    """pts: list of (r, z, rad). Returns closed polyline with tangent arcs at corners with rad>0."""
    out = []
    n = len(pts)
    for i in range(n):
        r, z, rad = pts[i]
        if rad <= 0:
            out.append((r, z)); continue
        ar, az = pts[i - 1][0], pts[i - 1][1]
        cr, cz = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        ux, uy = ar - r, az - z; lu = math.hypot(ux, uy); ux /= lu; uy /= lu
        vx, vy = cr - r, cz - z; lv = math.hypot(vx, vy); vx /= lv; vy /= lv
        th = math.acos(max(-1, min(1, ux * vx + uy * vy)))
        dist = rad / math.tan(th / 2)
        dist = min(dist, 0.45 * lu, 0.45 * lv); radr = dist * math.tan(th / 2)
        bx, by = ux + vx, uy + vy; lb = math.hypot(bx, by); bx /= lb; by /= lb
        cxx = r + bx * radr / math.sin(th / 2); czz = z + by * radr / math.sin(th / 2)
        t1 = (r + ux * dist, z + uy * dist); t2 = (r + vx * dist, z + vy * dist)
        a1 = math.atan2(t1[1] - czz, t1[0] - cxx); a2 = math.atan2(t2[1] - czz, t2[0] - cxx)
        da = a2 - a1
        while da > math.pi: da -= 2 * math.pi
        while da < -math.pi: da += 2 * math.pi
        k = 5 if radr > 0.25 else 3
        for s in range(k + 1):
            a = a1 + da * s / k
            out.append((cxx + radr * math.cos(a), czz + radr * math.sin(a)))
    return out


def arc_pts(cr, cz, rho, z_from, z_to, side, k):
    """Raceway arc on circle centre (cr,cz) radius rho from z_from to z_to; side=+1 bulges to +r."""
    out = []
    for s in range(1, k):
        z = z_from + (z_to - z_from) * s / k
        out.append((cr + side * math.sqrt(max(0.0, rho * rho - (z - cz) ** 2)), z))
    return out


def mirror_top(top):
    """Given a polygon walk for the top half (z>=0) listed from z=0 upward... not used."""
    return top


def profiles(d, D, B, rmin, kind):
    """Return dict of closed (r,z) profiles: outer, inner, top seal/shield, bottom seal/shield."""
    Ri, Ro = d / 2, D / 2
    S = (D - d) / 2.0
    zf = B / 2.0
    c = 1.4 * rmin                  # outer edge radius (ISO 582: r_min <= r <= r_max)
    c2 = max(0.05, 0.3 * rmin)      # small break on the land edges
    dm = (D + d) / 2.0
    Dw = 0.58 * S                   # ball diameter (hidden)
    rho = 0.53 * Dw                 # raceway groove radius
    Rsh = Ro - 0.21 * S             # outer ring face inner edge (shield/seal counterbore)
    Rg = Rsh + 0.055 * S            # shield/seal retaining groove (outer ring)
    Rland = Ro - 0.27 * S           # outer ring land under the shield
    Rl = Ri + 0.24 * S              # inner ring face outer edge (shield gap land)
    Rsi = Ri + 0.30 * S             # inner ring shoulder
    if kind == "zz":
        t = max(0.18, 0.035 * B)    # pressed steel shield thickness
        rec = max(0.12, 0.035 * B)  # shield face recessed below ring face
        e = 0.6 * t                 # embossed step of the shield
        gz_top = zf - rec; gz_bot = zf - rec - t - 0.02
        zn = gz_top - t - e - max(0.12, 0.04 * B)
    else:
        rec = max(0.08, 0.02 * B)
        zt = zf - rec
        gz_top = zt - 0.02 * B; gz_bot = zt - 0.085 * B
        zn = zt - 0.15 * B
    # outer ring raceway
    cro = dm / 2 + Dw / 2 - rho
    zr_o = math.sqrt(rho ** 2 - (Rland - cro) ** 2)
    cri = dm / 2 - Dw / 2 + rho
    zr_i = math.sqrt(rho ** 2 - (Rsi - cri) ** 2)
    assert zr_o < gz_bot - 0.1 and zr_i < zn - 0.1, ("raceway too wide", zr_o, zr_i, gz_bot, zn)

    def sym(top):   # top: list from z>0 ... ; build mirrored bottom in reverse
        return top
    # ---- outer ring: walk CCW: bottom face outer -> OD -> top face -> bore side down
    o = [(Ro, -zf, c), (Ro, zf, c), (Rsh, zf, c2), (Rsh, gz_top, 0), (Rg, gz_top, 0), (Rg, gz_bot, 0),
         (Rland, gz_bot, 0)]
    oo = fillet_poly(o + [(Rland, -gz_bot, 0), (Rg, -gz_bot, 0), (Rg, -gz_top, 0), (Rsh, -gz_top, 0), (Rsh, -zf, c2)])
    # insert raceway arc between (Rland, gz_bot) and (Rland, -gz_bot)
    idx = oo.index((Rland, gz_bot))
    race_o = [(Rland, zr_o)] + arc_pts(cro, 0, rho, zr_o, -zr_o, +1, 10) + [(Rland, -zr_o)]
    outer = oo[:idx + 1] + race_o + oo[idx + 1:]
    # ---- inner ring
    ii = fillet_poly([(Ri, zf, c), (Ri, -zf, c), (Rl, -zf, c2), (Rl, -zn, 0), (Rsi, -zn, 0),
                      (Rsi, zn, 0), (Rl, zn, 0), (Rl, zf, c2)])
    idx = ii.index((Rsi, -zn))
    race_i = [(Rsi, -zr_i)] + arc_pts(cri, 0, rho, -zr_i, zr_i, -1, 10) + [(Rsi, zr_i)]
    inner = ii[:idx + 1] + race_i + ii[idx + 1:]
    # ---- closures (top; bottom mirrored)
    gap = max(0.05, 0.025 * S)
    if kind == "zz":
        ztop = gz_top - 0.01
        Rrim = Rg - 0.02
        Rs1 = Rland - 0.01 * S; Rs2 = Rland - 0.07 * S; Rid = Rl + gap
        top = [(Rrim, ztop), (Rs1, ztop), (Rs2, ztop - e), (Rid + 0.03 * S, ztop - e), (Rid, ztop - e - 0.25 * t),
               (Rid, ztop - e - t), (Rs2 - 0.02 * S, ztop - e - t), (Rs1 - 0.02 * S, ztop - t), (Rrim, ztop - t)]
        cl = [(r, z, (0.4 * t if 0 < i < len(top) - 1 and i not in (4, 5) else 0)) for i, (r, z) in enumerate(top)]
        top = fillet_poly(cl)
    else:
        Rrim = Rg - 0.02
        Rlip = Rl + 0.005 * S + 0.01
        top = [(Rrim, gz_top - 0.01, 0.01 * B), (Rsh - 0.015, gz_top - 0.01, 0), (Rsh - 0.035 * S, zt, 0.02 * B),
               (Rsh - 0.07 * S, zt - 0.025 * B, 0.01 * B), (Rsh - 0.105 * S, zt - 0.005 * B, 0.015 * B),
               (Rl + 0.08 * S, zt - 0.035 * B, 0.02 * B), (Rlip, zt - 0.06 * B, 0.006 * B), (Rlip, zt - 0.095 * B, 0.006 * B),
               (Rl + 0.05 * S, zt - 0.11 * B, 0.01 * B), (Rland - 0.03 * S, zt - 0.11 * B, 0.006 * B),
               (Rland - 0.03 * S, gz_bot + 0.01, 0), (Rrim, gz_bot + 0.01, 0.01 * B)]
        top = fillet_poly(top)
        assert zt - 0.11 * B > zn + 0.05, "seal hits inner ring notch"
    bottom = [(r, -z) for (r, z) in reversed(top)]
    info = dict(Dw=Dw, dm=dm, c=c, rho=rho, shield_gap=gap, recess=rec)
    return outer, inner, top, bottom, info


# ---------------- Blender part ----------------
def build(G, des, d, D, B, rmin, kind):
    import bpy, bmesh
    outer, inner, top, bottom, info = profiles(d, D, B, rmin, kind)
    N = 80 if D <= 26 else (96 if D <= 42 else 112)
    bm = bmesh.new()

    def revolve(prof, mi):
        rows = []
        for (r, z) in prof:
            rows.append([bm.verts.new((r * math.cos(2 * math.pi * j / N), r * math.sin(2 * math.pi * j / N), z)) for j in range(N)])
        M = len(rows)
        for i in range(M):
            a, b = rows[i], rows[(i + 1) % M]
            for j in range(N):
                f = bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))
                f.material_index = mi
    revolve(outer, 0); revolve(inner, 0)
    revolve(top, 1); revolve(bottom, 1)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    for v in bm.verts: v.co *= 0.001
    name = f"bearing_{des}_{kind}"
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    me.materials.append(G['material']("BearingSteel", (0.66, 0.66, 0.67), 1.0, 0.2))
    if kind == "zz":
        me.materials.append(G['material']("ShieldSteel", (0.42, 0.43, 0.45), 1.0, 0.42))
    else:
        me.materials.append(G['material']("NitrileSeal", (0.012, 0.012, 0.014), 0.0, 0.55))
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o, nonman, info


def entry(des, d, D, B, rmin, kind, tris, info):
    s = series_of(des); sname, sstd = SERIES[s]
    slug = f"bearing-{des}-{kind}"
    ktxt = "ZZ shielded" if kind == "zz" else "2RS sealed"
    closure = ("two pressed-steel shields (ZZ) crimped into a groove in the outer ring, with an embossed step ring "
               "and a small non-contact gap to the inner ring" if kind == "zz" else
               "two nitrile-rubber contact seals (2RS) held in the outer-ring groove, with a lip running on the inner ring")
    return {
        "slug": slug, "name": f"{des}-{'ZZ' if kind == 'zz' else '2RS'} deep groove ball bearing ({d}×{D}×{B})",
        "family": "Deep groove ball bearings", "standard": "ISO 15 boundary dimensions / ISO 582 chamfers",
        "category": "Bearings",
        "key": f"{d} × {D} × {B} mm · {ktxt} · r min {('%g' % rmin)} mm",
        "keywords": f"{des} {des}zz {des}-2z {des}2rs {des}-2rs ball bearing deep groove {d}x{D}x{B} {d}mm bore "
                    f"{'shielded metal shield' if kind == 'zz' else 'sealed rubber seal'} {sname.lower()} skate printer",
        "summary": f"Single-row deep groove ball bearing {des} ({sname.lower()} series), {d} mm bore, {D} mm OD, {B} mm wide, "
                   f"with {closure}. Rings are bearing steel with ISO 582 edge radii; the balls sit hidden behind the "
                   f"{'shields' if kind == 'zz' else 'seals'} and are not modelled.",
        "specs": [["Designation", f"{des}-{'ZZ' if kind == 'zz' else '2RS'}"], ["Bore d", f"{d} mm"],
                  ["Outside diameter D", f"{D} mm"], ["Width B", f"{B} mm"],
                  ["Chamfer r s min", f"{'%g' % rmin} mm (modelled {info['c']:.2f} mm)"],
                  ["Series", f"{sname} — {sstd}"],
                  ["Closure", "2 steel shields (non-contact)" if kind == "zz" else "2 rubber contact seals"],
                  ["Material", "Bearing steel rings" + (", steel shields" if kind == "zz" else ", NBR seals")],
                  ["Origin", "Centre of bearing, axis +Z"]],
        "tris": tris, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
        "orbit": "20deg 40deg auto", "sources": sources_for(des),
        "reference": "d × D × B and r s min from the ISO 15 tables reproduced by the sources; edge radius 1.4 × r s min "
                     "(within ISO 582 limits); shield/seal and land proportions typical of single-row deep groove bearings.",
    }


def main():
    import bpy
    ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
    NAME = "bearings-deep-groove"
    G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
    G['gpu_setup']()
    t0 = time.time(); entries = []; errors = []; stats = []
    only = os.environ.get("BTL_ONLY")
    jobs = [(s, "zz") for s in SIZES] + [(s, "2rs") for s in SIZES if s[0] in SEALED]
    for (des, d, D, B, rmin), kind in jobs:
        if only and des not in only.split(","): continue
        try:
            G['clear_scene_objects']()
            o, nonman, info = build(G, des, d, D, B, rmin, kind)
            slug = f"bearing-{des}-{kind}"
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="upright", elev=38, azim=-30)
            tris = G['tri_count'](o)
            entries.append(entry(des, d, D, B, rmin, kind, tris, info))
            stats.append([slug, tris, nonman])
        except Exception:
            errors.append([des, kind, traceback.format_exc()])
    if not only:
        G['save_catalog'](NAME, entries)
    G['mark_done'](NAME, {"n": len(entries), "errors": errors, "stats": stats, "secs": round(time.time() - t0, 1)})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
        with open(os.path.join(ROOT, "generators", "logs", "bearings-deep-groove.done.json"), "w") as f:
            json.dump({"fatal": traceback.format_exc()}, f)
