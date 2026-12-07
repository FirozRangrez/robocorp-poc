"""POC 1 - RPA Challenge (rpachallenge.com).

The classic UiPath benchmark: download an Excel file, then type 10 rows into a
web form whose fields move to a new place after every submit. The robot finds
each field by its stable attribute, not by position, so the moving layout does
not matter.

After the web part it also shows:
- API: each person is registered in a "CRM" with a REST POST (dummyjson.com,
  a free test API that answers like a real one: 201 Created + a new id).
  It is a simulation: nothing is stored and every new user gets id 209.
  POC 4 shows full CRUD against an API that really stores the data.
- Excel: results.xlsx with every row, its form result and its CRM id.
- Email: a summary with the Excel and a screenshot attached (see config.json).
"""

import time
from datetime import datetime

import requests
from robocorp import browser, excel, log
from robocorp.tasks import task

from api import post_json
from common import output_dir, setup_browser
from reporting import html_table, send_email, write_excel

URL = "https://rpachallenge.com/"
EXCEL_URL = "https://rpachallenge.com/assets/downloadFiles/challenge.xlsx"
CRM_API = "https://dummyjson.com/users/add"  # free test API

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

    # API part: register every person in the "CRM" over REST.
    crm = [register_in_crm(row) for row in rows]

    # Excel part
    headers = list(FIELDS) + ["Form", "CRM id", "CRM status"]
    table = [[row[c] for c in FIELDS] + ["submitted", c["id"], c["status"]] for row, c in zip(rows, crm)]
    report = write_excel(
        out / "results.xlsx",
        {
            "Summary": (
                ["Metric", "Value"],
                [
                    ["Run time", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
                    ["Site result", result],
                    ["Robot typing time (s)", round(seconds, 2)],
                    ["Rows in Excel", len(rows)],
                    ["Registered in CRM API", sum(c["status"].startswith("created") for c in crm)],
                ],
            ),
            "People": (headers, table),
        },
    )

    # Email part
    passed = "100%" in result
    send_email(
        subject=f"[Robocorp POC 1] RPA Challenge {'PASSED' if passed else 'FAILED'}: {len(rows)} forms",
        html=(
            f"<p>The robot filled <b>{len(rows)}</b> web forms in <b>{seconds:.2f} s</b>.</p>"
            f"<p>Site result: <b>{result}</b></p>"
            f"<p>CRM API: {sum(c['status'].startswith('created') for c in crm)} of {len(crm)} people registered.</p>"
            + html_table(["Name", "Company", "CRM id"], [[f"{r['First Name']} {r['Last Name']}", r["Company Name"], c["id"]] for r, c in zip(rows, crm)])
            + "<p>Details are in the attached Excel.</p>"
        ),
        attachments=[report, out / "result.png"],
        out=out,
    )

    if not passed:
        raise AssertionError(f"Challenge not fully passed: {result}")


def register_in_crm(row):
    """POST one person to the CRM API; a failure is recorded, not fatal."""
    body = {
        "firstName": row["First Name"],
        "lastName": row["Last Name"],
        "email": row["Email"],
        "phone": str(row["Phone Number"]),
        "address": {"address": row["Address"]},
        "company": {"name": row["Company Name"], "title": row["Role in Company"]},
    }
    try:
        created = post_json(CRM_API, body)
        return {"id": created["id"], "status": "created (test API, id is simulated)"}
    except Exception as error:  # noqa: BLE001 - one bad record must not stop the batch
        log.warn(f"CRM API failed for {row['Email']}: {error}")
        return {"id": "", "status": f"error: {error}"}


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
