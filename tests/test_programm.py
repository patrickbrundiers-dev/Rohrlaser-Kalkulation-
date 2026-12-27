"""Prüft das Windows-Programm: Datenbank, Beispieldaten, Prüfregeln, Oberfläche (Schritt 1);
Angebote, STEP-Übernahme, Optimierung und Angebotsfenster (Schritt 2), Staffeln und Ausgaben (Schritt 3).
Die Rechnung selbst rechnet tests/test_abnahme.py unabhängig nach.

Aufruf: python tests/test_programm.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import math
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
import feste_zeiten  # noqa: E402
import db_roh  # noqa: E402
from rohrlaser import db_verbindung  # noqa: E402
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rohrlaser.datenbank import SCHEMA_VERSION, Datenbank  # noqa: E402
from rohrlaser import normprofile  # noqa: E402
from rohrlaser.stammdaten import (TABELLE, PROFILE, PREISE, beispieldaten, flaeche_berechnet,  # noqa: E402
                                  preis_je_m_automatisch, pruefen, wert_aus_text, wert_als_text)

tmp = Path(tempfile.mkdtemp())


def zuschlaege_wie_bisher(db):
    """Referenzwerte unten gelten mit den Zuschlägen, die bis 0.6.4 Vorgabe waren (seit 0.6.5 Vorgabe 0)."""
    db.einstellung_setzen("zuschlag_material", 0.10)
    db.einstellung_setzen("zuschlag_fertigung", 0.15)


# 1) Neue Datenbank: Beispieldaten und Vorgaben der Einstellungen
db = Datenbank(tmp / "a" / "rohrlaser.db")
assert db.einstellung("stammdaten_herkunft") == "Beispieldaten"
for name, zeilen in beispieldaten().items():
    gelesen = [{k: v for k, v in z.items() if k != "id"} for z in db.zeilen(name)
               if not (name == "profile" and (z["form"] == "RP-Profil"      # RP-Bibliothek kommt dazu (rp_profile)
                                              or z.get("bemerkung") == normprofile.STANDARD_BEMERKUNG
                                              or str(z.get("profil_id") or "").startswith(normprofile.KANT_REIHEN)))]  # U-/Kantprofile
    assert gelesen == zeilen, name
assert db.einstellung("zuschlag_fertigung") == 0 and db.einstellung("zuschlag_material") == 0 and db.einstellung("standard_stange") == 6000
assert db.einstellung("mwst") == 0.19
assert db.einstellung("profilformen").splitlines() == ["Rundrohr", "Quadratrohr", "Rechteckrohr", "U-Profil", "C-Profil",
                                                       "L-Profil", "Flachstahl", "I-/H-Träger", "T-Profil",
                                                       "RP-Profil", "Flachoval", "Halbflachoval", "Elliptisch",
                                                       "Vieleckrohr", "Sonderprofil"]

# 2) Eingabe: deutsche Zahlen, Bereiche, ganze Zahlen, Datum
f = PROFILE.feld("a")
assert wert_aus_text(f, "42,4") == 42.4 and wert_aus_text(f, "42.4") == 42.4 and wert_aus_text(f, " ") is None
for falsch in ("abc", "0,5", "1001"):
    try:
        wert_aus_text(f, falsch)
        raise AssertionError(falsch)
    except ValueError:
        pass
fl = PREISE.feld("lieferlaenge")
assert wert_aus_text(fl, "6.000") == 6000 and wert_als_text(fl, 6000) == "6.000"
try:
    wert_aus_text(fl, "6000,5")
    raise AssertionError("ganze Zahl")
except ValueError:
    pass
assert wert_aus_text(PREISE.feld("gueltig_ab"), "01.10.2026") == "2026-10-01"
assert wert_als_text(PREISE.feld("preis"), 1234.5) == "1.234,50"

# 3) Berechnete Spalten
assert abs(flaeche_berechnet(dict(profil_id="x", form="Rundrohr", a=42.4, wand=2)) - math.pi / 4 * (42.4 ** 2 - 38.4 ** 2)) < 1e-9
assert flaeche_berechnet(dict(profil_id="x", form="Quadratrohr", a=40, wand=3)) == 40 * 40 - 34 * 34
assert flaeche_berechnet(dict(profil_id="x", form="Rechteckrohr", a=60, b=40, wand=3)) == 60 * 40 - 54 * 34
assert flaeche_berechnet(dict(profil_id="x", form="Rechteckrohr", a=60, b=None, wand=3)) is None
k = db.kontext()
p = preis_je_m_automatisch(dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219"), k)
assert abs(p - 444 * 7.85 / 1000 * 1000 / 1000) < 1e-9, p

# 4) Prüfung (Spalte 'Prüfung') und Eingabeprüfungen
ok = lambda t, z: pruefen(TABELLE[t], z, k)
assert ok("profile", dict(profil_id="RR 1", form="Rundrohr", a=20, wand=10)).startswith("FEHLER: Wandstärke")
assert ok("profile", dict(profil_id="RE 1", form="Rechteckrohr", a=60, wand=3)) == "FEHLER: Abmessung B fehlt"
assert ok("profile", dict(profil_id="SP 1", form="Sonderprofil", flaeche_manuell=300)).startswith(
    "WARNUNG: Wandstärke fehlt")      # ohne Wandstärke keine Schneidzeit
assert ok("profile", dict(profil_id="SP 1", form="Sonderprofil", flaeche_manuell=300, wand_max=4)) == "OK"
assert ok("profile", dict(profil_id="SP 2", form="Sonderprofil")).startswith("FEHLER: Querschnitt")
assert ok("profile", dict(profil_id="X", form="Dreieck", a=20, wand=2)) == "FEHLER: Profilform unbekannt"
z = dict(profil_id="RR 42,4x2,0", werkstoff_id="S235-10219", basis="€/kg", preis=1.2)
assert ok("preise", z) == "OK"
assert ok("preise", dict(z, profil_id="RR 99")) == "FEHLER: Profil-ID unbekannt"
assert ok("preise", dict(z, werkstoff_id="X")) == "FEHLER: Werkstoff-ID unbekannt"
assert ok("preise", dict(z, preis=None)) == "FEHLER: Preis [€] fehlt"
assert ok("preise", dict(z, basis="€/Stange")) == "FEHLER: Stangenlänge fehlt"
assert ok("schneiddaten", dict(maschinen_id="RL-9", werkstoff_id="1.4301", wand_bis=2, vorschub_gross=100)) \
    == "FEHLER: Maschinen-ID unbekannt"
for t in TABELLE.values():
    for zeile in db.zeilen(t.name):
        assert pruefen(t, zeile, k) == "OK", (t.name, zeile, pruefen(t, zeile, k))

# 5) Umbenennen eines Schlüssels ändert die Verweise mit; doppelte Schlüssel werden abgewiesen
pid = next(z["id"] for z in db.zeilen("profile") if z["profil_id"] == "RR 42,4x2,0")
n_stamm = sum(1 for z in db.zeilen("materialstamm") if z["profil_id"] == "RR 42,4x2,0")
assert db.verweise("profile", pid) == 2 + n_stamm      # 2 Preise + Materialstamm (Materialdatenbank 23.11.2026)
db.aendern("profile", pid, "profil_id", "RR 42,4x2")
assert db.einstellung("stammdaten_herkunft") == "eigene Werte"   # Startseite: keine Beispielwerte mehr
assert sum(1 for z in db.zeilen("preise") if z["profil_id"] == "RR 42,4x2") == 2
assert not any(z["profil_id"] == "RR 42,4x2,0" for z in db.zeilen("preise"))
assert sum(1 for z in db.zeilen("materialstamm") if z["profil_id"] == "RR 42,4x2") == n_stamm
assert not any(z["profil_id"] == "RR 42,4x2,0" for z in db.zeilen("materialstamm"))
try:
    db.aendern("profile", pid, "profil_id", "QR 40x40x3")
    raise AssertionError("doppelte Profil-ID angenommen")
except ValueError as e:
    assert "gibt es schon" in str(e)
wid = next(z["id"] for z in db.zeilen("werkstoffe") if z["werkstoff_id"] == "1.4301")
db.aendern("werkstoffe", wid, "werkstoff_id", "1.4301-K240")
assert sum(1 for z in db.zeilen("preise") if z["werkstoff_id"] == "1.4301-K240") == 1
neu = db.neu("preise")
db.aendern("preise", neu, "profil_id", "QR 40x40x3")
try:
    db.aendern("preise", neu, "werkstoff_id", "S235-10219")
    raise AssertionError("doppelter Preis angenommen")
except ValueError:
    pass
db.loeschen("preise", [neu])

# 6) Stammdaten ersetzen setzt Tabellen und Einstellungen in einem Schritt
daten = beispieldaten()
daten["preise"] = daten["preise"][:3]
db.stammdaten_ersetzen(daten, {"zuschlag_fertigung": 0.2}, "Test")
assert db.einstellung("zuschlag_fertigung") == 0.2 and db.einstellung("stammdaten_herkunft") == "Test"
assert db.anzahl("preise") == 3 and db.anzahl("profile") == 5

# 7) Sicherung: vollständige Kopie, höchstens `behalten` Stück
for _ in range(4):
    s = db.sicherung(tmp / "sich", behalten=3)
assert len(list((tmp / "sich").glob("*.db"))) == 3
kopie = db_roh.verbinden(s)
assert kopie.execute("SELECT COUNT(*) FROM profile").fetchone()[0] == db.anzahl("profile")
kopie.close()
assert db.sicherung_heute(tmp / "sich") is None   # heute schon gesichert
db.schliessen()
db = Datenbank(tmp / "a" / "rohrlaser.db")      # wieder öffnen: Daten bleiben, keine Beispieldaten
assert db.einstellung("stammdaten_herkunft") == "Test"

# 8) Oberfläche: Bearbeiten über das Tabellenmodell speichert sofort, ungültige Eingaben werden abgewiesen
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
app = QApplication.instance() or QApplication([])
fenster = Hauptfenster(db)
assert fenster.reiter.currentWidget() is fenster.start
fenster.starten()                                   # Programmstart: maximiert, Reiter Angebote
assert fenster.reiter.currentWidget() is fenster.angebote
assert fenster.windowState() & Qt.WindowMaximized
seite = next(s for s in fenster.seiten if s.t.name == "profile")
mod = seite.modell
r = next(i for i, z in enumerate(mod.daten) if z["profil_id"] == "QR 40x40x3")
c = next(i for i, (art, s) in enumerate(mod.spalten) if art == "feld" and s.name == "wand")
assert mod.setData(mod.index(r, c), "2,5")
assert next(z for z in db.zeilen("profile") if z["profil_id"] == "QR 40x40x3")["wand"] == 2.5
fl_spalte = [i for i, (art, _) in enumerate(mod.spalten) if art == "berechnet"][0]
assert mod.data(mod.index(r, fl_spalte)) == "375,0"   # 40² − 35² neu berechnet
assert not mod.setData(mod.index(r, c), "abc")
assert "keine Zahl" in fenster.letzte_meldung and not fenster.statusBar().currentMessage()   # B4: nur Einblendung
assert mod.setData(mod.index(r, c), "25")         # Wandstärke 25 > halbe Abmessung: Feld erlaubt, Prüfung meldet
assert mod.roh(r, len(mod.spalten) - 1).startswith("FEHLER: Wandstärke")
assert mod.setData(mod.index(r, c), "3") and mod.roh(r, len(mod.spalten) - 1) == "OK"
n = len(mod.daten)
neu_r = mod.zeile_neu()
assert len(mod.daten) == n + 1 and mod.roh(neu_r, len(mod.spalten) - 1).startswith("FEHLER: Profil-ID fehlt")
mod.zeilen_loeschen([neu_r])
assert len(mod.daten) == n
# Sortieren nach Zahlen, leere zuletzt
seite.ansicht.sortByColumn(next(i for i, (a, s) in enumerate(mod.spalten) if a == "feld" and s.name == "b"),
                           Qt.AscendingOrder)
werte = [seite.filter.index(i, 3).data(Qt.UserRole) for i in range(seite.filter.rowCount())]
gefuellt = [w for w in werte if w is not None]
assert gefuellt == sorted(gefuellt) and werte[:len(gefuellt)] == gefuellt, werte
seite.suche.setText("RE ")
assert seite.filter.rowCount() == 2
fenster.einstellungen.felder["gewinn"].setValue(12.5)
fenster.einstellungen.felder["gewinn"].editingFinished.emit()
assert db.einstellung("gewinn") == 0.125
# Reiter: Kunden eigener Reiter, die übrigen Stammdaten und die Vorgaben unter Einstellungen (mit Passwort)
haupt = [fenster.reiter.tabText(i) for i in range(fenster.reiter.count())]
assert haupt == ["Start", "Anfragen", "Austausch", "Materialanfragen", "Angebote", "Aufträge", "Rahmenaufträge", "Produktion", "Auswertung", "Versand", "Fertigung", "Lager", "Kunden", "Frachtkosten", "Zukaufartikel",
                 "Material", "Bauteile", "Stammdaten", "Einstellungen"], haupt
b = fenster.bereich
from rohrlaser.einstellungen_ordnung import SEITEN as EINST_SEITEN  # noqa: E402
assert [b.unter.tabText(i).removesuffix(" 🔒") for i in range(b.unter.count())] == [s.titel for s in EINST_SEITEN] + ["★ Favoriten", "Darstellung und Bedienoberfläche", "Profile", "Werkstoffe", "Oberflächen",
                                                                 "Preise", "Lieferlängen", "Material-Lieferanten", "Materialstamm", "Materialvorbereitung", "Materialindex", "Maschinen", "Schneiddaten", "Gewinde",
                                                                 "Zusatzarbeiten", "Blech-Werkstoffe",
                                                                 "Blechlaser (Richtwerte)", "K-Faktoren (Abwicklung)", "Dreh-/Fräs-Werkstoffe",
                                                                 "Prüfregeln (Fertigung)",
                                                                 "Schweißverfahren",
                                                                 "Schweiß-Kennwerte", "Schweiß-Faktoren", "Schweiß-Vorkalkulation",
                                                                 "Importprofile (STEP)", "Kundenvorgaben",
                                                                 "Arbeitsgang-Regeln", "Verpackung", "Angebotsregeln", "Qualitätsstufen", "Stundensätze und Zeitvorgaben",
                                                                 "Admin-Schutz", "Arbeitsplätze und Rechte", "E-Mail-Vorlagen",
                                                                 "Frachtzonen und Postleitzahlen",
                                                                 "Tarifverwaltung", "Packmittel und Ladungsträger",
                                                                 "Zuschläge", "Dienstleister und Kundentarife",
                                                                 "Historie und Einstellungen"]
# Admin-Schutz (0.9.211): Einstellungen offen, geschützte Seiten erst nach dem Admin-Passwort
assert db.einstellung("passwort") == "av" and b.gesperrt() and b.leiste.isVisibleTo(b)
fenster.zeigen(seite)
assert fenster.reiter.currentWidget() is b and b.unter.currentWidget() is seite   # Seite gleich sichtbar
b.passwort.setText("falsch")
assert not b.oeffnen() and b.gesperrt() and "falsch" in b.fehler.text()
b.passwort.setText("av")
b.passwort.returnPressed.emit()
assert not b.gesperrt() and b.unter.currentWidget() is seite
b.sperren()
assert b.gesperrt()
db.einstellung_setzen("passwort", "")             # leer = ohne Passwort
fenster.reiter.setCurrentWidget(fenster.start)
fenster.zeigen(fenster.einstellungen)
assert not b.gesperrt() and b.unter.currentWidget() is fenster.einstellungen.seiten[0]
db.einstellung_setzen("passwort", "av")
fenster.close()
db.schliessen()

# 9) Angebote: Nummern zählen hoch, Kopieren übernimmt Positionen, Löschen nimmt Positionen mit
import subprocess  # noqa: E402
from rohrlaser import rechnen, step  # noqa: E402
from rohrlaser.angebot import naechste_nummer  # noqa: E402
assert naechste_nummer("A-2026-0099") == "A-2026-0100" and naechste_nummer("A9") == "A10"
db = Datenbank(tmp / "b" / "rohrlaser.db")
feste_zeiten.setzen(db)
zuschlaege_wie_bisher(db)
for n in ("ruesten_abmessung", "pauschale_abmessung", "angebotsaufschlag", "programmierung_zeit", "skonto"):   # ohne
    db.einstellung_setzen(n, 0)                                               # die Kosten aus Teil 14
a1 = db.angebot_neu()
a2 = db.angebot_neu()
n1, n2 = db.angebot(a1)["nummer"], db.angebot(a2)["nummer"]
assert n1 != n2 and db.einstellung("letzte_angebotsnummer") == n2
try:
    db.angebot_aendern(a2, "nummer", n1)
    raise AssertionError("doppelte Angebotsnummer nicht abgewiesen")
except ValueError:
    pass
db.position_neu(a1, dict(pos=10, artikel="X-1", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=1000, stueck=7))
a3 = db.angebot_kopieren(a1)
assert [p["artikel"] for p in db.positionen(a3)] == ["X-1"] and db.angebot(a3)["kunde"] == db.angebot(a1)["kunde"]
db.angebot_loeschen(a3)
assert db.positionen(a3) == [] and db.angebot(a3) is None
assert {a["id"] for a in db.angebote("X-1")} == {a1}

# 10) STEP-Übernahme (vgl. tests/test_step_import.py): Werte, Gewinde-Vorschlag, Doppelimport, Profil anlegen
STEP_ORDNER = HIER / "step"
befehl = step.messprogramm(HIER.parent / "programm")
if befehl is None:
    print("HINWEIS: OpenCascade fehlt, STEP-Übernahme nicht geprüft")
else:
    messung = tmp / "messwerte.txt"
    subprocess.run(befehl + ["--ausgabe", str(messung), str(STEP_ORDNER)], check=False, capture_output=True)
    mw = sorted(step.lies_messwerte(messung), key=lambda m: m["datei"])
    k = db.kontext()
    pos = db.positionen(a1)
    erg = step.uebernehmen(mw, pos, k, db.zeilen("gewinde"), rechnen.maschine(db.angebot(a1), k), "S235-10219", 5)
    assert [p["pos"] for p in erg["positionen"]] == [20, 30, 40, 50, 60, 70, 80], erg["positionen"]
    t07 = erg["positionen"][-1]
    assert t07["gewinde_vorschlag"] == "4xM6" and t07["bohrungen"] == "4xØ5" and t07["gravur"] == 58.0, t07
    # Konturklassen nach Hüllmaß (10/50 mm) und Hüllmaß ÷ Wand (3×/8× bei 3 mm) mit Anfangs- und Endschnitt
    # (QR 40: 40 bzw. 40,5 mm = mittel nach mm, groß nach Wand -> mittel)
    assert [t07[x] for x in ("klein_n", "klein_mm", "mittel_n", "mittel_mm", "gross_n", "gross_mm")] == \
        [4, 62.8, 3, 389.4, 0, 0.0], t07
    assert t07["konturen"].startswith("A:40x149,7; E:40,5x179,7; ") and t07["kontur_grenzen"] == "10/50; 3×/8× Wand 3", t07
    assert not t07.get("gewinde")   # geprüftes Gewinde erst nach Bestätigen im Dialog Bohrungen prüfen
    t05 = [z for z in erg["protokoll"] if str(z[1]).startswith("T05")][0]
    assert "Profil fehlt" in t05[-1] and len(t05) == len(step.PROTOKOLL), t05
    assert step.vorpruefung(mw, pos, k) == (["RR 33,7x2,6"], 0)
    for p in erg["positionen"]:
        db.position_neu(a1, p)
    zweit = step.uebernehmen(mw, db.positionen(a1), k, db.zeilen("gewinde"), None)
    assert zweit["positionen"] == [] and all("übersprungen" in b for b in zweit["bericht"]), zweit["bericht"]
    neu = step.uebernehmen([m for m in mw if m["datei"].startswith("T05")], [], k, [], None, neue_profile=True)
    assert neu["profile"][0]["profil_id"] == "RR 33,7x2,6" and "neu in Stammdaten" in neu["bericht"][0]
    t05p = neu["positionen"][0]
    assert t05p["profil_id"] == "RR 33,7x2,6" and t05p["a_gerade"] == "ja" and abs(t05p["a_schnitt"] - 105.9) < 0.05
    assert "Konturgrenzen Vorgabe" in neu["bericht"][0]   # ohne Maschine: Enden mit den Vorgabegrenzen eingeteilt

# 11) Angebotsfenster: Optimieren speichert das Ergebnis, Ändern macht es veraltet, Status und Summen stehen
app = QApplication.instance() or QApplication([])
fenster = Hauptfenster(db, HIER.parent / "programm", stumm=True)
fenster.datei_oeffnen = lambda pfad: None
for name in ("Bedienungsanleitung.pdf", "Kurzanleitung.pdf"):    # erzeugt erst der Build, nicht im Repository
    anleitung_pdf = HIER.parent / "anleitung" / name
    ohne_pdf = not anleitung_pdf.is_file()
    if ohne_pdf:
        anleitung_pdf.write_bytes(b"%PDF-1.4")
    kopie = fenster.anleitung_oeffnen(name)                   # Hilfe-Menü: Kopie im Datenordner (Online-Update)
    assert kopie == db.pfad.parent / "Anleitung" / name and kopie.read_bytes() == anleitung_pdf.read_bytes(), kopie
    if ohne_pdf:
        anleitung_pdf.unlink()
del fenster.datei_oeffnen
from rohrlaser import VERSION  # noqa: E402
assert VERSION in fenster.neuerungen_zeigen().findChild(QLabel).text()   # Hilfe → Was ist neu …
seite = fenster.angebot_oeffnen(a1)
assert seite.stand_optimierung() == "noch nicht optimiert"
assert seite.optimieren()
e = db.angebot(a1)["ergebnis"]
assert e and e["stangen"] and seite.stand_optimierung() == "aktuell"
for s_ in e["stangen"]:
    assert s_["teile"][-1]["bis"] <= s_["stange"] - s_["greif"] + 1e-6, "Stange überbelegt"
eingeplant = sum(len(s_["teile"]) for s_ in e["stangen"])
nicht = sum(f_["anzahl"] for f_ in e["fehler"])
assert eingeplant + nicht == sum(p["stueck"] or 0 for p in db.positionen(a1)), (eingeplant, nicht)
pm = seite.pos_modell
assert pm.rowCount() == len(db.positionen(a1)) and pm.status[0] == "HINWEIS: Schneidweg fehlt", pm.status
assert pm.status[-1] == "HINWEIS: Bohrungen prüfen (Doppelklick)" and pm.status[1] == "OK", pm.status
c_stk = next(i for i, (art, f_) in enumerate(pm.spalten) if art == "feld" and f_.name == "stueck")
assert pm.setData(pm.index(0, c_stk), "8")
assert seite.stand_optimierung().startswith("VERALTET")
assert not pm.setData(pm.index(0, c_stk), "-3") and db.positionen(a1)[0]["stueck"] == 8
assert seite.optimieren() and seite.stand_optimierung() == "aktuell"
assert seite.kalk.rowCount() == len(db.positionen(a1)) and "Verkaufspreis" in seite.uebersicht.text()
seite.reiter.setCurrentIndex(3)
seite.bild.resize(1200, seite.bild.minimumHeight())
assert not seite.bild.grab().isNull() and len(seite.bild.muster) >= 1
seite.felder["stange"].setValue(6500)
seite.felder["stange"].editingFinished.emit()
assert db.angebot(a1)["stange"] == 6500 and seite.stand_optimierung().startswith("VERALTET")
# Beispielangebot mit Satz und Staffeln: Kopf und 5 Positionen, vorhandene Nummer wird ersetzt
import beispiel_angebot  # noqa: E402
a4 = beispiel_angebot.anlegen(db)
a5 = beispiel_angebot.anlegen(db)
fenster.angebot_oeffnen(a4)
fenster.angebot_oeffnen(a5)
assert len(db.positionen(a4)) == 5 and db.angebot(a4)["kunde"] == "Beispiel GmbH"
assert db.angebot(a4)["nummer"] != db.angebot(a5)["nummer"]
assert set(fenster.offen) == {a1, a4, a5}
fenster.angebot_schliessen(a5)
assert a5 not in fenster.offen

# 12) Schritt 3: Staffeln, Staffelpreise, PDFs und CSV-Export in die Ablage
from rohrlaser import ausgabe, staffeln  # noqa: E402
assert [(x["schluessel"], x["menge"]) for x in db.staffeln(a4)] == [("Rahmen", 2), ("Rahmen", 4), ("Rahmen", 8),
                                                                     ("10", 24), ("10", 50), ("10", 100)]
db.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
s4 = fenster.offen[a4]
assert [staffeln.pruefen(x, s4.positionen) for x in s4.stufen[:4]] == ["Satz mit 2 Positionen"] * 3 + ["Position"]
assert staffeln.pruefen(dict(schluessel="gibt es nicht", menge=3), s4.positionen).startswith("FEHLER")
assert staffeln.pruefen(dict(schluessel="10", menge=None), s4.positionen) == "FEHLER: Menge fehlt"
assert s4.optimieren()
sp = s4.staffelpreise_rechnen()
assert len(sp) == 6 and [z["einheit"] for z in sp] == ["Satz"] * 3 + ["Stück"] * 3
# Stufe 24 Stück: 154,08 € netto liegt unter dem Mindestpreis 200 € (ab 0.6.0) -> 200 / 24 auf den Cent aufgerundet
# 8,34 € (ohne Mindestpreis 6,42 €)
assert [z["preis_einheit"] for z in sp] == [150.6, 146.65, 138.0, 8.34, 6.32, 5.94], sp   # Referenzwerte (Schneiddaten-Abgleich 29.10.2026 ab 0.9.201, T11 Stahl N₂ 3 mm 4.000; bis 0.9.196: 149,78 145,83 137,19 8,34 6,32 5,94; Zeit je Ecke nach Wandstärke ab 0.9.196; bis 0.9.195: 149,05 145,09 136,46 8,34 6,32 5,94; Außenradius nach Norm ab 0.9.62; bis 0.9.61 scharfkantig: 149,02 145,07 136,44 8,34 6,32 5,94; T11, Stangenwechsel 24 s ab 0.8.10; bis 0.8.9 mit 29 s: 149,81 145,86 137,20 8,34 6,39 6,00; Rohr-Richtwerte Faserlaser 4 kW ab 0.6.19, Händler +50 mm je 6-m-Stange; bis 0.6.18: 149,75 145,80 137,14 8,34 6,35 5,96; bis 0.6.13: 148,64 144,68 136,07 8,34 6,30 5,92; bis 0.5.8 mit RL-1: 158,96 149,47 138,12 7,30 6,70 6,09)
assert "aktuell" in s4.staffel_info.text()
st_mod = s4.staffel_modell
assert [x[0] for x in staffeln.auswahl(s4.positionen)] == ["Rahmen"] + [str(p["pos"]) for p in s4.positionen
                                                                       if not p.get("satz")]
sid = s4.staffeln_aus_angebot()          # eine Stufe mit den Mengen des Angebots (gemeinsamer Auftrag)
assert sid and len([x for x in db.staffeln(a4) if x["stufe_id"] == sid]) == len(staffeln.auswahl(s4.positionen))
assert st_mod.rowCount() == 7 and st_mod.data(st_mod.index(6, 3)) == "wie Angebot"
db.staffel_stufen_loeschen([sid])        # Referenzwerte unten gelten für die 6 Stufen
s4.neu_laden()
st6 = st_mod.daten[5]
s4.st_seite.stufe_speichern(st6["id"], {}, {}, [("10", 200, None)])
assert db.staffeln(a4)[5]["menge"] == 200
assert "VERALTET" in s4.staffel_info.text()
ang = s4.angebot_daten()      # angelegte, veraltete Stufe rechnet das Angebot vorher selbst neu (28.10.2026)
assert ang["staffeln"][-1]["menge"] == 200 and "aktuell" in s4.staffel_info.text()
assert abs(ang["netto"] - 999.2) < 1e-9 and ang["mwst"] == 189.85, ang   # Referenzwerte (Schneiddaten zwischen Wandstufen interpoliert ab 0.9.236, bis 0.9.235: 1000,52 / 190,10; Schneiddaten-Abgleich ab 0.9.201, bis 0.9.196: 995,32 / 189,11; Zeit je Ecke nach Wandstärke ab 0.9.196, bis 0.9.195: 992,08 / 188,50; Preisregeln 26.10.2026: Rüsten/Stangenwechsel verteilt, Satz ungerundet, bis 0.9.14x: 992,32 / 188,54; Außenradius nach Norm ab 0.9.62, bis 0.9.61: 992,20 / 188,52; T11, Stangenwechsel 24 s ab 0.8.10, bis 0.8.9: 999,40 / 189,89; Händler +50 mm, Rohr-Richtwerte ab 0.6.19; bis 0.6.18: 997,52 / 189,53; bis 0.6.13: 989,64 / 188,03; bis 0.5.8 RL-1: 1005,80 / 191,10)
assert ang["zeilen"][0]["text"] == "Rundrohr Ø42,4x2\nL = 1250 mm\ninkl. Material S235 EN10219"
assert [z["art"] for z in ang["zeilen"]] == ["teil", "teil", "satz", "satzteil", "satzteil", "teil"]
for aufruf, name in ((s4.angebot_pdf, "Angebot.pdf"), (s4.werkstatt_pdf, "Werkstattpapiere.pdf"),
                     (s4.kalkulation_pdf, "Kalkulation.pdf")):
    datei = aufruf()
    assert datei and datei.parent.parent == tmp / "Ablage" and datei.name.endswith(name) and datei.stat().st_size > 1000, datei
    assert datei.read_bytes()[:5] == b"%PDF-"
import csv  # noqa: E402
import io  # noqa: E402
db.einstellung_setzen("csv_format", "bisher")      # bisheriges Format; PROfirst-Vorlage: test_csv_export.py
dateien = s4.csv_export()       # <Nr> Angebotskopf.csv und <Nr> Angebotspositionen.csv (test_csv_export.py)
datei = dateien[1]
assert datei.parent.parent == tmp / "Ablage" and datei.name.endswith("Angebotspositionen.csv"), dateien   # Ordner je Angebot
csv_zeilen = list(csv.reader(io.StringIO(datei.read_bytes().decode("utf-8-sig"), newline=""), delimiter=";"))
assert csv_zeilen[0][:3] == ["Angebot", "Art", "ArtikelNr."], csv_zeilen[:2]
assert len(csv_zeilen) == 6 and csv_zeilen[1][:5] == [db.angebot(a4)["nummer"], "1", "4711-001", "10", ""], csv_zeilen[1]
assert ausgabe.nummern_text([1, 2, 3, 7, 9, 10]) == "1–3, 7, 9–10"
assert ausgabe.dateiname(dict(nummer="A/1", kunde="X: Y"), "Angebot", True) == "A_1 X_ Y Angebot"
assert ausgabe.zahl_kurz(2.0) == "2" and ausgabe.zahl_kurz(42.4) == "42,4" and ausgabe.kaufm_runden(2.675) == 2.68
a6 = db.angebot_kopieren(a4)
assert len(db.staffeln(a6)) == 6
fenster.close()
db.schliessen()

# 13) Datendatei aus Schritt 2 (Schema 2, noch mit 'Aufträgen') wird beim Öffnen erweitert und umbenannt
alt = tmp / "c" / "rohrlaser.db"
d_ = db_roh.sqlite_datenbank(alt)               # alte Stände gibt es nur als SQLite-Datei
a_alt = d_.angebot_neu(dict(kunde="Altkunde"))
d_.position_neu(a_alt, dict(pos=10, artikel="ALT-1", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=900,
                            stueck=3))
d_.einstellung_setzen("angebotsaufschlag", 35.0)
nr_alt = d_.angebot(a_alt)["nummer"]
d_.schliessen()
con = sqlite3.connect(alt)
con.execute("DROP TABLE staffeln")
con.execute("ALTER TABLE angebote DROP COLUMN staffelpreise")
con.execute("ALTER TABLE angebote DROP COLUMN fracht")
con.execute("ALTER TABLE maschinen DROP COLUMN max_kg_m")
con.execute("DROP INDEX angebote_nummer")
con.execute("DROP INDEX positionen_angebot")
con.execute("ALTER TABLE angebote RENAME TO auftraege")
for t_ in ("positionen", "step_protokoll"):
    con.execute(f"ALTER TABLE {t_} RENAME COLUMN angebot_id TO auftrag_id")
con.execute("CREATE UNIQUE INDEX auftraege_nummer ON auftraege (nummer)")
con.execute("CREATE INDEX positionen_auftrag ON positionen (auftrag_id, nr)")
con.execute("UPDATE einstellungen SET name='letzte_auftragsnummer' WHERE name='letzte_angebotsnummer'")
con.execute("UPDATE einstellungen SET name='auftragsaufschlag' WHERE name='angebotsaufschlag'")
db_verbindung.schema_version_setzen(con, 2)
con.commit()
con.close()
db = Datenbank(alt)
assert db_verbindung.schema_version(db.con) == SCHEMA_VERSION
tabellen_ = set(db_verbindung.tabellen(db.con)) | db_roh.indizes(db.con)
assert "auftraege" not in tabellen_ and {"angebote", "angebote_nummer", "positionen_angebot"} <= tabellen_, tabellen_
assert db.angebot(a_alt)["kunde"] == "Altkunde" and [p_["artikel"] for p_ in db.positionen(a_alt)] == ["ALT-1"]
assert db.einstellung("angebotsaufschlag") == 35.0 and db.einstellung("letzte_angebotsnummer") == nr_alt
db.angebot_loeschen(a_alt)          # Fremdschlüssel zeigen nach dem Umbenennen auf 'angebote'
assert db.positionen(a_alt) == []
a7 = db.angebot_neu()
db.staffel_neu(a7, dict(schluessel="10", menge=5))
db.staffelpreise_speichern(a7, dict(zeilen=[], kennung="x", am=None))
assert db.angebot(a7)["staffelpreise"]["kennung"] == "x" and len(db.staffeln(a7)) == 1
db.angebot_aendern(a7, "fracht", 80.0)
assert db.angebot(a7)["fracht"] == 80.0 and "max_kg_m" in db.zeilen("maschinen")[0]
db.schliessen()

# 14) Maschinengrenzen (Hüllkreis, Metergewicht) und Kosten je Abmessung / Angebot, Fracht
from rohrlaser.stammdaten import huellkreis  # noqa: E402
assert huellkreis(dict(form="Rundrohr", a=42.4)) == 42.4
assert abs(huellkreis(dict(form="Quadratrohr", a=40)) - 56.5685) < 1e-3
assert abs(huellkreis(dict(form="Rechteckrohr", a=120, b=60)) - 134.164) < 1e-3
assert huellkreis(dict(form="Sonderprofil", a=50)) is None
db = Datenbank(tmp / "d" / "rohrlaser.db")
feste_zeiten.setzen(db)
zuschlaege_wie_bisher(db)
assert db.einstellung("ruesten_abmessung") == 15 and db.einstellung("pauschale_abmessung") == 0      # Vorgabe 0 seit 26.10.2026
db.einstellung_setzen("pauschale_abmessung", 22.5)                       # Werte unten mit der Pauschale bis 25.10.2026
assert db.einstellung("angebotsaufschlag") == 50
k, tab = db.kontext(), db.tabellen()
kopf = dict(maschine="T11", stange=6000)
pos = [dict(pos=10, artikel="A", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=1000, stueck=6),
       dict(pos=20, artikel="B", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=500, stueck=4),
       dict(pos=30, artikel="C", profil_id="RE 120x60x4", werkstoff_id="S235-10219", laenge=800, stueck=5),
       dict(pos=40, artikel="D", profil_id="RR 42,4x2,0", werkstoff_id="S235-10219", laenge=700)]   # ohne Stückzahl
erg = rechnen.optimieren(kopf, pos, k)
assert not erg["fehler"] or all(f_["artikel"] == "D" for f_ in erg["fehler"])
# ohne Mindestpreis (eigener Test), sonst hebt er den kleinen Vergleichspreis s0 an
null = dict(db.einstellungen(), ruesten_abmessung=0, pauschale_abmessung=0, angebotsaufschlag=0, programmierung_zeit=0,
            mindestpreis=0)
z0, s0 = rechnen.kalkulation(kopf, pos, erg, k, tab, null)
z1, s1 = rechnen.kalkulation(dict(kopf, fracht=120.0), pos, erg, k, tab, dict(db.einstellungen(), mindestpreis=0))
satz = k.maschinen["T11"]["stundensatz"]
assert s1["abmessungen"] == 2 and s1["pauschalen"] == 45.0 and s1["angebotsaufschlag"] == 50 and s1["fracht"] == 120
# Programmierung 5 min je Position (ohne Innenkonturen) × 60 €/h (Stundensatz Programmierung) = 5 €; D ohne
# Stückzahl zählt nicht
assert db.einstellung("programmierung_zeit") == 5 and s1["programmierung"] == 3 * 5 and s1["programmierung_min"] == 15
assert abs(s1["ruesten"] - s0["ruesten"] - 2 * 15 / 60 * satz) < 1e-9
gew = 1 + db.einstellung("gewinn")
fert = 1 + db.einstellung("zuschlag_fertigung")
# Verkaufspreis steigt um Rüsten je Abmessung (mit Zuschlag Fertigung) + Pauschalen + Aufschlag + Programmierung, alles
# mit Gewinn (Selbstkosten), + Fracht ohne Gewinn
erwartet = s0["verkauf"] + (2 * 15 / 60 * satz * fert + 45 + 50 + 3 * 5) * gew + 120
assert abs(s1["verkauf"] - erwartet) < 1e-6, (s1["verkauf"], erwartet)
# Pauschale je Abmessung trägt nur deren Teile: QR 40x40x3 hat 10, RE 120x60x4 hat 5 Teile
# Programmierkosten 5 € (5 min × 60 €/h) je Position, umgelegt auf deren Stückzahl (A 6, C 5 Stück)
assert abs(z1[0]["pauschalen_teil"] - (22.5 / 10 + 170 / 15 + 5 / 6)) < 1e-9
assert abs(z1[2]["pauschalen_teil"] - (22.5 / 5 + 170 / 15 + 5 / 5)) < 1e-9
assert z1[3]["pauschalen_teil"] == 0 and z1[3]["preis_position"] == 0
# Grenzen der Maschine: RE 120x60x4 (Hüllkreis 134,2 mm, 10,9 kg/m) passt nicht mehr
t11 = next(z["id"] for z in db.zeilen("maschinen") if z["maschinen_id"] == "T11")
db.aendern("maschinen", t11, "max_huellkreis", 130)
k = db.kontext()
w = rechnen.position_werte(pos[2], kopf, k, tab)
assert rechnen.status(pos[2], w, kopf, k) == "FEHLER: Hüllkreis größer als Maschine zulässt"
assert rechnen.status(pos[0], rechnen.position_werte(pos[0], kopf, k, tab), kopf, k) != "FEHLER: Hüllkreis größer als Maschine zulässt"
erg = rechnen.optimieren(kopf, pos, k)
assert [(f_["artikel"], f_["grund"]) for f_ in erg["fehler"] if f_["artikel"] == "C"] == \
    [("C", "Hüllkreis größer als Maschine zulässt")]
assert all(t["artikel"] != "C" for s_ in erg["stangen"] for t in s_["teile"])
db.aendern("maschinen", t11, "max_huellkreis", None)
db.aendern("maschinen", t11, "max_kg_m", 5)
k = db.kontext()
assert w["kg_m"] > 5 and rechnen.status(pos[2], w, kopf, k) == "FEHLER: Metergewicht über Maschinengrenze"
assert rechnen.position_werte(pos[0], kopf, k, tab)["kg_m"] > 3   # QR 40x40x3 ≈ 3,3 kg/m, liegt unter 5
assert "FEHLER" not in rechnen.status(pos[0], rechnen.position_werte(pos[0], kopf, k, tab), kopf, k)
erg = rechnen.optimieren(kopf, pos, k)
assert any(f_["grund"] == "Metergewicht über Maschinengrenze" for f_ in erg["fehler"])
# Staffel: jede Stufe trägt Aufschlag, Fracht, Programmierung und die Kosten ihrer Abmessungen voll
sp = staffeln.rechnen_alle(dict(kopf, fracht=120.0), pos, [dict(schluessel="10", menge=6)], k, tab, db.einstellungen())
sp0 = staffeln.rechnen_alle(kopf, pos, [dict(schluessel="10", menge=6)], k, tab, null)
assert abs(sp[0]["preis_einheit"] * 6 - sp0[0]["preis_einheit"] * 6 - ((15 / 60 * satz * fert + 22.5 + 5 + 50) * gew + 120)) < 0.1
db.schliessen()

# 15) Kunden, Skonto (eingerechnet), Zahlungsbedingung im Angebot, Kopieren für einen anderen Kunden, Sicherungen
from rohrlaser.__main__ import BEISPIEL  # noqa: E402
db = Datenbank(tmp / "e" / "rohrlaser.db")
zuschlaege_wie_bisher(db)
assert [kd["kundennr"] for kd in db.zeilen("kunden")] == ["K-1001", "K-1002"]
assert db.einstellung("skonto") == 2.0 and db.zahlungsbedingungen() == dict(skonto=2.0, skonto_tage=10, zahlungsziel=30)
assert db.zahlungsbedingungen("K-1002") == dict(skonto=3, skonto_tage=14, zahlungsziel=45)
kd2 = db.zeilen("kunden")[1]
db.aendern("kunden", kd2["id"], "zahlungsziel", None)          # leer = Einstellung
assert db.zahlungsbedingungen("K-1002")["zahlungsziel"] == 30
assert db.einstellung("stammdaten_herkunft") == "Beispieldaten"  # Kunden ändern keine Rechenwerte
a8 = db.angebot_neu(dict(kundennr="K-1001"))
kopf8 = db.angebot(a8)
assert kopf8["kunde"] == "Beispiel Metallbau GmbH" and (kopf8["skonto"], kopf8["skonto_tage"], kopf8["zahlungsziel"]) == (2, 10, 30)
for p_ in BEISPIEL:
    db.position_neu(a8, p_)
k, tab, einst = db.kontext(), db.tabellen(), db.einstellungen()
pos8 = db.positionen(a8)
erg8 = rechnen.optimieren(kopf8, pos8, k)
z0, s0 = rechnen.kalkulation(dict(kopf8, skonto=None), pos8, erg8, k, tab, einst)
z2, s2 = rechnen.kalkulation(kopf8, pos8, erg8, k, tab, einst)
assert abs(s2["verkauf"] * 0.98 - s0["verkauf"]) < 1e-6        # nach 2 % Skonto bleibt der Preis ohne Skonto
assert abs(s2["skonto"] - (s2["verkauf"] - s0["verkauf"])) < 1e-6 and s0["skonto"] == 0
assert abs(z2[0]["preis_teil"] * 0.98 - z0[0]["preis_teil"]) < 1e-9 and z2[0]["skonto_teil"] > 0
kosten = rechnen.kostenarten(s2, einst)
assert ("Skonto (2 % eingerechnet)", s2["skonto"], False) in kosten and kosten[-1][0] == "Verkaufspreis"
titel_k = [t_ for t_, _, _ in kosten]
bis_selbst = kosten[titel_k.index("Herstellkosten") + 1:titel_k.index("Selbstkosten")]
assert abs(s2["herstell"] + sum(w for _, w, _ in bis_selbst) - s2["selbst"]) < 1e-6
nach_selbst = kosten[titel_k.index("Selbstkosten") + 1:-1]
assert abs(s2["selbst"] + sum(w for _, w, _ in nach_selbst) - s2["verkauf"]) < 1e-6
assert ausgabe.zahlungstext(kopf8) == "Zahlung innerhalb 10 Tagen mit 2 % Skonto oder innerhalb 30 Tagen netto."
assert ausgabe.zahlungstext(dict(skonto=0, zahlungsziel=14)) == "Zahlung innerhalb 14 Tagen netto."
assert ausgabe.zahlungstext(dict(skonto=1.5, skonto_tage=8, zahlungsziel=0)) == \
    "Zahlung innerhalb 8 Tagen mit 1,5 % Skonto oder sofort netto."
assert ausgabe.anschrift(db.kunde("K-1001")) == ["Musterstraße 1", "12345 Musterstadt", "z. Hd. Herr Muster"]
# Staffelpreise werden mit Skonto neu (Kennung ändert sich)
assert staffeln.kennung(kopf8, pos8, [], k, tab, einst) != staffeln.kennung(dict(kopf8, skonto=0), pos8, [], k, tab, einst)
# Kunde im Angebot wechseln: Name und Zahlungsbedingungen kommen mit; unbekannte Nummer bleibt nur Nummer
db.kunde_uebernehmen(a8, "K-1002")
kopf8 = db.angebot(a8)
assert kopf8["kunde"] == "Muster Anlagenbau KG" and (kopf8["skonto"], kopf8["zahlungsziel"]) == (3, 30)
db.kunde_uebernehmen(a8, "X-99")
assert db.angebot(a8)["kundennr"] == "X-99" and db.angebot(a8)["kunde"] == "Muster Anlagenbau KG"
# Kundennummer umbenennen ändert sie auch in den Angeboten
db.kunde_uebernehmen(a8, "K-1001")
db.aendern("kunden", db.zeilen("kunden")[0]["id"], "kundennr", "K-2001")
assert db.angebot(a8)["kundennr"] == "K-2001"
# Kopieren: gleicher Kunde behält alles, anderer Kunde bekommt Name und Bedingungen aus dem Stamm
db.angebot_aendern(a8, "skonto", 1.0)
c1 = db.angebot(db.angebot_kopieren(a8))
assert (c1["kundennr"], c1["kunde"], c1["skonto"]) == ("K-2001", "Beispiel Metallbau GmbH", 1.0)
c2 = db.angebot(db.angebot_kopieren(a8, "K-1002"))
assert (c2["kundennr"], c2["kunde"], c2["skonto"], c2["skonto_tage"]) == ("K-1002", "Muster Anlagenbau KG", 3, 14)
assert len(db.positionen(c2["id"])) == len(BEISPIEL)
c3 = db.angebot(db.angebot_kopieren(a8, ""))
assert c3["kundennr"] is None and c3["kunde"] is None and c3["skonto"] == 2.0
# Oberfläche: Kunde im Kopf wählen, Kopieren mit Kundennummer
fenster = Hauptfenster(db, stumm=True)
seite = fenster.angebot_oeffnen(a8)
seite.kunde_waehlen("K-1002")
assert seite.kopf["kunde"] == "Muster Anlagenbau KG" and seite.felder["kundennr"].currentData() == "K-1002"
fenster.angebote.neu_laden()
fenster.angebote.ansicht.setCurrentIndex(fenster.angebote.filter.index(
    next(i for i, z in enumerate(fenster.angebote.modell.zeilen) if z["id"] == a8), 0))
kopie = fenster.angebote.kopieren("K-2001")
assert db.angebot(kopie)["kunde"] == "Beispiel Metallbau GmbH"
fenster.close()
# Sicherungen: beim Beenden eine Datei je Tag (überschrieben), zweiter Ordner, nicht erreichbarer zweiter Ordner
pf, fehler = db.sicherungen(zusatz="beenden")
pf2, _ = db.sicherungen(zusatz="beenden")
assert fehler is None and pf == pf2 and len(list(pf[0].parent.glob("*_beenden.db"))) == 1
db.einstellung_setzen("sicherung_ordner2", str(tmp / "e" / "USB"))
pf, fehler = db.sicherungen()          # gleiche Platte: kein zweiter Stand (Patrick 15.12.2026)
assert fehler is None and len(pf) == 1 and not (tmp / "e" / "USB").exists(), pf
import rohrlaser.datenbank as _dbmod  # noqa: E402
_dbmod.gleiches_laufwerk = lambda a, b: False      # so tun, als läge der zweite Ordner auf einer USB-Platte
pf, fehler = db.sicherungen()
assert fehler is None and len(pf) == 2 and pf[1].parent == tmp / "e" / "USB" and pf[1].stat().st_size > 0
(tmp / "e" / "datei").write_text("x")
db.einstellung_setzen("sicherung_ordner2", str(tmp / "e" / "datei" / "kein Ordner"))
pf, fehler = db.sicherungen()
assert len(pf) == 1 and fehler.startswith("Zweiter Sicherungsordner nicht erreichbar"), fehler
db.schliessen()

# 16) Nachkalkulation: ohne Ist-Werte Ist = Soll; Ist-Werte bewerten mit Stangenkosten und Stundensatz
from rohrlaser import nachkalkulation as nk  # noqa: E402
db = Datenbank(tmp / "f" / "rohrlaser.db")
feste_zeiten.setzen(db)
zuschlaege_wie_bisher(db)
a9 = db.angebot_neu(dict(kunde="Nachkalkulation", skonto=0))
for p_ in BEISPIEL:
    db.position_neu(a9, p_)
fenster = Hauptfenster(db, stumm=True)
seite = fenster.angebot_oeffnen(a9)
assert "Noch nicht optimiert" in seite.nachkalk.stand.text()
seite.optimieren()
v = nk.vergleich(seite.kopf, seite.positionen, seite.ergebnis, seite.k, seite.tabellen, seite.einst, None)
_, s9 = rechnen.kalkulation(seite.kopf, seite.positionen, seite.ergebnis, seite.k, seite.tabellen, seite.einst)
assert all(abs(z["abweichung"]) < 1e-9 and z["erfasst"] == "nein" for z in v["zeilen"])
assert abs(v["summe"]["soll"] - (s9["material"] + s9["laser_schneiden"] + s9["gewinde"] + s9["ruesten_maschine"]
                                 + s9["ruesten_abmessungen"] + s9["stangenwechsel_kosten"] + s9["zusatz"])) < 1e-6
assert abs(v["erloes"]["soll"] - s9["verkauf"]) < 1e-9 and not nk.erfasst(None)
satz = seite.k.maschinen["T11"]["stundensatz"]
assert abs(v["zeilen"][1]["soll_menge"] * satz - v["zeilen"][1]["soll"]) < 1e-6        # Laserzeit h × Stundensatz
g0 = v["gruppen"][0]
seite.nachkalk.setzen(dict(laser_h=2.0, ruest_min=60, zusatz=10.0, sonstiges=25.0, erloes=900.0),
                      {g0["schluessel"]: g0["soll"] + 1})
a = db.angebot(a9)["nachkalkulation"]
assert a["laser_h"] == 2.0 and a["stangen"][g0["schluessel"]] == g0["soll"] + 1
v = nk.vergleich(seite.kopf, seite.positionen, seite.ergebnis, seite.k, seite.tabellen, seite.einst, a)
z = {x["text"]: x for x in v["zeilen"]}
assert abs(z["Material"]["abweichung"] - g0["kosten_stange"]) < 1e-6 and z["Material"]["ist_menge"] == s9["stangen"] + 1
assert abs(z["Laserzeit"]["ist"] - 2.0 * satz) < 1e-9 and abs(z["Rüsten + Stangenwechsel"]["ist"] - satz) < 1e-9
assert z["Sonstige Kosten"]["ist"] == 25.0 and z["Sonstige Kosten"]["prozent"] is None
assert abs(v["db"]["ist"] - (900.0 - v["summe"]["ist"])) < 1e-9
assert seite.nachkalk.vergleich.rowCount() == len(v["zeilen"]) + 3
assert seite.nachkalk.felder["laser_h"].text() == "2,00" and seite.nachkalk.gruppen.item(0, 4).text() == str(g0["soll"] + 1)
assert abs(g0["meterpreis"] - g0["kosten_stange"] * 1000 / g0["stange"]) < 1e-9 and g0["meterpreis_ist"] is None
it = seite.nachkalk.gruppen.item(0, 6)            # EK-Meterpreis Ist eintragen
assert it.text() == "" and seite.nachkalk.gruppen.item(0, 5).text()
it.setText("12,5")
a = db.angebot(a9)["nachkalkulation"]
assert a["meterpreis"][g0["schluessel"]] == 12.5
v = nk.vergleich(seite.kopf, seite.positionen, seite.ergebnis, seite.k, seite.tabellen, seite.einst, a)
g1 = v["gruppen"][0]
assert abs(g1["ist_kosten"] - (g0["soll"] + 1) * 12.5 * g0["stange"] / 1000) < 1e-9
seite.nachkalk.gruppen.item(0, 6).setText("")      # leer = kalkulierter Meterpreis
a = db.angebot(a9)["nachkalkulation"]
v = nk.vergleich(seite.kopf, seite.positionen, seite.ergebnis, seite.k, seite.tabellen, seite.einst, a)
assert abs(v["gruppen"][0]["ist_kosten"] - (g0["soll"] + 1) * g0["kosten_stange"]) < 1e-9
fenster.angebote.neu_laden()
assert any(z_["id"] == a9 and z_["nachkalkuliert"] for z_ in fenster.angebote.modell.zeilen)
db.einstellung_setzen("ablageordner", str(tmp / "f" / "Ablage"))
pf = seite.nachkalk.pdf()
assert pf and pf.stat().st_size > 1000
kopie = db.angebot_kopieren(a9)
assert db.angebot(kopie)["nachkalkulation"] is None            # Ist-Werte gehören zum Auftrag, nicht zur Kopie
seite.nachkalk.loeschen()
assert db.angebot(a9)["nachkalkulation"] is None
fenster.close()
db.schliessen()
shutil.rmtree(tmp, ignore_errors=True)
print("OK: Programm")
