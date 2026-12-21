import os
import re
import sqlite3
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import db as database  # noqa: E402
import metrics  # noqa: E402
from app import create_app  # noqa: E402

TODAY = date(2026, 12, 21)  # a Monday


# ---------------------------------------------------------------- metrics
def test_percent_none_when_nothing_possible():
    assert metrics.percent(0, 0) is None
    assert metrics.percent(1, 3) == 33


def test_task_only_counts_days_since_start_and_not_future():
    week = [TODAY - timedelta(days=2) + timedelta(days=i) for i in range(7)]  # Sat..Fri
    start = TODAY - timedelta(days=1)  # started yesterday
    done, possible = metrics.task_period_stats(week, start, None, {TODAY}, TODAY)
    assert possible == 2          # yesterday + today only
    assert done == 1


def test_archived_task_stops_counting_on_archive_day():
    days = [TODAY - timedelta(days=i) for i in range(5)]
    done, possible = metrics.task_period_stats(
        days, TODAY - timedelta(days=4), TODAY - timedelta(days=2), set(), TODAY)
    assert possible == 2  # day-4 and day-3; archive day itself is excluded


def test_streaks():
    d = lambda n: TODAY - timedelta(days=n)  # noqa: E731
    assert metrics.current_streak({d(0), d(1), d(2)}, TODAY) == 3
    assert metrics.current_streak({d(1), d(2)}, TODAY) == 2   # today still open
    assert metrics.current_streak({d(2), d(3)}, TODAY) == 0   # broken
    assert metrics.best_streak({d(10), d(9), d(8), d(1), d(0)}) == 3
    assert metrics.best_streak(set()) == 0


# ------------------------------------------------------------------ app
@pytest.fixture()
def client(tmp_path):
    app = create_app({"DATABASE": str(tmp_path / "t.db"), "TODAY": TODAY,
                      "SECRET_KEY": "test", "TESTING": True})
    c = app.test_client()
    return c


def token(client):
    html = client.get("/").get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)


def post(client, path, /, **data):
    return client.post(path, data={"csrf_token": token(client), **data}, follow_redirects=True)


def toggle(client, task_id, day):
    return client.post("/toggle", json={"task_id": task_id, "date": day.isoformat()},
                       headers={"X-CSRF-Token": token(client)})


def test_fresh_db_seeds_default_categories(client):
    html = client.get("/").get_data(as_text=True)
    for name in ("Study", "Programming", "Cybersecurity", "Health", "Personal", "Work"):
        assert name in html


def test_csrf_blocks_post_without_token(client):
    assert client.post("/tasks", data={"title": "x", "category_id": 1}).status_code == 400
    assert client.post("/toggle", json={"task_id": 1, "date": "2026-12-21"}).status_code == 400


def test_add_category_and_task_and_validation(client):
    r = post(client, "/categories", name="Languages", color="#112233")
    assert "Languages" in r.get_data(as_text=True)
    r = post(client, "/categories", name="languages")  # duplicate, case-insensitive
    assert "already exists" in r.get_data(as_text=True)
    r = post(client, "/categories", name="   ")
    assert "enter a category name" in r.get_data(as_text=True)

    cid = sqlite3.connect(client.application.config["DATABASE"]).execute(
        "SELECT id FROM categories WHERE name='Languages'").fetchone()[0]
    assert "Practice German" in post(client, "/tasks", title="Practice German", category_id=cid).get_data(as_text=True)
    assert "enter a task name" in post(client, "/tasks", title="  ", category_id=cid).get_data(as_text=True)
    assert "too long" in post(client, "/tasks", title="x" * 101, category_id=cid).get_data(as_text=True)
    assert "choose a category" in post(client, "/tasks", title="ok", category_id=9999).get_data(as_text=True)


def make_task(client, title="Read", category_id=1):
    post(client, "/tasks", title=title, category_id=category_id)
    con = sqlite3.connect(client.application.config["DATABASE"])
    return con.execute("SELECT id FROM tasks WHERE title=?", (title,)).fetchone()[0]


def test_performance_is_real_not_diluted(client):
    tid = make_task(client)
    assert toggle(client, tid, TODAY).get_json()["completed"] is True
    html = client.get("/").get_data(as_text=True)
    # Task started today: 1 possible day, 1 done -> 100%, not 1/7 = 14%.
    assert "100%" in html and "1<small> / 1</small>" in html
    # Previous week: the task did not exist, so nothing counts.
    prev = client.get("/?date=2026-12-14").get_data(as_text=True)
    assert "0<small> / 0</small>" in prev


def test_future_toggle_rejected_and_backfill_moves_start(client):
    tid = make_task(client)
    r = toggle(client, tid, TODAY + timedelta(days=1))
    assert r.status_code == 400
    toggle(client, tid, TODAY - timedelta(days=3))
    con = sqlite3.connect(client.application.config["DATABASE"])
    assert con.execute("SELECT start_date FROM tasks WHERE id=?", (tid,)).fetchone()[0] == "2026-12-18"
    # Weeks run Sat..Fri. This week (Dec 19-25): days 19,20,21 count, none done.
    assert "0<small> / 3</small>" in client.get("/").get_data(as_text=True)
    # Previous week (Dec 12-18): only Dec 18 counts, and it was done -> 1/1.
    assert "1<small> / 1</small>" in client.get("/?date=2026-12-18").get_data(as_text=True)
    # Whole month: Dec 18..21 = 4 possible, 1 done.
    assert "1<small> / 4</small>" in client.get("/?view=month&date=2026-12-01").get_data(as_text=True)


def test_toggle_errors(client):
    assert toggle(client, 9999, TODAY).status_code == 404
    bad = client.post("/toggle", json={"task_id": "x", "date": "nope"},
                      headers={"X-CSRF-Token": token(client)})
    assert bad.status_code == 400
    assert toggle(client, make_task(client), TODAY).get_json()["completed"] is True


def test_toggle_twice_unchecks(client):
    tid = make_task(client)
    toggle(client, tid, TODAY)
    assert toggle(client, tid, TODAY).get_json()["completed"] is False


def test_streak_shown(client):
    tid = make_task(client)
    for n in range(3):
        toggle(client, tid, TODAY - timedelta(days=n))
    assert "🔥 3d" in client.get("/").get_data(as_text=True)


def test_archive_keeps_history_and_restore(client):
    tid = make_task(client)
    toggle(client, tid, TODAY - timedelta(days=2))
    assert "Task archived" in post(client, f"/tasks/{tid}/archive").get_data(as_text=True)
    html = client.get("/").get_data(as_text=True)
    assert "archived</em>" in html
    # Archive day itself no longer counts: Dec 19, 20 active (start=19) -> 1/2
    assert "1<small> / 2</small>" in html
    assert "Task restored" in post(client, f"/tasks/{tid}/restore").get_data(as_text=True)


def test_edit_move_and_delete_task(client):
    tid = make_task(client, "Old")
    assert "Task updated" in post(client, f"/tasks/{tid}/edit", title="New", category_id=2).get_data(as_text=True)
    assert "New" in client.get("/").get_data(as_text=True)
    assert post(client, "/tasks/9999/edit", title="x", category_id=1).status_code == 404
    assert "deleted" in post(client, f"/tasks/{tid}/delete").get_data(as_text=True)


def test_category_delete_blocked_when_used_and_allowed_when_empty(client):
    make_task(client, "Keep", category_id=1)
    assert "still has tasks" in post(client, "/categories/1/delete").get_data(as_text=True)
    assert "Category deleted" in post(client, "/categories/6/delete").get_data(as_text=True)
    assert post(client, "/categories/999/delete").status_code == 404


def test_category_rename_and_color_validation(client):
    post(client, "/categories/1/edit", name="Deep Study", color="not-a-colour")
    con = sqlite3.connect(client.application.config["DATABASE"])
    name, color = con.execute("SELECT name,color FROM categories WHERE id=1").fetchone()
    assert name == "Deep Study" and color == "#8d87e8"


def test_month_view_and_bad_params(client):
    make_task(client)
    assert client.get("/?view=month&date=2026-12-01").status_code == 200
    assert client.get("/?view=bogus&date=garbage").status_code == 200
    assert client.get("/health").get_json() == {"status": "ok"}
    assert client.get("/nope").status_code == 404


# ------------------------------------------------------------ migration
def build_legacy(path):
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT 'Personal', created_at TEXT NOT NULL);
    CREATE TABLE completions (id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER NOT NULL,
        task_date TEXT NOT NULL, completed INTEGER NOT NULL DEFAULT 1, UNIQUE(task_id, task_date),
        FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE);
    INSERT INTO tasks(title, category, created_at) VALUES
        ('Read', 'Study', '2026-12-15T10:00:00'),
        ('Gym', 'Health', '2026-12-20T09:00:00'),
        ('Old habit', 'Custom', '2026-12-20T09:00:00');
    INSERT INTO completions(task_id, task_date) VALUES (1,'2026-12-10'),(1,'2026-12-16'),(2,'2026-12-21');
    """)
    con.commit()
    con.close()


def test_migrates_legacy_database_without_losing_data(tmp_path):
    path = str(tmp_path / "legacy.db")
    build_legacy(path)
    database.init_db(path)
    database.init_db(path)  # idempotent

    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    assert con.execute("PRAGMA user_version").fetchone()[0] == database.SCHEMA_VERSION
    cats = {r["name"] for r in con.execute("SELECT name FROM categories")}
    assert cats == {"Study", "Health", "Custom"}
    rows = {r["title"]: r for r in con.execute(
        "SELECT t.*, c.name AS cat FROM tasks t JOIN categories c ON c.id=t.category_id")}
    assert rows["Read"]["cat"] == "Study"
    # start = earliest of creation day and first completion (completion on Dec 10 wins)
    assert rows["Read"]["start_date"] == "2026-12-10"
    assert rows["Gym"]["start_date"] == "2026-12-20"
    assert con.execute("SELECT COUNT(*) FROM completions").fetchone()[0] == 3

    app = create_app({"DATABASE": path, "TODAY": TODAY, "SECRET_KEY": "t"})
    assert app.test_client().get("/").status_code == 200


# --------------------------------------------------------------- notion
def test_notion_link_save_show_reject_and_clear(client):
    html = client.get("/").get_data(as_text=True)
    assert "Add Notion link" in html and 'target="_blank"' not in html

    ok = post(client, "/settings/notion", url="https://www.notion.so/My-Page-123").get_data(as_text=True)
    assert "Notion link saved" in ok
    assert 'href="https://www.notion.so/My-Page-123"' in ok
    assert 'target="_blank" rel="noopener noreferrer"' in ok

    # scheme is added when missing; custom workspace domains work
    assert "saved" in post(client, "/settings/notion", url="team.notion.site/abc").get_data(as_text=True)
    assert 'href="https://team.notion.site/abc"' in client.get("/").get_data(as_text=True)

    for bad in ("https://evil.com/notion.so", "javascript:alert(1)", "https://notion.so.evil.com/x", "ftp://notion.so/x"):
        r = post(client, "/settings/notion", url=bad).get_data(as_text=True)
        assert "valid Notion link" in r, bad
    assert 'href="https://team.notion.site/abc"' in client.get("/").get_data(as_text=True)  # unchanged

    assert "removed" in post(client, "/settings/notion", url="").get_data(as_text=True)
    assert "Add Notion link" in client.get("/").get_data(as_text=True)


def test_notion_requires_csrf(client):
    assert client.post("/settings/notion", data={"url": "https://notion.so/x"}).status_code == 400


def test_existing_v1_db_gets_settings_table(tmp_path):
    path = str(tmp_path / "v1.db")
    database.init_db(path)
    con = sqlite3.connect(path)
    con.execute("DROP TABLE settings")
    con.commit()
    con.close()
    database.init_db(path)  # user_version already 1
    assert sqlite3.connect(path).execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 0
