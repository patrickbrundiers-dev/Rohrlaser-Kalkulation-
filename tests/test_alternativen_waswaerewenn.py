"""Was wäre wenn: Ausführungen durchspielen (C-2026-007 P6, E9, Patrick 05.12.2026).

W1 Rechtsklick › Alternativen › „Ausführungen durchspielen (was wäre wenn) …“ bei erlaubten Positionen
W2 Durchrechnen speichert nichts (Angebot bitgleich), Hauptposition als erste Zeile mit dem Preis des Angebots
W3 Szenario = gespeicherte Alternative bitgleich (Preis, Summe damit, Prüfsumme des Laufs)
W4 Markierte Zeilen als Alternativen übernehmen; Rückgängig nimmt sie wieder weg

Aufruf: python tests/test_alternativen_waswaerewenn.py (mit werkzeuge/mit_pg.py)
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
from rohrlaser import alternativen as alt, alternativen_dialog as ad  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK    ", t)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db)
f = Hauptfenster(db, tmp, stumm=True)
s = f.angebot_oeffnen(aid)
assert s.optimieren()
s.neu_laden()
z10 = next(r for r, p in enumerate(s.positionen) if p["pos"] == 10)
p10 = s.positionen[z10]
ws = next(w for w in sorted(s.k.werkstoffe) if w != p10["werkstoff_id"])

# --- W1
s.pos_ansicht.selectRow(z10)
assert "Ausführungen durchspielen (was wäre wenn) …" in s._pos_menue_anpassen()
z30 = next(r for r, p in enumerate(s.positionen) if p.get("satz"))
s.pos_ansicht.selectRow(z30)
assert "Ausführungen durchspielen (was wäre wenn) …" not in s._pos_menue_anpassen()
ok("W1 Menüeintrag nur bei erlaubten Einzelpositionen")

# --- W2/W3/W4
netto = s.angebot_daten(alternativen=False)["netto"]
vorher = db.angebot_stand(aid)
fenster = {}


def bedienen(d):
    if isinstance(d, ad.WasWaereWennFenster):
        fenster["f"] = d
        t = d.tabelle
        t.cellWidget(0, 1).setCurrentText(ws)
        t.zeile_neu()
        t.cellWidget(1, 4).setValue(int(p10["stueck"]) * 5)
        t.zeile_neu()
        t.cellWidget(2, 4).setValue(int(p10["stueck"]) * 10)
        erg = d.rechnen()
        assert len(erg) == 4 and d.ergebnis.rowCount() == 4
        assert db.angebot_stand(aid) == vorher, "Durchrechnen speichert nichts"
        fenster["erg"] = erg
        # nach dem Rechnen geändert: Übernehmen erst nach erneutem Durchrechnen (Codex-Befund #846)
        alt_wert = t.cellWidget(2, 4).value()
        t.cellWidget(2, 4).setValue(alt_wert + 1)
        assert d.uebernehmen() == [] and len(alt.alle(db, aid)) == n_vorher
        t.cellWidget(2, 4).setValue(alt_wert)
        # Funktion an einem anderen Platz abgeschaltet: nichts wird gespeichert
        db.einstellung_setzen("funktion_alternativen", "nein")
        assert d.uebernehmen() == [] and len(alt.alle(db, aid)) == n_vorher
        db.einstellung_setzen("funktion_alternativen", "ja")
        d.tabelle.clearSelection()
        d.tabelle.selectRow(0)
        d.tabelle.selectRow(1)
        fenster["neu"] = d.uebernehmen()
    return QDialog.DialogCode.Rejected


n_vorher = len(alt.alle(db, aid))
s.pos_ansicht.selectRow(z10)
s.was_waere_wenn(dialog=bedienen)
erg = fenster["erg"]
assert erg[0][0] is None and abs(erg[0][2]["netto"] - netto) < 0.005
ok(f"W2 Durchrechnen speichert nichts; Hauptposition {erg[0][2]['preis']:.2f} €, Summe wie das Angebot")

gespeichert = {a["id"]: a for a in alt.alle(db, aid) if alt.ist_alternative(a)}
assert sorted(gespeichert) == sorted(fenster["neu"]) and len(gespeichert) == 2
for (titel, _aend, e), aid_neu in zip(erg[1:3], fenster["neu"]):
    g = alt.ergebnis(gespeichert[aid_neu])
    assert (g["preis"], g["netto"], g["kennung"]) == (e["preis"], e["netto"], e["kennung"]), (titel, g, e)
ok("W3 Szenario = gespeicherte Alternative bitgleich (Preis, Summe damit, Prüfsumme)")

assert s.alt_kennungen.get(p10["id"]), "Spalte Pos. zeigt die neuen Alternativen"
s.rueckgaengig()
assert not [a for a in alt.alle(db, aid) if alt.ist_alternative(a)]
ok("W4 markierte Ausführungen als Alternativen übernommen, Rückgängig nimmt sie wieder weg")
print("Alle Prüfungen bestanden.")
