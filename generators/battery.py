"""Built to Last — standard battery sizes (background Blender generator).
All outer dimensions are the published maximums (IEC 60086-2 / manufacturer datasheets, IEC 61960 naming for Li-ion).
Build in mm, scale to metres. Origin = bottom centre (z=0 is the lowest point)."""
import bpy, os, sys, math, json, bmesh, traceback, time
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "battery"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
MM = 0.001

# ---------------- materials ----------------
def M(name, rgb, met, rough):
    return G['material'](name, rgb, met, rough)
def mats():
    return dict(
        steel=M("BatNickelSteel", (0.74, 0.73, 0.70), 1.0, 0.22),
        can=M("BatStainlessCan", (0.66, 0.65, 0.63), 1.0, 0.30),
        gasket=M("BatGasketPlastic", (0.035, 0.036, 0.04), 0.0, 0.45),
        ring=M("BatInsulatorRing", (0.86, 0.83, 0.70), 0.0, 0.75),
        top=M("BatTopPlastic", (0.10, 0.11, 0.12), 0.0, 0.5),
        brass=M("BatBrassTab", (0.80, 0.64, 0.34), 1.0, 0.28),
    )
WRAPS = {
    "blue": (0.08, 0.22, 0.50), "teal": (0.04, 0.36, 0.38), "green": (0.12, 0.38, 0.16), "slate": (0.20, 0.26, 0.33),
    "red": (0.52, 0.07, 0.06), "purple": (0.28, 0.15, 0.44), "orange": (0.78, 0.34, 0.05), "grey": (0.42, 0.43, 0.45),
    "white": (0.82, 0.82, 0.80), "olive": (0.34, 0.36, 0.12), "sky": (0.25, 0.50, 0.72), "maroon": (0.36, 0.08, 0.14),
}
def wrap_mat(c):
    return M("BatWrap_" + c, WRAPS[c], 0.0, 0.33)

# ---------------- profile tools ----------------
def fillet(pts, k=6):
    """pts: list of (r, z, rad, mat). rad>0 -> rounded corner (Bezier, setback=rad). Returns (r,z,mat)."""
    out = []
    n = len(pts)
    for i, (r, z, rad, m) in enumerate(pts):
        if rad <= 0 or i == 0 or i == n - 1:
            out.append((r, z, m)); continue
        pr, pz = pts[i - 1][0], pts[i - 1][1]; nr, nz = pts[i + 1][0], pts[i + 1][1]
        li = math.hypot(r - pr, z - pz); lo = math.hypot(nr - r, nz - z)
        t = min(rad, 0.45 * li, 0.45 * lo)
        a = (r + (pr - r) * t / li, z + (pz - z) * t / li)
        b = (r + (nr - r) * t / lo, z + (nz - z) * t / lo)
        for s in range(k + 1):
            u = s / k
            q = ((1 - u) ** 2 * a[0] + 2 * u * (1 - u) * r + u * u * b[0], (1 - u) ** 2 * a[1] + 2 * u * (1 - u) * z + u * u * b[1])
            out.append((q[0], q[1], m))
    return out

def revolve(bm, prof, N, mslot, cx=0.0, cy=0.0, shape=None):
    """prof: [(r,z,mat)] from axis to axis; mat = material slot of segment starting at that point.
    shape(i, th)-> radius factor (e.g. octagon) for ring i, else circle."""
    rings = []
    for i in range(1, len(prof) - 1):
        r, z, _ = prof[i]; ring = []
        for j in range(N):
            th = 2 * math.pi * j / N
            f = shape(i, th) if shape else 1.0
            ring.append(bm.verts.new((cx + r * f * math.cos(th), cy + r * f * math.sin(th), z)))
        rings.append(ring)
    c0 = bm.verts.new((cx, cy, prof[0][1])); c1 = bm.verts.new((cx, cy, prof[-1][1]))
    for j in range(N):
        f = bm.faces.new((c0, rings[0][(j + 1) % N], rings[0][j])); f.material_index = mslot[prof[0][2]]
    for i in range(len(rings) - 1):
        for j in range(N):
            f = bm.faces.new((rings[i][j], rings[i][(j + 1) % N], rings[i + 1][(j + 1) % N], rings[i + 1][j]))
            f.material_index = mslot[prof[i + 1][2]]
    for j in range(N):
        f = bm.faces.new((rings[-1][j], rings[-1][(j + 1) % N], c1)); f.material_index = mslot[prof[-2][2]]

def rr_pts(a, b, rc, n=8):
    rc = max(0.05, min(rc, a - 0.01, b - 0.01)); P = []
    for cxs, cys, a0 in ((a - rc, b - rc, 0), (-(a - rc), b - rc, 90), (-(a - rc), -(b - rc), 180), ((a - rc), -(b - rc), 270)):
        for s in range(n + 1):
            th = math.radians(a0 + 90 * s / n)
            P.append((cxs + rc * math.cos(th), cys + rc * math.sin(th)))
    return P

def rr_stack(bm, a, b, rc, rings, mslot, n=8):
    """rings: [(inset, z, mat_of_segment_above)]; closed with centre fans at both ends."""
    R = []
    for ins, z, _ in rings:
        R.append([bm.verts.new((x, y, z)) for x, y in rr_pts(a - ins, b - ins, rc - ins, n)])
    K = len(R[0])
    c0 = bm.verts.new((0, 0, rings[0][1])); c1 = bm.verts.new((0, 0, rings[-1][1]))
    for j in range(K):
        f = bm.faces.new((c0, R[0][(j + 1) % K], R[0][j])); f.material_index = mslot[rings[0][2]]
    for i in range(len(R) - 1):
        for j in range(K):
            f = bm.faces.new((R[i][j], R[i][(j + 1) % K], R[i + 1][(j + 1) % K], R[i + 1][j])); f.material_index = mslot[rings[i][2]]
    for j in range(K):
        f = bm.faces.new((R[-1][j], R[-1][(j + 1) % K], c1)); f.material_index = mslot[rings[-1][2]]

def box(bm, x0, x1, y0, y1, z0, z1, slot):
    r = bmesh.ops.create_cube(bm, size=1.0)
    for v in r['verts']:
        v.co.x = x0 if v.co.x < 0 else x1; v.co.y = y0 if v.co.y < 0 else y1; v.co.z = z0 if v.co.z < 0 else z1
    for f in {f for v in r['verts'] for f in v.link_faces}: f.material_index = slot

def make_obj(bm, name, matlist):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    manifold = all(e.is_manifold for e in bm.edges)
    for v in bm.verts: v.co *= MM
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in matlist: me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    return o, manifold

# ---------------- builders ----------------
def build_alkaline(D, H, pip_d, pip_h, neg_d, wrap, N=96):
    """Alkaline/zinc style: + pip on the closed can end, - cap crimped with seal at the open end, label rolled over both shoulders."""
    MT = mats(); L = [MT['steel'], MT['gasket'], wrap_mat(wrap)]; S = {'S': 0, 'G': 1, 'W': 2}
    R = D / 2; t = 0.10                         # label thickness
    Rc = R - t                                   # steel can radius
    rs = max(0.45, 0.05 * D)                     # shoulder radius
    roll = max(0.9, 0.075 * D)                   # label roll-over width
    rn = neg_d / 2 + max(0.4, 0.04 * D)          # negative cap radius (contact flat >= neg_d)
    rg = rn + max(0.35, 0.03 * D)                # seal ring outer edge
    rw = R - roll                                # label edge radius
    Hc = H - pip_h                               # top face of can
    rp = pip_d / 2
    zb = 0.28                                    # can bottom shoulder plane
    p = [(0, 0, 0, 'S'), (rn, 0, 0.18, 'S'), (rn, 0.55, 0, 'G'), (rg, 0.55, 0, 'S'), (rg + 0.25, zb + t, 0.15, 'S'),
         (rw, zb + t, 0, 'W'), (rw, zb, 0, 'W'), (R, zb, rs, 'W'), (R, Hc + t, rs, 'W'),
         (rw, Hc + t, 0, 'S'), (rw, Hc, 0, 'S'), (rp + 0.35, Hc, 0.3, 'S'), (rp, Hc + 0.3 * pip_h, 0.25, 'S'),
         (rp, H, min(0.45, 0.45 * pip_h, 0.3 * rp), 'S'), (0, H, 0, 'S')]
    # pip: straight-sided boss rising from the can's top face
    p[11] = (rp + 0.2, Hc, 0.15, 'S'); p[12] = (rp, Hc + 0.15, 0.1, 'S')
    prof = [(r, z, S[m]) for r, z, m in fillet(p)]
    bm = bmesh.new(); revolve(bm, prof, N, {0: 0, 1: 1, 2: 2})
    return bm, L

def build_lithium(D, H, cap_d, cap_h, wrap, groove=True, ring="ring", N=96, bare=False):
    """Li-ion / Li primary: can is negative; + cap at the crimped open end with a crimp groove (bead) below it,
    insulating ring on the crimp, shrink wrap rolled over both shoulders. bare=True: unsleeved steel can (4680)."""
    MT = mats(); wmat = MT['steel'] if bare else wrap_mat(wrap)
    L = [MT['steel'], MT[ring], wmat]; S = {'S': 0, 'I': 1, 'W': 2}
    R = D / 2; t = 0.0 if bare else 0.10
    rs = max(0.5, 0.045 * D)
    roll = max(0.8, 0.06 * D)
    rw = R - roll
    Hc = H - cap_h                                # crimp/top plane of can
    rcap = cap_d / 2
    rI_out = rw - 0.15 if not bare else R - 2.0   # insulator ring outer
    rI_in = rcap + max(0.6, 0.06 * D)
    ih = 0.22                                     # ring thickness
    p = [(0, 0, 0, 'S'), (R, 0, rs, 'S')] if bare else [(0, t, 0, 'S'), (rw, t, 0, 'W'), (rw, 0, 0, 'W'), (R, 0, rs, 'W')]
    if groove:
        gz = H - max(2.6, 0.055 * H); gw = max(0.7, 0.04 * D); gd = max(0.45, 0.035 * D)
        p += [(R, gz - gw, 0.35, 'W'), (R - gd, gz - 0.3 * gw, 0.3, 'W'), (R - gd, gz + 0.3 * gw, 0.3, 'W'), (R, gz + gw, 0.35, 'W')]
    if bare:
        p += [(R, Hc - 0.8, 0.6, 'S'), (R - 1.4, Hc, 0.45, 'S'), (rI_out, Hc, 0, 'I'),
              (rI_out, Hc - 0.35, 0, 'I'), (rI_in, Hc - 0.35, 0, 'S'), (rI_in, Hc - 0.6, 0, 'S'),
              (rcap + 0.5, Hc - 0.6, 0.3, 'S'), (rcap, Hc - 0.3, 0.3, 'S'), (rcap, H, 0.5, 'S'), (0, H, 0, 'S')]
    else:
        p += [(R, Hc + t, rs, 'W'), (rw, Hc + t, 0, 'W'), (rw, Hc, 0, 'S'), (rI_out, Hc, 0, 'I'),
              (rI_out, Hc + ih, 0.06, 'I'), (rI_in, Hc + ih, 0.06, 'I'), (rI_in, Hc, 0, 'S'),
              (rcap + 0.25, Hc, 0.15, 'S'), (rcap, Hc + 0.2, 0.15, 'S'), (rcap, H, min(0.35, 0.4 * cap_h + 0.1), 'S'), (0, H, 0, 'S')]
    prof = [(r, z, S[m]) for r, z, m in fillet(p)]
    bm = bmesh.new(); revolve(bm, prof, N, {0: 0, 1: 1, 2: 2})
    return bm, L

def build_coin(D, H, Rc, cap_prot, N=128):
    """Coin / button cell lying flat, - cap up: + can (bottom & side wall) crimped over a plastic gasket ring."""
    MT = mats(); L = [MT['can'], MT['gasket'], MT['steel']]; S = {'C': 0, 'G': 1, 'N': 2}
    R = D / 2; zc = H - cap_prot
    cr = min(0.45, 0.3 * zc); cw = min(0.9, (R - Rc) * 0.6)
    p = [(0, 0, 0, 'C'), (R, 0, min(0.3, 0.2 * H), 'C'), (R, zc, cr, 'C'), (R - cw, zc, 0.08, 'G'),
         (Rc, zc - 0.12, 0, 'N'), (Rc, H, min(0.35, 0.6 * cap_prot), 'N'), (0, H, 0, 'N')]
    prof = [(r, z, S[m]) for r, z, m in fillet(p)]
    bm = bmesh.new(); revolve(bm, prof, N, {0: 0, 1: 1, 2: 2})
    return bm, L

def build_9v():
    """6LR61 / PP3: 26.5 x 17.5 x 48.5 mm max; snap terminals on 12.7 mm centres.
    + = small round male stud, - = larger octagonal female socket."""
    MT = mats(); L = [MT['steel'], wrap_mat("slate"), MT['top'], MT['steel']]
    a, b, rc = 26.5 / 2, 17.5 / 2, 2.6
    zt = 45.8                                     # top plate under terminals
    bm = bmesh.new()
    rr_stack(bm, a, b, rc, [(0.9, 0.0, 0), (0.25, 0.12, 0), (0.0, 0.6, 1), (0.0, 45.5, 0), (0.25, 46.05, 0),
                            (0.9, 46.15, 2), (1.0, zt, 2)], {0: 0, 1: 1, 2: 2}, n=8)
    z0 = zt - 0.05; Ht = 48.5
    # male stud (+): base flange, waist, flared head
    pm = [(0, z0, 0, 0), (3.05, z0, 0.1, 0), (3.05, z0 + 0.4, 0.15, 0), (2.55, z0 + 0.7, 0.1, 0), (2.55, z0 + 1.45, 0.15, 0),
          (2.95, Ht - 0.7, 0.2, 0), (2.95, Ht - 0.35, 0.25, 0), (2.5, Ht, 0.3, 0), (0, Ht, 0, 0)]
    revolve(bm, fillet(pm), 64, {0: 3}, cx=-6.35)
    # female socket (-): octagonal body 8.4 mm A/F, round mouth
    oct_r = lambda th: math.cos(math.pi / 8) / math.cos(((th + math.pi / 8) % (math.pi / 4)) - math.pi / 8)
    pf = [(0, z0, 0, 0), (4.2 / math.cos(math.pi / 8), z0, 0, 0), (4.2 / math.cos(math.pi / 8), Ht - 0.3, 0, 0),
          (3.9 / math.cos(math.pi / 8), Ht, 0, 0), (3.15, Ht, 0, 0), (2.9, Ht - 0.35, 0, 0), (2.9, z0 + 0.8, 0, 0), (0, z0 + 0.8, 0, 0)]
    pf = [(r, z, m) for r, z, _, m in pf]
    shape = lambda i, th: (oct_r(th) if i in (1, 2, 3) else 1.0)
    revolve(bm, pf, 64, {0: 3}, cx=6.35, shape=shape)
    return bm, L

def build_3lr12():
    """3LR12 / 3R12 flat pack: 62 x 22 x 67 mm body, two brass strip terminals (short = +, long = -)."""
    MT = mats(); L = [wrap_mat("teal"), MT['top'], MT['brass']]
    a, b, rc = 62 / 2, 22 / 2, 2.0; H = 67.0
    bm = bmesh.new()
    rr_stack(bm, a, b, rc, [(0.7, 0.0, 0), (0.2, 0.1, 0), (0.0, 0.6, 0), (0.0, H - 0.6, 0), (0.2, H - 0.1, 0),
                            (0.7, H, 1), (1.2, H - 0.25, 1)], {0: 0, 1: 1}, n=6)
    w = 6.5; th = 0.35
    for xc, ln in ((-15.5, 9.0), (15.5, 26.0)):
        box(bm, xc - w / 2, xc + w / 2, -th / 2, th / 2, H - 0.6, H + ln, 2)
    return bm, L

# ---------------- table ----------------
WIKI = {"label": "Wikipedia — List of battery sizes (IEC/ANSI dimensions)", "url": "https://en.wikipedia.org/wiki/List_of_battery_sizes"}
IEC = {"label": "IEC 60086-2 Primary batteries — physical & electrical specifications (preview)", "url": "https://webstore.iec.ch/p-preview/info_iec60086-2%7Bed11.0%7Den.pdf"}
S_AA = [{"label": "Alkaline AA (LR6) manufacturer datasheet — dimension drawing", "url": "https://courses.egr.uh.edu/ECE/ECE2100/Archive/Spring%202024%20Honors/E91.pdf"},
        {"label": "LR6 1.5 V datasheet (Mouser)", "url": "https://www.mouser.com/datasheet/2/737/AA_LR6_1.5V-1101009.pdf"}, WIKI]
S_AAA = [{"label": "Alkaline AAA (LR03) datasheet — dimension drawing", "url": "https://data.energizer.com/pdfs/EN92EU0126.pdf"}, WIKI]
S_C = [{"label": "Alkaline C (LR14) datasheet — dimension drawing", "url": "https://hallaweb.jlab.org/tech/Detectors/public_html/manuals/data_sheets-manuals/D-F/D/duracell/MX1400.pdf"}, WIKI]
S_D = [{"label": "LR20 datasheet (TME) — dimension drawing", "url": "https://www.tme.eu/Document/239eb261811a67c0592be523880bc0b7/bat-lr20-egb.pdf"},
       {"label": "LR20 datasheet — dimension drawing", "url": "https://data.energizer.com/pdfs/lr20ult_ceu.pdf"}, WIKI]
S_AAAA = [{"label": "AAAA (LR61) datasheet — dimension drawing (Farnell)", "url": "https://www.farnell.com/datasheets/1756257.pdf"}, WIKI]
S_N = [{"label": "N (LR1) datasheet — dimension drawing", "url": "https://hallaweb.jlab.org/tech/Detectors/public_html/manuals/data_sheets-manuals/D-F/D/duracell/MN9100.pdf"}, WIKI]
S_9V = [{"label": "6LR61 datasheet (Farnell) — 26.5 × 17.5 × 48.5 mm, 12.7 mm terminal centres", "url": "https://www.farnell.com/datasheets/86314.pdf"},
        {"label": "6LR61 datasheet (Adafruit)", "url": "https://cdn-shop.adafruit.com/product-files/1321/6LR61.pdf"}, WIKI]
S_3LR12 = [{"label": "3LR12 datasheet (RS) — 62 × 22 × 67 mm", "url": "https://docs.rs-online.com/3bb4/A700000016242148.pdf"},
           {"label": "3LR12 overview — short tab +, long tab −, 6–7 mm wide", "url": "https://batteryequivalents.com/3lr12-4-5-volts-flat-battery.html"}, WIKI]
S_CR123 = [{"label": "CR123A datasheet — Ø17.0 × 34.5 mm max", "url": "https://energy.panasonic.cn/dam/master/pdf/en/datasheet/lithium/CR123A_Datasheet_EN_240701.pdf"}, WIKI]
S_COIN = [{"label": "CR2032 datasheet — Ø20.0 × 3.2 mm, (17) mm negative face", "url": "https://www.murata.com/products/productdata/8808561147934/CR2032-DATASHEET.pdf"}, WIKI]
S_LI = [{"label": "Battery Design — 18650 cylindrical cells (IEC 61960 naming)", "url": "https://www.batterydesign.net/battery-cell/formats/cylindrical-cells/18650-cylindrical-cells/"},
        {"label": "Battery Design — 21700 cylindrical cells", "url": "https://www.batterydesign.net/battery-cell/formats/cylindrical-cells/21700-cylindrical-cells/"}, WIKI]
S_4680 = [{"label": "Fraunhofer ISI — 46 mm cylindrical cells as a new standard format", "url": "https://isi.fraunhofer.de/en/blog/themen/batterie-update/46-mm-rundzellen-potenziale-standardformat-batteriezellen.html"}, WIKI]

ITEMS = []
def A(slug, name, std, D, H, pd, ph, nd, wrap, volt, chem, src, kw, note=""):
    ITEMS.append(dict(kind="alk", slug=slug, name=name, std=std, D=D, H=H, pd=pd, ph=ph, nd=nd, wrap=wrap, volt=volt, chem=chem, src=src, kw=kw, note=note,
                      family="Cylindrical cells"))
A("battery-aaaa", "AAAA cell (LR61)", "IEC LR61 / ANSI 25A", 8.3, 42.5, 3.8, 0.8, 3.6, "purple", "1.5 V", "Alkaline", S_AAAA, "aaaa quad a lr61 e96 25a stylus pen")
A("battery-aaa", "AAA cell (LR03)", "IEC LR03 / ANSI 24A", 10.5, 44.5, 3.8, 0.8, 4.3, "teal", "1.5 V", "Alkaline", S_AAA, "aaa triple a lr03 24a micro")
A("battery-aa", "AA cell (LR6)", "IEC LR6 / ANSI 15A", 14.5, 50.5, 5.5, 1.2, 7.0, "blue", "1.5 V", "Alkaline", S_AA, "aa double a lr6 15a mignon")
A("battery-c", "C cell (LR14)", "IEC LR14 / ANSI 14A", 26.2, 50.0, 7.5, 1.5, 13.0, "green", "1.5 V", "Alkaline", S_C, "c cell lr14 14a baby")
A("battery-d", "D cell (LR20)", "IEC LR20 / ANSI 13A", 34.2, 61.5, 9.5, 1.5, 18.0, "red", "1.5 V", "Alkaline", S_D, "d cell lr20 13a mono flashlight")
A("battery-n", "N cell (LR1)", "IEC LR1 / ANSI 910A", 12.0, 30.2, 4.5, 0.6, 5.0, "orange", "1.5 V", "Alkaline", S_N, "n cell lr1 910a lady")
A("battery-a23", "A23 (8LR932) 12 V", "IEC 8LR932 / ANSI 1181A", 10.3, 28.5, 4.4, 0.8, 5.0, "sky", "12 V", "Alkaline (8 stacked LR932 buttons)", [WIKI, IEC],
  "a23 23a 8lr932 mn21 12v remote key fob garage", "Terminal pip/flat sizes are scaled from the AAA/N drawings (not in the published table).")

def Li(slug, name, std, D, H, cd, ch, wrap, volt, chem, src, kw, fam="Li-ion cells", ring="ring", bare=False, note=""):
    ITEMS.append(dict(kind="li", slug=slug, name=name, std=std, D=D, H=H, cd=cd, ch=ch, wrap=wrap, volt=volt, chem=chem, src=src, kw=kw,
                      family=fam, ring=ring, bare=bare, note=note))
Li("battery-cr123a", "CR123A lithium cell", "IEC CR17345 / ANSI 5018LC", 17.0, 34.5, 6.0, 1.0, "white", "3 V", "Lithium-manganese dioxide (primary)", S_CR123,
   "cr123a cr123 123a cr17345 16340 camera flashlight", fam="Cylindrical cells", ring="gasket")
Li("battery-cr2", "CR2 lithium cell", "IEC CR15H270 / ANSI 5046LC", 15.6, 27.0, 5.5, 0.9, "grey", "3 V", "Lithium-manganese dioxide (primary)", [WIKI, IEC],
   "cr2 cr15h270 camera rangefinder", fam="Cylindrical cells", ring="gasket")
LI = [("10440", 10, 44, 4.0, 0.7, "teal"), ("14500", 14, 50, 5.5, 0.8, "sky"), ("16340", 16, 34, 7.0, 0.7, "purple"), ("18350", 18, 35, 8.0, 0.7, "olive"),
      ("18650", 18, 65, 8.5, 0.6, "blue"), ("21700", 21, 70, 10.0, 0.6, "green"), ("26650", 26, 65, 12.0, 0.7, "maroon")]
for code, D, H, cd, ch, wr in LI:
    Li("battery-li-" + code, f"{code} Li-ion cell", f"IEC 61960-3 cylindrical {code} (Ø{D} × {H} mm)", D, H, cd, ch, wr, "3.6–3.7 V", "Lithium-ion (rechargeable)", S_LI,
       f"{code} li-ion lithium ion rechargeable cell flat top vape flashlight ebike")
Li("battery-li-4680", "4680 Li-ion cell", "46 mm cylindrical format (Ø46 × 80 mm)", 46.0, 80.0, 18.0, 1.0, "grey", "3.6–3.7 V", "Lithium-ion (rechargeable)", S_4680,
   "4680 46mm large format tabless ev cell", bare=True, note="Shown as a bare (unsleeved) nickel-plated steel can, as used in EV packs.")

def C(slug, name, std, D, H, chem, volt, src, kw, fam="Coin & button cells", button=False):
    ITEMS.append(dict(kind="coin", slug=slug, name=name, std=std, D=D, H=H, chem=chem, volt=volt, src=src, kw=kw, family=fam, button=button))
for code in ["1220", "1616", "1620", "1632", "2016", "2025", "2032", "2430", "2450", "2477"]:
    d = int(code[:2]); h = int(code[2:]) / 10
    D = 24.5 if d == 24 else (12.5 if d == 12 else float(d))
    C("battery-cr" + code, f"CR{code} lithium coin cell", f"IEC CR{code}", D, h, "Lithium-manganese dioxide", "3 V", S_COIN,
      f"cr{code} {code} coin cell lithium button 3v watch motherboard key fob")
C("battery-lr44", "LR44 / AG13 button cell", "IEC LR1154 (LR44)", 11.6, 5.4, "Alkaline", "1.5 V", [WIKI, IEC], "lr44 ag13 a76 357 lr1154 button cell", button=True)
C("battery-lr41", "LR41 / AG3 button cell", "IEC LR736 (LR41)", 7.9, 3.6, "Alkaline", "1.5 V", [WIKI, IEC], "lr41 ag3 392 192 lr736 button cell thermometer", button=True)
C("battery-sr626sw", "SR626SW / 377 watch cell", "IEC SR626", 6.8, 2.6, "Silver oxide", "1.55 V", [WIKI, IEC], "sr626sw 377 376 ag4 sr626 watch battery", button=True)
C("battery-lr1130", "LR1130 / AG10 button cell", "IEC LR1130 (LR54)", 11.6, 3.05, "Alkaline", "1.5 V", [WIKI, IEC], "lr1130 ag10 389 390 lr54 button cell calculator", button=True)
ITEMS.append(dict(kind="9v", slug="battery-9v-pp3", name="9 V PP3 battery (6LR61)", std="IEC 6LR61 / ANSI 1604A", family="Rectangular batteries", src=S_9V))
ITEMS.append(dict(kind="3lr12", slug="battery-3lr12", name="4.5 V flat battery (3LR12)", std="IEC 3LR12", family="Rectangular batteries", src=S_3LR12))

def f2(x): return ("%g" % round(x, 2))

def entry(it, o):
    k = it['kind']; slug = it['slug']
    base = {"slug": slug, "name": it['name'], "family": it['family'], "standard": it['std'], "category": "Batteries",
            "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "sources": it['src'],
            "orbit": "20deg 70deg auto"}
    if k == "alk":
        base.update(key=f"Ø{f2(it['D'])} × {f2(it['H'])} mm · {it['volt']}", keywords=it['kw'] + " battery",
            summary=f"{it['name']} at the standard's maximum size. Modelled: nickel-plated steel can with the positive pip, "
                    f"plain unbranded label rolled over both shoulders, and the crimped negative end with its seal ring and flat contact. {it['note']}".strip(),
            specs=[["Chemistry", it['chem']], ["Nominal voltage", it['volt']], ["Diameter (max)", f"{f2(it['D'])} mm"], ["Height (max)", f"{f2(it['H'])} mm"],
                   ["+ pip diameter", f"{f2(it['pd'])} mm"], ["+ pip height", f"{f2(it['ph'])} mm"], ["− contact flat (min)", f"{f2(it['nd'])} mm"],
                   ["Origin", "Bottom centre (− end)"]],
            reference="Diameter/height = IEC 60086-2 maximums; pip and negative-contact values from the cited datasheet drawing.")
    elif k == "li":
        base.update(key=f"Ø{f2(it['D'])} × {f2(it['H'])} mm · {it['volt']}", keywords=it['kw'] + " battery",
            summary=f"{it['name']}. Modelled: steel can (negative), positive cap at the crimped end with the insulating ring, "
                    + ("" if it['bare'] else "crimp groove below the cap, plain shrink wrap rolled over both shoulders, ") + f"flat negative base. {it['note']}".strip(),
            specs=[["Chemistry", it['chem']], ["Nominal voltage", it['volt']], ["Diameter", f"{f2(it['D'])} mm"], ["Height", f"{f2(it['H'])} mm"],
                   ["+ cap diameter (modelled)", f"{f2(it['cd'])} mm"], ["Top style", "Flat top" if it['family'] == "Li-ion cells" else "Button cap"],
                   ["Origin", "Bottom centre (− end)"]],
            reference=("IEC 61960 naming: first digits = diameter, last = height (mm); unprotected flat-top cell. Cap/groove proportions are typical, not standardised."
                       if it['family'] == "Li-ion cells" else "Max diameter/height from the cited datasheet and the IEC designation."))
        if it['family'] == "Li-ion cells": base["orbit"] = "20deg 70deg auto"
    elif k == "coin":
        base.update(key=f"Ø{f2(it['D'])} × {f2(it['H'])} mm · {it['volt']}", keywords=it['kw'] + " battery",
            summary=f"{it['name']} lying flat, negative side up: stainless positive can crimped over a dark plastic gasket ring around the raised negative cap.",
            specs=[["Chemistry", it['chem']], ["Nominal voltage", it['volt']], ["Diameter", f"{f2(it['D'])} mm"], ["Height", f"{f2(it['H'])} mm"],
                   ["− cap diameter (modelled)", f"{f2(it['Rc'] * 2)} mm"], ["Origin", "Bottom centre (+ can face)"]],
            reference="IEC code gives diameter and height (e.g. CR2032 = Ø20 × 3.2 mm); negative-cap size scaled from the CR2032 drawing (17 mm reference).",
            orbit="20deg 40deg auto")
    elif k == "9v":
        base.update(key="26.5 × 17.5 × 48.5 mm · 9 V · snaps 12.7 mm", keywords="9v pp3 6lr61 1604a e-block transistor radio smoke alarm battery snap",
            summary="Rectangular 9 V battery at IEC 6LR61 maximum size: painted steel jacket with rolled seams, plastic top plate, small round male (+) stud and larger octagonal female (−) socket on 12.7 mm centres.",
            specs=[["Chemistry", "Alkaline (6 cells)"], ["Nominal voltage", "9 V"], ["Length × width", "26.5 × 17.5 mm"], ["Height incl. terminals", "48.5 mm"],
                   ["Terminal centres", "12.7 mm"], ["+ terminal", "Male stud, Ø6.1 mm base"], ["− terminal", "Female octagon, 8.4 mm A/F"], ["Origin", "Bottom centre"]],
            reference="Body and 12.7 ± 0.25 mm terminal spacing from the 6LR61 datasheet; snap stud/socket proportions typical.")
    else:
        base.update(key="62 × 22 × 67 mm · 4.5 V", keywords="3lr12 3r12 4.5v flat battery pocket lamp mn1203 brass tabs",
            summary="4.5 V flat pack (three R12 cells in series) at IEC 3LR12 maximum size, with plain unbranded wrapper and the two brass strip terminals: short = positive, long = negative.",
            specs=[["Chemistry", "Alkaline (3 cells)"], ["Nominal voltage", "4.5 V"], ["Body", "62 × 22 × 67 mm"], ["Tab width", "6.5 mm"],
                   ["+ tab (short)", "9 mm"], ["− tab (long)", "26 mm"], ["Origin", "Bottom centre"]],
            reference="Body from the 3LR12 datasheet; tab widths 6–7 mm per reference; tab lengths approximate.")
    return base

def run():
    G['gpu_setup']()
    entries = []; bad = []
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True); os.makedirs(os.path.join(ROOT, "thumbs"), exist_ok=True)
    for it in ITEMS:
        G['clear_scene_objects']()
        k = it['kind']
        if k == "alk": bm, L = build_alkaline(it['D'], it['H'], it['pd'], it['ph'], it['nd'], it['wrap'])
        elif k == "li": bm, L = build_lithium(it['D'], it['H'], it['cd'], it['ch'], it['wrap'], groove=not it['bare'], ring=it['ring'], bare=it['bare'])
        elif k == "coin":
            D, H = it['D'], it['H']; R = D / 2
            if it['button']: Rc = 0.33 * D; prot = min(0.55, 0.14 * H + 0.1)
            else: Rc = R - max(1.2, 0.075 * D); prot = 0.35
            it['Rc'] = Rc
            bm, L = build_coin(D, H, Rc, prot)
        elif k == "9v": bm, L = build_9v()
        else: bm, L = build_3lr12()
        o, man = make_obj(bm, it['slug'], L)
        if not man: bad.append(it['slug'])
        G['export_glb'](o, os.path.join(ROOT, "models", it['slug'] + ".glb"))
        elev = 42 if k == "coin" else 22
        G['frame_and_render'](o, os.path.join(ROOT, "thumbs", it['slug'] + ".jpg"), elev=elev, azim=-32)
        entries.append(entry(it, o))
        print("done", it['slug'], G['tri_count'](o), man, flush=True)
    G['save_catalog']("batteries", entries)
    return entries, bad

t0 = time.time()
try:
    E, bad = run()
    G['mark_done'](NAME, {"ok": True, "count": len(E), "nonmanifold": bad, "secs": round(time.time() - t0, 1),
                          "tris": {e['slug']: e['tris'] for e in E}})
except Exception:
    G['mark_done'](NAME, {"ok": False, "error": traceback.format_exc()})
