<<<<<<< HEAD
# FocusTrack — Productivity Tracker

A local Flask + SQLite habit/productivity tracker with categories, weekly and monthly grids, **real** completion rates and streaks.

## Run
```bash
cd FocusTrack_v2
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py                   # or: flask --app app run
```
Open http://127.0.0.1:5000

### Keep your old data
Copy your existing database next to `app.py` **before the first run**:
```bash
cp ../FocusTrack/focustrack.db .
```
It is migrated automatically (your tasks, history and categories are kept; a start date is
added to each task). Back it up first if you want to be extra safe.

## How performance is calculated
A task only counts on days when it was **active**:
- from its start date (the day you added it, or the earliest day you checked it off),
- up to **today** (future days never count),
- until the day it was archived.

`rate = check-ins done ÷ days that counted`. Category, weekly and monthly numbers are
computed the same way, so adding a task today never lowers last month's score.

## Using it
- **Add a category:** “Add a category” card (name + colour). Edit/delete from the category header.
- **Add a task:** click “＋ Task” on any category, or use the “Add a task” card.
- **Archive** a task to stop tracking it but keep its history; **Delete** removes it and its history.
- Checking a day before a task's start date moves the start back so that day is counted.

## Configuration (environment variables)
| Variable | Purpose |
|---|---|
| `FOCUSTRACK_DB` | Path to the SQLite file (default: `focustrack.db` next to `app.py`) |
| `FOCUSTRACK_SECRET_KEY` | Session secret (otherwise generated once into `.secret_key`) |
| `FOCUSTRACK_DEBUG=1` | Enable Flask debug mode (never on a public server) |

## Tests
```bash
pip install pytest
python -m pytest -q tests
```

## Project layout
- `app.py` — routes (app factory `create_app`) · `db.py` — schema + migration · `metrics.py` — performance maths
- `templates/`, `static/` — UI · `tests/` — pytest suite

## Notes
Local single-user app with CSRF protection. Before exposing it publicly, add authentication and run it behind a production server (e.g. gunicorn) with HTTPS.
=======
