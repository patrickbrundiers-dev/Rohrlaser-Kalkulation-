"""Alternativpositionen in der Oberfläche (C-2026-007 P2/P3, Patrick 05.12.2026).

F1 Rechtsklick → Alternativen: „Alternative erstellen …“ nur bei einer erlaubten Einzelposition, „Alternativen anzeigen
   und vergleichen …“ nur mit Alternativen; Funktion aus = beides unsichtbar (Modulregel)
F2 Fenster „Alternative erstellen“: mehrere Ausführungen in einem Schritt (Werkstoff, Wandstärke, Stückzahl)
F3 Spalte Pos. zeigt „10 +A,B“, Positionsliste und Summe bleiben die Hauptpositionen
F4 Fenster „Alternativen“: Übersicht mit Preis je Stück, Differenz, Angebotssumme damit, Status; Vergleich
   Hauptposition | A | B mit Werkstoff, Abmessung, Kosten, Preis, Differenz € und %
F5 Bearbeiten (Stückzahl, Titel) mit Protokoll, Status setzen, duplizieren, löschen
F6 Als Hauptposition übernehmen und in eigenständige Position umwandeln aus dem Fenster
F7 Szenario 17 (Absturz): Alternative wird in einer Transaktion angelegt – bricht das Anlegen ab, bleibt nichts halb
   zurück; Szenario 19 (zwei Plätze): ein zweiter Platz sieht dieselben Alternativen und rechnet sie gleich

Aufruf: python tests/test_alternativen_fenster.py (mit werkzeuge/mit_pg.py)
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import alternativen as alt, alternativen_dialog as ad, funktionen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK    ", t)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db)
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(aid)
z10 = next(r for r, p in enumerate(s.positionen) if p["pos"] == 10)
z30 = next(r for r, p in enumerate(s.positionen) if p.get("satz"))


def menue(zeile):
    s.pos_ansicht.selectRow(zeile)
    return set(s._pos_menue_anpassen())


m = menue(z10)
assert "Alternative erstellen …" in m and "Alternativen anzeigen und vergleichen …" not in m
assert "Alternative erstellen …" not in menue(z30), "Satzposition: noch keine Alternative (E7)"
db.einstellung_setzen("funktion_alternativen", "nein")
assert not funktionen.an("funktion_alternativen", db)
assert not {"Alternative erstellen …", "Alternativen anzeigen und vergleichen …"} & menue(z10)
db.einstellung_setzen("funktion_alternativen", "ja")
ok("F1 Menü Alternativen nur wo passend, Funktion aus = unsichtbar")

# --- F2: drei Ausführungen in einem Schritt
k = s.k
p10 = s.positionen[z10]
ws = next(w for w in sorted(k.werkstoffe) if w != p10["werkstoff_id"])
p0 = k.profile[p10["profil_id"]]
wand = next((pid for pid, z in k.profile.items() if z.get("form") == p0.get("form") and z.get("a") == p0.get("a")
             and z.get("wand") != p0.get("wand")), None)
fenster_ref = {}


def bedienen(d):
    if isinstance(d, ad.ErstellenDialog):
        t = d.tabelle
        t.cellWidget(0, 1).setCurrentText(ws)
        t.zeile_neu()
        t.cellWidget(1, 4).setValue(int(p10["stueck"]) * 4)
        t.item(1, 0).setText("Große Menge")
        if wand:
            t.zeile_neu()
            t.cellWidget(2, 2).setCurrentText(wand)
        return QDialog.DialogCode.Accepted
    if isinstance(d, ad.AlternativenFenster):
        fenster_ref["f"] = d
        return QDialog.DialogCode.Rejected
    if isinstance(d, ad.BearbeitenDialog):
        d.tabelle.cellWidget(0, 4).setValue(int(p10["stueck"]) * 2)
        d.tabelle.item(0, 0).setText("Doppelte Menge")
        return QDialog.DialogCode.Accepted
    return QDialog.DialogCode.Rejected


s.pos_ansicht.selectRow(z10)
f = s.alternativen(erstellen=True, dialog=bedienen)
alle = db.positionen(aid, mit_alternativen=True)
alts = [p for p in alle if alt.ist_alternative(p)]
assert [a["alt_kennung"] for a in alts] == ["A", "B", "C"][:2 + bool(wand)], [a["alt_kennung"] for a in alts]
assert alts[0]["werkstoff_id"] == ws and alts[1]["stueck"] == p10["stueck"] * 4 and alts[1]["alt_titel"] == "Große Menge"
ok(f"F2 {len(alts)} Alternativen in einem Schritt erstellt ({', '.join(alt.nummer(a) for a in alts)})")

# --- F3: Spalte Pos.
s.neu_laden()
m = s.pos_modell
c = next(i for i in range(len(m.spalten)) if m.spalten[i][1] is not None and m.spalten[i][1].name == "pos")
z10 = next(r for r, p in enumerate(s.positionen) if p["pos"] == 10)
text = m.data(m.index(z10, c))
assert text.startswith("10 +A,B"), text
assert len(s.positionen) == 5 and all(not alt.ist_alternative(p) for p in s.positionen)
assert "Alternativen anzeigen und vergleichen …" in menue(z10)
ok(f"F3 Spalte Pos. „{text}“, Positionsliste weiter 5 Hauptpositionen")

# --- F4: Fenster mit Übersicht und Vergleich
f = s.alternativen(dialog=bedienen)
assert f.liste.rowCount() == 1 + len(alts)
assert f.liste.item(0, 1).text() == "Grundausführung"
for r in range(1, f.liste.rowCount()):
    assert f.liste.item(r, 5).text().endswith("€"), f.liste.item(r, 5).text()
    assert "%" in f.liste.item(r, 6).text() and f.liste.item(r, 7).text().endswith("€")
    assert "veraltet" not in f.liste.item(r, 8).text() and "FEHLER" not in f.liste.item(r, 8).text()
titel = [f.vergleich.verticalHeaderItem(r).text() for r in range(f.vergleich.rowCount())]
for t in ("Werkstoff", "Abmessung", "Wandstärke [mm]", "Gewicht je Teil [kg]", "Materialkosten je Teil",
          "Fertigungskosten je Teil", "Selbstkosten je Teil", "Preis je Stück", "Differenz je Stück", "Differenz in %"):
    assert t in titel, t
assert f.vergleich.columnCount() == 1 + len(alts)
r_ws = titel.index("Werkstoff")
assert f.vergleich.item(r_ws, 1).text() == ws and f.vergleich.item(r_ws, 0).text() == p10["werkstoff_id"]
ok("F4 Übersicht (Preis, Differenz, Summe damit, Status) und Vergleich aus den Kalkulationsdaten")

# --- F5: bearbeiten, Status, duplizieren, löschen
f.liste.selectRow(2)                         # B
assert f.gewaehlt()["alt_kennung"] == "B"
assert f.bearbeiten()
b = next(p for p in alt.alle(db, aid) if p.get("alt_kennung") == "B")
assert b["stueck"] == p10["stueck"] * 2 and b["alt_titel"] == "Doppelte Menge"
assert alt.protokoll(b)["aenderungen"][-1]["feld"] in ("stueck", "alt_titel")
assert alt.ergebnis(b)["stueck"] == p10["stueck"] * 2, "nach dem Bearbeiten neu gerechnet"
f.liste.selectRow(2)
f.status_wahl.setCurrentIndex(alt.STATUS.index(alt.ABGELEHNT))
f.status_setzen()
assert alt.status(next(p for p in alt.alle(db, aid) if p.get("alt_kennung") == "B")) == alt.ABGELEHNT
f.liste.selectRow(1)
neu = f.duplizieren()
assert next(p for p in alt.alle(db, aid) if p["id"] == neu)["werkstoff_id"] == ws
f.liste.selectRow(f.liste.rowCount() - 1)
assert f.loeschen(fragen=False)
assert neu not in {p["id"] for p in alt.alle(db, aid)}
ok("F5 bearbeiten (mit Protokoll, neu gerechnet), Status abgelehnt, duplizieren, löschen")

# --- F7: Transaktion und zweiter Platz
vorher = len(alt.alle(db, aid))
echt = db.con


class Kaputt:
    """Verbindung, die beim Kopieren des 3D-Netzes abstürzt (nach dem INSERT der Position)."""
    def __getattr__(self, n):
        return getattr(echt, n)

    def __enter__(self):
        echt.__enter__()
        return self

    def __exit__(self, *a):
        return echt.__exit__(*a)

    def execute(self, sql, *a):
        if sql.startswith("INSERT INTO netze"):
            raise RuntimeError("Absturz simuliert")
        return echt.execute(sql, *a)


db.con = Kaputt()
try:
    alt.erstellen(db, aid, p10["id"], {"stueck": 3})
    raise AssertionError("Absturz erwartet")
except RuntimeError:
    pass
finally:
    db.con = echt
assert len(alt.alle(db, aid)) == vorher, "nichts halb angelegt"
db2 = Datenbank(tmp / "rohrlaser.db")
kopf2 = db2.angebot(aid)
h2, a2 = alt.trennen(alt.alle(db2, aid))
assert [a["alt_kennung"] for a in a2] == [a["alt_kennung"] for a in alt.trennen(alt.alle(db, aid))[1]]
assert not any(alt.veraltet(a, kopf2, h2, s.k, s.tabellen, s.einst) for a in a2 if alt.status(a) != alt.ABGELEHNT)
ok("F7 Anlegen in einer Transaktion (Abbruch hinterlässt nichts), zweiter Platz sieht dieselben Ergebnisse")

# --- F6: übernehmen und eigenständig
f.liste.selectRow(1)
a_id = f.gewaehlt()["id"]
erwartet = alt.ergebnis(f.gewaehlt())
f.uebernehmen(fragen=False)
assert f.haupt_id == a_id and f.liste.item(0, 0).text() == "10"
s.neu_laden()
assert next(p for p in s.positionen if p["pos"] == 10)["werkstoff_id"] == ws
assert erwartet["preis"] > 0
f.liste.selectRow(f.liste.rowCount() - 1)
nr = f.gewaehlt()
f.eigenstaendig()
s.neu_laden()
assert any(p["id"] == nr["id"] for p in s.positionen) and len(s.positionen) == 6
ok("F6 übernehmen (10A wird 10) und eigenständige Position aus dem Fenster")

# --- Codex-Befunde #840
# Preiseinheit: Kleinteile je 100 Stück gegen Hauptposition je Stück -> Unterschied auf derselben Grundlage
h_e, a_e = dict(preis=2.0, preiseinheit=1), dict(preis=150.0, preiseinheit=100)
d = alt.differenz(h_e, a_e)
assert abs(d[0] - (-0.5)) < 1e-9 and abs(d[1] - (-25.0)) < 1e-9 and d[2] == 1, d
assert alt.preis_text(a_e).endswith("€ / 100 Stk.") and alt.differenz(a_e, h_e)[2] == 100
assert alt.differenz_text(alt.differenz(a_e, h_e)).startswith("+50,00 € / 100 Stk.")
v = alt.vergleich([(dict(werkstoff_id="S235"), h_e), (dict(werkstoff_id="S235"), a_e)])
assert dict(v["zeilen"])["Differenz je Stück"][1] == "−0,50 €", dict(v["zeilen"])["Differenz je Stück"]
# Funktion an einem anderen Platz abgeschaltet, Fenster noch offen: Knöpfe aus, Aktionen tun nichts
f.liste.selectRow(1)
vorher = len(alt.alle(db, aid))
db.einstellung_setzen("funktion_alternativen", "nein")
assert f.duplizieren() is None and f.loeschen(fragen=False) is False and f.uebernehmen(fragen=False) is None
assert len(alt.alle(db, aid)) == vorher and not f.k_neu.isEnabled() and not f.status_wahl.isEnabled()
db.einstellung_setzen("funktion_alternativen", "ja")
ok("Preiseinheit im Vergleich (je 100/1000 Stück) und Funktion aus bei offenem Fenster (Codex #840)")
print("Alle Prüfungen bestanden.")
