import numpy as np
import pandas as pd
import pytest

from dead_stock import cash


def shop(**changes):
    values = {"end": pd.Timestamp("2024-12-31"), "realisation": pd.Series({"Toys": 0.8}), "outlet_rate": 0.3,
              "holding_cost_rate": 0.25, "season": pd.DataFrame(1.0, index=["Toys"], columns=range(1, 13))}
    values.update(changes)
    return cash.Shop(**values)


def products(stock, demand, price=123.0, cost=40.0):
    frame = pd.DataFrame({"stock": np.asarray(stock, dtype=float), "category": "Toys",
                          "regular_price_gross": price, "cost_net": cost})
    frame["demand_regular"] = np.asarray(demand, dtype=float)
    return frame


def test_expected_sold_never_exceeds_the_stock_or_the_demand():
    stock = np.array([1, 5, 5, 50])
    demand = np.array([0.5, 2.0, 20.0, 10.0])
    sold = cash.expected_sold(stock, demand)
    assert (sold <= stock + 1e-9).all() and (sold <= demand + 1e-9).all()
    assert sold[2] == pytest.approx(5, abs=1e-3)
    assert cash.expected_sold(np.array([1.0]), np.array([1.0]))[0] == pytest.approx(1 - np.exp(-1))


def test_line_cash_keeps_nothing_of_cancelled_orders_and_takes_off_refunds():
    lines = pd.DataFrame({"order_line_id": [1, 2, 3], "order_date": pd.Timestamp("2024-01-01"),
                          "product_id": 1, "quantity": [1, 1, 2], "unit_price_gross": 123.0,
                          "discount_rate": [0.0, 0.0, 0.5], "order_status": ["delivered", "cancelled", "delivered"]})
    returns = pd.DataFrame({"order_line_id": [3], "return_status": ["refunded"], "refund_amount": [61.5]})
    out = cash.line_cash(lines, returns)
    assert out["cash"].tolist() == pytest.approx([100.0, 0.0, 50.0])
    assert out["list_net"].tolist() == pytest.approx([100.0, 100.0, 200.0])


def test_option_cash_adds_sales_outlet_and_holding():
    frame = products([10], [0.0])
    out = cash.option_cash(frame, shop(), 0.0, frame["demand_regular"], 1.2, 365)
    assert out["sold"][0] == pytest.approx(0, abs=1e-9)
    assert out["outlet"][0] == pytest.approx(10 * 0.3 * 40)
    assert out["holding"][0] == pytest.approx(0.25 * 40 * 10)
    assert out["cash"][0] == pytest.approx(120 - 100)


def test_a_product_nobody_buys_goes_to_the_outlet_and_a_good_seller_waits():
    frame = products([10, 10], [0.0, 30.0])
    picked = cash.choose(frame, shop(), frame["demand_regular"], 1.2, cash.HORIZON)
    assert picked["decision"].tolist() == ["outlet", "wait"]


def test_heavy_stock_of_an_elastic_product_gets_a_markdown():
    frame = products([200], [10.0], price=246.0, cost=60.0)
    picked = cash.choose(frame, shop(), frame["demand_regular"], 2.5, cash.HORIZON)
    assert picked["decision"][0] == "markdown"
    assert 0 < picked["depth"][0] <= 0.7


def test_a_small_gain_is_not_worth_a_markdown():
    frame = products([12], [6.0])
    loose = cash.choose(frame, shop(), frame["demand_regular"], 1.3, cash.HORIZON, min_gain=0.0)
    strict = cash.choose(frame, shop(), frame["demand_regular"], 1.3, cash.HORIZON, min_gain=10.0)
    assert strict["decision"][0] == "wait"
    assert loose["cash"][0] >= strict["cash"][0]


def test_decisions_have_a_reason_with_numbers(result):
    decisions = result.decisions
    assert len(decisions) > 0
    assert set(decisions["decision"]) <= {"markdown", "wait", "outlet"}
    assert decisions["reason"].str.contains("PLN").all()
    assert (decisions["status"].isin(["dead", "slow"])).all()
    assert (decisions["cash"] >= decisions["cash_wait"] - 1e-6).all()
    assert decisions["curve"].map(len).eq(len(cash.GRID)).all()
