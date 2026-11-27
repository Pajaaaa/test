"""Add or refresh ten sample inventory items without touching other items."""

import server


SAMPLES = [
    ("Šroub M6 × 30", "SRO-M6-30", 240, "ks", "Regál A1", "Pozinkovaný"),
    ("Matice M6", "MAT-M6", 380, "ks", "Regál A1", ""),
    ("Podložka M6", "POD-M6", 500, "ks", "Regál A2", ""),
    ("Vrtačka aku 18 V", "NAR-VRT-18", 4, "ks", "Skříň N1", "2 baterie v sadě"),
    ("Ochranné rukavice", "OOP-RUK-L", 35, "pár", "Regál B1", "Velikost L"),
    ("Lepicí páska 48 mm", "BAL-PAS-48", 68, "ks", "Regál B2", "Transparentní"),
    ("Kartonová krabice 40 × 30 × 30 cm", "BAL-KRA-4030", 120, "ks", "Regál C1", ""),
    ("Prodlužovací kabel 5 m", "ELE-PRO-5", 12, "ks", "Regál C2", ""),
    ("Čisticí prostředek 1 l", "UKL-CIS-1", 18, "l", "Skříň U1", ""),
    ("Izolační páska černá", "ELE-IZO-C", 0, "ks", "Regál B2", "Nutno doplnit"),
]


if __name__ == "__main__":
    server.initialize()
    with server.connect() as db:
        for name, sku, quantity, unit, location, note in SAMPLES:
            existing = db.execute("SELECT id FROM items WHERE sku = ?", (sku,)).fetchone()
            if existing:
                db.execute("""UPDATE items SET name=?, quantity=?, unit=?, location=?, note=?,
                    updated_at=? WHERE id=?""",
                    (name, quantity, unit, location, note, server.now(), existing["id"]))
            else:
                db.execute("""INSERT INTO items (name, sku, quantity, unit, location, note, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (name, sku, quantity, unit, location, note, server.now()))
        print(f"Ukázkové položky připraveny: {len(SAMPLES)}")
