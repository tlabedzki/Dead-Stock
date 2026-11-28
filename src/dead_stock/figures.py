"""
Plotly figures shared by the app and the README charts, in the portfolio look: teal for the model, mist for doing
nothing and the background, one copper mark (the decision, the truth, the shop's loss), hairline grid, white page.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from dead_stock import cash, report
from dead_stock import theme as t

CONFIG = {"displayModeBar": False}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _num(size: int, color) -> dict:
    return {"family": t.NUM_STACK, "size": size, "color": color}


def _layout(fig: go.Figure, height: int, **extra) -> go.Figure:
    margin = extra.pop("margin", {"l": 8, "r": 8, "t": 12, "b": 8})
    fig.update_layout(
        height=height, margin=margin, paper_bgcolor=t.PAGE, plot_bgcolor=t.PAGE,
        font={"family": t.SANS_STACK, "size": 13, "color": t.TEXT}, showlegend=False,
        hoverlabel={"bgcolor": t.PAGE, "bordercolor": t.LINE,
                    "font": {"family": t.SANS_STACK, "color": t.INK, "size": 13}},
        barcornerradius=4, dragmode=False, **{"bargap": 0.32, **extra},
    )
    fig.update_xaxes(fixedrange=True, showline=False, ticks="", tickfont=_num(12, t.MUTED))
    fig.update_yaxes(fixedrange=True, showline=False, ticks="", tickfont=_num(12, t.MUTED), gridcolor=t.LINE,
                     zeroline=False)
    return fig


def backtest_bars(k: dict, height: int = 250) -> go.Figure:
    """Cash of doing nothing, the shop's markdowns by eye and the model's decisions on the 2024 markdowns."""
    names = ["Doing nothing", "The shop by eye", "The model"]
    values = [k["cash_nothing"], k["cash_shop"], k["cash_model"]]
    colors = [t.MIST, t.ACCENT, t.PRIMARY]
    labels = [report.compact(values[0]),
              f"{report.compact(values[1])}  ({report.percent(k['shop_vs_nothing'], 1, True)})",
              f"{report.compact(values[2])}  ({report.percent(k['gain_vs_nothing'], 1, True)})"]
    fig = go.Figure(go.Bar(y=names, x=values, orientation="h", marker_color=colors, text=labels,
                           textposition="outside", textfont=_num(14, t.INK), cliponaxis=False,
                           hovertemplate="%{y}: <b>%{x:,.0f} PLN</b><extra></extra>"))
    _layout(fig, height, margin={"l": 8, "r": 150, "t": 4, "b": 4})
    fig.update_xaxes(visible=False, range=[0, max(values) * 1.02])
    fig.update_yaxes(autorange="reversed", gridcolor=t.PAGE, tickfont={"family": t.SANS_STACK, "size": 14,
                                                                       "color": t.TEXT})
    return fig


def prediction_by_month(bt: pd.DataFrame, height: int = 300) -> go.Figure:
    """Actual sales cash of the shop's markdowns by month of their start (bars) and the prediction (line)."""
    month = pd.to_datetime(bt["start_date"]).dt.month
    by = bt.groupby(month)[["actual_sales", "predicted_sales"]].sum().reindex(range(1, 13), fill_value=0)
    fig = go.Figure()
    fig.add_bar(x=MONTHS, y=by["actual_sales"] / 1e3, marker_color=t.MIST,
                hovertemplate="Actual %{x}: <b>%{y:,.1f} k PLN</b><extra></extra>")
    fig.add_scatter(x=MONTHS, y=by["predicted_sales"] / 1e3, mode="lines+markers",
                    line={"color": t.PRIMARY, "width": 3}, marker={"size": 7, "color": t.PRIMARY},
                    hovertemplate="Predicted %{x}: <b>%{y:,.1f} k PLN</b><extra></extra>")
    _layout(fig, height)
    fig.update_yaxes(ticksuffix=" k", rangemode="tozero")
    fig.update_xaxes(showgrid=False)
    return fig


def cash_curve(row, height: int = 320) -> go.Figure:
    """Cash in 90 days of one product by markdown depth, the chosen option in copper, the outlet today dashed."""
    depth = cash.GRID
    values = np.asarray(row["curve"], dtype=float)
    fig = go.Figure()
    fig.add_scatter(x=depth * 100, y=values, mode="lines", line={"color": t.PRIMARY, "width": 3},
                    hovertemplate="%{x:.0f}% off: <b>%{y:,.0f} PLN</b><extra></extra>")
    fig.add_hline(y=row["cash_outlet_now"], line={"color": t.MUTED, "width": 1.5, "dash": "dash"})
    fig.add_annotation(x=depth[-1] * 100, y=row["cash_outlet_now"], text="outlet today", showarrow=False,
                       xanchor="right", yanchor="bottom", font=_num(12, t.MUTED))
    if row["decision"] == "outlet":
        x, y = 0, row["cash_outlet_now"]
    else:
        x, y = (0 if np.isnan(row["depth"]) else row["depth"]) * 100, row["cash"]
    fig.add_scatter(x=[x], y=[y], mode="markers", marker={"size": 12, "color": t.ACCENT},
                    hovertemplate=f"{report.DECISION_LABELS[row['decision']]}: <b>%{{y:,.0f}} PLN</b><extra></extra>")
    _layout(fig, height)
    low = min(values.min(), row["cash_outlet_now"])
    high = max(values.max(), row["cash_outlet_now"])
    pad = (high - low) * 0.15 + 1
    fig.update_yaxes(range=[low - pad, high + pad], tickformat=",.0f", ticksuffix=" PLN")
    fig.update_xaxes(ticksuffix="%", showgrid=False, dtick=10)
    return fig


def product_history(days: pd.DataFrame, height: int = 280) -> go.Figure:
    """Weekly units sold (bars) and the stock (line) of one product over its last year, markdown weeks shaded."""
    days = days.set_index("day")
    weekly = days["sold"].resample("W").sum()
    stock = days["stock_end"].resample("W").last()
    marked = days["markdown_id"].notna().resample("W").max()
    fig = go.Figure()
    for start in marked[marked].index:
        fig.add_vrect(x0=start - pd.Timedelta(days=6), x1=start, fillcolor=t.AREA, line_width=0, layer="below")
    fig.add_bar(x=weekly.index, y=weekly, marker_color=t.MIST, yaxis="y",
                hovertemplate="Week to %{x|%d %b}: <b>%{y:.0f} sold</b><extra></extra>")
    fig.add_scatter(x=stock.index, y=stock, mode="lines", line={"color": t.PRIMARY, "width": 2.5, "shape": "hv"},
                    yaxis="y2", hovertemplate="Stock %{x|%d %b}: <b>%{y:.0f}</b><extra></extra>")
    _layout(fig, height, yaxis2={"overlaying": "y", "side": "right", "showgrid": False, "rangemode": "tozero",
                                 "tickfont": _num(12, t.PRIMARY), "fixedrange": True, "tickformat": ",.0f"},
            margin={"l": 8, "r": 8, "t": 12, "b": 8})
    fig.update_yaxes(rangemode="tozero", selector={"overlaying": None})
    fig.update_xaxes(showgrid=False, tickformat="%b")
    return fig


def elasticity_chart(table: pd.DataFrame, height: int | None = None) -> go.Figure:
    """Elasticity by category: the estimate (teal dot), its 95% interval (mist) and the truth (copper tick)."""
    table = table.sort_values("value")
    names = list(table.index)
    fig = go.Figure()
    for name, row in table.iterrows():
        fig.add_scatter(x=[row["low"], row["high"]], y=[name, name], mode="lines",
                        line={"color": t.MIST, "width": 6}, hoverinfo="skip")
    fig.add_scatter(x=table["value"], y=names, mode="markers", marker={"size": 11, "color": t.PRIMARY},
                    customdata=table["markdowns"],
                    hovertemplate="%{y}: <b>%{x:.2f}</b> (%{customdata} markdowns)<extra></extra>")
    if "true" in table:
        fig.add_scatter(x=table["true"], y=names, mode="markers",
                        marker={"symbol": "line-ns", "size": 16, "line": {"width": 3, "color": t.ACCENT}},
                        hovertemplate="%{y}, truth: <b>%{x:.2f}</b><extra></extra>")
    _layout(fig, height or 26 * len(names) + 40, margin={"l": 8, "r": 8, "t": 8, "b": 8})
    fig.update_yaxes(gridcolor=t.PAGE, tickfont={"family": t.SANS_STACK, "size": 13, "color": t.TEXT})
    fig.update_xaxes(range=[0, max(2.4, float(table["high"].max()) + 0.1)], dtick=0.5)
    return fig
