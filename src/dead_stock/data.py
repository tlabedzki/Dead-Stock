"""
Where the shop data comes from and how it is read.

Every table comes from Data-Generator (tlabedzki/Data-Generator): scripts/get_data.py clones a release, runs it with
the settings below and saves the tables to data/raw/seed-<seed>/. This project generates no data of its own.

Lumo here has 2,000 products and 400,000 order lines over 2021-2024, with stockouts and markdowns on: a manager marks
down slow stock "by eye", products about to be withdrawn get a clearance and an outlet takes what is left. Seed 42 is
the shop the results are reported on; seed 7 is a second shop used only to tune the model and its thresholds.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
SAMPLE_DIR = ROOT / "data" / "sample"  # a cut of seed 42 by scripts/make_sample.py (in git, for tests and CI)

DATA_GENERATOR_TAG = "v1.9.0"
SEEDS = [42, 7]
REPORT_SEED = 42
TUNING_SEED = 7

# Settings of Data-Generator overridden for this project, by settings module.
GENERATOR_SETTINGS = {
    "main_settings": {
        "start_year": 2021,
        "end_year": 2024,
        "product_data_rows": 2_000,
        "customer_data_rows": 200_000,
        "order_data_rows": 400_000,
        "data_language": "en",
    },
    "inventory_settings": {"stockouts": True, "markdowns": True},
}
# Shop figures read from the generator's settings and saved next to the tables (shop_settings.json).
SHOP_SETTINGS = {"inventory_settings": ["holding_cost_rate"]}

# Tables this project reads (all columns). lost_demand_data is truth as a whole: only the evaluation reads it.
TABLES = ["product_data", "order_data", "price_history", "return_data", "product_supplier_data",
          "purchase_order_data", "stock_movement_data", "markdown_data", "outlet_data", "lost_demand_data"]
TRUTH_TABLES = {"lost_demand_data"}
TRUTH_COLUMNS = {"markdown_data": ["true_elasticity", "true_uplift"]}


def seed_dir(seed: int) -> Path:
    return RAW_DIR / f"seed-{seed}"


def load(seed: int = REPORT_SEED, truth: bool = False) -> dict[str, pd.DataFrame]:
    """
    Read the tables of one seed from data/raw/.

    Parameters:
    seed (int): Shop to read (42 for results, 7 for tuning).
    truth (bool): Also read the truth (true elasticity and uplift of every markdown, lost demand). The model never
        asks for it; only the evaluation does.

    Returns:
    dict: Table names mapped to DataFrames.
    """
    return read(seed_dir(seed), truth)


def load_sample(truth: bool = False) -> dict[str, pd.DataFrame]:
    """The small sample in data/sample/ (for tests and CI)."""
    return read(SAMPLE_DIR, truth)


def read(folder: Path, truth: bool) -> dict[str, pd.DataFrame]:
    if not folder.exists():
        raise FileNotFoundError(f"No data in {folder}. Run: python scripts/get_data.py")
    tables = {}
    for name in TABLES:
        path = folder / f"{name}.parquet"
        if (name in TRUTH_TABLES and not truth) or not path.exists():
            continue
        frame = pd.read_parquet(path)
        if not truth:
            frame = frame.drop(columns=TRUTH_COLUMNS.get(name, []))
        tables[name] = frame
    return tables


def shop_settings(seed: int = REPORT_SEED, folder: Path | None = None) -> dict[str, float]:
    """The shop's figures saved by scripts/get_data.py, for example holding_cost_rate (a year, share of cost)."""
    folder = folder or seed_dir(seed)
    return json.loads((folder / "shop_settings.json").read_text(encoding="utf-8"))
