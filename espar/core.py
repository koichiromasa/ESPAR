import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import jmol
from .cube import Cube

KEYS = ("ESPint", "ESPext", "ESPAR")
LABELS = ("ESP Internal", "ESP External", "ESPAR")
UNITS = ("a.u.", "a.u.", "(a.u.)²")
SCHEMES = ("roygb", "roygb", "rwb")
HEADER = ("i-ESP", "e-ESP", "φintφex")
DEFAULT_AXIS = (-0.2, 0.2)


@dataclass(frozen=True)
class PlotSettings:
    xlim: tuple[float, float] = DEFAULT_AXIS
    ylim: tuple[float, float] = DEFAULT_AXIS
    size: int = 3900
    xtick: float | None = None
    ytick: float | None = None

    def __post_init__(self):
        for name, bounds, step in (
            ("X", self.xlim, self.xtick), ("Y", self.ylim, self.ytick)
        ):
            if (
                len(bounds) != 2
                or not np.isfinite(bounds).all()
                or bounds[0] >= bounds[1]
            ):
                raise ValueError(
                    f"{name} axis needs finite limits with minimum below maximum."
                )
            if not np.isfinite(bounds[1] - bounds[0]) or np.any(
                np.diff(np.linspace(*bounds, 41)) <= 0
            ):
                raise ValueError(f"{name} axis range cannot be divided into 40 bins.")
            if step is not None:
                width = float(bounds[1] - bounds[0])
                if not np.isfinite(step) or step <= 0:
                    raise ValueError(f"{name} tick step must be positive or Auto.")
                if width / step > 100.000001 or step > width * (1 + 1e-12):
                    raise ValueError(
                        f"{name} tick step must give 1–100 intervals. "
                        f"Use {width / 100:g} to {width:g} or Auto."
                    )
        if not isinstance(self.size, int) or not 256 <= self.size <= 8192:
            raise ValueError("Square plot size must be 256–8192 pixels.")

    @property
    def bins(self):
        return np.linspace(*self.xlim, 41), np.linspace(*self.ylim, 41)


@dataclass(frozen=True)
class Result:
    internal: np.ndarray
    external: np.ndarray
    inputs: tuple = ()
    xyz: np.ndarray | None = None
    faces: np.ndarray | None = None
    template: bytes | None = None
    source: str = "numeric"
    atoms: str | None = field(default=None, repr=False)
    product: np.ndarray = field(init=False)

    def __post_init__(self):
        a, b = map(
            lambda x: np.array(x, float, copy=True), (self.internal, self.external)
        )
        if a.ndim != 1 or not a.size or a.shape != b.shape:
            raise ValueError(
                "Both potential columns must have the same nonzero length."
            )
        if self.xyz is not None and self.xyz.shape != (len(a), 3):
            raise ValueError("The vertex count differs from the number of potentials.")
        with np.errstate(over="ignore", invalid="ignore"):
            p = a * b
        if not np.isfinite([a, b, p]).all():
            raise ValueError("Potentials and their products must be finite.")
        for name, values in zip(("internal", "external", "product"), (a, b, p)):
            values.setflags(write=False)
            object.__setattr__(self, name, values)

    @property
    def columns(self):
        return self.internal, self.external, self.product

    def stats(self, plot=PlotSettings()):
        n = len(self.product)
        neg = int((self.product < 0).sum())
        outside = int(
            (
                (self.internal < plot.xlim[0])
                | (self.internal > plot.xlim[1])
                | (self.external < plot.ylim[0])
                | (self.external > plot.ylim[1])
            ).sum()
        )
        return dict(
            vertices=n,
            Attractive=neg,
            Repulsive=n - neg,
            outside=outside,
            extrema={
                k: [float(x.min()), float(x.max())] for k, x in zip(KEYS, self.columns)
            },
        )

    def histogram(self, plot=PlotSettings()):
        return np.stack(
            [np.histogram(x, bins)[0] for x, bins in zip(self.columns[:2], plot.bins)],
            axis=1,
        )


def calculate(center, surrounding, *, advance=None):
    """Sample the two CUBEs, optionally reporting each completed intermediate step."""
    a = Cube.read(center)
    if advance:
        advance()
    b = Cube.read(surrounding)
    if advance:
        advance()
    try:
        xyz, faces, template = jmol.surface(a.atoms)
    except (ValueError, RuntimeError, OSError) as e:
        raise ValueError(f"{center}: {e}") from e
    if advance:
        advance()
    internal = a.sample(xyz)
    if advance:
        advance()
    return Result(
        internal,
        b.sample(xyz),
        (a.info, b.info),
        xyz,
        faces,
        template,
        "cube",
        atoms=a.atoms,
    )


def numeric_list(text):
    s = text.strip()
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1].strip()
    if not s or re.search(r"(^,|,$|,\s*,)", s):
        raise ValueError("Missing potential value.")
    a = np.array([float(x) for x in re.split(r"\s*,\s*|\s+", s)])
    if not np.isfinite(a).all():
        raise ValueError("Enter finite potential values.")
    return a


def read_numbers(path):
    path = Path(path)
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    info = ({"name": path.name, "sha256": hashlib.sha256(raw).hexdigest()},)
    try:
        if path.suffix.lower() == ".csv":
            rows = csv.reader(io.StringIO(text))
            names = tuple(cell.strip() for cell in next(rows))
            if names not in (HEADER, HEADER[:2], KEYS, KEYS[:2]):
                raise ValueError("Expected CSV columns i-ESP, e-ESP and optional φintφex.")
            data = np.array(list(rows), float)
            if data.ndim != 2 or data.shape[1] != len(names):
                raise ValueError("Missing CSV rows or columns.")
            values = data.T
        else:
            values = []
            for name in ("int_list", "ex_list", "overlap"):
                fields = re.findall(rf"(?m)^\s*{name}\s*=\s*(\[[^\]]*\])", text)
                if not fields and name == "overlap":
                    continue
                if len(fields) != 1:
                    raise ValueError(f"{name} must appear exactly once.")
                values.append(numeric_list(fields[0]))
        result = Result(values[0], values[1], info)
        if len(values) == 3 and (
            len(values[2]) != len(result.product)
            or not np.allclose(values[2], result.product, rtol=1e-12, atol=0)
        ):
            raise ValueError("The saved products differ from the recalculated values.")
        return result
    except (StopIteration, ValueError) as e:
        raise ValueError(f"{path} — Could not read potential values. {e}") from e


def csv_text(result):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(zip(*result.columns))
    return stream.getvalue()


def txt_text(result):
    a, b, p = [x.tolist() for x in result.columns]
    return (
        f"overlap_max = {max(p)}\noverlap_min = {min(p)}\n\n"
        f"overlap = {p}\n\nint_list = {a}\n\nex_list = {b}\n"
    )
