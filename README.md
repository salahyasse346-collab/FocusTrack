# FocusTrack

A local habit and task tracker built with **Flask** and **SQLite**.

**Developer:** [Salah Yasser Ali](https://salahyasse346-collab.github.io/My_Portfolio/) · [GitHub](https://github.com/salahyasse346-collab)

> *Time is the one exploit you can't patch.*

## Features

- Task categories, each with its own colour.
- Weekly view (Saturday to Friday) and monthly view.
- Completion rate per task, per category and for the whole period.
- Streaks of consecutive completed days.
- Daily activity chart.
- Archive or delete tasks.
- Notion link and custom links in the sidebar.
- Light and dark mode.
- A congratulation banner when you complete a task.

## Requirements

- Linux or macOS
- Python 3 with `venv`
- Flask 3 (listed in `requirements.txt`)

## Installation (first time only)

From inside the project folder:

```bash
python3 -m venv salah
source salah/bin/activate
pip install -r requirements.txt
```

## Running

```bash
source salah/bin/activate
python3 app.py
```

Then open <http://127.0.0.1:5555>

Press `Ctrl + C` to stop the app.

## Running with a script

Create a file named `tracker.sh`:

```bash
#!/bin/bash

# Change this to the location of the project on your machine
cd /home/salah/Documents/FocusTrack/FocusTrack/ || exit 1

source salah/bin/activate

echo "FocusTrack  |  GitHub: https://github.com/salahyasse346-collab"
echo "<<< Time is the one exploit you can't patch. >>>"

python3 app.py
```

Make it executable once, then run it:

```bash
chmod +x tracker.sh
./tracker.sh
```

## Usage

1. Add a category from **Add a category**.
2. Add a task with **＋ Task** or from **Add a task**.
3. Tick the box when you finish the task.
4. **Archive** stops tracking a task and keeps its history. **Delete** removes the task and its history.

## How the rate is calculated

```
rate = days you ticked ÷ task days in the week or month
```

- A task counts from **the day it was added**.
- Upcoming days in the current week or month are included.
- Days before the task was added, and future days, are **locked**.
- An archived task stops counting from the day it was archived.

## Optional configuration

| Variable | Purpose |
|---|---|
| `FOCUSTRACK_DB` | Database path (default: `focustrack.db`) |
| `FOCUSTRACK_SECRET_KEY` | Session key (if unset, generated into `.secret_key`) |
| `FOCUSTRACK_DEBUG=1` | Debug mode. **Never enable it on a public server** |

## Project layout

| File | Purpose |
|---|---|
| `app.py` | Routes and request handling |
| `db.py` | Database schema and migration |
| `metrics.py` | Rate and streak calculations |
| `templates/`, `static/` | User interface |
| `tests/` | Test suite |

## Tests

```bash
pip install pytest
python -m pytest -q tests
```
