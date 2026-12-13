"""Built to Last - borosilicate laboratory glassware (family prefix "labglass-").
Run: blender -b generators/studio.blend --python generators/labglass.py
All vessels are built as true thin-walled solids of revolution (closed, manifold): outer skin, fire-polished or
beaded rim, inner skin. Dimensions in millimetres from the cited standards / spec sheets, scaled to metres.
Graduations are physically placed: each mark height is solved from the modelled inner volume, then baked into a
small decal (transmission + colour) mapped onto the outer wall only.
"""
import bpy, os, sys, math, json, bmesh, traceback
from array import array
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "labglass"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
TAU = 2 * math.pi
IOR_BORO = 1.473          # borosilicate 3.3 refractive index (nd)
TH_DECAL = math.radians(-52)   # decal faces the default thumbnail camera (azim -38 deg)
TH_SPOUT = TH_DECAL + math.pi / 2

# ---------------------------------------------------------------- materials
def _p(m):
    return m.node_tree.nodes["Principled BSDF"]

def set_in(b, names, val):
    for k in names:
        if k in b.inputs:
            b.inputs[k].default_value = val; return

def glass_mat(name, rough=0.02, trans=1.0, base=(1.0, 1.0, 1.0)):
    m = G['material'](name, base, 0.0, rough)
    b = _p(m)
    set_in(b, ("Transmission Weight", "Transmission"), trans)
    set_in(b, ("IOR",), IOR_BORO)
    return m

MATS = {}
def M():
    if not MATS:
        MATS["glass"] = glass_mat("LG_BorosilicateGlass")
        MATS["ground"] = glass_mat("LG_GroundGlass", rough=0.6, trans=0.85, base=(0.96, 0.96, 0.96))
        MATS["enamel"] = G['material']("LG_WhiteEnamelMark", (0.93, 0.93, 0.91), 0.0, 0.45)
    return MATS
ORDER = ["glass", "ground", "enamel"]
MI = {k: i for i, k in enumerate(ORDER)}

# ---------------------------------------------------------------- 2D profile helpers (r, z) in mm
def unit(x, y):
    L = math.hypot(x, y)
    return (x / L, y / L) if L > 1e-12 else (0.0, 0.0)

def arc_pts(c, p0, p1, step_deg=7.5, include_end=True, longway=False):
    a0 = math.atan2(p0[1] - c[1], p0[0] - c[0]); a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    R = math.hypot(p0[0] - c[0], p0[1] - c[1])
    d = a1 - a0
    while d > math.pi: d -= TAU
    while d < -math.pi: d += TAU
    n = max(2, int(math.ceil(abs(math.degrees(d)) / step_deg)))
    out = []
    for i in range(1, n + (1 if include_end else 0)):
        a = a0 + d * i / n
        out.append((c[0] + R * math.cos(a), c[1] + R * math.sin(a)))
    return out

def fillet_poly(P, radii, step_deg=7.5):
    """P: list of (r,z) straight-segment polyline; radii[i] = fillet radius at interior vertex i (0 = sharp)."""
    out = [P[0]]
    for i in range(1, len(P) - 1):
        rho = radii[i] if i < len(radii) else 0
        if rho <= 0: out.append(P[i]); continue
        d1 = unit(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]); d2 = unit(P[i + 1][0] - P[i][0], P[i + 1][1] - P[i][1])
        cosphi = max(-1, min(1, d1[0] * d2[0] + d1[1] * d2[1])); phi = math.acos(cosphi)
        if phi < 1e-4: out.append(P[i]); continue
        tl = rho * math.tan(phi / 2)
        s = (P[i][0] - d1[0] * tl, P[i][1] - d1[1] * tl); e = (P[i][0] + d2[0] * tl, P[i][1] + d2[1] * tl)
        cross = d1[0] * d2[1] - d1[1] * d2[0]
        nrm = (-d1[1], d1[0]) if cross > 0 else (d1[1], -d1[0])
        c = (s[0] + nrm[0] * rho, s[1] + nrm[1] * rho)
        out.append(s); out += arc_pts(c, s, e, step_deg)
    out.append(P[-1])
    return out

def densify(P, maxlen):
    out = [P[0]]
    for a, b in zip(P, P[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 1e-7: continue
        n = max(1, int(math.ceil(L / maxlen)))
        for k in range(1, n + 1):
            out.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
    return out

def offset_inner(P, t_wall, t_bot=None):
    """Offset an outer profile inward. Outward normal of a bottom->top profile is (tz, -tr)."""
    t_bot = t_wall if t_bot is None else t_bot
    out = []; n = len(P)
    for i, (r, z) in enumerate(P):
        if i == 0: tr, tz = unit(P[1][0] - r, P[1][1] - z)
        elif i == n - 1: tr, tz = unit(r - P[i - 1][0], z - P[i - 1][1])
        else:
            a = unit(r - P[i - 1][0], z - P[i - 1][1]); b = unit(P[i + 1][0] - r, P[i + 1][1] - z)
            tr, tz = unit(a[0] + b[0], a[1] + b[1])
        nr, nz = tz, -tr
        w = max(0.0, -nz) ** 2
        t = t_wall + (t_bot - t_wall) * w
        out.append((r - nr * t, z - nz * t))
    if P[0][0] <= 1e-9: out[0] = (0.0, out[0][1])
    return out

def rim_pts(O, I, tau, e=0.0, n=10, bh_k=0.5):
    """Fire-polished (e=0) or beaded (e>0) rim from outer end O round to inner end I. tau = unit wall tangent at the end."""
    C = ((O[0] + I[0]) / 2, (O[1] + I[1]) / 2); h = math.hypot(O[0] - I[0], O[1] - I[1]); nn = unit(O[0] - I[0], O[1] - I[1])
    bh = h / 2 + bh_k * e
    out = []
    for k in range(1, n):
        f = math.pi * k / n
        a = h / 2 + e * math.sin(f)
        out.append((C[0] + nn[0] * a * math.cos(f) + tau[0] * bh * math.sin(f),
                    C[1] + nn[1] * a * math.cos(f) + tau[1] * bh * math.sin(f)))
    return out

def end_tangent(P):
    return unit(P[-1][0] - P[-2][0], P[-1][1] - P[-2][1])

def tag(P, mk="glass"):
    return [(p[0], p[1], mk) for p in P]

def vessel_profile(outer, inner, e=0.0, inner_tags=None, rim_mk="glass"):
    """outer/inner: bottom->top lists of (r,z). Returns tagged closed profile from outer pole to inner pole."""
    rim = rim_pts(outer[-1], inner[-1], end_tangent(outer), e)
    prof = tag(outer) + tag(rim, rim_mk)
    inn = list(reversed(inner))
    if inner_tags:
        prof += [(p[0], p[1], inner_tags(p)) for p in inn]
    else:
        prof += tag(inn)
    return prof

def inner_volume(inner, ztop=None):
    """Volume (mm^3) of the cavity below z=ztop, by frusta on the rising part of the inner profile."""
    V = 0.0
    for (r1, z1), (r2, z2) in zip(inner, inner[1:]):
        if z2 <= z1: continue
        if ztop is not None:
            if z1 >= ztop: break
            if z2 > ztop:
                r2 = r1 + (r2 - r1) * (ztop - z1) / (z2 - z1); z2 = ztop
        V += math.pi / 3 * (r1 * r1 + r1 * r2 + r2 * r2) * (z2 - z1)
    return V

def z_for_volume(inner, Vmm3):
    zlo = min(p[1] for p in inner); zhi = max(p[1] for p in inner)
    if inner_volume(inner, zhi) < Vmm3: return None
    for _ in range(60):
        zm = (zlo + zhi) / 2
        if inner_volume(inner, zm) < Vmm3: zlo = zm
        else: zhi = zm
    return (zlo + zhi) / 2

def r_at(P, z):
    """outer radius at height z (first rising segment containing z)."""
    for (r1, z1), (r2, z2) in zip(P, P[1:]):
        if z2 > z1 and z1 <= z <= z2:
            return r1 + (r2 - r1) * (z - z1) / (z2 - z1)
    return P[-1][0]

# ---------------------------------------------------------------- mesh building
def revolve(bm, prof, N, closed=False, rfun=None):
    rings = []
    for (s, z, mk) in prof:
        if s <= 1e-9:
            rings.append([bm.verts.new((0.0, 0.0, z))]); continue
        ring = []
        for j in range(N):
            th = TAU * j / N
            r = rfun(s, th) if rfun else s
            ring.append(bm.verts.new((r * math.cos(th), r * math.sin(th), z)))
        rings.append(ring)
    pairs = list(range(len(prof) - 1)) + ([len(prof) - 1] if closed else [])
    for i in pairs:
        a = rings[i]; b = rings[(i + 1) % len(prof)]; mi = MI[prof[i][2]]
        if len(a) == 1 and len(b) == 1: continue
        for j in range(N):
            if len(a) == 1: f = bm.faces.new((a[0], b[(j + 1) % N], b[j]))
            elif len(b) == 1: f = bm.faces.new((a[j], a[(j + 1) % N], b[0]))
            else: f = bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))
            f.material_index = mi
    return rings

def spout(bm, H, D, A, sigma, Ls, drop=0.25):
    """Pull the rim out into a pouring lip around TH_SPOUT (vertex displacement keeps the solid closed)."""
    z0 = H - Ls
    for v in bm.verts:
        x, y, z = v.co
        r = math.hypot(x, y)
        if z <= z0 or r < 1e-6: continue
        th = math.atan2(y, x); d = (th - TH_SPOUT + math.pi) % TAU - math.pi
        w = math.exp(-(d / sigma) ** 2)
        u = min(1.0, (z - z0) / Ls); s = u * u * (3 - 2 * u)
        dr = A * w * s * s
        v.co.x += dr * x / r; v.co.y += dr * y / r; v.co.z -= drop * A * w * s ** 3

def round_hex_r(Wc, rc, th):
    """Distance from centre to a rounded regular hexagon (circumradius Wc/2 measured to the sharp corner, corner radius rc)."""
    R = Wc / 2; a = R * math.cos(math.pi / 6)
    phi = ((th + math.pi / 6) % (math.pi / 3)) - math.pi / 6; phi = abs(phi)
    ai = a - rc; c = ai / math.cos(math.pi / 6)
    y = a * math.tan(phi)
    if y <= ai * math.tan(math.pi / 6): return a / math.cos(phi)
    Cx, Cy = c * math.cos(math.pi / 6), c * math.sin(math.pi / 6)
    ux, uy = math.cos(phi), math.sin(phi)
    b = ux * Cx + uy * Cy
    return b + math.sqrt(max(0.0, b * b - (Cx * Cx + Cy * Cy) + rc * rc))

# ---------------------------------------------------------------- decal (graduations) baking
FONT = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "m": ["00000", "00000", "11010", "10101", "10101", "10101", "10101"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    " ": ["00000"] * 7,
}

class Decal:
    def __init__(self, W, H, half, z0, z1, rfun):
        self.W, self.H, self.half, self.z0, self.z1, self.rfun = W, H, half, z0, z1, rfun
        self.M = array('f', bytes(4 * W * H))
    def px(self, x, z):
        r = self.rfun(z)
        return (0.5 + x / (r * 2 * self.half)) * self.W, (z - self.z0) / (self.z1 - self.z0) * self.H
    def rect(self, x0, x1, za, zb, cov=1.0):
        zm = (za + zb) / 2; r = self.rfun(zm)
        u0 = (0.5 + x0 / (r * 2 * self.half)) * self.W; u1 = (0.5 + x1 / (r * 2 * self.half)) * self.W
        v0 = (za - self.z0) / (self.z1 - self.z0) * self.H; v1 = (zb - self.z0) / (self.z1 - self.z0) * self.H
        if v1 - v0 < 1.0:     # keep hairlines at least ~1 px tall
            c = (v0 + v1) / 2; cov *= (v1 - v0); v0, v1 = c - 0.5, c + 0.5
        for py in range(max(0, int(math.floor(v0))), min(self.H, int(math.ceil(v1)))):
            cy = min(py + 1, v1) - max(py, v0)
            if cy <= 0: continue
            row = py * self.W
            for pxi in range(max(0, int(math.floor(u0))), min(self.W, int(math.ceil(u1)))):
                cx = min(pxi + 1, u1) - max(pxi, u0)
                if cx <= 0: continue
                k = row + pxi; c = cx * cy * cov
                if c > self.M[k]: self.M[k] = min(1.0, c)
    def text(self, s, x, z, h, align="left"):
        cell = h / 7.0; adv = 6 * cell
        width = len(s) * adv - cell
        if align == "center": x -= width / 2
        elif align == "right": x -= width
        for ch in s:
            g = FONT.get(ch, FONT[" "])
            for row in range(7):
                for col in range(5):
                    if g[row][col] == "1":
                        self.rect(x + col * cell, x + (col + 1) * cell, z + (6 - row) * cell, z + (7 - row) * cell)
            x += adv
        return width
    def images(self, slug, color):
        W, H = self.W, self.H
        T = array('f', [1.0, 1.0, 1.0, 1.0]) * (W * H)
        C = array('f', [1.0, 1.0, 1.0, 1.0]) * (W * H)
        for k in range(W * H):
            m = self.M[k]
            if m > 0:
                t = 1.0 - m
                T[4 * k] = T[4 * k + 1] = T[4 * k + 2] = t
                C[4 * k] = 1.0 + (color[0] - 1.0) * m; C[4 * k + 1] = 1.0 + (color[1] - 1.0) * m; C[4 * k + 2] = 1.0 + (color[2] - 1.0) * m
        iT = bpy.data.images.new(slug + "_transmission", W, H, alpha=False)
        iT.colorspace_settings.name = 'Non-Color'; iT.pixels.foreach_set(T); iT.update(); iT.pack()
        iC = bpy.data.images.new(slug + "_print", W, H, alpha=False)
        iC.pixels.foreach_set(C); iC.update(); iC.pack()
        return iT, iC

def decal_material(slug, iT, iC):
    m = glass_mat("LG_Glass_" + slug)
    nt = m.node_tree; b = _p(m)
    tT = nt.nodes.new("ShaderNodeTexImage"); tT.image = iT; tT.location = (-500, -100)
    tC = nt.nodes.new("ShaderNodeTexImage"); tC.image = iC; tC.location = (-500, 250)
    tin = "Transmission Weight" if "Transmission Weight" in b.inputs else "Transmission"
    nt.links.new(tT.outputs["Color"], b.inputs[tin])
    nt.links.new(tC.outputs["Color"], b.inputs["Base Color"])
    return m

def apply_decal_uv(bm, half, z0, z1):
    """Cylindrical UVs on outward-facing faces within +-half of TH_DECAL; everything else maps to a blank texel."""
    uvl = bm.loops.layers.uv.verify()
    bm.normal_update()
    for f in bm.faces:
        c = f.calc_center_median(); r = math.hypot(c.x, c.y)
        ok = r > 1e-6 and (f.normal.x * c.x + f.normal.y * c.y) / r > 0.25 and f.material_index == MI["glass"]
        uvs = []
        for l in f.loops:
            v = l.vert.co
            d = (math.atan2(v.y, v.x) - TH_DECAL + math.pi) % TAU - math.pi
            if abs(d) > half + 0.25: ok = False
            uvs.append(((d + half) / (2 * half), (v.z - z0) / (z1 - z0)))
        for l, (u, w) in zip(f.loops, uvs):
            l[uvl].uv = (min(1, max(0, u)), min(1, max(0, w))) if ok else (0.0, 0.0)

# ---------------------------------------------------------------- generic vessel finishing
def to_object(bm, name, mat0=None):
    for v in bm.verts: v.co *= MM
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    mats = M()
    me.materials.append(mat0 or mats["glass"]); me.materials.append(mats["ground"]); me.materials.append(mats["enamel"])
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o, nonman

def dims_mm(o):
    from mathutils import Vector
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return [round((max(v[i] for v in bb) - min(v[i] for v in bb)) * 1000, 2) for i in range(3)]

def nice(x): return ("%g" % round(x, 3))

# ---------------------------------------------------------------- families
SRC = {
 "iso3819": {"label": "ISO 3819:1985 Laboratory glassware - Beakers (dimension table, sample pages)", "url": "https://cdn.standards.iteh.ai/samples/9363/39ba051c1ee64e2e9e76ee0687660d5d/ISO-3819-1985.pdf"},
 "duran600": {"label": "Reagecon - DWK DURAN low-form beaker 600 mL (90 x 125 mm)", "url": "https://www.reagecon.com/en-gb/dwk-duran-beakers-glass-low-form-600ml-4665745"},
 "iso1773": {"label": "ISO 1773:1997 Narrow-necked boiling flasks (conical flask table, sample pages)", "url": "https://cdn.standards.iteh.ai/samples/25437/32e0ce6068f54a9a90048b7fcbe57676/ISO-1773-1997.pdf"},
 "rbf_geyer": {"label": "TH Geyer - single-neck round-bottom flasks NS 29/32 (flask dia & height table)", "url": "https://www.thgeyer.com/lab/shop/einhals-rundkolben-1000-ml-ns/labsolute-/7690108_en"},
 "rbf_dwk": {"label": "DWK - DURAN round bottom flask NS 29/32, 250 mL (85 x 140 mm)", "url": "https://www.dwk.com/duran-round-bottom-flask-ns-2932-250-ml-241703702"},
 "joints": {"label": "Iowa State Chemistry - ground glass joint technical sheet (ISO 383 sizes, 1:10 taper)", "url": "https://www.chem.iastate.edu/files/inline-files/Glass_connections_%20Technical%20Sheet_1.pdf"},
 "iso4788": {"label": "ISO 4788:2005 Graduated measuring cylinders (Table 1, sample pages)", "url": "https://cdn.standards.iteh.ai/samples/38679/b2a8838a12ae419a96ade7b59c80e28e/ISO-4788-2005.pdf"},
 "cyl_dwk": {"label": "DWK - DURAN measuring cylinder, hexagonal base, class B (d x h table)", "url": "https://www.dwk.com/duran-measuring-cylinder-with-hexagonal-base-class-b?switch=IN"},
 "cyl_base100": {"label": "Eisco - 100 mL class A cylinder, hexagonal base (32/29 mm, 2.9 in base)", "url": "https://www.eiscolabs.com/collections/glassware/products/ch0345k"},
 "cyl_base1000": {"label": "Eisco - 1000 mL class A cylinder, hexagonal base (67/63 mm, 5.4 in base)", "url": "https://www.eiscolabs.com/products/ch0345n"},
 "vol_dwk": {"label": "DWK - DURAN volumetric flask class B (d x h, stopper NS table)", "url": "https://www.dwk.com/duran-volumetric-flask-class-b?switch=NZ"},
 "tt_heavy": {"label": "DWK - PYREX heavy-wall test tubes (OD x L, wall table)", "url": "https://www.dwk.com/pyrex-test-tube-heavy-wall?switch=BR"},
 "tt_med": {"label": "DWK - PYREX medium-wall rimless test tube 12 x 75 mm (1.0 mm wall)", "url": "https://www.dwk.com/pyrex-test-tubes-medium-wall-without-rim-12-x-75-mm-162204m"},
 "tt_fiolax": {"label": "DWK - FIOLAX borosilicate test tube with beaded rim (25 x 150, 0.6-0.7 mm)", "url": "https://www.dwk.com/fiolax-borosilicate-test-tube-with-beaded-rim?switch=DE"},
 "petri": {"label": "Eisco - glass Petri dish 90 x 15 mm (OD 90, ID 84, beaded edges)", "url": "https://www.eiscolabs.com/products/ch0368c"},
 "petri_pyrex": {"label": "Fisher Scientific - reusable borosilicate Petri dishes (beaded edges, size range)", "url": "https://www.fishersci.com/shop/products/pyrex-reusable-petri-dishes-complete-6/p-4909050"},
 "funnel": {"label": "Eisco - filter funnel 75 mm, 60 deg, 8 mm plain stem, borosilicate 3.3", "url": "https://www.eiscolabs.com/products/ch0456c"},
 "watch": {"label": "Eisco - watch glass 100 mm, 2.0 mm thick, ground edges", "url": "https://www.eiscolabs.com/products/ch0554e"},
}

# ---- ISO 3819 low-form beakers: V: (OD, H, wall)  (wall >= ISO minimum)
BEAKERS = {50: (42, 60, 1.0), 100: (50, 70, 1.1), 250: (70, 95, 1.3), 400: (80, 110, 1.4), 600: (90, 125, 1.5), 1000: (105, 145, 1.6)}
BEAKER_GRAD = {50: (10, 5), 100: (20, 10), 250: (50, 25), 400: (50, 25), 600: (100, 50), 1000: (100, 50)}

def build_beaker(V):
    D, H, t = BEAKERS[V]; R = D / 2
    rb = (0.17 if V >= 250 else 0.09) * D          # ISO 3819 8.3 external base radius
    f = 0.03 * D; Lf = 0.09 * H                      # ISO 3819 7.2 flared brim, ~6 % larger than body
    bh = t / 2 + 0.5 * 0.45 * t
    Ht = H - bh                                       # wall end, rim cap on top reaches H
    P = [(0, 0), (R, 0), (R, Ht - Lf), (R + f, Ht)]
    outer = densify(fillet_poly(P, [0, rb, 3.0 * Lf]), 8.0)
    inner = offset_inner(outer, t, 1.45 * t)
    prof = vessel_profile(outer, inner, e=0.45 * t)
    bm = bmesh.new(); revolve(bm, prof, 128)
    spout(bm, H, D, A=0.075 * D, sigma=0.21, Ls=0.13 * H)
    brim = inner_volume(inner) / 1000
    # approximate graduation (white enamel) + marking field
    maj, mnr = BEAKER_GRAD[V]
    marks = []
    v = mnr
    while v <= V + 1e-6:
        z = z_for_volume(inner, v * 1000)
        if z is None or z > Ht - Lf - 2: break
        marks.append((v, z)); v += mnr
    k = max(0.6, min(1.5, D / 70))
    z0 = marks[0][1] - 4 * k; z1 = min(Ht - Lf, marks[-1][1] + 6 * k)
    rf = lambda z: r_at(outer, z)
    dc = Decal(1024, 1024, 1.2, z0, z1, rf)
    xl = -0.32 * R * 1.2
    th = 2.3 * k; lw = 0.42
    for (v, z) in marks:
        big = abs(v / maj - round(v / maj)) < 1e-6
        dc.rect(xl, xl + (9 if big else 5) * k, z - lw / 2, z + lw / 2)
        if big: dc.text(str(v), xl + 10.5 * k, z - th / 2, th)
    # marking field (opaque white writing area) right of the scale, capacity printed above it
    fx0 = xl + 0.62 * R; fx1 = fx0 + 16 * k; fz0 = marks[0][1]; fz1 = fz0 + 9 * k
    dc.rect(fx0, fx1, fz0, fz1, 0.95)
    dc.text(f"{V} mL", (fx0 + fx1) / 2, fz1 + 2.5 * k, 3.0 * k, align="center")
    apply_decal_uv(bm, 1.2, z0, z1)
    return bm, dc, dict(D=D, H=H, t=t, rb=rb, brim=brim, marks=len(marks)), (255 / 255, 255 / 255, 255 / 255)

# ---- ISO 1773 narrow-neck conical (Erlenmeyer) flasks: V: (D, neck OD, H, wall)
ERLEN = {100: (64, 22, 105, 1.2), 250: (85, 34, 145, 1.4), 500: (105, 34, 180, 1.5), 1000: (131, 42, 220, 1.6)}
ERLEN_GRAD = {100: (25, 25), 250: (50, 25), 500: (100, 50), 1000: (200, 100)}

def build_erlen(V):
    D, dn, H, t = ERLEN[V]; R = D / 2; rn = dn / 2
    Ln = 0.2 * H; e = 0.9 * t; bh = t / 2 + 0.5 * e
    Ht = H - bh
    rb = 0.10 * D; rs = 0.45 * dn
    P = [(0, 0), (R, 0), (R, 1.6 * rb), (rn, Ht - Ln), (rn, Ht)]
    outer = densify(fillet_poly(P, [0, rb, 2.2 * rb, rs]), 8.0)
    inner = offset_inner(outer, t, 1.4 * t)
    prof = vessel_profile(outer, inner, e=e)
    bm = bmesh.new(); revolve(bm, prof, 128)
    brim = inner_volume(inner) / 1000
    maj, mnr = ERLEN_GRAD[V]
    zsh = Ht - Ln - rs * 1.2
    marks = []; v = mnr
    while v <= V + 1e-6:
        z = z_for_volume(inner, v * 1000)
        if z is None or z > zsh - 0.08 * H: break
        marks.append((v, z)); v += mnr
    k = max(0.6, min(1.5, D / 85))
    z0 = marks[0][1] - 4 * k; z1 = marks[-1][1] + 12 * k
    rf = lambda z: r_at(outer, z)
    dc = Decal(1024, 1024, 1.0, z0, z1, rf)
    th = 2.4 * k; lw = 0.42
    for (v, z) in marks:
        big = abs(v / maj - round(v / maj)) < 1e-6
        dc.rect(-12 * k, -12 * k + (9 if big else 5) * k, z - lw / 2, z + lw / 2)
        if big: dc.text(str(v), -1.5 * k, z - th / 2, th)
    dc.text(f"{V} mL", 0, marks[-1][1] + 5 * k, 3.0 * k, align="center")
    dc.rect(6 * k, 22 * k, marks[0][1], marks[0][1] + 8 * k, 0.95)
    apply_decal_uv(bm, 1.0, z0, z1)
    return bm, dc, dict(D=D, dn=dn, H=H, t=t, brim=brim, marks=len(marks)), (1.0, 1.0, 1.0)

# ---- ground socket on a neck (ISO 383 1:10 taper)
JOINT = {"12/21": (12.5, 21), "14/23": (14.5, 23), "19/26": (18.8, 26), "29/32": (29.2, 32)}

def socket_parts(joint, rn_o, t_neck, z_top, ts):
    """Outer and inner (bottom->top) polylines for a neck ending in a female ground socket.
    rn_o: neck outer radius below the socket, t_neck neck wall, ts socket wall over the ground zone."""
    DL, Lg = JOINT[joint]; DS = DL - Lg / 10.0
    z_g1 = z_top - 1.0; z_g0 = z_g1 - Lg
    ro_top = DL / 2 + ts; ro_bot = DS / 2 + ts
    outer = [(rn_o, z_g0 - 4.0), (ro_bot, z_g0 + 1.0), (ro_top, z_top - 2.0), (ro_top + 0.5, z_top)]
    inner = [(rn_o - t_neck, z_g0 - 2.0), (DS / 2, z_g0), (DL / 2, z_g1), (DL / 2 + 0.6, z_top - 0.35)]
    return outer, inner, (z_g0, z_g1, DL, DS, Lg)

def neck_fillet(curve_inside, curve_pts, rn, rho, zlo, zhi):
    """Concave fillet of radius rho between a convex body curve and a vertical neck r=rn (outside the body).
    Returns (index into curve_pts of tangent point, arc points to (rn, zf), zf)."""
    def dmin(cx, cz):
        best = 1e9; bi = 0
        for i, (x, z) in enumerate(curve_pts):
            d = math.hypot(x - cx, z - cz)
            if d < best: best, bi = d, i
        return best, bi
    a, b = zlo, zhi
    for _ in range(60):
        zm = (a + b) / 2; cx = rn + rho
        d, _ = dmin(cx, zm)
        g = (-d if curve_inside(cx, zm) else d) - rho
        if g < 0: a = zm
        else: b = zm
    zf = (a + b) / 2; c = (rn + rho, zf)
    _, bi = dmin(*c)
    tp = curve_pts[bi]
    arc = [tp] + arc_pts(c, tp, (rn, zf), 6.0)
    return bi, arc, zf

def base_fillet(curve_inside, curve_pts, rho, xmax):
    def dmin(cx, cz):
        best = 1e9; bi = 0
        for i, (x, z) in enumerate(curve_pts):
            d = math.hypot(x - cx, z - cz)
            if d < best: best, bi = d, i
        return best, bi
    a, b = 0.0, xmax
    for _ in range(60):
        xm = (a + b) / 2
        d, _ = dmin(xm, rho)
        if curve_inside(xm, rho) and d > rho: a = xm
        else: b = xm
    c = ((a + b) / 2, rho); _, bi = dmin(*c)
    tp = curve_pts[bi]
    arc = arc_pts(c, (c[0], 0.0), tp, 7.5, include_end=False)
    return bi, [(c[0], 0.0)] + arc

# ---- round-bottom flasks NS 29/32: V: (D, H, wall)
RBF = {100: (64, 105, 1.3), 250: (85, 140, 1.5), 500: (105, 163, 1.6)}

def build_rbf(V):
    D, H, t = RBF[V]; Rs = D / 2; zc = Rs
    rn_o = 15.0; t_neck = 1.8; ts = 2.6
    sph = [(Rs * math.sin(a), zc - Rs * math.cos(a)) for a in [math.radians(x * 0.5) for x in range(0, 361)]]
    inside = lambda x, z: x * x + (z - zc) ** 2 < Rs * Rs
    bi, arc, zf = neck_fillet(inside, sph, rn_o, 6.0, zc, zc + Rs + 10)
    # coarsen sphere part to ~5 deg steps
    body = [sph[i] for i in range(0, bi, 10)] + arc
    so, si, J = socket_parts("29/32", rn_o, t_neck, H - 1.45, ts)
    outer_body = body
    inner_body = offset_inner(outer_body, t, t)
    outer = outer_body + densify([(rn_o, zf), so[0]], 6.0)[1:] + so[1:]
    z_g0, z_g1 = J[0], J[1]
    inner = inner_body + [(rn_o - t_neck, si[0][1])] + si[1:]
    def itag(p):
        return "ground" if (z_g0 + 0.01 < p[1] <= z_g1 + 0.01 and p[0] >= J[3] / 2 - 0.01) else "glass"
    prof = vessel_profile(outer, inner, e=0.25 * t_neck, inner_tags=itag)
    # the ground segment starts at the (DL/2, z_g1) point going down: tag by segment start (reversed order)
    bm = bmesh.new(); revolve(bm, prof, 112)
    brim = inner_volume(inner_body) / 1000
    return bm, None, dict(D=D, H=H, t=t, brim=brim, joint="29/32", Lg=J[4], DL=J[2], DS=J[3]), None

# ---- ISO 4788 graduated cylinders, hexagonal glass base: V: (OD, H, wall, subdivision, major, medium)
CYL = {10: (14, 137, 1.0, 0.2, 1, None), 25: (21, 167, 1.2, 0.5, 5, 2.5), 50: (25, 196, 1.3, 1, 10, 5),
       100: (29, 256, 1.5, 1, 10, 5), 250: (39, 331, 1.7, 2, 20, 10), 500: (53, 360, 1.9, 5, 50, 25),
       1000: (65, 460, 2.0, 10, 100, 50)}
CYL_LOW = {10: 1.4, 25: 2.5, 50: 5, 100: 10, 250: 26, 500: 50, 1000: 100}   # ISO 4788 Table 1 lowest graduation (max)

def hex_base_width(OD):
    # across-corners width scaled (power law) from published 100 mL (OD 29 -> 74 mm) and 1000 mL (OD 65 -> 137 mm) bases
    b = math.log(137 / 74) / math.log(65 / 29); a = 74 / 29 ** b
    return a * OD ** b

def build_cyl(V):
    D, H, t, s, maj, med = CYL[V]; R = D / 2
    Wc = hex_base_width(D); T = 4.0 + 0.03 * Wc; rc = 0.14 * Wc / 2
    zb = T - 0.8
    bh = t / 2 + 0.5 * 0.3 * t; Ht = H - bh
    P = [(0, zb), (R, zb), (R, Ht - 6), (R + 0.35, Ht)]
    outer = densify(fillet_poly(P, [0, 1.6, 12]), 15.0)
    inner = offset_inner(outer, t, 2.0)
    prof = vessel_profile(outer, inner, e=0.3 * t)
    bm = bmesh.new(); revolve(bm, prof, 96)
    spout(bm, H, D, A=0.11 * D + 0.6, sigma=0.3, Ls=0.035 * H + 4, drop=0.2)
    # hexagonal foot (separate fused glass shell, overlaps the tube bottom by 0.8 mm)
    Rref = Wc / 2; ce = min(2.0, T / 3)
    bp = [(0, 0), (Rref - ce, 0), (Rref, ce), (Rref, T - ce), (Rref - ce, T), (0, T)]
    bp = fillet_poly(bp, [0, ce * 0.9, ce * 0.9, ce * 0.9, ce * 0.9], 15)
    hexprof = [(p[0], p[1], "glass") for p in bp]
    revolve(bm, hexprof, 96, rfun=lambda sv, th: round_hex_r(Wc, rc, th) - (Rref - sv))
    brim = inner_volume(inner) / 1000
    zV = z_for_volume(inner, V * 1000)
    # scale: from the ISO lowest-graduation value to nominal
    marks = []; n0 = int(round(CYL_LOW[V] / s)); n1 = int(round(V / s))
    for n in range(n0, n1 + 1):
        v = n * s; z = z_for_volume(inner, v * 1000)
        marks.append((v, z))
    circ = TAU * R
    th_t = min(0.11 * D + 1.5, 5.0)
    z0 = marks[0][1] - 3 * th_t; z1 = zV + 4.5 * th_t
    dc = Decal(1024, 1024, 1.45, z0, z1, lambda z: R)
    x0 = -0.09 * circ
    for (v, z) in marks:
        isM = abs(v / maj - round(v / maj)) < 1e-6
        isMed = (med is not None) and abs(v / med - round(v / med)) < 1e-6
        L = 0.25 * circ if isM else (0.17 * circ if isMed else 0.11 * circ)
        lw = 0.42 if isM else 0.32
        dc.rect(x0, x0 + L, z - lw / 2, z + lw / 2)
        if isM:
            dc.text(nice(v), x0 + L + 0.6 * th_t, z + 0.25 * th_t, th_t)
    dc.text(f"{V} mL", x0, zV + 2.2 * th_t, th_t * 1.15)
    apply_decal_uv(bm, 1.45, z0, z1)
    return bm, dc, dict(D=D, H=H, t=t, s=s, Wc=Wc, T=T, brim=brim, zV=zV, top_gap=H - zV, marks=len(marks)), (0.10, 0.22, 0.62)

# ---- ISO 1042 one-mark volumetric flasks: V: (d, h, joint, wall)
VOL = {50: (50, 140, "12/21", 1.1), 100: (60, 170, "14/23", 1.2), 250: (80, 220, "14/23", 1.4), 500: (100, 260, "19/26", 1.6)}

def build_vol(V):
    d, h, joint, t = VOL[V]; a = d / 2
    DL, Lg = JOINT[joint]; DS = DL - Lg / 10
    t_neck = 1.2; rn_o = DS / 2 - 0.4 + t_neck   # neck bore just under the socket small end
    ts = 1.9
    z_top = h - 1.15
    Ls = Lg + 1.0 + 4.0
    def geom(b, c_frac=0.72):
        c = c_frac * b
        ell = []
        for k in range(0, 721):
            tt = math.pi * k / 720
            ell.append((a * math.sin(tt), c - b * math.cos(tt)))
        ell = [p for p in ell if p[1] >= -1e-9]
        inside = lambda x, z: (x / a) ** 2 + ((z - c) / b) ** 2 < 1
        i0, barc = base_fillet(inside, ell, 0.11 * d, a)
        bi, narc, zf = neck_fillet(inside, ell, rn_o, 0.16 * d, c, c + b + 0.2 * d)
        body = [(0.0, 0.0)] + barc + [ell[i] for i in range(i0, bi, 10)] + narc
        return body, zf
    def bulb_vol(b):
        body, zf = geom(b)
        inn = offset_inner(body, t, 1.3 * t)
        return inner_volume(inn), body, zf, inn
    A_n = math.pi * (rn_o - t_neck) ** 2
    lo, hi = 0.25 * d, 1.2 * d
    for _ in range(40):
        b = (lo + hi) / 2
        Vb, body, zf, inn = bulb_vol(b)
        Lfree = (z_top - Ls) - zf
        target = V * 1000 - 0.38 * Lfree * A_n
        if Vb < target: lo = b
        else: hi = b
    Vb, body, zf, inn_body = bulb_vol((lo + hi) / 2)
    so, si, J = socket_parts(joint, rn_o, t_neck, z_top, ts)
    inner = inn_body + [(rn_o - t_neck, si[0][1])] + si[1:]
    zmark = z_for_volume(inner, V * 1000)
    # outer neck with a 0.5 mm white ring mark at zmark
    neck = [(rn_o, zf), (rn_o, zmark - 0.25), (rn_o, zmark + 0.25), so[0]]
    outer = body + neck[1:] + so[1:]
    otag = [("glass") for _ in outer]
    zg0, zg1 = J[0], J[1]
    def itag(p):
        return "ground" if (zg0 + 0.01 < p[1] <= zg1 + 0.01 and p[0] >= J[3] / 2 - 0.01) else "glass"
    rim = rim_pts(outer[-1], inner[-1], end_tangent(outer), 0.25 * t_neck)
    prof = []
    for p in outer:
        mk = "enamel" if abs(p[1] - (zmark - 0.25)) < 1e-6 and abs(p[0] - rn_o) < 1e-6 else "glass"
        prof.append((p[0], p[1], mk))
    prof += tag(rim)
    prof += [(p[0], p[1], itag(p)) for p in reversed(inner)]
    bm = bmesh.new(); revolve(bm, prof, 96)
    brim = inner_volume(inner) / 1000
    return bm, None, dict(d=d, h=h, t=t, joint=joint, zmark=zmark, bulb_b=(lo + hi) / 2, brim=brim, neck_id=2 * (rn_o - t_neck)), None

# ---- test tubes: key: (OD, L, wall, rim e/t, source)
TUBES = {"12x75": (12, 75, 1.0, 0.15), "16x150": (16, 150, 1.8, 0.15), "25x150": (25, 150, 0.65, 1.3)}

def build_tube(key):
    D, L, t, ek = TUBES[key]; R = D / 2
    e = ek * t; bh = t / 2 + 0.5 * e; Lt = L - bh
    outer = [(0, 0)] + arc_pts((0, R), (0, 0), (R, R), 6.0) + [(R, Lt)]
    outer = densify(outer, 12.0)
    inner = offset_inner(outer, t, t)
    prof = vessel_profile(outer, inner, e=e)
    bm = bmesh.new(); revolve(bm, prof, 64)
    return bm, None, dict(D=D, L=L, t=t, cap=inner_volume(inner) / 1000), None

# ---- Petri dish 90 x 15 (bottom + loose lid)
def build_petri():
    Ro_l = 45.0; t = 1.2; tb = 1.5; e = 0.3 * t
    Ro_b = 42.0 + t          # bottom ID 84 mm (spec) with 1.2 mm wall -> OD 86.4
    bh = t / 2 + 0.5 * e
    Hb = 13.4 - bh
    ob = densify(fillet_poly([(0, 0), (Ro_b, 0), (Ro_b, Hb)], [0, 1.6]), 10)
    ib = offset_inner(ob, t, tb)
    pb = vessel_profile(ob, ib, e=e)
    Hl = 8.0 - bh
    ol = densify(fillet_poly([(0, 0), (Ro_l, 0), (Ro_l, Hl)], [0, 1.6]), 10)
    il = offset_inner(ol, t, tb)
    pl = vessel_profile(ol, il, e=e)
    pl = [(p[0], 15.0 - p[1], p[2]) for p in pl]
    bm = bmesh.new(); revolve(bm, pb, 160); revolve(bm, pl, 160)
    return bm, None, dict(Ro_b=Ro_b, Ro_l=Ro_l, t=t, tb=tb, Hb_top=Hb + bh, lid_in_top=15.0 - tb, lid_skirt=15.0 - Hl - bh), None

# ---- 75 mm filter funnel, 60 deg, 8 mm plain stem ~70 mm
def build_funnel():
    Dt = 75.0; Rt = Dt / 2; rs = 4.0; Lst = 70.0; t = 1.5; ts = 1.5
    e = 0.6 * t; bh = t / 2 + 0.5 * e
    hc = (Rt - rs) / math.tan(math.radians(30))
    zt = Lst + hc
    P = [(rs, 0.0), (rs, Lst), (Rt - bh * 0.0, zt - bh)]
    outer = densify(fillet_poly(P, [0, 6.0]), 10.0)
    inner = offset_inner(outer, t, t)
    top = rim_pts(outer[-1], inner[-1], end_tangent(outer), e)
    bot = rim_pts(inner[0], outer[0], (0.0, -1.0), 0.0, 8)
    loop = tag(outer) + tag(top) + tag(list(reversed(inner))) + tag(bot)
    bm = bmesh.new(); revolve(bm, loop, 128, closed=True)
    return bm, None, dict(Dt=Dt, rs=rs, Lst=Lst, hc=hc, H=zt, t=t), None

# ---- 100 mm watch glass, 2.0 mm, ground edge
def build_watch():
    Rr = 50.0; t = 2.0; sag = 10.0
    Rc = (Rr * Rr + sag * sag) / (2 * sag); amax = math.asin(Rr / Rc)
    n = 24
    outer = [(Rc * math.sin(amax * k / n), Rc - Rc * math.cos(amax * k / n)) for k in range(n + 1)]
    Ri = Rc - t
    inner = [(Ri * math.sin(amax * k / n), Rc - Ri * math.cos(amax * k / n)) for k in range(n + 1)]
    O = outer[-1]; I = inner[-1]
    tau = (math.cos(amax), math.sin(amax)); nn = unit(O[0] - I[0], O[1] - I[1]); c = 0.3
    A = (O[0] - nn[0] * c + tau[0] * c, O[1] - nn[1] * c + tau[1] * c)
    B = (I[0] + nn[0] * c + tau[0] * c, I[1] + nn[1] * c + tau[1] * c)
    prof = tag(outer[:-1]) + [(O[0], O[1], "ground"), (A[0], A[1], "ground"), (B[0], B[1], "ground"), (I[0], I[1], "glass")] + tag(list(reversed(inner))[1:])
    bm = bmesh.new(); revolve(bm, prof, 160)
    return bm, None, dict(Rr=Rr, t=t, sag=sag, Rc=Rc), None

# ---------------------------------------------------------------- catalog
def models():
    L = []
    for V, (D, H, t) in BEAKERS.items():
        L.append(dict(slug=f"labglass-beaker-low-{V}ml", build=lambda V=V: build_beaker(V), elev=26,
            name=f"{V} mL low-form beaker (Griffin)", family="Laboratory glassware", standard="ISO 3819 low form, borosilicate 3.3",
            key=f"{V} mL · Ø{D} × {H} mm · wall {t} mm", src=["iso3819", "duran600"],
            kw=f"beaker {V}ml griffin low form glass borosilicate lab chemistry spout graduated",
            summary=f"Low-form (Griffin) beaker, {V} mL, borosilicate glass: flared fire-polished rim with pouring spout, rounded base edge, approximate white-enamel graduation and a marking field. Graduation heights are solved from the modelled inner volume.",
            reference="ISO 3819 Table (low form): external diameter and overall height, minimum wall thickness; base radius and brim flare per ISO 3819 clauses 7.1-7.2, 8.3."))
    for V, (D, dn, H, t) in ERLEN.items():
        L.append(dict(slug=f"labglass-erlenmeyer-{V}ml", build=lambda V=V: build_erlen(V), elev=22,
            name=f"{V} mL Erlenmeyer flask (narrow neck)", family="Laboratory glassware", standard="ISO 1773 narrow-neck conical flask, borosilicate 3.3",
            key=f"{V} mL · Ø{D} × {H} mm · neck Ø{dn} mm", src=["iso1773"],
            kw=f"erlenmeyer conical flask {V}ml narrow neck glass borosilicate titration",
            summary=f"Narrow-necked conical (Erlenmeyer) flask, {V} mL: flat base with rounded heel, straight cone, rounded shoulder and a cylindrical neck with a heavy beaded rim; approximate white graduation solved from the inner volume.",
            reference="ISO 1773:1997 Table 1 (conical flasks): body diameter, neck external diameter, overall height."))
    for V, (D, H, t) in RBF.items():
        L.append(dict(slug=f"labglass-round-bottom-{V}ml-ns29", build=lambda V=V: build_rbf(V), elev=20,
            name=f"{V} mL round-bottom flask, NS 29/32", family="Laboratory glassware", standard="ISO 1773 spherical body · ISO 383 NS 29/32 socket",
            key=f"{V} mL · Ø{D} × {H} mm · NS 29/32", src=["rbf_geyer", "rbf_dwk", "joints"],
            kw=f"round bottom flask {V}ml 29/32 ground glass joint rbf boiling flask distillation rotavap",
            summary=f"Single-neck round-bottom flask, {V} mL: spherical body with a filleted neck ending in a female NS 29/32 ground-glass socket (1:10 taper, frosted ground zone).",
            reference="Flask diameter and height from the cited NS 29/32 tables; socket per ISO 383 (29.2 mm large end, 32 mm ground length, 1:10 taper)."))
    for V, (D, H, t, s, maj, med) in CYL.items():
        L.append(dict(slug=f"labglass-cylinder-{V}ml", build=lambda V=V: build_cyl(V), elev=12,
            name=f"{V} mL graduated cylinder, hexagonal base", family="Laboratory glassware", standard="ISO 4788 tall form, class B, borosilicate 3.3",
            key=f"{V} mL · Ø{D} × {H} mm · {nice(s)} mL divisions", src=["iso4788", "cyl_dwk", "cyl_base100"],
            kw=f"graduated cylinder measuring cylinder {V}ml hexagonal base spout class b glass",
            summary=f"Tall-form graduated measuring cylinder, {V} mL, with pouring spout and fused hexagonal glass foot. Blue scale in {nice(s)} mL divisions from the ISO 4788 lowest graduation to nominal; every line height is solved from the modelled bore.",
            reference="ISO 4788:2005 Table 1 (subdivision, lowest graduation, overall height); body diameter/height from the DURAN class B table; hex foot width scaled between the published 100 mL (2.9 in) and 1000 mL (5.4 in) bases."))
    for V, (d, h, joint, t) in VOL.items():
        L.append(dict(slug=f"labglass-volumetric-{V}ml", build=lambda V=V: build_vol(V), elev=18,
            name=f"{V} mL volumetric flask, NS {joint}", family="Laboratory glassware", standard=f"ISO 1042 one-mark volumetric flask · ISO 383 NS {joint}",
            key=f"{V} mL · Ø{d} × {h} mm · NS {joint}", src=["vol_dwk", "joints"],
            kw=f"volumetric flask {V}ml one mark class a b glass {joint} stopper analytical",
            summary=f"One-mark volumetric flask, {V} mL: flat-based bulb, long neck with an encircling white ring mark and an NS {joint} ground socket. The bulb is solved so the mark sits on the neck exactly at {V} mL of modelled inner volume.",
            reference="Bulb diameter, height and stopper size from the DURAN volumetric flask table; socket per ISO 383."))
    tubes = {"12x75": ("tt_med", "Rimless medium-wall test tube 12 × 75 mm"), "16x150": ("tt_heavy", "Rimless heavy-wall test tube 16 × 150 mm"),
             "25x150": ("tt_fiolax", "Test tube with beaded rim 25 × 150 mm")}
    for key, (sk, nm) in tubes.items():
        D, Lh, t, ek = TUBES[key]
        L.append(dict(slug=f"labglass-test-tube-{key}", build=lambda key=key: build_tube(key), elev=16,
            name=nm, family="Laboratory glassware", standard="Borosilicate 3.3 test tube (OD × length)",
            key=f"Ø{D} × {Lh} mm · wall {t} mm", src=[sk],
            kw=f"test tube {key} mm borosilicate glass round bottom culture tube",
            summary=f"{nm}: hemispherical bottom, {'beaded' if ek > 1 else 'fire-polished rimless'} mouth, {t} mm wall.",
            reference="OD, length and wall from the cited manufacturer table."))
    L.append(dict(slug="labglass-petri-dish-90x15", build=build_petri, elev=42,
        name="Petri dish 90 × 15 mm with lid", family="Laboratory glassware", standard="Glass Petri dish, beaded edges",
        key="Ø90 × 15 mm · bottom ID 84 mm", src=["petri", "petri_pyrex"],
        kw="petri dish 90mm glass culture dish lid microbiology agar",
        summary="Reusable glass Petri dish: bottom and loose-fitting lid, each a thin-walled dish with a beaded rim, shown closed (overall 15 mm).",
        reference="OD 90 mm, height 15 mm and ID 84 mm from the cited listing; wall/base thickness and lid clearance chosen to fit those values."))
    L.append(dict(slug="labglass-funnel-75mm", build=build_funnel, elev=22,
        name="75 mm filter funnel, 60°", family="Laboratory glassware", standard="Borosilicate 3.3 analytical funnel, 60° cone",
        key="Ø75 mm · 60° · stem Ø8 × 70 mm", src=["funnel"],
        kw="funnel 75mm filter funnel glass 60 degree plain stem",
        summary="Plain-stem filter funnel: 60° cone, 75 mm beaded rim, 8 mm stem about 70 mm long, 1.5 mm wall.",
        reference="Top diameter, cone angle, stem diameter and stem length from the cited listing; cone height follows from 60°."))
    L.append(dict(slug="labglass-watch-glass-100mm", build=build_watch, elev=34,
        name="100 mm watch glass", family="Laboratory glassware", standard="Watch glass, ground edge",
        key="Ø100 mm · 2.0 mm thick", src=["watch"],
        kw="watch glass 100mm clock glass evaporating cover concave",
        summary="Concave watch glass, 100 mm diameter, 2.0 mm uniform thickness with a ground (frosted) edge. Spherical sag of 10 mm.",
        reference="Diameter and thickness from the cited listing; the 10 mm sag is an assumed typical curvature (not published)."))
    return L

def spec_rows(slug, info):
    S = []
    if "beaker" in slug:
        S = [["Outside diameter", f"{info['D']} mm"], ["Overall height", f"{info['H']} mm"], ["Wall", f"{info['t']} mm"],
             ["Base edge radius", f"{info['rb']:.1f} mm"], ["Brimful volume (modelled)", f"{info['brim']:.0f} mL"]]
    elif "erlenmeyer" in slug:
        S = [["Body diameter", f"{info['D']} mm"], ["Neck OD", f"{info['dn']} mm"], ["Overall height", f"{info['H']} mm"],
             ["Wall", f"{info['t']} mm"], ["Brimful volume (modelled)", f"{info['brim']:.0f} mL"]]
    elif "round-bottom" in slug:
        S = [["Sphere OD", f"{info['D']} mm"], ["Overall height", f"{info['H']} mm"], ["Joint", "NS 29/32 socket (ISO 383)"],
             ["Socket", f"Ø{info['DL']} → Ø{info['DS']:.1f} mm over {info['Lg']} mm (1:10)"], ["Wall", f"{info['t']} mm"],
             ["Bulb volume (modelled)", f"{info['brim']:.0f} mL"]]
    elif "cylinder" in slug:
        S = [["Outside diameter", f"{info['D']} mm"], ["Overall height", f"{info['H']} mm"], ["Subdivision", f"{nice(info['s'])} mL"],
             ["Wall", f"{info['t']} mm"], ["Hex foot (across corners)", f"{info['Wc']:.0f} mm × {info['T']:.1f} mm"],
             ["Nominal mark height", f"{info['zV']:.0f} mm ({info['top_gap']:.0f} mm below rim)"], ["Graduation lines", str(info['marks'])]]
    elif "volumetric" in slug:
        S = [["Bulb diameter", f"{info['d']} mm"], ["Overall height", f"{info['h']} mm"], ["Joint", f"NS {info['joint']} socket"],
             ["Neck bore", f"{info['neck_id']:.1f} mm"], ["Ring mark height", f"{info['zmark']:.1f} mm"], ["Wall", f"{info['t']} mm"]]
    elif "test-tube" in slug:
        S = [["Outside diameter", f"{info['D']} mm"], ["Length", f"{info['L']} mm"], ["Wall", f"{info['t']} mm"],
             ["Capacity (modelled, brimful)", f"{info['cap']:.1f} mL"]]
    elif "petri" in slug:
        S = [["Lid OD", f"{2 * info['Ro_l']:.1f} mm"], ["Bottom OD", f"{2 * info['Ro_b']:.1f} mm"], ["Bottom ID", "84.0 mm"],
             ["Closed height", "15.0 mm"], ["Wall / base", f"{info['t']} / {info['tb']} mm"]]
    elif "funnel" in slug:
        S = [["Top diameter", f"{info['Dt']:.0f} mm"], ["Cone angle", "60°"], ["Stem", f"Ø{2 * info['rs']:.0f} × {info['Lst']:.0f} mm"],
             ["Overall height", f"{info['H']:.0f} mm"], ["Wall", f"{info['t']} mm"]]
    elif "watch" in slug:
        S = [["Diameter", f"{2 * info['Rr']:.0f} mm"], ["Thickness", f"{info['t']} mm"], ["Sag (assumed)", f"{info['sag']:.0f} mm"],
             ["Radius of curvature", f"{info['Rc']:.0f} mm"]]
    return S + [["Material", "Borosilicate glass 3.3 (n ≈ 1.47), clear"], ["Origin", "Base at z = 0, axis +Z"]]

def render(o, slug, elev):
    pth = os.path.join(ROOT, "thumbs", slug + ".jpg")
    big = max(o.dimensions); k = min(1.0, 0.2 / big) if big > 0.2 else 1.0   # render-only downscale for the shared studio
    o.scale = (k, k, k); bpy.context.view_layer.update()
    try:
        G['frame_and_render'](o, pth, elev=elev, azim=-38, samples=64)
    finally:
        o.scale = (1, 1, 1); o.location = (0, 0, 0); bpy.context.view_layer.update()

def studio_for_glass():
    # render-only (this background process is never saved): clear glass mirrors the world, so give it a soft grey sky
    sc = bpy.context.scene
    w = sc.world or bpy.data.worlds.new("LG_World"); sc.world = w; w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.62, 0.63, 0.65, 1.0); bg.inputs[1].default_value = 0.6
    cy = sc.cycles
    cy.max_bounces = 24; cy.transmission_bounces = 20; cy.glossy_bounces = 8; cy.transparent_max_bounces = 16

def run():
    studio_for_glass()
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True); os.makedirs(os.path.join(ROOT, "thumbs"), exist_ok=True)
    M()
    only = os.environ.get("LG_ONLY", "")
    entries = []; report = []
    for m in models():
        slug = m["slug"]
        if only and not any(x in slug for x in only.split(",")): continue
        G['clear_scene_objects']()
        bm, dc, info, color = m["build"]()
        mat0 = None
        if dc is not None:
            iT, iC = dc.images(slug, color)
            mat0 = decal_material(slug, iT, iC)
        o, nonman = to_object(bm, slug, mat0)
        size = dims_mm(o)
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        render(o, slug, m["elev"])
        tris = G['tri_count'](o)
        entries.append({
            "slug": slug, "name": m["name"], "family": m["family"], "standard": m["standard"], "category": "Science",
            "key": m["key"], "keywords": m["kw"], "summary": m["summary"],
            "specs": spec_rows(slug, info) + [["Modelled size", f"{size[0]:.1f} × {size[1]:.1f} × {size[2]:.1f} mm"]],
            "tris": tris, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "20deg 70deg auto",
            "sources": [SRC[k] for k in m["src"]][:3], "reference": m["reference"],
        })
        rinfo = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in info.items()}
        report.append(dict(slug=slug, tris=tris, nonmanifold=nonman, size_mm=size, info=rinfo))
        print("BUILT", slug, tris, nonman, size, rinfo, flush=True)
    if not only: G['save_catalog'](NAME, entries)
    return report

try:
    rep = run()
    G['mark_done'](NAME, {"ok": True, "models": rep})
except Exception:
    tb = traceback.format_exc(); print(tb)
    G['mark_done'](NAME, {"ok": False, "error": tb})
