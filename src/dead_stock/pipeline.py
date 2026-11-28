"""
The whole run for one shop: history, elasticity, calibration, backtest and today's decisions.

1. The daily history of every product (history.daily).
2. Calibration: the model predicts the shop's markdowns of the year before the last one; the ratio of what they
   really brought to the prediction corrects the demand of slow products (they are marked down after a slow spell,
   so their recent sales understate what they sell later).
3. Backtest on the markdowns of the last year with that calibration (backtest.run).
4. Today's decisions on the last day: the elasticity fitted on all history, every slow or dead product, its
   decision, cash in HORIZON days and reason.
5. With truth: the elasticity against Data-Generator's true elasticity, and the decisions valued on the truth.
"""
from __future__ import annotations

import json
import pickle
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from dead_stock import backtest, cash, data, history, response

MIN_MARKDOWNS = 30  # categories the elasticity check covers


@dataclass
class Result:
    seed: int
    day: pd.Timestamp
    elasticity: pd.DataFrame
    calibration: float
    calibration_backtest: pd.DataFrame
    backtest: pd.DataFrame
    decisions: pd.DataFrame
    shop: cash.Shop

    def numbers(self) -> dict:
        """The headline numbers (what --check judges)."""
        out = {"seed": self.seed, "day": str(self.day.date()), "calibration": round(self.calibration, 4)}
        summary = backtest.summary(self.backtest)
        out.update({key: round(value, 4) if isinstance(value, float) else value for key, value in summary.items()})
        if "true" in self.elasticity:
            covered = self.elasticity[self.elasticity["markdowns"] >= MIN_MARKDOWNS]
            out["elasticity_max_error"] = round(float((covered["value"] - covered["true"]).abs().max()), 4)
            out["elasticity_mean_abs_error"] = round(float((covered["value"] - covered["true"]).abs().mean()), 4)
            out["elasticity_in_interval"] = int(((covered["true"] >= covered["low"])
                                                 & (covered["true"] <= covered["high"])).sum())
            out["elasticity_categories"] = len(covered)
        counts = self.decisions["decision"].value_counts()
        out["slow_products"] = len(self.decisions)
        for name in ("markdown", "wait", "outlet"):
            out[f"decisions_{name}"] = int(counts.get(name, 0))
        out["stock_value_slow"] = round(float((self.decisions["stock"] * self.decisions["cost_net"]).sum()), 2)
        out["cash_90_days"] = round(float(self.decisions["cash"].sum()), 2)
        out["cash_90_days_wait"] = round(float(self.decisions["cash_wait"].sum()), 2)
        return out


def run(seed: int = data.REPORT_SEED, evaluate: bool = True, tables: dict | None = None,
        truth: dict | None = None, holding_cost_rate: float | None = None) -> Result:
    tables = tables or data.load(seed)
    truth = (truth or data.load(seed, truth=True)) if evaluate else None
    if holding_cost_rate is None:
        holding_cost_rate = data.shop_settings(seed)["holding_cost_rate"]
    panel = history.daily(tables)
    categories = tables["product_data"].set_index("product_id")["category"]
    day = panel["day"].max()
    year = day.year

    earlier = backtest.run(panel, tables, truth, holding_cost_rate, year - 1)
    calibration = float(earlier["actual_sales"].sum() / earlier["predicted_sales"].sum())
    last_year = backtest.run(panel, tables, truth, holding_cost_rate, year, calibration=calibration)

    elasticity = response.fit(panel, categories, tables["markdown_data"])
    lines = cash.line_cash(tables["order_data"], tables["return_data"])
    shop = cash.Shop(end=day, realisation=cash.realisation(lines, categories, day),
                     outlet_rate=cash.outlet_rate(tables["outlet_data"], tables["product_data"], day, 0.3),
                     holding_cost_rate=holding_cost_rate, season=cash.season_index(panel, categories, day),
                     calibration=calibration, growth=cash.growth(panel, categories, day))
    state = cash.snapshot(panel, tables, elasticity, shop, categories)
    state["status"] = cash.classify(state)
    slow = state[state["status"] != ""].reset_index(drop=True)
    decisions = cash.decide(slow, elasticity, shop)
    decisions = decisions.sort_values(["decision", "cash"], ascending=[True, False]).reset_index(drop=True)

    table = elasticity.table.copy()
    if truth is not None:
        true = truth["markdown_data"].assign(category=lambda m: m["product_id"].map(categories))
        table["true"] = true.groupby("category")["true_elasticity"].first()
    return Result(seed=seed, day=day, elasticity=table, calibration=calibration, calibration_backtest=earlier,
                  backtest=last_year, decisions=decisions, shop=shop)


def cache_path(seed: int) -> Path:
    return data.ROOT / "output" / f"result-seed-{seed}.pkl"


def source_commit(seed: int) -> str:
    return json.loads((data.seed_dir(seed) / "source.json").read_text(encoding="utf-8"))["commit"]


def save(result: Result) -> Path:
    """Keep a run for the app and the README scripts, with the Data-Generator commit it was made from."""
    path = cache_path(result.seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps({"commit": source_commit(result.seed), "result": result}))
    return path


def cached(seed: int = data.REPORT_SEED) -> Result:
    """The saved run of a seed when it was made from the same data, else a new run (saved)."""
    path = cache_path(seed)
    if path.exists():
        saved = pickle.loads(path.read_bytes())
        if saved["commit"] == source_commit(seed):
            return saved["result"]
    result = run(seed)
    save(result)
    return result
