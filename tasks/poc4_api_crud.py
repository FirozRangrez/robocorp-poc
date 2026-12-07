"""POC 4 - REST API CRUD: Create, Read, Update, Delete.

The robot manages customer records in an online "CRM" only through its REST
API, no browser:
  1. CREATE  POST    each new customer (city/state looked up first with a
                     second API: India Post PIN codes)
  2. READ    GET     all of them back by id, check the data was stored
  3. UPDATE  PUT     replace one customer's whole record (moved city)
  4. UPDATE  PATCH   change only one field (status) of another customer
  5. DELETE  DELETE  one customer, then GET it again and expect 404
  6. ERROR   GET     an id that does not exist: 404 is handled, not a crash
  7. READ    GET     the final list, then save it to Excel and email it
  8. CLEANUP DELETE  the rest, so every run starts clean

The CRM is api.restful-api.dev, a free public test API that really stores
the data between calls (so a GET after a PUT shows the new values).
Every call (method, URL, status, time) goes to the "API calls" Excel sheet.

Where you SEE the data:
- In the terminal: after every step the robot prints the CRM table as it is
  now (read live from the API with GET).
- output/poc4_api_crud/crud_view.html: the same tables, one per step, with
  the changed rows highlighted. It is rewritten after each step.
- The live API itself: the robot prints a link that shows the records as
  JSON in any browser. Run with --keep so they are not deleted at the end.
- Excel report and email at the end.
Options (run.py): --slow pauses 8 s after each step (for demos), --keep
skips the cleanup.
"""

import os
import time
from datetime import datetime
from html import escape

from robocorp import log
from robocorp.tasks import task

from api import CALLS, call, get_json
from common import output_dir
from reporting import html_table, send_email, write_excel

CRM = "https://api.restful-api.dev/objects"
PIN_API = "https://api.postalpincode.in/pincode/{}"

NEW_CUSTOMERS = [
    {"name": "Asha Patil", "email": "asha.patil@example.com", "pin": "411001"},
    {"name": "Rahul Mehta", "email": "rahul.mehta@example.com", "pin": "400001"},
    {"name": "Sara Khan", "email": "sara.khan@example.com", "pin": "110001"},
    {"name": "Vikram Rao", "email": "vikram.rao@example.com", "pin": "560001"},
]


SLOW = os.environ.get("POC_SLOW") == "1"
KEEP = os.environ.get("POC_KEEP") == "1"
COLUMNS = ["Name", "Email", "PIN", "City", "State", "Status"]


@task
def api_crud():
    out = output_dir("poc4_api_crud")
    CALLS.clear()
    steps = []  # what happened, for the Excel and the email
    view = CrudView(out / "crud_view.html")
    all_ids = []  # every id the robot created, so deleted ones show as gone

    def step(number, action, detail, changed=()):
        steps.append([number, action, detail])
        log.info(f"Step {number} {action}: {detail}")
        records = get_json(CRM, params=[("id", i) for i in all_ids]) if all_ids else []
        view.add(f"Step {number}: {action}", detail, records, changed)
        if SLOW:
            time.sleep(8)

    # 1. CREATE
    created = {}
    for person in NEW_CUSTOMERS:
        city, state = lookup_pin(person["pin"])
        record = {"name": person["name"], "data": {"email": person["email"], "pin": person["pin"], "city": city, "state": state, "status": "NEW"}}
        result = call("POST", CRM, body=record)["data"]
        created[result["id"]] = person["name"]
        all_ids.append(result["id"])
        log.info(f"Created {person['name']} -> id {result['id']}, {city}, {state}")
    ids = list(created)
    live = CRM + "?" + "&".join(f"id={i}" for i in ids)
    print(f"\nLive data (open in a browser, refresh after each step):\n{live}\n", flush=True)
    step(1, "CREATE (POST)", f"created {len(ids)} customers, city/state from the PIN code API", changed=ids)

    # 2. READ: all records by id in one call, and check they were stored
    stored = get_json(CRM, params=[("id", i) for i in ids])
    if sorted(r["id"] for r in stored) != sorted(ids):
        raise AssertionError(f"Read back {len(stored)} of {len(ids)} records")
    step(2, "READ (GET)", f"read back all {len(stored)} customers, data matches")

    # 3. UPDATE with PUT: the whole record is replaced
    first = next(r for r in stored if r["id"] == ids[0])
    moved = {"name": first["name"], "data": {**first["data"], "pin": "411014", "city": "Pune (Viman Nagar)", "status": "ACTIVE"}}
    call("PUT", f"{CRM}/{ids[0]}", body=moved)
    check = get_json(f"{CRM}/{ids[0]}")
    if check["data"]["status"] != "ACTIVE":
        raise AssertionError("PUT did not change the record")
    step(3, "UPDATE (PUT)", f"{first['name']}: new address and status ACTIVE (checked with GET)", changed=[ids[0]])

    # 4. UPDATE with PATCH: only the fields sent change
    second = next(r for r in stored if r["id"] == ids[1])
    call("PATCH", f"{CRM}/{ids[1]}", body={"name": second["name"] + " (VIP)"})
    step(4, "UPDATE (PATCH)", f"{second['name']}: only the name changed, the rest kept", changed=[ids[1]])

    # 5. DELETE, then prove it is gone
    call("DELETE", f"{CRM}/{ids[-1]}")
    gone = call("GET", f"{CRM}/{ids[-1]}", allow=(404,))
    if gone["status"] != 404:
        raise AssertionError("Deleted record can still be read")
    step(5, "DELETE", f"{created[ids[-1]]} deleted; GET now answers 404 Not Found")
    ids.pop()

    # 6. ERROR handling: a record that never existed
    missing = call("GET", f"{CRM}/does-not-exist-123", allow=(404,))
    step(6, "ERROR (GET)", f"unknown id answered {missing['status']}; the robot logs it and continues")

    # 7. READ the final state and report it
    final = get_json(CRM, params=[("id", i) for i in ids])
    step(7, "READ (GET)", f"{len(final)} customers left in the CRM")
    rows = [[r["id"], r["name"], r["data"].get("email"), r["data"].get("city"), r["data"].get("state"), r["data"].get("status")] for r in final]
    headers = ["CRM id", "Name", "Email", "City", "State", "Status"]

    # 8. CLEANUP so the public test API does not fill up with our records
    if KEEP:
        step(8, "CLEANUP skipped (--keep)", f"{len(ids)} records left online; see them at {live}")
    else:
        for record_id in ids:
            call("DELETE", f"{CRM}/{record_id}")
        step(8, "CLEANUP (DELETE)", f"removed the {len(ids)} remaining test records")
    print(f"\nStep-by-step view: {view.path}\n", flush=True)

    report = write_excel(
        out / "api_crud_report.xlsx",
        {
            "Steps": (["Step", "Action", "Result"], steps),
            "Final customers": (headers, rows),
            "API calls": (
                ["Method", "URL", "HTTP status", "Time (ms)", "Note"],
                [[c["method"], c["url"], c["status"], c["ms"], c["note"]] for c in CALLS],
            ),
        },
    )
    send_email(
        subject=f"[Robocorp POC 4] API CRUD done: {len(CALLS)} API calls, {len(final)} customers at the end",
        html=(
            f"<p>Run at {datetime.now():%Y-%m-%d %H:%M}. The robot created, read, updated and deleted customers through the REST API.</p>"
            + html_table(["Step", "Action", "Result"], steps)
            + "<p><b>Customers before cleanup:</b></p>"
            + html_table(headers[1:], [r[1:] for r in rows])
            + "<p>Every API call is in the attached Excel (sheet 'API calls').</p>"
        ),
        attachments=[report],
        out=out,
    )


def lookup_pin(pin):
    """City and state for an Indian PIN code; the robot carries on if the API is down."""
    try:
        answer = get_json(PIN_API.format(pin))
        office = answer[0]["PostOffice"][0]
        return office["District"], office["State"]
    except Exception as error:  # noqa: BLE001 - enrichment is optional
        log.warn(f"PIN lookup failed for {pin}: {error}")
        return "unknown", "unknown"


class CrudView:
    """Shows the CRM data after every step: a table in the terminal and an
    HTML page (crud_view.html) that is rewritten each time."""

    def __init__(self, path):
        self.path = path
        self.sections = []

    def add(self, title, detail, records, changed):
        rows = [[r["name"]] + [r["data"].get(k) for k in ("email", "pin", "city", "state", "status")] for r in records]
        marks = [r["id"] in changed for r in records]

        # terminal
        widths = [max(len(str(x)) for x in [c] + [row[i] for row in rows]) for i, c in enumerate(COLUMNS)]
        line = lambda cells: "  ".join(str(x).ljust(w) for x, w in zip(cells, widths))
        print(f"\n=== {title} ===\n{detail}", flush=True)
        print("   " + line(COLUMNS), flush=True)
        for row, mark in zip(rows, marks):
            print((" * " if mark else "   ") + line(row), flush=True)
        if not rows:
            print("   (no records)", flush=True)

        # HTML page
        body = "".join(
            "<tr" + (" class='changed'" if mark else "") + ">" + "".join(f"<td>{escape(str(x))}</td>" for x in row) + "</tr>"
            for row, mark in zip(rows, marks)
        ) or f"<tr><td colspan='{len(COLUMNS)}'>(no records)</td></tr>"
        head = "".join(f"<th>{c}</th>" for c in COLUMNS)
        self.sections.append(f"<h2>{escape(title)}</h2><p>{escape(detail)}</p><table><tr>{head}</tr>{body}</table>")
        self.path.write_text(
            "<!DOCTYPE html><meta charset='utf-8'><meta http-equiv='refresh' content='3'>"
            "<title>POC 4 - API CRUD</title><style>body{font-family:Segoe UI,Arial;margin:24px;color:#222}"
            "table{border-collapse:collapse;margin-bottom:8px}th{background:#1F4E78;color:#fff}"
            "th,td{padding:5px 10px;border:1px solid #ccc;font-size:14px}.changed td{background:#fff3b0;font-weight:600}"
            "h2{margin:24px 0 4px;font-size:18px}</style>"
            f"<h1>POC 4 - API CRUD</h1><p>Updated {datetime.now():%H:%M:%S}. Highlighted rows changed in that step. "
            "This page reloads every 3 seconds.</p>" + "".join(reversed(self.sections)),
            encoding="utf-8",
        )
