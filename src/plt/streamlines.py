"""
Streamlines on a cut plane (`streamlines:` of `field render slice`).

The velocity is projected onto the plane, so the lines are those of the flow
seen in that plane, at that instant; the component through it is left out.
It is sampled from the volume on a regular grid of the plane, and matplotlib's
streamplot places the lines evenly over it. A point outside the mesh (the
body, a cropped region) has no velocity, so the lines stop there.
"""

import numpy as np

# Sample points along the longer side of the plane.
GRID = 400
VELOCITY = ("U", "V", "W")


def plane_basis(normal):
    """Two unit vectors spanning the plane of `normal`."""
    n = np.asarray(normal, dtype=float)
    n = n / np.linalg.norm(n)
    helper = np.array([0.0, 1.0, 0.0]) if abs(n[1]) < 0.9 else np.array([0.0, 0.0, 1.0])
    e1 = np.cross(helper, n)
    e1 /= np.linalg.norm(e1)
    return e1, np.cross(n, e1)


def _chains(pieces):
    """Consecutive pieces that share an end, joined into point runs (streamplot
    gives point pairs in some matplotlib versions, whole runs in others)."""
    chains = []
    for piece in pieces:
        if len(piece) < 2:
            continue
        if chains and np.allclose(chains[-1][-1], piece[0]):
            chains[-1].extend(piece[1:])
        else:
            chains.append(list(piece))
    return [np.asarray(c) for c in chains]


def trace(x, y, u, v, density):
    """Lines of the field (u, v), given on the regular grid x, y (masked or
    NaN where there is no flow), as a list of (N, 2) arrays."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    fig, ax = plt.subplots()
    try:
        found = ax.streamplot(x, y, np.ma.masked_invalid(u), np.ma.masked_invalid(v),
                              density=density)
        segments = found.lines.get_segments()
    finally:
        plt.close(fig)
    return _chains(segments)


def plane_lines(mesh, normal, origin, bounds, density, subtract=(0.0, 0.0, 0.0)):
    """The streamlines of `mesh`'s velocity in the plane through `origin`,
    over the box `bounds` (those of the cut surface), less the velocity
    `subtract`. Returns a list of (N, 3) arrays; empty when nothing flows
    there."""
    import pyvista as pv

    e1, e2 = plane_basis(normal)
    origin = np.asarray(origin, dtype=float)
    corners = np.array([[bounds[i], bounds[2 + j], bounds[4 + k]]
                        for i in (0, 1) for j in (0, 1) for k in (0, 1)])
    a, b = (corners - origin) @ e1, (corners - origin) @ e2
    wide, high = float(np.ptp(a)), float(np.ptp(b))
    if wide <= 0 or high <= 0:
        return []
    step = max(wide, high) / GRID
    x = np.linspace(a.min(), a.max(), max(int(round(wide / step)), 2))
    y = np.linspace(b.min(), b.max(), max(int(round(high / step)), 2))
    gx, gy = np.meshgrid(x, y)
    points = origin + gx.reshape(-1, 1) * e1 + gy.reshape(-1, 1) * e2
    probe = pv.PolyData(points).sample(mesh)
    there = probe.point_data["vtkValidPointMask"].astype(bool)
    if not there.any():
        return []
    velocity = np.column_stack([probe.point_data[name] for name in VELOCITY]).astype(float)
    velocity -= np.asarray(subtract, dtype=float)
    velocity[~there] = np.nan
    u = (velocity @ e1).reshape(gx.shape)
    v = (velocity @ e2).reshape(gx.shape)
    return [origin + c[:, :1] * e1 + c[:, 1:] * e2 for c in trace(x, y, u, v, density)]


def _arrow(chain, normal, size):
    """A flat triangle at the middle of a line, pointing along the flow; None
    for a line too short to carry one."""
    length = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(chain, axis=0), axis=1))])
    if length[-1] < 4 * size:
        return None
    i = min(int(np.searchsorted(length, length[-1] / 2)), len(chain) - 1)
    i = max(i, 1)
    along = chain[i] - chain[i - 1]
    along = along / (np.linalg.norm(along) or 1.0)
    across = np.cross(normal, along)
    tip = chain[i] + along * size / 2
    back = chain[i] - along * size / 2
    return np.array([tip, back + across * size / 2.5, back - across * size / 2.5])


def as_polydata(chains, normal, span, arrows):
    """(lines, arrow heads) as PolyData, twice over: lifted a little to each
    side of the plane, so they are on top of the surface from either side.
    `span` is the size of the picture."""
    import pyvista as pv

    n = np.asarray(normal, dtype=float)
    n = n / np.linalg.norm(n)
    lift, size = 1e-3 * span, 0.011 * span
    points, cells, heads, faces = [], [], [], []
    for side in (lift, -lift):
        for chain in chains:
            first = len(points)
            points.extend(chain + side * n)
            cells.extend([len(chain), *range(first, first + len(chain))])
            head = _arrow(chain, n, size) if arrows else None
            if head is not None:
                k = len(heads)
                heads.extend(head + side * n * 1.5)
                faces.extend([3, k, k + 1, k + 2])
    lines = pv.PolyData(np.asarray(points), lines=np.asarray(cells)) if points else None
    tips = pv.PolyData(np.asarray(heads), faces=np.asarray(faces)) if heads else None
    return lines, tips
