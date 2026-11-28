"""
Dead Stock: today's decision for every slow-moving product of the fictional shop Lumo, and the backtest behind it.

    python scripts/get_data.py          # once: Data-Generator v1.9.0, seeds 42 and 7, to data/raw/
    python main.py                      # seed 42: decisions, backtest, output/dead-stock-seed-42.xlsx
    python main.py --seed 7             # the shop used to tune the model
    python main.py --check              # the criteria of the project (two runs, the same numbers)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from dead_stock import cash, data, export, pipeline  # noqa: E402

OUTPUT = ROOT / "output"
PREDICTION_TOLERANCE = 0.10
# Decision of the user (2026-11-28, «1a»): the model must know its uncertainty. A fixed ±0.2 per category is a coin
# toss with about 50 markdowns (on seed 7 Office missed by 0.54 even with the true, uncut demand).
INTERVAL_SHARE = 0.90  # categories whose 95% interval holds the truth
MEAN_ERROR = 0.15  # mean absolute error of the elasticity


def checks(numbers: dict, again: dict) -> list[tuple[str, str, bool]]:
    """The criteria of the project description: (what, value, passed)."""
    ratio = numbers["prediction_ratio"]
    return [
        (f"categories with {pipeline.MIN_MARKDOWNS}+ markdowns whose 95% interval holds the true elasticity "
         f"(at least {INTERVAL_SHARE:.0%})",
         f"{numbers['elasticity_in_interval']} of {numbers['elasticity_categories']}",
         numbers["elasticity_in_interval"] >= INTERVAL_SHARE * numbers["elasticity_categories"]),
        (f"mean error of the elasticity (at most {MEAN_ERROR})", f"{numbers['elasticity_mean_abs_error']:.3f}",
         numbers["elasticity_mean_abs_error"] <= MEAN_ERROR),
        ("predicted / actual cash of the shop's markdowns of the last year",
         f"{ratio:.3f}", abs(ratio - 1) <= PREDICTION_TOLERANCE),
        ("cash of the model's decisions against doing nothing (on the truth)",
         f"{numbers['gain_vs_nothing']:+.2%}", numbers["gain_vs_nothing"] > 0),
        ("a second run gives the same numbers", "same" if numbers == again else "different", numbers == again),
    ]


def report(result: pipeline.Result) -> str:
    n = result.numbers()
    lines = [
        f"Lumo, seed {n['seed']}, {n['day']}: {n['slow_products']} slow or dead products, stock worth "
        f"{cash.pln(n['stock_value_slow'])} at purchase price.",
        f"Decisions: {n['decisions_markdown']} markdowns, {n['decisions_wait']} wait, {n['decisions_outlet']} to the "
        f"outlet; {cash.pln(n['cash_90_days'])} in {cash.HORIZON} days against {cash.pln(n['cash_90_days_wait'])} if "
        "all wait.",
        f"Backtest on {n['markdowns']} markdowns of the last year: predicted {cash.pln(n['predicted_sales'])}, "
        f"actual {cash.pln(n['actual_sales'])} ({n['prediction_ratio']:.1%}).",
    ]
    if "cash_model" in n:
        lines.append(f"On the truth: the model's decisions {n['gain_vs_nothing']:+.2%} against doing nothing, the "
                     f"shop's markdowns by eye {n['shop_vs_nothing']:+.2%}.")
    if "elasticity_max_error" in n:
        lines.append(f"Elasticity: largest error {n['elasticity_max_error']:.2f}, mean "
                     f"{n['elasticity_mean_abs_error']:.2f}, truth inside the 95% interval in "
                     f"{n['elasticity_in_interval']} of "
                     f"{n['elasticity_categories']} categories.")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=data.REPORT_SEED, help="shop to run (42 results, 7 tuning)")
    parser.add_argument("--check", action="store_true", help="check the criteria (runs twice)")
    args = parser.parse_args()

    result = pipeline.run(args.seed)
    print(report(result))
    names = data.load(args.seed)["product_data"].set_index("product_id")["product_name"]
    path = export.write(result, names, OUTPUT / f"dead-stock-seed-{args.seed}.xlsx")
    (OUTPUT / f"numbers-seed-{args.seed}.json").write_text(json.dumps(result.numbers(), indent=2), encoding="utf-8")
    pipeline.save(result)
    print(f"Saved {path.relative_to(ROOT)}")
    if not args.check:
        return 0
    again = pipeline.run(args.seed).numbers()
    rows = checks(result.numbers(), again)
    for label, value, passed in rows:
        print(f"[{'PASS' if passed else 'FAIL'}] {label}: {value}")
    print(f"{sum(p for *_, p in rows)} of {len(rows)} criteria passed")
    return 0 if all(p for *_, p in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
