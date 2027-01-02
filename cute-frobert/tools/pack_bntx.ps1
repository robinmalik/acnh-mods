param(
    [Parameter(Mandatory=$true)][ValidateSet('Extract', 'Pack')][string]$Mode,
    [Parameter(Mandatory=$true)][string]$ToolboxDir,
    [Parameter(Mandatory=$true)][string]$InputZs,
    [string]$OrigNrmDir = '',
    [string]$ModPngDir = '',
    [string]$OutputZs = ''
)

$ErrorActionPreference = 'Stop'
$dir = (Resolve-Path $ToolboxDir).Path
Set-Location $dir
[Environment]::CurrentDirectory = $dir
$env:PATH = $dir + ';' + (Join-Path $dir 'x64') + ';' + $env:PATH

$handler = [System.ResolveEventHandler]{
    param($s, $e)
    $name = (New-Object System.Reflection.AssemblyName($e.Name)).Name + '.dll'
    foreach ($p in @($dir, (Join-Path $dir 'Lib'), (Join-Path $dir 'Lib\Plugins'))) {
        $full = Join-Path $p $name
        if (Test-Path $full) { return [System.Reflection.Assembly]::LoadFrom($full) }
    }
    return $null
}
[System.AppDomain]::CurrentDomain.add_AssemblyResolve($handler)

[System.Reflection.Assembly]::LoadFrom((Join-Path $dir 'Syroot.BinaryData.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $dir 'Syroot.Maths.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $dir 'Syroot.NintenTools.NSW.Bntx.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $dir 'Syroot.NintenTools.NSW.Bfres.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $dir 'SARCExt.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $dir 'ZstdSharp.dll')) | Out-Null
[System.Reflection.Assembly]::LoadFrom((Join-Path $dir 'Toolbox.Library.dll')) | Out-Null
$fp = [System.Reflection.Assembly]::LoadFrom((Join-Path $dir 'FirstPlugin.Plg.dll'))

$origZs = [System.IO.File]::ReadAllBytes($InputZs)
$decomp = New-Object ZstdSharp.Decompressor
$rawSarc = $decomp.Unwrap($origZs).ToArray()
$decomp.Dispose()

$sarcData = [SARCExt.SARC]::UnpackRamN([byte[]]$rawSarc)
$bfresBytes = $sarcData.Files['output.bfres']
$resMs = New-Object System.IO.MemoryStream(,$bfresBytes)
$res = New-Object Syroot.NintenTools.NSW.Bfres.ResFile($resMs)
$origBntxBytes = $res.ExternalFiles[0].Data

if ($Mode -eq 'Extract') {
    if (-not $OrigNrmDir) { throw '-OrigNrmDir is required in Extract mode' }
    New-Item -ItemType Directory -Force -Path $OrigNrmDir | Out-Null

    $fpBntx = [Activator]::CreateInstance($fp.GetType('FirstPlugin.BNTX'))
    $fpBntx.Load((New-Object System.IO.MemoryStream(,$origBntxBytes)))

    foreach ($name in @('mMouth_Nrm.0', 'mEye_Nrm.0')) {
        $bmp = $fpBntx.Textures[$name].GetBitmap()
        $bmp.Save((Join-Path $OrigNrmDir ($name + '.png')), [System.Drawing.Imaging.ImageFormat]::Png)
        $bmp.Dispose()
    }
    Write-Host "OK  Extracted donor normal maps (mMouth_Nrm.0, mEye_Nrm.0) to $OrigNrmDir"
    exit 0
}

# Pack mode
if (-not $ModPngDir -or -not $OutputZs) { throw '-ModPngDir and -OutputZs are required in Pack mode' }

# 1. Locate exact offset of original BNTX inside rawSarc for zero-drift in-place patching
$bntxOffset = -1
for ($i = 0; $i -le ($rawSarc.Length - $origBntxBytes.Length); $i++) {
    if ($rawSarc[$i] -eq 0x42 -and $rawSarc[$i+1] -eq 0x4E -and $rawSarc[$i+2] -eq 0x54 -and $rawSarc[$i+3] -eq 0x58 -and
        $rawSarc[$i+4] -eq 0x00 -and $rawSarc[$i+5] -eq 0x00 -and $rawSarc[$i+6] -eq 0x00 -and $rawSarc[$i+7] -eq 0x00) {
        $match = $true
        for ($k = 0; $k -lt 256; $k++) {
            if ($rawSarc[$i + $k] -ne $origBntxBytes[$k]) { $match = $false; break }
        }
        if ($match) {
            for ($k = $origBntxBytes.Length - 256; $k -lt $origBntxBytes.Length; $k++) {
                if ($rawSarc[$i + $k] -ne $origBntxBytes[$k]) { $match = $false; break }
            }
        }
        if ($match) { $bntxOffset = $i; break }
    }
}
if ($bntxOffset -lt 0) { throw 'Could not locate original BNTX block in raw SARC!' }

# 2. Replace every texture that has a matching <Name>.png in $ModPngDir
$bntxMs = New-Object System.IO.MemoryStream(,$origBntxBytes)
$bntx = New-Object Syroot.NintenTools.NSW.Bntx.BntxFile($bntxMs)
$tisType = $fp.GetType('FirstPlugin.TextureImporterSettings')
$replaced = 0

foreach ($t in $bntx.Textures) {
    $pngPath = Join-Path $ModPngDir ($t.Name + '.png')
    if (Test-Path $pngPath) {
        $tis = [Activator]::CreateInstance($tisType)
        $tis.LoadBitMap($pngPath)
        $tis.Format = $t.Format
        $tis.MipCount = $t.MipCount
        $tis.GenerateMipmaps = ($t.MipCount -gt 1)
        $tis.SurfaceDim = $t.SurfaceDim
        $tis.TileMode = $t.TileMode
        $tis.Dim = $t.Dim
        $tis.TexName = $t.Name
        $tis.RedComp = [Toolbox.Library.STChannelType]::Red
        $tis.GreenComp = [Toolbox.Library.STChannelType]::Green
        $tis.BlueComp = [Toolbox.Library.STChannelType]::Blue
        $tis.AlphaComp = [Toolbox.Library.STChannelType]::Alpha
        $allMips = $tis.GenerateMips([Toolbox.Library.STCompressionMode]::Fast, $false, 0)
        $faces = New-Object 'System.Collections.Generic.List[byte[]]'
        $faces.Add($allMips)
        $builtTex = $tis.FromBitMap($faces, $tis)

        $newData = $builtTex.TextureData[0][0]
        if ($newData.Length -ne $t.TextureData[0][0].Length) {
            throw "Size mismatch for $($t.Name): got $($newData.Length), expected $($t.TextureData[0][0].Length)"
        }
        $t.TextureData[0][0] = $newData
        $t.MipOffsets = $builtTex.MipOffsets
        $replaced++
    }
}
if ($replaced -ne 77) { throw "Expected to replace 77 textures, replaced $replaced" }

# 3. Save BNTX and splice in-place into rawSarc (100% identical SARC & BFRES structure/size -> zero RSTB drift!)
$newBntxMs = New-Object System.IO.MemoryStream
$bntx.Save($newBntxMs)
$newBntxBytes = $newBntxMs.ToArray()
if ($newBntxBytes.Length -ne $origBntxBytes.Length) {
    throw "BNTX size changed ($($origBntxBytes.Length) -> $($newBntxBytes.Length))! Refusing in-place splice."
}

$newSarcBytes = [byte[]]$rawSarc.Clone()
[System.Buffer]::BlockCopy($newBntxBytes, 0, $newSarcBytes, $bntxOffset, $newBntxBytes.Length)

# 4. Zstd compress back to .zs
$comp = New-Object ZstdSharp.Compressor(19)
$newZsBytes = $comp.Wrap($newSarcBytes).ToArray()
$comp.Dispose()

$outDir = Split-Path -Parent $OutputZs
if ($outDir -and -not (Test-Path $outDir)) { New-Item -ItemType Directory -Force -Path $outDir | Out-Null }
[System.IO.File]::WriteAllBytes($OutputZs, $newZsBytes)

# 5. Round-trip verify
$vDecomp = New-Object ZstdSharp.Decompressor
$vSarc = $vDecomp.Unwrap($newZsBytes).ToArray()
$vDecomp.Dispose()
if ($vSarc.Length -ne $rawSarc.Length) { throw "Round-trip SARC length mismatch: $($vSarc.Length) != $($rawSarc.Length)" }
$vUnpacked = [SARCExt.SARC]::UnpackRamN([byte[]]$vSarc)
$vRes = New-Object Syroot.NintenTools.NSW.Bfres.ResFile((New-Object System.IO.MemoryStream(,( $vUnpacked.Files['output.bfres'] ))))
$vBntx = [Activator]::CreateInstance($fp.GetType('FirstPlugin.BNTX'))
$vBntx.Load((New-Object System.IO.MemoryStream(,$vRes.ExternalFiles[0].Data)))
if ($vBntx.Textures.Count -ne 78) { throw "Expected 78 textures after round-trip, got $($vBntx.Textures.Count)" }
$m0 = $vBntx.Textures['mMouth_Mix.0'].GetBitmap()
$oldToothPx = $m0.GetPixel(122, 44)
$m0.Dispose()
if ($oldToothPx.B -ne 0) { throw "Expected cleared mouth specular B=0 at (122,44), got $($oldToothPx.B)" }

Write-Host "OK  Replaced $replaced/78 textures, verified round-trip (uncompressed SARC=$($vSarc.Length) B, .zs=$($newZsBytes.Length) B)"
