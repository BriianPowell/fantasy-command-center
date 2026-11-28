"""Repo paths for the offline model (not used by the Vite app)."""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
# FCC_DATA_MODEL redirects artifacts (used by the synthetic end-to-end test and CI).
DATA_MODEL = (
    Path(os.environ["FCC_DATA_MODEL"]).expanduser().resolve()
    if os.environ.get("FCC_DATA_MODEL")
    else REPO_ROOT / "data" / "model"
)
DATA_RAW = REPO_ROOT / "data" / "raw"
GENERATED_TS = REPO_ROOT / "src" / "data" / "generated"


def display_path(path: Path) -> str:
    """Repo-relative when inside the repo, absolute otherwise."""
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def artifact_path(name: str) -> Path:
    return DATA_MODEL / name


def require_artifact(name: str) -> Path:
    path = artifact_path(name)
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing {display_path(path)} — run the pipeline in "
            "models/README.md (e.g. npm run data:import, data:scores)."
        )
    return path
