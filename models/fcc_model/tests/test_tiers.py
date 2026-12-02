"""Tiers must break at the biggest drops and never leave tiny or empty tiers."""

from __future__ import annotations

import pandas as pd

from fcc_model.tiers import assign_tiers, tier_breaks, tier_table


def test_breaks_land_on_the_biggest_gaps():
    points = [300.0, 298.0, 296.0, 250.0, 248.0, 246.0, 200.0, 198.0]

    assert tier_breaks(points, max_tiers=3) == [3, 6]


def test_breaks_respect_max_tiers():
    points = [100.0, 90.0, 80.0, 70.0, 60.0, 50.0]

    assert len(tier_breaks(points, max_tiers=2, min_size=1)) == 1


def test_outlier_does_not_become_its_own_tier_when_min_size_is_two():
    points = [400.0, 300.0, 298.0, 296.0, 294.0]

    assert 1 not in tier_breaks(points, max_tiers=3, min_size=2)


def test_flat_points_make_one_tier():
    assert tier_breaks([10.0, 10.0, 10.0, 10.0]) == []


def _cohort() -> pd.DataFrame:
    rows = [
        {
            "position": position,
            "playerName": f"{position} {index:02d}",
            "sortPoints": base - index * 3 - 40 * (index >= 6) - 40 * (index >= 9),
        }
        for position, base in (("QB", 300.0), ("WR", 250.0))
        for index in range(30)
    ]
    return pd.DataFrame(rows)


def test_assign_tiers_orders_best_first_and_adds_depth_tier():
    tiered = assign_tiers(_cohort(), max_tiers=3, pool_size={"QB": 12, "WR": 12})

    qb = tiered[tiered["position"] == "QB"].sort_values("positionPoolRank")
    assert qb["projectionTier"].is_monotonic_increasing
    assert qb.iloc[0]["projectionTier"] == 1
    assert qb.iloc[-1]["projectionTier"] == 4
    assert (qb.iloc[:6]["projectionTier"] == 1).all()
    assert (qb.iloc[6:9]["projectionTier"] == 2).all()


def test_tier_table_summarises_each_tier():
    tiered = assign_tiers(_cohort(), max_tiers=3, pool_size={"QB": 12, "WR": 12})
    table = tier_table(tiered, "QB")

    assert table["n"].sum() == 30
    assert table["high"].is_monotonic_decreasing
