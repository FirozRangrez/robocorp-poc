<#
.SYNOPSIS
  Runs the Robocorp POC robots without RCC (plain Python venv).

.EXAMPLE
  .\run.ps1                 # all robots, browser visible
  .\run.ps1 poc1            # one robot
  .\run.ps1 poc3 -Headless  # hide the browser
  .\run.ps1 poc5            # queue: producer, then consumer
#>
param(
    [ValidateSet("all", "poc1", "poc2", "poc3", "poc4", "poc5")]
    [string]$Poc = "all",
    [switch]$Headless,
    [switch]$SimulateDrops
)

# Python writes warnings to stderr; "Stop" would turn them into errors in PowerShell 5.1.
$ErrorActionPreference = "Continue"
$root = $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Host "Creating .venv and installing requirements..." -ForegroundColor Cyan
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv venv --python 3.12 (Join-Path $root ".venv")
        uv pip install --python $python pip -r (Join-Path $root "requirements.txt")  # pip: robocorp checks its version
    } else {
        py -3.12 -m venv (Join-Path $root ".venv")
        & $python -m pip install -r (Join-Path $root "requirements.txt")
    }
}

$env:PYTHONPATH = Join-Path $root "tasks"
$env:PYTHONIOENCODING = "utf-8"  # robocorp.log cannot handle values like "utf-8:surrogateescape"
$env:POC_HEADLESS = if ($Headless) { "1" } else { "0" }
$env:POC_SIMULATE_DROPS = if ($SimulateDrops) { "1" } else { "0" }
$results = [ordered]@{}

function Invoke-Robot([string]$Name, [string]$File, [string]$Task = "") {
    $out = Join-Path $root "output\$Name"
    New-Item -ItemType Directory -Force $out | Out-Null
    $env:ROBOT_ARTIFACTS = $out
    $cmd = @("-m", "robocorp.tasks", "run", (Join-Path $root "tasks\$File"), "--output-dir", $out)
    if ($Task) { $cmd += @("-t", $Task) }

    Write-Host "`n=== $Name ===" -ForegroundColor Cyan
    $watch = [Diagnostics.Stopwatch]::StartNew()
    & $python @cmd
    $code = $LASTEXITCODE
    $watch.Stop()
    $script:results[$Name] = "{0} in {1:N1} s  (log: output\{2}\log.html)" -f `
        $(if ($code -eq 0) { "PASS" } else { "FAIL" }), $watch.Elapsed.TotalSeconds, $Name
}

if ($Poc -in "all", "poc1") { Invoke-Robot "poc1_rpa_challenge" "poc1_rpa_challenge.py" }
if ($Poc -in "all", "poc2") { Invoke-Robot "poc2_order_robot" "poc2_order_robot.py" }
if ($Poc -in "all", "poc3") { Invoke-Robot "poc3_price_scraper" "poc3_price_scraper.py" }
if ($Poc -in "all", "poc4") { Invoke-Robot "poc4_desktop_apps" "poc4_desktop_apps.py" }
if ($Poc -in "all", "poc5") {
    # Local queue = JSON files. Producer output becomes consumer input.
    $env:RC_WORKITEM_ADAPTER = "FileAdapter"
    $env:RC_WORKITEM_INPUT_PATH = Join-Path $root "devdata\work-items-in\producer\work-items.json"
    $env:RC_WORKITEM_OUTPUT_PATH = Join-Path $root "output\poc5_producer\work-items.json"
    Invoke-Robot "poc5_producer" "poc5_work_queue.py" "producer"

    $env:RC_WORKITEM_INPUT_PATH = Join-Path $root "output\poc5_producer\work-items.json"
    $env:RC_WORKITEM_OUTPUT_PATH = Join-Path $root "output\poc5_work_queue\work-items.json"
    Invoke-Robot "poc5_work_queue" "poc5_work_queue.py" "consumer"
}

Write-Host "`n=== Summary ===" -ForegroundColor Cyan
$results.GetEnumerator() | ForEach-Object { "{0,-22} {1}" -f $_.Key, $_.Value }
