"""Alternativpositionen kaufmännisch (C-2026-007 P4, Patrick 05.12.2026).

K1 Status „ausgewählt“ ändert keine Summe; der Angebots-Check nennt die ausgewählte, nicht übernommene Alternative
K2 Beauftragt / In Auftrag übernehmen: deutlicher Hinweis; der Auftrag enthält nur Hauptpositionen
K3 Als Hauptposition übernehmen im Entwurf über das Fenster: ein Schritt, „Rückgängig“ stellt alles wieder her
K4 Szenario 12: verschicktes Angebot – Übernehmen legt eine neue Fassung an, die verschickte bleibt bitgleich
K5 Funktion aus: kein Hinweis

Aufruf: python tests/test_alternativen_kaufmaennisch.py (mit werkzeuge/mit_pg.py)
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
from rohrlaser import alternativen as alt, alternativen_dialog as ad, auftraege as au  # noqa: E402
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
p10 = next(p for p in s.positionen if p["pos"] == 10)
ws = next(w for w in sorted(s.k.werkstoffe) if w != p10["werkstoff_id"])
a_id = alt.erstellen(db, aid, p10["id"], {"werkstoff_id": ws}, k=s.k)
s.neu_laden()
summe = s._rechnung()[1].get("verkauf")


def hinweise():
    return [p.text for p in s.freigabe_punkte() if "ist ausgewählt, aber nicht übernommen" in p.text]


def meldungen():
    return [e[1] for e in f.verlauf.eintraege]


# --- K1
assert not hinweise()
alt.status_setzen(db, aid, a_id, alt.AUSGEWAEHLT)
s.neu_laden()
assert abs(s._rechnung()[1].get("verkauf") - summe) < 1e-6, "ausgewählt ändert keine Summe"
h = hinweise()
assert len(h) == 1 and "10A" in h[0] and "Pos. 10" in h[0], h
ok(f"K1 Status ausgewählt: Summe gleich, Check: {h[0][:70]} …")

# --- K2
assert f.angebote.vorgang_setzen("Beauftragt", angebot_id=aid, auftrag=("A-1", None), schritte=[])
assert any("10A ist ausgewählt, aber nicht als Hauptposition übernommen" in m for m in meldungen()), meldungen()[:3]
st = au.stand(db, aid)
assert len(st["positionen"]) == 5
assert not any(str(p.get("pos", "")).endswith("A") for p in st["positionen"])
ok("K2 Beauftragt: Hinweis auf die ausgewählte Alternative, Auftragsstand nur mit den 5 Hauptpositionen")

# --- K4 Szenario 12: verschickt -> neue Fassung, alte bitgleich
vorher = db.angebot_stand(aid)
s.pos_ansicht.selectRow(next(r for r, p in enumerate(s.positionen) if p["pos"] == 10))
fertig = {}


def uebernehmen(d):
    if isinstance(d, ad.AlternativenFenster):
        d.liste.selectRow(1)
        fertig["ziel"] = d.uebernehmen(fragen=False)
    return QDialog.DialogCode.Rejected


s.alternativen(dialog=uebernehmen)
ziel, neu = fertig["ziel"]
assert ziel != aid
nachher = db.angebot_stand(aid)
assert nachher["positionen"] == vorher["positionen"], "verschickte/beauftragte Fassung unverändert (auch alt_ergebnis)"
h_neu = next(p for p in db.positionen(ziel) if p["pos"] == 10)
assert h_neu["werkstoff_id"] == ws and h_neu["id"] == neu
ok(f"K4 beauftragt: Übernehmen legt Fassung {db.angebot(ziel)['nummer']} an, das Original bleibt bitgleich")

# --- K3 Entwurf: übernehmen mit Rückgängig
aid2 = beispiel_angebot.anlegen(db)
s2 = f.angebot_oeffnen(aid2)
p10 = next(p for p in s2.positionen if p["pos"] == 10)
alt.erstellen(db, aid2, p10["id"], {"werkstoff_id": ws}, k=s2.k)
s2.neu_laden()
s2.pos_ansicht.selectRow(next(r for r, p in enumerate(s2.positionen) if p["pos"] == 10))
s = s2
s2.alternativen(dialog=uebernehmen)
assert fertig["ziel"][0] == aid2
assert next(p for p in s2.positionen if p["pos"] == 10)["werkstoff_id"] == ws
s2.rueckgaengig()
assert next(p for p in s2.positionen if p["pos"] == 10)["werkstoff_id"] == p10["werkstoff_id"]
a = next(p for p in alt.alle(db, aid2) if alt.ist_alternative(p))
assert a["werkstoff_id"] == ws and alt.status(a) == alt.OFFEN and a["alt_kennung"] == "A"
ok("K3 Entwurf: Übernehmen ist ein Schritt, Rückgängig stellt Hauptposition und Alternative wieder her")

# --- K5 Funktion aus
alt.status_setzen(db, aid2, a["id"], alt.AUSGEWAEHLT)
s2.neu_laden()
assert hinweise()
db.einstellung_setzen("funktion_alternativen", "nein")
n = len(meldungen())
assert f.angebote._alternativen_auswahl_melden(aid2) == "" and len(meldungen()) == n
assert not [p for p in s2.freigabe_punkte() if "ist ausgewählt, aber nicht übernommen" in p.text], \
    "Funktion aus: auch kein Check-Hinweis (Codex #841)"
db.einstellung_setzen("funktion_alternativen", "ja")
ok("K5 Funktion aus: kein Hinweis beim Auftrag und keiner im Angebots-Check")
print("Alle Prüfungen bestanden.")
