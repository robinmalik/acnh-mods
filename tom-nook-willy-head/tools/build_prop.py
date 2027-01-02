"""Headless Blender script for tom-nook-willy-head (ACNH 3.0.3).

Sculpts a cartoon-smooth, glossy pastel-pink rubber willy prop with a flared suction-cup
base seated flush on Tom Nook's skull crown, slightly flopped forward and gently to the
side, and exports deduplicated per-corner vertex positions, smooth normals, tangents,
top-down BFRES UVs, and triangle indices in ACNH Y-up model space.

Run via Blender:
    blender --background --python build_prop.py -- --out-json prop_mesh.json
                                                   [--out-obj prop.obj]
                                                   [--out-blend prop.blend]
"""
import argparse
import json
import math
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

# Base anchor on Tom Nook's skull crown (between ears, seated firmly into the skull dome).
# ACNH / BFRES model space: +X character-left, +Y up, +Z forward.
# Tom Nook's head crown top is at X=0, Y=13.775, Z=0.0..+0.5; ears sit around X=±2.18, Y=13.3, Z=-0.58.
ANCHOR_X = 0.0
ANCHOR_Y = 13.58
ANCHOR_Z = 0.15

# Empty UV patch on Tom Nook's 512x512 mBody_Alb / mBody_Mix / mBody_Nrm:
# Confirmed 100% unused: x in [256..352], y_img in [0..32].
# In BFRES UV (_u0): u = x / 512, v = y_img / 512 (top-down; Blender/OBJ use 1 - v).
# Split into 4 padded horizontal zones:
#   Zone 0 (suction cup): u=[0.518..0.553], bfres_v=[0.015..0.048]
#   Zone 1 (shaft/base):  u=[0.580..0.615], bfres_v=[0.015..0.048]
#   Zone 2 (tip):         u=[0.635..0.658], bfres_v=[0.015..0.048]
#   Zone 3 (tip slit):    u=[0.666..0.682], bfres_v=[0.015..0.048]


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0 + 1e-8)))
    return t * t * (3.0 - 2.0 * t)


def skull_drop(dx: float, dz: float) -> float:
    """Match Tom Nook's dome skull curvature around (ANCHOR_X, ANCHOR_Z)."""
    r2 = dx * dx + dz * dz
    back_drop = -0.06 * max(0.0, -dz)
    return -0.075 * r2 + back_drop


def eval_spine(s: float) -> Vector:
    """Smooth slightly-flopped centerline for s in [0, 1] (~6.4 units arc length)."""
    y = (ANCHOR_Y + 0.64) + (4.55 * 1.10) * s - (1.55 * 1.10) * (s ** 2.20)
    z = ANCHOR_Z + (0.22 * 1.10) * s + (3.25 * 1.10) * (s ** 1.75)
    x = ANCHOR_X + (0.72 * 1.10) * (s ** 1.85)
    return Vector((x, y, z))


def spine_frame(s: float):
    eps = 0.002
    p0 = eval_spine(max(0.0, s - eps))
    p1 = eval_spine(min(1.0, s + eps))
    T = (p1 - p0).normalized()
    ref = Vector((1.0, 0.0, 0.0))
    B = T.cross(ref).normalized()
    N = B.cross(T).normalized()
    return eval_spine(s), T, N, B


def shaft_radius(s: float) -> float:
    if s < 0.12:
        t = s / 0.12
        return 0.96 - 0.11 * smoothstep(0.0, 1.0, t)
    if s < 0.68:
        t = (s - 0.12) / 0.56
        return 0.85 - 0.04 * math.sin(math.pi * t)
    if s < 0.74:
        t = (s - 0.68) / 0.06
        return 0.85 - 0.05 * smoothstep(0.0, 1.0, t)
    if s < 0.80:
        t = (s - 0.74) / 0.06
        return 0.80 + 0.13 * smoothstep(0.0, 1.0, t)
    t = (s - 0.80) / 0.20
    return 0.93 * ((1.0 - t * t) ** 0.62) * (1.0 - 0.12 * t)


def parse_args():
    argv = sys.argv
    if '--' in argv:
        argv = argv[argv.index('--') + 1:]
    else:
        argv = []
    p = argparse.ArgumentParser(description='Build tom-nook-willy-head 3D prop mesh in Blender')
    p.add_argument('--out-json', required=True, help='output JSON path for BFRES injector')
    p.add_argument('--out-obj', default=None, help='optional OBJ export path')
    p.add_argument('--out-blend', default=None, help='optional .blend save path')
    return p.parse_args(argv)


def main():
    args = parse_args()
    bpy.ops.wm.read_factory_settings(use_empty=True)

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new('UVMap')

    # Part 1: Flared rubber suction-cup base tucked into Tom Nook's skull dome
    seg = 20
    cup_rings = [
        (1.60, -0.18, True),
        (1.72,  0.12, True),
        (1.64,  0.34, True),
        (1.32,  0.48, True),
        (1.08,  0.60, False),
        (0.98,  0.68, False),
    ]

    cup_vrings = []
    for r, h_off, follow_skull in cup_rings:
        ring = []
        for i in range(seg):
            ang = 2.0 * math.pi * i / seg
            dx = r * math.cos(ang)
            dz = -r * math.sin(ang)  # matches shaft_vrings (N=+X, B=-Z) for CCW outward winding
            y = ANCHOR_Y + h_off + (skull_drop(dx, dz) if follow_skull else -0.05 * r * r)
            ring.append(bm.verts.new((ANCHOR_X + dx, y, ANCHOR_Z + dz)))
        cup_vrings.append(ring)

    # Cap buried bottom of suction cup so the shell is a watertight closed manifold
    v_cup_bot = bm.verts.new((ANCHOR_X, ANCHOR_Y - 0.25, ANCHOR_Z))
    r_bot = cup_vrings[0]
    for i in range(seg):
        j = (i + 1) % seg
        f = bm.faces.new((v_cup_bot, r_bot[j], r_bot[i]))
        f.smooth = False
        for loop in f.loops:
            loop[uv_layer].uv = (0.535, 1.0 - 0.032)

    for ri in range(len(cup_vrings) - 1):
        r0, r1 = cup_vrings[ri], cup_vrings[ri + 1]
        for i in range(seg):
            j = (i + 1) % seg
            f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            f.smooth = True
            u0 = 0.518 + 0.035 * (i / seg)
            u1 = 0.518 + 0.035 * ((i + 1) / seg)
            bv0 = 0.015 + 0.033 * (ri / (len(cup_vrings) - 1))
            bv1 = 0.015 + 0.033 * ((ri + 1) / (len(cup_vrings) - 1))
            for loop, (u, bv) in zip(f.loops, [(u0, bv0), (u1, bv0), (u1, bv1), (u0, bv1)]):
                loop[uv_layer].uv = (u, 1.0 - bv)

    # Part 2: Slightly-flopped smooth rubber shaft + tapered tip with recessed vertical slit
    s_vals = [
        0.00, 0.06, 0.14, 0.22, 0.30, 0.38, 0.46, 0.54, 0.62, 0.68,
        0.72, 0.75, 0.78, 0.81, 0.85, 0.89, 0.93, 0.96, 0.982, 0.994,
    ]

    shaft_vrings = []
    for s in s_vals:
        center, T, N, B = spine_frame(s)
        rad = shaft_radius(s)
        rx = rad * (0.94 if s >= 0.76 else 1.0)
        rb = rad * (1.03 if 0.76 <= s <= 0.88 else 1.0)
        ring = []
        for i in range(seg):
            ang = 2.0 * math.pi * i / seg
            ca, sa = math.cos(ang), math.sin(ang)
            extra = 0.03 * sa if (0.76 <= s <= 0.86) else 0.0
            slit_depth = 0.0
            if s >= 0.92:
                tip_t = smoothstep(0.92, 0.994, s)
                groove = math.exp(-((ca / 0.24) ** 2))
                slit_depth = 0.24 * tip_t * groove
            pos = center + N * (rx * ca) + B * ((rb + extra) * sa) - T * slit_depth
            ring.append(bm.verts.new(pos))
        shaft_vrings.append((s, ring))

    # Stitch top of suction cup to base of shaft
    r_cup_top = cup_vrings[-1]
    r_shaft_0 = shaft_vrings[0][1]
    for i in range(seg):
        j = (i + 1) % seg
        f = bm.faces.new((r_cup_top[i], r_cup_top[j], r_shaft_0[j], r_shaft_0[i]))
        f.smooth = True
        for loop in f.loops:
            loop[uv_layer].uv = (0.535, 1.0 - 0.032)

    for ri in range(len(shaft_vrings) - 1):
        s0, r0 = shaft_vrings[ri]
        s1, r1 = shaft_vrings[ri + 1]
        is_tip = s0 >= 0.74
        for i in range(seg):
            j = (i + 1) % seg
            f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            f.smooth = True
            ang_mid = 2.0 * math.pi * ((i + 0.5) / seg)
            in_slit = (s0 >= 0.96) and (abs(math.cos(ang_mid)) < 0.18)
            if in_slit:
                for loop in f.loops:
                    loop[uv_layer].uv = (0.674, 1.0 - 0.032)
            else:
                u_lo, u_hi = (0.635, 0.658) if is_tip else (0.580, 0.615)
                u0 = u_lo + (u_hi - u_lo) * (i / seg)
                u1 = u_lo + (u_hi - u_lo) * ((i + 1) / seg)
                bv0 = 0.015 + 0.033 * s0
                bv1 = 0.015 + 0.033 * s1
                for loop, (u, bv) in zip(f.loops, [(u0, bv0), (u1, bv0), (u1, bv1), (u0, bv1)]):
                    loop[uv_layer].uv = (u, 1.0 - bv)

    # Close tip with recessed slit apex vertex
    tip_center, tip_T, _, _ = spine_frame(1.0)
    v_tip = bm.verts.new(tip_center - tip_T * 0.28)
    last_ring = shaft_vrings[-1][1]
    for i in range(seg):
        j = (i + 1) % seg
        f = bm.faces.new((last_ring[i], last_ring[j], v_tip))
        f.smooth = True
        for loop in f.loops:
            loop[uv_layer].uv = (0.674, 1.0 - 0.032)

    # Part 3: Twin smooth cartoon base lobes nestled above the suction cup
    for side in (-1.0, 1.0):
        lobe_center = Vector((ANCHOR_X + side * 0.72, ANCHOR_Y + 0.74, ANCHOR_Z - 0.42))
        ret = bmesh.ops.create_uvsphere(
            bm, u_segments=14, v_segments=10, radius=0.84,
            matrix=Matrix.Translation(lobe_center) @ Matrix.Diagonal((0.96, 0.92, 1.08, 1.0)),
        )
        lobe_vset = set(ret['verts'])
        for f in bm.faces:
            if all(v in lobe_vset for v in f.verts):
                f.smooth = True
                for loop in f.loops:
                    loop[uv_layer].uv = (0.598, 1.0 - 0.032)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=bm.faces)

    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    vol = bm.calc_volume(signed=True)
    print(f'Manifold check: non_manifold_edges={non_manifold}, signed_volume={vol:.4f}')
    assert non_manifold == 0, f'Mesh has {non_manifold} non-manifold edges'
    assert vol > 0.0, f'Mesh has negative/inverted signed volume: {vol}'

    mesh = bpy.data.meshes.new('PropMesh')
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new('WillyProp', mesh)
    bpy.context.collection.objects.link(obj)
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    mesh.update()
    mesh.calc_tangents(uvmap='UVMap')

    uv_data = mesh.uv_layers['UVMap'].data
    vert_map = {}
    out_verts = []
    out_tris = []

    for poly in mesh.polygons:
        assert len(poly.loop_indices) == 3
        tri = []
        for li in poly.loop_indices:
            loop = mesh.loops[li]
            vi = loop.vertex_index
            p = mesh.vertices[vi].co
            n = loop.normal
            t = loop.tangent
            bsign = loop.bitangent_sign
            uv = uv_data[li].uv
            bu, bv = float(uv.x), float(1.0 - uv.y)  # BFRES UV Y is top-down
            key = (vi, round(bu, 5), round(bv, 5))
            idx = vert_map.get(key)
            if idx is None:
                idx = len(out_verts)
                vert_map[key] = idx
                out_verts.append({
                    'p': [float(p.x), float(p.y), float(p.z)],
                    'n': [float(n.x), float(n.y), float(n.z)],
                    't': [float(t.x), float(t.y), float(t.z), float(bsign if bsign != 0 else -1.0)],
                    'u': [bu, bv],
                })
            tri.append(idx)
        out_tris.append(tri)

    with open(args.out_json, 'w', encoding='utf-8') as f:
        json.dump({'verts': out_verts, 'tris': out_tris}, f)

    if args.out_obj:
        with open(args.out_obj, 'w', encoding='utf-8') as f:
            f.write('o WillyProp\nusemtl mBody\n')
            for v in out_verts:
                f.write(f"v {v['p'][0]:.6f} {v['p'][1]:.6f} {v['p'][2]:.6f}\n")
            for v in out_verts:
                f.write(f"vt {v['u'][0]:.6f} {1.0 - v['u'][1]:.6f}\n")
            for v in out_verts:
                f.write(f"vn {v['n'][0]:.6f} {v['n'][1]:.6f} {v['n'][2]:.6f}\n")
            for a, b, c in out_tris:
                f.write(f'f {a+1}/{a+1}/{a+1} {b+1}/{b+1}/{b+1} {c+1}/{c+1}/{c+1}\n')

    if args.out_blend:
        bpy.ops.wm.save_as_mainfile(filepath=args.out_blend)

    print(f'Built prop mesh in Blender: {len(out_verts)} verts, {len(out_tris)} tris -> {args.out_json}')


if __name__ == '__main__':
    main()
