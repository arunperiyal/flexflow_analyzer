"""Why an isosurface or slice comes out empty (Phase 60).

BR0SG0U1P0 (2026-12-07): every step of a sweep said `empty iso`; the zone typed
was `cyl`, a surface zone, not `FIELD`. The step line names the reason.
"""

import numpy as np
import pytest

pv = pytest.importorskip("pyvista")

from src.commands.field.render_impl import command as render_cmd
from src.plt import render


def volume(low=-0.4, high=7.2):
    """A cube of hexahedra whose lambda2 runs from `low` to `high`."""
    grid = pv.ImageData(dimensions=(5, 5, 5)).cast_to_unstructured_grid()
    x = grid.points[:, 0]
    grid.point_data["lambda2"] = low + (high - low) * (x - x.min()) / (x.max() - x.min())
    return grid


def surface():
    """The wall of a cylinder: triangles and quads, no volume."""
    wall = pv.Cylinder().triangulate().cast_to_unstructured_grid()
    wall.point_data["lambda2"] = np.zeros(wall.n_points)
    return wall


def cfg(values):
    return render.deep_merge(render.DEFAULTS, {"contour": {"variable": "lambda2",
                                                           "isosurfaces": values}})


def test_a_volume_has_volume_cells_and_a_wall_does_not():
    assert render.has_volume_cells(volume())
    assert not render.has_volume_cells(surface())
    assert not render.has_volume_cells(pv.Sphere())                     # PolyData


def test_a_surface_zone_is_named_as_the_reason():
    c = cfg([-1.0])
    surf = render._iso_surface(surface(), c, lambda *a: None)
    assert surf.n_points == 0
    assert 'no volume cells' in c['_empty_reason'] and 'FIELD' in c['_empty_reason']


def test_a_value_outside_the_range_says_the_range():
    c = cfg([-1.0])
    surf = render._iso_surface(volume(), c, lambda *a: None)
    assert surf.n_points == 0
    assert c['_empty_reason'] == "lambda2 -1 is outside [-0.4, 7.2]"


def test_a_value_inside_the_range_that_makes_points_has_no_reason():
    c = cfg([1.0])
    surf = render._iso_surface(volume(), c, lambda *a: None)
    assert surf.n_points > 0 and '_empty_reason' not in c


def test_nothing_left_after_the_crop_is_the_reason():
    c = cfg([1.0])
    render._iso_surface(volume().clip(normal='x', origin=(99, 0, 0), invert=False), c, lambda *a: None)
    assert 'no cells left' in c['_empty_reason']


def test_an_empty_slice_says_it_missed_the_mesh():
    c = render.deep_merge(render.DEFAULTS, {"slice": {"normal": "z", "origin": [0, 0, 99]}})
    render._slice_surface(volume(), c, lambda *a: None)
    assert 'misses the mesh' in c['_empty_reason']


def test_the_step_line_carries_the_reason(capsys):
    class Steplog:
        notes = {"points": 0, "why": "lambda2 -1 is outside [-0.4, 7.2]"}
        lines = []
    progress = render_cmd._Progress(2, 'iso', '.png', False)
    progress.done(1, 6500, Steplog(), ['a.png', 'b.png'], 1.0)
    out = capsys.readouterr().out
    assert 'empty iso' in out and 'lambda2 -1 is outside [-0.4, 7.2]' in out


def test_a_step_with_points_has_no_reason_on_its_line(capsys):
    class Steplog:
        notes = {"points": 1200}
        lines = []
    render_cmd._Progress(1, 'iso', '.png', False).done(1, 6500, Steplog(), ['a.png'], 1.0)
    assert 'empty' not in capsys.readouterr().out
