import math
import struct
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont

from . import jmol
from .core import LABELS, UNITS, PlotSettings

# Use the system's Arial, with Matplotlib's bundled fallback if unavailable.
BAR_FONT = font_manager.findfont("Arial")

# Discrete colors from the shipped Jmol engine. The integration test checks every entry.
ROYGB = tuple(
    "#" + c
    for c in (
        "ff0000 ff2000 ff4000 ff6000 ff8000 ffa000 ffc000 ffe000 fff000 ffff00 f0f000 "
        "e0ff00 c0ff00 a0ff00 80ff00 60ff00 40ff00 20ff00 00ff00 00ff20 00ff40 00ff60 "
        "00ff80 00ffa0 00ffc0 00ffe0 00ffff 00e0ff 00c0ff 00a0ff 0080ff 0060ff 0040ff 0020ff 0000ff"
    ).split()
)
RWB = (
    tuple(f"#ff{i:02x}{i:02x}" for i in range(0, 240, 16))
    + ("#ffffff",)
    + tuple(f"#{i:02x}{i:02x}ff" for i in range(224, -1, -16))
)
# Interpolate the original RGB stops only for display. The odd length keeps zero exact.
def smooth(colors):
    stops = np.asarray([list(bytes.fromhex(c[1:])) for c in colors])
    pos = np.linspace(0, len(stops) - 1, 513)
    rgb = np.stack([np.interp(pos, np.arange(len(stops)), c) for c in stops.T], axis=1)
    return tuple("#" + bytes(row).hex() for row in np.rint(rgb).astype("uint8"))


ESP_COLORS = smooth(ROYGB)
PALETTES = (ESP_COLORS, ESP_COLORS, smooth(RWB))
_DISPLAY = {
    b'colorScheme="' + name + b'"':
        b'colorScheme="' + "".join("[x" + c[1:] + "]" for c in colors).encode("ascii") + b'"'
    for name, colors in ((b"roygb", ESP_COLORS), (b"rwb", PALETTES[2]))
}


def display_map(doc):
    # Only the private Jmol rendering copy changes. Keep portable JVXL and values intact.
    for key, replacement in _DISPLAY.items():
        if key in doc:
            return doc.replace(key, replacement, 1)
    raise ValueError("Unknown surface color scheme.")


def stage_render(folder, docs, result):
    jmol.stage(folder, (display_map(doc) for doc in docs), getattr(result, "atoms", None))

STRUCTURES = ("off", "stick", "ball-and-stick")
TRANSPARENCIES = tuple(i * 12.5 for i in range(9))


@dataclass(frozen=True)
class Settings:
    limits: tuple = (0.02, 0.02, 0.005)
    angles: tuple = (0.0, 0.0, 0.0)
    zoom: float = 100.0
    size: int = 3000
    bar: bool = True
    scales: bool = False
    plot: PlotSettings = PlotSettings()
    structure: str = "off"
    transparency: float = 62.5

    def __post_init__(self):
        if self.structure not in STRUCTURES or self.transparency not in TRANSPARENCIES:
            raise ValueError(
                "Select a structure style and a transparency from 0 to 100% in 12.5% steps."
            )
        if len(self.limits) != 3 or any(
            not math.isfinite(x) or x <= 0 for x in self.limits
        ):
            raise ValueError("Enter a positive finite value for each color scale.")
        if (
            len(self.angles) != 3
            or not all(map(math.isfinite, self.angles))
            or not 5 <= self.zoom <= 1000
        ):
            raise ValueError("Invalid rotation or zoom.")
        if not 256 <= self.size <= 8192:
            raise ValueError("Map size must be 256–8192 pixels.")


def camera(result):
    center = (result.xyz.min(axis=0) + result.xyz.max(axis=0)) / 2
    radius = float(np.linalg.norm(result.xyz - center, axis=1).max() * 1.09)
    return center.tolist(), radius


def request(result, slot, settings, *, viewport=None):
    center, radius = camera(result)
    style = STRUCTURES.index(settings.structure)
    if style and not getattr(result, "atoms", None):
        raise ValueError(
            "Molecular structure requires the original pair of CUBE files."
        )
    args = [
        slot,
        settings.size if viewport is None else viewport[0],
        *center,
        radius,
        *settings.angles,
        settings.zoom,
        style,
        TRANSPARENCIES.index(settings.transparency) if style else 0,
    ]
    if viewport is not None:
        args.append(viewport[1])
    return (" ".join(map(str, args)) + "\n").encode("ascii")


def render(result, docs, settings):
    with TemporaryDirectory() as tmp:
        stage_render(tmp, docs.values(), result)
        # Jmol carries molecular shading noise across frames. Start each saved
        # image in the same state as a single export, regardless of map order.
        for slot, i in enumerate(docs):
            frame = jmol.execute(tmp, "render", data=request(result, slot, settings))
            length = struct.unpack_from(">I", frame)[0]
            if len(frame) != length + 4:
                raise ValueError("Incomplete Jmol image.")
            img = Image.open(BytesIO(frame[4:])).convert("RGB")
            if img.size != (settings.size, settings.size) or all(
                lo == 255 for lo, _ in img.getextrema()
            ):
                raise ValueError("The map is blank. Adjust zoom or orientation.")
            img.info.clear()
            yield i, img


def bar_image(slot, limit, width):
    height = round(width * 0.183)
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    colors = PALETTES[slot]
    x0, x1 = round(0.105 * width), round(0.895 * width)
    y0, y1 = round(0.065 * width), round(0.099 * width)
    # Map pixel centers to palette bins, even when the bar is narrower than the palette.
    for x in range(x0, x1):
        index = ((2 * (x - x0) + 1) * len(colors)) // (2 * (x1 - x0))
        draw.line((x, y0, x, y1), fill=colors[index])
    title = ImageFont.truetype(BAR_FONT, round(width * 0.032))
    draw.text(
        (width // 2, round(width * 0.029)),
        f"{LABELS[slot]}  ({UNITS[slot]})" if slot != 2 else "ESPAR  (a.u.)²",
        fill="#162938",
        anchor="mm",
        font=title,
    )
    labels = [
        "0" if j == 0 else f"{limit * j / 2:+.6g}".replace("-", "−")
        for j in (-2, -1, 0, 1, 2)
    ]
    sz = round(0.026 * width)
    while sz > 5:
        font = ImageFont.truetype(BAR_FONT, sz)
        if max(font.getlength(s) for s in labels) < width * 0.19:
            break
        sz -= 1
    for j, label in enumerate(labels):
        x = x0 + round((x1 - x0) * j / 4)
        draw.line(
            (x, y1 + 1, x, y1 + round(0.009 * width)),
            fill="#334956",
            width=max(1, width // 950),
        )
        draw.text(
            (x, round(width * 0.135)), label, font=font, fill="#162938", anchor="mm"
        )
    return img


def with_bar(img, bar):
    out = Image.new("RGB", (img.width, img.height + bar.height), "white")
    out.paste(img)
    out.paste(bar, (0, img.height))
    return out
