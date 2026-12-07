"""POC 4 - Windows desktop automation (Calculator + Notepad).

UiPath is strong on desktop apps, so this checks what Robocorp can do there.
It uses the same Windows UI Automation layer that UiPath's selectors use:
- Calculator: clicks buttons by their accessible name and reads the result.
- Notepad: types a short report with that result and saves it with Save As.

Run it on an unlocked desktop: desktop robots need a real, visible session.
Use `python -m robocorp.windows` inspector or Accessibility Insights to find
locators, like UiPath's UI Explorer.
"""

import time

from robocorp import log, windows
from robocorp.tasks import task

from common import output_dir

DIGITS = {
    "0": "Zero", "1": "One", "2": "Two", "3": "Three", "4": "Four",
    "5": "Five", "6": "Six", "7": "Seven", "8": "Eight", "9": "Nine",
}
OPERATORS = {"+": "Plus", "-": "Minus", "*": "Multiply by", "/": "Divide by"}


@task
def desktop_apps():
    out = output_dir("poc4_desktop_apps")
    sums = ["1234 + 4321", "125 * 8", "9999 - 1"]

    calc = open_new_window("calc.exe", is_calculator)
    if calc is None:
        raise AssertionError("Calculator did not open a new window")
    results = {}
    try:
        for expression in sums:
            results[expression] = calculate(calc, expression)
            log.info(f"{expression} = {results[expression]}")
        calc.screenshot(str(out / "calculator.png"))
    finally:
        calc.close_window()

    expected = {e: str(int(eval(e))) for e in sums}  # the robot's answers are checked
    if results != expected:
        raise AssertionError(f"Calculator gave {results}, expected {expected}")

    report = out / "calculator_report.txt"
    report.unlink(missing_ok=True)
    text = "Robocorp desktop POC{Enter}" + "".join(
        f"{e} = {r}{{Enter}}" for e, r in results.items()
    )
    if not save_in_notepad(text, report):
        return  # skipped, reason is in the log

    if not report.exists():
        raise AssertionError("Notepad did not save the report")
    log.info(f"Saved {report}:\n{report.read_text(encoding='utf-8', errors='replace')}")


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
    # A just-opened window can drop clicks, so check the display after each
    # number and type it again if needed (UiPath calls this "verify execution").
    for _ in range(attempts):
        for digit in number:
            calc.click(f"name:{DIGITS[digit]}")
        if display(calc) == number:
            return
        log.warn(f"Display shows {display(calc)}, expected {number}: typing it again")
        calc.click('name:"Clear entry"')
    raise AssertionError(f"Could not enter {number}")


def display(calc):
    shown = calc.find("id:CalculatorResults").name  # "Display is 5,555"
    return shown.replace("Display is", "").replace(",", "").strip()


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
        # Notepad may restore tabs from its last session, so use a new tab.
        notepad.send_keys("^n")
        time.sleep(0.5)
        notepad.send_keys(text, interval=0.005)
        notepad.send_keys("^+s")  # Save As
        dialog = notepad.find('control:WindowControl regex:"Save [Aa]s"', timeout=10)
        dialog.find("control:EditControl id:1001").set_value(str(path))  # "File name" box
        dialog.send_keys("{Enter}")
        wait_for_file(path)
    finally:
        notepad.close_window()
    return True


def wait_for_file(path, timeout=10):
    end = time.time() + timeout
    while time.time() < end and not path.exists():
        time.sleep(0.25)
