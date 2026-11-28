import numpy as np

from dead_stock import backtest


def test_backtest_covers_the_shops_markdowns_of_the_last_year(result, tables):
    bt = result.backtest
    started = tables["markdown_data"]["start_date"].dt.year == 2024
    assert 0 < len(bt) <= started.sum()
    assert (bt["start_date"].dt.year == 2024).all()
    assert (bt["predicted_sales"] >= 0).all() and (bt["actual_sales"] >= 0).all()
    assert set(bt["model_decision"]) <= {"markdown", "wait", "outlet"}


def test_doing_nothing_is_valued_on_the_truth(result):
    bt = result.backtest
    assert (bt["demand_true"] >= 0).all()
    assert np.isfinite(bt[["cash_model", "cash_shop", "cash_nothing"]].to_numpy()).all()
    # the model may only differ from doing nothing where it acts
    waits = bt["model_decision"] == "wait"
    assert np.allclose(bt.loc[waits, "cash_model"], bt.loc[waits, "cash_nothing"])


def test_numbers_hold_what_the_check_judges(result):
    numbers = result.numbers()
    for key in ("prediction_ratio", "gain_vs_nothing", "elasticity_max_error", "elasticity_in_interval",
                "slow_products", "cash_90_days"):
        assert key in numbers
    assert numbers["calibration"] > 0
    assert backtest.summary(result.backtest)["markdowns"] == len(result.backtest)


def test_the_run_is_repeatable(tables, truth, result):
    from dead_stock import data, pipeline

    again = pipeline.run(data.REPORT_SEED, tables=tables, truth=truth,
                         holding_cost_rate=data.shop_settings(folder=data.SAMPLE_DIR)["holding_cost_rate"])
    assert again.numbers() == result.numbers()
