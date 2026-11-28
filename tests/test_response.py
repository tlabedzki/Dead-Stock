import numpy as np
import pandas as pd

from dead_stock import response


def test_sold_out_days_are_censored_cells(panel, categories):
    c = response.cells(panel, categories)
    assert c.censored.any()
    assert (c.n[c.censored] == 1).all()
    assert np.allclose(pd.Series(c.x).groupby(c.product).mean(), 0, atol=1e-9)


def test_fit_recovers_a_known_elasticity_on_the_cells(panel, categories):
    """Units drawn from the model itself with elasticity 1.5 give back about 1.5."""
    c = response.cells(panel, categories)
    generator = np.random.default_rng(1)
    level = generator.normal(-2, 1, c.product.max() + 1)
    mu = c.n * np.exp(level[c.product] - 1.5 * c.x)
    c.y = generator.poisson(mu).astype(float)
    c.censored = np.zeros_like(c.censored)
    assert np.allclose(response.fit_cells(c), 1.5, atol=0.15)


def test_shrink_pulls_noisy_estimates_towards_the_average():
    raw = pd.Series({"a": 1.0, "b": 1.2, "c": 3.0})
    se = pd.Series({"a": 0.05, "b": 0.05, "c": 1.0})
    value, average = response.shrink(raw, se)
    assert abs(value["a"] - 1.0) < 0.05
    assert abs(value["c"] - average) < abs(3.0 - average)


def test_fit_gives_an_interval_for_every_category(result):
    table = result.elasticity
    assert {"Toys", "Office"} <= set(table.index)
    assert (table["low"] < table["value"]).all() and (table["value"] < table["high"]).all()
    assert (table["se"] > 0).all()
    assert table["value"].between(0, 4).all()
