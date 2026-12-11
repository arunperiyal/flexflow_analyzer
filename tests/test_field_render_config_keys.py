"""A --config key that nothing reads is refused, not passed over."""

import re

import pytest
import yaml

from src.commands.field.render_impl.templates import TEMPLATES
from src.plt import render, render_config


def uncommented(text):
    """The template with its commented-out keys and entries switched on."""
    return re.sub(r"^(\s*)# (?=(- )?[a-z_]+:( |$))", r"\1", text, flags=re.M)


@pytest.mark.parametrize("mode", ["iso", "slice"])
def test_the_templates_pass(mode):
    assert render_config.problems(yaml.safe_load(TEMPLATES[mode]), mode) == []


@pytest.mark.parametrize("mode", ["iso", "slice", "colorbar"])
def test_the_templates_commented_keys_are_known(mode):
    """What a template suggests uncommenting must be read."""
    for line in TEMPLATES[mode].splitlines():
        found = re.match(r"^\s*#\s+(?:- )?([a-z_]+):(?: |$)", line)
        if found:
            assert any(found.group(1) in (render_config.keys_of(p) or ())
                       for p in all_paths()), line


def all_paths():
    paths = [""] + list(render_config.ENTRY_KEYS) + list(render_config.NESTED_KEYS)
    return paths + list(render.DEFAULTS)


def test_the_defaults_pass():
    for mode in ("iso", "slice", None):
        cfg = {k: v for k, v in render.default_config(mode or "iso").items()
               if mode is None or render_config.ONLY.get(k, mode) == mode}
        assert render_config.problems(cfg, mode) == []


@pytest.mark.parametrize("cfg, said", [
    ({"bodyy": {}}, "bodyy is not read; did you mean body?"),
    ({"body": {"trimm": "slice"}}, "body.trimm is not read; did you mean body.trim?"
     .replace("body.trim?", "trim?")),
    ({"streamlines": {"densty": 1}}, "streamlines.densty is not read; did you mean density?"),
    ({"views": [{"name": "a"}, {"zom": 2}]}, "views[2].zom is not read; did you mean zoom?"),
    ({"lights": {"intensty": 1}}, "lights.intensty is not read"),
    ({"annotations": {"rulers": [{"form": [0, 0, 0]}]}}, "annotations.rulers[1].form"),
    ({"image": {"ssao": {"radios": 1}}}, "image.ssao.radios"),
    ({"surface": {"qqqq": 1}}, "surface.qqqq is not read; it takes opacity"),
])
def test_an_unknown_key_is_named_wherever_it_is(cfg, said):
    (line,) = render_config.problems(cfg, "slice")
    assert said in line


def test_the_other_modes_section_is_refused_unless_left_null():
    cfg = {"contour": {"variable": "U"}}
    assert "is for `field render iso`" in render_config.problems(cfg, "slice")[0]
    assert render_config.problems({"streamlines": None, "slice": None}, "iso") == []
    assert render_config.problems({"streamlines": {}}, "iso")
    # colorbar is handed the config of the picture it labels
    assert render_config.problems({**cfg, "slice": {"normal": "x"}}, None) == []


def test_a_camera_file_given_as_config_says_so():
    (line,) = render_config.problems({"position": [1, 0, 0], "focal": [0, 0, 0]}, "slice")
    assert "--camera" in line


class Said:
    def __init__(self):
        self.errors = []

    def error(self, message):
        self.errors.append(message)


def load(tmp_path, mode, text):
    from src.commands.field.render_impl import command
    path = tmp_path / "c.yml"
    path.write_text(text)
    said = Said()
    try:
        command._load_config(mode, render.default_config(mode), str(path), said, "x:")
    except SystemExit:
        return said.errors
    return []


def test_the_command_stops_with_the_file_and_the_key(tmp_path):
    errors = load(tmp_path, "slice", "body: {trimm: slice}\ncontour: {variable: U}\n")
    assert len(errors) == 2
    assert all("c.yml" in e for e in errors)
    assert "body.trimm" in errors[0] and "contour:" in errors[1]


def test_colorbar_takes_a_slice_config(tmp_path):
    assert load(tmp_path, "colorbar", "slice: {normal: x}\ncolor: {range: [0, 1]}\n") == []
