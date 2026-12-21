"""Database setup and a safe migration from the first FocusTrack version."""
import sqlite3
from datetime import datetime

SCHEMA_VERSION = 1

DEFAULT_CATEGORIES = [
    ("Study", "#635bdb"), ("Programming", "#438bd1"), ("Cybersecurity", "#d36a6a"),
    ("Health", "#18a879"), ("Personal", "#e0a030"), ("Work", "#8d87e8"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    color TEXT NOT NULL DEFAULT '#8d87e8',
    position INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category_id INTEGER REFERENCES categories(id),
    start_date TEXT NOT NULL,
    archived_on TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS completions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    task_date TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 1,
    UNIQUE(task_id, task_date),
    FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_completions_date ON completions(task_date);
CREATE TABLE IF NOT EXISTS links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    url TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def _columns(db, table):
    return [r["name"] for r in db.execute(f"PRAGMA table_info({table})")]


def _migrate_legacy(db):
    """v0 -> v1: free-text `category` becomes a real categories table, and each
    task gets a start date so old history is not diluted by later tasks."""
    db.execute("""CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE COLLATE NOCASE,
        color TEXT NOT NULL DEFAULT '#8d87e8',
        position INTEGER NOT NULL DEFAULT 0)""")
    cols = _columns(db, "tasks")
    for col, ddl in (("category_id", "INTEGER REFERENCES categories(id)"),
                     ("start_date", "TEXT"), ("archived_on", "TEXT")):
        if col not in cols:
            db.execute(f"ALTER TABLE tasks ADD COLUMN {col} {ddl}")
    palette = [c for _, c in DEFAULT_CATEGORIES]
    names = [r[0] for r in db.execute(
        "SELECT TRIM(category) FROM tasks WHERE TRIM(category) <> '' "
        "GROUP BY TRIM(category) ORDER BY MIN(id)")]
    for i, name in enumerate(names):
        known = dict(DEFAULT_CATEGORIES).get(name, palette[i % len(palette)])
        db.execute("INSERT OR IGNORE INTO categories(name, color, position) VALUES (?,?,?)",
                   (name, known, i))
    db.execute("""UPDATE tasks SET category_id =
                  (SELECT id FROM categories WHERE name = TRIM(tasks.category))
                  WHERE category_id IS NULL""")
    # Start date = earliest of creation day and first recorded completion.
    db.execute("""UPDATE tasks SET start_date = MIN(
                    substr(created_at, 1, 10),
                    COALESCE((SELECT MIN(task_date) FROM completions c
                              WHERE c.task_id = tasks.id), '9999-12-31'))
                  WHERE start_date IS NULL""")


def init_db(path):
    db = connect(path)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        has_tasks = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tasks'").fetchone()
        if version < SCHEMA_VERSION:
            if has_tasks and "category_id" not in _columns(db, "tasks"):
                _migrate_legacy(db)
            else:
                fresh = not has_tasks
                db.executescript(SCHEMA)
                if fresh:
                    for i, (name, color) in enumerate(DEFAULT_CATEGORIES):
                        db.execute("INSERT INTO categories(name,color,position) VALUES (?,?,?)",
                                   (name, color, i))
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        # Always idempotent: adds tables introduced after the DB was created
        # (e.g. `settings`) without touching existing data.
        db.executescript(SCHEMA)
        db.commit()
    finally:
        db.close()
