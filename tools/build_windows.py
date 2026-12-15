"""Assemble an offline Windows x64 candidate on the release Mac."""

import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile

from tools.build_macos import PACKAGES, ROOT, VERSION, copy_project_files, run

PYTHON = "cpython-3.12.16-windows-x86_64-none"
JRE = "zulu21.54.201-ca-jre21.0.13.1-win_x64"
SHA = "888995f738298e22c34c3e4bf72230573360e4b63a19455ec76c0bf59235a972"
CHECK = r"""@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "ESPAR_RUNTIME=%CD%\runtime"
set "ESPAR_JAVA=%CD%\java\bin\java.exe"
set "QT_PLUGIN_PATH="
set "QT_QPA_PLATFORM_PLUGIN_PATH="
set "QT_QPA_PLATFORM=windows"
set "MPLBACKEND=Agg"
set "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1"
set "CHECKDIR=evidence\run-%RANDOM%-%RANDOM%"
mkdir "%CHECKDIR%" || exit /b 1
python\python.exe -I -B -X utf8 -m pytest tests -q -rs -p no:cacheprovider --junitxml="%CHECKDIR%\tests.xml" > "%CHECKDIR%\tests.log" 2>&1
set "UNIT=%ERRORLEVEL%"
type "%CHECKDIR%\tests.log"
python\python.exe -I -B -X utf8 tools\check_desktop.py "%CHECKDIR%" > "%CHECKDIR%\gui.log" 2>&1
set "GUI=%ERRORLEVEL%"
type "%CHECKDIR%\gui.log"
echo Results in %CHECKDIR%
popd
if /i not "%~1"=="--batch" pause
if not "%UNIT%"=="0" exit /b 1
exit /b %GUI%
"""


def fetch(cache):
    cache.mkdir(exist_ok=True, parents=True)
    if not (cache / "py" / PYTHON).exists():
        run("uv", "python", "install", PYTHON, "--install-dir", cache / "py", "--no-bin")
    if not (cache / "packages").exists():
        run(sys.executable, "-m", "pip", "install", "--only-binary=:all:",
            "--platform", "win_amd64", "--python-version", "3.12", "--target",
            cache / "packages", "--no-compile", *PACKAGES, "pytest==8.4.2", "colorama==0.4.6")
    file = cache / "jre.zip"
    if not file.is_file():
        with urlopen(f"https://cdn.azul.com/zulu/bin/{JRE}.zip", timeout=180) as r:
            file.write_bytes(r.read())
    if hashlib.sha256(file.read_bytes()).hexdigest() != SHA:
        raise ValueError("Windows JRE checksum mismatch")


def icon_resource(ico):
    """Translate ICO frames to RT_ICON entries and one RT_GROUP_ICON in a Win32 .res."""
    def entry(kind, index, data):
        header = struct.pack("<IIHHHHIHHII", len(data), 32, 65535, kind, 65535,
                             index, 0, 0x1030 if kind else 0, 0, 0, 0)
        return header + data + bytes((-len(data)) % 4)

    frames, group = entry(0, 0, b""), ico[:6]
    for i in range(struct.unpack_from("<H", ico, 4)[0]):
        pos = 6 + 16*i
        size, offset = struct.unpack_from("<II", ico, pos+8)
        frames += entry(3, i+1, ico[offset:offset+size])
        group += ico[pos:pos+12] + struct.pack("<H", i+1)
    return frames + entry(14, 1, group)


def launcher(folder, exe):
    folder.mkdir(exist_ok=True, parents=True)
    icon = folder / "ESPAR.ico"
    run(sys.executable, ROOT / "tools/icon.py", icon, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    res = folder / "icon.res"
    res.write_bytes(icon_resource(icon.read_bytes()))
    run(sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-windows-gnu",
        "-Wl,--subsystem,windows", "-municode", "-Os", "-s",
        ROOT / "tools/launcher_windows.c", res, "-o", exe)
    data = exe.read_bytes()
    pe = struct.unpack_from("<I", data, 60)[0]
    if data[pe:pe+6] != b"PE\0\0\x64\x86" or struct.unpack_from("<H", data, pe+92)[0] != 2:
        raise RuntimeError("Expected an x64 Windows GUI executable")


def bundle(cache, out):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        raise RuntimeError("Commit the reviewed source before building a candidate")
    fetch(cache)
    dest = out / "ESPAR"
    dest.mkdir(parents=True)
    launcher(cache / "launcher", dest / "ESPAR.exe")
    py = dest / "python"
    shutil.copytree(cache / "py" / PYTHON, py, ignore=shutil.ignore_patterns(
        "python", "__pycache__", "*.pyc", "Scripts", "pip", "pip-*.dist-info", "include", "libs"))
    (py/"python312._pth").write_text("DLLs\nLib\nLib/site-packages\n.\nimport site\n", encoding="ascii")
    packages = cache / "packages"
    libs = py / "Lib/site-packages"
    shutil.copytree(packages, libs, dirs_exist_ok=True,
                    ignore=lambda path, _: ["bin"] if Path(path) == packages else [])
    pkg = libs / "espar"
    pkg.mkdir()
    for pattern in ("*.py", "*.qss", "*.java"):
        for f in (ROOT/"espar").glob(pattern):
            shutil.copy2(f, pkg/f.name)
    with ZipFile(cache/"jre.zip") as archive:
        archive.extractall(dest)
    (dest/JRE).rename(dest/"java")
    (dest/"runtime").mkdir()
    for f in ("Bridge.class", "Jmol.jar", "Jmol-sources.jar"):
        shutil.copy2(ROOT/"runtime"/f, dest/"runtime"/f)
    copy_project_files(dest)
    for name in ("GPL-2.0-only", "GPL-3.0-only", "LGPL-2.1-only", "LGPL-3.0-only"):
        shutil.copy2(ROOT/"build/mac-cache/licenses"/(name+".txt"), dest)
    (dest/"tests").mkdir()
    for f in (ROOT/"tests").glob("test_*.py"):
        shutil.copy2(f, dest/"tests"/f.name)
    shutil.copy2(ROOT/"tools/check_desktop.py", dest/"tools")
    (dest/"Check_Windows.cmd").write_text(CHECK, encoding="ascii", newline="\r\n")
    (dest/"BUILD.txt").write_text(f"ESPAR {VERSION}\n{revision}\n", encoding="ascii")
    archive = out/f"ESPAR-{VERSION}-windows-x64.zip"
    with ZipFile(archive, "x", ZIP_DEFLATED, compresslevel=5) as z:
        for f in sorted(dest.rglob("*")):
            if f.is_symlink():
                raise ValueError(f)
            if f.is_file():
                z.write(f, f.relative_to(out).as_posix())
    with ZipFile(archive) as z:
        bad = z.testzip()
        if bad:
            raise ValueError(bad)
    print(archive, hashlib.sha256(archive.read_bytes()).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--cache", type=Path, default=ROOT/"build/win-cache")
    opts = cli.parse_args()
    bundle(opts.cache.resolve(), opts.out.resolve())
