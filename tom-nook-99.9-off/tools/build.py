"""Tom Nook 99.9% off for ACNH 3.0.3: discounts house loans, getaway package, storage expansions,
bridges, inclines, Resident Services moving/remodel/redesign/demolition fees, and everything
sold by Timmy & Tommy (Resident Services tent and Nook's Cranny Lv1 & Lv2), and updates
Tom Nook's spoken English (US & UK) dialogue to match.

    py tom-nook-99.9-off/tools/build.py --romfs <romfs folder> [--out out]
                                        [--mods <mod romfs> ...]
                                        [--discount 99.9] [--include-fruit] [--no-dialogue]

Inputs are your own ACNH 3.0.3 romfs dump (plus optional --mods romfs folders in load order,
first one wins, if another mod already edits ItemParam.bcsv or TalkSNpc_*.sarc.zs). Nothing of
the game ships with this script.

Every EventFlow (.bfevfl) and BCSV (.bcsv) edit is strictly in place, and every patched MSBT
inside TalkSNpc_USen/EUen.sarc.zs shrinks or stays the same length within the SARC so the
decompressed SARC size never changes — no RSTB patch or code mod is needed.

Dialogue decompression uses Python 3.14+ compression.zstd, the zstandard package
(`pip install zstandard`), `zstd`, or `7z` on PATH; pass --no-dialogue to skip spoken text.

Writes <out>/romfs/, <out>/tom-nook-<D>-off.zip (Atmosphere/Peanuts layout), and
<out>/tom-nook-<D>-off-emulators.zip (one mod folder for Eden, Citron, Ryujinx, yuzu).
"""
import argparse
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

# ItemParam.bcsv column CRC32 hashes
H_PRICE = 0x718B024D
H_ITEM_FROM = 0xDB1A2F07
H_ITEM_KIND = 0x5270EB75
H_UNIQUE_ID = 0x54706054
H_LABEL = 0x3FEBC642

# Every ItemFrom category sold by Timmy & Tommy (Resident Services tent + Nook's Cranny Lv1 & Lv2).
# Intentionally excludes ShopDIY (wood/iron/gold/stone crafting materials, never sold in shop),
# ShopHotel* (3.0.0 Resort Hotel shop), and Fruit* (unless --include-fruit is set, to preserve
# fruit sell prices of 100 native / 500 non-native Bells).
TIMMY_GROUPS: dict[str, tuple[str, ...]] = {
    'Floor & display furniture': (
        'ShopDefault', 'ShopMiscGoods', 'ShopLargeGoods', 'ShopHighClass',
        'ShopLv1', 'ShopLv1_Dec', 'ShopLv2', 'ShopSeasonSale',
        'ShopOneRoom', 'ShopOneRoomDefault', 'ShopOneRoomMiscGoods',
        'ShopOneRoomMiscGoodsDefault', 'ShopOneRoomNonSouvenir',
    ),
    'Seasonal & event furniture': (
        'Christmas_ShopLv2', 'Easter_Shop', 'Carnival', 'Harvest', 'DIYPumpkin',
    ),
    'Tools, DIYs & cabinet goods': (
        'MarketAlways',
        'Shop_EnableAxe', 'Shop_EnableShovel',
        'Shop_EnableRecipeWatering', 'Shop_EnableRecipeScoop', 'Shop_EnableRecipeLadder',
        'Shop_EnableRecipeFIXLadder', 'Shop_EnableRecipePitfallSeed', 'Shop_EnableMegaphone',
        'ShopRecipeBook2', 'ShopRemakeKit', 'ShopCookingRecipeBook1',
        'Harvest_RecipeBook', 'Harvest_CookingRecipeBook', 'ShopReaction',
        'ShopCracker', 'ShopTimer', 'ShopSubTool', 'ShopSubTool2',
        'ShopVarietyFishingRod', 'ShopVarietyNet', 'ShopVarietyShovel',
        'ShopVarietyWatering', 'ShopVarietySlingShot', 'ShopVarietyManieSuit',
        'ShopUmbrellaLv1', 'ShopUmbrellaLv2', 'ShopWrappingPaper',
        'FoxStand', 'FoxStandNonExpendable', 'FoxStandBalloon',
    ),
    'Flower seeds': (
        'ShopSeed_Anemone', 'ShopSeed_Chrysanthemum', 'ShopSeed_Cosmos', 'ShopSeed_Hyacinth',
        'ShopSeed_Lily', 'ShopSeed_Pansy', 'ShopSeed_Rose', 'ShopSeed_Tulip',
    ),
    'Wallpapers & flooring': (
        'MarketingRouteA', 'MarketingRouteB', 'MarketingRouteC', 'MarketingRouteD',
    ),
}

FRUIT_FROMS: tuple[str, ...] = (
    'FruitApple', 'FruitOrange', 'FruitPear', 'FruitPeach', 'FruitCherry',
)

# Individual cabinet items whose ItemFrom is shared with non-shop items:
# 13197 = Candy (ItemFrom=None, sold in October), 13227 = SeedSquash / Pumpkin start (ItemFrom=Gardening, sold in October)
EXTRA_TIMMY_UIDS: dict[int, str] = {
    13197: 'Candy',
    13227: 'SeedSquash',
}


def crc32_utf8(text: str) -> int:
    return zlib.crc32(text.encode('utf-8')) & 0xFFFFFFFF


def read_cstr(buf: bytes, off: int, max_len: int) -> str:
    chunk = buf[off:off + max_len]
    nul = chunk.find(0)
    if nul >= 0:
        chunk = chunk[:nul]
    return chunk.decode('utf-8', errors='replace')


def scale_amount(value: int, factor: float) -> int:
    sign = -1 if value < 0 else 1
    scaled = int(abs(value) * factor + 0.5)
    if scaled < 1:
        scaled = 1
    return sign * scaled


def format_bells(value: int) -> str:
    return f'{value:,}'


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


def patch_bfevfl(src: str, rel_path: str, rules: list[tuple[str, str, set[int]]],
                 expected_patches: int, factor: float) -> bytes:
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

    allowed = set()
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
        p_count = struct.unpack_from('<H', orig, p_ptr + 2)[0]
        dic_ptr = struct.unpack_from('<q', orig, p_ptr + 8)[0]

        for k in range(p_count):
            k_str = read_bfevfl_string(orig, struct.unpack_from('<q', orig, dic_ptr + 8 + (k + 1) * 0x10 + 8)[0])
            v_ptr = struct.unpack_from('<q', orig, p_ptr + 0x10 + k * 8)[0]
            if orig[v_ptr] != 2:  # tag 2 = s32 Integer
                continue
            val_off = v_ptr + 0x10
            cur_val = struct.unpack_from('<i', orig, val_off)[0]

            for r_fn, r_param, r_vals in rules:
                if fn == r_fn and k_str == r_param and cur_val in r_vals:
                    new_val = scale_amount(cur_val, factor)
                    struct.pack_into('<i', buf, val_off, new_val)
                    allowed.update(range(val_off, val_off + 4))
                    patch_count += 1
                    print(f'  {leaf} [{i}] {fn}({k_str}: {cur_val} -> {new_val})')

    if patch_count != expected_patches:
        sys.exit(f'{rel_path}: expected {expected_patches} patches, applied {patch_count} (wrong ACNH version?)')

    out = verify_in_place(rel_path, orig, buf, allowed)
    print(f'OK  {rel_path}: {patch_count} values patched, size {len(out)} bytes (unchanged)')
    return out


def patch_item_param(src: str, factor: float, include_fruit: bool = False) -> bytes:
    rel_path = 'Bcsv/ItemParam.bcsv'
    with open(src, 'rb') as f:
        orig = f.read()
    buf = bytearray(orig)

    rows, row_size, col_count = struct.unpack_from('<IIH', orig, 0)
    hdr = 0x1C if orig[0x0C:0x10] == b'VSCB' else 0x0C
    base = hdr + col_count * 8

    col_off: dict[int, int] = {}
    for c in range(col_count):
        h, o = struct.unpack_from('<II', orig, hdr + c * 8)
        col_off[h] = o

    required = {
        H_PRICE: 'Price',
        H_ITEM_FROM: 'ItemFrom',
        H_ITEM_KIND: 'ItemKind',
        H_UNIQUE_ID: 'UniqueID',
        H_LABEL: 'Label',
    }
    for h, name in required.items():
        if h not in col_off:
            sys.exit(f'ItemParam.bcsv: required column {name} ({h:#010x}) not found')

    price_off = col_off[H_PRICE]
    from_off = col_off[H_ITEM_FROM]
    kind_off = col_off[H_ITEM_KIND]
    uid_off = col_off[H_UNIQUE_ID]
    label_off = col_off[H_LABEL]

    groups = dict(TIMMY_GROUPS)
    if include_fruit:
        groups['Native fruit'] = FRUIT_FROMS

    timmy_from_to_label: dict[int, str] = {}
    timmy_from_to_group: dict[int, str] = {}
    from_hits: dict[str, int] = {}
    group_hits: dict[str, int] = {}
    for grp, labels in groups.items():
        group_hits[grp] = 0
        for lbl in labels:
            h = crc32_utf8(lbl)
            timmy_from_to_label[h] = lbl
            timmy_from_to_group[h] = grp
            from_hits[lbl] = 0

    h_bridge = crc32_utf8('Bridge')
    h_slope = crc32_utf8('Slope')
    h_fence = crc32_utf8('Fence')

    allowed: set[int] = set()
    bridge_count = 0
    slope_count = 0
    timmy_count = 0
    extra_uid_hits: set[int] = set()

    for r in range(rows):
        ro = base + r * row_size
        from_hash = struct.unpack_from('<I', orig, ro + from_off)[0]
        kind_hash = struct.unpack_from('<I', orig, ro + kind_off)[0]
        uid = struct.unpack_from('<H', orig, ro + uid_off)[0]

        is_bridge = from_hash == h_bridge
        is_slope = from_hash == h_slope
        is_timmy_from = from_hash in timmy_from_to_label
        is_timmy_uid = uid in EXTRA_TIMMY_UIDS

        # Spooky Fence is in DIYPumpkin but fences are crafted-only, never sold on Nook's Cranny floor
        if is_timmy_from and timmy_from_to_label[from_hash] == 'DIYPumpkin' and kind_hash == h_fence:
            is_timmy_from = False

        if not (is_bridge or is_slope or is_timmy_from or is_timmy_uid):
            continue

        val_off = ro + price_off
        cur_val = struct.unpack_from('<i', orig, val_off)[0]
        if cur_val <= 0:
            continue

        new_val = scale_amount(cur_val, factor)
        struct.pack_into('<i', buf, val_off, new_val)
        allowed.update(range(val_off, val_off + 4))

        if is_bridge or is_slope:
            if is_bridge:
                bridge_count += 1
            else:
                slope_count += 1
            label = read_cstr(orig, ro + label_off, 50)
            print(f'  ItemParam.bcsv [{r}] {label}: {cur_val} -> {new_val}')
        else:
            timmy_count += 1
            if is_timmy_from:
                from_lbl = timmy_from_to_label[from_hash]
                grp_name = timmy_from_to_group[from_hash]
                from_hits[from_lbl] += 1
                group_hits[grp_name] += 1
            else:
                extra_uid_hits.add(uid)
                group_hits['Tools, DIYs & cabinet goods'] += 1

    if bridge_count != 8 or slope_count != 8:
        sys.exit(f'ItemParam.bcsv: expected 8 bridges and 8 inclines, patched {bridge_count} and {slope_count}')
    for lbl, cnt in from_hits.items():
        if cnt == 0:
            sys.exit(f'ItemParam.bcsv: expected at least 1 item for ItemFrom {lbl!r}, found 0 (wrong ACNH version?)')
    for u, name in EXTRA_TIMMY_UIDS.items():
        if u not in extra_uid_hits:
            sys.exit(f'ItemParam.bcsv: expected item UniqueID {u} ({name}) not found')

    expected_timmy = 1265 if include_fruit else 1260
    if timmy_count != expected_timmy:
        sys.exit(f'ItemParam.bcsv: expected {expected_timmy} Timmy & Tommy items, patched {timmy_count} '
                 '(wrong ACNH version?)')

    for grp, cnt in group_hits.items():
        print(f'  ItemParam.bcsv [Timmy & Tommy] {grp}: {cnt} items')

    out = verify_in_place(rel_path, orig, buf, allowed)
    print(f'OK  {rel_path}: {bridge_count} bridges + {slope_count} inclines + {timmy_count} '
          f'Timmy & Tommy items patched, size {len(out)} bytes (unchanged)')
    return out


def replace_utf16_bytes(chunk: bytes, old_str: str, new_str: str) -> tuple[bytes, int]:
    old_b = old_str.encode('utf-16-le')
    new_b = new_str.encode('utf-16-le')
    out = bytearray()
    hits = 0
    i = 0
    n = len(chunk)
    while i < n:
        # Skip MSBT control tags (0x000E + group(2) + type(2) + paramLen(2) + params; 0x000F + group(2) + type(2))
        if i + 2 <= n:
            ch = struct.unpack_from('<H', chunk, i)[0]
            if ch == 0x000E and i + 8 <= n:
                tag_len = 8 + struct.unpack_from('<H', chunk, i + 6)[0]
                out.extend(chunk[i:i + tag_len])
                i += tag_len
                continue
            if ch == 0x000F and i + 6 <= n:
                out.extend(chunk[i:i + 6])
                i += 6
                continue
        if chunk[i:i + len(old_b)] == old_b:
            out.extend(new_b)
            i += len(old_b)
            hits += 1
        else:
            step = 2 if i + 2 <= n else 1
            out.extend(chunk[i:i + step])
            i += step
    return bytes(out), hits


def patch_msbt_in_sarc(sarc: bytearray, member_name: str, label_rules: dict[str, tuple[int, int]],
                       factor: float) -> int:
    if sarc[:4] != b'SARC' or sarc[6:8] != b'\xff\xfe':
        sys.exit('not a little-endian SARC')
    n = struct.unpack_from('<H', sarc, 0x1A)[0]
    doff = struct.unpack_from('<I', sarc, 0x0C)[0]
    sfnt = 0x20 + n * 16 + 8

    entry_idx = -1
    f_start = f_end = 0
    for i in range(n):
        _, attr, s, e = struct.unpack_from('<IIII', sarc, 0x20 + i * 16)
        no = sfnt + (attr & 0xFFFFFF) * 4
        end = sarc.index(0, no)
        if sarc[no:end].decode('ascii') == member_name:
            entry_idx, f_start, f_end = i, s, e
            break
    if entry_idx < 0:
        sys.exit(f'SARC member not found: {member_name}')

    orig_len = f_end - f_start
    msbt = bytes(sarc[doff + f_start:doff + f_end])

    # Parse MSBT sections; assert TXT2 is the final section
    pos = 0x20
    labels = {}
    txt2_hdr = txt2_data = -1
    txt2_size = 0
    while pos < len(msbt):
        tag = msbt[pos:pos + 4].decode('ascii')
        sec_size = struct.unpack_from('<I', msbt, pos + 4)[0]
        sec_data = pos + 0x10
        if tag == 'LBL1':
            groups = struct.unpack_from('<I', msbt, sec_data)[0]
            p = sec_data + 4 + groups * 8
            sec_end = sec_data + sec_size
            while p < sec_end:
                llen = msbt[p]
                p += 1
                lbl = msbt[p:p + llen].decode('ascii')
                p += llen
                idx = struct.unpack_from('<I', msbt, p)[0]
                p += 4
                labels[idx] = lbl
        elif tag == 'TXT2':
            txt2_hdr, txt2_data, txt2_size = pos, sec_data, sec_size
        pos = sec_data + ((sec_size + 15) & ~15)

    if txt2_hdr < 0:
        sys.exit(f'{member_name}: TXT2 section not found')
    if txt2_data + ((txt2_size + 15) & ~15) != len(msbt):
        sys.exit(f'{member_name}: expected TXT2 to be the final MSBT section')

    msg_count = struct.unpack_from('<I', msbt, txt2_data)[0]
    offs = struct.unpack_from(f'<{msg_count}I', msbt, txt2_data + 4)

    entries = []
    total_hits = 0
    matched_labels = set()
    for m in range(msg_count):
        s_off = txt2_data + offs[m]
        e_off = txt2_data + offs[m + 1] if m + 1 < msg_count else txt2_data + txt2_size
        chunk = msbt[s_off:e_off]
        lbl = labels.get(m)
        if lbl in label_rules:
            orig_amt, expected_cnt = label_rules[lbl]
            old_str = format_bells(orig_amt)
            new_str = format_bells(scale_amount(orig_amt, factor))
            chunk, hits = replace_utf16_bytes(chunk, old_str, new_str)
            if hits != expected_cnt:
                sys.exit(f'{member_name} [{lbl}]: expected {expected_cnt}x {old_str!r}, found {hits}')
            total_hits += hits
            matched_labels.add(lbl)
        entries.append(chunk)

    if len(matched_labels) != len(label_rules):
        sys.exit(f'{member_name}: only matched {len(matched_labels)}/{len(label_rules)} labels')

    # Rebuild TXT2 section cleanly (valid MSBT offsets, 0xAB 16-byte tail padding)
    txt2_body = bytearray()
    txt2_body.extend(struct.pack('<I', msg_count))
    rel_off = 4 + msg_count * 4
    for entry in entries:
        txt2_body.extend(struct.pack('<I', rel_off))
        rel_off += len(entry)
    for entry in entries:
        txt2_body.extend(entry)
    padded_len = (len(txt2_body) + 15) & ~15

    new_msbt = bytearray(msbt[:txt2_hdr])
    new_msbt.extend(b'TXT2')
    new_msbt.extend(struct.pack('<I', len(txt2_body)))
    new_msbt.extend(b'\x00' * 8)
    new_msbt.extend(txt2_body)
    new_msbt.extend(b'\xAB' * (padded_len - len(txt2_body)))

    if len(new_msbt) > orig_len:
        sys.exit(f'{member_name}: patched MSBT grew ({len(new_msbt)} > {orig_len}); cannot patch without RSTB update')

    # Update MSBT header total file size at +0x12
    struct.pack_into('<I', new_msbt, 0x12, len(new_msbt))

    # Write back into SARC at same start offset and update SFAT end offset; zero-fill slack
    sarc[doff + f_start:doff + f_start + len(new_msbt)] = new_msbt
    if len(new_msbt) < orig_len:
        sarc[doff + f_start + len(new_msbt):doff + f_end] = b'\x00' * (orig_len - len(new_msbt))
    struct.pack_into('<I', sarc, 0x20 + entry_idx * 16 + 12, f_start + len(new_msbt))
    return total_hits


def _find_7z() -> str | None:
    exe = shutil.which('7z')
    if exe:
        return exe
    win_default = r'C:\Program Files\7-Zip\7z.exe'
    return win_default if os.path.isfile(win_default) else None


def decompress_zstd(src_path: str) -> bytes:
    with open(src_path, 'rb') as f:
        raw = f.read()
    try:
        from compression import zstd as std_zstd  # Python 3.14+
        return std_zstd.decompress(raw)
    except ImportError:
        pass
    try:
        import zstandard
        return zstandard.ZstdDecompressor().decompress(raw)
    except ImportError:
        pass
    zstd_cli = shutil.which('zstd')
    if zstd_cli:
        r = subprocess.run([zstd_cli, '-dc', src_path], check=True, capture_output=True)
        return r.stdout
    seven_zip = _find_7z()
    if seven_zip:
        with tempfile.TemporaryDirectory(prefix='acnh-msbt-') as td:
            subprocess.run([seven_zip, 'e', src_path, f'-o{td}', '-y'], check=True, capture_output=True)
            out_name = os.path.basename(src_path)
            if out_name.endswith('.zs'):
                out_name = out_name[:-3]
            with open(os.path.join(td, out_name), 'rb') as f:
                return f.read()
    sys.exit('cannot decompress .sarc.zs: install `pip install zstandard`, put `zstd` or `7z` on PATH, '
             'or pass --no-dialogue')


def compress_zstd(data: bytes) -> bytes:
    try:
        from compression import zstd as std_zstd  # Python 3.14+
        return std_zstd.compress(data)
    except ImportError:
        pass
    try:
        import zstandard
        return zstandard.ZstdCompressor(level=3).compress(data)
    except ImportError:
        pass
    zstd_cli = shutil.which('zstd')
    if zstd_cli:
        r = subprocess.run([zstd_cli, '-3', '-c'], input=data, check=True, capture_output=True)
        return r.stdout
    # Pure-Python RFC 8878 Zstd raw-block frame (no external dependency needed)
    out = bytearray(b'\x28\xB5\x2F\xFD\x80\x58')  # magic + FHD=0x80 (4-byte FCS, no checksum) + WD=0x58 (2 MiB)
    out.extend(struct.pack('<I', len(data)))
    off = 0
    max_block = 131072  # 128 KiB
    while off < len(data):
        chunk = data[off:off + max_block]
        is_last = 1 if off + len(chunk) >= len(data) else 0
        hdr = (len(chunk) << 3) | is_last  # Block_Type = 0 (Raw_Block)
        out.extend((hdr & 0xFF, (hdr >> 8) & 0xFF, (hdr >> 16) & 0xFF))
        out.extend(chunk)
        off += len(chunk)
    return bytes(out)


def patch_talk_snpc_english(romfs: str, mods: list[str], factor: float) -> dict[str, bytes]:
    common_rules = {
        '004_01': (5000, 1), '008_02': (5000, 1),
        '013': (8000, 1), '1005_01': (8000, 1),
        '201': (98000, 1), '211': (198000, 1), '212': (348000, 1),
        '213': (548000, 1), '214': (758000, 1), '215': (1248000, 1), '216': (2498000, 1),
        '1111': (500000, 2),
    }
    loan_rules = {
        '012_03': (98000, 1), '021_03': (198000, 1), '031_03': (348000, 1),
        '041_03': (548000, 1), '051_03': (758000, 1), '061_03': (1248000, 1), '071_03': (2498000, 1),
    }
    tent_rules = {'107_01': (5000, 1)}
    coord_rules = {
        '001': (9000, 1), '013_01': (9000, 1), '017': (9000, 1),
        '037_01_01': (9000, 1), '037_01_02': (9000, 1),
    }

    results = {}
    for lang in ('USen', 'EUen'):
        rel = f'Message/TalkSNpc_{lang}.sarc.zs'
        src = None
        for root in (*mods, romfs):
            cand = os.path.join(root, *rel.split('/'))
            if os.path.isfile(cand):
                src = cand
                break
        if src is None:
            continue

        sarc = bytearray(decompress_zstd(src))
        orig_len = len(sarc)

        h1 = patch_msbt_in_sarc(sarc, 'rco/SP_rco_00_Common.msbt', common_rules, factor)
        h2 = patch_msbt_in_sarc(sarc, 'rco/SP_rco_02_Loan.msbt', loan_rules, factor)
        h3 = patch_msbt_in_sarc(sarc, 'rco/SP_rco_03_PcHouseTent.msbt', tent_rules, factor)
        h4 = patch_msbt_in_sarc(sarc, 'rco/SP_rco_14_CoordinateNpcHouse.msbt', coord_rules, factor)

        if len(sarc) != orig_len:
            sys.exit(f'{rel}: SARC decompressed size changed')

        results[rel] = compress_zstd(bytes(sarc))
        print(f'OK  {rel}: {h1 + h2 + h3 + h4} spoken prices updated '
              f'(Common={h1}, Loan={h2}, Tent={h3}, VillagerDesign={h4}), '
              f'decompressed size {len(sarc)} bytes (unchanged)')

    if not results:
        sys.exit('no Message/TalkSNpc_USen.sarc.zs or TalkSNpc_EUen.sarc.zs found in romfs')
    return results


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
    p.add_argument('--discount', type=float, default=99.9,
                   help='percentage discount (0.1 to 99.99, default: 99.9)')
    p.add_argument('--include-fruit', action='store_true',
                   help="also discount the 5 island fruits in Nook's Cranny cabinet (lowers fruit sell prices too)")
    p.add_argument('--no-dialogue', action='store_true',
                   help='skip patching Message/TalkSNpc_USen/EUen.sarc.zs')
    a = p.parse_args()

    if not (0.1 <= a.discount <= 99.99):
        p.error('--discount must be between 0.1 and 99.99')

    factor = (100.0 - a.discount) / 100.0
    disc_label = f'{a.discount:g}'
    slug = f'tom-nook-{disc_label}-off'

    storage_prices = {500000, 700000, 900000, 1200000, 1500000, 1800000}
    bfevfl_jobs = [
        # 1. All 7 house loans (8 SetLoan calls: 98k x2 for 1P/2P, 198k..2,498k)
        ('EventFlow/SNPC_rco_03_ChkAfterRemodel.bfevfl', 8, [
            ('EventFlowActionPlayerSetLoan', 'Bells', {98000, 198000, 348000, 548000, 758000, 1248000, 2498000}),
        ]),
        # 2. Initial getaway package (5,000 Nook Miles)
        ('EventFlow/SNPC_rco_01_Tent_1_Entries.bfevfl', 3, [
            ('EventFlowQueryHasLifeSupportPoint', 'Point', {5000}),
            ('EventFlowActionLifeSupportPointCountDown', 'Point', {-5000}),
            ('EventFlowActionSetTagFromSystem', 'Value', {5000}),
        ]),
        ('EventFlow/SNPC_rco_00_StartMainGame.bfevfl', 1, [
            ('EventFlowActionSetTagFromSystem', 'Value', {5000}),
        ]),
        # 3. All 6 house storage expansions (500k..1.8M)
        ('EventFlow/SNPC_rco_10_Common_ExpandHouseStorage.bfevfl', 18, [
            ('EventFlowQueryHasBellCount', 'Money', storage_prices),
            ('EventFlowActionBellCountDown', 'Money', storage_prices),
            ('EventFlowActionSetTagFromSystem', 'Value', storage_prices),
        ]),
        # 4. Exterior remodel fee (5,000 Bells)
        ('EventFlow/SNPC_rco_10_Common_ChangeHouseDesign.bfevfl', 2, [
            ('EventFlowQueryHasBellCount', 'Money', {5000}),
            ('EventFlowActionBellCountDown', 'Money', {-5000}),
        ]),
        # 5. Move your house (8,000 Bells; leaves legacy v1.x 30,000 refund untouched)
        ('EventFlow/SNPC_rco_10_Common_MoveHouse.bfevfl', 3, [
            ('EventFlowQueryHasBellCount', 'Money', {8000}),
            ('EventFlowActionBellCountDown', 'Money', {-8000, 8000}),
        ]),
        # 6. Move villager house / shop / museum (10,000 Bells; leaves legacy v1.x 50,000 untouched)
        ('EventFlow/SNPC_rco_10_Common_MoveNpcFacility.bfevfl', 5, [
            ('EventFlowActionSetTagFromSystem', 'Value', {10000}),
            ('EventFlowQueryHasBellCount', 'Money', {10000}),
            ('EventFlowActionBellCountDown', 'Money', {10000}),
        ]),
        # 7. Demolish bridge / incline fee (10,000 Bells)
        ('EventFlow/SNPC_rco_10_Common_BuildBridgeSlope.bfevfl', 3, [
            ('EventFlowActionSetTagFromSystem', 'Value', {10000}),
            ('EventFlowQueryHasBellCount', 'Money', {10000}),
            ('EventFlowActionBellCountDown', 'Money', {10000}),
        ]),
        # 8. Redesign villager house fee (9,000 Bells)
        ('EventFlow/SNPC_rco_11_CoordinateNpcHouse_Office.bfevfl', 5, [
            ('EventFlowQueryHasBellCount', 'Money', {9000}),
            ('EventFlowActionBellCountDown', 'Money', {9000}),
            ('EventFlowQueryMoneyCapacity', 'AddMoney', {9000}),
        ]),
        # 9. Sell some land / new villager plot kit (10,000 Bells)
        ('EventFlow/SNPC_rco_01_Office_1_Entries.bfevfl', 3, [
            ('EventFlowQueryHasBellCount', 'Money', {10000}),
            ('EventFlowActionBellCountDown', 'Money', {-10000}),
            ('EventFlowActionSetTagFromSystem', 'Value', {10000}),
        ]),
    ]

    files: dict[str, bytes] = {}
    for rel_path, expected, rules in bfevfl_jobs:
        src = resolve_input(a.romfs, a.mods, rel_path)
        files[rel_path] = patch_bfevfl(src, rel_path, rules, expected, factor)

    item_src = resolve_input(a.romfs, a.mods, 'Bcsv/ItemParam.bcsv')
    files['Bcsv/ItemParam.bcsv'] = patch_item_param(item_src, factor, include_fruit=a.include_fruit)

    if not a.no_dialogue:
        files.update(patch_talk_snpc_english(a.romfs, a.mods, factor))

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
