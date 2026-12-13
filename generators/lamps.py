"""Built to Last - LED replacement lamps (family prefix "lamps-").
Run: blender -b generators/studio.blend --python generators/lamps.py
Shapes per ANSI C78.20 / C79.1 designations (number = max diameter in 1/8 inch);
MOL / diameters from ANSI C78.20 drawings and manufacturer spec sheets (see SRC).
Edison screw threads per the ANSI lamp-base thread table (7 TPI medium, 10 TPI candelabra),
rounded (near-sinusoidal) profile, right-hand. Units: built in mm, scaled to metres.
"""
import bpy, os, sys, math, json, bmesh, traceback
ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "lamps"
G = {}; exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
G['gpu_setup']()
MM = 0.001
IN = 25.4
TAU = 2 * math.pi

# ---------------------------------------------------------------- materials
def mat(name, rgb, metal, rough, trans=0.0, ior=1.5):
    m = G['material']("LMP_" + name, rgb, metal, rough)
    b = m.node_tree.nodes["Principled BSDF"]
    for key in ("Transmission Weight", "Transmission"):
        if key in b.inputs:
            b.inputs[key].default_value = trans; break
    if "IOR" in b.inputs: b.inputs["IOR"].default_value = ior
    return m

MATS = {}
def M():
    if MATS: return MATS
    MATS.update(
        shell=mat("NickelPlatedBrassShell", (0.78, 0.77, 0.74), 1.0, 0.28),
        solder=mat("SolderEyelet", (0.72, 0.72, 0.70), 0.9, 0.38),
        insul=mat("BlackGlassInsulator", (0.015, 0.015, 0.017), 0.0, 0.15),
        plastic=mat("WhitePCHousing", (0.88, 0.88, 0.86), 0.0, 0.45),
        frost=mat("FrostedDiffuser", (0.96, 0.96, 0.95), 0.0, 0.55, 0.25),
        glass=mat("ClearGlass", (1.0, 1.0, 1.0), 0.0, 0.02, 1.0, 1.5),
        alu=mat("AluminiumHeatSink", (0.74, 0.75, 0.77), 1.0, 0.34),
        fil=mat("LEDFilamentPhosphor", (1.0, 0.66, 0.16), 0.0, 0.5),
        wire=mat("NickelLeadWire", (0.6, 0.6, 0.6), 1.0, 0.35),
        pin=mat("BrassPin", (0.80, 0.63, 0.36), 1.0, 0.3),
        porc=mat("UnglazedPorcelain", (0.93, 0.92, 0.89), 0.0, 0.6),
        lens=mat("PCLensClear", (0.97, 0.97, 0.97), 0.0, 0.18, 0.6),
        ceram=mat("CeramicNeck", (0.92, 0.91, 0.88), 0.0, 0.5),
    )
    return MATS
ORDER = ["shell", "solder", "insul", "plastic", "frost", "glass", "alu", "fil", "wire", "pin", "porc", "lens", "ceram"]
MI = {k: i for i, k in enumerate(ORDER)}

# ---------------------------------------------------------------- geometry core
def lathe(bm, rows, N, closed=False, cx=0.0, cy=0.0, xform=None, matfun=None):
    """rows: list of (z, r, matkey); r is float or f(j, th)->r. r==0 -> pole vertex.
    Band between row i and i+1 gets row i's material. closed=True bridges last row to first."""
    rings = []
    for (z, r, mk) in rows:
        if not callable(r) and r <= 1e-9:
            co = [cx, cy, z]
            if xform: co = xform(co)
            rings.append([bm.verts.new(co)])
            continue
        ring = []
        for j in range(N):
            th = TAU * j / N
            rr = r(j, th) if callable(r) else r
            co = [cx + rr * math.cos(th), cy + rr * math.sin(th), z]
            if xform: co = xform(co)
            ring.append(bm.verts.new(co))
        rings.append(ring)
    pairs = list(range(len(rows) - 1))
    if closed: pairs.append(len(rows) - 1)
    for i in pairs:
        a = rings[i]; b = rings[(i + 1) % len(rows)]; mk = rows[i][2]
        for j in range(N):
            th = TAU * (j + 0.5) / N
            mi = MI[matfun(mk, th, rows[i][0]) if matfun else mk]
            if len(a) == 1 and len(b) == 1: continue
            if len(a) == 1: f = bm.faces.new((a[0], b[(j + 1) % N], b[j]))
            elif len(b) == 1: f = bm.faces.new((a[j], a[(j + 1) % N], b[0]))
            else: f = bm.faces.new((a[j], a[(j + 1) % N], b[(j + 1) % N], b[j]))
            f.material_index = mi
    return rings

def rod(bm, p0, p1, r, mk, sides=8):
    """Closed cylinder between two points."""
    from mathutils import Vector
    p0 = Vector(p0); p1 = Vector(p1); ax = (p1 - p0).normalized()
    u = ax.orthogonal().normalized(); v = ax.cross(u)
    rings = []
    for p in (p0, p1):
        rings.append([bm.verts.new(p + r * (math.cos(TAU * k / sides) * u + math.sin(TAU * k / sides) * v)) for k in range(sides)])
    for k in range(sides):
        f = bm.faces.new((rings[0][k], rings[0][(k + 1) % sides], rings[1][(k + 1) % sides], rings[1][k])); f.material_index = MI[mk]
    for ring in rings:
        f = bm.faces.new(ring); f.material_index = MI[mk]

def thread_fn(z, rb, A, P, z0, z1, ramp, external=True):
    """Rounded Edison thread: radius = rb + A*cos(2*pi*z/P - th) inside [z0,z1], blending to the
    crest diameter (major for a base, minor for a socket) over `ramp` at each end. Right-hand."""
    t = min(1.0, max(0.0, min(z - z0, z1 - z) / ramp))
    t = t * t * (3 - 2 * t)
    crest = 1.0 if external else -1.0
    return lambda j, th: rb + A * (t * math.cos(TAU * z / P - th) + (1 - t) * crest)

def frange(a, b, step):
    n = max(1, int(math.ceil((b - a) / step)))
    return [a + (b - a) * i / n for i in range(n + 1)]

# ---------------------------------------------------------------- Edison bases
# ANSI lamp base thread table (inches): medium 7 TPI, major 1.037/1.031, minor 0.971/0.965, R 0.047
# candelabra 10 TPI, major 0.465/0.460, minor 0.415/0.410, R 0.0312
E26 = dict(P=IN / 7, dmaj=1.034 * IN, dmin=0.968 * IN, H=24.0)
E12 = dict(P=IN / 10, dmaj=0.4625 * IN, dmin=0.4125 * IN, H=15.0)

def edison_rows(base):
    """Rows for an Edison base from the eyelet tip (z=0) to the shell lip, ending in a closing pole."""
    P = base["P"]; rb = (base["dmaj"] + base["dmin"]) / 4; A = (base["dmaj"] - base["dmin"]) / 4
    H = base["H"]; rmaj = rb + A
    s = rmaj / 13.13                                   # proportion scale (1.0 for E26)
    rows = [(0.0, 0.0, "solder")]
    for k in range(1, 6):                              # solder bump on the eyelet (center contact)
        a = k / 6 * math.pi / 2
        rows.append((1.2 * s * (1 - math.cos(a)), 4.0 * s * math.sin(a), "solder"))
    rows.append((1.25 * s, 5.4 * s, "solder"))         # eyelet flange
    rows.append((1.6 * s, 5.7 * s, "insul"))
    rows += [(2.2 * s, 7.2 * s, "insul"), (3.4 * s, 9.4 * s, "insul"), (4.6 * s, 10.9 * s, "insul"), (5.4 * s, 11.7 * s, "shell")]
    zt0 = 6.2 * s; zt1 = H - 3.0 * s
    rows.append((5.9 * s, 12.5 * s, "shell"))
    for z in frange(zt0, zt1, P / 14):
        rows.append((z, thread_fn(z, rb, A, P, zt0, zt1, 0.45 * P), "shell"))
    rows += [(H - 1.6 * s, rmaj, "shell"), (H - 0.9 * s, rmaj + 0.25 * s, "shell"), (H - 0.3 * s, rmaj + 0.35 * s, "shell"),
             (H, rmaj + 0.1 * s, "shell"), (H, 0.0, "shell")]
    return rows, rmaj

def add_edison(bm, base, N=96):
    rows, rmaj = edison_rows(base)
    lathe(bm, rows, N)
    return rmaj

# ---------------------------------------------------------------- profile helpers
def arc_rows(cz, R, a0, a1, n, mk, rz=None):
    """Sphere/ellipsoid arc rows, angle a from equator (rad), centre z=cz. rz = vertical semi-axis."""
    rz = rz or R
    out = []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        r = R * math.cos(a)
        out.append((cz + rz * math.sin(a), 0.0 if abs(a - math.pi / 2) < 1e-9 else r, mk))
    return out

def flare_rows(z0, r0, z1, r1, n, mk, p=1.6):
    return [(z0 + (z1 - z0) * i / n, r0 + (r1 - r0) * (i / n) ** p, mk) for i in range(n + 1)]

def fin_fn(rout, depth, nf, N, high=3):
    per = N // nf
    return lambda j, th: rout - (0.0 if (j % per) < high else depth)

# ---------------------------------------------------------------- lamp builders (z=0 at base tip)
def a_lamp(D, MOL, a0_deg, zH, rH):
    """LED A/G lamp: E26 base, white PC heat-sink housing, frosted diffuser (sphere of radius D/2)."""
    bm = bmesh.new(); add_edison(bm, E26)
    R = D / 2; zc = MOL - R; a0 = math.radians(a0_deg)
    zd = zc + R * math.sin(a0); rd = R * math.cos(a0)
    zH = zd - 1.2                                        # housing lip sits just below the diffuser edge
    rows = [(23.4, 0.0, "plastic"), (23.4, 12.9, "plastic"), (24.6, 13.6, "plastic")]
    rows += flare_rows(25.6, 13.8, zH, rH, 16, "plastic")[0:]
    rows += [(zH + 0.6, rH, "plastic"), (zH + 0.9, rd - 0.6, "frost"), (zd, rd, "frost")]
    rows += arc_rows(zc, R, a0, math.pi / 2, 40, "frost")[1:]
    lathe(bm, rows, 96)
    return bm

def br_lamp(D, MOL, zH, rH, zmax, Rz):
    bm = bmesh.new(); add_edison(bm, E26)
    R = D / 2
    rows = [(23.4, 0.0, "plastic"), (23.4, 12.9, "plastic"), (24.6, 13.6, "plastic")]
    rows += flare_rows(25.6, 13.8, zH, rH, 18, "plastic", p=1.4)
    rows += [(zH + 0.8, rH + 0.2, "plastic"), (zH + 1.2, rH - 0.5, "frost")]
    n = 14
    for i in range(1, n + 1):
        q = i / n
        rows.append((zH + 1.2 + (zmax - zH - 1.2) * q, rH - 0.5 + (R - rH + 0.5) * math.sin(math.pi / 2 * q), "frost"))
    rows += arc_rows(zmax, R, 0, math.pi / 2, 30, "frost", rz=Rz)[1:]
    lathe(bm, rows, 128)
    return bm

def par_lamp(D, MOL, zneck, rneck, zs0, rs0, zs1, rim, lens_h, nf=24, N=192, finned=True, body="alu"):
    """LED PAR: E26 base, insulating neck, heat-sink cone (with radial fins) to front rim, domed lens."""
    bm = bmesh.new(); add_edison(bm, E26)
    R = D / 2
    rows = [(23.4, 0.0, "plastic"), (23.4, 12.9, "plastic"), (24.6, 13.6, "plastic"), (zneck, rneck, "plastic")]
    rows.append((zneck + 0.6, rs0 - 1.2, body))
    n = 26
    for i in range(n + 1):
        q = i / n; z = zs0 + (zs1 - zs0) * q
        rout = rs0 + (R - 1.0 - rs0) * (q ** 1.15)
        depth = 0.12 * R * math.sin(math.pi * q) ** 0.7 if finned else 0.0
        depth = max(0.0, min(depth, 0.32 * rout))
        rows.append((z, fin_fn(rout, depth, nf, N) if finned and depth > 0.05 else rout, body))
    rows += [(zs1 + 0.4, R - 0.4, body), (zs1 + 1.2, R, body), (MOL - lens_h - 0.8, R, body),
             (MOL - lens_h - 0.2, R - 0.6, body), (MOL - lens_h, rim, "lens")]
    rows += arc_rows(MOL - lens_h, rim, 0, math.pi / 2, 16, "lens", rz=lens_h)[1:]
    lathe(bm, rows, N)
    return bm

def clear_envelope(bm, prof, t=0.6, N=96, xform=None):
    """Hollow glass envelope from an outer profile [(z, r)] (last point r=0 at apex). Inner wall offset by t."""
    outer = [(z, r, "glass") for z, r in prof]
    inner = []
    for z, r in reversed(prof):
        if r <= 1e-9: inner.append((z - t, 0.0, "glass"))
        else: inner.append((min(z, prof[-1][0] - t), max(r - t, 0.3), "glass"))
    lathe(bm, outer + inner, N, closed=True, xform=xform)

def filament_lamp_ST19():
    D = 19 / 8 * IN; MOL = 5.5 * IN; R = D / 2
    bm = bmesh.new(); add_edison(bm, E26)
    prof = [(23.0, 12.6), (25.5, 13.6), (30, 13.8), (38, 14.6), (48, 16.4)]
    ztop = MOL - R
    for i in range(1, 13):
        q = i / 12; z = 48 + (ztop - 48) * q
        prof.append((z, 16.4 + (R - 16.4) * (q ** 1.25)))
    for i in range(1, 25):
        a = math.pi / 2 * i / 24
        prof.append((ztop + R * 0.97 * math.sin(a) + (0.03 * R if i == 24 else 0.0), R * math.cos(a) if i < 24 else 0.0))
    clear_envelope(bm, prof)
    stem_top = 62.0
    lathe(bm, [(23.5, 0, "glass"), (23.5, 7.0, "glass"), (30, 4.0, "glass"), (stem_top - 2, 2.2, "glass"),
               (stem_top, 1.4, "glass"), (stem_top + 0.6, 0.0, "glass")], 24)
    rod(bm, (0, 0, stem_top), (0, 0, stem_top + 42), 0.35, "wire", 6)    # centre support wire
    for k in range(4):                                                    # 4 LED filament strips
        th = TAU * k / 4 + math.pi / 4
        x0, y0 = 2.0 * math.cos(th), 2.0 * math.sin(th); x1, y1 = 9.0 * math.cos(th), 9.0 * math.sin(th)
        rod(bm, (x0, y0, stem_top + 1), (x1, y1, stem_top + 38), 0.75, "fil", 8)
        rod(bm, (x1, y1, stem_top + 38), (0, 0, stem_top + 42), 0.25, "wire", 6)
    for sgn in (-1, 1):
        rod(bm, (sgn * 2.0, 0, 24), (sgn * 2.0, 0, stem_top + 1), 0.3, "wire", 6)
    return bm, dict(D=D, MOL=MOL)

def candle_lamp(D, MOL, flame=False):
    bm = bmesh.new(); add_edison(bm, E12)
    R = D / 2; z1 = 14.4; L = MOL - z1; zc = z1 + (0.38 if flame else 0.33) * L
    prof = [(z1, 5.6), (z1 + 1.5, 6.4)]
    n = 12
    for i in range(1, n + 1):
        q = i / n; z = z1 + 1.5 + (zc - z1 - 1.5) * q
        prof.append((z, 6.4 + (R - 6.4) * math.sin(math.pi / 2 * q) ** 0.8))
    n = 26
    for i in range(1, n + 1):
        s = i / n; z = zc + (MOL - zc) * s
        if flame: r = R * max(0.0, 1 - s ** 1.7) ** 1.05
        else: r = R * max(0.0, 1 - s ** 2.2) ** 0.55
        prof.append((z, r if i < n else 0.0))
    shear = None
    if flame:                                                            # bent "flame" tip
        def shear(co):
            s = max(0.0, (co[2] - zc) / (MOL - zc))
            return [co[0] + 5.5 * s ** 3, co[1], co[2]]
    clear_envelope(bm, prof, t=0.55, N=72, xform=shear)
    st = z1 + 14
    lathe(bm, [(z1 - 0.3, 0, "glass"), (z1 - 0.3, 4.6, "glass"), (z1 + 5, 2.4, "glass"), (st, 1.4, "glass"), (st + 0.5, 0.0, "glass")], 20)
    top = MOL - (14 if flame else 22)
    for sgn in (-1, 1):
        rod(bm, (sgn * 1.0, 0, st), (sgn * 3.2, 0, st + 6), 0.25, "wire", 6)
        rod(bm, (sgn * 1.8, 0, 14.5), (sgn * 1.0, 0, st), 0.25, "wire", 6)
    if flame:
        rod(bm, (-3.2, 0, st + 6), (0.0, 0, top), 0.7, "fil", 8); rod(bm, (3.2, 0, st + 6), (0.0, 0, top), 0.7, "fil", 8)
    else:
        rod(bm, (-3.2, 0, st + 6), (-3.2, 0, top), 0.7, "fil", 8); rod(bm, (3.2, 0, st + 6), (3.2, 0, top), 0.7, "fil", 8)
        rod(bm, (-3.2, 0, top), (3.2, 0, top), 0.25, "wire", 6)
    return bm

def pin_rows_round(L, r, mk, base_z):
    """Straight bi-pin, rounded tip at z=base_z-L..base_z."""
    z0 = base_z - L
    rows = [(z0, 0.0, mk), (z0 + 0.15 * r, 0.55 * r, mk), (z0 + 0.45 * r, 0.88 * r, mk), (z0 + r, r, mk), (base_z + 1.0, r, mk), (base_z + 1.0, 0.0, mk)]
    return rows

def mr16_gu53():
    D, C = 50.5, 45.5; R = D / 2
    pinL = 8.0; zb = pinL
    bm = bmesh.new()
    for sgn in (-1, 1):                                    # GU5.3: 5.33 mm spacing, 1.5 mm pins
        lathe(bm, pin_rows_round(pinL, 0.75, "pin", zb), 16, cx=sgn * 5.33 / 2)
    rows = [(zb, 0.0, "ceram"), (zb, 8.6, "ceram"), (zb + 0.6, 9.4, "ceram"), (zb + 7.5, 9.6, "ceram"), (zb + 8.0, 10.6, "alu")]
    zs0 = zb + 8.0; zs1 = C - 3.6; N = 128; nf = 16
    n = 18
    for i in range(1, n + 1):
        q = i / n; z = zs0 + (zs1 - zs0) * q
        rout = 10.6 + (R - 10.6) * q ** 1.05
        depth = min(0.3 * rout, 0.16 * R * math.sin(math.pi * q) ** 0.7)
        rows.append((z, fin_fn(rout, depth, nf, N) if depth > 0.05 else rout, "alu"))
    rows += [(zs1 + 0.5, R, "alu"), (C - 1.4, R, "alu"), (C - 1.0, R - 0.9, "lens")]
    rows += arc_rows(C - 1.0, R - 0.9, 0, math.pi / 2, 10, "lens", rz=1.0)[1:]
    lathe(bm, rows, N)
    return bm, dict(D=D, C=C)

def gu10_pins(bm, zb):
    """GU10: 10 mm pin spacing; pin = 5.0 mm head disc on a 3.4 mm shank (twist-lock peg)."""
    for sgn in (-1, 1):
        rows = [(0.0, 0.0, "pin"), (0.0, 2.1, "pin"), (0.25, 2.5, "pin"), (1.3, 2.5, "pin"), (1.6, 2.2, "pin"),
                (1.8, 1.7, "pin"), (zb + 1.0, 1.7, "pin"), (zb + 1.0, 0.0, "pin")]
        lathe(bm, rows, 20, cx=sgn * 5.0)

def gu10_spot():
    D, C = 50.0, 55.0; R = D / 2; zb = 6.4
    bm = bmesh.new(); gu10_pins(bm, zb)
    rows = [(zb, 0.0, "ceram"), (zb, 11.9, "ceram"), (zb + 0.6, 12.5, "ceram"), (zb + 9.5, 12.5, "ceram"), (zb + 10.2, 13.2, "alu")]
    zs0 = zb + 10.2; zs1 = C - 3.8; N = 128; nf = 16
    n = 18
    for i in range(1, n + 1):
        q = i / n; z = zs0 + (zs1 - zs0) * q
        rout = 13.2 + (R - 13.2) * q ** 1.1
        depth = min(0.28 * rout, 0.15 * R * math.sin(math.pi * q) ** 0.7)
        rows.append((z, fin_fn(rout, depth, nf, N) if depth > 0.05 else rout, "alu"))
    rows += [(zs1 + 0.5, R, "alu"), (C - 1.6, R, "alu"), (C - 1.2, R - 0.9, "lens")]
    rows += arc_rows(C - 1.2, R - 0.9, 0, math.pi / 2, 10, "lens", rz=1.2)[1:]
    lathe(bm, rows, N)
    return bm, dict(D=D, C=C)

def par16_gu10():
    D, C = 50.0, 53.0; R = D / 2; zb = 6.4
    bm = bmesh.new(); gu10_pins(bm, zb)
    rows = [(zb, 0.0, "plastic"), (zb, 11.9, "plastic"), (zb + 0.6, 12.5, "plastic"), (zb + 8.5, 12.6, "plastic")]
    rows += flare_rows(zb + 9.5, 13.4, C - 7.0, R - 0.6, 18, "plastic", p=1.8)[0:]
    rows += [(C - 6.0, R, "plastic"), (C - 2.4, R, "plastic"), (C - 2.0, R - 1.0, "lens")]
    rows += arc_rows(C - 2.0, R - 1.0, 0, math.pi / 2, 12, "lens", rz=2.0)[1:]
    lathe(bm, rows, 96)
    return bm, dict(D=D, C=C)

def t8_tube():
    MOL = 47.78 * IN; D = 1.0 * IN; R = D / 2
    pinL = 6.6; cap = 22.0; rc = R + 0.3
    bm = bmesh.new()
    for zend, sgn in ((0.0, 1), (MOL, -1)):
        for px in (-12.7 / 2, 12.7 / 2):                    # G13: 12.7 mm spacing, 2.35 mm pins
            rows = pin_rows_round(pinL, 2.35 / 2, "pin", pinL)
            xf = (lambda co, zend=zend, sgn=sgn: [co[0], co[1], zend + sgn * co[2]])
            lathe(bm, rows, 12, cx=px, xform=xf)
    def side(mk, th, z):                                     # LED tube: aluminium back half, frosted front half
        if mk == "frost": return "frost" if math.sin(th) > 0 else "alu"
        return mk
    zf0 = pinL; zf1 = MOL - pinL
    rows = [(zf0, 0.0, "insul"), (zf0, 9.0, "alu"), (zf0 + 0.3, rc - 0.9, "alu"), (zf0 + 1.2, rc, "alu"),
            (zf0 + cap, rc, "alu"), (zf0 + cap + 0.4, R, "frost"),
            (zf1 - cap - 0.4, R, "alu"), (zf1 - cap, rc, "alu"), (zf1 - 1.2, rc, "alu"), (zf1 - 0.3, rc - 0.9, "alu"),
            (zf1, 9.0, "insul"), (zf1, 0.0, "insul")]
    lathe(bm, rows, 48, matfun=side)
    # fibre insulator discs on both end faces
    return bm, dict(D=D, MOL=MOL)

def keyless_socket():
    D = 1.75 * IN; H = 1.47 * IN; R = D / 2
    sock_maj = 1.049 * IN; sock_min = 0.983 * IN           # socket shell (female) thread table, medium
    rb = (sock_maj + sock_min) / 4; A = (sock_maj - sock_min) / 4; P = IN / 7
    zt1 = H - 2.5; zt0 = H - 22.0; zfloor = zt0 - 1.5
    bm = bmesh.new()
    rows = [(0.0, 0.0, "porc"), (0.0, 6.5, "porc"), (1.5, 6.5, "porc"), (1.5, R - 3.0, "porc"), (0.0, R - 3.0, "porc"),
            (0.0, R - 1.0, "porc"), (1.0, R, "porc"), (H - 1.2, R, "porc"), (H, R - 1.2, "porc"),
            (H, rb + A + 2.2, "porc"), (H - 0.6, rb + A + 1.0, "shell"), (H - 1.2, rb + A + 0.3, "shell")]
    for z in reversed(frange(zt0, zt1, P / 14)):
        rows.append((z, thread_fn(z, rb, A, P, zt0, zt1, 0.45 * P, external=False), "shell"))
    rows += [(zfloor, rb - A, "porc"), (zfloor, 6.2, "porc"), (zfloor + 1.0, 5.2, "pin"), (zfloor + 2.0, 4.6, "pin"),
             (zfloor + 2.2, 0.0, "pin")]
    lathe(bm, rows, 96)
    return bm, dict(D=D, H=H)

# ---------------------------------------------------------------- output
def to_object(bm, name):
    for v in bm.verts: v.co *= MM
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    mats = M()
    for k in ORDER: me.materials.append(mats[k])
    for p in me.polygons: p.use_smooth = True
    try: me.set_sharp_from_angle(angle=math.radians(25))
    except Exception: pass
    return o, nonman

def dims(o):
    from mathutils import Vector
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return (max(v.x for v in bb) - min(v.x for v in bb)) / MM, (max(v.y for v in bb) - min(v.y for v in bb)) / MM, (max(v.z for v in bb) - min(v.z for v in bb)) / MM

S = {
 "c7820": {"label": "ANSI C78.20-2003 lamp outlines (A15 C78.20-204, A19 C78.20-211, A21 C78.20-216)", "url": "https://law.resource.org/pub/us/cfr/ibr/inc/ansi/ansi.nema.c78.20.2003.pdf"},
 "thread": {"label": "Engineers Edge - lamp base / socket screw thread table (ANSI)", "url": "https://ns2.engineersedge.com/hardware/light_lamp_socket_threads_table__15841.htm"},
 "edison": {"label": "Wikipedia - Edison screw (E26/E12 sizes, 7 TPI medium)", "url": "https://en.wikipedia.org/wiki/Edison_screw"},
 "eighths": {"label": "Lightopedia - lamp size reference (designation = diameter in 1/8 in)", "url": "https://www.lightopedia.com/lamp-size-reference"},
 "br30": {"label": "McMaster-Carr BR30 LED bulbs (3 3/4 in dia, 5-5 1/2 in long)", "url": "https://www.mcmaster.com/light-bulbs/bulb-shape-number~br30/"},
 "br40": {"label": "McMaster-Carr BR40 LED bulbs (5 in dia, 6 3/8-6 7/16 in long)", "url": "https://www.mcmaster.com/light-bulbs/bulb-shape-number~br40/"},
 "par": {"label": "McMaster-Carr PAR LED bulbs (PAR20/PAR30L/PAR38 dia & length)", "url": "https://www.mcmaster.com/par-shape-light-bulbs"},
 "g25": {"label": "McMaster-Carr G25 LED bulbs (3 1/8 in dia, 4 1/2 in long)", "url": "https://www.mcmaster.com/light-bulbs/bulb-shape-number~g25"},
 "b11": {"label": "B11 LED filament candle spec (1 3/8 in dia, MOL 3 31/32 in)", "url": "https://www.relyonpdi.com/products/satco-s21268"},
 "ca10": {"label": "CA10 LED candelabra spec sheet (MOL 4.72 in)", "url": "https://media.satco.com/specsheets/pdf/S21883.pdf"},
 "st19": {"label": "ST19 LED filament spec sheet (MOL 5.5 in)", "url": "https://appshopfy.feit.com/storage/files/pdfs/ST19-CL-VG-LED_SpecSheet.pdf"},
 "mr16": {"label": "MR16 GU5.3 LED spot datasheet (D 50.5 mm, C 45.5 mm)", "url": "https://www.signify.com/api/assets/v1/file/Signify/content/929001280491_EU.en_AA.PROF.FP-1/LEDspots_5W_MR16_830_60D.pdf"},
 "bipin": {"label": "Wikipedia - Bi-pin lamp base (GU5.3 5.33 mm, GU10 10 mm, G13 12.7 mm / 2.35 mm pins)", "url": "https://en.wikipedia.org/wiki/Bi-pin_lamp_base"},
 "gu10": {"label": "GU10 PAR16 LED spot datasheet (D 50 mm, C 55 mm)", "url": "https://images.philips.com/is/content/PhilipsConsumer/PDFDownloads/Argentine/Technical%2DDownloads/ODLI20161010%5F103%2DUPD%2Des%5FAR%2DMASTER%2DLEDspotMV%2DD%2D5.5%2D50W%2DGU10%2D827%2D25D%2DFicha%2DT%C3%A9cnica.pdf"},
 "par16": {"label": "PAR16 GU10 LED spot datasheet (D 50 mm, C 53 mm)", "url": "https://www.assets.lighting.philips.com/is/content/PhilipsLighting/fp929001300604-pss-global"},
 "t8": {"label": "4 ft T8 LED tube spec sheet (MOL 47.8 in, 1 in dia, G13)", "url": "https://cdn.shopify.com/s/files/1/0011/5517/0351/files/PRE-54019_Spec_Sheet.pdf"},
 "sock": {"label": "Keyless medium-base porcelain lampholder (1.750 in dia x 1.470 in high)", "url": "https://www.stoneway.com/Leviton-Incandescent/c4726-m4508"},
}

E26_SPEC = [["Base", "E26 medium screw (E26/24), 7 TPI (3.63 mm pitch), rounded thread, Ø26.2 mm major"]]
E12_SPEC = [["Base", "E12 candelabra screw, 10 TPI (2.54 mm pitch), rounded thread, Ø11.8 mm major"]]

def models():
    I = IN
    L = []
    def A(slug, nm, desig, D, MOL, a0, zH, rH, src, kw, extra=""):
        L.append(dict(slug=slug, build=lambda: (a_lamp(D, MOL, a0, zH, rH), dict(D=D, MOL=MOL)), name=nm, desig=desig, base="E26",
                      std="ANSI C78.20 / C79.1 outline · ANSI C81.61 E26 base", src=src, kw=kw, D=D, MOL=MOL,
                      summary=f"LED {desig} replacement lamp with an E26 medium screw base: true 7 TPI rounded Edison thread on a nickel-plated shell, black glass insulator and soldered centre contact, white polycarbonate heat-sink housing and frosted diffuser dome.{extra}"))
    A("lamps-a19-e26", "A19 LED lamp, E26 base", "A19", 19 / 8 * I, 112.7, -45, 60.2, 22.4, ["c7820", "eighths", "thread"], "a19 standard household bulb e26 medium base led 60w equivalent")
    A("lamps-a21-e26", "A21 LED lamp, E26 base", "A21", 21 / 8 * I, 134.9, -45, 77.0, 24.6, ["c7820", "eighths", "thread"], "a21 large household bulb e26 led 100w equivalent")
    A("lamps-a15-e26", "A15 LED lamp, E26 base", "A15", 15 / 8 * I, 88.9, -50, 46.0, 16.2, ["c7820", "eighths", "thread"], "a15 appliance fridge fan bulb e26 led")
    A("lamps-g25-e26", "G25 LED globe lamp, E26 base", "G25", 25 / 8 * I, 4.5 * I, -60, 39.4, 20.6, ["g25", "eighths", "thread"], "g25 globe vanity bathroom bulb e26 led")
    L.append(dict(slug="lamps-br30-e26", name="BR30 LED reflector lamp, E26 base", desig="BR30", base="E26", D=3.75 * I, MOL=5.375 * I,
                  build=lambda: (br_lamp(3.75 * I, 5.375 * I, 66.0, 34.0, 5.375 * I - 25.5, 25.5), {}), std="ANSI C78.21 / C79.1 outline · ANSI C81.61 E26 base",
                  src=["br30", "eighths", "thread"], kw="br30 recessed can downlight flood bulb e26 led",
                  summary="LED BR30 bulged-reflector flood lamp for 5-6 in recessed cans: E26 screw base with true Edison thread, white heat-sink neck and a wide frosted dome."))
    L.append(dict(slug="lamps-br40-e26", name="BR40 LED reflector lamp, E26 base", desig="BR40", base="E26", D=5.0 * I, MOL=6.4375 * I,
                  build=lambda: (br_lamp(5.0 * I, 6.4375 * I, 78.0, 43.0, 6.4375 * I - 33.0, 33.0), {}), std="ANSI C78.21 / C79.1 outline · ANSI C81.61 E26 base",
                  src=["br40", "eighths", "thread"], kw="br40 flood bulb recessed 6 inch can e26 led",
                  summary="LED BR40 bulged-reflector flood lamp: E26 screw base with true Edison thread, white heat-sink neck and a 5 in frosted dome."))
    L.append(dict(slug="lamps-par20-e26", name="PAR20 LED lamp, E26 base", desig="PAR20", base="E26", D=2.5 * I, MOL=3.375 * I,
                  build=lambda: (par_lamp(2.5 * I, 3.375 * I, 29.0, 14.4, 30.0, 15.5, 3.375 * I - 8.0, 2.5 * I / 2 - 1.6, 2.5, nf=16, N=128), {}),
                  std="ANSI C78.21 / C79.1 outline · ANSI C81.61 E26 base", src=["par", "eighths", "thread"], kw="par20 spot flood track light e26 led",
                  summary="LED PAR20 spot: E26 base with true Edison thread, insulating neck, finned aluminium heat-sink body and a polycarbonate front lens."))
    L.append(dict(slug="lamps-par30l-e26", name="PAR30 long-neck LED lamp, E26 base", desig="PAR30L", base="E26", D=3.75 * I, MOL=4.625 * I,
                  build=lambda: (par_lamp(3.75 * I, 4.625 * I, 52.0, 15.2, 53.0, 17.5, 4.625 * I - 10.0, 3.75 * I / 2 - 2.0, 3.5, nf=20, N=160), {}),
                  std="ANSI C78.21 / C79.1 outline · ANSI C81.61 E26 base", src=["par", "eighths", "thread"], kw="par30 long neck par30l flood track recessed e26 led",
                  summary="LED PAR30 long-neck flood: E26 base with true Edison thread on an extended neck, finned aluminium heat-sink body and a domed polycarbonate lens."))
    L.append(dict(slug="lamps-par38-e26", name="PAR38 LED lamp, E26 base", desig="PAR38", base="E26", D=4.75 * I, MOL=5.3125 * I,
                  build=lambda: (par_lamp(4.75 * I, 5.3125 * I, 33.0, 16.5, 34.0, 19.0, 5.3125 * I - 12.0, 4.75 * I / 2 - 2.4, 4.5, nf=24, N=192), {}),
                  std="ANSI C78.21 / C79.1 outline · ANSI C81.61 E26 base", src=["par", "eighths", "thread"], kw="par38 outdoor flood spot security light e26 led",
                  summary="LED PAR38 flood: E26 base with true Edison thread, finned aluminium heat-sink cone (24 radial fins) and a domed polycarbonate lens."))
    L.append(dict(slug="lamps-st19-e26-filament", name="ST19 LED filament lamp, E26 base", desig="ST19", base="E26", D=19 / 8 * I, MOL=5.5 * I,
                  build=filament_lamp_ST19, std="ANSI C78.20 / C79.1 outline · ANSI C81.61 E26 base", src=["st19", "eighths", "thread"],
                  kw="st19 edison vintage filament bulb clear e26 led",
                  summary="Vintage-style ST19 LED filament lamp: hollow clear-glass envelope with glass stem, support wires and four LED filament strips, on an E26 base with true Edison thread."))
    L.append(dict(slug="lamps-b11-e12", name="B11 LED filament candle, E12 base", desig="B11", base="E12", D=11 / 8 * I, MOL=(3 + 31 / 32) * I,
                  build=lambda: (candle_lamp(11 / 8 * I, (3 + 31 / 32) * I, False), {}), std="ANSI C78.20 / C79.1 outline · ANSI C81.61 E12 base",
                  src=["b11", "eighths", "thread"], kw="b11 candelabra chandelier torpedo candle bulb e12 led filament",
                  summary="B11 blunt-tip candle lamp: hollow clear glass, glass stem and two LED filament strips on an E12 candelabra base with true 10 TPI Edison thread."))
    L.append(dict(slug="lamps-ca10-e12-flame", name="CA10 flame-tip LED candle, E12 base", desig="CA10", base="E12", D=10 / 8 * I, MOL=4.72 * I,
                  build=lambda: (candle_lamp(10 / 8 * I, 4.72 * I, True), {}), std="ANSI C78.20 / C79.1 outline · ANSI C81.61 E12 base",
                  src=["ca10", "eighths", "thread"], kw="ca10 flame tip bent tip candle chandelier bulb e12 led",
                  summary="CA10 bent (flame) tip candle lamp: hollow clear glass with the characteristic off-axis tip, LED filaments on a glass stem, E12 candelabra base with true 10 TPI Edison thread."))
    L.append(dict(slug="lamps-mr16-gu5_3", name="MR16 LED spot, GU5.3 bi-pin", desig="MR16", base="GU5.3", D=50.5, MOL=45.5, build=mr16_gu53,
                  std="IEC 60061-1 GU5.3 cap · MR16 (2 in) outline", src=["mr16", "bipin"], kw="mr16 gu5.3 12v bi-pin spot halogen replacement led",
                  summary="12 V MR16 LED spot: two 1.5 mm brass pins at 5.33 mm spacing in a ceramic neck, finned aluminium heat-sink reflector body and a flat front lens."))
    L.append(dict(slug="lamps-gu10-spot", name="GU10 LED spot (MR16 format)", desig="GU10", base="GU10", D=50.0, MOL=55.0, build=gu10_spot,
                  std="IEC 60061-1 GU10 cap · 50 mm (2 in) spot outline", src=["gu10", "bipin"], kw="gu10 twist lock spot downlight 120v 230v led",
                  summary="Mains-voltage GU10 LED spot: twist-lock pins (5 mm heads on 3.4 mm shanks) at 10 mm spacing in a ceramic neck, finned aluminium body, flat front lens."))
    L.append(dict(slug="lamps-par16-gu10", name="PAR16 LED lamp, GU10 base", desig="PAR16", base="GU10", D=50.0, MOL=53.0, build=par16_gu10,
                  std="IEC 60061-1 GU10 cap · PAR16 outline", src=["par16", "bipin"], kw="par16 gu10 spot track light led",
                  summary="PAR16 LED spot with a GU10 twist-lock base: white polycarbonate housing flaring to a 2 in domed front lens."))
    L.append(dict(slug="lamps-t8-4ft-g13", name="T8 4 ft LED tube, G13 bi-pin", desig="T8", base="G13", D=1.0 * I, MOL=47.78 * I, build=t8_tube,
                  std="IEC 60061-1 G13 cap · T8 (1 in) 4 ft tube", src=["t8", "bipin"], kw="t8 4ft 48 in led tube g13 medium bi-pin fluorescent replacement",
                  summary="4 ft T8 LED tube: aluminium back half, frosted diffuser front half, aluminium end caps with fibre insulators and G13 bi-pins (12.7 mm spacing, 2.35 mm pins)."))
    L.append(dict(slug="lamps-e26-keyless-socket", name="E26 keyless lampholder (porcelain)", desig="E26 socket", base="E26 socket", D=1.75 * I, MOL=1.47 * I,
                  build=keyless_socket, std="ANSI C81.61/C81.63 medium socket thread", src=["sock", "thread"], kw="e26 keyless lamp holder socket porcelain ceiling medium base",
                  summary="Keyless medium-base (E26) porcelain lampholder: unglazed porcelain body with a nickel-plated screw shell carrying the true 7 TPI socket thread and a brass centre contact."))
    return L

def run():
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True); os.makedirs(os.path.join(ROOT, "thumbs"), exist_ok=True)
    M()
    only = os.environ.get("LAMPS_ONLY")
    entries = []; report = []
    for m in models():
        if only and m["slug"] not in only.split(","): continue
        G['clear_scene_objects']()
        bm, info = m["build"]()
        o, nonman = to_object(bm, m["slug"])
        dx, dy, dz = dims(o)
        slug = m["slug"]
        G['export_glb'](o, os.path.join(ROOT, "models", slug + ".glb"))
        if slug.startswith("lamps-t8"):
            o.rotation_euler = (0, math.radians(90), 0)
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=62, azim=-12)
        else:
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), elev=(38 if "socket" in slug else 16), azim=-32)
        tris = G['tri_count'](o)
        D = m["D"]; MOL = m["MOL"]
        isin = lambda mm: f"{mm / IN:.2f} in"
        specs = [["Designation", m["desig"]], ["Max diameter", f"{D:.1f} mm ({isin(D)})"],
                 ["MOL (max overall length)" if "socket" not in slug else "Height", f"{MOL:.1f} mm ({isin(MOL)})"]]
        if m["base"] == "E26": specs += E26_SPEC
        elif m["base"] == "E12": specs += E12_SPEC
        elif m["base"] == "GU5.3": specs += [["Base", "GU5.3 bi-pin, 5.33 mm centres, Ø1.5 mm pins"]]
        elif m["base"] == "GU10": specs += [["Base", "GU10 twist-lock bi-pin, 10 mm centres"]]
        elif m["base"] == "G13": specs += [["Base", "G13 medium bi-pin, 12.7 mm centres, Ø2.35 mm pins"]]
        else: specs += [["Thread", "Medium (E26) socket shell, 7 TPI, Ø26.6 mm major"], ["Mounting", "Fits 3 1/4 in or 4 in outlet box (keyless, back-wired)"]]
        specs += [["Modelled size", f"Ø{max(dx, dy):.1f} × {dz:.1f} mm"], ["Origin", "Base contact end at z=0, lamp axis +Z" if "t8" not in slug else "Pin tips at x ends"]]
        entries.append({
            "slug": slug, "name": m["name"], "family": "LED replacement lamps & lampholder", "standard": m["std"], "category": "Electrical",
            "key": f"{m['desig']} · Ø{D:.1f} mm · {'H' if 'socket' in slug else 'MOL'} {MOL:.1f} mm · {m['base']}",
            "keywords": m["kw"], "summary": m["summary"], "specs": specs, "tris": tris,
            "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg", "orbit": "20deg 75deg auto",
            "sources": [S[k] for k in m["src"]][:3],
            "reference": "Bulb designation = max diameter in eighths of an inch (ANSI C79.1); MOL from the cited ANSI C78.20 outline or spec sheet; Edison thread from the ANSI lamp-base thread table.",
        })
        report.append(dict(slug=slug, tris=tris, nonmanifold_edges=nonman, size_mm=[round(dx, 2), round(dy, 2), round(dz, 2)]))
        print("BUILT", slug, tris, nonman, round(dx, 2), round(dy, 2), round(dz, 2), flush=True)
    if not only: G['save_catalog'](NAME, entries)
    return report

try:
    rep = run()
    G['mark_done'](NAME, {"ok": True, "models": rep})
except Exception:
    tb = traceback.format_exc(); print(tb)
    G['mark_done'](NAME, {"ok": False, "error": tb})
