"""Help text for `field render` and its modes."""

from ....utils.colors import Colors


_COMMON_INPUT = f"""\
{Colors.BOLD}INPUT (one of):{Colors.RESET}
    {Colors.YELLOW}<case> [--timestep N]{Colors.RESET}   Convert the case's PLT (latest, or step N) and render
    {Colors.YELLOW}<case> --t1 A --t2 B{Colors.RESET}   {Colors.BOLD}One figure per timestep{Colors.RESET} in the range
                           {Colors.YELLOW}--freq N{Colors.RESET} keeps only steps that are multiples of N
                           {Colors.DIM}(the t1/t2/freq context supplies these: use t1:100 t2:500){Colors.RESET}
                           {Colors.YELLOW}-j N{Colors.RESET} renders them in N processes: the first step
                           alone (it fixes the colour scale), the rest in
                           parallel. Each holds one .vtu in memory (0.8 GB
                           for a 170 MB PLT), so N is bounded by memory too
    {Colors.YELLOW}*{Colors.RESET}                      {Colors.BOLD}Every case{Colors.RESET} in the .cases.yml registry of the working
                           directory, as `case out` and `run` take it. Each
                           writes into its own <case>/NAME/, and one failing
                           case does not stop the others. Without a colour
                           range set, the scale from the first case is held
                           across the rest so they can be compared
    {Colors.YELLOW}--vtu PATH{Colors.RESET}             Render an existing .vtu directly
    {Colors.YELLOW}--config FILE{Colors.RESET}          YAML config (input.vtu may be set there)"""

_COMMON_COLOR = f"""\
    {Colors.YELLOW}--color NAME{Colors.RESET}           Scalar to colour by          (default: U; use W for z-flow)
    {Colors.YELLOW}--color-range MIN MAX{Colors.RESET}  Fix the colour scale to this span (two numbers,
                           space-separated, so a negative MIN works)
                           {Colors.DIM}Without it the scale is taken from the first surface and
                           held for the rest of a sweep, so the frames stay
                           comparable -- but a later step with stronger
                           structures clips at the ends. Rendering a range
                           without it is warned about.
                           A range narrower than the data is warned about too:
                           outside it every point clamps to one of the two end
                           colours, and the surface comes out in two flat
                           colours rather than a gradient.{Colors.RESET}"""

_COMMON_OUTPUT = f"""\
{Colors.BOLD}OUTPUT:{Colors.RESET}
    Everything goes in a {Colors.BOLD}directory under the case{Colors.RESET}: one run writes a file per
    camera view, and a timestep range multiplies that by the number of steps.

    {Colors.YELLOW}--output NAME{Colors.RESET}          The directory <case>/NAME/  (default: render_<mode>/)
    {Colors.YELLOW}--output NAME.png{Colors.RESET}      ... holding PNGs only, no .vtp (single view)
    {Colors.YELLOW}--no-vtp{Colors.RESET}               Images only: skip the .vtp written beside each one
    {Colors.YELLOW}--output NAME.html{Colors.RESET}     ... holding a page you can {Colors.BOLD}orbit in a browser{Colors.RESET}: one
                           per timestep, no camera views, nothing to install to
                           open it. Writing it needs {Colors.YELLOW}trame{Colors.RESET} alongside pyvista
                           {Colors.DIM}(pip install trame trame-vtk trame-vuetify){Colors.RESET}
    {Colors.YELLOW}--output NAME.vtp{Colors.RESET}      ... holding the cut surface -- {Colors.BOLD}no image is rendered{Colors.RESET}
    {Colors.YELLOW}          NAME.vtu{Colors.RESET}      the same, as an unstructured grid
    {Colors.YELLOW}          NAME.csv{Colors.RESET}      the same, as an x,y,z + variables point table

    {Colors.DIM}Images are filed by camera view, one directory each, named for the step:

        <case>/NAME/<view>/NAME_<step>.png

    so a view's directory holds that view alone, one image per step. The .vtp of
    the surface and a .html page sit at the top of NAME/ instead: there is one
    of each per step, and the views are views of them.
    (Step numbers are not zero-padded, so the names sort lexicographically --
    ffmpeg over a glob needs -pattern_type glob and numeric sorting, or rename.)
    A .html carries the whole surface inside it, so it is far bigger than the
    PNG of the same thing -- and the .vtp is smaller still, for ParaView.{Colors.RESET}"""

_COMMON_MISC = f"""\
{Colors.BOLD}MISC:{Colors.RESET}
    {Colors.YELLOW}--zone NAME{Colors.RESET}            Zone to render (default: first volume zone)
    {Colors.YELLOW}--body ZONE{Colors.RESET}            Draw a surface zone alongside for context -- the
                           body the wake comes off, e.g. {Colors.YELLOW}--body cyl{Colors.RESET}. Re-read at
                           every timestep, so a deforming body follows the flow.
                           Colour and opacity via the {Colors.YELLOW}body:{Colors.RESET} block in a --config
                           In a slice, {Colors.YELLOW}body.trim: slice{Colors.RESET} there draws the body as
                           its filled cross-section at the cut (grooves
                           followed) instead of its surface
    {Colors.BOLD}streamlines:{Colors.RESET}            In a slice, a --config section drawing the in-plane
                           flow as lines: density, color, width, arrows,
                           relative_to_body (less the body's own velocity)
    {Colors.BOLD}surface.fade_weak:{Colors.RESET}      [low, high]: a slice is see-through where the
                           colour variable is weak, solid where it is strong
    {Colors.BOLD}surface.wall_gap:{Colors.RESET}       A distance: an isosurface is hidden nearer than
                           this to body.zone
    {Colors.BOLD}surface.color:{Colors.RESET}          One plain colour for the surface, with no legend
    {Colors.YELLOW}--nen N{Colors.RESET}                Force nodes-per-element when converting (e.g. 8 for bricks)
    {Colors.YELLOW}--camera FILE{Colors.RESET}          Render from a saved view: {Colors.BOLD}one{Colors.RESET} image per step, the
                           camera pinned across every one of them. Takes a .yml
                           written by --pick-camera, or a ParaView .pvsm/.py state
    {Colors.YELLOW}--pick-camera FILE{Colors.RESET}     Open a window, orbit to the view you want, close it,
                           and that view is saved to FILE. Needs a display
    {Colors.YELLOW}--config FILE{Colors.RESET}          YAML config for full control: background, resolution,
                           domain crop (the camera frames the box where its ends are set,
                           so a sweep keeps one frame), threshold, camera views, saved-camera reuse,
                           banded colours, and dimension lines ({Colors.YELLOW}annotations.rulers{Colors.RESET}:
                           a labelled line between two points, for quoting a
                           distance off the picture; {Colors.YELLOW}axes.bounds_grid{Colors.RESET} puts a
                           labelled box round the data to read those points off)
                           A key it does not read is refused by name, as is
                           contour: in a slice and slice: or streamlines: in
                           an iso
    {Colors.YELLOW}--write-template PATH{Colors.RESET}  Write this mode's YAML config template and exit
    {Colors.YELLOW}--json{Colors.RESET}                 One JSON document on stdout, messages on stderr:
                           per case the mode, colour range and elapsed time,
                           per step the timestep and the files written
    {Colors.YELLOW}--verbose, -v{Colors.RESET}          Verbose output
    {Colors.YELLOW}--help, -h{Colors.RESET}             Show this help message"""


def print_render_help():
    print(f"""
{Colors.BOLD}{Colors.CYAN}FlexFlow Field Render Command{Colors.RESET}

Make pictures from PLT field data using {Colors.BOLD}pyvista{Colors.RESET} (no Tecplot, no ParaView).
Given a case, the PLT is auto-converted to a cached .vtu first.

{Colors.BOLD}USAGE:{Colors.RESET}
    field render <mode> [<case>] [options]

{Colors.BOLD}MODES:{Colors.RESET}
    {Colors.YELLOW}iso{Colors.RESET}       An isosurface of a scalar -- Q-criterion for vortex tubes,
                coloured by another variable
    {Colors.YELLOW}slice{Colors.RESET}     A cut plane through the volume, or a series of them
                evenly spaced along a normal
    {Colors.YELLOW}layers{Colors.RESET}    Several slices and isosurfaces in one picture, from the
                layers: list of a --config
    {Colors.YELLOW}colorbar{Colors.RESET}  A standalone legend for one of the above, as vector PDF/SVG --
                for a figure whose baked-in scalar bar was turned off
                ({Colors.YELLOW}color.show_scalar_bar: false{Colors.RESET}) and needs one placed separately
                in a report

    {Colors.DIM}iso and slice share the input, colouring, camera and output options; they
    differ only in the surface they cut out of the volume. colorbar takes no
    case or .vtu at all -- it draws only the color: block. Run a mode with -h
    for its own help.{Colors.RESET}

{Colors.BOLD}EXAMPLES:{Colors.RESET}
    field render iso myCase --timestep 100 --values 1 --color W
    field render slice myCase --normal z --color Pressure
    field render iso myCase --t1 100 --t2 500 --color-range -1 1
    field render slice myCase --t1 100 --t2 5000 -j 8 --camera cam.yml
    field render slice myCase --normal x --output cut.vtp
    field render colorbar --color Pressure --color-range -1 1 --output legend.pdf

{Colors.BOLD}OUTPUT:{Colors.RESET}
    {Colors.DIM}Always a directory under the case -- <case>/render_<mode>/ by default, or
    <case>/NAME/ with --output NAME, holding one subdirectory per camera view.
    A --t1/--t2 range writes one image per step into each of them.{Colors.RESET}

{Colors.BOLD}NOTES:{Colors.RESET}
    {Colors.DIM}- A flag belonging to the other mode is an error, not a no-op: --values
      only works on iso, --normal only on slice.
    - Give the case before a list-valued flag: `--values 1 myCase` reads
      myCase as another isosurface value.
    - A range without --color-range scales every frame to its own data, so the
      frames are not comparable. It is warned about.{Colors.RESET}
""")


def print_iso_help():
    print(f"""
{Colors.BOLD}{Colors.CYAN}FlexFlow Field Render Iso{Colors.RESET}

Render isosurface PNGs from PLT field data (Q-criterion or any scalar), coloured
by another variable.

{Colors.BOLD}USAGE:{Colors.RESET}
    field render iso [<case>] [options]

{_COMMON_INPUT}

{Colors.BOLD}THE SURFACE:{Colors.RESET}
    {Colors.YELLOW}--contour NAME{Colors.RESET}         Scalar to contour            (default: QCriterion)
                           {Colors.DIM}Also accepts a variable the solver did not write:
                           {Colors.YELLOW}lambda2{Colors.RESET}{Colors.DIM} is computed from U,V,W and cached into the
                           .vtu. It is NEGATIVE in a vortex core, so contour it
                           below zero -- how far below depends on the flow, so
                           read the range the renderer prints and take a few
                           percent of its minimum.
                           `field list --variables` lists what can be computed.{Colors.RESET}
    {Colors.YELLOW}--values V [V ...]{Colors.RESET}     Isosurface value(s)
                           {Colors.DIM}Default: taken from the data -- the 99% percentile of the
                           contour variable, or the 1% for one that is negative
                           in a core (lambda2). It is reported when used; treat
                           it as a starting point and pick your own by eye. No
                           constant would do: the criterion is quadratic in the
                           velocity gradient, so its scale follows the flow's.{Colors.RESET}
{_COMMON_COLOR}

{_COMMON_OUTPUT}

{_COMMON_MISC}

{Colors.BOLD}EXAMPLES:{Colors.RESET}

  {Colors.BOLD}Render a case timestep:{Colors.RESET}
    field render iso myCase --timestep 100 --values 1 --color W

  {Colors.BOLD}An existing .vtu with several iso values:{Colors.RESET}
    field render iso --vtu field.vtu --contour QCriterion --values 0.5 5 --output wake

  {Colors.BOLD}A page to orbit, instead of pictures from fixed views:{Colors.RESET}
    field render iso myCase --timestep 100 --values 1 --output wake.html
    {Colors.DIM}(myCase/wake/wake_100.html -- open it in a browser and turn it by hand){Colors.RESET}

  {Colors.BOLD}A whole range on one fixed scale, so the frames can be compared:{Colors.RESET}
    field render iso myCase --t1 100 --t2 500 --color W --color-range -0.5 0.5
    {Colors.DIM}(one figure per step in 100..500, all on the same scale, in myCase/render_iso/){Colors.RESET}

  {Colors.BOLD}Write then use a config template:{Colors.RESET}
    field render iso --write-template iso.yml
    field render iso myCase --config iso.yml

{Colors.BOLD}CAMERA REUSE:{Colors.RESET}  ({Colors.DIM}what a Tecplot .sty is for, without Tecplot{Colors.RESET})

    Set the view once by eye, then pin it for every timestep:

        field render iso myCase --timestep 100 --pick-camera cam.yml
        field render iso myCase --t1 100 --t2 500 --camera cam.yml \\
                --color-range -1 1

    {Colors.DIM}--pick-camera needs a screen; --camera does not. So pick it on your own
    machine or over `ssh -X`, copy the .yml to the cluster, and render there.
    A view's `camera_file:` in a --config file takes the same .yml, and also a
    ParaView "Save State" .pvsm or .py -- so a view set up in ParaView works too.{Colors.RESET}

{Colors.BOLD}NOTES:{Colors.RESET}
    {Colors.DIM}- QCriterion is unnormalised; pick --values a couple orders below its max
      for clean vortex tubes (a value near 0 yields a dense, domain-filling sheet).
    - QCriterion, xVor, yVor and zVor are the true values: QCriterion is computed
      from U,V,W, and the PLT's vorticity sums are divided out.
    - Flow in z -> colour by W; flow in x -> colour by U.
    - --values takes a list, so put the case before it: `--values 1 myCase`
      reads myCase as another value and fails.{Colors.RESET}
""")


def print_slice_help():
    print(f"""
{Colors.BOLD}{Colors.CYAN}FlexFlow Field Render Slice{Colors.RESET}

Cut a plane through the volume and colour it -- the other picture you routinely
want out of a run. Or cut a series of planes along one normal.

{Colors.BOLD}USAGE:{Colors.RESET}
    field render slice [<case>] [options]

{_COMMON_INPUT}

{Colors.BOLD}THE PLANE:{Colors.RESET}
    {Colors.YELLOW}--normal AXIS{Colors.RESET}          Plane normal: {Colors.YELLOW}x{Colors.RESET} / {Colors.YELLOW}y{Colors.RESET} / {Colors.YELLOW}z{Colors.RESET} / {Colors.YELLOW}-x{Colors.RESET} / {Colors.YELLOW}-y{Colors.RESET} / {Colors.YELLOW}-z{Colors.RESET},
                           or a vector {Colors.YELLOW}NX,NY,NZ{Colors.RESET}      (default: z)
    {Colors.YELLOW}--origin X,Y,Z{Colors.RESET}         A point the plane passes through (default: mesh centre)
    {Colors.YELLOW}--slices N{Colors.RESET}             Cut N planes evenly spaced along the normal
                           instead of one, spanning the mesh
{_COMMON_COLOR}

{_COMMON_OUTPUT}

{_COMMON_MISC}

{Colors.BOLD}EXAMPLES:{Colors.RESET}

  {Colors.BOLD}A plane through the middle of the case:{Colors.RESET}
    field render slice myCase --timestep 100 --normal z --color Pressure

  {Colors.BOLD}At a chosen height:{Colors.RESET}
    field render slice myCase --normal z --origin 0,0,3

  {Colors.BOLD}Ten stations down the riser, all on one scale:{Colors.RESET}
    field render slice myCase --normal z --slices 10 --color-range -1 1 --output stations

  {Colors.BOLD}The cut itself, for ParaView or pandas:{Colors.RESET}
    field render slice myCase --normal x --output cut.vtp
    field render slice myCase --normal x --output cut.csv

{Colors.BOLD}CAMERA:{Colors.RESET}
    {Colors.DIM}A plane is invisible edge-on, so the default is a single view looking
    straight down the normal, in parallel projection -- not the four views iso
    uses. Set a `views:` block in a --config file to override, and it wins over
    whatever --normal would have chosen.

    To set the view by eye and pin it across a sweep (what a Tecplot .sty does):
        field render slice myCase --timestep 100 --pick-camera cam.yml
        field render slice myCase --t1 100 --t2 500 --camera cam.yml
    --pick-camera needs a screen; --camera does not.{Colors.RESET}

{Colors.BOLD}NOTES:{Colors.RESET}
    {Colors.DIM}- --slices puts the planes strictly inside the mesh: one sitting exactly on
      a bounding face would cut nothing. They land in a single output, not one
      file per plane.
    - An oblique --normal (a vector rather than an axis) works, but keeps the
      configured camera: there is no named direction to aim at.{Colors.RESET}
""")


def print_layers_help():
    """Help for `field render layers`."""
    print(f"""
{Colors.BOLD}{Colors.CYAN}field render layers{Colors.RESET} - several surfaces in one picture

{Colors.BOLD}Usage:{Colors.RESET}
    field render layers --case CASE --config FILE [--timestep N | --t1 A --t2 B]
    field render layers --write-template layers.yml

{Colors.BOLD}The config:{Colors.RESET}
    A layers: list, each entry type: slice or type: iso with its own slice: or
    contour:, color:, domain:, threshold:, surface: and (slice) streamlines:.
    What a layer leaves out comes from the same block at the top level.
    image:, body:, views:, lights:, axes:, annotations: and the top-level
    domain: (which frames the camera) belong to the picture.
    surface.fade_weak (slice), surface.wall_gap (iso) and surface.color make
    a composed picture readable.

    All layers are in one 3D scene. Slices in one plane draw in list order, the
    later on top. surface.opacity makes a layer see-through.

{Colors.BOLD}Flags:{Colors.RESET}
    {Colors.YELLOW}--config FILE{Colors.RESET}          The layers (required)
    {Colors.YELLOW}--timestep N, --t1, --t2, --freq, -j N{Colors.RESET}   As for iso and slice; each
                           layer's automatic colour scale is held over a sweep
    {Colors.YELLOW}--body ZONE, --zone, --no-vtp, --output NAME{Colors.RESET}
    {Colors.YELLOW}--camera FILE, --pick-camera FILE{Colors.RESET}
    {Colors.YELLOW}--write-template PATH{Colors.RESET}  Write a starting config and exit

    --color, --color-range, --contour, --values, --normal, --origin and
    --slices are not taken: set them in the layer.
""")


def print_colorbar_help():
    print(f"""
{Colors.BOLD}{Colors.CYAN}FlexFlow Field Render Colorbar{Colors.RESET}

Save a standalone legend, matching a slice/iso figure whose own scalar bar was
turned off ({Colors.YELLOW}color.show_scalar_bar: false{Colors.RESET} there). Vector PDF or SVG, so it
drops into a LaTeX {Colors.YELLOW}\\includegraphics{Colors.RESET} at any size, in place of screenshotting
a bar and rebuilding the figure in Inkscape.

Reads only the {Colors.YELLOW}color:{Colors.RESET} block -- no case, .vtu or camera. Unlike iso/slice,
{Colors.YELLOW}color.range{Colors.RESET} is {Colors.BOLD}not{Colors.RESET} taken from the data: there is no surface here to take it
from, so it must be given.

{Colors.BOLD}USAGE:{Colors.RESET}
    field render colorbar --config FILE --output NAME.pdf

{Colors.BOLD}OPTIONS:{Colors.RESET}
    {Colors.YELLOW}--config FILE{Colors.RESET}          YAML config -- the color: block (preset, range, levels,
                           log_scale, title, orientation, text_color) and,
                           optionally, image: (transparent, background)
    {Colors.YELLOW}--color NAME{Colors.RESET}           Overrides color.variable -- used as the label when
                           color.title is null
    {Colors.YELLOW}--color-range MIN MAX{Colors.RESET}  Overrides color.range (required one way or the other)
    {Colors.YELLOW}--output NAME.pdf{Colors.RESET}      Where to save it. {Colors.YELLOW}.svg{Colors.RESET} also works; nothing else does --
                           a legend is one file, not a NAME/ of camera views
    {Colors.YELLOW}--write-template PATH{Colors.RESET}  Write this mode's YAML config template and exit
    {Colors.YELLOW}--verbose, -v{Colors.RESET}          Verbose output
    {Colors.YELLOW}--help, -h{Colors.RESET}             Show this help message

{Colors.BOLD}EXAMPLES:{Colors.RESET}

  {Colors.BOLD}Write a template, fill in the scale that matches a figure, render it:{Colors.RESET}
    field render colorbar --write-template bar.yml
    field render colorbar --config bar.yml --output legend.pdf

  {Colors.BOLD}Straight from the CLI, no config file:{Colors.RESET}
    field render colorbar --color Pressure --color-range -200 200 \\
            --output legend.pdf

{Colors.BOLD}MATCHING A FIGURE:{Colors.RESET}
    {Colors.DIM}The colorbar and the figure it belongs to are two separate renders, so
    nothing keeps them in sync automatically -- give them the same preset,
    range and levels by hand (or share one --config's color: block between a
    slice/iso run and a colorbar run, overriding only what differs).{Colors.RESET}

{Colors.BOLD}NOTES:{Colors.RESET}
    {Colors.DIM}- Needs matplotlib only, not pyvista -- it renders even on a box with no
      OSMesa/OpenGL, or where pyvista is not installed at all.
    - image.transparent defaults to true here (unlike iso/slice): a legend
      sitting in a report page rarely wants a white box drawn around it.{Colors.RESET}
""")
