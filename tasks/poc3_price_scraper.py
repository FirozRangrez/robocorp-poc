"""POC 3 - Price monitor: web scraping to Excel (books.toscrape.com).

Same scenario as the n8n "Product Price Monitor" POC, so the two tools can be
compared side by side. Scrapes several catalogue pages, keeps a price history
between runs, flags price changes and writes an Excel report with three sheets.

Set POC_SIMULATE_DROPS=1 to lower a few prices on purpose, because the demo
site's prices never change.
"""

import json
import os
import random
import re
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from robocorp import browser, log
from robocorp.tasks import task

from common import output_dir, setup_browser

BASE = "https://books.toscrape.com/catalogue/page-{}.html"
PAGES = int(os.environ.get("POC_PAGES", "5"))
RATINGS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


@task
def price_monitor():
    out = output_dir("poc3_price_scraper")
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

    report = out / f"price_report_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    write_excel(report, books, changes)
    log.info(f"{len(books)} books, {len(changes)} price changes. Report: {report}")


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


def write_excel(path, books, changes):
    wb = Workbook()
    bold = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1F4E78")

    def sheet(ws, headers, rows):
        ws.append(headers)
        for cell in ws[1]:
            cell.font, cell.fill = bold, fill
        for row in rows:
            ws.append(row)
        for i, header in enumerate(headers, 1):
            ws.column_dimensions[get_column_letter(i)].width = max(12, min(60, len(header) + 4))
        ws.freeze_panes = "A2"

    ws = wb.active
    ws.title = "Summary"
    prices = [b["price"] for b in books]
    sheet(
        ws,
        ["Metric", "Value"],
        [
            ["Run time", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
            ["Books scraped", len(books)],
            ["Average price (GBP)", round(sum(prices) / len(prices), 2)],
            ["Cheapest (GBP)", min(prices)],
            ["Most expensive (GBP)", max(prices)],
            ["In stock", sum(b["in_stock"] for b in books)],
            ["Price changes since last run", len(changes)],
        ],
    )
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 22

    sheet(
        wb.create_sheet("Books"),
        ["Title", "Price (GBP)", "Rating", "In stock", "URL"],
        [[b["title"], b["price"], b["rating"], b["in_stock"], b["url"]] for b in books],
    )
    sheet(
        wb.create_sheet("Price changes"),
        ["Title", "Old price", "New price", "Change %", "URL"],
        [[c["title"], c["old_price"], c["price"], c["change_pct"], c["url"]] for c in changes],
    )
    wb.save(path)
