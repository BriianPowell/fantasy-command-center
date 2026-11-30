"""Season-to-season player joins for weight/projection validation."""

from __future__ import annotations

import pandas as pd


def build_transitions(seasons: list[str]) -> list[str]:
    sorted_seasons = sorted(set(seasons))
    return [
        f"{sorted_seasons[i]}->{sorted_seasons[i + 1]}"
        for i in range(len(sorted_seasons) - 1)
    ]


def collect_score_transition_pairs(
    scores: pd.DataFrame, position: str, seasons: list[str]
) -> pd.DataFrame:
    """Join qualified season N to same playerName at season N+1."""
    rows: list[dict] = []
    qualified = scores[scores["qualified"].astype(bool)]

    for transition in build_transitions(seasons):
        from_season, to_season = transition.split("->")
        season_a = qualified[
            (qualified["season"] == from_season) & (qualified["position"] == position)
        ]
        season_b = qualified[
            (qualified["season"] == to_season) & (qualified["position"] == position)
        ]
        next_by_name = season_b.set_index("playerName")

        for _, player_a in season_a.iterrows():
            if player_a["playerName"] not in next_by_name.index:
                continue
            player_b = next_by_name.loc[player_a["playerName"]]
            if isinstance(player_b, pd.DataFrame):
                player_b = player_b.iloc[0]
            rows.append(
                {
                    "transition": transition,
                    "playerName": player_a["playerName"],
                    "productionScore": player_a["productionScore"],
                    "fppg": player_a["fantasyPointsPerGame"],
                    "fppgNext": player_b["fantasyPointsPerGame"],
                }
            )

    return pd.DataFrame(rows)
