"""PySide6 desktop. Calculations run off the event loop and views share a local Jmol process."""

import struct
import sys
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from PIL import Image
from PIL.ImageQt import ImageQt
from PySide6.QtCore import QProcess, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__, jmol
from .core import KEYS, LABELS, UNITS, PlotSettings, Result, calculate, read_numbers
from .cube import calculation_info, calculation_label
from .export import Settings, choices, export, plot_png
from .maps import SingleMap, documents, fields, read_jvxl
from .render import STRUCTURES, TRANSPARENCIES, bar_image, request, stage_render


class Task(QThread):
    done = Signal(object)
    failed = Signal(str)
    advanced = Signal()

    def __init__(self, fn, parent, *, staged=False):
        super().__init__(parent)
        self.fn = fn
        self.staged = staged

    def run(self):
        try:
            value = self.fn(self.advanced.emit) if self.staged else self.fn()
        except Exception as e:
            self.failed.emit(str(e))
        else:
            self.done.emit(value)


def scaled_preview(source, bounds, ratio):
    """Resample once at the physical pixel size, keeping Qt layout units unchanged."""
    pix = source.scaled(bounds * ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pix.setDevicePixelRatio(ratio)
    return pix


class Canvas(QWidget):
    turn = Signal(float, float, bool)
    magnify = Signal(int)
    resized = Signal()

    def __init__(self, message):
        super().__init__()
        self.message = message
        self.image = QPixmap()
        self.start = None
        self.setMinimumSize(250, 220)

    def sizeHint(self):
        return QSize(520, 520)

    def show_image(self, pixmap):
        self.image = pixmap
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("white"))
        if self.image.isNull():
            p.setPen(QColor("#657889"))
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
        else:
            scaled = scaled_preview(self.image, self.size(), self.devicePixelRatioF())
            size = scaled.deviceIndependentSize()
            p.drawPixmap(
                round((self.width() - size.width()) / 2),
                round((self.height() - size.height()) / 2),
                scaled,
            )
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = event.position()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            delta = event.position() - self.start
            self.start = event.position()
            self.turn.emit(
                delta.y() * 0.55,
                delta.x() * 0.55,
                bool(event.modifiers() & Qt.ShiftModifier),
            )

    def mouseReleaseEvent(self, event):
        self.start = None

    def wheelEvent(self, event):
        self.magnify.emit(round(event.angleDelta().y() / 12))


class Preview(QWidget):
    """Only one frame in flight. Drag events replace the pending view."""

    ready = Signal(QPixmap)
    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.hide()
        self.process = None
        self.tmp = None

    def stop(self):
        if self.process:
            proc, self.process = self.process, None
            proc.kill()
            proc.waitForFinished(2000)
            proc.deleteLater()
        if self.tmp:
            self.tmp.cleanup()
            self.tmp = None

    def start(self, result, settings):
        self.stop()
        self.tmp = TemporaryDirectory()
        self.pending = None
        self.busy = False
        self.buffer = bytearray()
        self.log = ""
        docs = documents(result, settings.limits)
        self.slots = list(docs)
        stage_render(self.tmp.name, docs.values(), result)
        args = jmol.command("render")
        p = self.process = QProcess(self)
        p.setWorkingDirectory(self.tmp.name)
        p.readyReadStandardOutput.connect(self.receive)
        p.readyReadStandardError.connect(self.errors)
        p.errorOccurred.connect(self.failure)
        p.finished.connect(self.failure)
        p.start(args[0], args[1:])

    def errors(self):
        if self.sender() == self.process:
            self.log = (
                self.log
                + bytes(self.process.readAllStandardError()).decode(errors="replace")
            )[-850:]

    def failure(self, *args):
        if self.sender() == self.process:
            self.failed.emit(self.log or self.process.errorString())
            self.stop()

    def send(self, result, index, settings, bounds):
        if self.process:
            # Match the whole canvas. Bound the pixel count during live rotations.
            w, h = bounds.width(), bounds.height()
            scale = min(720 / min(w, h), 1920 / max(w, h))
            viewport = (max(64, round(w * scale)), max(64, round(h * scale)))
            self.pending = request(
                result, self.slots.index(index), settings, viewport=viewport
            )
            self.flush()

    def flush(self):
        if not self.busy and self.pending is not None:
            self.busy = True
            self.process.write(self.pending)
            self.pending = None

    def receive(self):
        if self.sender() != self.process:
            return
        self.buffer.extend(bytes(self.process.readAllStandardOutput()))
        if len(self.buffer) < 4:
            return
        n = struct.unpack_from(">I", self.buffer)[0]
        if len(self.buffer) < n + 4:
            return
        try:
            with Image.open(BytesIO(self.buffer[4 : n + 4])) as im:
                pix = QPixmap.fromImage(ImageQt(im.convert("RGB")))
            self.ready.emit(pix)
        except OSError:
            self.failed.emit("Could not open the Jmol image.")
        del self.buffer[: n + 4]
        self.busy = False
        self.flush()


def button(text, action, primary=False):
    btn = QPushButton(text)
    if primary:
        btn.setObjectName("primary")
    btn.clicked.connect(action)
    return btn


def row(layout, *widgets):
    h = QHBoxLayout()
    for w in widgets:
        if w is None:
            h.addStretch()
        else:
            h.addWidget(w)
    layout.addLayout(h)


def heading(layout, title):
    lbl = QLabel(title)
    lbl.setObjectName("section")
    layout.addWidget(lbl)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"ESPAR   {__version__}")
        self.help_menu = self.menuBar().addMenu("Help")
        for lang, title in (("JA", "日本語マニュアル"), ("EN", "User Manual (English)")):
            self.help_menu.addAction(title).triggered.connect(
                lambda checked=False, key=lang: self.open_manual(key)
            )
        self.demo_action = self.help_menu.addAction("Create demo…")
        self.demo_action.triggered.connect(self.create_demo)
        bounds = self.screen().availableGeometry()
        self.resize(min(1150, bounds.width() - 32), min(850, bounds.height() - 66))
        self.result = None
        self.task = None
        self.angles = (0.0, 0.0, 0.0)
        self.preview = Preview(self)
        self.preview.failed.connect(self.problem)
        self.preview.ready.connect(self.present)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.apply)
        shell = QWidget()
        self.setCentralWidget(shell)
        layout = QHBoxLayout(shell)
        layout.setContentsMargins(12, 12, 12, 8)
        layout.setSpacing(16)
        pane = QScrollArea()
        pane.setWidgetResizable(True)
        pane.setFrameShape(QFrame.NoFrame)
        pane.setFixedWidth(342)
        self.panel = QWidget()
        pane.setWidget(self.panel)
        sidebar = QVBoxLayout()
        sidebar.addWidget(pane)
        layout.addLayout(sidebar)
        side = QVBoxLayout(self.panel)
        side.setContentsMargins(8, 0, 13, 5)
        side.setSpacing(6)
        logo = QLabel("ESPAR")
        logo.setObjectName("logo")
        row(side, logo, None, QLabel("v" + __version__))
        heading(side, "Input files")
        self.mode = QComboBox()
        self.mode.addItems(
            [
                "CUBE pair",
                "Replot CSV / TXT  ·  ESPAR plot",
                "JVXL pair (approximate)",
                "Single JVXL map",
            ]
        )
        side.addWidget(self.mode)
        self.file_labels = [
            QLabel("Central molecule  ·  Internal"),
            QLabel("Surroundings  ·  External"),
        ]
        self.inputs = [QLineEdit(), QLineEdit()]
        self.pick = []
        self.levels = []
        for i, (label, box) in enumerate(zip(self.file_labels, self.inputs)):
            box.setPlaceholderText("Choose a file")
            self.pick.append(
                button("Browse", lambda checked=False, j=i: self.browse(j))
            )
            side.addWidget(label)
            row(side, box, self.pick[i])
            level = QLabel()
            level.setTextFormat(Qt.PlainText)
            level.setObjectName("level")
            level.setWordWrap(True)
            level.setToolTip("Reported in the CUBE header. Not inferred from grid data.")
            level.hide()
            side.addWidget(level)
            self.levels.append(level)
            box.textChanged.connect(level.hide)
            box.editingFinished.connect(lambda j=i: self.preview_header(j))
            box.textChanged.connect(self.invalidate)
        self.kind = QComboBox()
        self.kind.addItems(["Select map type", *LABELS])
        self.kind.hide()
        side.addWidget(self.kind)
        self.kind.currentIndexChanged.connect(self.invalidate)
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Output name")
        row(side, QLabel("Name"), self.name)
        self.create = button("Generate", self.compute, True)
        side.addWidget(self.create)
        heading(side, "Color scales")
        grid = QGridLayout()
        self.limits = []
        for i, (label, v) in enumerate(zip(LABELS, Settings().limits)):
            grid.addWidget(QLabel(label), i, 0)
            grid.addWidget(QLabel("±"), i, 1)
            edit = QLineEdit(str(v))
            edit.setMaximumWidth(94)
            edit.textEdited.connect(lambda txt, j=i: self.edit_limit(j, txt))
            edit.returnPressed.connect(self.apply)
            self.limits.append(edit)
            grid.addWidget(edit, i, 2)
            grid.addWidget(QLabel(UNITS[i]), i, 3)
        side.addLayout(grid)
        self.link = QCheckBox("Link internal and external ranges")
        self.link.setChecked(True)
        self.link.toggled.connect(self.sync_limits)
        side.addWidget(self.link)
        self.bar = QCheckBox("Show color bar on maps")
        self.bar.setChecked(True)
        side.addWidget(self.bar)
        self.scales = QCheckBox("Save separate color bar PNGs")
        side.addWidget(self.scales)
        self.map_size = QSpinBox()
        self.map_size.setRange(256, 8192)
        self.map_size.setValue(3000)
        self.map_size.setSuffix(" px")
        row(side, QLabel("Map size"), None, self.map_size)
        heading(side, "Export")
        self.output = QLineEdit(str(Path.home() / "ESPAR"))
        row(side, self.output, button("Folder", self.destination))
        self.outputs = QComboBox()
        self.one = button("Save", lambda: self.save(True))
        row(side, self.outputs, self.one)
        self.all = button("Save all", lambda: self.save(False), True)
        sidebar.addWidget(self.all)
        side.addStretch()
        main = QVBoxLayout()
        layout.addLayout(main, 1)
        self.summary = QLabel("Choose the central and surrounding potential files.")
        self.summary.setObjectName("summary")
        self.summary.setWordWrap(True)
        main.addWidget(self.summary)
        self.tabs = QTabWidget()
        main.addWidget(self.tabs, 1)
        page = QWidget()
        self.tabs.addTab(page, "3D maps")
        view = QVBoxLayout(page)
        self.switches = []
        for i, label in enumerate(LABELS):
            b = button(label, lambda checked=False, j=i: self.switch(j))
            b.setCheckable(True)
            self.switches.append(b)
        row(view, *self.switches, None, button("Reset view", self.reset))
        self.structure = QComboBox()
        self.structure.addItems(["Surface only", "Stick", "Ball and stick"])
        self.structure.setToolTip(
            "Bonds are inferred from central CUBE coordinates by Jmol."
        )
        self.transparency = QSlider(Qt.Horizontal)
        self.transparency.setRange(0, len(TRANSPARENCIES) - 1)
        self.transparency.setValue(TRANSPARENCIES.index(Settings().transparency))
        self.transparency.setPageStep(1)
        self.transparency.setMaximumWidth(190)
        self.transparency.setAccessibleName("Surface transparency")
        self.alpha_label = QLabel()
        self.alpha_label.setMinimumWidth(50)
        row(
            view,
            QLabel("Central molecule"),
            self.structure,
            None,
            QLabel("Surface transparency"),
            self.transparency,
            self.alpha_label,
        )
        self.structure.currentIndexChanged.connect(self.request_frame)
        self.transparency.valueChanged.connect(self.request_frame)
        self.canvas = Canvas("The common vdW surface will appear here.")
        self.canvas.setCursor(Qt.OpenHandCursor)
        self.canvas.setToolTip("Shift + horizontal drag to rotate in the image plane")
        self.canvas.turn.connect(self.turn)
        self.canvas.resized.connect(self.request_frame)
        self.canvas.magnify.connect(
            lambda step: self.zoom.setValue(self.zoom.value() + step)
        )
        view.addWidget(self.canvas, 1)
        self.legend = QLabel()
        self.legend.setAlignment(Qt.AlignCenter)
        view.addWidget(self.legend)
        self.bar.toggled.connect(self.update_bar)
        self.caption = QLabel("Drag to rotate  ·  Scroll to zoom")
        self.zoom = QSlider(Qt.Horizontal)
        self.zoom.setRange(10, 500)
        self.zoom.setValue(100)
        self.zoom.setMaximumWidth(185)
        self.zoom.valueChanged.connect(self.request_frame)
        self.percent = QLabel("100 %")
        row(view, self.caption, None, self.zoom, self.percent)
        self.plot = Canvas("The correlation plot will appear here.")
        plot_page = QWidget()
        plot_layout = QVBoxLayout(plot_page)
        self.plot_controls = QWidget()
        controls = QVBoxLayout(self.plot_controls)
        controls.setContentsMargins(0, 0, 0, 0)
        self.bounds = []
        for name, limits in (("X", PlotSettings().xlim), ("Y", PlotSettings().ylim)):
            for edge, value in zip(("minimum", "maximum"), limits):
                box = QLineEdit(str(value))
                box.setAccessibleName(f"{name} axis {edge}")
                box.setMaximumWidth(93)
                box.textEdited.connect(lambda: self.timer.start(650))
                box.returnPressed.connect(self.apply)
                self.bounds.append(box)
        xmin, xmax, ymin, ymax = self.bounds
        row(
            controls,
            QLabel("X · Internal"),
            xmin,
            QLabel("to"),
            xmax,
            None,
            QLabel("Y · External"),
            ymin,
            QLabel("to"),
            ymax,
            QLabel("a.u."),
        )
        self.tick_steps = []
        for axis in ("X", "Y"):
            step = QComboBox()
            step.setEditable(True)
            step.setInsertPolicy(QComboBox.NoInsert)
            step.setAccessibleName(f"{axis} major tick interval")
            step.setToolTip("Choose or enter a step in a.u. Minor ticks are halfway between.")
            step.addItems(["Auto", "0.01", "0.02", "0.025", "0.05", "0.1", "0.2"])
            step.setFixedWidth(100)
            step.currentTextChanged.connect(lambda: self.timer.start(650))
            step.lineEdit().returnPressed.connect(self.apply)
            self.tick_steps.append(step)
        row(
            controls,
            QLabel("X tick step"), self.tick_steps[0],
            QLabel("Y tick step"), self.tick_steps[1], QLabel("a.u."),
            None, button("Open CSV / TXT…", self.open_numbers),
        )
        self.plot_size = QSpinBox()
        self.plot_size.setRange(256, 8192)
        self.plot_size.setValue(PlotSettings().size)
        self.plot_size.setSuffix(" px")
        self.plot_size.setAccessibleName("Square plot side")
        self.plot_size.valueChanged.connect(lambda: self.timer.start(350))
        row(
            controls,
            QLabel("Square PNG"),
            self.plot_size,
            QLabel("per side  ·  600 dpi"),
            None,
            button("Reset plot", self.reset_plot),
            button("Update plot", self.apply),
        )
        plot_layout.addWidget(self.plot_controls)
        plot_layout.addWidget(self.plot, 1)
        self.tabs.addTab(plot_page, "ESPAR plot")
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.tabs.addTab(self.details, "Data and inputs")
        self.steps = ()
        self.progress_box = QWidget()
        self.progress_box.setFixedWidth(179)
        meter = QHBoxLayout(self.progress_box)
        meter.setContentsMargins(0, 0, 4, 0)
        meter.setSpacing(8)
        self.progress = QProgressBar()
        self.progress.setFixedSize(125, 8)
        self.progress.setTextVisible(False)
        self.percent_done = QLabel()
        self.percent_done.setObjectName("percentDone")
        self.percent_done.setFixedWidth(42)
        self.percent_done.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        meter.addWidget(self.progress)
        meter.addWidget(self.percent_done)
        self.progress_box.hide()
        self.statusBar().addPermanentWidget(self.progress_box)
        self.hide_meter = QTimer(self)
        self.hide_meter.setSingleShot(True)
        self.hide_meter.timeout.connect(self.progress_box.hide)
        self.index = 0
        self.invalidate()

    def open_manual(self, lang):
        name = f"ESPAR_User_Manual_{lang}.pdf"
        path = jmol.RUNTIME.parent / "docs" / "manual" / name
        if not path.is_file():
            path = jmol.ROOT / "output" / "pdf" / name
        if not path.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(
                self, "ESPAR", f"Could not open {name}. Check the PDF viewer and "
                "the docs/manual folder. For a source checkout, see README.md."
            )

    def create_demo(self):
        from .demo import CENTER, SURROUNDINGS, write_grid

        if self.task is not None:
            return
        folder = QFileDialog.getExistingDirectory(self, "Create synthetic example in")
        if not folder:
            return
        try:
            dest = Path(mkdtemp(prefix="ESPAR-demo-", dir=folder))
            files = [dest / "center.cube", dest / "surroundings.cube"]
            write_grid(files[0], CENTER)
            write_grid(files[1], SURROUNDINGS)
        except OSError as exc:
            self.problem(str(exc))
            return
        self.mode.setCurrentIndex(0)
        for box, path in zip(self.inputs, files):
            box.setText(str(path))
        self.name.setText("synthetic")
        for box, value in zip(self.limits, (.10, .10, .015)):
            box.setText(str(value))
        self.output.setText(str(dest))
        self.reset_plot()
        self.compute()

    def mode_changed(self, mode):
        self.invalidate()
        single = mode in (1, 3)
        self.file_labels[0].setText(
            [
                "Central molecule  ·  Internal",
                "Potential values",
                "ESP Internal",
                "Saved map",
            ][mode]
        )
        self.file_labels[1].setText(
            "ESP External" if mode == 2 else "Surroundings  ·  External"
        )
        for w in (self.inputs[1], self.file_labels[1], self.pick[1]):
            w.setVisible(not single)
        self.kind.setVisible(mode == 3)
        for label in self.levels:
            label.hide()
        for box in self.inputs:
            box.clear()
        self.name.clear()

    def invalidate(self, *args):
        self.timer.stop()
        self.clear_progress()
        self.preview.stop()
        self.result = None
        self.current_plot = None
        # Make the next input's controls accessible even before Generate.
        mode = self.mode.currentIndex()
        self.tabs.setTabEnabled(0, mode != 1)
        self.tabs.setTabEnabled(1, mode != 3)
        for widget in (self.bar, self.scales, self.map_size):
            widget.setEnabled(mode != 1)
        self.link.setEnabled(mode in (0, 2))
        for i, box in enumerate(self.limits):
            box.setEnabled(
                mode in (0, 2) or (mode == 3 and self.kind.currentIndex() == i + 1)
            )
        self.structure.setEnabled(False)
        self.request_frame()
        self.one.setEnabled(False)
        self.all.setEnabled(False)
        self.outputs.clear()
        self.details.clear()
        self.canvas.show_image(QPixmap())
        self.plot.show_image(QPixmap())
        self.legend.clear()
        self.summary.setText("Choose input files and click Generate.")
        for b in self.switches:
            b.setEnabled(False)
            b.setChecked(False)

    def preview_header(self, index):
        """Show the two comment lines' annotations without reading the grid."""
        if self.mode.currentIndex() != 0:
            return
        path = Path(self.inputs[index].text().strip())
        try:
            if not path.is_file():
                return
            with path.open("rb") as file:
                info = calculation_info([file.readline(4096), file.readline(4096)])
        except (OSError, ValueError):
            return  # Generate handles missing or unreadable files.
        self.levels[index].setText(calculation_label(info))
        self.levels[index].show()

    def open_numbers(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open potential values", "", "Potential values (*.csv *.txt *.CSV *.TXT)"
        )
        if path:
            self.mode.setCurrentIndex(1)
            self.inputs[0].setText(path)
            self.name.setText(Path(path).stem)
            self.compute()

    def browse(self, index):
        filters = [
            "CUBE (*.cube *.cub *.CUBE *.CUB)",
            "Potential values (*.csv *.txt *.CSV *.TXT)",
            "JVXL (*.jvxl)",
            "JVXL (*.jvxl)",
        ]
        path, _ = QFileDialog.getOpenFileName(
            self, self.file_labels[index].text(), "", filters[self.mode.currentIndex()]
        )
        if path:
            self.inputs[index].setText(path)
            self.preview_header(index)
            if index == 0:
                self.name.setText(Path(path).stem)
                if self.mode.currentIndex() == 3:
                    self.kind.setCurrentIndex(
                        next(
                            (
                                j + 1
                                for j, k in enumerate(KEYS)
                                if k.lower() in Path(path).stem.lower()
                            ),
                            0,
                        )
                    )

    def destination(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Output folder", self.output.text()
        )
        if folder:
            self.output.setText(folder)

    def problem(self, msg):
        self.clear_progress()
        self.statusBar().showMessage("Could not complete the operation.")
        QMessageBox.warning(self, "ESPAR", msg)

    def clear_progress(self):
        self.steps = ()
        self.hide_meter.stop()
        self.progress_box.hide()

    def advance_progress(self):
        if not self.steps:
            return
        self.step += 1
        value = round(100 * self.step / len(self.steps))
        self.progress.setValue(value)
        self.percent_done.setText(f"{value}%")
        self.statusBar().showMessage(self.steps[self.step])

    def generated(self):
        if not self.steps:
            return
        self.steps = ()
        self.progress.setValue(100)
        self.percent_done.setText("100%")
        self.statusBar().showMessage("Ready")
        self.hide_meter.start(1400)

    def start(self, message, fn, callback, *, steps=()):
        if self.task is not None:
            return
        self.clear_progress()
        self.steps = steps
        self.step = 0
        self.statusBar().showMessage(message)
        self.progress.setRange(0, 100 if steps else 0)
        self.progress.setValue(0)
        self.percent_done.setText("0%")
        self.percent_done.setVisible(bool(steps))
        self.progress_box.show()
        self.panel.setEnabled(False)
        self.demo_action.setEnabled(False)
        self.previous_focus = self.plot_controls.focusWidget()
        self.plot_controls.setEnabled(False)
        self.all.setEnabled(False)
        self.task = Task(fn, self, staged=bool(steps))
        self.task.advanced.connect(self.advance_progress)
        self.task.done.connect(callback)
        self.task.failed.connect(self.problem)
        self.task.finished.connect(self.finished)
        self.task.start()

    def finished(self):
        self.demo_action.setEnabled(True)
        self.panel.setEnabled(True)
        self.plot_controls.setEnabled(True)
        if self.previous_focus and self.plot_controls.isVisible():
            self.previous_focus.setFocus()
        self.all.setEnabled(self.one.isEnabled())
        if not self.steps and not self.hide_meter.isActive():
            self.progress_box.hide()
        self.task.deleteLater()
        self.task = None

    def compute(self):
        a, b = [box.text().strip() for box in self.inputs]
        mode = self.mode.currentIndex()
        slot = self.kind.currentIndex() - 1
        if not a or (mode in (0, 2) and not b):
            self.problem("Choose the required input files.")
            return
        if mode == 3 and slot < 0:
            self.problem("Select a map type.")
            return
        try:
            plot = self.plot_settings() if mode != 3 else PlotSettings()
        except ValueError as e:
            self.problem(str(e))
            return
        if not self.name.text().strip():
            self.name.setText(Path(a).stem)
        self.invalidate()

        steps = [
            ["Reading central CUBE…", "Reading surrounding CUBE…", "Building vdW surface…",
             "Sampling internal ESP…", "Sampling external ESP…"],
            ["Reading potential values…"],
            ["Reading JVXL pair…"],
            ["Reading JVXL map…"],
        ][mode]
        if mode != 3:
            steps.append("Drawing ESPAR plot…")
        steps.append("Displaying plot…" if mode == 1 else "Rendering 3D map…")

        def work(advance):
            if mode == 0:
                r = calculate(a, b, advance=advance)
            elif mode == 1:
                r = read_numbers(a)
            else:
                r = read_jvxl(a, b if mode == 2 else None, slot)
            advance()
            if isinstance(r, Result):
                png = plot_png(r, dpi=145, settings=plot)
                advance()
                return r, png
            return r, None

        self.start(steps[0], work, self.loaded, steps=steps)

    def loaded(self, payload):
        r, png = payload
        self.loaded_limits = None
        self.result = r
        if r.source == "cube":
            for label, item in zip(self.levels, r.inputs):
                label.setText(calculation_label(item["calculation"]))
                label.show()
        if not getattr(r, "atoms", None):
            self.structure.setCurrentIndex(0)
        self.structure.setEnabled(bool(getattr(r, "atoms", None)))
        self.current_plot = (
            self.plot_settings() if isinstance(r, Result) else PlotSettings()
        )
        if png:
            self.update_plot(png)
        self.tabs.setTabEnabled(0, r.xyz is not None)
        self.tabs.setTabEnabled(1, bool(png))
        self.tabs.setCurrentIndex(0 if r.xyz is not None else 1)
        self.index = next(iter(fields(r)))
        if isinstance(r, SingleMap):
            self.limits[r.slot].setText(str(max(abs(r.data.red), abs(r.data.blue))))
            self.sync_limits(self.link.isChecked(), r.slot)
        for i, b in enumerate(self.switches):
            b.setEnabled(r.xyz is not None and i in fields(r))
            b.setChecked(i == self.index)
        for k in choices(r):
            self.outputs.addItem(
                {
                    "plot": "ESPAR_plot.png",
                    "csv": "Potentials CSV",
                    "txt": "Potentials TXT",
                    "extrema": "Min / max TXT",
                }.get(k, k),
                k,
            )
        self.angles = (0.0, 0.0, 0.0)
        self.zoom.setValue(100)
        if not self.apply():
            self.clear_progress()
        elif self.steps and r.xyz is not None:
            # Jmol renders the first frame asynchronously after the worker exits.
            self.statusBar().showMessage(self.steps[-1])
        elif self.steps:
            self.generated()
        else:
            self.statusBar().showMessage("Ready")

    def update_summary(self, r, plot):
        counts = r.stats(plot)
        label = f"{counts['vertices']:,} vertices"
        if isinstance(r, Result):
            label += f"     Attractive  {counts['Attractive']:,}     Repulsive  {counts['Repulsive']:,}     Outside axes  {counts['outside']:,}"
        if r.source.startswith("jvxl"):
            label += "     Approximate JVXL values"
        self.summary.setText(label)

    def plot_settings(self):
        try:
            xmin, xmax, ymin, ymax = (float(box.text()) for box in self.bounds)
        except ValueError as e:
            raise ValueError("Enter numeric X and Y limits.") from e
        steps = []
        for axis, box in zip(("X", "Y"), self.tick_steps):
            text = box.currentText().strip()
            try:
                steps.append(None if text.lower() in ("", "auto") else float(text))
            except ValueError as e:
                raise ValueError(f"Enter a numeric {axis} tick step or Auto.") from e
        return PlotSettings(
            (xmin, xmax), (ymin, ymax), self.plot_size.value(),
            xtick=steps[0], ytick=steps[1],
        )

    def reset_plot(self):
        defaults = PlotSettings()
        for box, val in zip(self.bounds, (*defaults.xlim, *defaults.ylim)):
            box.setText(str(val))
        for box in self.tick_steps:
            box.setCurrentIndex(0)
            box.setCurrentText("Auto")
        self.plot_size.setValue(defaults.size)
        self.apply()

    def update_plot(self, png):
        pix = QPixmap()
        pix.loadFromData(png)
        self.plot.show_image(pix)
        self.current_plot = self.plot_settings()
        self.statusBar().showMessage("Ready")

    def structure_settings(self):
        style = (
            STRUCTURES[self.structure.currentIndex()]
            if self.structure.isEnabled()
            else "off"
        )
        return dict(
            structure=style, transparency=TRANSPARENCIES[self.transparency.value()]
        )

    def settings(self):
        active = (
            fields(self.result)
            if self.result is not None and self.result.xyz is not None
            else ()
        )
        try:
            limits = tuple(
                float(box.text()) if i in active else default
                for i, (box, default) in enumerate(zip(self.limits, Settings().limits))
            )
        except ValueError as e:
            raise ValueError("Enter a positive number for each color scale.") from e
        return Settings(
            limits,
            self.angles,
            self.zoom.value(),
            self.map_size.value(),
            self.bar.isChecked(),
            self.scales.isChecked(),
            plot=self.plot_settings()
            if isinstance(self.result, Result)
            else PlotSettings(),
            **self.structure_settings(),
        )

    def sync_limits(self, on, source=0):
        if on and source < 2:
            self.limits[1 - source].setText(self.limits[source].text())
            self.timer.start(350)

    def edit_limit(self, i, text):
        self.sync_limits(self.link.isChecked(), i)
        self.timer.start(430)

    def apply(self):
        self.timer.stop()
        r = self.result
        if not r:
            return
        try:
            s = self.settings()
            if r.xyz is not None and self.loaded_limits != s.limits:
                self.canvas.show_image(QPixmap())
                self.preview.start(r, s)
                self.loaded_limits = s.limits
                self.request_frame()
            self.update_bar()
            self.update_summary(r, s.plot)
            lines = [self.summary.text(), ""]
            for i, v in fields(r).items():
                low, high = r.stats()["extrema"][KEYS[i]]
                lines.extend(
                    [
                        f"{LABELS[i]}   {UNITS[i]}",
                        f"Min {low:.12g}     Max {high:.12g}",
                    ]
                )
                if r.xyz is not None:
                    lim = s.limits[i]
                    lines.append(
                        f"±{lim:g}     Below range {int((v < -lim).sum())}     Above range {int((v > lim).sum())}"
                    )
                lines.append("")
            for item in r.inputs:
                lines.append(item["name"])
                if "grid" in item:
                    lines.append("CUBE header  " + calculation_label(item["calculation"]))
                    lines.append(
                        f"{item['atoms']} atoms    Grid {item['grid']}    {item['unit']}"
                    )
                lines.extend(["SHA-256  " + item["sha256"], ""])
            self.details.setPlainText("\n".join(lines))
            self.one.setEnabled(True)
            self.all.setEnabled(self.task is None)
            self.statusBar().clearMessage()
            if isinstance(r, Result) and s.plot != self.current_plot:
                if (
                    self.current_plot
                    and replace(s.plot, size=self.current_plot.size) == self.current_plot
                ):
                    # A change in export resolution does not change the preview.
                    self.current_plot = s.plot
                elif self.task is None:
                    self.start(
                        "Updating plot…",
                        lambda: plot_png(r, 145, s.plot),
                        self.update_plot,
                    )
                else:
                    self.timer.start(350)
            return True
        except Exception as e:
            self.statusBar().showMessage(str(e))
            self.one.setEnabled(False)
            self.all.setEnabled(False)
            return False

    def switch(self, index):
        self.index = index
        for i, b in enumerate(self.switches):
            b.setChecked(i == index)
        self.canvas.show_image(QPixmap())
        self.request_frame()
        self.update_bar()

    def present(self, pix):
        self.canvas.show_image(pix)
        self.generated()

    def update_bar(self, *args):
        if (
            self.result
            and self.result.xyz is not None
            and self.bar.isChecked()
            and self.loaded_limits
        ):
            bar = bar_image(self.index, self.loaded_limits[self.index], 1200)
            self.legend.setPixmap(
                scaled_preview(
                    QPixmap.fromImage(ImageQt(bar)),
                    QSize(450, 100),
                    self.legend.devicePixelRatioF(),
                )
            )
        else:
            self.legend.clear()

    def turn(self, x, y, in_plane=False):
        a, b, c = self.angles
        if in_plane:
            self.angles = (a, b, (c + y) % 360)
        else:
            self.angles = ((a + x) % 360, (b + y) % 360, c)
        self.request_frame()

    def reset(self):
        self.angles = (0.0, 0.0, 0.0)
        self.zoom.setValue(100)
        self.request_frame()

    def request_frame(self, *args):
        self.percent.setText(f"{self.zoom.value()} %")
        overlay = self.structure_settings()
        enabled = overlay["structure"] != "off"
        self.transparency.setEnabled(enabled)
        self.alpha_label.setText(f"{overlay['transparency'] if enabled else 0:g}%")
        if self.result and self.result.xyz is not None and self.loaded_limits:
            self.preview.send(
                self.result,
                self.index,
                Settings(self.loaded_limits, self.angles, self.zoom.value(), **overlay),
                self.canvas.size(),
            )

    def save(self, individual):
        try:
            settings = self.settings()
            folder, name = self.output.text().strip(), self.name.text()
            if not folder:
                raise ValueError("Choose an output folder.")
        except ValueError as e:
            self.problem(str(e))
            return
        only = self.outputs.currentData() if individual else None
        result = self.result
        self.start(
            "Saving…", lambda: export(result, folder, name, settings, only), self.saved
        )

    def saved(self, folder):
        self.statusBar().showMessage(f"Saved to {folder}")

    def closeEvent(self, event):
        if self.task is not None:
            event.ignore()
            self.statusBar().showMessage(
                "Wait for the current operation to finish before closing."
            )
            return
        # A pending scale edit can otherwise restart Java after this window closes.
        self.timer.stop()
        self.preview.stop()
        event.accept()


def configure(app):
    app.setApplicationName("ESPAR")
    # The stylesheet uses light backgrounds, including for spin-box arrows.
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyle("Fusion")
    face = QFont()
    face.setFamilies(["Arial", "Yu Gothic UI" if sys.platform == "win32" else "Hiragino Sans"])
    face.setPixelSize(13)
    app.setFont(face)
    app.setStyleSheet((Path(__file__).parent / "style.qss").read_text(encoding="utf-8"))


def launch():
    app = QApplication(sys.argv[:1])
    configure(app)
    main = Window()
    main.show()
    return app.exec()
