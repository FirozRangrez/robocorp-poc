# Robocorp POC (UiPath comparison)

Five small robots built with the open-source Robocorp Python stack
(`robocorp`, `robocorp-browser`, `robocorp-windows`, `robocorp-excel`,
`rpaframework-pdf`), to judge what it can do compared with UiPath.

| POC | File | What it shows | Status |
|---|---|---|---|
| 1. RPA Challenge | `tasks/poc1_rpa_challenge.py` | Excel download + 10 web forms whose fields move (rpachallenge.com, the usual UiPath benchmark) | Passed: 100% (70/70 fields), about 1 s of typing |
| 2. Order robot | `tasks/poc2_order_robot.py` | CSV over HTTP, web form, retry on shop errors, receipt PDF with screenshot, zip | Passed: 20/20 orders |
| 3. Price monitor | `tasks/poc3_price_scraper.py` | Scrape 100 books to a 3-sheet Excel report, price history between runs (same scenario as the n8n POC) | Passed |
| 4. Desktop apps | `tasks/poc4_desktop_apps.py` | Windows UI Automation: Calculator buttons + result check, Notepad type and Save As | Not stable yet: Calculator sometimes drops clicks. The Notepad step skips itself if Notepad is already open, and has not been run yet |
| 5. Work queue | `tasks/poc5_work_queue.py` | Producer/consumer work items (like Orchestrator queues), business vs application exceptions, India Post PIN API | Passed: 4 onboarded, 4 rejected with the right reason |

## Run

Windows PowerShell, Python 3.12 (`uv` is used if installed):

```powershell
.\run.ps1 poc1 -Headless      # one robot, browser hidden
.\run.ps1 poc3 -SimulateDrops # price monitor with fake price drops
.\run.ps1 all                 # everything
```

The first run creates `.venv` and installs `requirements.txt`; the first browser
run also downloads Chromium. Each robot writes its files and an HTML log to
`output\<poc>\log.html`.

POC 4 takes over the mouse and keyboard: run it on a desktop nobody is using.

## Notes found while building

- `robocorp.log` fails if `PYTHONIOENCODING` is `utf-8:surrogateescape`; `run.ps1` sets it to `utf-8`.
- With a `uv` venv, `pip` must be installed too, or Robocorp cannot use the Windows certificate store.
- The India Post API drops requests with Python's default User-Agent.
- Windows 11 Notepad opens new documents as tabs in an already open window, so the robot never touches a Notepad window it did not open.
- `robot.yaml`/`conda.yaml` for RCC and Control Room are not added yet; the robots run from a plain venv.
