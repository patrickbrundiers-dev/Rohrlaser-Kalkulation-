"""UI 3.0, Paket U4 (Plan „Oberfläche weiter modernisieren“, Freigabe Patrick 16.12.2026): Angebot.

K1 Kopfstreifen dreispaltig: Mitte „Termine“ mit Datum, Gültigkeit, Lieferzeit, Bearbeiter, Anfrage; verschicktes
   Angebot rot, wenn abgelaufen, gelb kurz davor; links steht die Gültigkeit nicht mehr doppelt;
K2 Summenzeile fest unter der Positionsliste: Positionen, Teile, Gewicht, Verkaufspreis = Text im Kopfband;
K3 Rechenweg im Detailbereich aufklappbar: Bausteine ergeben genau den Verkaufspreis je Teil der Kalkulation;
K4 Ausgabe-Bereich: dieselben Einträge wie das Menü „Ausgaben“ (ohne sich selbst), Vorschau je Eintrag,
   „Ausführen“ löst genau die Menü-Aktion aus, gesperrte Einträge nicht;
K5 nichts gerechnet: Verkaufspreis vor und nach Öffnen von Rechenweg und Ausgabe-Bereich gleich.
Aufruf: python tests/test_angebot_u4.py (mit PostgreSQL wie die übrigen Fenster-Tests). Nur erfundene Testdaten.
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication([])
app.setStyle("Fusion")
for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.No))
from rohrlaser import angebot_ausgabebereich as ab, angebot_fenster, angebot_kopfband as kb, positions_detail, stil  # noqa: E402,E501
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

fehler = []


def pruefe(bedingung, text):
    print(("OK    " if bedingung else "FEHLER") + "  " + text)
    if not bedingung:
        fehler.append(text)


# ---------------------------------------------------------------- K1 Hilfen ohne Fenster
heute = datetime.date(2026, 12, 16)
kopf = dict(datum="2026-12-01", lieferzeit_art="Arbeitstage", lieferzeit_wert="10", bearbeiter="AB",
            kundenreferenz="R-77")
o, u, st = kb.termine(kopf, datetime.date(2027, 1, 15), "Entwurf", heute)
pruefe(o == "vom 01.12.2026 · gültig bis 15.01.2027" and st == "neutral", f"K1 Zeile 1 „{o}“")
pruefe(u == "Lieferzeit ca. 10 Arbeitstage · Bearbeiter AB · Ihre Anfrage R-77", f"K1 Zeile 2 „{u}“")
pruefe(kb.termine(kopf, datetime.date(2026, 12, 10), "Verschickt", heute)[2] == "fehler"
       and "abgelaufen" in kb.termine(kopf, datetime.date(2026, 12, 10), "Verschickt", heute)[0],
       "K1 verschickt und abgelaufen: rot")
pruefe(kb.termine(kopf, datetime.date(2026, 12, 20), "Verschickt", heute)[2] == "warnung"
       and "noch 4 Tage" in kb.termine(kopf, datetime.date(2026, 12, 20), "Verschickt", heute)[0],
       "K1 verschickt, läuft in 4 Tagen ab: gelb")
pruefe(kb.termine(kopf, datetime.date(2026, 12, 10), "Entwurf", heute)[2] == "neutral",
       "K1 Entwurf läuft nicht ab (wie angebot_fenster.abgelaufen)")
pruefe(kb.termine({}, None)[:2] == ("Ohne Datum", "Lieferzeit wie Bedingungen"), "K1 leerer Kopf")
pruefe(kb.termine(dict(projekt="Halle 3"), None)[1] == "Projekt Halle 3", "K1 Projekt ohne Anfrage")
pruefe("gültig" not in kb.unterzeile(dict(kunde="X"), datetime.date(2027, 1, 1)), "K1 links keine Gültigkeit mehr")
pruefe(kb.lieferzeit_kurz(dict(lieferzeit_art="Kalenderwoche", lieferzeit_wert="3/2027")) == "KW 3/2027",
       "K1 Lieferzeit Kalenderwoche kurz")

# ---------------------------------------------------------------- K2/K3 Hilfen
pos = [dict(stueck=10), dict(stueck=5, aktiv="nein"), dict(stueck=2)]
aktiv = lambda p: p.get("aktiv") != "nein"          # noqa: E731
pruefe(kb.summenzeile(pos, aktiv, [dict(gewicht=1.5), {}, dict(gewicht=2.0)], 123.4)
       == "Summe: 2 Positionen · 12 Teile · 19,0 kg · Verkaufspreis 123,40 € netto", "K2 Summenzeile mit Gewicht")
pruefe(kb.summenzeile(pos, aktiv, [dict(gewicht=1.5), {}, {}], "wird berechnet …")
       == "Summe: 2 Positionen · 12 Teile · Verkaufspreis wird berechnet …", "K2 ohne vollständiges Gewicht")
bs = [dict(baustein="Material", kosten=4.0, eur=5.0), dict(baustein="Übriges (Programmierung)", kosten=4.0, eur=5.0)]
z = positions_detail.rechenweg_zeilen(bs)
pruefe([t.strip() for t, _, _ in z] == ["Material", "Übriges", "= Summe Kosten", "× Zuschläge und Gewinn",
                                        "= Verkauf je Teil"] and z[-1][1] == "10,00 €" and z[3][1] == "1,250",
       f"K3 Rechenweg-Zeilen {z}")

# ---------------------------------------------------------------- Angebot öffnen
angebot_fenster.AngebotSeite.CHECK_SOFORT = False
stil.anwenden(app, "Hell")
db = Datenbank(Path(tempfile.mkdtemp()) / "x.db")
a = db.angebot_neu(dict(kunde="U4 Test GmbH", kundennr="K-1", maschine="T11", stange=6000, bearbeiter="AB",
                        lieferzeit_art="Wochen", lieferzeit_wert="3", kundenreferenz="R-77"))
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
vk = band.vk.text()

pruefe(band.termin.isVisible() and "gültig bis" in band.termin.text() and "Lieferzeit ca. 3 Wochen"
       in band.termin_unter.text() and "Bearbeiter AB" in band.termin_unter.text(),
       f"K1 Kopfband Mitte „{band.termin.text()}“ / „{band.termin_unter.text()}“")
pruefe(band.width() <= s.width() and band.termin.x() > band.unter.x(), "K1 Mitte steht zwischen Kunde und Preis")
# L5-Nachtrag 17.12.2026: die Zeile Kunde · Kd.-Nr. · Maschine kürzt mit „…“ (ganzer Text im Tooltip) und hält
# das Band schmal; vorher setzte ihr volle Länge die Mindestbreite (CI-Schrift: Fenster 1047 statt 1024 px)
from rohrlaser.angebot_kopfband import Kopfband  # noqa: E402
kurz, lang = Kopfband(), Kopfband()
kurz.setzen(dict(nummer="A-1", kunde="AB", kundennr="1"))
lang.setzen(dict(nummer="A-1", kunde="Sehr lange Kundenbezeichnung Metallbau & Stahlhandel (erfunden) " * 3,
                 kundennr="1234567890"))
pruefe(lang.minimumSizeHint().width() == kurz.minimumSizeHint().width()
       and "Stahlhandel" in lang.unter.toolTip() + lang.unter.text(),
       f"K1 langer Kundenname verbreitert das Band nicht ({kurz.minimumSizeHint().width()} / "
       f"{lang.minimumSizeHint().width()} px)")
pruefe(s.pos_summe.isVisible() and s.pos_summe.text().endswith(f"Verkaufspreis {vk[:-2]} € netto")
       and "30 Teile" in s.pos_summe.text(), f"K2 Summenzeile „{s.pos_summe.text()}“ passt zum Kopfband {vk}")
# vorher in Kennzahlschrift etwa doppelt so breit wie der Preis -> Fenster bei 1024 px breiter (CI 17.12.2026)
breit_preis = band.vk.minimumSizeHint().width()
band.vk_setzen("wird berechnet …")
QTest.qWait(20)
breit_rechnet = band.vk.minimumSizeHint().width()
pruefe(breit_rechnet <= breit_preis + 10 and band.vk.objectName() == "nebentext",
       f"K1 „wird berechnet …“ klein, kaum breiter als der Preis ({breit_rechnet} / {breit_preis} px)")
band.vk_setzen(0.0)
band.vk.setText(vk)                 # wieder der berechnete Preis

# K3 Rechenweg
s.pos_ansicht.setCurrentIndex(s.pos_ansicht.model().index(1, 1))
QTest.qWait(100)
d = s.pos_detail
pruefe(d.formel_link.isVisible() and not d.formel.isVisible(), "K3 Rechenweg zu, Link sichtbar")
d.formel_umschalten(True)
QTest.qWait(50)
p = s.positionen[1]
kz = s._kalk_zeile(p)
from rohrlaser import herkunft  # noqa: E402
summe = sum(b["eur"] for b in herkunft.bausteine(kz, p, s.kopf, s.k, s.tabellen))
pruefe(d.formel.isVisible() and abs(summe - kz["preis_teil"]) < 1e-6
       and positions_detail._z(kz["preis_teil"]) + " €" in d.formel.text(),
       f"K3 aufgeklappt, Summe {summe:.4f} = Preis je Teil {kz['preis_teil']:.4f}")
s.pos_ansicht.setCurrentIndex(s.pos_ansicht.model().index(2, 1))
QTest.qWait(50)
pruefe(d.formel.isVisible(), "K3 bleibt beim Positionswechsel aufgeklappt")
d.formel_umschalten(False)
pruefe(not d.formel.isVisible(), "K3 zuklappen")

# K4 Ausgabe-Bereich
menue = [x for x in s.ausgaben_aktionen() if x.text() and x is not s.ausgabe_bereich_aktion and x.menu() is None]
menue += [y for x in s.ausgaben_aktionen() if x.menu() is not None for y in x.menu().actions() if y.text()]
bereich = s.ausgabe_bereich(zeigen=False)
pruefe(set(map(id, bereich.aktionen)) == set(map(id, (x for x in menue if x.isVisible()))),
       f"K4 {len(bereich.aktionen)} Einträge = Menü „Ausgaben“")
ohne = [ab.name(x) for x in bereich.aktionen if ab.name(x) not in ab.VORSCHAU]
pruefe(not ohne, f"K4 Vorschau für jeden Eintrag (fehlt: {ohne})")
ausgeloest = []
ziel = next(x for x in bereich.aktionen if ab.name(x) == "Preisleiter")
ziel.triggered.connect(lambda *_: ausgeloest.append("preisleiter"))
s.preisleiter = lambda *a, **k: ausgeloest.append("methode")
for i in range(bereich.baum.topLevelItemCount()):
    g = bereich.baum.topLevelItem(i)
    for j in range(g.childCount()):
        if bereich.aktionen[g.child(j).data(0, 0x0100)] is ziel:
            bereich.baum.setCurrentItem(g.child(j))
pruefe("Marge" in bereich.vorschau.text() and bereich.ausfuehren_knopf.isEnabled(), "K4 Vorschau Preisleiter")
bereich.ausfuehren_knopf.click()
pruefe(sorted(ausgeloest) == ["methode", "preisleiter"], f"K4 Ausführen löst die Menü-Aktion aus {ausgeloest}")
gesperrt = next((x for x in bereich.aktionen if not x.isEnabled()), None)
if gesperrt is not None:
    b2 = s.ausgabe_bereich(zeigen=False)
    b2.aktionen = [gesperrt]
    b2.baum.currentItem().setData(0, 0x0100, 0)
    b2._zeigen()
    pruefe(not b2.ausfuehren_knopf.isEnabled() and b2.ausfuehren() is None, "K4 gesperrter Eintrag startet nicht")
pruefe(s.weitere.menu().actions()[1] is s.ausgabe_bereich_aktion, "K4 Eintrag oben im Menü „Ausgaben“")

# K5 nichts gerechnet
pruefe(band.vk.text() == vk, f"K5 Verkaufspreis unverändert {vk}")

f.close()
print(f"\n{len(fehler)} Fehler." if fehler else "\nAlles in Ordnung.")
sys.exit(1 if fehler else 0)
