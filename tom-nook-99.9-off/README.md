# Tom Nook 99.9% off

A data-only mod for **ACNH 3.0.3** that discounts all of Tom Nook's house loans, getaway package, storage
expansions, bridges, inclines, Resident Services moving/remodel/redesign/demolition fees, and **everything
sold by Timmy & Tommy** (Resident Services tent and Nook's Cranny Lv1 & Lv2) by **99.9%** (configurable via
`--discount`), and updates Tom Nook's spoken English (`USen` + `EUen`) dialogue to match (Timmy & Tommy's
dialogue and price tags read live from `ItemParam.bcsv`).

Sell values for normal income items — fish, bugs, sea creatures, fossils, DIY materials (`ShopDIY`), turnips,
crafted non-shop DIYs, and island fruit — are left completely untouched.

> [!NOTE]
> **How this was made:** Built with AI assistance (Antigravity) from the local ACNH 3.0.3 RomFS dump. Assume
> any part of the script and docs may be AI-written.

## What is discounted (at `--discount 99.9`)

| Category | Files | Vanilla | 99.9% off |
| --- | --- | --- | --- |
| **All 7 house loans** | `EventFlow/SNPC_rco_03_ChkAfterRemodel.bfevfl` + `TalkSNpc_*` | 98k / 198k / 348k / 548k / 758k / 1,248k / 2,498k | **98 / 198 / 348 / 548 / 758 / 1,248 / 2,498** Bells |
| **Getaway package (tent)** | `EventFlow/SNPC_rco_01_Tent_1_Entries.bfevfl` + `StartMainGame` + `TalkSNpc_*` | 5,000 Nook Miles | **5** Nook Miles |
| **All 6 storage expansions** | `EventFlow/SNPC_rco_10_Common_ExpandHouseStorage.bfevfl` + `TalkSNpc_*` | 500k / 700k / 900k / 1.2M / 1.5M / 1.8M | **500 / 700 / 900 / 1,200 / 1,500 / 1,800** Bells |
| **All 8 bridges** | `Bcsv/ItemParam.bcsv` (`Bridge`) | 98,000 – 228,000 | **98 – 228** Bells |
| **All 8 inclines** | `Bcsv/ItemParam.bcsv` (`Slope`) | 98,000 – 228,000 | **98 – 228** Bells |
| **Timmy & Tommy floor & seasonal furniture** | `Bcsv/ItemParam.bcsv` (847 items: Tent, Nook's Cranny Lv1/Lv2, 2.0, Toy Day, Bunny Day, Festivale, Turkey Day, Spooky) | 120 – 800,000 | **1 – 800** Bells |
| **Timmy & Tommy cabinet goods** | `Bcsv/ItemParam.bcsv` (413 items: tools, DIY recipes/books, customization kits, medicine, saplings, flower seeds, wrapping paper, umbrellas, wetsuits, megaphone, candy, pumpkin starts, fireworks, wallpapers & flooring) | 100 – 19,800 | **1 – 20** Bells |
| **Demolish bridge / incline** | `EventFlow/SNPC_rco_10_Common_BuildBridgeSlope.bfevfl` | 10,000 | **10** Bells |
| **Exterior remodel** | `EventFlow/SNPC_rco_10_Common_ChangeHouseDesign.bfevfl` + `TalkSNpc_*` | 5,000 | **5** Bells |
| **Move your house** | `EventFlow/SNPC_rco_10_Common_MoveHouse.bfevfl` + `TalkSNpc_*` | 8,000 | **8** Bells |
| **Villager house redesign** | `EventFlow/SNPC_rco_11_CoordinateNpcHouse_Office.bfevfl` + `TalkSNpc_*` | 9,000 | **9** Bells |
| **Sell some land (villager plot)** | `EventFlow/SNPC_rco_01_Office_1_Entries.bfevfl` | 10,000 | **10** Bells |
| **Move villager / facility** | `EventFlow/SNPC_rco_10_Common_MoveNpcFacility.bfevfl` | 10,000 | **10** Bells |

## Install

Build the mod from your own ACNH 3.0.3 RomFS dump (below). The build produces two zips with the same files:
`tom-nook-99.9-off.zip` (Atmosphere layout) and `tom-nook-99.9-off-emulators.zip` (one mod folder).

- **Peanuts Native (Android):** add `tom-nook-99.9-off.zip` as a mod for ACNH (long-press ACNH, Mods & Cheats
  > Add > A file). It changes no code, so Peanuts needs no rebuild.
- **Switch (Atmosphere):** unzip `tom-nook-99.9-off.zip` to the root of your SD card.
- **Eden, Citron and other yuzu-family emulators:** right-click ACNH in the game list > Open Mod Data Location,
  and unzip `tom-nook-99.9-off-emulators.zip` there so you get a `tom-nook-99.9-off` folder holding `romfs`.
  Check it is ticked under Properties > Add-Ons.
- **Ryujinx:** right-click ACNH > Open Mods Directory, and unzip `tom-nook-99.9-off-emulators.zip` there.

**Size table (RSTB):** every `.bfevfl` and `.bcsv` edit is in place, and the patched `TalkSNpc_*.sarc.zs`
archives keep their exact vanilla decompressed SARC size (`5,280,016` bytes), so the vanilla size table fits
and you do not need to rebuild yours.

**ACNH 3.0.3 only.** Leave the mod off on other game versions.

## Other mods

- **No overlap** with **fish-sight**, **fast-pickup**, **rare-spawns**, **memory-fix**, or QoL Enhancements.
- **Shared files with some other mods:** `Bcsv/ItemParam.bcsv` (shared with item-adding/item-editing mods) and
  `Message/TalkSNpc_USen.sarc.zs` / `TalkSNpc_EUen.sarc.zs` (shared with **island-hop** and dialogue mods like
  Jubbsticks' Additions). Pass `--mods <other mod romfs> ...` when building so this script patches on top of
  their copies instead of replacing them, or pass `--no-dialogue` to skip the `TalkSNpc_*` archives altogether.

## Build it yourself

You need Python 3 and your own ACNH 3.0.3 `romfs` dump. For the English dialogue patch, install `zstandard`
(`pip install zstandard`) or have `zstd` / `7z` on `PATH` (or pass `--no-dialogue` for zero dependencies):

```sh
py tom-nook-99.9-off/tools/build.py --romfs <your romfs folder> --out out
```

`out/` then holds `out/romfs/`, `out/tom-nook-99.9-off.zip`, and `out/tom-nook-99.9-off-emulators.zip`.

Options:
- `--discount 99.9` — any discount from `0.1` to `99.99` (e.g. `--discount 99`, `--discount 50`); minimum 1 Bell
  or 1 Nook Mile
- `--include-fruit` — also discount the 5 island fruits in Nook's Cranny cabinet (off by default because
  `ItemParam.bcsv` uses one `Price` column for buying and selling fruit, so discounting it also drops selling
  native/non-native fruit from 100 / 500 Bells to 0 Bells)
- `--mods <mod romfs> ...` — patch on top of other mods' romfs folders (first match wins)
- `--no-dialogue` — skip patching `Message/TalkSNpc_USen.sarc.zs` and `TalkSNpc_EUen.sarc.zs`

The repo holds no game files: the build reads yours.

## Notes on shop pricing

- **Reselling shop-bought items:** ACNH calculates resale value as 25% of an item's `ItemParam.bcsv` `Price`,
  so selling a discounted Timmy & Tommy item back pays 25% of the discounted price (items priced 1–3 Bells
  calculate to 0 Bells and offer free disposal).
- **Normal Bell-making items stay at full vanilla value:** fish, bugs, sea creatures, fossils, wood/stone/iron/gold
  (`ShopDIY`), turnips, crafted DIYs (except the 12 Spooky items sold in Nook's Cranny in October), Able Sisters
  clothing, Resort Hotel items (`ShopHotel*`), and fruit (unless `--include-fruit` is passed) are not touched.

## How it works

- **EventFlows (`EventFlow/SNPC_rco_*.bfevfl`, 10 files):** parses the BFEVFL actor/event tables and patches 51
  specific `s32` action/query parameter values in place (loans in `EventFlowActionPlayerSetLoan`, Bell/Miles
  checks and deductions in `EventFlowQueryHasBellCount` / `EventFlowActionBellCountDown` /
  `EventFlowActionLifeSupportPointCountDown`, and dynamic dialogue tags in `EventFlowActionSetTagFromSystem`),
  leaving legacy v1.x refund branches untouched.
- **Bridges, inclines & Timmy & Tommy's shop (`Bcsv/ItemParam.bcsv`):** locates `Price` (`0x718B024D`),
  `ItemFrom` (`0xDB1A2F07`), `ItemKind` (`0x5270EB75`), `UniqueID` (`0x54706054`), and `Label` (`0x3FEBC642`)
  columns by CRC32 hash and scales all 8 bridges, 8 inclines, and 1,260 Timmy & Tommy shop items (61 `ItemFrom`
  categories across Tent, Nook's Cranny Lv1/Lv2, seasonal slots, and cabinet, plus Candy and Pumpkin starts;
  excluding crafted-only Spooky Fence, `ShopDIY` materials, and `ShopHotel*`) in place. Timmy & Tommy's
  EventFlows (`SNPC_rcm_*.bfevfl`) and dialogue have no hardcoded buy prices and read live from `ItemParam.bcsv`.
- **Spoken English dialogue (`Message/TalkSNpc_USen.sarc.zs`, `TalkSNpc_EUen.sarc.zs`):** Tom Nook's expansion
  quotes (`"I want to expand"`), remodel fee quotes (`"I want to customize"`), move-house fee quotes, and
  villager-house redesign quotes are hardcoded in MSBT strings (`rco/SP_rco_00_Common.msbt`, `SP_rco_02_Loan.msbt`,
  `SP_rco_03_PcHouseTent.msbt`, `SP_rco_14_CoordinateNpcHouse.msbt`). The builder skips MSBT control tags
  (`0x000E`/`0x000F`), shortens the 26 matching UTF-16LE price strings, rebuilds `TXT2` with valid offsets and
  `0xAB` padding, updates the SFAT end offset inside the SARC while zero-filling slack so the decompressed SARC
  size stays identical, and re-wraps the archive in a Zstd frame.
