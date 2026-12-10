"""body.trim: slice -- the body drawn as its filled cross-section at the cut."""

import numpy as np
import pytest

pv = pytest.importorskip("pyvista")

from src.plt import render

NT, NZ = 72, 9


def radius(theta):
    """A cylinder of radius 0.5 with six grooves 0.1 deep."""
    return 0.5 - 0.1 * np.maximum(0.0, np.cos(6 * theta)) ** 4


def tube(upto=2 * np.pi, centre=(0.0, 0.0)):
    """The wall of a grooved tube along z, from -1 to 1 (open ends)."""
    closed = upto >= 2 * np.pi
    theta = np.linspace(0, upto, NT, endpoint=not closed)
    z = np.linspace(-1, 1, NZ)
    pts = [(centre[0] + radius(t) * np.cos(t), centre[1] + radius(t) * np.sin(t), h)
           for h in z for t in theta]
    faces = []
    for k in range(NZ - 1):
        for i in range(NT if closed else NT - 1):
            j = (i + 1) % NT
            faces += [4, k * NT + i, k * NT + j, (k + 1) * NT + j, (k + 1) * NT + i]
    return pv.PolyData(np.array(pts), np.array(faces))


def outline_area():
    t = np.linspace(0, 2 * np.pi, NT, endpoint=False)
    x, y = radius(t) * np.cos(t), radius(t) * np.sin(t)
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


@pytest.mark.parametrize("z", [0.1, 0.0])          # between rings, and through one
def test_the_section_is_filled_and_follows_the_grooves(z):
    section, why = render.body_section(tube(), (0, 0, 1), (0, 0, z))
    assert why is None
    assert np.allclose(section.points[:, 2], z)
    assert section.area == pytest.approx(outline_area(), rel=1e-6)
    assert section.area < np.pi * 0.25 * 0.97          # the grooves are not bridged


def test_plane_that_misses_and_outline_that_does_not_close():
    assert render.body_section(tube(), (0, 0, 1), (0, 0, 5)) == (None, "the plane misses the body")
    section, why = render.body_section(tube(upto=np.pi), (0, 0, 1), (0, 0, 0.1))
    assert section is None and "does not close" in why
