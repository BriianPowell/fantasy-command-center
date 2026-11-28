"""Contracts for the Sleeper player cache and the promote match report."""

from __future__ import annotations

import json

import pytest

from fcc_model import sleeper
from fcc_model.artifact_schemas import ArtifactValidationError, validate_artifact
from fcc_model.sleeper_schemas import SleeperCacheError, validate_sleeper_cache

REPORT = "app_promote_match_report.json"


def _entry(status="matched", player_id="1", **over):
    return {
        "playerName": "A Player",
        "position": "WR",
        "team": "SEA",
        "status": status,
        "playerId": player_id,
        "candidates": [player_id] if player_id else [],
        **over,
    }


def _report(entries, **over):
    counts = {s: sum(e["status"] == s for e in entries) for s in _STATUSES}
    return {
        "generatedAt": "2026-01-01T00:00:00Z",
        "season": "2025",
        "sleeperOrigin": "cache",
        **counts,
        "entries": entries,
        **over,
    }


_STATUSES = ("matched", "ambiguous", "unmatched")


def test_valid_match_report_passes():
    entries = [
        _entry(),
        _entry("ambiguous", "2", candidates=["2", "3"]),
        _entry("unmatched", None),
    ]
    validate_artifact(REPORT, _report(entries))


def test_report_counts_must_match_entries():
    bad = _report([_entry()], matched=2)
    with pytest.raises(ArtifactValidationError, match="count"):
        validate_artifact(REPORT, bad)


def test_unmatched_entry_cannot_carry_a_player_id():
    with pytest.raises(ArtifactValidationError, match="unmatched entry has"):
        validate_artifact(REPORT, _report([_entry("unmatched", "9")]))


def test_matched_entry_requires_a_player_id():
    with pytest.raises(ArtifactValidationError, match="lacks playerId"):
        validate_artifact(REPORT, _report([_entry("matched", None)]))


def test_unknown_status_is_rejected():
    with pytest.raises(ArtifactValidationError):
        validate_artifact(REPORT, _report([_entry("maybe")], matched=0))


def test_sleeper_cache_accepts_loose_vendor_fields():
    payload = {
        "cachedAt": "2026-01-01T00:00:00Z",
        "players": {
            "1": {"player_id": "1", "search_rank": "999999", "extra_vendor": [1]},
            "2": {"player_id": "2", "search_rank": 3, "team": None, "active": True},
        },
    }
    cache = validate_sleeper_cache(payload)
    assert set(cache.players) == {"1", "2"}


def test_sleeper_cache_rejects_wrong_field_types():
    payload = {"cachedAt": "x", "players": {"1": {"player_id": "1", "active": ["yes"]}}}
    with pytest.raises(SleeperCacheError, match="--refresh-sleeper"):
        validate_sleeper_cache(payload)


def test_sleeper_cache_requires_timestamp_and_players():
    with pytest.raises(SleeperCacheError):
        validate_sleeper_cache({"players": {}})


def test_corrupt_cache_on_disk_fails_clearly(tmp_path, monkeypatch):
    path = tmp_path / "players-nfl.json"
    path.write_text(json.dumps({"cachedAt": "x", "players": []}), encoding="utf-8")
    monkeypatch.setattr(sleeper, "CACHE_PATH", path)
    with pytest.raises(SleeperCacheError):
        sleeper.load_cached_sleeper_players()


def test_failed_refresh_never_overwrites_the_cache(tmp_path, monkeypatch):
    path = tmp_path / "players-nfl.json"
    monkeypatch.setattr(sleeper, "CACHE_PATH", path)
    monkeypatch.setattr(sleeper, "fetch_sleeper_players", lambda: {"1": {"active": 5}})
    with pytest.raises(SleeperCacheError):
        sleeper.resolve_sleeper_players(refresh=True)
    assert not path.exists()
