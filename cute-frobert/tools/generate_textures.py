"""Procedural SDF texture generator for Cute Frobert (NpcNmlFlg02).

Generates all 77 modified PNGs (mBody_Alb/Mix, mEye_Alb/Mix/Nrm.0..15, mMouth_Alb/Mix/Nrm.0..8)
using vanilla mMouth_Nrm.0.png & mEye_Nrm.0.png as donor skin micro-grain at UV seams.
"""
import argparse
import math
import os
import struct
import zlib
import numpy as np


# ---------------------------------------------------------------------------
# PNG I/O (pure numpy + zlib, zero PIL dependency)
# ---------------------------------------------------------------------------
def read_png(path):
    with open(path, 'rb') as f:
        data = f.read()
    pos = 8
    idat = bytearray()
    while pos < len(data):
        length = struct.unpack('>I', data[pos:pos+4])[0]
        ctype = data[pos+4:pos+8]
        chunk = data[pos+8:pos+8+length]
        pos += 12 + length
        if ctype == b'IHDR':
            w, h, bd, ct, _, _, _ = struct.unpack('>IIBBBBB', chunk)
        elif ctype == b'IDAT':
            idat.extend(chunk)
    raw = zlib.decompress(bytes(idat))
    bpp = {2: 3, 6: 4}[ct]
    stride = w * bpp
    out = np.zeros((h, w, bpp), dtype=np.uint8)
    prev = np.zeros(stride, dtype=np.int32)
    idx = 0
    for y in range(h):
        ftype = raw[idx]; idx += 1
        row = np.frombuffer(raw[idx:idx+stride], dtype=np.uint8).astype(np.int32).copy()
        idx += stride
        if ftype == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i-bpp]) & 255
        elif ftype == 2:
            row = (row + prev) & 255
        elif ftype == 3:
            for i in range(stride):
                a = row[i-bpp] if i >= bpp else 0
                row[i] = (row[i] + ((a + prev[i]) >> 1)) & 255
        elif ftype == 4:
            for i in range(stride):
                a = row[i-bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i-bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 255
        out[y] = row.reshape(w, bpp)
        prev = row
    return out


def write_png(path, rgba):
    arr = np.clip(np.round(rgba), 0, 255).astype(np.uint8)
    h, w, ch = arr.shape
    assert ch == 4
    def chunk(ctype, data):
        return struct.pack('>I', len(data)) + ctype + data + struct.pack('>I', zlib.crc32(ctype + data) & 0xffffffff)
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    raw = b''.join(b'\x00' + arr[y].tobytes() for y in range(h))
    idat = zlib.compress(raw, 6)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', idat) + chunk(b'IEND', b''))


# ---------------------------------------------------------------------------
# Palette (ACNH calibrated: low-alpha matte finish so nothing glows in-game!)
# Original Frobert alpha range: dark=67..85, skin/bright=112..126
# ---------------------------------------------------------------------------
SKIN_RGB        = np.array([128.0, 214.0, 166.0])  # dreamy pastel matcha-mint
SKIN_ALPHA      = 114.0

SKIN_SHADE_RGB  = np.array([104.0, 194.0, 146.0])  # soft mint-sage accent/eyelid
SKIN_SHADE_A    = 112.0

EYELID_RGB      = np.array([100.0, 188.0, 142.0])  # gentle pastel sage eyelid

CREAM_RGB       = np.array([248.0, 243.0, 212.0])  # warm butter-cream belly & freckles
CREAM_ALPHA     = 116.0

SAGE_SPOT_RGB   = np.array([96.0, 188.0, 142.0])   # gentle soft-mint back dots
SAGE_SPOT_A     = 114.0

BLUSH_RGB       = np.array([254.0, 142.0, 166.0])  # rosy strawberry-peach cheeks
BLUSH_ALPHA     = 116.0

PAW_PINK_RGB    = np.array([246.0, 176.0, 188.0])  # pastel sakura paw/toe tips & pads
PAW_PINK_A      = 115.0

COCOA_RGB       = np.array([62.0, 42.0, 48.0])     # warm cocoa-brown outlines/brows/smile
COCOA_ALPHA     = 84.0

IRIS_DARK_RGB   = np.array([48.0, 32.0, 46.0])     # rich deep berry-espresso iris
IRIS_GLOW_RGB   = np.array([124.0, 82.0, 112.0])   # warm plum-rose lower iris glow
IRIS_ALPHA      = 82.0

SCLERA_RGB      = np.array([250.0, 248.0, 244.0])  # soft warm-white sclera
SCLERA_ALPHA    = 120.0

SPARKLE_RGB     = np.array([255.0, 255.0, 255.0])  # pure bright kawaii catchlight
SPARKLE_ALPHA   = 125.0

MOUTH_IN_RGB    = np.array([218.0, 96.0, 114.0])   # cute berry-coral inner mouth
MOUTH_TONGUE    = np.array([246.0, 146.0, 160.0])  # soft strawberry tongue
MOUTH_ALPHA     = 108.0

# ACNH Park_UBER _Mix channel constants (verified directly from output.bfres):
#   R = Ambient Occlusion (255 = unoccluded, matching vanilla)
#   G = Edge-light color coordinate (210 = light skin/pastel, 154 = dark features/mouth/eye)
#   B = Specular highlight mask on mEye & mMouth (255 = glossy sclera/catchlight, 0 = matte)
MIX_SKIN_FACE   = np.array([255.0, 210.0,   0.0, 255.0], dtype=np.float32)
MIX_SKIN_BODY   = np.array([255.0, 210.0,  90.0, 255.0], dtype=np.float32)
MIX_DARK_MATTE  = np.array([255.0, 154.0,   0.0, 255.0], dtype=np.float32)
MIX_EYE_GLOSS   = np.array([255.0, 154.0, 255.0, 255.0], dtype=np.float32)


# ---------------------------------------------------------------------------
# Anti-aliased SDF drawing helpers
# ---------------------------------------------------------------------------
def make_grid(h, w):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    return x + 0.5, y + 0.5


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def blend(canvas, mask, rgb, alpha):
    m = np.clip(mask, 0.0, 1.0)[..., None]
    target = np.array([rgb[0], rgb[1], rgb[2], alpha], dtype=np.float32)
    canvas[:] = canvas * (1.0 - m) + target * m


def blend_rgba(canvas, mask, rgba):
    m = np.clip(mask, 0.0, 1.0)[..., None]
    canvas[:] = canvas * (1.0 - m) + rgba * m


def add_acnh_grain(canvas, seed=42, amp=2.6):
    rng = np.random.default_rng(seed)
    h, w, _ = canvas.shape
    noise = rng.normal(0.0, amp, (h, w, 1)).astype(np.float32)
    canvas[..., :3] = np.clip(canvas[..., :3] + noise, 0.0, 255.0)
    anoise = rng.normal(0.0, 1.2, (h, w)).astype(np.float32)
    canvas[..., 3] = np.clip(canvas[..., 3] + anoise, 60.0, 128.0)


def ellipse_sdf(X, Y, cx, cy, rx, ry, angle_deg=0.0):
    ang = math.radians(angle_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    dx = X - cx
    dy = Y - cy
    u = dx * ca + dy * sa
    v = -dx * sa + dy * ca
    r = np.sqrt((u / rx) ** 2 + (v / ry) ** 2)
    return (r - 1.0) * min(rx, ry)


def ellipse_mask(X, Y, cx, cy, rx, ry, angle_deg=0.0, aa=1.2):
    dist = ellipse_sdf(X, Y, cx, cy, rx, ry, angle_deg)
    return 1.0 - smoothstep(-aa * 0.5, aa * 0.5, dist)


def soft_ellipse(X, Y, cx, cy, rx, ry, power=1.8, angle_deg=0.0):
    ang = math.radians(angle_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    dx = X - cx
    dy = Y - cy
    u = (dx * ca + dy * sa) / rx
    v = (-dx * sa + dy * ca) / ry
    r2 = u * u + v * v
    return np.clip(1.0 - r2, 0.0, 1.0) ** power


def capsule_sdf(X, Y, x0, y0, x1, y1, radius):
    px, py = X - x0, Y - y0
    bx, by = x1 - x0, y1 - y0
    h = np.clip((px * bx + py * by) / (bx * bx + by * by + 1e-8), 0.0, 1.0)
    return np.sqrt((px - bx * h) ** 2 + (py - by * h) ** 2) - radius


def polyline_sdf(X, Y, pts, radius):
    d = np.full_like(X, 1e9)
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        d = np.minimum(d, capsule_sdf(X, Y, x0, y0, x1, y1, radius))
    return d


def polyline_mask(X, Y, pts, radius, aa=1.2):
    d = polyline_sdf(X, Y, pts, radius)
    return 1.0 - smoothstep(-aa * 0.5, aa * 0.5, d)


def base_skin(h, w):
    c = np.zeros((h, w, 4), dtype=np.float32)
    c[..., :3] = SKIN_RGB
    c[..., 3] = SKIN_ALPHA
    return c


def base_mix(h, w, color):
    c = np.empty((h, w, 4), dtype=np.float32)
    c[:] = color
    return c


# ---------------------------------------------------------------------------
# Normal-map helpers (OpenGL tangent space, matching ACNH BC5_SNORM)
#   For height field H(x, y) (image +x right, +y down):
#     nX = -dH/dx,  nY = +dH/dy,  nZ = sqrt(1 - nX^2 - nY^2)
# ---------------------------------------------------------------------------
def build_clean_mouth_nrm_base(orig_nrm_dir):
    orig = read_png(os.path.join(orig_nrm_dir, 'mMouth_Nrm.0.png')).astype(np.float32)
    h, w, _ = orig.shape
    X, Y = make_grid(h, w)

    donor = orig[72:126, :, :2]
    patched = orig[:, :, :2].copy()
    mx = smoothstep(70.0, 79.0, X) * (1.0 - smoothstep(177.0, 186.0, X))
    my = smoothstep(18.0, 26.0, Y) * (1.0 - smoothstep(64.0, 72.0, Y))
    m = (mx * my)[..., None]
    patched[18:72, :, :] = patched[18:72, :, :] * (1.0 - m[18:72, :, :]) + donor * m[18:72, :, :]
    return (patched - 128.0) / 127.5


def build_clean_eye_nrm_base(orig_nrm_dir):
    orig = read_png(os.path.join(orig_nrm_dir, 'mEye_Nrm.0.png')).astype(np.float32)
    mouth_orig = read_png(os.path.join(orig_nrm_dir, 'mMouth_Nrm.0.png')).astype(np.float32)
    h, w, _ = orig.shape
    X, Y = make_grid(h, w)

    strip = mouth_orig[74:124, :, :2]
    donor_76 = np.concatenate([strip, strip[::-1][:26]], axis=0)

    patched = orig[:, :, :2].copy()
    my = smoothstep(16.0, 24.0, Y) * (1.0 - smoothstep(84.0, 92.0, Y))
    ml = smoothstep(18.0, 26.0, X) * (1.0 - smoothstep(90.0, 98.0, X)) * my
    mr = smoothstep(158.0, 166.0, X) * (1.0 - smoothstep(230.0, 238.0, X)) * my
    m = np.clip(ml + mr, 0.0, 1.0)[..., None]

    patched[16:92, :, :] = patched[16:92, :, :] * (1.0 - m[16:92, :, :]) + donor_76 * m[16:92, :, :]
    return (patched - 128.0) / 127.5


def encode_normal_xy(nx, ny):
    r2 = nx * nx + ny * ny
    scale = np.where(r2 > 0.96, np.sqrt(0.96 / (r2 + 1e-8)), 1.0)
    nx = nx * scale
    ny = ny * scale
    nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0))
    out = np.empty((nx.shape[0], nx.shape[1], 4), dtype=np.float32)
    out[..., 0] = 128.0 + 127.5 * nx
    out[..., 1] = 128.0 + 127.5 * ny
    out[..., 2] = 128.0 + 127.5 * nz
    out[..., 3] = 255.0
    return out


def apply_recess_bevel(base_xy, sdf, bevel_w=3.5, strength=0.76):
    H = -1.0 + smoothstep(0.0, bevel_w, sdf)
    dH_dy, dH_dx = np.gradient(H)
    nx_b = -strength * dH_dx
    ny_b = +strength * dH_dy
    skin_w = smoothstep(-0.5, bevel_w * 0.75, sdf)
    nx = base_xy[..., 0] * skin_w + nx_b
    ny = base_xy[..., 1] * skin_w + ny_b
    return nx, ny


# ---------------------------------------------------------------------------
# 1. mBody_Alb.png + mBody_Mix.png (512 x 512)
# ---------------------------------------------------------------------------
def build_body(out_dir):
    h, w = 512, 512
    X, Y = make_grid(h, w)
    c = base_skin(h, w)

    stalk_l = soft_ellipse(X, Y, 224, 34, 72, 48, power=1.6)
    stalk_r = soft_ellipse(X, Y, 404, 34, 72, 48, power=1.6)
    blend(c, 0.30 * np.maximum(stalk_l, stalk_r), SKIN_SHADE_RGB, SKIN_SHADE_A)

    head_cream_spots = [
        (312, 162, 18, 16, 8),
        (256, 134, 13, 12, -12),
        (372, 140, 14, 13, 15),
        (274, 212, 15, 13, -8),
        (356, 206, 16, 14, 10),
        (314, 232, 9, 8, 0),
    ]
    for cx, cy, rx, ry, ang in head_cream_spots:
        m = ellipse_mask(X, Y, cx, cy, rx, ry, ang, aa=3.5)
        blend(c, m * 0.88, CREAM_RGB, CREAM_ALPHA)

    head_sage_spots = [
        (232, 182, 10, 9, 5),
        (396, 186, 10, 9, -6),
        (312, 118, 9, 8, 0),
        (228, 224, 8, 7, 10),
        (398, 230, 8, 7, -10),
    ]
    for cx, cy, rx, ry, ang in head_sage_spots:
        m = ellipse_mask(X, Y, cx, cy, rx, ry, ang, aa=3.5)
        blend(c, m * 0.72, SAGE_SPOT_RGB, SAGE_SPOT_A)

    back_spots = [
        (76, 56, 13, 11, 0, CREAM_RGB, CREAM_ALPHA, 0.85),
        (50, 78, 8, 7, -10, SAGE_SPOT_RGB, SAGE_SPOT_A, 0.68),
        (102, 78, 8, 7, 10, SAGE_SPOT_RGB, SAGE_SPOT_A, 0.68),
        (76, 88, 7, 6, 0, CREAM_RGB, CREAM_ALPHA, 0.80),
    ]
    for cx, cy, rx, ry, ang, col, alp, strength in back_spots:
        m = ellipse_mask(X, Y, cx, cy, rx, ry, ang, aa=3.0)
        blend(c, m * strength, col, alp)

    belly_m = ellipse_mask(X, Y, 99, 344, 58, 46, 0, aa=6.0)
    belly_region = (X < 200) & (Y > 265) & (Y < 405)
    blend(c, belly_m * belly_region.astype(np.float32) * 0.96, CREAM_RGB, CREAM_ALPHA)

    sole_rect = (X >= 4) & (X <= 92) & (Y >= 184) & (Y <= 242)
    blend(c, sole_rect.astype(np.float32), CREAM_RGB, CREAM_ALPHA)
    for fx in (30.5, 64.5):
        m_main = ellipse_mask(X, Y, fx, 216, 8.5, 6.5, 0, aa=1.8)
        blend(c, m_main, PAW_PINK_RGB, PAW_PINK_A)
        for dx, dy in [(-6.5, -6.5), (0.0, -8.5), (6.5, -6.5)]:
            m_toe = ellipse_mask(X, Y, fx + dx, 215 + dy, 3.0, 2.8, 0, aa=1.4)
            blend(c, m_toe, PAW_PINK_RGB, PAW_PINK_A)

    feet_zone = (X < 282)
    cuff_feet = smoothstep(468.0, 476.0, Y) * (1.0 - smoothstep(482.0, 490.0, Y)) * feet_zone
    tips_feet = smoothstep(482.0, 490.0, Y) * feet_zone
    blend(c, cuff_feet * 0.85, CREAM_RGB, CREAM_ALPHA)
    blend(c, tips_feet * 0.78, PAW_PINK_RGB, PAW_PINK_A)

    hand_zone = (X >= 282)
    cuff_hand = smoothstep(462.0, 470.0, Y) * (1.0 - smoothstep(476.0, 484.0, Y)) * hand_zone
    tips_hand = smoothstep(476.0, 484.0, Y) * hand_zone
    blend(c, cuff_hand * 0.85, CREAM_RGB, CREAM_ALPHA)
    blend(c, tips_hand * 0.78, PAW_PINK_RGB, PAW_PINK_A)

    add_acnh_grain(c, seed=101, amp=2.3)
    write_png(os.path.join(out_dir, 'mBody_Alb.png'), c)
    write_png(os.path.join(out_dir, 'mBody_Mix.png'), base_mix(h, w, MIX_SKIN_BODY))


# ---------------------------------------------------------------------------
# 2. mEye_Alb.0..15, mEye_Mix.0..15, mEye_Nrm.0..15 (256 x 128 each)
# ---------------------------------------------------------------------------
def draw_kawaii_eye(c, mix, nrm_nx, nrm_ny, base_xy, X, Y, cx, cy, side,
                    gaze_dx=0.0, gaze_dy=0.0, lid_mode='none', shocked=False):
    tilt = -7.0 * side
    ang = math.radians(tilt)
    ca, sa = math.cos(ang), math.sin(ang)

    socket = soft_ellipse(X, Y, cx, cy + 1.0, 31.0, 26.5, power=1.8, angle_deg=tilt)
    blend(c, socket * 0.25, SKIN_SHADE_RGB, SKIN_SHADE_A)

    rx_s, ry_s = 25.5, 22.0
    sclera_sdf = ellipse_sdf(X, Y, cx, cy, rx_s, ry_s, tilt)
    sclera_m = 1.0 - smoothstep(-0.7, 0.7, sclera_sdf)

    outer_rim = ellipse_mask(X, Y, cx, cy - 1.4, rx_s + 2.4, ry_s + 2.0, tilt, aa=1.4)
    upper_half = 1.0 - smoothstep(cy + 2.0, cy + 10.0, Y)
    lash_m = np.zeros_like(X)
    if lid_mode == 'none':
        rim_m = outer_rim * upper_half * 0.94
        blend(c, rim_m, COCOA_RGB, COCOA_ALPHA)
        lash_x0 = cx + side * 23.0
        lash_y0 = cy - 4.0
        lash_pts = [(lash_x0, lash_y0), (lash_x0 + side * 6.5, lash_y0 - 4.8)]
        l1 = polyline_mask(X, Y, lash_pts, 2.0, aa=1.2)
        lash2_pts = [(lash_x0 + side * 1.0, lash_y0 + 2.5), (lash_x0 + side * 5.2, lash_y0 + 0.3)]
        l2 = polyline_mask(X, Y, lash2_pts, 1.5, aa=1.1)
        lash_m = np.clip(np.maximum(rim_m, np.maximum(l1, l2)), 0.0, 1.0)
        blend(c, l1, COCOA_RGB, COCOA_ALPHA)
        blend(c, l2, COCOA_RGB, COCOA_ALPHA)

    blend(c, sclera_m, SCLERA_RGB, SCLERA_ALPHA)

    irx, iry = (11.5, 11.5) if shocked else (21.0, 19.6)
    icx = cx + gaze_dx
    icy = cy + gaze_dy - (1.4 if not shocked else 0.0)

    iris_m = ellipse_mask(X, Y, icx, icy, irx, iry, tilt * 0.5, aa=1.3) * sclera_m
    blend(c, iris_m, IRIS_DARK_RGB, IRIS_ALPHA)

    if not shocked:
        glow_c = soft_ellipse(X, Y, icx, icy + 8.5, irx * 0.72, iry * 0.52, power=1.2)
        inner_iris = ellipse_mask(X, Y, icx, icy, irx - 2.2, iry - 2.2, tilt * 0.5, aa=1.5) * sclera_m
        blend(c, glow_c * inner_iris * 0.85, IRIS_GLOW_RGB, IRIS_ALPHA + 8.0)

        pupil_m = ellipse_mask(X, Y, icx, icy - 1.0, irx * 0.52, iry * 0.50, 0.0, aa=2.2) * sclera_m
        blend(c, pupil_m * 0.72, IRIS_DARK_RGB, IRIS_ALPHA)

    if shocked:
        sp_m = ellipse_mask(X, Y, icx - 3.5, icy - 3.5, 3.6, 3.6, 0, aa=1.0) * sclera_m
        blend(c, sp_m, SPARKLE_RGB, SPARKLE_ALPHA)
    else:
        sp1 = ellipse_mask(X, Y, icx - 6.8, icy - 6.4, 5.8, 5.2, -18, aa=1.1) * sclera_m
        sp2 = ellipse_mask(X, Y, icx + 6.5, icy + 5.8, 2.5, 2.3, 0, aa=1.0) * sclera_m
        sp3 = ellipse_mask(X, Y, icx + 4.8, icy - 7.8, 1.5, 1.5, 0, aa=0.9) * sclera_m
        sp_m = np.clip(sp1 + sp2 + sp3 * 0.75, 0.0, 1.0)
        blend(c, sp_m, SPARKLE_RGB, SPARKLE_ALPHA)

    lid_cover = np.zeros_like(X)
    lid_line = np.zeros_like(X)
    lid_lash = np.zeros_like(X)
    lid_zone = ellipse_mask(X, Y, cx, cy, rx_s + 3.0, ry_s + 2.5, tilt, aa=1.4)
    y_cut = None

    if lid_mode == 'half':
        y_cut = cy - 2.0 + 0.10 * side * (X - cx)
    elif lid_mode == 'determined':
        y_cut = cy - 4.0 - 0.24 * side * (X - cx)
    elif lid_mode == 'sad':
        y_cut = cy - 2.5 + 0.30 * side * (X - cx)

    if y_cut is not None:
        lid_cover = (1.0 - smoothstep(y_cut - 1.0, y_cut + 1.0, Y)) * lid_zone
        lid_line = (1.0 - smoothstep(0.0, 2.2, np.abs(Y - y_cut))) * lid_zone
        blend(c, lid_cover, EYELID_RGB, SKIN_SHADE_A)
        blend(c, lid_line, COCOA_RGB, COCOA_ALPHA)
        lx_end = cx + side * 24.5
        if lid_mode == 'half':
            ly_end = cy - 2.0 + 0.10 * 24.5
        elif lid_mode == 'determined':
            ly_end = cy - 4.0 - 0.24 * 24.5
        else:
            ly_end = cy - 2.5 + 0.30 * 24.5
        lid_lash = polyline_mask(X, Y, [(lx_end - side * 2.0, ly_end), (lx_end + side * 4.5, ly_end - 2.8)], 1.8, aa=1.1)
        blend(c, lid_lash, COCOA_RGB, COCOA_ALPHA)

    blend_rgba(mix, lash_m, MIX_DARK_MATTE)
    blend_rgba(mix, sclera_m, MIX_EYE_GLOSS)
    blend_rgba(mix, iris_m, MIX_DARK_MATTE)
    blend_rgba(mix, sp_m, MIX_EYE_GLOSS)
    if y_cut is not None:
        blend_rgba(mix, lid_cover, MIX_SKIN_FACE)
        blend_rgba(mix, np.clip(lid_line + lid_lash, 0.0, 1.0), MIX_DARK_MATTE)

    bevel_w = 3.8
    H = -1.0 + smoothstep(0.0, bevel_w, sclera_sdf)
    dH_dy, dH_dx = np.gradient(H)
    nx_b = -0.88 * dH_dx
    ny_b = +0.88 * dH_dy
    inside_socket = 1.0 - smoothstep(-0.5, bevel_w * 0.75, sclera_sdf)
    nrm_nx[:] = nrm_nx * (1.0 - inside_socket) + nx_b
    nrm_ny[:] = nrm_ny * (1.0 - inside_socket) + ny_b

    if y_cut is not None:
        dx = X - cx
        dy = Y - cy
        u = (dx * ca + dy * sa) / rx_s
        v = (-dx * sa + dy * ca) / ry_s
        du = 0.34 * np.clip(u, -1.0, 1.0)
        dv = 0.34 * np.clip(v, -1.0, 1.0)
        dome_nx = du * ca - dv * sa
        dome_ny = -(du * sa + dv * ca)
        lid_inner = (1.0 - smoothstep(y_cut - 1.2, y_cut + 0.6, Y)) * (1.0 - smoothstep(-1.5, 0.5, sclera_sdf))
        nrm_nx[:] = nrm_nx * (1.0 - lid_inner) + (base_xy[..., 0] * 0.5 + dome_nx) * lid_inner
        nrm_ny[:] = nrm_ny * (1.0 - lid_inner) + (base_xy[..., 1] * 0.5 + dome_ny) * lid_inner

        crease_sdf = np.maximum(np.abs(Y - y_cut) - 1.2, sclera_sdf - 0.5)
        Hc = -1.0 + smoothstep(0.0, 2.8, crease_sdf)
        dc_dy, dc_dx = np.gradient(Hc)
        nrm_nx[:] += -0.45 * dc_dx
        nrm_ny[:] += +0.45 * dc_dy


def draw_closed_eye(c, mix, nrm_nx, nrm_ny, base_xy, X, Y, cx, cy, side, style):
    tilt = -7.0 * side
    ang = math.radians(tilt)
    ca, sa = math.cos(ang), math.sin(ang)

    if style == 'sleep':
        rx_l, ry_l = 24.5, 20.5
        lid_sdf = ellipse_sdf(X, Y, cx, cy, rx_l, ry_l, tilt)
        lid_oval = 1.0 - smoothstep(-0.75, 0.75, lid_sdf)
        blend(c, lid_oval, EYELID_RGB, SKIN_SHADE_A)

        ts = np.linspace(-1.0, 1.0, 25)
        pts = [(cx + t * 18.0, cy + 3.0 + 5.5 * (1.0 - t * t) + 0.08 * side * t * 18.0) for t in ts]
        lash_d = polyline_sdf(X, Y, pts, 2.4)
        lash_m = 1.0 - smoothstep(-0.6, 0.6, lash_d)
        blend(c, lash_m, COCOA_RGB, COCOA_ALPHA)

        ex, ey = pts[-1] if side == 1 else pts[0]
        flick_m = polyline_mask(X, Y, [(ex, ey), (ex + side * 4.5, ey - 2.2)], 1.7, aa=1.1)
        blend(c, flick_m, COCOA_RGB, COCOA_ALPHA)
        blend_rgba(mix, np.clip(lash_m + flick_m, 0.0, 1.0), MIX_DARK_MATTE)

        dx = X - cx
        dy = Y - cy
        u = (dx * ca + dy * sa) / rx_l
        v = (-dx * sa + dy * ca) / ry_l
        du = 0.34 * np.clip(u, -1.0, 1.0)
        dv = 0.34 * np.clip(v, -1.0, 1.0)
        dome_nx = du * ca - dv * sa
        dome_ny = -(du * sa + dv * ca)
        lid_w = 1.0 - smoothstep(-1.5, 2.5, lid_sdf)
        nrm_nx[:] = nrm_nx * (1.0 - lid_w) + (base_xy[..., 0] * 0.5 + dome_nx) * lid_w
        nrm_ny[:] = nrm_ny * (1.0 - lid_w) + (base_xy[..., 1] * 0.5 + dome_ny) * lid_w

        Hl = -1.0 + smoothstep(0.0, 3.0, lash_d)
        dl_dy, dl_dx = np.gradient(Hl)
        nrm_nx[:] += -0.45 * dl_dx
        nrm_ny[:] += +0.45 * dl_dy

    elif style == 'happy':
        ts = np.linspace(-1.0, 1.0, 29)
        pts = [(cx + t * 18.5, cy + 4.5 - 12.5 * (1.0 - t * t)) for t in ts]
        d = polyline_sdf(X, Y, pts, 3.2)
        m = 1.0 - smoothstep(-0.65, 0.65, d)
        blend(c, m, COCOA_RGB, COCOA_ALPHA)
        blend_rgba(mix, m, MIX_DARK_MATTE)

        Hs = -1.0 + smoothstep(0.0, 3.2, d)
        ds_dy, ds_dx = np.gradient(Hs)
        in_s = 1.0 - smoothstep(-0.5, 2.4, d)
        nrm_nx[:] = nrm_nx * (1.0 - in_s) - 0.56 * ds_dx
        nrm_ny[:] = nrm_ny * (1.0 - in_s) + 0.56 * ds_dy

    elif style == 'wince':
        if side == -1:
            pts = [(cx - 14.0, cy - 11.0), (cx + 12.0, cy + 0.5), (cx - 14.0, cy + 12.0)]
        else:
            pts = [(cx + 14.0, cy - 11.0), (cx - 12.0, cy + 0.5), (cx + 14.0, cy + 12.0)]
        d = polyline_sdf(X, Y, pts, 3.1)
        m = 1.0 - smoothstep(-0.65, 0.65, d)
        blend(c, m, COCOA_RGB, COCOA_ALPHA)
        blend_rgba(mix, m, MIX_DARK_MATTE)

        Hs = -1.0 + smoothstep(0.0, 3.2, d)
        ds_dy, ds_dx = np.gradient(Hs)
        in_s = 1.0 - smoothstep(-0.5, 2.4, d)
        nrm_nx[:] = nrm_nx * (1.0 - in_s) - 0.56 * ds_dx
        nrm_ny[:] = nrm_ny * (1.0 - in_s) + 0.56 * ds_dy


def build_eyes(orig_nrm_dir, out_dir):
    h, w = 128, 256
    X, Y = make_grid(h, w)
    lx, rx, cy = 57.0, 198.0, 55.0
    base_xy = build_clean_eye_nrm_base(orig_nrm_dir)

    specs = {
        0:  ('open',  0.0,  0.0, 'none', False),
        1:  ('open',  0.0,  0.0, 'half', False),
        2:  ('sleep', 0.0,  0.0, 'none', False),
        3:  ('open',  0.0,  0.5, 'determined', False),
        4:  ('open',  0.0,  1.0, 'sad', False),
        5:  ('happy', 0.0,  0.0, 'none', False),
        6:  ('open',  0.0,  0.0, 'none', True),
        7:  ('wince', 0.0,  0.0, 'none', False),
        8:  ('open',  5.5,  0.0, 'none', False),
        9:  ('open',  5.5,  0.0, 'half', False),
        10: ('open', -5.5,  0.0, 'none', False),
        11: ('open', -5.5,  0.0, 'half', False),
        12: ('open',  0.0, -3.5, 'none', False),
        13: ('open',  0.0, -3.5, 'half', False),
        14: ('open',  0.0,  3.5, 'none', False),
        15: ('open',  0.0,  3.5, 'half', False),
    }

    for idx, (mode, gx, gy, lid, shocked) in specs.items():
        c = base_skin(h, w)
        mix = base_mix(h, w, MIX_SKIN_FACE)
        nrm_nx = base_xy[..., 0].copy()
        nrm_ny = base_xy[..., 1].copy()

        if mode == 'open':
            draw_kawaii_eye(c, mix, nrm_nx, nrm_ny, base_xy, X, Y, lx, cy, -1, gx, gy, lid, shocked)
            draw_kawaii_eye(c, mix, nrm_nx, nrm_ny, base_xy, X, Y, rx, cy, +1, gx, gy, lid, shocked)
        else:
            draw_closed_eye(c, mix, nrm_nx, nrm_ny, base_xy, X, Y, lx, cy, -1, mode)
            draw_closed_eye(c, mix, nrm_nx, nrm_ny, base_xy, X, Y, rx, cy, +1, mode)

        add_acnh_grain(c, seed=200 + idx, amp=2.3)
        write_png(os.path.join(out_dir, f'mEye_Alb.{idx}.png'), c)
        write_png(os.path.join(out_dir, f'mEye_Mix.{idx}.png'), mix)
        write_png(os.path.join(out_dir, f'mEye_Nrm.{idx}.png'), encode_normal_xy(nrm_nx, nrm_ny))


# ---------------------------------------------------------------------------
# 3. mMouth_Alb.0..8, mMouth_Mix.0..8, mMouth_Nrm.0..8 (256 x 128 each)
# ---------------------------------------------------------------------------
def add_rosy_cheeks(c, X, Y):
    for cx, ang in [(72.0, -6.0), (183.0, 6.0)]:
        glow = soft_ellipse(X, Y, cx, 46.0, 27.5, 18.5, power=1.55, angle_deg=ang)
        blend(c, glow * 0.80, BLUSH_RGB, BLUSH_ALPHA)
        core = soft_ellipse(X, Y, cx, 45.5, 17.0, 11.2, power=1.45, angle_deg=ang)
        blend(c, core * 0.48, BLUSH_RGB, BLUSH_ALPHA)
        hi = soft_ellipse(X, Y, cx - 4.0, 41.5, 5.5, 3.0, power=1.5, angle_deg=ang)
        blend(c, hi * 0.35, CREAM_RGB, CREAM_ALPHA)


def draw_w_smile(c, X, Y, cx=127.5, cy=41.5, width=22.0, dip=4.2, thickness=2.5):
    ts = np.linspace(-1.0, 1.0, 65)
    pts = []
    for t in ts:
        x = cx + t * width
        s = abs(t)
        y = cy + dip * math.sin(math.pi * s) - 2.6 * (s ** 2.6)
        pts.append((x, y))
    d = polyline_sdf(X, Y, pts, thickness)
    blend(c, 1.0 - smoothstep(-0.6, 0.6, d), COCOA_RGB, COCOA_ALPHA)
    return d


def draw_open_smile(c, X, Y, cx, cy, rx, ry_top, ry_bot, tongue=True):
    dx = (X - cx) / rx
    top_y = cy - ry_top * np.clip(1.0 - dx * dx, 0.0, 1.0)
    bot_y = cy + ry_bot * np.sqrt(np.clip(1.0 - dx * dx, 0.0, 1.0))

    d_top = top_y - Y
    d_bot = Y - bot_y
    d_side = (np.abs(dx) - 1.0) * rx
    sdf = np.maximum(np.maximum(d_top, d_bot), d_side)
    fill_m = 1.0 - smoothstep(-0.8, 0.8, sdf)
    border_m = (1.0 - smoothstep(-0.8, 0.8, sdf - 2.4)) * (1.0 - fill_m * 0.85)

    blend(c, fill_m, MOUTH_IN_RGB, MOUTH_ALPHA)
    if tongue:
        tg = ellipse_mask(X, Y, cx, cy + ry_bot * 0.72, rx * 0.62, ry_bot * 0.56, 0, aa=1.4) * fill_m
        blend(c, tg, MOUTH_TONGUE, MOUTH_ALPHA + 4.0)

    outline_pts_top = [(cx + t * (rx + 4.0), cy - ry_top * max(0.0, 1.0 - t * t) - 2.5 * (abs(t) ** 3.0))
                       for t in np.linspace(-1.0, 1.0, 41)]
    top_d = polyline_sdf(X, Y, outline_pts_top, 2.2)
    blend(c, border_m, COCOA_RGB, COCOA_ALPHA)
    blend(c, 1.0 - smoothstep(-0.6, 0.6, top_d), COCOA_RGB, COCOA_ALPHA)
    return np.minimum(sdf - 2.4, top_d)


def draw_open_oval(c, X, Y, cx, cy, rx, ry, tongue=True):
    outer_d = ellipse_sdf(X, Y, cx, cy, rx + 2.4, ry + 2.4, 0)
    inner_d = ellipse_sdf(X, Y, cx, cy, rx, ry, 0)
    outer = 1.0 - smoothstep(-0.6, 0.6, outer_d)
    inner = 1.0 - smoothstep(-0.6, 0.6, inner_d)
    blend(c, outer, COCOA_RGB, COCOA_ALPHA)
    blend(c, inner, MOUTH_IN_RGB, MOUTH_ALPHA)
    if tongue:
        tg = ellipse_mask(X, Y, cx, cy + ry * 0.55, rx * 0.68, ry * 0.58, 0, aa=1.3) * inner
        blend(c, tg, MOUTH_TONGUE, MOUTH_ALPHA + 4.0)
    return outer_d


def build_mouths(orig_nrm_dir, out_dir):
    h, w = 128, 256
    X, Y = make_grid(h, w)
    cx, cy = 127.5, 42.5
    base_xy = build_clean_mouth_nrm_base(orig_nrm_dir)

    for idx in range(9):
        c = base_skin(h, w)
        add_rosy_cheeks(c, X, Y)
        is_open = idx in (1, 2, 4, 5, 7, 8)

        if idx == 0:
            mouth_sdf = draw_w_smile(c, X, Y, cx, cy - 0.5, width=21.0, dip=4.4, thickness=2.4)
        elif idx == 1:
            mouth_sdf = draw_open_smile(c, X, Y, cx, cy - 1.0, rx=16.5, ry_top=1.5, ry_bot=9.0, tongue=True)
        elif idx == 2:
            mouth_sdf = draw_open_smile(c, X, Y, cx, cy - 1.5, rx=20.0, ry_top=1.8, ry_bot=14.5, tongue=True)
        elif idx == 3:
            ts = np.linspace(-1.0, 1.0, 41)
            pts = [(cx + t * 18.0, cy + 2.0 * (t * t) - 1.0) for t in ts]
            mouth_sdf = polyline_sdf(X, Y, pts, 2.3)
            blend(c, 1.0 - smoothstep(-0.6, 0.6, mouth_sdf), COCOA_RGB, COCOA_ALPHA)
        elif idx == 4:
            mouth_sdf = draw_open_oval(c, X, Y, cx, cy + 1.0, rx=12.0, ry=6.0, tongue=True)
        elif idx == 5:
            mouth_sdf = draw_open_oval(c, X, Y, cx, cy + 1.5, rx=13.5, ry=9.5, tongue=True)
        elif idx == 6:
            ts = np.linspace(-1.0, 1.0, 31)
            pts = [(cx + t * 11.5, cy + 3.2 * (t * t) - 1.5) for t in ts]
            mouth_sdf = polyline_sdf(X, Y, pts, 2.3)
            blend(c, 1.0 - smoothstep(-0.6, 0.6, mouth_sdf), COCOA_RGB, COCOA_ALPHA)
        elif idx == 7:
            mouth_sdf = draw_open_oval(c, X, Y, cx, cy + 1.0, rx=7.5, ry=7.5, tongue=True)
        elif idx == 8:
            mouth_sdf = draw_open_oval(c, X, Y, cx, cy + 2.0, rx=10.5, ry=12.0, tongue=True)

        mix = base_mix(h, w, MIX_SKIN_FACE)
        mouth_mask = 1.0 - smoothstep(-0.8, 0.8, mouth_sdf)
        blend_rgba(mix, mouth_mask, MIX_DARK_MATTE)

        if is_open:
            nx, ny = apply_recess_bevel(base_xy, mouth_sdf, bevel_w=3.6, strength=0.76)
        else:
            nx, ny = apply_recess_bevel(base_xy, mouth_sdf, bevel_w=3.2, strength=0.56)

        add_acnh_grain(c, seed=300 + idx, amp=2.3)
        write_png(os.path.join(out_dir, f'mMouth_Alb.{idx}.png'), c)
        write_png(os.path.join(out_dir, f'mMouth_Mix.{idx}.png'), mix)
        write_png(os.path.join(out_dir, f'mMouth_Nrm.{idx}.png'), encode_normal_xy(nx, ny))


def main():
    p = argparse.ArgumentParser(description='Generate all 77 Cute Frobert Alb/Mix/Nrm textures')
    p.add_argument('--orig-nrm-dir', required=True, help='directory containing extracted mMouth_Nrm.0.png and mEye_Nrm.0.png')
    p.add_argument('--out-dir', required=True, help='output directory for generated PNGs')
    a = p.parse_args()

    os.makedirs(a.out_dir, exist_ok=True)
    build_body(a.out_dir)
    build_eyes(a.orig_nrm_dir, a.out_dir)
    build_mouths(a.orig_nrm_dir, a.out_dir)
    print(f'OK  Generated all 77 Cute Frobert textures (Alb + Mix + Nrm) in {a.out_dir}')


if __name__ == '__main__':
    main()
