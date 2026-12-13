"""Built to Last — ISO metric hardware generator (run inside Blender 4.2+/5.x).

Every dimension below comes from the published tables of:
  ISO 4762 (socket head cap screws), ISO 4032 (hex nuts), ISO 7089 (plain washers),
  ISO 68-1 basic thread profile (60 deg, crest flat P/8, root flat P/4).
Units: metres in Blender/GLB; tables are in millimetres.
Origin convention: screws have z=0 at the bearing face (underside of head), thread toward -z.
Nuts and washers sit on z=0.
"""
import bpy, bmesh, math, os, json
from mathutils import Vector

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
MM = 0.001

# ---------------- standard tables (mm) ----------------
# d: (P, dk, k, s, t)   ISO 4762
SHCS = {
    2: (0.4, 3.8, 2, 1.5, 1.0), 2.5: (0.45, 4.5, 2.5, 2, 1.1), 3: (0.5, 5.5, 3, 2.5, 1.3),
    4: (0.7, 7, 4, 3, 2), 5: (0.8, 8.5, 5, 4, 2.5), 6: (1.0, 10, 6, 5, 3), 8: (1.25, 13, 8, 6, 4),
    10: (1.5, 16, 10, 8, 5), 12: (1.75, 18, 12, 10, 6), 16: (2.0, 24, 16, 14, 8), 20: (2.5, 30, 20, 17, 10),
}
SHCS_LENGTHS = {
    2: [4, 5, 6, 8, 10, 12, 16, 20], 2.5: [5, 6, 8, 10, 12, 16, 20, 25],
    3: [4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40], 4: [6, 8, 10, 12, 16, 20, 25, 30, 35, 40, 50],
    5: [8, 10, 12, 16, 20, 25, 30, 35, 40, 50, 60], 6: [8, 10, 12, 16, 20, 25, 30, 35, 40, 50, 60, 70, 80],
    8: [10, 12, 16, 20, 25, 30, 35, 40, 50, 60, 70, 80, 100], 10: [16, 20, 25, 30, 35, 40, 50, 60, 70, 80, 100],
    12: [20, 25, 30, 35, 40, 50, 60, 70, 80, 100, 120], 16: [30, 40, 50, 60, 80, 100], 20: [40, 50, 60, 80, 100],
}
# d: (P, s, m)   ISO 4032
NUTS = {2: (0.4, 4, 1.6), 2.5: (0.45, 5, 2.0), 3: (0.5, 5.5, 2.4), 4: (0.7, 7, 3.2), 5: (0.8, 8, 4.7),
        6: (1.0, 10, 5.2), 8: (1.25, 13, 6.8), 10: (1.5, 16, 8.4), 12: (1.75, 18, 10.8),
        16: (2.0, 24, 14.8), 20: (2.5, 30, 18.0), 24: (3.0, 36, 21.5)}
# d: (d1, d2, h)   ISO 7089
WASHERS = {2: (2.2, 5, 0.3), 2.5: (2.7, 6, 0.5), 3: (3.2, 7, 0.5), 4: (4.3, 9, 0.8), 5: (5.3, 10, 1.0),
           6: (6.4, 12, 1.6), 8: (8.4, 16, 1.6), 10: (10.5, 20, 2.0), 12: (13, 24, 2.5),
           16: (17, 30, 3.0), 20: (21, 37, 3.0), 24: (25, 44, 4.0)}

SOURCES = {
    "iso4762": [{"label": "fasten.it — DIN EN ISO 4762 dimension table", "url": "https://fasten.it/norms/norm/din_en_iso_4762"},
                {"label": "AMES — Metric socket head cap screw dimensions (ISO 4762:2004)", "url": "https://amesweb.info/Fasteners/Screws/Metric-Hexagon-Socket-Head-Cap-Screw-Dimensions.aspx"}],
    "iso4032": [{"label": "Wermac — Metric hex nut dimensions (ISO 4032)", "url": "https://wermac.org/bolts/dimensions_hex-nuts_across-flats-and-heights_din-iso.html"},
                {"label": "fasten.it — DIN EN ISO 4032 dimension table", "url": "https://fasten.it/norms/norm/din_en_iso_4032"}],
    "iso7089": [{"label": "Westfield Fasteners — ISO 7089 washer table", "url": "https://westfieldfasteners.co.uk/Standards/Washer-ISO7089-M.pdf"},
                {"label": "AMES — Metric flat washer chart (ISO 7089:2000)", "url": "https://amesweb.info/Fasteners/Washers/Standard-Metric-Flat-Washer-Sizes-Dimensions-Chart.aspx"}],
}

def fmt(x):
    return ("%g" % x)

# ---------------- materials ----------------
def material(name, base, metallic, rough):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*base, 1); b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    return m

def mat_black_oxide(): return material("BlackOxideSteel", (0.045, 0.045, 0.048), 1.0, 0.42)
def mat_stainless(): return material("StainlessA2", (0.60, 0.59, 0.57), 1.0, 0.26)

# ---------------- thread geometry ----------------
PH = (0.0, 1/8, 7/16, 11/16)   # ISO 68-1 profile break points (fraction of pitch)

def helix_surface(bm, P, zlo, zhi, N, rfun):
    """Helix-sheared grid: row = one profile phase, so flanks/crests are exact lines.
    rfun(z_clamped, k) -> radius. Rows outside [zlo,zhi] collapse onto the end planes."""
    t0 = math.floor(zlo / P) - 2; t1 = math.ceil(zhi / P) + 2
    rows = [(t, k) for t in range(t0, t1) for k in range(4)]
    V = []
    for (t, k) in rows:
        row = []
        for j in range(N):
            z = (t + PH[k] + j / N) * P
            zc = min(max(z, zlo), zhi)
            r = rfun(zc, k); th = 2 * math.pi * j / N
            row.append(bm.verts.new((r * math.cos(th), r * math.sin(th), zc)))
        V.append(row)
    R = len(V)
    for i in range(R - 5):
        for j in range(N):
            a = V[i][j]; b = V[i + 1][j]
            if j < N - 1: c = V[i + 1][j + 1]; d = V[i][j + 1]
            else: c = V[i + 5][0]; d = V[i + 4][0]
            try: bm.faces.new((a, d, c, b))
            except ValueError: pass

def weld(bm, dist):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=dist)

def ring_at(bm, z, N, eps):
    vs = [v for v in bm.verts if abs(v.co.z - z) < eps and v.is_boundary]
    vs.sort(key=lambda v: math.atan2(v.co.y, v.co.x) % (2 * math.pi))
    return vs

def add_rings(bm, first, specs, N, close_center=None):
    """specs: list of functions j -> (r, z). Bridges first ring through each new ring."""
    prev = first
    for f in specs:
        cur = []
        for j in range(N):
            r, z = f(j); th = 2 * math.pi * j / N
            cur.append(bm.verts.new((r * math.cos(th), r * math.sin(th), z)))
        for j in range(N):
            try: bm.faces.new((prev[j], prev[(j + 1) % N], cur[(j + 1) % N], cur[j]))
            except ValueError: pass
        prev = cur
    if close_center is not None:
        c = bm.verts.new((0, 0, close_center))
        for j in range(N):
            try: bm.faces.new((prev[j], prev[(j + 1) % N], c))
            except ValueError: pass
    return prev

def hex_r(s, j, N):
    th = 2 * math.pi * j / N
    a = (th % (math.pi / 3)) - math.pi / 6
    return (s / 2) / math.cos(a)

def finish(bm, name, mat):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    for p in me.polygons: p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(25))
    except Exception:
        pass
    return o

def ext_thread(d, P, L, Lt, N):
    """External thread from tip (z=0) to bearing face (z=L). Lt = threaded length from tip."""
    H = 0.866025 * P
    rmaj = d / 2; rmin = d / 2 - 5 * H / 8
    prof = (rmaj, rmaj, rmin, rmin)
    rtip = rmin - 0.06 * d
    def rfun(z, k):
        r = prof[k]
        r = min(r, rtip + z)                                   # 45 deg tip chamfer
        u = (z - Lt) / (1.5 * P)
        if u > 0:                                              # thread runout into shank
            u = min(1, u); u = u * u * (3 - 2 * u)
            r = max(r, rmin + (rmaj - rmin) * u)
        return r
    return rfun, rmaj, rmin

def build_shcs(dn, L):
    P, dk, k, s, t = SHCS[dn]
    d = dn
    b = 2 * d + 12
    Lt = (L - 2 * P) if L <= 1.25 * b else b
    N = 48 if d <= 5 else 72
    bm = bmesh.new()
    rfun, rmaj, rmin = ext_thread(d, P, L, Lt, N)
    helix_surface(bm, P, 0.0, L, N, rfun)
    weld(bm, P * 1e-4)
    eps = P * 1e-3
    bot = ring_at(bm, 0.0, N, eps); top = ring_at(bm, L, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    bm.faces.new(list(reversed(bot)))
    c1 = 0.035 * dk; c2 = 0.06 * dk
    depth = t + 0.12 * k
    cone = (s / 2) * 0.6
    specs = [
        lambda j: (dk / 2 - c1, L), lambda j: (dk / 2, L + c1),
        lambda j: (dk / 2, L + k - c2), lambda j: (dk / 2 - c2, L + k),
        lambda j: (hex_r(s, j, N) * 1.06, L + k), lambda j: (hex_r(s, j, N), L + k - 0.06 * s),
        lambda j: (hex_r(s, j, N), L + k - depth),
    ]
    add_rings(bm, top, specs, N, close_center=L + k - depth - cone)
    for v in bm.verts: v.co *= MM; v.co.z -= L * MM
    o = finish(bm, f"ISO4762_M{fmt(dn)}x{L}", mat_black_oxide())
    return o, dict(P=P, dk=dk, k=k, s=s, t=t, b=b, full=(L <= 1.25 * b))

def build_nut(dn):
    P, s, m = NUTS[dn]
    d = dn; N = 48 if d <= 5 else 72
    H = 0.866025 * P
    rmaj = d / 2 + 0.02 * P; rmin = d / 2 - 5 * H / 8 + 0.02 * P
    prof = (rmin, rmin, rmaj, rmaj)        # internal thread: crest at minor dia
    rcs = 0.54 * d                         # 120 deg countersink both faces
    tn = math.tan(math.radians(60))
    def rfun(z, kk):
        r = prof[kk]
        return max(r, rcs - z * tn, rcs - (m - z) * tn)
    bm = bmesh.new()
    helix_surface(bm, P, 0.0, m, N, rfun)
    weld(bm, P * 1e-4)
    eps = P * 1e-3
    bot = ring_at(bm, 0.0, N, eps); top = ring_at(bm, m, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    rc = 0.49 * s; t30 = math.tan(math.radians(30))
    zb = lambda j: (hex_r(s, j, N) - rc) * t30
    specs = [lambda j: (rc, 0.0), lambda j: (hex_r(s, j, N), zb(j)),
             lambda j: (hex_r(s, j, N), m - zb(j)), lambda j: (rc, m)]
    last = add_rings(bm, bot, specs, N)
    for j in range(N):
        try: bm.faces.new((last[j], last[(j + 1) % N], top[(j + 1) % N], top[j]))
        except ValueError: pass
    for v in bm.verts: v.co *= MM
    return finish(bm, f"ISO4032_M{fmt(dn)}", mat_stainless()), dict(P=P, s=s, m=m)

def build_washer(dn):
    d1, d2, h = WASHERS[dn]
    N = 96; e = 0.18 * h; r1 = d1 / 2; r2 = d2 / 2
    bm = bmesh.new()
    first = []
    for j in range(N):
        th = 2 * math.pi * j / N
        first.append(bm.verts.new((r1 * math.cos(th), r1 * math.sin(th), 0)))
    specs = [lambda j: (r2 - e, 0), lambda j: (r2, e), lambda j: (r2, h - e), lambda j: (r2 - e, h),
             lambda j: (r1 + 0.6 * e, h), lambda j: (r1, h - 0.6 * e)]
    last = add_rings(bm, first, specs, N)
    for j in range(N):
        bm.faces.new((last[j], last[(j + 1) % N], first[(j + 1) % N], first[j]))
    for v in bm.verts: v.co *= MM
    return finish(bm, f"ISO7089_M{fmt(dn)}", mat_stainless()), dict(d1=d1, d2=d2, h=h)

# ---------------- studio / output ----------------
def clear_scene_objects():
    keep = {"Backdrop", "Key", "Fill", "Rim", "Camera"}
    for o in list(bpy.data.objects):
        if o.name not in keep: bpy.data.objects.remove(o, do_unlink=True)
    for me in list(bpy.data.meshes):
        if me.users == 0: bpy.data.meshes.remove(me)

def frame_and_render(o, path, rest="upright", elev=24, azim=-38, lens=85, res=(640, 480), samples=40):
    sc = bpy.context.scene; cam = sc.camera
    saved = o.matrix_world.copy()
    if rest == "side":                 # lay a screw on its side, resting on head rim + thread tip
        o.rotation_euler = (0, math.radians(90), 0)
    bpy.context.view_layer.update()
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    zmin = min(v.z for v in bb); o.location.z -= zmin
    bpy.context.view_layer.update()
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    ctr = sum(bb, Vector()) / 8; rad = max((v - ctr).length for v in bb)
    o.location.x -= ctr.x; o.location.y -= ctr.y; ctr.x = 0; ctr.y = 0
    cam.data.lens = lens
    fov = 2 * math.atan(cam.data.sensor_width / (2 * lens)) * (res[1] / res[0])
    dist = rad / math.sin(fov / 2) * 1.08
    e, a = math.radians(elev), math.radians(azim)
    cam.location = ctr + Vector((math.cos(e) * math.sin(-a), -math.cos(e) * math.cos(a), math.sin(e))) * dist
    cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.clip_start = dist * 0.01
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    sc.cycles.samples = samples
    s = sc.render.image_settings; s.file_format = 'JPEG'; s.quality = 85; s.color_mode = 'RGB'
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    s.file_format = 'PNG'
    o.matrix_world = saved

def export_glb(o, path):
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format='GLB', export_apply=True)

def tri_count(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)

def save_catalog(name, entries):
    os.makedirs(os.path.join(ROOT, "catalog"), exist_ok=True)
    with open(os.path.join(ROOT, "catalog", name + ".json"), "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=1)

def rebuild_index():
    import glob
    models = []
    for f in sorted(glob.glob(os.path.join(ROOT, "catalog", "*.json"))):
        models += json.load(open(f, encoding="utf-8"))
    json.dump({"models": models}, open(os.path.join(ROOT, "models.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return len(models)

# ---------------- family runners ----------------
def run_shcs(sizes=None):
    entries = []
    for dn in (sizes or SHCS.keys()):
        for L in SHCS_LENGTHS[dn]:
            clear_scene_objects()
            o, info = build_shcs(dn, L)
            slug = f"iso4762-m{fmt(dn).replace('.', '_')}x{L}"
            export_glb(o, os.path.join(ROOT, "models", slug + ".glb"))
            frame_and_render(o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="side", elev=20, azim=-30)
            P = info["P"]
            entries.append({
                "slug": slug, "name": f"M{fmt(dn)} × {L} socket head cap screw",
                "family": "Socket head cap screws", "standard": "ISO 4762 / DIN 912", "category": "Hardware",
                "key": f"M{fmt(dn)}×{fmt(P)} · L {L} mm · {fmt(info['s'])} mm hex key",
                "keywords": f"m{fmt(dn)} allen bolt shcs din 912 iso 4762 {L}mm cap screw",
                "summary": f"Hexagon socket head cap screw, M{fmt(dn)} coarse thread, {L} mm long, "
                           f"{'fully threaded' if info['full'] else 'partially threaded (' + fmt(info['b']) + ' mm thread)'}. "
                           "Modelled thread is the true ISO 68-1 helical profile, with a chamfered tip and a drill-point socket bottom. "
                           "Black-oxide alloy steel (class 12.9).",
                "specs": [["Thread", f"M{fmt(dn)} × {fmt(P)} (coarse)"], ["Length (under head)", f"{L} mm"],
                          ["Head diameter dk", f"{fmt(info['dk'])} mm"], ["Head height k", f"{fmt(info['k'])} mm"],
                          ["Hex socket s", f"{fmt(info['s'])} mm"], ["Socket depth t (min)", f"{fmt(info['t'])} mm"],
                          ["Thread length b", "full" if info['full'] else f"{fmt(info['b'])} mm"],
                          ["Origin", "Underside of head (bearing face)"]],
                "tris": tri_count(o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
                "orbit": "0deg 80deg auto", "sources": SOURCES["iso4762"],
                "reference": "ISO 4762 nominal dimensions; thread to ISO 68-1 basic profile.",
            })
    return entries

def run_nuts():
    entries = []
    for dn in NUTS:
        clear_scene_objects()
        o, info = build_nut(dn)
        slug = f"iso4032-m{fmt(dn).replace('.', '_')}"
        export_glb(o, os.path.join(ROOT, "models", slug + ".glb"))
        frame_and_render(o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=34, azim=-28)
        entries.append({
            "slug": slug, "name": f"M{fmt(dn)} hex nut", "family": "Hex nuts", "standard": "ISO 4032 / DIN 934",
            "category": "Hardware", "key": f"M{fmt(dn)}×{fmt(info['P'])} · {fmt(info['s'])} mm AF · {fmt(info['m'])} mm tall",
            "keywords": f"m{fmt(dn)} nut hexagon iso 4032 din 934 stainless",
            "summary": f"Regular (style 1) hexagon nut, M{fmt(dn)} coarse internal thread modelled as a true helix, "
                       "30° chamfers on both faces and 120° thread countersinks. A2 stainless steel.",
            "specs": [["Thread", f"M{fmt(dn)} × {fmt(info['P'])}"], ["Width across flats s", f"{fmt(info['s'])} mm"],
                      ["Width across corners", f"{info['s'] / math.cos(math.pi / 6):.2f} mm"],
                      ["Height m", f"{fmt(info['m'])} mm"], ["Wrench size", f"{fmt(info['s'])} mm"]],
            "tris": tri_count(o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": "20deg 55deg auto", "sources": SOURCES["iso4032"],
            "reference": "ISO 4032 nominal dimensions; thread to ISO 68-1 basic profile.",
        })
    return entries

def run_washers():
    entries = []
    for dn in WASHERS:
        clear_scene_objects()
        o, info = build_washer(dn)
        slug = f"iso7089-m{fmt(dn).replace('.', '_')}"
        export_glb(o, os.path.join(ROOT, "models", slug + ".glb"))
        frame_and_render(o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=38, azim=-25)
        entries.append({
            "slug": slug, "name": f"M{fmt(dn)} flat washer", "family": "Flat washers", "standard": "ISO 7089 / DIN 125-A",
            "category": "Hardware", "key": f"Ø{fmt(info['d1'])} / Ø{fmt(info['d2'])} × {fmt(info['h'])} mm",
            "keywords": f"m{fmt(dn)} washer plain flat iso 7089 din 125",
            "summary": f"Plain washer, normal series, for M{fmt(dn)} bolts. Stamped edge rounding on the die-roll side. A2 stainless steel.",
            "specs": [["Bolt size", f"M{fmt(dn)}"], ["Inner diameter d1", f"{fmt(info['d1'])} mm"],
                      ["Outer diameter d2", f"{fmt(info['d2'])} mm"], ["Thickness h", f"{fmt(info['h'])} mm"]],
            "tris": tri_count(o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": "20deg 50deg auto", "sources": SOURCES["iso7089"],
            "reference": "ISO 7089 nominal dimensions.",
        })
    return entries

# ---------------- background-mode helpers (used by parallel agents) ----------------
def gpu_setup():
    """Call first in any `blender -b generators/studio.blend --python ...` run."""
    sc = bpy.context.scene
    try:
        cp = bpy.context.preferences.addons['cycles'].preferences
        cp.compute_device_type = 'OPTIX'; cp.get_devices()
        for d in cp.devices: d.use = (d.type == 'OPTIX')
    except Exception as e:
        print("GPU setup warning:", e)
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'GPU'; sc.cycles.use_denoising = True

def mark_done(name, info):
    with open(os.path.join(ROOT, "generators", "logs", name + ".done.json"), "w", encoding="utf-8") as f:
        json.dump(info, f)
