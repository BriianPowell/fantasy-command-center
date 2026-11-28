import pytest

from fcc_model.ingest.parse import parse_advanced_rows, parse_statistics_rows
from fcc_model.row_schemas import IngestRowError

QB_COLUMNS = {
    "passingYards": 2,
    "games": 3,
    "fantasyPoints": 4,
    "fantasyPointsPerGame": 5,
}


def _stats(rows, **overrides):
    return parse_statistics_rows(
        rows=rows,
        columns=QB_COLUMNS,
        position="QB",
        season="2025",
        version="v1",
        imported_at="2026-01-01T00:00:00Z",
        **overrides,
    )


HEADER = ["Rank", "Player", "YDS", "G", "FPTS", "FPTS/G"]


def test_valid_statistics_row_parses_and_keeps_source_stamp():
    records = _stats([HEADER, ["1", "Josh Allen (BUF)", "4000", "17", "340", "20"]])
    assert records[0]["playerName"] == "Josh Allen"
    assert records[0]["team"] == "BUF"
    assert records[0]["source"]["version"] == "statistics-csv/v1"


def test_negative_games_is_rejected_with_row_context():
    with pytest.raises(IngestRowError, match=r"2025 QB row 2.*Josh Allen"):
        _stats([HEADER, ["1", "Josh Allen (BUF)", "4000", "-3", "340", "20"]])


def test_non_core_statistics_columns_land_in_stats():
    records = parse_statistics_rows(
        rows=[HEADER, ["1", "Josh Allen (BUF)", "4000", "17", "340", "20"]],
        columns={**QB_COLUMNS, "sacks": 2},
        position="QB",
        season="2025",
        version="v1",
        imported_at="t",
    )
    assert records[0]["stats"] == {"sacks": 4000.0}


def test_unmapped_advanced_column_is_rejected():
    with pytest.raises(IngestRowError):
        parse_advanced_rows(
            rows=[["Rank", "Player", "G"], ["1", "Josh Allen   BUF", "17"]],
            columns={"games": 2, "mysteryStat": 2},
            position="QB",
            season="2025",
        )


def test_valid_advanced_row_parses():
    rows = [
        ["Rank", "Player", "G", "ATT"],
        ["1", "Josh Allen   BUF", "17", "570"],
    ]
    records = parse_advanced_rows(
        rows=rows,
        columns={"games": 2, "passAttempts": 3},
        position="QB",
        season="2025",
    )
    assert records == [
        {
            "playerName": "Josh Allen",
            "team": "BUF",
            "position": "QB",
            "season": "2025",
            "games": 17.0,
            "passAttempts": 570.0,
        }
    ]


def test_bad_season_is_rejected():
    with pytest.raises(IngestRowError):
        parse_advanced_rows(
            rows=[["Rank", "Player", "G"], ["1", "Josh Allen   BUF", "17"]],
            columns={"games": 2},
            position="QB",
            season="25",
        )
