# Rare spawns

A data-only mod for **ACNH 3.0.3** that gives rare fish, bugs, and sea creatures (including pearls) a balanced
**~4×–5×** spawn rate boost while keeping a natural mix of common spawns, eliminates fishing trash, and removes
the 20–100 catch-count unlock gates on rare bugs and sea creatures.

- **Rare fish, bugs & sea creatures appear ~4×–5× more often.** Ultra-rare species (Golden Trout, Stringfish,
  Barreleye, Coelacanth, Sharks, Oarfish, Horned Hercules, Golden Stag, Giraffe Stag, Scorpion, Tarantula,
  Cicada Shell, Gigas Giant Clam, Giant Isopod, Pearls, and more) get tiered weight boosts across both Northern
  and Southern hemispheres while keeping commons in the pool.
- **No fishing trash.** Old Boots, Empty Cans, Old Tires, and Stones have their river and sea spawn weights set
  to `0` (all 80 real Critterpedia fish stay intact).
- **Catch-count gates removed for bugs and sea creatures.** Rare bugs and diving creatures no longer require
  catching 20–100 critters first before they can spawn.
- **Seasons and hours untouched.** Every `0` weight stays `0`, so creatures never spawn out of season or outside
  their normal time windows. Fleas, trigger bugs (ants/flies/wasps), and seasonal petals/leaves/snowflakes are
  left untouched.
- **Data-only, no code patches.** Needs no Peanuts code rebuild and works alongside any code mod.

> [!NOTE]
> **How this was made:** Built with AI assistance (Antigravity) from the local ACNH 3.0.3 RomFS dump and
> `bcsv.json` schema definitions. Assume any part of the script and docs may be AI-written.

## Install

Build the mod from your own ACNH 3.0.3 RomFS dump (below). The build produces two zips with the same files:
`rare-spawns.zip` (Atmosphere layout) and `rare-spawns-emulators.zip` (one mod folder).

- **Peanuts Native (Android):** add `rare-spawns.zip` as a mod for ACNH (long-press ACNH, Mods & Cheats > Add >
  A file). It changes no code, so Peanuts needs no rebuild.
- **Switch (Atmosphere):** unzip `rare-spawns.zip` to the root of your SD card.
- **Eden, Citron and other yuzu-family emulators:** right-click ACNH in the game list > Open Mod Data Location,
  and unzip `rare-spawns-emulators.zip` there so you get a `rare-spawns` folder holding `romfs`. Check it is
  ticked under Properties > Add-Ons.
- **Ryujinx:** right-click ACNH > Open Mods Directory, and unzip `rare-spawns-emulators.zip` there.

**Size table (RSTB):** all 6 edited `.bcsv` files keep their exact vanilla byte size, so the vanilla size table
fits them and you do not need to rebuild yours.

**ACNH 3.0.3 only.** Leave the mod off on other game versions.

## Other mods

The mod ships 6 BCSV files under `Bcsv/`:

- `FishAppearRiverParam.bcsv`
- `FishAppearSeaParam.bcsv`
- `InsectAppearParam.bcsv`
- `SeafoodAppearParam.bcsv`
- `InsectStatusParam.bcsv`
- `SeafoodStatusParam.bcsv`

`FishStatusParam.bcsv` is intentionally **not** edited, so this mod has zero file overlap with **fish-sight** (as
well as **fast-pickup**, **island-hop**, **outfit-swap**, **movable-rocks**, **memory-fix**, **tom-nook-99.9-off**,
and QoL Enhancements). It only conflicts with another mod that edits those same spawn/status BCSVs.

## Build it yourself

You need Python 3 (standard library only, no third-party packages) and your own ACNH 3.0.3 `romfs` dump:

```sh
py rare-spawns/tools/build.py --romfs <your romfs folder> --out out
```

`out/` then holds `out/romfs/`, `out/rare-spawns.zip`, and `out/rare-spawns-emulators.zip`.

Options:
- `--preset balanced` (default, ~4×–5× effective rare boost), `--preset heavy` (~12×–15×), or `--preset dominant`
  (~35×–50×)
- `--keep-trash` — leave fishing trash (boots, tires, cans, stones) at vanilla weights
- `--keep-gates` — leave `InsectStatusParam.bcsv` and `SeafoodStatusParam.bcsv` untouched (keeps 20–100 catch
  unlock gates)

The repo holds no game files: the build reads yours.

## How it works

ACNH picks spawns dynamically from all species eligible for the current month, time window, weather, hemisphere,
and water/terrain type, weighted by each species' `u16` `Prob*` value:

- **Fish (`FishAppearRiverParam.bcsv`, `FishAppearSeaParam.bcsv`):** 39 `Prob*` columns per row (12 months +
  Turkey Day × 3 time slots). Species are classified by their peak vanilla weight (`maxW`) alongside their sell
  price (`ItemParam.bcsv`) and unlock gate so common fish in an off-peak slot are never misclassified as rare.
  With `--preset balanced`:
  - Trash (`Boot`, `Tire`, `Can`, `Stone`, ItemIDs `2502`, `3466`, `3469`, `3470`): `→ 0`
  - Ultra-rare (`maxW ≤ 2`): weight `1 → 6`, weight `2 → 9` (or `6` for lower-sell rare Critterpedia fish)
  - Rare/uncommon (`maxW ≤ 5` and sell `≥ 2,000` or catch gate `≥ 20`): weights `1..5 → 5, 6, 7, 8, 8`
- **Bugs (`InsectAppearParam.bcsv`):** 72 `Prob*` columns per row (12 months × 6 time slots). Flea (ItemID `633`)
  is excluded, and `0`-weight trigger bugs (ant, fly, wasp) remain `0`. With `--preset balanced`:
  - Ultra-rare (`maxW ≤ 3`): weights `1..3 → 8, 12, 15`
  - Rare (`maxW ≤ 7`, including Cicada Shell): weights `1..7 → 6, 10, 14, 17, 20, 22, 25`
  - Uncommon (`maxW ≤ 15` and sell `≥ 1,500` or catch gate `≥ 20`): `2×`
- **Sea creatures (`SeafoodAppearParam.bcsv`):** 39 `Prob*` columns per row. With `--preset balanced`:
  - Ultra-rare (`maxW ≤ 2`): weights `1..2 → 6, 9`
  - Rare (`maxW ≤ 4` and sell `≥ 2,800` or catch gate `≥ 40`, including Pearls): weights `1..4 → 5, 8, 10, 10`
  - Mid-rare (`maxW ≤ 5` and sell `≥ 3,000` or catch gate `≥ 40`): weights `1..5 → 5, 7, 8, 9, 10`
- **Unlock gates (`InsectStatusParam.bcsv`, `SeafoodStatusParam.bcsv`):** `OpenAchievementCount` (CRC32
  `0x5D4EF312`, 30 non-zero rows) and `OpenRecordNum` (CRC32 `0xD42DF0B4`, 21 non-zero rows) are set to `0`.

The build asserts that every file keeps its vanilla byte length, zero bytes outside target `u16` fields change,
and no `0` weight becomes non-zero.
