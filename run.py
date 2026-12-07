"""Run the POC robots with one short command (no PowerShell script needed).

    py run.py poc1              RPA Challenge (web forms + API + Excel + email)
    py run.py poc2              Price monitor (scraping + API + Excel + email)
    py run.py poc2 --drops      ... with fake price drops, so the alert shows
    py run.py poc3              Desktop: Calculator + Notepad (uses mouse/keyboard!)
    py run.py poc4              REST API CRUD (no browser)
    py run.py poc4 --slow       ... pausing 8 s after each step (for a demo)
    py run.py poc4 --keep       ... and leave the records online (no cleanup)
    py run.py web               poc1 + poc2 + poc4 (everything except the desktop one)
    add --headless              hide the browser

The first run creates .venv and installs requirements.txt (a few minutes).
Each robot's files and log.html go to output/<robot name>/.
"""

import os
import subprocess
import sys
import time
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
ROBOTS = {
    "poc1": "poc1_rpa_challenge",
    "poc2": "poc2_price_monitor",
    "poc3": "poc3_desktop_apps",
    "poc4": "poc4_api_crud",
}


def main():
    args = sys.argv[1:]
    names = [a for a in args if not a.startswith("--")]
    if not names or names[0] not in [*ROBOTS, "web"]:
        print(__doc__)
        sys.exit(1)

    if not VENV_PYTHON.exists():
        print("First run: creating .venv and installing packages (a few minutes)...")
        venv.create(ROOT / ".venv", with_pip=True)
        subprocess.check_call([str(VENV_PYTHON), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])

    robots = ["poc1", "poc2", "poc4"] if names[0] == "web" else [names[0]]
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "tasks"),
        "PYTHONIOENCODING": "utf-8",  # robocorp.log cannot handle "utf-8:surrogateescape"
        "POC_HEADLESS": "1" if "--headless" in args else "0",
        "POC_SIMULATE_DROPS": "1" if "--drops" in args else "0",
        "POC_SLOW": "1" if "--slow" in args else "0",
        "POC_KEEP": "1" if "--keep" in args else "0",
    }

    results = {}
    for key in robots:
        name = ROBOTS[key]
        out = ROOT / "output" / name
        out.mkdir(parents=True, exist_ok=True)
        env["ROBOT_ARTIFACTS"] = str(out)
        print(f"\n=== {key}: {name} ===", flush=True)
        started = time.time()
        code = subprocess.call(
            [str(VENV_PYTHON), "-m", "robocorp.tasks", "run", str(ROOT / "tasks" / f"{name}.py"), "--output-dir", str(out)],
            env=env,
            cwd=ROOT,
        )
        results[key] = f"{'PASS' if code == 0 else 'FAIL'} in {time.time() - started:.1f} s   (log: output\\{name}\\log.html)"

    print("\n=== Summary ===")
    for key, text in results.items():
        print(f"{key}  {text}")
    sys.exit(0 if all(t.startswith("PASS") for t in results.values()) else 1)


if __name__ == "__main__":
    main()
