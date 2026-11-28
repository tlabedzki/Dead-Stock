"""
Cash: what an order line really brings, what a product would sell at a price, and the decision for each product.

Cash of an order line is its price after the line discount without VAT, nothing for cancelled or failed orders, minus
the refunds of its returns. The realisation rate of a category is that cash against the list price without VAT of
the units sold, so it carries discounts, cancellations and returns in one number.

A decision weighs, over HORIZON days: the cash from the units the stock can sell at a price, plus what the outlet
pays for the units left at the end, minus the cost of holding the stock until then. "Outlet now" sells everything
to the outlet today. The price grid runs from the regular price (wait) to 70% off.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

VAT = 1.23
HORIZON = 90
BASELINE_DAYS = 365
GRID = np.round(np.arange(0, 0.701, 0.05), 2)
MIN_GAIN = 0.10  # act (markdown or outlet) only for at least 10% more cash than waiting; tuned on seed 7
SLOW_COVER_DAYS = 180
DEAD_DAYS = 90
PAID = ("delivered", "returned")


def line_cash(order_data: pd.DataFrame, return_data: pd.DataFrame) -> pd.DataFrame:
    """Order lines with list_net (list price without VAT × units) and cash (what the shop keeps, without VAT)."""
    lines = order_data[["order_line_id", "order_date", "product_id", "quantity", "unit_price_gross", "discount_rate",
                        "order_status"]].copy()
    refunds = return_data[return_data["return_status"] == "refunded"].groupby("order_line_id")["refund_amount"].sum()
    gross = lines["quantity"] * lines["unit_price_gross"] * (1 - lines["discount_rate"])
    paid = lines["order_status"].isin(PAID)
    refunded = lines["order_line_id"].map(refunds).fillna(0.0)
    lines["cash"] = np.where(paid, (gross - refunded).clip(lower=0), 0.0) / VAT
    lines["list_net"] = lines["quantity"] * lines["unit_price_gross"] / VAT
    return lines


def realisation(lines: pd.DataFrame, categories: pd.Series, end: pd.Timestamp) -> pd.Series:
    """Cash / list value of the units sold, by category, over the BASELINE_DAYS up to end."""
    recent = lines[(lines["order_date"] <= end) & (lines["order_date"] > end - pd.Timedelta(days=BASELINE_DAYS))]
    by = recent.groupby(recent["product_id"].map(categories))[["cash", "list_net"]].sum()
    return by["cash"] / by["list_net"]


def outlet_rate(outlet_data: pd.DataFrame, products: pd.DataFrame, end: pd.Timestamp, default: float) -> float:
    """What the outlet paid per unit against the purchase price, in the outlet sales up to end."""
    past = outlet_data[outlet_data["sale_date"] <= end]
    if past.empty:
        return default
    cost = past["product_id"].map(products.set_index("product_id")["net_purchase_price"])
    return float(past["revenue_net"].sum() / (past["quantity"] * cost).sum())


def season_index(panel: pd.DataFrame, categories: pd.Series, end: pd.Timestamp) -> pd.DataFrame:
    """Units per in-stock product-day of each category by calendar month, against its average month."""
    days = panel.loc[panel["in_stock"] & (panel["day"] <= end), ["product_id", "day", "sold"]]
    rate = days.groupby([days["product_id"].map(categories), days["day"].dt.month])["sold"].mean().unstack()
    return rate.reindex(columns=range(1, 13)).div(rate.mean(axis=1), axis=0).fillna(1.0)


def growth(panel: pd.DataFrame, categories: pd.Series, end: pd.Timestamp) -> pd.Series:
    """Yearly growth of units per in-stock product-day by category: the last BASELINE_DAYS against the year before."""
    days = panel.loc[panel["in_stock"] & (panel["day"] <= end)
                     & (panel["day"] > end - pd.Timedelta(days=2 * BASELINE_DAYS)), ["product_id", "day", "sold"]]
    recent = days["day"] > end - pd.Timedelta(days=BASELINE_DAYS)
    rate = days.groupby([days["product_id"].map(categories), recent])["sold"].mean().unstack()
    if True not in rate or False not in rate:
        return pd.Series(1.0, index=rate.index)
    return (rate[True] / rate[False]).clip(0.5, 2.0).fillna(1.0)


def expected_sold(stock, demand):
    """E[min(stock, N)] for N ~ Poisson(demand): the units a stock sells when customers want demand on average."""
    stock = np.asarray(stock, dtype=float)
    demand = np.maximum(np.asarray(demand, dtype=float), 1e-12)
    return demand * stats.poisson.cdf(stock - 2, demand) + stock * stats.poisson.sf(stock - 1, demand)


@dataclass
class Shop:
    """What the decision needs to know about the shop on a day."""

    end: pd.Timestamp
    realisation: pd.Series
    outlet_rate: float
    holding_cost_rate: float
    season: pd.DataFrame
    calibration: float = 1.0  # actual / predicted sales of the shop's past markdowns (slow products sell more later)
    growth: pd.Series | None = None  # yearly growth by category; the baseline is half a year old, the horizon ahead


def snapshot(panel: pd.DataFrame, tables: dict[str, pd.DataFrame], elasticity, shop: Shop,
             categories: pd.Series, live_only: bool = True) -> pd.DataFrame:
    """
    State of every product on sale at the end of shop.end (with stock, when live_only): stock, regular price, cost,
    the demand a day at the regular price (from the in-stock days of the last BASELINE_DAYS, markdown days taken back
    to the regular price, pulled towards the category) and the slow-stock signals.
    """
    end = shop.end
    window = panel[(panel["day"] <= end) & (panel["day"] > end - pd.Timedelta(days=BASELINE_DAYS))]
    today = panel[panel["day"] == end].set_index("product_id")
    products = tables["product_data"].set_index("product_id")
    stop = products["discontinued_date"].reindex(today.index)
    on_sale = stop.isna() | (stop > end + pd.Timedelta(days=1))
    live = today[on_sale & (today["stock_end"] > 0)] if live_only else today[on_sale]
    markdowns = tables["markdown_data"].set_index("markdown_id")
    regular = live["list_price_gross"].copy()
    running = live["markdown_id"].dropna()
    regular.loc[running.index] = markdowns.loc[running.astype(int).to_numpy(), "regular_price_gross"].to_numpy()

    open_days = window[window["in_stock"] & window["product_id"].isin(live.index)].copy()
    e = open_days["product_id"].map(categories).map(elasticity.of)
    ref = open_days["product_id"].map(regular)
    open_days["regular_units"] = open_days["sold"] * (open_days["list_price_gross"] / ref) ** e
    month = open_days["day"].dt.month.to_numpy()
    cats = open_days["product_id"].map(categories).to_numpy()
    open_days["season"] = shop.season.stack().reindex(list(zip(cats, month, strict=True))).to_numpy()
    base = open_days.groupby("product_id").agg(units=("regular_units", "sum"), season=("season", "sum"),
                                               open_days=("sold", "size"))
    last_sale = window[window["sold"] > 0].groupby("product_id")["day"].max()

    frame = pd.DataFrame({
        "product_id": live.index,
        "category": categories.reindex(live.index).to_numpy(),
        "stock": live["stock_end"].to_numpy(dtype=float),
        "regular_price_gross": regular.to_numpy(),
        "list_price_gross": live["list_price_gross"].to_numpy(),
        "on_markdown": live["markdown_id"].notna().to_numpy(),
        "cost_net": products["net_purchase_price"].reindex(live.index).to_numpy(),
    }).set_index("product_id")
    frame = frame.join(base)
    frame[["units", "season", "open_days"]] = frame[["units", "season", "open_days"]].fillna(0)
    trend = 1.0 if shop.growth is None else frame["category"].map(shop.growth).fillna(1.0).to_numpy() ** (
        0.5 + HORIZON / 2 / 365)
    # demand a day at the regular price, per unit of season, moved from the middle of the baseline to the horizon
    frame["rate"] = shrink_rates(frame) * shop.calibration * trend
    horizon = pd.date_range(end + pd.Timedelta(days=1), periods=HORIZON)
    ahead = shop.season.reindex(columns=horizon.month).sum(axis=1)
    frame["demand_regular"] = frame["rate"] * frame["category"].map(ahead).fillna(HORIZON).to_numpy()
    daily = frame["demand_regular"] / HORIZON
    frame["cover_days"] = np.where(daily > 0, frame["stock"] / daily.clip(lower=1e-12), np.inf)
    frame["days_since_sale"] = (end - last_sale.reindex(frame.index)).dt.days.fillna(BASELINE_DAYS + 1).to_numpy()
    return frame.reset_index()


def shrink_rates(frame: pd.DataFrame) -> np.ndarray:
    """
    Demand a day (per unit of season) of every product, pulled towards its category (gamma-Poisson, empirical Bayes):
    (a + units) / (b + exposure), with a and b from the spread of the category's raw rates. A product with few
    in-stock days or few sales leans on its category; a product with a long history keeps its own rate.
    """
    rate = np.zeros(len(frame))
    for _, rows in frame.groupby("category").indices.items():
        units = frame["units"].to_numpy()[rows]
        exposure = frame["season"].to_numpy()[rows]
        seen = exposure > 0
        if seen.sum() < 3:
            rate[rows] = np.where(seen, units / np.maximum(exposure, 1e-9), 0.0)
            continue
        mean = units[seen].sum() / exposure[seen].sum()
        raw = units[seen] / exposure[seen]
        spread = np.average((raw - mean) ** 2, weights=exposure[seen]) - mean / exposure[seen].mean()
        if spread <= 0:
            rate[rows] = mean
            continue
        a = mean ** 2 / spread
        b = mean / spread
        rate[rows] = (a + units) / (b + exposure)
    return rate


def classify(frame: pd.DataFrame) -> pd.Series:
    """dead (no sale for DEAD_DAYS), slow (stock for more than SLOW_COVER_DAYS) or empty (sells fine)."""
    dead = frame["days_since_sale"] >= DEAD_DAYS
    slow = frame["cover_days"] > SLOW_COVER_DAYS
    return pd.Series(np.select([dead, slow], ["dead", "slow"], ""), index=frame.index)


def option_cash(frame: pd.DataFrame, shop: Shop, depth, demand_regular, elasticity, days) -> dict:
    """
    Cash of selling every product at depth off its regular price for days: units sold, sales cash, what the outlet
    pays for the rest at the end, the holding cost and the total. demand_regular is the demand over those days at
    the regular price; the elasticity turns it into the demand at depth.
    """
    stock = frame["stock"].to_numpy(dtype=float)
    depth = np.broadcast_to(np.asarray(depth, dtype=float), stock.shape)
    days = np.broadcast_to(np.asarray(days, dtype=float), stock.shape)
    sold = expected_sold(stock, np.asarray(demand_regular, dtype=float) * (1 - depth) ** -np.asarray(elasticity))
    real = frame["category"].map(shop.realisation).fillna(shop.realisation.mean()).to_numpy()
    cost = frame["cost_net"].to_numpy()
    sales = sold * frame["regular_price_gross"].to_numpy() * (1 - depth) / VAT * real
    outlet = (stock - sold) * shop.outlet_rate * cost
    holding = shop.holding_cost_rate * days / 365 * cost * (stock - sold / 2)
    return {"sold": sold, "sales": sales, "outlet": outlet, "holding": holding, "cash": sales + outlet - holding}


def choose(frame: pd.DataFrame, shop: Shop, demand_regular, elasticity, days, min_gain: float = MIN_GAIN) -> dict:
    """
    The decision for every product: the depth on GRID with the most cash, or the outlet now. A markdown or the
    outlet must bring at least min_gain more than waiting, else the product waits: the demand of a slow product is
    noisy, and a small expected gain is mostly noise.
    """
    grid = np.column_stack([option_cash(frame, shop, d, demand_regular, elasticity, days)["cash"] for d in GRID])
    wait = grid[:, 0]
    bar = wait + min_gain * np.abs(wait)
    best = grid.argmax(axis=1)
    best = np.where(grid.max(axis=1) >= bar, best, 0)
    best_cash = grid[np.arange(len(best)), best]
    outlet_now = frame["stock"].to_numpy(dtype=float) * shop.outlet_rate * frame["cost_net"].to_numpy()
    use_outlet = outlet_now >= np.maximum(best_cash, bar)
    depth = np.where(use_outlet, np.nan, GRID[best])
    decision = np.where(use_outlet, "outlet", np.where(GRID[best] > 0, "markdown", "wait"))
    return {"decision": decision, "depth": depth, "cash": np.where(use_outlet, outlet_now, best_cash),
            "cash_wait": wait, "cash_best_price": grid.max(axis=1), "cash_outlet_now": outlet_now, "grid": grid}


def decide(frame: pd.DataFrame, elasticity, shop: Shop) -> pd.DataFrame:
    """Today's decision for every product in frame over HORIZON days, with the cash curve and a reason."""
    e = frame["category"].map(elasticity.of).to_numpy()
    demand = frame["demand_regular"].to_numpy()
    picked = choose(frame, shop, demand, e, HORIZON)
    result = frame.copy()
    for key in ("decision", "depth", "cash", "cash_wait", "cash_best_price", "cash_outlet_now"):
        result[key] = picked[key]
    result["elasticity"] = e
    chosen = option_cash(frame, shop, np.nan_to_num(result["depth"].to_numpy()), demand, e, HORIZON)
    result["units_sold"] = np.where(result["decision"] == "outlet", frame["stock"], chosen["sold"])
    result["units_wait"] = option_cash(frame, shop, 0.0, demand, e, HORIZON)["sold"]
    result["curve"] = [list(np.round(row, 2)) for row in picked["grid"]]
    result["reason"] = [reason(row) for row in result.itertuples(index=False)]
    return result


def pln(value: float) -> str:
    return f"{value:,.0f} PLN".replace(",", " ")


def reason(row) -> str:
    """One sentence why: what the decision sells, brings and beats."""
    stock = int(row.stock)
    if row.decision == "outlet":
        return (f"The outlet pays {pln(row.cash_outlet_now)} for the {stock} units now; the best price would bring "
                f"{pln(row.cash_best_price)} after {HORIZON} days of holding.")
    if row.decision == "wait":
        return (f"At the regular price about {row.units_wait:.0f} of {stock} units sell in {HORIZON} days and, with "
                f"the outlet for the rest, bring {pln(row.cash)}; no markdown adds {MIN_GAIN:.0%} to that.")
    return (f"At {row.depth:.0%} off about {row.units_sold:.0f} of {stock} units sell in {HORIZON} days and, with "
            f"the outlet for the rest, bring {pln(row.cash)}, against {pln(row.cash_wait)} at the regular price "
            f"({row.units_wait:.0f} units).")
