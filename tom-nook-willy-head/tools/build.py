"""Tom Nook Willy Head for ACNH 3.0.3: attaches a glossy pastel-pink rubber willy prop
(with flared suction-cup base) to the top of Tom Nook's head.

    py tom-nook-willy-head/tools/build.py --romfs <romfs folder> --toolbox <Switch-Toolbox folder>
                                          [--blender <blender.exe>] [--out out]
                                          [--mods <mod romfs> ...] [--no-rstb]

Inputs are your own ACNH 3.0.3 romfs dump (Model/NpcSpRco.Nin_NX_NVN.zs and
System/Resource/ResourceSizeTable.srsizetable). Nothing of the game ships with this script.

Requires Windows (for Switch Toolbox's .NET Framework 4.x DLLs under Windows PowerShell 5.1)
and Blender 5.x (headless 3D sculpting). Python standard library only (zero pip packages).

Writes <out>/romfs/, <out>/tom-nook-willy-head.zip (Atmosphere/Peanuts layout), and
<out>/tom-nook-willy-head-emulators.zip (one mod folder for Eden, Citron, Ryujinx, yuzu).
"""
import argparse
import glob
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

TITLE = '01006F8002326000'
ZIP_DATE = (2026, 1, 1, 0, 0, 0)
SLUG = 'tom-nook-willy-head'

MODEL_REL = 'Model/NpcSpRco.Nin_NX_NVN.zs'
RSTB_REL = 'System/Resource/ResourceSizeTable.srsizetable'
RSTB_KEY = 'Model/NpcSpRco.Nin_NX_NVN'


def resolve_input(romfs: str, mods: list[str], rel_path: str) -> str:
    parts = rel_path.split('/')
    for m in mods:
        cand = os.path.join(m, *parts)
        if os.path.isfile(cand):
            return cand
    src = os.path.join(romfs, *parts)
    if not os.path.isfile(src):
        sys.exit(f'missing RomFS file: {src}')
    return src


def find_blender(explicit: str | None) -> str:
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        sys.exit(f'Blender executable not found: {explicit}')
    found = shutil.which('blender')
    if found:
        return found
    candidates = sorted(
        glob.glob(r'C:\Program Files\Blender Foundation\Blender *\blender.exe'),
        reverse=True,
    )
    if candidates:
        return candidates[0]
    sys.exit('Blender not found: install Blender 5.x or pass --blender <path to blender.exe>')


def find_powershell51() -> str:
    win_ps = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'),
                          'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
    if os.path.isfile(win_ps):
        return win_ps
    found = shutil.which('powershell.exe')
    if found:
        return found
    sys.exit('Windows PowerShell 5.1 (powershell.exe) not found; required for Switch Toolbox .NET 4.x DLLs')


def read_png(path: str) -> tuple[int, int, int, list[bytearray]]:
    with open(path, 'rb') as f:
        data = f.read()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        sys.exit(f'not a PNG file: {path}')
    pos = 8
    idat = bytearray()
    w = h = ct = 0
    while pos < len(data):
        length = struct.unpack_from('>I', data, pos)[0]
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b'IHDR':
            w, h, bit_depth, ct, _, _, _ = struct.unpack('>IIBBBBB', chunk)
            if bit_depth != 8 or ct not in (2, 6):
                sys.exit(f'{path}: unsupported PNG format (bit_depth={bit_depth}, color_type={ct})')
        elif ctype == b'IDAT':
            idat.extend(chunk)
    raw = zlib.decompress(bytes(idat))
    bpp = 3 if ct == 2 else 4
    stride = w * bpp
    rows: list[bytearray] = []
    prev = bytearray(stride)
    idx = 0
    for _ in range(h):
        ft = raw[idx]
        idx += 1
        row = bytearray(raw[idx:idx + stride])
        idx += stride
        if ft == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ft == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ft == 3:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ft == 4:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 0xFF
        elif ft != 0:
            sys.exit(f'{path}: unsupported PNG filter type {ft}')
        rows.append(row)
        prev = row
    return w, h, bpp, rows


def write_png(path: str, w: int, h: int, bpp: int, rows: list[bytearray]):
    ct = 6 if bpp == 4 else 2

    def make_chunk(ctype: bytes, payload: bytes) -> bytes:
        return (struct.pack('>I', len(payload)) + ctype + payload
                + struct.pack('>I', zlib.crc32(ctype + payload) & 0xFFFFFFFF))

    ihdr = struct.pack('>IIBBBBB', w, h, 8, ct, 0, 0, 0)
    raw = b''.join(b'\x00' + bytes(r) for r in rows)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + make_chunk(b'IHDR', ihdr)
                + make_chunk(b'IDAT', zlib.compress(raw, 6)) + make_chunk(b'IEND', b''))


def fill_rect(rows: list[bytearray], bpp: int, y0: int, y1: int, x0: int, x1: int, pixel: tuple[int, ...]):
    px = bytes(pixel[:bpp])
    span = px * (x1 - x0)
    s0, s1 = x0 * bpp, x1 * bpp
    for y in range(y0, y1):
        rows[y][s0:s1] = span


def paint_mbody_textures(orig_dir: str, out_dir: str):
    """Paint the unused UV strip x=[256..352], y=[0..32] on mBody_Alb, mBody_Mix, and mBody_Nrm."""
    os.makedirs(out_dir, exist_ok=True)

    # 1. mBody_Alb: pastel-pink silicone zones with alpha ~150 matching ACNH character shading
    w, h, bpp, rows = read_png(os.path.join(orig_dir, 'mBody_Alb.png'))
    fill_rect(rows, bpp, 0, 32, 256, 291, (232, 134, 170, 150))  # suction cup: richer rose-pink
    fill_rect(rows, bpp, 0, 32, 291, 322, (254, 174, 202, 152))  # shaft & base: bubblegum pastel pink
    fill_rect(rows, bpp, 0, 32, 322, 339, (248, 148, 184, 152))  # tip: warmer blush pastel pink
    fill_rect(rows, bpp, 0, 32, 339, 352, (178,  74, 114, 148))  # recessed tip slit: shaded rose crease
    write_png(os.path.join(out_dir, 'mBody_Alb.png'), w, h, bpp, rows)

    # 2. mBody_Mix: low roughness (~72) for glossy smooth rubber vs matte fur (~255)
    mix_path = os.path.join(orig_dir, 'mBody_Mix.png')
    if os.path.isfile(mix_path):
        w, h, bpp, rows = read_png(mix_path)
        fill_rect(rows, bpp, 0, 32, 256, 352, (72, 72, 72, 255))
        write_png(os.path.join(out_dir, 'mBody_Mix.png'), w, h, bpp, rows)

    # 3. mBody_Nrm: flat tangent-space normal (128, 128, 255) so surface is smooth with no fur bumps
    nrm_path = os.path.join(orig_dir, 'mBody_Nrm.png')
    if os.path.isfile(nrm_path):
        w, h, bpp, rows = read_png(nrm_path)
        fill_rect(rows, bpp, 0, 32, 256, 352, (128, 128, 255, 255))
        write_png(os.path.join(out_dir, 'mBody_Nrm.png'), w, h, bpp, rows)

    print('OK  Painted mBody_Alb, mBody_Mix, and mBody_Nrm in unused UV strip [256..352, 0..32]')


def yaz0_decompress(data: bytes) -> bytes:
    if data[:4] != b'Yaz0':
        sys.exit(f'expected Yaz0 header, got {data[:4]!r}')
    uncomp_size = struct.unpack_from('>I', data, 4)[0]
    out = bytearray(uncomp_size)
    src = 16
    dst = 0
    while dst < uncomp_size:
        flags = data[src]
        src += 1
        for bit in range(8):
            if dst >= uncomp_size:
                break
            if flags & (0x80 >> bit):
                out[dst] = data[src]
                dst += 1
                src += 1
            else:
                b1, b2 = data[src], data[src + 1]
                src += 2
                dist = (((b1 & 0x0F) << 8) | b2) + 1
                cnt = b1 >> 4
                if cnt == 0:
                    cnt = data[src] + 0x12
                    src += 1
                else:
                    cnt += 2
                for _ in range(cnt):
                    out[dst] = out[dst - dist]
                    dst += 1
    return bytes(out)


def yaz0_compress_literal(raw: bytes) -> bytes:
    n = len(raw)
    out = bytearray(b'Yaz0' + struct.pack('>III', n, 0, 0))
    for i in range(0, n, 8):
        out.append(0xFF)
        out.extend(raw[i:i + 8])
    return bytes(out)


def patch_rstb(src_path: str, sarc_uncompressed_size: int) -> bytes:
    with open(src_path, 'rb') as f:
        raw = bytearray(yaz0_decompress(f.read()))
    if raw[:4] != b'RSTC':
        sys.exit(f'{src_path}: unexpected RSTB magic {raw[:4]!r}')
    crc_count = struct.unpack_from('<I', raw, 4)[0]
    target_crc = zlib.crc32(RSTB_KEY.encode('ascii')) & 0xFFFFFFFF

    lo, hi = 0, crc_count - 1
    found = -1
    while lo <= hi:
        mid = (lo + hi) // 2
        off = 12 + 12 * mid
        ec = struct.unpack_from('<I', raw, off)[0]
        if ec == target_crc:
            found = off
            break
        if ec < target_crc:
            lo = mid + 1
        else:
            hi = mid - 1
    if found < 0:
        sys.exit(f'RSTB entry not found for {RSTB_KEY} ({target_crc:#010x})')

    old_sz = struct.unpack_from('<I', raw, found + 4)[0]
    new_sz = ((sarc_uncompressed_size + 131072 + 15) // 16) * 16
    final_sz = max(old_sz, new_sz)
    struct.pack_into('<I', raw, found + 4, final_sz)

    packed = yaz0_compress_literal(bytes(raw))
    if yaz0_decompress(packed) != bytes(raw):
        sys.exit('RSTB Yaz0 round-trip verification failed')
    print(f'OK  {RSTB_REL}: {RSTB_KEY} ({target_crc:#010x}) {old_sz} -> {final_sz} '
          f'(uncompressed SARC={sarc_uncompressed_size} B, Yaz0={len(packed)} B)')
    return packed


def write_zip(path: str, files: dict[str, bytes], prefix: str):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel_path, data in sorted(files.items()):
            zi = zipfile.ZipInfo(prefix + rel_path, date_time=ZIP_DATE)
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--romfs', required=True, help='path to your ACNH 3.0.3 romfs dump')
    p.add_argument('--toolbox', required=True, help='path to Switch Toolbox directory (containing .NET DLLs)')
    p.add_argument('--blender', default=None, help='path to blender.exe (auto-detected if omitted)')
    p.add_argument('--out', default='out', help='output directory (default: out)')
    p.add_argument('--mods', nargs='*', default=[],
                   help='optional romfs folders of other mods in load order (e.g. an existing RSTB to build on top of)')
    p.add_argument('--no-rstb', action='store_true',
                   help='skip generating ResourceSizeTable.srsizetable (use if merging with ACNH RSTB Fixer)')
    a = p.parse_args()

    if sys.platform != 'win32':
        sys.exit('this builder requires Windows (Switch Toolbox DLLs run under Windows PowerShell 5.1)')

    tools_dir = os.path.dirname(os.path.abspath(__file__))
    build_prop_py = os.path.join(tools_dir, 'build_prop.py')
    pack_bfres_ps1 = os.path.join(tools_dir, 'pack_bfres.ps1')

    blender = find_blender(a.blender)
    ps51 = find_powershell51()
    model_src = resolve_input(a.romfs, a.mods, MODEL_REL)
    rstb_src = None if a.no_rstb else resolve_input(a.romfs, a.mods, RSTB_REL)

    with tempfile.TemporaryDirectory(prefix='acnh-willy-') as tmp:
        mesh_json = os.path.join(tmp, 'prop_mesh.json')
        orig_png = os.path.join(tmp, 'orig_png')
        mod_png = os.path.join(tmp, 'mod_png')
        mod_zs = os.path.join(tmp, 'NpcSpRco.Nin_NX_NVN.zs')
        size_txt = os.path.join(tmp, 'sarc_size.txt')

        # 1. Sculpt 3D mesh in headless Blender
        subprocess.run(
            [blender, '--background', '--python-exit-code', '1', '--python', build_prop_py,
             '--', '--out-json', mesh_json],
            check=True,
        )

        # 2. Extract vanilla mBody textures from NpcSpRco.Nin_NX_NVN.zs
        subprocess.run(
            [ps51, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', pack_bfres_ps1,
             '-Mode', 'Extract', '-ToolboxDir', a.toolbox, '-InputZs', model_src, '-OrigPngDir', orig_png],
            check=True,
        )

        # 3. Paint pastel-pink rubber strip on mBody_Alb/Mix/Nrm (pure Python)
        paint_mbody_textures(orig_png, mod_png)

        # 4. Inject mesh + textures into BFRES, repack aligned SARC + Zstd, verify round-trip
        subprocess.run(
            [ps51, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', pack_bfres_ps1,
             '-Mode', 'Pack', '-ToolboxDir', a.toolbox, '-InputZs', model_src,
             '-MeshJson', mesh_json, '-ModPngDir', mod_png, '-OutputZs', mod_zs, '-SizeOutFile', size_txt],
            check=True,
        )

        with open(mod_zs, 'rb') as f:
            model_bytes = f.read()
        with open(size_txt, 'r', encoding='utf-8') as f:
            sarc_uncomp_size = int(f.read().strip())

    files: dict[str, bytes] = {MODEL_REL: model_bytes}
    if rstb_src is not None:
        files[RSTB_REL] = patch_rstb(rstb_src, sarc_uncomp_size)

    for rel_path, data in files.items():
        dst = os.path.join(a.out, 'romfs', *rel_path.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as f:
            f.write(data)

    atmo_zip = os.path.join(a.out, f'{SLUG}.zip')
    emu_zip = os.path.join(a.out, f'{SLUG}-emulators.zip')
    write_zip(atmo_zip, files, f'atmosphere/contents/{TITLE}/romfs/')
    write_zip(emu_zip, files, f'{SLUG}/romfs/')
    print(f'\nwrote {os.path.join(a.out, "romfs")}, {atmo_zip}, {emu_zip}')


if __name__ == '__main__':
    main()
