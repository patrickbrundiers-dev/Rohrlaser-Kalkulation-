"""Lückenplan Paket 5 Teil 2 (A-2026-005 Paket 5): die Rohrlaser Auslastung als Seite Fertigung → Auslastung.

- M1 nicht verbunden: Prognose der Kalkulation wie bisher, Knopf „Mit Rohrlaser Auslastung verbinden …“
- M2 verbunden: derselbe Arbeitsbereich wie im eigenen Programm, eingebettet (ohne Update/Datenspeicher-Knopf),
  erst beim Öffnen geladen; Prognose zuschaltbar
- M3 Takt ruht, solange die Seite verdeckt ist; Schließen gibt die Datenbank frei
- M4 Fehler beim Öffnen: Meldung mit Diagnose auf der Seite, nichts reißt ab; Lösen führt zur Prognose zurück
- M5 „Datenbank an anderem Ort“ im eingebetteten Bereich merkt den Ort in der Kalkulation, nicht in Auslastung.ini
- M6 gleiche Datei parallel: was die eigenständige Auslastung speichert, sieht die Seite (gleicher Datenbestand)
- M7 Rechte: ohne Zugangssystem der Kalkulation gelten die Rollen der Auslastung; Auswahl Ordner -> Datei

Aufruf: python tests/test_auslastung_modul_p5b.py   (QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

app = QApplication.instance() or QApplication([])
import rl_auslastung  # noqa: E402
from rl_auslastung import daten, ort  # noqa: E402
from rohrlaser import auslastung_modul as M  # noqa: E402
from rohrlaser import db_verbindung  # noqa: E402
from rohrlaser.auslastung_modul_seite import FEHLER, MODUL, PROGNOSE, AuslastungModulSeite  # noqa: E402

D = datetime.date
tmp = Path(tempfile.mkdtemp())
os.environ["RLA_BENUTZER"] = "test"


class KalkDb:
    """Nur was die Seite von der Datenbank der Kalkulation braucht: Einstellungen je Platz und der Ort."""
    def __init__(self):
        self.werte, self.pfad = {}, tmp / "kalk" / "rohrlaser.db"

    def einstellung(self, name):
        return self.werte.get(name)

    def einstellung_setzen(self, name, wert):
        self.werte[name] = wert


class Prognose(QLabel):
    def __init__(self):
        super().__init__("Prognose")
        self.geladen = 0

    def laden(self):
        self.geladen += 1


class Fenster:
    def __init__(self):
        self.db = KalkDb()


f = Fenster()
prognose = Prognose()
seite = AuslastungModulSeite(f, prognose)
seite.resize(1400, 860)
seite.show()
app.processEvents()

# ---------------------------------------------------------------- M1 nicht verbunden
assert not seite.verbunden() and seite.laden() == PROGNOSE and prognose.geladen == 1
assert seite.k_verbinden.isVisible() and not seite.k_loesen.isVisible() and seite.bereich is None
assert "Prognose" in seite.kopf_text.text()

# ---------------------------------------------------------------- M2 verbunden
ordner = tmp / "gemeinsam"
eigen = daten.Daten(ordner / "Daten" / "Auslastung.db")                 # eigenständige Auslastung, gleiche Datei
eigen.auftrag_speichern(dict(nummer="AU-1", kunde="Kramer", maschine="LT7", kalk_min=600,
                             liefertermin=D.today() + datetime.timedelta(days=5)))
assert M.pfad_aus_wahl(ordner) == ordner / "Daten" / "Auslastung.db"   # Ordner gewählt: Daten/Auslastung.db
assert seite.verbinden(ordner) == MODUL
assert f.db.werte[M.EINSTELLUNG] == str(ordner / "Daten" / "Auslastung.db")
b = seite.bereich
assert b is not None and b.eingebettet and seite.stapel.currentIndex() == MODUL
assert not b.k_update.isVisible() and not b.k_speicher.isVisible()
assert rl_auslastung.VERSION in seite.kopf_text.text() and seite.k_loesen.isVisible() and not seite.k_verbinden.isVisible()
assert [b.reiter.tabText(i) for i in range(b.reiter.count())][:2] == ["Aufträge", "Auslastung"]
assert "AU-1" in [b.liste.item(r, 0).text() for r in range(b.liste.rowCount())]
assert b.db.rechte_quelle is M.rechte_quelle and M.rechte_quelle("auslastung_planen") is None
seite.k_prognose.setChecked(True)                                       # Prognose zuschalten und zurück
assert seite.stapel.currentIndex() == PROGNOSE and prognose.geladen == 2
seite.k_prognose.setChecked(False)
assert seite.stapel.currentIndex() == MODUL and seite.bereich is b      # nicht neu gebaut

# ---------------------------------------------------------------- M6 gleiche Datei parallel
eigen.auftrag_speichern(dict(nummer="AU-2", kunde="Becker", maschine="T03", kalk_min=120,
                             liefertermin=D.today() + datetime.timedelta(days=9)))
b.takt()                                                                # 5-s-Takt: anderer Platz hat geschrieben
assert "AU-2" in [b.liste.item(r, 0).text() for r in range(b.liste.rowCount())]

# ---------------------------------------------------------------- M3 Takt ruht verdeckt
assert b.uhr.isActive()
seite.hide()
app.processEvents()
assert not b.uhr.isActive()
seite.show()
app.processEvents()
assert b.uhr.isActive()

# ---------------------------------------------------------------- M5 anderer Ort aus dem eingebetteten Bereich
ini_vorher = (ort.basis() / ort.INI).exists()
anders = tmp / "anders" / "Auslastung.db"
assert b.datenbank_waehlen(anders)
assert f.db.werte[M.EINSTELLUNG] == str(anders) and b.db.pfad == anders
assert (ort.basis() / ort.INI).exists() == ini_vorher                   # Auslastung.ini unberührt
assert b.db.rechte_quelle is M.rechte_quelle

# ---------------------------------------------------------------- M4 Fehler beim Öffnen, Lösen
seite.schliessen()
assert seite.bereich is None and seite.adb is None
SQLITE = not db_verbindung.pg_test_an()        # im PostgreSQL-Prüflauf gibt es keine Dateien zum Beschädigen
kaputt = tmp / "kaputt.db"
kaputt.write_bytes(b"keine Datenbank" * 50)
if not SQLITE:                                  # Fehler beim Öffnen anders erzwingen: der Kern wirft
    import rl_auslastung.daten as _d
    _alt = _d.Daten.__init__
    _d.Daten.__init__ = lambda self, *a, **k: (_ for _ in ()).throw(_d.Fehler("file is not a database"))
assert seite.verbinden(kaputt) == FEHLER and seite.bereich is None
assert "lässt sich nicht öffnen" in seite.fehler.toPlainText() and str(kaputt) in seite.fehler.toPlainText()
assert "not a database" in seite.fehler.toPlainText()
assert seite.k_verbinden.isVisible() and seite.k_prognose.isVisible()
seite.k_prognose.setChecked(True)                                       # Prognose bleibt erreichbar
assert seite.stapel.currentIndex() == PROGNOSE
assert seite.loesen() == PROGNOSE and not f.db.werte[M.EINSTELLUNG] and M.ort(f.db) is None
assert seite.k_verbinden.isVisible() and not seite.fehler_text
if not SQLITE:
    _d.Daten.__init__ = _alt

# ---------------------------------------------------------------- M7 Neuere Datenbank: Meldung statt Absturz
if SQLITE:
    neuer = tmp / "neuer" / "Auslastung.db"
    dn = daten.Daten(neuer)
    dn.con.execute(f"PRAGMA user_version = {daten.SCHEMA + 5}")
    dn.con.commit()
    dn.schliessen()
    assert seite.verbinden(neuer) == FEHLER and "neueren Programmversion" in seite.fehler.toPlainText()
    seite.loesen()

seite.close()
eigen.schliessen()
print("test_auslastung_modul_p5b: alle Prüfungen bestanden")
