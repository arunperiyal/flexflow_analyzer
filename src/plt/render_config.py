"""
Which keys a `field render --config` may hold.

The renderer takes what it knows and passes over the rest, so a mistyped key
used to change nothing and say nothing. This is the list of what is read, kept
beside DEFAULTS: a new key belongs in both (or in the sets below, for the ones
that have no default), and the templates are tested against it.
"""

import difflib

from . import render

MODES = ("iso", "slice")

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


def problems(user_cfg, mode=None):
    """What is wrong with a config's keys, as a list of lines.

    `mode` is "iso" or "slice", which also refuses the other's sections (left
    null they say nothing, and the templates do that); None takes any known
    section, which is what `colorbar` is given.
    """
    if "position" in user_cfg and "focal" in user_cfg:
        return ["this is a saved camera view, not a config; give it with --camera"]
    found = []
    _unknown(user_cfg, "", "", found)
    for section, owner in ONLY.items():
        if mode in MODES and mode != owner and user_cfg.get(section) not in (None, False):
            found.append(f"{section}: is for `field render {owner}`; "
                         f"`field render {mode}` does not read it")
    return found
