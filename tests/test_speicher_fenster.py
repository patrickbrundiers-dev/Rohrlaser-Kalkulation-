"""Datenhaltung Phase C (14.12.2026): Speicherübersicht im Programm (M1), Hinweis zweiter Sicherungsordner auf
demselben Laufwerk (M4), Server-Protokoll begrenzt (M5), Angebots-Cache schrumpft nach dem Aufräumen (M8).

S1 Hauptadmin → „Speicher und Sicherungen …“ misst im Hintergrund dieselben Bereiche wie werkzeuge/speicheranalyse.py,
   zeigt Bereiche, Angebote, Sicherungen und Orte und verändert dabei keine Datei (Prüfsumme vorher/nachher);
S2 das Fenster hat keinen Knopf, der löscht; „Bericht speichern …“ schreibt bericht.md/ergebnis.json/dateien.csv,
   anonym ohne Kundennamen;
S3 Hinweis, wenn der zweite Sicherungsordner auf demselben Laufwerk liegt, keiner bei anderem Laufwerk;
S4 pg_server.log über 10 MB wird beim Start zu pg_server.alt.log, kleinere bleiben;
S5 Rechenmerker-Datei wird nach dem Entfernen veralteter Einträge kleiner (VACUUM), gültige Einträge bleiben;
   scheitert das Verkleinern, steht es im Protokoll;
S6 geänderte Ordner verwerfen eine alte Messung.
Aufruf: python tests/test_speicher_fenster.py
"""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "programm"))

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from rohrlaser import dauermerker, pg_lokal, speicheranalyse as sa, speicher_fenster as sf  # noqa: E402

app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp(prefix="speicher_fenster_"))


def ok(text):
    print("OK    ", text)


def datei(p, inhalt):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(inhalt if isinstance(inhalt, bytes) else inhalt.encode("utf-8"))


def bestand(wurzel):
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(wurzel).rglob("*") if p.is_file()}


# ---------------------------------------------------------------- S1/S2 Fenster
daten, ablage, zweit = tmp / "Daten", tmp / "Angebote", tmp / "Sicherung2"
STEP = os.urandom(200_000)
datei(daten / "Sicherung" / "rohrlaser_2026-12-13_beenden.db", b"")
con = sqlite3.connect(daten / "Sicherung" / "rohrlaser_2026-12-13_beenden.db")
con.execute("CREATE TABLE angebote (id INTEGER PRIMARY KEY, nummer TEXT)")
con.execute("INSERT INTO angebote (nummer) VALUES ('2026-00001')")
con.commit()
con.close()
datei(daten / "Sicherung" / "rohrlaser_2026-12-13_beenden.pgdump", os.urandom(30_000))
datei(daten / "pg_server.log", "log\n" * 100)
datei(ablage / "2026-00001 Kunde Geheim" / "STEP" / "teil.stp", STEP)
datei(ablage / "2026-00001 Kunde Geheim" / "Anfrage" / "teil.stp", STEP)
datei(ablage / "2026-00001 Kunde Geheim" / "Angebot 2026-00001.pdf", os.urandom(80_000))
datei(ablage / "2026-00002 Kunde B" / "Angebot 2026-00002.pdf", os.urandom(60_000))
zweit.mkdir()


class Db:
    pfad = daten / "pg"
    werte = {"sicherung_ordner2": str(zweit), "teilen_ordner": "", "ppease_ordner": None}

    def einstellung(self, name):
        return self.werte.get(name)


class Haupt:
    db = Db()
    programmordner = None

    def ablage_lokal(self):
        return ablage


f = Haupt()
o = sf.orte(f)
assert o == {"daten": str(daten), "ablage": str(ablage), "sicherung2": str(zweit)}, o
vorher = bestand(tmp)
w = sf.SpeicherFenster(None)
w.f, w.orte = f, o                      # ohne Hauptfenster gebaut: Orte von Hand
w._orte_zeigen()
assert not w.knoepfe["Bericht speichern …"].isEnabled()
w.messen(warten=True)
assert bestand(tmp) == vorher, "Messen hat Dateien verändert"
assert w.erg["gesamt"] == sum(p.stat().st_size for p in tmp.rglob("*") if p.is_file())
bereiche = {w.bereiche.item(i, 0).text() for i in range(w.bereiche.rowCount())}
assert "Datenbank: Server-Protokoll (pg_server.log)" in bereiche, bereiche
assert w.angebote.rowCount() == 2 and w.sicherungen.rowCount() == 1 and w.orte_tab.rowCount() == 3
assert w.erg["duplikate"]["ueberzaehlig"] == len(STEP)
assert w.leiste.werte["angebote"].text() == "2"
assert w.knoepfe["Bericht speichern …"].isEnabled()
ok(f"S1 Speicherübersicht: {len(bereiche)} Bereiche, 2 Angebote, 1 Sicherung, 3 Orte; nichts verändert")

texte = {k.text() for k in w.findChildren(QPushButton)}
assert not [t for t in texte if any(x in t.lower() for x in ("lösch", "aufräum", "bereinig", "entfern"))], texte
w.anonym.setChecked(True)
aus = w.bericht_speichern(tmp / "Berichte")
for n in ("bericht.md", "ergebnis.json", "dateien.csv"):
    inhalt = (aus / n).read_text(encoding="utf-8-sig")
    assert "Geheim" not in inhalt, n
assert json.loads((aus / "ergebnis.json").read_text(encoding="utf-8"))["gesamt"] == w.erg["gesamt"]
assert "Kunde Geheim" in w.angebote.item(0, 0).text() + w.angebote.item(1, 0).text(), "Anzeige bleibt mit Namen"
ok("S2 kein Knopf löscht; Bericht speichern schreibt bericht.md/ergebnis.json/dateien.csv, anonym ohne Kundennamen")

# ---------------------------------------------------------------- S3 gleiches Laufwerk
gleich = [t for s, t in sf.hinweise(o) if "demselben Laufwerk" in t]
assert gleich and sa.gleiches_laufwerk(daten, zweit)
assert any("demselben Laufwerk" in t for _, t in w.hinweis_texte) and w.hinweis_lay.count() == len(w.hinweis_texte)
if os.name == "nt":
    assert not sa.gleiches_laufwerk("C:\\Daten", "D:\\Sicherung")
else:
    assert not sa.gleiches_laufwerk(daten, "/proc") or os.stat(daten).st_dev == os.stat("/proc").st_dev
assert not [t for s, t in sf.hinweise({"daten": str(daten)}) if "demselben Laufwerk" in t]
assert not sa.gleiches_laufwerk(daten, None)
ok("S3 Hinweis bei zweitem Sicherungsordner auf demselben Laufwerk, sonst keiner")
w.aktualisieren()                                   # gleiche Orte: Messung bleibt
assert w.erg is not None and w.knoepfe["Bericht speichern …"].isEnabled()
Db.werte["sicherung_ordner2"] = ""
w.aktualisieren()                                   # Orte geändert: alte Messung gilt nicht mehr
assert w.erg is None and w.bereiche.rowCount() == 0 and not w.knoepfe["Bericht speichern …"].isEnabled()
assert w.bericht_speichern(tmp / "Berichte2") is None and "neu messen" in w.meldung.text()
ok("S6 geänderte Ordner verwerfen die alte Messung (kein Bericht mit alten Zahlen)")
w.close()

# ---------------------------------------------------------------- S4 pg_server.log
log = tmp / "pg" / "pg_server.log"
datei(log, b"x" * 1000)
assert not pg_lokal.log_begrenzen(log, grenze=2000) and log.stat().st_size == 1000
datei(log.with_name("pg_server.alt.log"), b"ganz alt")
datei(log, b"y" * 3000)
assert pg_lokal.log_begrenzen(log, grenze=2000)
assert not log.exists() and log.with_name("pg_server.alt.log").read_bytes() == b"y" * 3000
assert not pg_lokal.log_begrenzen(log)                      # fehlt: nichts zu tun, kein Fehler
assert pg_lokal.LOG_MAX == 10 * 1024 * 1024
ok("S4 pg_server.log über der Grenze wird pg_server.alt.log (ältere ersetzt), kleinere bleiben")

# ---------------------------------------------------------------- S5 Cache schrumpft
merker = tmp / "Rechenmerker"
dauermerker.einrichten(merker)
for i in range(400):
    dauermerker.ablegen("test", dauermerker.schluessel("s", i), os.urandom(4000).hex(), angebot=7)
dauermerker.ablegen("test", dauermerker.schluessel("bleibt"), "gültig", angebot=7)
assert dauermerker.leeren()
pfad = next(merker.rglob("*.db"))
d = dauermerker._datei(7)
with dauermerker._sperre:
    d.oeffnen().execute("UPDATE merker SET version='0.0.1' WHERE length(wert) > 100")
    d.oeffnen().execute("PRAGMA wal_checkpoint(TRUNCATE)")
gross = pfad.stat().st_size
weg = dauermerker.aufraeumen({7})
klein = pfad.stat().st_size
assert weg["eintraege"] == 400, weg
assert klein < gross / 4, (gross, klein)
assert dauermerker.holen("test", dauermerker.schluessel("bleibt"), angebot=7) == "gültig"
roh = sqlite3.connect(tmp / "x.db", isolation_level=None)
roh.execute("CREATE TABLE t (a)")
roh.execute("BEGIN")
assert dauermerker.schrumpfen(roh) is False         # VACUUM in offener Transaktion: gemeldet, nicht verschluckt
roh.execute("ROLLBACK")
roh.close()
dauermerker.einrichten(None)
ok(f"S5 Angebots-Cache nach dem Aufräumen {gross // 1024} KB -> {klein // 1024} KB, gültiger Eintrag bleibt")
print("Alle Prüfungen Speicherübersicht/Datenhaltung Phase C bestanden.")
