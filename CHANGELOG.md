# Changelog of Dead Stock

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [1.0.1] - 2026-12-31

### Added

- `scripts/make_social_preview.py` draws the GitHub social preview image (1280x640 PNG).

### Security

- pyarrow moves from 18.1 to 26.0.1. Versions below 26.0.1 have a memory-safety hole in the Brotli decoder
  (CVE-2026-111497, GHSA-9v8h-qqgm-4m35) that a crafted Parquet file can reach. The project reads only the files it
  generates itself, and its results are the same as before. To update, run `pip install -r requirements.txt` again.

## [1.0.0] - 2026-11-28

### Added
- Data from Data-Generator v1.9.0 (stockouts and markdowns on, seeds 42 and 7): `scripts/get_data.py`, and a cut of
  two categories in `data/sample/` for the tests.
- The daily history of every product with SQL in DuckDB: stock, sales, list price and the markdown of every day.
- Price elasticity by category: a Poisson regression with a level per product and per category-month, EM for the
  days that ended with an empty shelf, a bootstrap over products and empirical Bayes for small categories.
- The demand of every product at the regular price (gamma-Poisson pulled towards its category, season, trend and a
  calibration on the markdowns of the year before) and the decision for every slow product: a markdown on a grid of
  depths, wait or the outlet now, with the cash in 90 days and a one-sentence reason.
- The backtest on the shop's markdowns of the last year: predicted against actual cash, and the decisions valued on
  the truth against changing nothing and the shop's markdowns by eye.
- `python main.py` and `python main.py --check`, the decision list as an Excel file, a Dash app with Mantine in the
  portfolio look, the README in English and Polish with charts from the app's figures.
