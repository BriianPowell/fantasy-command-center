"""Position tiers from natural breaks in projected points.

The cohort's old `tier` column is just `positionRank // 12`, so a tier can split two
players who are a hair apart. These tiers instead cut where the projected points drop
the most: sort a position's players, take the biggest gaps, and start a new tier at
each one. Players in the same tier are close in value; a new tier means a real step
down.

Only the draftable pool of each position is tiered. Everyone below it falls into one
last "depth" tier, so the breaks are not driven by the long flat tail.
"""

from __future__ import annotations

from itertools import pairwise

import pandas as pd

POOL_SIZE = {"QB": 24, "RB": 48, "WR": 60, "TE": 24}
DEFAULT_POOL = 36
MAX_TIERS = 8
MIN_TIER_SIZE = 2
POINTS_COLUMN = "sortPoints"


def tier_breaks(
    points: list[float], *, max_tiers: int = MAX_TIERS, min_size: int = MIN_TIER_SIZE
) -> list[int]:
    """Indexes where a new tier starts, for points sorted high to low.

    Takes the largest gaps first and skips any cut that would leave a tier smaller
    than `min_size`, so a lone outlier does not become a tier by itself.
    """
    gaps = sorted(
        ((points[i - 1] - points[i], i) for i in range(1, len(points))),
        key=lambda gap: (-gap[0], gap[1]),
    )
    cuts: list[int] = []
    for gap, index in gaps:
        if len(cuts) >= max_tiers - 1 or gap <= 0:
            break
        edges = [0, *sorted([*cuts, index]), len(points)]
        if min(b - a for a, b in pairwise(edges)) >= min_size:
            cuts.append(index)
    return sorted(cuts)


def assign_tiers(
    cohort: pd.DataFrame,
    *,
    max_tiers: int = MAX_TIERS,
    min_size: int = MIN_TIER_SIZE,
    pool_size: dict[str, int] | None = None,
) -> pd.DataFrame:
    """Add `projectionTier` (1 = best) and `positionPoolRank` per position."""
    pools = {**POOL_SIZE, **(pool_size or {})}
    out = cohort.copy()
    out["projectionTier"] = pd.NA
    out["positionPoolRank"] = pd.NA

    for position, group in out.groupby("position"):
        ordered = group.sort_values(
            [POINTS_COLUMN, "playerName"], ascending=[False, True]
        )
        pool = ordered.head(pools.get(str(position), DEFAULT_POOL))
        breaks = tier_breaks(
            pool[POINTS_COLUMN].tolist(), max_tiers=max_tiers, min_size=min_size
        )
        tiers = [1 + sum(1 for b in breaks if b <= i) for i in range(len(pool))]
        out.loc[pool.index, "projectionTier"] = tiers
        out.loc[ordered.index, "positionPoolRank"] = range(1, len(ordered) + 1)
        depth = ordered.index.difference(pool.index)
        out.loc[depth, "projectionTier"] = (max(tiers) + 1) if tiers else 1

    out["projectionTier"] = out["projectionTier"].astype(int)
    out["positionPoolRank"] = out["positionPoolRank"].astype(int)
    return out


def tier_table(tiered: pd.DataFrame, position: str) -> pd.DataFrame:
    """One row per tier: size, point range, and the players in it."""
    group = tiered[tiered["position"] == position]
    rows = []
    for tier, part in group.groupby("projectionTier"):
        part = part.sort_values(POINTS_COLUMN, ascending=False)
        rows.append(
            {
                "tier": int(tier),
                "n": len(part),
                "high": float(part[POINTS_COLUMN].max()),
                "low": float(part[POINTS_COLUMN].min()),
                "players": ", ".join(part["playerName"].head(8))
                + (" ..." if len(part) > 8 else ""),
            }
        )
    return pd.DataFrame(rows)
