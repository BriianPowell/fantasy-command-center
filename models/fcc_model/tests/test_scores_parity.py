"""Compare Python scores to on-disk artifact (optional local golden run)."""

import json
import os

import pytest

from fcc_model.io import load_historical_players
from fcc_model.paths import DATA_MODEL
from fcc_model.scores import build_scores_from_historical

GOLDEN = DATA_MODEL / "player_production_scores.json"
RUN_PARITY = os.environ.get("FCC_SCORES_PARITY") == "1"


@pytest.mark.skipif(
    not RUN_PARITY, reason="Set FCC_SCORES_PARITY=1 with data/model present"
)
@pytest.mark.skipif(
    not GOLDEN.is_file(), reason="Missing player_production_scores.json"
)
def test_scores_match_existing_artifact():
    players_df, _ = load_historical_players()
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    seasons = golden["seasons"]
    scoring = "standard"
    if (
        "ppr" in golden.get("scoring", "").lower()
        and "half" not in golden["scoring"].lower()
    ):
        scoring = "ppr"
    elif "half" in golden.get("scoring", "").lower():
        scoring = "half_ppr"

    rebuilt = build_scores_from_historical(players_df, seasons, scoring=scoring)
    golden_by_key = {
        (r["season"], r["position"], r["playerName"]): r
        for r in golden["scores"]
        if r.get("qualified")
    }
    rebuilt_by_key = {
        (r["season"], r["position"], r["playerName"]): r
        for r in rebuilt["scores"]
        if r.get("qualified")
    }
    assert len(rebuilt_by_key) == len(golden_by_key)

    mismatches = 0
    for key, row in golden_by_key.items():
        other = rebuilt_by_key.get(key)
        assert other is not None, key
        if abs((row["productionScore"] or 0) - (other["productionScore"] or 0)) > 0.05:
            mismatches += 1
    assert mismatches == 0, f"{mismatches} productionScore mismatches (tolerance 0.05)"
