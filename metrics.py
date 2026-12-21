"""Performance maths for FocusTrack.

The rule behind every number: a task only counts on days when it was
actually *active* -- from its start date up to today (never the future),
and until the day it was archived.  That is what makes the percentages real.
"""
from datetime import date, timedelta


def is_active_on(day, start, archived_on, today):
    """True if a task with this start/archive date counts on `day`."""
    if day < start or day > today:
        return False
    return archived_on is None or day < archived_on


def active_days(days, start, archived_on, today):
    return [d for d in days if is_active_on(d, start, archived_on, today)]


def task_period_stats(days, start, archived_on, done_dates, today):
    """Return (done, possible) for one task over the given days."""
    active = active_days(days, start, archived_on, today)
    done = sum(1 for d in active if d in done_dates)
    return done, len(active)


def percent(done, possible):
    """Whole-number percentage, or None when nothing was possible."""
    return round(done / possible * 100) if possible else None


def current_streak(done_dates, today):
    """Consecutive completed days ending today (or yesterday if today is
    still open, so a streak is not 'lost' before the day is over)."""
    day = today if today in done_dates else today - timedelta(days=1)
    count = 0
    while day in done_dates:
        count += 1
        day -= timedelta(days=1)
    return count


def best_streak(done_dates):
    best = run = 0
    prev = None
    for d in sorted(done_dates):
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    return best
