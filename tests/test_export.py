from openpyxl import load_workbook

from dead_stock import export


def test_the_workbook_opens_with_its_three_sheets(result, tables, tmp_path):
    names = tables["product_data"].set_index("product_id")["product_name"]
    path = export.write(result, names, tmp_path / "decisions.xlsx")
    book = load_workbook(path)
    assert book.sheetnames == ["Decisions", "Elasticity", "Backtest"]
    sheet = book["Decisions"]
    header = [cell.value for cell in sheet[1]]
    assert header == list(export.DECISION_COLUMNS.values())
    assert sheet.max_row == len(result.decisions) + 1
    assert all(sheet.cell(row, header.index("Reason") + 1).value for row in range(2, sheet.max_row + 1))
    assert "true" not in [cell.value for cell in book["Elasticity"][1]]
