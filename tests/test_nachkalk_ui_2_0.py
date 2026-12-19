"""Nachkalkulation UI 2.0 (11.12.2026): Kopf mit Status, Kennzahlleiste, Unterreiter Übersicht/Material/Fertigung/
Zusatzkosten/Schweißbaugruppen, Aktionen in „Weitere Aktionen“. Nur Oberfläche: die angezeigten Zahlen sind die von
nachkalkulation.vergleich, leere Ist-Werte bleiben leer (nie 0), Eingaben gehen beim Wechsel des Unterreiters nicht
verloren, „Rest wie geplant“ füllt nur leere Werte, „Ist-Werte löschen“ mit Rückgängig.

Aufruf: python tests/test_nachkalk_ui_2_0.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import nachkalkulation as nk  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.stammdaten import zahl_als_text  # noqa: E402


def ok(t):
    print("OK    ", t, flush=True)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
f = Hauptfenster(db, tmp, stumm=True)
s = f.angebot_oeffnen(beispiel_angebot.anlegen(db))
n = s.nachkalk

# ------------------------------------------------------------------ U1 Aufbau und Status ohne Schnittplan
n.neu_laden()
namen = [n.bereiche.tabText(i) for i in range(n.bereiche.count())]
assert namen == ["Übersicht", "Material", "Fertigung", "Zusatzkosten", "Schweißbaugruppen"], namen
assert not n.bereiche.isTabVisible(namen.index("Schweißbaugruppen")), "ohne Baugruppe kein Unterreiter"
assert "Noch nicht optimiert" in n.status_chip.text() and n.stand_band.objectName() == "hinweis_warnung"
ok("U1 Unterreiter, ohne Schnittplan Status 'Noch nicht optimiert' als Warnung")

# ------------------------------------------------------------------ U2 Anzeige = Rechnung
assert s.optimieren()
n.neu_laden()
assert "Soll aktuell" in n.status_chip.text() and n.stand_band.objectName() == "hinweis_info"
v = nk.vergleich(s.kopf, s.positionen, s.ergebnis, s.k, s.tabellen, s.einst, n.ist, kalk=s._rechnung())
assert n.vergleich.zeilen == v["zeilen"] + [v["summe"], v["erloes"], v["db"]]
assert n.leiste.werte["db_soll"].text() == f"{zahl_als_text(v['db']['soll'], 2)} €"
assert n.leiste.werte["herstell"].text() == f"{zahl_als_text(v['herstell'], 2)} €"
assert n.erfasst_chip.text().endswith(f"0 von {len(v['zeilen'])} Kostenarten erfasst"), n.erfasst_chip.text()
assert all(w.text() == "" for w in n.felder.values()), "leer bleibt leer"
ok(f"U2 Vergleich und Kennzahlen = nachkalkulation.vergleich, Felder leer, {n.erfasst_chip.text()}")

# ------------------------------------------------------------------ U3 Felder liegen im richtigen Unterreiter
def reiter_von(w):
    for i in range(n.bereiche.count()):
        if n.bereiche.widget(i).isAncestorOf(w):
            return n.bereiche.tabText(i)


assert reiter_von(n.gruppen) == "Material" and reiter_von(n.stangen_knopf) == "Material"
assert reiter_von(n.vergleich_ansicht) == "Übersicht"
assert {reiter_von(n.felder[x]) for x in ("laser_h", "ruest_min")} == {"Fertigung"}
assert reiter_von(n.teile) == reiter_von(n.csv_knopf) == reiter_von(n.scan_knopf) == "Fertigung"
assert {reiter_von(n.felder[x]) for x in n.felder if x not in ("laser_h", "ruest_min")} == {"Zusatzkosten"}
assert reiter_von(n.bemerkung) == "Zusatzkosten" and reiter_von(n.bg_tabelle) == "Schweißbaugruppen"
ok("U3 Material, Fertigung, Zusatzkosten, Baugruppen: jede Eingabe in ihrem Unterreiter")

# ------------------------------------------------------------------ U4 Eingabe bleibt beim Reiterwechsel
f.show()
n.bereich("Fertigung")
app.processEvents()
feld = n.felder["laser_h"]
feld.setFocus()
feld.setText("0,5")
app.processEvents()
n.bereich("Zusatzkosten")          # Fokus geht weg -> editingFinished speichert
n.felder["fracht"].setFocus()
app.processEvents()
assert db.angebot(s.id)["nachkalkulation"]["laser_h"] == 0.5, db.angebot(s.id)["nachkalkulation"]
assert n.ist.get("zusatz") is None and n.ist.get("sonstiges") is None, "leere Felder bleiben None"
ok("U4 Laserzeit beim Wechsel des Unterreiters gespeichert, leere Felder bleiben None")

# ------------------------------------------------------------------ U5 Rest wie geplant füllt nur leere Felder
anz = n.rest_wie_geplant()
assert anz and db.angebot(s.id)["nachkalkulation"]["laser_h"] == 0.5
v = nk.vergleich(s.kopf, s.positionen, s.ergebnis, s.k, s.tabellen, s.einst, n.ist, kalk=s._rechnung())
assert all(z["erfasst"] == "ja" for z in v["zeilen"])
assert n.erfasst_chip.text().endswith(f"{len(v['zeilen'])} von {len(v['zeilen'])} Kostenarten erfasst")
ok(f"U5 Rest wie geplant: {anz} leere Werte gesetzt, Laserzeit 0,5 h bleibt")

# ------------------------------------------------------------------ U6 Aktionen: Weitere Aktionen, Löschen mit Rückgängig
assert set(n.weitere.aktionen) == {"pdf", "auswertung", "loeschen"}
assert n.weitere.aktionen["loeschen"].property("gefaehrlich")
gesehen = {}
s.rueckgaengig_anbieten, echt = (lambda text: gesehen.setdefault("text", text)), s.rueckgaengig_anbieten
n.weitere.aktionen["loeschen"].trigger()
s.rueckgaengig_anbieten = echt
assert db.angebot(s.id)["nachkalkulation"] is None and "gelöscht" in gesehen["text"]
assert n.geaendert.text() == "noch keine Ist-Werte"
ok("U6 Weitere Aktionen: PDF, Auswertung, Löschen abgesetzt (mit Rückgängig)")

# ------------------------------------------------------------------ U7 veraltetes Soll deutlich
n.setzen({"laser_h": 0.4})
s.positionen[0]["stueck"] = (s.positionen[0].get("stueck") or 1) + 1
n.neu_laden()
assert "Soll veraltet" in n.status_chip.text() and n.stand_band.objectName() == "hinweis_fehler"
assert "VERALTET" in n.stand.text()
ok("U7 Optimierung veraltet: Chip 'Soll veraltet' und Band als Fehler")

# ------------------------------------------------------------------ C1 Fehler am Feld, Eingabe bleibt stehen
from rohrlaser import nachkalk_seite as ns  # noqa: E402

vorher = dict(n.ist)
fe = n.felder["sonstiges"]
fe.setText("abc")
n._feld_geaendert("sonstiges", fe)
assert fe.property("ungueltig") and "keine Zahl" in fe.toolTip() and fe.text() == "abc"
assert n.ist.get("sonstiges") == vorher.get("sonstiges"), "Ungültiges wird nicht gespeichert"
fe.setText("12,5")
n._feld_geaendert("sonstiges", fe)
assert not fe.property("ungueltig") and n.ist["sonstiges"] == 12.5
ok("C1 ungültige Eingabe rot markiert, bleibt zum Korrigieren stehen, nichts gespeichert")

# ------------------------------------------------------------------ C2 Knopf ohne Auftrag nennt den Grund, Karten
assert not n.rm_knopf.isEnabled() and "keinen Auftrag" in n.rm_knopf.toolTip()
assert n.reklamation.text() == "keine"
karten = {k.titel.text(): k for k in n.findChildren(type(n.stand_band)) if k.objectName() == "karte"}
assert {"Zeiten der Maschine", "Kosten", "Ausschuss", "Erlös"} <= set(karten), set(karten)
assert karten["Kosten"].isAncestorOf(n.felder["fracht"]) and karten["Erlös"].isAncestorOf(n.bemerkung)
assert karten["Ausschuss"].isAncestorOf(n.felder["ausschuss_stk"])
ok("C2 'Aus Rückmeldungen' nennt den Grund, Felder in Karten Kosten/Ausschuss/Erlös, Reklamationen angezeigt")

# ------------------------------------------------------------------ C3 Baugruppen: Details ein/aus, Soll vor Ist
assert all(n.bg_tabelle.isColumnHidden(c) for c in range(ns.BG_DETAIL_AB, len(ns.BG_SPALTEN)))
assert not any(n.bg_tabelle.isColumnHidden(c) for c in range(ns.BG_DETAIL_AB))
n.bg_details.setChecked(True)
assert not any(n.bg_tabelle.isColumnHidden(c) for c in range(len(ns.BG_SPALTEN)))
n.bg_details.setChecked(False)
assert ns.TEILE_TITEL[ns.TEIL_IST].startswith("Ist") and ns.TEILE_TITEL[ns.TEIL_IST - 1].startswith("Soll")
ok(f"C3 Baugruppen-Details ({len(ns.BG_SPALTEN) - ns.BG_DETAIL_AB} Spalten) nur auf Wunsch, Laufzeit je Teil Soll vor Ist")

# ------------------------------------------------------------------ D1 Vergleich: Quelle, grau, Pfeile, Farben, Sprung
from PySide6.QtCore import Qt  # noqa: E402

s2 = f.angebot_oeffnen(beispiel_angebot.anlegen(db))
assert s2.optimieren()
m = s2.nachkalk
v0 = nk.vergleich(s2.kopf, s2.positionen, s2.ergebnis, s2.k, s2.tabellen, s2.einst, {}, kalk=s2._rechnung())
laser_soll = next(z for z in v0["zeilen"] if z["text"] == "Laserzeit")["soll_menge"]
m.setzen({"laser_h": round(laser_soll * 1.5, 4), "fracht": 50.0})
lst = m.vergleich
zeile = {z["text"]: r for r, z in enumerate(lst.zeilen)}
spalte = {sp[1]: c for c, sp in enumerate(lst.spalten)}


def zelle(text, schl, rolle=Qt.DisplayRole):
    return lst.data(lst.index(zeile[text], spalte[schl]), rolle)


assert zelle("Laserzeit", "quelle") == "eingetragen" and zelle("Material", "quelle") == "nicht erfasst (wie kalk.)"
assert zelle("Einzelkosten", "quelle").startswith("2 von ") and zelle("Deckungsbeitrag (Erlös − Einzelkosten)", "quelle") == "vorläufig"
assert zelle("Laserzeit", "abweichung").startswith("▲ +") and zelle("Laserzeit", "abweichung", Qt.ForegroundRole) is not None
assert zelle("Material", "ist", Qt.FontRole).italic() and zelle("Einzelkosten", "text", Qt.FontRole).bold()
assert zelle("Fracht", "abweichung", Qt.BackgroundRole) is None, "Soll 0: keine Farbe (keine neue Schwelle)"
assert zelle("Deckungsbeitrag (Erlös − Einzelkosten)", "abweichung").startswith("▼ -")
assert m.leiste.werte["abweichung"].text().startswith("▼ -")
assert m.treiber.text().startswith("Größte Abweichungen: ") and "Laserzeit" in m.treiber.text()
assert m._zeile_oeffnen(lst.index(zeile["Laserzeit"], 0)) == "Fertigung" and m.bereiche.tabText(m.bereiche.currentIndex()) == "Fertigung"
assert m._zeile_oeffnen(lst.index(zeile["Fracht"], 0)) == "Zusatzkosten"
# Zahlen der Tabelle unverändert: Soll/Ist/Abweichung als Wert = nachkalkulation.vergleich
v1 = nk.vergleich(s2.kopf, s2.positionen, s2.ergebnis, s2.k, s2.tabellen, s2.einst, m.ist, kalk=s2._rechnung())
assert lst.zeilen == v1["zeilen"] + [v1["summe"], v1["erloes"], v1["db"]]
ok("D1 Vergleich: Quelle, nicht erfasst grau kursiv, ▲/▼ mit Farbe ab 10 %, Summen fett, größte Abweichungen, Sprung")

d = m.auswertung(dialog=lambda d: None)
assert d.tabelle.property("angebot_einheitlich") and d.info.objectName() == "nebentext"
ok("D2 Auswertungsdialog im Designsystem")
print("test_nachkalk_ui_2_0 OK", flush=True)
sys.stdout.flush()
from qt_beenden import beenden  # noqa: E402
beenden()
