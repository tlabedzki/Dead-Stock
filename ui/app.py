"""
Dash + Mantine app of Dead Stock, in the portfolio look of Data-Generator: today's decision for every slow-moving
product with its reason and cash, one product with its cash curve and last year, the 2024 markdowns replayed and
how strongly each category answers a price cut.

Run locally (from the repository root):
    python -m ui.app            # http://127.0.0.1:8050

DS_DATA=sample runs it on the small sample in data/sample/ (as the tests do). The server listens on 127.0.0.1 only.
The run of seed 42 is read from output/ when main.py has saved it, else it is computed once (about four minutes).
"""
from __future__ import annotations

import contextlib
import os
import sys
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dash._dash_renderer  # noqa: E402
import dash_mantine_components as dmc  # noqa: E402
import pandas as pd  # noqa: E402
from dash import Dash, Input, Output, State, dcc, html, no_update  # noqa: E402

from dead_stock import cash, data, export, figures, history, pipeline, report  # noqa: E402
from ui import theme as t  # noqa: E402

dash._dash_renderer._set_react_version("19.2.4")  # Mantine 3 needs React 19; Dash 4.5 still defaults to 18

REPO_URL = "https://github.com/tlabedzki/Dead-Stock"
TABLE_ROWS = 60
FILTERS = [{"value": "all", "label": "All"}, {"value": "markdown", "label": "Markdown"},
           {"value": "wait", "label": "Wait"}, {"value": "outlet", "label": "Outlet now"}]
COLUMNS = [  # column, header, css class
    ("product_name", "Product and why", "ds-product"), ("status", "Signal", ""), ("stock", "Units", "ds-num"),
    ("decision", "Decision", ""), ("cash", "Cash in 90 days, PLN", "ds-num"),
    ("gain", "More than waiting, PLN", "ds-num"),
]


# ---------------------------------------------------------------------------------------------------------------- #
# Data

def sample() -> bool:
    return os.environ.get("DS_DATA") == "sample"


@cache
def prepare():
    """The run (decisions, backtest, elasticity), the product names and the daily history, once per process."""
    if sample():
        tables, truth = data.load_sample(), data.load_sample(truth=True)
        rate = data.shop_settings(folder=data.SAMPLE_DIR)["holding_cost_rate"]
        result = pipeline.run(data.REPORT_SEED, tables=tables, truth=truth, holding_cost_rate=rate)
    else:
        tables = data.load(data.REPORT_SEED)
        result = pipeline.cached(data.REPORT_SEED)
    names = tables["product_data"].set_index("product_id")["product_name"]
    panel = history.daily(tables)
    return result, names, panel


# ---------------------------------------------------------------------------------------------------------------- #
# Building blocks

def section(number, title, lead, body, section_id):
    return html.Section([
        html.Div([html.Span(f"{number:02d}", className="dg-step"), html.H2(title, className="dg-h2")],
                 className="dg-section-head"),
        dmc.Text(lead, className="dg-lead-small"),
        html.Div(body, id=f"{section_id}-body"),
    ], id=section_id, className="dg-section")


def stat(label, value, note="", extra_class=""):
    return html.Div([html.Div(value, className="dg-stat-value"), html.Div(label, className="dg-stat-label"),
                     html.Div(note, className="dg-stat-note")], className=f"dg-stat {extra_class}".strip())


def chart_block(text, figure, extra_class=""):
    title, subtitle = text
    return html.Figure([
        html.Figcaption([html.Div(title, className="dg-chart-title"), html.Div(subtitle, className="dg-chart-sub")]),
        dcc.Graph(figure=figure, config=figures.CONFIG, className="dg-graph",
                  style={"height": f"{figure.layout.height}px"}),
    ], className=f"dg-chart {extra_class}")


def scroll_table(header, rows, label):
    table = html.Table([html.Thead(html.Tr(header)), html.Tbody(rows)], className="dg-table ds-table")
    return html.Div(table, className="dg-table-scroll", tabIndex="0", role="region", **{"aria-label": label})


def decision_label(row) -> str:
    if row["decision"] == "markdown":
        return f"{row['depth']:.0%} off"
    return report.DECISION_LABELS[row["decision"]]


# ---------------------------------------------------------------------------------------------------------------- #
# Views (pure functions of the data, tested without a browser)

def decisions_view(result, names, decision: str = "all") -> list:
    k = report.kpis(result)
    stats = html.Div([
        stat("slow or dead products", f"{k['slow_products']:,}", f"{k['dead_products']} with no sale in 90 days"),
        stat("stock in them, PLN", report.compact(k["stock_value"]), "at purchase price, without VAT"),
        stat("cash in 90 days, PLN", report.compact(k["cash"]),
             f"{report.compact(k['cash_gain'])} more than if all wait"),
        stat("decisions", f"{k['markdown']} · {k['wait']} · {k['outlet']}", "markdown · wait · outlet",
             "ds-copper"),
    ], className="dg-stats ds-stats-4")
    rows_data = report.decision_rows(result, names, None if decision == "all" else decision)
    header = [html.Th(title, className=css or None) for _, title, css in COLUMNS]
    rows = []
    for record in rows_data.head(TABLE_ROWS).to_dict("records"):
        cells = []
        for column, _, css in COLUMNS:
            value = record[column]
            if column == "product_name":
                content = [html.Div([value, html.Span(f" · {record['product_id']}", className="ds-id")]),
                           html.Div(record["reason"], className="ds-why")]
            elif column == "status":
                content = report.STATUS_LABELS.get(value, value)
            elif column == "decision":
                content, css = decision_label(record), f"ds-{value}"
            elif column == "stock":
                content = f"{value:,.0f}"
            else:
                content = f"{value:,.0f}"
            cells.append(html.Td(content, className=css or None))
        rows.append(html.Tr(cells))
    more = len(rows_data) - TABLE_ROWS
    note = [html.P(f"{more:,} more in the Excel file.", className="dg-chart-sub")] if more > 0 else []
    return [stats, html.Div([scroll_table(header, rows, "Decision list, scrolls sideways"), *note],
                            className="ds-block")]


def product_options(result, names) -> list[dict]:
    rows = report.decision_rows(result, names)
    return [{"value": str(int(r.product_id)), "label": f"{r.product_name} · {int(r.product_id)}, "
             f"{decision_label(r._asdict())}"} for r in rows.itertuples(index=False)]


def product_view(result, panel, product_id: int) -> list:
    row = result.decisions.set_index("product_id").loc[product_id]
    row = {**row.to_dict(), "product_id": product_id}
    days = panel[(panel["product_id"] == product_id) & (panel["day"] > result.day - pd.Timedelta(days=365))]
    stats = html.Div([
        stat("units in stock", f"{row['stock']:,.0f}", report.STATUS_LABELS.get(row["status"], "")),
        stat("regular price, PLN", f"{row['regular_price_gross']:,.2f}", "gross, with VAT"),
        stat("elasticity of its category", f"{row['elasticity']:.2f}", row["category"]),
        stat("decision", decision_label(row), cash.pln(row["cash"]) + f" in {cash.HORIZON} days", "ds-copper"),
    ], className="dg-stats ds-stats-4")
    return [stats, html.P(row["reason"], className="dg-lead-small ds-block"),
            html.Div(chart_block(report.curve_title(row), figures.cash_curve(row)), className="ds-gap"),
            html.Div(chart_block(("Its last year", "Units sold a week (bars), stock at the end of the week (line), "
                                  "markdown weeks shaded."), figures.product_history(days)), className="ds-gap")]


def backtest_view(result) -> list:
    k = report.kpis(result)
    stats = [
        stat("markdowns of 2024 replayed", f"{k['backtest_markdowns']:,}", "the shop's own, slow stock and clearance"),
        stat("predicted / actual cash", report.percent(k["prediction_ratio"], 0),
             f"{report.compact(k['predicted_sales'])} against {report.compact(k['actual_sales'])} PLN"),
    ]
    blocks = []
    if "gain_vs_nothing" in k:
        stats += [stat("the model against doing nothing", report.percent(k["gain_vs_nothing"], 2, True),
                       "on Data-Generator's truth"),
                  stat("the shop by eye against doing nothing", report.percent(k["shop_vs_nothing"], 1, True),
                       "the same days, stock and customers", "ds-copper")]
        blocks.append(html.Div(chart_block(report.backtest_title(k), figures.backtest_bars(k)), className="ds-gap"))
    blocks.append(html.Div(chart_block(report.prediction_title(result.backtest),
                                       figures.prediction_by_month(result.backtest)), className="ds-gap"))
    return [html.Div(stats, className="dg-stats ds-stats-4"), *blocks]


def elasticity_view(result) -> list:
    table = result.elasticity
    return [chart_block(report.elasticity_title(table), figures.elasticity_chart(table))]


# ---------------------------------------------------------------------------------------------------------------- #
# Page

def page():
    try:
        result, names, panel = prepare()
    except FileNotFoundError as error:
        result, problem = None, str(error)
    header = html.Header(html.Div([
        html.Span(["Dead Stock", html.Span(".", className="dg-dot")], className="dg-wordmark"),
        html.A("Source on GitHub", href=REPO_URL, target="_blank", className="dg-link"),
    ], className="dg-wrap dg-topline"))
    hero = html.Div([
        html.P("Slow stock, markdowns and cash", className="dg-eyebrow"),
        html.H1(["Mark it down, wait, or send it to the ", html.Em("outlet"), "?"], className="dg-h1"),
        html.P("Every product that does not sell gets one decision with a reason and the cash it brings in 90 days. "
               "The price response comes from the shop's own markdowns, and a replay of 2024 checks the model "
               "against the shop's markdowns by eye.", className="dg-lead"),
    ], className="dg-hero")
    if result is None:
        body = [hero, section(1, "Decisions", "The shop data is missing.", html.P(problem, className="dg-placeholder"),
                              "decisions")]
    else:
        first = product_options(result, names)
        body = [
            hero,
            section(1, f"Decisions for {result.day:%d %B %Y}", "Biggest gain over waiting first; the whole list "
                    "downloads as an Excel file.", [
                        html.Div([
                            dmc.SegmentedControl(id="filter", data=FILTERS, value="all", size="md"),
                            dmc.Button("Download the list (.xlsx)", id="download-button", variant="filled",
                                       color="petrol", size="md"),
                        ], className="ds-controls"),
                        dcc.Download(id="download"),
                        html.Div(decisions_view(result, names), id="decisions-view", className="ds-block"),
                    ], "decisions"),
            section(2, "One product", "Its cash at every markdown depth and its last year.", [
                dmc.Select(id="product", data=first, value=first[0]["value"] if first else None,
                           label="Product (biggest gain first)", searchable=True, allowDeselect=False,
                           className="ds-select", size="md", maxDropdownHeight=320),
                html.Div(product_view(result, panel, int(first[0]["value"])) if first else [], id="product-view",
                         className="ds-block"),
            ], "one-product"),
            section(3, "2024, replayed", "The shop's markdowns of 2024, predicted from the day before and valued on "
                    "the truth against doing nothing.", backtest_view(result), "backtest"),
            section(4, "How demand answers a price cut", "Price elasticity of every category from the shop's own "
                    "price changes and markdowns.", elasticity_view(result), "elasticity"),
        ]
    source = "data/sample" if sample() else f"Data-Generator {data.DATA_GENERATOR_TAG}"
    footer = html.Footer([
        html.P(f"Lumo is a fictional shop: every product, order, markdown and outlet sale comes from {source} (seed "
               "42, stockouts and markdowns on). Amounts in PLN without VAT unless marked gross."),
        html.A(REPO_URL.removeprefix("https://"), href=REPO_URL, target="_blank", className="dg-link"),
    ], className="dg-footer")
    return dmc.MantineProvider(theme=t.MANTINE_THEME, children=html.Div([
        header, html.Main(html.Div([*body, footer], className="dg-wrap")),
    ], className="dg-page"))


# ---------------------------------------------------------------------------------------------------------------- #
# App and callbacks

app = Dash(__name__, title="Dead Stock", assets_folder=str(Path(__file__).parent / "assets"),
           suppress_callback_exceptions=True)
app.layout = page


@app.callback(Output("decisions-view", "children"), Input("filter", "value"), prevent_initial_call=True)
def update_filter(decision):
    result, names, _ = prepare()
    return decisions_view(result, names, decision or "all")


@app.callback(Output("product-view", "children"), Input("product", "value"), prevent_initial_call=True)
def update_product(product_id):
    if not product_id:
        return []
    result, _, panel = prepare()
    return product_view(result, panel, int(product_id))


@app.callback(Output("download", "data"), Input("download-button", "n_clicks"), State("filter", "value"),
              prevent_initial_call=True)
def download(clicks, _):
    if not clicks:
        return no_update
    import tempfile

    result, names, _ = prepare()
    with tempfile.TemporaryDirectory() as folder:
        path = export.write(result, names, Path(folder) / "dead-stock-decisions.xlsx")
        content = path.read_bytes()
    return dcc.send_bytes(content, f"dead-stock-decisions-{result.day:%Y-%m-%d}.xlsx")


def main():
    with contextlib.suppress(FileNotFoundError):  # without data the page explains how to get it
        prepare()
    app.run(host="127.0.0.1", port=int(os.environ.get("DS_PORT", 8050)), debug=False)


if __name__ == "__main__":
    main()
