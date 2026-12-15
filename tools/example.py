"""Generate a synthetic ESP pair without reading research files."""

import argparse
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from espar.demo import CENTER, SURROUNDINGS, write_grid

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path, help="New directory for the CUBE files")
    folder = cli.parse_args().directory
    folder.mkdir(parents=True, exist_ok=False)
    write_grid(folder / "center.cube", CENTER)
    write_grid(folder / "surroundings.cube", SURROUNDINGS)
