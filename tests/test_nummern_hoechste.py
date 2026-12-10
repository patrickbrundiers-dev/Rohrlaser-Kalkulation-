"""C-2026-008 Paket 6b (C8-06): höchste Angebotsnummer per SQL statt alle Nummern zu lesen – gleiches Ergebnis.

nummern.hoechster_lokal las vorher alle Nummern und rechnete in Python (zaehler); jetzt sucht die Datenbank das
Maximum. Geprüft wird, dass beide Wege für schwierige Nummern dasselbe ergeben, in PostgreSQL (Datenbank) und in
SQLite (Austauschdateien): Fassungen (2026-00042-2), vorläufige (V-PB-7), alte Formen (A-2026-0001, 2026-0042 mit nur
4 Stellen), Leerzeichen, 6-stellige Zähler, Text dahinter, leer; dazu die zuletzt vergebene Nummer (gelöschtes Angebot).
Außerdem: angebot_neu vergibt danach lückenlos die nächste Nummer.

Aufruf: python tests/test_nummern_hoechste.py
"""
import sqlite3
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
from rohrlaser import nummern  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def alt(nummern_liste, letzte):
    """Rechnung vor C-2026-008 (Referenz)."""
    return max((nummern.zaehler(n) for n in list(nummern_liste) + [letzte]), default=0)


FAELLE = [
    ([], None),
    (["2026-00042"], None),
    (["2026-00042", "2026-00042-2", "2026-00107-3"], None),
    (["V-PB-7", "V-AB-12-2", "A-2026-0001", "2026-0099", "PB-2026-00500"], None),
    (["2026-00042", " 2027-00100 ", "2026-00099x", "2026-1x0001", ""], None),
    (["2026-00042", "2026-123456", "2025-00731"], None),
    (["2026-00042"], "2026-00050"),
    (["2026-00042"], "2026-00010"),
    (["V-PB-1"], "V-PB-3"),
    (["2026-00042", "20a6-99999", "2026--99999", "2026-9999-9", "-2026-99999", "2026-999 99", "2026_99999"], None),
]


class SqliteDb:
    """Austauschdatei (SQLite) mit der Tabelle angebote und der zuletzt vergebenen Nummer."""
    def __init__(self, liste, letzte):
        self.con = sqlite3.connect(":memory:")
        self.con.execute("CREATE TABLE angebote (id INTEGER PRIMARY KEY, nummer TEXT)")
        self.con.executemany("INSERT INTO angebote (nummer) VALUES (?)", [(n,) for n in liste])
        self.letzte = letzte

    def einstellung(self, name):
        assert name == "letzte_angebotsnummer"
        return self.letzte


for liste, letzte in FAELLE:
    assert nummern.hoechster_lokal(SqliteDb(liste, letzte)) == alt(liste, letzte), (liste, letzte)
print(f"OK     SQLite: {len(FAELLE)} Fälle gleich der bisherigen Rechnung")

tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
for i, (liste, letzte) in enumerate(FAELLE):
    with db.con:
        db.con.execute("DELETE FROM angebote")
        for n in liste:
            db.con.execute("INSERT INTO angebote (nummer, datum, kunde) VALUES (?, ?, ?)", (n, "2026-12-09", f"T{i}"))
    db._einstellung_schreiben("letzte_angebotsnummer", letzte)
    assert nummern.hoechster_lokal(db) == alt(liste, letzte), (liste, letzte, nummern.hoechster_lokal(db))
print(f"OK     PostgreSQL: {len(FAELLE)} Fälle gleich der bisherigen Rechnung")

with db.con:
    db.con.execute("DELETE FROM angebote")
db._einstellung_schreiben("letzte_angebotsnummer", "2026-00041")
a = db.angebot_neu(dict(kunde="Neu", datum="2026-12-09"))
b = db.angebot_neu(dict(kunde="Neu", datum="2026-12-09"))
assert [db.angebot(x)["nummer"] for x in (a, b)] == ["2026-00042", "2026-00043"]
assert db.einstellung("letzte_angebotsnummer") == "2026-00043"
db.angebot_loeschen(b, trotz_schutz=True)
c = db.angebot_neu(dict(kunde="Neu", datum="2026-12-09"))
assert db.angebot(c)["nummer"] == "2026-00044"          # gelöschte Nummer nie wieder
print("OK     angebot_neu: nächste Nummer lückenlos, gelöschte Nummer wird nicht wieder vergeben")
db.schliessen()
print("\nAlle Prüfungen bestanden.")
