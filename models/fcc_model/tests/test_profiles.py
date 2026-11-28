"""Team profile scoring (ported from build-team-profiles.test.mjs)."""

import pytest

from fcc_model.profiles import (
    build_defensive_line_profiles,
    build_offensive_line_profiles,
)

SEASON = "2025"


def qb(team, **kwargs):
    return {"season": SEASON, "position": "QB", "team": team, **kwargs}


def rb(team, **kwargs):
    return {"season": SEASON, "position": "RB", "team": team, **kwargs}


def defense(team, stats):
    return {
        "season": SEASON,
        "position": "DEF",
        "team": team,
        "playerName": f"{team} D/ST",
        "stats": stats,
    }


ADVANCED = [
    qb("AAA", passAttempts=500, sacksTaken=20, knockdowns=20, hurries=20),
    qb("BBB", passAttempts=500, sacksTaken=40, knockdowns=40, hurries=40),
    qb("CCC", passAttempts=500, sacksTaken=60, knockdowns=60, hurries=60),
    rb("AAA", rushAttempts=400, yardsBeforeContact=1200, yardsAfterContact=800),
    rb("BBB", rushAttempts=400, yardsBeforeContact=800, yardsAfterContact=800),
    rb("CCC", rushAttempts=400, yardsBeforeContact=400, yardsAfterContact=1600),
]


def by_team(profiles):
    return {p["team"]: p for p in profiles}


def test_offensive_line_ranks_best_team_first():
    profiles = by_team(
        build_offensive_line_profiles(season=SEASON, advanced=ADVANCED, imported_at="X")
    )
    assert profiles["AAA"]["rank"] == 1
    assert profiles["AAA"]["normalizedScore"] == 100
    assert profiles["AAA"]["tier"] == "elite"
    assert profiles["CCC"]["rank"] == 3
    assert profiles["CCC"]["normalizedScore"] == 0


def test_pressure_rate_counts_sacks_as_dropbacks():
    profiles = by_team(
        build_offensive_line_profiles(season=SEASON, advanced=ADVANCED, imported_at="X")
    )
    assert profiles["AAA"]["inputs"]["pressureRate"] == pytest.approx(11.54, rel=0.01)


def test_ignores_other_seasons():
    assert (
        build_offensive_line_profiles(season="2024", advanced=ADVANCED, imported_at="X")
        == []
    )


def test_thin_sample_excluded_from_ranking():
    thin = by_team(
        build_offensive_line_profiles(
            season=SEASON,
            advanced=[
                *ADVANCED,
                qb("DDD", passAttempts=20, sacksTaken=1, knockdowns=1, hurries=1),
                rb("DDD", rushAttempts=10, yardsBeforeContact=30),
            ],
            imported_at="X",
        )
    )
    ddd = thin["DDD"]
    notes = " ".join(ddd["notes"])
    assert "pass protection excluded from ranking: thin sample" in notes
    assert "run blocking excluded from ranking: thin sample" in notes
    assert ddd.get("passProtectionScore") is None
    assert ddd.get("runBlockingScore") is None
    assert ddd.get("normalizedScore") is None
    assert ddd.get("rank") is None


def test_zero_dropbacks_do_not_rank_elite():
    with_zero = by_team(
        build_offensive_line_profiles(
            season=SEASON,
            advanced=[*ADVANCED, rb("ZZZ", rushAttempts=400, yardsBeforeContact=800)],
            imported_at="X",
        )
    )
    zzz = with_zero["ZZZ"]
    assert zzz["inputs"]["dropbacks"] == 0
    assert zzz.get("passProtectionScore") is None
    assert zzz.get("runBlockingScore") is not None
    assert zzz["normalizedScore"] == zzz["runBlockingScore"]
    assert zzz["rank"] != 1


def test_defensive_line_ranks_by_sacks():
    players = [
        defense("AAA", {"sacks": 60, "interceptions": 20, "fumbleRecoveries": 10}),
        defense("BBB", {"sacks": 40, "interceptions": 10, "fumbleRecoveries": 5}),
        defense("CCC", {"sacks": 20, "interceptions": 5, "fumbleRecoveries": 2}),
    ]
    profiles = by_team(
        build_defensive_line_profiles(season=SEASON, players=players, imported_at="X")
    )
    assert profiles["AAA"]["rank"] == 1
    assert profiles["AAA"]["passRushScore"] == 100
    assert profiles["CCC"]["rank"] == 3
    assert profiles["CCC"]["passRushScore"] == 0
