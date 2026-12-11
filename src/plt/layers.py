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


# surface: keys a kind of layer does not take from the top level.
_NOT_FOR = {"slice": ("wall_gap",), "iso": ("fade_weak",)}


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
        cfg = render.deep_merge(base, shared)
        # What the top level sets for the other kind of layer is not this one's.
        for key in _NOT_FOR[entry["type"]]:
            cfg["surface"][key] = None
        cfg = render.deep_merge(cfg, own)
        if entry["type"] == "iso":
            cfg["streamlines"] = None           # a top-level one is for the slices
        layers.append({"name": name, "type": entry["type"], "cfg": cfg})
    picture["_layers"] = layers
    if "views" not in user_cfg:
        picture["views"] = _default_views(layers)
    return picture


def _default_views(layers):
    """Slices that share a normal are looked at along it; anything else gets the
    views of `iso`."""
    import numpy as np

    if all(layer["type"] == "slice" for layer in layers):
        normals = [np.asarray(render._normal_vector(layer["cfg"]["slice"]["normal"]),
                              dtype=float) for layer in layers]
        parallel = all(np.linalg.norm(np.cross(n, normals[0])) < 1e-9 for n in normals[1:])
        direction = render.view_direction_for(layers[0]["cfg"]["slice"]["normal"])
        if parallel and direction:
            return [{"name": "plane", "direction": direction, "parallel": True}]
    return copy.deepcopy(render.DEFAULTS["views"])


def check(picture):
    """ValueError for what a layer or the picture asks that cannot be drawn."""
    for layer in picture["_layers"]:
        try:
            render.check_streamlines(layer["cfg"], layer["type"])
            render.check_surface(layer["cfg"], layer["type"])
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
        if not all(render.same_plane(planes[0], p) for p in planes[1:]):
            raise ValueError("body.trim: slice needs every slice layer in one plane; "
                             "leave body.trim null")
        picture["_planes"] = planes[:1]
    return built
