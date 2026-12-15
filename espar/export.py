import csv
import json
import platform
import re
import subprocess
import tempfile
from dataclasses import asdict
from datetime import date
from importlib.metadata import version
from pathlib import Path

from . import __version__, jmol
from .core import KEYS, LABELS, SCHEMES, UNITS, Result, csv_text, txt_text
from .cube import calculation_label
from .maps import documents, fields
from .plot import FONT, plot_png
from .render import PALETTES, Settings, bar_image, camera, render, with_bar


def metadata(result, settings):
    meta = dict(
        version=__version__,
        python=platform.python_version(),
        source=result.source,
        inputs=result.inputs,
        software={
            p: version(p)
            for p in (
                "numpy",
                "pillow",
                "matplotlib",
                "seaborn",
                "pandas",
                "PySide6-Essentials",
            )
        },
        settings=asdict(settings),
        statistics=result.stats(settings.plot),
        font=FONT,
        approximate=result.source.startswith("jvxl"),
    )
    if settings.structure == "off":
        meta["settings"]["transparency"] = 0.0
    if result.xyz is not None:
        java = subprocess.run(
            [jmol.command()[0], "-version"],
            capture_output=True,
            text=True,
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=10,
            check=True,
        )
        center, radius = camera(result)
        meta.update(
            java=java.stderr.splitlines()[0],
            Jmol=jmol.JMOL,
            surface="vdW 100%, Babel" if result.source == "cube" else "JVXL",
            center_A=center,
            radius_A=radius,
            projection="orthographic",
            lighting="Jmol default",
            background="white",
            rotation="x, y, z (degrees)",
            maps={},
        )
        for i, v in fields(result).items():
            lim = settings.limits[i]
            meta["maps"][KEYS[i]] = dict(
                unit=UNITS[i],
                scheme=SCHEMES[i],
                display_colors=len(PALETTES[i]),
                range=[-lim, lim],
                below=int((v < -lim).sum()),
                above=int((v > lim).sum()),
            )
    return meta


def choices(result):
    items = {}
    if result.xyz is not None:
        for i in fields(result):
            key = KEYS[i]
            items.update(
                {
                    key + ".png": "_" + key + ".png",
                    key + ".jvxl": "_" + key + ".jvxl",
                    key + "_scale.png": "_" + key + "_scale.png",
                }
            )
        items["vertices.csv"] = "_vertices.csv"
    if isinstance(result, Result):
        items.update({"plot": "_ESPAR_plot.png", "csv": ".csv", "txt": ".txt"})
    items["extrema"] = "_extrema.txt"
    return items


def extrema_text(result):
    """Report the full data range independently of axis and color limits."""
    stats = result.stats()
    lines = [
        "ESPAR  |  Minimum and maximum over all vertices",
        f"Vertices\t{stats['vertices']}",
        f"Source\t{result.source}",
    ]
    if result.source.startswith("jvxl"):
        lines.append("JVXL values are approximate. Single maps use stored data bounds.")
    if result.source == "cube":
        for role, item in zip(("Internal", "External"), result.inputs):
            lines.append(f"{role} CUBE header\t{calculation_label(item['calculation'])}")
    lines.extend(["", "Quantity\tUnit\tMinimum\tMaximum"])
    for i in fields(result):
        low, high = stats["extrema"][KEYS[i]]
        lines.append(f"{LABELS[i]}\t{UNITS[i]}\t{low}\t{high}")
    return "\n".join(lines) + "\n"


def export(result, folder, name, settings=Settings(), only=None):
    if settings.structure != "off" and not getattr(result, "atoms", None):
        raise ValueError(
            "Molecular structure requires the original pair of CUBE files."
        )
    name = re.sub(r'[/\\:*?"<>|\x00-\x1f]', "_", name).strip(". ")
    if not name or len(name.encode()) > 160:
        raise ValueError("Enter a name between 1 and 160 bytes long.")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    prefix = f"{date.today():%Y%m%d}_{name}"
    options = choices(result)
    selected = (
        {only}
        if only
        else {k for k in options if settings.scales or not k.endswith("_scale.png")}
    )
    if not selected.issubset(options):
        raise ValueError("The selected output is unavailable for this input.")
    with tempfile.TemporaryDirectory(dir=folder, prefix=".espar-") as td:
        stage = Path(td)

        def path(key):
            return stage / (prefix + options[key])

        if "csv" in selected:
            path("csv").write_text(csv_text(result), encoding="utf-8")
        if "txt" in selected:
            path("txt").write_text(txt_text(result), encoding="utf-8")
        if "extrema" in selected:
            path("extrema").write_text(extrema_text(result), encoding="utf-8")
        if "plot" in selected:
            path("plot").write_bytes(plot_png(result, settings=settings.plot))
        if "vertices.csv" in selected:
            with path("vertices.csv").open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(
                    [
                        "vertex_1based",
                        "x_A",
                        "y_A",
                        "z_A",
                        *(KEYS[i] for i in fields(result)),
                    ]
                )
                writer.writerows(
                    zip(
                        range(1, len(result.xyz) + 1),
                        *result.xyz.T,
                        *fields(result).values(),
                    )
                )
        images = {}
        needs_maps = any(k.endswith((".jvxl", ".png")) for k in selected)
        docs = documents(result, settings.limits) if needs_maps else {}
        for i, doc in docs.items():
            k = KEYS[i]
            if k + ".jvxl" in selected:
                path(k + ".jvxl").write_bytes(doc)
            if k + ".png" in selected:
                images[i] = doc
            if k + "_scale.png" in selected:
                bar_image(i, settings.limits[i], settings.size).save(
                    path(k + "_scale.png"), dpi=(300, 300)
                )
        if images:
            for i, img in render(result, images, settings):
                if settings.bar:
                    img = with_bar(img, bar_image(i, settings.limits[i], settings.size))
                img.save(path(KEYS[i] + ".png"), dpi=(300, 300))
        meta = metadata(result, settings)
        meta["outputs"] = sorted(p.name for p in stage.iterdir())
        (stage / (prefix + "_run.json")).write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        # Reserve a fresh name, including when two exports finish simultaneously.
        index = 1
        while True:
            dest = folder / (prefix if index == 1 else f"{prefix}_{index}")
            try:
                dest.mkdir()
                break
            except FileExistsError:
                index += 1
        for file in stage.iterdir():
            file.rename(dest / file.name)
    return dest
