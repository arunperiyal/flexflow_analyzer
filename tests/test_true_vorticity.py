"""A FlexFlow PLT's xVor, yVor, zVor are sums over the elements at a node; the
reader turns them back into the vorticity."""

import numpy as np
import pytest

from src.plt.fxplt import PltFile, element_count
from plt_files import write_field_plt

OMEGA = np.array([0.5, -1.0, 2.0])          # solid-body rotation, curl = 2 omega
NAMES = ("xVor", "yVor", "zVor")


def bricks(side=4):
    g = np.linspace(0.0, 1.0, side)
    X, Y, Z = np.meshgrid(g, g, g, indexing="ij")
    pts = np.column_stack([X.ravel(), Y.ravel(), Z.ravel()])
    at = lambda i, j, k: (i * side + j) * side + k
    conn = np.array([[at(i, j, k), at(i + 1, j, k), at(i + 1, j + 1, k), at(i, j + 1, k),
                      at(i, j, k + 1), at(i + 1, j, k + 1), at(i + 1, j + 1, k + 1),
                      at(i, j + 1, k + 1)]
                     for i in range(side - 1) for j in range(side - 1)
                     for k in range(side - 1)])
    bottom = np.array([[at(i, j, 0), at(i + 1, j, 0), at(i + 1, j + 1, 0), at(i, j + 1, 0)]
                       for i in range(side - 1) for j in range(side - 1)])
    return pts, conn, bottom


def rotating(path, cells=None):
    """A PLT as the solver writes it: each stored value summed over the node's
    elements. `cells` writes only that many of them."""
    pts, conn, bottom = bricks()
    count = element_count(conn, len(pts))
    vel = np.cross(OMEGA, pts)
    fields = {"U": vel[:, 0], "V": vel[:, 1], "W": vel[:, 2], "eddy": np.full(len(pts), 3.0)}
    fields.update({n: 2 * OMEGA[i] * count for i, n in enumerate(NAMES)})
    return write_field_plt(path, pts, conn if cells is None else conn[:cells],
                           fields, surface=bottom), count


def test_the_sums_are_what_the_solver_writes():
    pts, conn, _ = bricks()
    assert sorted(set(element_count(conn, len(pts)))) == [1, 2, 4, 8]


def test_vorticity_is_the_curl_at_every_node(tmp_path):
    path, _ = rotating(tmp_path / "riser.10.plt")
    _, _, data, info = PltFile(path).load_zone(0)
    assert info["vorticity"] == "true"
    for i, name in enumerate(NAMES):
        np.testing.assert_allclose(data[name], 2 * OMEGA[i], rtol=1e-6)
    np.testing.assert_allclose(data["eddy"], 3.0)          # solved variables are left


def test_a_surface_zone_counts_the_volumes_elements(tmp_path):
    path, _ = rotating(tmp_path / "riser.10.plt")
    _, _, data, info = PltFile(path).load_zone(1)
    assert info["vorticity"] == "true" and len(data["zVor"]) == 16
    np.testing.assert_allclose(data["zVor"], 2 * OMEGA[2], rtol=1e-6)


def test_counts_that_cannot_be_trusted_leave_the_stored_values(tmp_path):
    path, count = rotating(tmp_path / "riser.10.plt", cells=9)
    _, _, data, info = PltFile(path).load_zone(0)
    assert info["vorticity"] == "stored" and info["unused_nodes"] > 0.1
    np.testing.assert_allclose(data["zVor"], 2 * OMEGA[2] * count, rtol=1e-6)


def test_a_zone_without_vorticity_says_nothing(tmp_path):
    pts, conn, _ = bricks()
    path = write_field_plt(tmp_path / "riser.10.plt", pts, conn, {"U": pts[:, 0]})
    assert "vorticity" not in PltFile(path).load_zone(0)[3]
