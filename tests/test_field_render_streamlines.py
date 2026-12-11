"""streamlines: on a slice -- in-plane lines of the velocity."""

import numpy as np
import pytest

pv = pytest.importorskip("pyvista")
pytest.importorskip("matplotlib")

from src.plt import render, streamlines


def swirl(hole=0.0):
    """Solid-body rotation about the x axis, through at U = 3, on a box."""
    mesh = pv.ImageData(dimensions=(3, 41, 41), spacing=(0.5, 0.05, 0.05),
                        origin=(-0.5, -1, -1)).cast_to_unstructured_grid()
    if hole:
        centres = mesh.cell_centers().points
        mesh = mesh.extract_cells(np.hypot(centres[:, 1], centres[:, 2]) > hole)
    p = mesh.points
    mesh.point_data["U"] = np.full(mesh.n_points, 3.0)
    mesh.point_data["V"] = -p[:, 2]
    mesh.point_data["W"] = p[:, 1]
    return mesh


def lines_of(mesh, normal=(1, 0, 0), subtract=(0, 0, 0)):
    return streamlines.plane_lines(mesh, normal, (0, 0, 0), mesh.bounds, 1.0, subtract)


def test_a_vortex_gives_circles_in_its_plane():
    chains = lines_of(swirl())
    assert len(chains) > 10
    for c in chains:
        assert np.allclose(c[:, 0], 0.0, atol=1e-9)         # in the plane, U ignored
        r = np.hypot(c[:, 1], c[:, 2])
        assert r.max() - r.min() < 0.06


def test_lines_stay_out_of_a_hole():
    r = np.concatenate([np.hypot(c[:, 1], c[:, 2]) for c in lines_of(swirl(hole=0.4))])
    assert r.min() > 0.3


def test_subtracting_a_velocity_moves_the_centre():
    chains = lines_of(swirl(), subtract=(0, 0, 0.5))        # W = y - 0.5: centre at y = 0.5
    closed = [c for c in chains if len(c) > 20 and np.linalg.norm(c[0] - c[-1]) < 0.1]
    spread = [np.hypot(c[:, 1] - 0.5, c[:, 2]) for c in closed]
    assert closed and all(r.max() - r.min() < 0.08 for r in spread)


def test_an_oblique_plane_keeps_the_lines_in_it():
    normal = np.array([1.0, 1.0, 0.0])
    for c in lines_of(swirl(), normal=normal):
        assert np.allclose(c @ normal, 0.0, atol=1e-9)


def test_lines_and_arrows_are_lifted_to_both_sides():
    lines, tips = streamlines.as_polydata(lines_of(swirl()), (1, 0, 0), 2.0, arrows=True)
    assert sorted(set(np.round(lines.points[:, 0], 6))) == [-0.002, 0.002]
    assert tips.n_cells > 0
    assert streamlines.as_polydata(lines_of(swirl()), (1, 0, 0), 2.0, arrows=False)[1] is None
