"""Weekly waiver signals from nflverse usage data (feeds the Film Room).

League-agnostic on purpose: this file never sees a roster. It describes how each
skill player's usage changed over the last few weeks. The app joins it to live Sleeper
data in the browser to keep only players who are actually free agents in a league.

Per player, over the most recent `window` weeks versus the earlier weeks of the season:

- opportunity per game: carries + targets (RB), targets (WR/TE), attempts + carries (QB)
- offensive snap share (nflverse snap counts)
- expected PPR points per game from play-by-play (ffopportunity), and points over
  expected (positive means the player scored more than his usage predicts, so some
  luck; negative means his usage is better than his box score)
- PPR points per game and, for pass catchers, target share and WOPR

Everything is descriptive. Nothing here is a projection, and `opportunityRank` orders
players by recent expected points (recent PPR points when expected points are missing),
nothing fancier. Inputs that fail to load are skipped and their fields left out.

Data: nflverse (nflreadpy). nflverse data is CC-BY 4.0; keep the attribution in
`source` when publishing.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import nflreadpy
import numpy as np
import pandas as pd

POSITIONS = ("QB", "RB", "WR", "TE")
WINDOW_WEEKS = 3
MIN_WINDOW_GAMES = 2
# A week counts as played once this many teams have a stat line, so a Thursday or
# Sunday-morning build does not treat a half-played week as the latest one.
MIN_TEAMS_PLAYED = 28
# Recent opportunities per game below which a player is not a waiver candidate.
MIN_RECENT_OPPORTUNITY = {"QB": 20.0, "RB": 6.0, "WR": 4.0, "TE": 3.0}
SOURCE = "nflverse (nflreadpy), CC-BY 4.0"


def fetch_inputs(season: int) -> dict[str, pd.DataFrame]:
    """Pull every table for `season`. Optional tables come back empty on failure."""
    inputs: dict[str, pd.DataFrame] = {
        "stats": nflreadpy.load_player_stats(
            [season], summary_level="week"
        ).to_pandas(),
        "players": nflreadpy.load_players().to_pandas(),
        "ids": nflreadpy.load_ff_playerids().to_pandas(),
    }
    for name, loader in (
        ("snaps", lambda: nflreadpy.load_snap_counts([season])),
        (
            "opportunity",
            lambda: nflreadpy.load_ff_opportunity([season], stat_type="weekly"),
        ),
    ):
        try:
            inputs[name] = loader().to_pandas()
        except Exception as error:  # optional feeds must not stop the run
            print(f"warning: {name} unavailable ({type(error).__name__}: {error})")
            inputs[name] = pd.DataFrame()
    return inputs


def _opportunity(frame: pd.DataFrame) -> pd.Series:
    carries = frame["carries"].fillna(0)
    targets = frame["targets"].fillna(0)
    attempts = frame["attempts"].fillna(0)
    out = pd.Series(np.nan, index=frame.index)
    for position, value in (
        ("QB", attempts + carries),
        ("RB", carries + targets),
        ("WR", targets),
        ("TE", targets),
    ):
        mask = frame["position"] == position
        out[mask] = value[mask]
    return out


def _latest_complete_week(stats: pd.DataFrame) -> int:
    """Latest regular-season week in which at least MIN_TEAMS_PLAYED teams played."""
    teams_by_week = stats.groupby("week")["team"].nunique()
    complete = teams_by_week[teams_by_week >= MIN_TEAMS_PLAYED]
    return int(complete.index.max() if len(complete) else teams_by_week.index.max())


def _round(value: Any, digits: int = 2) -> float | None:
    return None if value is None or pd.isna(value) else round(float(value), digits)


def _weekly_means(frame: pd.DataFrame, column: str, by: str = "player_id") -> pd.Series:
    return frame.groupby(by)[column].mean()


def build_signals(
    inputs: dict[str, pd.DataFrame], *, window: int = WINDOW_WEEKS
) -> tuple[int, list[dict[str, Any]]]:
    """(through_week, one record per candidate player), best opportunity first."""
    stats = inputs["stats"]
    stats = stats[
        stats["position"].isin(POSITIONS) & (stats["season_type"] == "REG")
    ].copy()
    through = _latest_complete_week(stats)
    stats = stats[stats["week"] <= through].copy()
    stats["opp"] = _opportunity(stats)
    recent = stats[stats["week"] > through - window]
    prior = stats[stats["week"] <= through - window]

    table = pd.DataFrame(
        {
            "recentGames": recent.groupby("player_id").size(),
            "recentOpp": _weekly_means(recent, "opp"),
            "recentPpr": _weekly_means(recent, "fantasy_points_ppr"),
            "recentTargetShare": _weekly_means(recent, "target_share"),
            "recentWopr": _weekly_means(recent, "wopr"),
            "priorOpp": _weekly_means(prior, "opp"),
            "seasonPpr": _weekly_means(stats, "fantasy_points_ppr"),
            "seasonGames": stats.groupby("player_id").size(),
        }
    )
    # Latest week's row, so a player who moved teams shows his current team.
    table = table.join(
        stats.sort_values("week")
        .drop_duplicates("player_id", keep="last")
        .set_index("player_id")[["player_display_name", "position", "team"]]
    )

    snaps = inputs.get("snaps", pd.DataFrame())
    if not snaps.empty:
        mapped = snaps.merge(
            inputs["players"][["pfr_id", "gsis_id"]].dropna(),
            left_on="pfr_player_id",
            right_on="pfr_id",
        ).rename(columns={"gsis_id": "player_id"})
        table["recentSnap"] = _weekly_means(
            mapped[mapped["week"] > through - window], "offense_pct"
        )
        table["priorSnap"] = _weekly_means(
            mapped[mapped["week"] <= through - window], "offense_pct"
        )

    expected = inputs.get("opportunity", pd.DataFrame())
    if not expected.empty:
        expected = expected[expected["week"] > through - window]
        table["recentXfp"] = _weekly_means(expected, "total_fantasy_points_exp")
        table["recentPprOpp"] = _weekly_means(expected, "total_fantasy_points")

    ids = (
        inputs["ids"]
        .dropna(subset=["gsis_id", "sleeper_id"])
        .drop_duplicates("gsis_id")
    )
    sleeper = ids.set_index("gsis_id")["sleeper_id"].map(lambda v: str(int(v)))
    table["sleeperId"] = sleeper.reindex(table.index)

    threshold = table["position"].map(MIN_RECENT_OPPORTUNITY)
    keep = (
        (table["recentGames"] >= MIN_WINDOW_GAMES)
        & (table["recentOpp"] >= threshold)
        & table["sleeperId"].notna()
    )
    table = table[keep].copy()

    value = table["recentXfp"] if "recentXfp" in table else table["recentPpr"]
    table["rankValue"] = value.fillna(table["recentPpr"])
    table["opportunityRank"] = (
        table.groupby("position")["rankValue"].rank(ascending=False, method="first")
    ).astype(int)

    records = [
        _record(player_id, row)
        for player_id, row in table.sort_values(
            ["position", "opportunityRank"]
        ).iterrows()
    ]
    return through, records


def _record(player_id: str, row: pd.Series) -> dict[str, Any]:
    def delta(recent: str, prior: str) -> float | None:
        if recent not in row or prior not in row:
            return None
        return _round(row[recent] - row[prior])

    record: dict[str, Any] = {
        "playerId": player_id,
        "sleeperId": row["sleeperId"],
        "name": row["player_display_name"],
        "position": row["position"],
        "team": row["team"],
        "seasonGames": int(row["seasonGames"]),
        "recentGames": int(row["recentGames"]),
        "opportunityRank": int(row["opportunityRank"]),
        "recentOpportunityPerGame": _round(row["recentOpp"]),
        "priorOpportunityPerGame": _round(row["priorOpp"]),
        "opportunityDelta": delta("recentOpp", "priorOpp"),
        "recentPprPerGame": _round(row["recentPpr"]),
        "seasonPprPerGame": _round(row["seasonPpr"]),
        "recentTargetShare": _round(row["recentTargetShare"], 3),
        "recentWopr": _round(row["recentWopr"], 3),
        "recentSnapShare": _round(row.get("recentSnap"), 3),
        "priorSnapShare": _round(row.get("priorSnap"), 3),
        "snapShareDelta": delta("recentSnap", "priorSnap"),
        "recentExpectedPprPerGame": _round(row.get("recentXfp")),
    }
    if "recentXfp" in row and not pd.isna(row["recentXfp"]):
        record["pointsOverExpected"] = _round(row["recentPprOpp"] - row["recentXfp"])
    return {key: value for key, value in record.items() if value is not None}


def build_artifact(
    inputs: dict[str, pd.DataFrame], season: int, *, window: int = WINDOW_WEEKS
) -> dict[str, Any]:
    through, records = build_signals(inputs, window=window)
    return {
        "generatedAt": datetime.now(UTC).isoformat(),
        "source": SOURCE,
        "season": str(season),
        "throughWeek": through,
        "windowWeeks": window,
        "recordCount": len(records),
        "records": records,
    }
