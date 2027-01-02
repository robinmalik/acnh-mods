# Timmy & Tommy 10× sell

A data-only mod for **ACNH 3.0.3** that multiplies the Bells Timmy & Tommy pay when buying items from you by
**10×** (configurable via `--multiplier`) at the Resident Services tent, Nook's Cranny counter, and the Nook's
Cranny drop-off box.

> [!NOTE]
> **How this was made:** Built with AI assistance (Antigravity) from the local ACNH 3.0.3 RomFS dump. Assume
> any part of the script and docs may be AI-written.

## What is modified (at `--multiplier 10`)

| Selling location | File | Vanilla | 10× sell |
| --- | --- | --- | --- |
| **Resident Services tent & Nook's Cranny counter** | `EventFlow/SNPC_rcm_00_Common_Sell.bfevfl` | `Rate = 1.0` (1×) | **`Rate = 10.0` (10×)** |
| **Nook's Cranny drop-off box** | `EventFlow/Obj_PurchaseBox.bfevfl` | `Rate = 1.0` (0.8× after 20% fee) | **`Rate = 10.0` (8× after 20% fee)** |

- **Spoken offers and payouts match automatically:** both `EventFlowActionShopSellCalc` (quoted offer +
  wallet/pocket capacity check) and `EventFlowActionShopSellDone` (actual payout across wallet, Bell bags, and
  ABD overflow) are patched together.
- **Hot Items of the Day** keep their 2× bonus on top of the multiplier (20× normal sell price at 10×).
- **Other buyers (C.J., Flick, Leif)** are untouched.

## Install

Build the mod from your own ACNH 3.0.3 RomFS dump (below). The build produces two zips with the same files:
`nook-10x-sell.zip` (Atmosphere layout) and `nook-10x-sell-emulators.zip` (one mod folder).

- **Peanuts Native (Android):** add `nook-10x-sell.zip` as a mod for ACNH (long-press ACNH, Mods & Cheats
  > Add > A file). It changes no code, so Peanuts needs no rebuild.
- **Switch (Atmosphere):** unzip `nook-10x-sell.zip` to the root of your SD card.
- **Eden, Citron and other yuzu-family emulators:** right-click ACNH in the game list > Open Mod Data Location,
  and unzip `nook-10x-sell-emulators.zip` there so you get a `nook-10x-sell` folder holding `romfs`. Check it
  is ticked under Properties > Add-Ons.
- **Ryujinx:** right-click ACNH > Open Mods Directory, and unzip `nook-10x-sell-emulators.zip` there.

**Size table (RSTB):** every `.bfevfl` edit is strictly in place and keeps its exact vanilla byte size, so the
vanilla size table fits and you do not need to rebuild yours.

**ACNH 3.0.3 only.** Leave the mod off on other game versions.

## Other mods

- **No overlap** with **tom-nook-99.9-off**, **rare-spawns**, **fish-sight**, **fast-pickup**, **island-hop**,
  **memory-fix**, or QoL Enhancements — they can all be enabled or disabled independently.
- **Combined with `tom-nook-99.9-off`:** normal items you find, catch, harvest, or craft pay 10× their full
  vanilla value, while reselling heavily discounted Nook's Cranny items still pays based on their discounted
  `ItemParam.bcsv` price.
- **Shared files with other shop EventFlow mods:** if another mod also edits `SNPC_rcm_00_Common_Sell.bfevfl`
  or `Obj_PurchaseBox.bfevfl`, pass `--mods <other mod romfs> ...` when building so this script patches on top
  of their copies instead of replacing them.

## Build it yourself

You need Python 3 (standard library only, zero external packages) and your own ACNH 3.0.3 `romfs` dump:

```sh
py nook-10x-sell/tools/build.py --romfs <your romfs folder> --out out
```

`out/` then holds `out/romfs/`, `out/nook-10x-sell.zip`, and `out/nook-10x-sell-emulators.zip`.

Options:
- `--multiplier 10` — any multiplier from `0.1` to `1000` (e.g. `--multiplier 5`, `--multiplier 2.5`)
- `--mods <mod romfs> ...` — patch on top of other mods' romfs folders (first match wins)

The repo holds no game files: the build reads yours.

## How it works

Both `EventFlow/SNPC_rcm_00_Common_Sell.bfevfl` (6 occurrences: 2× `EventFlowActionShopSellCalc` + 4×
`EventFlowActionShopSellDone`) and `EventFlow/Obj_PurchaseBox.bfevfl` (2 occurrences: 1×
`EventFlowActionShopSellCalc` + 1× `EventFlowActionShopSellDone`) pass a 32-bit IEEE-754 float `Rate`
parameter (vanilla `1.0f`, BFEVFL container tag `4`). The builder parses the BFEVFL actor and event tables,
verifies every matched `Rate` equals `1.0f`, overwrites the 4-byte float in place, and verifies no other byte
in either file changed.
