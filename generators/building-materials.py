"""Built to Last — standard building materials (US lumber, sheet goods, masonry, EUR pallet).
Run:  blender -b generators/studio.blend --python generators/building-materials.py [-- slug1 slug2 ...]
Every dimension comes from the published sources listed in SRC (looked up Dec 2026).
Wood / OSB / clay / concrete surfaces are procedurally generated (numpy) and baked to JPEG image
textures so they survive GLB export. Units: built in mm, scaled to metres.
"""
import bpy, os, sys, math, json, bmesh, tempfile, traceback, time
import numpy as np
from mathutils import Vector

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "building-materials"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
IN = 25.4
TEX = os.path.join(tempfile.gettempdir(), "btl_build_tex"); os.makedirs(TEX, exist_ok=True)
ONLY = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

SRC = {
    "lumber": [{"label": "Engineering ToolBox — softwood lumber nominal vs actual sizes", "url": "https://engineeringtoolbox.com/softwood-lumber-dimensions-d_1452.html"},
               {"label": "NIST — DOC PS 20 American Softwood Lumber Standard", "url": "https://www.nist.gov/document/doc-ps-20-20-american-softwood-lumber-standard"}],
    "stud": [{"label": "Lowe's — 2 in x 4 in x 92-5/8 in kiln-dried stud", "url": "https://www.lowes.com/pd/2-in-x-4-in-x-92-5-8-in-Hemlock-fir-Kiln-dried-Stud/5015878893"},
             {"label": "JLC — Precut stud lengths", "url": "https://www.jlconline.com/how-to/framing/precut-stud-lengths_o"},
             {"label": "Engineering ToolBox — softwood lumber nominal vs actual sizes", "url": "https://engineeringtoolbox.com/softwood-lumber-dimensions-d_1452.html"}],
    "plywood": [{"label": "Inch Calculator — actual plywood thickness and size", "url": "https://www.inchcalculator.com/actual-plywood-thickness-size/"},
                {"label": "Home Depot — 15/32 in 3-ply sheathing listing", "url": "https://www.homedepot.com:443/p/15-32-in-x-4-ft-x-8-ft-3-Ply-RTD-Sheathing-132411/100067329"}],
    "osb": [{"label": "Do it Best — 7/16 in x 4 ft x 8 ft OSB sheathing", "url": "https://doitbest.com/product/KH71EV/7-16-in-x-4-ft-x-8-ft-osb-sheathing-kh71ev"},
            {"label": "Lowe's — 7/16 Cat PS2-10 OSB sheathing", "url": "https://www.lowes.com/pd/7-16-CAT-PS2-10-OSB-Sheathing-Application-as-4-x-10/1000069183"}],
    "drywall": [{"label": "USG/CGC Construction Handbook ch.1 — gypsum panel sizes, 0.050 in tapered edge", "url": "https://www.usg.com/content/dam/USG_Marketing_Communications/canada/product_promotional_materials/finished_assets/cgc-construction-handbook-ch01-drywall-and-veneer-plaster-products-can-en.pdf"},
                {"label": "National Gypsum — drywall terms (tapered edge)", "url": "https://www.nationalgypsum.com/ngconnects/blog/building-knowledge/drywall-terms-to-know"}],
    "brick": [{"label": "Brick Industry Association TN 10 — modular brick 3-5/8 x 2-1/4 x 7-5/8 in", "url": "https://gobrick.com/media/file/10-dimensioning-and-estimating-brick-masonry.pdf"},
              {"label": "Brick Industry Association TN 41 — solid brick voids ≤ 25 % of bed area", "url": "https://gobrick.com/media/file/41-hollow-brick-masonry.pdf"}],
    "cmu": [{"label": "ASTM C90-08 (sample) — Table 1 min. face shell 1-1/4 in, web 1 in for 8 in units", "url": "https://cdn.standards.iteh.ai/samples/64905/7bfff0b22cbc4300a32a9ae3dfeea408/ASTM-C90-08.pdf"},
            {"label": "Angelus Block — CMU dimensions and sizes (7-5/8 x 7-5/8 x 15-5/8 in)", "url": "https://angelusblock.com/resources/cmu-basics/dimensions-and-sizes/"},
            {"label": "CMHA TEC-001 — two-cell, three-web hollow unit is most common", "url": "https://www.cmha.org/resource/cmu-tec-001/"}],
    "pallet": [{"label": "Mecalux — Euro pallet EPAL components (22 mm boards, 145/100 mm widths, 78 mm blocks)", "url": "https://www.mecalux.com/warehouse-manual/pallet/euro-pallet"},
               {"label": "EPAL Euro pallet data sheet (11 boards, 9 blocks, 78 nails, 17 mm × 45° bottom chamfers)", "url": "https://www.qimarox.com/wp-content/uploads/2020/12/EPAL1_Produktdatenblatt_GB.pdf"},
               {"label": "Pfeifer — 145 × 145 × 78 mm EUR pallet block", "url": "https://www.pfeifergroup.com/en/products/pallet-blocks-and-packaging-timber/pallet-blocks/product-range-and-data/"}],
}

# ======================================================================
#  Procedural textures (numpy) -> JPEG
# ======================================================================
def pnoise(h, w, cy, cx, rng):
    g = rng.random((cy, cx))
    y = np.arange(h) * cy / h; x = np.arange(w) * cx / w
    y0 = np.floor(y).astype(int); x0 = np.floor(x).astype(int)
    fy = y - y0; fx = x - x0
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    y1 = (y0 + 1) % cy; x1 = (x0 + 1) % cx; y0 %= cy; x0 %= cx
    a = g[np.ix_(y0, x0)]; b = g[np.ix_(y0, x1)]; c = g[np.ix_(y1, x0)]; d = g[np.ix_(y1, x1)]
    fx = fx[None, :]; fy = fy[:, None]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy

def fbm(h, w, cy, cx, octv, rng):
    s = np.zeros((h, w)); amp = 1.0; tot = 0
    for i in range(octv):
        s += amp * pnoise(h, w, cy * 2 ** i, cx * 2 ** i, rng); tot += amp; amp *= 0.5
    return s / tot

def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def ring_profile(t):
    f = t - np.floor(t)
    return sstep(0.50, 0.88, f) * (1 - sstep(0.965, 1.0, f))   # gradual early->latewood, abrupt ring boundary

def save_img(name, arr):
    """arr: (h, w, 3) sRGB 0..1, row 0 = bottom (v = 0)."""
    h, w, _ = arr.shape
    rgba = np.ones((h, w, 4), dtype=np.float32); rgba[..., :3] = np.clip(arr, 0, 1)
    img = bpy.data.images.new(name, w, h, alpha=False)
    img.pixels.foreach_set(rgba.ravel())
    path = os.path.join(TEX, name + ".jpg")
    img.filepath_raw = path; img.file_format = 'JPEG'; img.save()
    bpy.data.images.remove(img)
    im = bpy.data.images.load(path); im.name = name
    return im

def mix(c0, c1, t):
    c0 = np.array(c0) / 255.0; c1 = np.array(c1) / 255.0
    return c0[None, None, :] * (1 - t[..., None]) + c1[None, None, :] * t[..., None]

EARLY = (233, 207, 164); LATE = (196, 152, 101)          # spruce-pine-fir, kiln dried

def tex_spf_face():
    """1024x1024 tile: U = 3700 mm along the grain (periodic), V = 300 mm across a face.
    Growth rings = intersection of a face plane with concentric rings around a pith line that
    wanders (distance 25..85 mm) -> flat-sawn cathedrals / rift stripes."""
    rng = np.random.default_rng(11); N = 1024
    U = (np.arange(N) * 3700 / N)[None, :]; V = (np.arange(N) * 300 / N)[:, None]
    n1 = fbm(N, N, 3, 6, 4, rng) - 0.5; n2 = fbm(N, N, 3, 5, 3, rng) - 0.5; n3 = fbm(N, N, 8, 20, 4, rng) - 0.5
    ph = 2 * math.pi * U / 3700
    d = 55 + 22 * np.sin(ph) + 40 * n1
    vc = 150 + 70 * np.sin(2 * ph + 1.0) + 80 * n2
    r = np.sqrt((V - vc) ** 2 + d ** 2)
    t = r / 3.2 + 1.2 * n3
    lw = ring_profile(t)
    fib = fbm(N, N, 280, 10, 2, rng); big = fbm(N, N, 4, 8, 3, rng)
    col = mix(EARLY, LATE, 0.88 * lw)
    col *= (0.95 + 0.09 * fib)[..., None] * (0.94 + 0.1 * big)[..., None]
    return save_img("btl_spf_face", col)

def tex_spf_end():
    """1024x1024 = 640 x 640 mm cross-section of a log, pith at the centre."""
    rng = np.random.default_rng(12); N = 1024
    X = (np.arange(N) * 640 / N)[None, :] - 320; Y = (np.arange(N) * 640 / N)[:, None] - 320
    r = np.sqrt(X ** 2 + Y ** 2)
    wob = fbm(N, N, 6, 6, 4, rng) - 0.5
    t = r / 3.2 + 2.2 * wob + 0.9 * (fbm(N, N, 24, 24, 2, rng) - 0.5)
    lw = ring_profile(t)
    pores = fbm(N, N, 400, 400, 1, rng); saw = 0.5 + 0.5 * np.sin(Y / 1.6 + 3 * wob)
    col = mix((214, 182, 136), (160, 112, 66), 0.92 * lw)
    col *= (0.93 + 0.08 * pores)[..., None] * (0.97 + 0.04 * saw)[..., None]
    return save_img("btl_spf_end", col)

def tex_ply_face():
    """Rotary-peeled softwood veneer: rings appear as contours of a slowly varying peel depth.
    1024x1024 = 2438.4 (U) x 1219.2 (V) mm."""
    rng = np.random.default_rng(21); N = 1024
    h = 34 * fbm(N, N, 7, 2, 4, rng) + 5 * fbm(N, N, 18, 3, 2, rng) + 0.012 * (np.arange(N)[None, :] * 2438.4 / N)
    t = h / 1.7
    lw = ring_profile(t)
    fib = fbm(N, N, 400, 8, 2, rng); big = fbm(N, N, 3, 6, 2, rng)
    col = mix((228, 196, 148), (186, 128, 76), 0.8 * lw)
    col *= (0.95 + 0.08 * fib)[..., None] * (0.93 + 0.12 * big)[..., None]
    return save_img("btl_ply_face", col)

def tex_ply_edge(tag, plies):
    """1024x1024: U = 300 mm along an edge (periodic). Rows 512..1023 = long (8 ft) edge,
    rows 0..511 = short (4 ft) edge. plies: list of thickness fractions; even = grain along 8 ft."""
    rng = np.random.default_rng(22); N = 1024
    side = mix((222, 188, 138), (196, 150, 98), fbm(N, N, 90, 6, 3, rng))
    end = mix((176, 130, 84), (140, 98, 58), fbm(N, N, 140, 220, 2, rng))
    out = np.zeros((N, N, 3))
    bounds = np.cumsum([0] + plies); bounds = bounds / bounds[-1]
    for half, long_edge in ((1, True), (0, False)):
        rows = np.arange(512)
        z = (rows + 0.5) / 512
        idx = np.clip(np.searchsorted(bounds, z, side='right') - 1, 0, len(plies) - 1)
        for k, row in enumerate(rows):
            R = half * 512 + row
            along = (idx[k] % 2 == 0) == long_edge
            out[R] = side[R] if along else end[R]
            dist = np.min(np.abs(bounds[1:-1] - z[k])) * 512 if len(bounds) > 2 else 99
            if dist < 1.6: out[R] *= 0.55          # glue line
    return save_img("btl_ply_edge_" + tag, out)

def tex_osb_face():
    """1024x1024 periodic = 1219.2 mm square. Face strands aligned with the 8 ft axis."""
    rng = np.random.default_rng(31); N = 1024; mmpp = 1219.2 / N
    base = np.array((196, 160, 104)) / 255.0
    can = np.ones((N, N, 3)) * base * 0.75
    for i in range(3200):
        cx, cy = rng.uniform(0, N, 2)
        L = rng.uniform(75, 150) / mmpp; Wd = rng.uniform(10, 30) / mmpp
        a = rng.normal(0, 0.33)
        tone = base * rng.uniform(0.82, 1.12) * np.array((1, rng.uniform(0.95, 1.04), rng.uniform(0.88, 1.06)))
        R = 0.5 * math.hypot(L, Wd) + 2
        xs = np.arange(int(cx - R), int(cx + R)); ys = np.arange(int(cy - R), int(cy + R))
        X = xs[None, :] - cx; Y = ys[:, None] - cy
        al = X * math.cos(a) + Y * math.sin(a); ac = -X * math.sin(a) + Y * math.cos(a)
        m = (np.abs(al) < L / 2) & (np.abs(ac) < Wd / 2)
        edge = m & ((np.abs(ac) > Wd / 2 - 1.2) | (np.abs(al) > L / 2 - 1.2))
        fib = 0.95 + 0.05 * np.sin(ac * 2.3 + rng.uniform(0, 6))
        ix = np.ix_(ys % N, xs % N); sub = can[ix]
        sub[m] = (tone[None, None, :] * fib[..., None])[m]
        sub[edge] *= 0.8
        can[ix] = sub
    can *= (0.95 + 0.07 * fbm(N, N, 200, 200, 1, rng))[..., None]
    return save_img("btl_osb_face", can)

def tex_osb_edge():
    rng = np.random.default_rng(32); N = 512
    lay = fbm(N, N, 60, 10, 3, rng)
    col = mix((150, 112, 66), (205, 168, 112), lay)
    col *= (0.9 + 0.12 * fbm(N, N, 120, 160, 1, rng))[..., None]
    return save_img("btl_osb_edge", col)

def tex_mineral(name, c0, c1, seed, speck_dark, speck_light):
    """1024x1024 periodic = 400 mm square: clay / concrete surface."""
    rng = np.random.default_rng(seed); N = 1024
    col = mix(c0, c1, fbm(N, N, 5, 5, 4, rng))
    col *= (0.94 + 0.1 * fbm(N, N, 260, 260, 2, rng))[..., None]
    hi = pnoise(N, N, 420, 420, rng); hi2 = pnoise(N, N, 300, 300, rng)
    col[hi > 1 - speck_dark] *= 0.55
    col[hi2 > 1 - speck_light] = col[hi2 > 1 - speck_light] * 0.6 + 0.4 * np.array((0.86, 0.85, 0.82))
    return save_img(name, col)

# ======================================================================
#  Materials
# ======================================================================
def mat_img(name, img, rough):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img; t.location = (-400, 200)
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = 0.0
    return m

MATS = {}
def mats():
    if MATS: return MATS
    MATS["spf_face"] = mat_img("SPF lumber face grain", tex_spf_face(), 0.78)
    MATS["spf_end"] = mat_img("SPF lumber end grain", tex_spf_end(), 0.9)
    MATS["ply_face"] = mat_img("Softwood plywood face veneer", tex_ply_face(), 0.8)
    MATS["osb_face"] = mat_img("OSB face strands", tex_osb_face(), 0.75)
    MATS["osb_edge"] = mat_img("OSB edge", tex_osb_edge(), 0.9)
    MATS["clay"] = mat_img("Fired clay brick", tex_mineral("btl_clay", (150, 64, 44), (176, 86, 58), 41, 0.012, 0.004), 0.88)
    MATS["concrete"] = mat_img("Concrete masonry", tex_mineral("btl_concrete", (128, 126, 120), (150, 148, 141), 42, 0.03, 0.02), 0.92)
    MATS["face_paper"] = G['material']("Gypsum board face paper", (0.80, 0.80, 0.76), 0.0, 0.85)
    MATS["back_paper"] = G['material']("Gypsum board back paper", (0.42, 0.40, 0.36), 0.0, 0.9)
    MATS["core"] = G['material']("Gypsum core", (0.74, 0.74, 0.71), 0.0, 0.95)
    return MATS

# ======================================================================
#  Geometry helpers (mm)
# ======================================================================
def loft(bm, stations):
    rings = [[bm.verts.new(p) for p in st] for st in stations]
    n = len(rings[0]); fs = []
    for i in range(len(rings) - 1):
        for j in range(n):
            fs.append(bm.faces.new((rings[i][j], rings[i][(j + 1) % n], rings[i + 1][(j + 1) % n], rings[i + 1][j])))
    fs.append(bm.faces.new(rings[0][::-1])); fs.append(bm.faces.new(rings[-1]))
    return fs

def rrect(w, t, r, seg=4):
    pts = []
    for (cx, cy, a0) in ((r, r, 180), (w - r, r, 270), (w - r, t - r, 0), (r, t - r, 90)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts

def prism(bm, poly, z0, z1):
    return loft(bm, [[(x, y, z0) for x, y in poly], [(x, y, z1) for x, y in poly]])

def rect_poly(x0, y0, x1, y1, ch=0.0, corners=()):
    """ccw rectangle; corners: subset of 0..3 (x0y0, x1y0, x1y1, x0y1) to chamfer by ch."""
    C = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    out = []
    for i, (x, y) in enumerate(C):
        if i in corners:
            px, py = C[i - 1]; nx, ny = C[(i + 1) % 4]
            d1 = Vector((px - x, py - y)).normalized() * ch; d2 = Vector((nx - x, ny - y)).normalized() * ch
            out += [(x + d1.x, y + d1.y), (x + d2.x, y + d2.y)]
        else:
            out.append((x, y))
    return out

def wood_uv(faces, uvl, g, rng, end_idx=1, side_idx=0):
    """Map lumber textures. g = grain axis. Side faces -> face tile (U along grain, V across a face);
    faces normal to the grain -> end-grain tile (log cross-section, pith rules for sawn position)."""
    oth = [a for a in (0, 1, 2) if a != g]
    vs = {v for f in faces for v in f.verts}
    mn = [min(v.co[a] for v in vs) for a in range(3)]; mx = [max(v.co[a] for v in vs) for a in range(3)]
    ext = [mx[a] - mn[a] for a in range(3)]
    offU = rng.uniform(0, 3700); offV = {}
    wb, tc = ext[oth[0]], ext[oth[1]]
    W, T = max(wb, tc), min(wb, tc)
    if T >= 80 and W / T < 1.3:                      # boxed heart (4x4, 6x6)
        ox = 320 - W / 2 + rng.uniform(-12, 12); oy = 320 - T / 2 + rng.uniform(-12, 12)
    else:                                           # flat-sawn: wide face tangent to the rings
        ox = 320 - W / 2 + rng.uniform(-20, 20)
        oy = 320 + rng.uniform(25, max(26, min(110, 640 - 320 - T - 6)))
    for f in faces:
        n = f.normal
        if abs(n[g]) > 0.7:
            f.material_index = end_idx
            for l in f.loops:
                b = l.vert.co[oth[0]] - mn[oth[0]]; c = l.vert.co[oth[1]] - mn[oth[1]]
                p, q = (b, c) if wb >= tc else (c, b)
                l[uvl].uv = ((p + ox) / 640, (q + oy) / 640)
        else:
            f.material_index = side_idx
            k = oth[0] if abs(n[oth[0]]) >= abs(n[oth[1]]) else oth[1]
            s = oth[1] if k == oth[0] else oth[0]
            key = (k, n[k] > 0)
            if key not in offV: offV[key] = rng.uniform(0, max(0.0, 296 - ext[s]))
            for l in f.loops:
                l[uvl].uv = ((l.vert.co[g] - mn[g] + offU) / 3700, (l.vert.co[s] - mn[s] + offV[key]) / 300)

def box_uv(bm, uvl, scale, rng):
    o = rng.uniform(0, 1, 6)
    for f in bm.faces:
        n = f.normal; k = max(range(3), key=lambda a: abs(n[a]))
        a, b = [x for x in range(3) if x != k]
        for l in f.loops:
            l[uvl].uv = (l.vert.co[a] / scale + o[2 * k], l.vert.co[b] / scale + o[2 * k + 1])

def nonmanifold(bm):
    return sum(1 for e in bm.edges if not e.is_manifold)

def make_obj(bm, name, matlist):
    me = bpy.data.meshes.new(name)
    for v in bm.verts: v.co *= 0.001
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    for m in matlist: me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(25))
    return o

def boolean_cut(bm_main, cutters):
    """Exact boolean difference via a modifier evaluated in the depsgraph (no ops)."""
    me = bpy.data.meshes.new("tmp"); bm_main.to_mesh(me); bm_main.free()
    o = bpy.data.objects.new("tmp", me); bpy.context.scene.collection.objects.link(o)
    cobs = []
    for i, cb in enumerate(cutters):
        cm = bpy.data.meshes.new("cut%d" % i); cb.to_mesh(cm); cb.free()
        co = bpy.data.objects.new("cut%d" % i, cm); bpy.context.scene.collection.objects.link(co); cobs.append(co)
        md = o.modifiers.new("b%d" % i, 'BOOLEAN'); md.operation = 'DIFFERENCE'; md.solver = 'EXACT'; md.object = co
        co.hide_render = True
    dg = bpy.context.evaluated_depsgraph_get(); dg.update()
    newme = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    bm = bmesh.new(); bm.from_mesh(newme)
    for x in cobs + [o]: bpy.data.objects.remove(x, do_unlink=True)
    bpy.data.meshes.remove(newme)
    return bm

# ======================================================================
#  Builders
# ======================================================================
EASE = 3.175   # 1/8 in eased edge radius

def build_lumber(name, L, w, t, seed):
    M = mats(); rng = np.random.default_rng(seed)
    bm = bmesh.new()
    prof = rrect(w, t, EASE, 4)
    fs = loft(bm, [[(0.0, y, z) for y, z in prof], [(L, y, z) for y, z in prof]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uvl = bm.loops.layers.uv.new("UVMap")
    wood_uv(fs, uvl, 0, rng)
    nm = nonmanifold(bm)
    return make_obj(bm, name, [M["spf_face"], M["spf_end"]]), nm

def build_sheet(name, kind, t, plies=None):
    """4 x 8 ft panel lying flat: X = 96 in, Y = 48 in, Z = thickness; origin at a bottom corner."""
    M = mats(); L, W = 96 * IN, 48 * IN
    bm = bmesh.new()
    loft(bm, [[(0, 0, 0), (0, W, 0), (0, W, t), (0, 0, t)], [(L, 0, 0), (L, W, 0), (L, W, t), (L, 0, t)]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        n = f.normal
        for l in f.loops:
            x, y, z = l.vert.co
            if abs(n.z) > 0.5:
                f.material_index = 0
                if kind == "ply": uv = (x / L + (0.0 if n.z > 0 else 0.5), y / W + (0.0 if n.z > 0 else 0.37))
                else: uv = (x / 1219.2 + (0 if n.z > 0 else 0.41), y / 1219.2 + (0 if n.z > 0 else 0.23))
            else:
                f.material_index = 1
                if kind == "ply":
                    uv = (x / 300, 0.5 + 0.5 * z / t) if abs(n.y) > 0.5 else (y / 300, 0.5 * z / t)
                else:
                    uv = ((x if abs(n.y) > 0.5 else y) / 300, z / t * 0.25)
            l[uvl].uv = uv
    nm = nonmanifold(bm)
    if kind == "ply":
        edge = mat_img("Plywood edge %d-ply %s" % (len(plies), name), tex_ply_edge(name, plies), 0.88)
        ml = [M["ply_face"], edge]
    else:
        ml = [M["osb_face"], M["osb_edge"]]
    return make_obj(bm, name, ml), nm

def build_drywall(name, t):
    """Gypsum panel: 48 x 96 in, long edges tapered 0.050 in deep over ~2 in, paper-wrapped long edges,
    exposed gypsum core on the cut ends. X = length, Y = width, Z = thickness (face paper up)."""
    M = mats(); L, W = 96 * IN, 48 * IN
    dt = 0.050 * IN; tw = 2.0 * IN; e = 0.8
    top = []
    for k in range(9):                                    # taper from edge (b=0) to full thickness (b=tw)
        s = k / 8; b = e + (tw - e) * s
        top.append((b, t - dt * (1 - s) ** 2))
    prof = [(e, 0), (W - e, 0), (W, e), (W, t - dt - e)]
    prof += [(W - b, z) for b, z in top]                  # right taper, edge -> inside
    prof += [(b, z) for b, z in reversed(top)]            # left taper, inside -> edge
    prof += [(0, t - dt - e), (0, e)]
    bm = bmesh.new()
    loft(bm, [[(0, y, z) for y, z in prof], [(L, y, z) for y, z in prof]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        n = f.normal
        f.material_index = 2 if abs(n.x) > 0.7 else (1 if n.z < -0.7 else 0)
        for l in f.loops:
            x, y, z = l.vert.co; l[uvl].uv = (x / L, y / W) if abs(n.x) < 0.7 else (y / W, z / t)
    nm = nonmanifold(bm)
    return make_obj(bm, name, [M["face_paper"], M["back_paper"], M["core"]]), nm

def build_brick(name, cored, seed):
    """US modular brick 7-5/8 x 3-5/8 x 2-1/4 in, origin bottom corner. Optional 3 x Ø1-1/4 in cores."""
    M = mats(); L, W, H = 7.625 * IN, 3.625 * IN, 2.25 * IN
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co = Vector(((v.co.x + 0.5) * L, (v.co.y + 0.5) * W, (v.co.z + 0.5) * H))
    bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=1.6, segments=2, profile=0.5, affect='EDGES', clamp_overlap=True)
    if cored:
        cut = []
        for cx in (L / 2 - 60, L / 2, L / 2 + 60):
            c = bmesh.new(); r = 0.625 * IN; N = 32
            loft(c, [[(cx + r * math.cos(2 * math.pi * j / N), W / 2 + r * math.sin(2 * math.pi * j / N), z) for j in range(N)] for z in (-3, H + 3)])
            bmesh.ops.recalc_face_normals(c, faces=c.faces); cut.append(c)
        bm = boolean_cut(bm, cut)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uvl = bm.loops.layers.uv.new("UVMap"); box_uv(bm, uvl, 400, np.random.default_rng(seed))
    for f in bm.faces: f.material_index = 0
    nm = nonmanifold(bm)
    return make_obj(bm, name, [M["clay"]]), nm

def build_cmu(name, half, seed):
    """Hollow load-bearing CMU, 8 in nominal width/height. Face shells 1-1/4 in at the bottom flaring to
    1-1/2 in at the top (bedding side up), webs 1-1/8 in (ends) / 1-1/4 in (centre) flaring +1/4 in."""
    M = mats(); W = H = 7.625 * IN; L = (7.625 if half else 15.625) * IN
    fb, ft = 1.25 * IN, 1.5 * IN; eb, et = 1.125 * IN, 1.375 * IN; cb, ct = 1.25 * IN, 1.5 * IN; rc = 0.75 * IN
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co = Vector(((v.co.x + 0.5) * L, (v.co.y + 0.5) * W, (v.co.z + 0.5) * H))
    bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=1.6, segments=2, profile=0.5, affect='EDGES', clamp_overlap=True)
    cores = [(eb, et, L - eb, L - et)] if half else [(eb, et, L / 2 - cb / 2, L / 2 - ct / 2), (L / 2 + cb / 2, L / 2 + ct / 2, L - eb, L - et)]
    cut = []
    for (x0b, x0t, x1b, x1t) in cores:
        st = []
        for z in (-3.0, H + 3.0):
            s = z / H
            x0 = x0b + (x0t - x0b) * s; x1 = x1b + (x1t - x1b) * s; f = fb + (ft - fb) * s
            pr = rrect(x1 - x0, W - 2 * f, rc, 4)
            st.append([(x0 + a, f + b, z) for a, b in pr])
        c = bmesh.new(); loft(c, st); bmesh.ops.recalc_face_normals(c, faces=c.faces); cut.append(c)
    bm = boolean_cut(bm, cut)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uvl = bm.loops.layers.uv.new("UVMap"); box_uv(bm, uvl, 400, np.random.default_rng(seed))
    for f in bm.faces: f.material_index = 0
    nm = nonmanifold(bm)
    return make_obj(bm, name, [M["concrete"]]), nm

def build_pallet(name):
    """EUR/EPAL 1200 x 800 x 144 mm, X = 1200, Y = 800, origin at a bottom corner.
    Bottom: 2 x 100 + 1 x 145 boards (outer ones with 17 mm x 45° chamfers between blocks);
    9 blocks 145 long x 78 high (outer rows 100 wide, centre row 145 wide); 3 stringer boards 800 x 145;
    5 top boards 145/100/145/100/145 (gaps 41.25 mm). All boards 22 mm. Vertical outer corners chamfered."""
    M = mats(); rng = np.random.default_rng(77)
    T, BH, CH = 22.0, 78.0, 10.0
    bxs = [(0, 145), (527.5, 672.5), (1055, 1200)]
    rows = [(0, 100), (327.5, 472.5), (700, 800)]
    bm = bmesh.new(); parts = []
    # bottom boards (loft along X with chamfer stations)
    for (y0, y1) in rows:
        outer = (y1 - y0) < 120
        stations = []
        xs = [0, 145, 170, 502.5, 527.5, 672.5, 697.5, 1030, 1055, 1200]
        cs = [1, 1, 17, 17, 1, 1, 17, 17, 1, 1] if outer else [1] * 10
        for x, c in zip(xs, cs):
            stations.append([(x, y0, 0), (x, y1, 0), (x, y1, T - c), (x, y1 - c, T), (x, y0 + c, T), (x, y0, T - c)])
        parts.append((loft(bm, stations), 0))
    corner_of = lambda x0, y0, x1, y1: tuple(i for i, (cx, cy) in enumerate([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
                                            if cx in (0, 1200) and cy in (0, 800))
    for (x0, x1) in bxs:                                  # blocks
        for (y0, y1) in rows:
            parts.append((prism(bm, rect_poly(x0, y0, x1, y1, CH, corner_of(x0, y0, x1, y1)), T, T + BH), 0))
    for (x0, x1) in bxs:                                  # stringer boards (grain along Y)
        parts.append((prism(bm, rect_poly(x0, 0, x1, 800, CH, corner_of(x0, 0, x1, 800)), T + BH, T + BH + T), 1))
    tops = [(0, 145), (186.25, 286.25), (327.5, 472.5), (513.75, 613.75), (655, 800)]
    for (y0, y1) in tops:                                 # top deck boards
        parts.append((prism(bm, rect_poly(0, y0, 1200, y1, CH, corner_of(0, y0, 1200, y1)), 2 * T + BH, 3 * T + BH), 0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uvl = bm.loops.layers.uv.new("UVMap")
    for fs, g in parts: wood_uv(fs, uvl, g, rng)
    nm = nonmanifold(bm)
    return make_obj(bm, name, [M["spf_face"], M["spf_end"]]), nm

# ======================================================================
#  Catalogue
# ======================================================================
def fin(x):
    """inches -> pretty fraction string"""
    w = int(x); fr = x - w
    from fractions import Fraction
    f = Fraction(fr).limit_denominator(32)
    if f == 0: return f"{w}"
    return (f"{w}-{f.numerator}/{f.denominator}" if w else f"{f.numerator}/{f.denominator}")

ACT = {1: 0.75, 2: 1.5, 3: 2.5, 4: 3.5, 6: 5.5, 8: 7.25, 10: 9.25, 12: 11.25}
LUMBER = [(1, 2, 96), (1, 3, 96), (1, 4, 96), (1, 6, 96), (1, 8, 96), (1, 10, 96), (1, 12, 96),
          (2, 2, 96), (2, 3, 96), (2, 4, 96), (2, 6, 96), (2, 8, 96), (2, 10, 96), (2, 12, 96), (4, 4, 96), (6, 6, 96),
          (2, 4, 120), (2, 4, 144), (2, 4, 92.625), (2, 6, 120), (2, 6, 144), (2, 8, 144), (2, 10, 144), (2, 12, 144), (4, 4, 120)]

def entry(slug, name, family, standard, key, keywords, summary, specs, o, sources, reference, orbit="20deg 60deg auto"):
    return {"slug": slug, "name": name, "family": family, "standard": standard, "category": "Building",
            "key": key, "keywords": keywords, "summary": summary, "specs": specs, "tris": G['tri_count'](o),
            "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": orbit,
            "sources": sources, "reference": reference}

STUDIO_INFO = {}
def studio_scaled(o):
    """The shared studio is sized for small hardware (lights within ~1 m). Perspective framing is
    scale-invariant, so large items are rendered temporarily shrunk to fit the studio, then restored.
    The exported GLB is written before this and keeps true scale."""
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    ctr = sum(bb, Vector()) / 8; rad = max((v - ctr).length for v in bb)
    k = max(1.0, rad / 0.12); sc = o.scale.copy()
    o.scale = sc / k
    def restore():
        o.scale = sc
    return restore

def out(o, slug, elev=24, azim=-38):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    rs = studio_scaled(o)
    try:
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=elev, azim=azim)
    finally:
        rs()

def jobs():
    J = []
    for i, (a, b, Lin) in enumerate(LUMBER):
        t, w = ACT[a], ACT[b]
        stud = abs(Lin - 92.625) < 0.01
        ft = Lin / 12
        slug = f"build-lumber-{a}x{b}-" + ("stud-92-5-8" if stud else f"{int(ft)}ft")
        def f(a=a, b=b, t=t, w=w, Lin=Lin, stud=stud, ft=ft, slug=slug, i=i):
            o, nm = build_lumber(slug, Lin * IN, w * IN, t * IN, 100 + i)
            out(o, slug, elev=22, azim=-64)
            nom = f"{a}×{b}"; act = f"{fin(t)} × {fin(w)} in"
            lname = f"{nom} precut stud, 92-5/8 in" if stud else f"{nom} × {int(ft)} ft"
            green6 = (a == 6)
            return entry(slug, f"{lname} softwood lumber", "Dimensional lumber (US softwood)",
                         "DOC PS 20 American Softwood Lumber Standard" + (" (green size, ≥5 in)" if green6 else " (dry dressed sizes)"),
                         f"{nom} nominal · actual {act} · {fin(Lin)} in long",
                         f"{a}x{b} {nom} lumber board stud timber wood spf framing {int(ft)}ft {fin(Lin)}in dimensional lumber",
                         (f"Nominal {nom} spruce-pine-fir {'precut wall stud' if stud else 'board'} at its real dressed size "
                          f"({act}), {fin(Lin)} in long, with 1/8 in eased edges and visible end grain. "
                          "Wood surface is a procedural SPF growth-ring texture baked to JPEG."),
                         [["Nominal size", f"{nom} in"], ["Actual (dressed) size", act],
                          ["Actual (mm)", f"{t * IN:.1f} × {w * IN:.1f} mm"], ["Length", f"{fin(Lin)} in ({Lin * IN:.0f} mm)"],
                          ["Edges", "Eased, 1/8 in radius"], ["Species group", "Spruce-pine-fir (SPF), kiln dried"],
                          ["Origin", "Bottom corner, lying flat; X = length"]],
                         o, SRC["stud"] if stud else SRC["lumber"],
                         "PS 20 dressed dry sizes (3/4, 1-1/2, 2-1/2, 3-1/2, 5-1/2, 7-1/4, 9-1/4, 11-1/4 in)"
                         + ("; 6×6 is sold at the 5-1/2 in dressed size" if green6 else "")
                         + ("; 92-5/8 in precut stud length for an 8 ft wall with three 1-1/2 in plates" if stud else "") + ".",
                         orbit="30deg 70deg auto")
        J.append((slug, f))
    PLY = [("1-4", "1/4", 7 / 32, [0.3, 0.4, 0.3], "3-ply"), ("1-2", "1/2", 15 / 32, [0.28, 0.44, 0.28], "3-ply"),
           ("3-4", "3/4", 23 / 32, [1, 1.1, 1, 1.1, 1], "5-ply")]
    for tag, nomt, tin, plies, pl in PLY:
        slug = f"build-plywood-{tag}"
        def f(tag=tag, nomt=nomt, tin=tin, plies=plies, pl=pl, slug=slug):
            o, nm = build_sheet(slug, "ply", tin * IN, plies)
            out(o, slug, elev=30, azim=-35)
            return entry(slug, f"{nomt} in plywood sheet, 4 × 8 ft", "Sheet goods", "PS 1 softwood plywood (actual thickness)",
                         f"48 × 96 in · actual {fin(tin)} in ({tin * IN:.1f} mm) · {pl}",
                         f"plywood {nomt} inch sheet 4x8 sheathing cdx panel {fin(tin)}",
                         f"Full 4 × 8 ft softwood plywood panel sold as {nomt} in, modelled at its real {fin(tin)} in thickness. "
                         f"Rotary-cut veneer face and a {pl} edge with alternating grain and glue lines (procedural, baked to JPEG).",
                         [["Sold as", f"{nomt} in"], ["Actual thickness", f"{fin(tin)} in ({tin * IN:.2f} mm)"],
                          ["Panel", "48 × 96 in (1219.2 × 2438.4 mm)"], ["Construction", pl + ", face grain along 8 ft"],
                          ["Origin", "Bottom corner, lying flat"]],
                         o, SRC["plywood"], "Nominal-to-actual plywood thickness table; 4 × 8 ft panel size.", orbit="25deg 60deg auto")
        J.append((slug, f))
    slug = "build-osb-7-16"
    def f(slug=slug):
        t = 7 / 16 * IN
        o, nm = build_sheet(slug, "osb", t)
        out(o, slug, elev=30, azim=-35)
        return entry(slug, "7/16 in OSB sheathing, 4 × 8 ft", "Sheet goods", "PS 2 performance category 7/16 (oriented strand board)",
                     "48 × 96 in · 7/16 in (11.1 mm)", "osb oriented strand board 7/16 sheathing 4x8 panel wafer board",
                     "Oriented strand board wall/roof sheathing panel, 4 × 8 ft × 7/16 in, square edges. "
                     "Face strands run mostly along the 8 ft axis (procedural strand texture baked to JPEG).",
                     [["Thickness", "7/16 in (11.11 mm)"], ["Panel", "48 × 96 in (1219.2 × 2438.4 mm)"], ["Edges", "Square"],
                      ["Strength axis", "Along 8 ft"], ["Origin", "Bottom corner, lying flat"]],
                     o, SRC["osb"], "7/16 Cat PS2-10 OSB 4 × 8 retail sheathing listings.", orbit="25deg 60deg auto")
    J.append((slug, f))
    for tag, nomt, tin in (("1-2", "1/2", 0.5), ("5-8", "5/8", 0.625)):
        slug = f"build-drywall-{tag}"
        def f(tag=tag, nomt=nomt, tin=tin, slug=slug):
            o, nm = build_drywall(slug, tin * IN)
            out(o, slug, elev=30, azim=-35)
            return entry(slug, f"{nomt} in drywall (gypsum board), 4 × 8 ft", "Sheet goods",
                         "ASTM C1396 gypsum board (dimensions per manufacturer data)",
                         f"48 × 96 in · {nomt} in ({tin * IN:.1f} mm) · tapered long edges",
                         f"drywall gypsum board sheetrock wallboard {nomt} inch 4x8 tapered edge" + (" type x fire" if tin > 0.6 else ""),
                         f"{nomt} in gypsum wallboard panel, 4 × 8 ft, with the long edges tapered 0.050 in deep for tape and joint "
                         "compound, face paper wrapped round the long edges, grey back paper and exposed gypsum core at the cut ends.",
                         [["Thickness", f"{nomt} in ({tin * IN:.1f} mm)"], ["Panel", "48 × 96 in (1219.2 × 2438.4 mm)"],
                          ["Long edges", "Tapered, 0.050 in deep × approx. 2 in wide"], ["Ends", "Square cut, core exposed"],
                          ["Origin", "Bottom corner, face up"]],
                         o, SRC["drywall"], "USG/CGC handbook: 1/2 and 5/8 in panels, 8 ft length, nom. 0.050 in taper depth; taper width approximate.",
                         orbit="25deg 60deg auto")
        J.append((slug, f))
    for cored in (False, True):
        slug = "build-brick-modular-" + ("cored" if cored else "solid")
        def f(cored=cored, slug=slug):
            o, nm = build_brick(slug, cored, 51 + cored)
            out(o, slug, elev=28, azim=-35)
            return entry(slug, "US modular brick" + (" (3-core)" if cored else " (solid)"), "Masonry", "BIA modular size, ASTM C216",
                         "7-5/8 × 3-5/8 × 2-1/4 in (194 × 92 × 57 mm)",
                         "brick modular red clay face brick masonry " + ("cored 3 hole" if cored else "solid"),
                         "US modular clay face brick at its specified size (7-5/8 × 3-5/8 × 2-1/4 in); with a 3/8 in mortar joint it "
                         "lays to an 8 × 4 × 2-2/3 in module." + (" Three Ø1-1/4 in cores (about 13 % of bed area, within the 25 % "
                         "limit for solid brick)." if cored else "") + " Fired-clay texture baked to JPEG.",
                         [["Specified size", "7-5/8 × 3-5/8 × 2-1/4 in"], ["Metric", "194 × 92 × 57 mm"],
                          ["Coursing", "3 courses = 8 in with 3/8 in joints"]]
                         + ([["Cores", "3 × Ø1-1/4 in (≈13 % of bed area)"]] if cored else [["Cores", "None (solid)"]])
                         + [["Origin", "Bottom corner"]],
                         o, SRC["brick"], "BIA Technical Note 10 modular brick specified dimensions; TN 41 void limit for solid brick.",
                         orbit="25deg 65deg auto")
        J.append((slug, f))
    for half in (False, True):
        slug = "build-cmu-8x8x8-half" if half else "build-cmu-8x8x16"
        def f(half=half, slug=slug):
            o, nm = build_cmu(slug, half, 61 + half)
            out(o, slug, elev=34, azim=-35)
            L = "7-5/8" if half else "15-5/8"
            return entry(slug, "8 × 8 × 8 in half concrete block (CMU)" if half else "8 × 8 × 16 in concrete block (CMU)", "Masonry",
                         "ASTM C90 hollow load-bearing CMU",
                         f"actual 7-5/8 × 7-5/8 × {L} in · {'1 core' if half else '2 cores'}",
                         "cmu concrete block cinder block 8x8x16 masonry unit hollow" + (" half block 8x8x8" if half else " two core stretcher"),
                         ("Half-length" if half else "Standard two-cell, three-web") + " hollow concrete masonry unit at its specified "
                         f"size (7-5/8 × 7-5/8 × {L} in). Face shells 1-1/4 in at the bottom flaring to 1-1/2 in at the bedding top, "
                         "webs 1-1/8 to 1-1/4 in, rounded tapered cores — meeting ASTM C90 minimum face-shell and web thickness.",
                         [["Nominal", "8 × 8 × 8 in" if half else "8 × 8 × 16 in"], ["Specified size", f"7-5/8 × 7-5/8 × {L} in"],
                          ["Face shell", "1-1/4 in (bottom) → 1-1/2 in (top)"], ["Webs", "End 1-1/8 in" + ("" if half else ", centre 1-1/4 in") + " (+1/4 in at top)"],
                          ["Cores", "1 (half unit)" if half else "2"], ["Origin", "Bottom corner"]],
                         o, SRC["cmu"], "Specified dims = nominal − 3/8 in; ASTM C90 Table 1 minimums for 8 in units (face shell 1-1/4 in, web 1 in, equivalent web 2-1/4 in/ft). Core radius and flare are typical, not standardised.",
                         orbit="30deg 55deg auto")
        J.append((slug, f))
    slug = "build-pallet-eur-1200x800"
    def f(slug=slug):
        o, nm = build_pallet(slug)
        out(o, slug, elev=28, azim=-35)
        return entry(slug, "EUR pallet 1200 × 800 mm (EPAL construction)", "Pallets", "EN 13698-1 (EPAL / EUR 1)",
                     "1200 × 800 × 144 mm · 11 boards · 9 blocks", "euro pallet epal eur 1200x800 wooden pallet skid four way",
                     "Four-way entry block pallet to the EUR 1 / EN 13698-1 layout: 5 top deck boards (145/100/145/100/145 mm), "
                     "3 stringer boards, 9 blocks and 3 bottom boards, all boards 22 mm thick, blocks 78 mm. Outer bottom boards carry "
                     "the 17 mm × 45° fork-entry chamfers between blocks. No EPAL/EUR marks (trademarks) and no nail heads.",
                     [["Overall", "1200 × 800 × 144 mm"], ["Top deck", "3 × 145 + 2 × 100 × 22 mm, gaps 41.25 mm"],
                      ["Stringer boards", "3 × 800 × 145 × 22 mm"], ["Blocks", "6 × 145 × 100 × 78 mm, 3 × 145 × 145 × 78 mm"],
                      ["Bottom boards", "2 × 1200 × 100 × 22 (chamfered), 1 × 1200 × 145 × 22 mm"], ["Fork entry", "4-way"],
                      ["Origin", "Bottom corner"]],
                     o, SRC["pallet"], "EPAL Euro pallet component dimensions (Mecalux table, EPAL data sheet, Pfeifer block range). Corner chamfer size (10 mm) is approximate.",
                     orbit="30deg 60deg auto")
    J.append((slug, f))
    return J

# ======================================================================
NM = {}
def main():
    t0 = time.time(); G['gpu_setup']()
    entries = []; errs = []
    catp = os.path.join(ROOT, "catalog", NAME + ".json")
    old = {}
    if ONLY and os.path.exists(catp):
        old = {e["slug"]: e for e in json.load(open(catp, encoding="utf-8"))}
    for slug, f in jobs():
        if ONLY and slug not in ONLY:
            if slug in old: entries.append(old[slug])
            continue
        try:
            G['clear_scene_objects']()
            entries.append(f())
            obs = [x for x in bpy.data.objects if x.type == 'MESH' and x.name == slug]
            if obs:
                bm = bmesh.new(); bm.from_mesh(obs[0].data); NM[slug] = nonmanifold(bm); bm.free()
            print("OK", slug, flush=True)
        except Exception:
            errs.append(slug + ": " + traceback.format_exc()); print(errs[-1], flush=True)
    G['save_catalog'](NAME, entries)
    return {"n": len(entries), "errors": errs, "secs": round(time.time() - t0, 1), "studio": STUDIO_INFO, "nonmanifold": NM}

try:
    info = main()
except Exception:
    info = {"fatal": traceback.format_exc()}
G['mark_done'](NAME, info)
