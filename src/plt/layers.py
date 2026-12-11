"""
The `layers:` list of `field render layers`, read into one config per layer.

A layer is a slice or an isosurface with its own surface and look; what it
leaves out comes from the same block at the top level, key by key. The rest of
the config -- output, image, body, views, lights, axes, annotations and the
top-level domain -- is the picture's. The result is the picture's config with
cfg["_layers"] = [{"name", "type", "cfg"}], plain data, so it copies and pickles
like any other.
"""

import copy

from . import render


def default_picture():
    cfg = copy.deepcopy(render.DEFAULTS)
    cfg["output"]["prefix"] = "layers"
    return cfg


def _names(entries):
    """Each layer's name: its own, else slice1, iso1, ... not taken by another."""
    taken = {e["name"] for e in entries if e.get("name")}
    count, names = {}, []
    for entry in entries:
        name = entry.get("name")
        while not name:
            kind = entry["type"]
            count[kind] = count.get(kind, 0) + 1
            if f"{kind}{count[kind]}" not in taken:
                name = f"{kind}{count[kind]}"
        names.append(name)
    return names


def read(user_cfg):
    """A checked layers config (render_config.problems(user_cfg, "layers") is
    empty) -> the picture's config, with its layers in cfg["_layers"]."""
    shared = {k: v for k, v in user_cfg.items() if k != "layers"}
    picture = render.deep_merge(default_picture(), shared)
    entries = user_cfg["layers"]
    layers = []
    for entry, name in zip(entries, _names(entries)):
        base = default_picture()
        if entry["type"] == "slice":
            # A cut plane is shown in the legend's own colours unless asked.
            base["surface"]["lighting"] = False
        own = {k: v for k, v in entry.items() if k not in ("name", "type") and v is not None}
        cfg = render.deep_merge(render.deep_merge(base, shared), own)
        if entry["type"] == "iso":
            cfg["streamlines"] = None           # a top-level one is for the slices
        layers.append({"name": name, "type": entry["type"], "cfg": cfg})
    picture["_layers"] = layers
    return picture
