"""Built to Last - Office family (run in background Blender: blender -b studio.blend --python office.py).

Models (built in millimetres, scaled to metres):
  ISO 216 A4 500-sheet wrapped ream; single sheets A3/A4/A5 and ANSI US Letter/Legal (0.1 mm, 80 g/m2)
  Fold-back binder clips 19 / 32 / 51 mm; Gem paper clips 33 mm (No.1) and 50 mm (Jumbo)
  26/6 staple strip (210 staples) and single staple; push pin
  Letter-size 3-ring D-ring binders 1" / 2" / 3" (laid open flat)
  #10 envelope (commercial flap, open); 3x5 and 4x6 index cards; ISO/IEC 7810 ID-1 blank card
  Hexagonal HB pencil, sharpened, with ferrule and eraser
Sources are listed per model in the catalog entries.
"""
import bpy, os, sys, math, json, bmesh, traceback
from mathutils import Vector

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "office"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
IN = 25.4
CUR = [0]
mat = G['material']

# ------------------------------------------------------------------ 2D helpers
def arc(cx, cy, r, a0, a1, n):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]

def dedup(pts, closed=True, eps=1e-6):
    out = []
    for p in pts:
        if not out or abs(p[0] - out[-1][0]) > eps or abs(p[1] - out[-1][1]) > eps: out.append(tuple(p))
    if closed and len(out) > 2 and abs(out[0][0] - out[-1][0]) < eps and abs(out[0][1] - out[-1][1]) < eps: out.pop()
    return out

def offset_pl(pts, d, closed=False):
    n = len(pts); res = []
    for i in range(n):
        p = Vector(pts[i])
        if closed or 0 < i < n - 1:
            a = Vector(pts[i - 1]); b = Vector(pts[(i + 1) % n])
            e1 = (p - a).normalized(); e2 = (b - p).normalized()
            n1 = Vector((-e1.y, e1.x)); n2 = Vector((-e2.y, e2.x))
            m = n1 + n2
            if m.length < 1e-9: m = n1.copy()
            m.normalize(); s = max(0.3, m.dot(n1))
            q = p + m * (d / s)
        elif i == 0:
            e = (Vector(pts[1]) - p).normalized(); q = p + Vector((-e.y, e.x)) * d
        else:
            e = (p - Vector(pts[i - 1])).normalized(); q = p + Vector((-e.y, e.x)) * d
        res.append((q.x, q.y))
    return res

def thick(pts, t):
    return offset_pl(pts, t / 2) + offset_pl(pts, -t / 2)[::-1]

def fillet(pts, radii, seg=6, closed=False, min_turn=5.0):
    """Round polyline corners with quadratic Beziers. radii: float or list per vertex."""
    n = len(pts); out = []
    for i in range(n):
        p = Vector(pts[i]); r = radii[i] if isinstance(radii, (list, tuple)) else radii
        if (not closed and (i == 0 or i == n - 1)) or r <= 0:
            out.append(tuple(p)); continue
        a = Vector(pts[i - 1]); b = Vector(pts[(i + 1) % n])
        d1 = p - a; d2 = b - p; l1 = d1.length; l2 = d2.length
        d1n = d1 / l1; d2n = d2 / l2
        ang = math.acos(max(-1.0, min(1.0, d1n.dot(d2n))))
        if math.degrees(ang) < min_turn: out.append(tuple(p)); continue
        td = min(r * math.tan(ang / 2), 0.45 * l1, 0.45 * l2)
        A = p - d1n * td; C = p + d2n * td
        for k in range(seg + 1):
            s = k / seg; q = A * (1 - s) ** 2 + p * (2 * (1 - s) * s) + C * (s * s); out.append(tuple(q))
    return out

def rr_pts(a, b, rc, seg):
    rc = max(0.05, min(rc, a - 0.01, b - 0.01)); pts = []
    for cx, cy, st in ((a - rc, b - rc, 0), (-(a - rc), b - rc, 90), (-(a - rc), -(b - rc), 180), (a - rc, -(b - rc), 270)):
        for k in range(seg + 1):
            th = math.radians(st + 90 * k / seg); pts.append((cx + rc * math.cos(th), cy + rc * math.sin(th)))
    return pts

# ------------------------------------------------------------------ bmesh primitives
def _mark(fs):
    for f in fs: f.material_index = CUR[0]

def box(bm, x0, x1, y0, y1, z0, z1):
    x0, x1 = min(x0, x1), max(x0, x1); y0, y1 = min(y0, y1), max(y0, y1); z0, z1 = min(z0, z1), max(z0, z1)
    c = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    v = [bm.verts.new(p) for p in c]
    F = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    _mark([bm.faces.new([v[i] for i in f]) for f in F])

def P3(axis, u, v, a):
    if axis == 'z': return (u, v, a)
    if axis == 'x': return (a, u, v)
    return (u, a, v)

def prism(bm, pts, axis, a0, a1):
    pts = dedup(pts)
    b = [bm.verts.new(P3(axis, u, v, a0)) for u, v in pts]
    t = [bm.verts.new(P3(axis, u, v, a1)) for u, v in pts]
    n = len(pts); fs = [bm.faces.new(b), bm.faces.new(list(reversed(t)))]
    for i in range(n):
        j = (i + 1) % n; fs.append(bm.faces.new((b[i], b[j], t[j], t[i])))
    _mark(fs)

def loft(bm, rings, cap0=True, cap1=True):
    R = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(R[0]); fs = []
    if cap0: fs.append(bm.faces.new(list(reversed(R[0]))))
    if cap1: fs.append(bm.faces.new(R[-1]))
    for a, b in zip(R, R[1:]):
        for j in range(n):
            k = (j + 1) % n; fs.append(bm.faces.new((a[j], a[k], b[k], b[j])))
    _mark(fs); return R, fs

def loft_rr(bm, prof, L, W, rc, seg=4, cx=0.0, cy=0.0):
    rings = []
    for ix, iy, z in prof:
        pts = rr_pts(L / 2 - ix, W / 2 - iy, rc - min(ix, iy), seg)
        rings.append([(cx + x, cy + y, z) for x, y in pts])
    loft(bm, rings)

def lathe(bm, prof, N, cx=0.0, cy=0.0):
    """prof: list of (r, z); first and last points must have r == 0 (closed solid of revolution)."""
    rings = []
    for r, z in prof:
        if r < 1e-9: rings.append([bm.verts.new((cx, cy, z))])
        else: rings.append([bm.verts.new((cx + r * math.cos(2 * math.pi * j / N), cy + r * math.sin(2 * math.pi * j / N), z)) for j in range(N)])
    fs = []
    for a, b in zip(rings, rings[1:]):
        if len(a) == 1 and len(b) == 1: continue
        for j in range(N):
            k = (j + 1) % N
            if len(a) == 1: fs.append(bm.faces.new((a[0], b[k], b[j])))
            elif len(b) == 1: fs.append(bm.faces.new((a[j], a[k], b[0])))
            else: fs.append(bm.faces.new((a[j], a[k], b[k], b[j])))
    _mark(fs)

def lathe_loop(bm, prof, N):
    """Closed (r, z) loop that never touches the axis -> closed toroidal solid."""
    rings = [[bm.verts.new((r * math.cos(2 * math.pi * j / N), r * math.sin(2 * math.pi * j / N), z)) for j in range(N)] for r, z in prof]
    fs = []; m = len(rings)
    for i in range(m):
        a = rings[i]; b = rings[(i + 1) % m]
        for j in range(N):
            k = (j + 1) % N; fs.append(bm.faces.new((a[j], a[k], b[k], b[j])))
    _mark(fs)

def sweep(bm, path, r, N=12, closed=False, up=None):
    P = [Vector(p) for p in path]; n = len(P); rings = []; pu = None
    for i in range(n):
        if closed: t = P[(i + 1) % n] - P[i - 1]
        elif i == 0: t = P[1] - P[0]
        elif i == n - 1: t = P[-1] - P[-2]
        else: t = P[i + 1] - P[i - 1]
        t.normalize()
        if up is not None:
            U = Vector(up); u = U - t * U.dot(t)
        elif pu is None:
            a = Vector((1, 0, 0)) if abs(t.x) < 0.9 else Vector((0, 1, 0)); u = t.cross(a)
        else:
            u = pu - t * pu.dot(t)
        u.normalize(); w = t.cross(u); pu = u
        rings.append([bm.verts.new(P[i] + (u * math.cos(2 * math.pi * j / N) + w * math.sin(2 * math.pi * j / N)) * r) for j in range(N)])
    fs = []
    if not closed:
        fs += [bm.faces.new(list(reversed(rings[0]))), bm.faces.new(rings[-1])]
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for a, b in pairs:
        for j in range(N):
            k = (j + 1) % N; fs.append(bm.faces.new((a[j], a[k], b[k], b[j])))
    _mark(fs)

# ------------------------------------------------------------------ object helpers
def finalize(bm, name, mats, rot_y90=False):
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    for v in bm.verts:
        if rot_y90: v.co = Vector((v.co.z, v.co.y, -v.co.x))
        v.co *= MM
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    for m in mats: me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o, nm

def out(o, slug, elev=24, azim=-38):
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    big = max(o.dimensions); k = min(1.0, 0.3 / big) if big > 0 else 1.0
    o.scale = (k, k, k); bpy.context.view_layer.update()
    try:
        pth = os.path.join(ROOT, "thumbs", slug + ".jpg")
        G['frame_and_render'](o, pth, elev=elev, azim=azim)
        img = bpy.data.images.load(pth); px = img.pixels[:]; mx = max(px[0::97]); bpy.data.images.remove(img)
        if mx < 0.05:
            sc = bpy.context.scene; sc.cycles.use_denoising = False
            try: G['frame_and_render'](o, pth, elev=elev, azim=azim, samples=160)
            finally: sc.cycles.use_denoising = True
    finally:
        o.scale = (1, 1, 1); o.location = (0, 0, 0); o.rotation_euler = (0, 0, 0); bpy.context.view_layer.update()

def dims_mm(o):
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return [round((max(v[i] for v in bb) - min(v[i] for v in bb)) * 1000, 2) for i in range(3)]

# ------------------------------------------------------------------ materials
def m_paper(): return mat("OfficePaperWhite", (0.88, 0.88, 0.86), 0.0, 0.85)
def m_wrap(): return mat("ReamWrapperPaper", (0.80, 0.82, 0.84), 0.0, 0.7)
def m_card(): return mat("IndexCardStock", (0.90, 0.88, 0.82), 0.0, 0.9)
def m_pvc(): return mat("WhitePVC", (0.86, 0.86, 0.85), 0.0, 0.32)
def m_galv(): return mat("GalvanisedWire", (0.70, 0.71, 0.72), 1.0, 0.28)
def m_blackclip(): return mat("BlackSpringSteel", (0.025, 0.025, 0.028), 0.6, 0.38)
def m_nickel(): return mat("NickelPlatedWire", (0.78, 0.78, 0.77), 1.0, 0.18)
def m_redplastic(): return mat("RedPolystyrene", (0.62, 0.03, 0.03), 0.0, 0.25)
def m_steel(): return mat("BrightSteel", (0.72, 0.72, 0.72), 1.0, 0.22)

# ------------------------------------------------------------------ sources
S_PAPERSIZE = {"label": "Wikipedia — Paper size (ISO 216 A3/A4/A5 mm; ANSI Letter 8.5×11 in, Legal 8.5×14 in)", "url": "https://en.wikipedia.org/wiki/Paper_size"}
S_GRAMMAGE = {"label": "Wikipedia — Grammage (20 lb bond ≈ 75 g/m² is 97–114 µm thick; ream = 500 sheets)", "url": "https://en.wikipedia.org/wiki/Grammage"}
S_HPREAM = {"label": "HP Office Paper spec — 80 g/m², 500 sheets, A4 210 × 297 mm", "url": "https://www.hp.com/ie-en/products/ink-toner/product-details/product-specifications/71403"}
S_MODULOR = {"label": "Modulor — fold-back clips: widths 19/32/51 mm with span 7/13/28 mm", "url": "https://www.modulor.de/en/foldback-clips-black.html"}
S_MAUL19 = {"label": "MAUL 21419 binder clip datasheet (19 mm: 12 mm body, 7 mm span, Ø1.2 mm handle wire, 0.25 mm steel)", "url": "https://manuals.plus/m/c7cb8c7788a1c017eda81357bf412f1da9373eb5afaa1e87e7025c66d1cdf3dc"}
S_MAUL41 = {"label": "MAUL 21541 binder clip datasheet (41 mm: Ø1.8 mm handle wire, 0.35 mm steel, 70 mm handles down)", "url": "https://manuals.plus/m/4649b4f9dd11669f1d7384524ad7fe4cc6226a55c3e3a2d8c9cc5ee4cef398eb"}
S_WEDO51 = {"label": "WEDO foldback clip 51 mm, clamp width 28 mm", "url": "https://aio.lv/en/product--wedo-6421451--1674886.md"}
S_BCWIKI = {"label": "Wikipedia — Binder clip (spring-steel triangle, rolled loops, removable wire handles)", "url": "https://en.wikipedia.org/wiki/Binder_clip"}
S_PCSIZES = {"label": "WebstaurantStore / ACCO — paper clip sizes (#1 = 1-3/8 in, Jumbo = 1-3/4 in)", "url": "https://www.webstaurantstore.com/acco-72380-silver-smooth-finish-1-standard-paper-clip-pack/328ACC72380.html"}
S_PC033 = {"label": "Business Source size 1 regular paper clips — 0.033 in wire", "url": "https://hdsupplysolutions.com/p/self-stick-notes-00-125-40-15-10/business-source-paper-clips-size-1-regular-0033-wire-gauge-silver-package-of-1000-p366103"}
S_PC041 = {"label": "Business Source jumbo paper clips — 0.041 in wire", "url": "https://zoro.com/business-source-paper-clips-jumbo-041-wire-gauge-1000-pk-silver-bsn65639/i/G809203036"}
S_STAPLE = {"label": "Wikipedia — Staple (fastener): 26/6 = 12.7 mm crown, 26 AWG (0.405 mm), 6 mm legs; full strip 210", "url": "https://ipfs.ssi.eecc.de/ipns/en.wikipedia-on-ipfs.org/wiki/Staple_(fastener)"}
S_RAPID = {"label": "Rapid standard staples 26/6 — 6 mm leg, galvanised wire, up to 20 sheets 80 g/m²", "url": "https://www.rapid.com/en-ie/products/stapling--punching/staples-and-accessories/rapid-standard-staples-26-6/"}
S_PUSHPIN = {"label": "School Smart push pins — 1/2 in plastic grip head, 3/8 in ground steel point", "url": "https://zoro.com/school-smart-push-pins-plastic-headsteel-point-38-inches-clear-pack-of-100-pk-1802520t/i/G602569681"}
S_BIND1 = {"label": "Staples Standard 1\" 3-ring D-ring binder — 11.56 × 10.43 × 1.625 in", "url": "https://www.staples.com/staples-standard-1-3-ring-view-binder-gray-58652/product_24298723"}
S_BIND2 = {"label": "Cardinal XtraLife 2\" D-ring binder — 11.6 × 11.4 in covers", "url": "https://www.staples.com/cardinal-xtralife-heavy-duty-2-3-ring-view-binders-d-ring-white-26320/product_CRD26320"}
S_AVERY2 = {"label": "Avery 79192 2\" D-ring binder — 2.8 in spine", "url": "https://www.avery.com/products/binders/79192"}
S_BIND3 = {"label": "Cardinal 3\" D-ring binder 10330 — 11.7 × 11.4 in covers", "url": "https://www.staples.com/cardinal-easy-open-clearvue-locking-heavy-duty-3-3-ring-view-binders-d-ring-white-10330/product_463684"}
S_AVERY3 = {"label": "Avery 79193 3\" D-ring binder — 3.5 in spine", "url": "https://www.avery.com/products/binders/79193"}
S_PUNCH = {"label": "Wikipedia — Hole punch (US 3-hole: centres 4-1/4 in / 108 mm apart)", "url": "https://en.wikipedia.org/wiki/Hole_punch"}
S_RINGSIZE = {"label": "CompanyFolders — binder ring sizes (D-ring size = straight-edge length)", "url": "https://www.companyfolders.com/binder-sizes"}
S_ENV = {"label": "Wikipedia — Envelope (No. 10 = 4-1/8 × 9-1/2 in, 105 × 241 mm; wallet-style long-side flap)", "url": "https://en.wikipedia.org/wiki/Envelope"}
S_INDEX = {"label": "Wikipedia — Index card (3 × 5 in = 76.2 × 127.0 mm; 4 × 6 in = 101.6 × 152.4 mm)", "url": "https://en.wikipedia.org/wiki/Index_card"}
S_ID1 = {"label": "Wikipedia — ISO/IEC 7810 (ID-1 85.60 × 53.98 mm, 0.76 mm, corner r 2.88–3.48 mm)", "url": "https://en.wikipedia.org/wiki/ISO/IEC_7810"}
S_PENCIL = {"label": "Wikipedia — Pencil (19 cm long, hexagon ≈6 mm, ≈7 mm outer; HB; crimped ferrule + rubber plug)", "url": "https://en.wikipedia.org/wiki/Pencil"}

ENTRIES = []; INFO = {}; ERRORS = {}

def record(o, slug, nm, name, family, standard, key, keywords, summary, specs, sources, reference, orbit="20deg 55deg auto", elev=24, azim=-38):
    d = dims_mm(o)
    out(o, slug, elev=elev, azim=azim)
    tris = G['tri_count'](o)
    INFO[slug] = {"dims_mm": d, "tris": tris, "nonmanifold_edges": nm}
    ENTRIES.append({"slug": slug, "name": name, "family": family, "standard": standard, "category": "Office",
                    "key": key, "keywords": keywords, "summary": summary, "specs": specs, "tris": tris,
                    "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": orbit,
                    "sources": sources, "reference": reference})

# ------------------------------------------------------------------ paper
def build_sheet(w, h, t, name, m):
    bm = bmesh.new(); CUR[0] = 0
    box(bm, -w / 2, w / 2, -h / 2, h / 2, 0, t)
    return finalize(bm, name, [m])

def build_ream():
    W, L, H = 211.0, 298.0, 50.5        # A4 210 x 297 + wrapper, 500 x ~0.1 mm
    bm = bmesh.new(); CUR[0] = 0
    loft_rr(bm, [(0.6, 0.6, 0), (0, 0, 0.6), (0, 0, H - 0.6), (0.6, 0.6, H)], W, L, 1.5, 3)
    a = W / 2 - 0.3
    for sgn in (1, -1):
        y0 = sgn * (L / 2); tf = 0.15
        top = [(-a, H - 0.4), (a, H - 0.4), (a - 0.46 * H, 0.46 * H), (-a + 0.46 * H, 0.46 * H)]
        bot = [(-a, 0.4), (a, 0.4), (a - 0.6 * H, 0.6 * H), (-a + 0.6 * H, 0.6 * H)]
        prism(bm, top, 'y', y0 - sgn * 0.05, y0 + sgn * tf)
        prism(bm, bot, 'y', y0 + sgn * 0.10, y0 + sgn * (tf + 0.15))
    # longitudinal wrapper overlap seam on the underside
    prism(bm, [(-a + 30, -L / 2 + 1), (a - 60, -L / 2 + 1), (a - 60, L / 2 - 1), (-a + 30, L / 2 - 1)], 'z', 0.02, -0.15)
    return finalize(bm, "A4_Ream_500", [m_wrap()])

# ------------------------------------------------------------------ binder clip
def build_binder_clip(w, Sd, D, t, wd, Lh):
    bm = bmesh.new()
    lip = t / 2 + 0.06
    rl = wd / 2 + 0.15 + t / 2
    cr = (lip + rl, D); cl = (-lip - rl, D)
    pts = arc(cr[0], cr[1], rl, -75, 180, 22)                       # right loop end -> mouth
    pts += [(Sd / 2, 0.0), (-Sd / 2, 0.0)]                          # jaw down, spine
    pts += arc(cl[0], cl[1], rl, 0, 255, 22)                        # mouth -> left loop end
    pts = dedup(pts, closed=False)
    pts = fillet(pts, [max(0.6, 2 * t) if abs(p[1]) < 1e-9 else 0 for p in pts], seg=4)   # rounded spine bends
    CUR[0] = 0
    prism(bm, thick(dedup(pts, closed=False), t), 'x', -w / 2, w / 2)
    # wire handles, raised and splayed 12 deg outwards
    CUR[0] = 1
    a = math.radians(12); wt = 0.48 * w; e = w / 2 + 0.8 * wd
    poly = [(w / 2 - 3.0, 0), (e, 0), (wt / 2, Lh), (-wt / 2, Lh), (-e, 0), (-(w / 2 - 3.0), 0)]
    hp = fillet(poly, [0, 1.6 * wd, 0.45 * wt, 0.45 * wt, 1.6 * wd, 0], seg=8)
    for sgn, c in ((1, cr), (-1, cl)):
        dv = Vector((0, sgn * math.sin(a), math.cos(a)))
        P = [Vector((u, c[0], c[1])) + dv * v for u, v in hp]
        nrm = Vector((1, 0, 0)).cross(dv)
        sweep(bm, P, wd / 2, 10, up=nrm)
    return finalize(bm, f"BinderClip_{w:g}", [m_blackclip(), m_nickel()])

# ------------------------------------------------------------------ paper clip (Gem)
def build_gem(L, W, d, s):
    Lc, Wc = L - d, W - d
    Rb = Wc / 2; Rl = (Wc - s) / 2; Ri = (Wc - 2 * s) / 2
    xb = Lc - Rb; xi = xb - 0.10 * L
    pts = [(Rl, 0.0), (xb, 0.0)]
    pts += arc(xb, Wc / 2, Rb, -90, 90, 20)[1:]
    pts += [(Rl, Wc)]
    pts += arc(Rl, (Wc + s) / 2, Rl, 90, 270, 20)[1:]
    pts += [(xi, s)]
    pts += arc(xi, Wc / 2, Ri, -90, 90, 18)[1:]
    pts += [(0.30 * L, Wc - s)]
    pts = dedup(pts, closed=False)
    bm = bmesh.new(); CUR[0] = 0
    P = [(x + d / 2 - L / 2, y + d / 2 - W / 2, d / 2) for x, y in pts]
    sweep(bm, P, d / 2, 12, up=(0, 0, 1))
    return finalize(bm, f"GemClip_{L:g}", [m_galv()])

# ------------------------------------------------------------------ staples (26/6)
CROWN, LEG, TW, PITCH = 12.7, 6.0, 0.40, 0.50

def staple_profile():
    a = CROWN / 2; ro = 0.45; ri = 0.12; tw = TW
    p = [(-a, -LEG)]
    p += arc(-a + ro, -ro, ro, 180, 90, 4)
    p += arc(a - ro, -ro, ro, 90, 0, 4)
    p += [(a, -LEG), (a - tw, -LEG + tw)]                           # chisel point (45 deg cut)
    p += arc(a - tw - ri, -tw - ri, ri, 0, 90, 3)
    p += arc(-a + tw + ri, -tw - ri, ri, 90, 180, 3)
    p += [(-a + tw, -LEG + tw)]
    return dedup(p)

def poly_area(p):
    return 0.5 * sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))

def build_staple():
    bm = bmesh.new(); CUR[0] = 0
    prism(bm, staple_profile(), 'y', -PITCH / 2, PITCH / 2)
    return finalize(bm, "Staple_26_6", [m_galv()])

def build_staple_strip(n=210):
    prof = staple_profile()
    sgn = 1 if poly_area(prof) > 0 else -1                           # inward offset sign for a CCW polygon is +
    g = 0.035
    inset = offset_pl(prof, sgn * g, closed=True)
    rings = []; Ltot = n * PITCH
    def ring(pp, y): return [(x, y - Ltot / 2, z) for x, z in pp]
    rings.append(ring(prof, 0.0))
    for k in range(n):
        y0 = k * PITCH
        if k > 0: rings.append(ring(inset, y0))
        rings.append(ring(prof, y0 + 0.07)); rings.append(ring(prof, y0 + PITCH - 0.07))
    rings.append(ring(prof, Ltot))
    bm = bmesh.new(); CUR[0] = 0
    loft(bm, rings)
    return finalize(bm, "StapleStrip_26_6", [m_galv()])

# ------------------------------------------------------------------ push pin
def build_push_pin():
    bm = bmesh.new()
    CUR[0] = 1
    lathe(bm, [(0, 0), (0.08, 0.05), (0.5, 1.6), (0.5, 13.5), (0, 13.5)], 16)
    CUR[0] = 0
    lathe(bm, [(0, 9.5), (5.9, 9.5), (6.3, 9.75), (6.35, 10.3), (6.1, 10.8), (5.6, 11.0), (2.5, 11.4), (2.4, 12.6), (2.7, 13.3),
               (3.4, 18.3), (4.4, 19.4), (4.9, 20.2), (4.95, 21.0), (4.6, 21.9), (3.6, 22.5), (1.8, 22.75), (0, 22.8)], 48)
    return finalize(bm, "PushPin", [m_redplastic(), m_steel()])

# ------------------------------------------------------------------ 3-ring binder (open flat)
def build_binder(ring_in, H, Wcov, spine, rgb, label):
    h = ring_in * IN; T = 3.0; g = 6.0
    Wp = Wcov - g
    bm = bmesh.new()
    CUR[0] = 0
    prof = [(0.8, 0.8, 0), (0, 0, 0.8), (0, 0, T - 0.8), (0.8, 0.8, T)]
    xb = spine / 2 + g + Wp / 2
    loft_rr(bm, prof, Wp, H, 3.0, 3, cx=xb)              # back cover (rings)
    loft_rr(bm, prof, Wp, H, 3.0, 3, cx=-xb)             # front cover
    loft_rr(bm, prof, spine, H, 1.0, 2)                  # spine panel
    for s in (1, -1):                                    # welded vinyl hinges
        xc = s * (spine / 2 + g / 2)
        box(bm, xc - g / 2 - 4, xc + g / 2 + 4, -H / 2 + 1.5, H / 2 - 1.5, 0.0, 1.0)
    # ring metal
    CUR[0] = 1
    xm = spine / 2 + g + 24.0; pl = 270.0; hl = 236.0
    loft_rr(bm, [(0.3, 0.3, T), (0, 0, T + 0.3), (0, 0, T + 0.7), (0.3, 0.3, T + 1.0)], 26, pl, 4, 3, cx=xm)
    hb = T + 1.0
    loft_rr(bm, [(0, 0, hb - 0.2), (0, 0, hb + 1.5), (1.2, 1.2, hb + 4.5), (3.2, 3.2, hb + 6.6), (5.5, 5.5, hb + 7.6), (6.8, 6.8, hb + 7.9)],
            17, hl, 8.4, 6, cx=xm)
    for yr in (-(pl / 2 - 7), pl / 2 - 7):
        lathe(bm, [(0, hb - 0.2), (3.2, hb - 0.2), (3.0, hb + 0.6), (2.2, hb + 1.2), (0, hb + 1.4)], 20, cx=xm, cy=yr)
    rw = {1: 1.8, 2: 2.1, 3: 2.5}[ring_in]
    Dw = 0.65 * h + 8.0
    xs = xm + 4.0; z0 = hb + 4.0; zt = hb + 7.9 + rw + h
    z1 = z0 + 0.35 * (zt - z0)
    for yr in (-4.25 * IN, 0.0, 4.25 * IN):
        poly = [(xs, z0), (xs, zt), (xs - Dw, zt), (xs - Dw, z1), (xs - 10.0, z0)]
        rad = [2.0, 6.0, 0.5 * min(Dw, zt - z0), 0.45 * Dw, 3.0]
        poly = fillet(poly, rad, seg=12, closed=True)
        P = [(x, yr, z) for x, z in poly]
        sweep(bm, P, rw, 16, closed=True, up=(0, 1, 0))
    return finalize(bm, f"Binder_{label}", [mat(f"BinderVinyl_{label}", rgb, 0.0, 0.45), mat("BinderRingNickel", (0.80, 0.80, 0.79), 1.0, 0.15)])

# ------------------------------------------------------------------ #10 envelope
def build_envelope():
    a = 9.5 * IN / 2; b = 4.125 * IN / 2
    bm = bmesh.new(); CUR[0] = 0
    box(bm, -a, a, -b, b, 0, 0.22)                                   # front + back plies
    prism(bm, [(-a + 0.4, -b + 0.4), (a - 0.4, -b + 0.4), (a - 0.4, -b + 14), (14, b - 3), (-14, b - 3), (-a + 0.4, -b + 14)],
          'z', 0.20, 0.31)                                           # bottom/back panel ply, diagonal seams
    right = [(a - 0.2, b + 1.0), (a - 6, b + 8), (a - 30, b + 20), (a - 70, b + 30), (32, b + 36.6), (0, b + 38.1)]
    left = [(-x, y) for x, y in reversed(right[:-1])]
    flap = [(-a + 0.2, b - 2.0), (a - 0.2, b - 2.0)] + right + left
    prism(bm, flap, 'z', 0.11, 0.21)                                  # open commercial flap
    CUR[0] = 1
    prism(bm, [(-(a - 45), b + 21.5), ((a - 45), b + 21.5), (a - 62, b + 26.5), (30, b + 32.5), (0, b + 33.8), (-30, b + 32.5), (-(a - 62), b + 26.5)],
          'z', 0.20, 0.225)                                          # remoistenable gum band
    return finalize(bm, "Envelope_No10", [m_paper(), mat("EnvelopeGum", (0.80, 0.74, 0.58), 0.0, 0.35)])

# ------------------------------------------------------------------ ID-1 card
def build_id1():
    bm = bmesh.new(); CUR[0] = 0
    e = 0.12; t = 0.76
    loft_rr(bm, [(e, e, 0), (0, 0, e), (0, 0, t - e), (e, e, t)], 85.60, 53.98, 3.18, 8)
    return finalize(bm, "ID1_Card", [m_pvc()])

# ------------------------------------------------------------------ HB pencil
def build_pencil():
    AC = 7.0; AF = AC * math.cos(math.radians(30)); rc = 0.45
    cdist = (AF / 2 - rc) / math.cos(math.radians(30))
    corners = []
    for kc in range(6):
        ca = math.radians(30 + 60 * kc)
        cx, cy = cdist * math.cos(ca), cdist * math.sin(ca)
        corners.append([(cx + rc * math.cos(ca - math.radians(30) + math.radians(60) * s / 3),
                         cy + rc * math.sin(ca - math.radians(30) + math.radians(60) * s / 3)) for s in range(4)])
    hexpts = []
    for kc in range(6):
        hexpts += corners[kc]
        p0 = corners[kc][-1]; p1 = corners[(kc + 1) % 6][0]
        for s in range(1, 8):                                        # sample the flats so the sharpener scallops resolve
            f = s / 8; hexpts.append((p0[0] + (p1[0] - p0[0]) * f, p0[1] + (p1[1] - p0[1]) * f))
    polar = [(math.hypot(x, y), math.atan2(y, x)) for x, y in hexpts]
    r_tip = 0.25; tana = math.tan(math.radians(11.0)); r_lead = 1.0
    cone = lambda z: r_tip + z * tana
    zs = [0.0]; z = 0.0
    while z < 18.0:
        z += 0.12 if 13.0 < z < 17.2 else 0.5
        zs.append(min(z, 18.0))
    zs += [40.0, 80.0, 120.0, 160.0, 176.0]
    rings = []; tags = []
    for z in zs:
        c = cone(z); ring = []; tg = []
        for r, th in polar:
            rr = min(r, c); ring.append((rr * math.cos(th), rr * math.sin(th), z)); tg.append(c < r - 1e-6)
        rings.append(ring); tags.append(tg)
    bm = bmesh.new(); CUR[0] = 0
    R, fs = loft(bm, rings)
    n = len(polar)
    # assign materials: lacquer 0, wood 1, graphite 2
    fs[0].material_index = 2; fs[1].material_index = 0
    fi = 2
    for i in range(len(rings) - 1):
        for j in range(n):
            k = (j + 1) % n; f = fs[fi]; fi += 1
            if tags[i][j] and tags[i][k] and tags[i + 1][j] and tags[i + 1][k]:
                f.material_index = 2 if cone(zs[i + 1]) <= r_lead + 1e-6 else 1
            else:
                f.material_index = 0
    CUR[0] = 3      # crimped ferrule
    fz0, fz1 = 174.0, 185.0
    lathe_loop(bm, [(3.30, fz0), (3.62, fz0), (3.72, fz0 + 0.4), (3.72, 176.0), (3.56, 176.4), (3.72, 176.8), (3.72, 178.2), (3.56, 178.6),
                    (3.72, 179.0), (3.72, 180.6), (3.56, 181.0), (3.72, 181.4), (3.72, 182.8), (3.56, 183.2), (3.72, 183.6),
                    (3.72, fz1 - 0.4), (3.62, fz1), (3.30, fz1)], 48)
    CUR[0] = 4      # eraser plug
    lathe(bm, [(0, 177.0), (3.28, 177.0), (3.28, 188.6), (3.15, 189.4), (2.7, 189.9), (1.6, 190.0), (0, 190.0)], 48)
    mats = [mat("PencilLacquerYellow", (0.86, 0.58, 0.04), 0.0, 0.32), mat("PencilCedarWood", (0.78, 0.58, 0.40), 0.0, 0.75),
            mat("PencilGraphiteHB", (0.07, 0.07, 0.075), 0.4, 0.45), mat("PencilFerruleAluminium", (0.80, 0.74, 0.52), 1.0, 0.28),
            mat("PencilEraserRubber", (0.86, 0.45, 0.47), 0.0, 0.85)]
    for v in bm.verts: v.co.z -= 95.0                                # centre along its length
    return finalize(bm, "Pencil_HB", mats, rot_y90=True)

# ------------------------------------------------------------------ run
def job(fn):
    try:
        G['clear_scene_objects'](); fn()
    except Exception:
        ERRORS[fn.__name__] = traceback.format_exc(); print(ERRORS[fn.__name__])

def j_ream():
    o, nm = build_ream()
    record(o, "office-a4-ream-500", nm, "A4 copy paper ream, 500 sheets (wrapped)", "Paper", "ISO 216 A4 · 80 g/m²",
           "211 × 298 × 50.5 mm · 500 × 0.1 mm sheets", "a4 ream copy paper 500 sheets 80gsm printer paper wrapped pack",
           "A sealed 500-sheet ream of A4 80 g/m² copy paper in its paper wrapper, with gift-wrap style folded ends and the underside overlap seam. Height is 500 sheets at ≈0.1 mm each plus wrapper. Unbranded.",
           [["Sheet size", "210 × 297 mm (A4)"], ["Sheets", "500"], ["Grammage", "80 g/m²"], ["Sheet thickness", "≈0.10 mm"],
            ["Ream size", "211 × 298 × 50.5 mm"], ["Mass (approx.)", "≈2.5 kg"]],
           [S_PAPERSIZE, S_HPREAM, S_GRAMMAGE], "ISO 216 A4; 500 sheets/ream; caliper from 75–80 g/m² bond (97–114 µm).", elev=30, azim=-35)

SHEETS = [("a3", "A3", 297, 420, "ISO 216"), ("a4", "A4", 210, 297, "ISO 216"), ("a5", "A5", 148, 210, "ISO 216"),
          ("us-letter", "US Letter", 8.5 * IN, 11 * IN, "ANSI/ASME Y14.1 (ANSI A)"), ("us-legal", "US Legal", 8.5 * IN, 14 * IN, "North American (ANSI)")]

def j_sheets():
    for key, label, w, h, std in SHEETS:
        G['clear_scene_objects']()
        o, nm = build_sheet(w, h, 0.10, f"Sheet_{label}", m_paper())
        imp = f" ({w / IN:g} × {h / IN:g} in)" if "US" in label else ""
        record(o, f"office-sheet-{key}", nm, f"{label} sheet of paper, 80 g/m²", "Paper", f"{std} · 80 g/m²",
               f"{w:.1f} × {h:.1f} × 0.1 mm", f"{label.lower()} paper sheet printer copy paper {key} 80gsm blank",
               f"One blank sheet of {label} office paper{imp}, 80 g/m², modelled at its true 0.1 mm thickness with square cut edges.",
               [["Size", f"{w:.1f} × {h:.1f} mm{imp}"], ["Thickness", "0.10 mm"], ["Grammage", "80 g/m²"],
                ["Mass (approx.)", f"{w * h * 1e-6 * 80:.1f} g"]],
               [S_PAPERSIZE, S_GRAMMAGE], f"{std} sheet size; caliper ≈0.1 mm for 75–80 g/m² paper.", elev=50, azim=-30)

def j_binder_clips():
    for w, Sd, D, t, wd, Lh in ((19, 7, 12, 0.25, 1.2, 25), (32, 13, 20, 0.30, 1.5, 37), (51, 28, 32, 0.40, 2.0, 52)):
        G['clear_scene_objects']()
        o, nm = build_binder_clip(w, Sd, D, t, wd, Lh)
        size = {19: "small", 32: "medium", 51: "large"}[w]
        record(o, f"office-binder-clip-{w}mm", nm, f"{w} mm binder clip ({size})", "Binder clips", "Fold-back clip, metric width series",
               f"{w} mm wide · {Sd} mm span · handles Ø{wd:g} mm", f"binder clip foldback clip bulldog {w}mm {size} paper clamp",
               f"Fold-back (binder) clip, {w} mm wide: a black spring-steel triangle with rolled loops at the jaws holding two "
               f"nickel-plated wire handles, shown raised. Opening span {Sd} mm.",
               [["Width", f"{w} mm"], ["Span / capacity", f"{Sd} mm"], ["Body depth (spine to jaws)", f"{D} mm"],
                ["Steel thickness", f"{t:g} mm"], ["Handle wire", f"Ø{wd:g} mm"], ["Handle length", f"{Lh} mm"]],
               [S_MODULOR, S_MAUL19, S_MAUL41] if w != 51 else [S_MODULOR, S_WEDO51, S_MAUL41],
               "Widths and spans per Modulor/WEDO metric series; body, sheet and wire gauge scaled from MAUL 19 mm and 41 mm datasheets.",
               elev=28, azim=-35)

def j_paper_clips():
    for slug, name, L, W, d, s, lab, srcs in (("office-paper-clip-no1-33mm", "No. 1 paper clip (33 mm)", 33.0, 8.6, 0.84, 1.9, "0.033 in", [S_PCSIZES, S_PC033]),
                                              ("office-paper-clip-jumbo-50mm", "Jumbo paper clip (50 mm)", 50.0, 12.5, 1.04, 2.3, "0.041 in", [S_PCSIZES, S_PC041])):
        G['clear_scene_objects']()
        o, nm = build_gem(L, W, d, s)
        record(o, slug, nm, name, "Paper clips", "Gem-type wire paper clip",
               f"{L:g} × {W:g} mm · Ø{d:g} mm wire ({lab})", "paper clip gem clip wire jumbo no 1 standard office",
               f"Gem-type paper clip bent from Ø{d:g} mm galvanised steel wire ({lab}): outer loop with the large end, the "
               "narrower return bend at the small end and the short inner tongue, giving the classic two-and-a-half loops.",
               [["Length", f"{L:g} mm"], ["Width", f"{W:g} mm"], ["Wire", f"Ø{d:g} mm ({lab})"], ["Finish", "Galvanised steel"]],
               srcs, "Length per metric 33/50 mm series (US No.1 = 1-3/8 in, Jumbo = 1-3/4 in); wire gauge from distributor listings.",
               elev=60, azim=-20)

def j_staples():
    o, nm = build_staple()
    record(o, "office-staple-26-6", nm, "26/6 staple (single)", "Staples", "26/6 (No. 56) office staple",
           "12.7 mm crown · 6 mm legs · 26 ga wire", "staple 26/6 no 56 standard staple office stapler single",
           "One standard 26/6 office staple: 12.7 mm crown, 6 mm legs with chisel points, galvanised 26-gauge wire (modelled as a 0.50 × 0.40 mm flat section).",
           [["Crown (outside)", "12.7 mm"], ["Leg length", "6 mm"], ["Wire", "26 AWG (Ø0.405 mm equiv.), 0.50 × 0.40 mm flat"],
            ["Capacity", "up to 20 sheets 80 g/m²"]], [S_STAPLE, S_RAPID], "Wikipedia staple-size table (26/6 = No. 56).", elev=22, azim=-30)
    G['clear_scene_objects']()
    o, nm = build_staple_strip()
    record(o, "office-staple-strip-26-6", nm, "26/6 staple strip (210 staples)", "Staples", "26/6 (No. 56) office staple",
           "210 staples · 105 mm long · 12.7 mm crown", "staple strip 26/6 full strip 210 staples refill",
           "A full strip of 210 glued 26/6 staples as loaded into a desk stapler, with the fine grooves between individual staples.",
           [["Staples", "210"], ["Strip length", "105 mm"], ["Crown (outside)", "12.7 mm"], ["Leg length", "6 mm"],
            ["Pitch", "0.50 mm per staple"]], [S_STAPLE, S_RAPID], "Wikipedia staple-size table; full strip = 210 staples.", elev=26, azim=-30)

def j_push_pin():
    o, nm = build_push_pin()
    record(o, "office-push-pin", nm, "Push pin (map pin style)", "Pins", "Push pin, 1/2 in head",
           "Ø12.7 mm head · 9.5 mm steel point", "push pin thumb tack map pin cork board pin",
           "Classic push pin: moulded plastic grip with a 1/2 in (12.7 mm) flange and a 3/8 in (9.5 mm) ground steel point, Ø1 mm with a conical tip.",
           [["Head diameter", "12.7 mm (1/2 in)"], ["Point length", "9.5 mm (3/8 in)"], ["Point diameter", "1.0 mm"],
            ["Overall height", "22.8 mm"]], [S_PUSHPIN], "Head and point length from distributor listing.", elev=20, azim=-30)

def j_binders():
    for ring_in, H, Wc, sp, rgb, lab, srcs in ((1, 11.56 * IN, 10.43 * IN, 1.625 * IN, (0.80, 0.80, 0.80), "1in", [S_BIND1, S_PUNCH, S_RINGSIZE]),
                                              (2, 11.6 * IN, 11.4 * IN, 2.8 * IN, (0.04, 0.04, 0.045), "2in", [S_BIND2, S_AVERY2, S_PUNCH]),
                                              (3, 11.7 * IN, 11.4 * IN, 3.5 * IN, (0.05, 0.10, 0.28), "3in", [S_BIND3, S_AVERY3, S_PUNCH])):
        G['clear_scene_objects']()
        o, nm = build_binder(ring_in, H, Wc, sp, rgb, lab)
        record(o, f"office-binder-letter-{lab}", nm, f'{ring_in}" letter-size 3-ring binder (D-ring)', "Ring binders", "US Letter 3-ring binder",
               f"{H / IN:g} × {Wc / IN:g} in covers · {sp / IN:g} in spine · {ring_in} in D-rings",
               f"3 ring binder {ring_in} inch d-ring letter binder school office",
               f'Empty {ring_in}" letter-size vinyl ring binder laid open flat: board covers with welded hinges, and three '
               f'{ring_in}" D-rings on 4-1/4 in (108 mm) centres riveted to the back cover.',
               [["Ring size", f'{ring_in} in D-ring'], ["Cover", f"{H / IN:g} × {Wc / IN:g} in ({H:.0f} × {Wc:.0f} mm)"],
                ["Spine width", f"{sp / IN:g} in ({sp:.0f} mm)"], ["Ring centres", "4-1/4 in (108 mm)"], ["Board", "3 mm vinyl-covered"],
                ["Open size", f"{(2 * Wc + sp) / IN:.1f} × {H / IN:g} in"]],
               srcs, "Cover and spine sizes from retailer/manufacturer spec sheets; 3-hole spacing per US standard punch.",
               elev=40, azim=-25)

def j_envelope():
    o, nm = build_envelope()
    record(o, "office-envelope-no10", nm, "No. 10 business envelope (flap open)", "Envelopes", "US No. 10 commercial envelope",
           "4-1/8 × 9-1/2 in (104.8 × 241.3 mm)", "number 10 envelope business envelope #10 letter mailing commercial flap",
           "US No. 10 business envelope, back side up, with its commercial (wallet) flap opened flat showing the gum band and the diagonal-seam back panel. Fits a Letter sheet folded in thirds.",
           [["Size (closed)", "104.8 × 241.3 mm (4-1/8 × 9-1/2 in)"], ["Flap", "Commercial / wallet, ≈38 mm deep"], ["Ply thickness", "≈0.1 mm"]],
           [S_ENV, S_PAPERSIZE], "No. 10 size per Wikipedia Envelope table; flap depth typical of commercial flaps (not standardised).", elev=50, azim=-25)

def j_cards():
    for key, w, h in (("3x5", 3 * IN, 5 * IN), ("4x6", 4 * IN, 6 * IN)):
        G['clear_scene_objects']()
        o, nm = build_sheet(w, h, 0.19, f"IndexCard_{key}", m_card())
        record(o, f"office-index-card-{key}", nm, f"{key.replace('x', ' × ')} in index card", "Paper", "North American index card",
               f"{w:.1f} × {h:.1f} × 0.19 mm", f"index card {key} note card flash card blank",
               f"Blank {key.replace('x', ' × ')} inch index card in light card stock (≈0.19 mm).",
               [["Size", f"{w:.1f} × {h:.1f} mm ({key.replace('x', ' × ')} in)"], ["Thickness", "≈0.19 mm"]],
               [S_INDEX], "Index card sizes per Wikipedia.", elev=50, azim=-30)
    G['clear_scene_objects']()
    o, nm = build_id1()
    record(o, "office-id1-card-blank", nm, "ID-1 card blank (credit-card size)", "Cards", "ISO/IEC 7810 ID-1",
           "85.60 × 53.98 × 0.76 mm · r 3.18 mm", "id-1 card blank credit card size iso 7810 pvc card badge",
           "Blank ISO/IEC 7810 ID-1 card (the size of bank, ID and access cards) in white PVC with r 3.18 mm corners and lightly eased edges.",
           [["Size", "85.60 × 53.98 mm"], ["Thickness", "0.76 mm (±0.08)"], ["Corner radius", "3.18 mm (2.88–3.48)"]],
           [S_ID1], "ISO/IEC 7810 ID-1 nominal dimensions.", elev=45, azim=-30)

def j_pencil():
    o, nm = build_pencil()
    record(o, "office-pencil-hb", nm, "Hexagonal HB pencil with eraser", "Writing", "HB (#2) wood-cased pencil",
           "190 mm · 7 mm across corners · Ø2 mm core", "pencil hb number 2 graphite wood pencil eraser ferrule hexagonal",
           "Sharpened hexagonal HB (#2) pencil: lacquered wood barrel with the scalloped cone left by a sharpener, Ø2 mm graphite core, crimped metal ferrule and rubber eraser plug.",
           [["Length", "190 mm"], ["Hexagon", "6.1 mm across flats / 7.0 mm across corners"], ["Core", "Ø2.0 mm HB graphite"],
            ["Sharpened cone", "22° included"], ["Ferrule", "11 mm long, Ø7.4 mm"], ["Eraser exposed", "5 mm"]],
           [S_PENCIL], "Length and hexagon per Wikipedia Pencil; core, ferrule and eraser proportions typical of standard #2 pencils.",
           orbit="0deg 70deg auto", elev=22, azim=-20)

try:
    for fn in (j_ream, j_sheets, j_binder_clips, j_paper_clips, j_staples, j_push_pin, j_binders, j_envelope, j_cards, j_pencil):
        job(fn)
    G['save_catalog'](NAME, ENTRIES)
    G['mark_done'](NAME, {"ok": not ERRORS, "count": len(ENTRIES), "info": INFO, "errors": ERRORS})
except Exception:
    G['mark_done'](NAME, {"ok": False, "count": len(ENTRIES), "info": INFO, "errors": ERRORS, "fatal": traceback.format_exc()})
