"""Local inventory app. Run with: python server.py"""

import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
DB = ROOT / "sklad.db"


def connect():
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    return connection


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


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Neplatná data položky.")
    name = str(data.get("name", "")).strip()
    if not name or len(name) > 120:
        raise ValueError("Název musí mít 1 až 120 znaků.")
    try:
        quantity = int(data.get("quantity", 0))
    except (ValueError, TypeError):
        raise ValueError("Množství musí být celé číslo.") from None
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

    def do_GET(self):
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

    def do_POST(self):
        if urlparse(self.path).path != "/api/items":
            return self.send_json(404, {"error": "Nenalezeno."})
        try:
            item = validate(self.read_json())
            with connect() as db:
                cursor = db.execute("""INSERT INTO items (name, sku, quantity, unit, location, note)
                    VALUES (:name, :sku, :quantity, :unit, :location, :note)""", item)
                row = db.execute("SELECT * FROM items WHERE id = ?", (cursor.lastrowid,)).fetchone()
            self.send_json(201, dict(row))
        except (ValueError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})

    def do_PUT(self):
        identifier = self.item_id()
        if identifier is None:
            return self.send_json(404, {"error": "Nenalezeno."})
        try:
            item = validate(self.read_json())
            item["id"] = identifier
            with connect() as db:
                cursor = db.execute("""UPDATE items SET name=:name, sku=:sku, quantity=:quantity,
                    unit=:unit, location=:location, note=:note, updated_at=CURRENT_TIMESTAMP
                    WHERE id=:id""", item)
                if cursor.rowcount == 0:
                    return self.send_json(404, {"error": "Položka neexistuje."})
                row = db.execute("SELECT * FROM items WHERE id=?", (identifier,)).fetchone()
            self.send_json(200, dict(row))
        except (ValueError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})

    def do_DELETE(self):
        identifier = self.item_id()
        if identifier is None:
            return self.send_json(404, {"error": "Nenalezeno."})
        with connect() as db:
            cursor = db.execute("DELETE FROM items WHERE id=?", (identifier,))
        self.send_json(200 if cursor.rowcount else 404,
                       {"ok": True} if cursor.rowcount else {"error": "Položka neexistuje."})


if __name__ == "__main__":
    initialize()
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("Sklad běží na http://127.0.0.1:8000 (ukončení: Ctrl+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nUkončeno.")
    finally:
        server.server_close()
