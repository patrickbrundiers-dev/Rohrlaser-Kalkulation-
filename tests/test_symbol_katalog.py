"""Icon-Design (Auftrag 11.12.2026, Pakete B-G): Symbolkatalog vollständig, gültig, unterscheidbar und überall gleich.

Prüft ohne Bildschirm: jedes Symbol ist gültiges SVG ohne externe Bezüge, zeichnet in Hell und Dunkel in 16-32 px und
bei 100-200 % Skalierung sichtbar und nicht abgeschnitten; keine zwei Symbol-IDs mit gleichem Motiv (außer den
dokumentierten Doppelnamen); jede Zuordnung (Aktions-ID, Navigation, Knöpfe, Menütexte, Editor) zeigt auf ein
vorhandenes Symbol; dieselbe Funktion hat in Aktionsbibliothek und Menüs dasselbe Symbol; generische Symbole werden
nicht beliebig oft benutzt. Dann im Hauptfenster: jeder Menüpunkt aller Hauptmenüs, das Kontextmenü der Positionen
und die Knopfmenüs des Angebots haben ein Symbol oder sind dokumentierte Ausnahme; nach dem Wechsel auf Dunkel folgen
die Symbole der neuen Farbe.
"""
import os
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))

from PySide6.QtCore import QByteArray, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

import beispiel_angebot  # noqa: E402
from rohrlaser import aktionen, menueband, navigation, stil, symbol_katalog, symbole, teile_editor  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


# Gleiche Zeichnung unter zwei Namen (historisch, beide Namen in Gebrauch oder in gespeicherten Leisten)
DOPPELNAMEN = {frozenset({"step", "wuerfel"}), frozenset({"rueckgaengig"}), frozenset({"wiederholen"})}
# Symbole, die bewusst für mehrere Aktionen der Bibliothek stehen (gleiche Funktion an anderer Stelle bzw. universelle
# Standardaktion); alle anderen höchstens zweimal
MEHRFACH = {"step_import": "STEP holen: im Angebot bzw. Datei öffnen (gleiche Funktion)",
            "pruefen": "Prüfen: Angebots-Check, Geometrie (beides Prüfung mit Ergebnisliste)",
            "position_bearbeiten": "Editor der Position: Menü Bauteile und 3D-Editor (gleicher Aufruf)",
            "abschliessen": "Fertig melden: Angebot fertigstellen, Arbeitsgang abschließen",
            "suche": "Suchen: Befehle, Material", "auswertung": "Auswertungen"}

# ------------------------------------------------------------------ 1. jedes Symbol: gültig, sichtbar, im Raster
hell = stil.umsetzen(stil.TEXT)
dunkel = "#E6EBF2"
VERBOTEN = ("<image", "href", "url(", "<text", "<style", "<script", "filter", "font")
for name in symbole.PFADE:
    quelltext = symbole.svg(name, hell)
    ET.fromstring(quelltext)                                    # gültiges XML
    assert not any(v in quelltext for v in VERBOTEN), name
    for farbe in (hell, dunkel):
        renderer = QSvgRenderer(QByteArray(symbole.svg(name, farbe).encode()))
        assert renderer.isValid(), name
        for px in (16, 18, 20, 22, 24, 32):
            for skala in (1.0, 1.25, 1.5, 1.75, 2.0):
                n = round(px * skala)
                bild = QImage(n, n, QImage.Format_ARGB32)
                bild.fill(Qt.transparent)
                p = QPainter(bild)
                renderer.render(p, QRectF(0, 0, n, n))
                p.end()
                if px in (16, 32) and skala in (1.0, 2.0):
                    gesetzt = sum(1 for x in range(n) for y in range(n) if bild.pixelColor(x, y).alpha() > 40)
                    assert 0.03 * n * n < gesetzt < 0.8 * n * n, (name, farbe, n, gesetzt)
    # nicht abgeschnitten: Rand des 96er-Bilds (1/24 = Strichbreite/2 außen) bleibt frei
    bild = QImage(96, 96, QImage.Format_ARGB32)
    bild.fill(Qt.transparent)
    p = QPainter(bild)
    QSvgRenderer(QByteArray(quelltext.encode())).render(p, QRectF(0, 0, 96, 96))
    p.end()
    rand = [bild.pixelColor(x, y).alpha() for x in range(96) for y in (0, 95)] + \
           [bild.pixelColor(x, y).alpha() for y in range(96) for x in (0, 95)]
    assert max(rand) < 200, (name, "Motiv am Rand abgeschnitten")
ok(f"{len(symbole.PFADE)} Symbole: gültiges SVG, ohne externe Bezüge, sichtbar in Hell/Dunkel, 16-32 px, 100-200 %")

# ------------------------------------------------------------------ 2. unterscheidbar
gleich = {}
for name, pfad in symbole.PFADE.items():
    gleich.setdefault(pfad.replace(" ", ""), set()).add(name)
doppelt = [frozenset(n) for n in gleich.values() if len(n) > 1]
assert all(d in DOPPELNAMEN for d in doppelt), doppelt
for name, (motiv, _) in symbol_katalog.NEU.items():
    assert motiv and name == name.lower() and " " not in name, name
ok("keine zwei Symbol-IDs mit gleichem Motiv (außer dokumentierten Doppelnamen), Katalog mit Motivbeschreibung")

# ------------------------------------------------------------------ 3. jede Zuordnung zeigt auf ein Symbol
quellen = {"Aktionen": [a.symbol for a in aktionen.AKTIONEN if a.symbol],
           "Navigation": list(navigation.SYMBOL.values()), "Knöpfe": list(symbole.KNOPF_SYMBOL.values()),
           "Menüs": list(symbol_katalog.MENUE_SYMBOL.values()), "Editor": list(teile_editor.BAND_SYMBOL.values())}
for quelle, namen in quellen.items():
    fehlt = sorted(set(namen) - set(symbole.PFADE))
    assert not fehlt, (quelle, fehlt)
assert not [a.id for a in aktionen.AKTIONEN if not a.symbol], "Aktion ohne Symbol"
assert not set(menueband.EDITOR_PFADE) & {"bohrung", "schnitt"}, "Editor-Doppel wieder da"
assert not set(symbol_katalog.MENUE_SYMBOL) & symbol_katalog.AUSNAHMEN
assert set(symbol_katalog.ZEICHEN_KNOPF.values()) <= set(symbole.PFADE)
ok(f"alle Zuordnungen vorhanden ({sum(len(v) for v in quellen.values())}), jede Aktion mit Symbol")

# ------------------------------------------------------------------ 4. gleiche Funktion = gleiches Symbol
for a in aktionen.AKTIONEN:
    m = symbol_katalog.MENUE_SYMBOL.get(symbol_katalog.schluessel(a.titel))
    assert m in (None, a.symbol), (a.id, a.titel, a.symbol, m)
nav = Counter(navigation.SYMBOL.values())
assert max(nav.values()) == 1, nav                                 # jeder Hauptbereich ein eigenes Symbol
for name, zahl in Counter(a.symbol for a in aktionen.AKTIONEN).items():
    assert zahl <= 2 or name in MEHRFACH, (name, zahl)
assert Counter(a.symbol for a in aktionen.AKTIONEN)["pdf"] <= 1     # früher 9 Aktionen mit „pdf“
assert Counter(a.symbol for a in aktionen.AKTIONEN)["neu"] == 0     # früher 3 (Angebot, Kalkulation, Bauteil)
ok("Aktionen und Menüs: gleiche Funktion gleiches Symbol; Navigation eindeutig; pdf/neu nicht mehr generisch")

# ------------------------------------------------------------------ 5. Laufzeit: Menüs im Hauptfenster
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
f = Hauptfenster(db, stumm=True)
seite = f.angebot_oeffnen(beispiel_angebot.anlegen(db))


def pruefen(menue, pfad, fehlt, tiefe=0):
    menue.popup(f.mapToGlobal(f.rect().center()))       # Show-Ereignis: die Menü-Wache versieht das Menü
    QApplication.processEvents()
    for a in menue.actions():
        if a.isSeparator() or not a.text() or not a.isVisible():
            continue
        unter = a.menu()
        if unter is not None and tiefe < 3:
            try:
                unter.aboutToShow.emit()
            except RuntimeError:
                pass
            pruefen(unter, pfad + " > " + a.text(), fehlt, tiefe + 1)
            continue
        if a.isCheckable() or not a.icon().isNull():
            continue
        if symbol_katalog.schluessel(a.text()) in symbol_katalog.AUSNAHMEN:
            continue
        fehlt.append(pfad + " > " + a.text().replace("&", ""))
    menue.hide()


fehlt = []
for a in f.menuBar().actions():
    if a.menu() is not None:
        pruefen(a.menu(), a.text().replace("&", ""), fehlt)
pruefen(seite.pos_menue, "Positionen (rechte Maustaste)", fehlt)
for k in (getattr(seite, "weitere", None),):
    if k is not None and k.menu() is not None:
        pruefen(k.menu(), "Angebot " + k.text(), fehlt)
# dynamische Einträge (letzte Angebote, Angebotsnummern, Benutzer) tragen Daten statt Funktion
fehlt = [z for z in fehlt if not any(t in z for t in ("A-20", "2026-", "Beispiel", "(erfunden)", "@"))]
assert not fehlt, "Menüpunkte ohne Symbol:\n" + "\n".join(fehlt)
zeichen = [b.text() for b in f.findChildren(QAbstractButton) if b.text().strip() in symbol_katalog.ZEICHEN_KNOPF]
assert not zeichen, zeichen                                         # ⋯/↑ wurden zu Symbolen
produktion = {b.text(): b for b in f.produktion.findChildren(QAbstractButton)}
for text in ("Beginnen", "Unterbrechen", "Abschließen …", "Problem melden …"):
    assert not produktion[text].icon().isNull(), text            # früher ▶ ⏸ ✓ ⚠ als Zeichen im Text
ok("Hauptmenüs, Kontextmenü Positionen und Menü Ausgaben: jeder Punkt mit Symbol oder dokumentierter Ausnahme")

# ------------------------------------------------------------------ 6. Themewechsel
a = next(x for x in f.menuBar().actions()[0].menu().actions() if x.property("_sym"))
vorher = a.property("_sym")
db.einstellung_setzen("ansicht_thema", "Dunkel")
f.ansicht_anwenden()
f.menuBar().actions()[0].menu().popup(f.rect().center())
QApplication.processEvents()
f.menuBar().actions()[0].menu().hide()
assert a.property("_sym") != vorher, (vorher, a.property("_sym"))
db.einstellung_setzen("ansicht_thema", "Hell")
f.ansicht_anwenden()
ok("Themewechsel: Menüsymbole folgen der neuen Textfarbe")
print("OK: Symbolkatalog")
