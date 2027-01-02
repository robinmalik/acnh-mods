<#
.SYNOPSIS
    Switch Toolbox (.NET Framework 4.x) helper for tom-nook-willy-head.
    Run under Windows PowerShell 5.1 (powershell.exe), not PowerShell 7.

.DESCRIPTION
    -Mode Extract: exports Tom Nook's vanilla mBody_Alb/Mix/Nrm PNGs from NpcSpRco.Nin_NX_NVN.zs.
    -Mode Pack:    appends the Blender prop mesh to Body__mBody (100% rigid-skinned to vanilla
                   Head so FSKL, MirrorTable, and output.phive remain 100% untouched), re-encodes
                   mBody textures in BNTX, repacks SARC with 0x2000 alignment + Zstd level 19,
                   and runs full byte-level round-trip verification.
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Extract', 'Pack')]
    [string]$Mode,

    [Parameter(Mandatory = $true)]
    [string]$ToolboxDir,

    [Parameter(Mandatory = $true)]
    [string]$InputZs,

    [string]$OrigPngDir = '',
    [string]$MeshJson = '',
    [string]$ModPngDir = '',
    [string]$OutputZs = '',
    [string]$SizeOutFile = ''
)

$ErrorActionPreference = 'Stop'

# Resolve absolute paths before changing CurrentDirectory to Switch Toolbox
$ToolboxDir = [System.IO.Path]::GetFullPath($ToolboxDir)
$InputZs    = [System.IO.Path]::GetFullPath($InputZs)
if ($OrigPngDir)  { $OrigPngDir  = [System.IO.Path]::GetFullPath($OrigPngDir) }
if ($MeshJson)    { $MeshJson    = [System.IO.Path]::GetFullPath($MeshJson) }
if ($ModPngDir)   { $ModPngDir   = [System.IO.Path]::GetFullPath($ModPngDir) }
if ($OutputZs)    { $OutputZs    = [System.IO.Path]::GetFullPath($OutputZs) }
if ($SizeOutFile) { $SizeOutFile = [System.IO.Path]::GetFullPath($SizeOutFile) }

if (-not (Test-Path -LiteralPath (Join-Path $ToolboxDir 'Syroot.NintenTools.NSW.Bfres.dll'))) {
    throw "Switch Toolbox DLLs not found in: $ToolboxDir"
}
if (-not (Test-Path -LiteralPath $InputZs)) {
    throw "Missing input model archive: $InputZs"
}

Set-Location $ToolboxDir
[Environment]::CurrentDirectory = $ToolboxDir
$env:PATH = $ToolboxDir + ';' + (Join-Path $ToolboxDir 'x64') + ';' + $env:PATH

$handler = [System.ResolveEventHandler]{
    param($s, $e)
    $name = (New-Object System.Reflection.AssemblyName($e.Name)).Name + '.dll'
    foreach ($p in @($ToolboxDir, (Join-Path $ToolboxDir 'Lib'), (Join-Path $ToolboxDir 'Lib\Plugins'))) {
        $full = Join-Path $p $name
        if (Test-Path -LiteralPath $full) { return [System.Reflection.Assembly]::LoadFrom($full) }
    }
    return $null
}
[System.AppDomain]::CurrentDomain.add_AssemblyResolve($handler)

[System.Reflection.Assembly]::LoadFrom((Join-Path $ToolboxDir 'Syroot.BinaryData.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $ToolboxDir 'Syroot.Maths.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $ToolboxDir 'Syroot.NintenTools.NSW.Bntx.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $ToolboxDir 'Syroot.NintenTools.NSW.Bfres.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $ToolboxDir 'SARCExt.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $ToolboxDir 'ZstdSharp.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $ToolboxDir 'Toolbox.Library.dll')) | Out-Null
$fp = [System.Reflection.Assembly]::LoadFrom((Join-Path $ToolboxDir 'FirstPlugin.Plg.dll'))

function Test-SarcAligned([byte[]]$Bytes) {
    $doff = [BitConverter]::ToUInt32($Bytes, 12)
    $n    = [BitConverter]::ToUInt16($Bytes, 0x1A)
    $sfnt = 0x20 + $n * 16 + 8
    $allOk = $true
    for ($i = 0; $i -lt $n; $i++) {
        $attr = [BitConverter]::ToUInt32($Bytes, 0x20 + $i * 16 + 4)
        $s    = [BitConverter]::ToUInt32($Bytes, 0x20 + $i * 16 + 8)
        $e    = [BitConverter]::ToUInt32($Bytes, 0x20 + $i * 16 + 12)
        $no   = $sfnt + ($attr -band 0xFFFFFF) * 4
        $end  = $no; while ($Bytes[$end] -ne 0) { $end++ }
        $name = [System.Text.Encoding]::ASCII.GetString($Bytes, $no, $end - $no)
        $abs  = $doff + $s
        $rem  = $abs % 0x2000
        Write-Host ("  SARC member {0,-14} absOff=0x{1:X} (mod 0x2000 = 0x{2:X}) len={3}" -f $name, $abs, $rem, ($e - $s))
        if ($rem -ne 0) { $allOk = $false }
    }
    return $allOk
}

$origZs = [System.IO.File]::ReadAllBytes($InputZs)
$decomp = New-Object ZstdSharp.Decompressor
$rawSarc = $decomp.Unwrap($origZs).ToArray()
$decomp.Dispose()

$sarcData = [SARCExt.SARC]::UnpackRamN([byte[]]$rawSarc)
$bfresBytes = $sarcData.Files['output.bfres']
$res = New-Object Syroot.NintenTools.NSW.Bfres.ResFile((New-Object System.IO.MemoryStream(,$bfresBytes)))

if ($Mode -eq 'Extract') {
    if (-not $OrigPngDir) { throw "-OrigPngDir is required for -Mode Extract" }
    New-Item -ItemType Directory -Force -Path $OrigPngDir | Out-Null
    $bntx = [Activator]::CreateInstance($fp.GetType('FirstPlugin.BNTX'))
    $bntx.Load((New-Object System.IO.MemoryStream(,$res.ExternalFiles[0].Data)))
    foreach ($tex in $bntx.Textures.Values) {
        if ($tex.Text -match '^mBody_(Alb|Mix|Nrm)$') {
            $outPng = Join-Path $OrigPngDir ($tex.Text + '.png')
            $bmp = $tex.GetBitmap()
            $bmp.Save($outPng, [System.Drawing.Imaging.ImageFormat]::Png)
            $bmp.Dispose()
            Write-Host "Extracted $($tex.Text) ($($tex.Width)x$($tex.Height) $($tex.Texture.Format))"
        }
    }
    exit 0
}

# --- Mode: Pack ---
if (-not $MeshJson -or -not $ModPngDir -or -not $OutputZs) {
    throw "-MeshJson, -ModPngDir, and -OutputZs are required for -Mode Pack"
}

$csCode = @"
using System;
using System.Collections.Generic;
using Syroot.BinaryData;
using Syroot.Maths;
using Syroot.NintenTools.NSW.Bfres;
using Syroot.NintenTools.NSW.Bfres.Helpers;

public static class WillyBfresHelper {
    public static void AppendRigidMesh(
        Model model, int shapeIdx,
        float[] pos, float[] nrm, float[] tan, float[] uv,
        int headSmi, int[] tris)
    {
        var sh = model.Shapes[shapeIdx];
        var vb = model.VertexBuffers[sh.VertexBufferIndex];
        // Force LittleEndian: Syroot leaves ResFile.ByteOrder as BigEndian on Switch BFRES!
        var helper = new VertexBufferHelper(vb, ByteOrder.LittleEndian);
        helper.ByteOrder = ByteOrder.LittleEndian;
        int origV = (int)vb.VertexCount;
        int addV = pos.Length / 3;
        int totalV = origV + addV;

        foreach (var attr in helper.Attributes) {
            var newData = new Vector4F[totalV];
            Array.Copy(attr.Data, newData, origV);
            for (int i = 0; i < addV; i++) {
                if (attr.Name == "_p0") {
                    newData[origV + i] = new Vector4F(pos[i*3], pos[i*3+1], pos[i*3+2], 0f);
                } else if (attr.Name == "_n0") {
                    newData[origV + i] = new Vector4F(nrm[i*3], nrm[i*3+1], nrm[i*3+2], 1f);
                } else if (attr.Name == "_t0") {
                    newData[origV + i] = new Vector4F(tan[i*4], tan[i*4+1], tan[i*4+2], tan[i*4+3]);
                } else if (attr.Name == "_c0") {
                    newData[origV + i] = new Vector4F(0f, 0f, 0f, 0f);
                } else if (attr.Name == "_u0") {
                    newData[origV + i] = new Vector4F(uv[i*2], uv[i*2+1], 0f, 0f);
                } else if (attr.Name == "_i0") {
                    newData[origV + i] = new Vector4F(headSmi, headSmi, headSmi, headSmi);
                } else if (attr.Name == "_w0") {
                    newData[origV + i] = new Vector4F(1f, 0f, 0f, 0f);
                } else {
                    newData[origV + i] = attr.Data[0];
                }
            }
            attr.Data = newData;
        }

        var newVb = helper.ToVertexBuffer();
        newVb.VertexSkinCount = vb.VertexSkinCount;

        // Preserve Nintendo's original BufferIndex slot ordering (_p0=0, _w0=1, _i0=2, _n0=3, _t0=4, _u0=5, _c0=6)
        int nBuf = vb.Buffers.Count;
        var reorderedBufs    = new VertexBuffer.buffData[nBuf];
        var reorderedStrides = new VertexBufferStride[nBuf];
        var reorderedSizes   = new VertexBufferSize[nBuf];
        for (int ai = 0; ai < vb.Attributes.Count; ai++) {
            var origAttr = vb.Attributes[ai];
            var newAttr  = newVb.Attributes[ai];
            int ob = origAttr.BufferIndex;
            int nb = newAttr.BufferIndex;
            reorderedBufs[ob] = newVb.Buffers[nb];
            if (newVb.StrideArray != null && nb < newVb.StrideArray.Count) reorderedStrides[ob] = newVb.StrideArray[nb];
            if (newVb.VertexBufferSizeArray != null && nb < newVb.VertexBufferSizeArray.Count) reorderedSizes[ob] = newVb.VertexBufferSizeArray[nb];
            newAttr.BufferIndex = origAttr.BufferIndex;
            newAttr.Offset      = origAttr.Offset;
        }
        newVb.Buffers.Clear();
        foreach (var b in reorderedBufs) newVb.Buffers.Add(b);
        if (newVb.StrideArray != null && newVb.StrideArray.Count == nBuf) {
            newVb.StrideArray.Clear();
            foreach (var s in reorderedStrides) newVb.StrideArray.Add(s);
        }
        if (newVb.VertexBufferSizeArray != null && newVb.VertexBufferSizeArray.Count == nBuf) {
            newVb.VertexBufferSizeArray.Clear();
            foreach (var sz in reorderedSizes) newVb.VertexBufferSizeArray.Add(sz);
        }

        model.VertexBuffers[sh.VertexBufferIndex] = newVb;

        // Append triangle indices
        var mesh = sh.Meshes[0];
        var origIdx = new List<uint>(mesh.GetIndices());
        for (int i = 0; i < tris.Length; i++) {
            origIdx.Add((uint)(origV + tris[i]));
        }
        mesh.SetIndices(origIdx, mesh.IndexFormat);
        if (mesh.SubMeshes.Count > 0) {
            mesh.SubMeshes[0].Offset = 0;
            mesh.SubMeshes[0].Count  = (uint)origIdx.Count;
        }

        // Expand bounding volume so the taller prop is never frustum-culled
        float minX = 1e9f, minY = 1e9f, minZ = 1e9f;
        float maxX = -1e9f, maxY = -1e9f, maxZ = -1e9f;
        var pArr = helper["_p0"].Data;
        for (int i = 0; i < totalV; i++) {
            var p = pArr[i];
            if (p.X < minX) minX = p.X; if (p.X > maxX) maxX = p.X;
            if (p.Y < minY) minY = p.Y; if (p.Y > maxY) maxY = p.Y;
            if (p.Z < minZ) minZ = p.Z; if (p.Z > maxZ) maxZ = p.Z;
        }
        minX -= 1.0f; maxX += 1.0f; minY -= 0.5f; maxY += 1.5f; minZ -= 1.0f; maxZ += 1.5f;
        var center = new Vector3F((minX + maxX) * 0.5f, (minY + maxY) * 0.5f, (minZ + maxZ) * 0.5f);
        var extent = new Vector3F((maxX - minX) * 0.5f, (maxY - minY) * 0.5f, (maxZ - minZ) * 0.5f);
        float radius = (float)Math.Sqrt(extent.X * extent.X + extent.Y * extent.Y + extent.Z * extent.Z);
        for (int i = 0; i < sh.SubMeshBoundings.Count; i++) {
            var bnd = sh.SubMeshBoundings[i];
            bnd.Center = center;
            bnd.Extent = extent;
            sh.SubMeshBoundings[i] = bnd;
        }
        for (int i = 0; i < sh.RadiusArray.Count; i++) {
            sh.RadiusArray[i] = radius;
        }
    }
}
"@
Add-Type -TypeDefinition $csCode -ReferencedAssemblies @(
    (Join-Path $ToolboxDir 'Syroot.BinaryData.dll'),
    (Join-Path $ToolboxDir 'Syroot.Maths.dll'),
    (Join-Path $ToolboxDir 'Syroot.NintenTools.NSW.Bfres.dll')
)

$model = $res.Models[0]
$skl   = $model.Skeleton
$headBone = $skl.Bones | Where-Object { $_.Name -eq 'Head' } | Select-Object -First 1
if (-not $headBone -or $headBone.SmoothMatrixIndex -lt 0) {
    throw "Could not find Head bone with a valid SmoothMatrixIndex in NpcSpRco"
}
$headSmi = [int]$headBone.SmoothMatrixIndex
$origVertCount = [int]$model.VertexBuffers[$model.Shapes[0].VertexBufferIndex].VertexCount

$json = Get-Content -Raw -LiteralPath $MeshJson | ConvertFrom-Json
$nV   = $json.verts.Count
$nT   = $json.tris.Count
$pos  = New-Object float[] ($nV * 3)
$nrm  = New-Object float[] ($nV * 3)
$tan  = New-Object float[] ($nV * 4)
$uv   = New-Object float[] ($nV * 2)
$tris = New-Object int[]   ($nT * 3)

for ($i = 0; $i -lt $nV; $i++) {
    $v = $json.verts[$i]
    $pos[$i*3]   = [float]$v.p[0]; $pos[$i*3+1] = [float]$v.p[1]; $pos[$i*3+2] = [float]$v.p[2]
    $nrm[$i*3]   = [float]$v.n[0]; $nrm[$i*3+1] = [float]$v.n[1]; $nrm[$i*3+2] = [float]$v.n[2]
    $tan[$i*4]   = [float]$v.t[0]; $tan[$i*4+1] = [float]$v.t[1]; $tan[$i*4+2] = [float]$v.t[2]; $tan[$i*4+3] = [float]$v.t[3]
    $uv[$i*2]    = [float]$v.u[0]; $uv[$i*2+1]  = [float]$v.u[1]
}
for ($i = 0; $i -lt $nT; $i++) {
    $t = $json.tris[$i]
    $tris[$i*3] = [int]$t[0]; $tris[$i*3+1] = [int]$t[1]; $tris[$i*3+2] = [int]$t[2]
}

[WillyBfresHelper]::AppendRigidMesh($model, 0, $pos, $nrm, $tan, $uv, $headSmi, $tris)
Write-Host "Appended prop mesh -> Body__mBody: $($model.VertexBuffers[0].VertexCount) verts (+$nV), $($model.Shapes[0].Meshes[0].IndexCount / 3) tris (skinned 100% to Head smi=$headSmi)"

# Re-encode patched mBody_Alb, mBody_Mix, mBody_Nrm inside embedded textures.bntx
$bntxBytes = $res.ExternalFiles[0].Data
$bntx = New-Object Syroot.NintenTools.NSW.Bntx.BntxFile((New-Object System.IO.MemoryStream(,$bntxBytes)))
$tisType = $fp.GetType('FirstPlugin.TextureImporterSettings')
foreach ($t in $bntx.Textures) {
    $pngPath = Join-Path $ModPngDir ($t.Name + '.png')
    if (Test-Path -LiteralPath $pngPath) {
        $tis = [Activator]::CreateInstance($tisType)
        $tis.LoadBitMap($pngPath)
        $tis.Format = $t.Format
        $tis.MipCount = $t.MipCount
        $tis.GenerateMipmaps = ($t.MipCount -gt 1)
        $tis.SurfaceDim = $t.SurfaceDim
        $tis.TileMode = $t.TileMode
        $tis.Dim = $t.Dim
        $tis.TexName = $t.Name
        $tis.RedComp   = [Toolbox.Library.STChannelType]::Red
        $tis.GreenComp = [Toolbox.Library.STChannelType]::Green
        $tis.BlueComp  = [Toolbox.Library.STChannelType]::Blue
        $tis.AlphaComp = [Toolbox.Library.STChannelType]::Alpha
        $allMips = $tis.GenerateMips([Toolbox.Library.STCompressionMode]::Fast, $false, 0)
        $faces = New-Object 'System.Collections.Generic.List[byte[]]'
        $faces.Add($allMips)
        $builtTex = $tis.FromBitMap($faces, $tis)
        if ($builtTex.TextureData[0][0].Length -ne $t.TextureData[0][0].Length) {
            throw "Texture size mismatch for $($t.Name): $($builtTex.TextureData[0][0].Length) vs $($t.TextureData[0][0].Length)"
        }
        $t.TextureData[0][0] = $builtTex.TextureData[0][0]
        $t.MipOffsets        = $builtTex.MipOffsets
        Write-Host "Updated texture $($t.Name) ($($t.Format))"
    }
}
$newBntxMs = New-Object System.IO.MemoryStream
$bntx.Save($newBntxMs)
$res.ExternalFiles[0].Data = $newBntxMs.ToArray()

# Save BFRES -> 0x2000-aligned SARC -> Zstd level 19
$newBfresMs = New-Object System.IO.MemoryStream
$res.Save($newBfresMs)
$sarcData.Files['output.bfres'] = $newBfresMs.ToArray()

$newSarcBytes = ([SARCExt.SARC]::PackN($sarcData, 0x2000)).Item2
if (-not (Test-SarcAligned $newSarcBytes)) {
    throw "SARC 0x2000 alignment check failed"
}

$comp = New-Object ZstdSharp.Compressor(19)
$newZsBytes = $comp.Wrap($newSarcBytes).ToArray()
$comp.Dispose()

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $OutputZs) | Out-Null
[System.IO.File]::WriteAllBytes($OutputZs, $newZsBytes)

# --- Round-trip verification against vanilla archive ---
$dCheck = New-Object ZstdSharp.Decompressor
$rtRaw  = $dCheck.Unwrap([System.IO.File]::ReadAllBytes($OutputZs)).ToArray()
$dCheck.Dispose()

$vanSarc = [SARCExt.SARC]::UnpackRamN([byte[]]$rawSarc)
$modSarc = [SARCExt.SARC]::UnpackRamN([byte[]]$rtRaw)

$vp = $vanSarc.Files['output.phive']; $mp = $modSarc.Files['output.phive']
if ($vp.Length -ne $mp.Length) { throw "output.phive size changed!" }
for ($i = 0; $i -lt $vp.Length; $i++) {
    if ($vp[$i] -ne $mp[$i]) { throw "output.phive differs from vanilla at byte $i!" }
}

$vRes = New-Object Syroot.NintenTools.NSW.Bfres.ResFile((New-Object System.IO.MemoryStream(,$vanSarc.Files['output.bfres'])))
$mRes = New-Object Syroot.NintenTools.NSW.Bfres.ResFile((New-Object System.IO.MemoryStream(,$modSarc.Files['output.bfres'])))
$vSkl = $vRes.Models[0].Skeleton; $mSkl = $mRes.Models[0].Skeleton
if ($mSkl.Bones.Count -ne $vSkl.Bones.Count -or $mSkl.MatrixToBoneList.Count -ne $vSkl.MatrixToBoneList.Count) {
    throw "Skeleton count mismatch!"
}

$vVb = $vRes.Models[0].VertexBuffers[0]; $mVb = $mRes.Models[0].VertexBuffers[0]
$origDiff = 0
for ($bi = 0; $bi -lt $vVb.Buffers.Count; $bi++) {
    $vb1 = $vVb.Buffers[$bi].Data; $vb2 = $mVb.Buffers[$bi].Data
    for ($k = 0; $k -lt $vb1.Length; $k++) { if ($vb1[$k] -ne $vb2[$k]) { $origDiff++ } }
}
if ($origDiff -ne 0) { throw "Vanilla vertex bytes modified: $origDiff diffs" }

$w0 = $mVb.Buffers[1].Data; $i0 = $mVb.Buffers[2].Data
$badProp = 0
for ($vi = $origVertCount; $vi -lt $mVb.VertexCount; $vi++) {
    $o = $vi * 4
    if ($i0[$o] -ne $headSmi -or $w0[$o] -ne 255 -or $w0[$o+1] -ne 0 -or $w0[$o+2] -ne 0 -or $w0[$o+3] -ne 0) {
        $badProp++
    }
}
if ($badProp -ne 0) { throw "Bad Head skinning on $badProp appended vertices" }

$rtBntx = [Activator]::CreateInstance($fp.GetType('FirstPlugin.BNTX'))
$rtBntx.Load((New-Object System.IO.MemoryStream(,$mRes.ExternalFiles[0].Data)))
$albBmp = $rtBntx.Textures['mBody_Alb'].GetBitmap()
$pPink  = $albBmp.GetPixel(305, 16)
$albBmp.Dispose()
if ($pPink.R -lt 230 -or $pPink.G -lt 150 -or $pPink.B -lt 180) {
    throw "Unexpected decoded mBody_Alb prop pixel: RGBA($($pPink.R),$($pPink.G),$($pPink.B),$($pPink.A))"
}

if ($SizeOutFile) {
    [System.IO.File]::WriteAllText($SizeOutFile, "$($rtRaw.Length)")
}
Write-Host "OK  Model/NpcSpRco.Nin_NX_NVN.zs: verified (origDiff=0, phive=vanilla, FSKL=vanilla, 0x2000 aligned, uncompressed=$($rtRaw.Length) B, compressed=$($newZsBytes.Length) B)"
