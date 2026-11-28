"""CSV primitives for FantasyPros exports."""

from __future__ import annotations

import re


def parse_csv_line(line: str) -> list[str]:
    cells: list[str] = []
    current: list[str] = []
    in_quotes = False
    i = 0
    while i < len(line):
        char = line[i]
        if in_quotes:
            if char == '"':
                if i + 1 < len(line) and line[i + 1] == '"':
                    current.append('"')
                    i += 2
                    continue
                in_quotes = False
            else:
                current.append(char)
        elif char == '"':
            in_quotes = True
        elif char == ",":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(char)
        i += 1
    cells.append("".join(current).strip())
    return cells


def parse_csv_rows(contents: str) -> list[list[str]]:
    text = contents.removeprefix("\ufeff")
    rows = [parse_csv_line(line) for line in re.split(r"\r?\n", text)]
    return [cells for cells in rows if any(cell for cell in cells)]


def parse_player_field(raw: str) -> dict[str, str | None]:
    parenthesised = re.match(r"^(.*)\s\(([A-Z]{2,4})\)$", raw)
    if parenthesised:
        return {"name": parenthesised.group(1).strip(), "team": parenthesised.group(2)}

    spaced = re.match(r"^(.*?)\s{2,}([A-Z]{2,4})$", raw)
    if spaced:
        return {"name": spaced.group(1).strip(), "team": spaced.group(2)}

    return {"name": raw.strip(), "team": None}


def to_number(value: str | None) -> float | None:
    if value is None or value == "" or value == "-":
        return None
    num = float(value.replace("%", "").replace(",", ""))
    return num if num == num else None  # reject NaN
