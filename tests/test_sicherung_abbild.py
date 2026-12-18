"""Sicherung mit PostgreSQL-Abbild und Angebotsdokumenten (Datenbank-Auftrag 19.11.2026, Schritt 4).

Prüft:
- jede Sicherung hat nur EIN Format (Patrick 15.12.2026, ab 0.9.723): die geprüfte SQLite-Kopie, kein zusätzliches
  PostgreSQL-Abbild; Abbilder älterer Versionen neben einer geprüften Kopie fallen beim Aufräumen weg, ein Abbild
  ohne Kopie bleibt;
- aus einem Abbild (pg_abbild.erstellen, z. B. von älteren Versionen oder vor einem Server-Update) lässt sich
  weiterhin wiederherstellen (gleiche Daten, alter Stand vorher gesichert); ein beschädigtes Abbild
  wird abgewiesen, ohne etwas zu ändern;
- Angebotsdokumente: Spiegel der Ablage (nur Änderungen), ältere Stände bei Änderung/Löschung, Liste je Sicherung;
  zurückholen legt fehlende zurück, ersetzt abweichende (vorher beiseitegelegt), lässt neuere Dateien in Ruhe;
- Einstellung sicherung_dokumente = nein: keine Dokumente; Sicherung im Hintergrund nimmt die Dokumente mit;
- Aufräumen löscht Abbild und Dokumentenliste mit der Sicherung;
- Wiederherstellen-Dialog zeigt Abbild/Dokumente und bietet den Haken für die Dokumente an.

Aufruf: python tests/test_sicherung_abbild.py
"""
import datetime
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import db_verbindung, dokumente_sicherung, pg_abbild  # noqa: E402
from rohrlaser.datenbank import Datenbank, SicherungFehler  # noqa: E402


class _EigeneNamen:
    """Merkt sich die Zufallsnamen der eigenen Probe-Datenbanken (abbild_xxxx): andere Tests im selben Prüfserver
    legen gleichzeitig eigene an, gezählt werden nur die dieses Tests."""
    def __init__(self, echt):
        self.echt, self.namen = echt, []

    def token_hex(self, n):
        t = self.echt.token_hex(n)
        self.namen.append(f"abbild_{t}")
        return t


eigene_proben = _EigeneNamen(pg_abbild.secrets)
pg_abbild.secrets = eigene_proben


def ok(text):
    print("OK     " + text)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "Daten" / "rohrlaser.db")
if db_verbindung.ist_sqlite(db.con):
    print("übersprungen: nur mit PostgreSQL (werkzeuge/mit_pg.py)")
    sys.exit(0)
aid = db.angebot_neu(dict(kunde="Abbild GmbH"))
db.position_neu(aid, dict(stueck=7, bezeichnung="Rohr 1"))
ablage = tmp / "Ablage"
(ablage / "2026-00001 Abbild GmbH" / "STEP").mkdir(parents=True)
a_pdf = ablage / "2026-00001 Abbild GmbH" / "2026-00001 Angebot.pdf"
a_pdf.write_bytes(b"%PDF Stand 1")
a_step = ablage / "2026-00001 Abbild GmbH" / "STEP" / "teil.stp"
a_step.write_bytes(b"ISO-10303-21; Stand 1")
(ablage / "2026-00001 Abbild GmbH" / "~$Angebot.docx").write_bytes(b"Sperrdatei")
db.dokumente_ablage = lambda: ablage

s1 = db.sicherung()
info1 = __import__("json").loads(s1.with_suffix(".json").read_text(encoding="utf-8"))
assert not pg_abbild.pfad(s1).exists() and "pg_abbild" not in info1, info1
assert "Angebotsdokumente gesichert: 2 Dateien (2 neu" in info1.get("dokumente", ""), info1
liste1 = dokumente_sicherung.liste(s1)
assert set(liste1["dateien"]) == {"2026-00001 Abbild GmbH/2026-00001 Angebot.pdf",
                                   "2026-00001 Abbild GmbH/STEP/teil.stp"}, "Sperrdateien bleiben draußen"
spiegel = s1.parent / dokumente_sicherung.ORDNER / dokumente_sicherung.AKTUELL
assert (spiegel / "2026-00001 Abbild GmbH" / "2026-00001 Angebot.pdf").read_bytes() == b"%PDF Stand 1"
ok("Sicherung: nur die geprüfte SQLite-Datei (kein zweites Format) + Spiegel der Angebotsdokumente mit Liste")

# ------------------------------------------------------------------ Änderungen an den Dokumenten
time.sleep(0.05)
# neue Datei unter altem Namen (Spiegel auf derselben Platte ist ein Verweis, seit 17.12.2026: nur so bleibt der alte
# Stand; ein Überschreiben an Ort und Stelle träfe auch den Verweis)
(a_pdf.parent / "neu.tmp").write_bytes(b"%PDF Stand 2 (laenger)")
os.replace(a_pdf.parent / "neu.tmp", a_pdf)
os.utime(a_pdf, (time.time() + 10, time.time() + 10))
a_step.unlink()
neu = ablage / "2026-00002 Neu" / "neu.pdf"
neu.parent.mkdir()
neu.write_bytes(b"%PDF neu")
s2 = db.sicherung()
info2 = __import__("json").loads(s2.with_suffix(".json").read_text(encoding="utf-8"))
assert "(1 neu, 1 geändert)" in info2["dokumente"], info2["dokumente"]
alt = s1.parent / dokumente_sicherung.ORDNER / dokumente_sicherung.ALT / datetime.date.today().isoformat()
assert (alt / "2026-00001 Abbild GmbH" / "2026-00001 Angebot.pdf").read_bytes() == b"%PDF Stand 1"
assert (alt / "2026-00001 Abbild GmbH" / "STEP" / "teil.stp").is_file(), "gelöschte Datei: Stand aufgehoben"
s3 = db.sicherung()
info3 = __import__("json").loads(s3.with_suffix(".json").read_text(encoding="utf-8"))
assert "(0 neu, 0 geändert)" in info3["dokumente"], "unverändert: nichts kopiert"
ok("Spiegel: nur Änderungen, geänderte und gelöschte Dateien behalten ihren alten Stand")

# ------------------------------------------------------------------ Dokumente zurückholen (Stand Sicherung 1)
z = dokumente_sicherung.zurueckholen(s1, ablage)
assert (z["zurueck"], z["ersetzt"], z["fehlt"]) == (1, 1, []), z
assert a_pdf.read_bytes() == b"%PDF Stand 1" and a_step.read_bytes() == b"ISO-10303-21; Stand 1"
assert neu.read_bytes() == b"%PDF neu", "später entstandene Datei bleibt"
beiseite = list((ablage / dokumente_sicherung.VOR_WIEDERHERSTELLUNG).rglob("2026-00001 Angebot.pdf"))
assert len(beiseite) == 1 and beiseite[0].read_bytes() == b"%PDF Stand 2 (laenger)", "abweichender Stand beiseite"
assert "1 zurückgelegt, 1 ersetzt" in dokumente_sicherung.text(z)
z = dokumente_sicherung.zurueckholen(s1, ablage)
assert z["unveraendert"] == 2 and z["zurueck"] == z["ersetzt"] == 0
assert all(not r.startswith(dokumente_sicherung.VOR_WIEDERHERSTELLUNG) for r in dokumente_sicherung.bestand(ablage))
ok("Dokumente zurückholen: fehlende zurück, abweichende ersetzt (vorher beiseite), neuere unberührt, zweites Mal "
   "nichts zu tun")

# ------------------------------------------------------------------ Wiederherstellen aus dem Abbild
(tmp / "Abbild").mkdir()
abbild1 = pg_abbild.erstellen(db.con, tmp / "Abbild" / "stand1.db")       # Stand wie Sicherung 1
enthalten = pg_abbild.tabellen_mit_daten(abbild1)
assert {"angebote", "positionen", "kunden", "einstellungen"} <= enthalten, enthalten
db.angebot_aendern(aid, "kunde", "Später GmbH")
db.position_neu(aid, dict(stueck=99))
info, vorher = db.wiederherstellen(abbild1)
assert db.angebot(aid)["kunde"] == "Abbild GmbH"
assert [p["stueck"] for p in db.positionen(aid)] == [7]
assert vorher.is_file() and not pg_abbild.pfad(vorher).exists(), "alter Stand vorher gesichert, ein Format"
kaputt = tmp / "kaputt.pgdump"
kaputt.write_bytes(abbild1.read_bytes()[:200])
try:
    db.wiederherstellen(kaputt)
    raise AssertionError("beschädigtes Abbild angenommen")
except (SicherungFehler, OSError):
    pass
assert db.angebot(aid)["kunde"] == "Abbild GmbH", "beschädigtes Abbild ändert nichts"
assert eigene_proben.namen, "Wiederherstellen aus dem Abbild ging über eine Probe-Datenbank"
reste = [n for (n,) in db.con.execute("SELECT datname FROM pg_database WHERE datname LIKE 'abbild_%'").fetchall()
         if n in eigene_proben.namen]
assert not reste, f"Probe-Datenbanken wieder gelöscht: {reste}"
ok("Wiederherstellen aus dem PostgreSQL-Abbild: gleiche Daten, alter Stand gesichert; beschädigtes Abbild abgewiesen")

# ------------------------------------------------------------------ Einstellung, Hintergrund, Aufräumen
db.einstellung_setzen("sicherung_dokumente", "nein")
s4 = db.sicherung()
assert not dokumente_sicherung.listenpfad(s4).exists()
db.einstellung_setzen("sicherung_dokumente", "ja")
from rohrlaser.datenbank import SicherungLauf  # noqa: E402
ordner_h = tmp / "Hintergrund"
lauf = SicherungLauf(db, ordner_h, db.dokumente_fuer_sicherung())
assert lauf.warten(120) and lauf.fehler is None, lauf.fehler
assert not lauf.info.get("pg_abbild") and "Angebotsdokumente gesichert" in lauf.info.get("dokumente", ""), lauf.info
assert not pg_abbild.pfad(lauf.pfad).exists() and dokumente_sicherung.listenpfad(lauf.pfad).is_file()
ordner_r = tmp / "Aufraeumen"
for _ in range(3):
    db.sicherung(ordner_r, behalten=1)
assert len(list(ordner_r.glob("*.db"))) == 1 and len(list(ordner_r.glob("*.pgdump"))) == 0
assert len(list(ordner_r.glob("*.dokumente.json"))) == 1
ok("Einstellung „nein“ ohne Dokumente; Sicherung im Hintergrund nur mit Kopie und Dokumenten; Aufräumen löscht mit")

# ------------------------------------------------------------------ doppelte Abbilder älterer Versionen
ordner_d = tmp / "Doppelt"
geprueft = db.sicherung(ordner_d, zusatz="vor_Test")
doppelt = geprueft.with_suffix(".pgdump")
doppelt.write_bytes(abbild1.read_bytes())                   # wie von 0.9.722 und älter: Kopie + Abbild
allein = ordner_d / "rohrlaser_2026-01-01_120000_vor_alt.pgdump"
allein.write_bytes(abbild1.read_bytes())                    # Abbild ohne Kopie: einzige Sicherung dieses Stands
ohne_json = ordner_d / "rohrlaser_2026-01-02_120000_vor_halb.db"
ohne_json.write_bytes(b"halb")                              # Kopie ohne Beschreibung (nicht geprüft)
ohne_json.with_suffix(".pgdump").write_bytes(abbild1.read_bytes())
db.sicherung(ordner_d)
assert geprueft.is_file() and not doppelt.exists(), "Abbild neben geprüfter Kopie entfernt"
assert allein.is_file(), "Abbild ohne Kopie bleibt"
assert ohne_json.with_suffix(".pgdump").is_file(), "Abbild neben ungeprüfter Kopie bleibt"
ok("Aufräumen: Abbild neben geprüfter Kopie weg; Abbild ohne Kopie oder neben ungeprüfter Kopie bleibt")

# ------------------------------------------------------------------ Dialog
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import sicherung_dialog  # noqa: E402

app = QApplication.instance() or QApplication([])
zeilen = sicherung_dialog.sicherungen_lesen([s1.parent])
z1 = next(z for z in zeilen if z["pfad"] == s1)
z4 = next(z for z in zeilen if z["pfad"] == s4)
assert not z1["abbild"] and z1["dokumente"] and not z4["abbild"] and not z4["dokumente"]
ok("Wiederherstellen-Dialog kennt Dokumente je Sicherung (kein Abbild mehr)")
db.schliessen()

# ------------------------------------------------------------------ lange Pfade (Supportpaket 23.11.2026)
import ntpath  # noqa: E402
from unittest import mock  # noqa: E402

assert dokumente_sicherung.lang("/a/b") == Path("/a/b")                 # außer Windows unverändert
with mock.patch.object(dokumente_sicherung.os, "name", "nt"), mock.patch.object(dokumente_sicherung.os, "path", ntpath):
    assert str(dokumente_sicherung.lang("C:\\Daten\\Sicherung")) == "\\\\?\\C:\\Daten\\Sicherung"
    assert str(dokumente_sicherung.lang("\\\\server\\frei\\x")) == "\\\\?\\UNC\\server\\frei\\x"
    assert str(dokumente_sicherung.lang("\\\\?\\C:\\x")) == "\\\\?\\C:\\x"
ok("Lange Pfade: Spiegel der Ablage unter Windows mit \\\\?\\ (Mail-Namen über 260 Zeichen)")
print("OK: Sicherung in einem Format mit Angebotsdokumenten")
