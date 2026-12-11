"""
Which keys a `field render --config` may hold.

The renderer takes what it knows and passes over the rest, so a mistyped key
used to change nothing and say nothing. This is the list of what is read, kept
beside DEFAULTS: a new key belongs in both (or in the sets below, for the ones
that have no default), and the templates are tested against it.
"""

import difflib
import re

from . import render

MODES = ("iso", "slice", "layers")

# `field render layers`: what one entry of layers: may hold, and what belongs to
# the picture as a whole.
LAYER_KEYS = ("name", "type", "slice", "contour", "color", "domain", "threshold",
              "surface", "streamlines")
PICTURE_KEYS = ("input", "output", "image", "body", "views", "lights", "axes",
                "annotations")

# The sections one mode reads and the other does not.
ONLY = {"contour": "iso", "slice": "slice", "streamlines": "slice"}

# Sections that are a list of mappings: the keys of one entry.
ENTRY_KEYS = {
    "views": ("name", "camera_file", "position", "focal", "up", "fit", "direction",
              "azimuth", "elevation", "roll", "zoom", "parallel"),
    "lights": ("direction", "position", "focal_point", "distance", "intensity", "type"),
    "annotations.rulers": ("from", "to", "title", "number_labels", "label_format",
                           "font_size_factor"),
}

# Keys of a section that DEFAULTS gives as a single value.
NESTED_KEYS = {
    "streamlines": tuple(render.STREAMLINES),
    "image.ssao": ("radius", "bias", "kernel_size", "blur"),
}


def sections():
    """The top-level keys."""
    return tuple(render.DEFAULTS)


def keys_of(path):
    """The keys a mapping at `path` may hold, or None when it has no fixed set."""
    if path in NESTED_KEYS:
        return NESTED_KEYS[path]
    if path in ENTRY_KEYS:
        return ENTRY_KEYS[path]
    node = render.DEFAULTS
    for part in path.split(".") if path else ():
        node = node.get(part) if isinstance(node, dict) else None
    return tuple(node) if isinstance(node, dict) else None


def _unknown(value, path, label, found):
    """Add to `found` a line for each key under `value` that is not read."""
    if path in ENTRY_KEYS and isinstance(value, list):
        for i, entry in enumerate(value, 1):
            _unknown(entry, path, f"{label}[{i}]", found)
        return
    if not isinstance(value, dict):
        return
    known = keys_of(path)
    if known is None:
        return
    for key, inner in value.items():
        name = f"{label}.{key}" if label else str(key)
        if key not in known:
            near = difflib.get_close_matches(str(key), [str(k) for k in known], n=1)
            hint = f"did you mean {near[0]}?" if near else f"it takes {', '.join(known)}"
            found.append(f"{name} is not read; {hint}")
            continue
        _unknown(inner, f"{path}.{key}" if path else key, name, found)


def _layer_problems(layers):
    """What is wrong with the layers: list, each line naming its layer."""
    if not isinstance(layers, list) or not layers:
        return ["layers: is a list with at least one entry, each starting with a dash"]
    found, names = [], []
    for i, entry in enumerate(layers, 1):
        where = f"layers[{i}]"
        if not isinstance(entry, dict):
            found.append(f"{where} is a mapping of {', '.join(LAYER_KEYS)}")
            continue
        kind = entry.get("type")
        if kind not in ("slice", "iso"):
            found.append(f"{where}.type is slice or iso, not {kind!r}")
        name = entry.get("name")
        if name is not None:
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
                found.append(f"{where}.name is letters, digits, _ . - (it names files), "
                             f"not {name!r}")
            elif name in names:
                found.append(f"{where}.name '{name}' is already used by another layer")
            names.append(name)
        for key, inner in entry.items():
            if key in PICTURE_KEYS:
                found.append(f"{where}.{key} belongs to the picture, not to a layer; "
                             f"put {key}: at the top level")
            elif key not in LAYER_KEYS:
                near = difflib.get_close_matches(str(key), LAYER_KEYS, n=1)
                hint = (f"did you mean {near[0]}?" if near
                        else f"a layer takes {', '.join(LAYER_KEYS)}")
                found.append(f"{where}.{key} is not read; {hint}")
            elif key not in ("name", "type"):
                if kind in ("slice", "iso") and ONLY.get(key, kind) != kind \
                        and inner not in (None, False):
                    article = "an" if ONLY[key] == "iso" else "a"
                    found.append(f"{where}.{key}: is for {article} {ONLY[key]} layer; "
                                 f"this one is type {kind}")
                else:
                    _unknown(inner, key, f"{where}.{key}", found)
    return found


def problems(user_cfg, mode=None):
    """What is wrong with a config's keys, as a list of lines.

    `mode` is "iso" or "slice", which also refuses the other's sections (left
    null they say nothing, and the templates do that) and layers:; "layers",
    which needs layers:; or None, which takes any known section -- what
    `colorbar` is given.
    """
    if "position" in user_cfg and "focal" in user_cfg:
        return ["this is a saved camera view, not a config; give it with --camera"]
    found = []
    rest = {k: v for k, v in user_cfg.items() if k != "layers"}
    _unknown(rest, "", "", found)
    if "layers" in user_cfg:
        if mode in ("iso", "slice"):
            found.append(f"layers: is for `field render layers`; `field render {mode}` "
                         f"does not read it")
        else:
            found += _layer_problems(user_cfg["layers"])
    elif mode == "layers":
        found.append("there is no layers: list; `field render layers` draws what it names")
    for section, owner in ONLY.items():
        # At the top level of a layers config these are what the layers share.
        if mode in ("iso", "slice") and mode != owner \
                and user_cfg.get(section) not in (None, False):
            found.append(f"{section}: is for `field render {owner}`; "
                         f"`field render {mode}` does not read it")
    return found
