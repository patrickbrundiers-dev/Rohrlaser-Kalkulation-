"""Bildschirmfotos aller Fenster des STEP-Imports (Masterplan STEP-Import-Dialog, Paket S0, 16.12.2026).

Misst feste Prüf-STEPs aus tests/ und fotografiert Importmodus, Übersicht vor dem Messen, Prüfdialog (5 Dateien bzw.
Baugruppe mit 48 Teilen, je ohne und mit gewähltem Teil), Importanalyse, Zukaufteile, Klassifizierung und die
Schnellimport-Übersicht in der Fenstergröße, die das Programm bei 1366 × 768 wählt (1350 × 720). Grundlage für die
Vorher/Nachher-Bilder der Pakete S2-S9.

Aufruf (mit PostgreSQL-Prüfserver): werkzeuge/testumgebung.sh test werkzeuge/step_import_fotos.py AUSGABEORDNER [Hell|Dunkel]
"""
import os
import sys
import tempfile
import time
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "programm" / "step_messung"))
sys.path.insert(0, str(REPO / "programm"))
sys.path.insert(0, str(REPO / "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import step_messen
from PySide6.QtWidgets import QApplication, QMessageBox
import feste_zeiten
from rohrlaser import step, stil
from rohrlaser.datenbank import Datenbank
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "step_import_fotos")
OUT.mkdir(parents=True, exist_ok=True)
tmp = Path(tempfile.mkdtemp())
thema = sys.argv[2] if len(sys.argv) > 2 else "Hell"
app = QApplication.instance() or QApplication([])
stil.anwenden(app, thema)
db = Datenbank(tmp / "rohrlaser.db"); feste_zeiten.setzen(db); k = db.kontext()

def messen(p):
    netze = Path(tempfile.mkdtemp(dir=tmp))
    t = time.perf_counter()
    mw = [dict(zip(step_messen.SPALTEN, z)) for z in step_messen.zeilen(p, netze)]
    print("gemessen", p.name, len(mw), round(time.perf_counter() - t, 1), "s", flush=True)
    return step.lade_netze(mw, netze)

def foto(w, name, b=1350, h=720):
    w.resize(b, h); w.show(); app.processEvents(); time.sleep(0.3); app.processEvents()
    w.grab().save(str(OUT / f"{thema}_{name}.png")); print("Foto", name, w.size().width(), w.size().height(), flush=True)

T = REPO / "tests"
einzel = []
for f in ["step_rp/RP03_0142-34_Gehrung45_L600.step", "step_rp/RP04_0106-35_2xD8_L700.step",
          "step_anbau/A02_RE60x40x3_Bolzen.step", "step_regression/R08_Rahmen_4xRE80x40x3_Gehrung.step",
          "step_satz/T08_Gestell_Baugruppe.step"]:
    einzel += messen(T / f)
bg = messen(T / "step_importengine/I05_Baugruppe_48Teile.step")

from rohrlaser.step_dialog import StepPruefDialog, ZukaufteileDialog
from rohrlaser import importprofil, normteil_abgleich
for name, mw in (("pruef_mehrere", einzel), ("pruef_baugruppe48", bg)):
    mw = [dict(m) for m in mw]
    try:
        importprofil.anwenden(mw, None, {}, normteil_abgleich.katalog_laden(db))
    except Exception as e:
        print("importprofil", e)
    d = StepPruefDialog(None, mw, k, "S235-10219", 1, [], kunden=db.zeilen("kunden") or [dict(kundennr="10001", name="Muster GmbH")], kundennr=None, referenz="",
                        hinweis=["Werkstoff S235 (aus „S235JR“)", "Lieferzeit 3 Wochen"], step_kopieren=False)
    foto(d, name)
    d.resize(1350, 720)
    if d.baum.topLevelItemCount():
        d.baum.setCurrentItem(d.baum.topLevelItem(0).child(0) or d.baum.topLevelItem(0))
    foto(d, name + "_auswahl")
    if name == "pruef_mehrere" and len(getattr(d, "zeilen", ())) >= 3:     # S5: Mehrfachauswahl (Auswahlleiste)
        for z in d.zeilen[:3]:
            z.it.setSelected(True)
        foto(d, name + "_mehrfach")
    if name == "pruef_baugruppe48":
        try:
            from rohrlaser.importanalyse_dialog import ImportanalyseDialog
            a = ImportanalyseDialog(d, [m for m in d.messwerte if not m.get("_knick_von")], d.ampel_zahlen())
            foto(a, "importanalyse", 1200, 700)
        except Exception as e:
            print("analyse", repr(e))
        try:
            z = ZukaufteileDialog(d); foto(z, "zukaufteile", 1200, 700)
        except Exception as e:
            print("zukauf", repr(e))
        try:
            from rohrlaser.klassifizierung_dialog import KlassifizierungDialog
            m = d.messwerte[0]
            kd = KlassifizierungDialog(d, m, str(m.get("artikel") or m.get("bauteil") or ""), setzen=lambda *a, **kw: None)
            foto(kd, "klassifizierung", 700, 500)
        except Exception as e:
            print("klass", repr(e))
    d.close()
from rohrlaser.schnellimport_dialog import ModusDialog, UebersichtDialog
md = ModusDialog(None, 6); md.adjustSize(); foto(md, "modus", md.width(), md.height())
try:
    u = UebersichtDialog(None, [dict(m) for m in einzel], k.profile, 12.3, 1, ["RE 80x40x3"]); foto(u, "schnelluebersicht", 1300, 650)
except Exception as e:
    print("ueb", repr(e))
from rohrlaser import step_vorschau
u = step_vorschau.zusammen([str(T / "step_importengine/I05_Baugruppe_48Teile.step")])
box = QMessageBox(QMessageBox.Information, "STEP-Import: Übersicht vor dem Messen", "\n".join(step_vorschau.zeilen(u)))
box.setInformativeText("Die Zahlen stammen aus dem Text der Datei; genau wird es erst beim Messen.")
box.setStyleSheet("QLabel { min-width: 460px; }")
box.addButton("Messen", QMessageBox.AcceptRole); box.addButton("Abbrechen", QMessageBox.RejectRole)
box.show(); app.processEvents(); box.grab().save(str(OUT / f"{thema}_vorschau.png"))
import inspect  # noqa: E402
if "vorschau" in inspect.signature(ModusDialog).parameters:     # S7: Startfenster mit Moduswahl und Übersicht
    st = ModusDialog(None, 1, vorschau=step_vorschau.zeilen(u)); st.adjustSize(); foto(st, "start", st.width(), st.height())
print("fertig")
