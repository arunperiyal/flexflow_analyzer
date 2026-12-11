"""
render.py  --  PNGs from a .vtu, via pyvista (config-driven).

Pure-pip replacement for the old ParaView/pvpython renderer: read a VTU, crop
the domain, cut a surface out of it, colour that, and write offscreen PNGs from
one or more camera views. pyvista (and vtk) are imported lazily so the rest of
the `plt` package works without them.

A picture is a list of layers (a cut surface with its colour scale, shading and
streamlines: Layer) in one scene (camera, lights, body, annotations):
render_scene. `iso` and `slice` give it a list of one.

Two surfaces are offered, and they differ in one step only -- `contour` versus
`slice`. Everything on either side of that (the crop, the threshold, the colour
map, the cameras, the screenshots) is shared: read_mesh -> build_layer ->
render_scene.

A third entry point, render_colorbar, renders no surface at all: it draws the
`color:` block's scale on its own, as a standalone legend for a figure that
would rather not carry one baked in. It needs matplotlib only, not pyvista.

Config schema (dict; missing keys fall back to DEFAULTS):
    input    : vtu
    output   : prefix, save_vtp, html
    image    : resolution [W,H], background (name or RGB 0-1), transparent
    contour  : variable, isosurfaces [..] (null: taken from the data)  (iso mode)
    slice    : normal, origin, count              (slice mode)
    color    : variable, preset (matplotlib cmap or ParaView preset name),
               range [min,max], levels, log_scale, title, show_scalar_bar,
               text_color, orientation (vertical/horizontal -- colorbar mode)
    domain   : xmin/xmax/ymin/ymax/zmin/zmax   (box crop before contouring)
    threshold: variable, min, max
    surface  : opacity, show_edges
    axes     : orientation_axes, bounds_grid
    lights   : list; each {direction|position, intensity, distance} -- a raking
               light is what makes a groove or a strake read as relief
    body     : zone, color, variable, opacity, show_edges + the shading keys
    annotations: rulers [{from: [x,y,z], to: [x,y,z], title}]
    views    : list; each view picks ONE of camera_file / direction /
               position+focal+up / azimuth+elevation+roll ; optional zoom, parallel

`field render` refuses a --config key that is not read, and a section of the
other mode (render_config.py). A new key belongs there too.
"""
import copy
import os
import sys

from . import streamlines
from .camera import load_camera, save_camera

NO_DISPLAY_HELP = """\
picking a camera needs a window to orbit in, and there is no display here.
    A virtual framebuffer does not help -- you have to see it.
    Do it where there is a screen, then carry the file:
      - on your own machine, or over `ssh -X`, run the --pick-camera above
      - copy the .yml next to the case on this machine
      - render the sweep headless with --camera <that file>"""

HEADLESS_HELP = """\
    There is also no display on this machine, which *may* be the cause if the
    error above does not explain itself. Off-screen rendering still needs a GL
    context. Ways out:
      - write the surface instead of a picture: --output NAME.vtp (or .vtu/.csv),
        which opens no plotter and needs no GL at all
      - install xvfb (apt install xvfb); it is picked up automatically
      - run over `ssh -X`, or on a machine with a display"""

DEFAULTS = {
    # cache_derived: write a computed variable (lambda2) back into the .vtu,
    # so a re-render costs nothing instead of the ~15s it takes to work out.
    "input":   {"vtu": None, "cache_derived": True},
    # geometry: an explicit path for the cut surface (set by --output NAME.vtp);
    # images: False writes only that, and never constructs a Plotter.
    # html: an orbitable page instead of PNGs (set by --output NAME.html).
    "output":  {"prefix": "iso", "save_vtp": True, "geometry": None,
                "images": True, "image_path": None, "html": None},
    # ssao: true, or a mapping of its options (radius, bias, kernel_size, blur).
    # Darkens crevices, which is how relief shows on a face lit head-on.
    "image":   {"resolution": [1600, 1000], "background": [1.0, 1.0, 1.0],
                "transparent": False, "ssao": None},
    # isosurfaces: null lets the value be taken from the data. No constant can
    # serve as a default here -- see _default_isovalue.
    "contour": {"variable": "QCriterion", "isosurfaces": None},
    # normal: an axis name or a vector; origin: null = the mesh centre;
    # count > 1: that many planes evenly spaced along the normal instead of one.
    "slice":   {"normal": "z", "origin": None, "count": 1},
    # In-plane streamlines over the cut: null = none, else a mapping of the
    # keys of STREAMLINES (true or {} = all as there). See plt/streamlines.py.
    "streamlines": None,
    # A surface zone drawn alongside for context -- the body the vortices are
    # shedding from. `vtu` is filled in per timestep by the command layer,
    # because a deforming body moves and cannot be converted once and reused.
    # Shading as for the surface: on a solid colour it is the only thing that
    # shows the body's shape. See _add_body.
    "body":    {"zone": None, "vtu": None, "color": "lightgray", "variable": None,
                "opacity": 1.0, "show_edges": False, "lighting": None,
                "ambient": None, "diffuse": None, "specular": None,
                "specular_power": None, "smooth_shading": None,
                # trim: "slice" fills the body's cross-section at the cut
                # plane instead of drawing its surface. See body_sections.
                "trim": None,
                # feature_edges: outline creases sharper than N degrees.
                "feature_edges": None, "edge_color": None, "edge_width": 2.0,
                # variable: "relief" is computed from the body's own geometry.
                "preset": None, "range": None, "show_scalar_bar": None},
    # levels: N discrete colour bands instead of a continuous ramp, the way
    # Tecplot and ParaView band a contour legend. null = continuous.
    "color":   {"variable": "U", "preset": "coolwarm", "range": None,
                "levels": None, "log_scale": False, "title": None,
                "show_scalar_bar": True, "text_color": [0.0, 0.0, 0.0],
                # colorbar mode only: which way the standalone legend runs.
                "orientation": "vertical"},
    # relative_to: a surface zone the box follows. The bounds of the axes in
    # `follow` (all three when null) are then offsets from that zone's centre,
    # found afresh each timestep. See follow_body.
    "domain":  {"xmin": None, "xmax": None, "ymin": None, "ymax": None,
                "zmin": None, "zmax": None, "relative_to": None, "follow": None},
    "threshold": {"variable": None, "min": None, "max": None},
    # Shading. Everything below opacity/show_edges is left to pyvista unless
    # set, so a config that says nothing renders exactly as it always did.
    # lighting: false gives the colormap's colours flat, matching the legend
    # swatch exactly; ambient lifts the shadowed side while keeping the form.
    "surface": {"opacity": 1.0, "show_edges": False, "lighting": None,
                "ambient": None, "diffuse": None, "specular": None,
                "specular_power": None, "smooth_shading": None,
                # fade_weak: [low, high], a slice is see-through where the
                # colour variable is weak. See fade_opacity.
                "fade_weak": None,
                # wall_gap: D, an isosurface is not drawn nearer than D to the
                # body of body.zone. See apply_wall_gap.
                "wall_gap": None,
                # color: one colour (name, #rrggbb or [r, g, b]) instead of the
                # colour variable; no legend.
                "color": None},
    # bounds_grid: a labelled box around the data, to read coordinates off when
    # you do not yet know where to put a ruler.
    "axes":    {"orientation_axes": True, "bounds_grid": False},
    # Dimension lines: each {from: [x,y,z], to: [x,y,z]} draws a ruler between
    # two points of the mesh's own coordinates, with the distance labelled.
    "annotations": {"rulers": []},
    # Lights. Empty keeps VTK's default kit, which lights from the camera and so
    # flattens exactly the relief a raking light reveals. See _add_lights.
    "lights": [],
    "views": [
        {"name": "iso", "azimuth": 30, "elevation": 20, "roll": 0, "zoom": 1.0},
        {"name": "xy",  "direction": "+z", "up": [0, 1, 0]},
        {"name": "xz",  "direction": "-y", "up": [0, 0, 1]},
        {"name": "yz",  "direction": "+x", "up": [0, 0, 1]},
    ],
}

# Floats throughout, deliberately: these are 0-1 fractions, and pyvista reads an
# *integer* triple as 0-255 instead. [1, 1, 1] therefore renders as near-black
# rather than white -- which is exactly what "background: white" used to do.
NAMED_COLORS = {
    "white": [1.0, 1.0, 1.0], "black": [0.0, 0.0, 0.0], "gray": [0.5, 0.5, 0.5],
    "grey": [0.5, 0.5, 0.5], "lightgray": [0.82, 0.82, 0.82],
    "lightgrey": [0.82, 0.82, 0.82],
}
# ParaView preset name -> matplotlib colormap (fall through to the given name)
PRESET_CMAP = {
    "Cool to Warm": "coolwarm", "Cool to Warm (Extended)": "coolwarm",
    "Viridis (matplotlib)": "viridis", "Jet": "jet",
    "Rainbow Desaturated": "turbo", "Black-Body Radiation": "inferno",
    # Tecplot's name for it, and ParaView's for the same sweep.
    "Small Rainbow": "small_rainbow", "Blue to Red Rainbow": "small_rainbow",
}

# Tecplot's "Small Rainbow", which is what its figures are drawn in and so what
# a plot has to use to sit beside one. Read off a Tecplot legend: every band is
# fully saturated (S = V = 1) and the hue steps evenly from 240 degrees at the
# low end to 0 at the high end -- blue, cyan, green, yellow, red. Nothing more
# to it than that arc of the colour wheel.
#
# matplotlib has no equivalent: hsv walks the *whole* wheel and wraps back to
# red, so its two ends are the same colour, and jet's ends are dark rather than
# pure. Generating the arc directly is both exact and free of a dependency --
# the alternative was borrowing an approximation from vispy.
SMALL_RAINBOW = "small_rainbow"
# Vortex criteria that are NEGATIVE inside a core. QCriterion and its relatives
# are positive there, and lambda2 is the odd one out: contouring it at a
# positive value picks out the fluid *outside* every vortex in the domain.
NEGATIVE_IN_CORE = ("lambda2",)

DIRS = {"+x": [1, 0, 0], "-x": [-1, 0, 0], "+y": [0, 1, 0],
        "-y": [0, -1, 0], "+z": [0, 0, 1], "-z": [0, 0, -1]}
DEFAULT_UP = {"+z": [0, 1, 0], "-z": [0, 1, 0], "+x": [0, 0, 1],
              "-x": [0, 0, 1], "+y": [0, 0, 1], "-y": [0, 0, 1]}


# A plane is invisible edge-on, so the stock four views are wrong for a slice:
# a cut with normal +z shows nothing from the xz and yz views. One view down the
# normal, in parallel projection, is the picture a slice is actually for.
SLICE_VIEWS = [{"name": "plane", "direction": "+z", "parallel": True}]


def default_config(mode="iso"):
    """The default config, with the views that suit the mode."""
    cfg = copy.deepcopy(DEFAULTS)
    if mode == "slice":
        cfg["output"]["prefix"] = "slice"
        cfg["views"] = copy.deepcopy(SLICE_VIEWS)
    elif mode == "colorbar":
        # A legend strip sitting in a LaTeX figure wants no white box around
        # it; a full scene defaults the other way, which is why this is a
        # per-mode override rather than a change to DEFAULTS itself.
        cfg["image"]["transparent"] = True
    return cfg


def view_direction_for(normal):
    """The camera direction that looks a plane of this normal in the face.

    Axis-aligned normals only; an oblique cut keeps whatever view is configured,
    since there is no named direction for it.
    """
    vec = _normal_vector(normal)
    nonzero = [i for i, c in enumerate(vec) if c]
    if len(nonzero) != 1:
        return None
    i = nonzero[0]
    return ("+" if vec[i] > 0 else "-") + "xyz"[i]


def deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def to_rgb(c):
    """A colour name or triple -> [r, g, b] as 0-1 floats.

    Both conventions are accepted, because both get written in config files:
    0-1 fractions and 0-255 bytes. Anything above 1 must be the latter. The
    result is always floats, since an int triple means 0-255 downstream and
    would turn a white background black.
    """
    if isinstance(c, str):
        c = NAMED_COLORS.get(c.lower().replace(" ", ""), [1.0, 1.0, 1.0])
    vals = [float(v) for v in c][:3]
    return [v / 255.0 for v in vals] if any(v > 1.0 for v in vals) else vals


def _small_rainbow(n=256):
    """The 240..0 degree hue arc at full saturation, as a matplotlib colormap."""
    import colorsys
    from matplotlib.colors import LinearSegmentedColormap

    colors = [colorsys.hsv_to_rgb((2.0 / 3.0) * (1.0 - i / (n - 1.0)), 1.0, 1.0)
              for i in range(n)]
    return LinearSegmentedColormap.from_list(SMALL_RAINBOW, colors, N=n)


def register_colormaps():
    """Add FlexFlow's own colormaps to matplotlib. Idempotent; returns names.

    Registered rather than passed as an object, so the name works everywhere a
    matplotlib name does -- a config file, `field list --color`, and the _r
    suffix that reverses any other map.
    """
    names = (SMALL_RAINBOW, SMALL_RAINBOW + "_r")
    try:
        import matplotlib
    except ImportError:
        return ()
    if all(n in matplotlib.colormaps for n in names):
        return names
    cmap = _small_rainbow()
    for c in (cmap, cmap.reversed(name=SMALL_RAINBOW + "_r")):
        if c.name not in matplotlib.colormaps:
            matplotlib.colormaps.register(c)
    return names


def to_cmap(name):
    register_colormaps()          # ours must exist before the name is resolved
    return PRESET_CMAP.get(name, name)


def _apply_domain_clip(mesh, dom):
    # (key, axis, invert): invert=False keeps the +normal side (>= bound),
    #                      invert=True keeps the -normal side (<= bound)
    for key, axis, invert in (("xmin", "x", False), ("ymin", "y", False), ("zmin", "z", False),
                              ("xmax", "x", True), ("ymax", "y", True), ("zmax", "z", True)):
        val = dom.get(key)
        if val is None:
            continue
        origin = [0.0, 0.0, 0.0]
        origin["xyz".index(axis)] = val
        mesh = mesh.clip(normal=axis, origin=origin, invert=invert)
    return mesh


def followed_axes(dom):
    """The axes whose domain bounds are offsets from the body, as a string."""
    follow = dom.get("follow")
    if follow is None:
        return "xyz"
    if isinstance(follow, str):
        follow = [follow]
    axes = "".join(str(a).lower() for a in follow)
    bad = [a for a in axes if a not in "xyz"]
    if bad or not axes:
        raise ValueError("domain.follow must name axes among x, y, z -- got %r"
                         % (dom.get("follow"),))
    return axes


def follow_body(dom, points):
    """The domain box moved onto the body: (absolute domain, body centre).

    `points` are the body's (N, 3) coordinates at this timestep. The centre is
    taken over only the points inside the box's absolute bounds -- the axes not
    followed -- so a slice through a bending beam is centred on the beam's
    section at that station, not on the mean of the whole span. It is the
    middle of those points' extent rather than their mean: a mesh graded
    finer on one side would drag a mean towards it, a bounding box does not.
    """
    import numpy as np

    axes = followed_axes(dom)
    pts = np.asarray(points, dtype=float).reshape(-1, 3)
    keep = np.ones(len(pts), dtype=bool)
    for i, a in enumerate("xyz"):
        if a in axes:
            continue
        lo, hi = dom.get(a + "min"), dom.get(a + "max")
        if lo is not None:
            keep &= pts[:, i] >= lo
        if hi is not None:
            keep &= pts[:, i] <= hi
    pts = pts[keep]
    if not len(pts):
        raise ValueError("domain.relative_to: no point of the body lies inside "
                         "the box's fixed bounds, so there is nothing to centre on")
    centre = (pts.min(axis=0) + pts.max(axis=0)) / 2
    out = {k: v for k, v in dom.items() if k not in ("relative_to", "follow")}
    for i, a in enumerate("xyz"):
        if a not in axes:
            continue
        for key in (a + "min", a + "max"):
            if out.get(key) is not None:
                out[key] = float(centre[i] + out[key])
    return out, [float(c) for c in centre]


def _apply_threshold(mesh, th):
    var = th.get("variable")
    if not var:
        return mesh
    lo, hi = th.get("min"), th.get("max")
    rng = mesh.get_data_range(var)
    return mesh.threshold(value=(lo if lo is not None else rng[0],
                                 hi if hi is not None else rng[1]), scalars=var)


def _setup_camera(p, view, center, span, frame=None):
    """`frame`: bounds to fit the camera to, or None to fit what is in the scene."""
    cam = p.camera
    if view.get("camera_file"):
        cp = load_camera(view["camera_file"])
        if cp.get("position") is not None:
            cam.position = tuple(cp["position"])
        if cp.get("focal") is not None:
            cam.focal_point = tuple(cp["focal"])
        if cp.get("up") is not None:
            cam.up = tuple(cp["up"])
        if cp.get("parallel"):
            p.enable_parallel_projection()
            if cp.get("parallel_scale") is not None:
                cam.parallel_scale = cp["parallel_scale"]
        elif cp.get("view_angle") is not None:
            cam.view_angle = cp["view_angle"]
        return

    if view.get("position") is not None:
        cam.position = tuple(view["position"])
        cam.focal_point = tuple(view.get("focal", center))
        cam.up = tuple(view.get("up", [0, 0, 1]))
        if view.get("fit", True):
            p.reset_camera(bounds=frame)
    elif view.get("direction"):
        d = DIRS[view["direction"]]
        D = span * 2.2
        cam.focal_point = tuple(center)
        cam.position = tuple(center[i] + d[i] * D for i in range(3))
        cam.up = tuple(view.get("up", DEFAULT_UP[view["direction"]]))
        p.reset_camera(bounds=frame)
    else:
        cam.focal_point = tuple(center)
        cam.position = (center[0] + span, center[1] - span, center[2] + 0.7 * span)
        cam.up = (0, 0, 1)
        p.reset_camera(bounds=frame)
        cam.Azimuth(view.get("azimuth", 0))
        cam.Elevation(view.get("elevation", 0))
        cam.Roll(view.get("roll", 0))
        p.reset_camera(bounds=frame)

    if view.get("parallel"):
        p.enable_parallel_projection()
    z = view.get("zoom", 1.0) or 1.0
    if z != 1.0:
        cam.zoom(z)
    p.reset_camera_clipping_range()


def wanted_variables(cfg, mode):
    """The variables a layer of this mode reads, which may have to be computed."""
    wanted = [cfg["threshold"].get("variable")]
    if (cfg.get("surface") or {}).get("color") is None:
        wanted.append(cfg["color"]["variable"])
    if mode == "iso":
        wanted.append(cfg["contour"]["variable"])
    return wanted


def check_vorticity(mesh, vtu, wanted, log=print):
    """Refuse to draw a conversion made before the vorticity was corrected.

    Only a file with all four of FlexFlow's names and no mark is one; any other
    .vtu is taken as it is.
    """
    from .convert import MARK
    from .fxplt import STORED_Q, VORTICITY_SUMS

    names = VORTICITY_SUMS + (STORED_Q,)
    used = [n for n in names if n in (wanted or ())]
    if not used:
        return
    if MARK in mesh.field_data:
        if int(mesh.field_data[MARK][0]) == 0:
            log(f"{os.path.basename(vtu)}: {', '.join(used)} are the PLT's nodal sums")
    elif all(n in mesh.point_data for n in names):
        raise ValueError(
            f"{vtu} was converted before the vorticity was corrected, so its "
            f"{', '.join(used)} is the true value times the elements at each node. "
            "Convert it again: `field convert`.")


def read_mesh(vtu, wanted, cache, log=print):
    """Read the .vtu once and add any derived variables asked for.

    Anything the picture needs that the file does not carry -- lambda2, say --
    is computed here, before any crop, so the gradient sees whole cells at what
    would otherwise be a cut face.
    """
    import pyvista as pv

    if not vtu:
        raise ValueError("no input .vtu (set input.vtu)")
    mesh = pv.read(vtu)
    check_vorticity(mesh, vtu, wanted, log)
    if _add_derived(mesh, wanted, log) and cache:
        _write_back(mesh, vtu, log)
    return mesh


def crop_mesh(mesh, cfg, log=print):
    """What one layer cuts its surface from: the domain box, then the threshold."""
    if (cfg.get("surface") or {}).get("color") is None:
        color = cfg["color"]["variable"]
        log("colour  '%s' range: [%.4g, %.4g]"
            % ((color,) + tuple(mesh.get_data_range(color))))
    mesh = _apply_domain_clip(mesh, cfg["domain"])
    return _apply_threshold(mesh, cfg["threshold"])


def _add_derived(mesh, wanted, log=print):
    """Compute any requested variable the mesh lacks. True if anything was."""
    from . import derive

    added = False
    for name in dict.fromkeys(n for n in wanted if n):
        if name in mesh.point_data:
            continue
        if not derive.is_derived(name):
            continue          # not ours to make; the renderer reports it plainly
        derive.ensure(mesh, name, log)
        added = True
    return added


def _write_back(mesh, vtu, log=print):
    """Save a computed variable into the .vtu, so it is computed once.

    Written beside the original and renamed over it, for the same reason the
    conversion is: a run killed here would otherwise leave a truncated .vtu that
    is newer than its .plt and would be trusted afterwards.
    """
    tmp = os.path.splitext(vtu)[0] + ".deriving.vtu"
    try:
        mesh.save(tmp)
        os.replace(tmp, vtu)
        log("cached the computed variable(s) into %s" % os.path.basename(vtu))
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _default_isovalue(mesh, cvar, log=print, warn=None):
    """An isosurface value taken from the data, for when none was given.

    No constant can serve as the default. A vortex criterion is quadratic in the
    velocity gradient, so its scale follows the flow's: a value that draws clean
    tubes in one case wraps half the domain in another. A far-tail percentile
    follows the data instead -- and which tail depends on the criterion, since
    lambda2 is negative in a core where QCriterion is positive.

    It is a starting point, not a choice: the value is reported so it can be
    replaced with one picked by eye.
    """
    import numpy as np

    warn = warn or log
    negative = cvar in NEGATIVE_IN_CORE
    pct = 1.0 if negative else 99.0
    value = float(np.percentile(np.asarray(mesh.point_data[cvar]), pct))
    warn("no isosurface value given: contouring '%s' at its %g%% percentile, "
         "%.4g. Give contour.isosurfaces (or --values) to choose one."
         % (cvar, pct, value))
    return value


VOLUME_CELL_TYPES = frozenset({10, 11, 12, 13, 14, 41, 42})    # tet, voxel, hexa, wedge, pyramid, ...


def has_volume_cells(mesh) -> bool:
    """Whether the mesh has any 3-D cell. A surface zone (the cylinder wall, say) has
    triangles and quads only: its velocity gradient, and so lambda2, has nothing to
    work on, and an isosurface of it has no points."""
    if mesh.n_cells == 0:
        return False
    types = getattr(mesh, "celltypes", None)
    if types is None:               # PolyData: a surface by definition
        return False
    return bool(VOLUME_CELL_TYPES.intersection(set(int(t) for t in types)))


def empty_reason(mesh, cvar, values) -> str:
    """Why the isosurfaces of `cvar` at `values` have no points, in one short phrase
    (for the step line of a sweep). Tells apart: nothing left of the mesh, a surface
    zone with no volume, a value outside the variable's range, and a value inside
    the range that no cell crosses."""
    if mesh.n_cells == 0:
        return "no cells left after the domain and threshold crop"
    if not has_volume_cells(mesh):
        return ("the zone has no volume cells (a surface zone); an isosurface needs "
                "the volume zone, e.g. zone: FIELD")
    lo, hi = (float(v) for v in mesh.get_data_range(cvar))
    outside = [float(v) for v in values if not lo <= float(v) <= hi]
    if outside and len(outside) == len(list(values)):
        shown = ", ".join("%.4g" % v for v in outside)
        return "%s %s is outside [%.4g, %.4g]" % (cvar, shown, lo, hi)
    return "%s is inside [%.4g, %.4g] but no cell crosses it" % (cvar, lo, hi)


def _isovalue_hint(mesh, cvar) -> str:
    """A value to try when the one given draws nothing: the data's own far-tail
    percentile, the rule the automatic value follows (which tail depends on the
    criterion). Empty when there is no data to take one from."""
    import numpy as np

    if mesh.n_cells == 0 or cvar not in mesh.point_data:
        return ""
    pct = 1.0 if cvar in NEGATIVE_IN_CORE else 99.0
    value = float(np.percentile(np.asarray(mesh.point_data[cvar]), pct))
    return " A value inside the range, such as --values %.4g (its %g%% percentile), draws something." % (
        value, pct)


def _iso_surface(mesh, cfg, log=print, warn=None):
    """The isosurface(s) of contour.variable at contour.isosurfaces."""
    cvar = cfg["contour"]["variable"]
    if mesh.n_cells == 0:       # the crop took everything: there is no array left to read a range from
        import pyvista as pv
        cfg["_empty_reason"] = empty_reason(mesh, cvar, [])
        log("contour '%s': no cells left after the domain and threshold crop" % cvar)
        return pv.PolyData()
    log("contour '%s' range: [%.4g, %.4g]" % ((cvar,) + tuple(mesh.get_data_range(cvar))))
    values = cfg["contour"].get("isosurfaces")
    if values is None or (hasattr(values, "__len__") and len(values) == 0):
        values = [_default_isovalue(mesh, cvar, log, warn)]
    elif not hasattr(values, "__len__"):
        # `isosurfaces: 20` in a config is a number, not a list. pyvista reads a
        # bare number as "this many levels, evenly spaced", which is not what
        # anyone writing a single value means.
        values = [values]
    # Written back onto cfg so a caller that asked for the automatic value can
    # still read what it resolved to (build_surface returns this same cfg) --
    # the same reasoning _render's state['color_range'] follows for an
    # automatic color range.
    cfg["contour"]["isosurfaces"] = values
    surf = mesh.contour(isosurfaces=list(values), scalars=cvar)
    log("isosurface: %d points, %d cells" % (surf.n_points, surf.n_cells))
    if surf.n_points == 0:
        # Read back by _render for the caller's one line about the step
        reason = empty_reason(mesh, cvar, values)
        cfg["_empty_reason"] = reason
        hint = "" if "volume cells" in reason or "no cells" in reason else _isovalue_hint(mesh, cvar)
        (warn or log)("the isosurface of '%s' at %s is empty: %s.%s"
                      % (cvar, ", ".join("%.4g" % float(v) for v in values), reason, hint))
    return surf


def _normal_vector(normal):
    """An axis name ('z', '-x') or an [x,y,z] vector -> a unit-ish vector."""
    if isinstance(normal, str):
        key = normal.strip().lower()
        key = key if key.startswith(("+", "-")) else "+" + key
        if key not in DIRS:
            raise ValueError(f"unknown slice normal '{normal}' "
                             f"(use x/y/z, -x/-y/-z, or a vector)")
        return DIRS[key]
    vec = list(normal)
    if len(vec) != 3:
        raise ValueError(f"slice normal needs 3 components, got {len(vec)}")
    if not any(vec):
        raise ValueError("slice normal cannot be the zero vector")
    return vec


def _slice_surface(mesh, cfg, log=print, warn=None):
    """One cut plane, or `count` planes evenly spaced along the normal.

    One loop covers both, and covers an arbitrary normal: pyvista's
    slice_along_axis takes an axis name, so it cannot honour --normal 1,1,0 and
    would need a second code path for the oblique case anyway.
    """
    import numpy as np

    sl = cfg["slice"]
    n = np.array(_normal_vector(sl.get("normal", "z")), dtype=float)
    n /= np.linalg.norm(n)
    count = max(int(sl.get("count") or 1), 1)
    # The planes cut, for a body trimmed to them (_load_body).
    cfg["_planes"] = []

    if count == 1:
        origin = sl.get("origin") or list(mesh.center)
        cfg["_planes"].append((list(n), list(origin)))
        surf = mesh.slice(normal=list(n), origin=list(origin))
        log("slice: normal %s at %s" % (list(n), [round(float(c), 6) for c in origin]))
    else:
        surf = None
        for origin in _plane_origins(mesh, n, count):
            cfg["_planes"].append((list(n), list(origin)))
            plane = mesh.slice(normal=list(n), origin=list(origin))
            surf = plane if surf is None else surf.merge(plane)
        log("slice: %d planes along %s" % (count, list(n)))

    log("surface: %d points, %d cells" % (surf.n_points, surf.n_cells))
    _streamlines(mesh, surf, cfg, log, warn or log)
    if surf.n_points == 0:
        b = mesh.bounds
        cfg["_empty_reason"] = ("the plane misses the mesh (bounds x %.4g..%.4g, y %.4g..%.4g, "
                                "z %.4g..%.4g)" % tuple(b)) if mesh.n_cells else \
            "no cells left after the domain and threshold crop"
    return surf


def _plane_origins(mesh, n, count):
    """`count` origins evenly spaced along n, spanning the mesh.

    The mesh bounds are projected onto the normal and the planes are placed
    strictly inside that span -- a plane sitting exactly on a bounding face cuts
    nothing, so the ends are trimmed rather than used.
    """
    import numpy as np

    b = mesh.bounds  # (xmin,xmax,ymin,ymax,zmin,zmax)
    corners = np.array([[b[0 + i], b[2 + j], b[4 + k]]
                        for i in (0, 1) for j in (0, 1) for k in (0, 1)])
    proj = corners @ n
    lo, hi = proj.min(), proj.max()
    step = (hi - lo) / (count + 1)
    return [n * (lo + i * step) for i in range(1, count + 1)]


def check_body_trim(cfg, mode):
    """ValueError for a body.trim that cannot be drawn."""
    spec = cfg.get("body") or {}
    trim = spec.get("trim")
    if trim in (None, False):
        return
    if trim != "slice":
        raise ValueError(f"body.trim is 'slice' or null, not {trim!r}")
    if mode != "slice":
        raise ValueError("body.trim: slice cuts the body with the plane of a slice; "
                         "there is none in `field render iso`. Leave it null there")
    if spec.get("variable"):
        raise ValueError("body.trim: slice fills the section in body.color; "
                         "leave body.variable null")


def body_section(body, normal, origin):
    """The cross-section of the surface `body` at a plane, filled: a flat
    triangulated PolyData, concave outlines (grooves) followed. Returns
    (section, None), or (None, why) when the plane misses the body or the
    outline there does not close."""
    import numpy as np
    import pyvista as pv
    import vtk

    cut = body.slice(normal=list(normal), origin=list(origin))
    if cut.n_cells == 0:
        return None, "the plane misses the body"
    # One point per place and one edge per pair: a plane through a ring of
    # nodes is cut from the cells on both sides of it.
    cut = cut.clean(tolerance=1e-7)
    lines = cut.lines
    edges, i = set(), 0
    while i < len(lines):
        n = lines[i]
        ids = lines[i + 1:i + 1 + n]
        edges.update((min(a, b), max(a, b)) for a, b in zip(ids[:-1], ids[1:]) if a != b)
        i += n + 1
    degree = np.zeros(cut.n_points, dtype=int)
    for a, b in edges:
        degree[a] += 1
        degree[b] += 1
    if not edges or np.any((degree != 0) & (degree != 2)):
        return None, "the body's outline at the plane does not close"
    outline = pv.PolyData(np.asarray(cut.points),
                          lines=np.hstack([(2, a, b) for a, b in sorted(edges)]))
    fill = vtk.vtkContourTriangulator()
    fill.SetInputData(outline)
    fill.Update()
    section = pv.wrap(fill.GetOutput())
    if section.n_cells == 0:
        return None, "the body's outline at the plane could not be filled"
    return section, None


def _trimmed_body(body, cfg, log):
    """The body as its sections at the planes cut, cropped to the domain box.
    Cut before cropping, so a box holding half a cylinder still shows a filled
    shape. None when there is nothing to draw (said through `log`)."""
    found = []
    for normal, origin in cfg.get("_planes") or []:
        section, why = body_section(body, normal, origin)
        if section is None:
            log(f"body not drawn at one plane: {why}")
            continue
        found.append(section)
    if not found:
        return None
    whole = found[0]
    for section in found[1:]:
        whole = whole.merge(section, merge_points=False)
    whole = _apply_domain_clip(whole, cfg["domain"])
    return whole if whole.n_points else None


STREAMLINES = {"density": 2.0, "color": "black", "width": 1.0, "arrows": True,
               "relative_to_body": False}


def streamline_settings(cfg):
    """The streamlines: section filled in with its defaults, or None for none."""
    spec = cfg.get("streamlines")
    if spec is None or spec is False:
        return None
    if spec is True:
        spec = {}
    if not isinstance(spec, dict):
        raise ValueError(f"streamlines is null or a mapping of {', '.join(STREAMLINES)}, "
                         f"not {spec!r}")
    unknown = [k for k in spec if k not in STREAMLINES]
    if unknown:
        raise ValueError(f"streamlines has no key {', '.join(map(str, unknown))}; "
                         f"it takes {', '.join(STREAMLINES)}")
    return {**STREAMLINES, **spec}


def check_streamlines(cfg, mode):
    """ValueError for a streamlines: section that cannot be drawn."""
    spec = streamline_settings(cfg)
    if spec is None:
        return
    if mode != "slice":
        raise ValueError("streamlines are drawn on the plane of a slice; there is none "
                         "in `field render iso`. Leave streamlines null there")
    for key in ("density", "width"):
        if isinstance(spec[key], bool) or not isinstance(spec[key], (int, float)) \
                or spec[key] <= 0:
            raise ValueError(f"streamlines.{key} is a number above 0, not {spec[key]!r}")
    if spec["relative_to_body"] and not (cfg.get("body") or {}).get("zone") \
            and not (cfg.get("body") or {}).get("vtu"):
        raise ValueError("streamlines.relative_to_body takes the body's velocity from "
                         "body.zone; set it (--body ZONE)")


def plain_color(value):
    """surface.color as [r, g, b] floats; ValueError for what is not a colour
    (to_rgb, used for the picture's own colours, would give white)."""
    if isinstance(value, str):
        key = value.lower().replace(" ", "")
        if key in NAMED_COLORS:
            return NAMED_COLORS[key]
        from matplotlib.colors import to_rgb as named
        try:
            return list(named(key))
        except ValueError:
            pass
    elif isinstance(value, (list, tuple)) and len(value) == 3 \
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value):
        return to_rgb(value)
    raise ValueError(f"surface.color is a colour name, #rrggbb or [r, g, b], "
                     f"not {value!r}")


def check_surface(cfg, mode):
    """ValueError for a surface: setting that cannot be drawn."""
    surface = cfg.get("surface") or {}
    gap = surface.get("wall_gap")
    if gap is not None:
        if mode != "iso":
            raise ValueError("surface.wall_gap hides an isosurface near the body; "
                             "leave it null for a slice")
        if isinstance(gap, bool) or not isinstance(gap, (int, float)) or gap <= 0:
            raise ValueError(f"surface.wall_gap is a distance above 0, not {gap!r}")
        body = cfg.get("body") or {}
        if not body.get("zone") and not body.get("vtu"):
            raise ValueError("surface.wall_gap is measured from the body; set body.zone "
                             "(--body ZONE)")
    solid = surface.get("color")
    if solid is not None:
        plain_color(solid)
    fade = surface.get("fade_weak")
    if fade is None:
        return
    if solid is not None:
        raise ValueError("surface.fade_weak fades by the colour variable's values; "
                         "leave surface.color null")
    if mode != "slice":
        raise ValueError("surface.fade_weak fades a slice where its values are weak; "
                         "leave it null for an isosurface")
    if not (isinstance(fade, (list, tuple)) and len(fade) == 2
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in fade)
            and 0 <= fade[0] < fade[1]):
        raise ValueError(f"surface.fade_weak is [low, high] with 0 <= low < high, "
                         f"not {fade!r}")


def apply_wall_gap(surf, cfg, log=print, warn=None):
    """The surface without what lies nearer than surface.wall_gap to the body,
    as it stands at this step (whole, before any trim or crop)."""
    gap = (cfg.get("surface") or {}).get("wall_gap")
    if gap is None or surf is None or surf.n_points == 0:
        return surf
    import numpy as np
    import pyvista as pv

    vtu = (cfg.get("body") or {}).get("vtu")
    if not vtu:
        (warn or log)("surface.wall_gap: there is no body at this step, so nothing is "
                      "hidden")
        return surf
    body = pv.read(vtu).extract_surface().triangulate()
    surf = surf.compute_implicit_distance(body)
    # The sign says inside or outside, which a tube open at its ends has not.
    surf.point_data["implicit_distance"] = np.abs(surf.point_data["implicit_distance"])
    out = surf.clip_scalar(scalars="implicit_distance", value=float(gap), invert=False)
    del out.point_data["implicit_distance"]
    log("wall gap %g: %d of %d points left" % (gap, out.n_points, surf.n_points))
    if out.n_points == 0:
        cfg["_empty_reason"] = f"nothing is farther than wall_gap {gap:g} from the body"
    return out


def fade_opacity(values, low, high, opacity=1.0):
    """Per point: 0 where |value| <= low, `opacity` where >= high, smooth between
    (as FlowReel's fade_weak)."""
    import numpy as np

    t = np.clip((np.abs(np.asarray(values, dtype=float)) - low) / (high - low), 0.0, 1.0)
    return opacity * t * t * (3.0 - 2.0 * t)


def _body_velocity(cfg, normal, origin, warn):
    """The mean velocity of the body's nodes where the plane cuts it."""
    import numpy as np
    import pyvista as pv

    vtu = (cfg.get("body") or {}).get("vtu")
    if vtu:
        cut = pv.read(vtu).slice(normal=list(normal), origin=list(origin))
        if cut.n_points and all(n in cut.point_data for n in streamlines.VELOCITY):
            return np.array([cut.point_data[n].mean() for n in streamlines.VELOCITY])
    warn("streamlines: no body velocity at this plane, so the lines are not "
         "relative to the body")
    return np.zeros(3)


def _streamlines(mesh, surf, cfg, log, warn):
    """The lines of every plane cut, kept in cfg for render_surface."""
    spec = streamline_settings(cfg)
    if spec is None or surf is None or surf.n_points == 0:
        return
    missing = [n for n in streamlines.VELOCITY if n not in mesh.point_data]
    if missing:
        warn(f"streamlines: the data has no {', '.join(missing)}, so none are drawn")
        return
    found = []
    for normal, origin in cfg["_planes"]:
        subtract = (_body_velocity(cfg, normal, origin, warn)
                    if spec["relative_to_body"] else (0.0, 0.0, 0.0))
        chains = streamlines.plane_lines(mesh, normal, origin, surf.bounds,
                                         float(spec["density"]), subtract)
        found.append((normal, chains))
    cfg["_streamlines"] = found
    log("streamlines: %d line(s)" % sum(len(c) for _, c in found))


def _add_streamlines(p, cfg, span):
    spec = streamline_settings(cfg)
    actors = []
    for normal, chains in cfg.get("_streamlines") or []:
        lines, heads = streamlines.as_polydata(chains, normal, span, spec["arrows"])
        for mesh in (lines, heads):
            if mesh is not None:
                actors.append(p.add_mesh(
                    mesh, color=to_rgb(spec["color"]), lighting=False,
                    line_width=float(spec["width"]), show_scalar_bar=False))
    return actors


def _load_body(cfg, log=print):
    """The context surface, if one was asked for and converted."""
    import pyvista as pv

    vtu = cfg.get("body", {}).get("vtu")
    if not vtu:
        return None
    body = pv.read(vtu)
    if cfg["body"].get("trim") == "slice":
        body = _trimmed_body(body, cfg, log)
        if body is None:
            return None
    else:
        body = _apply_domain_clip(body, cfg["domain"])
    log("body: %d points, %d cells" % (body.n_points, body.n_cells))
    return body


def _union_bounds(*meshes):
    """The box holding every mesh given, ignoring the ones that are absent."""
    boxes = [m.bounds for m in meshes if m is not None and m.n_points]
    if not boxes:
        return (0.0, 1.0, 0.0, 1.0, 0.0, 1.0)
    return tuple(
        min(bx[i] for bx in boxes) if i % 2 == 0 else max(bx[i] for bx in boxes)
        for i in range(6))


def frame_bounds(domain, data):
    """The box the camera frames, and where each axis of it came from.

    An end of the domain box wins where it is set; the data's own bounds
    (xmin, xmax, ymin, ymax, zmin, zmax) fill the ends it leaves null. So a
    sweep with a full box has one frame for every step. See
    docs/architecture/render_frame.md.

    Returns (bounds, sources): sources is "box", "data" or "mixed" per axis.
    """
    out, sources = [], []
    for i, a in enumerate("xyz"):
        ends = []
        for j, side in enumerate(("min", "max")):
            v = (domain or {}).get(a + side)
            ends.append(float(v) if v is not None else data[2 * i + j])
        set_n = sum((domain or {}).get(a + side) is not None for side in ("min", "max"))
        sources.append("data" if set_n == 0 else "box" if set_n == 2 else "mixed")
        lo, hi = min(ends), max(ends)
        out += [lo, hi]
    return tuple(out), sources


def describe_frame(sources):
    """'x y z from the domain box' / 'x from the box, y z from the data'."""
    names = {"box": "the domain box", "data": "the data", "mixed": "the box and the data"}
    groups = {}
    for a, src in zip("xyz", sources):
        groups.setdefault(src, []).append(a)
    return ", ".join(f"{' '.join(g)} from {names[k]}" for k, g in groups.items())


RELIEF = "relief"


def body_relief(body):
    """Each point's radial deviation from its station's median radius.

    Zero on the land, negative in a groove, positive on a strake. Colouring by
    it turns relief into colour, which is the one way of showing a groove that
    does not depend on where the light is or which way the body faces: a groove
    on the far edge of the silhouette reads exactly as strongly as one facing
    the camera.

    The station centroid is recomputed along the body rather than assumed at
    the origin, so a cylinder that has displaced -- as a vibrating one has, by
    most of a diameter here -- still measures its own shape rather than its
    offset. And the reference radius is the station's *median*, not its mean,
    so grooves cutting a third of the circumference do not drag the level they
    are being measured against down with them.
    """
    import numpy as np

    pts = np.asarray(body.points, dtype=float)
    if len(pts) < 8:
        return np.zeros(len(pts))
    extent = pts.max(0) - pts.min(0)
    axis = int(np.argmax(extent))
    other = [i for i in range(3) if i != axis]
    if extent[axis] <= 0:
        return np.zeros(len(pts))

    # Binned rather than matched on exact coordinates: a structured body repeats
    # its axial stations exactly and an unstructured one never does.
    nbins = int(min(400, max(20, len(pts) // 200)))
    edges = np.linspace(pts[:, axis].min(), pts[:, axis].max() + 1e-12, nbins + 1)
    which = np.clip(np.digitize(pts[:, axis], edges) - 1, 0, nbins - 1)

    relief = np.zeros(len(pts))
    for b in range(nbins):
        sel = np.where(which == b)[0]
        if len(sel) < 4:
            continue
        ring = pts[sel][:, other]
        centre = ring.mean(0)
        r = np.hypot(ring[:, 0] - centre[0], ring[:, 1] - centre[1])
        relief[sel] = r - np.median(r)
    return relief


def _add_feature_edges(p, body, spec, text_color):
    """Draw the body's creases as lines: a groove's outline, not a wireframe.

    show_edges draws every cell boundary, which on a body of any refinement is
    a grey haze that hides the thing it was meant to reveal. Feature edges are
    the ones where two faces meet at more than `feature_edges` degrees -- the
    lip and the root of a groove, and nothing else. On a smooth cylinder there
    are none, which is the right answer there too.
    """
    angle = spec.get("feature_edges")
    if not angle:
        return
    try:
        edges = body.extract_feature_edges(
            feature_angle=float(angle), boundary_edges=False,
            non_manifold_edges=False, manifold_edges=False, feature_edges=True)
    except Exception:
        return
    if edges is None or edges.n_points == 0:
        return
    # `or`, not a .get default: edge_color is present in DEFAULTS as None, so
    # the default argument never fires.
    p.add_mesh(edges, color=to_rgb(spec.get("edge_color") or text_color),
               line_width=float(spec.get("edge_width") or 2.0),
               lighting=False, show_scalar_bar=False)


def _add_body(p, body, cfg, text_color):
    """Draw the context surface: a solid colour, or coloured by a variable.

    The body carries the shape of the thing the flow is running past -- grooves,
    strakes, fairings -- and on a flat colour that shape is visible only through
    shading. So it takes the same lighting settings the cut surface does: low
    ambient keeps the troughs dark, and a little specular picks out their edges.
    Smooth shading is the one to leave off here, since it rounds over exactly
    the creases that make a groove read as a groove.
    """
    spec = cfg.get("body", {})
    variable = spec.get("variable")
    if variable == RELIEF and RELIEF not in body.point_data:
        body.point_data[RELIEF] = body_relief(body)
    common = dict(opacity=float(spec.get("opacity", 1.0)),
                  show_edges=bool(spec.get("show_edges")),
                  **shading_kwargs(cfg, "body"))
    if spec.get("trim") == "slice":
        # A flat section has no shape to shade: it is body.color exactly.
        common["lighting"] = False
    _add_feature_edges(p, body, spec, text_color)
    if variable and variable in body.point_data:
        # Greys for relief: it is the body's shape, not a field, and should
        # still look like a body rather than a heat map.
        default_cmap = "Greys_r" if variable == RELIEF else "viridis"
        p.add_mesh(body, scalars=variable,
                   cmap=to_cmap(spec.get("preset") or default_cmap),
                   clim=spec.get("range"),
                   show_scalar_bar=bool(spec.get("show_scalar_bar",
                                                 variable != RELIEF)),
                   scalar_bar_args={"title": variable, "color": text_color},
                   **common)
    else:
        # A solid colour is the usual want: the body is context, and a second
        # scalar bar competing with the isosurface's is rarely what you meant.
        p.add_mesh(body, color=to_rgb(spec.get("color", "lightgray")),
                   show_scalar_bar=False, **common)


def save_geometry(surf, path, log=print):
    """Write the cut surface itself: .vtp, .vtu, or a .csv point table."""
    import numpy as np

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        names = list(surf.point_data.keys())
        cols = [surf.points[:, 0], surf.points[:, 1], surf.points[:, 2]]
        cols += [np.asarray(surf.point_data[n]).reshape(len(surf.points), -1)[:, 0]
                 for n in names]
        np.savetxt(path, np.column_stack(cols), delimiter=",",
                   header=",".join(["x", "y", "z"] + names), comments="")
    elif ext == ".vtu":
        # A cut surface is PolyData, which cannot be written as .vtu directly.
        surf.cast_to_unstructured_grid().save(path)
    else:
        surf.save(path)
    log("saved %s" % path)
    return path


def _prepare_display(log=print):
    """Give VTK something to draw into when there is no display.

    A VTK built against OSMesa carries its own context and needs nothing; one
    built against X needs a server even off-screen, and on a headless box prints
    "bad X server connection" and renders nothing useful. Start a virtual
    framebuffer when we can, and stay quiet when we cannot -- an OSMesa build
    would still succeed, and the screenshot itself reports the failure if not.
    """
    if sys.platform != "linux" or os.environ.get("DISPLAY"):
        return
    try:
        import pyvista as pv
        pv.start_xvfb()
        log("no DISPLAY -- started a virtual framebuffer (xvfb)")
    except Exception:
        pass


def _no_display():
    """True when a GL context is unlikely to exist -- a hint, not a diagnosis."""
    return sys.platform == "linux" and not os.environ.get("DISPLAY")


def _view_path(prefix, name):
    """Where one view's image goes: <output dir>/<view name>/<stem>.png

    Grouped by view rather than all in one directory, because that is what a
    sweep leaves behind: four views of a hundred steps is four hundred files,
    and interleaved they are neither an image sequence nor readable. One
    directory per view is a sequence in step order -- what ffmpeg wants, and
    what flicking through with an image viewer wants.

    The surface itself (.vtp) and the html page stay at the top level: there is
    one of each per timestep, and the views are views *of* them.
    """
    safe = os.path.basename(str(name or "view").strip()) or "view"
    directory = os.path.join(os.path.dirname(prefix), safe)
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, os.path.basename(prefix) + ".png")


SHADING_KEYS = ("lighting", "ambient", "diffuse", "specular", "specular_power",
                "smooth_shading")


def shading_kwargs(cfg, section="surface"):
    """A section's shading settings, passed on only where one was given.

    A lit, curved tube reads darker than the same colour in a flat legend
    swatch: the shading multiplies it by the angle between the surface and the
    light, so only the parts facing the camera show the colormap's colour. That
    is usually what "the greens are darker than the legend" means.

    `lighting: false` removes the shading and gives the legend's colours
    exactly, at the cost of every depth cue -- tubes come out as flat
    silhouettes. Raising `ambient` instead lifts the shadowed side towards the
    true colour while keeping the form, which is generally the better trade.
    """
    block = cfg.get(section, {}) or {}
    return {k: block[k] for k in SHADING_KEYS if block.get(k) is not None}


def _as_point(value):
    """A sequence of three numbers -> [x, y, z] floats, or None."""
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    try:
        return [float(v) for v in value]
    except (TypeError, ValueError):
        return None


def _kwargs_for(func, wanted):
    """The subset of `wanted` this build of pyvista actually accepts.

    add_ruler and show_bounds have both gained and lost keywords across
    releases. Filtering against the real signature keeps a config working on
    whichever version is installed on the cluster, instead of raising a
    TypeError in the middle of a sweep over a keyword nobody asked about.
    """
    import inspect

    try:
        allowed = set(inspect.signature(func).parameters)
    except (TypeError, ValueError):
        return dict(wanted)
    return {k: v for k, v in wanted.items() if k in allowed}


def _enable_ssao(p, cfg, warn):
    """Screen-space ambient occlusion: darken what is tucked away.

    The one effect that shows relief without depending on where the light is.
    A groove is a crevice, and SSAO darkens a point in proportion to how much
    geometry surrounds it -- so the troughs go dark and the lands stay bright
    even on a face pointing straight at the camera, which is exactly where
    ordinary shading gives up.

    Its radius is in world units and matters: much smaller than the feature and
    nothing darkens, much larger and the whole body does.
    """
    spec = cfg.get("image", {}).get("ssao")
    if not spec:
        return
    if not hasattr(p, "enable_ssao"):
        warn("this pyvista has no enable_ssao, so image.ssao was ignored")
        return
    options = spec if isinstance(spec, dict) else {}
    try:
        p.enable_ssao(**_kwargs_for(p.enable_ssao, options))
    except Exception as exc:
        warn(f"could not enable ssao: {exc}")


def _add_lights(p, cfg, center, span, warn):
    """Replace the default lighting with lights of one's own.

    VTK lights from the camera, which is the worst possible position for
    showing relief: a groove seen head-on is lit as evenly as the land beside
    it, and no amount of ambient/diffuse tuning recovers a gradient that the
    geometry never produced. A light off to one side -- a raking light, the
    trick every photograph of a coin or a carving uses -- turns the same groove
    into a bright wall and a dark one.

    Symmetry undoes it: lights on both sides fill each other's shadows and the
    contrast collapses. One strong light and, if the shadow side goes too dark,
    ambient rather than a second light.

    `direction` is a vector from the subject toward the light, scaled to the
    scene, and travels between cases; `position` is absolute, for when a case
    wants a particular one.
    """
    specs = cfg.get("lights") or []
    if not specs:
        return
    if isinstance(specs, dict):
        # `lights:` followed by an indented mapping is one light without its
        # dash. Iterating it would walk the keys and reject each as malformed,
        # which is a confusing way to say "you left out a `-`".
        warn("lights: must be a list -- each light starts with a dash:\n"
             "        lights:\n"
             "          - direction: [0, 0.574, 0.819]\n"
             "            intensity: 1.0\n"
             "        Reading the one given as a single light.")
        specs = [specs]
    import pyvista as pv

    p.remove_all_lights()
    for i, spec in enumerate(specs, 1):
        if not isinstance(spec, dict):
            warn(f"lights[{i}] should be a mapping with `direction` or `position`")
            continue
        focal = _as_point(spec.get("focal_point")) or list(center)
        position = _as_point(spec.get("position"))
        if position is None:
            direction = _as_point(spec.get("direction"))
            if direction is None:
                warn(f"lights[{i}] needs `direction` (or `position`), three numbers")
                continue
            length = sum(v * v for v in direction) ** 0.5 or 1.0
            reach = float(spec.get("distance") or 2.5) * span
            position = [focal[j] + direction[j] / length * reach for j in range(3)]
        try:
            p.add_light(pv.Light(position=position, focal_point=focal,
                                 intensity=float(spec.get("intensity", 1.0)),
                                 light_type=spec.get("type", "scene light")))
        except Exception as exc:
            warn(f"lights[{i}]: {exc}")


def _add_annotations(p, cfg, text_color, warn):
    """Dimension lines and a graduated box -- what makes a picture measurable.

    A ruler is given in the mesh's own coordinates, so it sits in the scene and
    holds its place as the view turns. Fixed endpoints are what a sweep wants:
    the same annotation on every frame, so the distance it marks can be read
    across the whole animation rather than re-derived per picture.
    """
    for i, spec in enumerate(cfg.get("annotations", {}).get("rulers") or [], 1):
        if not isinstance(spec, dict):
            warn("annotations.rulers[%d] should be a mapping with `from:` and "
                 "`to:`; skipping it" % i)
            continue
        a, b = _as_point(spec.get("from")), _as_point(spec.get("to"))
        if a is None or b is None:
            warn("annotations.rulers[%d] needs `from:` and `to:`, three numbers "
                 "each; skipping it" % i)
            continue
        actor = p.add_ruler(**_kwargs_for(p.add_ruler, {
            "pointa": a, "pointb": b,
            "title": spec.get("title", ""),
            # Two labels puts one at each end, which is what reads as a
            # dimension line; more turns it into a tick scale.
            "number_labels": spec.get("number_labels", 2),
            "label_format": spec.get("label_format", "%.3f"),
            "font_size_factor": spec.get("font_size_factor", 0.6),
        }))
        try:
            actor.GetProperty().SetColor(*text_color)
        except Exception:
            pass            # colour is cosmetic; never lose the ruler over it

    if cfg.get("axes", {}).get("bounds_grid"):
        p.show_bounds(**_kwargs_for(p.show_bounds, {
            "color": text_color, "grid": "back",
            "location": "outer", "ticks": "both",
        }))


def _check_color_range(surf, color, crange, warn):
    """Warn when the fixed colour range leaves the data outside it.

    A range set orders of magnitude below the data is not a subtle mistake:
    every point clamps to one end of the map or the other, and the surface comes
    out in two flat colours. That reads as a broken render rather than a
    mis-set number, so it is worth saying out loud.
    """
    import numpy as np

    vals = np.asarray(surf.point_data[color], dtype=float).ravel()
    if vals.size == 0:
        return
    inside = float(((vals >= crange[0]) & (vals <= crange[1])).mean())
    if inside >= 0.05:
        return
    warn("colour range [%g, %g] holds %.1f%% of the surface, which spans "
         "[%.4g, %.4g] -- nearly every point clamps to one end of the colour "
         "map, so the picture comes out in two flat colours. That is the point "
         "when colouring by the sign of a variable; widen the range if it is not."
         % (crange[0], crange[1], 100 * inside, vals.min(), vals.max()))


class Layer:
    """One surface of a picture, and the config that says how it is drawn
    (color, surface, streamlines)."""

    def __init__(self, cfg, surf, name=None):
        self.cfg = cfg
        self.surf = surf
        self.name = name                # None: the one layer of iso or slice

    @property
    def empty(self):
        return self.surf is None or self.surf.n_points == 0


def _colour_range(layer, warn, log, checked):
    """The layer's colour scale, taken from its surface when the config fixes
    none, and written back so a sweep can hold it for its later steps."""
    if layer.cfg["surface"].get("color") is not None:
        return                              # nothing is read from a colour variable
    color = layer.cfg["color"]["variable"]
    fixed = layer.cfg["color"].get("range")
    crange = fixed or (list(layer.surf.get_data_range(color)) if not layer.empty
                       else [0.0, 1.0])
    if fixed and not layer.empty and not checked:
        # Once per run, not once per step: a sweep of 100 frames shares one
        # range, so the same sentence 100 times is noise, not a warning.
        said = warn if layer.name is None else \
            (lambda m: warn(f"layer {layer.name}: {m}"))
        _check_color_range(layer.surf, color, crange, said)
    elif not fixed and not layer.empty:
        log("colour scale taken from the surface: [%.4g, %.4g]" % (crange[0], crange[1]))
    layer.cfg["color"]["range"] = list(crange)


def scalar_bars(layers):
    """Each layer's legend title, or None for no legend of its own.

    pyvista keys a legend by its title, so two layers of one variable would
    share one scale whatever their ranges: the later is named after its layer.
    One that reads exactly like an earlier one needs no second copy.
    """
    seen, titles = {}, []
    for layer in layers:
        color = layer.cfg["color"]
        if layer.cfg["surface"].get("color") is not None \
                or not color.get("show_scalar_bar", True):
            titles.append(None)
            continue
        title = color.get("title") or color["variable"]
        reads = (color.get("preset"), tuple(color.get("range") or ()), color.get("levels"),
                 bool(color.get("log_scale")))
        if title in seen:
            if seen[title] == reads:
                titles.append(None)
                continue
            title = f"{title} ({layer.name})"
        seen[title] = reads
        titles.append(title)
    return titles


def same_plane(a, b):
    """Do two (normal, origin) pairs describe one plane?"""
    import numpy as np

    n, m = (np.asarray(v, dtype=float) / np.linalg.norm(v) for v in (a[0], b[0]))
    off = abs(np.dot(np.asarray(b[1], dtype=float) - np.asarray(a[1], dtype=float), n))
    return bool(np.linalg.norm(np.cross(n, m)) < 1e-6 and off < 1e-6)


def stack_order(layers):
    """For each layer, how many cuts it lies on top of in a shared plane, and
    that plane's normal: [(level, normal or None)]."""
    placed, out = [], []
    for layer in layers:
        planes = layer.cfg.get("_planes") or []
        under = [(level, p) for level, ps in placed for p in ps
                 if any(same_plane(p, q) for q in planes)]
        level = 1 + max(lv for lv, _ in under) if under else 0
        placed.append((level, planes))
        out.append((level, planes[0][0] if under else None))
    return out


def _lift(p, actors, normal, distance):
    """Move actors off their plane towards the camera, so they draw on top."""
    import numpy as np

    n = np.asarray(normal, dtype=float) / np.linalg.norm(normal)
    toward = np.asarray(p.camera.position) - np.asarray(p.camera.focal_point)
    if np.dot(toward, n) < 0:
        n = -n
    for actor in actors:
        actor.SetPosition(*(n * distance))


def _add_layer(p, layer, title=""):
    """The layer's surface, coloured, with its legend. `title` None: no legend;
    "": the layer's own title."""
    cfg, surf = layer.cfg, layer.surf
    solid = cfg["surface"].get("color")
    if solid is not None:
        return p.add_mesh(surf, color=plain_color(solid), show_scalar_bar=False,
                          opacity=float(cfg["surface"].get("opacity", 1.0)),
                          show_edges=bool(cfg["surface"].get("show_edges")),
                          **shading_kwargs(cfg))
    color = cfg["color"]["variable"]
    text_color = to_rgb(cfg["color"].get("text_color", [0.0, 0.0, 0.0]))
    # Discrete bands, the way a Tecplot legend is banded. n_labels follows the
    # bands so a tick lands on every boundary rather than at arbitrary values.
    levels = cfg["color"].get("levels")
    bar_args = {"title": title or cfg["color"].get("title") or color,
                "color": text_color}
    if levels:
        bar_args["n_labels"] = int(levels) + 1
    opacity = float(cfg["surface"].get("opacity", 1.0))
    fade = cfg["surface"].get("fade_weak")
    if fade:
        # An array fades the surface alone: the legend keeps its full colours.
        opacity = fade_opacity(surf.point_data[color], *fade, opacity=opacity)
    return p.add_mesh(surf, scalars=color, cmap=to_cmap(cfg["color"].get("preset", "coolwarm")),
               clim=cfg["color"]["range"], opacity=opacity,
               show_edges=bool(cfg["surface"].get("show_edges")),
               log_scale=bool(cfg["color"].get("log_scale")),
               n_colors=int(levels) if levels else 256,
               show_scalar_bar=(title is not None
                                and bool(cfg["color"].get("show_scalar_bar", True))),
               scalar_bar_args=bar_args, **shading_kwargs(cfg))


def render_surface(cfg, surf, log=print, warn=None, state=None):
    """Save the surface and write one PNG per view: a scene of one layer.
    Returns the written files.

    When color.range is null the scale is taken from this surface and written
    back into cfg, so a caller rendering a sweep can pin it for the rest.
    """
    return render_scene(cfg, [Layer(cfg, surf)], log, warn, state)


def render_scene(cfg, layers, log=print, warn=None, state=None):
    """Draw the layers in one scene and write one PNG per view of `cfg`, which
    holds what belongs to the picture: output, image, body, views, lights, axes,
    annotations and the domain that frames it. Returns the written files."""
    prefix = cfg["output"]["prefix"]
    drawn = [layer for layer in layers if not layer.empty]

    if len(drawn) < len(layers):
        log("EMPTY surface -- adjust the contour/slice, domain or threshold.")
    if not drawn:
        # With a body configured the frame is still worth drawing: over a sweep,
        # the steps whose isosurface is below threshold would otherwise be holes
        # in the sequence, and a hole is worse than a picture of just the body.
        if not (cfg.get("body", {}).get("vtu") and cfg["output"].get("images", True)):
            return []
        log("drawing the body alone for this step")

    geometry = cfg["output"].get("geometry")
    saved = []
    for layer in drawn:
        tail = "" if layer.name is None else f"_{layer.name}"
        if geometry:
            stem, ext = os.path.splitext(geometry)
            saved.append(save_geometry(layer.surf, stem + tail + ext, log))
        elif cfg["output"].get("save_vtp", True):
            os.makedirs(os.path.dirname(prefix) or ".", exist_ok=True)
            save_geometry(layer.surf, prefix + tail + ".vtp", log)

    # Geometry-only: never construct a Plotter, so this path needs no GL at all
    # (it has to work on a headless box without OSMesa).
    if not cfg["output"].get("images", True):
        return saved

    import pyvista as pv

    warn = warn or log
    _prepare_display(log)
    os.makedirs(os.path.dirname(prefix) or ".", exist_ok=True)
    checked = bool((state or {}).get("range_checked"))
    if state is not None and any(la.cfg["color"].get("range") and not la.empty for la in layers):
        state["range_checked"] = True
    for layer in layers:
        _colour_range(layer, warn, log, checked)
    titles = [""] if len(drawn) == 1 and drawn[0].name is None else scalar_bars(drawn)
    stacked = stack_order(drawn)
    # Only a composed picture: iso and slice draw as they always have.
    see_through = any(la.cfg["surface"].get("fade_weak") for la in drawn) or (
        any(la.name is not None for la in drawn) and (
            any(float(la.cfg["surface"].get("opacity", 1.0)) < 1 for la in drawn)
            or float(cfg["body"].get("opacity", 1.0)) < 1))

    body = _load_body(cfg, log)
    # Frame both, or a body sticking out past the isosurface gets cut off -- and
    # the body is usually the longer of the two, being the whole span of it.
    b, frame_src = frame_bounds(cfg.get("domain"),
                                _union_bounds(*[layer.surf for layer in layers], body))
    if state is not None and not state.get("frame_said"):
        # Once per run: a sweep frames every step the same way.
        log("frame: " + describe_frame(frame_src))
        state["frame_said"] = True
    # Only a box that sets some end overrides the camera's own fit to the scene.
    frame = b if any(x != "data" for x in frame_src) else None
    center = [(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2]
    span = max(b[1] - b[0], b[3] - b[2], b[5] - b[4]) or 1.0
    res = list(cfg["image"].get("resolution", [1600, 1000]))
    transparent = bool(cfg["image"].get("transparent"))
    text_color = to_rgb(cfg["color"].get("text_color", [0.0, 0.0, 0.0]))
    views = cfg.get("views", [])
    # An exact --output NAME.png names the file itself, but only one view can
    # own that name; several still fall back to the per-view suffix.
    exact = cfg["output"].get("image_path") if len(views) == 1 else None
    html = cfg["output"].get("html")
    outputs = []

    def scene(view):
        """The whole scene in a plotter, aimed at one view."""
        p = pv.Plotter(off_screen=True, window_size=res)
        p.set_background(to_rgb(cfg["image"].get("background", [1.0, 1.0, 1.0])))
        if see_through:
            p.enable_depth_peeling()
        actors = [[_add_layer(p, layer, title)] for layer, title in zip(drawn, titles)]
        if body is not None:
            _add_body(p, body, cfg, text_color)
        for layer, own in zip(drawn, actors):
            # Sized on the cut itself, which is what the lines lie on.
            sb = layer.surf.bounds
            own += _add_streamlines(p, layer.cfg,
                                    max(sb[1] - sb[0], sb[3] - sb[2], sb[5] - sb[4]))
        if cfg["axes"].get("orientation_axes", True):
            p.add_axes(color=text_color)
        _add_lights(p, cfg, center, span, warn)
        _enable_ssao(p, cfg, warn)
        _add_annotations(p, cfg, text_color, warn)
        _setup_camera(p, view, center, span, frame)
        for own, (level, normal) in zip(actors, stacked):
            if level:
                _lift(p, own, normal, level * 2.5e-3 * span)
        return p

    try:
        if html:
            # One page for the scene, not one per view: the reader orbits it
            # themselves, so a second page would differ only in where it starts
            # -- and each carries a copy of the whole surface. The first view
            # sets that starting angle.
            p = scene(views[0] if views else {})
            _export_html(p, html, log)
            p.close()
            outputs.append(html)
        else:
            for view in views:
                p = scene(view)
                # An exact --output NAME.png names the file itself and is left
                # exactly there; anything else is filed under its view.
                fn = exact or _view_path(prefix, view.get("name", "view"))
                p.screenshot(fn, transparent_background=transparent)
                p.close()
                log("saved %s" % fn)
                outputs.append(fn)
    except Exception as e:
        # Never replace the real error with a guess: a bad clim, a missing
        # variable and a dead X server all surface here, and only one of
        # them is about the display. Report what actually happened, and add
        # the headless note underneath when it might also be a factor.
        if _no_display():
            raise RuntimeError(f"{type(e).__name__}: {e}\n{HEADLESS_HELP}") from e
        raise
    return outputs


def _export_html(p, path, log):
    """Write the scene as a page that can be orbited in a browser.

    Self-contained: the surface travels inside the file, so it opens on a
    machine with nothing installed. That also makes it as big as the surface is
    -- a dense isosurface runs to tens of MB, and the .vtp of that same surface
    is the smaller thing to send to someone who has ParaView.
    """
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    try:
        p.export_html(path)
    except ImportError as e:
        # pyvista is installed -- it is the HTML exporter that wants trame. Say
        # so, or the caller's ImportError handler blames the wrong package.
        raise RuntimeError(f"writing {path} needs trame alongside pyvista: "
                           f"pip install trame trame-vtk trame-vuetify  ({e})") from e
    log("saved %s" % path)
    return path


def pick_camera(cfg, surf, path, log=print):
    """Show the surface, let the user orbit, and save the camera they settle on.

    The window is the whole point, so this is the one path that refuses to run
    headless rather than falling back to something invisible.
    """
    import pyvista as pv

    if sys.platform == "linux" and not os.environ.get("DISPLAY"):
        raise RuntimeError(NO_DISPLAY_HELP)
    if surf is None or surf.n_points == 0:
        raise ValueError("nothing to look at: the surface came out empty")

    color = cfg["color"]["variable"]
    p = pv.Plotter(window_size=list(cfg["image"].get("resolution", [1600, 1000])))
    p.set_background(to_rgb(cfg["image"].get("background", [1.0, 1.0, 1.0])))
    if cfg["surface"].get("color") is not None:
        _add_layer(p, Layer(cfg, surf))
    else:
        p.add_mesh(surf, scalars=color, cmap=to_cmap(cfg["color"].get("preset", "coolwarm")),
                   clim=cfg["color"].get("range") or list(surf.get_data_range(color)),
                   opacity=float(cfg["surface"].get("opacity", 1.0)),
                   show_edges=bool(cfg["surface"].get("show_edges")),
                   scalar_bar_args={"title": cfg["color"].get("title") or color},
                   **shading_kwargs(cfg))
    if cfg["axes"].get("orientation_axes", True):
        p.add_axes()
    # Draw the annotations here too: this is the one window where a ruler's
    # placement can be checked by eye, rather than inferred from a PNG.
    _add_annotations(p, cfg, to_rgb(cfg["color"].get("text_color", [0.0, 0.0, 0.0])), log)
    log("orbit to the view you want, then close the window to save it")
    # auto_close=False keeps the render window alive after show() returns, which
    # is the only way to read the camera the user actually left it on.
    p.show(auto_close=False)
    frame = save_camera(path, p.camera)
    p.close()
    return frame


def pick_layers(cfg, layers, path, log=print):
    """pick_camera for a composed picture: orbit all its layers, save the view."""
    import pyvista as pv

    if sys.platform == "linux" and not os.environ.get("DISPLAY"):
        raise RuntimeError(NO_DISPLAY_HELP)
    drawn = [layer for layer in layers if not layer.empty]
    if not drawn:
        raise ValueError("nothing to look at: every layer came out empty")
    p = pv.Plotter(window_size=list(cfg["image"].get("resolution", [1600, 1000])))
    p.set_background(to_rgb(cfg["image"].get("background", [1.0, 1.0, 1.0])))
    for layer, title in zip(drawn, scalar_bars(drawn)):
        _colour_range(layer, log, log, True)
        _add_layer(p, layer, title)
    if cfg["axes"].get("orientation_axes", True):
        p.add_axes()
    _add_annotations(p, cfg, to_rgb(cfg["color"].get("text_color", [0.0, 0.0, 0.0])), log)
    log("orbit to the view you want, then close the window to save it")
    p.show(auto_close=False)
    frame = save_camera(path, p.camera)
    p.close()
    return frame


def build_layer(mesh, cfg, mode, log=print, warn=None):
    """One layer's surface (and streamlines) out of the whole mesh."""
    cropped = crop_mesh(mesh, cfg, log)
    maker = {"iso": _iso_surface, "slice": _slice_surface}[mode]
    surf = maker(cropped, cfg, log, warn)
    return Layer(cfg, apply_wall_gap(surf, cfg, log, warn))


def build_surface(cfg, mode, log=print, warn=None):
    """The cut surface for a mode, without rendering it. Returns (cfg, surf)."""
    cfg = deep_merge(DEFAULTS, cfg or {})
    check_body_trim(cfg, mode)
    check_streamlines(cfg, mode)
    check_surface(cfg, mode)
    mesh = read_mesh(cfg["input"]["vtu"], wanted_variables(cfg, mode),
                     cfg["input"].get("cache_derived"), log)
    return cfg, build_layer(mesh, cfg, mode, log, warn).surf


def _render(cfg, mode, log=print, warn=None, state=None):
    """Build the surface for a mode and render it.

    `state`, when given, comes back holding 'color_range' -- the scale actually
    used. A sweep renders one timestep at a time, so that is how the caller
    learns what an automatic scale came out as and holds it for the rest.
    """
    merged, surf = build_surface(cfg, mode, log, warn)
    outputs = render_surface(merged, surf, log, warn, state)
    if state is not None:
        state["color_range"] = merged["color"].get("range")
        # What the step made, for the caller's one line about it
        state["points"] = 0 if surf is None else surf.n_points
        if merged.get("_empty_reason"):
            state["why"] = merged["_empty_reason"]
        if mode == "iso":
            state["isovalues"] = [float(v) for v in merged["contour"].get("isosurfaces") or []]
    return outputs


def render_layers(cfg, log=print, warn=None, state=None):
    """Render the layers of a config read by plt/layers.py. Returns the files.

    `state` comes back holding 'color_ranges' {layer: [min, max]}, so a sweep can
    hold each layer's scale, and what the step made for its line.
    """
    from . import layers as layered

    layered.check(cfg)
    built = layered.build(cfg, log, warn)
    outputs = render_scene(cfg, built, log, warn, state)
    if state is not None:
        state["color_ranges"] = {la.name: la.cfg["color"].get("range")
                                 for la in built if not la.empty}
        state["points"] = sum(0 if la.surf is None else la.surf.n_points for la in built)
        empty = [la.name for la in built if la.empty]
        if empty:
            state["why"] = "layer " + ", ".join(empty) + " is empty"
        state["isovalues"] = [
            float(v) for la in built if "contour" in la.cfg and la.name in {
                x["name"] for x in cfg["_layers"] if x["type"] == "iso"}
            for v in la.cfg["contour"].get("isosurfaces") or []]
    return outputs


def render_iso(cfg, log=print, warn=None, state=None):
    """Render isosurface PNGs from a .vtu. Returns the list of written files."""
    return _render(cfg, "iso", log, warn, state)


def render_slice(cfg, log=print, warn=None, state=None):
    """Render cut-plane PNGs from a .vtu. Returns the list of written files."""
    return _render(cfg, "slice", log, warn, state)


def render_colorbar(cfg, path, log=print):
    """Save a standalone legend for cfg['color'] -- no surface, no scene.

    For a report figure: `field render slice`/`iso` can drop their baked-in
    scalar bar (color.show_scalar_bar: false) and this draws the same scale
    on its own, as vector PDF/SVG -- real text and lines rather than a raster
    crop off a screenshot, so it sits at whatever size a LaTeX figure wants
    without going soft. The two pieces are guaranteed to match because they
    read the same color: block; that is also why a range is required rather
    than taken from a surface -- there is no surface here to take one from.

    Needs matplotlib only, not pyvista, so it renders even where the 3-D path
    cannot (no OSMesa/OpenGL, or pyvista not installed at all).
    """
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.colors import LogNorm, Normalize

    color = cfg["color"]
    crange = color.get("range")
    if not crange:
        raise ValueError(
            "color.range is null -- a standalone legend has no surface to take "
            "a scale from. Set color.range in the config, or pass --color-range "
            "MIN MAX.")
    vmin, vmax = crange

    register_colormaps()          # small_rainbow, as elsewhere
    cmap = plt.get_cmap(to_cmap(color.get("preset", "coolwarm")))
    levels = color.get("levels")
    if levels:
        # Matches render_surface's n_colors=int(levels): the same map,
        # quantised to that many bands, the way a Tecplot legend is banded.
        cmap = cmap.resampled(int(levels))

    log_scale = bool(color.get("log_scale"))
    norm = (LogNorm(vmin=vmin, vmax=vmax) if log_scale
           else Normalize(vmin=vmin, vmax=vmax))

    vertical = color.get("orientation", "vertical") != "horizontal"
    text_color = to_rgb(color.get("text_color", [0.0, 0.0, 0.0]))
    fig = plt.figure(figsize=(1.6, 4.2) if vertical else (4.8, 1.3))
    # Nearly the whole figure is the bar itself: there is no scene to frame,
    # so nothing else earns the margin a normal axes would leave for one.
    rect = [0.38, 0.06, 0.24, 0.88] if vertical else [0.08, 0.5, 0.88, 0.28]
    ax = fig.add_axes(rect)

    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    cb = fig.colorbar(sm, cax=ax,
                      orientation="vertical" if vertical else "horizontal")
    cb.set_label(color.get("title") or color.get("variable") or "", color=text_color)
    cb.ax.tick_params(colors=text_color)
    cb.outline.set_edgecolor(text_color)
    if levels:
        # One tick per band boundary -- render_surface asks pyvista for the
        # same n_labels = levels + 1, so the two legends read alike.
        ticks = (np.geomspace(vmin, vmax, int(levels) + 1) if log_scale
                else np.linspace(vmin, vmax, int(levels) + 1))
        cb.set_ticks(ticks)

    transparent = bool(cfg.get("image", {}).get("transparent", True))
    if not transparent:
        fig.patch.set_facecolor(to_rgb(cfg.get("image", {}).get("background",
                                                                 [1.0, 1.0, 1.0])))
    # bbox_inches="tight" rather than tuning `rect` by hand: the rotated
    # ylabel and long tick labels (a wide log-scale range, a negative title)
    # extend past the axes rect above by different amounts each time, and a
    # fixed margin either clips them or wastes space. Tight cropping to what
    # was actually drawn gets both right regardless of the numbers in range.
    fig.savefig(path, transparent=transparent, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    log("saved %s" % path)
