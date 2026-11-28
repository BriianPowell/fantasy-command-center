"""Bivariate stats for the offline model."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class LinearFit:
    intercept: float
    slope: float
    n: int
    r: float
    r2: float


def naive_sum(values) -> float:
    """Left-to-right float add, like JS reduce. Python 3.12+ sum() is compensated and can differ in the last bit."""
    total = 0.0
    for value in values:
        total += value
    return total


def mean(values: list[float]) -> float:
    return naive_sum(values) / len(values) if values else 0.0


def mean_absolute_error(actual: list[float], predicted: list[float]) -> float:
    n = min(len(actual), len(predicted))
    if n == 0:
        return 0.0
    return naive_sum(abs(actual[i] - predicted[i]) for i in range(n)) / n


def pearson(xs: list[float], ys: list[float]) -> float:
    n = min(len(xs), len(ys))
    if n < 2:
        return 0.0
    mean_x = mean(xs[:n])
    mean_y = mean(ys[:n])
    cov = var_x = var_y = 0.0
    for i in range(n):
        dx = xs[i] - mean_x
        dy = ys[i] - mean_y
        cov += dx * dy
        var_x += dx * dx
        var_y += dy * dy
    denom = (var_x * var_y) ** 0.5
    return 0.0 if denom == 0 else cov / denom


def linear_regression(xs: list[float], ys: list[float]) -> LinearFit:
    n = min(len(xs), len(ys))
    r = pearson(xs, ys)
    if n < 2:
        return LinearFit(intercept=0.0, slope=0.0, n=n, r=0.0, r2=0.0)
    mean_x = mean(xs[:n])
    mean_y = mean(ys[:n])
    cov = var_x = 0.0
    for i in range(n):
        cov += (xs[i] - mean_x) * (ys[i] - mean_y)
        var_x += (xs[i] - mean_x) ** 2
    slope = 0.0 if var_x == 0 else cov / var_x
    intercept = mean_y - slope * mean_x
    return LinearFit(
        intercept=intercept,
        slope=slope,
        n=n,
        r=r,
        r2=r * r,
    )


def quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    position = q * (len(sorted_vals) - 1)
    lower = int(position)
    upper = min(lower + 1, len(sorted_vals) - 1)
    if lower == upper:
        return sorted_vals[lower]
    weight = position - lower
    return sorted_vals[lower] * (1 - weight) + sorted_vals[upper] * weight


def fmt_num(value: float | int) -> str:
    """JS-style number text: 617.0 -> 617, 22.69 -> 22.69."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def js_round(value: float) -> int:
    """JS Math.round: halves round toward +infinity (Python's round() is half-to-even)."""
    return math.floor(value + 0.5)


def round1(value: float, decimals: int = 1) -> float:
    factor = 10**decimals
    return js_round(value * factor) / factor


def inverted_percentile_scores(values: list[float]) -> list[float]:
    return [100.0 - score for score in percentile_scores(values)]


def rnd(value: float, ndigits: int = 1) -> float:
    factor = 10**ndigits
    return js_round(value * factor) / factor


def percentile_scores(values: list[float]) -> list[float]:
    n = len(values)
    if n == 0:
        return []
    if n == 1:
        return [50.0]
    order = sorted(enumerate(values), key=lambda item: item[1])
    scores = [0.0] * n
    start = 0
    while start < n:
        end = start
        while end + 1 < n and order[end + 1][1] == order[start][1]:
            end += 1
        mark = ((start + end) / 2 / (n - 1)) * 100
        for i in range(start, end + 1):
            scores[order[i][0]] = mark
        start = end + 1
    return scores


def ranks_descending(values: list[float]) -> list[int]:
    order = sorted(enumerate(values), key=lambda item: item[1], reverse=True)
    ranks = [0] * len(values)
    start = 0
    while start < len(order):
        end = start
        while (
            end + 1 < len(order) and order[end + 1][1] == order[start][1]
        ):
            end += 1
        rank = start + 1
        for i in range(start, end + 1):
            ranks[order[i][0]] = rank
        start = end + 1
    return ranks