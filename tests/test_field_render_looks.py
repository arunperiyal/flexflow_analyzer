"""surface.fade_weak, surface.wall_gap and surface.color."""

import numpy as np
import pytest
import yaml

from src.plt import layers, render


def config(**surface):
    return render.deep_merge(render.DEFAULTS, {"surface": surface})


@pytest.mark.parametrize("fade", [[1], [2, 1], [-1, 1], "weak", [1, 1]])
def test_fade_weak_is_two_rising_numbers(fade):
    with pytest.raises(ValueError, match="low < high"):
        render.check_surface(config(fade_weak=fade), "slice")


def test_fade_weak_is_for_a_slice():
    render.check_surface(config(fade_weak=[0, 1]), "slice")
    with pytest.raises(ValueError, match="slice"):
        render.check_surface(config(fade_weak=[0, 1]), "iso")


def test_opacity_rises_with_the_size_of_the_value_whatever_its_sign():
    got = render.fade_opacity([-3, -1.5, 0, 1, 1.5, 3], 1, 2, opacity=0.8)
    assert got == pytest.approx([0.8, 0.4, 0, 0, 0.4, 0.8])


def test_a_top_level_fade_is_for_the_slice_layers_only():
    cfg = layers.read({"surface": {"fade_weak": [0, 1]},
                       "layers": [{"type": "slice"}, {"type": "iso"}]})
    layers.check(cfg)
    assert [la["cfg"]["surface"]["fade_weak"] for la in cfg["_layers"]] == [[0, 1], None]
    cfg = layers.read({"layers": [{"type": "iso", "surface": {"fade_weak": [0, 1]}}]})
    with pytest.raises(ValueError, match="layer iso1.*fade_weak"):
        layers.check(cfg)


def step_field(tmp_path):
    """A box where A is 0 for y < 0 and 5 for y > 0."""
    pv = pytest.importorskip("pyvista")
    mesh = pv.ImageData(dimensions=(11, 41, 41), spacing=(0.2, 0.05, 0.05),
                        origin=(-1, -1, -1)).cast_to_unstructured_grid()
    mesh.point_data["A"] = np.where(mesh.points[:, 1] > 0, 5.0, 0.0)
    mesh.save(tmp_path / "step.vtu")
    return str(tmp_path / "step.vtu")


def shot(tmp_path, cfg, mode="slice"):
    Image = pytest.importorskip("PIL.Image")
    cfg = render.deep_merge({
        "image": {"resolution": [200, 200]}, "axes": {"orientation_axes": False},
        "output": {"prefix": str(tmp_path / "out" / "p"), "save_vtp": False},
        "views": [{"name": "v", "direction": "+x", "up": [0, 0, 1], "parallel": True}]}, cfg)
    try:
        files = {"slice": render.render_slice, "iso": render.render_iso,
                 "layers": render.render_layers}[mode](cfg, log=lambda m: None)
    except RuntimeError as e:
        pytest.skip(f"no off-screen rendering here: {e}")
    return np.array(Image.open(files[0]).convert("RGB")).astype(int)


def test_a_faded_slice_shows_the_background_where_the_value_is_weak(tmp_path):
    base = {"input": {"vtu": step_field(tmp_path)},
            "slice": {"normal": "x", "origin": [0, 0, 0]},
            "color": {"variable": "A", "preset": "winter", "range": [0, 5],
                      "show_scalar_bar": False},
            "image": {"background": [1.0, 0.0, 0.0]},
            "surface": {"lighting": False}}
    plain = shot(tmp_path, base)
    faded = shot(tmp_path, render.deep_merge(base, {"surface": {"fade_weak": [1, 2]}}))
    left, right = (100, 55), (100, 145)
    assert plain[left][2] > 200 and plain[right][1] > 200       # blue, then green
    assert faded[left][0] > 200 and faded[left][2] < 60         # the red behind
    assert faded[right][1] > 200


def wall(tmp_path):
    """A field R = distance from the x axis, and a body of radius 0.3 round it."""
    pv = pytest.importorskip("pyvista")
    mesh = pv.ImageData(dimensions=(11, 41, 41), spacing=(0.2, 0.05, 0.05),
                        origin=(-1, -1, -1)).cast_to_unstructured_grid()
    p = mesh.points
    mesh.point_data["R"] = np.hypot(p[:, 1], p[:, 2])
    mesh.point_data["S"] = p[:, 1]
    mesh.save(tmp_path / "wall.vtu")
    body = pv.Cylinder(direction=(1, 0, 0), radius=0.3, height=2.4, resolution=90,
                       capping=False).triangulate()
    body.cast_to_unstructured_grid().save(tmp_path / "body.vtu")
    return str(tmp_path / "wall.vtu"), str(tmp_path / "body.vtu")


def gapped(tmp_path, value, gap, **body):
    vtu, tube = wall(tmp_path)
    cfg = {"input": {"vtu": vtu}, "body": {"vtu": tube, **body},
           "contour": {"variable": "S", "isosurfaces": [value]},
           "color": {"variable": "R"}, "surface": {"wall_gap": gap}}
    return render.build_surface(cfg, "iso", log=lambda m: None)


def test_wall_gap_removes_what_is_near_the_body(tmp_path):
    _, surf = gapped(tmp_path, 0.0, 0.2)            # the plane y = 0, through the body
    radius = np.hypot(surf.points[:, 1], surf.points[:, 2])
    outside = radius[radius > 0.3]
    assert outside.min() == pytest.approx(0.5, abs=0.02)
    assert radius.max() > 0.9


def test_wall_gap_that_leaves_nothing_is_said(tmp_path):
    cfg, surf = gapped(tmp_path, 0.35, 5.0)
    assert surf.n_points == 0 and "wall_gap 5" in cfg["_empty_reason"]


def test_wall_gap_needs_an_isosurface_and_a_body():
    with pytest.raises(ValueError, match="body.zone"):
        render.check_surface(config(wall_gap=0.2), "iso")
    with_body = render.deep_merge(config(wall_gap=0.2), {"body": {"zone": "cyl"}})
    render.check_surface(with_body, "iso")
    with pytest.raises(ValueError, match="isosurface"):
        render.check_surface(with_body, "slice")
    with pytest.raises(ValueError, match="above 0"):
        render.check_surface(render.deep_merge(with_body, {"surface": {"wall_gap": 0}}),
                             "iso")


@pytest.mark.parametrize("value", ["not a colour", [1, 2], 5, "#12"])
def test_what_is_not_a_colour_is_refused(value):
    with pytest.raises(ValueError, match="surface.color"):
        render.check_surface(config(color=value), "iso")


def test_colours_by_name_hex_and_triple():
    assert render.plain_color("light gray") == [0.82, 0.82, 0.82]
    assert render.plain_color("#ff0000") == [1.0, 0.0, 0.0]
    assert render.plain_color([0, 255, 0]) == [0.0, 1.0, 0.0]


def test_a_plain_surface_needs_no_variable_and_has_no_legend(tmp_path):
    base = {"input": {"vtu": step_field(tmp_path)},
            "slice": {"normal": "x", "origin": [0, 0, 0]},
            "color": {"variable": "no_such_variable"},
            "surface": {"color": "#ff00ff", "lighting": False}}
    img = shot(tmp_path, base)
    assert (img[100, 100] == [255, 0, 255]).all()
    assert not (img[150:] == [0, 0, 0]).all(axis=2).any()       # no legend text
    cfg = render.deep_merge(render.DEFAULTS, base)
    assert render.scalar_bars([render.Layer(cfg, None, "a")]) == [None]


def test_a_plain_colour_cannot_be_faded():
    with pytest.raises(ValueError, match="surface.color null"):
        render.check_surface(config(color="red", fade_weak=[0, 1]), "slice")
