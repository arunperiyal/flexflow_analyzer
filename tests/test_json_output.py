"""`--json`: stdout holds one JSON document, messages go to stderr."""

import argparse
import json

import pytest

from src.commands.case.show_impl import command as case_show
from src.commands.data.show_impl import command as data_show
from src.commands.field.render_impl import command as render_cmd
from src.utils.json_out import reporting


def args(**over):
    base = dict(mode="slice", case=None, verbose=False, help=False, examples=False,
                vtu=None, config=None, write_template=None, timestep=None, zone=None,
                nen=None, color=None, output=None, contour=None, values=None, normal=None,
                origin=None, slices=None, color_range=None, t1=None, t2=None, freq=None,
                camera=None, pick_camera=None, no_vtp=True, body=None, jobs=None,
                othd=False, oisd=False, json=True)
    base.update(over)
    return argparse.Namespace(**base)


def document(capsys):
    return json.loads(capsys.readouterr().out)      # fails on anything beside it


@pytest.fixture
def case_dir(tmp_path):
    case = tmp_path / "BR1"
    (case / "binary").mkdir(parents=True)
    (case / "simflow.config").write_text("problem = riser\n")
    (case / "riser.def").write_text("")
    return case


def test_case_show(case_dir, capsys):
    case_show.execute_info(args(case=str(case_dir)))
    doc = document(capsys)
    assert doc["command"] == "case show" and doc["ok"]
    (entry,) = doc["cases"]
    assert entry["case"] == "BR1" and entry["problem"] == "riser"


def test_case_show_of_no_such_case_still_answers(tmp_path, capsys):
    with pytest.raises(SystemExit):
        case_show.execute_info(args(case=str(tmp_path / "nope")))
    doc = document(capsys)
    assert not doc["ok"] and not doc["cases"][0]["ok"]


def test_data_show_without_data_is_not_ok(case_dir, capsys):
    with pytest.raises(SystemExit):
        data_show.execute_preview(args(case=str(case_dir)))
    assert document(capsys)["ok"] is False


def fake_render(monkeypatch, steps, fail=()):
    monkeypatch.setattr(render_cmd, "_resolve_steps",
                        lambda a, cfg, mode, log: (steps, None, "riser"))

    def step(a, cfg, mode, s, *rest):
        print("noise from a renderer")
        if s in fail:
            raise SystemExit(1)
        rest[-2]["color_range"] = [-2.0, 2.0]
        return [f"{s}.png"]

    monkeypatch.setattr(render_cmd, "_render_step", step)


def test_render_says_steps_files_and_colour_range(monkeypatch, case_dir, capsys):
    fake_render(monkeypatch, [100, 200])
    render_cmd.execute_render(args(case=str(case_dir)))
    doc = document(capsys)
    (entry,) = doc["cases"]
    assert doc["ok"] and entry["mode"] == "slice" and entry["color_range"] == [-2.0, 2.0]
    assert [s["timestep"] for s in entry["steps"]] == [100, 200]
    assert entry["steps"][0]["files"][0].endswith("/100.png")
    assert entry["elapsed"] >= 0


def test_render_failed_step(monkeypatch, case_dir, capsys):
    fake_render(monkeypatch, [100], fail=(100,))
    with pytest.raises(SystemExit):
        render_cmd.execute_render(args(case=str(case_dir)))
    doc = document(capsys)
    assert not doc["ok"] and doc["cases"][0]["steps"][0]["ok"] is False


def test_render_colorbar_refuses_json(capsys):
    with pytest.raises(SystemExit):
        render_cmd.execute_render(args(mode="colorbar"))
    assert "--json" in capsys.readouterr().err


def test_without_the_flag_nothing_changes(capsys):
    with reporting(args(json=False), "x") as report:
        print("table")
    assert report is None and capsys.readouterr().out == "table\n"
