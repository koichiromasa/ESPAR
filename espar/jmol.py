"""Process boundary to the pinned Jmol API. Never submit user scripts or file paths."""

import hashlib
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

JMOL = "13.0.10"
DIGEST = "00ad2d600301cf40efb6cb78cd84afdb18592d47318111d389aba4c06237f377"
ROOT = Path(__file__).resolve().parents[1]


def windows_bundle(packages):
    """Locate the portable app from python/Lib/site-packages, independent of the CWD."""
    base = packages.parent.parent.parent
    if (packages == base / "python" / "Lib" / "site-packages"
            and (base / "ESPAR.exe").is_file() and (base / "BUILD.txt").is_file()):
        return base
    return None


# An embedded Python process may have a different environment snapshot from Win32.
# Both the GUI (including Help) and the diagnostic interpreter use the same layout.
_WINDOWS = windows_bundle(ROOT) if sys.platform == "win32" else None
RUNTIME = (_WINDOWS / "runtime" if _WINDOWS else
           Path(os.getenv("ESPAR_RUNTIME", ROOT / "runtime")).resolve())


def command(*args):
    jar = RUNTIME / "Jmol.jar"
    if _WINDOWS:
        java = str(_WINDOWS / "java" / "bin" / "java.exe")
        for file in (Path(java), RUNTIME / "Bridge.class", jar):
            if not file.is_file():
                raise RuntimeError(
                    f"Missing bundled file: {file.name}. Extract the entire ESPAR ZIP."
                )
    else:
        java = os.getenv("ESPAR_JAVA") or shutil.which("java")
    if not java or not (RUNTIME / "Bridge.class").is_file() or not jar.is_file():
        raise RuntimeError(
            "Check Java 11 or newer and Jmol. For initial setup, run python tools/setup_jmol.py."
        )
    if hashlib.sha256(jar.read_bytes()).hexdigest() != DIGEST:
        raise RuntimeError(f"Jmol {JMOL} SHA-256 mismatch. {jar}")
    return [
        java,
        "-Djava.awt.headless=true",
        "-Duser.language=en",
        "-Xmx1g",
        "-cp",
        os.pathsep.join(map(str, (RUNTIME, jar))),
        "Bridge",
        *args,
    ]


def execute(folder, *args, data=b""):
    result = subprocess.run(
        command(*args), cwd=folder, input=data, capture_output=True, timeout=180,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        raise RuntimeError(
            "Jmol failed.\n" + result.stderr.decode(errors="replace")[-900:]
        )
    return result.stdout


def mesh(file):
    data = file.read_bytes()
    n, t = struct.unpack_from(">ii", data)
    if n <= 0 or t <= 0 or len(data) != 8 + 16 * n + 12 * t:
        raise ValueError("Incomplete Jmol surface data.")
    x = np.frombuffer(data, ">f4", count=n * 4, offset=8).astype(float).reshape(n, 4)
    faces = np.frombuffer(data, ">i4", offset=8 + n * 16).astype(np.int32).reshape(t, 3)
    if not np.isfinite(x).all() or faces.min() < 0 or faces.max() >= n:
        raise ValueError("Invalid surface vertices or faces.")
    return x[:, :3], faces, x[:, 3]


def surface(atoms):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "atoms.cube").write_text(atoms, encoding="ascii")
        execute(tmp, "surface")
        xyz, faces, _ = mesh(root / "surface.bin")
        return xyz, faces, (root / "surface.jvxl").read_bytes()


def stage(tmp, maps, atoms=None):
    if atoms:
        (Path(tmp) / "atoms.cube").write_text(atoms, encoding="ascii")
    for index, doc in enumerate(maps):
        (Path(tmp) / f"map{index}.jvxl").write_bytes(doc)


def read_maps(maps):
    with TemporaryDirectory() as tmp:
        stage(tmp, maps)
        execute(tmp, "read", str(len(maps)))
        return [mesh(Path(tmp) / f"map{i}.bin") for i in range(len(maps))]
