"""
Field render command -- pictures from PLT field data via pyvista (Tecplot-free).

Two modes, differing only in the surface they cut out of the volume:
    iso     an isosurface of a scalar (Q-criterion for vortex tubes, say)
    slice   a cut plane, or a series of them along a normal

Everything else -- the PLT->VTU conversion and its cache, the domain crop, the
threshold, the colour map, the cameras, the screenshots -- is shared, which is
why they are one subcommand with a mode rather than two subcommands.
"""

import copy
import os
import re
import sys
import time
from pathlib import Path

from ....utils.colors import Colors
from ....utils.json_out import reporting
from ....utils.logger import Logger
from ....plt import layers as layered
from ....plt import render, render_config
from ....plt.convert import to_vtu, vorticity_mark
from ...case_iteration import is_wildcard_case, load_cases_from_directory
from ..locate import problem_name, find_plt, resolve_zone_or_exit, resolve_steps
from .templates import TEMPLATES


MODES = ("iso", "slice", "layers", "colorbar")

# Flags that mean rendering a surface: none of them apply to `colorbar`, which
# reads only the color: block and takes no case, .vtu or camera at all.
COLORBAR_IRRELEVANT = ("vtu", "case", "zone", "body", "camera", "pick_camera",
                       "nen", "no_vtp", "timestep", "t1", "t2", "freq")

# Flags that mean something in one mode only. Passing one to the other mode is
# an error rather than a silent no-op: `field render slice --values 20` is
# someone who thinks they are contouring, and quietly rendering a plane would
# answer a question they did not ask.
MODE_ONLY = {
    "iso":   ("contour", "values"),
    "slice": ("origin", "normal", "slices"),
}
# What `layers` refuses besides: each is one layer's setting, and there are several.
PER_LAYER = ("contour", "values", "origin", "normal", "slices", "color", "color_range")

GEOMETRY_EXT = (".vtp", ".vtu", ".vtk", ".csv")


def _resolve_output(args, mode, logger):
    """Resolve --output to (directory, ext).

    A run always writes into a directory of its own: even one timestep produces
    a file per camera view (filed under a subdirectory named for that view), and
    a range multiplies that by the number of steps.
    Loose files named after the .vtu would land in the case's binary/ among the
    PLTs, which is the last place to keep pictures.

    --output names that directory; its extension, if any, picks the format for
    what goes inside. Without --output the directory is render_<mode>.
    """
    raw = getattr(args, "output", None)
    if not raw:
        return f"render_{mode}", None
    ext = os.path.splitext(raw)[1].lower()
    if ext == "":
        return raw, None
    if ext in (".png", ".html") or ext in GEOMETRY_EXT:
        return os.path.splitext(raw)[0], ext
    logger.error(f"Unsupported --output extension '{ext}'. Use a bare NAME for a "
                 f"directory of images, or NAME with .png / .html / "
                 f"{' / '.join(GEOMETRY_EXT)} to pick what goes in it.")
    sys.exit(1)


def _output_dir(args, name):
    """Where the run's directory sits: under the case, or beside the .vtu."""
    raw = Path(name)
    if raw.is_absolute():
        target = raw
    elif getattr(args, "case", None):
        target = Path(args.case) / raw
    else:
        # --vtu with no case: keep the directory next to the file it came from.
        target = Path(args.vtu).parent / raw
    target.mkdir(parents=True, exist_ok=True)
    return target


def _check_mode_flags(args, mode, logger):
    """Reject a flag that belongs to the other mode."""
    if mode == "layers":
        for flag in PER_LAYER:
            if getattr(args, flag, None) not in (None, False):
                logger.error(f"--{flag.replace('_', '-')} sets one layer's value; with "
                             f"`field render layers` put it in that layer in --config")
                sys.exit(1)
        return
    for other, flags in MODE_ONLY.items():
        if other == mode:
            continue
        for flag in flags:
            if getattr(args, flag, None) not in (None, False):
                logger.error(f"--{flag.replace('_', '-')} is only for "
                             f"`field render {other}`, not `field render {mode}`")
                sys.exit(1)


def _parse_vector(text, what, logger):
    """'x' / '-z' / '1,1,0' -> what render.py accepts as a normal or origin."""
    if text is None:
        return None
    if "," not in text:
        return text                       # an axis name; render validates it
    try:
        parts = [float(v) for v in text.split(",")]
    except ValueError:
        logger.error(f"--{what} must be an axis (x/y/z) or numbers separated by "
                     f"commas, got '{text}'")
        sys.exit(1)
    if len(parts) != 3:
        logger.error(f"--{what} needs 3 comma-separated numbers, got {len(parts)}")
        sys.exit(1)
    return parts


def _check_range(pair, logger):
    """argparse has given us two floats; only the ordering is left to check."""
    if pair is None:
        return None
    lo, hi = pair
    if lo >= hi:
        logger.error(f"--color-range needs MIN below MAX, got {lo} and {hi}")
        sys.exit(1)
    return [lo, hi]


def _load_config(mode, base_cfg, path, logger, sections_hint):
    """Load --config, merge over base_cfg, or exit with a clear message.

    Same contract as --camera: a bad config should stop the run with a sentence,
    not a traceback -- and the way to get one is --write-template.
    """
    import yaml

    if not Path(path).exists():
        logger.error(f"config file not found: {path}\n"
                     f"        write a starting point with "
                     f"`field render {mode} --write-template {path}`")
        sys.exit(1)
    try:
        with open(path) as f:
            user_cfg = yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        logger.error(f"--config {path}: {e}")
        sys.exit(1)
    if not isinstance(user_cfg, dict):
        logger.error(f"--config {path}: expected a mapping of sections "
                     f"({sections_hint}), got {type(user_cfg).__name__}")
        sys.exit(1)
    problems = render_config.problems(user_cfg, mode)
    if problems:
        for line in problems:
            logger.error(f"--config {path}: {line}")
        sys.exit(1)
    return render.deep_merge(base_cfg, user_cfg), user_cfg


def _load_layers(args, logger):
    """`field render layers`: the picture, its layers and the user's config."""
    if not getattr(args, "config", None):
        logger.error("`field render layers` needs --config FILE with a layers: list; "
                     "write one with `field render layers --write-template layers.yml`")
        sys.exit(1)
    _, user_cfg = _load_config("layers", layered.default_picture(), args.config, logger,
                               "layers:, domain:, views: ...")
    return layered.read(user_cfg), user_cfg


def _each_config(cfg):
    """The picture's config and every layer's (just cfg for iso and slice)."""
    return [cfg] + [layer["cfg"] for layer in cfg.get("_layers") or []]


def _resolve_colorbar_output(args, logger):
    """--output for `colorbar`: one file, named directly -- not a directory
    of camera views, so it does not go through _resolve_output/_output_dir."""
    raw = getattr(args, "output", None)
    if not raw:
        logger.error("`field render colorbar` needs --output NAME.pdf (or .svg)")
        sys.exit(1)
    ext = os.path.splitext(raw)[1].lower()
    if ext not in (".pdf", ".svg"):
        logger.error(f"--output must end in .pdf or .svg for a colorbar, got "
                     f"'{raw}' -- a legend is one file, not a NAME/ of camera "
                     f"views like iso/slice write")
        sys.exit(1)
    parent = os.path.dirname(raw)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return raw


def _render_colorbar(args, logger):
    """`field render colorbar`: a standalone legend, no case or .vtu at all."""
    for flag in COLORBAR_IRRELEVANT:
        # Identity, not `not in (None, False)`: that membership test uses ==,
        # and 0.0 == False in Python -- so a genuine `--t1 0` would silently
        # pass as "not given" instead of being rejected.
        value = getattr(args, flag, None)
        if value is None or value is False:
            continue
        label = "<case>" if flag == "case" else f"--{flag.replace('_', '-')}"
        logger.error(f"{label} renders a surface; `field render colorbar` "
                     f"draws only the legend described by color: in "
                     f"--config, so it takes no case, .vtu or camera")
        sys.exit(1)

    args.color_range = _check_range(getattr(args, "color_range", None), logger)
    cfg = render.default_config("colorbar")
    user_cfg = {}
    if getattr(args, "config", None):
        cfg, user_cfg = _load_config("colorbar", cfg, args.config, logger, "color:, image:")
    if "layers" in user_cfg:
        _render_layer_colorbars(args, cfg, user_cfg, logger)
        return

    if getattr(args, "color", None):
        cfg["color"]["variable"] = args.color
    if args.color_range:
        cfg["color"]["range"] = args.color_range
    _check_config(cfg, logger)

    out_path = _resolve_colorbar_output(args, logger)
    try:
        render.render_colorbar(cfg, out_path, log=logger.info)
    except ImportError:
        logger.error("matplotlib is required for `field render colorbar`. "
                     "Install with: pip install matplotlib")
        sys.exit(1)
    except ValueError as e:
        logger.error(str(e))
        sys.exit(1)


def _render_layer_colorbars(args, cfg, user_cfg, logger):
    """The legends of a layers config: NAME_<layer>.pdf, one per layer."""
    if getattr(args, "color", None) or args.color_range:
        logger.error("--color and --color-range set one legend's values; a layers "
                     "config has one per layer, so set color: in each layer")
        sys.exit(1)
    picture = layered.read(user_cfg)
    stem, ext = os.path.splitext(_resolve_colorbar_output(args, logger))
    # A plain-coloured layer has no legend.
    scaled = [la for la in picture["_layers"] if la["cfg"]["surface"].get("color") is None]
    # Every range is looked at before any file is written.
    for layer in scaled:
        layer["cfg"]["image"] = cfg["image"]
        _check_config(layer["cfg"], logger)
        if layer["cfg"]["color"].get("range") is None:
            logger.error(f"layer {layer['name']}: color.range is null -- a legend on "
                         f"its own has no surface to take a scale from")
            sys.exit(1)
    for layer in scaled:
        try:
            render.render_colorbar(layer["cfg"], f"{stem}_{layer['name']}{ext}",
                                   log=logger.info)
        except ImportError:
            logger.error("matplotlib is required for `field render colorbar`. "
                         "Install with: pip install matplotlib")
            sys.exit(1)


def _resolve_steps(args, cfg, mode, logger):
    """Which timesteps to render. Returns (steps, binary_dir, problem).

    steps is [None] when the input is a .vtu rather than a case -- there is one
    thing to render and no step number attached to it.
    """
    if args.vtu:
        return [None], None, None
    if not args.case:
        # Nothing to render and nothing said about what to render: this is
        # someone finding their way, so show the mode's help rather than a
        # one-line complaint. (The same call `field extract` makes.)
        from .help_messages import print_iso_help, print_slice_help, print_layers_help
        logger.error("nothing to render: give a <case> [--timestep N or "
                     "--t1 A --t2 B], or --vtu PATH, or set input.vtu in a "
                     "--config file")
        print()
        {"iso": print_iso_help, "slice": print_slice_help,
         "layers": print_layers_help}[mode]()
        sys.exit(1)

    case_dir = Path(args.case)
    binary_dir = case_dir / "binary"
    if not binary_dir.exists():
        logger.error(f"Binary directory not found: {binary_dir}"); sys.exit(1)
    problem = problem_name(case_dir)

    steps, how = resolve_steps(args, binary_dir, problem)
    if steps is None:
        return [None], binary_dir, problem       # nothing asked: latest step
    if not steps:
        logger.error(f"No PLT files in the range given "
                     f"({args.t1} .. {args.t2}) under {binary_dir}")
        sys.exit(1)
    return steps, binary_dir, problem


def _body_vtu_for_step(cfg, step, binary_dir, problem, args, logger):
    """Convert the body zone for this timestep, or None if none was asked for.

    Per timestep, not once: the body deforms, so a surface cached from step 100
    would be drawn in the wrong place at step 500.
    """
    zone_name = cfg.get("body", {}).get("zone")
    if not zone_name:
        return None
    if not binary_dir:
        logger.warning(f"body.zone '{zone_name}' needs a case to read the zone "
                       f"from; ignoring it with --vtu input")
        return None
    plt_path = find_plt(binary_dir, problem, step)
    if not plt_path:
        return None
    return _convert_zone(plt_path, zone_name, args, logger)


def _follow_body_for_step(cfg, step, binary_dir, problem, args, logger):
    """The domain box for this timestep, moved onto domain.relative_to's zone.

    Per timestep for the same reason as the body: the body moves, and a box set
    once in absolute coordinates is left behind by it. The body.zone conversion
    is reused when it is the same zone, so following the drawn body is free.
    """
    dom = cfg["domain"]
    zone_name = dom.get("relative_to")
    if not zone_name:
        return dom
    if not binary_dir:
        logger.error(f"domain.relative_to '{zone_name}' needs a case to read the "
                     f"zone from; it cannot be used with --vtu input")
        sys.exit(1)
    if zone_name == cfg.get("body", {}).get("zone") and cfg["body"].get("vtu"):
        vtu = cfg["body"]["vtu"]
    else:
        plt_path = find_plt(binary_dir, problem, step)
        if not plt_path:
            logger.error(f"No PLT file for timestep {step} in {binary_dir}")
            sys.exit(1)
        vtu = _convert_zone(plt_path, zone_name, args, logger)
    import pyvista as pv
    try:
        out, centre = render.follow_body(dom, pv.read(vtu).points)
    except ValueError as e:
        where = f" (timestep {step})" if step is not None else ""
        logger.error(f"{e}{where}")
        sys.exit(1)
    logger.info(f"domain follows '{zone_name}', centred at "
                f"[{centre[0]:.4g}, {centre[1]:.4g}, {centre[2]:.4g}]")
    return out


def _vtu_for_step(args, cfg, step, binary_dir, problem, logger):
    """The .vtu for one timestep: explicit --vtu / config, or a converted PLT."""
    vtu = args.vtu or cfg["input"].get("vtu")
    if vtu:
        return vtu
    plt_path = find_plt(binary_dir, problem, step)
    if not plt_path:
        where = f"timestep {step}" if step is not None else "any timestep"
        logger.error(f"No PLT file for {where} in {binary_dir}"); sys.exit(1)
    return _convert_zone(plt_path, getattr(args, "zone", None), args, logger)


def _convert_zone(plt_path, zone_name, args, logger):
    """A PLT zone -> a cached .vtu sidecar beside it, converting if needed."""
    zone = _resolve_zone(plt_path, zone_name, logger)
    # The sidecar name carries the zone, because a zone-specific conversion is
    # not interchangeable with the default one and must not poison its cache.
    suffix = ".vtu" if zone is None else f".z{zone}.vtu"
    sidecar = Path(str(plt_path)[:-4] + suffix)

    if sidecar.exists() and sidecar.stat().st_mtime >= plt_path.stat().st_mtime:
        mark = vorticity_mark(sidecar)
        if mark is None:
            logger.info(f"{sidecar.name} was converted before the vorticity was "
                        "corrected -- converting it again")
        elif _vtu_complete(sidecar):
            if mark == 0:
                logger.warning(f"{sidecar.name}: its xVor, yVor, zVor are the PLT's "
                               "nodal sums, which could not be corrected")
            logger.info(f"using cached {sidecar.name}")
            _note(logger, "cached", sidecar.name)
            return str(sidecar)
        else:
            logger.warning(f"{sidecar.name} is truncated -- an interrupted "
                       f"conversion. Rebuilding it.")

    logger.info(f"converting {plt_path.name} -> {sidecar.name}")
    started = time.time()
    # Convert to a temporary name and rename into place, so a run killed
    # mid-conversion leaves no sidecar rather than half of one. A half-written
    # .vtu is newer than its .plt, so the cache check above would have trusted
    # it on every later run -- which is exactly how one got here.
    # The temp name must still end in .vtu: meshio picks its writer from the
    # extension, so a ".partial" suffix makes the conversion itself fail.
    tmp = sidecar.with_name(sidecar.stem + ".partial.vtu")
    # A run killed outright (SIGKILL, not Ctrl-C) cannot clean up after itself,
    # and these are as big as the .vtu they were becoming -- so sweep the last
    # one away rather than leaving it to fill the disk.
    tmp.unlink(missing_ok=True)
    try:
        out, info = to_vtu(str(plt_path), str(tmp), zone=zone,
                           nen=getattr(args, "nen", None))
        os.replace(tmp, sidecar)
    except BaseException:
        tmp.unlink(missing_ok=True)      # BaseException: KeyboardInterrupt too
        raise
    if info.get("vorticity") == "stored":
        logger.warning(f"{info['unused_nodes']:.0%} of the nodes belong to no element, "
                       "so xVor, yVor, zVor stay the PLT's nodal sums (is --nen right?)")
    if info.get("truncated"):
        logger.warning(f"connectivity incomplete: {info['nhex_valid']:,}/{info['nelem']:,} cells")
    _note(logger, "converted", time.time() - started)
    return str(sidecar)


def _note(logger, key, value):
    """Something about this step for its line (a _StepLog keeps it; the
    plain Logger of --pick-camera has nowhere to put it)."""
    notes = getattr(logger, "notes", None)
    if notes is not None and key not in notes:
        notes[key] = value


class _StepLog:
    """One step's messages, kept to be printed with its line: in order, and not
    mixed into another step's under -j (a worker hands it back to the parent).
    Plain attributes only, so it pickles."""

    def __init__(self, verbose=False):
        self.verbose = verbose
        self.lines = []                  # (level, message)
        self.notes = {}

    def info(self, message):
        self.lines.append(("info", str(message)))

    def warning(self, message):
        self.lines.append(("warn", str(message)))

    def error(self, message):
        self.lines.append(("error", str(message)))

    def success(self, message):
        pass


_NUMBER = re.compile(r"[-+]?\d[\d.,]*(?:e[-+]?\d+)?")


def _shown(path):
    """A path as it is shown: relative to here when it is below here."""
    rel = os.path.relpath(path)
    return str(path) if rel.startswith("..") else rel


def _fmt_seconds(s):
    return f"{s:.1f} s" if s < 60 else f"{int(s // 60)} min {int(s % 60):02d} s"


class _Progress:
    """The step lines of a run and its warnings, each kind said once: the
    same sentence with another number in it every step is noise (the number
    that changes goes on the step line instead)."""

    def __init__(self, total, mode, ext, verbose):
        self.total, self.mode, self.ext, self.verbose = total, mode, ext, verbose
        self.said = set()
        self.covered = []                # warnings the header already gave
        self.started = time.time()
        self.failed = []
        self.steps = []                  # what --json says of each step

    def warn(self, message):
        key = _NUMBER.sub("#", message)
        if key in self.said or message.startswith(tuple(self.covered)):
            return
        self.said.add(key)
        print(f"  {Colors.YELLOW}⚠{Colors.RESET}  {message}", flush=True)

    def start(self, n, step):
        """The start of a step's line, finished by done(): a serial step can
        take minutes, so say which one is under way."""
        if sys.stdout.isatty() and not self.verbose:
            print(self._head(n, step) + f"  {Colors.DIM}…{Colors.RESET}", end="", flush=True)
            return True
        return False

    def _head(self, n, step):
        width = len(str(self.total))
        what = f"step {step}" if step is not None else "input"
        return f"  {Colors.DIM}[{n:>{width}}/{self.total}]{Colors.RESET} {what}"

    def done(self, n, step, steplog, outs, seconds, error=None, started=False):
        self.steps.append({"timestep": step, "ok": not error,
                           "files": [os.path.abspath(f) for f in outs],
                           "seconds": round(seconds, 2),
                           **({"error": next((m for lv, m in steplog.lines if lv == "error"), error)}
                              if error else {})})
        notes = steplog.notes
        parts = []
        if "converted" in notes:
            parts.append(f"converted {notes['converted']:.1f} s")
        elif "cached" in notes:
            parts.append(f"{Colors.DIM}cached{Colors.RESET}")
        if error:
            parts.append(f"{Colors.RED}failed{Colors.RESET}")
        else:
            points = notes.get("points")
            if points == 0:
                why = notes.get("why")
                parts.append(f"{Colors.YELLOW}empty {self.mode}{Colors.RESET}"
                             + (f" {Colors.DIM}({why}){Colors.RESET}" if why else ""))
            elif points is not None:
                parts.append(f"{points:,} points")
            iso = notes.get("isovalues")
            if iso:
                parts.append("iso " + ", ".join(f"{v:.4g}" for v in iso))
            noun = {".html": "page"}.get(self.ext, "file" if self.ext in GEOMETRY_EXT else "image")
            parts.append(f"{len(outs)} {noun}{'' if len(outs) == 1 else 's'}")
        parts.append(f"{Colors.DIM}{_fmt_seconds(seconds)}{Colors.RESET}")
        line = "  ·  ".join(parts)
        if started:
            print(f"\r\033[K", end="")
        print(f"{self._head(n, step)}  {line}", flush=True)
        for level, message in steplog.lines:
            if level == "warn":
                self.warn(message)
            elif level == "error":
                print(f"      {Colors.RED}{message}{Colors.RESET}", file=sys.stderr, flush=True)
            elif self.verbose:
                message = message.replace(os.getcwd() + os.sep, "")
                print(f"      {Colors.DIM}{message}{Colors.RESET}", flush=True)
        if error:
            self.failed.append(step)
            if error != "see the error above":
                print(f"      {Colors.RED}{error}{Colors.RESET}", file=sys.stderr, flush=True)



def _vtu_complete(path):
    """Is this .vtu whole? A complete one closes its root </VTKFile> element.

    Checking the tail is cheap and catches the failure that actually happens --
    a conversion cut short, leaving a file that parses as XML right up until it
    stops. Reading it properly would cost as much as rebuilding it.
    """
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - 200))
            return f.read().rstrip().endswith(b"</VTKFile>")
    except OSError:
        return False


def _resolve_zone(plt_path, zone_name, logger):
    """A --zone name -> its index in the PLT, or None for the first volume zone."""
    if not zone_name:
        return None
    from ....plt.fxplt import PltFile

    plt = PltFile(str(plt_path))
    return resolve_zone_or_exit(plt, zone_name, plt_path, logger)


def _apply_overrides(args, cfg, mode):
    """Map the CLI flags onto the config for the mode in play."""
    if getattr(args, "color", None):
        cfg["color"]["variable"] = args.color
    if getattr(args, "color_range", None):
        cfg["color"]["range"] = args.color_range
    if getattr(args, "body", None):
        cfg["body"]["zone"] = args.body
    if getattr(args, "no_vtp", False):
        # The flag only turns it off, so it overrides a config that left it on
        # without needing a config edit to get images alone.
        cfg["output"]["save_vtp"] = False

    if mode == "layers":
        return
    if mode == "iso":
        if getattr(args, "contour", None):
            cfg["contour"]["variable"] = args.contour
        if getattr(args, "values", None):
            cfg["contour"]["isosurfaces"] = args.values
    else:
        if getattr(args, "normal", None):
            cfg["slice"]["normal"] = args.normal
        if getattr(args, "origin", None):
            cfg["slice"]["origin"] = args.origin
        if getattr(args, "slices", None):
            cfg["slice"]["count"] = args.slices


def _aim_camera_at_the_plane(args, cfg, user_cfg):
    """Point the default slice view down the requested normal.

    Only when the user gave no views: of their own -- an explicit views: block
    always wins, since they have said what they want to look at.
    """
    if "views" in (user_cfg or {}):
        return
    direction = render.view_direction_for(cfg["slice"]["normal"])
    if direction:
        for view in cfg["views"]:
            view["direction"] = direction


def _check_config(cfg, logger):
    """Catch config values that would only fail deep inside the renderer.

    A malformed colour range is the one that bites: `range: [-0.5 0.5]` is
    valid YAML for a *one-element list holding the string* "-0.5 0.5", not two
    numbers, and it surfaces much later as an IndexError out of pyvista with
    nothing pointing back at the file.
    """
    try:
        render.followed_axes(cfg.get("domain", {}))
    except ValueError as e:
        logger.error(str(e))
        sys.exit(1)
    rng = cfg["color"].get("range")
    if rng is None:
        return
    ok = (isinstance(rng, (list, tuple)) and len(rng) == 2
          and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in rng))
    if not ok:
        logger.error(f"color.range must be two numbers, e.g. [-0.5, 0.5] -- got "
                     f"{rng!r}.")
        if isinstance(rng, (list, tuple)) and len(rng) == 1:
            logger.error("        That is what a missing comma looks like: YAML "
                         "reads [-0.5 0.5] as one string, not two numbers.")
        sys.exit(1)
    if rng[0] >= rng[1]:
        logger.error(f"color.range needs MIN below MAX, got {rng[0]} and {rng[1]}")
        sys.exit(1)


def _apply_camera(args, cfg, logger):
    """--camera FILE: render from a saved view instead of the mode's defaults."""
    camera = getattr(args, "camera", None)
    if not camera:
        return
    if not Path(camera).exists():
        logger.error(f"camera file not found: {camera}")
        sys.exit(1)
    # Read it now, not at the first screenshot: a frame that turns out to be
    # unusable should stop the run before it converts a hundred PLT files.
    try:
        from ....plt.camera import load_camera
        load_camera(camera)
    except Exception as e:
        logger.error(f"--camera {camera}: {e}")
        sys.exit(1)
    # One view from the saved frame, replacing the mode's defaults: a chosen
    # camera is the answer to "which view", so the others would be noise --
    # multiplied by every timestep of a sweep.
    cfg["views"] = [{"name": "view", "camera_file": camera}]


def _pick_camera(args, cfg, mode, steps, binary_dir, problem, path, logger):
    """Show one timestep, save the view the user settles on, and stop.

    Choosing a camera is a setup step, not a render: it runs on a single step
    (the first selected) and writes a file, rather than producing pictures.
    """
    step = steps[0]
    cfg = copy.deepcopy(cfg)
    cfg["input"]["vtu"] = _vtu_for_step(args, cfg, step, binary_dir, problem, logger)
    for one in _each_config(cfg):
        one["domain"] = _follow_body_for_step(one, step, binary_dir, problem, args,
                                              logger)
    if step is not None:
        logger.info(f"picking a camera on timestep {step}")

    try:
        if mode == "layers":
            built = layered.build(cfg, log=logger.info)
            frame = render.pick_layers(cfg, built, path, log=logger.info)
        else:
            cfg, surf = render.build_surface(cfg, mode, log=logger.info)
            frame = render.pick_camera(cfg, surf, path, log=logger.info)
    except ImportError:
        logger.error(f"pyvista is required for `field render {mode}`. "
                     f"Install with: pip install pyvista")
        sys.exit(1)
    except Exception as e:
        logger.error(f"could not pick a camera: {e}")
        sys.exit(1)

    where = f" from timestep {step}" if step is not None else ""
    print(f"saved the view{where} -> {path}")
    print(f"  reuse it: field render {mode} "
          f"{args.case or '<case>'} --camera {path}")
    print(f"  position {[round(v, 4) for v in frame['position']]}  "
          f"focal {[round(v, 4) for v in frame['focal']]}")


def execute_render(args):
    from .help_messages import (print_render_help, print_iso_help,
                                print_slice_help, print_layers_help, print_colorbar_help)

    mode_help = {"iso": print_iso_help, "slice": print_slice_help,
                 "layers": print_layers_help, "colorbar": print_colorbar_help}
    mode = getattr(args, "mode", None)

    if getattr(args, "help", False):
        mode_help.get(mode, print_render_help)()
        return

    logger = Logger(verbose=getattr(args, "verbose", False))

    if not mode:
        print_render_help()
        sys.exit(0)
    if mode not in MODES:
        # Both positionals are optional, so a forgotten mode word binds the case
        # to `mode`. Say that in the error itself -- logger.info is silent
        # without --verbose, which is exactly when the hint is needed.
        hint = ""
        if Path(mode).is_dir():
            hint = (f"\n        '{mode}' looks like a case -- did you mean "
                    f"`field render iso {mode}`?")
        logger.error(f"Unknown render mode '{mode}'. "
                     f"Available: {', '.join(MODES)}{hint}")
        sys.exit(1)

    _check_mode_flags(args, mode, logger)

    if getattr(args, "json", False):
        for flag, given in (("--write-template", getattr(args, "write_template", None)),
                            ("--pick-camera", getattr(args, "pick_camera", None)),
                            ("colorbar", mode == "colorbar")):
            if given:
                logger.error(f"--json reports on rendered steps; it does not go with {flag}")
                sys.exit(1)

    if getattr(args, "write_template", None):
        with open(args.write_template, "w") as f:
            f.write(TEMPLATES[mode])
        logger.success(f"wrote {mode} config template -> {args.write_template}")
        return

    if mode == "colorbar":
        _render_colorbar(args, logger)
        return

    # `*` means every case in the .cases.yml registry, as it does for `case out`,
    # `case check` and `run`. Rendering is the same job per case, so it is the
    # loop that differs, not the work.
    with reporting(args, "field render"):
        if is_wildcard_case(getattr(args, "case", None)):
            _render_all_cases(args, mode, logger)
            return
        _render_one_case(args, mode, logger)


def _render_all_cases(args, mode, logger):
    """Render every case in the .cases.yml registry of the working directory.

    One bad case does not stop the rest: a registry usually outlives some of
    the runs in it, and a missing binary/ in the third of twenty is a reason to
    skip that one, not to throw away the other nineteen. What each case did is
    said at the end.
    """
    if getattr(args, "pick_camera", None):
        logger.error("--pick-camera opens a window to orbit, so it takes one "
                     "case, not `*`. Pick the view on a single case and reuse "
                     "it across the rest with --camera.")
        sys.exit(1)
    if getattr(args, "vtu", None):
        logger.error("--vtu names one file and `*` means every case; the two "
                     "cannot both say what to render. Drop one.")
        sys.exit(1)

    cases = load_cases_from_directory(Path.cwd())
    if not cases:
        logger.error(f"`*` renders every case in the .cases.yml registry, and there "
                     f"is none in {Path.cwd()}.\n"
                     f"        Build one with `case add`, or name a case "
                     f"directly: `field render {mode} <case>`.")
        sys.exit(1)

    # One colour scale for the whole run when none was configured, taken from
    # the first case that yields a surface. Cases coloured on their own scales
    # cannot be compared, which is the entire point of rendering them together.
    shared = {}
    done, skipped = [], []
    for i, entry in enumerate(cases, 1):
        name = entry.get("name", "?")
        path = Path(entry.get("path", ""))
        print(f"\n{Colors.BOLD}[{i}/{len(cases)}]{Colors.RESET} {Colors.CYAN}{name}{Colors.RESET}"
              f"  {Colors.DIM}{'─' * max(0, 60 - len(name))}{Colors.RESET}", flush=True)
        if not path.exists():
            logger.warning(f"case directory not found: {path} -- skipping")
            skipped.append((name, "no such directory"))
            report = getattr(args, "_report", None)
            if report:
                report.case(path, mode=mode, error="no such directory")
            continue
        case_args = copy.copy(args)
        case_args.case = str(path)
        try:
            _render_one_case(case_args, mode, logger, shared)
            done.append(name)
        except SystemExit:
            # _render_one_case says what went wrong before it exits; here the
            # only decision left is to carry on to the next case.
            skipped.append((name, "see the error above"))
            report = getattr(args, "_report", None)
            if report and not any(c["path"] == os.path.abspath(path) for c in report.cases):
                report.case(path, mode=mode, error="see the messages on stderr")

    # print, not logger.success: the tally of a twenty-case run is the one line
    # that must not need --verbose to appear.
    scale = (f" on one colour scale [{shared['color_range'][0]:.4g}, "
             f"{shared['color_range'][1]:.4g}]" if shared.get("color_range") else
             " on one colour scale per layer" if shared.get("color_ranges") else "")
    mark = f"{Colors.GREEN}✓{Colors.RESET}" if not skipped else f"{Colors.YELLOW}⚠{Colors.RESET}"
    print(f"\n{mark} rendered {len(done)}/{len(cases)} case"
          f"{'' if len(cases) == 1 else 's'}{scale}")
    for name, why in skipped:
        logger.warning(f"  skipped {name}: {why}")
    if not done:
        sys.exit(1)


def _render_step(args, cfg, mode, step, binary_dir, problem, out_dir, stem, ext,
                 state, logger):
    """Convert and render one timestep; the files it wrote."""
    renderer = {"iso": render.render_iso, "slice": render.render_slice,
                "layers": render.render_layers}[mode]
    step_cfg = copy.deepcopy(cfg)
    step_cfg["input"]["vtu"] = _vtu_for_step(args, cfg, step, binary_dir,
                                             problem, logger)
    step_cfg["body"]["vtu"] = _body_vtu_for_step(cfg, step, binary_dir,
                                                 problem, args, logger)
    # Each layer crops with its own box, over the same flow and body.
    for layer in step_cfg.get("_layers") or []:
        for key in ("input", "body"):
            layer["cfg"][key] = step_cfg[key]
    for one in _each_config(step_cfg):
        one["domain"] = _follow_body_for_step(one, step, binary_dir,
                                              problem, args, logger)
    base = str(out_dir / (stem if step is None else f"{stem}_{step}"))
    if ext in GEOMETRY_EXT:
        step_cfg["output"]["geometry"] = base + ext
        step_cfg["output"]["images"] = False
    else:
        step_cfg["output"]["prefix"] = base
        if ext == ".png":
            step_cfg["output"]["image_path"] = base + ".png"
            step_cfg["output"]["save_vtp"] = False
        elif ext == ".html":
            # The page carries the surface inside it, so a .vtp beside it
            # would be the same geometry twice.
            step_cfg["output"]["html"] = base + ".html"
            step_cfg["output"]["save_vtp"] = False

    try:
        outs = renderer(step_cfg, log=logger.info, warn=logger.warning,
                        state=state)
    except ImportError:
        logger.error(f"pyvista is required for `field render {mode}`. "
                     f"Install with: pip install pyvista")
        sys.exit(1)
    except Exception as e:
        where = f" (timestep {step})" if step is not None else ""
        logger.error(f"rendering failed{where}: {e}")
        sys.exit(1)

    _note(logger, "points", state.get("points"))
    _note(logger, "why", state.get("why"))
    if state.get("isovalues") and any(
            one["contour"].get("isosurfaces") is None for one in _each_config(cfg)):
        _note(logger, "isovalues", state["isovalues"])    # automatic: it changes per step
    return outs


def _scales(cfg):
    """(key, the config whose color.range it is): one for iso and slice, one per
    layer of a composed picture."""
    if cfg.get("_layers"):
        return [(layer["name"], layer["cfg"]) for layer in cfg["_layers"]]
    return [(None, cfg)]


def _take_shared_scales(cfg, shared):
    """Give a case the scales an earlier one of this `*` run settled on."""
    for name, one in _scales(cfg):
        got = ((shared or {}).get("color_range") if name is None
               else (shared or {}).get("color_ranges", {}).get(name))
        if got and one["color"].get("range") is None:
            one["color"]["range"] = list(got)


def _hold_colour_scale(cfg, state, step, total, shared, logger):
    """An automatic colour scale is worked out from the first step's surface
    and then held: rescaling every frame to its own data is what makes a
    sweep's frames incomparable, and holding one scale is the whole point
    of asking for a range at all. A layer empty at the first step takes its
    scale from the first step where it is not."""
    for name, one in _scales(cfg):
        got = (state.get("color_range") if name is None
               else state.get("color_ranges", {}).get(name))
        if one["color"].get("range") is not None or not got:
            continue
        one["color"]["range"] = list(got)
        if total > 1:
            whose = "" if name is None else f" of layer {name}"
            logger.info(f"holding the colour scale{whose} from timestep {step}: "
                        f"[{got[0]:.4g}, {got[1]:.4g}]")
        if shared is None:
            continue
        if name is None:
            shared.setdefault("color_range", list(got))
        else:
            shared.setdefault("color_ranges", {}).setdefault(name, list(got))


def _step_worker(job):
    """One timestep in a worker process: (step, files written, error or None).
    sys.exit in the helpers (after they have said why) is an error here, not
    the end of the run: the other steps carry on."""
    (step, args, cfg, mode, binary_dir, problem, out_dir, stem, ext, verbose) = job
    logger = _StepLog(verbose)
    started = time.time()
    try:
        outs, error = _render_step(args, cfg, mode, step, binary_dir, problem, out_dir,
                                   stem, ext, {"range_checked": True}, logger), None
    except SystemExit:
        outs, error = [], "see the error above"
    except Exception as e:
        outs, error = [], str(e)
    return step, outs, error, logger, time.time() - started


def _render_parallel(args, cfg, mode, steps, binary_dir, problem, out_dir, stem,
                     ext, jobs, progress):
    """The steps over `jobs` processes, each converting and rendering its own
    PLT. Spawned, not forked: a forked VTK/OpenGL context is not one to share.
    Each holds a whole .vtu in memory, so jobs is bounded by memory as much as
    by cores. A step's line is printed as it finishes."""
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor, as_completed

    # Only what the helpers read from args, so the job pickles whatever else
    # the parser hung on the namespace.
    from types import SimpleNamespace
    lean = SimpleNamespace(vtu=getattr(args, "vtu", None), zone=getattr(args, "zone", None),
                           nen=getattr(args, "nen", None))
    jobs = min(jobs, len(steps))
    print(f"  {Colors.DIM}the other {len(steps)} in {jobs} processes, "
          f"in the order they finish{Colors.RESET}", flush=True)
    written = []
    pool = ProcessPoolExecutor(max_workers=jobs, mp_context=mp.get_context("spawn"))
    try:
        futures = [pool.submit(_step_worker, (step, lean, cfg, mode, binary_dir, problem,
                                              out_dir, stem, ext, progress.verbose))
                   for step in steps]
        for n, fut in enumerate(as_completed(futures), progress.total - len(steps) + 1):
            step, outs, error, steplog, seconds = fut.result()
            progress.done(n, step, steplog, outs, seconds, error)
            written += outs
    except BaseException:
        # Ctrl-C: drop what has not started rather than rendering it anyway
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    pool.shutdown()
    return written


def _steps_text(steps):
    if steps == [None]:
        return "latest step"
    if len(steps) == 1:
        return f"step {steps[0]}"
    gaps = {b - a for a, b in zip(steps, steps[1:])}
    every = f" every {gaps.pop()}" if len(gaps) == 1 else ""
    return f"{len(steps)} steps, {steps[0]}–{steps[-1]}{every}"


def _surface_text(cfg, mode):
    if mode == "iso":
        values = cfg["contour"].get("isosurfaces")
        return (f"{cfg['contour']['variable']} = "
                + (", ".join(f"{v:g}" for v in values) if values else "auto"))
    sl = cfg["slice"]
    normal = sl.get("normal")
    normal = normal if isinstance(normal, str) else ",".join(f"{v:g}" for v in normal)
    return f"normal {normal}" + (f", {sl['count']} planes" if (sl.get("count") or 1) > 1 else "")


def _colour_text(cfg):
    solid = cfg["surface"].get("color")
    if solid is not None:
        return f"plain {solid}"
    rng = cfg["color"].get("range")
    return cfg["color"]["variable"] + (f" [{rng[0]:g}, {rng[1]:g}]" if rng else "")


def _print_header(args, cfg, mode, steps, out_dir, jobs):
    """What this run is: the case, the steps, the surface and the colour, the
    views, and where the pictures go -- before the first step's minutes."""
    source = Path(args.case).resolve().name if getattr(args, "case", None) \
        else Path(args.vtu or cfg["input"].get("vtu") or "?").name
    views = [v.get("name", "view") for v in cfg.get("views", [])]
    print(f"{Colors.BOLD}field render {mode}{Colors.RESET}  {Colors.CYAN}{source}{Colors.RESET}"
          f"  {Colors.DIM}·{Colors.RESET}  {_steps_text(steps)}"
          + (f"  {Colors.DIM}·{Colors.RESET}  -j {jobs}" if jobs > 1 else ""))
    if mode == "layers":
        rows = [(layer["name"],
                 f"{layer['type']}  {_surface_text(layer['cfg'], layer['type'])}"
                 f"  {_colour_text(layer['cfg'])}") for layer in cfg["_layers"]]
    else:
        rows = [(mode, _surface_text(cfg, mode)), ("colour", _colour_text(cfg))]
    width = max(7, *(len(label) + 1 for label, _ in rows))
    if views:
        rows.append(("views", ", ".join(views)))
    rows.append(("output", _shown(out_dir) + os.sep))
    for label, value in rows:
        print(f"  {Colors.DIM}{label:<{width}}{Colors.RESET}{value}")
    print(flush=True)


def _ranges(cfg):
    """The colour ranges of the run for --json, as they stand at its end."""
    scales = [{"layer": name, "variable": one["color"]["variable"],
               "range": None if one["surface"].get("color") is not None
               else one["color"].get("range")} for name, one in _scales(cfg)]
    if cfg.get("_layers"):
        return scales
    return scales[0]["range"]


def _render_one_case(args, mode, logger, shared=None):
    """Render the one case named by args.case (or --vtu)."""
    args.normal = _parse_vector(getattr(args, "normal", None), "normal", logger)
    args.origin = _parse_vector(getattr(args, "origin", None), "origin", logger)
    args.color_range = _check_range(getattr(args, "color_range", None), logger)

    user_cfg = {}
    if mode == "layers":
        cfg, user_cfg = _load_layers(args, logger)
    else:
        cfg = render.default_config(mode)
        if getattr(args, "config", None):
            cfg, user_cfg = _load_config(mode, cfg, args.config, logger,
                                         "input:, iso:, views: ...")
    _apply_overrides(args, cfg, mode)
    # --body and --no-vtp are the picture's, and its layers see the same.
    for layer in cfg.get("_layers") or []:
        for key in ("input", "body", "output"):
            layer["cfg"][key] = cfg[key]
    # Across `*`, the scale the first case settled on carries to the rest, for
    # the same reason it carries across a sweep's timesteps.
    _take_shared_scales(cfg, shared)
    if mode == "slice":
        _aim_camera_at_the_plane(args, cfg, user_cfg)

    pick = getattr(args, "pick_camera", None)
    if getattr(args, "camera", None) and pick:
        logger.error("--camera reads a saved view and --pick-camera writes one; "
                     "give one or the other")
        sys.exit(1)
    _apply_camera(args, cfg, logger)
    for one in _each_config(cfg):
        _check_config(one, logger)
    try:
        if mode == "layers":
            layered.check(cfg)
        else:
            render.check_body_trim(cfg, mode)
            render.check_streamlines(cfg, mode)
            render.check_surface(cfg, mode)
    except ValueError as e:
        logger.error(str(e))
        sys.exit(1)

    name, ext = _resolve_output(args, mode, logger)
    steps, binary_dir, problem = _resolve_steps(args, cfg, mode, logger)

    if pick:
        _pick_camera(args, cfg, mode, steps, binary_dir, problem, pick, logger)
        return
    out_dir = _output_dir(args, name)
    stem = Path(name).name

    total = len(steps)
    jobs = max(1, min(getattr(args, "jobs", None) or 1, total))
    verbose = getattr(args, "verbose", False)
    _print_header(args, cfg, mode, steps, out_dir, jobs)
    progress = _Progress(total, mode, ext, verbose)
    report = getattr(args, "_report", None)
    entry = None
    if report:
        entry = report.case(args.case or args.vtu or cfg["input"].get("vtu"), mode=mode,
                            variable=None if mode == "layers" else cfg["color"]["variable"],
                            color_range=lambda: _ranges(cfg), steps=progress.steps,
                            elapsed=lambda: round(time.time() - progress.started, 2))
    pictured = [layer["cfg"] for layer in cfg.get("_layers") or []] or [cfg]
    if total > 1 and any(one["color"].get("range") is None
                         and one["surface"].get("color") is None for one in pictured):
        # The *effective* range, not the flag: a config file's color.range
        # fixes the scale just as well as --color-range. The first step is
        # not necessarily the strongest, and anything past its range clips.
        progress.warn(f"automatic colour scale: taken from step {steps[0]} and held, so "
                      f"stronger later steps clip. --color-range MIN MAX sets it.")
    for layer in cfg.get("_layers") or []:
        if layer["type"] == "iso" and layer["cfg"]["contour"].get("isosurfaces") is None:
            progress.warn(f"layer {layer['name']}: no isosurface value: "
                          f"{layer['cfg']['contour']['variable']} is contoured at a "
                          f"percentile of each step's data. contour.isosurfaces fixes it.")
            progress.covered.append(f"layer {layer['name']}: no isosurface value given")
    if mode == "iso" and cfg["contour"].get("isosurfaces") is None:
        progress.warn(f"no isosurface value: {cfg['contour']['variable']} is contoured at "
                      f"a percentile of each step's data (the value is on each line). "
                      f"--values V fixes it.")
        progress.covered.append("no isosurface value given")

    # Scratch shared by every step of the run: the colour scale the first one
    # settled on, and which one-off warnings have already been said.
    state = {}
    written = []
    for n, step in enumerate(steps if jobs == 1 else steps[:1], 1):
        steplog = _StepLog(verbose)
        shown = progress.start(n, step)
        started = time.time()
        try:
            outs = _render_step(args, cfg, mode, step, binary_dir, problem,
                                out_dir, stem, ext, state, steplog)
        except SystemExit:
            # The step said why; the line and its messages still go out
            progress.done(n, step, steplog, [], time.time() - started,
                          "see the error above", shown)
            raise
        _hold_colour_scale(cfg, state, step, total, shared, steplog)
        progress.done(n, step, steplog, outs, time.time() - started, None, shown)
        written += outs
    if jobs > 1:
        # The first step ran above, alone: it fixes the colour scale (and
        # starts xvfb, whose DISPLAY the workers inherit), so every frame the
        # workers draw is on the same scale as if they had run in order.
        written += _render_parallel(args, cfg, mode, steps[1:], binary_dir, problem,
                                    out_dir, stem, ext, jobs, progress)

    noun = {".html": "page"}.get(ext, "file" if ext in GEOMETRY_EXT else "image")
    if not written:
        logger.warning(f"nothing written (empty {mode}?)")
        sys.exit(1)
    views = sorted({Path(f).parent.name for f in written
                    if Path(f).parent != out_dir and Path(f).parent.parent == out_dir})
    where = _shown(out_dir) + os.sep + (f" {{{','.join(views)}}}" if views else "")
    ok = len(steps) - len(progress.failed)
    if entry:
        # A run of the latest step, or of a --vtu, has no number on its line
        if steps == [None] and binary_dir and not args.vtu:
            latest = find_plt(binary_dir, problem, None)
            found = re.search(r"\.(\d+)\.plt$", str(latest))
            for one in progress.steps:
                one["timestep"] = int(found.group(1)) if found else None
        entry["ok"] = not progress.failed
    print(f"{Colors.GREEN}✓{Colors.RESET} {len(written)} {noun}{'' if len(written) == 1 else 's'}"
          f" over {ok} step{'' if ok == 1 else 's'}"
          f" in {_fmt_seconds(time.time() - progress.started)}  →  {where}")
    if progress.failed:
        logger.warning(f"{len(progress.failed)} step{'' if len(progress.failed) == 1 else 's'} "
                       f"failed: {', '.join(str(s) for s in sorted(progress.failed))}")
