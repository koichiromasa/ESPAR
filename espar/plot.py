"""Single-color potential correlation and marginal distributions."""

import io
from threading import Lock

import matplotlib
from PIL import Image

matplotlib.use("Agg")
import numpy as np
import seaborn as sns
from matplotlib import font_manager
from matplotlib import pyplot as plt
from matplotlib.ticker import (
    AutoMinorLocator,
    FuncFormatter,
    MaxNLocator,
    MultipleLocator,
)

from .core import DEFAULT_AXIS, PlotSettings

_LOCK = Lock()
FONT = next(
    name
    for name in ("Arial", "Liberation Sans", "Nimbus Sans", "DejaVu Sans")
    if name in {f.name for f in font_manager.fontManager.ttflist}
)
PLOT_BLUE = "#1F77B4"


def _ticks(axis, bounds, step):
    if step is None and bounds != DEFAULT_AXIS:
        axis.set_major_locator(MaxNLocator(nbins=4))
        axis.set_minor_locator(AutoMinorLocator(2))
        return
    step = 0.1 if step is None else step
    axis.set_major_locator(MultipleLocator(step))
    axis.set_minor_locator(MultipleLocator(step / 2))
    # Keep every requested tick, thinning labels only on crowded axes.
    intervals = (bounds[1] - bounds[0]) / step
    stride = max(1, int(np.ceil(intervals / 10 - 1e-10)))

    def label(value, _):
        index = round(value / step)
        if index % stride:
            return ""
        return f"{index * step:g}".replace("-", "−")

    axis.set_major_formatter(FuncFormatter(label))


def plot_png(result, dpi=600, settings=PlotSettings()):
    with _LOCK, matplotlib.rc_context():
        sns.set_theme(style="ticks")
        # Fixed square layout for both the data axes and the full PNG.
        # Change resolution only. The preview and print share the same proportions.
        pixels = settings.size if dpi == 600 else round(6.5 * dpi)
        plt.rcParams.update(
            {
                "font.family": FONT,
                "font.size": 12,
                "axes.labelsize": 14,
                "xtick.labelsize": 11,
                "ytick.labelsize": 11,
                "axes.linewidth": 1.2,
                "xtick.direction": "out",
                "ytick.direction": "out",
            }
        )
        x, y = result.internal, result.external
        g = sns.JointGrid(x=x, y=y, height=7, ratio=5, space=0)
        ax, top, right = g.ax_joint, g.ax_marg_x, g.ax_marg_y
        try:
            # Agg truncates floating-point canvas dimensions.
            draw_dpi = pixels / 6.5
            side = (pixels + 0.01) / draw_dpi
            g.figure.set_size_inches(side, side)
            ax.scatter(
                x,
                y,
                s=18,
                color=PLOT_BLUE,
                alpha=0.35,
                edgecolors="none",
                rasterized=True,
                zorder=3,
            )
            for line in (ax.axhline, ax.axvline):
                line(
                    0,
                    color="black",
                    linewidth=0.9,
                    linestyle="--",
                    dashes=(4, 3),
                    alpha=0.8,
                    zorder=4,
                )
            xbins, ybins = settings.bins
            for sub, values, orientation, bins in (
                (top, x, "vertical", xbins),
                (right, y, "horizontal", ybins),
            ):
                sub.hist(
                    values,
                    bins=bins,
                    orientation=orientation,
                    color=PLOT_BLUE,
                    edgecolor="white",
                    linewidth=0.3,
                )
            ax.set(xlim=settings.xlim, ylim=settings.ylim)
            ax.set_xlabel("Potential (Int) (a.u.)", labelpad=10)
            ax.set_ylabel("Potential (Ex) (a.u.)", labelpad=10)
            _ticks(ax.xaxis, settings.xlim, settings.xtick)
            _ticks(ax.yaxis, settings.ylim, settings.ytick)
            ax.tick_params(
                axis="both",
                which="major",
                direction="out",
                top=False,
                right=False,
                length=5,
                width=1,
                pad=5,
            )
            ax.tick_params(
                axis="both",
                which="minor",
                direction="out",
                top=False,
                right=False,
                length=3,
                width=0.8,
            )
            top.tick_params(
                axis="x",
                which="both",
                bottom=False,
                top=False,
                labelbottom=False,
                labeltop=False,
            )
            right.tick_params(
                axis="y",
                which="both",
                left=False,
                right=False,
                labelleft=False,
                labelright=False,
            )
            top.tick_params(axis="y", direction="out", labelsize=9, length=3)
            right.tick_params(axis="x", direction="out", labelsize=9, length=3)
            top.set_ylabel("")
            right.set_xlabel("")
            for spine in ax.spines.values():
                spine.set_linewidth(1.2)
                spine.set_color("black")
            g.figure.subplots_adjust(
                left=0.17, bottom=0.15, right=0.97, top=0.95, wspace=0, hspace=0
            )
            data = io.BytesIO()
            g.figure.set_dpi(draw_dpi)
            g.figure.canvas.draw()
            image = Image.fromarray(np.asarray(g.figure.canvas.buffer_rgba()))
            image.save(data, format="PNG", dpi=(dpi, dpi))
            return data.getvalue()
        finally:
            plt.close(g.figure)
