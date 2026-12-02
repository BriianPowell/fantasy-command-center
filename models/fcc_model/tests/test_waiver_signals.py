"""Waiver signals: recent-vs-prior usage, candidate filters, and id mapping."""

from __future__ import annotations

import pandas as pd
import pytest

from fcc_model import waiver_signals
from fcc_model.artifact_schemas import validate_artifact
from fcc_model.waiver_signals import build_artifact, build_signals


def _week(player_id: str, name: str, position: str, week: int, **extra) -> dict:
    base = {
        "player_id": player_id,
        "player_display_name": name,
        "position": position,
        "team": "AAA",
        "season_type": "REG",
        "week": week,
        "carries": 0,
        "targets": 0,
        "attempts": 0,
        "fantasy_points_ppr": 5.0,
        "target_share": 0.0,
        "wopr": 0.0,
    }
    return {**base, **extra}


def _inputs(*, with_snaps: bool = False) -> dict[str, pd.DataFrame]:
    rows = []
    for week in range(1, 7):
        late = week >= 4
        rows.append(  # riser: 4 touches early, 12 late
            _week(
                "00-1",
                "Rising Back",
                "RB",
                week,
                carries=8 if late else 3,
                targets=4 if late else 1,
            )
        )
        rows.append(
            _week("00-2", "Scrub Back", "RB", week, carries=2)
        )  # too few touches
        rows.append(_week("00-3", "No Sleeper", "WR", week, targets=9))  # unmapped id
        if week >= 5:  # new player: no prior weeks
            rows.append(_week("00-4", "Fresh Wideout", "WR", week, targets=7))
        if week == 6:  # only one recent game
            rows.append(_week("00-5", "One Game", "TE", week, targets=9))
    inputs = {
        "stats": pd.DataFrame(rows),
        "players": pd.DataFrame({"pfr_id": ["P1"], "gsis_id": ["00-1"]}),
        "ids": pd.DataFrame(
            {
                "gsis_id": ["00-1", "00-2", "00-4", "00-5"],
                "sleeper_id": [101.0, 102.0, 104.0, 105.0],
            }
        ),
        "snaps": pd.DataFrame(),
        "opportunity": pd.DataFrame(),
    }
    if with_snaps:
        inputs["snaps"] = pd.DataFrame(
            {
                "pfr_player_id": ["P1"] * 6,
                "week": range(1, 7),
                "offense_pct": [0.4, 0.4, 0.4, 0.8, 0.8, 0.8],
            }
        )
    return inputs


def _by_name(records: list[dict]) -> dict[str, dict]:
    return {record["name"]: record for record in records}


def test_candidates_need_recent_games_volume_and_a_sleeper_id():
    through, records = build_signals(_inputs())

    assert through == 6
    assert set(_by_name(records)) == {"Rising Back", "Fresh Wideout"}


def test_opportunity_delta_compares_recent_to_earlier_weeks():
    _, records = build_signals(_inputs())
    riser = _by_name(records)["Rising Back"]

    assert riser["sleeperId"] == "101"
    assert riser["recentOpportunityPerGame"] == 12.0
    assert riser["priorOpportunityPerGame"] == 4.0
    assert riser["opportunityDelta"] == 8.0
    assert riser["recentGames"] == 3


def test_player_without_prior_weeks_has_no_delta():
    _, records = build_signals(_inputs())

    assert "opportunityDelta" not in _by_name(records)["Fresh Wideout"]


def test_snap_share_trend_uses_the_id_crosswalk():
    _, records = build_signals(_inputs(with_snaps=True))
    riser = _by_name(records)["Rising Back"]

    assert riser["recentSnapShare"] == pytest.approx(0.8)
    assert riser["snapShareDelta"] == pytest.approx(0.4)


def test_points_over_expected_when_expected_points_exist():
    inputs = _inputs()
    inputs["opportunity"] = pd.DataFrame(
        {
            "player_id": ["00-1"] * 3,
            "week": [4, 5, 6],
            "total_fantasy_points": [12.0, 12.0, 12.0],
            "total_fantasy_points_exp": [9.0, 9.0, 9.0],
        }
    )

    _, records = build_signals(inputs)
    riser = _by_name(records)["Rising Back"]

    assert riser["recentExpectedPprPerGame"] == 9.0
    assert riser["pointsOverExpected"] == 3.0
    assert riser["opportunityRank"] == 1


def test_artifact_matches_the_registered_contract():
    artifact = build_artifact(_inputs(with_snaps=True), 2026)

    assert artifact["season"] == "2026"
    assert artifact["recordCount"] == 2
    validate_artifact("waiver_signals.json", artifact)


def test_player_who_changed_teams_shows_his_current_team():
    inputs = _inputs()
    stats = inputs["stats"]
    moved = (stats["player_id"] == "00-1") & (stats["week"] >= 5)
    stats.loc[moved, "team"] = "NEW"

    _, records = build_signals(inputs)

    assert _by_name(records)["Rising Back"]["team"] == "NEW"


def test_half_played_latest_week_is_ignored(monkeypatch):
    monkeypatch.setattr(waiver_signals, "MIN_TEAMS_PLAYED", 2)
    inputs = _inputs()
    extra = pd.DataFrame(
        [_week("00-1", "Rising Back", "RB", 7, carries=40, targets=0, team="AAA")]
    )
    inputs["stats"] = pd.concat([inputs["stats"], extra], ignore_index=True)
    inputs["stats"].loc[inputs["stats"]["week"] <= 6, "team"] = "AAA"
    other = inputs["stats"]["player_id"] == "00-2"
    inputs["stats"].loc[other, "team"] = "BBB"

    through, records = build_signals(inputs)

    assert through == 6
    assert _by_name(records)["Rising Back"]["recentOpportunityPerGame"] == 12.0
