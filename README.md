# WhySlow

Windows 10/11 performance dashboard and built-in task manager. No administrator access required.

## First installation

Download **WhySlow-Windows** under Artifacts on the [latest successful main build](https://github.com/MOOKIEPIE/WhySlow/actions/workflows/windows.yml). Extract the ZIP into a folder you can write to, then open **WhySlow.exe**. The executable is unsigned. Microsoft Edge WebView2 Runtime is required.

## In-app updates

Install [GitHub CLI](https://cli.github.com/) and run `gh auth login` once for github.com with an account that can read this private repository. Restart WhySlow. Monitoring works without GitHub CLI.

WhySlow checks GitHub on launch. Click **Updates** to check manually. **Update & restart** downloads the newest successful main push build, compares the ZIP against the SHA-256 digest from GitHub and stages the executable next to the current one. Windows PowerShell replaces it after exit and keeps a .previous backup. To restore manually, close WhySlow, move the new exe aside and rename the .previous file to the original name. If a build is still running, failed, skipped or its artifact expired, it cannot be installed. The check trusts this repository and its build process. Updates are unsigned.

## Reading the dashboard

- Click CPU, Memory, Disk or Network for about one minute of readings. A dash means a reading is unavailable or warming up.
- Warnings check for 85% memory use, five consecutive readings of at least 85% CPU, and 90% system drive usage. These are clues. They do not rule out heat, driver issues or other causes.
- Advanced mode shows logical processor loads, time since boot, memory capacity, system drive use, threads, separate reads/writes and upload/download rates. Disk throughput covers all drives. Network activity combines adapters.
- Task Manager can search by process name or ID, sort, pause and end eligible processes. Advanced adds status and thread counts. CPU is normalized across logical processors and working set memory can include shared pages. Threads are units of work inside a process.
- Save your work before ending a task. Ending it may discard data. Windows or protected processes may refuse to close. WhySlow does not upload process data.

## Development

Use Python 3.12 x64 and run Start.cmd. It creates a virtual environment and installs requirements. Source mode does not replace itself. Run `python -m unittest` for backend tests. Install Playwright and run `python check_ui.py` with Edge installed for the UI smoke test. GitHub Actions packages the app with PyInstaller.

## Tools and update troubleshooting

Tools shows session peaks and averages, drive capacity and battery status. Reset peaks starts a fresh measurement period. Refresh drives & battery reads the current values. The session stays in memory only.

Updates shows the active GitHub CLI login when available. If it shows the wrong username, use `gh auth switch --hostname github.com`. If access is denied, check that this account can read the private repository and Actions. Open GitHub builds provides a manual browser download. The Windows workflow tests authenticated API access and verifies the previous package when available.
