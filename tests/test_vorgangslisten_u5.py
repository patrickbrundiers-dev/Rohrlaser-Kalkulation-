"""UI 3.0, Paket U5 (Plan „Oberfläche weiter modernisieren“, Freigabe Patrick 16.12.2026): Vorgangslisten.

L1 Aufträge: seltene Schritte („Position ergänzen …“, „Angebot lösen …“) unter „Weitere Aktionen“; es sind dieselben
   Knopf-Objekte (Rechte und Aktivierung gelten weiter), der Menüeintrag löst den Knopf aus;
L2 Zukauf-Artikel: sichtbar Bearbeiten, EK eintragen, In Angebot übernehmen; Duplizieren, Archivieren, CSV und
   Normteilkatalog unter „Weitere Aktionen“, Text („Wieder aktivieren“) und Aktivierung übernimmt das Menü;
L3 Versand: Sammelaktionen erst ab zwei markierten Aufträgen, mit Zahl und „Auswahl aufheben“.
Aufruf: python tests/test_vorgangslisten_u5.py (mit werkzeuge/mit_pg.py). Nur erfundene Testdaten.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication(sys.argv[:1])
for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.No))

from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

fehler = []


def pruefe(bedingung, text):
    print(("OK    " if bedingung else "FEHLER") + "  " + text)
    if not bedingung:
        fehler.append(text)


def menue_texte(knopf):
    m = knopf.menu()
    m.aboutToShow.emit()
    return {a.text(): a for a in m.actions() if a.text()}


po = Path(tempfile.mkdtemp(prefix="u5_")) / "Rohrlaser-Angebotskalkulation"
(po / "Daten").mkdir(parents=True)
db = Datenbank(po / "Daten" / "rohrlaser.db")
for i in range(3):
    a = db.angebot_neu(dict(kunde=f"Versand {i} (erfunden)", maschine="T11"))
    db.vorgang_setzen(a, "Beauftragt")
f = Hauptfenster(db, po, stumm=True)
f.resize(1366, 728)
f.show()
QApplication.processEvents()

# ---------------------------------------------------------------- L1 Aufträge
au = f.auftraege
w = au.findChild(type(au.knopf["bearbeiten"]), "weitere")
texte = menue_texte(w) if w is not None else {}
pruefe(w is not None and set(texte) == {"Position ergänzen …", "Angebot lösen …"},
       f"L1 Weitere Aktionen der Aufträge: {sorted(texte)}")
pruefe(all(au.knopf[n].isHidden() for n in au.SELTEN)
       and not au.knopf["bearbeiten"].isHidden() and not au.knopf["uebernehmen"].isHidden(),
       "L1 seltene Knöpfe ausgeblendet, Haupt- und Tagesknöpfe sichtbar")
geklickt = []
au.knopf["loesen"].clicked.disconnect()          # kein echter Dialog im Test, nur prüfen, dass er ausgelöst wird
au.knopf["loesen"].clicked.connect(lambda *_: geklickt.append("loesen"))
au.knopf["loesen"].setEnabled(True)
texte = menue_texte(w)
texte["Angebot lösen …"].trigger()
pruefe(geklickt == ["loesen"], "L1 Menüeintrag löst denselben Knopf aus")
au.knopf["loesen"].setEnabled(False)
texte = menue_texte(w)
pruefe(not texte["Angebot lösen …"].isEnabled(), "L1 Aktivierung des Knopfs gilt im Menü")

# ---------------------------------------------------------------- L2 Zukauf
z = f.zukauf.artikel
texte = menue_texte(z.k_weitere)
pruefe(set(texte) == {z.k_duplizieren.text(), z.k_archiv.text(), "CSV exportieren", "CSV importieren …",
                      "Normteilkatalog …"}, f"L2 Weitere Aktionen im Zukauf: {sorted(texte)}")
pruefe(all(k.isHidden() for k in (z.k_duplizieren, z.k_archiv, z.k_export, z.k_import, z.k_katalog))
       and not any(k.isHidden() for k in (z.k_bearbeiten, z.k_ek, z.k_angebot)), "L2 sichtbar nur die Tagesschritte")
z.k_archiv.setText("Wieder aktivieren")
pruefe("Wieder aktivieren" in menue_texte(z.k_weitere), "L2 Menü übernimmt den aktuellen Knopftext")

# ---------------------------------------------------------------- L3 Versand
v = f.versand
v.neu_laden()
QApplication.processEvents()
n = v.tabelle.rowCount()
v.tabelle.selectRow(0)
QApplication.processEvents()
pruefe(n >= 2 and v.auswahl.isHidden(), f"L3 ein Auftrag markiert: keine Sammelleiste ({n} Zeilen)")
v.tabelle.selectAll()
QApplication.processEvents()
pruefe(not v.auswahl.isHidden() and v.auswahl.text.text() == f"{n} Aufträge ausgewählt"
       and set(v.auswahl.knoepfe) == {"Verladebereit", "Versendet", "Palettenscheine drucken"},
       f"L3 Sammelleiste „{v.auswahl.text.text()}“")
v.tabelle.clearSelection()
QApplication.processEvents()
pruefe(v.auswahl.isHidden(), "L3 Auswahl aufgehoben: Leiste weg")

f.close()
print(f"\n{len(fehler)} Fehler." if fehler else "\nAlles in Ordnung.")
sys.exit(1 if fehler else 0)
