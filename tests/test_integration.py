import os
from dataclasses import replace

import numpy as np
import pytest
from PIL import Image
from test_engine import analytic

from espar import jmol
from espar import jvxl_codec as codec
from espar.core import KEYS, calculate, read_numbers
from espar.export import Settings, export
from espar.maps import documents, read_jvxl
from espar.render import ROYGB, RWB, stage_render

pytestmark = pytest.mark.skipif(
    not (jmol.RUNTIME / "Bridge.class").exists(), reason="Run tools/setup_jmol.py"
)


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    d = tmp_path_factory.mktemp("synthetic")
    a = analytic(d / "internal.cube", True, np.full(3, -2.8), np.eye(3) * 0.4)
    b = analytic(d / "external.cube", False, np.full(3, -3.6), np.eye(3) * 0.5, sign=-1)
    r = calculate(a, b)
    assert r.stats()["Attractive"] == len(r.xyz)
    np.testing.assert_allclose(r.external, -r.internal, atol=1e-12)
    return r


def test_palette(tmp_path):
    packed = jmol.execute(tmp_path, "palette")
    for colors in (ROYGB, RWB):
        for c in colors:
            assert packed[:4] == bytes.fromhex("ff" + c[1:])
            packed = packed[4:]
        assert packed[:4] == bytes(4)
        packed = packed[4:]
    assert not packed


def test_two_grids_sample_the_exact_same_surface(tmp_path, monkeypatch):
    from espar.cube import Cube

    a = analytic(tmp_path / "a.cube", True, np.full(3, -2.8), np.eye(3) * 0.4)
    b = analytic(tmp_path / "b.cube", False, np.full(3, -3.6), np.eye(3) * 0.5)
    positions = []
    sample = Cube.sample

    def record(self, xyz):
        positions.append(xyz.copy())
        return sample(self, xyz)

    monkeypatch.setattr(Cube, "sample", record)
    result = calculate(a, b)
    assert len(positions) == 2
    for points in positions:
        np.testing.assert_array_equal(points, result.xyz)


def test_portable_paths_without_launcher_environment(tmp_path, monkeypatch):
    import runpy
    import shutil
    import sys
    from pathlib import Path

    base = tmp_path / "日本語 app"
    module = base / "python/Lib/site-packages/espar/jmol.py"
    module.parent.mkdir(parents=True)
    shutil.copyfile(jmol.__file__, module)
    (base / "ESPAR.exe").touch()
    (base / "BUILD.txt").touch()
    (base / "runtime").mkdir()
    for name in ("Bridge.class", "Jmol.jar"):
        shutil.copyfile(jmol.RUNTIME / name, base / "runtime" / name)
    java = base / "java/bin/java.exe"
    java.parent.mkdir(parents=True)
    java.touch()
    monkeypatch.delenv("ESPAR_RUNTIME", raising=False)
    monkeypatch.delenv("ESPAR_JAVA", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    portable = runpy.run_path(str(module))
    assert portable["RUNTIME"] == base.resolve() / "runtime"
    assert Path(portable["command"]()[0]) == java.resolve()
    assert portable["windows_bundle"](tmp_path) is None


def test_zoom_uses_full_preview_canvas(model, tmp_path):
    """A zoomed sphere must continue beyond the old central square on all maps."""
    import struct
    from io import BytesIO

    from espar.render import request

    settings = Settings(size=320, zoom=165)
    stage_render(tmp_path, documents(model, settings.limits).values(), model)
    shapes = [(640, 320), (320, 640), (320, 320)]
    packets = b"".join(
        request(model, i, settings, viewport=shape if shape[0] != shape[1] else None)
        for i in range(3) for shape in shapes
    )
    stream = BytesIO(jmol.execute(tmp_path, "render", data=packets))
    for _ in range(3):
        for w, h in shapes:
            length, = struct.unpack(">I", stream.read(4))
            image = Image.open(BytesIO(stream.read(length))).convert("RGB")
            assert image.size == (w, h)
            y, x = np.nonzero(np.any(np.asarray(image) < 250, axis=2))
            for axis, extent in ((x, w), (y, h)):
                if extent == 640:
                    assert 0 < axis.min() < 160 and 479 < axis.max() < 639
                else:
                    assert (axis.min(), axis.max()) == (0, 319)


def test_export_and_reload(model, tmp_path):
    s = Settings(angles=(15.0, 7.0, 2.0), size=512, scales=True)
    d = export(model, tmp_path, "test", s)
    e = export(model, tmp_path, "test", s, only="ESPAR.png")
    assert d != e

    def get(dest, k):
        return next(dest.glob("*_" + k))

    assert get(d, "ESPAR.png").read_bytes() == get(e, "ESPAR.png").read_bytes()
    for key in KEYS:
        with Image.open(get(d, key + ".png")) as im:
            assert im.size == (512, 606) and im.getextrema()[0][0] < 245
            scale = Image.open(get(d, key + "_scale.png"))
            assert im.crop((0, 512, 512, 606)).tobytes() == scale.tobytes()
    with Image.open(get(d, "ESPAR_plot.png")) as plot:
        assert plot.size == (3900, 3900)
        assert plot.info["dpi"][0] == pytest.approx(600, abs=0.01)
    assert np.array_equal(read_numbers(d / (d.name + ".txt")).product, model.product)
    assert "ESP Internal" in get(d, "extrema.txt").read_text(encoding="utf-8")
    summary = export(model, tmp_path, "test", s, only="extrema")
    assert get(d, "extrema.txt").read_bytes() == get(summary, "extrema.txt").read_bytes()
    paths = [get(d, k + ".jvxl") for k in KEYS]
    pair = read_jvxl(*paths[:2])
    single = read_jvxl(paths[2])
    summary = export(single, tmp_path, "single", only="extrema")
    text = get(summary, "extrema.txt").read_text(encoding="utf-8")
    assert "ESPAR\t(a.u.)²" in text and "ESP Internal" not in text
    assert "approximate" in text
    np.testing.assert_array_equal(pair.faces, model.faces)
    np.testing.assert_allclose(pair.xyz, model.xyz, atol=0.003)
    for x, y in zip(model.columns, [pair.internal, pair.external, single.data.values]):
        np.testing.assert_allclose(x, y, rtol=0, atol=np.ptp(x) / 16200 + 1e-13)
    docs = documents(model, s.limits)
    updated = documents(model, (0.02, 0.02, 0.01))
    assert docs[0] == updated[0] and docs[1] == updated[1] and docs[2] != updated[2]
    assert np.array_equal(codec.loads(docs[2]).values, codec.loads(updated[2]).values)
    assert codec.loads(updated[2]).blue == 0.01
    with pytest.raises(ValueError):
        codec.dumps(model.template, model.product[:-1], "rwb", 0.01)
    altered = docs[0].replace(b'origin="{', b'origin="{1', 1)
    target = tmp_path / "shifted.jvxl"
    target.write_bytes(altered)
    with pytest.raises(ValueError, match="surface"):
        read_jvxl(target, paths[1])
    no_bar = export(model, tmp_path, "test", replace(s, bar=False), only="ESPAR.png")
    assert Image.open(get(no_bar, "ESPAR.png")).size == (512, 512)


def test_gui(model):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from espar.gui import QApplication, Window

    app = QApplication.instance() or QApplication([])
    w = Window()
    w.loaded((model, None))
    assert w.outputs.findData("extrema") >= 0
    assert "Level unknown" in w.details.toPlainText()
    assert w.structure.isEnabled() and not w.transparency.isEnabled()
    w.structure.setCurrentIndex(1)
    w.transparency.setValue(6)
    w.turn(15.0, 23.0)
    w.zoom.setValue(133)
    w.switch(2)
    assert w.angles == (15.0, 23.0, 0.0) and w.settings().zoom == 133
    assert w.settings().structure == "stick"
    assert w.settings().transparency == 75 and w.transparency.isEnabled()
    assert w.alpha_label.text() == "75%"
    w.structure.setCurrentIndex(2)
    assert w.settings().structure == "ball-and-stick"
    w.bounds[0].setText("-0.01")
    w.plot_size.setValue(1821)
    w.tick_steps[0].setCurrentText("0.025")
    w.tick_steps[1].setEditText("0.045")
    assert (w.settings().plot.xtick, w.settings().plot.ytick) == (0.025, 0.045)
    assert w.settings().plot.xlim == (-0.01, 0.2) and w.settings().plot.size == 1821
    w.reset_plot()
    assert w.settings().plot == Settings().plot
    w.link.setChecked(False)
    w.limits[0].setText("0.003")
    w.edit_limit(0, "0.003")
    assert w.settings().limits == (0.003, 0.02, 0.005)
    w.link.setChecked(True)
    assert w.settings().limits == (0.003, 0.003, 0.005)
    assert w.timer.isActive()
    w.close()
    app.processEvents()
    assert not w.timer.isActive() and w.preview.process is None


def test_uniform_surface(model):
    docs = [
        codec.dumps(model.template, np.full(len(model.xyz), x), "rwb", 0.005)
        for x in (0.0, 0.24, -0.22)
    ]
    for doc, (_, _, actual), value in zip(
        docs, jmol.read_maps(docs), (0.0, 0.24, -0.22)
    ):
        field = codec.loads(doc)
        assert field.minimum == field.maximum == value
        assert np.all(field.values == value)
        np.testing.assert_allclose(actual, value, atol=5e-8)


def test_structure_switches_share_one_camera(model, tmp_path):
    """Exercise the persistent renderer including hiding and restoring a map."""
    import struct
    from io import BytesIO

    from espar.render import request

    off = Settings(size=384, angles=(12.0, 34.0, 56.0))
    stick = replace(off, structure="stick")
    atoms = replace(stick, transparency=100)
    ball = replace(atoms, structure="ball-and-stick")
    states = [
        (0, off),
        (0, stick),
        (0, atoms),
        (0, ball),
        (0, stick),
        (1, stick),
        (2, stick),
        (0, off),
    ]
    docs = documents(model, off.limits)
    stage_render(tmp_path, docs.values(), model)
    payload = b"".join(request(model, index, s) for index, s in states)
    stream = BytesIO(jmol.execute(tmp_path, "render", data=payload))
    images = []
    for _ in states:
        n = struct.unpack(">I", stream.read(4))[0]
        im = Image.open(BytesIO(stream.read(n))).convert("RGB")
        assert im.size == (384, 384)
        images.append(np.asarray(im, dtype=int))
    assert stream.read() == b""
    counts = [np.any(img != 255, axis=2).sum() for img in images]
    assert 0 < counts[2] < counts[3] < counts[0]
    assert counts[0] == counts[-1]
    assert np.abs(images[1] - images[0]).mean() > 5
    assert np.abs(images[1] - images[4]).mean() < 1
    assert np.abs(images[1] - images[5]).mean() > 5
    assert np.abs(images[5] - images[6]).mean() > 5
    with pytest.raises(ValueError, match="CUBE"):
        request(replace(model, atoms=None), 0, stick)
    with pytest.raises(ValueError):
        replace(stick, transparency=125)


def test_gui_recover_plot_after_single_map(model, tmp_path):
    """A hidden plot with invalid bounds must remain editable after a mode change."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from espar.gui import QApplication, Window

    app = QApplication.instance() or QApplication([])
    w = Window()
    try:
        w.bounds[0].setText("1")
        w.mode.setCurrentIndex(3)
        w.kind.setCurrentIndex(3)
        w.limits[0].setText("bad")
        path = tmp_path / "product.jvxl"
        path.write_bytes(documents(model, Settings().limits)[2])
        w.loaded((read_jvxl(path), None))
        assert not w.tabs.isTabEnabled(1)
        assert [x.isEnabled() for x in w.limits] == [False, False, True]
        assert w.all.isEnabled()
        w.limits[2].setText("-1")
        w.apply()
        assert not w.all.isEnabled()
        w.mode.setCurrentIndex(0)
        assert w.tabs.isTabEnabled(1)
        w.reset_plot()
        assert w.plot_settings() == Settings().plot
    finally:
        w.close()
        app.processEvents()


def test_gui_numeric_ignores_map_settings():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from espar.core import Result
    from espar.gui import QApplication, Window
    from espar.plot import plot_png

    app = QApplication.instance() or QApplication([])
    w = Window()
    try:
        w.limits[0].clear()
        w.mode.setCurrentIndex(1)
        data = Result([-0.01, 0.02], [0.02, 0.03])
        w.loaded((data, plot_png(data, dpi=80)))
        assert not w.tabs.isTabEnabled(0)
        assert not any(x.isEnabled() for x in w.limits)
        assert w.one.isEnabled() and w.all.isEnabled()
        assert "Below range" not in w.details.toPlainText()
        assert w.settings().limits == Settings().limits
        w.mode.setCurrentIndex(0)
        assert w.tabs.isTabEnabled(0) and w.map_size.isEnabled()
        assert w.size().width() > 0
    finally:
        w.close()
        app.processEvents()


def test_stick_export_matches_individual_frame(tmp_path):
    from espar.render import render
    from espar.demo import CENTER, SURROUNDINGS, write_grid

    center, outer = tmp_path / "center.cube", tmp_path / "outer.cube"
    write_grid(center, CENTER)
    write_grid(outer, SURROUNDINGS)
    result = calculate(center, outer)
    s = Settings(structure="stick", angles=(12, 355, 0), zoom=107, size=512)
    docs = documents(result, s.limits)
    batch = dict(render(result, docs, s))
    single = dict(render(result, {1: docs[1]}, s))
    assert batch[1].tobytes() == single[1].tobytes()


def test_help_and_synthetic_demo(tmp_path, monkeypatch):
    from pathlib import Path

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from espar import gui

    app = gui.QApplication.instance() or gui.QApplication([])
    win = gui.Window()
    opened = []
    monkeypatch.setattr(jmol, "RUNTIME", tmp_path / "runtime")
    monkeypatch.setattr(gui.QDesktopServices, "openUrl", lambda u: opened.append(u) or True)
    folder = tmp_path / "docs" / "manual"
    folder.mkdir(parents=True)
    try:
        for action, lang in zip(win.help_menu.actions(), ("JA", "EN")):
            pdf = folder / f"ESPAR_User_Manual_{lang}.pdf"
            pdf.touch()
            action.trigger()
            assert Path(opened[-1].toLocalFile()) == pdf
        monkeypatch.setattr(gui.QFileDialog, "getExistingDirectory", lambda *args: str(tmp_path))
        monkeypatch.setattr(win, "compute", lambda: None)
        win.demo_action.trigger()
        first = [Path(box.text()) for box in win.inputs]
        assert all(path.is_file() for path in first)
        assert first[0].parent == first[1].parent == Path(win.output.text())
        win.demo_action.trigger()
        assert Path(win.output.text()) != first[0].parent
        assert all(path.is_file() for path in first)
    finally:
        win.close()
        app.processEvents()


def test_scaled_preview_keeps_logical_size():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from espar.gui import QApplication, QPixmap, QSize, scaled_preview

    app = QApplication.instance() or QApplication([])
    source = QPixmap(900, 600)
    source.fill()
    for ratio in (1.0, 1.25, 1.5, 2.0):
        pix = scaled_preview(source, QSize(300, 400), ratio)
        assert pix.devicePixelRatio() == ratio
        assert pix.deviceIndependentSize().toSize() == QSize(300, 200)
        assert pix.width() == round(300 * ratio)
    assert source.width() == 900
    app.processEvents()
