"""UI-Masterplan 11.12.2026, Pakete P3 und P5: Startseite „Heute zu tun“ und Vorgangslisten mit Statusfilter und
Detailbereich.

V1 Startseite: Vorgänge als Knöpfe mit Zahl (dieselben Zahlen wie cockpit.pipeline), Klick filtert die Angebotsliste
V2 Angebotsliste: Statusfilter mit Zählern je Vorgang; Klick setzt den Filter, die Auswahlliste wählt den Chip
V3 seltener Filter aus der Auswahlliste: kein Chip gewählt; Wiedervorlage-Chip nur mit Funktion Wiedervorlage
V4 Detailbereich: ohne Auswahl Leerzustand, mit Auswahl Kopf, Vorgang und Preis aus der Listenzeile (keine Rechnung)
V5 Detailbereich nur ab 1.500 px Breite; schmaler zeigt die Tabelle allein
V6 Menü nach Aufgaben: Zusammenarbeit, Daten und Sicherung, Analyse enthalten dieselben Menüpunkte (Kürzel gleich)
Aufruf: python tests/test_ui_vorgangslisten.py (mit werkzeuge/mit_pg.py)
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv[:1])

from rohrlaser import funktionen, kopfleiste  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

fehler = []


def pruefe(bedingung, text):
    print(("OK    " if bedingung else "FEHLER") + "  " + text)
    if not bedingung:
        fehler.append(text)


po = Path(tempfile.mkdtemp(prefix="vorgang_")) / "Rohrlaser-Angebotskalkulation"
(po / "Daten").mkdir(parents=True)
db = Datenbank(po / "Daten" / "rohrlaser.db")
for i, (v, vk) in enumerate((("Entwurf", 640.0), ("Entwurf", 360.0), ("Verschickt", 1250.0), ("Beauftragt", 3480.5),
                             ("Abgelehnt", 990.0))):
    a = db.angebot_neu(dict(kunde=f"Kunde {i} (erfunden)", maschine="T11", kundenreferenz=f"ANF-{i}"))
    if v != "Entwurf":
        db.vorgang_setzen(a, v)
    db.kennzahlen_merken(a, vk, "")
f = Hauptfenster(db, po, stumm=True)
f.resize(1920, 1040)
f.show()
f.reiter.setCurrentWidget(f.start)
f.start.neu_laden()
QApplication.processEvents()

# V1
s = f.start
werte = {v: n for v, n, _ in s.pipeline_werte}
text = s.pipeline_text()
pruefe(all(f"{v}  {n}" in text for v, n in werte.items()) and werte.get("Entwurf") == 2, f"V1 Chips der Startseite ({text})")
s.pipeline_knoepfe["Verschickt"].click()
QApplication.processEvents()
a = f.angebote
pruefe(f.reiter.currentWidget() is a and a.vorgang_filter.currentText() == "Verschickt"
       and a.filter.rowCount() == 1, "V1 Klick zeigt die Angebotsliste mit Filter Verschickt")

# V2
a.vorgang_filter.setCurrentText("Alle Angebote")
QApplication.processEvents()
c = a.status_chips
pruefe(c.knoepfe["Entwurf"].text().endswith("  2") and c.knoepfe["Alle Angebote"].text().endswith("  5")
       and c.knoepfe["Offen (Entwurf, Verschickt)"].text().endswith("  3"), "V2 Zähler je Vorgang")
c.knoepfe["Beauftragt"].click()
QApplication.processEvents()
pruefe(a.vorgang_filter.currentText() == "Beauftragt" and a.filter.rowCount() == 1, "V2 Chip setzt den Filter")
a.vorgang_filter.setCurrentText("Abgelehnt")
QApplication.processEvents()
pruefe(c.gewaehlt() == "Abgelehnt" and c.knoepfe["Abgelehnt"].text().endswith("  1"),
       "V2 Auswahlliste wählt den Chip, Zähler bleiben")

# V3
a.vorgang_filter.setCurrentText("Ersetzt (alte Fassungen)")
QApplication.processEvents()
pruefe(c.gewaehlt() is None, "V3 seltener Filter: kein Chip gewählt")
an = funktionen.an(funktionen.WIEDERVORLAGE)
pruefe(c.knoepfe["Wiedervorlage fällig"].isVisibleTo(a) == an, f"V3 Wiedervorlage-Chip folgt der Funktion ({an})")

# V4
a.vorgang_filter.setCurrentText("Alle Angebote")
f.reiter.setCurrentWidget(a)
QApplication.processEvents()
a.ansicht.clearSelection()
a.ansicht.setCurrentIndex(a.filter.index(-1, -1))
a.detail_zeigen()
pruefe(a.detail.leer.isVisibleTo(a.detail) and not a.detail.kopf.isVisibleTo(a.detail), "V4 ohne Auswahl Leerzustand")
a.ansicht.setCurrentIndex(a.filter.index(0, 0))
QApplication.processEvents()
z = a.modell.zeilen[a.filter.mapToSource(a.filter.index(0, 0)).row()]
pruefe(a.detail.kopf.isVisibleTo(a.detail) and str(z["nummer"]) in a.detail.titel.text()
       and z["kunde"] in a.detail.titel.text(), f"V4 Kopf mit Nummer und Kunde ({a.detail.titel.text()})")

# V5
pruefe(a.liste_detail.detail_sichtbar(), "V5 ab 1.500 px mit Detailbereich")
f.resize(1280, 720)
QTest.qWait(50)
QApplication.processEvents()
pruefe(not a.liste_detail.detail_sichtbar(), "V5 schmal ohne Detailbereich")
f.resize(1920, 1040)
QTest.qWait(50)
QApplication.processEvents()
pruefe(a.liste_detail.detail_sichtbar(), "V5 wieder breit: Detailbereich zurück")

# V6
m = f.kopfleiste.aufbauen()
menues = {x.text(): x.menu() for x in m.actions() if x.menu() is not None}
texte = {n: [x.text() for x in menues[n].actions() if not x.isSeparator()] for n in menues}
pruefe("Mit den Kollegen abgleichen" in texte.get("Zusammenarbeit", [])
       and "Datensicherung erstellen" in texte.get("Daten und Sicherung", [])
       and "Schnellpreis …" in texte.get("Analyse", []) and "Daten exportieren …" in texte.get("Datei", []),
       "V6 Menü nach Aufgaben")
pruefe(f.datei_aktionen["Schnellpreis …"].shortcut().toString() == "Ctrl+Alt+P"
       and kopfleiste.thema("Serververwaltung …") == "Zusammenarbeit", "V6 Kürzel unverändert")

f.close()
db.schliessen() if hasattr(db, "schliessen") else None
if fehler:
    print("FEHLGESCHLAGEN:", fehler)
    sys.exit(1)
print("Alle Vorgangslisten-Prüfungen bestanden.")
