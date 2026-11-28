"""Team O-line / D-line profiles from FantasyPros advanced + DST statistics."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .stats import (
    fmt_num,
    inverted_percentile_scores,
    mean,
    naive_sum,
    percentile_scores,
    ranks_descending,
    rnd,
)

OLINE_WEIGHTS = {"passProtection": 0.5, "runBlocking": 0.5}
DLINE_WEIGHTS = {"passRush": 0.65, "takeaways": 0.35}
MIN_DROPBACKS = 200
MIN_RUSH_ATTEMPTS = 150

TIERS = [
    (8, "elite"),
    (16, "above average"),
    (24, "below average"),
    (10**9, "poor"),
]


def _tier_for(rank: int) -> str:
    for max_rank, name in TIERS:
        if rank <= max_rank:
            return name
    return "poor"


def _group_by(
    records: list[dict[str, Any]], key: str
) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        value = record.get(key)
        if value:
            groups[value].append(record)
    return dict(groups)


def _sum(values) -> float:
    return naive_sum(values)


def _pass_protection_inputs(qb_rows: list[dict[str, Any]]) -> dict[str, Any]:
    attempts = _sum(float(row.get("passAttempts") or 0) for row in qb_rows)
    sacks = _sum(float(row.get("sacksTaken") or 0) for row in qb_rows)
    knockdowns = _sum(float(row.get("knockdowns") or 0) for row in qb_rows)
    hurries = _sum(float(row.get("hurries") or 0) for row in qb_rows)
    dropbacks = attempts + sacks
    pocket_times = [row["pocketTime"] for row in qb_rows if row.get("pocketTime")]
    return {
        "dropbacks": dropbacks,
        "pocketTime": rnd(mean(pocket_times), 2) if pocket_times else 0,
        "pressureRate": (
            0
            if dropbacks == 0
            else rnd((sacks + knockdowns + hurries) / dropbacks * 100, 2)
        ),
        "sackRate": 0 if dropbacks == 0 else rnd(sacks / dropbacks * 100, 2),
    }


def _run_blocking_inputs(rb_rows: list[dict[str, Any]]) -> dict[str, Any]:
    attempts = _sum(float(row.get("rushAttempts") or 0) for row in rb_rows)
    ybc = _sum(float(row.get("yardsBeforeContact") or 0) for row in rb_rows)
    yac = _sum(float(row.get("yardsAfterContact") or 0) for row in rb_rows)
    return {
        "rushAttempts": attempts,
        "yardsAfterContactPerAttempt": rnd(yac / attempts, 2) if attempts else 0,
        "yardsBeforeContactPerAttempt": rnd(ybc / attempts, 2) if attempts else 0,
    }


def _percentile_with_minimum(
    values: list[float], eligible: list[bool], *, invert: bool = False
) -> list[float | None]:
    pool = [values[i] for i, ok in enumerate(eligible) if ok]
    pool_scores = (
        inverted_percentile_scores(pool) if invert else percentile_scores(pool)
    )
    scores: list[float | None] = [None] * len(values)
    cursor = 0
    for i, ok in enumerate(eligible):
        if ok:
            scores[i] = pool_scores[cursor]
            cursor += 1
    return scores


def _blend_available(
    components: dict[str, float | None], weights: dict[str, float]
) -> float | None:
    available = [(k, w) for k, w in weights.items() if components.get(k) is not None]
    if not available:
        return None
    total_weight = naive_sum(w for _, w in available)
    return naive_sum(components[k] * (w / total_weight) for k, w in available)


def build_offensive_line_profiles(
    *,
    season: str,
    advanced: list[dict[str, Any]],
    imported_at: str,
) -> list[dict[str, Any]]:
    qbs_by_team = _group_by(
        [
            r
            for r in advanced
            if r.get("season") == season and r.get("position") == "QB"
        ],
        "team",
    )
    rbs_by_team = _group_by(
        [
            r
            for r in advanced
            if r.get("season") == season and r.get("position") == "RB"
        ],
        "team",
    )
    teams = sorted(set(qbs_by_team) | set(rbs_by_team))
    rows = [
        {
            "team": team,
            **_pass_protection_inputs(qbs_by_team.get(team, [])),
            **_run_blocking_inputs(rbs_by_team.get(team, [])),
        }
        for team in teams
    ]

    pass_eligible = [row["dropbacks"] >= MIN_DROPBACKS for row in rows]
    run_eligible = [row["rushAttempts"] >= MIN_RUSH_ATTEMPTS for row in rows]
    pass_protection = _percentile_with_minimum(
        [row["pressureRate"] for row in rows], pass_eligible, invert=True
    )
    run_blocking = _percentile_with_minimum(
        [row["yardsBeforeContactPerAttempt"] for row in rows], run_eligible
    )
    normalized = [
        _blend_available(
            {"passProtection": pass_protection[i], "runBlocking": run_blocking[i]},
            OLINE_WEIGHTS,
        )
        for i in range(len(rows))
    ]

    ranks: list[int | None] = [None] * len(rows)
    rankable = [i for i, score in enumerate(normalized) if score is not None]
    rankable_ranks = ranks_descending([normalized[i] for i in rankable])
    for position, i in enumerate(rankable):
        ranks[i] = rankable_ranks[position]

    profiles: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        notes = [
            (
                f"pass protection from {fmt_num(row['pressureRate'])}% pressure rate "
                f"on {fmt_num(row['dropbacks'])} dropbacks"
            ),
            (
                f"run blocking from {fmt_num(row['yardsBeforeContactPerAttempt'])} "
                "yards before contact per attempt"
            ),
        ]
        if not pass_eligible[i]:
            notes.append(
                "pass protection excluded from ranking: thin sample "
                f"({fmt_num(row['dropbacks'])} dropbacks)"
            )
        if not run_eligible[i]:
            notes.append(
                "run blocking excluded from ranking: thin sample "
                f"({fmt_num(row['rushAttempts'])} attempts)"
            )
        profiles.append(
            {
                "team": row["team"],
                "season": season,
                "normalizedScore": None
                if normalized[i] is None
                else rnd(normalized[i]),
                "passProtectionScore": (
                    None if pass_protection[i] is None else rnd(pass_protection[i])
                ),
                "runBlockingScore": (
                    None if run_blocking[i] is None else rnd(run_blocking[i])
                ),
                "rank": ranks[i],
                "tier": None if ranks[i] is None else _tier_for(ranks[i]),
                "inputs": row,
                "notes": notes,
                "source": {
                    "source": "fantasypros",
                    "importedAt": imported_at,
                    "version": "oline-proxy/v1",
                },
            }
        )
    return profiles


def build_defensive_line_profiles(
    *,
    season: str,
    players: list[dict[str, Any]],
    imported_at: str,
) -> list[dict[str, Any]]:
    defenses = [
        row
        for row in players
        if row.get("season") == season and row.get("position") == "DEF"
    ]
    rows = []
    for defense in defenses:
        stats = defense.get("stats") or {}
        rows.append(
            {
                "team": defense["team"],
                "sacks": stats.get("sacks", 0),
                "takeaways": (stats.get("interceptions", 0) or 0)
                + (stats.get("fumbleRecoveries", 0) or 0),
                "forcedFumbles": stats.get("forcedFumbles", 0),
            }
        )

    pass_rush = percentile_scores([float(row["sacks"]) for row in rows])
    takeaways = percentile_scores([float(row["takeaways"]) for row in rows])
    normalized = [
        pass_rush[i] * DLINE_WEIGHTS["passRush"]
        + takeaways[i] * DLINE_WEIGHTS["takeaways"]
        for i in range(len(rows))
    ]
    ranks = ranks_descending(normalized)

    return [
        {
            "team": row["team"],
            "season": season,
            "normalizedScore": rnd(normalized[i]),
            "passRushScore": rnd(pass_rush[i]),
            "rank": ranks[i],
            "tier": _tier_for(ranks[i]),
            "inputs": row,
            "notes": [
                (
                    f"pass rush from {fmt_num(row['sacks'])} sacks, "
                    f"takeaways from {fmt_num(row['takeaways'])} interceptions "
                    "+ fumble recoveries"
                ),
                (
                    "no run-defense score: the FantasyPros DST export carries no "
                    "yards-allowed columns"
                ),
            ],
            "source": {
                "source": "fantasypros",
                "importedAt": imported_at,
                "version": "dline-proxy/v1",
            },
        }
        for i, row in enumerate(rows)
    ]


def build_team_profile_artifacts(
    *,
    seasons: list[str],
    players: list[dict[str, Any]],
    advanced: list[dict[str, Any]],
    imported_at: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    oline: list[dict[str, Any]] = []
    dline: list[dict[str, Any]] = []
    for season in seasons:
        oline.extend(
            build_offensive_line_profiles(
                season=season, advanced=advanced, imported_at=imported_at
            )
        )
        dline.extend(
            build_defensive_line_profiles(
                season=season, players=players, imported_at=imported_at
            )
        )
    meta = {"generatedAt": imported_at, "seasons": seasons}
    oline_blob = {**meta, "weights": OLINE_WEIGHTS, "profiles": oline}
    dline_blob = {**meta, "weights": DLINE_WEIGHTS, "profiles": dline}
    return oline_blob, dline_blob
