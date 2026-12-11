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
