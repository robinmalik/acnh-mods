"""Timmy & Tommy 10x sell for ACNH 3.0.3: multiplies Bells paid when selling items to Timmy & Tommy.

Patches the Resident Services tent, Nook's Cranny counter, and Nook's Cranny drop-off box.

    py nook-10x-sell/tools/build.py --romfs <romfs folder> [--out out]
                                    [--mods <mod romfs> ...]
                                    [--multiplier 10]

Inputs are your own ACNH 3.0.3 romfs dump (plus optional --mods romfs folders in load order,
first one wins, if another mod already edits SNPC_rcm_00_Common_Sell.bfevfl or
Obj_PurchaseBox.bfevfl). Nothing of the game ships with this script.

Every EventFlow (.bfevfl) edit is strictly in place and keeps its exact vanilla byte size —
no RSTB patch or code mod is needed, and there is zero file overlap with tom-nook-99.9-off,
rare-spawns, fish-sight, fast-pickup, or island-hop.

Writes <out>/romfs/, <out>/nook-<M>x-sell.zip (Atmosphere/Peanuts layout), and
<out>/nook-<M>x-sell-emulators.zip (one mod folder for Eden, Citron, Ryujinx, yuzu).
"""
import argparse
import os
import struct
import sys
import zipfile

TITLE = '01006F8002326000'
ZIP_DATE = (2026, 1, 1, 0, 0, 0)

SELL_FUNCTIONS = frozenset((
    'EventFlowActionShopSellCalc',
    'EventFlowActionShopSellDone',
))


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


def verify_in_place(rel_path: str, orig: bytes, buf: bytearray, allowed: set[int]) -> bytes:
    if len(buf) != len(orig):
        sys.exit(f'{rel_path}: file size changed unexpectedly ({len(buf)} != {len(orig)})')
    for idx, (a, b) in enumerate(zip(orig, buf)):
        if a != b and idx not in allowed:
            sys.exit(f'{rel_path}: unexpected byte modification at offset {idx:#x}')
    return bytes(buf)


def read_bfevfl_string(buf: bytes, off: int) -> str:
    if off == 0:
        return ''
    length = struct.unpack_from('<H', buf, off)[0]
    return buf[off + 2:off + 2 + length].decode('utf-8')


def patch_bfevfl_float_rate(src: str, rel_path: str, expected_patches: int, multiplier: float) -> bytes:
    with open(src, 'rb') as f:
        orig = f.read()
    buf = bytearray(orig)

    if orig[:6] != b'BFEVFL':
        sys.exit(f'not a BFEVFL file: {src}')

    fc_arr = struct.unpack_from('<q', orig, 0x28)[0]
    fc = struct.unpack_from('<q', orig, fc_arr)[0]
    n_actors = struct.unpack_from('<H', orig, fc + 0x10)[0]
    n_events = struct.unpack_from('<H', orig, fc + 0x16)[0]
    actors_ptr = struct.unpack_from('<q', orig, fc + 0x28)[0]
    events_ptr = struct.unpack_from('<q', orig, fc + 0x30)[0]

    actors = []
    for i in range(n_actors):
        a = actors_ptr + i * 0x38
        act_ptr, qry_ptr = struct.unpack_from('<qq', orig, a + 0x18)
        act_cnt, qry_cnt = struct.unpack_from('<HH', orig, a + 0x30)
        acts = [read_bfevfl_string(orig, struct.unpack_from('<q', orig, act_ptr + j * 8)[0])
                for j in range(act_cnt)]
        qrys = [read_bfevfl_string(orig, struct.unpack_from('<q', orig, qry_ptr + j * 8)[0])
                for j in range(qry_cnt)]
        actors.append((acts, qrys))

    allowed: set[int] = set()
    patch_count = 0
    leaf = os.path.basename(rel_path)

    for i in range(n_events):
        e = events_ptr + i * 0x28
        etype = orig[e + 8]
        if etype not in (0, 1):
            continue
        p_ptr = struct.unpack_from('<q', orig, e + 0x10)[0]
        if p_ptr == 0:
            continue

        ai, fi = struct.unpack_from('<HH', orig, e + 0x0C)
        fn = actors[ai][etype][fi]
        if fn not in SELL_FUNCTIONS:
            continue

        p_count = struct.unpack_from('<H', orig, p_ptr + 2)[0]
        dic_ptr = struct.unpack_from('<q', orig, p_ptr + 8)[0]

        for k in range(p_count):
            k_str = read_bfevfl_string(orig, struct.unpack_from('<q', orig, dic_ptr + 8 + (k + 1) * 0x10 + 8)[0])
            if k_str != 'Rate':
                continue

            v_ptr = struct.unpack_from('<q', orig, p_ptr + 0x10 + k * 8)[0]
            if orig[v_ptr] != 4:  # tag 4 = f32 Float
                continue

            val_off = v_ptr + 0x10
            cur_val = struct.unpack_from('<f', orig, val_off)[0]
            if abs(cur_val - 1.0) > 0.0001:
                sys.exit(f'{rel_path} [{i}] {fn}: unexpected vanilla Rate={cur_val:g} (expected 1.0)')

            struct.pack_into('<f', buf, val_off, multiplier)
            allowed.update(range(val_off, val_off + 4))
            patch_count += 1
            print(f'  {leaf} [{i}] {fn}(Rate: {cur_val:g} -> {multiplier:g})')

    if patch_count != expected_patches:
        sys.exit(f'{rel_path}: expected {expected_patches} patches, applied {patch_count} (wrong ACNH version?)')

    out = verify_in_place(rel_path, orig, buf, allowed)
    print(f'OK  {rel_path}: {patch_count} Rate floats patched, size {len(out)} bytes (unchanged)')
    return out


def write_zip(path: str, files: dict[str, bytes], prefix: str):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel_path, data in sorted(files.items()):
            zi = zipfile.ZipInfo(prefix + rel_path, date_time=ZIP_DATE)
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--romfs', required=True, help='path to your ACNH 3.0.3 romfs dump')
    p.add_argument('--out', default='out', help='output directory (default: out)')
    p.add_argument('--mods', nargs='*', default=[],
                   help='optional romfs folders of other mods in load order (first match wins)')
    p.add_argument('--multiplier', type=float, default=10.0,
                   help='sell payout multiplier (0.1 to 1000, default: 10)')
    a = p.parse_args()

    if not (0.1 <= a.multiplier <= 1000.0):
        p.error('--multiplier must be between 0.1 and 1000')

    mult_label = f'{a.multiplier:g}'
    slug = f'nook-{mult_label}x-sell'

    jobs = [
        # 1. Resident Services tent + Nook's Cranny Lv1 & Lv2 (2x ShopSellCalc + 4x ShopSellDone)
        ('EventFlow/SNPC_rcm_00_Common_Sell.bfevfl', 6),
        # 2. Nook's Cranny drop-off box (1x ShopSellCalc + 1x ShopSellDone; keeps 20% fee -> 8x at 10x)
        ('EventFlow/Obj_PurchaseBox.bfevfl', 2),
    ]

    files: dict[str, bytes] = {}
    for rel_path, expected in jobs:
        src = resolve_input(a.romfs, a.mods, rel_path)
        files[rel_path] = patch_bfevfl_float_rate(src, rel_path, expected, a.multiplier)

    for rel_path, data in files.items():
        dst = os.path.join(a.out, 'romfs', *rel_path.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as f:
            f.write(data)

    atmo_zip = os.path.join(a.out, f'{slug}.zip')
    emu_zip = os.path.join(a.out, f'{slug}-emulators.zip')
    write_zip(atmo_zip, files, f'atmosphere/contents/{TITLE}/romfs/')
    write_zip(emu_zip, files, f'{slug}/romfs/')
    print(f'\nwrote {os.path.join(a.out, "romfs")}, {atmo_zip}, {emu_zip}')


if __name__ == '__main__':
    main()
