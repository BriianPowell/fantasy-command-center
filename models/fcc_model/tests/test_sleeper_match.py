"""Sleeper ID matching (ported from sleeper-players.test.mjs)."""

from fcc_model.sleeper import index_sleeper_players, match_sleeper_player


def test_matches_name_and_position():
    index = index_sleeper_players(
        {
            "a1": {
                "player_id": "111",
                "full_name": "Jonathan Taylor",
                "position": "RB",
                "team": "IND",
                "active": True,
            },
            "a2": {
                "player_id": "222",
                "full_name": "Jonathan Taylor",
                "position": "WR",
                "team": "FA",
                "active": True,
            },
        }
    )
    match = match_sleeper_player("Jonathan Taylor", "RB", "IND", index)
    assert match["status"] == "matched"
    assert match["player_id"] == "111"


def test_vendor_nickname_alias():
    index = index_sleeper_players(
        {
            "wr": {
                "player_id": "5848",
                "full_name": "Marquise Brown",
                "position": "WR",
                "team": "PHI",
                "active": True,
            }
        }
    )
    match = match_sleeper_player("Hollywood Brown", "WR", "KC", index)
    assert match["player_id"] == "5848"


def test_generational_suffix_to_bare_sleeper_name():
    index = index_sleeper_players(
        {
            "qb": {
                "player_id": "4046",
                "full_name": "Patrick Mahomes",
                "position": "QB",
                "team": "KC",
                "active": True,
            }
        }
    )
    match = match_sleeper_player("Patrick Mahomes II", "QB", "KC", index)
    assert match["status"] == "matched"
    assert match["player_id"] == "4046"


def test_unmatched_when_no_candidate():
    match = match_sleeper_player("Nobody Here", "QB", None, index_sleeper_players({}))
    assert match["status"] == "unmatched"
    assert match["player_id"] is None
