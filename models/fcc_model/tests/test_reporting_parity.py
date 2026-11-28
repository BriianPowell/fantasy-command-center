from fcc_model.reporting import evaluate_fit_recompute


def test_fit_parity_within_tolerance():
    py = {
        "positions": {
            "QB": {"fit": {"intercept": 10.0, "slope": 0.09}},
        }
    }
    node = {
        "positions": {
            "QB": {"fit": {"intercept": 10.01, "slope": 0.09}},
        }
    }
    results = evaluate_fit_recompute(py, node, positions=("QB",), max_fit_delta=0.02)
    assert results[0].passed

    loose = evaluate_fit_recompute(py, node, positions=("QB",), max_fit_delta=0.001)
    assert not loose[0].passed
