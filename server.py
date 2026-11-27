"""Local inventory app. Run with: python server.py"""

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
DB = ROOT / "sklad.db"
HOST = "127.0.0.1"
PORT = 8000
ALLOWED_HOSTS = {f"{HOST}:{PORT}", f"localhost:{PORT}"}
ALLOWED_ORIGINS = {f"http://{host}" for host in ALLOWED_HOSTS}


@contextmanager
def connect():
    """Open a connection, commit on success, and always close it again.

    sqlite3's own context manager only commits or rolls back -- it never
    closes, so wrapping it in closing() is what keeps descriptors from
    piling up across requests.
    """
    with closing(sqlite3.connect(DB)) as connection:
        connection.row_factory = sqlite3.Row
        with connection:
            yield connection


def now():
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def initialize():
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sku TEXT NOT NULL DEFAULT '',
            quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
            unit TEXT NOT NULL DEFAULT 'ks',
            location TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")


def as_quantity(raw):
    """Accept only whole numbers; never silently truncate 3.7 to 3."""
    if isinstance(raw, bool):
        raise ValueError("Množství musí být celé číslo.")
    if isinstance(raw, float) and not raw.is_integer():
        raise ValueError("Množství musí být celé číslo, ne desetinné.")
    try:
        return int(raw)
    except (ValueError, TypeError):
        raise ValueError("Množství musí být celé číslo.") from None


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Neplatná data položky.")
    name = str(data.get("name", "")).strip()
    if not name or len(name) > 120:
        raise ValueError("Název musí mít 1 až 120 znaků.")
    quantity = as_quantity(data.get("quantity", 0))
    if quantity < 0 or quantity > 1_000_000_000:
        raise ValueError("Množství musí být mezi 0 a 1 000 000 000.")
    result = {"name": name, "quantity": quantity}
    for field, limit in (("sku", 80), ("unit", 20), ("location", 100), ("note", 500)):
        value = str(data.get(field, "")).strip()
        if len(value) > limit:
            raise ValueError(f"Pole {field} je příliš dlouhé.")
        result[field] = value
    result["unit"] = result["unit"] or "ks"
    return result


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def check_writable(self, want_json):
        """Reject cross-site writes: any page in the browser can submit a
        form to a local server, so a write needs a trusted Host, a matching
        Origin when one is sent, and a JSON body type a form cannot set."""
        if self.headers.get("Host", "") not in ALLOWED_HOSTS:
            raise ValueError("Neplatná adresa serveru.")
        origin = self.headers.get("Origin")
        if origin is not None and origin not in ALLOWED_ORIGINS:
            raise ValueError("Požadavek z jiného webu byl odmítnut.")
        if want_json:
            kind = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
            if kind != "application/json":
                raise ValueError("Tělo požadavku musí být application/json.")

    def read_json(self):
        size = int(self.headers.get("Content-Length", "0"))
        if size < 1 or size > 100_000:
            raise ValueError("Neplatná velikost požadavku.")
        return json.loads(self.rfile.read(size))

    def item_id(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/items/"):
            return None
        try:
            number = int(path.removeprefix("/api/items/"))
            return number if number > 0 else None
        except ValueError:
            return None

    def fail(self, error):
        if isinstance(error, (ValueError, json.JSONDecodeError)):
            self.send_json(400, {"error": str(error)})
        else:
            self.log_error("%s: %s", type(error).__name__, error)
            self.send_json(500, {"error": "Na serveru došlo k chybě."})

    def do_GET(self):
        try:
            path = urlparse(self.path).path
            if path == "/api/items":
                with connect() as db:
                    rows = db.execute("SELECT * FROM items ORDER BY name COLLATE NOCASE, id").fetchall()
                self.send_json(200, [dict(row) for row in rows])
            elif path in ("/", "/index.html"):
                body = (ROOT / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_json(404, {"error": "Nenalezeno."})
        except Exception as error:
            self.fail(error)

    def do_POST(self):
        if urlparse(self.path).path != "/api/items":
            return self.send_json(404, {"error": "Nenalezeno."})
        try:
            self.check_writable(want_json=True)
            item = validate(self.read_json())
            item["updated_at"] = now()
            with connect() as db:
                cursor = db.execute("""INSERT INTO items (name, sku, quantity, unit, location, note, updated_at)
                    VALUES (:name, :sku, :quantity, :unit, :location, :note, :updated_at)""", item)
                row = db.execute("SELECT * FROM items WHERE id = ?", (cursor.lastrowid,)).fetchone()
            self.send_json(201, dict(row))
        except Exception as error:
            self.fail(error)

    def do_PUT(self):
        identifier = self.item_id()
        if identifier is None:
            return self.send_json(404, {"error": "Nenalezeno."})
        try:
            self.check_writable(want_json=True)
            item = validate(self.read_json())
            item["id"] = identifier
            item["updated_at"] = now()
            with connect() as db:
                cursor = db.execute("""UPDATE items SET name=:name, sku=:sku, quantity=:quantity,
                    unit=:unit, location=:location, note=:note, updated_at=:updated_at
                    WHERE id=:id""", item)
                row = (db.execute("SELECT * FROM items WHERE id=?", (identifier,)).fetchone()
                       if cursor.rowcount else None)
            if row is None:
                return self.send_json(404, {"error": "Položka neexistuje."})
            self.send_json(200, dict(row))
        except Exception as error:
            self.fail(error)

    def do_DELETE(self):
        identifier = self.item_id()
        if identifier is None:
            return self.send_json(404, {"error": "Nenalezeno."})
        try:
            self.check_writable(want_json=False)
            with connect() as db:
                cursor = db.execute("DELETE FROM items WHERE id=?", (identifier,))
            if not cursor.rowcount:
                return self.send_json(404, {"error": "Položka neexistuje."})
            self.send_json(200, {"ok": True})
        except Exception as error:
            self.fail(error)


if __name__ == "__main__":
    initialize()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Sklad běží na http://{HOST}:{PORT} (ukončení: Ctrl+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nUkončeno.")
    finally:
        server.server_close()
