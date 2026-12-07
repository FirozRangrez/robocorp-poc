"""Calling REST APIs from a robot: GET, POST, PUT, PATCH, DELETE with timeout,
retry and logging.

The same job UiPath does with its "HTTP Request" activity. Every call is
written to the robot's log.html and kept in CALLS (method, url, status, time),
so a robot can put an API log sheet in its Excel report.
"""

import time

import requests
from robocorp import log

# Some public APIs drop requests that carry Python's default User-Agent.
HEADERS = {"User-Agent": "robocorp-poc/1.0", "Accept": "application/json"}
CALLS = []  # one dict per call made in this run


def get_json(url, params=None, retries=3):
    return call("GET", url, params=params, retries=retries)["data"]


def post_json(url, body, retries=3):
    return call("POST", url, body=body, retries=retries)["data"]


def call(method, url, body=None, params=None, retries=3, allow=()):
    """Make one API call and return {"status": code, "data": parsed JSON}.

    Network errors and 429/5xx (temporary problems) are retried with a growing
    wait. Other 4xx errors fail at once, because retrying will not help,
    unless the code is in `allow` (for example 404 when checking a delete).
    """
    for attempt in range(1, retries + 1):
        started = time.perf_counter()
        try:
            response = requests.request(method, url, headers=HEADERS, json=body, params=params, timeout=20)
        except requests.RequestException as error:
            log.warn(f"{method} {url} attempt {attempt}: {error}")
            if attempt == retries:
                CALLS.append({"method": method, "url": url, "status": "network error", "ms": "", "note": str(error)[:200]})
                raise
        else:
            ms = round((time.perf_counter() - started) * 1000)
            status = response.status_code
            log.info(f"{method} {url} -> {status} in {ms} ms")
            final = status < 400 or status in allow or (status != 429 and status < 500) or attempt == retries
            if final:
                CALLS.append({"method": method, "url": url, "status": status, "ms": ms, "note": "" if attempt == 1 else f"after {attempt} tries"})
                if status >= 400 and status not in allow:
                    response.raise_for_status()
                try:
                    data = response.json()
                except ValueError:
                    data = response.text
                return {"status": status, "data": data}
            log.warn(f"{method} {url} -> {status}: temporary, retrying")
        time.sleep(2 * attempt)  # wait 2 s, 4 s, ... before the next try
