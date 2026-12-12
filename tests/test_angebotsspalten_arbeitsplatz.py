"""Angebotsspalten je Arbeitsplatz (Auftrag „Individuelle Spaltenanordnung im Angebot“, 11.12.2026).

Prüft an der Positionsliste des Angebots (gemeinsame Spaltenverwaltung spaltenbreite.AutoGroesse):
- feste Kennungen je Spalte (Feldnamen, nie Titel/Nummer), eindeutig;
- Spalten am Kopf verschieben, ein-/ausblenden (Rechtsklick-Menü, gleiche Wahl wie „Weitere Spalten“), Breite ziehen;
  alles gebündelt gemerkt und nach Neustart, beim Wiederöffnen, in mehreren Angeboten und nach Neuladen wieder da;
- Vorrang Benutzerwahl vor Automatik (leere optionale Spalte, Ansicht Erfassen/Prüfen/Preis);
- neue Spalte, unbekannte/doppelte Kennungen, kaputte Einstellung: robust, Angebot öffnet immer;
- letzte sichtbare Spalte bleibt; Standardansicht, nur Reihenfolge, nur Breiten zurücksetzen;
- alte, unter dem Titel und dem alten Tabellenschlüssel gemerkte Breiten werden übernommen;
- Speicherort: nie geteilt (Abgleich über den gemeinsamen Ordner), im Serverbetrieb je Arbeitsplatz;
- Arbeitsplatz A/B mit derselben Angebotsdatenbank (Serverbetrieb-Speicherweg): keiner überschreibt den anderen,
  Angebots- und Positionsdaten unverändert; PDF-/Exportspalten unabhängig von der Bildschirmansicht.

Aufruf: python tests/test_angebotsspalten_arbeitsplatz.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import angebot_fenster as af, server_betrieb as sb, spaltenbreite, teilen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

app = QApplication.instance() or QApplication([])
NAMEN = (spaltenbreite.SPEICHER_NAME, spaltenbreite.SPALTEN_NAME, af.SPALTEN_EINSTELLUNG, af.SPALTEN_ANSICHT_EINSTELLUNG)


def ok(text):
    print("OK    ", text)


def ziehen(v, c, breite):
    with mock.patch.object(QGuiApplication, "mouseButtons", return_value=Qt.LeftButton):    # wie mit der Maus
        v.setColumnWidth(c, breite)


def spalte(s, name):
    m = s.pos_modell
    return next(c for c in range(m.columnCount()) if m.name(c) == name)


def folge(s):
    k = s.pos_ansicht.horizontalHeader()
    return [s.pos_modell.name(k.logicalIndex(v)) for v in range(k.count())]


def verschieben(s, name, ziel):
    k = s.pos_ansicht.horizontalHeader()
    k.moveSection(k.visualIndex(spalte(s, name)), ziel)


def oeffnen(db, aid):
    spaltenbreite.speicher_setzen(db)        # jeder Arbeitsplatz ist ein eigenes Programm mit eigener Datenbank
    f = Hauptfenster(db, stumm=True)
    f.resize(1366, 768)
    f.show()
    s = f.angebot_oeffnen(aid)
    app.processEvents()
    s.pos_ansicht.auto_groesse.anpassen()
    return f, s


def zu(f):
    f.close()
    f.deleteLater()             # Zeitgeber des Fensters nicht mehr auf eine geschlossene Datenbank loslassen
    app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


BERECHNET = {"geaendert", "ergebnis", "stand", "vk_am", "vk_netto", "vk_gewinn", "optimiert_am", "optimiert_erstmals"}     # rechnet das Programm beim Öffnen


def daten(db, aid):
    """Angebotskopf (ohne Rechenergebnis) und Positionen: was der Benutzer eingetragen hat."""
    kopf = {k: v for k, v in db.angebot(aid).items() if k not in BERECHNET}
    return json.dumps([kopf, [{k: v for k, v in p.items() if k not in BERECHNET}
                                          for p in db.positionen(aid)]], sort_keys=True, default=str)


# ------------------------------------------------------------------ Speicherort (Phase 0, Nachweis im Code)
for n in NAMEN:
    assert n not in teilen.EINSTELLUNGEN_GETEILT, f"{n} würde über den gemeinsamen Ordner geteilt"
    assert sb.bereich(n) == "platz", (n, sb.bereich(n))


class _Sitzung:
    def __init__(self, platz, kuerzel):
        self.platz, self.kuerzel = platz, kuerzel


assert sb.gespeicherter_name(_Sitzung("PC-A", "AB"), spaltenbreite.SPALTEN_NAME) == "@platz:PC-A:ansicht_spalten"
ok("Spaltenansicht nie geteilt (nicht in EINSTELLUNGEN_GETEILT), im Serverbetrieb Bereich „platz“ "
   "(@platz:<Rechner>:ansicht_spalten)")

tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "A" / "rohrlaser.db")
aid = db.angebot_neu(dict(kunde="Test", kundennr="4711"))
for i in range(3):
    db.position_neu(aid, dict(pos=10 * (i + 1), artikel=f"T{i}", bezeichnung=f"Halter {i}", profil_id="QR 40x40x3",
                              werkstoff_id="S235-10219", laenge=800 + i, stueck=4, schneidweg=320, einstiche=2))
aid2 = db.angebot_neu(dict(kunde="Zweit", kundennr="4712"))
db.position_neu(aid2, dict(pos=10, artikel="Z1", bezeichnung="Platte", profil_id="QR 40x40x3",
                           werkstoff_id="S235-10219", laenge=500, stueck=2))

# ------------------------------------------------------------------ alte Einstellungen (Titel, alter Schlüssel)
f, s = oeffnen(db, aid)
v = s.pos_ansicht
alt_schl = "PositionenModell:" + str(s.pos_modell.headerData(0, Qt.Horizontal))
titel_bez = str(s.pos_modell.headerData(spalte(s, "bezeichnung"), Qt.Horizontal))
zu(f)
vorher = daten(db, aid)         # nach dem ersten Öffnen (rechnet das Angebot einmal); ab hier darf sich nichts ändern
db.einstellung_setzen(spaltenbreite.SPEICHER_NAME, {alt_schl: {titel_bez: 333}})
f, s = oeffnen(db, aid)
v = s.pos_ansicht
assert v.objectName() == af.POS_TABELLE
assert v.columnWidth(spalte(s, "bezeichnung")) == 333, v.columnWidth(spalte(s, "bezeichnung"))
gem = db.einstellung(spaltenbreite.SPEICHER_NAME)
assert alt_schl not in gem and gem[af.POS_TABELLE] == {titel_bez: 333}
s.pos_ansicht.auto_groesse.von_hand.add(spalte(s, "bezeichnung"))
s.pos_ansicht.auto_groesse.merken()
assert db.einstellung(spaltenbreite.SPEICHER_NAME)[af.POS_TABELLE] == {"bezeichnung": 333}
ok("Alte Breite (unter Titel und altem Tabellenschlüssel gemerkt) übernommen und auf die Kennung umgestellt")

# ------------------------------------------------------------------ Kennungen
m = s.pos_modell
kennungen = [spaltenbreite.kennung(v, c) for c in range(m.columnCount())]
assert len(set(kennungen)) == len(kennungen), "Kennungen nicht eindeutig"
assert {"pos", "artikel", "bezeichnung", "profil_id", "werkstoff_id", "laenge", "stueck", "status"} <= set(kennungen)
assert all(not k.isdigit() for k in kennungen)
ok(f"{len(kennungen)} Spalten mit eindeutiger fester Kennung (Feldname, 'status', 'berechnet:…')")

# ------------------------------------------------------------------ Bedienung: Menü am Spaltenkopf
kopf = v.horizontalHeader()
texte = [x.text() for x in kopf.actions()]
for t in ("Spaltenbreiten zurücksetzen", "Spalten ein-/ausblenden", "Spaltenreihenfolge zurücksetzen",
          "Standardansicht wiederherstellen"):
    assert t in texte, (t, texte)
assert kopf.sectionsMovable()
ag = v.auto_groesse
ag._spalten_menue_fuellen()
gruppen = [x.text() for x in ag.spalten_menue.actions() if x.menu() is not None]
assert gruppen == ["Berechnete Werte (Programm)", "STEP-Werte (aus CAD)"], gruppen
assert len(ag.spalten_menue.actions()) < 45, "Menü zu lang für Laptop-Höhe"
s.spalten_menue.aboutToShow.emit()
assert "Standardansicht wiederherstellen" in [x.text() for x in s.spalten_menue.actions()]
ok("Spaltenkopf: verschiebbar, Menü mit allen Spalten (lange Gruppen als Untermenü), Reihenfolge/Breiten/"
   "Standardansicht zurücksetzen; „Weitere Spalten“ bleibt mit Standardansicht")

# ------------------------------------------------------------------ 1-5: verschieben, ein/aus, Breite, Neustart
t0 = time.perf_counter()
schreiben = []
echt = db.einstellung_setzen
with mock.patch.object(db, "einstellung_setzen", side_effect=lambda n, w: (schreiben.append(n), echt(n, w))):
    for ziel in range(1, 6):            # schnelles Verschieben: ein Schreibvorgang, nicht fünf
        verschieben(s, "bezeichnung", ziel)
    assert not schreiben, schreiben
    ag._folge_timer.timeout.emit()
assert schreiben.count(spaltenbreite.SPALTEN_NAME) == 1, schreiben
verschieben(s, "bezeichnung", 1)
ag.ausstehendes_merken()
assert folge(s)[1] == "bezeichnung"
ag.spalte_zeigen(spalte(s, "werkstoff_id"), False)           # Standardspalte ausblenden
ag.spalte_zeigen(spalte(s, "oberflaeche"), True)             # leere optionale Spalte einblenden
assert v.isColumnHidden(spalte(s, "werkstoff_id")) and not v.isColumnHidden(spalte(s, "oberflaeche"))
assert s.spalten_wahl == {"werkstoff_id": False, "oberflaeche": True}
ziehen(v, spalte(s, "artikel"), 211)
ag.ausstehendes_merken()
gem = db.einstellung(spaltenbreite.SPALTEN_NAME)[af.POS_TABELLE]
assert gem["folge"][1] == "bezeichnung" and gem["aus"] == [] and all(isinstance(k, str) for k in gem["folge"])
assert db.einstellung(spaltenbreite.SPEICHER_NAME)[af.POS_TABELLE]["artikel"] == 211
ok("Verschieben (gebündelt: 5 Züge = 1 Schreibvorgang), Ausblenden, Einblenden, Breite gemerkt unter Kennungen")

s.neu_laden()                                                # 8: Modell neu laden
app.processEvents()
assert folge(s)[1] == "bezeichnung" and v.isColumnHidden(spalte(s, "werkstoff_id"))
assert not v.isColumnHidden(spalte(s, "oberflaeche")) and v.columnWidth(spalte(s, "artikel")) == 211
ok("Neu laden: Reihenfolge, Sichtbarkeit und Breite bleiben")

zu(f)
db.schliessen()
db = Datenbank(tmp / "A" / "rohrlaser.db")                   # 2-5: Neustart
f, s = oeffnen(db, aid)
v = s.pos_ansicht
assert folge(s)[1] == "bezeichnung", folge(s)[:4]
assert v.isColumnHidden(spalte(s, "werkstoff_id")) and not v.isColumnHidden(spalte(s, "oberflaeche"))
assert v.columnWidth(spalte(s, "artikel")) == 211
s2 = f.angebot_oeffnen(aid2)                                 # 6: weiteres Angebot, gleiche Ansicht
app.processEvents()
s2.pos_ansicht.auto_groesse.anpassen()
assert folge(s2)[1] == "bezeichnung" and s2.pos_ansicht.isColumnHidden(spalte(s2, "werkstoff_id"))
f.reiter.setCurrentWidget(s)                                 # Wechsel zwischen offenen Angeboten
app.processEvents()
assert folge(s)[1] == "bezeichnung"
s2 = f.angebot_oeffnen(aid2)                                 # 7: schließen und wieder öffnen
app.processEvents()
assert folge(s2)[1] == "bezeichnung"
ok("Neustart, zweites Angebot, Wechsel und Wiederöffnen: dieselbe Arbeitsplatzansicht")

# ------------------------------------------------------------------ Vorrang Benutzerwahl / Automatik
s.ansicht_waehlen("Erfassen")
assert v.isColumnHidden(spalte(s, "werkstoff_id")), "Benutzerwahl vor Ansicht Erfassen"
assert not v.isColumnHidden(spalte(s, "oberflaeche"))
s.ansicht_waehlen("Alle")
s.zeige_step.setChecked(True)
c_step = next(c for c in range(s.pos_modell.columnCount()) if s.pos_modell.name(c) in af.STEP_FELDER)
s.pos_ansicht.auto_groesse.spalte_zeigen(c_step, False)
assert v.isColumnHidden(c_step), "Benutzerwahl vor Häkchen STEP-Werte"
s.neu_laden()
app.processEvents()
assert v.isColumnHidden(c_step) and v.isColumnHidden(spalte(s, "werkstoff_id"))
s.spalten_wahl.pop(s.pos_modell.name(c_step))
s.zeige_step.setChecked(False)
ok("Vorrang: Benutzerwahl vor Ansicht (Erfassen/Prüfen/Preis), Häkchen und Automatik leerer Spalten; "
   "bleibt beim Neuladen")

# ------------------------------------------------------------------ 11: letzte sichtbare Spalte bleibt
ag = v.auto_groesse
sicher = dict(s.spalten_wahl)
for c in range(s.pos_modell.columnCount()):
    if not v.isColumnHidden(c):
        ag.spalte_zeigen(c, False)
assert sum(not v.isColumnHidden(c) for c in range(s.pos_modell.columnCount())) == 1
s.spalten_wahl = sicher
s.spalte_waehlen("werkstoff_id", False)
ok("Alle Spalten ausblenden: die letzte sichtbare bleibt")

# ------------------------------------------------------------------ 13/14: nur Reihenfolge / nur Breiten
ziehen(v, spalte(s, "artikel"), 222)
ag.ausstehendes_merken()
ag.reihenfolge_zuruecksetzen()
assert folge(s)[:2] == ["pos", "status"] and folge(s).index("bezeichnung") > 2
assert v.columnWidth(spalte(s, "artikel")) == 222 and v.isColumnHidden(spalte(s, "werkstoff_id"))
assert "Spaltenreihenfolge" in f.letzte_meldung
verschieben(s, "bezeichnung", 1)
ag.ausstehendes_merken()
ag.zuruecksetzen()
assert "artikel" not in (db.einstellung(spaltenbreite.SPEICHER_NAME) or {}).get(af.POS_TABELLE, {})
assert folge(s)[1] == "bezeichnung" and v.isColumnHidden(spalte(s, "werkstoff_id"))
ok("Nur Reihenfolge zurück: Breiten/Sichtbarkeit bleiben; nur Breiten zurück: Reihenfolge/Sichtbarkeit bleiben")

# ------------------------------------------------------------------ 12: Standardansicht
ziehen(v, spalte(s, "artikel"), 230)
ag.ausstehendes_merken()
ag.standard_wiederherstellen()
assert folge(s) == [s.pos_modell.name(c) for c in range(s.pos_modell.columnCount())]
assert not v.isColumnHidden(spalte(s, "werkstoff_id")) and s.spalten_wahl == {}
assert db.einstellung(af.SPALTEN_EINSTELLUNG) == {}
assert af.POS_TABELLE not in (db.einstellung(spaltenbreite.SPALTEN_NAME) or {})
assert af.POS_TABELLE not in (db.einstellung(spaltenbreite.SPEICHER_NAME) or {})
assert "Standardansicht" in f.letzte_meldung
ok("Standardansicht: Reihenfolge, Sichtbarkeit und Breiten vollständig zurück, Rückmeldung im Fenster")
zu(f)

# ------------------------------------------------------------------ 9/10: neue Spalte, ungültige Kennungen, kaputt
alle = [s.pos_modell.name(c) for c in range(s.pos_modell.columnCount())]
ohne = [k for k in alle if k != "laenge"]                    # gemerkt, bevor es die Spalte „laenge“ gab
gemerkt = ["bezeichnung"] + [k for k in ohne if k != "bezeichnung"]
gemerkt[3:3] = ["gibt_es_nicht", "bezeichnung", 17, None]
db.einstellung_setzen(spaltenbreite.SPALTEN_NAME, {af.POS_TABELLE: {"aus": [], "folge": gemerkt}})
f, s = oeffnen(db, aid)
fo = folge(s)
assert fo[0] == "bezeichnung" and sorted(fo) == sorted(alle)
standard_vor = alle[alle.index("laenge") - 1]
assert fo.index("laenge") == fo.index(standard_vor) + 1, "neue Spalte hinter ihrem Vorgänger"
s.pos_ansicht.auto_groesse._spalten_merken()
neu = db.einstellung(spaltenbreite.SPALTEN_NAME)[af.POS_TABELLE]["folge"]
assert "gibt_es_nicht" not in neu and neu.count("bezeichnung") == 1 and all(isinstance(k, str) for k in neu)
zu(f)
ok("Neue Spalte erscheint hinter ihrem Vorgänger, gespeicherte Folge bleibt; unbekannte/doppelte Kennungen "
   "ignoriert und beim Merken bereinigt")

for kaputt in ("Unsinn", {af.POS_TABELLE: "x"}, {af.POS_TABELLE: {"folge": "abc", "aus": 5}}, [1, 2]):
    db.einstellung_setzen(spaltenbreite.SPALTEN_NAME, kaputt)
    db.einstellung_setzen(spaltenbreite.SPEICHER_NAME, kaputt)
    f, s = oeffnen(db, aid)
    assert s.pos_modell.rowCount() == 3 and folge(s)[0] == "pos"
    zu(f)
db.einstellung_setzen(spaltenbreite.SPALTEN_NAME, {})
db.einstellung_setzen(spaltenbreite.SPEICHER_NAME, {})
ok("Kaputte Einstellungen: Angebot öffnet mit Standardansicht")

# ------------------------------------------------------------------ PDF/Export unabhängig
f, s = oeffnen(db, aid)
ag = s.pos_ansicht.auto_groesse
verschieben(s, "bezeichnung", 1)
ag.spalte_zeigen(spalte(s, "laenge"), False)
ag.ausstehendes_merken()
# PDF und Exporte nehmen ihre eigenen fachlichen Spalten: kein Ausgabe-Modul liest die Bildschirmansicht
for modul in ("export", "ausgabe", "angebot_ausgabe", "akte_ausgabe"):
    text = (HIER.parent / "programm" / "rohrlaser" / f"{modul}.py").read_text(encoding="utf-8")
    for wort in ("isColumnHidden", "visualIndex", "spalten_wahl", "ansicht_spalten", "ansicht_positionsspalten"):
        assert wort not in text, (modul, wort)
zu(f)
_neu = daten(db, aid)
assert _neu == vorher, "Angebots-/Positionsdaten verändert"
ok("Angebots- und Positionsdaten unverändert; Export nimmt seine eigenen Spalten")

# ------------------------------------------------------------------ Arbeitsplatz A/B, dieselbe Datenbank
db.einstellung_setzen(spaltenbreite.SPALTEN_NAME, {})
db.einstellung_setzen(af.SPALTEN_EINSTELLUNG, {})
db.schliessen()


def platz(name):
    """Arbeitsplatz an derselben Angebotsdatenbank. Einstellungen gehen genau den Weg des Serverbetriebs
    (Datenbank._einst_sicht → server_betrieb.sicht, _einstellung_schreiben → server_betrieb.gespeicherter_name);
    der Rest des Programms bleibt in der lokalen Betriebsart (ohne Servertabellen)."""
    d = Datenbank(tmp / "A" / "rohrlaser.db")
    sitzung = _Sitzung(name, "AB" if name == "PC-A" else "CD")

    def mit_sitzung(methode):
        def f(*args):
            d.server = sitzung
            try:
                return methode(d, *args)
            finally:
                d.server = None
        return f
    d._einst_sicht = mit_sitzung(Datenbank._einst_sicht)
    d._einstellung_schreiben = mit_sitzung(Datenbank._einstellung_schreiben)
    d._einst_merk = None
    return d


dba, dbb = platz("PC-A"), platz("PC-B")
fa, sa = oeffnen(dba, aid)
verschieben(sa, "bezeichnung", 1)
sa.pos_ansicht.auto_groesse.spalte_zeigen(spalte(sa, "werkstoff_id"), False)
ziehen(sa.pos_ansicht, spalte(sa, "artikel"), 190)
sa.pos_ansicht.auto_groesse.ausstehendes_merken()
fa_folge = folge(sa)
zu(fa)
fb, sb_ = oeffnen(dbb, aid)
assert folge(sb_)[1] != "bezeichnung" and not sb_.pos_ansicht.isColumnHidden(spalte(sb_, "werkstoff_id")), \
    "B sieht die Ansicht von A"
verschieben(sb_, "stueck", 1)
sb_.pos_ansicht.auto_groesse.spalte_zeigen(spalte(sb_, "profil_id"), False)
ziehen(sb_.pos_ansicht, spalte(sb_, "artikel"), 260)
sb_.pos_ansicht.auto_groesse.ausstehendes_merken()
fb_folge = folge(sb_)
zu(fb)
zeilen = dict(dba.con.execute("SELECT name, wert FROM einstellungen").fetchall())
assert "@platz:PC-A:ansicht_spalten" in zeilen and "@platz:PC-B:ansicht_spalten" in zeilen
assert "ansicht_spalten" not in zeilen or af.POS_TABELLE not in json.loads(zeilen["ansicht_spalten"])
dba.schliessen()
dbb.schliessen()
dba, dbb = platz("PC-A"), platz("PC-B")                     # beide Programme neu gestartet
fa, sa = oeffnen(dba, aid)
assert folge(sa) == fa_folge and sa.pos_ansicht.isColumnHidden(spalte(sa, "werkstoff_id"))
assert not sa.pos_ansicht.isColumnHidden(spalte(sa, "profil_id")) and sa.pos_ansicht.columnWidth(spalte(sa, "artikel")) == 190
zu(fa)
fb, sb_ = oeffnen(dbb, aid)
assert folge(sb_) == fb_folge and sb_.pos_ansicht.isColumnHidden(spalte(sb_, "profil_id"))
assert not sb_.pos_ansicht.isColumnHidden(spalte(sb_, "werkstoff_id"))
assert sb_.pos_ansicht.columnWidth(spalte(sb_, "artikel")) == 260
zu(fb)
assert daten(dba, aid) == vorher
dba.schliessen()
dbb.schliessen()
ok("Arbeitsplatz A/B mit derselben Angebotsdatenbank: jeder stellt nach Neustart genau seine Ansicht wieder her, "
   "keiner überschreibt den anderen, Angebotsdaten unverändert")

# ------------------------------------------------------------------ Phase 4: weitere Angebotstabellen
from rohrlaser import angebot_spalten as asp  # noqa: E402
for name in ("KALK_SPALTEN", "STANGEN_SPALTEN", "TEIL_SPALTEN", "AUSW_SPALTEN", "FEHLER_SPALTEN", "KOMPAKT_SPALTEN"):
    liste = af.Liste(getattr(asp, name))
    ks = [liste.kennung(c) for c in range(liste.columnCount())]
    assert all(ks), (name, [sp[0] for sp, k in zip(liste.spalten, ks) if not k])      # jede Spalte, auch berechnete
    assert len(set(ks)) == len(ks), name
liste = af.Liste(af.ZUKAUF_SPALTEN)
assert len({liste.kennung(c) for c in range(liste.columnCount())}) == liste.columnCount()
ok("Kalkulation, Kompakt, Schnittplan, Teile, Auswertung, Fehler, Zukauf: jede Spalte mit fester Kennung, "
   "berechnete über angebot_spalten._k")

db = Datenbank(tmp / "A" / "rohrlaser.db")
db.einstellung_setzen(spaltenbreite.SPALTEN_NAME, {"Liste:Pos.": {"aus": [], "folge": []}})
db.einstellung_setzen(spaltenbreite.SPEICHER_NAME, {"Liste:Pos.": {"Artikelnummer": 199}})
db.einstellung_setzen(af.KOMPAKT_EINSTELLUNG, False)            # Kalkulation mit allen Spalten
f, s = oeffnen(db, aid)
assert s.optimieren()
app.processEvents()
namen = {getattr(s, n).objectName() for n in ("kalk_ansicht", "kompakt_ansicht", "stangen_ansicht", "teile_ansicht",
                                              "fehler_ansicht", "zukauf_ansicht")}
assert namen == {"angebot_kalkulation", "angebot_kalk_kompakt", "angebot_stangen", "angebot_teile", "angebot_fehler",
                 "angebot_zukauf"}, namen
gem = db.einstellung(spaltenbreite.SPEICHER_NAME)
assert gem.get("angebot_kalkulation") == {"Artikelnummer": 199} and "Liste:Pos." in gem    # übernommen, alt bleibt
f.reiter.setCurrentWidget(s)
s.reiter.setCurrentWidget(s.reiter.widget(next(i for i in range(s.reiter.count()) if s.reiter.tabText(i) == "Kalkulation")))
app.processEvents()
kv, km = s.kalk_ansicht, s.kalk
kv.auto_groesse.anpassen()
leer = next(c for c in range(km.columnCount()) if kv.isColumnHidden(c))     # von leere_ausblenden versteckt
k_leer = km.kennung(c := leer)
kv.auto_groesse.spalte_zeigen(leer, True)
ertrag = next(c for c in range(km.columnCount()) if km.kennung(c) == "ertrag_einkauf_anteil")
kv.auto_groesse.spalte_zeigen(ertrag, False)
kh = kv.horizontalHeader()
kh.moveSection(kh.visualIndex(next(c for c in range(km.columnCount()) if km.kennung(c) == "stueck")), 1)
kv.auto_groesse.ausstehendes_merken()
g = db.einstellung(spaltenbreite.SPALTEN_NAME)["angebot_kalkulation"]
assert k_leer in g["an"] and "ertrag_einkauf_anteil" in g["aus"] and g["folge"][1] == "stueck", g
s.neu_laden()
s._kalk_info_setzen()                                        # Programm blendet leere Spalten wieder aus …
app.processEvents()
kv.auto_groesse.anpassen()
assert not kv.isColumnHidden(leer) and kv.isColumnHidden(ertrag)     # … die Benutzerwahl gilt weiter
zu(f)
db.schliessen()
db = Datenbank(tmp / "A" / "rohrlaser.db")
f, s = oeffnen(db, aid)
s.reiter.setCurrentWidget(s.reiter.widget(next(i for i in range(s.reiter.count()) if s.reiter.tabText(i) == "Kalkulation")))
app.processEvents()
kv, km = s.kalk_ansicht, s.kalk
kv.auto_groesse.anpassen()
assert not kv.isColumnHidden(leer) and kv.isColumnHidden(ertrag)
assert km.kennung(kv.horizontalHeader().logicalIndex(1)) == "stueck"
kv.auto_groesse.standard_wiederherstellen()
assert "angebot_kalkulation" not in (db.einstellung(spaltenbreite.SPALTEN_NAME) or {})
zu(f)
db.schliessen()
ok("Kalkulation: Spalten verschieben, berechnete Spalte ausblenden, leere (vom Programm versteckte) Spalte "
   "einblenden – bleibt beim Neuladen und nach Neustart; alte Einstellungen übernommen; Standardansicht")
print(f"Alle Prüfungen bestanden ({time.perf_counter() - t0:.1f} s).")
