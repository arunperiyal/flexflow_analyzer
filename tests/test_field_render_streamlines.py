"""streamlines: on a slice -- in-plane lines of the velocity."""

import numpy as np
import pytest

pv = pytest.importorskip("pyvista")
pytest.importorskip("matplotlib")

from src.plt import render, streamlines


def swirl(hole=0.0):
    """Solid-body rotation about the x axis, through at U = 3, on a box."""
    mesh = pv.ImageData(dimensions=(3, 41, 41), spacing=(0.5, 0.05, 0.05),
                        origin=(-0.5, -1, -1)).cast_to_unstructured_grid()
    if hole:
        centres = mesh.cell_centers().points
        mesh = mesh.extract_cells(np.hypot(centres[:, 1], centres[:, 2]) > hole)
    p = mesh.points
    mesh.point_data["U"] = np.full(mesh.n_points, 3.0)
    mesh.point_data["V"] = -p[:, 2]
    mesh.point_data["W"] = p[:, 1]
    return mesh


def lines_of(mesh, normal=(1, 0, 0), subtract=(0, 0, 0)):
    return streamlines.plane_lines(mesh, normal, (0, 0, 0), mesh.bounds, 1.0, subtract)


def test_a_vortex_gives_circles_in_its_plane():
    chains = lines_of(swirl())
    assert len(chains) > 10
    for c in chains:
        assert np.allclose(c[:, 0], 0.0, atol=1e-9)         # in the plane, U ignored
        r = np.hypot(c[:, 1], c[:, 2])
        assert r.max() - r.min() < 0.06


def test_lines_stay_out_of_a_hole():
    r = np.concatenate([np.hypot(c[:, 1], c[:, 2]) for c in lines_of(swirl(hole=0.4))])
    assert r.min() > 0.3


def test_subtracting_a_velocity_moves_the_centre():
    chains = lines_of(swirl(), subtract=(0, 0, 0.5))        # W = y - 0.5: centre at y = 0.5
    closed = [c for c in chains if len(c) > 20 and np.linalg.norm(c[0] - c[-1]) < 0.1]
    spread = [np.hypot(c[:, 1] - 0.5, c[:, 2]) for c in closed]
    assert closed and all(r.max() - r.min() < 0.08 for r in spread)


def test_an_oblique_plane_keeps_the_lines_in_it():
    normal = np.array([1.0, 1.0, 0.0])
    for c in lines_of(swirl(), normal=normal):
        assert np.allclose(c @ normal, 0.0, atol=1e-9)


def test_lines_and_arrows_are_lifted_to_both_sides():
    lines, tips = streamlines.as_polydata(lines_of(swirl()), (1, 0, 0), 2.0, arrows=True)
    assert sorted(set(np.round(lines.points[:, 0], 6))) == [-0.002, 0.002]
    assert tips.n_cells > 0
    assert streamlines.as_polydata(lines_of(swirl()), (1, 0, 0), 2.0, arrows=False)[1] is None


def config(**section):
    return render.deep_merge(render.DEFAULTS, section)


def test_off_unless_asked_and_true_means_the_defaults():
    assert render.streamline_settings(config()) is None
    assert render.streamline_settings(config(streamlines=True)) == render.STREAMLINES
    got = render.streamline_settings(config(streamlines={"density": 3}))
    assert got["density"] == 3 and got["color"] == "black"


@pytest.mark.parametrize("section, mode, word", [
    ({"streamlines": {}}, "iso", "plane of a slice"),
    ({"streamlines": {"densty": 1}}, "slice", "no key densty"),
    ({"streamlines": {"density": 0}}, "slice", "above 0"),
    ({"streamlines": "yes"}, "slice", "mapping"),
    ({"streamlines": {"relative_to_body": True}}, "slice", "body.zone"),
])
def test_what_cannot_be_drawn_is_refused(section, mode, word):
    with pytest.raises(ValueError, match=word):
        render.check_streamlines(config(**section), mode)


def test_a_slice_traces_its_planes_and_draws_them(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    swirl().save(tmp_path / "flow.vtu")
    cfg = {"input": {"vtu": str(tmp_path / "flow.vtu")},
           "slice": {"normal": "x", "origin": [0, 0, 0]},
           "color": {"variable": "U", "range": [0, 6], "show_scalar_bar": False},
           "streamlines": {"color": [1.0, 0.0, 1.0], "width": 2},
           "output": {"prefix": str(tmp_path / "out" / "s"), "save_vtp": False},
           "axes": {"orientation_axes": False},
           "image": {"resolution": [300, 300]},
           "views": [{"name": "v", "direction": "-x", "up": [0, 1, 0], "parallel": True}]}
    said = []
    try:
        files = render.render_slice(cfg, log=said.append)
    except RuntimeError as e:
        pytest.skip(f"no off-screen rendering here: {e}")
    assert any(m.startswith("streamlines:") for m in said)
    pixels = np.array(Image.open(files[0]).convert("RGB")).astype(int).reshape(-1, 3)
    magenta = (pixels[:, 0] > 180) & (pixels[:, 1] < 80) & (pixels[:, 2] > 180)
    assert magenta.sum() > 1000


def test_no_velocity_in_the_data_is_said():
    mesh = swirl()
    del mesh.point_data["W"]
    cfg = config(streamlines={})
    cfg["_planes"] = [([1, 0, 0], [0, 0, 0])]
    said = []
    render._streamlines(mesh, mesh.slice(normal="x"), cfg, said.append, said.append)
    assert "_streamlines" not in cfg and "no W" in said[0]


def moving_body(tmp_path, **velocity):
    body = pv.Cylinder(direction=(1, 0, 0), radius=0.2, height=1.0, resolution=24,
                       capping=False).triangulate()
    for name, value in velocity.items():
        body.point_data[name] = np.full(body.n_points, value)
    body.save(tmp_path / "body.vtp")
    return str(tmp_path / "body.vtp")


def test_relative_to_body_takes_the_wall_velocity(tmp_path):
    cfg = config(body={"vtu": moving_body(tmp_path, U=0.0, V=-0.3, W=0.1)})
    got = render._body_velocity(cfg, [1, 0, 0], [0, 0, 0], warn=pytest.fail)
    assert got == pytest.approx([0.0, -0.3, 0.1])


@pytest.mark.parametrize("case", ["no body", "no velocity", "plane misses"])
def test_relative_to_body_without_a_velocity_is_said(tmp_path, case):
    velocity = {"no velocity": {}, "plane misses": {"U": 0.0, "V": 1.0, "W": 0.0}}
    vtu = None if case == "no body" else moving_body(tmp_path, **velocity[case])
    said = []
    origin = [5, 0, 0] if case == "plane misses" else [0, 0, 0]
    got = render._body_velocity(config(body={"vtu": vtu}), [1, 0, 0], origin, said.append)
    assert not got.any() and "not relative to the body" in said[0]


def test_a_sweep_style_config_subtracts_it_when_tracing(tmp_path):
    mesh = swirl()
    cfg = config(streamlines={"relative_to_body": True, "density": 1.0},
                 body={"vtu": moving_body(tmp_path, U=0.0, V=0.0, W=0.5)})
    cfg["_planes"] = [([1, 0, 0], [0, 0, 0])]
    render._streamlines(mesh, mesh.slice(normal="x"), cfg, lambda m: None, pytest.fail)
    (_, chains), = cfg["_streamlines"]
    closed = [c for c in chains if len(c) > 20 and np.linalg.norm(c[0] - c[-1]) < 0.1]
    assert closed and all(np.ptp(np.hypot(c[:, 1] - 0.5, c[:, 2])) < 0.08 for c in closed)
