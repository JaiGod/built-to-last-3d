"""Built to Last -- Automotive family (prefix auto-).
Passenger tyres on a plain 5-spoke 5x114.3 wheel, ISO 8820-3 blade fuses, ISO mini relay,
M14x1.25 spark plug, M12x1.5 conical lug nut.  Run in background Blender:
  blender -b generators/studio.blend --python generators/auto.py
"""
import bpy, os, sys, math, json, bmesh, traceback
from mathutils import Vector, Matrix
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
NAME = "auto"
MM = 0.001
material = G['material']

# ---------------------------------------------------------------- sources
SRC = {
 "etrto_formula": {"label": "UK legislation.gov.uk -- Directive 92/23/EEC Annex II 6.1 (tyre outer diameter D = d + 2H, H = S1 x Ra/100)",
                   "url": "https://legislation.gov.uk/eudr/1992/23/annex/II/2006-01-01"},
 "eu_tables": {"label": "Directive 92/23/EEC Annex II Appendix 5 (measuring rim / diameter / section width tables)",
               "url": "https://legislation.gov.uk/eudr/1992/23/annex/II/appendix/5/2006-01-01"},
 "tr_rim": {"label": "Tire Rack -- What is the measuring rim width for a tire?",
            "url": "https://www.tirerack.com/upgrade-garage/what-is-the-measuring-rim-width-for-a-tire"},
 "ct_lx25": {"label": "Continental CrossContact LX25 size specs (measuring rim in brackets)",
             "url": "https://continentaltire.com/tires/crosscontact-lx25/specs"},
 "ct_dws": {"label": "Continental ExtremeContact DWS06 Plus size specs (measuring rim in brackets)",
            "url": "https://continentaltire.com/tires/extremecontact-dws06-plus/specs"},
 "ct_at": {"label": "Continental TerrainContact AT size specs (measuring rim in brackets)",
           "url": "https://continentaltire.com/tires/terraincontact-at/specs"},
 "ts_195": {"label": "tiresize.com -- 195/65R15 spec (measured rim 6\")",
            "url": "https://tiresize.com/tires/Continental/TrueContact-Tour-195-65R15.htm"},
 "ts_265": {"label": "tiresize.com -- 265/70R17 spec (measured rim 8\")",
            "url": "https://tiresize.com/tires/Continental/TerrainContact-HT-265-70R17.htm"},
 "fuse_wiki": {"label": "Wikipedia -- Automotive fuse (blade fuse outline dimensions and colour code)",
               "url": "https://en.wikipedia.org/wiki/Automotive_fuse"},
 "relay_rs": {"label": "RS Components 690-0798 -- Mini ISO plug-in relay 25.9 x 25.9 x 24.9 mm",
              "url": "https://uk.rs-online.com/web/p/automotive-relays/6900798"},
 "relay_hella": {"label": "Mini relay 5-pin change-over -- terminal numbers 30/85/86/87/87a",
                 "url": "https://hella.co.nz/en/products/relays-flashers/mini-relays-changeover/12v-5-pin-change-over-mini-relay-3020a.html"},
 "relay_tab": {"label": "Mini relay data sheet -- 6.3 x 0.8 mm tabs to ISO 8092",
               "url": "https://myhellalights.com/wp-content/uploads/2021/06/933332081-Data-Sheet.pdf"},
 "iso1919": {"label": "ISO 1919:1998 preview -- M14x1.25 flat-seat spark plugs (19 mm long reach, insulator 12.2 mm max, gasket 1.3-2 mm)",
             "url": "https://cdn.standards.iteh.ai/samples/24581/b4d5e41bd4774fe0a5e4cfb4b180dae1/ISO-1919-1998.pdf"},
 "plug_cat": {"label": "Spark plug catalogue entry -- M14x1.25, 19 mm reach, 16 mm hex, 75.6 mm long, 1.1 mm gap",
              "url": "https://ap-ecat.boschaftermarket.com/MY/en_MY/products/0242229660"},
 "lug": {"label": "Lawson Products -- M12-1.50 capped wheel nut, 19 mm hex, 32.1 mm, 60 deg conical seat",
         "url": "https://www.lawsonproducts.com/products/m12-1-50-capped-wheel-nut-1636098"},
}

# ---------------------------------------------------------------- materials
def mat_rubber(): return material("TyreRubber", (0.018, 0.018, 0.02), 0.0, 0.82)
def mat_alloy(): return material("WheelSilverPaint", (0.62, 0.63, 0.65), 0.75, 0.32)
def mat_zinc(): return material("TinPlatedZinc", (0.56, 0.56, 0.54), 1.0, 0.42)
def mat_black_pa(): return material("BlackPA66", (0.03, 0.03, 0.032), 0.0, 0.55)
def mat_nickel(): return material("NickelPlatedSteel", (0.70, 0.69, 0.66), 1.0, 0.28)
def mat_ceramic(): return material("AluminaCeramic", (0.90, 0.90, 0.88), 0.0, 0.22)
def mat_chrome(): return material("ChromeSteel", (0.85, 0.86, 0.88), 1.0, 0.08)

def mat_fuse(name, rgb):
    m = bpy.data.materials.get(name)
    if m: return m
    m = material(name, rgb, 0.0, 0.04)
    b = m.node_tree.nodes["Principled BSDF"]
    for key in ("Transmission Weight", "Transmission"):
        if key in b.inputs:
            b.inputs[key].default_value = 1.0; break
    if "IOR" in b.inputs: b.inputs["IOR"].default_value = 1.49
    return m

# ---------------------------------------------------------------- geometry helpers
def revolve(bm, prof, N, rmod=None, axis="Y"):
    """Closed profile [(u, r)] revolved. axis Y: (u,r,th) -> (r cos th, -u, r sin th); axis Z: (r cos, r sin, u)."""
    M = len(prof); V = []
    for i, (u, r) in enumerate(prof):
        row = []
        for j in range(N):
            th = 2 * math.pi * j / N
            rr = r + (rmod(i, j) if rmod else 0.0)
            if axis == "Y": co = (rr * math.cos(th), -u, rr * math.sin(th))
            else: co = (rr * math.cos(th), rr * math.sin(th), u)
            row.append(bm.verts.new(co))
        V.append(row)
    for i in range(M):
        a, b = V[i], V[(i + 1) % M]
        for j in range(N):
            bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))
    return V

def prism(bm, pts, d0, d1, plane="XZ"):
    """Extrude a simple polygon. plane XZ: pts (x,z), depth along y. plane YZ: pts (y,z), depth along x."""
    def co(p, d):
        return (p[0], d, p[1]) if plane == "XZ" else (d, p[0], p[1])
    A = [bm.verts.new(co(p, d0)) for p in pts]; B = [bm.verts.new(co(p, d1)) for p in pts]
    n = len(pts)
    f0 = bm.faces.new(list(reversed(A))); f1 = bm.faces.new(B)
    for i in range(n):
        bm.faces.new((A[i], A[(i + 1) % n], B[(i + 1) % n], B[i]))
    bmesh.ops.triangulate(bm, faces=[f0, f1])

def rbox(bm, x0, x1, y0, y1, z0, z1, rad, seg=2):
    res = bmesh.ops.create_cube(bm, size=1.0)
    vs = res["verts"]
    for v in vs:
        v.co = Vector(((x0 + x1) / 2 + v.co.x * (x1 - x0), (y0 + y1) / 2 + v.co.y * (y1 - y0), (z0 + z1) / 2 + v.co.z * (z1 - z0)))
    es = list({e for v in vs for e in v.link_edges})
    bmesh.ops.bevel(bm, geom=es + vs, offset=rad, segments=seg, affect='EDGES', profile=0.5, clamp_overlap=True)

def cyl_y(bm, cx, cz, r0, r1, u0, u1, N):
    """Frustum along the wheel axis (y = -u)."""
    A = [bm.verts.new((cx + r0 * math.cos(2 * math.pi * j / N), -u0, cz + r0 * math.sin(2 * math.pi * j / N))) for j in range(N)]
    B = [bm.verts.new((cx + r1 * math.cos(2 * math.pi * j / N), -u1, cz + r1 * math.sin(2 * math.pi * j / N))) for j in range(N)]
    bm.faces.new(A); bm.faces.new(list(reversed(B)))
    for j in range(N):
        bm.faces.new((A[j], B[j], B[(j + 1) % N], A[(j + 1) % N]))

def obj_from_bm(bm, name, mat=None, coll=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(o)
    if mat: me.materials.append(mat)
    return o

def finish_multi(bm, name, mats, scale=MM):
    for v in bm.verts: v.co *= scale
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    for m in mats: me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o

def merge(bm, part, mi):
    for f in part.faces: f.material_index = mi
    me = bpy.data.meshes.new("tmp_merge"); part.to_mesh(me); part.free()
    bm.from_mesh(me); bpy.data.meshes.remove(me)

def nonmanifold(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    n = sum(1 for e in bm.edges if not e.is_manifold); bm.free(); return n

def catmull(pts, sub):
    """Insert `sub` points between consecutive key points (Catmull-Rom through all keys)."""
    out = []
    P = [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = [Vector(x) for x in P[i - 1:i + 3]]
        out.append(tuple(p1))
        for s in range(1, sub + 1):
            t = s / (sub + 1)
            q = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
            out.append(tuple(q))
    out.append(tuple(P[-2]))
    return out

# ---------------------------------------------------------------- tyres + wheel
# size: (width S1 mm, aspect, rim code in, measuring rim in, published OD in, source key)
TYRES = [
    (195, 65, 15, 6.0, 25.0, "ts_195"),
    (205, 55, 16, 6.5, 24.9, "ct_dws"),
    (215, 60, 16, 6.0, None, "eu_tables"),
    (225, 45, 17, 7.5, 25.0, "ct_dws"),
    (225, 65, 17, 6.5, 28.5, "ct_lx25"),
    (235, 45, 18, 8.0, 26.3, "ct_dws"),
    (245, 40, 18, 8.5, 25.7, "ct_dws"),
    (255, 55, 18, 8.0, 29.0, "ct_lx25"),
    (265, 70, 17, 8.0, 31.6, "ts_265"),
    (275, 55, 20, 8.5, 31.9, "ct_at"),
]
PCD = 114.3; CB = 73.1; ET = 40.0

def build_wheel(Wmm, Rbs):
    a = Wmm / 2
    O = [(a + 6.5, Rbs + 15.0), (a + 5.5, Rbs + 17.0), (a + 4.0, Rbs + 17.6), (a + 2.0, Rbs + 16.8), (a + 0.6, Rbs + 14.5),
         (a, Rbs + 12.0), (a, Rbs + 1.5), (a - 1.5, Rbs), (a - 18, Rbs), (a - 20, Rbs + 1.2), (a - 22.5, Rbs + 0.5),
         (a - 26, Rbs - 6), (a - 30, Rbs - 15.5), (a - 32.5, Rbs - 17)]
    I = [(a + 6.5, Rbs - 2.0), (a + 4.5, Rbs - 4.5), (a - 18, Rbs - 4.5), (a - 23, Rbs - 5.5), (a - 28, Rbs - 12), (a - 32.5, Rbs - 21.5)]
    prof = O + [(-u, r) for (u, r) in reversed(O)] + [(-u, r) for (u, r) in I] + list(reversed(I))
    coll = bpy.data.collections.new("tmp_ops"); bpy.context.scene.collection.children.link(coll)
    bm = bmesh.new(); revolve(bm, prof, 144)
    rim = obj_from_bm(bm, "rim", mat_alloy())
    um = ET
    # hub disc (annulus around the centre bore)
    bm = bmesh.new()
    revolve(bm, [(um, CB / 2), (um, 84.0), (um + 18, 84.0), (um + 24, 78.0), (um + 24, CB / 2 + 1.5), (um + 22.5, CB / 2)], 96)
    obj_from_bm(bm, "hub", None, coll)
    # five straight-tapered spokes between the lug holes
    for k in range(5):
        ph = math.radians(90 + 36 + 72 * k)
        er = Vector((math.cos(ph), math.sin(ph))); et = Vector((-math.sin(ph), math.cos(ph)))
        r_in, r_out = 55.0, Rbs - 3.0
        ends = [(r_in, 15.0, um + 3, um + 23), (r_out, 22.0, a - 17, a + 3)]
        bm = bmesh.new(); V = []
        for (r, hw, u0, u1) in ends:
            for (t, u) in ((-hw, u0), (hw, u0), (hw, u1), (-hw, u1)):
                p = er * r + et * t
                V.append(bm.verts.new((p.x, -u, p.y)))
        for f in ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            bm.faces.new([V[i] for i in f])
        obj_from_bm(bm, f"spoke{k}", None, coll)
    cut1 = bpy.data.collections.new("tmp_cut1"); bpy.context.scene.collection.children.link(cut1)
    cut2 = bpy.data.collections.new("tmp_cut2"); bpy.context.scene.collection.children.link(cut2)
    bm = bmesh.new()
    for k in range(5):
        ph = math.radians(90 + 72 * k)
        cyl_y(bm, PCD / 2 * math.cos(ph), PCD / 2 * math.sin(ph), 7.5, 7.5, um - 2, um + 26, 32)
    obj_from_bm(bm, "lugholes", None, cut1)
    bm = bmesh.new()
    t30 = math.tan(math.radians(30))
    for k in range(5):
        ph = math.radians(90 + 72 * k)
        u0 = um + 24 - 7.8
        cyl_y(bm, PCD / 2 * math.cos(ph), PCD / 2 * math.sin(ph), 7.5, 7.5 + 8.8 * t30, u0, u0 + 8.8, 32)
    obj_from_bm(bm, "seats", None, cut2)
    for c, op in ((coll, 'UNION'), (cut1, 'DIFFERENCE'), (cut2, 'DIFFERENCE')):
        md = rim.modifiers.new(op + c.name, 'BOOLEAN'); md.operation = op; md.solver = 'EXACT'
        md.operand_type = 'COLLECTION'; md.collection = c
        try: md.use_self = True
        except Exception: pass
        c.hide_render = True
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(rim.evaluated_get(dg))
    for c in (coll, cut1, cut2):
        for o in list(c.objects): bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(c)
    bpy.data.objects.remove(rim, do_unlink=True)
    return me

def build_tyre_mesh(S, AR, Rbs, Wmm):
    a = Wmm / 2; H = S * AR / 100.0; Ro = Rbs + H
    TW = 0.78 * S; gw = max(8.0, 0.045 * S); gd = 8.0
    g1, g2 = 0.12 * TW, 0.33 * TW
    rt = lambda u: Ro - 3.0 * (u / (TW / 2)) ** 2
    side_keys = [(a + 9, Rbs + 21), (S / 2 - 1.5, Rbs + 0.32 * H), (S / 2, Rbs + 0.50 * H), (S / 2 - 2, Rbs + 0.72 * H),
                 (S / 2 - 6, Rbs + 0.88 * H), (TW / 2 + 5, Ro - 8)]
    side = catmull(side_keys, 1)
    half = [(a - 17, Rbs + 0.3), (a - 0.4, Rbs + 0.3), (a - 0.4, Rbs + 12.0), (a + 0.2, Rbs + 14.8), (a + 1.8, Rbs + 17.5),
            (a + 4.0, Rbs + 18.4), (a + 6.0, Rbs + 18.0), (a + 7.4, Rbs + 17.2)] + side
    push = {}
    push[len(half) - 1] = 3.0                              # shoulder round
    e = TW / 2; g2o = g2 + gw / 2
    half += [(e, rt(e))]; push[len(half) - 1] = 6.0
    m = (e + g2o) / 2; half += [(m, rt(m))]; push[len(half) - 1] = 6.0
    for gc in (g2, g1):
        half += [(gc + gw / 2, rt(gc + gw / 2)), (gc + gw / 2 - 1.2, rt(gc + gw / 2) - gd),
                 (gc - gw / 2 + 1.2, rt(gc - gw / 2) - gd), (gc - gw / 2, rt(gc - gw / 2))]
        if gc == g2:
            mm_ = (g2 - gw / 2 + g1 + gw / 2) / 2; half += [(mm_, rt(mm_))]
    liner = [(a - 17, Rbs + 3.5), (a - 14, Rbs + 12), (a - 5, Rbs + 27), (S / 2 - 10, Rbs + 0.5 * H),
             (S / 2 - 15, Rbs + 0.86 * H - 6), (TW / 2 - 6, Ro - 17)]
    nh = len(half)
    prof = half + [(0.0, Ro)] + [(-u, r) for (u, r) in reversed(half)] + [(-u, r) for (u, r) in liner] + [(0.0, Ro - 16)] + list(reversed(liner))
    pidx = {}
    for i, d in push.items():
        pidx[i] = d; pidx[2 * nh - i] = d
    N = 168
    def rmod(i, j):
        if i in pidx and j % 4 == 0: return -pidx[i]
        return 0.0
    bm = bmesh.new(); revolve(bm, prof, N, rmod)
    me = bpy.data.meshes.new("tyre"); bm.to_mesh(me); bm.free()
    return me, dict(H=H, Ro=Ro, TW=TW, gw=gw, gd=gd)

def run_tyres():
    out = []
    for (S, AR, D, Win, odin, sk) in TYRES:
        G['clear_scene_objects']()
        Rbs = D * 25.4 / 2; Wmm = Win * 25.4
        wme = build_wheel(Wmm, Rbs)
        tme, info = build_tyre_mesh(S, AR, Rbs, Wmm)
        wb = bmesh.new(); wb.from_mesh(wme)
        bmesh.ops.remove_doubles(wb, verts=wb.verts, dist=0.002)
        bmesh.ops.dissolve_degenerate(wb, edges=wb.edges, dist=0.002)
        print("WHEEL nm", sum(1 for e in wb.edges if not e.is_manifold), flush=True)
        tb = bmesh.new(); tb.from_mesh(tme)
        bm = bmesh.new(); merge(bm, wb, 0); merge(bm, tb, 1)
        bpy.data.meshes.remove(wme); bpy.data.meshes.remove(tme)
        size = f"{S}/{AR}R{D}"
        slug = f"auto-tire-{S}-{AR}r{D}"
        o = finish_multi(bm, slug, [mat_alloy(), mat_rubber()])
        OD = D * 25.4 + 2 * info["H"]
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        o.scale = (0.3, 0.3, 0.3)
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=14, azim=-32)
        o.scale = (1, 1, 1)
        nm = nonmanifold(o)
        pub = f"{odin}\" (~{odin * 25.4:.0f} mm) published" if odin else "662 mm in the 92/23/EEC table"
        out.append({
            "slug": slug, "name": f"{size} tyre on 5-spoke wheel", "family": "Passenger car tyres & wheels",
            "standard": "ISO 4000-1 / ETRTO metric size; wheel 5 x 114.3 PCD", "category": "Automotive",
            "key": f"OD {OD:.0f} mm · {S} mm wide · {Win:g}J x {D} rim · 5x114.3",
            "keywords": f"tire tyre {S}/{AR}r{D} {S}/{AR}/{D} {D} inch wheel rim alloy 5x114.3 5 lug car passenger",
            "summary": f"{size} radial passenger tyre at its ETRTO design size, mounted on a plain 5-spoke {Win:g}J x {D} wheel "
                       f"(the size's measuring rim width). Generic 4-groove tread with notched shoulders; hollow carcass; no sidewall lettering.",
            "specs": [["Tyre size", size], ["Section width (nominal)", f"{S} mm"], ["Aspect ratio", f"{AR} %"],
                      ["Section height", f"{info['H']:.1f} mm"], ["Overall diameter (D = d + 2H)", f"{OD:.1f} mm ({OD / 25.4:.1f}\")"],
                      ["Published diameter (cross-check)", pub], ["Measuring rim", f"{Win:g}J x {D} ({Wmm:.1f} mm)"],
                      ["Bolt pattern", "5 x 114.3 mm, 15 mm holes, 60° cone seats"], ["Centre bore", f"{CB} mm (typical aftermarket, hub-ring)"],
                      ["Offset (modelled)", f"ET{ET:g}"], ["Tread groove depth", f"{info['gd']:g} mm"], ["Non-manifold edges", str(nm)]],
            "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": "-35deg 80deg auto", "sources": [SRC["etrto_formula"], SRC[sk], SRC["tr_rim"]],
            "reference": "Outer diameter from the ETRTO/ECE design formula D = d + 2 x S1 x Ra/100 with d = rim code x 25.4 mm; "
                         "measuring rim width from the cited size table. Rim flange contour, ET and centre bore are generic modelling choices.",
        })
        print("TYRE", slug, "nm", nm, "tris", G['tri_count'](o), flush=True)
    return out

# ---------------------------------------------------------------- blade fuses
# type: (L, T, H, housing height, blade width, blade centre offset, blade thickness)
FUSES = {
    "ato":    ("ATO (regular)", 19.1, 5.1, 18.5, 10.3, 5.6, 5.65, 0.8),
    "mini":   ("Mini (APM/ATM)", 10.9, 3.6, 16.3, 8.8, 2.8, 2.9, 0.64),
    "lpmini": ("Low-profile Mini", 10.9, 3.81, 8.73, 5.0, 2.8, 2.9, 0.64),
    "micro2": ("Micro2", 9.1, 3.8, 15.3, 9.0, 2.8, 2.65, 0.8),
}
COLOURS = [(10, "red", (0.75, 0.03, 0.03)), (15, "blue", (0.03, 0.18, 0.80)),
           (20, "yellow", (0.95, 0.72, 0.03)), (30, "green", (0.04, 0.55, 0.12))]

def fuse_metal_outline(H, z_top, bw, c, zl0, zl1):
    ch = min(0.5, bw * 0.15); n = max(0.5, (c - bw / 2) * 0.5); n2 = 0.25
    zm0, zm1 = zl0 + 0.3, zl1 - 0.3
    L = -c; R = c; hw = bw / 2
    return [(L - hw + ch, 0), (L + hw - ch, 0), (L + hw, ch), (L + hw, zl0), (-n, zl0), (-n2, zm0), (n2, zm0), (n, zl0),
            (R - hw, zl0), (R - hw, ch), (R - hw + ch, 0), (R + hw - ch, 0), (R + hw, ch), (R + hw, z_top), (R - hw, z_top),
            (R - hw, zl1), (n, zl1), (n2, zm1), (-n2, zm1), (-n, zl1), (L + hw, zl1), (L + hw, z_top), (L - hw, z_top), (L - hw, ch)]

def run_fuses():
    out = []
    for key, (label, L, T, H, hh, bw, c, bt) in FUSES.items():
        for (amp, cname, rgb) in COLOURS:
            G['clear_scene_objects']()
            bm = bmesh.new()
            z_top = H - 0.7; zl1 = z_top - 1.6; zl0 = zl1 - 1.0
            pm = bmesh.new(); prism(pm, fuse_metal_outline(H, z_top, bw, c, zl0, zl1), -bt / 2, bt / 2, "XZ"); merge(bm, pm, 0)
            ph_ = bmesh.new(); rbox(ph_, -L / 2, L / 2, -T / 2, T / 2, H - hh, H, min(0.45, T * 0.12), 2); merge(bm, ph_, 1)
            slug = f"auto-fuse-{key}-{amp}a"
            o = finish_multi(bm, slug, [mat_zinc(), mat_fuse(f"Fuse_{cname}", rgb)])
            G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=22, azim=-30)
            out.append({
                "slug": slug, "name": f"{label} blade fuse {amp} A ({cname})", "family": "Automotive blade fuses",
                "standard": "ISO 8820-3 blade fuse", "category": "Automotive",
                "key": f"{amp} A {cname} · {L} x {T} x {H} mm",
                "keywords": f"fuse blade {key} {label.lower()} {amp}a {amp} amp {cname} car automotive fusebox",
                "summary": f"{label} plug-in blade fuse rated {amp} A, in the standard {cname} colour. Transparent housing shows the "
                           "one-piece tin-plated zinc terminals and the necked fusible link between them.",
                "specs": [["Outline (L x W x H)", f"{L} x {T} x {H} mm"], ["Rating / colour", f"{amp} A / {cname}"],
                          ["Housing height (modelled)", f"{hh} mm"], ["Blade width x thickness (modelled)", f"{bw} x {bt} mm"],
                          ["Blade centres (modelled)", f"{2 * c:.1f} mm"], ["Element", "Stamped zinc alloy, tin plated"]],
                "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
                "orbit": "-30deg 70deg auto", "sources": [SRC["fuse_wiki"]],
                "reference": "Overall outline and colour code from the cited blade-fuse size table; blade width/spacing and housing "
                             "height proportioned within that outline (not from a manufacturer drawing).",
            })
    return out

# ---------------------------------------------------------------- ISO mini relay
def run_relay():
    G['clear_scene_objects']()
    bm = bmesh.new()
    Lr, Hr = 25.9, 24.9
    ph_ = bmesh.new(); rbox(ph_, -Lr / 2, Lr / 2, -Lr / 2, Lr / 2, 0.0, Hr, 1.2, 3); merge(bm, ph_, 0)
    pt = bmesh.new()
    tab_len, w, t, ch = 8.5, 6.3, 0.8, 0.8
    outline = [(-w / 2, -tab_len + ch), (-w / 2 + ch, -tab_len), (w / 2 - ch, -tab_len), (w / 2, -tab_len + ch), (w / 2, 0.6), (-w / 2, 0.6)]
    # (terminal, x, y, orientation) bottom-view layout: 87 / 87a / 30 in a column, coils 85, 86 either side
    terms = [("87", 0.0, 8.0, "XZ"), ("87a", 0.0, 0.0, "XZ"), ("30", 0.0, -8.0, "XZ"), ("85", 8.4, 0.0, "YZ"), ("86", -8.4, 0.0, "YZ")]
    for (nm_, x, y, pl) in terms:
        if pl == "XZ": prism(pt, [(p[0] + x, p[1]) for p in outline], y - t / 2, y + t / 2, "XZ")
        else: prism(pt, [(p[0] + y, p[1]) for p in outline], x - t / 2, x + t / 2, "YZ")
    merge(bm, pt, 1)
    slug = "auto-relay-iso-mini"
    o = finish_multi(bm, slug, [mat_black_pa(), mat_zinc()])
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=22, azim=-35)
    return [{
        "slug": slug, "name": "ISO mini relay, 5-pin (ISO 280)", "family": "Automotive relays", "standard": "ISO 7588-1 plug-in mini relay (\"ISO 280\")",
        "category": "Automotive", "key": "25.9 x 25.9 x 24.9 mm · 5 x 6.3 mm tabs · 30/85/86/87/87a",
        "keywords": "relay iso mini 280 automotive 12v 30a 40a 5 pin spdt changeover 87a bosch style cube",
        "summary": "Standard 5-pin automotive cube relay (change-over / Form C) without bracket. Black cover and five 6.3 x 0.8 mm "
                   "tin-plated tabs: coil 85/86 on the sides, 87 / 87a / 30 in a column. No markings modelled.",
        "specs": [["Cover (L x W x H)", "25.9 x 25.9 x 24.9 mm"], ["Tabs", "6.3 x 0.8 mm (ISO 8092), 8.5 mm exposed"],
                  ["Terminals", "30 common, 87 NO, 87a NC, 85/86 coil"], ["Tab layout (modelled)", "87-87a-30 at 8.0 mm, 85/86 at ±8.4 mm"],
                  ["Typical rating", "12 V coil, 30-40 A NO contact"]],
        "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
        "orbit": "-35deg 110deg auto", "sources": [SRC["relay_rs"], SRC["relay_tab"], SRC["relay_hella"]],
        "reference": "Body size from the cited TE F4 mini ISO relay listing; tab size from the cited data sheet; tab pitch is the "
                     "classic ISO mini pattern at approximately 8 mm (not taken from a dimensioned drawing).",
    }]

# ---------------------------------------------------------------- spark plug
def run_plug():
    G['clear_scene_objects']()
    d, P, reach = 14.0, 1.25, 19.0
    N = 72
    bm = bmesh.new()
    rfun, rmaj, rmin = G['ext_thread'](d, P, reach, reach - 2 * P, N)
    G['helix_surface'](bm, P, 0.0, reach, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, reach, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    rings = lambda lst: [(lambda j, r=r, z=z: (r, z)) for (r, z) in lst]
    # firing end: shell face, bore, insulator nose, centre electrode (tip 2.5 mm proud)
    G['add_rings'](bm, bot, rings([(4.7, 0.0), (4.7, 9.0), (3.4, 9.0), (2.9, 4.0), (2.3, 0.3), (1.25, 0.3), (1.25, -2.3), (1.05, -2.5)]), N, close_center=-2.5)
    S0 = reach
    t30 = math.tan(math.radians(30)); s = 16.0; rc = 0.49 * s
    hexr = lambda j: G['hex_r'](s, j, N)
    z0, z1 = S0 + 3.8, S0 + 12.8
    specs = rings([(7.05, S0), (9.3, S0), (9.5, S0 + 0.25), (9.5, S0 + 2.6), (9.2, S0 + 2.9), (7.6, S0 + 3.1), (7.6, z0 - 0.1), (rc, z0)])
    specs += [lambda j: (hexr(j), z0 + (hexr(j) - rc) * t30), lambda j: (hexr(j), z1 - (hexr(j) - rc) * t30), lambda j: (rc, z1)]
    zi = S0 + 17.8     # insulator emerges from crimp
    specs += rings([(7.4, z1 + 0.3), (7.4, z1 + 3.3), (7.1, z1 + 4.2), (6.6, zi - 0.1), (6.1, zi)])
    ribs = []
    z = zi + 2.5
    for k in range(5):
        ribs += [(6.1, z), (5.75, z + 0.6), (5.75, z + 2.4), (6.1, z + 3.0)]
        z += 3.6
    zt = 66.5
    specs += rings(ribs + [(6.0, z + 1.0), (5.6, zt - 5.0), (5.0, zt - 1.5), (4.3, zt - 0.3), (4.0, zt)])
    specs += rings([(2.4, zt), (2.4, zt + 2.0), (3.6, zt + 2.3), (3.6, zt + 4.5), (2.7, zt + 5.1), (2.7, zt + 6.1),
                    (3.65, zt + 6.7), (3.65, 74.9), (3.1, 75.6)])
    G['add_rings'](bm, top, specs, N, close_center=75.6)
    for f in bm.faces:
        c = f.calc_center_median(); r = math.hypot(c.x, c.y)
        if c.z >= zt + 0.05: f.material_index = 0
        elif c.z > zi - 0.05 and r < 6.3: f.material_index = 1
        elif r < 1.3: f.material_index = 0
        elif 0.2 < c.z < 9.05 and r < 4.65: f.material_index = 1
        else: f.material_index = 0
    # crushable gasket ring under the seat
    gprof = [(7.15, S0 - 1.6), (9.5, S0 - 1.6), (9.5, S0 - 0.05), (7.15, S0 - 0.05)]
    pg = bmesh.new(); revolve(pg, [(z_, r) for (r, z_) in gprof], 64, axis="Z"); merge(bm, pg, 0)
    # L-shaped ground electrode welded to the shell face; 1.1 mm gap to the centre electrode
    gap = 1.1; zb = -2.5 - gap; th = 1.3
    Lout = [(5.2, 0.3), (5.2, zb - th + 0.4), (4.8, zb - th), (-0.9, zb - th), (-0.9, zb), (3.9, zb), (3.9, 0.3)]
    pe = bmesh.new(); prism(pe, Lout, -1.25, 1.25, "XZ"); merge(bm, pe, 0)
    for v in bm.verts: v.co.z -= S0          # origin = gasket seat plane
    slug = "auto-spark-plug-m14x1_25-16hex"
    o = finish_multi(bm, slug, [mat_nickel(), mat_ceramic()])
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), rest="side", elev=20, azim=-30)
    return [{
        "slug": slug, "name": "M14 x 1.25 spark plug, 16 mm hex, 19 mm reach", "family": "Spark plugs",
        "standard": "ISO 1919 (M14 x 1.25 flat seat, long reach)", "category": "Automotive",
        "key": "M14x1.25 · 19 mm reach · 16 mm hex · 75.6 mm long · 1.1 mm gap",
        "keywords": "spark plug m14 14mm 16mm 5/8 hex 19mm reach 3/4 gasket flat seat resistor ignition engine",
        "summary": "Flat-seat spark plug with a true ISO 68-1 helical M14 x 1.25 thread, folded gasket, 16 mm hex shell, crimp, "
                   "ribbed alumina insulator and solid-post terminal; centre and L-shaped ground electrode set to a 1.1 mm gap.",
        "specs": [["Thread", "M14 x 1.25"], ["Reach", "19 mm"], ["Hex", "16 mm (5/8\")"], ["Overall length", "75.6 mm"],
                  ["Insulator max Ø", "12.2 mm"], ["Gasket", "Ø19 x 1.6 mm"], ["Electrode gap", "1.1 mm"],
                  ["Tightening torque", "28 N·m (aluminium head 20-30 N·m)"], ["Origin", "Gasket seat plane"]],
        "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
        "orbit": "0deg 80deg auto", "sources": [SRC["iso1919"], SRC["plug_cat"]],
        "reference": "Thread, reach, insulator diameter and gasket thickness per ISO 1919; hex, overall length, gap and width per the "
                     "cited catalogue entry. Rib count and terminal contour are representative.",
    }]

# ---------------------------------------------------------------- lug nut
def run_lug():
    G['clear_scene_objects']()
    d, P = 12.0, 1.5
    Lt = 22.0; N = 72
    H = 0.866025 * P
    rmaj = d / 2 + 0.02 * P; rmin_ = d / 2 - 5 * H / 8 + 0.02 * P
    prof = (rmin_, rmin_, rmaj, rmaj)
    rcs = 6.5; tn = math.tan(math.radians(60))
    def rfun(z, kk):
        r = prof[kk]
        u = (z - (Lt - 1.5 * P)) / (1.5 * P)          # thread fades into the drilled bore at the blind end
        if u > 0:
            u = min(1.0, u); u = u * u * (3 - 2 * u); r = r + (rmin_ - r) * u
        return max(r, rcs - z * tn)
    bm = bmesh.new()
    G['helix_surface'](bm, P, 0.0, Lt, N, rfun)
    G['weld'](bm, P * 1e-4)
    eps = P * 1e-3
    bot = G['ring_at'](bm, 0.0, N, eps); top = G['ring_at'](bm, Lt, N, eps)
    assert len(bot) == N and len(top) == N, (len(bot), len(top))
    G['add_rings'](bm, top, [], N, close_center=Lt + 2.6)          # 118 deg drill point
    rings = lambda lst: [(lambda j, r=r, z=z: (r, z)) for (r, z) in lst]
    t30 = math.tan(math.radians(30)); s = 19.0; rc = 0.49 * s
    hexr = lambda j: G['hex_r'](s, j, N)
    cone_r0, cone_r1 = 7.0, 9.4
    zc = (cone_r1 - cone_r0) / t30                     # 60 deg included seat
    h0, h1 = zc + 1.0, 21.0
    specs = rings([(cone_r0, 0.0), (cone_r1, zc), (cone_r1, h0 - 0.2), (rc, h0)])
    specs += [lambda j: (hexr(j), h0 + (hexr(j) - rc) * t30), lambda j: (hexr(j), h1 - (hexr(j) - rc) * t30), lambda j: (rc, h1)]
    dome = []
    for k in range(10):
        tt = math.radians(90 * k / 10)
        dome.append((9.0 * math.cos(tt), 21.4 + 10.7 * math.sin(tt)))
    specs += rings(dome)
    G['add_rings'](bm, bot, specs, N, close_center=32.1)
    slug = "auto-lug-nut-m12x1_5-19hex"
    o = finish_multi(bm, slug, [mat_chrome()])
    G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
    G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=28, azim=-28)
    return [{
        "slug": slug, "name": "M12 x 1.5 capped lug nut, 19 mm hex, 60° cone seat", "family": "Wheel lug nuts",
        "standard": "Metric wheel nut, 60° conical seat", "category": "Automotive",
        "key": "M12x1.5 · 19 mm hex · 32.1 mm tall · 60° cone",
        "keywords": "lug nut wheel nut m12 1.5 m12x1.5 19mm acorn capped closed end conical seat 60 degree chrome",
        "summary": "Closed-end (acorn) wheel nut with a true helical M12 x 1.5 internal thread, 60° conical seat, 19 mm hex and domed cap. Chrome finish.",
        "specs": [["Thread", "M12 x 1.5"], ["Hex", "19 mm"], ["Height", "32.1 mm"], ["Seat", "60° cone, Ø14 - Ø18.8 mm"],
                  ["Thread depth (modelled)", "22 mm"], ["Origin", "Seat end, axis +Z"]],
        "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
        "orbit": "20deg 60deg auto", "sources": [SRC["lug"]],
        "reference": "Thread, hex, height and 60° seat from the cited catalogue entry; thread to ISO 68-1 basic profile; seat diameters and dome are representative.",
    }]

# ---------------------------------------------------------------- main
info = {"ok": False}
entries = []
try:
    only = os.environ.get("AUTO_ONLY", "")
    parts = [("lug", run_lug), ("plug", run_plug), ("relay", run_relay), ("fuses", run_fuses), ("tyres", run_tyres)]
    for nm_, fn in parts:
        if only and nm_ not in only.split(","): continue
        es = fn(); entries += es
        G['save_catalog'](NAME, entries)
        print("DONE PART", nm_, len(es), flush=True)
    chk = {}
    info.update(ok=True, n=len(entries), tris={e["slug"]: e["tris"] for e in entries})
except Exception:
    info["error"] = traceback.format_exc(); print(info["error"], flush=True)
    if entries: G['save_catalog'](NAME, entries)
G['mark_done'](NAME, info)
