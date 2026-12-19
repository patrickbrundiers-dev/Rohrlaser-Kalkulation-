"""Importbericht als Fenster (Masterplan STEP-Import-Dialog, Paket S9, 18.12.2026).

- B1 Fenster: Kennzahlen, offene Punkte der neuen Positionen, Dateien, Hinweise; Klick springt zur Position
- B2 Zuordnung einer Berichtszeile zur Position (Pos. N am Anfang oder Artikelnummer vor dem Doppelpunkt)
- B3 „Text kopieren“ = bisheriger Berichtstext in der Zwischenablage; Leerzustände ohne offene Punkte/Hinweise
- B4 Meldungsverlauf: bericht = (Titel, Text, zeigen) öffnet das Fenster, (Titel, Text) weiter das Textfenster
- B5 echter STEP-Import im Angebot: „Bericht …“ öffnet das Fenster mit der neuen Position

Aufruf: python tests/test_step_importbericht.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from rohrlaser import einblendung, stil  # noqa: E402
from rohrlaser.step_importbericht import ImportberichtFenster, als_text, zeile_zu_position  # noqa: E402

stil.anwenden(app, "hell")


def ok(text):
    print("OK    ", text)


POS = [dict(pos=10, artikel="A-100"), dict(pos=20, artikel="B-200", bezeichnung="Halter"), dict(pos=30, artikel="C")]
DATEIEN = ["a.step: 2 Körper, 2 Rohre/Profile, Erkennung 2 sicher"]
HINWEISE = ["Pos. 20: Art geändert, alte Position ersetzt", "B-200: Anforderung nicht erfüllt",
            "Messergebnis (JSON): /tmp/x.json"]

assert zeile_zu_position(HINWEISE[0], POS) == 1 and zeile_zu_position(HINWEISE[1], POS) == 1
assert zeile_zu_position("Halter: Hinweis", POS) == 1 and zeile_zu_position(HINWEISE[2], POS) is None
assert zeile_zu_position("Pos. 99: weg", POS) is None and zeile_zu_position("", POS) is None
ok("B2 Berichtszeile → Position über „Pos. N“ oder Artikelnummer/Bezeichnung vor dem Doppelpunkt")

gesprungen = []
STATUS = {0: "OK", 1: "Materialpreis fehlt", 2: ""}
w = ImportberichtFenster(None, "3 Teile übernommen.", DATEIEN, HINWEISE, POS, [0, 1, 2], STATUS.get,
                         gesprungen.append)
w.show()
app.processEvents()
assert w.kopf.titel.text() == "STEP-Import abgeschlossen" and w.kopf.untertitel.text() == "3 Teile übernommen."
k = {key: lab.text() for key, lab in w.kennzahlen.werte.items()}
assert k == {"neu": "3", "dateien": "1", "offen": "1", "hinweise": "3"}, k
assert w.offen == [(1, "Materialpreis fehlt")] and w.offen_liste.count() == 1
assert "Materialpreis fehlt" in w.offen_liste.item(0).text() and "Pos. 20" in w.offen_liste.item(0).text()
w.offen_liste.itemClicked.emit(w.offen_liste.item(0))
w.hinweis_liste.itemClicked.emit(w.hinweis_liste.item(1))
w.hinweis_liste.itemClicked.emit(w.hinweis_liste.item(2))      # ohne Position: kein Sprung
w.datei_liste.itemClicked.emit(w.datei_liste.item(0))
assert gesprungen == [1, 1], gesprungen
assert w.hinweis_liste.item(0).text().startswith("➜ ") and not w.hinweis_liste.item(2).text().startswith("➜")
assert w.datei_karte.isVisibleTo(w) and not w.offen_stapel.ist_leer() and not w.hinweis_stapel.ist_leer()
ok("B1 Fenster: Kennzahlen, offene Punkte nur mit Status ungleich OK, Klick springt zur Position")

w.kopieren()
text = QApplication.clipboard().text()
assert text == als_text("3 Teile übernommen.", DATEIEN, HINWEISE) == w.als_text()
assert text.splitlines() == ["3 Teile übernommen.", ""] + DATEIEN + HINWEISE, text
w.close()
leer = ImportberichtFenster(None, "1 Teil übernommen.", [], [], POS, [0], STATUS.get, None)
assert leer.offen_stapel.ist_leer() and leer.hinweis_stapel.ist_leer() and not leer.datei_karte.isVisibleTo(leer)
assert leer.als_text() == "1 Teil übernommen."
ok("B3 „Text kopieren“ = bisheriger Berichtstext; ohne offene Punkte/Hinweise ein ruhiger Leerhinweis")

aufrufe = []
einblendung.bericht_oeffnen(None, ("T", "x", lambda eltern, t: aufrufe.append(t)), "Meldung")
alt = einblendung.bericht_zeigen
einblendung.bericht_zeigen = lambda *a: aufrufe.append(a)
try:
    einblendung.bericht_oeffnen(None, ("T", "x"), "Meldung 2")
finally:
    einblendung.bericht_zeigen = alt
assert aufrufe == ["Meldung", (None, "T", "Meldung 2", "x")], aufrufe
ok("B4 Meldungsverlauf: mit Fensterfunktion eigenes Fenster, sonst Textfenster wie bisher")

from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

TMP = Path(tempfile.mkdtemp())
db = Datenbank(TMP / "rohrlaser.db")
fenster = Hauptfenster(db, TMP, stumm=True)
aid = db.angebot_neu()
seite = fenster.angebot_oeffnen(aid)
seite.step_importieren([str(HIER / "step_importengine" / "I10_RR40x2_L300_Loch25.step")])
e = next(e for e in fenster.verlauf.eintraege if e[3] and e[3][0] == "STEP-Import")
assert len(e[3]) == 3 and callable(e[3][2]) and e[3][1], e[3]
b = e[3][2](fenster, e[1])
assert isinstance(b, ImportberichtFenster) and b.isVisible()
assert b.kennzahlen.werte["neu"].text() == "1" and b.kennzahlen.werte["dateien"].text() == "1", \
    {k: v.text() for k, v in b.kennzahlen.werte.items()}
assert b.als_text() == "\n".join([e[1], ""] + e[3][1].splitlines()), (b.als_text(), e[3][1])
b.close()
ok("B5 STEP-Import im Angebot: „Bericht …“ öffnet das Fenster mit der neuen Position und demselben Text")
print("\nAlle Prüfungen bestanden.")
