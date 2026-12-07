"""POC 2 - Order robot (robotsparebinindustries.com).

Reads orders from a CSV over HTTP, places each one on a web shop, saves the
receipt as a PDF with a screenshot of the robot inside it, and zips all
receipts. The shop fails some orders on purpose, so the robot retries them.

Shows: browser, HTTP, CSV, PDF, files/zip, retries and error handling.
"""

import csv
import io
import shutil

import requests
from robocorp import browser, log
from robocorp.tasks import task
from RPA.PDF import PDF

from common import output_dir, setup_browser

ORDERS_URL = "https://robotsparebinindustries.com/orders.csv"
SHOP_URL = "https://robotsparebinindustries.com/#/robot-order"
MAX_ATTEMPTS = 5


@task
def order_robots():
    out = output_dir("poc2_order_robot")
    receipts = out / "receipts"
    shutil.rmtree(receipts, ignore_errors=True)
    receipts.mkdir()
    setup_browser()

    orders = get_orders()
    log.info(f"{len(orders)} orders to place")
    page = browser.goto(SHOP_URL)

    done, failed = 0, []
    for order in orders:
        number = order["Order number"]
        try:
            place_order(page, order)
            save_receipt(page, number, receipts)
            done += 1
        except Exception as error:  # one bad order must not stop the batch
            log.warn(f"Order {number} failed: {error}")
            failed.append(number)
            page.goto(SHOP_URL)
        finally:
            start_next_order(page)

    archive = shutil.make_archive(str(out / "receipts"), "zip", receipts)
    summary = f"Placed {done} of {len(orders)} orders. Failed: {failed or 'none'}\nZip: {archive}\n"
    (out / "summary.txt").write_text(summary, encoding="utf-8")
    log.info(summary)
    if failed:
        raise AssertionError(summary)


def get_orders():
    response = requests.get(ORDERS_URL, timeout=30)
    response.raise_for_status()
    return list(csv.DictReader(io.StringIO(response.text)))


def close_popup(page):
    ok = page.locator("button:text('OK')")
    if ok.count():
        ok.click()


def place_order(page, order):
    close_popup(page)
    page.select_option("#head", order["Head"])
    page.check(f"#id-body-{order['Body']}")
    page.fill("input[placeholder='Enter the part number for the legs']", order["Legs"])
    page.fill("#address", order["Address"])
    page.click("#preview")

    # The shop rejects some orders at random ("server error"): click again.
    for attempt in range(1, MAX_ATTEMPTS + 1):
        page.click("#order")
        if page.locator("#receipt").is_visible():
            return
        log.info(f"Order {order['Order number']}: shop error, retry {attempt}")
    raise RuntimeError(f"shop kept failing after {MAX_ATTEMPTS} tries")


def save_receipt(page, number, folder):
    pdf_path = folder / f"order_{number}.pdf"
    png_path = folder / f"order_{number}.png"

    html = page.locator("#receipt").inner_html()
    page.locator("#robot-preview-image").screenshot(path=str(png_path))

    pdf = PDF()
    pdf.html_to_pdf(html, str(pdf_path))
    pdf.add_files_to_pdf(files=[str(png_path)], target_document=str(pdf_path), append=True)
    png_path.unlink()


def start_next_order(page):
    another = page.locator("#order-another")
    if another.count() and another.is_visible():
        another.click()
