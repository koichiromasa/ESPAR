"""Run the same visible Qt smoke test on each desktop, using only generated inputs."""

import json
import platform
import sys
import time
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageFont
from PySide6.QtCore import Qt, qVersion
from PySide6.QtGui import QFontInfo
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QStyle, QStyleOptionSpinBox

from espar import __version__, gui, jmol
from espar.core import read_numbers
from espar.render import BAR_FONT


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    out = Path(mkdtemp(prefix="GUI-", dir=out))
    print("Evidence", out, flush=True)
    app = gui.QApplication([])
    gui.configure(app)
    window = gui.Window()
    window.show()
    app.processEvents()
    errors = []

    def wait(condition):
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            app.processEvents()
            if errors:
                raise RuntimeError(errors)
            if window.task is None and not window.timer.isActive() and condition():
                return
            time.sleep(.015)
        raise TimeoutError((window.statusBar().currentMessage(), window.preview.log))

    def capture(key):
        app.processEvents()
        assert window.grab().save(str(out / f"{key}.png"))

    def check_size_buttons(box):
        opt = QStyleOptionSpinBox()
        box.initStyleOption(opt)
        initial = box.value()
        for control, value in ((QStyle.SC_SpinBoxUp, initial + 1),
                               (QStyle.SC_SpinBoxDown, initial)):
            rect = box.style().subControlRect(QStyle.CC_SpinBox, opt, control, box)
            assert rect.width() >= 16 and rect.height() >= 10, rect
            QTest.mouseClick(box, Qt.LeftButton, pos=rect.center())
            assert box.value() == value

    def frame():
        wait(lambda: window.preview.process and not window.preview.busy
             and not window.canvas.image.isNull())
        canvas = window.canvas
        w, h = canvas.image.size().toTuple()
        assert abs(w * canvas.height() - h * canvas.width()) <= max(canvas.width(), canvas.height())
        return window.canvas.image.cacheKey()

    def save(key=None):
        folder = Path(window.output.text())
        before = set(folder.iterdir())
        if key is not None:
            i = window.outputs.findData(key)
            assert i >= 0 and window.one.isEnabled()
            window.outputs.setCurrentIndex(i)
            window.one.click()
        else:
            assert window.all.isEnabled()
            window.all.click()
        wait(lambda: True)
        dest, = set(folder.iterdir()) - before
        return dest

    face = QFontInfo(window.create.font())
    bar_font = ImageFont.truetype(BAR_FONT, 24).getname()[0]
    print(json.dumps(dict(version=__version__, system=platform.system(), qt=qVersion(),
                          backend=app.platformName(), font=face.family(), bar_font=bar_font, px=face.pixelSize(),
                          scale=window.devicePixelRatioF(), width=window.width(),
                          height=window.height(), minimum=window.minimumSizeHint().toTuple(),
                          button=window.create.size().toTuple(),
                          java=Path(jmol.command()[0]).name), ensure_ascii=False), flush=True)
    if sys.platform == "win32":
        assert app.platformName() == "windows"
        if (Path(sys.executable).parent.parent / "ESPAR.exe").is_file():
            root = Path(sys.executable).resolve().parent.parent
            assert jmol.RUNTIME == root / "runtime"
            assert Path(jmol.command()[0]) == root / "java/bin/java.exe"
    if sys.platform in ("win32", "darwin"):
        assert face.family() == bar_font == "Arial"
    assert face.pixelSize() == 13
    capture("start")
    check_size_buttons(window.map_size)
    parent = out / "日本語 demo"
    parent.mkdir()
    with patch.object(gui.QMessageBox, "warning", lambda w, title, text: errors.append(text)):
        try:
            percentages = []
            window.progress.valueChanged.connect(percentages.append)
            with patch.object(gui.QFileDialog, "getExistingDirectory", return_value=str(parent)):
                window.demo_action.trigger()
            assert window.percent_done.text() == "0%"
            assert window.progress_box.isVisible()
            frame()
            assert percentages == [0, 14, 29, 43, 57, 71, 86, 100], percentages
            assert window.percent_done.text() == "100%"
            print("Generate", percentages, flush=True)
            capture("complete")
            result = window.result
            stats = result.stats()
            assert stats["vertices"] == 738 and stats["Attractive"] == 467 and stats["Repulsive"] == 271
            assert window.settings().limits == (.10, .10, .015)
            for i, button in enumerate(window.switches):
                button.click()
                frame()
                capture(f"map{i}")
            original = window.size()
            window.resize(1000, 660)
            window.zoom.setValue(165)
            frame()
            capture("wide")
            window.resize(original)
            frame()
            window.turn(10, 15)
            window.zoom.setValue(107)
            window.structure.setCurrentIndex(2)
            window.transparency.setValue(5)
            frame()
            capture("overlay")
            window.tabs.setCurrentIndex(1)
            app.processEvents()
            check_size_buttons(window.plot_size)
            for edit, v in zip(window.bounds, ("-0.1","0.1","-0.2","0.2")):
                edit.setText(v)
            for step, v in zip(window.tick_steps, ("0.05","0.1")):
                step.setEditText(v)
            window.apply()
            wait(lambda: window.current_plot == window.plot_settings())
            capture("plot")
            window.tabs.setCurrentIndex(2)
            capture("data")
            window.map_size.setValue(720)
            window.scales.setChecked(True)
            first = save()
            single = save("extrema")
            assert next(single.glob("*_extrema.txt")).read_bytes() == next(first.glob("*_extrema.txt")).read_bytes()
            meta = json.loads(next(first.glob("*_run.json")).read_text(encoding="utf-8"))
            assert len(meta["outputs"]) == 14
            assert meta["statistics"] == stats
            assert meta["maps"]["ESPAR"]["display_colors"] == 513
            with Image.open(next(first.glob("*_plot.png"))) as im:
                assert im.size == (3900,3900) and abs(im.info["dpi"][0]-600) < .01
            csv_path = first / (first.name + ".csv")
            np.testing.assert_array_equal(read_numbers(csv_path).columns, result.columns)
            with patch.object(gui.QFileDialog, "getOpenFileName", return_value=(str(csv_path), "")):
                window.open_numbers()
            wait(lambda: window.result is not None)
            assert window.percent_done.text() == "100%"
            assert window.result.source == "numeric" and not window.tabs.isTabEnabled(0)
            np.testing.assert_array_equal(window.result.columns, result.columns)
            capture("replot")
            print("PASS", stats, flush=True)
        finally:
            window.close()
            app.processEvents()


if __name__ == "__main__":
    main()
