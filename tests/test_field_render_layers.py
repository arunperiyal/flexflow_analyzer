"""`field render layers`: several surfaces in one picture."""

import numpy as np
import pytest
import yaml

from src.plt import layers, render, render_config

TWO = """
color: {variable: U, range: [0, 6]}
domain: {zmin: -0.5, zmax: 0.5}
streamlines: {density: 1}
layers:
  - type: slice
    slice: {normal: x, origin: [0, 0, 0]}
  - name: shell
    type: iso
    contour: {variable: R, isosurfaces: [0.5]}
    color: {variable: V}
    domain: {zmin: 0}
"""


def said(cfg, mode="layers"):
    return render_config.problems(cfg, mode)


def test_a_layer_takes_what_it_leaves_out_from_the_top():
    cfg = layers.read(yaml.safe_load(TWO))
    assert said(yaml.safe_load(TWO)) == []
    plane, shell = cfg["_layers"]
    assert (plane["name"], shell["name"]) == ("slice1", "shell")
    assert plane["cfg"]["color"]["variable"] == "U"
    assert shell["cfg"]["color"] == {**plane["cfg"]["color"], "variable": "V"}
    assert (shell["cfg"]["domain"]["zmin"], shell["cfg"]["domain"]["zmax"]) == (0, 0.5)
    assert cfg["domain"]["zmin"] == -0.5                    # the picture's is untouched
    assert plane["cfg"]["surface"]["lighting"] is False
    assert shell["cfg"]["surface"]["lighting"] is None
    assert plane["cfg"]["streamlines"] and shell["cfg"]["streamlines"] is None
    assert cfg["output"]["prefix"] == "layers"


def test_default_names_skip_the_ones_taken():
    entries = [{"type": "iso"}, {"type": "iso", "name": "iso1"}, {"type": "slice"}]
    assert layers._names(entries) == ["iso2", "iso1", "slice1"]


@pytest.mark.parametrize("text, line", [
    ("color: {}", "there is no layers: list"),
    ("layers: []", "at least one entry"),
    ("layers: [{type: plane}]", "layers[1].type is slice or iso"),
    ("layers: [{type: slice, views: []}]", "layers[1].views belongs to the picture"),
    ("layers: [{type: slice, colour: {}}]", "layers[1].colour is not read; did you mean color?"),
    ("layers: [{type: slice, color: {rnage: [0, 1]}}]", "layers[1].color.rnage"),
    ("layers: [{type: iso, slice: {normal: x}}]", "layers[1].slice: is for a slice layer"),
    ("layers: [{type: slice, contour: {variable: U}}]", "is for an iso layer"),
    ("layers: [{type: iso, name: a}, {type: iso, name: a}]", "already used"),
    ("layers: [{type: iso, name: a/b}]", "it names files"),
])
def test_what_is_wrong_names_the_layer_and_key(text, line):
    (got,) = said(yaml.safe_load(text))
    assert line in got


def test_layers_belong_to_layers_and_colorbar_takes_them():
    cfg = yaml.safe_load(TWO)
    assert any("is for `field render layers`" in p for p in said(cfg, "slice"))
    assert said(cfg, None) == []


def flow(tmp_path):
    """A box with a vortex about x and a radius field to contour."""
    pv = pytest.importorskip("pyvista")
    mesh = pv.ImageData(dimensions=(21, 21, 21), spacing=(0.1, 0.1, 0.1),
                        origin=(-1, -1, -1)).cast_to_unstructured_grid()
    p = mesh.points
    mesh.point_data["U"] = p[:, 1] + 3.0
    mesh.point_data["V"] = -p[:, 2]
    mesh.point_data["W"] = p[:, 1]
    mesh.point_data["R"] = np.linalg.norm(p, axis=1)
    mesh.save(tmp_path / "flow.vtu")
    return str(tmp_path / "flow.vtu")


def picture(tmp_path, text, **extra):
    cfg = yaml.safe_load(text)
    cfg.update(extra)
    assert said(cfg) == []
    cfg = layers.read(cfg)
    cfg["input"]["vtu"] = flow(tmp_path)
    return cfg


def test_each_layer_has_its_own_crop_from_one_read(tmp_path, monkeypatch):
    cfg = picture(tmp_path, TWO)
    reads = []
    real = render.read_mesh
    monkeypatch.setattr(render, "read_mesh",
                        lambda *a, **k: reads.append(1) or real(*a, **k))
    plane, shell = layers.build(cfg, log=lambda m: None)
    assert len(reads) == 1
    assert (plane.name, shell.name) == ("slice1", "shell")
    assert plane.surf.bounds[4] == pytest.approx(-0.5)
    assert shell.surf.bounds[4] == pytest.approx(0.0)
    assert plane.cfg["_streamlines"] and not shell.cfg.get("_streamlines")
    assert "_streamlines" not in cfg["_layers"][0]["cfg"]       # the given one is kept


def test_an_empty_layer_is_said_and_kept(tmp_path):
    cfg = picture(tmp_path, TWO)
    cfg["_layers"][1]["cfg"]["contour"]["isosurfaces"] = [99]
    heard = []
    plane, shell = layers.build(cfg, log=lambda m: None, warn=heard.append)
    assert shell.empty and not plane.empty
    assert any(h.startswith("layer shell: empty") for h in heard)


PLANES = """
color: {variable: U, range: [0, 6]}
body: {zone: cyl, trim: slice}
layers:
  - {type: slice, slice: {normal: x, origin: [0, 0, 0]}}
  - {type: slice, slice: {normal: -x, origin: [0, 0.3, 0]}}
"""


def test_body_trim_needs_slices_in_one_plane(tmp_path):
    cfg = picture(tmp_path, PLANES)
    layers.check(cfg)
    layers.build(cfg, log=lambda m: None)
    assert cfg["_planes"][0][0] == [1.0, 0.0, 0.0]
    cfg["_layers"][1]["cfg"]["slice"]["origin"] = [0.2, 0, 0]
    with pytest.raises(ValueError, match="one plane"):
        layers.build(cfg, log=lambda m: None)
    with pytest.raises(ValueError, match="shell is not one"):
        mixed = picture(tmp_path, TWO)
        mixed["body"]["trim"] = "slice"
        layers.check(mixed)


RED = "{variable: A, preset: autumn, range: [1, 2], show_scalar_bar: false}"
BLUE = "{variable: A, preset: winter, range: [1, 2], show_scalar_bar: false}"


def shot(tmp_path, text):
    """Render a layers config looking along x; the picture's pixels."""
    Image = pytest.importorskip("PIL.Image")
    cfg = yaml.safe_load(text)
    cfg.update({"image": {"resolution": [200, 200]}, "axes": {"orientation_axes": False},
                "views": [{"name": "v", "direction": "+x", "up": [0, 1, 0],
                           "parallel": True}]})
    assert said(cfg) == []
    cfg = layers.read(cfg)
    pv = pytest.importorskip("pyvista")
    mesh = pv.read(flow(tmp_path))
    mesh.point_data["A"] = np.ones(mesh.n_points)
    mesh.save(tmp_path / "flow.vtu")
    cfg["input"]["vtu"] = str(tmp_path / "flow.vtu")
    cfg["output"].update({"prefix": str(tmp_path / "out" / "p"), "save_vtp": False})
    try:
        files = render.render_layers(cfg, log=lambda m: None)
    except RuntimeError as e:
        pytest.skip(f"no off-screen rendering here: {e}")
    return np.array(Image.open(files[0]).convert("RGB")).astype(int)


def red(px):
    return px[0] > 200 and px[2] < 60


def blue(px):
    return px[2] > 200 and px[0] < 60


@pytest.mark.parametrize("normal", ["x", "-x"])
def test_slice_on_slice_draws_the_later_on_top(tmp_path, normal):
    img = shot(tmp_path, f"""
layers:
  - {{type: slice, slice: {{normal: {normal}, origin: [0, 0, 0]}}, color: {RED}}}
  - {{type: slice, slice: {{normal: x, origin: [0, 0, 0]}}, color: {BLUE},
     domain: {{ymin: -0.3, ymax: 0.3, zmin: -0.3, zmax: 0.3}}}}
""")
    assert blue(img[100, 100]) and red(img[100, 55])


def test_slice_and_iso(tmp_path):
    img = shot(tmp_path, f"""
layers:
  - {{type: slice, slice: {{normal: x, origin: [0, 0, 0]}}, color: {RED}}}
  - {{type: iso, contour: {{variable: R, isosurfaces: [0.4]}}, color: {BLUE},
     surface: {{lighting: false}}}}
""")
    assert blue(img[100, 100]) and red(img[100, 55])


def test_iso_in_a_see_through_iso(tmp_path):
    img = shot(tmp_path, f"""
layers:
  - {{type: iso, contour: {{variable: R, isosurfaces: [0.3]}}, color: {RED},
     surface: {{lighting: false}}}}
  - {{type: iso, contour: {{variable: R, isosurfaces: [0.8]}}, color: {BLUE},
     surface: {{lighting: false, opacity: 0.4}}}}
""")
    centre = img[100, 100]
    assert centre[0] > 60 and centre[2] > 60            # red seen through blue


def test_default_views_look_down_slices_that_share_a_normal():
    slices = {"layers": [{"type": "slice", "slice": {"normal": "x"}},
                         {"type": "slice", "slice": {"normal": "-x"}}]}
    assert layers.read(slices)["views"] == [
        {"name": "plane", "direction": "+x", "parallel": True}]
    slices["layers"].append({"type": "iso"})
    assert layers.read(slices)["views"] == render.DEFAULTS["views"]
    slices = {"layers": [{"type": "slice"}, {"type": "slice", "slice": {"normal": "x"}}]}
    assert layers.read(slices)["views"] == render.DEFAULTS["views"]


def test_two_legends_of_one_variable_stay_apart():
    def layer(name, **color):
        cfg = render.deep_merge(render.DEFAULTS, {"color": color})
        return render.Layer(cfg, None, name)

    got = render.scalar_bars([layer("a", range=[0, 1]), layer("b", range=[0, 2]),
                              layer("c", range=[0, 1]),
                              layer("d", show_scalar_bar=False)])
    assert got == ["U", "U (b)", None, None]


def test_geometry_is_a_file_per_layer(tmp_path):
    cfg = picture(tmp_path, TWO)
    cfg["output"].update({"geometry": str(tmp_path / "g.vtp"), "images": False})
    files = render.render_layers(cfg, log=lambda m: None)
    assert sorted(f.split("/")[-1] for f in files) == ["g_shell.vtp", "g_slice1.vtp"]


def command_args(**over):
    from test_field_render import args
    return args(mode="layers", **over)


def run(**over):
    from src.commands.field.render_impl import command
    command.execute_render(command_args(**over))


@pytest.mark.parametrize("flag, value", [("color", "U"), ("color_range", [0, 1]),
                                         ("contour", "U"), ("values", [1]),
                                         ("normal", "x"), ("origin", "0,0,0"),
                                         ("slices", 2)])
def test_a_flag_that_sets_one_layer_is_refused(flag, value, capsys):
    with pytest.raises(SystemExit):
        run(**{flag: value})
    assert "put it in that layer" in capsys.readouterr().err


def test_layers_needs_a_config(capsys):
    with pytest.raises(SystemExit):
        run()
    assert "needs --config" in capsys.readouterr().err


def test_the_template_is_a_config_that_renders(tmp_path):
    out = tmp_path / "layers.yml"
    run(write_template=str(out))
    cfg = yaml.safe_load(out.read_text())
    assert said(cfg) == []
    assert [x["type"] for x in layers.read(cfg)["_layers"]] == ["slice", "iso"]


def test_one_step_from_a_vtu(tmp_path, capsys):
    pytest.importorskip("PIL.Image")
    (tmp_path / "c.yml").write_text(TWO)
    try:
        run(vtu=flow(tmp_path), config=str(tmp_path / "c.yml"),
            output=str(tmp_path / "both"))
    except SystemExit:
        err = capsys.readouterr()
        pytest.skip(f"no off-screen rendering here: {err.err}")
    said_ = capsys.readouterr().out
    assert "slice1" in said_ and "shell" in said_
    assert list((tmp_path / "both").rglob("*.png"))
    assert sorted(p.name for p in (tmp_path / "both").glob("*.vtp")) == [
        "both_shell.vtp", "both_slice1.vtp"]


@pytest.fixture
def rt(tmp_path, monkeypatch):
    import io

    from rich.console import Console
    from shellkit import Runtime

    from src.cli.app import create_app

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    return Runtime(create_app(), console=Console(file=io.StringIO(), width=200),
                   err_console=Console(file=io.StringIO(), width=200))


def test_tab_offers_the_mode_and_its_flags(rt):
    from shellkit.completion import complete

    assert "layers" in [c.text for c in complete(rt, "field render ")]
    assert "--config" in [c.text for c in complete(rt, "field render layers --")]


def test_a_sweep_holds_each_layers_scale(tmp_path, monkeypatch, capsys):
    """Step 2's flow is twice as strong: both layers keep step 1's scales."""
    pv = pytest.importorskip("pyvista")
    from src.commands.field.render_impl import command

    one = pv.read(flow(tmp_path))
    for name in ("U", "V"):
        one.point_data[name] = one.point_data[name] * 2
    one.save(tmp_path / "strong.vtu")
    (tmp_path / "c.yml").write_text(TWO.replace("range: [0, 6]", "range: null"))
    monkeypatch.setattr(command, "_resolve_steps",
                        lambda *a: ([1, 2], None, None))
    monkeypatch.setattr(command, "_vtu_for_step",
                        lambda args, cfg, step, *a: str(tmp_path / (
                            "flow.vtu" if step == 1 else "strong.vtu")))
    seen = []
    real = render.render_scene

    def spy(cfg, built, *a, **k):
        out = real(cfg, built, *a, **k)
        seen.append({la.name: la.cfg["color"]["range"] for la in built})
        return out

    monkeypatch.setattr(render, "render_scene", spy)
    try:
        run(vtu=str(tmp_path / "flow.vtu"), config=str(tmp_path / "c.yml"),
            output=str(tmp_path / "sweep"))
    except SystemExit:
        pytest.fail(capsys.readouterr().err)
    assert len(seen) == 2 and seen[0] == seen[1]
    assert seen[0]["slice1"] != seen[0]["shell"]


def test_scales_carry_from_one_case_to_the_next():
    from src.commands.field.render_impl import command

    shared = {}
    first = layers.read(yaml.safe_load(TWO.replace("range: [0, 6]", "range: null")))
    command._hold_colour_scale(first, {"color_ranges": {"slice1": [1, 2], "shell": [3, 4]}},
                               5, 1, shared, command._StepLog())
    second = layers.read(yaml.safe_load(TWO.replace("range: [0, 6]", "range: null")))
    command._take_shared_scales(second, shared)
    assert [la["cfg"]["color"]["range"] for la in second["_layers"]] == [[1, 2], [3, 4]]


def test_colorbar_writes_one_strip_per_layer(tmp_path, capsys):
    pytest.importorskip("matplotlib")
    (tmp_path / "c.yml").write_text(TWO)
    run_args = command_args(vtu=None, config=str(tmp_path / "c.yml"),
                            output=str(tmp_path / "bar.pdf"))
    run_args.mode = "colorbar"
    from src.commands.field.render_impl import command
    command.execute_render(run_args)
    assert sorted(p.name for p in tmp_path.glob("*.pdf")) == [
        "bar_shell.pdf", "bar_slice1.pdf"]


def test_colorbar_needs_every_range_before_writing(tmp_path, capsys):
    cfg = yaml.safe_load(TWO)
    del cfg["color"]["range"]
    (tmp_path / "c.yml").write_text(yaml.safe_dump(cfg))
    run_args = command_args(vtu=None, config=str(tmp_path / "c.yml"),
                            output=str(tmp_path / "bar.pdf"))
    run_args.mode = "colorbar"
    from src.commands.field.render_impl import command
    with pytest.raises(SystemExit):
        command.execute_render(run_args)
    assert "color.range is null" in capsys.readouterr().err
    assert not list(tmp_path.glob("*.pdf"))
