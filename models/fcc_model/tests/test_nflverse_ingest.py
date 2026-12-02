"""nflverse stats become validated player-season records and compare to FantasyPros."""

from __future__ import annotations

import pandas as pd
import pytest

from fcc_model.artifact_schemas import validate_artifact
from fcc_model.nflverse_ingest import build_artifact, compare_sources, stats_to_records

NUMERIC = {
    "carries": 0,
    "passing_interceptions": 0,
    "passing_tds": 0,
    "passing_yards": 0,
    "targets": 0,
    "receiving_tds": 0,
    "receiving_yards": 0,
    "receptions": 0,
    "rushing_tds": 0,
    "rushing_yards": 0,
    "target_share": 0.0,
    "rushing_fumbles_lost": 0,
    "receiving_fumbles_lost": 0,
    "sack_fumbles_lost": 0,
}


def _stats(rows: list[dict]) -> pd.DataFrame:
    base = {
        "season": 2024,
        "recent_team": "AAA",
        "games": 16,
        "fantasy_points": 160.0,
        **NUMERIC,
    }
    return pd.DataFrame([{**base, **row} for row in rows])


def _row(player_id: str, name: str, position: str, **extra) -> dict:
    return {
        "player_id": player_id,
        "player_display_name": name,
        "position": position,
        **extra,
    }


def test_records_carry_ids_standard_points_and_skip_other_positions():
    stats = _stats(
        [
            _row("00-1", "Ann Back", "RB", carries=200, rushing_fumbles_lost=1),
            _row("00-2", "Kay Kicker", "K"),
            _row("00-3", "Did Notplay", "WR", games=0),
        ]
    )

    records = stats_to_records(stats, imported_at="2026-12-01T00:00:00+00:00")

    assert [r["playerId"] for r in records] == ["00-1"]
    assert records[0]["fantasyPoints"] == 160.0
    assert records[0]["fantasyPointsPerGame"] == 10.0
    assert records[0]["fumblesLost"] == 1.0
    assert records[0]["source"]["source"] == "nflverse"
    assert records[0]["season"] == "2024"


def test_duplicate_player_season_keeps_the_row_with_more_games():
    stats = _stats(
        [
            _row("00-1", "Ann Back", "RB", games=4, recent_team="BBB"),
            _row("00-1", "Ann Back", "RB", games=12, recent_team="AAA"),
        ]
    )

    records = stats_to_records(stats)

    assert len(records) == 1
    assert records[0]["games"] == 12.0


def test_artifact_validates_against_the_registered_contract():
    stats = _stats([_row("00-1", "Ann Back", "RB")])

    artifact = build_artifact(stats, [2024])

    assert artifact["recordCount"] == 1
    assert artifact["seasons"] == ["2024"]
    validate_artifact("historical_player_seasons_nflverse.json", artifact)


def test_compare_reports_agreement_and_top_overlap():
    nfl = stats_to_records(
        _stats(
            [
                _row("00-1", "Ann Back", "RB", fantasy_points=200.0),
                _row("00-2", "Bo Back", "RB", fantasy_points=150.0),
            ]
        )
    )
    fp = [
        {**record, "fantasyPoints": record["fantasyPoints"] + 2.0} for record in nfl
    ] + [{**nfl[0], "playerName": "Only Fp", "fantasyPoints": 90.0}]

    table = compare_sources(nfl, fp)

    row = table.iloc[0]
    assert row["matched"] == 2
    assert row["fantasypros"] == 3
    assert row["mean_abs_diff"] == pytest.approx(2.0)
    assert row["top_overlap"] == "2/48"


def test_interceptions_cost_one_point_like_the_fantasypros_scoring():
    stats = _stats([_row("00-7", "Qui Terback", "QB", passing_interceptions=10)])

    record = stats_to_records(stats)[0]

    assert record["fantasyPoints"] == 170.0


def test_compare_matches_names_that_differ_only_by_suffix():
    nfl = stats_to_records(_stats([_row("00-1", "Ann Back", "RB")]))
    fp = [{**nfl[0], "playerName": "Ann Back Jr."}]

    assert compare_sources(nfl, fp).iloc[0]["matched"] == 1
