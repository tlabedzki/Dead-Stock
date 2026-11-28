"""
Backtest on the shop's own markdowns of a year.

The model reviews the shop once a month: on the last day of the month before, it fits the elasticity and the demand
of every product on the history up to that day. For every markdown the shop started in the month it then predicts,
with the stock and price of the day before the markdown, the sales cash of that markdown at the shop's depth over
the same days. The prediction is set against the cash the markdown really brought (order lines of those days, with
discounts, cancellations and returns).

The decisions are judged with the truth of Data-Generator. The demand of those days at the regular price is the
demand customers showed (sold units plus the lost demand of the empty shelf) divided by the markdown's true uplift;
at any other depth it is that times the uplift of the true elasticity. So every option, the model's choice, the
shop's depth "by eye" and doing nothing, is valued on the same days, the same stock and the same customers: sales
cash, plus what the outlet pays for the units left at the end, minus the cost of holding the stock.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from dead_stock import cash, response

BOOTSTRAP = 20


def review_day(year: int, month: int) -> pd.Timestamp:
    return pd.Timestamp(year, month, 1) - pd.Timedelta(days=1)


def monthly_models(panel, categories, markdowns, year: int, bootstrap: int = BOOTSTRAP) -> dict:
    """One elasticity fit per month of the year, on the history up to the month's review day."""
    return {month: response.fit(panel, categories, markdowns, end=review_day(year, month), bootstrap=bootstrap)
            for month in range(1, 13)}


def run(panel: pd.DataFrame, tables: dict[str, pd.DataFrame], truth: dict[str, pd.DataFrame] | None,
        holding_cost_rate: float, year: int, models: dict | None = None, calibration: float = 1.0) -> pd.DataFrame:
    """
    One row per markdown the shop started in year: predicted and actual sales cash and, with truth, the total cash
    of the model's choice, the shop's depth, doing nothing and the outlet now.
    """
    categories = tables["product_data"].set_index("product_id")["category"]
    markdowns = tables["markdown_data"]
    models = models or monthly_models(panel, categories, markdowns, year)
    lines = cash.line_cash(tables["order_data"], tables["return_data"])
    lines_of = {p: g for p, g in lines.groupby("product_id", sort=False)}
    last_day = panel["day"].max()
    events = markdowns[markdowns["start_date"].dt.year == year].copy()
    events["end"] = events["end_date"].fillna(last_day)
    if truth is not None:
        events = events.join(truth["markdown_data"].set_index("markdown_id")[["true_elasticity", "true_uplift"]],
                             on="markdown_id")
        lost = truth["lost_demand_data"].groupby(["product_id", "order_date"])["quantity"].sum()
        lost_of = {p: g.droplevel(0) for p, g in lost.groupby(level=0)}
    stock_before = panel.set_index(["product_id", "day"])["stock_end"]

    rows = []
    for month, group in events.groupby(events["start_date"].dt.month):
        elasticity = models[month]
        end = review_day(year, month)
        shop = cash.Shop(end=end, realisation=cash.realisation(lines, categories, end),
                         outlet_rate=cash.outlet_rate(tables["outlet_data"], tables["product_data"], end, 0.3),
                         holding_cost_rate=holding_cost_rate, season=cash.season_index(panel, categories, end),
                         calibration=calibration, growth=cash.growth(panel, categories, end))
        state = cash.snapshot(panel, tables, elasticity, shop, categories, live_only=False).set_index("product_id")
        group = group[group["product_id"].isin(state.index)]
        if group.empty:
            continue
        frame = state.loc[group["product_id"]].reset_index()
        frame["stock"] = [float(stock_before.get((p, s - pd.Timedelta(days=1)), 0))
                          for p, s in zip(group["product_id"], group["start_date"], strict=True)]
        frame["regular_price_gross"] = group["regular_price_gross"].to_numpy()
        days = ((group["end"] - group["start_date"]).dt.days + 1).to_numpy()
        depth = (1 - group["markdown_price_gross"] / group["regular_price_gross"]).to_numpy()
        demand_model = np.array([
            state.loc[p, "rate"] * shop.season.loc[c].reindex(pd.date_range(s, e).month).sum()
            for p, c, s, e in zip(group["product_id"], frame["category"], group["start_date"], group["end"],
                                  strict=True)])
        e_model = frame["category"].map(elasticity.of).to_numpy()
        predicted = cash.option_cash(frame, shop, depth, demand_model, e_model, days)
        decision = cash.choose(frame, shop, demand_model, e_model, days)

        actual = []
        shown = []
        for p, s, e in zip(group["product_id"], group["start_date"], group["end"], strict=True):
            mine = lines_of.get(p, lines.iloc[:0])
            mine = mine[(mine["order_date"] >= s) & (mine["order_date"] <= e)]
            actual.append(mine["cash"].sum())
            if truth is not None:
                shown.append(mine["quantity"].sum() + (lost_of[p].loc[s:e].sum() if p in lost_of else 0))
        result = pd.DataFrame({
            "markdown_id": group["markdown_id"].to_numpy(), "product_id": group["product_id"].to_numpy(),
            "category": frame["category"].to_numpy(), "reason": group["reason"].to_numpy(),
            "start_date": group["start_date"].to_numpy(), "days": days, "stock": frame["stock"].to_numpy(),
            "shop_depth": depth, "predicted_sales": predicted["sales"], "actual_sales": np.asarray(actual),
            "model_decision": decision["decision"], "model_depth": decision["depth"],
            "demand_model": demand_model, "e_model": e_model,
        })
        if truth is not None:
            demand_true = np.asarray(shown) / group["true_uplift"].to_numpy()
            e_true = group["true_elasticity"].to_numpy()
            outlet_now = frame["stock"].to_numpy() * shop.outlet_rate * frame["cost_net"].to_numpy()
            model_depth = np.nan_to_num(decision["depth"])
            result["cash_model"] = np.where(decision["decision"] == "outlet", outlet_now,
                                            cash.option_cash(frame, shop, model_depth, demand_true, e_true,
                                                             days)["cash"])
            result["cash_shop"] = cash.option_cash(frame, shop, depth, demand_true, e_true, days)["cash"]
            result["cash_nothing"] = cash.option_cash(frame, shop, 0.0, demand_true, e_true, days)["cash"]
            result["cash_outlet_now"] = outlet_now
            result["demand_true"] = demand_true
            result["e_true"] = e_true
        rows.append(result)
    return pd.concat(rows, ignore_index=True)


def summary(bt: pd.DataFrame) -> dict:
    """The backtest in a few numbers."""
    out = {"markdowns": len(bt), "predicted_sales": float(bt["predicted_sales"].sum()),
           "actual_sales": float(bt["actual_sales"].sum())}
    out["prediction_ratio"] = out["predicted_sales"] / out["actual_sales"]
    if "cash_model" in bt:
        for name in ("model", "shop", "nothing", "outlet_now"):
            out[f"cash_{name}"] = float(bt[f"cash_{name}"].sum())
        out["gain_vs_nothing"] = out["cash_model"] / out["cash_nothing"] - 1
        out["shop_vs_nothing"] = out["cash_shop"] / out["cash_nothing"] - 1
    return out
