"""Season load integration tests (ported from load.test.mjs)."""

from __future__ import annotations

from pathlib import Path

import pytest

from fcc_model.ingest.load import NoSeasonsError, load_season_data
from fcc_model.ingest.schema import file_name_for, reports

SEASON = "2025"


def _filler_row(report: dict, rank: int) -> str:
    width = len(report["versions"][0]["header"])
    cells = ["0"] * width
    cells[0] = str(rank)
    if report["kind"] == "advanced":
        cells[1] = f"Player {rank}   BUF"
    else:
        cells[1] = f"Player {rank} (BUF)"
    columns = report["versions"][0]["columns"]
    if "games" in columns:
        cells[columns["games"]] = "17"
    if "fantasyPoints" in columns:
        cells[columns["fantasyPoints"]] = "100.0"
    if "fantasyPointsPerGame" in columns:
        cells[columns["fantasyPointsPerGame"]] = "5.9"
    if report["kind"] == "advanced":
        return ",".join(cells)
    return ",".join(f'"{cell}"' for cell in cells)


def _write_report(root: Path, report: dict, *, row_count: int | None = None) -> None:
    season_dir = root / SEASON
    season_dir.mkdir(parents=True, exist_ok=True)
    header_cells = report["versions"][0]["header"]
    count = row_count or report["rows"]["min"]
    rows = [_filler_row(report, i + 1) for i in range(count)]
    if report["kind"] == "advanced":
        header = ",".join(header_cells)
        contents = header + "\r\n" + "\r\n".join(rows) + "\r\n"
    else:
        contents = (
            ",".join(f'"{c}"' for c in header_cells)
            + "\r\n"
            + "\r\n".join(rows)
            + "\r\n"
        )
    (season_dir / file_name_for(report)).write_text(contents, encoding="utf-8")


def _write_all_reports(root: Path, *, skip: set[str] | None = None) -> None:
    for report in reports():
        if skip and report["id"] in skip:
            continue
        _write_report(root, report)


@pytest.fixture
def temp_source(tmp_path: Path) -> Path:
    return tmp_path


def test_parses_when_every_report_present(temp_source: Path):
    _write_all_reports(temp_source)
    data = load_season_data(source_arg=str(temp_source))
    assert data["errorCount"] == 0
    assert data["seasons"] == [SEASON]
    assert len(data["players"]) > 0
    assert len(data["advanced"]) > 0


def test_optional_missing_advanced_wr(temp_source: Path):
    _write_all_reports(temp_source, skip={"advanced-wr"})
    data = load_season_data(source_arg=str(temp_source))
    assert data["errorCount"] == 0
    wr_rows = [
        r for r in data["advanced"] if r["season"] == SEASON and r["position"] == "WR"
    ]
    assert wr_rows == []


def test_every_advanced_report_is_optional(temp_source: Path):
    _write_all_reports(
        temp_source,
        skip={"advanced-qb", "advanced-rb", "advanced-wr", "advanced-te"},
    )
    data = load_season_data(source_arg=str(temp_source))
    assert data["errorCount"] == 0
    assert data["advanced"] == []
    assert len(data["players"]) > 0


def test_required_missing_records_error(temp_source: Path):
    _write_all_reports(temp_source, skip={"statistics-qb"})
    data = load_season_data(source_arg=str(temp_source))
    assert data["errorCount"] == 1
    assert data["errors"][0]["id"] == "statistics-qb"


def test_no_seasons_error(temp_source: Path):
    _write_all_reports(temp_source)
    with pytest.raises(NoSeasonsError):
        load_season_data(source_arg=str(temp_source), seasons=["2099"])


def test_imported_at_stamp(temp_source: Path):
    _write_all_reports(temp_source)
    data = load_season_data(source_arg=str(temp_source), imported_at="FIXED")
    assert all(p["source"]["importedAt"] == "FIXED" for p in data["players"])
