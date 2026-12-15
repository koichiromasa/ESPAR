"""Assemble an isolated Apple Silicon bundle from macOS wheels and vendor runtimes."""

import argparse
import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
JAVA = "zulu21.54.201-ca-jre21.0.13.1-macosx_aarch64"
SHA = "2fe02aa720d3b3e4ed5f87f013a5ebd9e5a26159380192d01d7a908591e0b04d"
PY = "cpython-3.12.16-macos-aarch64-none"
PACKAGES = [
    "numpy==2.3.5",
    "pandas==2.2.3",
    "matplotlib==3.10.8",
    "seaborn==0.13.2",
    "Pillow==12.1.1",
    "PySide6-Essentials==6.9.3",
    "python-dateutil==4.0.0",
    "tzdata==2026.6",
    "pytz==2026.6",
    "contourpy==1.4.0",
    "cycler==0.12.1",
    "fonttools==4.69.1",
    "kiwisolver==1.5.1",
    "packaging==26.4",
    "pyparsing==3.3.3",
]


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def fetch(cache):
    cache.mkdir(parents=True, exist_ok=True)
    if not (cache / "py" / PY).is_dir():
        run("uv", "python", "install", PY, "--install-dir", cache / "py", "--no-bin")
    if not (cache / "packages").is_dir():
        run(
            sys.executable,
            "-m",
            "pip",
            "install",
            "--only-binary=:all:",
            "--platform",
            "macosx_14_0_arm64",
            "--python-version",
            "3.12",
            "--target",
            cache / "packages",
            "--no-compile",
            *PACKAGES,
        )
    archive = cache / "jre.tgz"
    if not archive.exists():
        with urlopen(f"https://cdn.azul.com/zulu/bin/{JAVA}.tar.gz", timeout=180) as r:
            archive.write_bytes(r.read())
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        raise RuntimeError("JRE checksum mismatch")
    if not (cache / JAVA).is_dir():
        with tarfile.open(archive) as tar:
            tar.extractall(cache, filter="data")


PROJECT_FILES = (
    "README.md",
    "README.ja.md",
    "LICENSE",
    "THIRD_PARTY.md",
    "CITATION.cff",
)
DOC_FILES = ("LOCAL_MAC_JA.md", "VALIDATION_JA.md", "WINDOWS_JA.md")


def copy_project_files(destination):
    for name in PROJECT_FILES:
        shutil.copy2(ROOT / name, destination / name)
    (destination / "tools").mkdir()
    shutil.copy2(ROOT / "tools/example.py", destination / "tools/example.py")
    docs = destination / "docs"
    docs.mkdir()
    manuals = docs / "manual"
    manuals.mkdir()
    for lang in ("JA", "EN"):
        source = ROOT / "output/pdf" / f"ESPAR_User_Manual_{lang}.pdf"
        shutil.copy2(source, manuals / source.name)
    for name in DOC_FILES:
        shutil.copy2(ROOT / "docs" / name, docs / name)


def bundle(cache, dest):
    if dest.exists():
        raise FileExistsError(f"Choose a new --out directory: {dest}")
    fetch(cache)
    app = dest / "ESPAR.app"
    mac = app / "Contents/MacOS"
    res = app / "Contents/Resources"
    mac.mkdir(parents=True)
    res.mkdir()
    plist = dict(
        CFBundleIdentifier="org.espar.desktop",
        CFBundleName="ESPAR",
        CFBundleExecutable="ESPAR",
        CFBundlePackageType="APPL",
        CFBundleIconFile="ESPAR.icns",
        CFBundleDisplayName="ESPAR",
        CFBundleShortVersionString=VERSION.split(".dev")[0],
        CFBundleVersion="3",
        LSMinimumSystemVersion="14.0",
        NSHighResolutionCapable=True,
        CFBundleDevelopmentRegion="en",
        NSHumanReadableCopyright="Copyright © 2026 Koichiro Omasa (大政孝一朗)",
    )
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps(plist))
    target = mac / "ESPAR"
    if sys.platform == "darwin":
        run(
            "clang",
            "-arch",
            "arm64",
            "-mmacosx-version-min=14.0",
            "-Os",
            ROOT / "tools/launcher.c",
            "-o",
            target,
        )
    else:
        run(
            sys.executable,
            "-m",
            "ziglang",
            "cc",
            "-target",
            "aarch64-macos.14.0",
            "-Os",
            ROOT / "tools/launcher.c",
            "-o",
            target,
        )
    run(
        sys.executable,
        ROOT / "tools/icon.py",
        res / "ESPAR.icns",
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
    )
    py = res / "python"
    libs = py / "lib/python3.12/site-packages"
    shutil.copytree(
        cache / "py" / PY, py, symlinks=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    # pip --target creates console scripts with absolute build-machine shebangs.
    packages = cache / "packages"
    shutil.copytree(
        packages, libs, dirs_exist_ok=True, symlinks=True,
        ignore=lambda path, names: ["bin"] if Path(path) == packages else [],
    )
    shutil.copytree(cache / JAVA, res / "java", symlinks=True)
    (res / "runtime").mkdir()
    for name in ("Jmol.jar", "Jmol-sources.jar", "Bridge.class"):
        shutil.copy2(ROOT / "runtime" / name, res / "runtime" / name)
    pkg = libs / "espar"
    pkg.mkdir()
    for pattern in ("*.py", "*.qss", "*.java"):
        for file in (ROOT / "espar").glob(pattern):
            shutil.copy2(file, pkg / file.name)
    copy_project_files(res)
    for license_name in ("LGPL-2.1", "GPL-2", "LGPL-3", "GPL-3"):
        src = Path("/usr/share/common-licenses") / license_name
        if src.exists():
            shutil.copy2(src, res / license_name)
        else:
            identifier = {
                "LGPL-2.1": "LGPL-2.1-only",
                "GPL-2": "GPL-2.0-only",
                "LGPL-3": "LGPL-3.0-only",
                "GPL-3": "GPL-3.0-only",
            }[license_name]
            cached = cache / "licenses" / f"{identifier}.txt"
            if not cached.is_file():
                cached.parent.mkdir(exist_ok=True)
                with urlopen(
                    f"https://raw.githubusercontent.com/spdx/license-list-data/main/text/{identifier}.txt",
                    timeout=60,
                ) as f:
                    cached.write_bytes(f.read())
            shutil.copy2(cached, res / license_name)
    for path in (
        target,
        py / "bin/python3.12",
        res / "java/Contents/Home/bin/java",
        libs / "PySide6/Qt/plugins/platforms/libqcocoa.dylib",
    ):
        assert os.access(path, os.X_OK), path
    if sys.platform == "darwin":
        run("codesign", "--force", "--sign", "-", app)
        run("codesign", "--verify", app)
    else:
        run(cache / "rcodesign", "sign", "--shallow", app)
    copy_project_files(dest)
    archive = dest / f"ESPAR-{VERSION}-macos-arm64.zip"
    run(
        "zip",
        "-q",
        "-y",
        "-r",
        archive.name,
        "ESPAR.app",
        *PROJECT_FILES,
        "tools",
        "docs",
        cwd=dest,
    )
    run("unzip", "-tq", archive)
    print(archive)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--cache", type=Path, default=ROOT / "build/mac-cache")
    cli.add_argument("--out", type=Path, default=ROOT / "dist/mac")
    args = cli.parse_args()
    bundle(args.cache.resolve(), args.out.resolve())
