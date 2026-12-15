"""Import a saved grid, compute a pair of quantized maps, or prepare an export."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np

from . import jmol
from . import jvxl_codec as codec
from .core import KEYS, SCHEMES, Result


@dataclass(frozen=True)
class SingleMap:
    data: codec.Map
    slot: int
    inputs: tuple
    xyz: np.ndarray
    faces: np.ndarray
    source: str = "jvxl-single"

    def stats(self, plot=None):
        return dict(
            vertices=len(self.xyz),
            extrema={KEYS[self.slot]: [self.data.minimum, self.data.maximum]},
        )


def fields(result):
    if isinstance(result, SingleMap):
        return {result.slot: result.data.values}
    return dict(enumerate(result.columns))


def documents(result, limits):
    if result.xyz is None:
        return {}
    if isinstance(result, SingleMap):
        m = result.data
        return {result.slot: codec.recolor(m, limits[result.slot])}
    return {
        i: codec.dumps(result.template, v, SCHEMES[i], limits[i])
        for i, v in fields(result).items()
    }


def read_jvxl(first, second=None, slot=None):
    maps = []
    inputs = []
    for file in [first, second] if second else [first]:
        path = Path(file)
        raw = path.read_bytes()
        try:
            maps.append(codec.loads(raw))
        except Exception as e:
            raise ValueError(f"{path} — Could not read JVXL. {e}") from e
        inputs.append(dict(name=path.name, sha256=sha256(raw).hexdigest()))
    if second and (
        maps[0].geometry != maps[1].geometry or any(m.scheme != "roygb" for m in maps)
    ):
        raise ValueError(
            "The internal and external maps must use the same surface, order and palette."
        )
    clean = [codec.recolor(m, max(abs(m.red), abs(m.blue))) for m in maps]
    meshes = jmol.read_maps(clean)
    xyz, faces, _ = meshes[0]
    for m, (coords, triangles, values) in zip(maps, meshes):
        if not np.array_equal(xyz, coords) or not np.array_equal(faces, triangles):
            raise ValueError("JVXL vertices or faces differ.")
        if len(values) != len(m.values) or not np.allclose(
            values,
            m.values,
            atol=2e-6 * max(abs(m.minimum), abs(m.maximum), 0.01),
            rtol=0,
        ):
            raise ValueError("Jmol and Python decoded different values.")
    if second:
        return Result(
            maps[0].values,
            maps[1].values,
            tuple(inputs),
            xyz,
            faces,
            clean[0],
            "jvxl-pair",
        )
    m = maps[0]
    if slot is None:
        slot = 2 if m.scheme == "rwb" else 0
    if slot not in range(3) or SCHEMES[slot] != m.scheme:
        raise ValueError("The palette does not match the selected map type.")
    return SingleMap(m, slot, tuple(inputs), xyz, faces)
