"""A FlexFlow PLT's xVor, yVor, zVor are sums over the elements at a node; the
reader turns them back into the vorticity."""

import argparse

import numpy as np
import pytest
import pyvista as pv

from src.commands.field.compute_impl import separation as sep
from src.plt import convert, render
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
    fields = {"U": vel[:, 0], "V": vel[:, 1], "W": vel[:, 2], "Pressure": pts[:, 0],
              "eddy": np.full(len(pts), 3.0)}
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


# -- the wall-shear tables ----------------------------------------------------

def compute(case, quantity, **kw):
    from src.commands.field.compute_impl.command import execute_compute

    args = dict(case=str(case), verbose=False, help=False, quantity=quantity,
                zone="cyl", body=None, timestep=10, t1=None, t2=None, freq=None,
                output_file=None, direction=None, flow=None, sectional=None,
                azimuthal=None, no_progress=True, nen=None)
    args.update(kw)
    execute_compute(argparse.Namespace(**args))


@pytest.fixture
def case(tmp_path):
    from src.commands.case.domain_impl.command import init_case
    from src.core.domain import DomainConfig
    from test_field_force_coeff import DEF_TEMPLATE

    (tmp_path / "riser.def").write_text(DEF_TEMPLATE)
    (tmp_path / "simflow.config").write_text('problem = "riser"\n')
    (tmp_path / "riser.cyl.srf").write_text("1 2 3 4\n")
    init_case(tmp_path)
    domain = DomainConfig.find(tmp_path)
    domain.set_body("cyl", "geometry.radius", 0.5)
    domain.set_body("cyl", "plttag", "cyl")
    domain.set_field("velocity", [0, 0, 2])
    domain.save()
    (tmp_path / "binary").mkdir()
    return tmp_path


def test_wall_shear_reads_the_true_vorticity(case):
    rotating(case / "binary" / "riser.10.plt")
    compute(case, "wall_shear")
    lines = (case / "cyl.wall_shear" / "elements_10.csv").read_text().splitlines()
    assert any(sep.TRUE_VORTICITY in ln for ln in lines if ln.startswith("#"))
    rows = [ln.split(",") for ln in lines if not ln.startswith("#")]
    for i, name in enumerate(NAMES):
        column = rows[0].index({"xVor": "wx", "yVor": "wy", "zVor": "wz"}[name])
        np.testing.assert_allclose([float(r[column]) for r in rows[1:]],
                                   2 * OMEGA[i], rtol=1e-5)


def test_wall_shear_refuses_what_it_cannot_correct(case, capsys):
    rotating(case / "binary" / "riser.10.plt", cells=9)
    with pytest.raises(SystemExit):
        compute(case, "wall_shear")
    assert "belong to no element" in capsys.readouterr().err


def test_separation_refuses_tables_from_before(case, capsys):
    rotating(case / "binary" / "riser.10.plt")
    compute(case, "wall_shear")
    table = case / "cyl.wall_shear" / "elements_10.csv"
    table.write_text("".join(ln for ln in table.read_text().splitlines(True)
                             if sep.TRUE_VORTICITY not in ln))
    capsys.readouterr()
    with pytest.raises(SystemExit):
        compute(case, "separation", zone=None, body="cyl", timestep=None)
    assert "wall_shear` again" in capsys.readouterr().err


# -- QCriterion, converted files and extract -----------------------------------

Q = float((OMEGA ** 2).sum())          # rigid rotation: |Omega|^2 = 2|w|^2, S = 0


def with_stored_q(path, cells=None):
    pts, conn, bottom = bricks()
    count = element_count(conn, len(pts))
    vel = np.cross(OMEGA, pts)
    fields = {"U": vel[:, 0], "V": vel[:, 1], "W": vel[:, 2]}
    fields.update({n: 2 * OMEGA[i] * count for i, n in enumerate(NAMES)})
    fields["QCriterion"] = 99.0 * count
    return write_field_plt(path, pts, conn if cells is None else conn[:cells],
                           fields, surface=bottom)


def test_the_stored_q_is_not_handed_on_and_is_computed_when_asked(tmp_path):
    plt = PltFile(with_stored_q(tmp_path / "riser.10.plt"))
    assert "QCriterion" not in plt.load_zone(0)[2]
    for zone, nodes in ((0, 64), (1, 16)):
        data = convert.load_zone(plt, zone, wanted=("qcriterion",))[2]
        assert len(data["QCriterion"]) == nodes
        np.testing.assert_allclose(data["QCriterion"], Q, rtol=1e-5)


def test_a_converted_file_is_marked_and_holds_the_true_values(tmp_path):
    path = with_stored_q(tmp_path / "riser.10.plt")
    out, _ = convert.to_vtu(str(path), str(tmp_path / "a.vtu"), q=True)
    mesh = pv.read(out)
    assert int(mesh.field_data[convert.MARK][0]) == 1
    assert convert.vorticity_mark(out) == 1
    np.testing.assert_allclose(mesh["QCriterion"], Q, rtol=1e-5)
    mesh.save(out)                                  # as a derived write-back does
    assert convert.vorticity_mark(out) == 1


def test_a_conversion_that_could_not_correct_says_so(tmp_path):
    path = with_stored_q(tmp_path / "riser.10.plt", cells=9)
    out, info = convert.to_vtu(str(path), str(tmp_path / "a.vtu"))
    assert info["vorticity"] == "stored" and convert.vorticity_mark(out) == 0
    assert "QCriterion" in pv.read(out).point_data


def old_conversion(tmp_path):
    out, _ = convert.to_vtu(str(with_stored_q(tmp_path / "riser.10.plt", cells=9)),
                            str(tmp_path / "old.vtu"))
    mesh = pv.read(out)
    del mesh.field_data[convert.MARK]
    mesh.save(out)
    return out


def test_an_old_conversion_is_refused_for_what_it_got_wrong(tmp_path):
    out = old_conversion(tmp_path)
    assert convert.vorticity_mark(out) is None
    with pytest.raises(ValueError, match="field convert"):
        render.read_mesh(out, ["xVor"], False, log=lambda *_: None)
    render.read_mesh(out, ["U"], False, log=lambda *_: None)      # velocity is fine
