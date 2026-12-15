"""Local JVXL XML 2.2/2.3 progressive grid surfaces, base90f2 precision colors."""

import math
import re
from dataclasses import dataclass
from itertools import groupby
from xml.etree import ElementTree as ET

import numpy as np

MAX_CHARS = 16_000_000
_ESCAPE = {"<": ";", "&": "%"}
_RUN = re.compile(r"~([;%]?)([0-9]{1,8}) ")


def compress(raw):
    parts = []
    for c, group in groupby(raw):
        count = sum(1 for _ in group)
        if c in _ESCAPE:
            parts.append(f"~{_ESCAPE[c]}{count - 1} ")
        elif c == "~" or c in '\r\n"':
            raise ValueError("Reserved JVXL character.")
        elif count >= 5 and c not in " \t":
            parts.append(f"{c}~{count - 1} ")
        else:
            parts.append(c * count)
    return "".join(parts)


def decompress(data, limit=MAX_CHARS):
    limit = min(limit, MAX_CHARS)
    out = []
    i = total = 0
    while i < len(data):
        c = data[i]
        count = 1
        if c == "~":
            match = _RUN.match(data, i)
            if not match:
                raise ValueError(f"Invalid JVXL compressed data ({i})")
            escaped, n = match.groups()
            i = match.end()
            count = int(n)
            if escaped:
                c = chr(ord(escaped) + 1)
                count += 1
            elif not out or not count:
                raise ValueError("Invalid JVXL repetition.")
            else:
                c = out[-1][-1]
        else:
            i += 1
        total += count
        if total > limit:
            raise ValueError("Decompressed JVXL exceeds the size limit.")
        out.append(c * count)
    return "".join(out)


def encode(values, minimum, maximum):
    """Return uncompressed high digits, then low digits. '!' stands for backslash."""
    a = np.asarray(values, float)
    if (
        a.ndim != 1
        or not a.size
        or not np.isfinite(a).all()
        or not np.isfinite([minimum, maximum]).all()
        or minimum > maximum
    ):
        raise ValueError("Invalid JVXL potential column or range.")
    if minimum == maximum:
        if np.any(a != minimum):
            raise ValueError("Constant values do not match the specified range.")
        q = np.full(len(a), 4050)
    else:
        fraction = np.clip((a - minimum) / (maximum - minimum), 0.0, 1.0)
        q = np.minimum((fraction * 8100).astype(int), 8099)
    return (
        (np.concatenate([q // 90, q % 90]) + 35)
        .astype(np.uint8)
        .tobytes()
        .decode("ascii")
        .replace(chr(92), "!")
    )


def decode(raw, minimum, maximum):
    if (
        not raw
        or len(raw) % 2
        or not np.isfinite([minimum, maximum]).all()
        or minimum > maximum
    ):
        raise ValueError("Invalid base90f2 length or range.")
    v = (
        np.frombuffer(raw.replace("!", chr(92)).encode("ascii"), np.uint8).astype(int)
        - 35
    )
    if (v < 0).any() or (v >= 90).any():
        raise ValueError("Invalid base90f2 character or missing value.")
    high, low = np.split(v, 2)
    return minimum + (90 * high + low + 0.5) * ((maximum - minimum) / 8100)


def _parse(doc):
    if len(doc) > MAX_CHARS or b"<!" in doc or b"\x00" in doc:
        raise ValueError("Invalid JVXL XML format or size.")
    root = ET.fromstring(doc)
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]
    if (
        root.tag != "jvxl"
        or root.get("version") not in ("2.2", "2.3")
        or len(root.findall(".//jvxlSurface")) != 1
    ):
        raise ValueError("Choose a single surface in JVXL 2.2 or 2.3 format.")
    for tag in ("jvxlSurfaceInfo", "jvxlEdgeData", "jvxlVolumeData", "jvxlSurfaceData"):
        if len(root.findall(".//" + tag)) != 1:
            raise ValueError(f"Missing JVXL element {tag}.")
    return root


def _geometry(root):
    volume = root.find("jvxlVolumeData")
    info = root.find(".//jvxlSurfaceInfo")
    edge = root.find(".//jvxlEdgeData")
    vectors = list(volume)
    if (
        len(vectors) != 3
        or edge.get("encoding") != "base90f1"
        or edge.get("bsEncoding") != "base90+35c"
    ):
        raise ValueError("Unsupported JVXL surface.")
    counts = tuple(int(v.get("count")) for v in vectors)
    if min(counts) < 2 or math.prod(counts) > 100_000_000:
        raise ValueError("Invalid JVXL grid size.")
    return (
        volume.get("origin"),
        tuple((v.get("type"), v.get("vector")) for v in vectors),
        counts,
        info.get("cutoff"),
        info.get("isXLowToHigh"),
        edge.get("isXLowToHigh"),
        decompress(edge.attrib["data"]),
        (edge.text or "").strip(),
    )


@dataclass(frozen=True)
class Map:
    geometry: tuple
    values: np.ndarray
    scheme: str
    red: float
    blue: float
    minimum: float
    maximum: float
    doc: bytes


def loads(doc):
    root = _parse(doc)
    info = root.find(".//jvxlSurfaceInfo").attrib
    color = root.find(".//jvxlColorData")
    if (
        color is None
        or color.get("encoding") != "base90f2"
        or len(root.findall(".//jvxlColorData")) != 1
    ):
        raise ValueError("Expected base90f2 color data.")
    n = int(color.attrib["count"])
    raw = decompress(color.attrib["data"], 2 * n + 128).strip()
    if (
        n < 1
        or len(raw) != 2 * n
        or int(info["nBytesUncompressedColorData"]) != len(raw)
    ):
        raise ValueError("The vertex count differs from the length of the color data.")
    geom = _geometry(root)
    if len(geom[-2]) != n:
        raise ValueError("Surface edge count differs from the number of color values.")
    lo, hi = float(info["dataMinimum"]), float(info["dataMaximum"])
    red, blue = float(info["valueMappedToRed"]), float(info["valueMappedToBlue"])
    if (
        not np.isfinite([red, blue]).all()
        or red >= blue
        or info["colorScheme"] not in ("roygb", "rwb")
    ):
        raise ValueError("Unsupported JVXL color scheme.")
    decoded = decode(raw, lo, hi)
    if info.get("esparZeroConstant") == "true":
        if (lo, hi) != (-1e-30, 1e-30) or np.max(np.abs(decoded)) > 2e-34:
            raise ValueError("Invalid constant zero field.")
        lo = hi = 0.0
        decoded.fill(0.0)
    return Map(geom, decoded, info["colorScheme"], red, blue, lo, hi, doc)


def dumps(template, values, scheme, limit):
    return _serialize(template, values, scheme, limit, None)


def recolor(saved, limit):
    return _serialize(saved.doc, saved.values, saved.scheme, limit, saved)


def _serialize(template, values, scheme, limit, saved):
    if scheme not in ("roygb", "rwb") or not math.isfinite(limit) or limit <= 0:
        raise ValueError("Specify a color scheme and a positive finite display range.")
    root = _parse(template)
    geom = _geometry(root)
    if len(values) != len(geom[-2]):
        raise ValueError(
            "The number of color values differs from the surface vertex count."
        )
    # Rebuild from the volume/edge description. Do not inherit scripts, input paths or titles.
    surface = root.find(".//jvxlSurface")
    info = surface.find("jvxlSurfaceInfo")
    data = surface.find("jvxlSurfaceData")
    edge = data.find("jvxlEdgeData")
    surface[:] = [info, ET.Element("jvxlIsosurfaceState"), data]
    data[:] = [edge]
    surface.set("type", "mapped isosurface")
    root.find("jvxlFileTitle").text = "\nESPAR molecular surface\n"
    lo, hi = float(np.min(values)), float(np.max(values))
    n = len(values)
    if saved is not None:
        lo, hi = saved.minimum, saved.maximum
    raw = encode(values, lo, hi)
    red, blue = str(-float(limit)), str(float(limit))
    # Jmol treats 0..0 as -1..1. Use a symmetric, sub-display-width encoding interval.
    info.attrib.pop("esparZeroConstant", None)
    if lo == hi == 0:
        lo, hi = -1e-30, 1e-30
        info.set("esparZeroConstant", "true")
    info.attrib.pop("approximateCompressionRatio", None)
    nc = 2 * n
    sz = (
        int(info.get("nSurfaceInts", "0"))
        + int(info.get("nBytesUncompressedEdgeData", "0"))
        + nc
        + 1
    )
    info.attrib.update(
        nBytesData=str(sz),
        nBytesUncompressedColorData=str(nc),
        colorMapped="true",
        precisionColor="true",
        colorScheme=scheme,
        dataMinimum=str(lo),
        dataMaximum=str(hi),
        valueMappedToRed=red,
        valueMappedToBlue=blue,
    )
    surface[1].text = f'\n  color isosurface "{scheme}" range {red} {blue};\n'
    ET.SubElement(
        data,
        "jvxlColorData",
        count=str(n),
        encoding="base90f2",
        min=red,
        max=blue,
        data=compress(raw),
    )
    root.set("xmlns", "http://jmol.org/jvxl_schema")
    ET.indent(root, space="")
    # Jmol 13 scans attributes literally, including '>' in the base90 streams.
    return (
        b'<?xml version="1.0"?>\n'
        + ET.tostring(root, encoding="utf-8", short_empty_elements=False).replace(
            b"&gt;", b">"
        )
        + b"\n"
    )
