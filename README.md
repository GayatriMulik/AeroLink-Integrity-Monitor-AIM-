# AeroLink Integrity Monitor (AIM)

AIM is a small PyQt-based monitoring dashboard for avionics interconnects.
It visualizes health indicators like BER and jitter and provides simple export features (CSV/PDF).

This repository contains a single runnable UI file: `dashboard.py`.


## Features
- Real-time dashboard showing link status, BER, and jitter plots.
- Per-link configuration panel (baud slider, EMI simulation and shielding toggle).
- CSV and PDF export of link history.
- Legend, help dialog, and a modern dark theme.


## Quick start
1. Install dependencies (recommended to use a venv):

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r req.txt
# or
pip install PyQt6 matplotlib networkx numpy
```

2. Run the dashboard:

```powershell
python dashboard.py
```

3. Use the left navigator to select a link and watch plots update in real-time.

---

## Files
- `dashboard.py` — The entire UI and simulation code. This is a single-file prototype intended for demonstration and local testing.
- `req.txt` — Minimal dependency list for development.

---

## Graphs and how they work
- The graph canvas is created in `create_center_pane()` using Matplotlib (embedded with `FigureCanvasQTAgg`).
- Two Axes are used: `ax_ber` for BER and `ax_jitter` for jitter.
- The plot is updated by a Qt `QTimer` in `update_center_pane_visuals()` which runs every 100ms (10 Hz by default). Each timer tick:
  - Appends the latest `BER` and `Jitter` values for the currently selected link to the link's `history` lists.
  - Trims history to `max_pts` points (default 200) to keep plotting fast.
  - Clears the axes, re-applies styling, and redraws BER and jitter lines with a small filled area.

Notes:
- The X-axis is currently a synthetic range of indices so the newest sample is shown on the right.
- The BER axis has a padded upper limit (1.2x the maximum BER in the history) with a small floor to avoid degenerate axes.

---

## Configuration and tuning
- Change refresh rate (lower CPU usage): edit `self.timer.start(100)` in `__init__` (100 ms -> 10 Hz). Example: set to 250 for 4 Hz:
  - `self.timer.start(250)`
- Change history length: edit the `max_pts = 200` in `update_center_pane_visuals()` to keep more or fewer samples.
- Pause updates: call `self.timer.stop()`; resume with `self.timer.start()`.
- Use timestamps on the X axis: convert `hist['time']` to date numbers and use `plot_date` for readable time-based X labels.

---

## Exporting
- CSV: `Export CSV` button writes `timestamp,ber,jitter` rows to a CSV file named `<link>_report_YYYYMMDD_HHMMSS.csv`.
- PDF: `Export PDF` creates a printable Matplotlib-based report saved as `<link>_report_YYYYMMDD_HHMMSS.pdf`.

---

## Debugging & common issues
- If Matplotlib is slow at high update rates, reduce the timer frequency or reduce `max_pts`.
- For very high update rates or heavy plotting, consider using `pyqtgraph` for faster rendering and blitting.
- An exception guard in the plotting code hides errors — enable logging or remove the broad `except` block to surface errors during development.

---

## Suggestions / Improvements
- Add a small settings panel in the right pane to expose refresh rate, history length, and toggle between index/time X axis.
- Add thresholds per link for BER and jitter to customize warning/critical levels.
- Replace Matplotlib with `pyqtgraph` or implement Matplotlib blitting to increase UI responsiveness at higher update rates.
- Add unit tests or a headless simulation run to validate data flows when running without GUI.

---

## Contact / Contributing
This is a small demo utility. Feel free to open issues or submit PRs to add features such as logging, real hardware timestamps, or integration with actual avionics telemetry.
