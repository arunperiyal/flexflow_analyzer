# What a render is framed on

`field render iso` and `field render slice` aim the camera at a centre and a
span (`render.py`, `render_surface` -> `_setup_camera`). Before Phase 54 both
came from the bounds of what was in the scene: the cut surface after the
`domain:` crop, and the body. A sweep therefore moved its frame with the
data. At step 250 the `lambda2` isosurface is a few tubes by the cylinder and
the camera is close; at step 4450 it fills the wake and the camera is far.
`domain:` cropped the mesh but never entered the frame.

## 1. The rule

The frame is the **domain box** wherever the box has a bound, and the **data**
only where it has none.

For each of x, y, z, the low end is `domain.<axis>min` if set, else the
data's minimum on that axis; the high end likewise. `center` is the middle of
that frame and `span` its longest side, as before. So:

- all six bounds set: the frame is the box, the same for every step;
- none set: the frame is the data, as it was;
- some set: those ends are fixed, the others follow the data. (A frame with
  `zmin: -2` alone still moves at the other five ends. Set every end you want
  held.)

## 2. With the other settings

- `domain.relative_to` / `follow`: the box has already been moved onto the
  body for the step when it reaches the frame, so the frame follows the body
  exactly as the crop does.
- `camera_file`, `--camera`: a saved camera is absolute and ignores the frame.
- `position` with `fit: false`: not fitted, so not framed.
- `zoom`: applied after the frame, as before.
- The body is not cropped by `domain:` and is still in the scene; it no longer
  widens a frame whose box is set.

## 3. What the run says

One line per run, not per step: `frame: x y z from the domain box` or
`frame: x from the domain box, y z from the data`.
