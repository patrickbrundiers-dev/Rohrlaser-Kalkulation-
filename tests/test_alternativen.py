"""Alternativpositionen im Angebot (C-2026-007 P1, Patrick 05.12.2026): Datenmodell und Rechenkern.

Geprüft werden die Szenarien aus Abschnitt 10 des Auftrags, soweit sie den Kern betreffen (Oberfläche, PDF und
Vergleichsfenster folgen in P2–P5):
 1 Hauptposition ohne Alternative: Angebot bitgleich wie vorher, Alternativen ändern Schnittplan und Summe nicht
 2/3 eine bzw. mehrere Alternativen erstellen (Kennungen A, B, C, vollständige Kopie mit 3D-Netz)
 4–8 Wandstärke, Werkstoff, Abmessung (nur kalkuliert), Zusatzarbeiten, Stückzahl ändern: eigene Kalkulation
 9/20 Hauptposition und Alternative unabhängig (keine gemeinsamen Daten, Änderungen wirken nur auf eine)
 10/11 duplizieren, löschen (Gruppe der Hauptposition wird frei)
 12 als Hauptposition übernehmen: Entwurf = Tausch; verschickt = neue Fassung, verschickte unverändert;
    Preis und Summe nach der Übernahme genau wie im Austauschlauf angezeigt
 13 speichern und neu öffnen (zweite Verbindung)
 15 Angebotssumme nur aus Hauptpositionen
 16 mehrere Alternativgruppen
 18 alte Positionen ohne Alternativfelder
 Prüfsumme: Ergebnis veraltet bei jeder rechenrelevanten Änderung, sonst kein neuer Lauf; Protokoll der Änderungen
 eigenständige Position: zählt danach in Schnittplan und Summe

Aufruf: python tests/test_alternativen.py (mit werkzeuge/mit_pg.py)
"""
import json
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
import beispiel_angebot  # noqa: E402
from rohrlaser import alternativen as alt, ausgabe, rechnen  # noqa: E402
from rohrlaser.angebot import aktiv, ist_alternative  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


def rechnung(db, aid, positionen=None):
    """Angebot wie im Fenster: optimieren, kalkulieren, Inhalt wie das PDF. Ergebnis (kz, summen, inhalt)."""
    kopf = db.angebot(aid)
    pos = db.positionen(aid) if positionen is None else positionen
    k, tab = db.kontext(), db.tabellen()
    e = rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab, db.einstellungen()))
    erg = rechnen.optimieren(kopf, pos, k, tab, e)
    kopf["ergebnis"] = erg
    kz, summen = rechnen.kalkulation(kopf, pos, erg, k, tab, e)
    return kz, summen, ausgabe.angebot(kopf, pos, kz, k, e), erg


def umgebung(db, aid):
    kopf = db.angebot(aid)
    k, tab = db.kontext(), db.tabellen()
    return kopf, k, tab, rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab, db.einstellungen()))


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db)
k = db.kontext()
haupt0 = db.positionen(aid)
p10 = next(p for p in haupt0 if p["pos"] == 10)
db.netz_speichern(p10["id"], b"NETZ-10")

# --- 18/1: ohne Alternativen unverändert
kz0, s0, in0, erg0 = rechnung(db, aid)
assert all(not ist_alternative(p) and p.get("alt_gruppe") is None for p in haupt0)
ok(f"Angebot ohne Alternativen: {len(haupt0)} Positionen, Summe {in0['netto']:.2f} €")

# --- 2: eine Alternative (Werkstoff)
ws = sorted(w for w in k.werkstoffe if w != p10["werkstoff_id"])
ws_neu = next((w for w in ws if "4301" in w), ws[0])
a_id = alt.erstellen(db, aid, p10["id"], {"werkstoff_id": ws_neu}, wer="CL", k=k)
alle = db.positionen(aid, mit_alternativen=True)
a = next(p for p in alle if p["id"] == a_id)
h = next(p for p in alle if p["id"] == p10["id"])
assert a["alt_kennung"] == "A" and a["alt_status"] == alt.OFFEN and a["alt_gruppe"] == h["alt_gruppe"]
assert h["alt_kennung"] is None and h["alt_gruppe"]
assert alt.nummer(a) == "10A" and a["werkstoff_id"] == ws_neu and h["werkstoff_id"] == p10["werkstoff_id"]
for f in ("profil_id", "laenge", "stueck", "artikel", "technik", "konturen", "zusatz", "schneidweg"):
    assert a.get(f) == h.get(f), f
assert db.netz(a_id) == b"NETZ-10", "3D-Netz kopiert"
assert "Werkstoff" in (a["alt_titel"] or ""), a["alt_titel"]
pr = alt.protokoll(a)
assert pr["ausgang"]["werkstoff_id"] == p10["werkstoff_id"] and pr["aenderungen"][0]["neu"] == ws_neu
ok(f"Alternative 10A erstellt: vollständige Kopie mit Netz, Titel „{a['alt_titel']}“, Protokoll")

# --- 1/15: Hauptliste unverändert, Summe nur aus Hauptpositionen
assert [p["id"] for p in db.positionen(aid)] == [p["id"] for p in haupt0]
kz1, s1, in1, erg1 = rechnung(db, aid)
assert in1["netto"] == in0["netto"] and s1["verkauf"] == s0["verkauf"]
# auch mit Alternativen in der Liste (Sicherheitsnetz aktiv()/gruppen_bilden): Hauptzeilen bitgleich
kz2, s2, in2, erg2 = rechnung(db, aid, alle)
assert in2["netto"] == in0["netto"] and s2["verkauf"] == s0["verkauf"] and s2["stangen"] == s0["stangen"]
assert not aktiv(a) and kz2[[p["id"] for p in alle].index(a_id)] is None
ok("Angebotssumme und Schnittplan nur aus Hauptpositionen (auch wenn Alternativen in der Liste stehen)")

# --- 3/4/6/7/8: mehrere Alternativen
prof = k.profile[p10["profil_id"]]
wand = sorted((z for pid, z in k.profile.items() if z.get("form") == prof.get("form") and z.get("a") == prof.get("a")
               and z.get("b") == prof.get("b") and z.get("wand") != prof.get("wand")), key=lambda z: z["wand"])
if wand:
    b_id = alt.erstellen(db, aid, p10["id"], {"profil_id": wand[-1]["profil_id"]}, k=k)
else:                       # Profil gleicher Abmessung mit anderer Wand anlegen
    neu_pid = f"RR {rechnen.zahl(prof['a'], 1)}x{rechnen.zahl(prof['wand'] + 0.6, 1)}".replace(".", ",")
    b_id = alt.erstellen(db, aid, p10["id"], {"profil_id": neu_pid}, k=k)
c_id = alt.erstellen(db, aid, p10["id"], {"stueck": p10["stueck"] * 4}, k=k)
anders = next(pid for pid, z in k.profile.items() if z.get("a") != prof.get("a") and z.get("form") == prof.get("form"))
d_id = alt.erstellen(db, aid, p10["id"], {"profil_id": anders}, k=k)
zus = [{"name": "Entgraten", "menge": 1}]
e_id = alt.erstellen(db, aid, p10["id"], {"zusatz": json.dumps(zus, ensure_ascii=False)}, k=k)
alle = db.positionen(aid, mit_alternativen=True)
grp = alt.von(next(p for p in alle if p["id"] == p10["id"]), alle)
assert [p["alt_kennung"] for p in grp] == ["A", "B", "C", "D", "E"], [p["alt_kennung"] for p in grp]
dd = next(p for p in alle if p["id"] == d_id)
assert dd["geometrie"] == ("nur kalkuliert" if p10.get("technik") else p10.get("geometrie")), dd["geometrie"]
zeile = next(z for z in db.angebote() if z["id"] == aid)     # Angebotsliste (Codex-Befund #839)
haupt_jetzt = db.positionen(aid)
assert zeile["positionen"] == len(haupt_jetzt) and zeile["teile"] == sum(p["stueck"] for p in haupt_jetzt), zeile
ok(f"fünf Alternativen A–E (Wand, Stückzahl, Abmessung {anders} → Geometrie {dd['geometrie']!r}, Zusatzarbeit)")

# --- Austauschlauf: eigene Kalkulation je Alternative
kopf, k, tab, e = umgebung(db, aid)
haupt, alts = alt.trennen(alle)
erg = {p["id"]: alt.rechnen_alternative(kopf, haupt, p, k, tab, e) for p in alts}
for i, r in erg.items():
    assert r["fehler"] is None, (i, r["fehler"])
    assert r["preis"] and r["gesamt"] and r["netto"], r
preis10 = next(z for z in in0["zeilen"] if z.get("pos") == 10)["preis"]
assert erg[c_id]["stueck"] == p10["stueck"] * 4 and erg[c_id]["preis"] < preis10, "größere Menge: billiger je Stück"
assert erg[b_id]["preis"] != preis10 and erg[b_id]["material_teil"] > 0
assert erg[e_id]["preis"] > preis10, "Zusatzarbeit macht teurer"
ok("Austauschlauf: jede Alternative mit eigener Kalkulation (" +
   ", ".join(f"{alt.nummer(p)} {erg[p['id']]['preis']:.2f} €" for p in alts) + f"; Haupt {preis10:.2f} €)")

# Gegenprobe: Austauschlauf = Angebot, in dem die Alternative wirklich statt der Hauptposition steht
lauf, i = alt.austausch(haupt, next(p for p in alts if p["id"] == a_id))
_, _, in_a, _ = rechnung(db, aid, lauf)
assert in_a["netto"] == erg[a_id]["netto"]
assert next(z for z in in_a["zeilen"] if z.get("pos") == 10)["preis"] == erg[a_id]["preis"]
ok("Preis der Alternative = Preis im Angebot mit der Alternative statt der Hauptposition")

# --- Prüfsumme und Speichern
assert all(alt.veraltet(p, kopf, haupt, k, tab, e) for p in alts)
neu = alt.nachrechnen(db, aid, k, tab, e)
assert set(neu) == {p["id"] for p in alts}
alle = db.positionen(aid, mit_alternativen=True)
haupt, alts = alt.trennen(alle)
assert not any(alt.veraltet(p, kopf, haupt, k, tab, e) for p in alts)
assert alt.nachrechnen(db, aid, k, tab, e) == {}, "zweiter Lauf ohne Änderung rechnet nichts"
ok("Ergebnis gespeichert, Prüfsumme: zweiter Lauf ohne neue Rechnung")

# --- 9/20: unabhängig
alt.aendern(db, aid, c_id, {"stueck": p10["stueck"] * 5}, wer="CL")
alle = db.positionen(aid, mit_alternativen=True)
haupt, alts = alt.trennen(alle)
cc = next(p for p in alts if p["id"] == c_id)
assert next(p for p in haupt if p["id"] == p10["id"])["stueck"] == p10["stueck"], "Hauptposition unverändert"
assert alt.veraltet(cc, kopf, haupt, k, tab, e) and not alt.veraltet(next(p for p in alts if p["id"] == a_id),
                                                                       kopf, haupt, k, tab, e)
assert alt.protokoll(cc)["aenderungen"][-1]["feld"] == "stueck"
db.position_aendern(p10["id"], "laenge", p10["laenge"] + 10)        # eigene Hauptposition ändern
alle = db.positionen(aid, mit_alternativen=True)
haupt, alts = alt.trennen(alle)
assert next(p for p in alts if p["id"] == a_id)["laenge"] == p10["laenge"], "Alternative bleibt"
# im Austauschlauf steht die Alternative statt der Hauptposition: deren Änderung betrifft sie nicht
assert not alt.veraltet(next(p for p in alts if p["id"] == a_id), kopf, haupt, k, tab, e)
db.position_aendern(p10["id"], "laenge", p10["laenge"])
p20 = next(p for p in haupt0 if p["pos"] == 20)
db.position_aendern(p20["id"], "stueck", p20["stueck"] + 1)          # andere Position: teilt Stangen und Rüsten
alle = db.positionen(aid, mit_alternativen=True)
haupt, alts = alt.trennen(alle)
assert all(alt.veraltet(p, kopf, haupt, k, tab, e) for p in alts), "Angebot geändert: alle Alternativen veraltet"
db.position_aendern(p20["id"], "stueck", p20["stueck"])
x = alt.sauber(alts[0])
x["laenge"] = -1
assert alts[0]["laenge"] != -1
ok("Hauptposition und Alternativen unabhängig, Änderung protokolliert, Prüfsumme erkennt Änderungen")

# --- 10/11: duplizieren und löschen
f_id = alt.erstellen(db, aid, b_id)
alle = db.positionen(aid, mit_alternativen=True)
ff = next(p for p in alle if p["id"] == f_id)
bb = next(p for p in alle if p["id"] == b_id)
assert ff["alt_kennung"] == "F" and ff["profil_id"] == bb["profil_id"] and ff["alt_gruppe"] == bb["alt_gruppe"]
alt.loeschen(db, aid, f_id)
assert f_id not in {p["id"] for p in db.positionen(aid, mit_alternativen=True)}
ok("Alternative duplizieren (F) und löschen")

# --- 16: zweite Gruppe
p50 = next(p for p in haupt0 if p["pos"] == 50)
# E10: STEP-Teil mit anderer Außenabmessung = nur kalkuliert, gleiche Abmessung (nur Wand) bleibt STEP-Teil
db.position_aendern(p50["id"], "technik", json.dumps({"quelle": "step"}))
pf50 = k.profile[p50["profil_id"]]
gross = next(pid for pid, z in k.profile.items() if z.get("form") == pf50.get("form") and z.get("a") != pf50.get("a"))
x_id = alt.erstellen(db, aid, p50["id"], {"profil_id": gross}, k=k)
assert next(p for p in db.positionen(aid, mit_alternativen=True) if p["id"] == x_id)["geometrie"] == "nur kalkuliert"
assert alt._gleiches_aussenmass("RR 48,3x2,6", "RR 48,3x3,2", None)
alt.loeschen(db, aid, x_id)
# dasselbe beim Bearbeiten (Codex-Befund #839): Werkstoff-Alternative bekommt das andere Außenmaß -> nur kalkuliert,
# zurück auf das Maß der Hauptposition -> wieder deren Geometrie
y_id = alt.erstellen(db, aid, p50["id"], {"werkstoff_id": ws_neu}, k=k)
geo = lambda: next(p for p in db.positionen(aid, mit_alternativen=True) if p["id"] == y_id)["geometrie"]  # noqa: E731
assert geo() != "nur kalkuliert"
alt.aendern(db, aid, y_id, {"profil_id": gross}, wer="CL", k=k)
assert geo() == "nur kalkuliert"
alt.aendern(db, aid, y_id, {"profil_id": p50["profil_id"]}, wer="CL", k=k)
assert geo() == next(p for p in db.positionen(aid) if p["id"] == p50["id"])["geometrie"]
alt.loeschen(db, aid, y_id)
ok("Abmessung beim Bearbeiten: anderes Außenmaß = nur kalkuliert, zurück = Geometrie der Hauptposition")
db.position_aendern(p50["id"], "technik", p50.get("technik"))
g_id = alt.erstellen(db, aid, p50["id"], {"werkstoff_id": ws_neu}, k=k)
alle = db.positionen(aid, mit_alternativen=True)
assert next(p for p in alle if p["id"] == g_id)["alt_kennung"] == "A"
assert len({p["alt_gruppe"] for p in alle if p.get("alt_gruppe")}) == 2
alt.loeschen(db, aid, g_id)
assert next(p for p in db.positionen(aid) if p["id"] == p50["id"])["alt_gruppe"] is None
ok("zweite Alternativgruppe (50A), nach dem Löschen wieder normale Position")

# --- E7: nicht erlaubt
satz = next(p for p in haupt0 if p.get("satz"))
try:
    alt.erstellen(db, aid, satz["id"])
    raise AssertionError("Satzposition darf (noch) keine Alternative bekommen")
except alt.AlternativeFehler:
    pass
ok("Positionen eines Satzes: Hinweis auf späteres Paket (E7)")

# --- 13: neu öffnen
db2 = Datenbank(tmp / "rohrlaser.db")
alle2 = db2.positionen(aid, mit_alternativen=True)
assert [(p["id"], p["alt_kennung"], p["alt_ergebnis"] is not None) for p in alle2 if ist_alternative(p)] == \
    [(p["id"], p["alt_kennung"], p["alt_ergebnis"] is not None) for p in db.positionen(aid, mit_alternativen=True)
     if ist_alternative(p)]
ok("Angebot neu geöffnet: Alternativen mit Ergebnis unverändert")

# --- Status
alt.status_setzen(db, aid, e_id, alt.ABGELEHNT)
alle = db.positionen(aid, mit_alternativen=True)
assert not alt.im_angebot(next(p for p in alle if p["id"] == e_id))
try:
    alt.status_setzen(db, aid, e_id, "quatsch")
    raise AssertionError("unbekannter Status")
except alt.AlternativeFehler:
    pass
ok("Status abgelehnt (nicht im Angebot), unbekannter Status abgewiesen")

# --- 12: übernehmen im Entwurf
alt.nachrechnen(db, aid, k, tab, e)
alle = db.positionen(aid, mit_alternativen=True)
erwartet = alt.ergebnis(next(p for p in alle if p["id"] == a_id))
ziel, neu_haupt = alt.uebernehmen(db, aid, a_id, wer="CL")
assert ziel == aid and neu_haupt == a_id
haupt = db.positionen(aid)
assert [p["id"] for p in haupt] == [a_id if p["id"] == p10["id"] else p["id"] for p in haupt0], "gleicher Platz"
nh = next(p for p in haupt if p["id"] == a_id)
assert nh["pos"] == 10 and nh["alt_kennung"] is None and nh["werkstoff_id"] == ws_neu
alt_h = next(p for p in db.positionen(aid, mit_alternativen=True) if p["id"] == p10["id"])
assert alt_h["alt_kennung"] == "A" and alt_h["alt_status"] == alt.ERSETZT
_, _, in3, _ = rechnung(db, aid)
assert in3["netto"] == erwartet["netto"], (in3["netto"], erwartet["netto"])
assert next(z for z in in3["zeilen"] if z.get("pos") == 10)["preis"] == erwartet["preis"]
ok(f"übernommen (Entwurf): 10 = frühere 10A, Summe {in3['netto']:.2f} € genau wie angezeigt, alte 10 als ersetzt")

# --- 12: übernehmen bei verschicktem Angebot = neue Fassung
db.vorgang_setzen(aid, "Verschickt")
vorher = [(p["id"], p["werkstoff_id"], p["alt_kennung"], p["alt_status"])
          for p in db.positionen(aid, mit_alternativen=True)]
ziel, neu_haupt = alt.uebernehmen(db, aid, b_id)
assert ziel != aid and db.angebot(aid)["ersetzt_durch"] == db.angebot(ziel)["nummer"]
assert [(p["id"], p["werkstoff_id"], p["alt_kennung"], p["alt_status"])
        for p in db.positionen(aid, mit_alternativen=True)] == vorher, "verschickte Fassung unverändert"
nh = next(p for p in db.positionen(ziel) if p["pos"] == 10)
assert nh["id"] == neu_haupt and nh["profil_id"] == bb["profil_id"]
ok(f"übernommen (verschickt): neue Fassung {db.angebot(ziel)['nummer']}, verschickte Fassung unverändert")

# --- eigenständig
alt.eigenstaendig(db, ziel, next(p for p in db.positionen(ziel, mit_alternativen=True)
                                 if p.get("alt_kennung") == "C")["id"])
h2 = db.positionen(ziel)
neu_pos = h2[-1]
assert neu_pos["pos"] == max(p["pos"] for p in h2) and neu_pos["alt_kennung"] is None and aktiv(neu_pos)
assert neu_pos["artikel"] != nh["artikel"]
_, s4, in4, _ = rechnung(db, ziel)
assert any(z.get("pos") == neu_pos["pos"] for z in in4["zeilen"])
ok(f"Alternative als eigenständige Position {neu_pos['pos']} ({neu_pos['artikel']}): zählt in der Summe")

# --- Fassung/Kopie nimmt Alternativen mit
kopie = db.angebot_kopieren(ziel)
assert sorted(p.get("alt_kennung") or "" for p in db.positionen(kopie, mit_alternativen=True)) == \
    sorted(p.get("alt_kennung") or "" for p in db.positionen(ziel, mit_alternativen=True))
ok("Angebot kopieren übernimmt die Alternativen")

print("Alle Prüfungen bestanden.")
