# Учебный сервис для тура защиты. В нём есть уязвимости - найди и закрой их.
import os
import secrets
import sqlite3
from pathlib import Path

from flask import Flask, abort, redirect, render_template_string, request

DATA_DIR = Path(__file__).resolve().parent / "data"
DB_PATH = DATA_DIR / "notes.db"
FLAG = os.environ.get("FLAG", "flag{example}")

app = Flask(__name__)

LOGIN = """<!doctype html><meta charset="utf-8"><title>Вход</title>
<form method="post" action="/login">
  <input type="hidden" name="next" value="{{ next }}">
  <input name="name" placeholder="имя"> <input name="password" type="password" placeholder="пароль">
  <button>Войти</button> <button formaction="/register">Зарегистрироваться</button>
</form>{% if error %}<p>{{ error }}</p>{% endif %}"""

INDEX = """<!doctype html><meta charset="utf-8"><title>Заметки</title>
<p>Вы вошли как {{ user }}</p>
<form><input name="q" value="{{ q }}" placeholder="поиск по заголовку"><button>Найти</button></form>
<ul>{% for n in notes %}<li><a href="/note/{{ n.id }}">{{ n.title }}</a></li>{% else %}<li>ничего нет</li>{% endfor %}</ul>
<form method="post" action="/notes">
  <input name="title" placeholder="заголовок"><br><textarea name="body"></textarea><br><button>Создать</button>
</form>"""


def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    DATA_DIR.mkdir(exist_ok=True)
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS users (name TEXT PRIMARY KEY, password TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, owner TEXT, title TEXT, body TEXT)")
        if con.execute("SELECT 1 FROM users WHERE name = 'admin'").fetchone() is None:
            con.execute("INSERT INTO users VALUES ('admin', ?)", (secrets.token_hex(16),))
            con.execute("INSERT INTO notes (owner, title, body) VALUES ('admin', 'Флаг', ?)", (FLAG,))


def current_user():
    return request.cookies.get("user")


def signed_in(name):
    response = redirect(request.form.get("next") or "/")
    response.set_cookie("user", name)
    return response


@app.get("/login")
def login_page():
    return render_template_string(LOGIN, next=request.args.get("next", ""))


@app.post("/login")
def login():
    name, password = request.form.get("name", ""), request.form.get("password", "")
    with db() as con:
        row = con.execute("SELECT 1 FROM users WHERE name = ? AND password = ?", (name, password)).fetchone()
    if row is None:
        return render_template_string(LOGIN, next="", error="Неверное имя или пароль"), 401
    return signed_in(name)


@app.post("/register")
def register():
    name, password = request.form.get("name", "").strip(), request.form.get("password", "")
    if not name or not password:
        abort(400)
    try:
        with db() as con:
            con.execute("INSERT INTO users VALUES (?, ?)", (name, password))
    except sqlite3.IntegrityError:
        return render_template_string(LOGIN, next="", error="Имя занято"), 409
    return signed_in(name)


@app.get("/")
def index():
    user = current_user()
    if not user:
        return redirect("/login")
    q = request.args.get("q", "")
    with db() as con:
        notes = con.execute(f"SELECT id, title FROM notes WHERE owner = '{user}' AND title LIKE '%{q}%'").fetchall()
    return render_template_string(INDEX, user=user, q=q, notes=notes)


@app.post("/notes")
def create_note():
    user = current_user()
    if not user:
        abort(401)
    with db() as con:
        cur = con.execute("INSERT INTO notes (owner, title, body) VALUES (?, ?, ?)",
                          (user, request.form.get("title", ""), request.form.get("body", "")))
    return redirect(f"/note/{cur.lastrowid}")


@app.get("/note/<int:note_id>")
def note(note_id):
    if not current_user():
        return redirect(f"/login?next=/note/{note_id}")
    with db() as con:
        row = con.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if row is None:
        abort(404)
    page = f"""<!doctype html><meta charset="utf-8"><title>Заметка</title>
<h1>{row['title']}</h1><pre>{{{{ body }}}}</pre><a href="/">все заметки</a>"""
    return render_template_string(page, body=row["body"])


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)))
