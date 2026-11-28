"""
The README charts and every number in the README, from the saved runs of seed 42 (results) and seed 7 (tuning).

    python main.py --check; python main.py --seed 7 --check     # the runs (saved in output/)
    python scripts/make_charts.py                               # charts and README.md
    python scripts/make_charts.py --lang pl --no-charts         # READMEPL.md

Charts are the app's own Plotly figures (src/dead_stock/figures.py) on a white page with Inter from the repo, saved
as PNG by headless Chrome or Edge (scripts/browser.py). The README files mark each generated part with
<!-- generated:<name> --> and <!-- /generated:<name> -->; only the text between a pair is replaced, so two runs on
the same data give the same bytes.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
import textwrap
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from browser import Browser  # noqa: E402

from dead_stock import data, figures, pipeline, report  # noqa: E402
from dead_stock import theme as t  # noqa: E402

IMG = ROOT / "docs" / "img"
READMES = {"en": ROOT / "README.md", "pl": ROOT / "READMEPL.md"}
CACHE = ROOT / ".cache" / "charts"
FONTS = ROOT / "ui" / "assets" / "fonts"
CHART_WIDTH, PAD, SCALE = 760, 24, 2


# ---------------------------------------------------------------------------------------------------------------- #
# Numbers in English or Polish

def num(value: float, digits: int, lang: str) -> str:
    text = f"{value:,.{digits}f}"
    return text.replace(",", " ").replace(".", ",") if lang == "pl" else text


def pct(value: float, digits: int, lang: str, sign: bool = False) -> str:
    text = f"{value * 100:+.{digits}f}%" if sign else f"{value * 100:.{digits}f}%"
    return text.replace(".", ",").replace("-", "−") if lang == "pl" else text.replace("-", "−")


def money(value: float, lang: str) -> str:
    """Compact amount: 1.23 M / 1,23 mln, 45.6 k / 45,6 tys."""
    if abs(value) >= 1e6:
        return num(value / 1e6, 2, lang) + (" mln" if lang == "pl" else " M")
    if abs(value) >= 1e3:
        return num(value / 1e3, 1, lang) + (" tys." if lang == "pl" else " k")
    return num(value, 0, lang)


def plural(n: float, one: str, few: str, many: str) -> str:
    """Polish noun after a number: 1 produkt, 2-4 produkty (not 12-14), 5+ produktów."""
    n = int(n)
    if n == 1:
        return one
    return few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many


def compute() -> dict:
    main, tuning = pipeline.cached(data.REPORT_SEED), pipeline.cached(data.TUNING_SEED)
    names = data.load(data.REPORT_SEED)["product_data"].set_index("product_id")["product_name"]
    return {"main": main, "tuning": tuning, "k": report.kpis(main), "k7": report.kpis(tuning),
            "n": main.numbers(), "n7": tuning.numbers(), "names": names,
            "example": example_product(main, names)}


def example_product(result, names):
    """The markdown with the biggest gain over waiting: the README's one-product chart."""
    rows = report.decision_rows(result, names, "markdown")
    if rows.empty:
        rows = report.decision_rows(result, names)
    return rows.iloc[0]


def verdict(passed: bool, lang: str) -> str:
    return ("spełnione" if passed else "niespełnione") if lang == "pl" else ("pass" if passed else "fail")


def blocks(c: dict, lang: str) -> dict[str, str]:
    pl = lang == "pl"
    k, n, n7 = c["k"], c["n"], c["n7"]
    m = lambda v: money(v, lang)  # noqa: E731
    p = lambda v, d=1, s=False: pct(v, d, lang, s)  # noqa: E731
    x = lambda v, d=0: num(v, d, lang)  # noqa: E731
    ex = c["example"]
    table = c["main"].elasticity
    checked = table[table["markdowns"] >= pipeline.MIN_MARKDOWNS]
    products = lambda v: f"{x(v)} {plural(v, 'produkt', 'produkty', 'produktów')}"  # noqa: E731
    verb = lambda v: "nie schodzą" if plural(v, "", "few", "") == "few" else "nie schodzi"  # noqa: E731
    markdowns_pl = lambda v: f"{x(v)} {plural(v, 'przecena', 'przeceny', 'przecen')}"  # noqa: E731
    out = {}
    if pl:
        out["result"] = (
            f"**Wynik.** Na koniec 2024 roku {verb(k['slow_products'])} {products(k['slow_products'])}; leży w nich "
            f"towar za {m(k['stock_value'])} zł w cenie zakupu. Model odtworzył "
            f"{markdowns_pl(k['backtest_markdowns'])} sklepu z 2024 roku i przewidział {p(k['prediction_ratio'], 0)} "
            "gotówki, którą przyniosły. Jego decyzje "
            f"dają {p(k['gain_vs_nothing'], 2, True)} w porównaniu z brakiem zmian, a przeceny sklepu „na oko” "
            f"{p(k['shop_vs_nothing'], 1, True)}.")
        out["summary"] = (
            f"- **Trafione:** prawdziwa elastyczność mieści się w przedziale 95% w {k['elasticity_in_interval']} "
            f"z {k['elasticity_categories']} kategorii, a model nie powtarza strat sklepu z przecen „na oko”.\n"
            f"- **Chybione:** prognoza gotówki z przecen sięgnęła {p(k['prediction_ratio'], 1)} faktycznej (próg to "
            f"90%), a zysk z decyzji jest mały ({p(k['gain_vs_nothing'], 2, True)}), bo wolny produkt sprzedaje kilka "
            "sztuk w roku.")
    else:
        out["result"] = (
            f"**Result.** At the end of 2024, {x(k['slow_products'])} products do not sell, holding stock worth "
            f"{m(k['stock_value'])} PLN at purchase price. Replaying the shop's {x(k['backtest_markdowns'])} markdowns "
            f"of 2024, the model predicted {p(k['prediction_ratio'], 0)} of the cash they brought, and its decisions "
            f"give {p(k['gain_vs_nothing'], 2, True)} against changing nothing; the shop's markdowns by eye gave "
            f"{p(k['shop_vs_nothing'], 1, True)}.")
        out["summary"] = (
            f"- **What worked:** the elasticity of {k['elasticity_in_interval']} of {k['elasticity_categories']} "
            "categories lies inside its 95% interval, and the model avoids the loss of the shop's markdowns by eye.\n"
            f"- **What missed:** the forecast reached {p(k['prediction_ratio'], 1)} of the cash the markdowns brought "
            f"(the bar is 90%), and the gain of the decisions is small ({p(k['gain_vs_nothing'], 2, True)}): a slow "
            "product sells a few units a year.")

    if pl:
        out["detect"] = (
            f"Na {k['day']:%d.%m.%Y} wolno {verb(k['slow_products'])[4:]} {products(k['slow_products'])}, z tego "
            f"{products(k['dead_products'])} bez sprzedaży od 90 dni. To {x(k['stock_units'])} "
            f"{plural(k['stock_units'], 'sztuka', 'sztuki', 'sztuk')} za {m(k['stock_value'])} zł w cenie zakupu.")
    else:
        out["detect"] = (
            f"On {k['day']:%d %B %Y}, {x(k['slow_products'])} products move slowly, {x(k['dead_products'])} of them "
            f"with no sale in 90 days: {x(k['stock_units'])} units worth {m(k['stock_value'])} PLN at purchase price.")

    big = table.sort_values("markdowns", ascending=False)
    alt, _ = report.elasticity_title(table)
    worst = (checked["value"] - checked["true"]).abs().idxmax()
    if pl:
        top = table["value"].idxmax()
        alt = f"{top} najmocniej reaguje na obniżkę ceny: elastyczność {x(table.loc[top, 'value'], 2)}"
    if pl:
        out["elasticity"] = (
            f"Średni błąd elastyczności to {x(n['elasticity_mean_abs_error'], 2)}, największy "
            f"{x(n['elasticity_max_error'], 2)} ({worst}, {markdowns_pl(table.loc[worst, 'markdowns'])}). Najwięcej "
            f"przecen ma {big.index[0]} ({x(big.iloc[0]['markdowns'])}): {x(big.iloc[0]['value'], 2)} wobec prawdy "
            f"{x(big.iloc[0]['true'], 2)}.\n\n![{alt}](docs/img/elasticity.png)")
    else:
        out["elasticity"] = (
            f"The mean elasticity error is {x(n['elasticity_mean_abs_error'], 2)} and the largest "
            f"{x(n['elasticity_max_error'], 2)} ({worst}, {x(table.loc[worst, 'markdowns'])} markdowns). "
            f"{big.index[0]} has the most markdowns ({x(big.iloc[0]['markdowns'])}): {x(big.iloc[0]['value'], 2)} "
            f"against the truth of {x(big.iloc[0]['true'], 2)}.\n\n![{alt}](docs/img/elasticity.png)")

    curve_alt, _ = report.curve_title(ex)
    name = ex["product_name"]
    if pl:
        curve_alt = (f"Rabat {p(ex['depth'], 0)} daje najwięcej: {x(ex['cash'])} zł w 90 dni"
                     if ex["decision"] == "markdown" else f"Najwięcej daje czekanie: {x(ex['cash_wait'])} zł w 90 dni")
    if pl:
        out["decision"] = (
            f"Decyzje na {k['day']:%d.%m.%Y}: {markdowns_pl(k['markdown'])}, {x(k['wait'])} „czekaj” i "
            f"{x(k['outlet'])} „do outletu”. Razem dają {m(k['cash'])} zł w 90 dni, o {m(k['cash_gain'])} zł więcej, "
            f"niż gdyby wszystko czekało. Przykład: {name} ({x(ex['stock'])} szt.) przy rabacie {p(ex['depth'], 0)} "
            f"przynosi {x(ex['cash'])} zł, a w cenie regularnej {x(ex['cash_wait'])} zł.\n\n"
            f"![{curve_alt}](docs/img/cash-curve.png)")
    else:
        out["decision"] = (
            f"Decisions for {k['day']:%d %B %Y}: {x(k['markdown'])} markdowns, {x(k['wait'])} wait and "
            f"{x(k['outlet'])} to the outlet, {m(k['cash'])} PLN in 90 days, {m(k['cash_gain'])} PLN more than if all "
            f"wait. For example {name} ({x(ex['stock'])} units) brings {x(ex['cash'])} PLN at {p(ex['depth'], 0)} "
            f"off and {x(ex['cash_wait'])} PLN at the regular price.\n\n![{curve_alt}](docs/img/cash-curve.png)")

    bt = c["main"].backtest
    by_reason = bt.groupby("reason")[["predicted_sales", "actual_sales"]].sum()
    slow_ratio = by_reason.loc["slow_stock", "predicted_sales"] / by_reason.loc["slow_stock", "actual_sales"]
    clear_ratio = by_reason.loc["clearance", "predicted_sales"] / by_reason.loc["clearance", "actual_sales"]
    clear_count = int((bt["reason"] == "clearance").sum())
    bars_alt, _ = report.backtest_title(k)
    pred_alt, _ = report.prediction_title(c["main"].backtest)
    if pl:
        bars_alt = (f"Przeceny sklepu „na oko” kosztują {p(-k['shop_vs_nothing'], 1)} gotówki, a decyzje modelu ją "
                    "zachowują")
        pred_alt = f"Model przewiduje {p(k['prediction_ratio'], 0)} gotówki, którą przyniosły przeceny"
    if pl:
        out["backtest"] = (
            f"Prognoza: {m(k['predicted_sales'])} zł wobec faktycznych {m(k['actual_sales'])} zł "
            f"({p(k['prediction_ratio'], 1)}; kalibracja z 2023 roku {x(k['calibration'], 2)}): przy przecenach "
            f"towaru, który nie schodzi, {p(slow_ratio, 1)}, a przy wyprzedażach produktów wycofywanych "
            f"({x(clear_count)}) {p(clear_ratio, 1)}. Według prawdy: bez "
            f"zmian {m(k['cash_nothing'])} zł, przeceny sklepu {m(k['cash_shop'])} zł "
            f"({p(k['shop_vs_nothing'], 1, True)}), decyzje modelu {m(k['cash_model'])} zł "
            f"({p(k['gain_vs_nothing'], 2, True)}).\n\n![{bars_alt}](docs/img/backtest.png)\n\n"
            f"![{pred_alt}](docs/img/prediction.png)")
    else:
        out["backtest"] = (
            f"Predicted {m(k['predicted_sales'])} PLN against {m(k['actual_sales'])} PLN actual "
            f"({p(k['prediction_ratio'], 1)}; calibration from 2023: {x(k['calibration'], 2)}): {p(slow_ratio, 1)} "
            f"for the markdowns of slow stock and {p(clear_ratio, 1)} for the {x(clear_count)} clearances of products "
            f"being withdrawn. On the truth: changing "
            f"nothing {m(k['cash_nothing'])} PLN, the shop's markdowns {m(k['cash_shop'])} PLN "
            f"({p(k['shop_vs_nothing'], 1, True)}), the model's decisions {m(k['cash_model'])} PLN "
            f"({p(k['gain_vs_nothing'], 2, True)}).\n\n![{bars_alt}](docs/img/backtest.png)\n\n"
            f"![{pred_alt}](docs/img/prediction.png)")

    rows = []
    for nn, seed in ((n7, 7), (n, 42)):
        rows.append((seed, nn))
    head = ("| Kryterium (opis projektu) | Seed 7 (strojenie) | Seed 42 (kontrola) |" if pl else
            "| Criterion (project description) | Seed 7 (tuning) | Seed 42 (control) |")
    lines = [head, "|---|---|---|"]
    crit = [
        ("Prawda w 95% przedziale w ≥ 90% kategorii z ≥ 30 przecenami" if pl else
         "Truth inside the 95% interval in 90%+ of categories with 30+ markdowns",
         lambda q: (f"{q['elasticity_in_interval']} / {q['elasticity_categories']}",
                    q["elasticity_in_interval"] >= 0.9 * q["elasticity_categories"])),
        ("Średni błąd elastyczności ≤ 0,15" if pl else "Mean elasticity error at most 0.15",
         lambda q: (x(q["elasticity_mean_abs_error"], 3), q["elasticity_mean_abs_error"] <= 0.15)),
        ("Przewidziana / faktyczna gotówka przecen 2024 w ±10%" if pl else
         "Predicted / actual cash of the 2024 markdowns within ±10%",
         lambda q: (p(q["prediction_ratio"], 1), abs(q["prediction_ratio"] - 1) <= 0.1)),
        ("Decyzje lepsze niż „nic nie zmieniać”" if pl else "Decisions beat changing nothing",
         lambda q: (p(q["gain_vs_nothing"], 2, True), q["gain_vs_nothing"] > 0)),
        ("Największy błąd elastyczności (dawne kryterium ±0,2, dla porównania)" if pl else
         "Largest elasticity error (the old ±0.2 criterion, for reference)",
         lambda q: (x(q["elasticity_max_error"], 3), None)),
        ("Przeceny sklepu „na oko” wobec „nic nie zmieniać” (dla porównania)" if pl else
         "The shop's markdowns by eye against changing nothing (for reference)",
         lambda q: (p(q["shop_vs_nothing"], 1, True), None)),
    ]
    for label, f in crit:
        cells = []
        for _, q in rows:
            value, passed = f(q)
            cells.append(value if passed is None else f"{value} ({verdict(passed, lang)})")
        lines.append(f"| {label} | {cells[0]} | {cells[1]} |")
    out["verdicts"] = "\n".join(lines)
    return out


# ---------------------------------------------------------------------------------------------------------------- #
# README

def wrap(text: str, width: int = 120) -> str:
    """Wrap prose lines and list items at `width` characters; tables and images stay as they are."""
    out = []
    for line in text.splitlines():
        line = re.sub(r"(?<=\d) (?=\d|mln|tys\.|zł|PLN|szt\.|M\b|k\b)", "\N{NO-BREAK SPACE}", line)
        if line.lstrip().startswith(("|", "![", "<")) or len(line) <= width:
            out.append(line)
        elif line.startswith("- "):
            out.append(textwrap.fill(line, width, subsequent_indent="  ", break_long_words=False,
                                     break_on_hyphens=False))
        else:
            out.append(textwrap.fill(line, width, break_long_words=False, break_on_hyphens=False))
    return "\n".join(out)


def write_readme(path: Path, texts: dict[str, str]) -> None:
    readme = path.read_text(encoding="utf-8")
    for name, text in texts.items():
        pattern = re.compile(rf"(<!-- generated:{name} -->\n)(?:.*?\n)?(<!-- /generated:{name} -->)", re.S)
        if not pattern.search(readme):
            raise SystemExit(f"{path.name} has no block <!-- generated:{name} -->")
        block = wrap(text)
        readme = pattern.sub(lambda match, block=block: match.group(1) + block + "\n" + match.group(2), readme)
    path.write_text(readme, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------------------------------------------- #
# Charts

def chart_page(text: tuple[str, str], figure) -> str:
    title, subtitle = text
    fonts = (ROOT / "ui" / "assets" / "fonts.css").read_text(encoding="utf-8")
    fonts = fonts.replace("url('fonts/", f"url('{FONTS.as_uri()}/")
    figure.update_layout(width=CHART_WIDTH, autosize=False)
    body = figure.to_html(full_html=False, include_plotlyjs=True, config={"staticPlot": True})
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{fonts}
html, body {{ margin: 0; background: {t.PAGE}; }}
#chart {{ width: {CHART_WIDTH}px; padding: {PAD}px; background: {t.PAGE}; font-family: {t.SANS_STACK};
         -webkit-font-smoothing: antialiased; }}
.title {{ font-size: 21px; font-weight: 600; letter-spacing: -0.01em; color: {t.INK}; line-height: 1.3; }}
.sub {{ margin-top: 4px; font-size: 14px; color: {t.MUTED}; line-height: 1.45; }}
.graph {{ margin-top: 14px; }}
.graph text {{ font-feature-settings: {t.NUMBER_FEATURES}; }}
</style></head><body><div id="chart"><div class="title">{title}</div><div class="sub">{subtitle}</div>
<div class="graph">{body}</div></div></body></html>"""


def charts(c: dict) -> list[tuple[str, str]]:
    main, k = c["main"], c["k"]
    return [
        ("backtest", chart_page(report.backtest_title(k), figures.backtest_bars(k))),
        ("prediction", chart_page(report.prediction_title(main.backtest), figures.prediction_by_month(main.backtest))),
        ("elasticity", chart_page(report.elasticity_title(main.elasticity), figures.elasticity_chart(main.elasticity))),
        ("cash-curve", chart_page(report.curve_title(c["example"]), figures.cash_curve(c["example"]))),
    ]


async def draw(pages: list[tuple[str, str]]) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    async with Browser() as page:
        await page.viewport(CHART_WIDTH + 2 * PAD, 900, SCALE)
        for name, html in pages:
            path = CACHE / f"{name}.html"
            path.write_text(html, encoding="utf-8")
            await page.open(path.as_uri())
            await page.until("document.fonts.status === 'loaded' && !!document.querySelector('.main-svg')")
            await asyncio.sleep(0.5)
            await page.shot("#chart", IMG / f"{name}.png")
            print(f"Saved docs/img/{name}.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lang", choices=list(READMES), default="en", help="README to update")
    parser.add_argument("--no-charts", action="store_true", help="only the README blocks")
    args = parser.parse_args()
    IMG.mkdir(parents=True, exist_ok=True)
    numbers = compute()
    if not args.no_charts:
        asyncio.run(draw(charts(numbers)))
    write_readme(READMES[args.lang], blocks(numbers, args.lang))
    print(f"Updated the generated blocks of {READMES[args.lang].name}")


if __name__ == "__main__":
    main()

