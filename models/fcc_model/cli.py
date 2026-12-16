#!/usr/bin/env python3
"""CLI for the offline model (`uv run fcc`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fcc_model.artifact_schemas import validate_artifact
from fcc_model.config import SeasonModelConfig
from fcc_model.correlations import MIN_OBSERVATIONS, build_correlations
from fcc_model.fetch_fantasypros import run_fetch
from fcc_model.games_model import build_games_model_artifact
from fcc_model.ingest.pipeline_data import load_model_season_data
from fcc_model.ingest.run import run_check, run_import
from fcc_model.io import (
    load_historical_players,
    load_json_artifact,
    load_optional_json_artifact,
    load_production_scores,
    write_json_artifact,
)
from fcc_model.nflverse import build_implied_totals_artifact, load_games
from fcc_model.nflverse_ingest import (
    build_artifact as build_nflverse_artifact,
)
from fcc_model.nflverse_ingest import (
    compare_sources,
    fetch_player_stats,
)
from fcc_model.pipeline import run_build
from fcc_model.pipeline_stages import PipelineError
from fcc_model.profiles import build_team_profile_artifacts
from fcc_model.projections import build_point_projections_from_scores
from fcc_model.promote import promote_to_prod
from fcc_model.runbook import evaluate_build_gates, gates_summary
from fcc_model.scores import build_scores_from_historical
from fcc_model.waiver_signals import build_artifact as build_waiver_artifact
from fcc_model.waiver_signals import fetch_inputs as fetch_waiver_inputs
from fcc_model.weights import build_production_weights_artifact


def _parse_seasons(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def _parse_optional_seasons(value: str | None) -> list[str] | None:
    if not value:
        return None
    return _parse_seasons(value)


def _config_from_args(args: argparse.Namespace) -> SeasonModelConfig:
    seasons = _parse_seasons(args.seasons)
    if not seasons:
        raise SystemExit("--seasons is required")
    target = args.season or seasons[-1]
    return SeasonModelConfig(
        seasons=seasons,
        target_season=target,
        scoring=getattr(args, "scoring", "standard"),
        fantasypros_source=getattr(args, "source", None),
    )


def cmd_fetch(args: argparse.Namespace) -> int:
    positions = _parse_optional_seasons(getattr(args, "positions", None))
    for path in run_fetch(
        season=args.season,
        positions=positions,
        start=getattr(args, "start", None),
        end=getattr(args, "end", None),
        scoring=getattr(args, "scoring", None),
    ):
        print(f"Wrote {path}")
    return 0


def cmd_fetch_games(args: argparse.Namespace) -> int:
    seasons = _parse_seasons(args.seasons)
    games = load_games(refresh=args.refresh)
    artifact = build_implied_totals_artifact(games, seasons)
    path = write_json_artifact("team_implied_totals.json", artifact)
    print(f"Wrote {path} ({len(artifact['records'])} team-seasons)")
    return 0


def cmd_fetch_nflverse(args: argparse.Namespace) -> int:
    seasons = [int(season) for season in _parse_seasons(args.seasons)]
    artifact = build_nflverse_artifact(fetch_player_stats(seasons), seasons)
    path = write_json_artifact("historical_player_seasons_nflverse.json", artifact)
    print(f"Wrote {path} ({artifact['recordCount']} player-seasons)")
    if args.compare:
        fantasypros = load_json_artifact("historical_player_seasons.json")["records"]
        table = compare_sources(artifact["records"], fantasypros)
        print(table.to_string(index=False))
    return 0


def cmd_waiver_signals(args: argparse.Namespace) -> int:
    artifact = build_waiver_artifact(fetch_waiver_inputs(args.season), args.season)
    if args.out:
        validate_artifact("waiver_signals.json", artifact)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(f"{json.dumps(artifact, indent=2)}\n", encoding="utf-8")
        path = str(out)
    else:
        path = write_json_artifact("waiver_signals.json", artifact)
    print(
        f"Wrote {path} ({artifact['recordCount']} players, "
        f"through week {artifact['throughWeek']})"
    )
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    seasons = _parse_seasons(args.seasons) if args.seasons else None
    return run_check(source_arg=getattr(args, "source", None), seasons=seasons)


def cmd_import(args: argparse.Namespace) -> int:
    seasons = _parse_seasons(args.seasons) if args.seasons else None
    return run_import(
        source_arg=getattr(args, "source", None),
        seasons=seasons,
        force=args.force,
    )


def cmd_profiles(args: argparse.Namespace) -> int:
    seasons = _parse_optional_seasons(getattr(args, "seasons", None))
    data = load_model_season_data(
        source_arg=getattr(args, "source", None), seasons=seasons
    )
    print(f"Source: {data['root']}  ({data['origin']})\n")
    for error in data["errors"]:
        print(
            f"  ERROR {error['season']} {error['id']}: {error['message']}",
            file=sys.stderr,
        )
    if data["errorCount"] > 0:
        print(
            f"\n{data['errorCount']} validation error(s). Run `fcc check` for detail.",
            file=sys.stderr,
        )
        return 1

    oline_blob, dline_blob = build_team_profile_artifacts(
        seasons=data["seasons"],
        players=data["players"],
        advanced=data["advanced"],
        imported_at=data["importedAt"],
    )
    for season in data["seasons"]:
        season_oline = [p for p in oline_blob["profiles"] if p["season"] == season]
        season_dline = [p for p in dline_blob["profiles"] if p["season"] == season]
        best = next((p for p in season_oline if p.get("rank") == 1), None)
        top_rush = next((p for p in season_dline if p.get("rank") == 1), None)
        best_label = (
            f"{best['team']} {best['normalizedScore']}" if best else "none rankable"
        )
        top_rush_label = (
            f"{top_rush['team']} {top_rush['normalizedScore']}"
            if top_rush
            else "none rankable"
        )
        print(
            f"{season}: {len(season_oline)} O-lines (best {best_label}), "
            f"{len(season_dline)} D-lines (best {top_rush_label})"
        )
        if len(season_oline) != 32:
            print(f"  warn {season}: expected 32 O-lines", file=sys.stderr)
        if len(season_dline) != 32:
            print(f"  warn {season}: expected 32 D-lines", file=sys.stderr)

    oline_path = write_json_artifact("team_oline_profiles.json", oline_blob)
    dline_path = write_json_artifact("team_dline_profiles.json", dline_blob)
    print(f"\nWrote {oline_path}")
    print(f"Wrote {dline_path}")
    return 0


def _describe_relationship(name: str, result: dict) -> str:
    trust = "trusted" if result.get("trusted") else "untrusted"
    return (
        f"  {name:<22} n={result['n']:>4}  r={result['r']:>6}  r²={result['r2']:>5}  "
        f"{trust}  cv +{result['validation']['cvImprovement']}%"
    )


def cmd_correlations(args: argparse.Namespace) -> int:
    seasons = _parse_optional_seasons(getattr(args, "seasons", None))
    data = load_model_season_data(
        source_arg=getattr(args, "source", None), seasons=seasons
    )
    print(f"Source: {data['root']}  ({data['origin']})\n")
    for error in data["errors"]:
        print(
            f"  ERROR {error['season']} {error['id']}: {error['message']}",
            file=sys.stderr,
        )
    if data["errorCount"] > 0:
        print(
            f"\n{data['errorCount']} validation error(s). Run `fcc check` for detail.",
            file=sys.stderr,
        )
        return 1

    try:
        scores_artifact = load_json_artifact("player_production_scores.json")
    except FileNotFoundError:
        print(
            "Missing player_production_scores.json — "
            "run `fcc scores` for this season window first.",
            file=sys.stderr,
        )
        return 1

    missing = [
        s for s in data["seasons"] if s not in (scores_artifact.get("seasons") or [])
    ]
    if missing:
        print(
            f"player_production_scores.json is missing seasons: {', '.join(missing)}. "
            f"Re-run `fcc scores --seasons {','.join(data['seasons'])}`.",
            file=sys.stderr,
        )
        return 1

    scores = [
        row
        for row in scores_artifact.get("scores") or []
        if row.get("season") in data["seasons"]
    ]
    result = build_correlations(
        seasons=data["seasons"],
        advanced=data["advanced"],
        imported_at=data["importedAt"],
        scores=scores,
    )
    for name, rel in result["relationships"].items():
        print(_describe_relationship(name, rel))
    print("\nDerived weights:")
    for position, position_weights in result["weights"].items():
        print(f"  {position:<3} {position_weights}")

    path = write_json_artifact(
        "correlations.json",
        {
            "generatedAt": data["importedAt"],
            "seasons": data["seasons"],
            "minObservations": MIN_OBSERVATIONS,
            **result,
        },
    )
    print(f"\nWrote {path}")
    return 0


def cmd_scores(args: argparse.Namespace) -> int:
    config = _config_from_args(args)
    players_df, _ = load_historical_players()
    blob = build_scores_from_historical(
        players_df, config.seasons, scoring=config.scoring
    )
    path = write_json_artifact("player_production_scores.json", blob)
    print(f"Wrote {path} ({blob['scoredCount']} scored)")
    return 0


def cmd_weights(args: argparse.Namespace) -> int:
    config = _config_from_args(args)
    players_df, hist = load_historical_players()
    blob = build_production_weights_artifact(
        players_df, config.seasons, generated_at=hist.get("generatedAt")
    )
    path = write_json_artifact("production_weight_validation.json", blob)
    print(f"Wrote {path}")
    return 0


def cmd_projections(args: argparse.Namespace) -> int:
    config = _config_from_args(args)
    scores_df, meta = load_production_scores()
    games_model = load_optional_json_artifact("games_model.json")
    if games_model is None:
        print("No games_model.json (run `fcc games-model`): assuming 17 games.")
    blob = build_point_projections_from_scores(
        scores_df,
        config.seasons,
        generated_at=meta.get("generatedAt"),
        games_model=games_model,
    )
    path = write_json_artifact("point_projections.json", blob)
    print(f"Wrote {path}")
    return 0


def cmd_games_model(_args: argparse.Namespace) -> int:
    artifact = build_games_model_artifact()
    path = write_json_artifact("games_model.json", artifact)
    for position, fit in artifact["positions"].items():
        print(
            f"{position}: n={fit['n']} games MAE {fit['cvMaeGames']} "
            f"vs {fit['cvMaeFullSeason']} flat 17, trusted={fit['trusted']}"
        )
    print(f"Wrote {path}")
    return 0


def cmd_promote(args: argparse.Namespace) -> int:
    config = _config_from_args(args)
    _, scores_blob = load_production_scores()
    projections = load_json_artifact("point_projections.json")
    result = promote_to_prod(
        scores_artifact=scores_blob,
        projections_artifact=projections,
        season=config.target_season,
        refresh_sleeper=args.refresh_sleeper,
    )
    print(
        f"Promoted season {config.target_season}: "
        f"rankings={len(result['rankings'])} "
        f"matched={result['matched']} unmatched={result['unmatched']}"
    )
    print(result["paths"])
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    config = _config_from_args(args)
    try:
        result = run_build(
            config,
            scoring=config.scoring,
            skip_import=args.skip_import,
            force_import=args.force_import,
            precheck=args.precheck,
            promote=args.promote,
            refresh_sleeper=args.refresh_sleeper,
        )
    except PipelineError as error:
        print(error, file=sys.stderr)
        return 1

    for stage in result["stages"]:
        if stage.skipped:
            print(f"{stage.name}: skipped")
            continue
        summary = ", ".join(stage.paths) if stage.paths else "(none)"
        extra = " ".join(f"{k}={v}" for k, v in stage.meta.items())
        print(f"{stage.name}: {summary}" + (f" ({extra})" if extra else ""))

    print(f"\nWrote {result['manifest_path']}")
    if result["export"]:
        ex = result["export"]
        print(
            f"Promote: matched={ex.matched} ambiguous={ex.ambiguous} "
            f"unmatched={ex.unmatched}"
        )

    print("\nGates:")
    print(gates_summary(result["gates"]))
    if not all(g.passed for g in result["gates"]):
        print("Build wrote artifacts but one or more gates failed.", file=sys.stderr)
        return 1
    return 0


def cmd_gates(args: argparse.Namespace) -> int:
    config = _config_from_args(args)
    try:
        results = evaluate_build_gates(config)
    except FileNotFoundError as error:
        print(error, file=sys.stderr)
        return 1
    print(gates_summary(results))
    return 0 if all(g.passed for g in results) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fcc",
        description="Fantasy command center offline model (Python)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch", help="FantasyPros API snapshots → data/raw/")
    p_fetch.add_argument("--season", required=True, help="Season year, e.g. 2025")
    p_fetch.add_argument(
        "--positions",
        help="Comma-separated (default QB,RB,WR,TE,K,DST)",
    )
    p_fetch.add_argument("--start", help="player-points week start")
    p_fetch.add_argument("--end", help="player-points week end")
    p_fetch.add_argument("--scoring", help="consensus-rankings scoring param")
    p_fetch.set_defaults(func=cmd_fetch)

    p_games = sub.add_parser(
        "fetch-games",
        help="nflverse game lines → data/model/team_implied_totals.json (#41)",
    )
    p_games.add_argument("--seasons", required=True, help="Comma-separated")
    p_games.add_argument(
        "--refresh", action="store_true", help="Re-download the games.csv cache"
    )
    p_games.set_defaults(func=cmd_fetch_games)

    p_games_model = sub.add_parser(
        "games-model",
        help="nflverse games played → data/model/games_model.json (expected games)",
    )
    p_games_model.set_defaults(func=cmd_games_model)

    p_nfl = sub.add_parser(
        "fetch-nflverse",
        help="nflverse QB/RB/WR/TE season stats → side artifact (nflverse suffix)",
    )
    p_nfl.add_argument("--seasons", required=True, help="Comma-separated")
    p_nfl.add_argument(
        "--compare",
        action="store_true",
        help="Compare against the imported FantasyPros seasons",
    )
    p_nfl.set_defaults(func=cmd_fetch_nflverse)

    p_waiver = sub.add_parser(
        "waiver-signals",
        help="Weekly nflverse usage trends for the Film Room waiver view",
    )
    p_waiver.add_argument("--season", type=int, required=True)
    p_waiver.add_argument(
        "--out", help="Write here instead of data/model (for the site build)"
    )
    p_waiver.set_defaults(func=cmd_waiver_signals)

    p_check = sub.add_parser("check", help="Validate FantasyPros CSVs before import")
    p_check.add_argument(
        "--seasons", help="Comma-separated (default: all under source)"
    )
    p_check.add_argument(
        "--source", help="FantasyPros data root (FANTASYPROS_DATA_DIR)"
    )
    p_check.set_defaults(func=cmd_check)

    p_import = sub.add_parser(
        "import", help="historical_player_seasons.json + manifest"
    )
    p_import.add_argument(
        "--seasons", help="Comma-separated (default: all under source)"
    )
    p_import.add_argument("--source", help="FantasyPros data root")
    p_import.add_argument(
        "--force", action="store_true", help="Import despite validation errors"
    )
    p_import.set_defaults(func=cmd_import)

    p_profiles = sub.add_parser(
        "profiles", help="team O-line / D-line profile artifacts"
    )
    p_profiles.add_argument(
        "--seasons", help="Comma-separated (default: imported seasons)"
    )
    p_profiles.add_argument("--source", help="FantasyPros data root")
    p_profiles.set_defaults(func=cmd_profiles)

    p_corr = sub.add_parser("correlations", help="Line ↔ player correlations + weights")
    p_corr.add_argument("--seasons", help="Comma-separated (default: imported seasons)")
    p_corr.add_argument("--source", help="FantasyPros data root")
    p_corr.set_defaults(func=cmd_correlations)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--seasons", required=True, help="Comma-separated, e.g. 2021,2022,2025"
        )
        p.add_argument("--season", help="Target season (default: last in --seasons)")
        p.add_argument("--source", help="FantasyPros data root (FANTASYPROS_DATA_DIR)")

    p_scores = sub.add_parser("scores", help="Build player_production_scores.json")
    add_common(p_scores)
    p_scores.add_argument(
        "--scoring", default="standard", choices=["standard", "half_ppr", "ppr"]
    )
    p_scores.set_defaults(func=cmd_scores)

    p_weights = sub.add_parser(
        "weights", help="Build production_weight_validation.json"
    )
    add_common(p_weights)
    p_weights.set_defaults(func=cmd_weights)

    p_proj = sub.add_parser("projections", help="Build point_projections.json")
    add_common(p_proj)
    p_proj.set_defaults(func=cmd_projections)

    p_prom = sub.add_parser("promote", help="Write src/data/generated/*.ts")
    add_common(p_prom)
    p_prom.add_argument("--refresh-sleeper", action="store_true")
    p_prom.set_defaults(func=cmd_promote)

    p_gates = sub.add_parser(
        "gates", help="Check artifacts on disk against the promotion gates"
    )
    add_common(p_gates)
    p_gates.set_defaults(func=cmd_gates)

    p_build = sub.add_parser(
        "build",
        help=(
            "import → profiles → scores → correlations → weights → projections "
            "→ [promote]"
        ),
    )
    add_common(p_build)
    p_build.add_argument(
        "--scoring", default="standard", choices=["standard", "half_ppr", "ppr"]
    )
    p_build.add_argument(
        "--promote", action="store_true", help="Write src/data/generated/*.ts"
    )
    p_build.add_argument("--refresh-sleeper", action="store_true")
    p_build.add_argument(
        "--skip-import",
        action="store_true",
        help="Use existing ingest JSON under data/model/",
    )
    p_build.add_argument(
        "--force-import",
        action="store_true",
        help="Import despite validation errors",
    )
    p_build.add_argument(
        "--precheck",
        action="store_true",
        help="Run fcc check before import",
    )
    p_build.set_defaults(func=cmd_build)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
