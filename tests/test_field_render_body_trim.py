"""body.trim: slice -- the body drawn as its filled cross-section at the cut."""

import numpy as np
import pytest

pv = pytest.importorskip("pyvista")

from src.plt import render

NT, NZ = 72, 9


def radius(theta):
    """A cylinder of radius 0.5 with six grooves 0.1 deep."""
    return 0.5 - 0.1 * np.maximum(0.0, np.cos(6 * theta)) ** 4


def tube(upto=2 * np.pi, centre=(0.0, 0.0)):
    """The wall of a grooved tube along z, from -1 to 1 (open ends)."""
    closed = upto >= 2 * np.pi
    theta = np.linspace(0, upto, NT, endpoint=not closed)
    z = np.linspace(-1, 1, NZ)
    pts = [(centre[0] + radius(t) * np.cos(t), centre[1] + radius(t) * np.sin(t), h)
           for h in z for t in theta]
    faces = []
    for k in range(NZ - 1):
        for i in range(NT if closed else NT - 1):
            j = (i + 1) % NT
            faces += [4, k * NT + i, k * NT + j, (k + 1) * NT + j, (k + 1) * NT + i]
    return pv.PolyData(np.array(pts), np.array(faces))


def outline_area():
    t = np.linspace(0, 2 * np.pi, NT, endpoint=False)
    x, y = radius(t) * np.cos(t), radius(t) * np.sin(t)
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


@pytest.mark.parametrize("z", [0.1, 0.0])          # between rings, and through one
def test_the_section_is_filled_and_follows_the_grooves(z):
    section, why = render.body_section(tube(), (0, 0, 1), (0, 0, z))
    assert why is None
    assert np.allclose(section.points[:, 2], z)
    assert section.area == pytest.approx(outline_area(), rel=1e-6)
    assert section.area < np.pi * 0.25 * 0.97          # the grooves are not bridged


def test_plane_that_misses_and_outline_that_does_not_close():
    assert render.body_section(tube(), (0, 0, 1), (0, 0, 5)) == (None, "the plane misses the body")
    section, why = render.body_section(tube(upto=np.pi), (0, 0, 1), (0, 0, 0.1))
    assert section is None and "does not close" in why


def cfg_for(tmp_path, body, **domain):
    path = tmp_path / "body.vtp"
    body.save(path)
    cfg = render.deep_merge(render.DEFAULTS, {"body": {"vtu": str(path), "trim": "slice"},
                                              "domain": domain})
    cfg["_planes"] = [([0, 0, 1], [0, 0, 0.1])]
    return cfg


def test_the_box_crops_the_filled_section_not_the_outline(tmp_path):
    body = render._load_body(cfg_for(tmp_path, tube(), ymin=0.0), log=lambda m: None)
    assert body.points[:, 1].min() >= -1e-6
    assert body.area == pytest.approx(outline_area() / 2, rel=0.02)


def test_each_plane_has_its_section(tmp_path):
    cfg = cfg_for(tmp_path, tube())
    cfg["_planes"].append(([0, 0, 1], [0, 0, -0.3]))
    body = render._load_body(cfg, log=lambda m: None)
    assert body.area == pytest.approx(2 * outline_area(), rel=1e-6)


def test_an_open_outline_is_said_and_not_drawn(tmp_path):
    said = []
    assert render._load_body(cfg_for(tmp_path, tube(upto=np.pi)), log=said.append) is None
    assert said == ["body not drawn at one plane: the body's outline at the plane does not close"]


def test_slice_remembers_its_planes():
    mesh = pv.ImageData(dimensions=(5, 5, 5), origin=(-2, -2, -2)).cast_to_unstructured_grid()
    cfg = render.deep_merge(render.DEFAULTS, {"slice": {"normal": "z", "count": 3}})
    render._slice_surface(mesh, cfg, log=lambda m: None)
    assert [o[2] for _, o in cfg["_planes"]] == pytest.approx([-1, 0, 1])
    cfg = render.deep_merge(render.DEFAULTS, {"slice": {"normal": "z", "origin": [0, 0, 0.5]}})
    render._slice_surface(mesh, cfg, log=lambda m: None)
    assert cfg["_planes"] == [([0, 0, 1], [0, 0, 0.5])]


@pytest.mark.parametrize("body, mode, word", [
    ({"trim": "slice"}, "iso", "no" ),
    ({"trim": "plane"}, "slice", "'slice' or null"),
    ({"trim": "slice", "variable": "relief"}, "slice", "body.variable"),
])
def test_what_cannot_be_trimmed_is_refused(body, mode, word):
    with pytest.raises(ValueError, match=word):
        render.check_body_trim({"body": body}, mode)


def test_unset_trim_is_fine_in_both_modes():
    for mode in ("iso", "slice"):
        render.check_body_trim({"body": {"trim": None}}, mode)


def test_a_slice_renders_the_section_flat_in_the_body_colour(tmp_path):
    """The picture: grey inside the section, white around, no ring."""
    Image = pytest.importorskip("PIL.Image")
    flow = pv.ImageData(dimensions=(11, 11, 11), spacing=(0.1, 0.1, 0.1),
                        origin=(2, -0.5, -0.5)).cast_to_unstructured_grid()
    flow.point_data["U"] = flow.points[:, 0]
    flow.save(tmp_path / "flow.vtu")                    # far from the body: only its context
    tube().save(tmp_path / "body.vtp")
    prefix = str(tmp_path / "out" / "s")
    cfg = {"input": {"vtu": str(tmp_path / "flow.vtu")},
           "slice": {"normal": "z", "origin": [2.5, 0, 0.1]},
           "body": {"vtu": str(tmp_path / "body.vtp"), "trim": "slice",
                    "color": [0.5, 0.5, 0.5]},
           "output": {"prefix": prefix, "save_vtp": False},
           "color": {"show_scalar_bar": False},
           "axes": {"orientation_axes": False},
           "image": {"resolution": [400, 200]},
           "views": [{"name": "v", "direction": "-z", "up": [0, 1, 0], "parallel": True}]}
    try:
        files = render.render_slice(cfg, log=lambda m: None)
    except RuntimeError as e:
        pytest.skip(f"no off-screen rendering here: {e}")
    pixels = np.array(Image.open(files[0]).convert("RGB")).reshape(-1, 3)
    grey = np.all(np.abs(pixels.astype(int) - 128) <= 2, axis=1)
    white = np.all(pixels == 255, axis=1)
    assert grey.sum() > 500 and white.sum() > 500
