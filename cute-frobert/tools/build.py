"""Cute Frobert texture reskin for ACNH 3.0.3: pastel matcha-mint plushie makeover for
Frobert (NpcNmlFlg02) across all 77 Alb, Mix, and Nrm textures (zero RSTB drift).

    py cute-frobert/tools/build.py --romfs <romfs folder> --toolbox <Switch-Toolbox folder> [--out out]
    py cute-frobert/tools/build.py --model <NpcNmlFlg02.Nin_NX_NVN.zs> --toolbox <Switch-Toolbox folder> [--out out]

Inputs are your own ACNH 3.0.3 Model/NpcNmlFlg02.Nin_NX_NVN.zs. Nothing of the game ships with this script.

Requires Windows (for Switch Toolbox's .NET Framework 4.x DLLs under Windows PowerShell 5.1)
and Python 3 with numpy (auto-falls back to Blender's bundled Python if numpy is not in the current Python).

Writes <out>/romfs/Model/NpcNmlFlg02.Nin_NX_NVN.zs, <out>/cute-frobert.zip (Atmosphere/Peanuts layout),
and <out>/cute-frobert-emulators.zip (one mod folder for Eden, Citron, Ryujinx, yuzu).
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

TITLE = '01006F8002326000'
ZIP_DATE = (2026, 1, 1, 0, 0, 0)
SLUG = 'cute-frobert'
MODEL_REL = 'Model/NpcNmlFlg02.Nin_NX_NVN.zs'


def find_powershell51() -> str:
    win_ps = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'),
                          'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
    if os.path.isfile(win_ps):
        return win_ps
    found = shutil.which('powershell.exe')
    if found:
        return found
    sys.exit('Windows PowerShell 5.1 (powershell.exe) not found; required for Switch Toolbox .NET 4.x DLLs')


def find_numpy_python(explicit: str | None) -> str:
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        sys.exit(f'Python executable not found: {explicit}')

    # Try current interpreter first
    try:
        import numpy  # noqa: F401
        return sys.executable
    except ImportError:
        pass

    # Fallback: Blender's bundled Python (ships with numpy on Windows)
    candidates = sorted(
        glob.glob(r'C:\Program Files\Blender Foundation\Blender *\*\python\bin\python.exe'),
        reverse=True,
    )
    for cand in candidates:
        res = subprocess.run([cand, '-c', 'import numpy'], capture_output=True)
        if res.returncode == 0:
            return cand

    sys.exit('numpy is required to generate textures: install numpy (`pip install numpy`) '
             'or pass --python <path to python.exe with numpy>')


def write_zip(path: str, files: dict[str, bytes], prefix: str):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel_path, data in sorted(files.items()):
            zi = zipfile.ZipInfo(prefix + rel_path, date_time=ZIP_DATE)
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    src_group = p.add_mutually_exclusive_group(required=True)
    src_group.add_argument('--romfs', help='path to your ACNH 3.0.3 romfs dump')
    src_group.add_argument('--model', help='direct path to vanilla Model/NpcNmlFlg02.Nin_NX_NVN.zs')
    p.add_argument('--toolbox', required=True, help='path to Switch Toolbox directory (containing .NET DLLs)')
    p.add_argument('--python', default=None, help='optional Python executable with numpy (auto-detected if omitted)')
    p.add_argument('--out', default='out', help='output directory (default: out)')
    a = p.parse_args()

    if sys.platform != 'win32':
        sys.exit('this builder requires Windows (Switch Toolbox DLLs run under Windows PowerShell 5.1)')

    model_src = a.model if a.model else os.path.join(a.romfs, *MODEL_REL.split('/'))
    if not os.path.isfile(model_src):
        sys.exit(f'missing Frobert model file: {model_src}')
    if not os.path.isdir(a.toolbox):
        sys.exit(f'Switch Toolbox directory not found: {a.toolbox}')

    tools_dir = os.path.dirname(os.path.abspath(__file__))
    gen_py = os.path.join(tools_dir, 'generate_textures.py')
    pack_ps1 = os.path.join(tools_dir, 'pack_bntx.ps1')

    ps51 = find_powershell51()
    np_python = find_numpy_python(a.python)

    with tempfile.TemporaryDirectory(prefix='acnh-frobert-') as tmp:
        orig_nrm = os.path.join(tmp, 'orig_nrm')
        mod_png = os.path.join(tmp, 'mod_png')
        mod_zs = os.path.join(tmp, 'NpcNmlFlg02.Nin_NX_NVN.zs')

        # 1. Extract vanilla mMouth_Nrm.0 & mEye_Nrm.0 for seamless frog-skin micro-grain
        subprocess.run(
            [ps51, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', pack_ps1,
             '-Mode', 'Extract', '-ToolboxDir', a.toolbox, '-InputZs', model_src, '-OrigNrmDir', orig_nrm],
            check=True,
        )

        # 2. Generate all 77 Cute Frobert textures (Alb + Mix + Nrm)
        subprocess.run(
            [np_python, gen_py, '--orig-nrm-dir', orig_nrm, '--out-dir', mod_png],
            check=True,
        )

        # 3. Splice updated BNTX in-place (zero RSTB drift), Zstd pack, and round-trip verify
        subprocess.run(
            [ps51, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', pack_ps1,
             '-Mode', 'Pack', '-ToolboxDir', a.toolbox, '-InputZs', model_src,
             '-ModPngDir', mod_png, '-OutputZs', mod_zs],
            check=True,
        )

        with open(mod_zs, 'rb') as f:
            model_bytes = f.read()

    files = {MODEL_REL: model_bytes}
    dst = os.path.join(a.out, 'romfs', *MODEL_REL.split('/'))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, 'wb') as f:
        f.write(model_bytes)

    atmo_zip = os.path.join(a.out, f'{SLUG}.zip')
    emu_zip = os.path.join(a.out, f'{SLUG}-emulators.zip')
    write_zip(atmo_zip, files, f'atmosphere/contents/{TITLE}/romfs/')
    write_zip(emu_zip, files, f'{SLUG}/romfs/')
    print(f'\nwrote {os.path.join(a.out, "romfs")}, {atmo_zip}, {emu_zip}')


if __name__ == '__main__':
    main()
