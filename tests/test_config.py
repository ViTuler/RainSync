import pytest

from pathlib import Path

from synctool.config import Config
from synctool.models import SyncError
from synctool.paths import app_config_path, resolve_config_path


def write_config(tmp_path, text: str):
    path = tmp_path / "sync_config.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_basic_group(tmp_path):
    path = write_config(tmp_path, """
group:
  common:
    target_folder: tools
    allow_delete: true
    auto_walk: 3
    project:
      - name: A
        path: C:/proj/a
      - name: B
        path: C:/proj/b
    ignore:
      - "*.pyc"
    watch:
      interval: 2
""")
    config = Config.load(path)
    group = config.groups["common"]
    assert group.target_folder == "tools"
    assert group.allow_delete is True
    assert group.auto_walk == 3
    assert group.interval == 2.0
    assert group.ignore == ("*.pyc",)
    assert [p.name for p in group.projects] == ["A", "B"]
    assert [str(p.path) for p in group.projects] == [
        str(Path("C:/proj/a").expanduser().resolve()),
        str(Path("C:/proj/b").expanduser().resolve()),
    ]


def test_auto_walk_bool_mapping(tmp_path):
    for raw, expected in [("true", None), ("false", 0)]:
        path = write_config(tmp_path, f"""
groups:
  g:
    target_folder: tools
    auto_walk: {raw}
    project:
      - name: A
        path: C:/p/a
      - name: B
        path: C:/p/b
""")
        group = Config.load(path).groups["g"]
        assert group.auto_walk == expected, f"auto_walk {raw} -> {expected}"


def test_project_level_ignore(tmp_path):
    path = write_config(tmp_path, """
group:
  g:
    target_folder: tools
    project:
      - name: A
        path: C:/p/a
        ignore: ["local_only/"]
      - name: B
        path: C:/p/b
""")
    group = Config.load(path).groups["g"]
    assert group.projects[0].ignore == ("local_only/",)
    assert group.projects[1].ignore == ()


def test_singular_and_plural_keys(tmp_path):
    path = write_config(tmp_path, """
group:
  g:
    target_folder: tools
    projects:
      - name: A
        path: C:/p/a
      - name: B
        path: C:/p/b
""")
    group = Config.load(path).groups["g"]
    assert len(group.projects) == 2


def test_missing_target_folder_raises(tmp_path):
    path = write_config(tmp_path, """
group:
  g:
    project:
      - name: A
        path: C:/p/a
      - name: B
        path: C:/p/b
""")
    with pytest.raises(SyncError):
        Config.load(path)


def test_less_than_two_projects_raises(tmp_path):
    path = write_config(tmp_path, """
group:
  g:
    target_folder: tools
    project:
      - name: A
        path: C:/p/a
""")
    with pytest.raises(SyncError):
        Config.load(path)


# ------------------------------------------------ config search order
def test_resolve_prefers_working_folder(tmp_path, monkeypatch):
    # A config in the folder the tool is run from wins over the tool's own.
    monkeypatch.chdir(tmp_path)
    local = write_config(tmp_path, "groups: {g: {}}\n")
    assert resolve_config_path() == local


def test_resolve_falls_back_to_tool_folder(tmp_path, monkeypatch):
    # Nothing in the working folder -> use an existing config next to the tool.
    cwd = tmp_path / "cwd"
    tool = tmp_path / "tool"
    cwd.mkdir()
    tool.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setattr("synctool.paths.app_dir", lambda: tool)
    app = tool / "sync_config.yaml"
    app.write_text("map_groups: {}\n", encoding="utf-8")
    assert resolve_config_path(require_existing=True) == app


def test_resolve_missing_raises_when_required(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    tool = tmp_path / "tool"
    cwd.mkdir()
    tool.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setattr("synctool.paths.app_dir", lambda: tool)
    with pytest.raises(SyncError, match="No 'sync_config.yaml' or 'sync_config.json' found"):
        resolve_config_path(require_existing=True)


def test_resolve_priority_order(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    tool = tmp_path / "tool"
    cwd.mkdir()
    tool.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setattr("synctool.paths.app_dir", lambda: tool)

    tool_json = tool / "sync_config.json"
    tool_yaml = tool / "sync_config.yaml"
    cwd_json = cwd / "sync_config.json"
    cwd_yaml = cwd / "sync_config.yaml"

    # 4. json in executor path
    tool_json.write_text("{}", encoding="utf-8")
    assert resolve_config_path(require_existing=True) == tool_json

    # 3. yaml in executor path beats json in executor path
    tool_yaml.write_text("{}\n", encoding="utf-8")
    assert resolve_config_path(require_existing=True) == tool_yaml

    # 2. json in current path beats yaml/json in executor path
    cwd_json.write_text("{}", encoding="utf-8")
    assert resolve_config_path(require_existing=True) == cwd_json

    # 1. yaml in current path beats all
    cwd_yaml.write_text("{}\n", encoding="utf-8")
    assert resolve_config_path(require_existing=True) == cwd_yaml


def test_load_json_config(tmp_path):
    path = tmp_path / "sync_config.json"
    path.write_text(
        """{
  "sync_groups": {
    "common": {
      "target_folder": "tools",
      "allow_delete": true,
      "auto_walk": 2,
      "projects": [
        {"name": "A", "path": "C:/proj/a", "ignore": ["local/"]},
        {"name": "B", "path": "C:/proj/b"}
      ],
      "ignore": ["*.pyc"],
      "watch": {"interval": 1.5}
    }
  },
  "map_groups": {
    "backup": {
      "source": "C:/src",
      "target": "C:/dst",
      "work_threaders": 3
    }
  }
}""",
        encoding="utf-8",
    )
    config = Config.load(path)
    group = config.groups["common"]
    assert group.target_folder == "tools"
    assert group.allow_delete is True
    assert group.auto_walk == 2
    assert group.interval == 1.5
    assert group.ignore == ("*.pyc",)
    assert group.projects[0].ignore == ("local/",)
    assert [p.name for p in group.projects] == ["A", "B"]

    map_group = config.map_groups["backup"]
    assert map_group.work_threaders == 3


def test_load_invalid_json_raises(tmp_path):
    path = tmp_path / "sync_config.json"
    path.write_text("{bad json", encoding="utf-8")
    with pytest.raises(SyncError, match="Invalid JSON"):
        Config.load(path)


def test_load_json_non_object_root_raises(tmp_path):
    path = tmp_path / "sync_config.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(SyncError, match="Config root must be a mapping/object"):
        Config.load(path)


def test_resolve_honours_explicit_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    explicit = tmp_path / "custom.yaml"
    assert resolve_config_path(str(explicit)) == explicit
    with pytest.raises(SyncError, match="Config not found"):
        resolve_config_path(str(explicit), require_existing=True)


def test_duplicate_project_name_raises(tmp_path):
    path = write_config(tmp_path, """
group:
  g:
    target_folder: tools
    project:
      - name: A
        path: C:/p/a
      - name: A
        path: C:/p/b
""")
    with pytest.raises(SyncError):
        Config.load(path)


def test_select_groups(tmp_path):
    path = write_config(tmp_path, """
group:
  g1:
    target_folder: tools
    project:
      - name: A
        path: C:/p/a
      - name: B
        path: C:/p/b
  g2:
    target_folder: tools
    project:
      - name: C
        path: C:/p/c
      - name: D
        path: C:/p/d
""")
    config = Config.load(path)
    assert [g.name for g in config.select(None)] == ["g1", "g2"]
    assert [g.name for g in config.select(["g2"])] == ["g2"]
    with pytest.raises(SyncError):
        config.select(["missing"])
