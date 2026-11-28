from fcc_model.stats import linear_regression, quantile


def test_linear_regression_recovers_line():
    xs = [1.0, 2.0, 3.0, 4.0, 5.0]
    ys = [3.0 * x + 7.0 for x in xs]
    fit = linear_regression(xs, ys)
    assert abs(fit.slope - 3.0) < 1e-9
    assert abs(fit.intercept - 7.0) < 1e-9
    assert fit.r2 > 0.999


def test_quantile_median():
    assert quantile([1.0, 3.0, 5.0], 0.5) == 3.0