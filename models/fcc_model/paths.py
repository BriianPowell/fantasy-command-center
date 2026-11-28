"""Repo paths for the offline model (not used by the Vite app)."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_MODEL = REPO_ROOT / "data" / "model"
DATA_RAW = REPO_ROOT / "data" / "raw"
GENERATED_TS = REPO_ROOT / "src" / "data" / "generated"


def artifact_path(name: str) -> Path:
    return DATA_MODEL / name


def require_artifact(name: str) -> Path:
    path = artifact_path(name)
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing {path.relative_to(REPO_ROOT)} — run the pipeline in "
            "models/README.md (e.g. npm run data:import, data:scores)."
        )
    return path
