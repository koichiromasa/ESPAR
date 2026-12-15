"""Make a small, synthetic pair of ESP grids for a local smoke test."""

import argparse
from pathlib import Path

import numpy as np

# Illustrative point charges in e, positions in bohr. No experimental input.
CENTER = (
    (8, -0.76, 0.0, 0.0, 0.0),
    (1, 0.38, -1.43, -1.11, 0.0),
    (1, 0.38, 1.43, -1.11, 0.0),
)
SURROUNDINGS = (
    (8, -0.76, -4.6, -3.6, 0.6),
    (1, 0.38, -6.03, -4.71, 0.6),
    (1, 0.38, -3.17, -4.71, 0.6),
    (8, -0.76, -0.8, 5.6, 0.7),
    (1, 0.38, -0.8, 3.79, 0.7),
    (1, 0.38, 0.95, 6.06, 0.7),
    (8, -0.76, 5.9, -2.8, 1.4),
    (1, 0.38, 4.4, -1.8, 1.4),
    (1, 0.38, 7.26, -1.61, 1.4),
)


def write_grid(path, sites):
    axis = np.linspace(-8, 8, 41)
    x, y, z = np.ix_(axis, axis, axis)
    potential = np.zeros((axis.size,) * 3)
    for _, q, a, b, c in sites:
        # Soften the singularity inside each atom for finite grid samples.
        potential += q / np.sqrt((x - a) ** 2 + (y - b) ** 2 + (z - c) ** 2 + 0.2**2)
    with path.open("x", encoding="ascii") as f:
        f.write("Synthetic electrostatic potential (a.u.)\nSoftened point charges\n")
        f.write(f"{len(sites)} -8 -8 -8\n41 0.4 0 0\n41 0 0.4 0\n41 0 0 0.4\n")
        for number, _, a, b, c in sites:
            f.write(f"{number} {number} {a} {b} {c}\n")
        for row in potential.reshape(-1, axis.size):
            for i in range(0, axis.size, 6):
                f.write(" ".join(f"{v:.8e}" for v in row[i : i + 6]) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path, help="New directory for the CUBE files")
    folder = cli.parse_args().directory
    folder.mkdir(parents=True, exist_ok=False)
    write_grid(folder / "center.cube", CENTER)
    write_grid(folder / "surroundings.cube", SURROUNDINGS)
