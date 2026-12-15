import numpy as np
from matplotlib.colors import to_rgb

from espar import plot
from espar.core import Result


def test_all_quadrants_and_marginals_share_one_blue(monkeypatch):
    result = Result([-0.1, -0.1, 0.1, 0.1, 0], [-0.1, 0.1, -0.1, 0.1, 0])
    grid = plot.sns.JointGrid(x=result.internal, y=result.external)
    monkeypatch.setattr(plot.sns, "JointGrid", lambda **kwargs: grid)

    plot.plot_png(result, dpi=100)

    ax = grid.ax_joint
    assert ax.get_legend() is None
    assert not ax.patches
    (scatter,) = ax.collections
    np.testing.assert_allclose(
        scatter.get_offsets(), np.column_stack(result.columns[:2])
    )
    blue = to_rgb(plot.PLOT_BLUE)
    assert blue[2] > blue[1] > blue[0]
    np.testing.assert_allclose(scatter.get_facecolors()[:, :3], [blue])
    for marginal in (grid.ax_marg_x, grid.ax_marg_y):
        assert len(marginal.patches) == 40
        for bar in marginal.patches:
            np.testing.assert_allclose(bar.get_facecolor()[:3], blue)


def test_independent_limits_square_plot_and_counts(monkeypatch):
    from io import BytesIO

    import pytest
    from PIL import Image

    from espar.core import PlotSettings

    result = Result([-0.1, -0.02, 0.015, 0.08], [0.08, 0.02, -0.2, 0])
    cfg = PlotSettings(xlim=(-0.02, 0.08), ylim=(-0.04, 0.04), size=765)
    grid = plot.sns.JointGrid(x=result.internal, y=result.external, space=0)
    monkeypatch.setattr(plot.sns, "JointGrid", lambda **kwargs: grid)
    with Image.open(BytesIO(plot.plot_png(result, settings=cfg))) as image:
        assert image.size == (765, 765)
        assert image.info["dpi"] == pytest.approx((600, 600), abs=0.01)
    ax = grid.ax_joint
    assert ax.get_xlim() == cfg.xlim
    assert ax.get_ylim() == cfg.ylim
    assert ax.bbox.width == pytest.approx(ax.bbox.height)
    assert result.stats(cfg)["outside"] == 2
    for key in ("Attractive", "Repulsive", "vertices"):
        assert result.stats(cfg)[key] == result.stats()[key]
    np.testing.assert_array_equal(result.histogram(cfg).sum(0), [3, 2])
    np.testing.assert_array_equal(
        [p.get_height() for p in grid.ax_marg_x.patches], result.histogram(cfg)[:, 0]
    )
    np.testing.assert_array_equal(
        [p.get_width() for p in grid.ax_marg_y.patches], result.histogram(cfg)[:, 1]
    )


def test_bad_plot_settings():
    import pytest

    from espar.core import PlotSettings

    for args in (
        dict(xlim=(0, 0)),
        dict(ylim=(1, -1)),
        dict(ylim=(0, np.inf)),
        dict(xlim=(np.nan, 0)),
        dict(size=128),
        dict(size=(600, 800)),
        dict(size=8193),
    ):
        with pytest.raises(ValueError):
            PlotSettings(**args)
