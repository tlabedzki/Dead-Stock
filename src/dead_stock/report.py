"""Numbers and chart titles shared by the app, the README charts and the animated demo (one source for each)."""
from __future__ import annotations

import math

import pandas as pd

from dead_stock import backtest, cash

MIN_MARKDOWNS = 30  # categories the elasticity check covers (pipeline.MIN_MARKDOWNS)
DECISION_LABELS = {"markdown": "Markdown", "wait": "Wait", "outlet": "Outlet now"}
STATUS_LABELS = {"dead": "no sale in 90 days", "slow": "180+ days of stock"}


def compact(value: float, digits: int = 2) -> str:
    """1.23 M, 45.6 k, 812."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "–"
    size = abs(value)
    if size >= 1e6:
        return f"{value / 1e6:.{digits}f} M"
    if size >= 1e3:
        return f"{value / 1e3:.{max(digits - 1, 0)}f} k"
    return f"{value:,.0f}"


def percent(value: float, digits: int = 1, sign: bool = False) -> str:
    return (f"{value:+.{digits}%}" if sign else f"{value:.{digits}%}").replace("-", "−")


def kpis(result) -> dict:
    """The headline numbers of one run."""
    d = result.decisions
    s = backtest.summary(result.backtest)
    k = {
        "day": result.day,
        "slow_products": len(d),
        "dead_products": int((d["status"] == "dead").sum()),
        "stock_units": float(d["stock"].sum()),
        "stock_value": float((d["stock"] * d["cost_net"]).sum()),
        "cash": float(d["cash"].sum()),
        "cash_wait": float(d["cash_wait"].sum()),
        "markdown": int((d["decision"] == "markdown").sum()),
        "wait": int((d["decision"] == "wait").sum()),
        "outlet": int((d["decision"] == "outlet").sum()),
        "backtest_markdowns": s["markdowns"],
        "predicted_sales": s["predicted_sales"],
        "actual_sales": s["actual_sales"],
        "prediction_ratio": s["prediction_ratio"],
        "calibration": result.calibration,
    }
    k["cash_gain"] = k["cash"] - k["cash_wait"]
    for key in ("cash_model", "cash_shop", "cash_nothing", "gain_vs_nothing", "shop_vs_nothing"):
        if key in s:
            k[key] = s[key]
    if "true" in result.elasticity:
        table = result.elasticity[result.elasticity["markdowns"] >= MIN_MARKDOWNS]
        k["elasticity_in_interval"] = int(((table["true"] >= table["low"]) & (table["true"] <= table["high"])).sum())
        k["elasticity_categories"] = len(table)
        k["elasticity_max_error"] = float((table["value"] - table["true"]).abs().max())
    return k


def decision_rows(result, product_names: pd.Series, decision: str | None = None) -> pd.DataFrame:
    """The decision list for the table: biggest gain over waiting first."""
    d = result.decisions.copy()
    d["product_name"] = d["product_id"].map(product_names).fillna(d["product_id"].astype(str))
    d["gain"] = d["cash"] - d["cash_wait"]
    if decision:
        d = d[d["decision"] == decision]
    return d.sort_values(["gain", "cash"], ascending=False).reset_index(drop=True)


def backtest_title(k: dict) -> tuple[str, str]:
    if "gain_vs_nothing" not in k:
        return ("2024 markdowns, replayed", "Cash of the shop's markdowns, predicted against actual.")
    return (f"The shop's markdowns by eye cost {percent(-k['shop_vs_nothing'], 1)} of the cash; the model keeps it",
            f"Cash of the {k['backtest_markdowns']:,} markdowns the shop started in 2024, valued on the truth of "
            "Data-Generator: sales, the outlet for the rest, minus holding. PLN without VAT.")


def prediction_title(bt: pd.DataFrame) -> tuple[str, str]:
    ratio = bt["predicted_sales"].sum() / bt["actual_sales"].sum()
    return (f"The model predicts {percent(ratio, 0)} of the cash the markdowns brought",
            "Sales cash of the shop's markdowns by month of their start, 2024: predicted from the day before (line) "
            "and actual (bars). PLN without VAT.")


def curve_title(row) -> tuple[str, str]:
    if row["decision"] == "markdown":
        head = f"{row['depth']:.0%} off brings the most: {cash.pln(row['cash'])} in {cash.HORIZON} days"
    elif row["decision"] == "outlet":
        head = f"The outlet now beats every price: {cash.pln(row['cash_outlet_now'])}"
    else:
        head = f"Waiting brings the most: {cash.pln(row['cash_wait'])} in {cash.HORIZON} days"
    return (head, "Cash in 90 days by markdown depth: sales, the outlet for the rest, minus holding (line); the "
                  "outlet today (dashed). PLN without VAT.")


def elasticity_title(table: pd.DataFrame) -> tuple[str, str]:
    top = table["value"].idxmax()
    sub = "Estimated elasticity with its 95% interval"
    if "true" in table:
        checked = table[table["markdowns"] >= MIN_MARKDOWNS]
        inside = int(((checked["true"] >= checked["low"]) & (checked["true"] <= checked["high"])).sum())
        sub += (f"; the copper mark is Data-Generator's truth, inside the interval in {inside} of the {len(checked)} "
                f"categories with {MIN_MARKDOWNS}+ markdowns")
    return (f"{top} answers a price cut the most: {table.loc[top, 'value']:.2f}",
            sub + ". 1.2 means 10% off sells about 13% more.")
