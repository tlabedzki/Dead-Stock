"""The app without a browser: the page builds on the sample and every callback returns its views."""
import base64
import io
import os

import pytest
from openpyxl import load_workbook

os.environ["DS_DATA"] = "sample"

from ui import app as ui  # noqa: E402


@pytest.fixture(scope="module")
def prepared():
    ui.prepare.cache_clear()
    return ui.prepare()


def text_of(component) -> str:
    """All text in a Dash component tree."""
    if isinstance(component, str | int | float):
        return str(component)
    if isinstance(component, list | tuple):
        return " ".join(text_of(c) for c in component)
    children = getattr(component, "children", None)
    return text_of(children) if children is not None else ""


def ids_of(component) -> list:
    found = []
    if isinstance(component, list | tuple):
        for child in component:
            found += ids_of(child)
        return found
    if getattr(component, "id", None) is not None:
        found.append(component.id)
    children = getattr(component, "children", None)
    return found + (ids_of(children) if children is not None and not isinstance(children, str) else [])


def test_page_has_the_four_sections(prepared):
    text = text_of(ui.page())
    for heading in ("Decisions for", "One product", "2024, replayed", "How demand answers a price cut",
                    "Source on GitHub"):
        assert heading in text
    assert "googleapis" not in str(ui.page())


def test_every_component_id_is_unique(prepared):
    ids = [str(i) for i in ids_of(ui.page())]
    assert len(ids) == len(set(ids)), sorted(ids)


def test_filter_shows_only_that_decision(prepared):
    result, names, _ = prepared
    waits = text_of(ui.update_filter("wait"))
    assert "Wait" in waits and "% off" not in waits.split("decisions")[-1]
    assert "slow or dead products" in text_of(ui.update_filter("all"))


def test_product_callback_draws_its_curve_and_year(prepared):
    result, _, _ = prepared
    product = str(int(result.decisions["product_id"].iloc[0]))
    view = ui.update_product(product)
    text = text_of(view)
    assert "Cash in 90 days by markdown depth" in text and "Its last year" in text
    assert ui.update_product(None) == []


def test_download_gives_the_workbook(prepared):
    sent = ui.download(1, "all")
    assert sent["filename"].startswith("dead-stock-decisions-") and sent["filename"].endswith(".xlsx")
    book = load_workbook(io.BytesIO(base64.b64decode(sent["content"])))
    assert book.sheetnames == ["Decisions", "Elasticity", "Backtest"]
    assert ui.download(None, "all") is ui.no_update
