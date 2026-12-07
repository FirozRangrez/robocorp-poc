# Robocorp POC (UiPath comparison)

Four small robots built with the open-source Robocorp Python stack
(`robocorp`, `robocorp-browser`, `robocorp-windows`, `robocorp-excel`), to judge
what it can do compared with UiPath. Every robot writes an **Excel** report and an
**email**, and uses a **REST API**.

| POC | File | Web / desktop part | API part | Excel + email |
|---|---|---|---|---|
| 1. RPA Challenge | `tasks/poc1_rpa_challenge.py` | Downloads an Excel, fills 10 web forms whose fields move (rpachallenge.com, the usual UiPath benchmark) | POST each person to a test CRM API | `results.xlsx` + email with Excel and screenshot |
| 2. Price monitor | `tasks/poc2_price_monitor.py` | Scrapes 100 books from books.toscrape.com, keeps price history, flags changes | GET today's GBP→INR rate, prices also in rupees | 3-sheet report + email listing price drops |
| 3. Desktop apps | `tasks/poc3_desktop_apps.py` | Windows Calculator works out each order line, Notepad saves a report with Save As | GET an order (cart) with its lines | `order_lines.xlsx` + email with Excel, screenshot, Notepad file |
| 4. API CRUD | `tasks/poc4_api_crud.py` | No browser: only APIs | Full CRUD: POST, GET, PUT, PATCH, DELETE, 404 handling, retries; second API for PIN code lookup | 3 sheets (steps, final customers, every API call) + email |

## Install (once)

1. Install **Python 3.12** from python.org and tick "Add python.exe to PATH".
2. Download this repo (green **Code** button → **Download ZIP**, then unzip) or `git clone` it.
3. Open the folder in VS Code and open a terminal (**Ctrl + `**).

The first run creates `.venv` and installs `requirements.txt` by itself (a few minutes).
To do that step by hand instead:

```
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Run

```
py run.py poc1              RPA Challenge
py run.py poc2              Price monitor
py run.py poc2 --drops      Price monitor with fake price drops (shows the alert)
py run.py poc3              Desktop: Calculator + Notepad
py run.py poc4              API CRUD
py run.py web               POC 1 + 2 + 4 (everything except the desktop one)
add --headless              hide the browser
```

Results go to `output\<robot name>\`: the Excel file, `email.eml`, and `log.html`
(open it in a browser: every step and API call, like UiPath's execution log).

**POC 3 takes over the mouse and keyboard.** Close Notepad first (the robot
skips the Notepad step if Notepad is already open, so it never touches your own
documents) and don't use the PC until it ends (about 30 seconds).

## Debug in VS Code

Install the **Python** extension, open a robot file, click left of a line number
to set a breakpoint, press **F5** and pick **Debug current POC file**
(`.vscode/launch.json`). F10 = next line, F5 = continue, Shift+F5 = stop.

## Email settings (`config.json`)

| `email.mode` | What happens |
|---|---|
| `file` (default) | Saves `email.eml` in the output folder. Double-click opens it in Outlook as a draft. Nothing is sent. |
| `outlook_draft` | Opens the email in Outlook on this PC; you click Send. |
| `outlook_send` | Sends through Outlook on this PC (your signed-in mailbox, no password needed). |
| `smtp` | Sends through `email.smtp` settings; the password comes from the environment variable `SMTP_PASSWORD` (in Control Room it would come from the Vault). |

Put the recipients in `email.to` (separate several with `;`).

## Test APIs used (free, no key)

- `dummyjson.com`: POC 1 user POST (simulated: nothing stored, every new user gets id 209) and POC 3 cart.
- `api.frankfurter.dev`: exchange rates (POC 2).
- `api.restful-api.dev`: POC 4 CRUD; really stores the data. The robot deletes its records at the end. It has a daily request limit, so don't loop it.
- `api.postalpincode.in`: India Post PIN codes (POC 4).

## Notes found while building

- `robocorp.log` fails if `PYTHONIOENCODING` is `utf-8:surrogateescape`; `run.py` sets it to `utf-8`.
- With a `uv` venv, `pip` must be installed too, or Robocorp cannot use the Windows certificate store.
- The India Post API drops requests with Python's default User-Agent.
- Windows 11 Notepad opens new documents as tabs in an already open window, so the robot never touches a Notepad window it did not open.
- The Save As dialog differs between Windows 10 and 11 Notepad; the robot looks for it as a child window and as its own window, and types the file name if setting it directly fails.
- `robot.yaml`/`conda.yaml` for RCC and Control Room are not added yet; the robots run from a plain venv.
