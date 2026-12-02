"""Notebook charts for where players land in the model."""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd


def plot_position_ladder(
    cohort: pd.DataFrame, position: str, *, top_n: int = 25
) -> plt.Figure:
    sub = cohort[cohort["position"] == position].copy()
    sub = sub.sort_values("positionRank", na_position="last").head(top_n)
    if sub.empty:
        fig, ax = plt.subplots(figsize=(8, 3))
        ax.set_title(f"{position}: no players")
        return fig

    fig, ax = plt.subplots(figsize=(10, max(4, top_n * 0.22)))
    y = range(len(sub))
    labels = [
        f"{row.positionRank or '—'}  {row.playerName} ({row.team})"
        for row in sub.itertuples()
    ]
    ax.barh(list(y), sub["productionScore"], color="C0", alpha=0.85)
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("productionScore")
    ax.set_title(f"{position} position ranks (top {len(sub)})")
    fig.tight_layout()
    return fig


def plot_model_landscape(cohort: pd.DataFrame) -> plt.Figure:
    skill = cohort[cohort["position"].isin(["QB", "RB", "WR", "TE"])].copy()
    fig, ax = plt.subplots(figsize=(9, 6))
    colors = {"QB": "C0", "RB": "C1", "WR": "C2", "TE": "C3"}
    for pos, group in skill.groupby("position"):
        ax.scatter(
            group["productionScore"],
            group["projectedPoints"],
            label=pos,
            alpha=0.45,
            s=28,
            c=colors.get(pos, "C4"),
        )
    ax.set_xlabel("productionScore")
    ax.set_ylabel("projectedPoints (season)")
    ax.set_title("Model landscape: score vs projected points")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_global_rank_strip(cohort: pd.DataFrame, *, top_n: int = 40) -> plt.Figure:
    sub = cohort.sort_values("modelRank").head(top_n)
    fig, ax = plt.subplots(figsize=(10, max(4, top_n * 0.2)))
    y = range(len(sub))
    labels = [
        f"#{int(row.modelRank)} {row.playerName} ({row.position})"
        for row in sub.itertuples()
    ]
    ax.barh(list(y), sub["sortPoints"], color="C2", alpha=0.85)
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("sortPoints (projected season)")
    ax.set_title(f"Global model order (top {len(sub)})")
    fig.tight_layout()
    return fig


def plot_tier_ladder(
    tiered: pd.DataFrame, position: str, *, top_n: int = 30
) -> plt.Figure:
    """Projected points per player, colored by tier, so the steps are visible."""
    sub = tiered[tiered["position"] == position].sort_values("positionPoolRank")
    sub = sub.head(top_n)
    if sub.empty:
        fig, ax = plt.subplots(figsize=(8, 3))
        ax.set_title(f"{position}: no players")
        return fig

    fig, ax = plt.subplots(figsize=(10, max(4, len(sub) * 0.24)))
    colors = plt.get_cmap("tab10")
    y = list(range(len(sub)))
    ax.barh(
        y,
        sub["sortPoints"],
        color=[colors((int(t) - 1) % 10) for t in sub["projectionTier"]],
    )
    ax.set_yticks(y)
    ax.set_yticklabels(
        [
            f"T{row.projectionTier}  {row.playerName} ({row.team})"
            for row in sub.itertuples()
        ],
        fontsize=8,
    )
    ax.invert_yaxis()
    ax.set_xlabel("projected points")
    ax.set_title(f"{position} tiers (top {len(sub)})")
    fig.tight_layout()
    return fig
