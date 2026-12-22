import calendar
import os
import re
import secrets
from datetime import date, datetime, timedelta
from urllib.parse import urlparse

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)

import db as database
import metrics

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_TITLE, MAX_CATEGORY = 100, 40


def _load_secret(db_path):
    """Env var wins; otherwise create one once and keep it next to the DB."""
    env = os.environ.get("FOCUSTRACK_SECRET_KEY")
    if env:
        return env
    path = os.path.join(os.path.dirname(os.path.abspath(db_path)), ".secret_key")
    try:
        with open(path) as f:
            return f.read().strip()
    except FileNotFoundError:
        key = secrets.token_hex(32)
        with open(path, "w") as f:
            f.write(key)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return key


def create_app(config=None):
    app = Flask(__name__)
    app.config["DATABASE"] = os.environ.get("FOCUSTRACK_DB", os.path.join(BASE_DIR, "focustrack.db"))
    app.config["TODAY"] = None  # tests can pin "today"
    app.config.update(config or {})
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = _load_secret(app.config["DATABASE"])

    database.init_db(app.config["DATABASE"])

    def today():
        return app.config["TODAY"] or date.today()

    def get_db():
        if "db" not in g:
            g.db = database.connect(app.config["DATABASE"])
        return g.db

    @app.teardown_appcontext
    def close_db(exception=None):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    # ---- CSRF -------------------------------------------------------------
    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
            expected = session.get("csrf", "")
            if not expected or not secrets.compare_digest(sent, expected):
                abort(400, "Invalid or missing CSRF token. Reload the page and try again.")

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(500)
    def error_page(err):
        code = getattr(err, "code", 500)
        if request.path == "/toggle":
            return jsonify(ok=False, error=getattr(err, "description", "Error")), code
        return render_template("error.html", code=code,
                               message=getattr(err, "description", "Something went wrong.")), code

    def back():
        ref = request.referrer
        if ref and urlparse(ref).netloc == request.host:
            return redirect(ref)
        return redirect(url_for("index"))

    # ---- helpers ----------------------------------------------------------
    def week_days(anchor):  # Saturday .. Friday
        start = anchor - timedelta(days=(anchor.weekday() + 2) % 7)
        return [start + timedelta(days=i) for i in range(7)]

    def month_days(anchor):
        n = calendar.monthrange(anchor.year, anchor.month)[1]
        return [date(anchor.year, anchor.month, d) for d in range(1, n + 1)]

    def clean_title():
        title = " ".join(request.form.get("title", "").split())
        if not title:
            flash("Please enter a task name.", "error")
            return None
        if len(title) > MAX_TITLE:
            flash(f"Task name is too long (max {MAX_TITLE} characters).", "error")
            return None
        return title

    def category_or_none(raw):
        try:
            cid = int(raw)
        except (TypeError, ValueError):
            return None
        return get_db().execute("SELECT * FROM categories WHERE id=?", (cid,)).fetchone()

    def clean_category_fields():
        name = " ".join(request.form.get("name", "").split())
        color = request.form.get("color", "#8d87e8")
        if not name:
            flash("Please enter a category name.", "error")
            return None
        if len(name) > MAX_CATEGORY:
            flash(f"Category name is too long (max {MAX_CATEGORY} characters).", "error")
            return None
        if not COLOR_RE.match(color):
            color = "#8d87e8"
        return name, color

    # ---- dashboard --------------------------------------------------------
    def build_dashboard(db, days):
        now = today()
        first, last = days[0], days[-1]
        cats = db.execute("SELECT * FROM categories ORDER BY position, id").fetchall()
        rows = db.execute("SELECT * FROM tasks ORDER BY created_at, id").fetchall()
        done_map = {}
        for r in db.execute("SELECT task_id, task_date FROM completions WHERE completed=1"):
            done_map.setdefault(r["task_id"], set()).add(date.fromisoformat(r["task_date"]))

        groups = {c["id"]: {"category": c, "tasks": [], "done": 0, "possible": 0} for c in cats}
        all_tasks = []
        for t in rows:
            start = date.fromisoformat(t["created_at"][:10])
            archived = date.fromisoformat(t["archived_on"]) if t["archived_on"] else None
            # checks made before the task was added are ignored
            done_dates = {d for d in done_map.get(t["id"], set()) if d >= start}
            all_tasks.append((start, archived, done_dates))
            if start > last or (archived and archived <= first) or t["category_id"] not in groups:
                continue  # not part of this period
            done, possible = metrics.task_period_stats(days, start, archived, done_dates, now)
            item = {
                "id": t["id"], "title": t["title"], "category_id": t["category_id"],
                "done_dates": {d.isoformat() for d in done_dates},
                "start_date": start.isoformat(), "archived": archived is not None,
                "done": done, "possible": possible,
                "percent": metrics.percent(done, possible),
                "streak": metrics.current_streak(done_dates, now) if not archived else 0,
                "best": metrics.best_streak(done_dates),
            }
            g_ = groups[t["category_id"]]
            g_["tasks"].append(item)
            g_["done"] += done
            g_["possible"] += possible
        for grp in groups.values():
            grp["percent"] = metrics.percent(grp["done"], grp["possible"])
            grp["tasks"].sort(key=lambda x: (x["archived"], x["id"]))

        daily = []
        for d in days:
            possible = done = 0
            for start, archived, done_dates in all_tasks:
                if metrics.is_active_on(d, start, archived, now):
                    possible += 1
                    done += d in done_dates
            daily.append({"day": d, "done": done, "possible": possible,
                          "percent": metrics.percent(done, possible) or 0,
                          "future": d > now})

        total_done = sum(x["done"] for x in groups.values())
        total_possible = sum(x["possible"] for x in groups.values())
        shown = [t for x in groups.values() for t in x["tasks"] if not t["archived"]]
        stats = {
            "tasks": sum(1 for r in rows if not r["archived_on"]),
            "done": total_done, "possible": total_possible,
            "percent": metrics.percent(total_done, total_possible),
            "best_streak": max((t["streak"] for t in shown), default=0),
        }
        return list(groups.values()), stats, daily

    @app.route("/")
    def index():
        view = request.args.get("view", "week")
        if view not in ("week", "month"):
            view = "week"
        try:
            anchor = date.fromisoformat(request.args.get("date", today().isoformat()))
        except ValueError:
            anchor = today()

        if view == "week":
            days = week_days(anchor)
            prev_anchor, next_anchor = days[0] - timedelta(days=7), days[0] + timedelta(days=7)
            label = f"{days[0].strftime('%d %b')} – {days[-1].strftime('%d %b %Y')}"
        else:
            days = month_days(anchor)
            prev_anchor = (days[0] - timedelta(days=1)).replace(day=1)
            next_anchor = (days[-1] + timedelta(days=1)).replace(day=1)
            label = anchor.strftime("%B %Y")

        db = get_db()
        groups, stats, daily = build_dashboard(db, days)
        categories = [g_["category"] for g_ in groups]
        return render_template(
            "index.html", view=view, anchor=anchor, days=days, groups=groups,
            categories=categories, stats=stats, daily=daily, period_label=label,
            prev_anchor=prev_anchor, next_anchor=next_anchor, today=today())

    # ---- Notion shortcut --------------------------------------------------
    NOTION_HOSTS = ("notion.so", "notion.site", "notion.com")

    @app.context_processor
    def inject_notion_url():
        row = get_db().execute("SELECT value FROM settings WHERE key='notion_url'").fetchone()
        return {"notion_url": row["value"] if row else ""}

    @app.post("/settings/notion")
    def save_notion_link():
        url = request.form.get("url", "").strip()
        db = get_db()
        if not url:
            db.execute("DELETE FROM settings WHERE key='notion_url'")
            db.commit()
            flash("Notion link removed.", "success")
            return back()
        if "://" not in url:
            url = "https://" + url
        parts = urlparse(url)
        host = (parts.hostname or "").lower()
        valid = (parts.scheme in ("http", "https") and host
                 and any(host == h or host.endswith("." + h) for h in NOTION_HOSTS))
        if not valid or len(url) > 500:
            flash("Please paste a valid Notion link (notion.so, notion.site or notion.com).", "error")
            return back()
        db.execute("INSERT INTO settings(key, value) VALUES ('notion_url', ?) "
                   "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (url,))
        db.commit()
        flash("Notion link saved.", "success")
        return back()

    # ---- custom links -----------------------------------------------------
    @app.context_processor
    def inject_custom_links():
        return {"custom_links": get_db().execute("SELECT * FROM links ORDER BY id").fetchall()}

    def clean_link_fields():
        name = " ".join(request.form.get("name", "").split())
        url = request.form.get("url", "").strip()
        if url and "://" not in url:
            url = "https://" + url
        parts = urlparse(url)
        if not name or len(name) > MAX_CATEGORY:
            flash(f"Please enter a link name (max {MAX_CATEGORY} characters).", "error")
            return None
        if parts.scheme not in ("http", "https") or not parts.netloc or len(url) > 500:
            flash("Please paste a valid web link.", "error")
            return None
        return name, url

    @app.post("/links")
    def add_link():
        fields = clean_link_fields()
        if fields:
            db = get_db()
            db.execute("INSERT INTO links(name, url) VALUES (?,?)", fields)
            db.commit()
            flash("Link added.", "success")
        return back()

    @app.post("/links/<int:link_id>/edit")
    def edit_link(link_id):
        fields = clean_link_fields()
        if fields:
            db = get_db()
            db.execute("UPDATE links SET name=?, url=? WHERE id=?", (*fields, link_id))
            db.commit()
            flash("Link updated.", "success")
        return back()

    @app.post("/links/<int:link_id>/delete")
    def delete_link(link_id):
        db = get_db()
        db.execute("DELETE FROM links WHERE id=?", (link_id,))
        db.commit()
        flash("Link deleted.", "success")
        return back()

    # ---- categories -------------------------------------------------------
    @app.post("/categories")
    def add_category():
        fields = clean_category_fields()
        if fields:
            db = get_db()
            try:
                pos = db.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM categories").fetchone()[0]
                db.execute("INSERT INTO categories(name,color,position) VALUES (?,?,?)",
                           (*fields, pos))
                db.commit()
                flash(f"Category “{fields[0]}” added.", "success")
            except database.sqlite3.IntegrityError:
                flash("A category with that name already exists.", "error")
        return back()

    @app.post("/categories/<int:cat_id>/edit")
    def edit_category(cat_id):
        if not category_or_none(cat_id):
            abort(404, "Category not found.")
        fields = clean_category_fields()
        if fields:
            db = get_db()
            try:
                db.execute("UPDATE categories SET name=?, color=? WHERE id=?", (*fields, cat_id))
                db.commit()
                flash("Category updated.", "success")
            except database.sqlite3.IntegrityError:
                flash("A category with that name already exists.", "error")
        return back()

    @app.post("/categories/<int:cat_id>/delete")
    def delete_category(cat_id):
        if not category_or_none(cat_id):
            abort(404, "Category not found.")
        db = get_db()
        used = db.execute("SELECT COUNT(*) FROM tasks WHERE category_id=?", (cat_id,)).fetchone()[0]
        if used:
            flash("This category still has tasks. Move or delete them first.", "error")
        else:
            db.execute("DELETE FROM categories WHERE id=?", (cat_id,))
            db.commit()
            flash("Category deleted.", "success")
        return back()

    # ---- tasks ------------------------------------------------------------
    @app.post("/tasks")
    def add_task():
        title = clean_title()
        cat = category_or_none(request.form.get("category_id"))
        if title and not cat:
            flash("Please choose a category (create one first if you have none).", "error")
        elif title:
            db = get_db()
            db.execute(
                "INSERT INTO tasks(title, category_id, start_date, created_at) VALUES (?,?,?,?)",
                (title, cat["id"], today().isoformat(),
                 datetime.combine(today(), datetime.now().time()).isoformat(timespec="seconds")))
            db.commit()
            flash("Task added.", "success")
        return back()

    def task_or_404(task_id):
        row = get_db().execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            abort(404, "Task not found.")
        return row

    @app.post("/tasks/<int:task_id>/edit")
    def edit_task(task_id):
        task_or_404(task_id)
        title = clean_title()
        cat = category_or_none(request.form.get("category_id"))
        if title and not cat:
            flash("Please choose a valid category.", "error")
        elif title:
            db = get_db()
            db.execute("UPDATE tasks SET title=?, category_id=? WHERE id=?",
                       (title, cat["id"], task_id))
            db.commit()
            flash("Task updated.", "success")
        return back()

    @app.post("/tasks/<int:task_id>/archive")
    def archive_task(task_id):
        task_or_404(task_id)
        db = get_db()
        db.execute("UPDATE tasks SET archived_on=? WHERE id=?", (today().isoformat(), task_id))
        db.commit()
        flash("Task archived. Its history is kept and still counts for the days it was active.",
              "success")
        return back()

    @app.post("/tasks/<int:task_id>/restore")
    def restore_task(task_id):
        task_or_404(task_id)
        db = get_db()
        db.execute("UPDATE tasks SET archived_on=NULL WHERE id=?", (task_id,))
        db.commit()
        flash("Task restored.", "success")
        return back()

    @app.post("/tasks/<int:task_id>/delete")
    def delete_task(task_id):
        task_or_404(task_id)
        db = get_db()
        db.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        db.commit()
        flash("Task and its history deleted.", "success")
        return back()

    @app.post("/toggle")
    def toggle_completion():
        data = request.get_json(silent=True) or {}
        try:
            day = date.fromisoformat(data.get("date"))
            task_id = int(data.get("task_id"))
        except (ValueError, TypeError):
            return jsonify(ok=False, error="Invalid task or date."), 400
        if day > today():
            return jsonify(ok=False, error="You can't check off a day in the future."), 400

        db = get_db()
        task = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not task:
            return jsonify(ok=False, error="Task not found."), 404

        iso = day.isoformat()
        if iso < task["created_at"][:10]:
            return jsonify(ok=False, error="This day is before the task was added."), 400
        existing = db.execute("SELECT 1 FROM completions WHERE task_id=? AND task_date=? AND completed=1",
                              (task_id, iso)).fetchone()
        if existing:
            db.execute("DELETE FROM completions WHERE task_id=? AND task_date=?", (task_id, iso))
            completed = False
        else:
            db.execute("""INSERT INTO completions(task_id, task_date, completed) VALUES (?,?,1)
                          ON CONFLICT(task_id, task_date) DO UPDATE SET completed=1""",
                       (task_id, iso))
            completed = True
        db.commit()
        return jsonify(ok=True, completed=completed, task_title=task["title"])

    @app.route("/health")
    def health():
        return {"status": "ok"}

    return app


if __name__ == "__main__":
    create_app().run(debug=os.environ.get("FOCUSTRACK_DEBUG") == "1",port=5555)
