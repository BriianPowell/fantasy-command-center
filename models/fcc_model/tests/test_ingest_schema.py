"""Column contract tests (ported from schema.test.mjs)."""

from fcc_model.ingest.schema import file_name_for, get_report, match_header, reports


def _current_header(report_id: str) -> list[str]:
    report = get_report(report_id)
    return list(report["versions"][-1]["header"])


def test_statistics_file_name():
    assert file_name_for(get_report("statistics-qb")) == (
        "FantasyPros_Fantasy_Football_Statistics_QB.csv"
    )


def test_advanced_file_name():
    assert file_name_for(get_report("advanced-rb")) == (
        "FantasyPros_Fantasy_Football_Advanced_Stats_Report_RB.csv"
    )


def test_dst_filename_and_position():
    report = get_report("statistics-dst")
    assert "_DST.csv" in file_name_for(report)
    assert report["position"] == "DEF"


def test_every_report_matches_its_header():
    for report in reports():
        result = match_header(report, _current_header(report["id"]))
        assert result["matched"], report["id"]


def test_detects_inserted_column():
    header = _current_header("statistics-qb")
    header.insert(5, "NEW")
    result = match_header(get_report("statistics-qb"), header)
    assert not result["matched"]
    assert result["actualColumnCount"] == result["expectedColumnCount"] + 1
    assert "column 5" in result["detail"]


def test_named_columns_point_at_real_header_slots():
    for report in reports():
        for version in report["versions"]:
            for name, index in version["columns"].items():
                assert version["header"][index], f"{report['id']} {name} @ {index}"
