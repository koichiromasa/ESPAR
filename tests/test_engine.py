import numpy as np
import pytest

from espar.core import Result, csv_text, numeric_list, read_numbers, txt_text
from espar.cube import BOHR, Cube
from espar.jvxl_codec import compress, decode, decompress, encode
from espar.render import PALETTES, ROYGB, Settings, bar_image


def analytic(path, bohr, origin, steps, n=15, sign=1):
    """A linear function on a displaced affine grid with one carbon atom."""
    unit = BOHR if bohr else 1
    rows = [
        "Electrostatic potential",
        "synthetic",
        "1 " + " ".join(map(str, origin / unit)) + " 1",
    ]
    rows.extend(
        f"{n if bohr else -n} " + " ".join(map(str, row / unit)) for row in steps
    )
    rows.append("6 6 0 0 0")
    xyz = origin + np.indices((n,) * 3).reshape(3, -1).T @ steps
    v = (xyz @ np.array([0.021, -0.008, 0.013]) + 0.006) * sign
    rows.extend(" ".join(map(str, v[i : i + 6])) for i in range(0, len(v), 6))
    path.write_text("\n".join(rows) + "\n")
    return path


def test_interpolate(tmp_path):
    for bohr, origin in [(True, [-2, -2, -2]), (False, [-3, -2.4, -1.8])]:
        steps = np.array([[0.4, 0.02, -0.04], [0.01, 0.41, 0.01], [0, 0.02, 0.4]])
        cube = Cube.read(
            analytic(tmp_path / "grid.cube", bohr, np.array(origin), steps)
        )
        points = np.array(
            [origin, [0.22, 0.3, 1.1], origin + np.sum(steps * 14, axis=0)]
        )
        np.testing.assert_allclose(
            cube.sample(points), points @ [0.021, -0.008, 0.013] + 0.006, atol=1e-14
        )
        with pytest.raises(ValueError, match="outside"):
            cube.sample([[10, 12, 12]])


@pytest.mark.parametrize(
    "before,after",
    [
        ("potential", "density"),
        ("1 0.0", "-1 0.0"),
        ("6 6", "0 6"),
        ("6 6", "6 nan"),
        ("synthetic", "synthetic\nBAD"),
    ],
)
def test_invalid_cube(tmp_path, before, after):
    p = analytic(tmp_path / "bad.cube", False, np.zeros(3), np.eye(3))
    text = p.read_text(encoding="utf-8")
    assert before in text
    p.write_text(text.replace(before, after, 1))
    with pytest.raises(ValueError):
        Cube.read(p)


def test_values(tmp_path):
    r = Result(numeric_list("[-1e-3, 0\n .4 ]"), [0.01, 0.05, 0.01])
    assert (r.stats()["Attractive"], r.stats()["Repulsive"], r.stats()["outside"]) == (
        1,
        2,
        1,
    )
    for suffix, formatter in [("txt", txt_text), ("csv", csv_text)]:
        p = tmp_path / ("check." + suffix)
        p.write_text(formatter(r), encoding="utf-8")
        np.testing.assert_array_equal(read_numbers(p).columns, r.columns)
        p.write_text(formatter(r).replace("-1e-05", "0.31"), encoding="utf-8")
        with pytest.raises(ValueError):
            read_numbers(p)


@pytest.mark.parametrize("s", ["[]", "[1,,2]", "1 foo 3", "nan", "inf", "1,", "3 4]"])
def test_bad_numbers(s):
    with pytest.raises(ValueError):
        numeric_list(s)


def test_misaligned():
    for a, b in (([], []), ([1], [1, 2]), ([0], [np.inf])):
        with pytest.raises(ValueError):
            Result(a, b)
    with pytest.raises(ValueError):
        Result([1], [2], xyz=np.zeros((2, 3)))


def test_coder():
    raw = encode([0.1, 0.2, 0.3, 0.4, 0.5], 0, 1)
    assert raw == ",5>GP#####" and compress(raw) == ",5>GP#~4 "
    assert compress("<<&!!") == "~;1 ~%0 !!"
    raw = encode(np.arange(8100) + 0.5, 0, 8100)
    assert "!" in raw and chr(92) not in raw
    assert decompress(compress(raw)) == raw
    np.testing.assert_allclose(decode(raw, 0, 8100), np.arange(8100) + 0.5)
    for a in (np.zeros(8), np.full(9, -0.42), np.linspace(-0.2, 0.3, 5000)):
        b = decode(encode(a, a.min(), a.max()), a.min(), a.max())
        assert np.max(abs(a - b)) <= np.ptp(a) / 16200 + 1e-15
    with pytest.raises(ValueError):
        encode([np.nan], 0, 1)
    for s in ("#~9", "~3 ", "#~40000000 ", "#~;xyz "):
        with pytest.raises(ValueError):
            decompress(s)


def test_scale():
    for x in (0, -2, np.inf, np.nan):
        with pytest.raises(ValueError):
            Settings(limits=(x, 0.02, 0.005))
    for slot, colors in enumerate(PALETTES):
        bar = bar_image(slot, 0.0025, 1000)
        for i in range(5):
            rgb = bar.getpixel((min(894, 105 + round(790 * i / 4)), 80))
            assert (
                bytes(rgb).hex()
                == colors[min(len(colors) - 1, len(colors) * i // 4)][1:]
            )
    assert PALETTES[2][256] == "#ffffff"
    assert PALETTES[0][256] == ROYGB[len(ROYGB) // 2]
    for colors in PALETTES:
        assert len(colors) == 513
        assert (colors[0], colors[-1]) == ("#ff0000", "#0000ff")
        rgb = np.array([list(bytes.fromhex(c[1:])) for c in colors])
        assert np.max(np.abs(np.diff(rgb, axis=0))) <= 3
    for width in (256, 449, 1200, 3000):
        bar = np.array(bar_image(0, .02, width))
        line = bar[round(.08*width), round(.105*width):round(.895*width)]
        assert np.abs(np.diff(line.astype(int), axis=0)).max() <= 8


def test_trailing_cube_data(tmp_path):
    p = analytic(tmp_path / "bad.cube", False, np.zeros(3), np.eye(3))
    with p.open("a") as f:
        f.write("junk")
    with pytest.raises(ValueError):
        Cube.read(p)


def test_cube_reports_header_not_filename(tmp_path):
    from espar.cube import calculation_label

    path = analytic(tmp_path / "HF_central.cube", False, np.zeros(3), np.eye(3))
    assert Cube.read(path).info["calculation"]["method"] is None
    text = path.read_text(encoding="utf-8").replace("synthetic", "synthetic pbe0/6-31+g(d,p) potential=scf")
    path.write_text(text)
    level = Cube.read(path).info["calculation"]
    assert level == dict(method="PBE0", basis="6-31+G(d,p)", potential="SCF")
    assert "PBE0/6-31+G(d,p)" in calculation_label(level)
    path.write_text(text.replace("pbe0/6-31+g(d,p)", ""))
    level = Cube.read(path).info["calculation"]
    assert level == dict(method=None, basis=None, potential="SCF")
    assert "unknown" in calculation_label(level)


def test_replot_and_export_extrema_without_java(tmp_path, monkeypatch):
    import json

    from espar import jmol
    from espar.core import PlotSettings
    from espar.export import export

    monkeypatch.setattr(jmol, "command", lambda: pytest.fail("unexpected Java call"))
    p = tmp_path / "values.csv"
    p.write_text("\ufeffi-ESP, e-ESP, φintφex\n-0.25,0.4,-0.1\n0.5,0.25,0.125\n", encoding="utf-8")
    result = read_numbers(p)
    cfg = Settings(plot=PlotSettings(xtick=0.05, ytick=0.1, size=512))
    folder = export(result, tmp_path, "table", cfg)
    summary = next(folder.glob("*_extrema.txt")).read_text(encoding="utf-8")
    assert "ESP Internal\ta.u.\t-0.25\t0.5" in summary
    assert "ESP External\ta.u.\t0.25\t0.4" in summary
    assert "ESPAR\t(a.u.)²\t-0.1\t0.125" in summary
    info = json.loads(next(folder.glob("*.json")).read_text(encoding="utf-8"))
    assert info["statistics"]["outside"] == 2
    assert info["settings"]["plot"]["xtick"] == 0.05
    assert info["settings"]["plot"]["ytick"] == 0.1
    assert next(folder.glob("*_ESPAR_plot.png")).stat().st_size > 0
    p.write_text("ESPint,ESPext\n-0.25,0.4\n0.5,0.25\n")
    np.testing.assert_array_equal(read_numbers(p).columns, result.columns)


def test_portable_output_name(tmp_path):
    from espar.export import export

    folder = export(Result([.01], [-.02]), tmp_path, '試験 ?*<>"|', only="extrema")
    assert folder.name.endswith("試験 ______")
    assert next(folder.glob("*_extrema.txt")).is_file()
