"""Befunde aus dem Oberflächentest auf Patricks Laptop (29.11.2026, 0.9.567):

- L1 Auslastung/Terminrisiko: Aufträge mit Status „Ausgeliefert“/„Abgeschlossen“ zählen nicht mehr mit
  (vorher: Startseite „Terminrisiko: 2 nicht zu halten“ und T11 62 %, obwohl beide Aufträge abgeschlossen waren)
- L2 Marge: Kachel Gewinn zeigt dieselbe Marge vom Warenwert wie Kopfband und Seitenleiste (vorher 18,2 % vom
  Verkaufspreis neben 19,2 % Marge)
- L3 Angebotsliste: Spalte „Status“ heißt „Kalkulation“ (Stand der Kalkulation, nicht der Vorgang)
- L4 Spaltenköpfe: drei- und vierzeilige Titel passen in den Kopf („Laserzeit berechnet je Teil [s]“)
- L5 Einstellungen: Navigation zeigt „Darstellung und Bedienoberfläche“ ganz; Austausch „Alle Mitarbeiter“ ganz;
  Wiedervorlage bricht um statt waagerecht zu blättern; Frachtkosten/Zukaufartikel mit Rand wie die übrigen Seiten;
  Frachtkosten ohne Empfänger-PLZ ohne Versandzone
- L6 Startparameter --step ohne --selbsttest: ohne Fenster, Ergebnis als JSON (--ergebnis)

Aufruf: python tests/test_laptop_test_2911.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QListWidget, QTableView  # noqa: E402
from rohrlaser import auftraege as au, auslastung, einlastung, fracht_seite, spaltenbreite  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.texte_pruefen import abgeschnitten  # noqa: E402


def ok(t):
    print("OK:", t)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
f = Hauptfenster(db, stumm=True)
f.resize(1366, 728)
f.show()
heute = datetime.date(2026, 11, 29)

# ---------------------------------------------------------------- L1 Auslastung ohne abgeschlossene Aufträge
a = db.angebot_neu(dict(kunde="Kunde", skonto=0, stange=6000, maschine="T03", datum=heute.isoformat()))
for i, laenge in enumerate((1000, 1200, 800)):
    db.position_neu(a, dict(pos=10 * (i + 1), artikel=f"T{i}", profil_id="RR 42,4x2,0", werkstoff_id="S235-10219",
                            laenge=laenge, stueck=40, schneidweg=300, einstiche=2))
s = f.angebot_oeffnen(a)
s.optimieren()
s.neu_laden()
f.angebot_schliessen(a)
db.vorgang_setzen(a, "Beauftragt")
db.auftrag_setzen(a, "B-1", (heute - datetime.timedelta(days=10)).isoformat())     # Termin vorbei: Risiko
aus = auslastung.berechnen(db, heute, 4)
assert any(x["id"] == a for xs in aus["auftraege"].values() for x in xs), "beauftragt und offen: zählt mit"
assert einlastung.rechnen(aus)["risiko"][einlastung.UEBER] == 1
uid = au.uebernehmen(db, [a])
assert au.erledigte_angebote(db) == set()
au.status_setzen(db, uid, au.ABGESCHLOSSEN)
assert au.erledigte_angebote(db) == {a}
aus = auslastung.berechnen(db, heute, 4)
assert not any(x["id"] == a for xs in aus["auftraege"].values() for x in xs), aus["auftraege"]
r = einlastung.rechnen(aus)["risiko"]
assert r[einlastung.UEBER] == 0 and r[einlastung.KNAPP] == 0, r
assert sum(aus["bedarf"].values()) == 0, aus["bedarf"]
ok("L1 abgeschlossener Auftrag: keine Auslastung, kein Terminrisiko")
au.status_setzen(db, uid, au.PRODUKTION, bemerkung="Test: wieder offen")
assert au.erledigte_angebote(db) == set()
ok("L1 wieder offen: zählt wieder mit")

# ---------------------------------------------------------------- L2 Marge einheitlich
s = f.angebot_oeffnen(a)
QApplication.processEvents()
b = getattr(s, "_wirtschaft", None)
assert b and b.get("marge") is not None, b
z = f"{100 * b['marge']:.1f}".replace(".", ",")
kachel = s.kalk_kopf.kacheln["marge"]
assert kachel.wert.text() == f"{z} %" and kachel.unter.text().startswith("vom Warenwert"), (kachel.wert.text(), z)
assert f"Marge {z} %" in s.kopfband.marge.text(), s.kopfband.marge.text()
assert "vom Warenwert" in s.kopfband.marge.toolTip()
ok(f"L2 Kachel Marge und Kopfband: Marge {z} % vom Warenwert")

# ---------------------------------------------------------------- L4 Spaltenköpfe hoch genug
s.reiter.setCurrentIndex(next(i for i in range(s.reiter.count()) if "Kalkulation" in s.reiter.tabText(i)))
QApplication.processEvents()
geprueft = 0
for tv in s.findChildren(QTableView):
    if not tv.isVisible() or tv.model() is None:
        continue
    kopf = tv.horizontalHeader()
    for c in range(tv.model().columnCount()):
        if tv.isColumnHidden(c):
            continue
        n = min(4, spaltenbreite.kopf_zeilen(tv, c))
        assert kopf.height() >= spaltenbreite.kopf_hoehe(tv) - 1, (tv.objectName(), kopf.height())
        if n >= 3:
            geprueft += 1
    tv.setColumnWidth(1, 40)          # schmal gezogen: Kopf wächst mit
    spaltenbreite.kopf_hoehe_setzen(tv)
    assert kopf.minimumHeight() >= spaltenbreite.kopf_hoehe(tv)
assert geprueft, "mindestens ein mehrzeiliger Kopf in der Kalkulation"
ok(f"L4 Spaltenköpfe: {geprueft} drei-/vierzeilige Titel passen in den Kopf")
f.angebot_schliessen(a)

# ---------------------------------------------------------------- L3 Angebotsliste: Spalte Kalkulation
liste = f.angebote.modell
c = next(i for i, sp in enumerate(liste.spalten) if sp[0] == "Status")
assert liste.headerData(c, Qt.Horizontal) == "Kalkulation"
assert "Vorgang" in liste.headerData(c, Qt.Horizontal, Qt.ItemDataRole.ToolTipRole)
ok("L3 Angebotsliste: Spalte Kalkulation statt Status, Vorgang bleibt eigene Spalte")

# ---------------------------------------------------------------- L5 Kleinigkeiten
f.reiter.setCurrentWidget(f.bereich)
f.bereich.zeigen(f.bedienmodus_seite)
QApplication.processEvents()
nav = f.bereich.unter
item = nav.items[nav.seiten.index(f.bedienmodus_seite)]


def ganz_lesbar(nav, it, t):
    """Titel passt umgebrochen in die Zeile des Baums (kein „…“)."""
    r = nav.baum.visualItemRect(it)
    noetig = nav.baum.fontMetrics().boundingRect(QRect(0, 0, max(1, r.width() - 12), 10000), Qt.TextWordWrap, t)
    return nav.baum.wordWrap() and noetig.height() <= r.height() + 1


assert ganz_lesbar(nav, item, "Darstellung und Bedienoberfläche"), nav.baum.visualItemRect(item)
assert item.toolTip(0) == "Darstellung und Bedienoberfläche"
ok("L5 Einstellungen: Navigation zeigt den ganzen Seitentitel")

f.reiter.setCurrentWidget(f.austausch)
QApplication.processEvents()
mb = f.austausch.mitarbeiter
assert mb.width() >= mb.fontMetrics().horizontalAdvance("Alle Mitarbeiter") + 20, mb.width()
assert not [x for x in abgeschnitten(mb)], "Alle Mitarbeiter ganz lesbar"
ok("L5 Austausch: Auswahl „Alle Mitarbeiter“ ganz lesbar")

wv = next(w for w in f.findChildren(QListWidget) if w.toolTip().startswith("Angebote zum Nachfassen"))
assert wv.wordWrap() and wv.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
ok("L5 Wiedervorlage bricht um, kein waagerechtes Blättern")

for attr in ("fracht", "zukauf"):
    w = getattr(f, attr)
    assert w.layout().contentsMargins().left() > 0, attr
ok("L5 Frachtkosten und Zukaufartikel: linker Rand wie die übrigen Bereiche")

html = fracht_seite.ergebnis_html(dict(status="fehler", zeilen=[], zone_empfang=dict(text="PLZ fehlt", zone=None),
                                       zone_versand=dict(text="Zone 1 (Absender)", zone=dict(zone_id="Z1"))))
assert "Abgangszone" not in html, html
html = fracht_seite.ergebnis_html(dict(status="ok", zeilen=[], zone_empfang=dict(text="Zone 3", zone=dict(zone_id="Z3")),
                                       zone_versand=dict(text="Zone 1 (Absender)", zone=dict(zone_id="Z1"))))
assert "Abgangszone (Absender)" in html
ok("L5 Frachtkosten: Abgangszone (Absender) erst mit Empfänger-PLZ")

# ---------------------------------------------------------------- L7 Einstellungen (vollständiger Seitendurchlauf)
f.reiter.setCurrentWidget(f.bereich)
nav = f.bereich.unter
nav.ebene_setzen("experte", merken=False)
QApplication.processEvents()
zu_lang = [t for it, t in zip(nav.items, nav.titel) if not it.isHidden() and not ganz_lesbar(nav, it, t)]
assert not zu_lang, zu_lang
assert "Maschinen" not in [nav.baum.topLevelItem(i).text(0) for i in range(nav.baum.topLevelItemCount())]
ok("L7 Navigation: alle Seitentitel ganz lesbar, Gruppe „Maschinen und Schneiden“ statt zweimal „Maschinen“")


def seite(schluessel):
    return next(x for x in nav.seiten if getattr(x, "schluessel", None) == schluessel)


s_mail = seite("e_angebot_mail")
f.bereich.zeigen(s_mail)
QApplication.processEvents()
betreff = s_mail.felder["angebot_mail_betreff"]
assert betreff.width() >= 260, betreff.width()
assert betreff.width() >= min(betreff.maximumWidth(), betreff.fontMetrics().horizontalAdvance(betreff.text()) + 12), \
    (betreff.width(), betreff.text())
ok(f"L7 Textfelder nutzen den Platz (Betreff {betreff.width()} px)")
s_fert = seite("e_fertigung")
f.bereich.zeigen(s_fert)
QApplication.processEvents()
for name in ("produktionsschritte", "fertigung_status"):
    w = s_fert.felder[name]
    zeilen = w.toPlainText().count("\n") + 1
    if zeilen <= 11:
        assert w.height() >= (zeilen + 1) * w.fontMetrics().lineSpacing(), (name, zeilen, w.height())
ok("L7 Fertigung: Listen so hoch wie ihr Inhalt")

f.close()
db.schliessen()

# ---------------------------------------------------------------- L6 --step ohne Fenster
erg = tmp / "step.json"
step = HIER / "step_referenz" / "REF02_QR40x40x2_L1000.step"
p = subprocess.run([sys.executable, "-m", "rohrlaser", "--step", str(step), "--ergebnis", str(erg)],
                   cwd=str(HIER.parent / "programm"), env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
                   capture_output=True, text=True, timeout=600)
d = json.loads(erg.read_text(encoding="utf-8"))
assert p.returncode == 0 and d["ok"], (p.returncode, d.get("fehler"), d.get("verlauf"), p.stderr[-2000:])
assert len(d["positionen"]) == 1 and d["positionen"][0]["profil_id"] == "QR 40x40x2", d["positionen"]
assert abs(d["positionen"][0]["laenge"] - 1000) < 0.5
p = subprocess.run([sys.executable, "-m", "rohrlaser", "--step", str(tmp / "gibt_es_nicht.step"), "--ergebnis",
                    str(erg)], cwd=str(HIER.parent / "programm"), env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
                   capture_output=True, text=True, timeout=300)
d = json.loads(erg.read_text(encoding="utf-8"))
assert p.returncode == 1 and not d["ok"] and "nicht gefunden" in d["fehler"], d
ok("L6 --step ohne --selbsttest: STEP ohne Fenster gemessen, Ergebnis als JSON, fehlende Datei = Rückgabe 1")
print("ALLE TESTS OK")
