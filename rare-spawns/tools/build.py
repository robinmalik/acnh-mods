"""Rare spawns for ACNH 3.0.3: boosts rare fish, bugs, and sea creatures (including pearls),
removes fishing trash, and clears catch-count unlock gates on rare bugs and sea creatures.

    py rare-spawns/tools/build.py --romfs <romfs folder> [--out out]
                                  [--preset balanced|heavy|dominant]
                                  [--keep-trash] [--keep-gates]

Inputs are your own ACNH 3.0.3 romfs dump; nothing of the game ships with this script.
Every edit is in place on 16-bit unsigned integers, so all 6 patched BCSV files keep their
exact vanilla byte size (no RSTB patch needed) and preserve all seasonal/time-of-day zero
weights across both Northern and Southern hemispheres:

- Bcsv/FishAppearRiverParam.bcsv  boosts rare river/pond/clifftop/mouth fish; zeroes trash
- Bcsv/FishAppearSeaParam.bcsv    boosts rare ocean & pier fish; zeroes trash
- Bcsv/InsectAppearParam.bcsv     boosts rare bugs (leaves fleas, trigger bugs & commons alone)
- Bcsv/SeafoodAppearParam.bcsv    boosts rare diving creatures & pearls
- Bcsv/InsectStatusParam.bcsv     sets OpenAchievementCount -> 0 (30 catch-count gates)
- Bcsv/SeafoodStatusParam.bcsv    sets OpenRecordNum -> 0 (21 catch-count gates)

FishStatusParam.bcsv is intentionally left untouched so this mod has zero file overlap with
fish-sight (or any other mod in this repo).

Writes <out>/romfs/, <out>/rare-spawns.zip (Atmosphere/Peanuts layout), and
<out>/rare-spawns-emulators.zip (one mod folder for Eden, Citron, Ryujinx, yuzu).
"""
import argparse
import os
import struct
import sys
import zipfile

TITLE = '01006F8002326000'
ZIP_DATE = (2026, 1, 1, 0, 0, 0)

PRESET_FACTORS = {
    'balanced': 1.0,
    'heavy': 3.0,
    'dominant': 8.0,
}

# Column CRC32 hashes (ACNH 3.0.3)
H_ITEM_ID = 0x20CB67BC
H_UNIQUE_ID = 0x54706054
H_PRICE = 0x718B024D
H_FISH_OPEN = 0xEAC6A012      # OpenDonatedNum u16 (read-only metadata)
H_INSECT_OPEN = 0x5D4EF312    # OpenAchievementCount u16
H_SEAFOOD_OPEN = 0xD42DF0B4   # OpenRecordNum u16

# 39 Prob* u16 columns shared by FishAppearRiverParam, FishAppearSeaParam, SeafoodAppearParam
FISH_SEA_PROB_HASHES = (
    0x9C4A43C0, 0x0DBBEBB5, 0x1D790DF7, 0x15DE6A3F, 0x74EA1D73, 0xADA9EB19,
    0x267C99F7, 0xC11AF347, 0x9217F8B8, 0x5CB71135, 0x0F095B88, 0x91EE0D19,
    0x6A1EBB49, 0xEC475A23, 0x7B28F877, 0xB3F1A70F, 0x51BCEDFA, 0x3E01D394,
    0x2B74F5DC, 0x7EC203A5, 0x24DBB4E0, 0xC74F6B43, 0x5092CA25, 0x202E64DD,
    0xDF2EADB2, 0x2CB125CC, 0x770B5B7D, 0xAEBC09BC, 0xAC8AAE8C, 0x8FEBA08A,
    0x5AAFBFA6, 0xC57D2EB8, 0x5B0802F1, 0xB12179B4, 0x6AED60AA, 0xCE420C64,
    0x5E853057, 0x1FE65C0C, 0x260EC620,
)

# 72 Prob* u16 columns in InsectAppearParam
INSECT_PROB_HASHES = (
    0x655E327E, 0x57D5055C, 0x10757F8C, 0x77C808AE, 0x93A0AEB8, 0xD420D79D,
    0xF588704D, 0xE895B208, 0xAF35C8D8, 0xC888BFFA, 0x0376EC8B, 0x8D40260E,
    0x995763A6, 0xDF2156EB, 0x98812C3B, 0xFF3C5B19, 0x6FA9FF60, 0xDD1CAEE7,
    0x4026FBE1, 0x3740F340, 0x70E08990, 0x175DFEB2, 0xB6D86727, 0x78A12603,
    0x65270095, 0x600D479E, 0x27AD3D4E, 0x40104A6C, 0x93D99C53, 0x3A737394,
    0x813DBBDC, 0x6FE9A411, 0x2849DEC1, 0x4FF4A9E3, 0x77C3271A, 0x4F6DB088,
    0xE873AEEA, 0xA03A7F9D, 0xE79A054D, 0x8027726F, 0x1E8D322C, 0x2A93682F,
    0x06BCF848, 0x980C720F, 0xDFAC08DF, 0xB8117FFD, 0xF042648E, 0x7C00C111,
    0xAEBC09BC, 0x227444FB, 0x65D43E2B, 0x02694909, 0x5842957A, 0x8FEBA08A,
    0x1538C8AC, 0x3F78D05E, 0x78D8AA8E, 0x1F65DDAC, 0xE3C6546A, 0x6C66EA56,
    0xA09FB609, 0x99712047, 0xDED15A97, 0xB96C2DB5, 0x56612ACF, 0xDAC2C157,
    0x9EBF2C04, 0xE7FE7C60, 0xA05E06B0, 0xC7E37192, 0x6841B0C2, 0x339772B5,
)

# Fishing trash ItemIDs (Stone, Empty Can, Old Boot, Old Tire)
TRASH_ITEM_IDS = {2502, 3466, 3469, 3470}
# Nuisance bugs to leave unboosted (Flea)
EXCLUDE_BUG_IDS = {633}


def round_half_away(value: float) -> int:
    return int(value + 0.5) if value >= 0 else -int(-value + 0.5)


def load_bcsv(romfs: str, rel_path: str):
    src = os.path.join(romfs, *rel_path.split('/'))
    if not os.path.isfile(src):
        sys.exit(f'missing RomFS file: {src}')
    with open(src, 'rb') as f:
        data = f.read()
    rows, row_size, field_count = struct.unpack_from('<IIH', data, 0)
    hdr = 0x1C if data[0x0C:0x10] == b'VSCB' else 0x0C
    cols = {
        struct.unpack_from('<I', data, hdr + i * 8)[0]: struct.unpack_from('<I', data, hdr + i * 8 + 4)[0]
        for i in range(field_count)
    }
    return data, rows, row_size, hdr + field_count * 8, cols


def load_reference_metadata(romfs: str):
    sell_map = {}
    data, rows, row_size, base, cols = load_bcsv(romfs, 'Bcsv/ItemParam.bcsv')
    if H_UNIQUE_ID not in cols or H_PRICE not in cols:
        sys.exit('ItemParam.bcsv: missing UniqueID or Price column')
    id_off, price_off = cols[H_UNIQUE_ID], cols[H_PRICE]
    for r in range(rows):
        ro = base + r * row_size
        item_id = struct.unpack_from('<H', data, ro + id_off)[0]
        price = struct.unpack_from('<i', data, ro + price_off)[0]
        sell_map[item_id] = int(price / 4)

    open_map = {}
    for rel_path, open_hash in (
        ('Bcsv/FishStatusParam.bcsv', H_FISH_OPEN),
        ('Bcsv/InsectStatusParam.bcsv', H_INSECT_OPEN),
        ('Bcsv/SeafoodStatusParam.bcsv', H_SEAFOOD_OPEN),
    ):
        st_data, st_rows, st_el, st_base, st_cols = load_bcsv(romfs, rel_path)
        if H_ITEM_ID not in st_cols or open_hash not in st_cols:
            sys.exit(f'{rel_path}: missing ItemID or OpenCount column')
        s_id_off, s_op_off = st_cols[H_ITEM_ID], st_cols[open_hash]
        for r in range(st_rows):
            ro = st_base + r * st_el
            item_id = struct.unpack_from('<H', st_data, ro + s_id_off)[0]
            open_map[item_id] = struct.unpack_from('<H', st_data, ro + s_op_off)[0]

    return sell_map, open_map


def scale_with_preset(balanced_target: int, orig_val: int, factor: float) -> int:
    if balanced_target <= orig_val:
        return orig_val
    scaled = round_half_away(balanced_target * factor)
    return max(orig_val, min(65535, scaled))


def fish_weight(item_id: int, v: int, max_w: int, sell: int, open_cnt: int, factor: float, keep_trash: bool) -> int:
    if not keep_trash and item_id in TRASH_ITEM_IDS:
        return 0
    if max_w <= 2:
        base = 6 if v == 1 else (9 if (sell >= 3000 or open_cnt >= 20) else 6)
        return scale_with_preset(base, v, factor)
    if max_w <= 5 and (sell >= 2000 or open_cnt >= 20):
        lut = (0, 5, 6, 7, 8, 8)
        return scale_with_preset(lut[v], v, factor)
    return v


def insect_weight(item_id: int, v: int, max_w: int, sell: int, open_cnt: int, factor: float) -> int:
    if item_id in EXCLUDE_BUG_IDS:
        return v
    if max_w <= 3:
        lut = (0, 8, 12, 15)
        return scale_with_preset(lut[v], v, factor)
    if max_w <= 7:
        lut = (0, 6, 10, 14, 17, 20, 22, 25)
        return scale_with_preset(lut[v], v, factor)
    if max_w <= 15 and (sell >= 1500 or open_cnt >= 20):
        return scale_with_preset(v * 2, v, factor)
    return v


def seafood_weight(v: int, max_w: int, sell: int, open_cnt: int, factor: float) -> int:
    if max_w <= 2:
        base = 6 if v == 1 else 9
        return scale_with_preset(base, v, factor)
    if max_w <= 4 and (sell >= 2800 or open_cnt >= 40):
        lut = (0, 5, 8, 10, 10)
        return scale_with_preset(lut[v], v, factor)
    if max_w <= 5 and (sell >= 3000 or open_cnt >= 40):
        lut = (0, 5, 7, 8, 9, 10)
        return scale_with_preset(lut[v], v, factor)
    return v


def verify_in_place(rel_path: str, orig: bytes, buf: bytearray, allowed: set[int]) -> bytes:
    if len(buf) != len(orig):
        sys.exit(f'{rel_path}: file size changed unexpectedly ({len(buf)} != {len(orig)})')
    for idx, (a, b) in enumerate(zip(orig, buf)):
        if a != b and idx not in allowed:
            sys.exit(f'{rel_path}: unexpected byte modification at offset {idx:#x}')
    return bytes(buf)


def patch_appear_table(romfs: str, rel_path: str, prob_hashes, rule, sell_map: dict, open_map: dict) -> bytes:
    orig, rows, row_size, base, cols = load_bcsv(romfs, rel_path)
    buf = bytearray(orig)
    if H_ITEM_ID not in cols:
        sys.exit(f'{rel_path}: ItemID column not found')
    id_off = cols[H_ITEM_ID]

    prob_offs = []
    for h in prob_hashes:
        if h not in cols:
            sys.exit(f'{rel_path}: expected Prob column hash {h:#010x} not found')
        prob_offs.append(cols[h])

    allowed = set()
    boosted_rows = 0
    zeroed_rows = 0
    cells_changed = 0

    for r in range(rows):
        ro = base + r * row_size
        item_id = struct.unpack_from('<H', orig, ro + id_off)[0]
        max_w = max(struct.unpack_from('<H', orig, ro + po)[0] for po in prob_offs)
        if max_w == 0:
            continue
        if item_id not in sell_map:
            sys.exit(f'{rel_path} row {r}: ItemID {item_id} not found in ItemParam.bcsv')
        sell = sell_map[item_id]
        open_cnt = open_map.get(item_id, 0)

        row_boosted = False
        row_zeroed = False
        for po in prob_offs:
            val_off = ro + po
            cur_val = struct.unpack_from('<H', orig, val_off)[0]
            if cur_val == 0:
                continue  # Always preserve seasonal/time-of-day 0 weights
            new_val = rule(item_id, cur_val, max_w, sell, open_cnt)
            if not (0 <= new_val <= 65535):
                sys.exit(f'{rel_path} row {r} (ItemID {item_id}): weight {new_val} out of u16 range')
            if new_val != cur_val:
                struct.pack_into('<H', buf, val_off, new_val)
                allowed.add(val_off)
                allowed.add(val_off + 1)
                cells_changed += 1
                if new_val == 0:
                    row_zeroed = True
                else:
                    row_boosted = True
        if row_boosted:
            boosted_rows += 1
        if row_zeroed:
            zeroed_rows += 1

    out = verify_in_place(rel_path, orig, buf, allowed)
    print(f'OK  {rel_path}: {boosted_rows} rows boosted, {zeroed_rows} trash rows zeroed, '
          f'{cells_changed} cells patched, size {len(out)} bytes (unchanged)')
    return out


def patch_status_gate(romfs: str, rel_path: str, open_hash: int, expected_cleared: int) -> bytes:
    orig, rows, row_size, base, cols = load_bcsv(romfs, rel_path)
    buf = bytearray(orig)
    if open_hash not in cols:
        sys.exit(f'{rel_path}: OpenCount column {open_hash:#010x} not found')
    op_off = cols[open_hash]

    allowed = set()
    cleared = 0
    for r in range(rows):
        val_off = base + r * row_size + op_off
        if struct.unpack_from('<H', orig, val_off)[0] > 0:
            struct.pack_into('<H', buf, val_off, 0)
            allowed.add(val_off)
            allowed.add(val_off + 1)
            cleared += 1

    if cleared != expected_cleared:
        sys.exit(f'{rel_path}: expected {expected_cleared} unlock gates, cleared {cleared} (wrong ACNH version?)')

    out = verify_in_place(rel_path, orig, buf, allowed)
    print(f'OK  {rel_path}: {cleared} catch-count gates removed (set to 0), size {len(out)} bytes (unchanged)')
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
    p.add_argument('--preset', choices=tuple(PRESET_FACTORS), default='balanced',
                   help='rare boost strength: balanced (~4x-5x), heavy (~12x-15x), dominant (~35x-50x)')
    p.add_argument('--keep-trash', action='store_true', help='keep fishing trash (boots, tires, cans, stones)')
    p.add_argument('--keep-gates', action='store_true', help='keep 20-100 catch unlock gates on bugs & sea creatures')
    a = p.parse_args()

    factor = PRESET_FACTORS[a.preset]
    sell_map, open_map = load_reference_metadata(a.romfs)

    files = {
        'Bcsv/FishAppearRiverParam.bcsv': patch_appear_table(
            a.romfs, 'Bcsv/FishAppearRiverParam.bcsv', FISH_SEA_PROB_HASHES,
            lambda i, v, mw, s, o: fish_weight(i, v, mw, s, o, factor, a.keep_trash),
            sell_map, open_map,
        ),
        'Bcsv/FishAppearSeaParam.bcsv': patch_appear_table(
            a.romfs, 'Bcsv/FishAppearSeaParam.bcsv', FISH_SEA_PROB_HASHES,
            lambda i, v, mw, s, o: fish_weight(i, v, mw, s, o, factor, a.keep_trash),
            sell_map, open_map,
        ),
        'Bcsv/InsectAppearParam.bcsv': patch_appear_table(
            a.romfs, 'Bcsv/InsectAppearParam.bcsv', INSECT_PROB_HASHES,
            lambda i, v, mw, s, o: insect_weight(i, v, mw, s, o, factor),
            sell_map, open_map,
        ),
        'Bcsv/SeafoodAppearParam.bcsv': patch_appear_table(
            a.romfs, 'Bcsv/SeafoodAppearParam.bcsv', FISH_SEA_PROB_HASHES,
            lambda i, v, mw, s, o: seafood_weight(v, mw, s, o, factor),
            sell_map, open_map,
        ),
    }

    if not a.keep_gates:
        files['Bcsv/InsectStatusParam.bcsv'] = patch_status_gate(
            a.romfs, 'Bcsv/InsectStatusParam.bcsv', H_INSECT_OPEN, expected_cleared=30
        )
        files['Bcsv/SeafoodStatusParam.bcsv'] = patch_status_gate(
            a.romfs, 'Bcsv/SeafoodStatusParam.bcsv', H_SEAFOOD_OPEN, expected_cleared=21
        )

    for rel_path, data in files.items():
        dst = os.path.join(a.out, 'romfs', *rel_path.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as f:
            f.write(data)

    atmo_zip = os.path.join(a.out, 'rare-spawns.zip')
    emu_zip = os.path.join(a.out, 'rare-spawns-emulators.zip')
    write_zip(atmo_zip, files, f'atmosphere/contents/{TITLE}/romfs/')
    write_zip(emu_zip, files, 'rare-spawns/romfs/')
    print(f'\nwrote {os.path.join(a.out, "romfs")}, {atmo_zip}, {emu_zip}')


if __name__ == '__main__':
    main()
