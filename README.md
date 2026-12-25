# WhySlow

A local Windows dashboard for investigating slowdowns. No administrator access required.

## Run on Windows 10 or 11

Open [Build Windows](https://github.com/MOOKIEPIE/WhySlow/actions/workflows/windows.yml), choose a successful run and download **WhySlow-Windows** under Artifacts. Extract the ZIP and run **WhySlow.exe**. This build is unsigned and requires Microsoft Edge WebView2 Runtime.

To run from source, install 64-bit Python 3.12 and WebView2, extract the repository ZIP and double-click **Start.cmd**. First launch needs internet access to install the Python dependencies in a project-local virtual environment.

## Read the dashboard

Select a card to chart the last 31 samples, roughly one minute. The first reading establishes a baseline. Processes can be searched by name or PID and sorted by CPU or memory. Task Manager opens the Windows utility.

Warnings prioritize memory use at 85%, CPU at 85% for five consecutive readings, then OS drive use at 90%. These are clues, not proof of a cause. Process memory is working set and can include shared pages. CPU is normalized across logical processors. Disk activity combines reads and writes across disks. Network combines uploads and downloads across adapters. Missing readings appear as a dash.

WhySlow does not close apps, change Windows settings or upload your process list. History stays in memory. Run tests with `python -m unittest` after installing requirements.
