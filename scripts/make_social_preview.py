"""
The GitHub social preview (Settings -> Social preview): a 1280x640 PNG with the project name, the README's first
sentence and a fragment of the app screenshot docs/img/app-decisions.png.

    python scripts/make_social_preview.py                       # output/social-preview.png
    python scripts/make_social_preview.py --out some/dir/x.png

Drawn as an HTML page with Inter from the repo and the portfolio palette, saved by headless Chrome or Edge
(scripts/browser.py). Everything that matters stays at least 40 px from each edge, because sites crop the borders.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from browser import Browser  # noqa: E402

WIDTH, HEIGHT, MARGIN = 1280, 640, 56
FONT = ROOT / "ui" / "assets" / "fonts" / "inter-latin-wght-normal.woff2"
SHOT = ROOT / "docs" / "img" / "app-decisions.png"
SENTENCE = ("A tool that decides, for every slow-moving product of a fictional online shop, whether to mark it down, "
            "wait or sell it to an outlet.")
# The part of app-decisions.png shown in the card (pixels of the PNG): the four numbers and the top of the table.
CROP_LEFT, CROP_TOP, CROP_WIDTH = 236, 468, 2100


def page() -> str:
    card_width = WIDTH - 2 * MARGIN
    scale = card_width / CROP_WIDTH
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
@font-face {{ font-family: 'Inter'; font-weight: 100 900; src: url('{FONT.as_uri()}'); }}
* {{ margin: 0; box-sizing: border-box; }}
html, body {{ width: {WIDTH}px; height: {HEIGHT}px; overflow: hidden; background: #ffffff; }}
body {{ font-family: 'Inter', 'Segoe UI', sans-serif; color: #14232a; position: relative; }}
.text {{ position: absolute; left: {MARGIN}px; top: {MARGIN - 6}px; width: {card_width}px; }}
.eyebrow {{ font-size: 17px; font-weight: 600; letter-spacing: .12em; text-transform: uppercase; color: #006e79; }}
.eyebrow b {{ color: #c7692c; font-weight: 600; }}
h1 {{ font-size: 92px; font-weight: 750; letter-spacing: -.035em; line-height: 1; margin-top: 14px; }}
h1 em {{ font-style: normal; color: #006e79; }}
p {{ font-size: 27px; line-height: 1.32; color: #4a585e; margin-top: 18px; max-width: 1060px; }}
.card {{ position: absolute; left: {MARGIN}px; top: 318px; width: {card_width}px; height: {HEIGHT - 318 + 40}px;
  border: 1px solid #e5e9ea; border-radius: 12px; overflow: hidden; background: #fff;
  box-shadow: 0 18px 40px -18px rgba(20, 35, 42, .28); }}
.card img {{ position: absolute; transform-origin: 0 0; transform: scale({scale:.5f});
  left: {-CROP_LEFT * scale:.2f}px; top: {-CROP_TOP * scale + 30:.2f}px; }}
.bar {{ position: absolute; left: 0; right: 0; top: 0; height: 4px; background: #006e79; z-index: 1; }}
</style></head><body>
<div class="text">
  <div class="eyebrow">Portfolio project <b>·</b> Python <b>·</b> fictional shop</div>
  <h1>Dead <em>Stock</em></h1>
  <p>{SENTENCE}</p>
</div>
<div class="card"><div class="bar"></div><img src="{SHOT.as_uri()}" alt=""></div>
</body></html>"""


async def draw(out: Path) -> None:
    html = out.with_suffix(".html")
    html.write_text(page(), encoding="utf-8")
    async with Browser() as tab:
        await tab.viewport(WIDTH, HEIGHT, 1)
        await tab.open(html.as_uri())
        await tab.until("document.fonts.status === 'loaded' && document.querySelector('img').complete"
                        " && document.fonts.check('92px Inter')")
        await asyncio.sleep(0.3)
        await tab.shot("body", out)
    html.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "output" / "social-preview.png", help="PNG to write")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(draw(args.out))
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
