from pathlib import Path

import pytest

from pov_radar.config import Config, ConfigError, load_config


def written(tmp_path: Path, text: str, name: str = "config.yaml") -> Path:
    path = tmp_path / name
    path.write_text(text)
    return path


def test_with_no_file_and_no_options_the_built_in_defaults_apply(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    config = load_config(None)

    assert config == Config()
    assert config.minimap.corner == "bottom-right" and config.overview.corner == "top-left"
    assert config.minimap.margin == config.overview.margin == 0.03
    assert config.overview.look == "route", "just the Route and its dot"
    assert config.minimap.shape == "circle"
    assert config.style.accent == (0x00, 0xE5, 0xFF, 255)
    assert config.attribution == "file" and not config.full_frame
    assert str(config.composite.encoding()) == "libx265 -preset slow -crf 16, yuv420p10le"


def test_the_file_overrides_the_defaults_and_options_override_the_file(tmp_path: Path) -> None:
    path = written(
        tmp_path,
        """
telemetry:
  max_gap: 1.0
  time_offset: 0.25
minimap:
  margin: 0.05
style:
  accent: "#FF8800"
""",
    )

    config = load_config(path, {"telemetry": {"time_offset": -0.5}, "full_frame": True})

    assert config.telemetry.max_gap == 1.0, "from the file"
    assert config.telemetry.time_offset == -0.5, "the option wins over the file"
    assert config.full_frame, "from the option"
    assert config.minimap.margin == 0.05 and config.minimap.corner == "bottom-right", "the rest of the section kept"
    assert config.style.accent == (0xFF, 0x88, 0x00, 255), "colours as hex"
    assert config.style.completed == Config().style.completed
    assert config.telemetry.max_speed == Config().telemetry.max_speed


def test_options_left_unset_leave_the_file_alone(tmp_path: Path) -> None:
    path = written(tmp_path, "telemetry:\n  max_gap: 1.0\n")

    config = load_config(path, {"telemetry": {"max_gap": None}})

    assert config.telemetry.max_gap == 1.0


def test_one_road_class_can_be_restyled_alone(tmp_path: Path) -> None:
    path = written(tmp_path, 'style:\n  roads:\n    minor:\n      colour: "#10203040"\n')

    roads = load_config(path).style.roads

    assert roads["minor"].colour == (0x10, 0x20, 0x30, 0x40)
    assert roads["minor"].width == Config().style.roads["minor"].width
    assert roads["major"] == Config().style.roads["major"]


def test_config_yaml_in_the_working_directory_is_read_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    written(tmp_path, "attribution: burn_in\n")
    monkeypatch.chdir(tmp_path)

    assert load_config(None).attribution == "burn_in"


def test_an_empty_file_is_the_defaults(tmp_path: Path) -> None:
    assert load_config(written(tmp_path, "")) == Config()


@pytest.mark.parametrize(
    ("text", "complaint"),
    [
        ('style:\n  accent: "#00E5FG"\n', "style.accent"),
        ('style:\n  completed: "#00E5FG"\n', "style.completed"),
        ("style:\n  completed: [0, 300, 0, 255]\n", "style.completed"),
        ('style:\n  upcoming: "#00E5FF"\n', "style.upcoming"),
        ("minimap:\n  margin: -0.01\n", "minimap.margin"),
        ("minimap:\n  corner: middle\n", "minimap.corner"),
        ("overview:\n  look: satellite\n", "overview.look"),
        ("minimap:\n  shape: oval\n", "minimap.shape"),
        ("style:\n  minimap_diameter: 0\n", "style.minimap_diameter"),
        ("style:\n  overview_aspect: [1.8, 0.7]\n", "narrowest"),
        ("heading:\n  window: fast\n", "heading.window"),
        ("telemetry:\n  max_gapp: 1.0\n", "telemetry.max_gapp"),
        ("attribution: sometimes\n", "attribution"),
        ("composite:\n  crf: 52\n", "composite.crf"),
        ("composite:\n  threads: 0\n", "composite.threads"),
        ("- just\n- a list\n", "a mapping"),
        ("minimap: [unclosed\n", "not valid YAML"),
    ],
)
def test_a_bad_value_is_an_error_naming_the_file_and_the_setting(tmp_path: Path, text: str, complaint: str) -> None:
    path = written(tmp_path, text)

    with pytest.raises(ConfigError) as raised:
        load_config(path)

    assert str(path) in str(raised.value)
    assert complaint in str(raised.value)


def test_the_overview_can_be_drawn_as_a_map(tmp_path: Path) -> None:
    assert load_config(written(tmp_path, "overview:\n  look: map\n")).overview.look == "map"


def test_the_minimap_can_be_a_rectangle(tmp_path: Path) -> None:
    assert load_config(written(tmp_path, "minimap:\n  shape: rectangle\n")).minimap.shape == "rectangle"


def test_a_bad_option_is_an_error_naming_the_option() -> None:
    with pytest.raises(ConfigError, match="telemetry.max_speed"):
        load_config(None, {"telemetry": {"max_speed": -1.0}})


def test_a_named_config_file_that_is_missing_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="no such file"):
        load_config(tmp_path / "missing.yaml")


def test_a_theme_sets_the_accent_and_the_completed_colour(tmp_path: Path) -> None:
    style = load_config(written(tmp_path, "style:\n  theme: amber\n")).style

    assert style.accent == (0xFF, 0xB0, 0x00, 255)
    assert style.completed != Config().style.completed, "a grey tinted to suit the Accent"
    assert style.marker == Config().style.marker and style.surface == Config().style.surface, "nothing else changes"


def test_the_default_theme_is_cyan_with_a_neutral_completed_route() -> None:
    style = Config().style

    assert style.theme == "cyan"
    assert style.accent == (0x00, 0xE5, 0xFF, 255) and style.completed == (128, 128, 128, 255)


def test_a_colour_set_explicitly_wins_over_the_theme(tmp_path: Path) -> None:
    style = load_config(written(tmp_path, 'style:\n  theme: amber\n  completed: "#404040"\n')).style

    assert style.completed == (0x40, 0x40, 0x40, 255)
    assert style.accent == (0xFF, 0xB0, 0x00, 255), "the colour left unset still from the Theme"


def test_an_option_theme_overrides_the_file_theme_but_not_the_file_colours(tmp_path: Path) -> None:
    path = written(tmp_path, 'style:\n  theme: amber\n  accent: "#123456"\n')
    violet = load_config(None, {"style": {"theme": "violet"}}).style

    style = load_config(path, {"style": {"theme": "violet"}}).style

    assert style.theme == "violet" and style.completed == violet.completed
    assert style.accent == (0x12, 0x34, 0x56, 255), "set explicitly in the file"


@pytest.mark.parametrize("accent", ['"#FF6A00CC"', "[255, 106, 0, 255]", "orange"])
def test_the_accent_is_only_ever_an_opaque_hex_colour(tmp_path: Path, accent: str) -> None:
    with pytest.raises(ConfigError, match="style.accent: .*#RRGGBB"):
        load_config(written(tmp_path, f"style:\n  accent: {accent}\n"))


def test_an_accent_keeps_the_themes_completed_colour_and_is_written_as_it_was_given() -> None:
    config = load_config(None, {"style": {"theme": "amber", "accent": "#ff6a00"}})

    assert config.style.accent == (0xFF, 0x6A, 0x00, 255)
    assert config.style.completed == load_config(None, {"style": {"theme": "amber"}}).style.completed
    assert config.dumped()["style"]["accent"] == "#FF6A00"


@pytest.mark.parametrize("source", ["file", "option"])
def test_an_unknown_theme_is_an_error_listing_the_themes(tmp_path: Path, source: str) -> None:
    with pytest.raises(ConfigError) as raised:
        if source == "file":
            load_config(written(tmp_path, "style:\n  theme: teal\n"))
        else:
            load_config(None, {"style": {"theme": "teal"}})

    assert "style.theme" in str(raised.value)
    assert all(name in str(raised.value) for name in ("cyan", "amber", "magenta", "lime", "violet"))
