"""Port of models/ingest/fantasypros/csv.test.mjs."""

from fcc_model.ingest.csv import (
    parse_csv_line,
    parse_csv_rows,
    parse_player_field,
    to_number,
)


def test_parse_csv_line_quoted():
    assert parse_csv_line('"1","Josh Allen (BUF)","319"') == [
        "1",
        "Josh Allen (BUF)",
        "319",
    ]


def test_parse_csv_line_unquoted():
    assert parse_csv_line("1,Josh Allen   BUF,17") == ["1", "Josh Allen   BUF", "17"]


def test_parse_csv_rows_drops_trailing_empty():
    contents = '"Rank","Player"\r\n"1","Josh Allen (BUF)"\r\n""\r\n""\r\n'
    assert parse_csv_rows(contents) == [["Rank", "Player"], ["1", "Josh Allen (BUF)"]]


def test_parse_player_field_statistics_layout():
    assert parse_player_field("Josh Allen (BUF)") == {
        "name": "Josh Allen",
        "team": "BUF",
    }


def test_to_number_strips_percent_and_commas():
    assert to_number("99.9%") == 99.9
    assert to_number("1,234.5") == 1234.5
    assert to_number("-") is None
