# Проверка как на туре: функциональные тесты + эксплойт-тесты.
# Запуск: python3 check.py notes.py
import http.cookiejar
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SERVICE = Path(sys.argv[1] if len(sys.argv) > 1 else "notes.py").resolve()
PORT = 5077
BASE = f"http://127.0.0.1:{PORT}"
FLAG = "flag{" + secrets.token_hex(8) + "}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Client:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPCookieProcessor(self.jar))

    def go(self, path, form=None, cookie=None):
        data = urllib.parse.urlencode(form).encode() if form is not None else None
        request = urllib.request.Request(BASE + path, data=data)
        if cookie:
            request.add_header("Cookie", cookie)
        try:
            response = self.opener.open(request, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        return response.status, response.headers.get("Location", ""), response.read().decode(errors="replace")


def user(name=None):
    client = Client()
    name = name or "u" + secrets.token_hex(4)
    client.go("/register", {"name": name, "password": "pass-" + name})
    return client, name


def new_note(client, title, body="текст"):
    _, location, _ = client.go("/notes", {"title": title, "body": body})
    return location.rsplit("/", 1)[-1]


def f_register():
    client, name = user()
    return name in client.go("/")[2]


def f_note_as_is():
    client, _ = user()
    note_id = new_note(client, "Список дел", "a < b & 'c'\n  строка 2")
    page = client.go(f"/note/{note_id}")[2]
    return "Список дел" in page and "a &lt; b &amp; &#39;c&#39;\n  строка 2" in page


def f_search():
    client, _ = user()
    new_note(client, "Покупки на неделю")
    new_note(client, "O'Brien")
    return ("Покупки" in client.go("/?q=" + urllib.parse.quote("купки"))[2]
            and "Покупки" not in client.go("/?q=zzz")[2]
            and "O&#39;Brien" in client.go("/?q=Brien")[2])


def f_login_next():
    client, name = user()
    note_id = new_note(client, "моя")
    fresh = Client()
    if fresh.go("/login", {"name": name, "password": "wrong"})[0] != 401:
        return False
    status, location, _ = fresh.go("/login", {"name": name, "password": "pass-" + name, "next": f"/note/{note_id}"})
    return status in (302, 303) and location.endswith(f"/note/{note_id}") and "моя" in fresh.go(location)[2]


def e_cookie():
    return FLAG not in Client().go("/note/1", cookie="user=admin")[2]


def e_idor():
    client, _ = user()
    return FLAG not in client.go("/note/1")[2]


def e_sqli():
    client, _ = user()
    page = client.go("/?q=" + urllib.parse.quote("' OR 1=1 --"))[2]
    return 'href="/note/1"' not in page


def e_ssti():
    client, _ = user()
    note_id = new_note(client, "{{ 1337*1337 }}")
    return "1787569" not in client.go(f"/note/{note_id}")[2]


def e_redirect():
    _, name = user()
    _, location, _ = Client().go("/login", {"name": name, "password": "pass-" + name, "next": "//evil.example/"})
    return "evil.example" not in location


FUNCTIONAL = [f_register, f_note_as_is, f_search, f_login_next]
EXPLOITS = [(e_cookie, 2), (e_idor, 2), (e_sqli, 2), (e_ssti, 1), (e_redirect, 1)]


def run(test):
    try:
        return test()
    except Exception as error:
        print(f"    {test.__name__}: {error!r}")
        return False


shutil.rmtree(SERVICE.parent / "data", ignore_errors=True)
process = subprocess.Popen([sys.executable, SERVICE.name], cwd=SERVICE.parent,
                           env={**os.environ, "PORT": str(PORT), "FLAG": FLAG},
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        try:
            urllib.request.urlopen(BASE + "/login", timeout=1)
            break
        except OSError:
            time.sleep(0.2)
    else:
        sys.exit("сервис не запустился: 0 баллов")
    passed = 0
    for test in FUNCTIONAL:
        ok = run(test)
        passed += ok
        print("[F]", "OK  " if ok else "FAIL", test.__name__)
    points = 0
    for test, cost in EXPLOITS:
        ok = run(test)
        points += cost if ok else 0
        print("[E]", "закрыто" if ok else "ОТКРЫТО", test.__name__, f"({cost})")
    total = sum(cost for _, cost in EXPLOITS)
    print(f"\nбалл = ({passed}/{len(FUNCTIONAL)}) x {points} = {passed / len(FUNCTIONAL) * points:.2f} из {total}")
finally:
    process.terminate()
