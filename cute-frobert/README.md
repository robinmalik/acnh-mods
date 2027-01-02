# Cute Frobert

A data-only texture reskin mod for **ACNH 3.0.3** that gives Frobert (`NpcNmlFlg02`) a soft pastel matcha-mint
plushie makeover — replacing his dark dart-frog rings, buggy eyes, and buck teeth with cream/sage freckles, a
butter-cream belly, sakura-pink paws, rosy cheeks, glossy kawaii eyes across all 16 eye expressions, and cute
`:3` / `:D` mouths across all 9 mouth expressions.

All 77 modified textures (`*_Alb`, `*_Mix`, and `*_Nrm` across body, eyes, and mouths) are generated and repacked
in-place so there is zero ghosting from Frobert's original mouth, buck teeth, eyes, or dart-frog spots under
in-game lighting, and zero RSTB size drift.

### Before

<img src="../docs/img/cute-frobert-before.png" alt="Original vanilla Frobert from front, 3/4, and back" width="680">

### After

<img src="../docs/img/cute-frobert-after.png" alt="Cute Frobert reskin (neutral expression) from front, 3/4, and back" width="680">

<img src="../docs/img/cute-frobert-after-happy.png" alt="Cute Frobert reskin (happy expression) from front, 3/4, and back" width="680">

> [!NOTE]
> **How this was made:** Built with AI assistance (Antigravity) using pure-`numpy` procedural SDF texture
> generation and Switch Toolbox libraries against the local ACNH 3.0.3 RomFS dump. Assume any part of the
> scripts and docs may be AI-written.

## Install

Build the mod from your own ACNH 3.0.3 RomFS dump (below). The build produces two zips with the same file:
`cute-frobert.zip` (Atmosphere/Peanuts layout) and `cute-frobert-emulators.zip` (one mod folder).

- **Peanuts Native (Android):** add `cute-frobert.zip` as a mod for ACNH (long-press ACNH, Mods & Cheats >
  Add > A file). It changes no code, so Peanuts needs no rebuild.
- **Switch (Atmosphere):** unzip `cute-frobert.zip` to the root of your SD card. It puts the file in
  `atmosphere/contents/01006F8002326000/romfs/Model/NpcNmlFlg02.Nin_NX_NVN.zs`.
- **Eden, Citron and other yuzu-family emulators:** right-click ACNH in the game list > Open Mod Data Location,
  and unzip `cute-frobert-emulators.zip` there so you get a `cute-frobert` folder holding `romfs`. Check it is
  ticked under Properties > Add-Ons.
- **Ryujinx:** right-click ACNH > Open Mods Directory, and unzip `cute-frobert-emulators.zip` there.

**Size table (RSTB):** the edited BNTX is spliced in-place at the exact same byte length as vanilla
(`3,891,352` bytes inside a `4,035,264`-byte uncompressed SARC), so the vanilla `ResourceSizeTable.srsizetable`
fits it without any RSTB patch.

**ACNH 3.0.3 only.** Leave the mod off on other game versions (or rebuild from that version's `NpcNmlFlg02`
file).

## Other mods

- **No overlap** with **tom-nook-willy-head**, **tom-nook-99.9-off**, **nook-10x-sell**, **rare-spawns**,
  **fish-sight**, **fast-pickup**, **island-hop**, **memory-fix**, **outfit-swap**, **movable-rocks**, or QoL
  Enhancements.
- **Conflicts** only with other mods that replace Frobert's character model (`Model/NpcNmlFlg02.Nin_NX_NVN.zs`).

## Build it yourself

Requires **Windows**, **Python 3** with `numpy` (automatically falls back to Blender's bundled Python if
`numpy` is not installed in your system Python), and
[Switch Toolbox](https://github.com/KillzXGaming/Switch-Toolbox) (its `.NET Framework 4.x` DLLs are invoked
headlessly via Windows PowerShell 5.1):

```sh
py cute-frobert/tools/build.py --romfs <your romfs folder> --toolbox <Switch-Toolbox folder> --out out
```

You can also point directly at Frobert's vanilla model file instead of `--romfs`:

```sh
py cute-frobert/tools/build.py --model <path to NpcNmlFlg02.Nin_NX_NVN.zs> --toolbox <Switch-Toolbox folder> --out out
```

`out/` then holds `out/romfs/Model/NpcNmlFlg02.Nin_NX_NVN.zs`, `out/cute-frobert.zip`, and
`out/cute-frobert-emulators.zip`.

The repo holds no game files: the build reads yours.

## How it works

1. **Vanilla skin-grain extraction (`tools/pack_bntx.ps1 -Mode Extract`):** decompresses your vanilla
   `Model/NpcNmlFlg02.Nin_NX_NVN.zs` (Zstd → SARC → BFRES → BNTX) and exports `mMouth_Nrm.0.png` and
   `mEye_Nrm.0.png` so the reskinned face normal maps keep Nintendo's exact frog-skin micro-grain along UV seams.
2. **Procedural SDF texture generation (`tools/generate_textures.py`):** generates all 77 modified PNGs using
   anti-aliased signed distance fields so every albedo, mix, and normal map stays pixel-aligned:
   - **`*_Alb` (`BC7_SRGB`):** `mBody_Alb`, all 16 `mEye_Alb.0..15`, and all 9 `mMouth_Alb.0..8`, calibrated to
     ACNH villager alpha (`82–125`) with subtle tonal micro-grain so pastel colors stay soft and matte in-game.
   - **`*_Mix` (`BC1_UNORM`):** clears Frobert's vanilla dart-frog spot masks, dark eye-stalk masks, and
     glossy buck-tooth specular rectangles (`B=255` in `Park_UBER`'s `tev0` specular map), setting `R=255`
     (AO), `G=210` on pastel skin vs `G=154` on dark outlines/mouth/iris (edge-light coordinate), `B=0` on all
     mouths, and `B=255` strictly on the new warm-white sclera and kawaii eye sparkles.
   - **`*_Nrm` (`BC5_SNORM`):** patches out vanilla Frobert's wide mouth, buck-tooth, and crooked eye-socket
     normal reliefs with seamless vanilla skin grain, then sculpts OpenGL tangent-space recessed bevels for all
     9 cute mouths and 16 cute eye expressions (plus convex 3D dome eyelids for lidded and sleeping frames).
     Vanilla `mBody_Nrm` is already uniform frog-skin grain and is left untouched.
3. **Zero-drift BNTX splice & verification (`tools/pack_bntx.ps1 -Mode Pack`):** re-encodes all 77 textures
   into the original BNTX formats (`BC7_SRGB`, `BC1_UNORM`, `BC5_SNORM`) with full mip chains and Tegra
   swizzling while keeping every texture's original channel swizzle and byte size intact, splices the updated
   BNTX back into the exact byte offset inside the raw SARC (preserving the `4,035,264`-byte uncompressed size
   for zero RSTB drift), recompresses with Zstd level 19, and round-trip verifies the output `.zs`.
