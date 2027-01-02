# Tom Nook Willy Head

A data-only 3D model mod for **ACNH 3.0.3** that sticks a glossy pastel-pink rubber willy (complete with a
flared suction-cup base and subtle cartoon flop) directly onto the top of Tom Nook's head.

All of Tom Nook's original geometry, animations, expressions, and native tail physics stay completely intact —
the custom prop is procedurally sculpted in Blender and appended straight onto his `Body__mBody` BFRES mesh.

### Before

<img src="../docs/img/tom-nook-willy-head-before.png" alt="Original vanilla Tom Nook from front, 3/4, and side" width="680">

### After

<img src="../docs/img/tom-nook-willy-head-after.png" alt="Tom Nook Willy Head mod from front, 3/4, and side" width="680">

> [!NOTE]
> **How this was made:** Built with AI assistance (Antigravity) using headless Blender 5.3 and Switch Toolbox
> libraries against the local ACNH 3.0.3 RomFS dump. Assume any part of the scripts and docs may be AI-written.

## Install

Build the mod from your own ACNH 3.0.3 RomFS dump (below). The build produces two zips with the same files:
`tom-nook-willy-head.zip` (Atmosphere layout) and `tom-nook-willy-head-emulators.zip` (one mod folder).

- **Peanuts Native (Android):** add `tom-nook-willy-head.zip` as a mod for ACNH (long-press ACNH, Mods & Cheats
  > Add > A file). It changes no code, so Peanuts needs no rebuild.
- **Switch (Atmosphere):** unzip `tom-nook-willy-head.zip` to the root of your SD card.
- **Eden, Citron and other yuzu-family emulators:** right-click ACNH in the game list > Open Mod Data Location,
  and unzip `tom-nook-willy-head-emulators.zip` there so you get a `tom-nook-willy-head` folder holding `romfs`.
  Check it is ticked under Properties > Add-Ons.
- **Ryujinx:** right-click ACNH > Open Mods Directory, and unzip `tom-nook-willy-head-emulators.zip` there.

**Size table (RSTB):** the builder patches `System/Resource/ResourceSizeTable.srsizetable` automatically to
give `Model/NpcSpRco.Nin_NX_NVN` generous headroom (+128 KiB above the uncompressed SARC size). If you use
another mod that ships its own RSTB or build a combined size table with
[ACNH RSTB Fixer](https://catmona.github.io/acnh-rstb-fixer/), pass `--mods <other mod romfs>` to build on top
of its RSTB, or pass `--no-rstb` to omit the RSTB file from this mod.

**ACNH 3.0.3 only.** Leave the mod off on other game versions.

## Other mods

- **No overlap** with **tom-nook-99.9-off**, **nook-10x-sell**, **rare-spawns**, **fish-sight**,
  **fast-pickup**, **island-hop**, **memory-fix**, or QoL Enhancements (except `ResourceSizeTable.srsizetable`
  if another mod also ships one — merge with `--mods` or ACNH RSTB Fixer).
- **Conflicts** only with other mods that replace Tom Nook's character model (`Model/NpcSpRco.Nin_NX_NVN.zs`).

## Build it yourself

Requires **Windows**, **Python 3** (standard library only, zero pip packages), **Blender 5.x**, and
[Switch Toolbox](https://github.com/KillzXGaming/Switch-Toolbox) (its `.NET Framework 4.x` DLLs are invoked
headlessly via Windows PowerShell 5.1):

```sh
py tom-nook-willy-head/tools/build.py --romfs <your romfs folder> --toolbox <Switch-Toolbox folder> --out out
```

`out/` then holds `out/romfs/`, `out/tom-nook-willy-head.zip`, and `out/tom-nook-willy-head-emulators.zip`.

Options:
- `--blender <path to blender.exe>` — explicit Blender executable (auto-detected from `PATH` or `Program Files`
  if omitted)
- `--mods <mod romfs> ...` — read base files (such as an existing `ResourceSizeTable.srsizetable`) from other
  mods first
- `--no-rstb` — output only `Model/NpcSpRco.Nin_NX_NVN.zs` without `ResourceSizeTable.srsizetable`

The repo holds no game files: the build reads yours.

## How it works

1. **Procedural 3D mesh (`tools/build_prop.py`):** runs headless Blender (`bmesh`) in ACNH Y-up model space
   (`+X` left, `+Y` up, `+Z` forward) to sculpt a watertight closed-manifold suction-cup base fitted to Tom
   Nook's skull crown, a gently flopped shaft with a recessed tip crease, and twin cartoon base lobes, then
   computes smooth normals, tangents, and top-down BFRES UVs.
2. **Texture strip (`tools/build.py`):** maps the prop onto a confirmed-unused `96 × 32` block
   (`x = 256..352, y = 0..32`) of Tom Nook's existing `512 × 512` `mBody_Alb`, `mBody_Mix`, and `mBody_Nrm`
   textures — painting glossy pastel-pink zones (`mBody_Alb`, alpha ~150 matching ACNH shading), low-roughness
   silicone specular (`mBody_Mix = 72`), and flat smooth normals (`mBody_Nrm = 128, 128, 255`).
3. **BFRES injection & verification (`tools/pack_bfres.ps1`):** appends the new vertices and triangles onto
   `Body__mBody` in little-endian layout while preserving Nintendo's original vertex buffer slot order and
   skinning 100% of the added vertices to Tom Nook's vanilla `Head` bone (`SmoothMatrixIndex = 12`). This keeps
   his entire `FSKL` skeleton, `MirrorTable`, and native `output.phive` tail physics byte-for-byte vanilla.
   The script then re-encodes the `mBody` BNTX textures, repacks the SARC with `0x2000` alignment, compresses
   with Zstd level 19, and verifies `0` byte diffs across all vanilla vertices before writing the zips.
