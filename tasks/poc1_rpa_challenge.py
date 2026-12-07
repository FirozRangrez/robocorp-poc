"""POC 1 - RPA Challenge (rpachallenge.com).

The classic UiPath benchmark: download an Excel file, then type 10 rows into a
web form whose fields move to a new place after every submit. The robot finds
each field by its stable attribute, not by position, so the moving layout does
not matter.
"""

import time

import requests
from robocorp import browser, excel, log
from robocorp.tasks import task

from common import output_dir, setup_browser

URL = "https://rpachallenge.com/"
EXCEL_URL = "https://rpachallenge.com/assets/downloadFiles/challenge.xlsx"

# Excel column -> the form field's ng-reflect-name attribute
FIELDS = {
    "First Name": "labelFirstName",
    "Last Name": "labelLastName",
    "Company Name": "labelCompanyName",
    "Role in Company": "labelRole",
    "Address": "labelAddress",
    "Email": "labelEmail",
    "Phone Number": "labelPhone",
}


@task
def rpa_challenge():
    out = output_dir("poc1_rpa_challenge")
    setup_browser()

    rows = download_rows(out)
    log.info(f"Loaded {len(rows)} rows from challenge.xlsx")

    page = browser.goto(URL)
    page.click("button:text('Start')")

    started = time.perf_counter()
    for row in rows:
        fill_one_form(page, row)
    seconds = time.perf_counter() - started

    result = page.locator(".message2").inner_text()
    log.info(f"Site result: {result}")
    log.info(f"Robot typing time: {seconds:.2f} s")
    page.screenshot(path=str(out / "result.png"), full_page=True)
    (out / "result.txt").write_text(f"{result}\nRobot typing time: {seconds:.2f} s\n", encoding="utf-8")

    if "100%" not in result:
        raise AssertionError(f"Challenge not fully passed: {result}")


def download_rows(out):
    path = out / "challenge.xlsx"
    response = requests.get(EXCEL_URL, timeout=30)
    response.raise_for_status()
    path.write_bytes(response.content)

    table = excel.open_workbook(path).worksheet(0).as_table(header=True)
    # The file's header row has stray spaces ("Last Name "), so clean the keys.
    return [{str(k).strip(): v for k, v in row.items() if k} for row in table]


def fill_one_form(page, row):
    for column, field in FIELDS.items():
        page.fill(f"input[ng-reflect-name='{field}']", str(row[column]))
    page.click("input[type='submit']")
