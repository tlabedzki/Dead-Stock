"""
The daily history of every product, built with SQL in DuckDB on the Data-Generator tables.

One row per product and day from its first stock to the end: stock at the start and the end of the day, units sold,
the list price of the day and the markdown running that day (if any). A day counts as observed for demand only when
the product had stock at its start: a sold-out day says nothing about how many units customers wanted.
"""
from __future__ import annotations

import duckdb
import pandas as pd

VAT = 1.23


def connect(tables: dict[str, pd.DataFrame]) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for name, frame in tables.items():
        con.register(name, frame)
    return con


DAILY_SQL = """
WITH days AS (
    SELECT CAST(d AS DATE) AS day FROM range(CAST(? AS DATE), CAST(? AS DATE) + INTERVAL 1 DAY, INTERVAL 1 DAY) t(d)
),
moves AS (
    SELECT product_id, CAST(movement_date AS DATE) AS day,
           SUM(CASE WHEN movement_type = 'sale' THEN -quantity ELSE 0 END) AS sold,
           SUM(CASE WHEN movement_type = 'receipt' OR movement_type = 'opening' THEN quantity ELSE 0 END) AS received,
           SUM(CASE WHEN movement_type = 'outlet' THEN -quantity ELSE 0 END) AS to_outlet,
           arg_max(stock_after, stock_movement_id) AS stock_end
    FROM stock_movement_data GROUP BY 1, 2
),
first_day AS (SELECT product_id, MIN(day) AS first FROM moves GROUP BY 1),
grid AS (
    SELECT f.product_id, d.day FROM first_day f JOIN days d ON d.day >= f.first
),
filled AS (
    SELECT g.product_id, g.day,
           COALESCE(m.sold, 0) AS sold, COALESCE(m.received, 0) AS received, COALESCE(m.to_outlet, 0) AS to_outlet,
           last_value(m.stock_end IGNORE NULLS) OVER w AS stock_end
    FROM grid g LEFT JOIN moves m USING (product_id, day)
    WINDOW w AS (PARTITION BY g.product_id ORDER BY g.day ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
)
SELECT f.product_id, f.day, f.sold, f.received, f.to_outlet, f.stock_end,
       f.stock_end + f.sold + f.to_outlet - f.received AS stock_start,
       p.sales_price_gross AS list_price_gross,
       md.markdown_id, md.reason AS markdown_reason
FROM filled f
LEFT JOIN price_history p
       ON p.product_id = f.product_id AND f.day >= CAST(p.valid_from AS DATE)
      AND (p.valid_to IS NULL OR f.day <= CAST(p.valid_to AS DATE))
LEFT JOIN markdown_data md
       ON md.product_id = f.product_id AND f.day >= CAST(md.start_date AS DATE)
      AND (md.end_date IS NULL OR f.day <= CAST(md.end_date AS DATE))
ORDER BY f.product_id, f.day
"""


def daily(tables: dict[str, pd.DataFrame], end: str | pd.Timestamp | None = None) -> pd.DataFrame:
    """
    Daily history of every product with stock movements, up to end (default: the last movement).

    Returns:
    pd.DataFrame: product_id, day, sold, received, to_outlet, stock_start, stock_end, list_price_gross,
    markdown_id (empty when no markdown runs), markdown_reason, on_sale (between launch and withdrawal) and in_stock
    (on sale with units to sell that day: the stock at the start plus the morning's delivery).
    """
    con = connect({name: tables[name] for name in ("stock_movement_data", "price_history", "markdown_data")})
    first = tables["stock_movement_data"]["movement_date"].min()
    last = tables["stock_movement_data"]["movement_date"].max() if end is None else pd.Timestamp(end)
    frame = con.execute(DAILY_SQL, [first.date(), last.date()]).df()
    frame = frame[frame["day"] <= last]
    frame["day"] = pd.to_datetime(frame["day"])
    products = tables["product_data"].set_index("product_id")
    launch = frame["product_id"].map(products["launch_date"])
    stop = frame["product_id"].map(products["discontinued_date"])
    frame["on_sale"] = (frame["day"] >= launch) & (stop.isna() | (frame["day"] < stop))
    frame["in_stock"] = frame["on_sale"] & (frame["stock_start"] + frame["received"] > 0)
    frame["markdown_id"] = frame["markdown_id"].astype("Int64")
    return frame.reset_index(drop=True)
