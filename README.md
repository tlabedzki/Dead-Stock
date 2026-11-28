# Dead Stock

[![Tests](https://github.com/tlabedzki/Dead-Stock/actions/workflows/tests.yml/badge.svg)](https://github.com/tlabedzki/Dead-Stock/actions/workflows/tests.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
[![Release](https://img.shields.io/github/v/release/tlabedzki/Dead-Stock)](https://github.com/tlabedzki/Dead-Stock/releases)
[![Polski](docs/img/flag-pl.svg "Polski")](READMEPL.md)

A tool that decides, for every slow-moving product of a fictional online shop, whether to mark it down, wait or sell
it to an outlet.

**Problem.** Stock that does not sell ties up cash and space. A shop manager marks such products down "by eye": too
little and nothing moves, too much and the margin is gone, and nobody checks afterwards whether the markdown paid
off.

**Approach.** The model learns from the shop's own markdowns how strongly each category answers a price cut, prices
every option for every slow product in cash, and replays the past year against an answer key nobody in a real shop
has.

<!-- generated:result -->
**Result.** At the end of 2024, 484 products do not sell, holding stock worth 2.97 M PLN at purchase price. Replaying
the shop's 1,518 markdowns of 2024, the model predicted 88% of the cash they brought, and its decisions give +0.06%
against changing nothing; the shop's markdowns by eye gave −2.3%.
<!-- /generated:result -->

![The decision list of the app: every slow product with its decision, cash in 90 days and a one-sentence reason](docs/img/app-decisions.png)

**Stack:** Python · pandas · NumPy · SciPy · DuckDB · Plotly · Dash · pytest

<!-- generated:summary -->
- **What worked:** the elasticity of 13 of 13 categories lies inside its 95% interval, and the model avoids the loss of
  the shop's markdowns by eye.
- **What missed:** the forecast reached 87.7% of the cash the markdowns brought (the bar is 90%), and the gain of the
  decisions is small (+0.06%): a slow product sells a few units a year.
<!-- /generated:summary -->

## 1. The situation: a shop with stock that does not sell

Lumo is a fictional Polish online shop with 2,000 products and four years of orders. Its buyer orders "by eye", so
some products pile up, and some get withdrawn with units left. Once a week a manager marks down the products whose
stock would last more than half a year; six weeks before a product is withdrawn its stock goes on clearance, and an
outlet buys what is left for 30% of the purchase price. The owner's questions:

| Question | Method and tables | Answer to check against |
|---|---|---|
| Which products do not sell, and how much cash sits in them? | Days of cover and days since the last sale on `stock_movement_data` (chapter 3) | – (definitions of the project) |
| How much more does a product sell at 30% off? | Price elasticity by category from the shop's own price changes and markdowns (chapter 4) | `true_elasticity` in `markdown_data` |
| Mark it down, wait or send it to the outlet? | Cash in 90 days of every option (chapter 5) | `true_uplift` and the lost demand in `lost_demand_data` |
| Did the shop's markdowns pay off, and would the model have done better? | Backtest on the 2024 markdowns (chapter 6) | `true_uplift` |

## 2. How we know the truth

The data come from [Data-Generator](https://github.com/tlabedzki/Data-Generator) v1.9.0, which simulates the shop day
by day and writes down what really drives demand. Two columns of `markdown_data` and one table are the answer key:

- `true_elasticity`: how strongly the product's category answers a price change. 1.2 means that a price 10% lower
  sells about 13% more units.
- `true_uplift`: how many times more the product sold during a markdown than it would have at its regular price.
- `lost_demand_data`: the order lines customers could not place because the shelf was empty. A shop never sees them.

The model reads none of them: `data.load` drops them, and only the check (`python main.py --check`) and the backtest
valuation read them. Every threshold of the model was set on a second shop (seed 7, the same settings with other
random numbers); the shop the README reports on (seed 42) was run once, after the method was frozen, as a control.

## 3. Which stock does not sell?

**Question.** Which products tie up cash, and how much?

**What we did.** For every product with stock at the end of 2024 the model counts the days since its last sale and
its days of cover: the stock divided by the expected sales a day at the regular price. A product is dead after 90 days
without a sale and slow when its stock would last more than 180 days. Expected sales come only from days with stock
on the shelf: a sold-out day says nothing about how many units customers wanted.

**Result.**

<!-- generated:detect -->
On 31 December 2024, 484 products move slowly, 120 of them with no sale in 90 days: 4,848 units worth 2.97 M PLN at
purchase price.
<!-- /generated:detect -->

**What it means for the shop.** This is the list the manager works through; the next chapters price each product on
it.

## 4. How strongly does demand answer a price cut?

**Question.** If a product costs 30% less, how many more units sell?

**What we did.** A Poisson regression on the daily sales of every product, with one level per product and one per
category and month, so that the price effect, the elasticity, comes only from changes of a product's own price: its
markdowns and its regular price changes. Days that ended with an empty shelf are treated as cut off: demand was at
least what sold, and the fit fills in the rest (the EM algorithm). Small categories are pulled towards the average of
all categories in proportion to their noise (empirical Bayes), and a bootstrap over products gives each estimate a 95%
interval.

**How we check it.** Against `true_elasticity`, in two ways: does the 95% interval of each category hold the truth,
and how far off are the estimates on average. An error of 0.2 is the gap between 30% off selling 1.6 and 1.7 times as
much.

**Result.**

<!-- generated:elasticity -->
The mean elasticity error is 0.07 and the largest 0.19 (Baby & Kids, 254 markdowns). Electronics has the most markdowns
(1,616): 1.65 against the truth of 1.60.

![Clothing answers a price cut the most: 1.76](docs/img/elasticity.png)
<!-- /generated:elasticity -->

**What it means for the shop.** The shop's own markdowns are enough to know how deep a markdown has to go in each
category; small categories need more history before their number can be trusted.

## 5. Mark it down, wait or send it to the outlet?

**Question.** What should happen to each slow product today?

**What we did.** For every product the model prices 15 options, from the regular price to 70% off in steps of 5%,
plus selling everything to the outlet now. The cash of an option over 90 days is: the units the stock can sell at
that price (at most the stock), times the price without VAT and what the shop keeps after discounts, cancellations and
returns, plus what the outlet pays for the units left at the end, minus the cost of holding the stock (25% of its
value a year, a figure of the shop). A markdown or the outlet has to bring at least 10% more than waiting; a smaller
gain on a product that sells a few units a year is mostly noise.

**Result.**

<!-- generated:decision -->
Decisions for 31 December 2024: 37 markdowns, 427 wait and 20 to the outlet, 1.38 M PLN in 90 days, 21.6 k PLN more than
if all wait. For example Dress Mango Premium Linen (44 units) brings 11,861 PLN at 50% off and 9,621 PLN at the regular
price.

![50% off brings the most: 11,861 PLN in 90 days](docs/img/cash-curve.png)
<!-- /generated:decision -->

**What it means for the shop.** Most slow products should simply wait; the list points at the few where a markdown
or the outlet clearly pays, and says why in one sentence.

## 6. Would it have worked in 2024?

**Question.** Does the model predict what a markdown brings, and do its decisions beat the shop's?

**What we did.** Once a month the model was fitted only on the history before that month. For every markdown the
shop started in 2024 it predicted, from the day before, the cash at the shop's depth over the same days. Its
predictions of the slow products are corrected by the ratio of actual to predicted cash of the 2023 markdowns: the
shop marks a product down after a slow spell, so its recent sales understate what it sells next.

**How we check it.** Predicted against actual cash (order lines of those days). The decisions are valued on the
truth: the demand customers showed, sold units plus lost demand, divided by `true_uplift` is the demand at the regular
price, so every option (the model's choice, the shop's depth "by eye", changing nothing) is valued on the same days,
stock and customers.

**Result.**

<!-- generated:backtest -->
Predicted 2.62 M PLN against 2.99 M PLN actual (87.7%; calibration from 2023: 1.02): 89.8% for the markdowns of slow
stock and 57.5% for the 81 clearances of products being withdrawn. On the truth: changing nothing 5.33 M PLN, the shop's
markdowns 5.20 M PLN (−2.3%), the model's decisions 5.33 M PLN (+0.06%).

![The shop's markdowns by eye cost 2.3% of the cash; the model keeps it](docs/img/backtest.png)

![The model predicts 88% of the cash the markdowns brought](docs/img/prediction.png)
<!-- /generated:backtest -->

**What it means for the shop.** Markdowns by eye lose money on slow products; deciding with the price response and
the outlet in mind keeps it. The forecast of the cash runs low, so the shop should plan it with a margin.

## 7. Analysis against the truth

<!-- generated:verdicts -->
| Criterion (project description) | Seed 7 (tuning) | Seed 42 (control) |
|---|---|---|
| Truth inside the 95% interval in 90%+ of categories with 30+ markdowns | 15 / 15 (pass) | 13 / 13 (pass) |
| Mean elasticity error at most 0.15 | 0.089 (pass) | 0.065 (pass) |
| Predicted / actual cash of the 2024 markdowns within ±10% | 91.3% (pass) | 87.7% (fail) |
| Decisions beat changing nothing | +0.24% (pass) | +0.06% (pass) |
| Largest elasticity error (the old ±0.2 criterion, for reference) | 0.254 | 0.189 |
| The shop's markdowns by eye against changing nothing (for reference) | −4.7% | −2.3% |
<!-- /generated:verdicts -->

**Why the elasticity criterion changed.** The project description asked for every category with 30 or more markdowns
to be within ±0.2 of the truth. With about 50 markdowns that is down to luck: on the tuning shop, Office missed by
0.54 even when the model was handed the true, uncut demand from the answer key. Since 28 November 2026 the check asks
whether the model knows its uncertainty instead: the truth inside the 95% interval in at least 90% of those categories
and a mean error of at most 0.15. The table keeps the largest error for reference.

**Where it went wrong and what it teaches.**

- On the tuning shop the first estimates of the elasticity came out clearly too low: deep markdowns sell out, and a
  day with an empty shelf hides how many units customers wanted. Treating those days as cut off (EM) closed most of
  the gap. Lesson: in stock data, units sold understate what customers wanted.
- Without the calibration the forecast of a marked-down product was well below what it sold. The shop marks products
  down after a slow spell, so their recent sales are the bottom of their normal range.
- On the control shop the forecast still came out below the bar, mostly for clearances of products being withdrawn.
  A calibration from one year did not carry over to the next; the tuning shop had passed only just. The method was not
  tuned again after the control run.
- Categories with few markdowns miss by the most, on the tuning shop even when the model was handed the lost demand
  from the answer key. Their 95% interval is wide, so the app shows how unsure the number is.
- Handed the true demand of each markdown, the decisions would gain several times more. What holds them back is how
  little a slow product sells.
- Building it found a flaw in the data: in small categories Data-Generator gave a markdown less than its true uplift.
  It was fixed in Data-Generator v1.9.0 before the release.

The answer key grades every number above, including the ones where the method falls short. Because the check can
fail, a pass carries weight.

## 8. Takeaways and limitations

**Recommendations.**

1. Mark down only where the cash of the markdown beats waiting by a clear margin; for most slow products waiting is
   the better choice.
2. Price the outlet in: for a product nobody buys, the outlet today beats the outlet in three months by the holding
   cost.
3. Learn the price response from the shop's own markdowns and keep the depths varied, so the next estimate is better.

**Limitations.** The data are synthetic: in Data-Generator a markdown works the same way in every month and nothing
else (advertising, competitors, a newer model) changes demand during it. The method was tuned on one shop
(seed 7) and checked once on another (seed 42). The 90-day horizon, the 10% bar and the holding cost are choices of the
project. In a real shop there is no `true_uplift`: the check would be a planned test, with some slow products marked
down at random depths and some left alone.

## Quickstart

You need Git and Python 3.11. Clone the repository:

```bash
git clone https://github.com/tlabedzki/Dead-Stock.git
cd Dead-Stock
```

<details><summary>Create and activate a virtual environment with Python 3.11 (Windows, macOS and Linux)</summary>

Naming the version picks Python 3.11 even if another one is the default.

| Step | Windows (PowerShell) | macOS and Linux |
|---|---|---|
| Create | `py -3.11 -m venv .venv` | `python3.11 -m venv .venv` |
| Activate | `.venv\Scripts\Activate.ps1` | `source .venv/bin/activate` |
| Check | `python --version` prints `Python 3.11.x` | `python --version` prints `Python 3.11.x` |

If PowerShell says that running scripts is disabled, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once
and activate again.

</details>

Then install the packages, get the data and run:

```bash
pip install -r requirements.txt
python scripts/get_data.py
python main.py
```

`get_data.py` clones Data-Generator v1.9.0 and generates both shops into `data/raw/` (about three minutes).
`main.py` prints the result for seed 42 and saves the decision list to `output/dead-stock-seed-42.xlsx` (about four
minutes); `python main.py --check` also checks the criteria of chapter 7.

### App

`python -m ui.app` opens the decision list, one product with its cash curve and last year, the 2024 replay and the
elasticity at http://127.0.0.1:8050 (Ctrl+C stops it). It reads the run `main.py` saved, so start `main.py` first.

## Data

Synthetic, from [Data-Generator](https://github.com/tlabedzki/Data-Generator) v1.9.0 (MIT): 2,000 products, 400,000
order lines, 2021-2024, stockouts and markdowns on, seeds 42 and 7. `scripts/get_data.py` regenerates them; nothing is
downloaded but the generator. Products carry real brand names as labels only; Lumo, its prices and its sales are
fictional. `data/sample/` holds the products of two categories of seed 42 for the tests.

```mermaid
erDiagram
    product_data ||--o{ order_data : "is sold in"
    product_data ||--o{ stock_movement_data : "moves in"
    product_data ||--o{ price_history : "is priced in"
    product_data ||--o{ markdown_data : "is marked down in"
    product_data ||--o{ outlet_data : "is sold to the outlet in"
    product_data ||--o{ lost_demand_data : "is missing in"
    order_data ||--o| return_data : "comes back in"
    product_data {
        int product_id PK
        string category
    }
    markdown_data {
        int markdown_id PK
        int product_id FK
        float markdown_rate
        float true_uplift "truth"
    }
    stock_movement_data {
        int stock_movement_id PK
        int product_id FK
        int stock_after
    }
    lost_demand_data {
        int product_id FK
        int quantity "truth"
    }
```

The columns of every table: [Data-Generator, docs/columns.md](https://github.com/tlabedzki/Data-Generator/blob/main/docs/columns.md).

## Why these tools

One run reads four years of one shop with 2,000 products on one machine: a row per product and day built from the
stock movements, a model fitted 25 times (once a month for two years, then on all history) and one decision list.
A fresh clone rebuilds everything without a server, an account or a key.

| Tool | What it does here and why it fits | Alternative considered |
|---|---|---|
| DuckDB | Turns the stock movements, prices and markdowns into one row per product and day with SQL on the Parquet tables, without a database to set up. | pandas alone: the day grid and the forward-filled stock as chains of groupby, harder to read; SQLite: the tables would have to be loaded first. |
| NumPy and SciPy | The Poisson regression with a level per product and per category-month: closed-form updates fit 2,000 products in about a second, so a bootstrap and monthly refits stay fast. | statsmodels: a regression per markdown was far noisier on the tuning shop (one slow product sells about one unit in a markdown), and a GLM with 2,000 product columns would be slow. |
| A grid of depths | 15 depths and the outlet give the whole cash curve the app draws. | SciPy `minimize_scalar`: one point and no curve, and it can stall on the steps of rounded prices. |
| Dash with Mantine, Plotly | The app and the README charts in the look of the other portfolio projects, from the same figure code. | – (the portfolio's design rule) |
| openpyxl | The decision list as an Excel file, as in Purchase Planner. | – |
| Data-Generator | Synthetic data with an answer key for every markdown. | – (the portfolio's data rule) |

## Project structure

<details><summary>Show the tree</summary>

```
main.py                 decision list, backtest, --check
src/dead_stock/         data, daily history, elasticity, cash and decisions, backtest, pipeline, report, figures
ui/                     Dash app with Mantine
scripts/                data, sample, README charts, screenshots
data/sample/            a cut of the data for the tests
docs/img/               charts and screenshots for the README
tests/                  pytest tests
```

</details>

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

35 tests (about 40 seconds) run on the sample: the daily history against the stock movements, the regression on
data with a known elasticity, the cash of an option, the decisions, the backtest, the Excel file, the app's callbacks
and the look of the app. `python main.py --check` checks the criteria on the full data.

## License

MIT, see [LICENSE](LICENSE). [Changelog](CHANGELOG.md).

README last updated: 2026-11-28
