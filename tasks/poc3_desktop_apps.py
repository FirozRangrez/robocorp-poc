"""POC 3 - Windows desktop automation (API -> Calculator -> Notepad -> Excel -> email).

UiPath is strong on desktop apps, so this checks what Robocorp can do there.
It uses the same Windows UI Automation layer that UiPath's selectors use.
  1. API: get an order (cart) with its order lines from a REST API (dummyjson.com).
  2. Calculator: work out price x quantity for each line by clicking the
     buttons, read the display, and check it against the expected total.
  3. Notepad: type a short report and save it with Save As.
  4. Excel + email: the order lines with the Calculator's results.

Run it on an unlocked desktop that nobody is using: desktop robots move the
real mouse and keyboard. Close Notepad first (see save_in_notepad).
Use `python -m robocorp.windows` inspector or Accessibility Insights to find
locators, like UiPath's UI Explorer.
"""

import time

from robocorp import log, windows
from robocorp.tasks import task

from api import get_json
from common import output_dir
from reporting import html_table, send_email, write_excel

CART_API = "https://dummyjson.com/carts/1"
LINES = 3  # order lines to calculate

DIGITS = {
    "0": "Zero", "1": "One", "2": "Two", "3": "Three", "4": "Four",
    "5": "Five", "6": "Six", "7": "Seven", "8": "Eight", "9": "Nine",
    ".": "Decimal separator",
}
OPERATORS = {"+": "Plus", "-": "Minus", "*": "Multiply by", "/": "Divide by"}


@task
def desktop_apps():
    out = output_dir("poc3_desktop_apps")

    # 1. API: the order lines to calculate
    cart = get_json(CART_API)
    lines = [
        {"product": p["title"], "price": p["price"], "quantity": p["quantity"], "expression": f"{p['price']} * {p['quantity']}"}
        for p in cart["products"][:LINES]
    ]
    log.info(f"Order {cart['id']}: {len(lines)} lines from the API")

    # 2. Calculator
    calc = open_new_window("calc.exe", is_calculator)
    if calc is None:
        raise AssertionError("Calculator did not open a new window")
    try:
        time.sleep(1)  # a just-opened Calculator drops the first clicks
        for line in lines:
            line["calculator"] = calculate(calc, line["expression"])
            line["expected"] = round(line["price"] * line["quantity"], 2)
            line["ok"] = abs(float(line["calculator"]) - line["expected"]) < 0.005
            log.info(f"{line['expression']} = {line['calculator']} (expected {line['expected']})")
        calc.screenshot(str(out / "calculator.png"))
    finally:
        calc.close_window()

    wrong = [l for l in lines if not l["ok"]]
    if wrong:
        raise AssertionError(f"Calculator gave wrong results: {wrong}")
    total = round(sum(float(l["calculator"]) for l in lines), 2)

    # 3. Notepad
    report = out / "calculator_report.txt"
    report.unlink(missing_ok=True)
    text = f"Robocorp desktop POC - order {cart['id']}{{Enter}}" + "".join(
        f"{l['product']}: {l['expression']} = {l['calculator']}{{Enter}}" for l in lines
    ) + f"Total: {total}{{Enter}}"
    saved = save_in_notepad(text, report)
    if saved:
        log.info(f"Saved {report}:\n{report.read_text(encoding='utf-8', errors='replace')}")

    # 4. Excel + email
    headers = ["Product", "Price", "Quantity", "Calculator result", "Expected", "Check"]
    rows = [[l["product"], l["price"], l["quantity"], l["calculator"], l["expected"], "OK" if l["ok"] else "WRONG"] for l in lines]
    excel = write_excel(
        out / "order_lines.xlsx",
        {"Order lines": (headers, rows + [["TOTAL", "", "", total, round(sum(l["expected"] for l in lines), 2), ""]])},
    )
    send_email(
        subject=f"[Robocorp POC 3] Desktop robot: order {cart['id']} calculated, total {total}",
        html=(
            f"<p>Order <b>{cart['id']}</b> came from the API. The robot worked out each line in Windows Calculator "
            f"and checked the results.</p>"
            + html_table(headers, rows)
            + f"<p><b>Total: {total}</b></p>"
            + ("<p>The Notepad report was saved with Save As and is attached.</p>" if saved else "<p>Notepad step skipped (Notepad was already open).</p>")
        ),
        attachments=[excel, out / "calculator.png", report if saved else None],
        out=out,
    )


# A robot must only touch windows it opened itself, never the user's own ones.
# So each app is matched by a test, and only a window that was not there
# before the launch is used.


def is_calculator(window):
    return window.name == "Calculator"


def is_notepad(window):
    return (window.executable or "").lower().endswith("\\notepad.exe")


def app_windows(matches):
    return [w for w in windows.find_windows("regex:.*", search_depth=1) if matches(w)]


def open_new_window(command, matches, timeout=15):
    before = {w.handle for w in app_windows(matches)}
    windows.desktop().windows_run(command)
    end = time.time() + timeout
    while time.time() < end:
        new = [w for w in app_windows(matches) if w.handle not in before]
        if new:
            new[0].foreground_window()
            return new[0]
        time.sleep(0.5)
    return None


# ---------- Calculator ----------


def calculate(calc, expression):
    calc.click("name:Clear")  # "C" button
    for part in expression.split():
        if part in OPERATORS:
            calc.click(f'name:"{OPERATORS[part]}"')
        else:
            enter_number(calc, part)
    calc.click("name:Equals")
    return display(calc)


def enter_number(calc, number, attempts=3):
    # Calculator can drop clicks, so check the display after each number and
    # type it again if needed (UiPath calls this "verify execution").
    for _ in range(attempts):
        for char in number:
            calc.click(f'name:"{DIGITS[char]}"')
        if same_number(display(calc), number):
            return
        log.warn(f"Display shows {display(calc)}, expected {number}: typing it again")
        calc.click('name:"Clear entry"')
    raise AssertionError(f"Could not enter {number}")


def same_number(shown, number):
    try:
        return abs(float(shown) - float(number)) < 1e-9
    except ValueError:
        return False


def display(calc):
    shown = calc.find("id:CalculatorResults").name  # "Display is 5,555.5"
    return shown.replace("Display is", "").replace(",", "").strip()


# ---------- Notepad ----------


def save_in_notepad(text, path):
    # Windows 11 Notepad puts new documents in an already open window as a
    # tab, which could mix the robot's work with the user's. So skip if one is open.
    if app_windows(is_notepad):
        log.warn("Notepad is already open: close it to run the Notepad step. Skipped.")
        return False

    notepad = open_new_window("notepad.exe", is_notepad)
    if notepad is None:
        raise AssertionError("Notepad did not open a new window")
    try:
        time.sleep(1)
        # Notepad may restore tabs from its last session, so use a new tab.
        notepad.send_keys("^n")
        time.sleep(0.5)
        notepad.send_keys(text, interval=0.005)
        save_as(notepad, path)
        if not wait_for_file(path):
            raise AssertionError(f"Save As did not create {path}")
    finally:
        close_notepad(notepad)
    return True


def save_as(notepad, path):
    """Open Save As, put the full path in "File name", click Save.

    The dialog differs between Windows 10 and 11 Notepad (title "Save As" or
    "Save as", child of Notepad or a window of its own), so it is looked for
    in both places, and the file name is typed if setting it directly fails.
    """
    notepad.send_keys("^+s")  # Ctrl+Shift+S = Save As (Ctrl+S on a new tab opens it too)
    dialog = find_save_dialog(notepad)
    if dialog is None:
        notepad.send_keys("^s")  # older Notepad: Ctrl+S on an unsaved file
        dialog = find_save_dialog(notepad)
    if dialog is None:
        raise AssertionError("The Save As dialog did not open")

    name_box = dialog.find("control:EditControl id:1001", timeout=5)  # "File name"
    try:
        name_box.set_value(str(path))
    except Exception:  # noqa: BLE001 - fall back to typing
        pass
    if (name_box.get_value() or "").strip() != str(path):
        name_box.click()
        name_box.send_keys("^a{Back}")
        name_box.send_keys(str(path), interval=0.01, send_enter=False)
    log.info(f"File name box: {name_box.get_value()}")

    try:
        dialog.click("control:ButtonControl id:1", timeout=3)  # the "Save" button
    except Exception:  # noqa: BLE001
        name_box.send_keys("{Enter}")

    # "File already exists. Replace it?" (should not happen: the file is deleted first)
    try:
        windows.find_window('regex:"Confirm Save As"', timeout=1).send_keys("y")
    except Exception:  # noqa: BLE001
        pass


def find_save_dialog(notepad, timeout=8):
    locator = 'control:WindowControl regex:"[Ss]ave [Aa]s"'
    end = time.time() + timeout
    while time.time() < end:
        for search in (lambda: notepad.find(locator, timeout=1), lambda: windows.find_window(locator, timeout=1)):
            try:
                return search()
            except Exception:  # noqa: BLE001 - not there (yet)
                pass
    return None


def close_notepad(notepad):
    # close_window() ends the Notepad process. Safe here: the robot only runs
    # this step when no other Notepad was open, so the window is the robot's own.
    try:
        notepad.close_window()
    except Exception:  # noqa: BLE001 - already closed
        pass


def wait_for_file(path, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        if path.exists() and path.stat().st_size > 0:
            return True
        time.sleep(0.25)
    return False
