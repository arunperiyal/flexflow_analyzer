"""`field render layers`: several surfaces in one picture."""

import numpy as np
import pytest
import yaml

from src.plt import layers, render, render_config

TWO = """
color: {variable: U, range: [0, 6]}
domain: {zmin: -0.5, zmax: 0.5}
streamlines: {density: 1}
layers:
  - type: slice
    slice: {normal: x, origin: [0, 0, 0]}
  - name: shell
    type: iso
    contour: {variable: R, isosurfaces: [0.5]}
    color: {variable: V}
    domain: {zmin: 0}
"""


def said(cfg, mode="layers"):
    return render_config.problems(cfg, mode)


def test_a_layer_takes_what_it_leaves_out_from_the_top():
    cfg = layers.read(yaml.safe_load(TWO))
    assert said(yaml.safe_load(TWO)) == []
    plane, shell = cfg["_layers"]
    assert (plane["name"], shell["name"]) == ("slice1", "shell")
    assert plane["cfg"]["color"]["variable"] == "U"
    assert shell["cfg"]["color"] == {**plane["cfg"]["color"], "variable": "V"}
    assert (shell["cfg"]["domain"]["zmin"], shell["cfg"]["domain"]["zmax"]) == (0, 0.5)
    assert cfg["domain"]["zmin"] == -0.5                    # the picture's is untouched
    assert plane["cfg"]["surface"]["lighting"] is False
    assert shell["cfg"]["surface"]["lighting"] is None
    assert plane["cfg"]["streamlines"] and shell["cfg"]["streamlines"] is None
    assert cfg["output"]["prefix"] == "layers"


def test_default_names_skip_the_ones_taken():
    entries = [{"type": "iso"}, {"type": "iso", "name": "iso1"}, {"type": "slice"}]
    assert layers._names(entries) == ["iso2", "iso1", "slice1"]


@pytest.mark.parametrize("text, line", [
    ("color: {}", "there is no layers: list"),
    ("layers: []", "at least one entry"),
    ("layers: [{type: plane}]", "layers[1].type is slice or iso"),
    ("layers: [{type: slice, views: []}]", "layers[1].views belongs to the picture"),
    ("layers: [{type: slice, colour: {}}]", "layers[1].colour is not read; did you mean color?"),
    ("layers: [{type: slice, color: {rnage: [0, 1]}}]", "layers[1].color.rnage"),
    ("layers: [{type: iso, slice: {normal: x}}]", "layers[1].slice: is for a slice layer"),
    ("layers: [{type: slice, contour: {variable: U}}]", "is for an iso layer"),
    ("layers: [{type: iso, name: a}, {type: iso, name: a}]", "already used"),
    ("layers: [{type: iso, name: a/b}]", "it names files"),
])
def test_what_is_wrong_names_the_layer_and_key(text, line):
    (got,) = said(yaml.safe_load(text))
    assert line in got


def test_layers_belong_to_layers_and_colorbar_takes_them():
    cfg = yaml.safe_load(TWO)
    assert any("is for `field render layers`" in p for p in said(cfg, "slice"))
    assert said(cfg, None) == []


def flow(tmp_path):
    """A box with a vortex about x and a radius field to contour."""
    pv = pytest.importorskip("pyvista")
    mesh = pv.ImageData(dimensions=(21, 21, 21), spacing=(0.1, 0.1, 0.1),
                        origin=(-1, -1, -1)).cast_to_unstructured_grid()
    p = mesh.points
    mesh.point_data["U"] = p[:, 1] + 3.0
    mesh.point_data["V"] = -p[:, 2]
    mesh.point_data["W"] = p[:, 1]
    mesh.point_data["R"] = np.linalg.norm(p, axis=1)
    mesh.save(tmp_path / "flow.vtu")
    return str(tmp_path / "flow.vtu")


def picture(tmp_path, text, **extra):
    cfg = yaml.safe_load(text)
    cfg.update(extra)
    assert said(cfg) == []
    cfg = layers.read(cfg)
    cfg["input"]["vtu"] = flow(tmp_path)
    return cfg


def test_each_layer_has_its_own_crop_from_one_read(tmp_path, monkeypatch):
    cfg = picture(tmp_path, TWO)
    reads = []
    real = render.read_mesh
    monkeypatch.setattr(render, "read_mesh",
                        lambda *a, **k: reads.append(1) or real(*a, **k))
    plane, shell = layers.build(cfg, log=lambda m: None)
    assert len(reads) == 1
    assert (plane.name, shell.name) == ("slice1", "shell")
    assert plane.surf.bounds[4] == pytest.approx(-0.5)
    assert shell.surf.bounds[4] == pytest.approx(0.0)
    assert plane.cfg["_streamlines"] and not shell.cfg.get("_streamlines")
    assert "_streamlines" not in cfg["_layers"][0]["cfg"]       # the given one is kept


def test_an_empty_layer_is_said_and_kept(tmp_path):
    cfg = picture(tmp_path, TWO)
    cfg["_layers"][1]["cfg"]["contour"]["isosurfaces"] = [99]
    heard = []
    plane, shell = layers.build(cfg, log=lambda m: None, warn=heard.append)
    assert shell.empty and not plane.empty
    assert any(h.startswith("layer shell: empty") for h in heard)


PLANES = """
color: {variable: U, range: [0, 6]}
body: {zone: cyl, trim: slice}
layers:
  - {type: slice, slice: {normal: x, origin: [0, 0, 0]}}
  - {type: slice, slice: {normal: -x, origin: [0, 0.3, 0]}}
"""


def test_body_trim_needs_slices_in_one_plane(tmp_path):
    cfg = picture(tmp_path, PLANES)
    layers.check(cfg)
    layers.build(cfg, log=lambda m: None)
    assert cfg["_planes"][0][0] == [1.0, 0.0, 0.0]
    cfg["_layers"][1]["cfg"]["slice"]["origin"] = [0.2, 0, 0]
    with pytest.raises(ValueError, match="one plane"):
        layers.build(cfg, log=lambda m: None)
    with pytest.raises(ValueError, match="shell is not one"):
        mixed = picture(tmp_path, TWO)
        mixed["body"]["trim"] = "slice"
        layers.check(mixed)
