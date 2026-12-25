"""Location layer: where the tool itself lives on disk.

A packaged (PyInstaller) build runs from an executable that the user may drop
anywhere -- typically a folder placed on ``PATH`` -- and then invoke from a
completely different working folder.  Config and log files therefore need two
distinct anchors:

* the **working folder** (``Path.cwd()``): where the user ran the command;
* the **tool folder** (:func:`app_dir`): where the executable lives.

Config resolution prefers an existing file in the working folder, then one
next to the tool.  ``sync`` / ``map`` / ``watch`` never auto-create a config;
use ``init`` for that.  Log lines are always anchored to the tool folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

from .models import SyncError

#: Files the tool looks for and creates.
DEFAULT_CONFIG_NAME = "sync_config.yaml"
DEFAULT_JSON_CONFIG_NAME = "sync_config.json"
DEFAULT_LOG_NAME = "sync.log"


def app_dir() -> Path:
    """Folder the tool lives in.

    * frozen (PyInstaller) build -> the folder holding the executable;
    * run from source            -> the project root.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def app_config_path() -> Path:
    """Config file next to the tool itself."""
    return app_dir() / DEFAULT_CONFIG_NAME


def app_log_path() -> Path:
    """Log file next to the tool itself (always written here)."""
    return app_dir() / DEFAULT_LOG_NAME


def local_config_path() -> Path:
    """Config file in the folder the command was run from."""
    return Path.cwd() / DEFAULT_CONFIG_NAME


def resolve_config_path(
    explicit: str | Path | None = None,
    *,
    require_existing: bool = False,
) -> Path:
    """Pick the config file to use, following the documented search order.

    1. an explicit ``-c/--config`` path;
    2. ``sync_config.yaml`` in the folder the tool is run from (cwd);
    3. ``sync_config.json`` in the folder the tool is run from (cwd);
    4. ``sync_config.yaml`` next to the tool itself;
    5. ``sync_config.json`` next to the tool itself.

    When ``require_existing`` is True (used by ``sync`` / ``map`` / ``watch``),
    missing files raise :class:`SyncError` instead of falling through to a
    create-later path.  When False (used by ``init``), an explicit path is
    returned as-is, and if no implicit location exists the tool folder YAML
    path is returned as the place to write a new config.
    """
    if explicit:
        path = Path(explicit).expanduser()
        if require_existing and not path.is_file():
            raise SyncError(f"Config not found: {path}")
        return path

    cwd = Path.cwd()
    tool_dir = app_dir()
    candidates = (
        cwd / DEFAULT_CONFIG_NAME,
        cwd / DEFAULT_JSON_CONFIG_NAME,
        tool_dir / DEFAULT_CONFIG_NAME,
        tool_dir / DEFAULT_JSON_CONFIG_NAME,
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    if require_existing:
        looked = "\n".join(f"  {idx}. {p}" for idx, p in enumerate(candidates, 1))
        raise SyncError(
            f"No '{DEFAULT_CONFIG_NAME}' or '{DEFAULT_JSON_CONFIG_NAME}' found.\n"
            f"Looked in:\n"
            f"{looked}\n"
            f"Run 'init' (or 'example') to create a template in the current "
            f"folder, edit the real paths, or pass -c/--config."
        )
    return app_config_path()
