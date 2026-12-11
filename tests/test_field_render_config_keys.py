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
