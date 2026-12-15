"""Single-field Gaussian CUBE, in the input Cartesian coordinate system."""

import hashlib
import math
import re
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np

BOHR = 0.529177210903


def calculation_info(comments):
    """Read explicit annotations only. CUBE comments are free text."""
    text = " ".join(line.decode("utf-8", "replace").strip() for line in comments)
    level = re.search(
        r"(?<![\w./-])([A-Za-z][\w+-]*(?:\([A-Za-z0-9,]+\))?)\s*/\s*"
        r"((?:[346]-\d+\+{0,2}G(?:\([\w,+* -]+\)|\*{0,2})?"
        r"|STO-\d+G|(?:aug-)?cc-p[\w-]+|def2-?[\w-]+|LANL2DZ|SDD))"
        r"(?=$|[\s,;])",
        text,
        re.IGNORECASE,
    )
    potential = re.search(r"\bpotential\s*=\s*([\w+-]+)", text, re.IGNORECASE)
    if not potential:
        potential = re.search(
            r"electrostatic potential from (?:total )?([\w+-]+) density",
            text,
            re.IGNORECASE,
        )
    method = basis = None
    if level:
        method, basis = level.groups()
        method = method.upper()
        basis = re.sub(r"^([346]-\d+\+{0,2})g", r"\1G", basis, flags=re.I)
    return dict(
        method=method,
        basis=basis,
        potential=potential[1].upper() if potential else None,
    )


def calculation_label(info):
    level = f"{info['method']}/{info['basis']}" if info["method"] else "Level unknown"
    return level + (f"  ·  Potential={info['potential']}" if info["potential"] else "")


@dataclass(frozen=True)
class Cube:
    info: dict
    origin: np.ndarray
    steps: np.ndarray
    field: np.ndarray
    atoms: str

    @classmethod
    def read(cls, path):
        path = Path(path)
        raw = path.read_bytes()
        try:
            comments = raw.split(b"\n", 2)
            title = b" ".join(comments[:2]).decode("utf-8", "replace").lower()
            if re.search(
                r"\b(?:density|orbital|gradient|laplacian)\b", title
            ) and not re.search(r"potential|\besp\b", title):
                raise ValueError(
                    "This CUBE appears to contain a different quantity. Choose an electrostatic potential file."
                )
            buf = comments[2].replace(b"D", b"E").replace(b"d", b"e")
            head = buf.split(b"\n", 4)
            header = head[0].split()
            n = int(header[0])
            if (
                n <= 0
                or len(header) not in (4, 5)
                or (len(header) == 5 and int(header[4]) != 1)
            ):
                raise ValueError(
                    "Expected one potential field and a positive atom count."
                )
            grid = [row.split() for row in head[1:4]]
            counts = np.array([int(v[0]) for v in grid])
            if not (np.all(counts >= 2) or np.all(counts <= -2)):
                raise ValueError("Invalid grid dimensions or inconsistent unit signs.")
            shape = tuple(map(int, abs(counts)))
            factor = BOHR if counts[0] > 0 else 1.0
            origin = np.array(header[1:4], float) * factor
            steps = np.array([v[1:] for v in grid], float) * factor
            if (
                steps.shape != (3, 3)
                or not np.isfinite([origin, *steps]).all()
                or np.linalg.cond(steps) > 1e12
            ):
                raise ValueError("The grid transformation cannot be inverted.")
            rows = head[4].split(b"\n", n)
            if len(rows) != n + 1:
                raise ValueError("Missing atomic coordinates.")
            # Give Jmol only the validated geometry. User comments can contain scripts.
            atoms = ["ESPAR", "Geometry", f"{n} 0 0 0", "2 1 0 0", "2 0 1 0", "2 0 0 1"]
            for row in rows[:-1]:
                z, q, x, y, zp = row.split()
                number = int(z)
                coords = np.array([x, y, zp], float) * factor / BOHR
                if (
                    not 1 <= number <= 118
                    or not np.isfinite(coords).all()
                    or not math.isfinite(float(q))
                ):
                    raise ValueError("Invalid atomic number or coordinates.")
                atoms.append(f"{number} 0 " + " ".join(f"{v:.15g}" for v in coords))
            # Earlier NumPy versions otherwise accept a valid prefix followed by junk.
            with warnings.catch_warnings():
                warnings.simplefilter("error", DeprecationWarning)
                values = np.fromstring(rows[-1], float, sep=" ")
            if len(values) != math.prod(shape) or not np.isfinite(values).all():
                raise ValueError(
                    f"Incorrect grid value count or non-finite values ({len(values)} / {math.prod(shape)})"
                )
            info = dict(
                name=path.name,
                sha256=hashlib.sha256(raw).hexdigest(),
                calculation=calculation_info(comments[:2]),
                atoms=n,
                grid=shape,
                unit="bohr" if factor == BOHR else "Å",
                origin_A=origin.tolist(),
                steps_A=steps.tolist(),
            )
            return cls(
                info, origin, steps, values.reshape(shape), "\n".join(atoms) + "\n"
            )
        except (
            IndexError,
            ValueError,
            OverflowError,
            DeprecationWarning,
            np.linalg.LinAlgError,
        ) as e:
            raise ValueError(f"{path} — Could not read CUBE. {e}") from e

    def sample(self, xyz):
        # CUBE stores step vectors as rows. Each field has an independent affine transform.
        fractional = (np.asarray(xyz) - self.origin) @ np.linalg.inv(self.steps)
        limit = np.asarray(self.field.shape) - 1
        bad = np.flatnonzero(
            np.any(
                (fractional < -1e-8)
                | (fractional > limit + 1e-8)
                | ~np.isfinite(fractional),
                axis=1,
            )
        )
        if bad.size:
            raise ValueError(
                f"{self.info['name']}: {bad.size} vertices outside the grid. First vertex number {bad[0] + 1}. Check the coordinate frame and grid extent."
            )
        f = np.clip(fractional, 0, limit)
        base = np.minimum(f.astype(int), limit - 1)
        weight = f - base
        out = np.zeros(len(f))
        for d in np.ndindex(2, 2, 2):
            out += self.field[tuple((base + d).T)] * np.prod(
                np.where(d, weight, 1 - weight), axis=1
            )
        return out
