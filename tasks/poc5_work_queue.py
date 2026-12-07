"""POC 5 - Work queue: producer + consumer (like UiPath Orchestrator queues).

producer: takes the input work item's Excel file (customers to onboard) and
          creates one output work item per row (= "Add Queue Item").
consumer: takes each work item, checks the data, looks up the PIN code on the
          India Post API and marks the item:
            done                  -> success
            BusinessException     -> bad data, do not retry (UiPath: Business Rule Exception)
            ApplicationException  -> system problem, can be retried (UiPath: System Exception)

Locally the queue is a JSON file (FileAdapter). In Robocorp Control Room the same
code runs against a real queue with no change. run.ps1 sets the paths.
"""

import csv
import re

import requests
from robocorp import excel, log, workitems
from robocorp.tasks import task

from common import output_dir

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)
PIN_API = "https://api.postalpincode.in/pincode/{}"
# The API drops requests that use Python's default User-Agent.
HEADERS = {"User-Agent": "Mozilla/5.0 (Robocorp POC)"}


@task
def producer():
    count = 0
    for item in workitems.inputs:
        with item:
            path = item.get_file("customers.xlsx")
            rows = excel.open_workbook(path).worksheet(0).as_table(header=True)
            for row in rows:
                workitems.outputs.create(payload={k: str(v or "").strip() for k, v in row.items()})
                count += 1
    log.info(f"Queued {count} customers")


@task
def consumer():
    out = output_dir("poc5_work_queue")
    report = out / "onboarding_report.csv"
    stats = {"done": 0, "business": 0, "application": 0}

    with report.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Customer", "Email", "PIN", "Result", "Details"])

        for item in workitems.inputs:
            customer = item.payload or {}
            row = [customer.get("Name") or "?", customer.get("Email"), customer.get("PIN")]
            # Explicit status per item, like UiPath's "Set Transaction Status".
            try:
                place = onboard(customer)
                workitems.outputs.create(payload={**customer, **place, "status": "ONBOARDED"})
                item.done()
                stats["done"] += 1
                writer.writerow(row + ["Done", f"{place['District']}, {place['State']}"])
            except workitems.BusinessException as error:
                item.fail("BUSINESS", code=error.code, message=error.message)
                stats["business"] += 1
                writer.writerow(row + [f"Business exception ({error.code})", error.message])
            except Exception as error:  # ApplicationException or anything unexpected
                message = getattr(error, "message", None) or str(error)
                item.fail("APPLICATION", code=getattr(error, "code", None), message=message)
                stats["application"] += 1
                writer.writerow(row + ["Application exception", message])

    log.info(f"Queue finished: {stats}. Report: {report}")


def onboard(customer):
    if not customer.get("Name"):
        raise workitems.BusinessException(code="NO_NAME", message="Name is empty")
    if not EMAIL.match(customer.get("Email", "")):
        raise workitems.BusinessException(code="BAD_EMAIL", message=f"Invalid email {customer.get('Email')!r}")
    pin = customer.get("PIN", "")
    if not re.fullmatch(r"[1-9]\d{5}", pin):
        raise workitems.BusinessException(code="BAD_PIN", message=f"Invalid PIN {pin!r}")

    try:
        response = requests.get(PIN_API.format(pin), headers=HEADERS, timeout=20)
        response.raise_for_status()
        data = response.json()[0]
    except Exception as error:
        raise workitems.ApplicationException(code="PIN_API_DOWN", message=str(error)) from error

    if data.get("Status") != "Success" or not data.get("PostOffice"):
        raise workitems.BusinessException(code="PIN_NOT_FOUND", message=f"India Post has no PIN {pin}")
    office = data["PostOffice"][0]
    return {"District": office["District"], "State": office["State"]}
