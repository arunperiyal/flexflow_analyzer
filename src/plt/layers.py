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


def check(picture):
    """ValueError for what a layer or the picture asks that cannot be drawn."""
    for layer in picture["_layers"]:
        try:
            render.check_streamlines(layer["cfg"], layer["type"])
            render.followed_axes(layer["cfg"]["domain"])
        except ValueError as e:
            raise ValueError(f"layer {layer['name']}: {e}") from e
    trim = picture["body"].get("trim")
    if trim is None:
        return
    iso = [layer["name"] for layer in picture["_layers"] if layer["type"] != "slice"]
    if iso:
        raise ValueError(f"body.trim: slice cuts the body to the plane of the slices; "
                         f"layer {', '.join(iso)} is not one. Leave body.trim null")
    render.check_body_trim(picture, "slice")


def _one_plane(planes):
    """The plane all of `planes` [(normal, origin)] lie in, or None."""
    import numpy as np

    normal, origin = (np.asarray(v, dtype=float) for v in planes[0])
    normal = normal / np.linalg.norm(normal)
    for n, o in planes[1:]:
        n = np.asarray(n, dtype=float) / np.linalg.norm(n)
        off = abs(np.dot(np.asarray(o, dtype=float) - origin, normal))
        if np.linalg.norm(np.cross(n, normal)) > 1e-6 or off > 1e-6:
            return None
    return planes[0]


def _named(log, name):
    return lambda message: log(f"layer {name}: {message}")


def build(picture, log=print, warn=None):
    """Every layer's surface, from one read of the .vtu. An empty one is said,
    and kept (it is left out of the drawing). Returns render.Layer objects."""
    warn = warn or log
    wanted = []
    for layer in picture["_layers"]:
        wanted += render.wanted_variables(layer["cfg"], layer["type"])
    mesh = render.read_mesh(picture["input"]["vtu"], wanted,
                            picture["input"].get("cache_derived"), log)
    built = []
    for layer in picture["_layers"]:
        name = layer["name"]
        # A copy: building writes what it found into the config, and a sweep
        # reuses the one given.
        cfg = copy.deepcopy(layer["cfg"])
        one = render.build_layer(mesh, cfg, layer["type"], _named(log, name),
                                 _named(warn, name))
        one.name = name
        if one.empty:
            warn(f"layer {name}: empty" + (f" ({cfg['_empty_reason']})"
                                           if cfg.get("_empty_reason") else ""))
        built.append(one)
    if picture["body"].get("trim") == "slice":
        planes = [p for one in built for p in one.cfg["_planes"]]
        plane = _one_plane(planes)
        if plane is None:
            raise ValueError("body.trim: slice needs every slice layer in one plane; "
                             "leave body.trim null")
        picture["_planes"] = [plane]
    return built
