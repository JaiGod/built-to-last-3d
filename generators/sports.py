"""Built to Last - Sports family generator (balls & puck sized by governing-body rules).
Run:  blender -b generators/studio.blend --python generators/sports.py
All geometry is built in millimetres and scaled to metres at the end.
Textures are computed procedurally with numpy and packed (exported as embedded JPEG <= 1024 px).
"""
import os, sys, math, json, traceback, time
import numpy as np
try:
    import bpy, bmesh
    from mathutils import Vector
    HAVE_BPY = True
except ImportError:
    HAVE_BPY = False

ROOT = r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME = "sports"
TAU = 2 * math.pi
IN = 25.4
G = {}

# ======================================================================
# numpy helpers (no bpy)
# ======================================================================
def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)

def bowl(d, hw, depth):
    x = np.clip(d / hw, 0.0, 1.0)
    return -depth * (1 - x * x) ** 2

def _hash(ix, iy, iz, seed):
    h = (ix * 73856093) ^ (iy * 19349663) ^ (iz * 83492791) ^ ((seed * 2654435761) & 0xffffffff)
    h = h & 0xffffffff
    h = ((h ^ (h >> 16)) * 0x45d9f3b) & 0xffffffff
    h = ((h ^ (h >> 16)) * 0x45d9f3b) & 0xffffffff
    h = h ^ (h >> 16)
    return (h & 0xffffff) / 16777216.0

def worley(P, c, seed):
    Q = P / c
    B = np.floor(Q).astype(np.int64)
    F1 = np.full(len(P), 9.0); F2 = np.full(len(P), 9.0)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                cx = B[:, 0] + dx; cy = B[:, 1] + dy; cz = B[:, 2] + dz
                fx = cx + _hash(cx, cy, cz, seed) - Q[:, 0]
                fy = cy + _hash(cx, cy, cz, seed + 1) - Q[:, 1]
                fz = cz + _hash(cx, cy, cz, seed + 2) - Q[:, 2]
                d = np.sqrt(fx * fx + fy * fy + fz * fz)
                F2 = np.minimum(F2, np.maximum(F1, d)); F1 = np.minimum(F1, d)
    return F1 * c, F2 * c

def value_noise(P, c, seed):
    Q = P / c
    B = np.floor(Q); f = Q - B; B = B.astype(np.int64)
    w = f * f * (3 - 2 * f)
    out = np.zeros(len(P))
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                wt = (w[:, 0] if dx else 1 - w[:, 0]) * (w[:, 1] if dy else 1 - w[:, 1]) * (w[:, 2] if dz else 1 - w[:, 2])
                out += wt * _hash(B[:, 0] + dx, B[:, 1] + dy, B[:, 2] + dz, seed)
    return out

def rot_from_to(a, b):
    a = np.asarray(a, float); a = a / np.linalg.norm(a)
    b = np.asarray(b, float); b = b / np.linalg.norm(b)
    v = np.cross(a, b); c = float(np.dot(a, b)); s = np.linalg.norm(v)
    if s < 1e-12:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * ((1 - c) / (s * s))

def srgb(*c):
    return np.array(c, float)

# ---------------- profiles (lathe around z, t in [0, pi], t=0 at bottom pole) ----------------
def sphere_prof(R):
    def prof(t):
        t = np.asarray(t, float)
        return R * np.sin(t), -R * np.cos(t), np.sin(t), -np.cos(t), np.full_like(t, R)
    return prof

def ogive_prof(b, c, k):
    """r = b sin(t)^(2k), z = -c cos t   (k = 0.5 is an ellipse; k > 0.5 is more pointed)."""
    def prof(t):
        t = np.asarray(t, float)
        s = np.clip(np.sin(t), 1e-9, 1.0)
        r = b * s ** (2 * k); z = -c * np.cos(t)
        dr = b * 2 * k * s ** (2 * k - 1) * np.cos(t); dz = c * np.sin(t)
        n = np.sqrt(dr * dr + dz * dz)
        return r, z, dz / n, -dr / n, n
    return prof

def solve_football_k(b, c, long_circ):
    t = np.linspace(0, math.pi, 20001)
    def L(k):
        _, _, _, _, ds = ogive_prof(b, c, k)(t)
        return 2 * np.trapezoid(ds, t) if hasattr(np, "trapezoid") else 2 * np.trapz(ds, t)
    lo, hi = 0.5, 1.2
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if L(m) > long_circ: lo = m
        else: hi = m
    k = 0.5 * (lo + hi)
    return k, L(k)

# ---------------- surface functions: fn(P, N, U, V, geo) -> (h_mm, col or None) ----------------
WHITE_PANEL = srgb(0.93, 0.93, 0.91)
BLACK_PANEL = srgb(0.035, 0.035, 0.04)

def soccer_fn(R, gsp):
    PHI = (1 + 5 ** 0.5) / 2
    def cyc(v):
        x, y, z = v
        return [(x, y, z), (y, z, x), (z, x, y)]
    verts = []
    for s1 in (-1, 1):
        for s2 in (-1, 1):
            verts += cyc((0, s1 * 1, s2 * 3 * PHI))
            for s3 in (-1, 1):
                verts += cyc((s1 * 1, s2 * (2 + PHI), s3 * 2 * PHI))
                verts += cyc((s1 * PHI, s2 * 2, s3 * PHI ** 3))
    V = np.unique(np.round(np.array(verts, float), 9), axis=0)
    assert len(V) == 60, len(V)
    pent = []
    for s1 in (-1, 1):
        for s2 in (-1, 1):
            pent += cyc((0, s1, s2 * PHI))
    hexa = [(a, b, c) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]
    for s1 in (-1, 1):
        for s2 in (-1, 1):
            hexa += cyc((0, s1 * PHI, s2 / PHI))
    Nn = np.array(pent + hexa, float); Nn /= np.linalg.norm(Nn, axis=1)[:, None]
    kind = np.array([0] * 12 + [1] * 20)
    h = (Nn @ V.T).max(1)
    cnt = ((Nn @ V.T) > h[:, None] - 1e-6).sum(1)
    assert all(cnt[:12] == 5) and all(cnt[12:] == 6), cnt
    M = rot_from_to(Nn[0], (0, 0, 1))          # put a pentagon centre on the texture pole
    Nn = Nn @ M.T
    NH = Nn / h[:, None]
    MN = np.linalg.norm(NH[:, None, :] - NH[None, :, :], axis=2)
    np.fill_diagonal(MN, 1.0)
    def fn(P, N, U, V_, geo):
        S = N @ NH.T
        f = S.argmax(1); ar = np.arange(len(N))
        q = (S[ar, f][:, None] - S) / MN[f]
        q[ar, f] = np.inf
        d = np.arcsin(np.clip(q.min(1), 0, 1)) * R
        hw = 1.7
        if geo:
            return bowl(d, max(hw, 1.5 * gsp), 1.1), None
        hcr = bowl(d, hw, 1.1)
        col = np.where((kind[f] == 0)[:, None], BLACK_PANEL, WHITE_PANEL)
        col = col * (1 - 0.30 * (1 - smoothstep(0.0, 1.7, d)))[:, None]
        col = col * (0.975 + 0.025 * value_noise(P, 2.5, 3))[:, None]
        return hcr, col
    return fn

def basket_fn(R, gsp, hw=3.0, alpha=58.0):
    a = math.radians(alpha)
    q = np.array([math.cos(a / 2), 0.0, math.sin(a / 2)])  # centre of a half-cap panel -> texture pole
    M = rot_from_to(q, (0, 0, 1))
    ORANGE = srgb(0.78, 0.30, 0.09); CH = srgb(0.03, 0.03, 0.03)
    def fn(P, N, U, V_, geo):
        L = N @ M
        x, y, z = L[:, 0], L[:, 1], L[:, 2]
        d = np.minimum(np.minimum(np.abs(np.arcsin(np.clip(z, -1, 1))), np.abs(np.arcsin(np.clip(x, -1, 1)))),
                       np.abs(np.arccos(np.clip(np.abs(x), 0, 1)) - a)) * R
        if geo:
            tw = max(0.5, gsp)
            return -0.9 * (1 - smoothstep(hw - tw, hw + tw, d)), None
        chan = 1 - smoothstep(hw - 0.3, hw + 0.3, d)
        hch = -0.9 * (1 - smoothstep(hw - 0.5, hw + 0.5, d))
        F1, F2 = worley(P, 2.3, 11)
        e = smoothstep(0.0, 0.85, F2 - F1)
        h = hch + 0.22 * e * (1 - chan)
        col = ORANGE[None, :] * (0.86 + 0.14 * e)[:, None] * (0.95 + 0.05 * value_noise(P, 9.0, 5))[:, None]
        col = col * (1 - chan)[:, None] + CH[None, :] * chan[:, None]
        return h, col
    return fn

def volley_fn(R, gsp):
    t15 = math.radians(15); c15, s15 = math.cos(t15), math.sin(t15)
    def fn(P, N, U, V_, geo):
        A = np.abs(N); k = A.argmax(1); ar = np.arange(len(N))
        ck = A[ar, k]; c2 = N[ar, (k + 2) % 3]
        c1 = A[ar, (k + 1) % 3]; c2a = A[ar, (k + 2) % 3]
        ds = np.minimum(np.abs(c2 * c15 - ck * s15), np.abs(c2 * c15 + ck * s15))
        dc = np.minimum(np.abs(ck - c1), np.abs(ck - c2a)) / math.sqrt(2)
        d = np.arcsin(np.clip(np.minimum(ds, dc), 0, 1)) * R
        if geo:
            return bowl(d, max(1.1, 1.5 * gsp), 0.6), None
        h = bowl(d, 1.1, 0.6) + 0.03 * value_noise(P, 0.8, 21)
        col = WHITE_PANEL[None, :] * (1 - 0.25 * (1 - smoothstep(0, 1.1, d)))[:, None]
        col = col * (0.98 + 0.02 * value_noise(P, 4.0, 2))[:, None]
        return h, col
    return fn

def seam_curve(b, M=3000):
    a = 1 - b
    t = np.linspace(0, TAU, M, endpoint=False)
    C = np.stack([a * np.cos(t) + b * np.cos(3 * t), a * np.sin(t) - b * np.sin(3 * t),
                  2 * math.sqrt(a * b) * np.sin(2 * t)], 1)
    C /= np.linalg.norm(C, axis=1)[:, None]
    T = np.roll(C, -1, 0) - np.roll(C, 1, 0); T /= np.linalg.norm(T, axis=1)[:, None]
    seg = np.linalg.norm(np.roll(C, -1, 0) - C, axis=1)
    A = np.concatenate([[0], np.cumsum(seg)[:-1]]); Ltot = seg.sum()
    return C, T, A, Ltot

def curve_coords(N, C, T, A, R):
    S = N @ C.T
    j = S.argmax(1)
    Cj = C[j]; Tj = T[j]
    rel = N - Cj
    a = (A[j] + (rel * Tj).sum(1)) * R
    nrm = np.cross(Cj, Tj)
    s = (rel * nrm).sum(1) * R
    return a, s

def tennis_fn(R, gsp, b=0.24, hw=2.0):
    C, T, A, Lt = seam_curve(b)
    FELT = srgb(0.80, 0.90, 0.17); SEAM = srgb(0.93, 0.93, 0.89)
    def fn(P, N, U, V_, geo):
        a, s = curve_coords(N, C, T, A, R)
        d = np.abs(s)
        if geo:
            tw = max(0.5, gsp)
            return -0.7 * (1 - smoothstep(hw - tw, hw + tw, d)), None
        seam = 1 - smoothstep(hw - 0.25, hw + 0.25, d)
        fuzz = value_noise(P, 0.45, 31) * 0.6 + value_noise(P, 0.18, 32) * 0.4
        h = -0.7 * (1 - smoothstep(hw - 0.3, hw + 0.7, d)) + 0.10 * fuzz * (1 - seam)
        col = FELT[None, :] * (0.82 + 0.18 * fuzz + 0.05 * value_noise(P, 6.0, 4))[:, None]
        col = col * (1 - seam)[:, None] + SEAM[None, :] * seam[:, None]
        return h, col
    return fn, Lt * R

def stitched_fn(R, gsp, n_st, leather, thread, s0, s1, slant, b=0.24, rth=0.5, ghw=1.0):
    C, T, A, Lt = seam_curve(b, 4000)
    L = Lt * R; pitch = L / n_st
    def fn(P, N, U, V_, geo):
        a, s = curve_coords(N, C, T, A, R)
        a = np.mod(a, L); d = np.abs(s)
        if geo:
            return bowl(d, max(ghw * 1.6, 1.5 * gsp), 0.45), None
        hg = bowl(d, ghw, 0.5)
        sg = np.where(s >= 0, 1.0, -1.0)
        i0 = np.floor(a / pitch)
        best = np.full(len(N), 9.0)
        vx = slant; vy = sg * (s1 - s0); vv = vx * vx + vy * vy
        for di in (-2, -1, 0, 1):
            ai = (i0 + di) * pitch
            px = a - ai; py = s - sg * s0
            tt = np.clip((px * vx + py * vy) / vv, 0, 1)
            best = np.minimum(best, np.hypot(px - tt * vx, py - tt * vy))
        th = np.clip(1 - (best / rth) ** 2, 0, 1)
        h = np.maximum(hg, 0.42 * np.sqrt(th) - 0.05)
        m = smoothstep(rth + 0.1, rth - 0.1, best)
        col = leather[None, :] * (0.96 + 0.04 * value_noise(P, 1.5, 8))[:, None]
        col = col * (1 - 0.25 * (1 - smoothstep(0, ghw, d)))[:, None]
        col = col * (1 - m)[:, None] + thread[None, :] * (0.85 + 0.15 * th)[:, None] * m[:, None]
        return h, col
    return fn, L

def cricket_fn(R, gsp, n_st=86):
    RED = srgb(0.50, 0.05, 0.045); THR = srgb(0.90, 0.86, 0.76)
    circ = TAU * R; pitch = circ / n_st
    rows = (1.25, 2.35, 3.45)
    def fn(P, N, U, V_, geo):
        z = np.clip(N[:, 2], -1, 1)
        s = np.arcsin(z) * R
        d = np.abs(s)
        hump = 0.55 * (1 - smoothstep(3.6, 5.4, d))
        if geo:
            return hump, None
        a = np.mod(np.arctan2(N[:, 1], N[:, 0]), TAU) * R
        cg = -0.28 * (1 - smoothstep(0.15, 0.5, d))
        sg = np.where(s >= 0, 1.0, -1.0)
        best = np.full(len(N), 9.0)
        for k, rk in enumerate(rows):
            off = k * pitch / 3
            i0 = np.floor((a - off) / pitch)
            for di in (-1, 0, 1):
                ai = (i0 + di) * pitch + off
                sx = ai; sy = sg * (rk - 0.18); vx = 1.7; vy = sg * 0.36
                px = a - sx; py = s - sy
                tt = np.clip((px * vx + py * vy) / (vx * vx + vy * vy), 0, 1)
                best = np.minimum(best, np.hypot(px - tt * vx, py - tt * vy))
        rth = 0.33
        th = np.clip(1 - (best / rth) ** 2, 0, 1)
        dq = np.arcsin(np.clip(np.abs(N[:, 0]), 0, 1)) * R
        qmask = smoothstep(5.6, 7.0, d)
        hq = bowl(dq, 0.45, 0.3) * qmask
        h = hump + cg + 0.25 * np.sqrt(th) + hq
        m = smoothstep(rth + 0.08, rth - 0.08, best) * (1 - smoothstep(3.9, 4.1, d))
        col = RED[None, :] * (0.93 + 0.07 * value_noise(P, 1.2, 9))[:, None]
        col = col * (1 - 0.4 * (1 - smoothstep(0, 0.45, dq)) * qmask)[:, None]
        col = col * (1 - 0.3 * (1 - smoothstep(0.1, 0.5, d)))[:, None]
        col = col * (1 - m)[:, None] + THR[None, :] * m[:, None]
        return h, col
    return fn

def tt_fn(R, gsp):
    def fn(P, N, U, V_, geo):
        s = np.abs(np.arcsin(np.clip(N[:, 2], -1, 1))) * R
        return 0.05 * (1 - smoothstep(0.0, max(0.9, 1.5 * gsp), s)), None
    return fn

def football_fn(gsp):
    BROWN = srgb(0.40, 0.19, 0.085)
    def fn(P, N, U, V_, geo):
        r = np.hypot(P[:, 0], P[:, 1])
        phi = U * TAU
        dphi = np.abs(np.mod(phi + math.pi / 4, math.pi / 2) - math.pi / 4)
        d = r * dphi
        if geo:
            return bowl(d, max(1.2, 1.5 * gsp), 0.8), None
        hg = bowl(d, 1.2, 0.8)
        F1, F2 = worley(P, 1.7, 41)
        e = smoothstep(0.0, 0.7, F2 - F1)
        h = hg + 0.16 * e
        col = BROWN[None, :] * (0.80 + 0.20 * e)[:, None] * (0.92 + 0.08 * value_noise(P, 12.0, 6))[:, None]
        col = col * (1 - 0.35 * (1 - smoothstep(0, 1.2, d)))[:, None]
        return h, col
    return fn

def chunked(fn, P, N, U, V, geo, n=32768):
    hs, cs = [], []
    for i in range(0, len(P), n):
        h, c = fn(P[i:i + n], N[i:i + n], U[i:i + n], V[i:i + n], geo)
        hs.append(h); cs.append(c)
    h = np.concatenate(hs)
    c = None if cs[0] is None else np.concatenate(cs)
    return h, c

def grid(prof, us, ts):
    r, z, nr, nz, ds = prof(ts)
    ph = us * TAU
    cp, sp = np.cos(ph), np.sin(ph)
    P = np.stack([r[:, None] * cp[None, :], r[:, None] * sp[None, :], np.broadcast_to(z[:, None], (len(ts), len(us)))], 2)
    N = np.stack([nr[:, None] * cp[None, :], nr[:, None] * sp[None, :], np.broadcast_to(nz[:, None], (len(ts), len(us)))], 2)
    U = np.broadcast_to(us[None, :], (len(ts), len(us)))
    V = np.broadcast_to((ts / math.pi)[:, None], (len(ts), len(us)))
    return P, N, U, V, r, ds

def make_maps(prof, fn, W=1024, H=512):
    us = (np.arange(W) + 0.5) / W
    ts = (np.arange(H) + 0.5) / H * math.pi
    P, N, U, V, r, ds = grid(prof, us, ts)
    f = lambda A: A.reshape(-1, A.shape[-1]) if A.ndim == 3 else A.reshape(-1)
    h, col = chunked(fn, f(P), f(N), f(U), f(V), False)
    hg, _ = chunked(fn, f(P), f(N), f(U), f(V), True)
    res = (h - hg).reshape(H, W)
    sx = np.maximum(r, 0.05)[:, None] * TAU / W
    dx = (np.roll(res, -1, 1) - np.roll(res, 1, 1)) / (2 * sx)
    up = np.vstack([res[1:], res[-1:]]); dn = np.vstack([res[:1], res[:-1]])
    dy = (up - dn) / (2 * ds[:, None] * math.pi / H)
    fade = smoothstep(0.3, 2.0, r)[:, None]
    dx *= fade; dy *= fade
    n = np.stack([-dx, -dy, np.ones_like(dx)], 2)
    n /= np.linalg.norm(n, axis=2)[:, :, None]
    nrm = n * 0.5 + 0.5
    col = np.clip(col.reshape(H, W, 3), 0, 1)
    return col, nrm

# ======================================================================
# Blender side
# ======================================================================
def new_image(name, arr, noncolor=False):
    H, W, _ = arr.shape
    old = bpy.data.images.get(name)
    if old: bpy.data.images.remove(old)
    img = bpy.data.images.new(name, W, H, alpha=False)
    if noncolor:
        img.colorspace_settings.name = 'Non-Color'
    rgba = np.concatenate([arr, np.ones((H, W, 1))], 2).astype(np.float32)
    img.pixels.foreach_set(rgba.ravel())
    img.update(); img.pack()
    return img

def tex_material(name, col_img, nrm_img, rough, strength=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = 0.0
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = col_img; t.location = (-500, 300)
    nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
    if nrm_img is not None:
        tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = nrm_img; tn.location = (-700, -200)
        nm = nt.nodes.new('ShaderNodeNormalMap'); nm.location = (-350, -200); nm.inputs['Strength'].default_value = strength
        nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    return m

def lathe_bm(prof, fn, nseg, nring):
    """UV-sphere-topology lathe, displaced along the surface normal by fn(geo=True). Returns bmesh (mm)."""
    us = np.arange(nseg) / nseg
    ts = np.arange(1, nring) / nring * math.pi
    P, N, U, V, r, ds = grid(prof, us, ts)
    fl = lambda A: np.ascontiguousarray(A).reshape(-1, A.shape[-1]) if A.ndim == 3 else np.ascontiguousarray(A).reshape(-1)
    h, _ = chunked(fn, fl(P), fl(N), fl(U), fl(V), True)
    X = fl(P) + fl(N) * h[:, None]
    pol = []
    for tp in (0.0, math.pi):
        rr, zz, nr, nz, _ = prof(np.array([tp]))
        Pp = np.array([[0.0, 0.0, zz[0]]]); Np = np.array([[0.0, 0.0, -1.0 if tp == 0 else 1.0]])
        hp, _ = fn(Pp, Np, np.array([0.0]), np.array([tp / math.pi]), True)
        pol.append(Pp[0] + Np[0] * hp[0])
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rows = []
    for i in range(nring - 1):
        rows.append([bm.verts.new(tuple(X[i * nseg + j])) for j in range(nseg)])
    vb = bm.verts.new(tuple(pol[0])); vt = bm.verts.new(tuple(pol[1]))
    def face(vs, uvs):
        f = bm.faces.new(vs)
        for lp, uv in zip(f.loops, uvs): lp[uvl].uv = uv
        return f
    for i in range(nring - 2):
        v0 = (i + 1) / nring; v1 = (i + 2) / nring
        for j in range(nseg):
            j1 = (j + 1) % nseg; u0 = j / nseg; u1 = (j + 1) / nseg
            face([rows[i][j], rows[i][j1], rows[i + 1][j1], rows[i + 1][j]], [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
    for j in range(nseg):
        j1 = (j + 1) % nseg; u0 = j / nseg; u1 = (j + 1) / nseg; um = (j + 0.5) / nseg
        face([vb, rows[0][j1], rows[0][j]], [(um, 0.0), (u1, 1 / nring), (u0, 1 / nring)])
        face([vt, rows[-1][j], rows[-1][j1]], [(um, 1.0), (u0, (nring - 1) / nring), (u1, (nring - 1) / nring)])
    return bm

def nonmanifold(bm):
    return sum(1 for e in bm.edges if not e.is_manifold)

def to_object(bm, name, mats, scale=0.001):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    nm = nonmanifold(bm)
    for v in bm.verts: v.co *= scale
    o = G['finish'](bm, name, mats[0])
    for m in mats[1:]: o.data.materials.append(m)
    return o, nm

def export_glb(o, path):
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True)
    bpy.context.view_layer.objects.active = o
    kw = dict(filepath=path, use_selection=True, export_format='GLB', export_apply=True)
    try:
        bpy.ops.export_scene.gltf(**kw, export_image_format='JPEG', export_jpeg_quality=88)
    except TypeError:
        bpy.ops.export_scene.gltf(**kw, export_image_format='JPEG')

# ---------------- textured lathe ball ----------------
def build_lathe_ball(slug, prof, fn, nseg, nring, rough, nrm_strength=1.0, textured=True, plain_rgb=None):
    if textured:
        col, nrm = make_maps(prof, fn)
        ci = new_image(slug + "_col", col); ni = new_image(slug + "_nrm", nrm, noncolor=True)
        mat = tex_material(slug + "_mat", ci, ni, rough, nrm_strength)
    else:
        mat = G['material'](slug + "_mat", tuple(plain_rgb), 0.0, rough)
    bm = lathe_bm(prof, fn, nseg, nring)
    return bm, mat

# ---------------- football ----------------
def build_football(slug):
    L = 11.125 * IN; c = L / 2
    b = 21.125 * IN / TAU
    k, Lc = solve_football_k(b, c, 28.25 * IN)
    prof = ogive_prof(b, c, k)
    nseg, nring = 160, 112
    fn = football_fn(TAU * b / nseg)
    bm, mat = build_lathe_ball(slug, prof, fn, nseg, nring, 0.55)
    lace_mat = G['material']("FootballLacePU", (0.90, 0.88, 0.84), 0.0, 0.45)
    rad = lambda z: prof(np.array([math.acos(max(-1, min(1, -z / c)))]))[0][0]
    lace_faces = []
    def sweep(path_pts, sec, closed_ends=True):
        rings = []
        for (P0, ax1, ax2) in path_pts:
            rings.append([bm.verts.new(tuple(P0 + ax1 * u + ax2 * w)) for (u, w) in sec])
        n = len(sec)
        for i in range(len(rings) - 1):
            for j in range(n):
                lace_faces.append(bm.faces.new((rings[i][j], rings[i][(j + 1) % n], rings[i + 1][(j + 1) % n], rings[i + 1][j])))
        lace_faces.append(bm.faces.new(list(reversed(rings[0]))))
        lace_faces.append(bm.faces.new(rings[-1]))
    # cross laces (8, 12.7 mm pitch, 32 mm long, 5.6 mm wide, ~2.3 mm proud)
    sec_x = [(-2.8, -0.6), (2.8, -0.6), (2.8, 1.3), (2.2, 1.9), (-2.2, 1.9), (-2.8, 1.3)]
    nl = 8; pitch = 12.7
    for i in range(nl):
        z0 = (i - (nl - 1) / 2) * pitch
        r0 = rad(z0); half = 16.0 / r0
        path = []
        steps = 14
        for s in range(steps + 1):
            ph = math.pi / 2 - half + 2 * half * s / steps
            e = abs(2 * s / steps - 1)
            dip = -1.4 * max(0.0, (e - 0.8) / 0.2)
            rr = r0 + 0.8 + dip
            radial = np.array([math.cos(ph), math.sin(ph), 0.0])
            path.append((radial * rr, np.array([0.0, 0.0, 1.0]), radial))
        sweep(path, sec_x)
    # longitudinal lace under the cross laces
    sec_l = [(-2.4, -0.6), (2.4, -0.6), (2.4, 0.6), (-2.4, 0.6)]
    path = []
    za, zb = -58.0, 58.0; steps = 40
    for s in range(steps + 1):
        z0 = za + (zb - za) * s / steps
        e = abs(2 * s / steps - 1)
        rr = rad(z0) + 0.4 - 1.2 * max(0.0, (e - 0.9) / 0.1)
        path.append((np.array([0.0, rr, z0]), np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])))
    sweep(path, sec_l)
    for f in lace_faces: f.material_index = 1
    # rotate: long axis z -> x, lace side +y -> +z
    for v in bm.verts:
        x, y, z = v.co; v.co = (z, x, y)
    o, nm = to_object(bm, slug, [mat, lace_mat])
    return o, nm, dict(k=k, Lc=Lc, b=b, c=c)

# ---------------- golf ----------------
def golf_layout(R, target=168, gap=0.6):
    best = None
    for s in np.linspace(3.3, 4.8, 601):
        dth = s / R
        rings = [(0.0, 1)]
        kk = 1
        while True:
            th = kk * dth
            if R * (math.pi / 2 - th) < 0.5 * s + gap: break
            rings.append((th, int(round(TAU * R * math.sin(th) / s)))); kk += 1
        tot = sum(n for _, n in rings)
        if best is None or abs(tot - target) < abs(best[2] - target):
            best = (s, rings, tot)
        if tot == target: break
    s, rings, tot = best
    if tot != target:
        th, n = rings[-1]; rings[-1] = (th, n + (target - tot))
    C = []
    for hemi in (1, -1):
        for idx, (th, n) in enumerate(rings):
            off = (0.5 if idx % 2 else 0.0) * TAU / max(n, 1)
            for i in range(n):
                ph = off + TAU * i / n
                C.append((math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), hemi * math.cos(th)))
    C = np.array(C)
    D = C @ C.T; np.fill_diagonal(D, -1)
    mind = np.arccos(np.clip(D.max(1), -1, 1)).min() * R
    return C, s, mind, rings

def ortho(c):
    a = np.array([1.0, 0, 0]) if abs(c[0]) < 0.9 else np.array([0, 1.0, 0])
    e1 = np.cross(c, a); e1 /= np.linalg.norm(e1); e2 = np.cross(c, e1)
    return e1, e2

def build_golf(slug):
    R = 42.67 / 2
    C, s, mind, rings = golf_layout(R)
    dd = min(0.93 * s, mind - 0.30)       # dimple diameter
    depth = 0.25
    nr = 16
    bm = bmesh.new()
    owner = {}
    rims = []
    rho = (dd / 2) / R
    for di, c in enumerate(C):
        e1, e2 = ortho(c)
        rim = []
        for j in range(nr):
            ps = TAU * j / nr
            p = (math.cos(rho) * c + math.sin(rho) * (math.cos(ps) * e1 + math.sin(ps) * e2)) * R
            v = bm.verts.new(tuple(p)); owner[v] = di; rim.append(v)
        rims.append(rim)
    nfill = int(TAU * R / 1.0)
    for j in range(nfill):
        ph = TAU * (j + 0.5) / nfill
        bm.verts.new((R * math.cos(ph), R * math.sin(ph), 0.0))
    bmesh.ops.convex_hull(bm, input=list(bm.verts))
    dele = [f for f in bm.faces if all(v in owner for v in f.verts) and len({owner[v] for v in f.verts}) == 1]
    bmesh.ops.delete(bm, geom=dele, context='FACES_ONLY')
    for di, c in enumerate(C):
        e1, e2 = ortho(c)
        prev = rims[di]
        for fr in (0.62, 0.28):
            rr = rho * fr
            dep = depth * (1 - fr * fr)
            cur = []
            for j in range(nr):
                ps = TAU * j / nr
                dvec = math.cos(rr) * c + math.sin(rr) * (math.cos(ps) * e1 + math.sin(ps) * e2)
                cur.append(bm.verts.new(tuple(dvec * (R - dep))))
            for j in range(nr):
                bm.faces.new((prev[j], prev[(j + 1) % nr], cur[(j + 1) % nr], cur[j]))
            prev = cur
        cv = bm.verts.new(tuple(c * (R - depth)))
        for j in range(nr):
            bm.faces.new((prev[j], prev[(j + 1) % nr], cv))
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context='VERTS')
    mat = G['material'](slug + "_mat", (0.90, 0.90, 0.88), 0.0, 0.32)
    o, nm = to_object(bm, slug, [mat])
    return o, nm, dict(n=len(C), dd=dd, s=s, rings=[n for _, n in rings], depth=depth)

# ---------------- pickleball ----------------
def build_pickleball(slug, rings, hole_d, R, t_wall, rgb):
    centres = []
    for (thd, n, offd) in rings:
        th = math.radians(thd)
        for i in range(n):
            ph = math.radians(offd) + TAU * i / n
            centres.append((math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)))
    C = np.array(centres)
    bm = bmesh.new(); owner = {}; rims = []
    nr = 28; rho = (hole_d / 2) / R
    for di, c in enumerate(C):
        e1, e2 = ortho(c); rim = []
        for j in range(nr):
            ps = TAU * j / nr
            p = (math.cos(rho) * c + math.sin(rho) * (math.cos(ps) * e1 + math.sin(ps) * e2)) * R
            v = bm.verts.new(tuple(p)); owner[v] = di; rim.append(v)
        rims.append(rim)
    nf = 2600; ga = math.pi * (3 - math.sqrt(5))
    for i in range(nf):
        z = 1 - 2 * (i + 0.5) / nf; rr = math.sqrt(1 - z * z); ph = ga * i
        p = np.array([rr * math.cos(ph), rr * math.sin(ph), z])
        if (C @ p).max() > math.cos(rho + 1.0 / R):
            continue
        bm.verts.new(tuple(p * R))
    bmesh.ops.convex_hull(bm, input=list(bm.verts))
    dele = [f for f in bm.faces if all(v in owner for v in f.verts) and len({owner[v] for v in f.verts}) == 1]
    bmesh.ops.delete(bm, geom=dele, context='FACES_ONLY')
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context='VERTS')
    kf = (R - t_wall) / R
    outer_faces = list(bm.faces); inner = {}
    for v in list(bm.verts):
        inner[v] = bm.verts.new(tuple(v.co * kf))
    for f in outer_faces:
        bm.faces.new([inner[v] for v in reversed(f.verts)])
    for rim in rims:
        for j in range(nr):
            a, b2 = rim[j], rim[(j + 1) % nr]
            bm.faces.new((a, inner[a], inner[b2], b2))
    mat = G['material'](slug + "_mat", rgb, 0.0, 0.42)
    o, nm = to_object(bm, slug, [mat])
    return o, nm, dict(n=len(C))

# ---------------- hockey puck ----------------
def build_puck(slug):
    Rr = 3 * IN / 2; Hh = 1 * IN; rc = 0.8
    nseg = 432; n_k = 60; p = TAU * Rr / n_k
    prof = []
    for a in np.linspace(0, 90, 5):
        ar = math.radians(a); prof.append((Rr - rc + rc * math.sin(ar), rc - rc * math.cos(ar)))
    nz = int((Hh - 2 * rc) / 0.55)
    for i in range(1, nz):
        prof.append((Rr, rc + (Hh - 2 * rc) * i / nz))
    for a in np.linspace(90, 0, 5):
        ar = math.radians(a); prof.append((Rr - rc + rc * math.sin(ar), Hh - rc + rc * math.cos(ar)))
    bm = bmesh.new(); rows = []
    for (r0, z0) in prof:
        row = []
        band = smoothstep(2.0, 3.6, np.array(z0)) * smoothstep(2.0, 3.6, np.array(Hh - z0))
        for j in range(nseg):
            th = TAU * j / nseg
            r = r0
            if r0 >= Rr - 1e-6 and band > 0:
                s1 = (Rr * th + z0) / p; s2 = (Rr * th - z0) / p
                f1 = abs(s1 - round(s1)) * p; f2 = abs(s2 - round(s2)) * p
                g = min(bowl(np.array(f1), 0.95, 0.55), bowl(np.array(f2), 0.95, 0.55))
                r = r0 + float(g) * float(band)
            row.append(bm.verts.new((r * math.cos(th), r * math.sin(th), z0)))
        rows.append(row)
    for i in range(len(rows) - 1):
        for j in range(nseg):
            j1 = (j + 1) % nseg
            bm.faces.new((rows[i][j], rows[i][j1], rows[i + 1][j1], rows[i + 1][j]))
    cb = bm.verts.new((0, 0, 0)); ct = bm.verts.new((0, 0, Hh))
    for j in range(nseg):
        j1 = (j + 1) % nseg
        bm.faces.new((cb, rows[0][j1], rows[0][j]))
        bm.faces.new((ct, rows[-1][j], rows[-1][j1]))
    mat = G['material'](slug + "_mat", (0.018, 0.018, 0.02), 0.0, 0.62)
    o, nm = to_object(bm, slug, [mat])
    return o, nm, dict(pitch=p)

# ======================================================================
# catalogue data
# ======================================================================
SRC = {
    "ifab": {"label": "IFAB Laws of the Game - Law 2 The Ball", "url": "https://www.theifab.com/laws/chapter/22/section/32"},
    "sizes": {"label": "Football ball sizes 3/4/5 circumference chart", "url": "https://www.adidas.co.uk/blog/892669-football-ball-sizes-what-size-do-i-need"},
    "fiba": {"label": "FIBA Official Basketball Rules 2026 - Basketball Equipment", "url": "https://assets.fiba.basketball/image/upload/documents-corporate-fiba-official-rules-2026-equipment-v1-0.pdf"},
    "itf": {"label": "ITF Rules of Tennis 2026 - Appendix I (The Ball)", "url": "https://www.world.tennis/media/7221/2026-rules-of-tennis-english.pdf"},
    "mlb": {"label": "Official Baseball Rules 3.01 The Ball", "url": "https://baseballrulesacademy.com/official-rule/mlb/3-01-the-ball/"},
    "soft": {"label": "Softball (12 in) dimensions", "url": "https://dimensions.com/element/softball"},
    "balls": {"label": "Topend Sports - sports ball size comparison", "url": "https://www.topendsports.com/resources/equipment/ball-size.htm"},
    "fivb": {"label": "FIVB Official Volleyball Rules - Rule 3 Balls (circumference/weight)", "url": "https://worldofvolley.com/latest_news/70681/official-volleyball-rules-part-6-facilities-and-equipment-balls.html"},
    "fivb2": {"label": "FIVB Official Volleyball Rules", "url": "https://www.fivb.com/volleyball/the-game/official-volleyball-rules/"},
    "ittf": {"label": "Laws of Table Tennis 2026-27, Law 2.3 The Ball", "url": "https://www.tabletennisengland.co.uk/content/uploads/2026/07/Laws-of-Table-Tennis-2026-27.pdf"},
    "randa": {"label": "R&A Rules of Equipment Part 4 - Conformance of Balls", "url": "https://www.randa.org/roe/the-rules-of-equipment/part-4-conformance-of-balls"},
    "mcc": {"label": "MCC Laws of Cricket - Law 4 The Ball", "url": "https://lords.org/mcc/laws/the-ball"},
    "nfl": {"label": "NFL Football Operations - the football (dimensions)", "url": "https://operations.nfl.com/football-101/terms-glossary/glossary-terms-list/football"},
    "iihf": {"label": "IIHF Official Rule Book 2026-27 - Puck", "url": "https://test.rulebook.iihf.com/documents/rule-book-2026-27/13"},
    "pbrule": {"label": "USA Pickleball Equipment Standards Manual - Ball (2.D)", "url": "https://www.pickleball.ph/uploads/1/2/5/9/125919777/-_official_equipment_standards_manual.pdf"},
    "pbholes": {"label": "Pickleball holes: indoor hole 0.315 in; outdoor holes smaller", "url": "https://pickleballunion.com/how-many-holes-in-a-pickleball/"},
}

def entry(slug, name, family, standard, key, keywords, summary, specs, o, sources, reference, orbit="20deg 70deg auto"):
    return {"slug": slug, "name": name, "family": family, "standard": standard, "category": "Sports",
            "key": key, "keywords": keywords, "summary": summary, "specs": specs,
            "tris": G['tri_count'](o), "glb": f"models/{slug}.glb", "thumb": f"thumbs/{slug}.jpg",
            "orbit": orbit, "sources": [SRC[s] for s in sources], "reference": reference}

def ball_jobs():
    J = []
    # ---- association football ----
    for size, circ, rng, srcs in ((5, 690.0, "68-70 cm", ["ifab", "sizes"]), (4, 645.0, "63-66 cm", ["sizes", "ifab"]),
                                  (3, 595.0, "58-61 cm", ["sizes", "ifab"])):
        J.append(dict(kind="lathe", slug=f"sports-football-soccer-size{size}", R=circ / TAU, fnk="soccer", rough=0.42, nstr=1.0,
                      name=f"Football (soccer) ball, size {size}", family="Balls - football (soccer)",
                      standard=("IFAB Laws of the Game, Law 2" if size == 5 else "Youth size (circumference per size chart)"),
                      key=f"Ø{circ / math.pi:.0f} mm · circumference {circ / 10:.1f} cm ({rng})",
                      keywords=f"soccer ball football size {size} truncated icosahedron 32 panel",
                      summary=f"Classic 32-panel football (12 black pentagons, 20 white hexagons on a truncated icosahedron), size {size}, at the "
                              f"mid-range circumference of {circ / 10:.1f} cm. Panel seams are modelled as shallow stitched grooves; no logos.",
                      specs=[["Circumference", f"{circ / 10:.1f} cm (allowed {rng})"], ["Diameter", f"{circ / math.pi:.1f} mm"],
                             ["Panels", "32 (12 pentagons + 20 hexagons)"], ["Seam groove", "≈3.4 mm wide × 1.1 mm deep"],
                             ["Weight (size 5 rule)", "410-450 g" if size == 5 else "lighter than size 5"], ["Origin", "Ball centre"]],
                      sources=srcs, reference=("IFAB Law 2: 68-70 cm circumference, 410-450 g." if size == 5 else
                                               f"Size {size} circumference range {rng} from the size chart; modelled at mid-range.")))
    for size, circ, rng in ((7, 760.0, "750-770 mm"), (6, 722.5, "715-730 mm")):
        J.append(dict(kind="lathe", slug=f"sports-basketball-size{size}", R=circ / TAU, fnk="basket", rough=0.62, nstr=1.0,
                      name=f"Basketball, size {size}", family="Balls - basketball", standard="FIBA Official Basketball Rules - Basketball Equipment",
                      key=f"Ø{circ / math.pi:.0f} mm · circumference {circ:.1f} mm ({rng})",
                      keywords=f"basketball size {size} fiba 8 panel channel pebbled",
                      summary=f"8-panel basketball (two crossing great-circle channels plus two curved side channels) at FIBA mid-range circumference. "
                              "Black channels 6.0 mm wide (FIBA max 6.35 mm) and ~0.9 mm deep; pebbled orange surface baked into the normal map.",
                      specs=[["Circumference", f"{circ:.1f} mm (FIBA {rng})"], ["Diameter", f"{circ / math.pi:.1f} mm"],
                             ["Weight (FIBA)", "580-620 g" if size == 7 else "510-550 g"], ["Channel width", "6.0 mm (max 6.35 mm)"],
                             ["Panels", "8"], ["Origin", "Ball centre"]],
                      sources=["fiba"], reference="FIBA Official Basketball Rules 2026, Basketball Equipment: ball circumference/weight by size, seams <= 6.35 mm."))
    J.append(dict(kind="lathe", slug="sports-tennis-ball", R=67.0 / 2, fnk="tennis", rough=0.92, nstr=0.8,
                  name="Tennis ball (Type 2)", family="Balls - tennis", standard="ITF Rules of Tennis, Appendix I",
                  key="Ø67.0 mm (ITF 65.4-68.6 mm) · 56.0-59.4 g",
                  keywords="tennis ball itf felt optic yellow type 2 medium",
                  summary="Felt-covered tennis ball at the mid ITF size (Type 1/2). The two dog-bone felt pieces meet along the classic "
                          "closed seam curve, modelled as a 4 mm white rubber seam recessed below the felt; felt fuzz baked into the textures.",
                  specs=[["Diameter", "67.0 mm (ITF 6.54-6.86 cm)"], ["Mass (ITF)", "56.0-59.4 g"], ["Seam width", "≈4 mm"],
                         ["Colour", "Optic yellow felt"], ["Origin", "Ball centre"]],
                  sources=["itf"], reference="ITF Rules of Tennis 2026, Appendix I: Type 1/2 size 6.54-6.86 cm, mass 56.0-59.4 g."))
    bR = 9.125 * IN / TAU
    J.append(dict(kind="lathe", slug="sports-baseball", R=bR, fnk="baseball", rough=0.5, nstr=1.0,
                  name="Baseball", family="Balls - baseball & softball", standard="Official Baseball Rules 3.01",
                  key=f"circumference 9.125 in (9-9.25 in) · Ø{2 * bR:.1f} mm · 108 double stitches",
                  keywords="baseball hardball mlb rule 3.01 stitches red figure 8 cover",
                  summary="Regulation baseball: two figure-8 white leather cover pieces joined by 108 double red stitches. "
                          "Seam groove, raised stitches and leather grain are geometry plus baked normal/colour maps; no logos or stamps.",
                  specs=[["Circumference", "9.125 in / 231.8 mm (rule 9-9.25 in)"], ["Diameter", f"{2 * bR:.1f} mm"],
                         ["Weight (rule)", "5-5.25 oz (142-149 g)"], ["Stitches", "108 double stitches (red)"], ["Origin", "Ball centre"]],
                  sources=["mlb", "balls"], reference="Official Baseball Rules 3.01: 5-5.25 oz, 9-9.25 in circumference; modelled at mid-range."))
    sR = 12.0 * IN / TAU
    J.append(dict(kind="lathe", slug="sports-softball-12in", R=sR, fnk="softball", rough=0.5, nstr=1.0,
                  name="Softball, 12 inch (fastpitch)", family="Balls - baseball & softball", standard="International softball standard (12 in ball)",
                  key=f"circumference 12.0 in (304.8 mm) · Ø{2 * sR:.1f} mm",
                  keywords="softball 12 inch fastpitch optic yellow red stitches",
                  summary="12-inch fastpitch softball with optic-yellow cover and red stitching along the figure-8 seam (stitch count shown, 88 double stitches, is typical; rules fix size and weight).",
                  specs=[["Circumference", "12.0 in / 304.8 mm"], ["Diameter", f"{2 * sR:.1f} mm"], ["Weight", "6.25-7 oz (177-198 g)"],
                         ["Stitches", "88 double (red)"], ["Origin", "Ball centre"]],
                  sources=["soft", "balls"], reference="12 in circumference, 9.7 cm diameter, 177-198 g (dimensions.com, International Softball Federation standard)."))
    J.append(dict(kind="lathe", slug="sports-volleyball", R=660.0 / TAU, fnk="volley", rough=0.5, nstr=1.0,
                  name="Volleyball (indoor, 18-panel)", family="Balls - volleyball", standard="FIVB Official Volleyball Rules, Rule 3",
                  key=f"circumference 66.0 cm (65-67 cm) · Ø{660 / math.pi:.0f} mm",
                  keywords="volleyball indoor 18 panel fivb white",
                  summary="Indoor volleyball with the classic 18-panel layout (six groups of three strips, each group at right angles to its neighbours), uniform light colour as the rules allow.",
                  specs=[["Circumference", "66.0 cm (FIVB 65-67 cm)"], ["Diameter", f"{660 / math.pi:.1f} mm"], ["Weight (FIVB)", "260-280 g"],
                         ["Panels", "18"], ["Origin", "Ball centre"]],
                  sources=["fivb", "fivb2"], reference="FIVB Rule 3.1: circumference 65-67 cm, weight 260-280 g; modelled at mid-range."))
    J.append(dict(kind="lathe", slug="sports-table-tennis-ball", R=20.0, fnk="tt", rough=0.45, nstr=1.0, textured=False, rgb=(0.93, 0.93, 0.91),
                  name="Table tennis ball (40 mm)", family="Balls - table tennis", standard="ITTF Laws of Table Tennis, Law 2.3",
                  key="Ø40.0 mm · 2.7 g · white, matt",
                  keywords="table tennis ping pong ball 40mm ittf white",
                  summary="40 mm table-tennis ball, white and matt as Law 2.3 requires, with the faint equatorial seam ridge of a two-half plastic ball.",
                  specs=[["Diameter", "40 mm"], ["Mass", "2.7 g"], ["Colour", "White (or orange), matt"], ["Origin", "Ball centre"]],
                  sources=["ittf", "balls"], reference="Laws of Table Tennis 2026-27, Law 2.3: 40 mm, 2.7 g, white or orange, matt."))
    J.append(dict(kind="lathe", slug="sports-cricket-ball", R=226.5 / TAU, fnk="cricket", rough=0.28, nstr=1.0,
                  name="Cricket ball (men's, red leather)", family="Balls - cricket", standard="MCC Laws of Cricket, Law 4",
                  key="circumference 22.65 cm (22.4-22.9 cm) · 155.9-163 g",
                  keywords="cricket ball red leather seam mcc law 4",
                  summary="Men's red-leather cricket ball: raised primary seam with six rows of cream stitching and recessed quarter seams on each half.",
                  specs=[["Circumference", "22.65 cm (Law 4: 22.4-22.9 cm)"], ["Diameter", f"{226.5 / math.pi:.1f} mm"],
                         ["Weight", "155.9-163 g (5.5-5.75 oz)"], ["Seam", "Raised primary seam, 6 stitch rows"], ["Origin", "Ball centre"]],
                  sources=["mcc", "balls"], reference="MCC Laws of Cricket, Law 4.1 men's ball: 155.9-163 g, 22.4-22.9 cm."))
    return J

# ======================================================================
def main():
    exec(open(os.path.join(ROOT, "generators", "btl_hardware.py"), encoding="utf-8").read(), G)
    G['gpu_setup']()
    only = os.environ.get("SPORTS_ONLY", "")
    entries, info, errors = [], {}, []
    jobs = ball_jobs() + [dict(kind="football", slug="sports-american-football"), dict(kind="golf", slug="sports-golf-ball"),
                          dict(kind="puck", slug="sports-ice-hockey-puck"),
                          dict(kind="pickle40", slug="sports-pickleball-outdoor-40"), dict(kind="pickle26", slug="sports-pickleball-indoor-26")]
    pbR = 2.92 * IN / 2
    def wall(nh, hd):
        area = 4 * math.pi * pbR ** 2 - nh * math.pi * (hd / 2) ** 2
        return ((22.1 + 26.5) / 2 / 0.95 * 1000) / area
    for jb in jobs:
        slug = jb["slug"]
        if only and only not in slug: continue
        t0 = time.time()
        try:
            G['clear_scene_objects']()
            rest = dict(elev=24, azim=-38)
            if jb["kind"] == "lathe":
                R = jb["R"]; nseg, nring = 192, 96
                gsp = TAU * R / nseg
                fk = jb["fnk"]
                if fk == "soccer": fn = soccer_fn(R, gsp)
                elif fk == "basket": fn = basket_fn(R, gsp)
                elif fk == "volley": fn = volley_fn(R, gsp)
                elif fk == "tennis": fn, _ = tennis_fn(R, gsp)
                elif fk == "baseball": fn, _ = stitched_fn(R, gsp, 108, srgb(0.92, 0.90, 0.84), srgb(0.72, 0.06, 0.06), 0.9, 4.0, 1.5)
                elif fk == "softball": fn, _ = stitched_fn(R, gsp, 88, srgb(0.85, 0.90, 0.18), srgb(0.72, 0.06, 0.06), 1.0, 4.8, 1.8, rth=0.55, ghw=1.1)
                elif fk == "cricket": fn = cricket_fn(R, gsp)
                elif fk == "tt": fn = tt_fn(R, gsp)
                bm, mat = build_lathe_ball(slug, sphere_prof(R), fn, nseg, nring, jb["rough"], jb["nstr"],
                                           textured=jb.get("textured", True), plain_rgb=jb.get("rgb"))
                o, nm = to_object(bm, slug, [mat])
                e = entry(slug, jb["name"], jb["family"], jb["standard"], jb["key"], jb["keywords"], jb["summary"], jb["specs"], o,
                          jb["sources"], jb["reference"])
            elif jb["kind"] == "football":
                o, nm, d = build_football(slug)
                e = entry(slug, "American football (full size)", "Balls - American football", "NFL ball specification",
                          "long axis 11.125 in · long circ. 28.25 in · short circ. 21.125 in",
                          "american football nfl gridiron pebbled leather laces prolate",
                          "Full-size American football at mid-tolerance dimensions: four pebble-grain tan leather panels with recessed seams, "
                          "eight white cross-laces over a longitudinal lace (lace layout representative; the spec fixes size and weight). Profile fitted so "
                          "the modelled long circumference matches the rule value.",
                          [["Long axis", "11.125 in / 282.6 mm (11-11.25 in)"], ["Long circumference", f"{d['Lc'] / IN:.2f} in (28-28.5 in)"],
                           ["Short circumference", "21.125 in / 536.6 mm (21-21.25 in)"], ["Weight", "14-15 oz"],
                           ["Profile", f"r = b·sin(t)^{2 * d['k']:.3f} (fitted)"], ["Origin", "Ball centre, long axis = X"]],
                          o, ["nfl"], "NFL football spec: long axis 11-11.25 in, long circumference 28-28.5 in, short circumference 21-21.25 in, 14-15 oz.",
                          orbit="30deg 70deg auto")
                info[slug + "_k"] = d['k']
                rest = dict(elev=22, azim=-30)
            elif jb["kind"] == "golf":
                o, nm, d = build_golf(slug)
                e = entry(slug, "Golf ball (336 dimples)", "Balls - golf", "R&A / USGA Rules of Equipment, Part 4",
                          f"Ø42.67 mm (minimum) · {d['n']} dimples · ≤45.93 g",
                          "golf ball dimples 336 42.67mm usga r&a",
                          f"Golf ball at the minimum legal diameter with {d['n']} real geometric dimples ({d['dd']:.2f} mm across, {d['depth']} mm deep) in "
                          "latitude rings on each half and a plain mould parting line at the equator. Dimple pattern is representative - the Rules fix size, weight and symmetry, not the pattern.",
                          [["Diameter", "42.67 mm (minimum allowed)"], ["Weight", "≤45.93 g (1.620 oz)"], ["Dimples", f"{d['n']} (rings per half: {d['rings']})"],
                           ["Dimple diameter", f"{d['dd']:.2f} mm"], ["Dimple depth", f"{d['depth']} mm"], ["Origin", "Ball centre"]],
                          o, ["randa"], "R&A Rules of Equipment Part 4: diameter not less than 1.680 in (42.67 mm), weight not more than 1.620 oz (45.93 g).")
                info[slug] = {k: v for k, v in d.items()}
            elif jb["kind"] == "puck":
                o, nm, d = build_puck(slug)
                e = entry(slug, "Ice hockey puck", "Pucks - ice hockey", "IIHF Official Rule Book - Puck",
                          "Ø76.2 mm (3 in) × 25.4 mm (1 in) · 156-170 g",
                          "ice hockey puck vulcanized rubber 3 inch iihf",
                          "Regulation ice hockey puck in black vulcanised rubber: flat faces, small edge round and the diamond-knurled grip band on the side (60 diamonds around). No print.",
                          [["Diameter", "76.2 mm (3 in)"], ["Thickness", "25.4 mm (1 in)"], ["Weight", "156-170 g"], ["Edge knurl pitch", f"{d['pitch']:.2f} mm"],
                           ["Origin", "Bottom face centre"]],
                          o, ["iihf"], "IIHF Rule Book 2026-27: puck 2.5 cm thick, 7.6 cm diameter, 156-170 g (3 in × 1 in).", orbit="30deg 55deg auto")
                rest = dict(elev=36, azim=-30)
            else:
                outdoor = jb["kind"] == "pickle40"
                if outdoor:
                    rings = [(24, 5, 0), (58, 10, 18), (90, 10, 0), (122, 10, 18), (156, 5, 0)]; hd = 7.1
                else:
                    rings = [(0, 1, 0), (45, 6, 0), (90, 12, 15), (135, 6, 30), (180, 1, 0)]; hd = 0.315 * IN
                nh = sum(r[1] for r in rings); tw = wall(nh, hd)
                o, nm, d = build_pickleball(slug, rings, hd, pbR, tw, (0.80, 0.86, 0.14) if outdoor else (0.92, 0.92, 0.90))
                e = entry(slug, f"Pickleball, {'outdoor 40-hole' if outdoor else 'indoor 26-hole'}", "Balls - pickleball", "USA Pickleball Equipment Standards, Ball (2.D)",
                          f"Ø74.2 mm (2.87-2.97 in) · {nh} holes Ø{hd:.1f} mm",
                          f"pickleball {'outdoor' if outdoor else 'indoor'} {nh} holes usa pickleball ball",
                          f"Hollow moulded pickleball at the mid rule diameter with {nh} circular holes. "
                          + ("Hole size is an estimate (rules don't set it; outdoor holes are smaller than the 0.315 in indoor holes). " if outdoor else
                             "Holes 0.315 in (8.0 mm) as quoted for indoor balls. ")
                          + f"Wall {tw:.2f} mm, derived from the mid rule mass assuming polyethylene (0.95 g/cm³).",
                          [["Diameter", "2.92 in / 74.2 mm (2.87-2.97 in)"], ["Weight (rule)", "22.1-26.5 g"], ["Holes", f"{nh} (rule 26-40)"],
                           ["Hole diameter", f"{hd:.1f} mm" + (" (estimate)" if outdoor else "")], ["Wall thickness", f"{tw:.2f} mm (derived)"],
                           ["Origin", "Ball centre"]],
                          o, ["pbrule", "pbholes", "balls"], "USA Pickleball equipment standards 2.D: 2.87-2.97 in, 22.1-26.5 g, 26-40 circular holes.")
            export_glb(o, os.path.join(ROOT, "models", slug + ".glb"))
            G['frame_and_render'](o, os.path.join(ROOT, "thumbs", slug + ".jpg"), **rest)
            info[slug + "_nonmanifold"] = nm
            info[slug + "_tris"] = e["tris"]
            info[slug + "_sec"] = round(time.time() - t0, 1)
            entries.append(e)
            print("DONE", slug, e["tris"], "nonmanifold", nm, flush=True)
        except Exception:
            errors.append(slug + ": " + traceback.format_exc())
            print(errors[-1], flush=True)
    if not only:
        G['save_catalog'](NAME, entries)
    else:
        with open(os.path.join(ROOT, "generators", "logs", NAME + ".partial.json"), "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=1)
    G['mark_done'](NAME, {"n": len(entries), "info": info, "errors": errors})

if HAVE_BPY and __name__ == "__main__":
    try:
        main()
    except Exception:
        try:
            with open(os.path.join(ROOT, "generators", "logs", NAME + ".done.json"), "w") as f:
                json.dump({"fatal": traceback.format_exc()}, f)
        except Exception:
            pass
        raise
