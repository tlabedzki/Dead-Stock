"""The decision list as an Excel workbook: decisions, elasticity and the backtest."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADER = PatternFill("solid", fgColor="006E79")
DECISION_COLUMNS = {
    "product_id": "Product", "product_name": "Name", "category": "Category", "status": "Status", "stock": "Stock",
    "regular_price_gross": "Regular price (PLN, gross)", "decision": "Decision", "depth": "Markdown",
    "cash": "Cash in 90 days (PLN)", "cash_wait": "Cash if it waits (PLN)", "reason": "Reason",
}


def decision_table(result, product_names: pd.Series) -> pd.DataFrame:
    table = result.decisions.copy()
    table["product_name"] = table["product_id"].map(product_names)
    return table[list(DECISION_COLUMNS)].rename(columns=DECISION_COLUMNS)


def write(result, product_names: pd.Series, path: Path) -> Path:
    """Write the workbook: one sheet each for the decisions, the elasticity and the backtest summary."""
    from dead_stock import backtest

    book = Workbook()
    sheets = {
        "Decisions": decision_table(result, product_names),
        "Elasticity": result.elasticity.reset_index(names="category").drop(columns=["true"], errors="ignore"),
        "Backtest": pd.DataFrame(list(backtest.summary(result.backtest).items()), columns=["measure", "value"]),
    }
    book.remove(book.active)
    for title, frame in sheets.items():
        sheet = book.create_sheet(title)
        sheet.append(list(frame.columns))
        for row in frame.itertuples(index=False):
            sheet.append([None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in row])
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = HEADER
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        for index, column in enumerate(frame.columns, start=1):
            width = 80 if column == "Reason" else min(max(len(str(column)), 10) + 2, 28)
            sheet.column_dimensions[get_column_letter(index)].width = width
        sheet.freeze_panes = "A2"
    decisions = book["Decisions"]
    money = [i for i, c in enumerate(sheets["Decisions"].columns, start=1) if "PLN" in c]
    depth = list(sheets["Decisions"].columns).index("Markdown") + 1
    for row in decisions.iter_rows(min_row=2):
        for i in money:
            row[i - 1].number_format = "#,##0.00"
        row[depth - 1].number_format = "0%"
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return path
