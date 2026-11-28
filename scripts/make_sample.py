"""
Cut a small sample of the shop for the tests (data/sample/, in git): the products of two categories (Toys and Office)
with every table of 2021-2024, only the columns the project reads. The sample is a cut of the Data-Generator tables
in data/raw/seed-42; nothing is generated.

    python scripts/make_sample.py
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dead_stock import data  # noqa: E402

CATEGORIES = ["Toys", "Office"]
COLUMNS = {
    "product_data": ["product_id", "category", "product_name", "net_purchase_price", "sales_price_gross",
                     "launch_date", "discontinued_date"],
    "order_data": ["order_line_id", "order_date", "product_id", "quantity", "unit_price_gross", "discount_rate",
                   "order_status"],
    "return_data": ["order_line_id", "product_id", "return_status", "refund_amount"],
    "lost_demand_data": ["order_date", "product_id", "quantity"],
}
TABLES = ["product_data", "order_data", "price_history", "return_data", "stock_movement_data", "markdown_data",
          "outlet_data", "lost_demand_data"]


def main() -> None:
    tables = data.load(data.REPORT_SEED, truth=True)
    products = tables["product_data"].loc[tables["product_data"]["category"].isin(CATEGORIES), "product_id"]
    data.SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    for name in TABLES:
        frame = tables[name]
        frame = frame[frame["product_id"].isin(products)]
        frame = frame[COLUMNS.get(name, list(frame.columns))]
        frame.to_parquet(data.SAMPLE_DIR / f"{name}.parquet", index=False)
    shutil.copy(data.seed_dir(data.REPORT_SEED) / "shop_settings.json", data.SAMPLE_DIR / "shop_settings.json")
    total = sum(path.stat().st_size for path in data.SAMPLE_DIR.iterdir())
    print(f"{len(products)} products of {', '.join(CATEGORIES)}, {total / 1e6:.2f} MB in "
          f"{data.SAMPLE_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
