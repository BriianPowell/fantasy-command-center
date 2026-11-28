"""Fetch FantasyPros API snapshots into data/raw/ (optional; never committed)."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from .paths import DATA_RAW, REPO_ROOT

BASE_URL = "https://api.fantasypros.com/public/v2/json/nfl"
DEFAULT_POSITIONS = ("QB", "RB", "WR", "TE", "K", "DST")


def _load_dotenv() -> None:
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
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _fetch_json(url: str, api_key: str) -> Any:
    request = urllib.request.Request(url, headers={"x-api-key": api_key})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Request failed ({error.code} {error.reason}) for {url}\n{body}"
        ) from error


def _write_snapshot(season: str, filename: str, data: Any) -> str:
    directory = DATA_RAW / "fantasypros" / season
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / filename
    path.write_text(f"{json.dumps(data, indent=2)}\n", encoding="utf-8")
    return str(path.relative_to(REPO_ROOT))


def run_fetch(
    *,
    season: str,
    positions: list[str] | None = None,
    start: str | None = None,
    end: str | None = None,
    scoring: str | None = None,
) -> list[str]:
    _load_dotenv()
    api_key = os.environ.get("FANTASYPROS_API_KEY")
    if not api_key:
        raise SystemExit(
            "Missing FANTASYPROS_API_KEY. Copy .env.example to .env or export the key."
        )

    pos_list = [p.strip().upper() for p in (positions or list(DEFAULT_POSITIONS))]
    written: list[str] = []
    print(f"Fetching FantasyPros data for {season} ({', '.join(pos_list)})...")

    players = _fetch_json(f"{BASE_URL}/players", api_key)
    written.append(_write_snapshot(season, "players.json", players))

    for position in pos_list:
        points_params: dict[str, str] = {"position": position}
        if start:
            points_params["start"] = start
        if end:
            points_params["end"] = end
        points_url = f"{BASE_URL}/{season}/player-points?{urlencode(points_params)}"
        points = _fetch_json(points_url, api_key)
        written.append(
            _write_snapshot(season, f"player-points-{position.lower()}.json", points)
        )

        rank_params: dict[str, str] = {"position": position}
        if scoring:
            rank_params["scoring"] = scoring
        rank_url = f"{BASE_URL}/{season}/consensus-rankings?{urlencode(rank_params)}"
        rankings = _fetch_json(rank_url, api_key)
        written.append(
            _write_snapshot(
                season, f"consensus-rankings-{position.lower()}.json", rankings
            )
        )

    print("Done. Snapshots are gitignored under data/raw/fantasypros/.")
    return written