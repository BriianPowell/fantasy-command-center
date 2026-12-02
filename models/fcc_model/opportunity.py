"""Opportunity and efficiency metrics from the FantasyPros advanced reports (#39).

All inputs are columns already on disk. Team denominators come from the advanced
rows themselves:

- team air yards: sum of the team's quarterbacks' `airYards` (a receiver's share of
  what the offense threw downfield),
- team red-zone targets: sum of `redZoneTargets` over the team's WR, TE and RB rows.

A player who changed teams is listed once under one team by the vendor, so shares
are clipped to [0, 1] rather than trusted blindly.

WOPR is the standard weighted opportunity rating, `1.5 * target share + 0.7 * air
yards share`, with target share as a fraction.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

KEYS = ["playerName", "season", "position"]
WOPR_TARGET_WEIGHT = 1.5
WOPR_AIR_WEIGHT = 0.7
RECEIVER_POSITIONS = ("WR", "TE")
FEATURES = (
    "wopr",
    "air_share",
    "rz_share",
    "brk_rate",
    "air_per_att",
    "deep_rate",
    "rz_att_pg",
)


def _ratio(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    safe = denominator.where(denominator > 0)
    return numerator / safe


def opportunity_table(advanced: list[dict[str, Any]]) -> pd.DataFrame:
    """One row per player-season with the metrics that apply to the position."""
    frame = pd.DataFrame(advanced)
    for column in (
        "airYards",
        "redZoneTargets",
        "targetShare",
        "brokenTackles",
        "receptions",
        "rushAttempts",
        "passAttempts",
        "deepPasses20",
        "redZoneAttempts",
        "games",
    ):
        if column not in frame:
            frame[column] = np.nan
    frame = frame.drop_duplicates(KEYS).copy()

    team_air = (
        frame[frame["position"] == "QB"]
        .groupby(["team", "season"])["airYards"]
        .sum()
        .rename("team_air")
    )
    receivers = frame[frame["position"].isin([*RECEIVER_POSITIONS, "RB"])]
    team_rz = receivers.groupby(["team", "season"])["redZoneTargets"].sum()
    frame = frame.join(team_air, on=["team", "season"]).join(
        team_rz.rename("team_rz"), on=["team", "season"]
    )

    is_receiver = frame["position"].isin(RECEIVER_POSITIONS)
    is_rb = frame["position"] == "RB"
    is_qb = frame["position"] == "QB"

    out = frame[KEYS].copy()
    air_share = _ratio(frame["airYards"], frame["team_air"]).clip(0, 1)
    target_share = frame["targetShare"] / 100.0
    out["air_share"] = air_share.where(is_receiver)
    out["wopr"] = (
        WOPR_TARGET_WEIGHT * target_share + WOPR_AIR_WEIGHT * air_share
    ).where(is_receiver)
    out["rz_share"] = _ratio(frame["redZoneTargets"], frame["team_rz"]).clip(0, 1)
    out.loc[is_qb, "rz_share"] = np.nan
    out["brk_rate"] = np.where(
        is_rb,
        _ratio(frame["brokenTackles"], frame["rushAttempts"]),
        np.where(
            is_receiver, _ratio(frame["brokenTackles"], frame["receptions"]), np.nan
        ),
    )
    out["air_per_att"] = _ratio(frame["airYards"], frame["passAttempts"]).where(is_qb)
    out["deep_rate"] = _ratio(frame["deepPasses20"], frame["passAttempts"]).where(is_qb)
    out["rz_att_pg"] = _ratio(frame["redZoneAttempts"], frame["games"]).where(is_qb)
    return out.reset_index(drop=True)
