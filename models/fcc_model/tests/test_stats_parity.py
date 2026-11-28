from fcc_model.stats import (
    fmt_num,
    js_round,
    linear_regression,
    naive_sum,
    quantile,
    rnd,
)


def test_linear_regression_recovers_line():
    xs = [1.0, 2.0, 3.0, 4.0, 5.0]
    ys = [3.0 * x + 7.0 for x in xs]
    fit = linear_regression(xs, ys)
    assert abs(fit.slope - 3.0) < 1e-9
    assert abs(fit.intercept - 7.0) < 1e-9
    assert fit.r2 > 0.999


def test_quantile_median():
    assert quantile([1.0, 3.0, 5.0], 0.5) == 3.0


def test_js_round_half_up():
    assert js_round(0.5) == 1
    assert js_round(2.5) == 3
    assert rnd(0.25, 1) == 0.3


def test_naive_sum_is_left_to_right():
    values = [0.1] * 10
    total = 0.0
    for v in values:
        total += v
    assert naive_sum(values) == total


def test_fmt_num_strips_integral_float():
    assert fmt_num(617.0) == "617"
    assert fmt_num(22.69) == "22.69"
