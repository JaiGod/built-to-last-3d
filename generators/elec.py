"""Built to Last — through-hole electronics & prototyping parts (family prefix "elec").
Run: blender -b generators/studio.blend --python generators/elec.py
All geometry built in millimetres, scaled to metres (x0.001) before export.
Dimensions: JEDEC MS-001 / MS-011 (PDIP), TO-220AB, TO-92, DO-41 outlines and typical
datasheet values (sources listed per catalog entry).
"""
import bpy, os, sys, math, json, bmesh, time, traceback
from mathutils import Vector

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "elec"
G = {}
exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
material = G['material']
ONLY = os.environ.get("ELEC_ONLY", "")   # optional comma list of slugs for test runs

# ---------------------------------------------------------------- materials
def mat_trans(name, rgb, rough=0.03):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = 0.0
    for k in ("Transmission Weight", "Transmission"):
        if k in b.inputs:
            b.inputs[k].default_value = 1.0; break
    b.inputs["IOR"].default_value = 1.5
    return m

def M(key):
    return {
        'epoxy':  lambda: material("ElecMoldCompoundBlack", (0.016, 0.016, 0.018), 0.0, 0.55),
        'tin':    lambda: material("ElecTinPlatedLead", (0.80, 0.80, 0.78), 1.0, 0.28),
        'tab':    lambda: material("ElecNickelPlatedCopperTab", (0.70, 0.69, 0.66), 1.0, 0.30),
        'pbt':    lambda: material("ElecHeaderPBTBlack", (0.022, 0.022, 0.024), 0.0, 0.62),
        'abs':    lambda: material("ElecBreadboardABSWhite", (0.86, 0.86, 0.84), 0.0, 0.48),
        'hole':   lambda: material("ElecContactShadow", (0.025, 0.025, 0.025), 0.0, 0.85),
        'redink': lambda: material("ElecRailInkRed", (0.62, 0.03, 0.03), 0.0, 0.5),
        'blueink':lambda: material("ElecRailInkBlue", (0.02, 0.10, 0.55), 0.0, 0.5),
        'steel':  lambda: material("ElecSteelCoverPlate", (0.72, 0.72, 0.72), 1.0, 0.32),
        'actblk': lambda: material("ElecActuatorBlack", (0.03, 0.03, 0.03), 0.0, 0.45),
        'band':   lambda: material("ElecCathodeBandGrey", (0.55, 0.55, 0.55), 0.0, 0.45),
        'tan':    lambda: material("ElecResistorCoatingTan", (0.70, 0.53, 0.33), 0.0, 0.6),
        'c_black':lambda: material("ElecBandBlack", (0.01, 0.01, 0.01), 0.0, 0.5),
        'c_brown':lambda: material("ElecBandBrown", (0.17, 0.065, 0.02), 0.0, 0.5),
        'c_red':  lambda: material("ElecBandRed", (0.55, 0.02, 0.02), 0.0, 0.5),
        'c_orange':lambda: material("ElecBandOrange", (0.85, 0.25, 0.01), 0.0, 0.5),
        'c_gold': lambda: material("ElecBandGold", (0.80, 0.60, 0.25), 0.8, 0.35),
        'die':    lambda: material("ElecLEDDie", (0.05, 0.05, 0.07), 0.3, 0.3),
        'led_clear': lambda: mat_trans("ElecLEDEpoxyClear", (1.0, 1.0, 1.0)),
        'led_red':   lambda: mat_trans("ElecLEDEpoxyRed", (1.0, 0.07, 0.05)),
        'led_green': lambda: mat_trans("ElecLEDEpoxyGreen", (0.08, 0.95, 0.20)),
        'led_blue':  lambda: mat_trans("ElecLEDEpoxyBlue", (0.10, 0.30, 1.0)),
    }[key]()

# ---------------------------------------------------------------- builder
class B:
    def __init__(self):
        self.bm = bmesh.new(); self.keys = []
    def mi(self, key):
        if key not in self.keys: self.keys.append(key)
        return self.keys.index(key)
    def face(self, vs, key):
        try:
            f = self.bm.faces.new(vs); f.material_index = self.mi(key); return f
        except ValueError:
            return None
    def v(self, co):
        return self.bm.verts.new(co)
    def finish(self, name):
        bm = self.bm
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        nm = sum(1 for e in bm.edges if not e.is_manifold)
        for v in bm.verts: v.co *= 0.001
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for k in self.keys: me.materials.append(M(k))
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        for p in me.polygons: p.use_smooth = True
        try: me.set_sharp_from_angle(angle=math.radians(25))
        except Exception: pass
        return o, nm

def loft(b, rings, key, cap=True):
    """rings: list of lists of (x,y,z) with equal counts -> closed skin."""
    R = [[b.v(p) for p in r] for r in rings]
    n = len(R[0])
    for i in range(len(R) - 1):
        for j in range(n):
            b.face((R[i][j], R[i][(j + 1) % n], R[i + 1][(j + 1) % n], R[i + 1][j]), key)
    if cap:
        b.face(list(reversed(R[0])), key); b.face(R[-1], key)
    return R

def rrect(w, h, r=0.0, seg=3, cx=0.0, cy=0.0):
    """rounded rectangle (x width w, y height h), CCW, 4*(seg+1) points (or 4 if r==0)."""
    if r <= 0:
        return [(cx - w/2, cy - h/2), (cx + w/2, cy - h/2), (cx + w/2, cy + h/2), (cx - w/2, cy + h/2)]
    pts = []
    for (sx, sy, a0) in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
        ccx = cx + sx * (w/2 - r); ccy = cy + sy * (h/2 - r)
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    return pts

def ring(pts2, z):
    return [(x, y, z) for (x, y) in pts2]

def box(b, x0, x1, y0, y1, z0, z1, key):
    loft(b, [ring(rrect(x1 - x0, y1 - y0, cx=(x0 + x1)/2, cy=(y0 + y1)/2), z0),
             ring(rrect(x1 - x0, y1 - y0, cx=(x0 + x1)/2, cy=(y0 + y1)/2), z1)], key)

def lathe(b, prof, N, key, xf=None, segkey=None, post=None):
    if xf is None: xf = lambda r, th, h: (r * math.cos(th), r * math.sin(th), h)
    rings = []
    for (r, h) in prof:
        if r < 1e-9:
            rings.append([b.v(xf(0.0, 0.0, h))])
        else:
            rr = []
            for j in range(N):
                p = xf(r, 2 * math.pi * j / N, h)
                if post: p = post(p)
                rr.append(b.v(p))
            rings.append(rr)
    for k in range(len(rings) - 1):
        a, c = rings[k], rings[k + 1]; kk = segkey(k) if segkey else key
        for j in range(N):
            if len(a) == 1 and len(c) == 1: continue
            if len(a) == 1: vs = (a[0], c[(j + 1) % N], c[j])
            elif len(c) == 1: vs = (a[j], a[(j + 1) % N], c[0])
            else: vs = (a[j], a[(j + 1) % N], c[(j + 1) % N], c[j])
            b.face(vs, kk)
    if len(rings[0]) > 1: b.face(list(reversed(rings[0])), key)
    if len(rings[-1]) > 1: b.face(rings[-1], key)

def sweep(b, pts, widths, thick, W, key):
    """Rectangular-section strip along a polyline. W = width direction (perpendicular to path)."""
    W = Vector(W).normalized(); P = [Vector(p) for p in pts]; n = len(P)
    rings = []
    for i in range(n):
        if i == 0: t = P[1] - P[0]
        elif i == n - 1: t = P[-1] - P[-2]
        else: t = (P[i + 1] - P[i]).normalized() + (P[i] - P[i - 1]).normalized()
        t.normalize(); Tn = t.cross(W).normalized()
        w = widths[i] / 2; c = thick / 2
        rings.append([tuple(P[i] + W * sx * w + Tn * sy * c) for (sx, sy) in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
    loft(b, rings, key)

def sq_pin(b, x, y, prof, key):
    """vertical square pin: prof list of (side, z)."""
    loft(b, [ring(rrect(s, s, cx=x, cy=y), z) for (s, z) in prof], key)

def tab_with_hole(b, w, z0, z1, y0, y1, zh, rh, key, N=40):
    """Plate in XZ plane: x in [-w/2,w/2], z in [z0,z1], thickness y0..y1, round hole centre (0,zh)."""
    corners = [(w/2, z0), (w/2, z1), (-w/2, z1), (-w/2, z0)]
    angs = set(2 * math.pi * j / N for j in range(N))
    for (cx, cz) in corners: angs.add(math.atan2(cz - zh, cx) % (2 * math.pi))
    angs = sorted(angs)
    outer = []; inner = []
    for a in angs:
        dx, dz = math.cos(a), math.sin(a)
        ts = []
        if abs(dx) > 1e-9:
            for X in (w/2, -w/2):
                t = X / dx
                if t > 0 and z0 - 1e-6 <= zh + t * dz <= z1 + 1e-6: ts.append(t)
        if abs(dz) > 1e-9:
            for Z in (z0, z1):
                t = (Z - zh) / dz
                if t > 0 and -w/2 - 1e-6 <= t * dx <= w/2 + 1e-6: ts.append(t)
        t = min(ts)
        outer.append((t * dx, zh + t * dz)); inner.append((rh * dx, zh + rh * dz))
    n = len(angs)
    O0 = [b.v((x, y0, z)) for (x, z) in outer]; O1 = [b.v((x, y1, z)) for (x, z) in outer]
    I0 = [b.v((x, y0, z)) for (x, z) in inner]; I1 = [b.v((x, y1, z)) for (x, z) in inner]
    for j in range(n):
        k = (j + 1) % n
        b.face((I0[j], I0[k], O0[k], O0[j]), key); b.face((I1[j], O1[j], O1[k], I1[k]), key)
        b.face((O0[j], O0[k], O1[k], O1[j]), key); b.face((I0[j], I1[j], I1[k], I0[k]), key)

# ---------------------------------------------------------------- common sources
S = {
 'ms001': [{"label": "Renesas E8.3 outline — JEDEC MS-001-BA 8-lead PDIP", "url": "https://www.renesas.com/package-image/pdf/outdrawing/e8.3.pdf"},
           {"label": "Renesas E18.3 outline — JEDEC MS-001-AC 18-lead PDIP", "url": "https://www.renesas.com/en-us/package-image/pdf/outdrawing/e18.3.pdf"}],
 'ms011': [{"label": "Renesas E24.6 outline — JEDEC MS-011-AA 24-lead PDIP", "url": "https://www.renesas.com/en-us/package-image/pdf/outdrawing/e24.6.pdf"},
           {"label": "Renesas E28.6 outline — JEDEC MS-011-AB 28-lead PDIP", "url": "https://www.renesas.com/en-in/package-image/pdf/outdrawing/e28.6.pdf"},
           {"label": "Intersil E40.6 outline — JEDEC MS-011-AC 40-lead PDIP", "url": "https://www.radiolocman.com/datasheet/data.html?di=459729&/E40.6"}],
 'to220': [{"label": "NXP SOT78B (TO-220AB) package outline", "url": "https://www.nxp.com.cn/documents/outline_drawing/SOT78B.pdf"},
           {"label": "MCC TO-220AB package dimensions", "url": "https://cdn.mccsemi.com/pdf/productpackaging/TO-220AB%20Package.pdf"}],
 'to92':  [{"label": "MCC TO-92 package dimensions", "url": "https://mccsemi.com/pdf/productpackaging/TO-92%20Package.pdf"}],
 'do41':  [{"label": "onsemi 1N4001–1N4007 datasheet, DO-41 case outline", "url": "https://www.onsemi.com/pdf/datasheet/1n4001-d.pdf"},
           {"label": "Wikipedia — DO-204 (DO-41 = DO-204AL) dimensions", "url": "https://en.wikipedia.org/wiki/DO-204"}],
 'res':   [{"label": "Yageo CFR series carbon film resistor datasheet (CFR-25 dimensions)", "url": "https://cdn.sparkfun.com/assets/a/9/3/0/e/yageo-cfr_datasheet.pdf"}],
 'led5':  [{"label": "RS — 5 mm round LED package drawings (Ø5.08/5.84 flange, 8.43–8.81 mm, 25.1 mm min leads)", "url": "https://docs.rs-online.com/1cdc/0900766b800312ad.pdf"},
           {"label": "Dialight 550-xx04F drawing — 5 mm LED, 2.54 mm lead spacing", "url": "https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/590/550-xx04F_Dwg.pdf"}],
 'led3':  [{"label": "RS — 3 mm (T-1) round LED listing (lens 3 × 4.6 mm)", "url": "https://uk.rs-online.com/web/p/leds/8486506"},
           {"label": "LTM T-1 3 mm LED mount drawing (Ø3.0 lens, 0.5 mm sq leads, 2.54 spacing, 25.4 mm leads)", "url": "https://www.mouser.com/datasheet/2/50/LTMXXX3XX-880598.pdf"}],
 'tact':  [{"label": "C&K / Littelfuse PTS645 6×6 mm tactile switch datasheet", "url": "https://www.littelfuse.com/assetdocs/littelfuse-ck-tactile-pts645-series-datasheet?assetguid=d58fc8a8-f6e1-4527-ab68-27635e632e39"},
           {"label": "TE FSM4JRT 6×6 mm tactile switch (5 mm height, 3.5 mm button)", "url": "https://docs.rs-online.com/b831/A700000013659193.pdf"}],
 'hdr':   [{"label": "Digi-Key 2.54 mm male header parametrics (6.10 mating / 2.50 insulator / 3.00 tail / 11.60 overall)", "url": "https://www.digikey.com/en/products/detail/oupiin/2011-1X06G00SI025B/13251298"}],
 'bb':    [{"label": "Arrow — BB830 830 tie-point breadboard (165.1 × 54.6 × 8.5 mm)", "url": "https://www.arrow.com/en/products/bb830/busboard-prototype-systems"},
           {"label": "SparkFun full-size breadboard (830 tie points, 63 rows, 0.1\" pitch, 0.3\" centre gap)", "url": "https://sparkfun.com/products/12615"}],
}
FAM = "Through-hole electronics & prototyping"

# ---------------------------------------------------------------- DIP
# pins: (JEDEC variant, D body length mm, wide?)
DIPS = {8: ("MS-001-BA", 9.27, False), 14: ("MS-001-AA", 19.05, False), 16: ("MS-001-BB", 19.30, False),
        18: ("MS-001-AC", 22.86, False), 20: ("MS-001-AD", 26.16, False),
        24: ("MS-011-AA", 31.75, True), 28: ("MS-011-AB", 36.83, True), 40: ("MS-011-AC", 52.07, True)}

def make_cyl_obj(name, r, z0, z1, x, y, N=40):
    b = B(); lathe(b, [(0, z0), (r, z0), (r, z1), (0, z1)], N, 'epoxy',
                   xf=lambda rr, th, h: (x + rr * math.cos(th), y + rr * math.sin(th), h))
    bm = b.bm; me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o

def build_dip(n):
    var, D, wide = DIPS[n]
    E1 = 13.97 if wide else 6.35; eA = 15.24 if wide else 7.62
    A1 = 0.51; A2 = 3.81 if wide else 3.30; ztop = A1 + A2
    zp = A1 + 1.15                         # parting line / lead exit height
    b2 = 1.27 if wide else 1.52; bw = 0.46; c = 0.25; L = 3.30
    # --- body (with mould draft) as temp object, then boolean notch + pin-1 dimple
    tb = B(); rc = 0.35
    loft(tb, [ring(rrect(E1 - 0.20, D - 0.20, rc, 3), A1),
              ring(rrect(E1, D, rc, 3), zp - 0.08),
              ring(rrect(E1, D, rc, 3), zp + 0.08),
              ring(rrect(E1 - 0.24, D - 0.24, rc, 3), ztop - 0.12),
              ring(rrect(E1 - 0.40, D - 0.40, rc * 0.6, 3), ztop)], 'epoxy')
    me = bpy.data.meshes.new("dipbody"); tb.bm.to_mesh(me); tb.bm.free()
    body = bpy.data.objects.new("dipbody", me); bpy.context.scene.collection.objects.link(body)
    notch = make_cyl_obj("notch", 0.80, zp + 0.25, ztop + 1, 0, D / 2)
    dimple = make_cyl_obj("dimple", 0.50, ztop - 0.10, ztop + 1, -E1 / 2 + 1.25, D / 2 - 1.60)
    for cobj in (notch, dimple):
        md = body.modifiers.new("b", "BOOLEAN"); md.operation = 'DIFFERENCE'; md.object = cobj
        try: md.solver = 'EXACT'
        except Exception: pass
    dg = bpy.context.evaluated_depsgraph_get()
    bme = bpy.data.meshes.new_from_object(body.evaluated_get(dg))
    b = B()
    vm = [b.v(v.co) for v in bme.vertices]
    for p in bme.polygons: b.face([vm[i] for i in p.vertices], 'epoxy')
    for o in (body, notch, dimple): bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.meshes.remove(bme)
    # --- leads
    half = n // 2
    for side in (-1, 1):
        for i in range(half):
            y = (i - (half - 1) / 2) * 2.54
            xv = side * eA / 2; xin = side * (E1 / 2 - 0.6); rb = 0.30
            pts = [(xin, y, zp), (xv - side * rb, y, zp)]
            for k in range(1, 5):
                a = math.radians(90 * k / 4)
                pts.append((xv - side * rb + side * rb * math.sin(a), y, zp - rb + rb * math.cos(a)))
            pts += [(xv, y, 0.35), (xv, y, 0.0), (xv, y, -0.35), (xv, y, -L + 0.35), (xv, y, -L)]
            ws = [b2] * 6 + [b2, b2, bw, bw, 0.28]
            sweep(b, pts, ws, c, (0, 1, 0), 'tin')
    o, nm = b.finish(f"PDIP{n}")
    info = dict(var=var, D=D, E1=E1, eA=eA, A=ztop, A1=A1, A2=A2, b=bw, b2=b2, c=c, L=L, wide=wide)
    return o, nm, info

def dip_entry(n, info, slug, tris):
    w = "600 mil" if info['wide'] else "300 mil"
    return {"slug": slug, "name": f"DIP-{n} ({w}) plastic dual in-line package",
        "family": FAM, "standard": f"JEDEC {info['var']} (PDIP, {w} row spacing)", "category": "Electronics",
        "key": f"{n} leads · 2.54 mm pitch · {info['eA']:.2f} mm rows · body {info['D']:.2f} × {info['E1']:.2f} mm",
        "keywords": f"dip{n} pdip-{n} dil ic chip through-hole {w} jedec {info['var'].lower()} breadboard",
        "summary": f"Generic {n}-pin plastic DIP integrated-circuit package at JEDEC {info['var']} nominal size: black epoxy body with mould draft, "
                   "pin-1 end notch and dimple, and tin-plated leads with the wide shoulder stopping at the seating plane and 0.46 mm tips for 2.54 mm holes. No markings.",
        "specs": [["Leads", f"{n} (2 rows of {n//2})"], ["Pitch e", "2.54 mm (0.100\")"], ["Row spacing eA", f"{info['eA']:.2f} mm"],
                  ["Body length D", f"{info['D']:.2f} mm"], ["Body width E1", f"{info['E1']:.2f} mm"],
                  ["Body thickness A2", f"{info['A2']:.2f} mm"], ["Seated height A", f"{info['A']:.2f} mm (max 5.33/6.35)"],
                  ["Lead width b / shoulder b2", f"{info['b']} / {info['b2']} mm"], ["Lead thickness c", f"{info['c']} mm"],
                  ["Lead length below seating plane L", f"{info['L']} mm"], ["Origin", "Seating plane (PCB top), body centre"]],
        "tris": tris, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "25deg 60deg auto",
        "sources": S['ms011'] if info['wide'] else S['ms001'],
        "reference": f"JEDEC {info['var']} limits as tabulated in Renesas/Intersil E-series outlines; nominal values chosen inside min–max."}

# ---------------------------------------------------------------- TO-220AB
def build_to220():
    b = B()
    W = 10.16; Hb = 9.05; A = 4.45; tt = 1.27; zb = 2.80; Ht = 6.35
    yback = A / 2; ytab0 = yback - tt; yfront = -A / 2
    # moulded body (front of tab), chamfered front-top edge
    def rr(z, yf): return ring(rrect(W, ytab0 + 0.05 - yf, 0.25, 1, cx=0, cy=(ytab0 + 0.05 + yf) / 2), z)
    loft(b, [rr(zb, yfront + 0.08), rr(zb + 0.3, yfront), rr(zb + Hb - 0.6, yfront), rr(zb + Hb, yfront + 0.6)], 'epoxy')
    # metal tab: full-height back plate with mounting hole
    tab_with_hole(b, 10.0, zb, zb + Hb + Ht, ytab0, yback, zb + Hb + Ht - 2.80, 3.70 / 2, 'tab')
    # leads: 0.81 wide x 0.46 thick, 1.27 shoulder for 2.8 mm below body
    ylead = yback - 2.40
    for i in (-1, 0, 1):
        x = i * 2.54
        pts = [(x, ylead, zb + 1.2), (x, ylead, zb), (x, ylead, 0.35), (x, ylead, 0.0), (x, ylead, -0.4),
               (x, ylead, -10.7 + 0.3), (x, ylead, -10.7)]
        sweep(b, pts, [1.27, 1.27, 1.27, 1.27, 0.81, 0.81, 0.5], 0.46, (1, 0, 0), 'tin')
    o, nm = b.finish("TO220AB")
    slug = "elec-to220ab"
    e = {"slug": slug, "name": "TO-220AB power package (3-lead)", "family": FAM, "standard": "JEDEC TO-220AB",
         "category": "Electronics", "key": "10.16 mm wide · 1.27 mm tab · Ø3.7 mm hole · 2.54 mm pitch",
         "keywords": "to-220 to220 to-220ab regulator mosfet transistor power package heatsink tab",
         "summary": "Generic TO-220AB through-hole power package (regulators, MOSFETs, triacs): black moulded body, nickel-plated copper tab with Ø3.7 mm mounting hole, "
                    "and three tin-plated leads with 1.27 mm shoulders at 2.54 mm pitch. No markings.",
         "specs": [["Body width", "10.16 mm"], ["Body height (moulded)", "9.05 mm"], ["Overall height body + tab", "15.4 mm"],
                   ["Seated thickness A", "4.45 mm"], ["Tab thickness", "1.27 mm"], ["Mounting hole", "Ø3.70 mm, 2.80 mm from tab top"],
                   ["Leads", "0.81 × 0.46 mm, shoulder 1.27 mm × 2.8 mm"], ["Pitch", "2.54 mm"], ["Lead length from body", "13.5 mm"],
                   ["Origin", "Seating plane at end of lead shoulders"]],
         "tris": 0, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "-25deg 75deg auto",
         "sources": S['to220'], "reference": "TO-220AB limits from NXP SOT78B (A 4.1–4.5, D 15.2–15.8, E 9.7–10.3) and MCC TO-220AB table; nominal values used."}
    return o, nm, e, dict(elev=18, azim=-32)

# ---------------------------------------------------------------- TO-92
def build_to92():
    b = B()
    R = 2.25; flat = 1.25; H = 4.50; N = 64
    def dring(z, inset=0.0):
        pts = []
        for j in range(N):
            th = 2 * math.pi * j / N
            x = (R - inset) * math.cos(th); y = (R - inset) * math.sin(th)
            y = min(y, flat - inset)
            pts.append((x, y, z))
        return pts
    loft(b, [dring(0.0, 0.12), dring(0.12), dring(H - 0.25), dring(H, 0.25)], 'epoxy')
    for i in (-1, 0, 1):
        x = i * 1.27
        sweep(b, [(x, -0.25, 1.2), (x, -0.25, 0.0), (x, -0.25, -14.0 + 0.25), (x, -0.25, -14.0)],
              [0.45, 0.45, 0.45, 0.30], 0.38, (1, 0, 0), 'tin')
    o, nm = b.finish("TO92")
    slug = "elec-to92"
    e = {"slug": slug, "name": "TO-92 small-signal package (3-lead)", "family": FAM, "standard": "JEDEC TO-92 (TO-226AA)",
         "category": "Electronics", "key": "4.5 × 3.5 × 4.5 mm body · 1.27 mm pitch · 0.45 mm leads",
         "keywords": "to-92 to92 transistor bjt 2n3904 regulator 78l05 small signal package",
         "summary": "Generic TO-92 package used for small transistors and regulators: black epoxy D-shaped body with flat marking face, three straight tin-plated leads in line at 1.27 mm pitch. No markings.",
         "specs": [["Body width (round)", "4.50 mm"], ["Body depth (flat to back)", "3.50 mm"], ["Body height", "4.50 mm"],
                   ["Lead section", "0.45 × 0.38 mm"], ["Pitch", "1.27 mm (2.54 mm outer-to-outer)"], ["Lead length", "14.0 mm (min 12.7)"],
                   ["Origin", "Underside of body"]],
         "tris": 0, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "-30deg 75deg auto",
         "sources": S['to92'], "reference": "MCC TO-92 table: A/B 4.30–4.70, E 3.30–3.70, D 0.38–0.55, C ≥ 12.70, lead span 2.42–2.67 mm."}
    return o, nm, e, dict(elev=18, azim=-30)

# ---------------------------------------------------------------- axial parts
def axial_xf(zc):
    return lambda r, th, h: (h, r * math.cos(th), zc + r * math.sin(th))

def build_do41():
    b = B(); Rb = 1.30; Lb = 5.00; e = 0.30; zc = Rb; N = 48
    xs = [-Lb/2, -Lb/2 + 0.3, -Lb/2 + 1.1, Lb/2 - e, Lb/2]
    prof = [(0.43, -Lb/2), (Rb - e, -Lb/2), (Rb, -Lb/2 + e), (Rb, -Lb/2 + 1.1), (Rb, Lb/2 - e), (Rb - e, Lb/2), (0.43, Lb/2)]
    lathe(b, prof, N, 'epoxy', xf=axial_xf(zc), segkey=lambda k: 'band' if k in (1, 2) else 'epoxy')
    Ll = 27.0
    lathe(b, [(0, -Lb/2 - Ll), (0.40, -Lb/2 - Ll), (0.40, Lb/2 + Ll), (0, Lb/2 + Ll)], 24, 'tin', xf=axial_xf(zc))
    o, nm = b.finish("DO41")
    slug = "elec-do41-diode"
    en = {"slug": slug, "name": "DO-41 axial rectifier diode", "family": FAM, "standard": "JEDEC DO-204AL (DO-41)",
          "category": "Electronics", "key": "Ø2.6 × 5.0 mm body · Ø0.8 mm leads × 27 mm",
          "keywords": "do-41 do41 diode 1n4001 1n4007 rectifier axial cathode band",
          "summary": "Generic DO-41 axial-lead diode package (the 1N400x size): black epoxy body with grey cathode band, straight tin-plated copper leads as supplied on tape. No markings.",
          "specs": [["Body diameter", "2.60 mm (2.00–2.70)"], ["Body length", "5.00 mm (4.10–5.20)"], ["Lead diameter", "0.80 mm (0.71–0.86)"],
                    ["Lead length each side", "27 mm (min 25.4)"], ["Polarity", "Band = cathode"], ["Origin", "Body centre, resting on bench"]],
          "tris": 0, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "0deg 70deg auto",
          "sources": S['do41'], "reference": "onsemi Case 59-10 (DO-41): body 4.10–5.20 × Ø2.00–2.70, leads Ø0.71–0.86, K ≥ 25.40 mm."}
    return o, nm, en, dict(elev=30, azim=-20)

RES = {"10k": (("c_brown", "c_black", "c_orange"), "brown–black–orange–gold", "10 kΩ"),
       "1k":  (("c_brown", "c_black", "c_red"), "brown–black–red–gold", "1 kΩ"),
       "220r": (("c_red", "c_red", "c_brown"), "red–red–brown–gold", "220 Ω")}

def build_resistor(val):
    cols, code, label = RES[val]
    b = B(); L = 6.3; Rc = 1.20; Rm = 1.08; zc = Rc; N = 48
    def r_of(x):
        u = abs(x);
        if u > L/2 - 0.35:   # rounded end
            t = (u - (L/2 - 0.35)) / 0.35
            return max(0.35, Rc * math.sqrt(max(0.0, 1 - t * t)))
        if u > L/2 - 1.6: return Rc
        if u > L/2 - 2.0:
            t = (L/2 - 1.6 - u) / 0.4; t = t * t * (3 - 2 * t); return Rc + (Rm - Rc) * t
        return Rm
    bands = [(-L/2 + 0.55, -L/2 + 1.05, cols[0]), (-L/2 + 1.55, -L/2 + 2.0, cols[1]),
             (-L/2 + 2.45, -L/2 + 2.9, cols[2]), (L/2 - 1.25, L/2 - 0.75, "c_gold")]
    xs = set([-L/2 + 0.001, L/2 - 0.001])
    k = -L/2
    while k < L/2: xs.add(round(k, 4)); k += 0.07
    for (a, c_, _) in bands: xs.add(a); xs.add(c_)
    xs = sorted(x for x in xs if -L/2 <= x <= L/2)
    prof = [(0.0, xs[0])] + [(r_of(x), x) for x in xs] + [(0.0, xs[-1])]
    def segkey(kk):
        if kk == 0 or kk >= len(prof) - 2: return 'tan'
        xm = (prof[kk][1] + prof[kk + 1][1]) / 2
        for (a, c_, col) in bands:
            if a <= xm <= c_: return col
        return 'tan'
    lathe(b, prof, N, 'tan', xf=axial_xf(zc), segkey=segkey)
    Ll = 28.0
    lathe(b, [(0, -L/2 - Ll), (0.275, -L/2 - Ll), (0.275, L/2 + Ll), (0, L/2 + Ll)], 20, 'tin', xf=axial_xf(zc))
    o, nm = b.finish("RES_" + val)
    slug = f"elec-resistor-quarter-watt-{val}"
    en = {"slug": slug, "name": f"1/4 W axial resistor, {label}", "family": FAM, "standard": "Carbon film 1/4 W (CFR-25 size), IEC 60062 colour code",
          "category": "Electronics", "key": f"Ø2.4 × 6.3 mm body · Ø0.55 mm leads · {code}",
          "keywords": f"resistor 1/4w quarter watt axial carbon film {label} {val} colour code bands",
          "summary": f"Generic 1/4 W carbon-film axial resistor with dog-bone body, tan lacquer coating and the standard 4-band colour code for {label} ±5% ({code}); straight tin-plated leads.",
          "specs": [["Value", f"{label} ±5%"], ["Colour bands", code], ["Body length L", "6.3 mm"], ["Body diameter D", "2.4 mm (end caps)"],
                    ["Lead diameter", "0.55 mm"], ["Lead length each side", "28 mm"], ["Origin", "Body centre, resting on bench"]],
          "tris": 0, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "0deg 70deg auto",
          "sources": S['res'], "reference": "Yageo CFR-25: L 6.3±0.5, ØD 2.4±0.2, Ød 0.55±0.05, H 28±2 mm; colour code per IEC 60062."}
    return o, nm, en, dict(elev=30, azim=-20)

# ---------------------------------------------------------------- LEDs
LEDC = {"clear": ("led_clear", "water-clear"), "red": ("led_red", "red-tinted"),
        "green": ("led_green", "green-tinted"), "blue": ("led_blue", "blue-tinted")}

def build_led(size, col):
    key, desc = LEDC[col]
    if size == 5:
        Rl, Rf, tf, H, flat, Lc, La, N = 2.50, 2.92, 1.00, 8.60, 2.62, 25.4, 27.0, 64
        cup_z = 5.0
    else:
        Rl, Rf, tf, H, flat, Lc, La, N = 1.50, 1.90, 0.80, 5.30, 1.72, 25.4, 27.0, 56
        cup_z = 2.9
    b = B()
    zdome = H - Rl
    prof = [(0, 0), (Rf, 0), (Rf, tf), (Rl, tf), (Rl, zdome)]
    for k in range(1, 9):
        a = math.radians(90 * k / 9); prof.append((Rl * math.cos(a), zdome + Rl * math.sin(a)))
    prof.append((0, H))
    lathe(b, prof, N, key, post=lambda p: (max(p[0], -flat) if p[2] <= tf + 1e-6 else p[0], p[1], p[2]))
    s = 0.50; xc = -1.27; xa = 1.27
    # cathode (flat side, -x): lead + anvil with reflector cup; anode: lead + post
    sq_pin(b, xc, 0, [(s, -Lc), (s, cup_z - 1.6)], 'tin')
    anv_w = 1.9 if size == 5 else 1.1
    box(b, xc - 0.25, xc - 0.25 + anv_w, -0.25, 0.25, cup_z - 1.7, cup_z - 0.25, 'tin')
    cx = xc - 0.25 + anv_w - 0.55 if size == 5 else xc + 0.6
    rcup = 0.55 if size == 5 else 0.40
    lathe(b, [(0, cup_z - 0.45), (rcup * 0.6, cup_z - 0.45), (rcup, cup_z), (rcup * 0.75, cup_z), (0, cup_z - 0.25)], 24, 'tin',
          xf=lambda r, th, h: (cx + r * math.cos(th), r * math.sin(th), h))
    box(b, cx - 0.13, cx + 0.13, -0.13, 0.13, cup_z - 0.27, cup_z - 0.12, 'die')
    sq_pin(b, xa, 0, [(s, -La), (s, cup_z - 1.4)], 'tin')
    box(b, xa - 0.45, xa + 0.25, -0.25, 0.25, cup_z - 1.6, cup_z - 0.5, 'tin')
    # gold-free bond wire (shown as fine tin-colour wire) die -> anode post
    wp = []
    for k in range(9):
        t = k / 8
        x = cx + (xa - 0.15 - cx) * t; z = (cup_z - 0.12) + 0.6 * math.sin(math.pi * t) - (0.38 * t)
        wp.append((x, 0, z))
    sweep(b, wp, [0.05] * 9, 0.05, (0, 1, 0), 'tin')
    o, nm = b.finish(f"LED{size}_{col}")
    slug = f"elec-led-{size}mm-{col}"
    tname = "T-1¾" if size == 5 else "T-1"
    en = {"slug": slug, "name": f"{size} mm ({tname}) round LED, {col}", "family": FAM, "standard": f"{tname} {size} mm through-hole lamp (typical datasheet outline)",
          "category": "Electronics",
          "key": f"Ø{2*Rl:.1f} lens · Ø{2*Rf:.1f} flange · {H} mm tall · 2.54 mm leads",
          "keywords": f"led {size}mm {tname} round lamp {col} indicator through-hole diode anode cathode",
          "summary": f"Generic {size} mm domed through-hole LED in {desc} epoxy. Modelled with the flange flat on the cathode side, the internal lead frame (cathode anvil with reflector cup, die, bond wire, anode post) "
                     "and the long anode / short cathode leads.",
          "specs": [["Lens diameter", f"{2*Rl:.2f} mm"], ["Flange diameter", f"{2*Rf:.2f} mm"], ["Flange thickness", f"{tf:.2f} mm"],
                    ["Height (flange base to dome)", f"{H:.2f} mm"], ["Lead section", "0.50 mm square"], ["Lead spacing", "2.54 mm"],
                    ["Anode / cathode lead", f"{La} / {Lc} mm (anode longer)"], ["Cathode mark", "Flat on flange + short lead"],
                    ["Origin", "Underside of flange (PCB surface when seated)"]],
          "tris": 0, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "-30deg 70deg auto",
          "sources": S['led5'] if size == 5 else S['led3'],
          "reference": ("5 mm drawings: lens Ø4.83–5.08, flange Ø5.84, height 8.43–8.81, leads 0.46–0.64, 2.54 spacing, ≥25.1 mm."
                        if size == 5 else "3 mm (T-1): lens Ø3.0, dome length ≈4.6 mm, 0.5 mm square leads at 2.54 mm, 25.4 mm leads; flange Ø3.8 typical.")}
    return o, nm, en, dict(elev=16, azim=-35)

# ---------------------------------------------------------------- tactile switch
def build_tact(Hs):
    b = B(); S6 = 6.0; zb = 3.20; zc = 3.45
    loft(b, [ring(rrect(S6 - 0.1, S6 - 0.1, 0.25, 2), 0.0), ring(rrect(S6, S6, 0.25, 2), 0.15), ring(rrect(S6, S6, 0.25, 2), zb)], 'epoxy')
    loft(b, [ring(rrect(S6, S6, 0.2, 2), zb), ring(rrect(S6, S6, 0.2, 2), zc)], 'steel')
    for sy in (-1, 1):       # cover clips folded down over the plastic base
        y0, y1 = (S6/2 - 0.05, S6/2 + 0.22) if sy > 0 else (-S6/2 - 0.22, -S6/2 + 0.05)
        box(b, -0.75, 0.75, y0, y1, 1.6, zc, 'steel')
    ra = 1.75
    lathe(b, [(0, zb), (ra, zb), (ra, Hs - 0.15), (ra - 0.15, Hs), (0, Hs)], 48, 'actblk')
    for sx in (-1, 1):
        for sy in (-1, 1):
            x = sx * 3.25; y = sy * 2.25; rb = 0.25
            pts = [(sx * 2.4, y, 0.55), (x - sx * rb, y, 0.55)]
            for k in range(1, 4):
                a = math.radians(90 * k / 3); pts.append((x - sx * rb + sx * rb * math.sin(a), y, 0.55 - rb + rb * math.cos(a)))
            pts += [(x, y, -0.8), (x + sx * 0.22, y, -1.6), (x, y, -2.4), (x, y, -3.2), (x, y, -3.5)]
            sweep(b, pts, [0.7] * 9 + [0.7, 0.4], 0.3, (0, 1, 0), 'tin')
    o, nm = b.finish(f"TACT6x6_{Hs}")
    slug = f"elec-tact-switch-6x6-h{str(Hs).replace('.', '_')}"
    en = {"slug": slug, "name": f"6 × 6 mm tactile push switch, {Hs} mm tall", "family": FAM, "standard": "6×6 mm THT tactile switch (PTS645-type outline)",
          "category": "Electronics", "key": f"6.0 × 6.0 mm · H {Hs} mm · Ø3.5 actuator · 6.5 × 4.5 mm pins",
          "keywords": f"tactile switch tact button pushbutton 6x6 {Hs}mm momentary breadboard arduino through-hole",
          "summary": f"Generic 6×6 mm through-hole momentary tactile switch, {Hs} mm overall height: black plastic base, stamped steel cover plate with side clips, "
                     "Ø3.5 mm round actuator and four tin-plated snap-in terminals on a 6.5 × 4.5 mm grid.",
          "specs": [["Body", "6.0 × 6.0 mm"], ["Overall height", f"{Hs} mm"], ["Base + cover height", "3.45 mm"], ["Actuator", "Ø3.5 mm round"],
                    ["Terminal grid", "6.5 × 4.5 mm (Ø1.0 mm PCB holes)"], ["Terminal section", "0.7 × 0.3 mm"], ["Terminal length below base", "3.5 mm"],
                    ["Origin", "Seating plane (underside of base)"]],
          "tris": 0, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "-30deg 60deg auto",
          "sources": S['tact'], "reference": "PTS645: 6×6 mm, heights 4.3/5.0/7.0/9.5 mm, Ø3.5 actuator, 6.5×4.5 mm hole pattern; terminal size typical."}
    return o, nm, en, dict(elev=26, azim=-35)

# ---------------------------------------------------------------- pin headers
def build_header(rows, n):
    b = B(); p = 2.54; L = n * p; Wd = rows * p - 0.04; Hp = 2.50
    nd = 0.18; nw = 0.16
    pts = []
    # bottom side (y=-Wd/2) left->right with V notches at interior cell boundaries
    pts.append((-L/2, -Wd/2))
    for i in range(1, n):
        x = -L/2 + i * p
        pts += [(x - nw, -Wd/2), (x, -Wd/2 + nd), (x + nw, -Wd/2)]
    pts.append((L/2, -Wd/2)); pts.append((L/2, Wd/2))
    for i in range(n - 1, 0, -1):
        x = -L/2 + i * p
        pts += [(x + nw, Wd/2), (x, Wd/2 - nd), (x - nw, Wd/2)]
    pts.append((-L/2, Wd/2))
    loft(b, [ring(pts, 0.0), ring(pts, Hp)], 'pbt')
    for r in range(rows):
        y = (r - (rows - 1) / 2) * p
        for i in range(n):
            x = -L/2 + (i + 0.5) * p
            sq_pin(b, x, y, [(0.30, -3.00), (0.64, -2.55), (0.64, Hp + 6.10 - 0.45), (0.30, Hp + 6.10)], 'tin')
    o, nm = b.finish(f"HDR{rows}x{n}")
    slug = f"elec-header-{rows}x{n:02d}"
    en = {"slug": slug, "name": f"2.54 mm male pin header, {rows}×{n}", "family": FAM, "standard": "0.100\" (2.54 mm) pitch straight pin header, 0.64 mm square posts",
          "category": "Electronics", "key": f"{rows}×{n} pins · 2.54 mm pitch · 11.6 mm pins · 2.5 mm insulator",
          "keywords": f"pin header male {rows}x{n} 2.54mm 0.1 inch breakaway dupont arduino raspberry pi gpio breadboard",
          "summary": f"Generic straight break-away male pin header, {rows} row{'s' if rows > 1 else ''} of {n}: black PBT insulator with V break notches, "
                     "tin-plated 0.64 mm square pins with chamfered tips.",
          "specs": [["Positions", f"{rows * n} ({rows}×{n})"], ["Pitch", "2.54 mm"], ["Pin section", "0.64 mm square"],
                    ["Mating length (above insulator)", "6.10 mm"], ["Insulator height", "2.50 mm"], ["Tail length", "3.00 mm"],
                    ["Overall pin length", "11.60 mm"], ["Insulator length", f"{L:.2f} mm"], ["Origin", "PCB surface (underside of insulator)"]],
          "tris": 0, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "-25deg 65deg auto",
          "sources": S['hdr'], "reference": "Digi-Key header parametrics: mating 6.10, insulator 2.50, post 3.00, overall 11.60 mm, 2.54 mm pitch, square contact."}
    return o, nm, en, dict(elev=28, azim=-30)

# ---------------------------------------------------------------- 830 breadboard
def build_breadboard():
    b = B()
    Lx, Wy, Hz = 165.1, 54.6, 8.5; p = 2.54; hs = 0.55; depth = 3.0; gw = 1.5; gdep = 3.0
    cols = [(c - 31) * p for c in range(63)]
    term_rows = [-(3.81 + k * p) for k in range(5)] + [(3.81 + k * p) for k in range(5)]
    rail_rows = [-22.86, -20.32, 20.32, 22.86]
    rail_cols = set(2 + g * 6 + i for g in range(10) for i in range(5))
    stripes = [(-25.45, -24.65, 'redink'), (-18.25, -17.45, 'blueink'), (17.45, 18.25, 'blueink'), (24.65, 25.45, 'redink')]
    xs = sorted(set([-Lx/2, Lx/2] + [x + s for x in cols for s in (-hs, hs)]))
    ys = sorted(set([-Wy/2, Wy/2, -gw, gw] + [y + s for y in term_rows + rail_rows for s in (-hs, hs)] +
                    [a for (a, c, _) in stripes] + [c for (a, c, _) in stripes]))
    nx, ny = len(xs), len(ys)
    V = [[b.v((xs[i], ys[k], Hz)) for k in range(ny)] for i in range(nx)]
    colidx = {}
    for ci, x in enumerate(cols): colidx[round(x, 3)] = ci
    nholes = 0
    for i in range(nx - 1):
        xm = (xs[i] + xs[i + 1]) / 2
        ci = None
        for cc, x in enumerate(cols):
            if abs(xm - x) < hs: ci = cc; break
        for k in range(ny - 1):
            ym = (ys[k] + ys[k + 1]) / 2
            q = (V[i][k], V[i + 1][k], V[i + 1][k + 1], V[i][k + 1])
            hole = False
            if ci is not None:
                if any(abs(ym - y) < hs for y in term_rows): hole = True
                elif any(abs(ym - y) < hs for y in rail_rows) and ci in rail_cols: hole = True
            groove = abs(ym) < gw and 0 < i < nx - 2
            if hole:
                nholes += 1
                bot = [b.v((v.co.x, v.co.y, Hz - depth)) for v in q]
                for j in range(4):
                    b.face((q[j], q[(j + 1) % 4], bot[(j + 1) % 4], bot[j]), 'hole')
                b.face(list(reversed(bot)), 'hole')
            elif groove:
                continue
            else:
                key = 'abs'
                for (a, c, sk) in stripes:
                    if a <= ym <= c: key = sk
                b.face(q, key)
    # centre groove (between column x-lines 1 .. nx-2)
    kl = ys.index(-gw); kh = ys.index(gw)
    lo = [b.v((xs[i], -gw, Hz - gdep)) for i in range(1, nx - 1)]
    hi = [b.v((xs[i], gw, Hz - gdep)) for i in range(1, nx - 1)]
    for m in range(len(lo) - 1):
        i = m + 1
        b.face((V[i][kl], V[i + 1][kl], lo[m + 1], lo[m]), 'abs')
        b.face((V[i + 1][kh], V[i][kh], hi[m], hi[m + 1]), 'abs')
        b.face((lo[m], lo[m + 1], hi[m + 1], hi[m]), 'abs')
    b.face((V[1][kl], lo[0], hi[0], V[1][kh]), 'abs')
    b.face((V[nx - 2][kh], hi[-1], lo[-1], V[nx - 2][kl]), 'abs')
    # sides + bottom
    per = [V[i][0] for i in range(nx)] + [V[nx - 1][k] for k in range(1, ny)] + \
          [V[i][ny - 1] for i in range(nx - 2, -1, -1)] + [V[0][k] for k in range(ny - 2, 0, -1)]
    botp = [b.v((v.co.x, v.co.y, 0.0)) for v in per]
    n = len(per)
    for j in range(n):
        b.face((per[j], botp[j], botp[(j + 1) % n], per[(j + 1) % n]), 'abs')
    b.face(list(reversed(botp)), 'abs')
    o, nm = b.finish("Breadboard830")
    slug = "elec-breadboard-830"
    en = {"slug": slug, "name": "830 tie-point solderless breadboard", "family": FAM, "standard": "Full-size 830-point solderless breadboard (common outline)",
          "category": "Electronics", "key": "165.1 × 54.6 × 8.5 mm · 2.54 mm grid · 630 + 200 tie points",
          "keywords": "breadboard solderless 830 tie point full size prototyping protoboard power rail arduino",
          "summary": "Generic full-size solderless breadboard: 63 columns × 2 banks of 5 contacts (a–e, f–j) either side of a 7.62 mm-centred DIP channel, "
                     "plus two split-free power rail pairs (50 holes each, groups of 5) marked by red/blue lines. White ABS, contact holes modelled as blind square entries. No printing or brands.",
          "specs": [["Size", "165.1 × 54.6 × 8.5 mm"], ["Tie points", f"830 ({nholes} modelled holes)"], ["Terminal strips", "63 × (5 + 5)"],
                    ["Power rails", "4 × 50 holes (groups of 5)"], ["Hole pitch", "2.54 mm"], ["Row e to row f", "7.62 mm (0.3\") for DIPs"],
                    ["Origin", "Underside of board"]],
          "tris": 0, "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "-20deg 45deg auto",
          "sources": S['bb'], "reference": "Arrow BB830 165.1 × 54.6 × 8.5 mm; SparkFun: 830 points, 63 rows, 10 columns, 2 power buses, 0.1\" pitch, 0.3\" gap."}
    return o, nm, en, dict(elev=42, azim=-25)

# ---------------------------------------------------------------- run
def jobs():
    J = []
    for n in DIPS: J.append((f"elec-pdip-{n}", lambda n=n: build_dip(n)))
    J.append(("elec-to220ab", build_to220)); J.append(("elec-to92", build_to92)); J.append(("elec-do41-diode", build_do41))
    for v in RES: J.append((f"elec-resistor-quarter-watt-{v}", lambda v=v: build_resistor(v)))
    for s in (3, 5):
        for c in LEDC: J.append((f"elec-led-{s}mm-{c}", lambda s=s, c=c: build_led(s, c)))
    for h in (4.3, 5.0, 7.0, 9.5): J.append((f"elec-tact-switch-6x6-h{str(h).replace('.', '_')}", lambda h=h: build_tact(h)))
    for n in list(range(2, 11)) + [40]: J.append((f"elec-header-1x{n:02d}", lambda n=n: build_header(1, n)))
    J.append(("elec-header-2x20", lambda: build_header(2, 20)))
    J.append(("elec-breadboard-830", build_breadboard))
    return J

def main():
    t0 = time.time(); entries = []; errors = []; report = []
    only = set(s for s in ONLY.split(",") if s)
    for slug, fn in jobs():
        if only and slug not in only: continue
        try:
            G['clear_scene_objects']()
            r = fn()
            if len(r) == 3:   # dip
                o, nm, info = r; n = int(slug.split("-")[-1])
                e = dip_entry(n, info, slug, 0); view = dict(elev=30, azim=-35)
            else:
                o, nm, e, view = r
            e['tris'] = G['tri_count'](o)
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="upright", **view)
            entries.append(e); report.append([slug, e['tris'], nm])
            print("OK", slug, e['tris'], "nonmanifold", nm, flush=True)
        except Exception:
            errors.append([slug, traceback.format_exc()]); print("FAIL", slug, traceback.format_exc(), flush=True)
    if not only:
        G['save_catalog'](NAME, entries)
    else:
        G['save_catalog'](NAME + "_test", entries)
    G['mark_done'](NAME, {"secs": round(time.time() - t0, 1), "count": len(entries), "report": report, "errors": errors})

try:
    main()
except Exception:
    G['mark_done'](NAME, {"fatal": traceback.format_exc()})
