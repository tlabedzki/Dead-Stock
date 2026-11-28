import pandas as pd

from dead_stock import data, history


def test_the_sample_hides_the_truth_unless_asked(tables, truth):
    assert "lost_demand_data" not in tables
    assert "true_uplift" not in tables["markdown_data"]
    assert "lost_demand_data" in truth
    assert {"true_elasticity", "true_uplift"} <= set(truth["markdown_data"].columns)


def test_the_sample_comes_from_data_generator_with_markdowns(tables):
    assert data.GENERATOR_SETTINGS["inventory_settings"] == {"stockouts": True, "markdowns": True}
    assert set(tables["markdown_data"]["reason"]) == {"slow_stock", "clearance"}
    assert not tables["outlet_data"].empty
    assert data.shop_settings(folder=data.SAMPLE_DIR)["holding_cost_rate"] == 0.25


def test_daily_history_adds_up_to_the_stock_movements(tables, panel):
    moves = tables["stock_movement_data"]
    sold = -moves.loc[moves["movement_type"] == "sale", "quantity"].sum()
    assert panel["sold"].sum() == sold
    assert (panel["stock_start"] >= 0).all() and (panel["stock_end"] >= 0).all()
    last = moves.sort_values("stock_movement_id").groupby("product_id")["stock_after"].last()
    end = panel[panel["day"] == panel["day"].max()].set_index("product_id")["stock_end"]
    pd.testing.assert_series_equal(end.reindex(last.index).astype(int), last.astype(int), check_names=False)


def test_a_day_is_in_stock_only_on_sale_with_units(panel):
    assert not panel.loc[~panel["on_sale"], "in_stock"].any()
    open_days = panel[panel["in_stock"]]
    assert ((open_days["stock_start"] + open_days["received"]) > 0).all()
    assert (panel.loc[panel["sold"] > 0, "in_stock"]).all()


def test_markdown_days_carry_the_markdown_price(tables, panel):
    md = tables["markdown_data"].set_index("markdown_id")
    marked = panel.dropna(subset=["markdown_id"])
    price = md.loc[marked["markdown_id"].astype(int), "markdown_price_gross"].to_numpy()
    assert len(marked) > 100
    assert (marked["list_price_gross"].to_numpy() == price).all()


def test_daily_history_can_stop_at_a_day(tables):
    cut = history.daily(tables, end="2023-06-30")
    assert cut["day"].max() == pd.Timestamp("2023-06-30")
