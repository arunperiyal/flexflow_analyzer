"""
convert.py  --  PLT -> VTU conversion and a size / element-type audit.

No Tecplot dependency; uses fxplt (numpy) to read and meshio to write.
"""
import os
import shutil

import numpy as np

from .fxplt import PltFile, NPE, STORED_Q

# Written into a converted file's field data: 1 when its vorticity is the true
# one, 0 when the PLT's nodal sums could not be corrected. A file without it was
# converted before they were, and is converted again.
MARK = "flexflow_true_vorticity"

VTK_CELL_BY_NPE = {2: "line", 3: "triangle", 8: "hexahedron"}
_BOX_AXES = (("xmin", 0, "ge"), ("xmax", 0, "le"), ("ymin", 1, "ge"),
             ("ymax", 1, "le"), ("zmin", 2, "ge"), ("zmax", 2, "le"))


def has_domain(domain):
    return bool(domain) and any(domain.get(k) is not None for k, _, _ in _BOX_AXES)


def node_in_box(pts, domain):
    """Boolean mask of nodes inside the (partial) axis-aligned box; None bounds open."""
    m = np.ones(len(pts), dtype=bool)
    for key, axis, op in _BOX_AXES:
        v = domain.get(key)
        if v is None:
            continue
        m &= (pts[:, axis] >= v) if op == "ge" else (pts[:, axis] <= v)
    return m


def crop_mesh(pts, conn, pdata, domain):
    """Keep cells whose nodes are all inside the box; remap to a compact mesh."""
    inside = node_in_box(pts, domain)
    conn = conn[inside[conn].all(axis=1)]
    used = np.unique(conn)
    remap = np.full(len(pts), -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    return pts[used], remap[conn], {k: v[used] for k, v in pdata.items()}


def write_point_cloud(path, points, point_data):
    """Write a point cloud: .vtu/.vtk via meshio (vertex cells), .vtp via pyvista."""
    ext = os.path.splitext(str(path))[1].lower()
    if ext == ".vtp":
        try:
            import pyvista as pv
        except ImportError:
            raise ValueError(".vtp output needs pyvista; use .vtu or .vtk instead")
        cloud = pv.PolyData(np.asarray(points, dtype=float))
        for k, v in point_data.items():
            cloud.point_data[k] = v
        cloud.save(str(path))
    else:
        import meshio
        cells = [("vertex", np.arange(len(points), dtype=np.int64).reshape(-1, 1))]
        meshio.Mesh(points=points, cells=cells, point_data=point_data).write(str(path))


def cell_name(npe, ztype):
    """VTK cell name from nodes-per-element, disambiguating npe == 4."""
    if npe == 4:
        return "quad" if ztype == 3 else "tetra"
    return VTK_CELL_BY_NPE.get(npe, "?")


def audit(p, zi, nen=None):
    """Byte-accounting + element type for one zone (no data load).

    `p` is a PltFile. Returns a dict; `truncated` True means the file is shorter
    than the zone requires for `npe` nodes/element (often a wrong nen, not a
    real truncation).
    """
    fsize = os.path.getsize(p.path)
    z = p.zones[zi]
    npts, nelem, ztype = z["npts"], z["nelem"], z["ztype"]
    declared = NPE.get(ztype, 8)
    npe = nen if nen is not None else declared
    nvar = len(p.vars)
    var_bytes = nvar * npts * 4
    conn_bytes = nelem * npe * 4
    need = var_bytes + conn_bytes
    return dict(file=p.path, file_size=fsize, nvar=nvar, npts=npts, nelem=nelem,
                ztype=ztype, npe=npe, declared_npe=declared, nen_override=nen,
                cell=cell_name(npe, ztype), var_bytes=var_bytes,
                conn_bytes=conn_bytes, zone_need=need,
                short_by=max(0, need - fsize), truncated=fsize < need,
                zone=zi, zone_name=z["name"])


def q_from_velocity(plt, zi, nen, pts, conn, pdata, info):
    """QCriterion at the nodes of a zone loaded from `plt`, or None.

    A gradient needs volume cells, so a surface zone takes the values at its
    nodes from the volume zone it shares its variables with.
    """
    from . import derive
    import pyvista as pv

    nodes = None
    if info.get("shared_from"):
        nodes = info.get("parent_nodes")
        pts, conn, pdata, info = plt.load_zone(info["shared_from"][0])
    kind = {"hexahedron": 12, "tetra": 10}.get(cell_name(info["npe"], info["ztype"]))
    if conn is None or kind is None or not all(n in pdata for n in "UVW"):
        return None
    grid = pv.UnstructuredGrid({kind: conn}, np.asarray(pts, dtype=float))
    for n in "UVW":
        grid.point_data[n] = pdata[n]
    q = derive.q_criterion(grid, log=lambda *_: None)
    return q if nodes is None else q[nodes]


def load_zone(plt, zi, nen=None, wanted=()):
    """plt.load_zone, with QCriterion computed when `wanted` names it."""
    pts, conn, pdata, info = plt.load_zone(zi, nen=nen)
    if info.get("q_dropped") and STORED_Q.lower() in {w.lower() for w in wanted}:
        q = q_from_velocity(plt, zi, nen, pts, conn, pdata, info)
        if q is not None:
            pdata[STORED_Q] = q
    return pts, conn, pdata, info


def _mark(path, true):
    """Add the MARK field to a .vtu meshio has just written."""
    field = ('<UnstructuredGrid>\n<FieldData><DataArray type="Int32" Name="%s" '
             'NumberOfTuples="1" format="ascii">%d</DataArray></FieldData>'
             % (MARK, 1 if true else 0)).encode()
    marked = str(path) + ".mark"
    try:
        with open(path, "rb") as src, open(marked, "wb") as dst:
            dst.write(src.read(1 << 16).replace(b"<UnstructuredGrid>", field, 1))
            shutil.copyfileobj(src, dst, 1 << 22)
        os.replace(marked, path)
    finally:
        if os.path.exists(marked):
            os.remove(marked)


def vorticity_mark(path):
    """What a .vtu's header says of its vorticity: None for no mark, 0 for the
    PLT's sums left as they were, 1 otherwise."""
    try:
        with open(path, "rb") as f:
            head = f.read(1 << 16)
    except OSError:
        return None
    at = head.find(MARK.encode())
    if at < 0:
        return None
    tag_end = head.find(b">", at)
    ascii_zero = b'format="ascii"' in head[at:tag_end] \
        and head[tag_end + 1:head.find(b"<", tag_end + 1)].strip() == b"0"
    return 0 if ascii_zero else 1


def to_vtu(plt_path, out_path=None, zone=None, nen=None, domain=None, q=False):
    """Convert one volume zone of a .plt to a binary .vtu, optionally cropped to a box.

    Returns (out_path, info) where info is the dict from PltFile.load_zone plus
    'cell', 'out', 'cells_out' and (if cropped) 'cropped'.
    """
    import meshio

    p = PltFile(plt_path)
    zi = zone if zone is not None else p.first_volume_zone()
    pts, conn, pdata, info = load_zone(p, zi, nen=nen,
                                       wanted=(STORED_Q,) if q else ())
    if conn is None:
        raise ValueError("zone %d shares connectivity from another zone; cannot export" % zi)
    if has_domain(domain):
        pts, conn, pdata = crop_mesh(pts, conn, pdata, domain)
        info["cropped"] = True
    info["cells_out"] = len(conn)
    cname = cell_name(info["npe"], info["ztype"])
    out = out_path or (os.path.splitext(plt_path)[0] + ".vtu")
    meshio.Mesh(points=pts, cells=[(cname, conn)], point_data=pdata).write(out, binary=True)
    if str(out).lower().endswith(".vtu"):
        _mark(out, info.get("vorticity") != "stored")
    info["cell"] = cname
    info["out"] = out
    return out, info
