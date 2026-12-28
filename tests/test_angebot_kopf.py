"""Angebotsfenster „Klar“ (UI/UX Next Level Phase 3, Freigabe Patrick 26.11.2026, Variante A mit F4).

A1 Kopfband: Nummer, Kunde, Stand und Verkaufspreis; der Preis ist derselbe Text wie in der Übersicht (nichts neu
   gerechnet); Marge als Chip mit Ampel der Preisleiter;
A2 rechte Übersicht ist ab Werk aus (F4), der Knopf „Übersicht“ im Kopfband blendet sie ein und merkt es;
A3 Kalkulation: Kennzahl „Verkaufspreis netto“ = Verkaufspreis des Preisaufbaus, Balken nur aus Gruppen mit Betrag;
A4 Hilfen stand_chip, marge_chip, gruppen ohne Qt-Fenster.
Aufruf: python tests/test_angebot_kopf.py (mit PostgreSQL wie die übrigen Fenster-Tests)
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication([])
app.setStyle("Fusion")
for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.No))
from rohrlaser import angebot_fenster, angebot_kopfband, design, kalk_kopf, preisleiter, rechnen, stil  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

fehler = []


def pruefe(bedingung, text):
    print(("OK    " if bedingung else "FEHLER") + "  " + text)
    if not bedingung:
        fehler.append(text)


# ---------------------------------------------------------------- A4 Hilfen
pruefe(angebot_kopfband.stand_chip("aktuell") == ("Optimiert", "ok")
       and angebot_kopfband.stand_chip("noch nicht optimiert")[1] == "warnung"
       and angebot_kopfband.stand_chip("veraltet") == ("Veraltet", "fehler"), "A4 Stand als Chip")
pruefe(angebot_kopfband.marge_chip(None) == ("Marge –", "neutral")
       and angebot_kopfband.marge_chip(dict(marge=0.182, stufe=preisleiter.GUT)) == ("Marge 18,2 %", "ok")
       and angebot_kopfband.marge_chip(dict(marge=0.05, stufe=preisleiter.KRITISCH))[1] == "fehler",
       "A4 Marge als Chip mit Ampel")
leer = [(n, 0.0, "") for _, n, _ in rechnen.KOSTENARTEN]
pruefe(kalk_kopf.balken_teile(leer) == [] and len(kalk_kopf.gruppen(leer)) == len(rechnen.KOSTEN_GRUPPEN),
       "A4 ohne Kosten kein Balkenteil")
_w = dict(material=100.0, laser_schneiden=50.0, herstell=150.0, programmierung=10.0, pauschalen=5.0,
          zukauf_einstand=20.0, selbst=185.0, gewinn=-15.0, verkauf=170.0)
_kk = kalk_kopf.KalkKopf().setzen([(n, _w.get(n, 0.0), "") for _, n, _ in rechnen.KOSTENARTEN],
                                  dict(marge=0.125, stufe=preisleiter.GUT))
pruefe([_kk.kacheln[k].wert.text() for k in ("herstell", "gemein", "selbst", "verkauf", "gewinn", "marge")]
       == ["150,00 €", "35,00 €", "185,00 €", "170,00 €", "-15,00 €", "12,5 %"], "A5 Kacheln: Herstell + Gemein = Selbst")
pruefe(_kk.kacheln["gewinn"].wert.property("vorzeichen") == "minus"
       and _kk.kacheln["marge"].wert.property("vorzeichen") == "plus"
       and _kk.kacheln["marge"].unter.text() == f"vom Warenwert · {preisleiter.GUT}", "A5 Vorzeichen und Marge-Zeile")
pruefe('QLabel#kennzahl_gross[vorzeichen="plus"]' in stil.STIL, "A5 Vorzeichenfarbe schlägt die Kachelschrift")
_al = angebot_fenster.AngeboteListe(angebot_fenster.AngeboteSeite.SPALTEN,
                                    [dict(nummer="A-1", vk_netto=100.0, gewinn=12.0), dict(nummer="A-2", gewinn=-3.0),
                                     dict(nummer="A-3", vk_netto=50.0, gewinn=8.0, fremd=True)])
_sp = {t: i for i, (t, *_rest) in enumerate(_al.spalten)}
_fg = lambda r, t: _al.data(_al.index(r, _sp[t]), Qt.ItemDataRole.ForegroundRole)
pruefe(_fg(0, "Verkaufspreis netto [€]").color() == stil.farbe(design.VK_TEXT)
       and _fg(0, "Gewinn [%]").color() == stil.farbe(design.PLUS_TEXT)
       and _fg(1, "Gewinn [%]").color() == stil.farbe(design.MINUS_TEXT) and _fg(1, "Verkaufspreis netto [€]") is None
       and _fg(2, "Verkaufspreis netto [€]").color() == stil.farbe(angebot_fenster.FREMD_FARBE),
       "A6 Angebotsliste: Verkaufspreis grün, Gewinn mit Vorzeichen, fremde Angebote bleiben grau")

# ---------------------------------------------------------------- Angebot öffnen
angebot_fenster.AngebotSeite.CHECK_SOFORT = False
stil.anwenden(app, "hell")
db = Datenbank(Path(tempfile.mkdtemp()) / "x.db")
a = db.angebot_neu(dict(kunde="Kopfband GmbH", kundennr="K-4711", maschine="T11", stange=6000))
for i, profil in enumerate(("RR 42,4x2,0", "QR 40x40x3", "RE 60x40x3")):
    db.position_neu(a, dict(pos=10 * (i + 1), artikel=f"K-{i}", bezeichnung=f"Teil {i}", profil_id=profil,
                            werkstoff_id="S235-10219", laenge=400.0 + 100 * i, stueck=10, schneidweg=500.0,
                            einstiche=4))
f = Hauptfenster(db, stumm=True)
f.resize(1366, 728)
f.show()
s = f.angebot_oeffnen(a)
QTest.qWait(300)
s.optimieren()
QTest.qWait(500)
band = s.kopfband

# ---------------------------------------------------------------- A1 Kopfband
vk = s.uebersicht_bereich.preis["verkauf"].text()
pruefe(band.isVisible() and band.vk.text() == vk and vk.endswith("€"), f"A1 Kopfband zeigt Verkaufspreis {vk}")
pruefe("Kopfband GmbH" in band.unter.text() and "K-4711" in band.unter.text(), "A1 Kunde und Kundennummer")
pruefe(band.stand.text().strip().endswith("Optimiert"), f"A1 Stand nach Optimierung „{band.stand.text()}“")
pruefe("Marge" in band.marge.text(), f"A1 Marge-Chip „{band.marge.text()}“")
pruefe(s.pdf_knopf.parent() is not None and band.isAncestorOf(s.pdf_knopf), "A1 Angebot (PDF) steht im Kopfband")

# ---------------------------------------------------------------- A2 Übersicht ab Werk aus
pruefe(not s.uebersicht_rahmen.isVisible() and not s.uebersicht_streifen.isVisible()
       and not band.uebersicht.isChecked(), "A2 Übersicht rechts ab Werk aus, kein Streifen")
band.uebersicht.click()
QTest.qWait(50)
pruefe(s.uebersicht_rahmen.isVisible() and s.uebersicht_knopf.isChecked()
       and db.einstellung(angebot_fenster.UEBERSICHT_EINSTELLUNG) is True, "A2 Knopf Übersicht blendet ein, gemerkt")
band.uebersicht.click()
QTest.qWait(50)
pruefe(not s.uebersicht_rahmen.isVisible()
       and db.einstellung(angebot_fenster.UEBERSICHT_EINSTELLUNG) is False, "A2 und wieder aus")

# ---------------------------------------------------------------- A3 Kalkulation
kk = s.kalk_kopf
verkauf = kk.kacheln["verkauf"]
werte = [w.text() for w in verkauf.findChildren(type(band.vk))]
pruefe(any(w == vk for w in werte), f"A3 Kachel Verkaufspreis netto = {vk} ({werte})")
pruefe(verkauf.objectName() == "kennzahl_vk" and list(kk.kacheln) == [k for k, _, _ in kalk_kopf.KACHELN]
       == ["herstell", "gemein", "selbst", "verkauf", "gewinn", "marge"], "A3 Kacheln nach Entwurf 4, Verkaufspreis grün")
pruefe(kk.kacheln["marge"].wert.property("vorzeichen") in ("plus", "minus", "")
       and kk.kacheln["gewinn"].wert.property("vorzeichen") in ("plus", "minus"), "A3 Gewinn und Marge mit Vorzeichenfarbe")
pruefe(len(kk.balken.teile) >= 2 and all(b > 0 for _, b in kk.balken.teile),
       f"A3 Preisbalken mit {len(kk.balken.teile)} Teilen")
kk.balken.grab()             # Zeichnen ohne Fehler

# ---------------------------------------------------------------- A7 Preisaufbau aufklappbar, 3D-Bild im Detailpanel
pa = s.preisaufbau
pruefe(not pa.offen() and not s.summen.isVisibleTo(s) and "Verkaufspreis" in s.summen.text(),
       "A7 Preisaufbau im Detail ab Werk zugeklappt, Inhalt unverändert")
pa.knopf.click()
QTest.qWait(30)
pruefe(pa.offen() and db.einstellung(angebot_fenster.PREISAUFBAU_EINSTELLUNG) is True, "A7 aufgeklappt und gemerkt")
pa.knopf.click()
bild = s._detail_bild(s.pos_modell.daten[0], 0)
pruefe(bild is not None and not bild.isNull() and s._detail_bild(s.pos_modell.daten[0], 0) is bild,
       "A7 3D-Vorschau der Position aus den Eingaben, gemerkt")
d = s.pos_detail
d.lage_setzen(True)
d.bild_setzen(bild)
d.resize(d.width(), d.layout().minimumSize().height() + 200)
d._bild_pruefen()           # verdeckt kommt kein resizeEvent
pruefe(d.bild.isVisibleTo(d), "A7 Bild im Detailpanel rechts sichtbar, wenn Platz ist")
d.bild.hide()
d.layout().invalidate()
d.resize(d.width(), d.layout().minimumSize().height() + 20)
d._bild_pruefen()
pruefe(not d.bild.isVisibleTo(d), "A7 ohne Platz kein Bild (Detailpanel wird nicht höher)")
d.lage_setzen(False)
pruefe(not d.bild.isVisibleTo(d), "A7 unter der Liste ohne Bild")

f.close()
print(f"\n{len(fehler)} Fehler." if fehler else "\nAlles in Ordnung.")
sys.exit(1 if fehler else 0)
