"""Symbole für alle Aktionen (Layout-Plan L19, Icon-Design 11.12.2026): schlichte Linien-Symbole (SVG, 24 × 24, eine
Strichstärke), der Text bleibt am Knopf. Die Farbe folgt dem Theme (stil.umsetzen); auf Hauptknöpfen (objectName
"primaer") weiß. Motive und Menüzuordnung: symbol_katalog.py.

versehen(widget) gibt allen Knöpfen und Menüpunkten darin ihr Symbol: zuerst die Eigenschaft "symbol" (Aktions-ID-
Zuordnung, z. B. aus aktionen.py), sonst der Text (KNOPF_SYMBOL für Knöpfe, symbol_katalog.MENUE_SYMBOL für Menüs).
einrichten(app) versieht jedes Menü beim Öffnen (auch Kontext- und dynamische Menüs) und frischt nach einem
Themewechsel die Farbe auf. Umschalter mit Häkchen bekommen kein Symbol (das Häkchen bleibt sichtbar). Ohne QtSvg (z. B.
beschnittene Installation) bleiben die Knöpfe ohne Symbol.
"""
from PySide6.QtCore import QByteArray, QEvent, QObject, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractButton, QMenu

from . import stil, symbol_katalog

GROESSE = 16
WEISS = "#FFFFFF"

# Pfade im Raster 24 × 24, gezeichnet mit stroke-width 2, runden Enden, ohne Füllung
PFADE = {
    "neu": "<path d='M12 5v14M5 12h14'/>",
    "oeffnen": "<path d='M4 20h16M4 4h9l7 7v9'/><path d='M13 4v7h7'/>",
    "kopieren": "<rect x='8' y='8' width='12' height='12' rx='2'/><path d='M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10"
                "a1 1 0 0 0 1 1h3'/>",
    "loeschen": "<path d='M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3'/>",
    "ordner": "<path d='M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'/>",
    "step": "<path d='M12 3l8 4.5v9L12 21l-8-4.5v-9z'/><path d='M12 12l8-4.5M12 12L4 7.5M12 12v9'/>",
    "optimieren": "<path d='M13 3L4 14h7l-1 7 9-11h-7z'/>",
    "zusatz": "<path d='M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z'/>",
    "zukauf": "<circle cx='9' cy='20' r='1.5'/><circle cx='18' cy='20' r='1.5'/><path d='M2 3h3l2.7 12h11l2-8H6.3'/>",
    "material": "<path d='M12 3l9 5-9 5-9-5z'/><path d='M3 13l9 5 9-5'/>",
    "materialstamm": "<rect x='3' y='6' width='18' height='12' rx='1.5'/><rect x='6.5' y='9.5' width='11' height='5' rx='.8'/>",
    "ansicht3d": "<path d='M12 3l8 4.5v9L12 21l-8-4.5v-9z'/><path d='M12 12l8-4.5M12 12v9'/><path d='M8 5.2l8 4.6'/>",
    "pdf": "<path d='M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z'/><path d='M14 3v6h6M8 13h8M8 17h5'/>",
    "ausgaben": "<path d='M6 9V3h12v6'/><rect x='3' y='9' width='18' height='8' rx='2'/><path d='M7 14h10v7H7z'/>",
    "liste": "<path d='M9 6h11M9 12h11M9 18h11'/><circle cx='4.5' cy='6' r='1'/><circle cx='4.5' cy='12' r='1'/>"
             "<circle cx='4.5' cy='18' r='1'/>",
    "sichern": "<path d='M5 3h11l4 4v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 1-2z'/><path d='M8 3v5h7V3M8 21v-7h8v7'/>",
    "wiederherstellen": "<path d='M3 12a9 9 0 1 0 3-6.7L3 8'/><path d='M3 3v5h5'/>",
    "rueckgaengig": "<path d='M9 14L4 9l5-5'/><path d='M4 9h10a6 6 0 0 1 0 12h-3'/>",
    "wiederholen": "<path d='M15 14l5-5-5-5'/><path d='M20 9H10a6 6 0 0 0 0 12h3'/>",
    "einstellungen": "<circle cx='12' cy='12' r='3'/><path d='M12 2v3M12 19v3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M2 12h3M19 12h3"
                     "M4.9 19.1L7 17M17 7l2.1-2.1'/>",
    "staffel": "<path d='M4 20V10M10 20V4M16 20v-7M22 20H2'/>",
    "abgleich": "<path d='M4 9a8 8 0 0 1 14-3l2 2M20 15a8 8 0 0 1-14 3l-2-2'/><path d='M20 3v5h-5M4 21v-5h5'/>",
    "mail": "<rect x='3' y='5' width='18' height='14' rx='2'/><path d='M3 7l9 6 9-6'/>",
    "suche": "<circle cx='11' cy='11' r='7'/><path d='M21 21l-5-5'/>",
    # Seitenleiste (UI-Modernisierung 12.11.2026, U2)
    "start": "<path d='M3 11l9-7 9 7'/><path d='M5 10v10h5v-6h4v6h5V10'/>",
    "angebote": "<path d='M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z'/><path d='M14 3v6h6M8 13h8M8 17h6'/>",
    "kunden": "<circle cx='9' cy='8' r='3.5'/><path d='M2.5 20c.8-3.5 3.4-5.5 6.5-5.5s5.7 2 6.5 5.5'/>"
              "<path d='M16 4.5a3.5 3.5 0 0 1 0 7M18.5 14.8c1.6.8 2.7 2.6 3 5.2'/>",
    "versand": "<path d='M2 6h12v11H2zM14 10h4l4 4v3h-8'/><circle cx='6' cy='18.5' r='1.8'/><circle cx='17.5' cy='18.5' r='1.8'/>",
    "produktion": "<path d='M3 20h18M5 20V10l5 3V10l5 3V6h4v14'/>",
    "auswertung": "<path d='M3 3v18h18'/><path d='M7 16v-4M11 16V8M15 16v-6M19 16V5'/>",
    "auftraege": "<rect x='5' y='4' width='14' height='17' rx='2'/><path d='M9 4V3h6v1M8.5 10l2 2 4-4M8.5 16h7'/>",
    "fertigung": "<path d='M3 21V11l5 3v-3l5 3v-3l5 3V4h3v17z'/><path d='M7 17h2M12 17h2'/>",
    "lager": "<path d='M3 9l9-5 9 5v12H3z'/><path d='M7 21v-8h10v8M7 17h10'/>",
    "fracht": "<path d='M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z'/><circle cx='12' cy='10' r='2.5'/>",
    # Leiste der 3D-Ansicht (Plan 3D-Viewer 18.11.2026, V3)
    "blick": "<path d='M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z'/><circle cx='12' cy='12' r='3'/>",
    "lineal": "<path d='M3 16L16 3l5 5L8 21z'/><path d='M7 12l2 2M10 9l2 2M13 6l2 2'/>",
    "winkel": "<path d='M4 20h16M4 20L16 6'/><path d='M10 20a6 6 0 0 0-1.8-4.3'/>",
    "masse_weg": "<path d='M4 18h11M4 18V6'/><path d='M15 5l6 6M21 5l-6 6'/>",
    "perspektive": "<path d='M3 6l7 2v8l-7 2zM10 8l11-4v16l-11-4'/>",
    "koerper": "<rect x='4' y='4' width='16' height='16' rx='2' stroke-dasharray='3 2'/><circle cx='12' cy='12' r='4'/>",
    "einpassen": "<path d='M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5'/><rect x='8' y='8' width='8' height='8'/>",
    # Werkzeugleiste des Teile-Editors (Plan 3D-Editor modernisieren 19.11.2026, A8)
    "auswahl": "<path d='M5 3l12 8-5 1.5 3 6.5-2.5 1-3-6.5L5 17z'/>",
    "verschieben": "<path d='M12 3v18M3 12h18M12 3l-3 3M12 3l3 3M12 21l-3-3M12 21l3-3M3 12l3-3M3 12l3 3M21 12l-3-3"
                   "M21 12l-3 3'/>",
    "schnitt": "<path d='M4 7h16v10H4z'/><path d='M12 3v18' stroke-dasharray='2 2'/>",
    "kontur": "<path d='M5 18l3-11 9 2 2 8z'/><circle cx='5' cy='18' r='1.5'/><circle cx='8' cy='7' r='1.5'/>"
              "<circle cx='17' cy='9' r='1.5'/><circle cx='19' cy='17' r='1.5'/>",
    "raster": "<path d='M3 8h18M3 16h18M8 3v18M16 3v18'/>",
    "bohrung": "<circle cx='12' cy='12' r='7'/><path d='M12 8v8M8 12h8'/>",
    "ausschnitt": "<rect x='5' y='7' width='14' height='10' rx='1'/><path d='M9 12h6'/>",
    "vorher": "<path d='M12 4a8 8 0 1 0 8 8'/><path d='M12 8v4l3 2'/><path d='M17 3l3 3-3 3'/>",
}
# Icon-Design 11.12.2026: eigene Motive je Funktion (ersetzt u. a. produktion, versand, fracht; Motive im Katalog)
PFADE.update({name: pfad for name, (_motiv, pfad) in symbol_katalog.NEU.items()})

# Knopftext → Symbol (Text ohne „&“). Nur Hauptaktionen: Zusatzarbeiten, Zukaufteile und Material bleiben ohne,
# sonst passt die Knopfleiste des Angebots nicht mehr in 1366 px (test_ansicht). Menüs: symbol_katalog.MENUE_SYMBOL
KNOPF_SYMBOL = {
    "Neues Angebot": "angebot_neu", "Neue Position": "position_neu", "Öffnen": "oeffnen", "Kopieren": "kopieren",
    "Löschen": "loeschen", "Ablage öffnen": "ablage", "Ordner öffnen": "ordner", "Abgleichen": "abgleich",
    "STEP importieren …": "step_import", "Optimieren": "optimieren", "3D-Ansicht …": "ansicht3d",
    "Angebot (PDF)": "angebot_pdf", "Ausgaben": "ausgaben", "Werkstattpapiere (PDF)": "werkstatt_pdf",
    "Kalkulation (PDF)": "kalkulation_pdf", "Auftragsbestätigung (PDF)": "auftragsbestaetigung",
    "Etiketten mit QR-Code (PDF) …": "etikett", "Materialanfrage (E-Mail)": "materialanfrage",
    "Alle Angebote": "angebote", "Datensicherung erstellen": "datensicherung",
    "Sicherung wiederherstellen …": "wiederherstellen", "Datenordner öffnen": "ordner",
    "Einstellungen öffnen": "einstellungen", "Staffelpreise rechnen": "staffel", "Neue Stufe …": "staffel_neu",
    "Suchen und ausführen …": "suche",
    # Seiten ohne Breitenproblem (Icon-Design 11.12.2026, Paket E)
    "Beginnen": "beginnen", "Unterbrechen": "unterbrechen", "Fortsetzen": "beginnen", "Teilmenge …": "teilmenge",
    "Abschließen …": "abschliessen", "Problem melden …": "problem", "Problem gelöst": "abschliessen",
    "Ausschuss / Nacharbeit …": "ausschuss", "Verladebereit": "palette", "Versendet": "versand",
    "Neuer Kunde …": "kunde_neu", "Neuer Rahmenauftrag …": "rahmenauftrag", "Neue Abmessung …": "materialstamm",
    "Hochladen …": "hochladen", "Neuer Ordner": "ordner", "Material suchen": "suche",
    "Materialpreise aktualisieren …": "preis_aktualisieren", "Neue Kalkulation (Schnellpreis) …": "schnellpreis",
    "Meine Werkzeugleiste konfigurieren …": "werkzeugleiste", "Dashboard anpassen …": "dashboard",
    "Aus STEP …": "angebot_aus_step", "Neues Angebot aus STEP …": "angebot_aus_step",
    "Dokumentenablage öffnen …": "ablage", "Packvorschlag": "nesting", "Scannen …": "scannen",
    "Auslastung …": "auslastung", "Palettenschein …": "palette", "Palettenscheine drucken": "palette",
    "Lieferdatum …": "kalender", "Archivieren": "archiv", "Angebot öffnen": "oeffnen",
}

_cache = {}


def svg(name, farbe):
    return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' "
            f"stroke='{farbe}' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>{PFADE[name]}</svg>")


def symbol(name, farbe=None):
    """QIcon des Symbols name; farbe = Hell-Farbe (wird ins Theme umgesetzt), Vorgabe Textfarbe. Leer ohne QtSvg."""
    farbe = farbe or stil.umsetzen(stil.TEXT)
    schl = (name, farbe)
    if schl not in _cache:
        try:
            from PySide6.QtSvg import QSvgRenderer
        except ImportError:
            return QIcon()
        icon = QIcon()
        renderer = QSvgRenderer(QByteArray(svg(name, farbe).encode()))
        for faktor in (1, 2):                               # scharf auch bei 150/200 % Windows-Skalierung
            bild = QPixmap(GROESSE * faktor, GROESSE * faktor)
            bild.fill(Qt.transparent)
            p = QPainter(bild)
            renderer.render(p, QRectF(0, 0, bild.width(), bild.height()))
            p.end()
            bild.setDevicePixelRatio(faktor)
            icon.addPixmap(bild)
        _cache[schl] = icon
    return _cache[schl]


def menue_symbol(text):
    """Symbol-ID eines Menüpunkts nach seinem Text ('' = keins oder bewusste Ausnahme)."""
    return symbol_katalog.MENUE_SYMBOL.get(symbol_katalog.schluessel(text), "")


def _setzen(ziel, name, weiss=False):
    farbe = WEISS if weiss else stil.umsetzen(stil.TEXT)
    ziel.setIcon(symbol(name, farbe))
    ziel.setProperty("_sym", f"{name}|{farbe}")


def _auffrischen(ziel, weiss=False):
    """Von uns gesetztes Symbol nach einem Themewechsel in der neuen Farbe zeichnen."""
    alt = ziel.property("_sym")
    if not alt:
        return
    name, farbe = str(alt).split("|", 1)
    neu = WEISS if weiss else stil.umsetzen(stil.TEXT)
    if farbe != neu and name in PFADE:
        _setzen(ziel, name, weiss)


def aktion_versehen(a):
    """Symbol an eine QAction: Eigenschaft "symbol" (Aktions-ID-Zuordnung) vor dem Text; Umschalter (Häkchen) und
    Trenner ohne Symbol; vorhandene fremde Symbole bleiben."""
    if a.isSeparator() or a.isCheckable():
        return
    if a.property("_sym"):
        _auffrischen(a)
        return
    if not a.icon().isNull():
        return
    name = a.property("symbol") or menue_symbol(a.text())
    if name and name in PFADE:
        _setzen(a, name)


def menue_versehen(m):
    for a in m.actions():
        aktion_versehen(a)


def _ohne_symbole(b, bis):
    """True, wenn b in einer Leiste mit fester Breitenvorgabe sitzt (Property „symbole_aus“, z. B. Aktionsleiste der
    Anfrageverwaltung: passt bei 125 % auf 1.366 px); dort setzt versehen() keine zusätzlichen Symbole."""
    w = b
    while w is not None and w is not bis:
        if w.property("symbole_aus"):
            return True
        w = w.parentWidget()
    return False


def versehen(widget, alle_knoepfe=False, nur_auffrischen=False):
    """Allen Knöpfen und Menüpunkten unter widget ihr Symbol geben (bestehende bleiben, eigene folgen dem Theme).
    Knöpfe bekommen ihr Symbol aus KNOPF_SYMBOL; alle_knoepfe=True (Seiten ohne knappe Knopfleiste) auch nach dem
    Menütext. Umschaltknöpfe (Filter, Ansichten) bleiben ohne. nur_auffrischen: nur die Farbe gesetzter Symbole."""
    for b in widget.findChildren(QAbstractButton):
        weiss = b.objectName() == "primaer"
        if b.property("_sym"):
            _auffrischen(b, weiss)
            continue
        if nur_auffrischen or not b.icon().isNull() or _ohne_symbole(b, widget):
            continue
        name = b.property("symbol") or KNOPF_SYMBOL.get(b.text().replace("&", ""))
        zeichen = symbol_katalog.ZEICHEN_KNOPF.get(b.text().strip()) if alle_knoepfe and b.toolTip() else None
        if zeichen:
            _setzen(b, zeichen, weiss)
            b.setText("")
            continue
        if not name:
            schl = symbol_katalog.schluessel(b.text())
            name = KNOPF_SYMBOL.get(schl) or KNOPF_SYMBOL.get(schl + " …")
            if not name and alle_knoepfe and schl and not b.isCheckable():
                name = symbol_katalog.MENUE_SYMBOL.get(schl, "")
        if name and name in PFADE:
            _setzen(b, name, weiss)
            b.setIconSize(QSize(GROESSE, GROESSE))
    for m in widget.findChildren(QMenu):
        if nur_auffrischen:
            for a in m.actions():
                _auffrischen(a)
        else:
            menue_versehen(m)


class _MenueWache(QObject):
    """Versieht jedes Menü kurz vor dem Zeigen (Kontextmenüs, dynamisch gefüllte Menüs, Knopfmenüs)."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, QMenu):
            try:
                menue_versehen(obj)
            except RuntimeError:            # Menü schon gelöscht
                pass
        return False


_wache = None


def einrichten(app):
    """Menü-Wache einmal an der Anwendung anmelden (Hauptfenster); weitere Aufrufe tun nichts."""
    global _wache
    if _wache is None and app is not None:
        _wache = _MenueWache(app)
        app.installEventFilter(_wache)
    return _wache
