"""Locate raw FantasyPros CSV folders."""

from __future__ import annotations

import os
import re
from pathlib import Path

from fcc_model.paths import REPO_ROOT

CLOUD_STORAGE_DIR = Path.home() / "Library" / "CloudStorage"
NEXTCLOUD_PREFIX = "Nextcloud-"
DATA_FOLDER_NAME = "NFL Data"


class SourceResolutionError(Exception):
    pass


def load_dotenv() -> None:
    env_path = REPO_ROOT / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        trimmed = line.strip()
        if not trimmed or trimmed.startswith("#"):
            continue
        if "=" not in trimmed:
            continue
        key, _, value = trimmed.partition("=")
        key = key.strip()
        value = value.strip()
        if (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            value = value[1:-1]
        os.environ.setdefault(key, value)


def _detect_nextcloud_data_dirs() -> list[Path]:
    if not CLOUD_STORAGE_DIR.is_dir():
        return []
    candidates: list[Path] = []
    for entry in CLOUD_STORAGE_DIR.iterdir():
        if not entry.is_dir() or not entry.name.startswith(NEXTCLOUD_PREFIX):
            continue
        candidate = entry / DATA_FOLDER_NAME
        if candidate.is_dir():
            candidates.append(candidate)
    return candidates


def resolve_source_root(*, source_arg: str | None = None) -> tuple[Path, str]:
    if source_arg:
        root = Path(source_arg).expanduser().resolve()
        if not root.is_dir():
            raise SourceResolutionError(f"--source path does not exist: {root}")
        return root, "--source"

    load_dotenv()
    configured = os.environ.get("FANTASYPROS_DATA_DIR")
    if configured:
        root = Path(configured).expanduser().resolve()
        if not root.is_dir():
            raise SourceResolutionError(
                f"FANTASYPROS_DATA_DIR points at a missing directory: {root}"
            )
        return root, "FANTASYPROS_DATA_DIR"

    detected = _detect_nextcloud_data_dirs()
    if len(detected) == 1:
        return detected[0], "auto-detected Nextcloud folder"
    if len(detected) > 1:
        paths = "\n".join(f"  {p}" for p in detected)
        raise SourceResolutionError(
            f'Found several Nextcloud "{DATA_FOLDER_NAME}" folders; '
            f"set FANTASYPROS_DATA_DIR in .env to pick one:\n{paths}"
        )

    raise SourceResolutionError(
        "Could not find the raw FantasyPros exports.\n"
        "Set FANTASYPROS_DATA_DIR in .env (see .env.example) to the folder that "
        "holds <season>/ subfolders, or pass --source <path>."
    )


def list_seasons(root: Path) -> list[str]:
    seasons = [
        entry.name
        for entry in root.iterdir()
        if entry.is_dir() and re.fullmatch(r"\d{4}", entry.name)
    ]
    return sorted(seasons)
