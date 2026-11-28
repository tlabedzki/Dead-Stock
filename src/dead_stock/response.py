"""
How demand answers a price cut: price elasticity by category, from the shop's own history.

Every product's daily sales on days it had stock are modelled as Poisson:

    units = days × exp(product level + category-month level - elasticity of the category × log list price)

The product level absorbs how popular a product is, the category-month level absorbs season and growth, so the
elasticity comes only from changes of a product's own price: the shop's markdowns and its regular price changes.
Fixed effects of this kind (Poisson pseudo-maximum likelihood, PPML) have closed-form updates, so the fit takes a
second on 2,000 products and four years.

A day that ended with no stock left is censored: customers wanted at least what was sold, maybe more. Dropping such
days would bias the elasticity down (deep markdowns sell out most), so the fit uses EM: it replaces the units of a
sold-out day by their expected value given that demand was at least the units sold, and fits again.

Small categories give noisy estimates. A bootstrap over products gives each estimate a standard error, and the
estimates are shrunk towards the average of all categories in proportion to their noise (empirical Bayes).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

BOOTSTRAP = 60
SEED = 42


@dataclass
class Cells:
    """Days of the history grouped into cells of one product, month and list price (sold-out days alone)."""

    y: np.ndarray  # units sold
    n: np.ndarray  # days
    x: np.ndarray  # log list price, centred on the product's mean
    censored: np.ndarray
    product: np.ndarray  # index of the product
    category: np.ndarray  # index of the category
    period: np.ndarray  # index of the category and month
    categories: list[str]
    product_ids: np.ndarray


def cells(panel: pd.DataFrame, categories: pd.Series, end: pd.Timestamp | None = None) -> Cells:
    """Group the in-stock days of the daily history (up to end) into the cells the fit works on."""
    days = panel[panel["in_stock"] & panel["list_price_gross"].notna()]
    if end is not None:
        days = days[days["day"] <= end]
    days = days.assign(
        censored=(days["stock_end"] == 0) & (days["sold"] > 0),
        month=days["day"].dt.year * 12 + days["day"].dt.month,
        category=days["product_id"].map(categories),
        log_price=np.log(days["list_price_gross"].to_numpy()),
    )
    days["cell"] = np.where(days["censored"], np.arange(len(days)), -1)
    grouped = days.groupby(["product_id", "category", "month", "log_price", "cell"], observed=True).agg(
        y=("sold", "sum"), n=("sold", "size"), censored=("censored", "first")).reset_index()
    names = sorted(grouped["category"].unique())
    product, product_ids = pd.factorize(grouped["product_id"])
    x = grouped["log_price"].to_numpy()
    x = x - pd.Series(x).groupby(product).transform("mean").to_numpy()
    return Cells(
        y=grouped["y"].to_numpy(float), n=grouped["n"].to_numpy(float), x=x,
        censored=grouped["censored"].to_numpy(bool), product=product,
        category=grouped["category"].map({c: i for i, c in enumerate(names)}).to_numpy(),
        period=pd.factorize(grouped["category"] + "|" + grouped["month"].astype(str))[0],
        categories=names, product_ids=np.asarray(product_ids),
    )


def fit_cells(c: Cells, weights: np.ndarray | None = None, iterations: int = 300) -> np.ndarray:
    """
    Elasticity of every category (PPML with product and category-month effects, EM for sold-out days).

    weights (optional): how many times each product counts (the bootstrap draws products with replacement).
    """
    w = np.ones(len(c.y)) if weights is None else weights[c.product]
    k = len(c.categories)
    e = np.ones(k)
    level = np.zeros(c.product.max() + 1)
    season = np.zeros(c.period.max() + 1)
    y = c.y.copy()
    s = c.y[c.censored]  # units sold on the sold-out days: demand was at least this
    for _ in range(iterations):
        for _ in range(3):
            level = np.log(np.maximum(np.bincount(c.product, w * y, minlength=len(level)), 1e-12)
                           / np.maximum(np.bincount(c.product, w * c.n * np.exp(season[c.period] - e[c.category] * c.x),
                                                    minlength=len(level)), 1e-300))
            season = np.log(np.maximum(np.bincount(c.period, w * y, minlength=len(season)), 1e-12)
                            / np.maximum(np.bincount(c.period, w * c.n * np.exp(level[c.product] - e[c.category] * c.x),
                                                     minlength=len(season)), 1e-300))
        mu = c.n * np.exp(level[c.product] + season[c.period] - e[c.category] * c.x)
        m = mu[c.censored]
        # E[Y | Y >= s] for Poisson(m) = m × P(Y >= s - 1) / P(Y >= s)
        y = c.y.copy()
        y[c.censored] = m * stats.poisson.sf(s - 2, m) / np.maximum(stats.poisson.sf(s - 1, m), 1e-300)
        gradient = np.bincount(c.category, w * (y - mu) * -c.x, minlength=k)
        hessian = np.bincount(c.category, w * mu * c.x * c.x, minlength=k)
        step = gradient / np.maximum(hessian, 1e-9)
        e = e + step
        if np.abs(step).max() < 1e-6:
            break
    return e


@dataclass
class Elasticity:
    """Elasticity by category: the raw estimate, its bootstrap standard error and the shrunk value the model uses."""

    table: pd.DataFrame  # index category: raw, se, value, low, high, markdowns
    average: float

    def of(self, category: str) -> float:
        return float(self.table["value"].get(category, self.average))

    def uplift(self, category: str, price_ratio) -> np.ndarray:
        """Demand at price_ratio of the regular price against demand at the regular price."""
        return np.asarray(price_ratio, dtype=float) ** -self.of(category)


def shrink(raw: pd.Series, se: pd.Series) -> tuple[pd.Series, float]:
    """Empirical Bayes: pull each estimate towards the precision-weighted average by its share of noise."""
    precision = 1 / se.clip(lower=1e-6) ** 2
    average = float((raw * precision).sum() / precision.sum())
    spread = max(float(raw.var(ddof=1) - (se ** 2).mean()), 0.0)
    keep = spread / (spread + se ** 2) if spread > 0 else se * 0
    return average + keep * (raw - average), average


def fit(panel: pd.DataFrame, categories: pd.Series, markdowns: pd.DataFrame, end: pd.Timestamp | None = None,
        bootstrap: int = BOOTSTRAP) -> Elasticity:
    """Fit the elasticity of every category on the history up to end."""
    c = cells(panel, categories, end)
    raw = fit_cells(c)
    generator = np.random.default_rng(SEED)
    products = c.product.max() + 1
    draws = np.array([fit_cells(c, np.bincount(generator.integers(0, products, products), minlength=products)
                                .astype(float), iterations=60) for _ in range(bootstrap)])
    raw = pd.Series(raw, index=c.categories)
    se = pd.Series(draws.std(axis=0, ddof=1), index=c.categories)
    value, average = shrink(raw, se)
    shown = markdowns if end is None else markdowns[markdowns["start_date"] <= end]
    count = shown["product_id"].map(categories).value_counts().reindex(c.categories, fill_value=0)
    table = pd.DataFrame({"raw": raw, "se": se, "value": value, "low": value - 1.96 * se,
                          "high": value + 1.96 * se, "markdowns": count})
    return Elasticity(table=table, average=average)
