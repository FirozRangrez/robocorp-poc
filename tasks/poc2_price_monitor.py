"""POC 2 - Price monitor: web scraping to Excel (books.toscrape.com).

Same scenario as the n8n "Product Price Monitor" POC, so the two tools can be
compared side by side. Scrapes several catalogue pages, keeps a price history
between runs, flags price changes and writes an Excel report with three sheets.

It also shows:
- API: today's GBP -> INR rate from a free exchange-rate API (frankfurter.dev),
  so every price is also given in rupees.
- Excel: a 3-sheet report (Summary, Books, Price changes).
- Email: a summary with the biggest price changes and the Excel attached.

Set POC_SIMULATE_DROPS=1 to lower a few prices on purpose, because the demo
site's prices never change.
"""

import json
import os
import random
import re
from datetime import datetime

from robocorp import browser, log
from robocorp.tasks import task

from api import get_json
from common import output_dir, setup_browser
from reporting import html_table, send_email, write_excel

BASE = "https://books.toscrape.com/catalogue/page-{}.html"
PAGES = int(os.environ.get("POC_PAGES", "5"))
RATE_API = "https://api.frankfurter.dev/v1/latest"
RATINGS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


@task
def price_monitor():
    out = output_dir("poc2_price_monitor")
    history_file = out / "price_history.json"
    setup_browser()

    books = []
    page = browser.page()
    for number in range(1, PAGES + 1):
        page.goto(BASE.format(number))
        books.extend(read_page(page))
        log.info(f"Page {number}: {len(books)} books so far")

    history = json.loads(history_file.read_text(encoding="utf-8")) if history_file.exists() else {}
    real_prices = {b["title"]: b["price"] for b in books}
    if os.environ.get("POC_SIMULATE_DROPS") == "1":
        simulate_drops(books)  # report only; the history keeps the real prices

    changes = find_changes(books, history)
    history_file.write_text(json.dumps(real_prices, indent=1), encoding="utf-8")

    # API part: exchange rate
    rate = get_json(RATE_API, params={"base": "GBP", "symbols": "INR"})
    inr = rate["rates"]["INR"]
    log.info(f"1 GBP = {inr} INR (rate date {rate['date']})")

    # Excel part
    report = out / f"price_report_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    write_report(report, books, changes, inr, rate["date"])
    log.info(f"{len(books)} books, {len(changes)} price changes. Report: {report}")

    # Email part
    drops = [c for c in changes if c["change_pct"] < 0]
    top = changes[:10]
    send_email(
        subject=f"[Robocorp POC 2] Price monitor: {len(drops)} price drops in {len(books)} books",
        html=(
            f"<p>Scraped <b>{len(books)}</b> books. Exchange rate today: 1 GBP = <b>{inr}</b> INR.</p>"
            + (
                "<p><b>Price changes since the last run:</b></p>"
                + html_table(
                    ["Title", "Old (GBP)", "New (GBP)", "New (INR)", "Change %"],
                    [[c["title"], c["old_price"], c["price"], round(c["price"] * inr, 2), c["change_pct"]] for c in top],
                )
                if top
                else "<p>No price changes since the last run.</p>"
            )
            + "<p>The full report is attached.</p>"
        ),
        attachments=[report],
        out=out,
    )


def read_page(page):
    books = []
    for card in page.locator("article.product_pod").all():
        rating_class = card.locator("p.star-rating").get_attribute("class") or ""
        price_text = card.locator("p.price_color").inner_text()
        books.append(
            {
                "title": card.locator("h3 a").get_attribute("title"),
                "price": float(re.sub(r"[^\d.]", "", price_text)),
                "rating": RATINGS.get(rating_class.replace("star-rating", "").strip(), 0),
                "in_stock": "In stock" in card.locator("p.availability").inner_text(),
                "url": page.url.rsplit("/", 1)[0] + "/" + card.locator("h3 a").get_attribute("href"),
            }
        )
    return books


def simulate_drops(books):
    for book in random.sample(books, k=min(5, len(books))):
        book["price"] = round(book["price"] * random.uniform(0.6, 0.9), 2)
    log.info("Simulated 5 price drops")


def find_changes(books, history):
    changes = []
    for book in books:
        old = history.get(book["title"])
        if old is not None and old != book["price"]:
            change = round((book["price"] - old) / old * 100, 1)
            changes.append({**book, "old_price": old, "change_pct": change})
    return sorted(changes, key=lambda c: c["change_pct"])


def write_report(path, books, changes, inr, rate_date):
    prices = [b["price"] for b in books]
    write_excel(
        path,
        {
            "Summary": (
                ["Metric", "Value"],
                [
                    ["Run time", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
                    ["Books scraped", len(books)],
                    ["GBP -> INR rate (API)", f"{inr} (date {rate_date})"],
                    ["Average price (GBP)", round(sum(prices) / len(prices), 2)],
                    ["Average price (INR)", round(sum(prices) / len(prices) * inr, 2)],
                    ["Cheapest (GBP)", min(prices)],
                    ["Most expensive (GBP)", max(prices)],
                    ["In stock", sum(b["in_stock"] for b in books)],
                    ["Price changes since last run", len(changes)],
                ],
            ),
            "Books": (
                ["Title", "Price (GBP)", "Price (INR)", "Rating", "In stock", "URL"],
                [[b["title"], b["price"], round(b["price"] * inr, 2), b["rating"], b["in_stock"], b["url"]] for b in books],
            ),
            "Price changes": (
                ["Title", "Old price (GBP)", "New price (GBP)", "New price (INR)", "Change %", "URL"],
                [[c["title"], c["old_price"], c["price"], round(c["price"] * inr, 2), c["change_pct"], c["url"]] for c in changes],
            ),
        },
    )
