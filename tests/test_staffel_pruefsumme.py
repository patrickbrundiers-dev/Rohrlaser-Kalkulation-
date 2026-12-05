"""Staffel-Prüfsumme feldweise (A-2026-010, Befund A9-01 aus A-2026-009).

Abnahme: Kein preis- oder fertigungsrelevanter Wert des Angebotskopfs kann geändert werden, ohne dass die Stufen
veralten; reine Oberflächen- und Textfelder lassen sie nicht veralten.

1. Jede Spalte der Tabelle angebote (und jedes Feld von db.angebot) ist in staffeln genau einer Gruppe zugeordnet:
   ausdrücklich gehasht (KOPF_FEST/PREIS/FRACHT, KOPF_RECHNEN, KOPF_RECHNEN_FRACHT_AUTO), über die Einstellungen
   (KOPF_UEBER_EINST), über die Stammdaten (KOPF_UEBER_STAMM) oder ohne Einfluss (KOPF_NICHT_RECHNEN). Ein neues
   Kopffeld ohne Zuordnung macht diesen Test rot.
2. Nachstellung je Feld (Beispielangebot mit Satz und Naht): gespeicherter Lauf, nur dieses Feld ändern, frischer Lauf.
   Bis 0.9.652 änderten zeugnis_31, wiederholt, radien, rohrarten und erp_preise den Preis, die Prüfsumme blieb aber
   gleich (die Stufe galt als aktuell; behoben mit #824). Jetzt ändert sich die Prüfsumme bei jedem dieser Felder; nesting,
   naht_stangen und die Zusatzarbeiten des Kopfs zählen vorsorglich ebenso.
3. Einstellung lager_aktiv: mit Reststücken (reste_aktiv = ja) zählt sie, sonst bleibt die Prüfsumme wie bisher.
4. Kalkulationswerte des Kopfs (Gewinn, Rabatt, Mindestauftragswert …) wirken über die Einstellungen des Angebots.
5. datum zählt nur bei automatisch berechneter Fracht (Tarif nach Datum).
6. Oberflächen-/Textfelder (Nummer, Kunde, Lieferzeit, Skontofrist, Einmalzeile, Teilbestellvorbehalt …) ändern
   weder Preis noch Prüfsumme; ältere Angebote ohne die neuen Felder behalten ihre Prüfsumme.

Aufruf: python tests/test_staffel_pruefsumme.py
"""
import json
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
import beispiel_angebot  # noqa: E402
from rohrlaser import db_verbindung, naht, rechnen, staffeln  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db)
for p in db.positionen(aid):        # Pos. 40 (RE 60x40x3) mit fester Naht: Rohrart und Nahtlage wirken
    if p["pos"] == 40:
        db.position_aendern(p["id"], "naht_vorgabe", naht.FEST)
        db.position_aendern(p["id"], "naht_winkel", 0)
kopf0, pos = db.angebot(aid), db.positionen(aid)
k, tab = db.kontext(), db.tabellen()
E0 = dict(rechnen.einstellungen_fest(tab, db.einstellungen()), zeugnis_preis=35.0)
STUFEN = [dict(id=i + 1, nr=i + 1) for i in range(3)]
MZ = [dict(id=100 + i, stufe_id=i + 1, schluessel=s, menge=m)
      for i, (s, m) in enumerate((("10", 50), ("Rahmen", 4), ("20", 40)))]

# ------------------------------------------------------------------ 1 jede Kopfspalte ist zugeordnet
GEHASHT = set(staffeln.KOPF_FEST + staffeln.KOPF_PREIS + staffeln.KOPF_FRACHT + staffeln.KOPF_RECHNEN
              + staffeln.KOPF_RECHNEN_FRACHT_AUTO)
GRUPPEN = {"gehasht": GEHASHT, "über Einstellungen": set(staffeln.KOPF_UEBER_EINST),
           "über Stammdaten": set(staffeln.KOPF_UEBER_STAMM), "ohne Einfluss": set(staffeln.KOPF_NICHT_RECHNEN)}
spalten = set(db_verbindung.spalten(db.con, "angebote")) | set(kopf0)
offen = sorted(n for n in spalten if not any(n in g for g in GRUPPEN.values()))
assert not offen, f"Kopffelder ohne Zuordnung in staffeln (Prüfsumme): {offen}"
doppelt = sorted(n for n in staffeln.KOPF_NICHT_RECHNEN if n in GEHASHT or n in staffeln.KOPF_UEBER_EINST)
assert not doppelt, f"Kopffelder zugleich mit und ohne Einfluss: {doppelt}"
ok(f"{len(spalten)} Kopffelder des Angebots je genau einer Gruppe der Staffel-Prüfsumme zugeordnet")


def lauf(kopf, einst=None):
    e = rechnen.einstellungen_angebot(kopf, dict(E0, **(einst or {})))
    zeilen = staffeln.rechnen_alle(kopf, pos, MZ, k, tab, e, stufen_daten=STUFEN)
    return ([(z["schluessel"], z.get("preis_einheit"), z.get("hinweis")) for z in zeilen],
            staffeln._hash(staffeln._gemeinsam(kopf, pos, k, tab, e)))


basis, h0 = lauf(kopf0)
assert all(p is not None for _, p, _ in basis), basis

# ------------------------------------------------------------------ 2 Nachstellung je Feld
p10 = next(p for p in pos if p["pos"] == 10)
RR, QR, RE = "RR 42,4x2,0|S235-10219", "QR 40x40x3|S235-10219", "RE 60x40x3|S355-10219"
# Feld: (Wert, Preis ändert sich im Beispiel nachweislich)
FELDER = {
    "zeugnis_31": ("ja", True),                                         # Werkszeugnis je Abmessung
    "wiederholt": (json.dumps([p10["id"]]), True),                      # Programmierung entfällt für Pos. 10
    "radien": ({QR: 12.0, RE: 12.0}, True),                             # Außenradius -> Schnittweg
    "rohrarten": ({RE: "nahtlos"}, True),                               # nahtlos: Nahtvorgabe entfällt
    "erp_preise": ({RR + "|": dict(preis=99.0, datum="2026-12-01", direkt=True)}, True),     # ERP-EK je Abmessung
    "nesting": ({RR + "||6000": "C"}, False),                           # Strategie je Abmessung
    "naht_stangen": ({RE: naht.SCHMALSEITE}, False),                    # Nahtlage der Lieferstange
    "zusatz": ({"satz": {"Rahmen": [dict(name="Entgraten", menge=1, preis=3.0)]}}, False),
}
for feld, (wert, preis_anders) in FELDER.items():
    erg, h = lauf(dict(kopf0, **{feld: wert}))
    if preis_anders:
        assert erg != basis, f"{feld}: Nachstellung ohne Preiswirkung – Beispiel anpassen"
    assert h != h0, f"{feld}: Wert geändert, Prüfsumme gleich – Stufe gälte als aktuell (A9-01)"
    # gespeicherte Stufe (alt) mit der alten Prüfsumme wird neu gerechnet und liefert den frischen Preis
    e = rechnen.einstellungen_angebot(dict(kopf0, **{feld: wert}), E0)
    alt = staffeln.rechnen_alle(kopf0, pos, MZ, k, tab, rechnen.einstellungen_angebot(kopf0, E0), stufen_daten=STUFEN)
    neu = staffeln.rechnen_alle(dict(kopf0, **{feld: wert}), pos, MZ, k, tab, e, alt=alt, stufen_daten=STUFEN)
    assert [(z["schluessel"], z.get("preis_einheit"), z.get("hinweis")) for z in neu] == erg, feld
ok("Nachstellung A9-01: zeugnis_31, wiederholt, radien, rohrarten, erp_preise ändern den Preis und jetzt auch die "
   "Prüfsumme (bis 0.9.652 blieb sie gleich); nesting, naht_stangen, Zusatzarbeiten des Kopfs zählen ebenso; "
   "eine gespeicherte Stufe wird danach frisch gerechnet")

# Darstellung der Zusatzarbeiten im Kundenangebot rechnet nicht (Codex-Befund #826), auch als JSON-Text
Z = {"satz": {"Rahmen": [dict(name="Entgraten", menge=1, preis=3.0)]}}
_, hz = lauf(dict(kopf0, zusatz=Z))
for art in ("zusammengefasst", "detailliert", "nur Gesamtpreis"):
    _, h = lauf(dict(kopf0, zusatz={"zusatz_darstellung": art}))
    assert h == h0, f"Darstellung {art} allein lässt die Stufen veralten"
    _, h = lauf(dict(kopf0, zusatz=dict(Z, zusatz_darstellung=art)))
    assert h == hz, f"Darstellung {art} ändert die Prüfsumme"
    _, h = lauf(dict(kopf0, zusatz=json.dumps(dict(Z, zusatz_darstellung=art))))
    assert h == hz, f"Darstellung {art} (JSON) ändert die Prüfsumme"
ok("Darstellung der Zusatzarbeiten im Kundenangebot (zusammengefasst/detailliert/nur Gesamtpreis) ändert die "
   "Prüfsumme nicht")

# ------------------------------------------------------------------ 3 lager_aktiv nur mit Reststücken
_, h_ohne_a = lauf(kopf0, dict(reste_aktiv="nein", lager_aktiv="nein"))
_, h_ohne_b = lauf(kopf0, dict(reste_aktiv="nein", lager_aktiv="ja"))
_, h_mit_a = lauf(kopf0, dict(reste_aktiv="ja", lager_aktiv="nein"))
_, h_mit_b = lauf(kopf0, dict(reste_aktiv="ja", lager_aktiv="ja"))
assert h_ohne_a == h_ohne_b and h_mit_a != h_mit_b
ok("Einstellung „Lager aktiv“ zählt mit Reststücken (Reststücke in der Verschachtelung), sonst nicht")

# ------------------------------------------------------------------ 4 Kalkulationswerte über die Einstellungen
for feld, wert in (("gewinn", 25.0), ("rabatt", 5.0), ("mindestwert", 9000.0), ("gewinn_material", 3.0),
                   ("eilzuschlag", 10.0), ("frachtfrei_ab", 100.0), ("mindestpreis_anwenden", "nein")):
    _, h = lauf(dict(kopf0, **{feld: wert}))
    assert h != h0, feld
ok("Kalkulationswerte des Kopfs (Gewinn, Rabatt, Mindestauftragswert, Eilzuschlag …) ändern die Prüfsumme über die "
   "Einstellungen des Angebots")

# ------------------------------------------------------------------ 5 datum nur mit automatischer Fracht
_, ha = lauf(dict(kopf0, datum="2026-01-02"))
assert ha == h0, "Datum ohne automatische Fracht darf keine Stufe veralten lassen"
_, hb = lauf(dict(kopf0, fracht_auto="ja", datum="2026-01-02"))
_, hc = lauf(dict(kopf0, fracht_auto="ja", datum="2026-06-02"))
assert hb != hc
ok("Angebotsdatum zählt nur bei automatisch berechneter Fracht (Tarif nach Datum)")

# ------------------------------------------------------------------ 6 Oberfläche/Texte ohne Wirkung
OHNE = dict(nummer="A-2026-9999", kunde="Andere GmbH", kundenreferenz="Ref 1", projekt="P", bearbeiter="XY",
            bemerkung="Text", englisch="ja", lieferzeit_art="Wochen", lieferzeit_wert=3, lieferzeit_zusatz="x",
            skonto_tage=30, teilbestell_vorbehalt="ja", einmal_zeile="ja", material_vorgabe="Kundenmaterial",
            versand=[dict(am="2026-12-01")], vk_netto=123.0, staffelpreise=json.dumps([1]), stand="geändert",
            preisbasis={"verschickt": {"am": "2026-12-01"}}, _konflikte=[1])
for feld, wert in OHNE.items():
    erg, h = lauf(dict(kopf0, **{feld: wert}))
    assert erg == basis, f"{feld}: ändert den Preis der Staffel, steht aber unter ohne Einfluss"
    assert h == h0, f"{feld}: reines Oberflächen-/Textfeld lässt die Stufen veralten"
assert staffeln.kopf_rechnen(kopf0, staffeln.KOPF_FEST + staffeln.KOPF_PREIS + staffeln.KOPF_FRACHT) == {}, \
    "Angebot ohne die neuen Felder muss seine bisherige Prüfsumme behalten"
ok(f"{len(OHNE)} Oberflächen-/Textfelder ändern weder Preis noch Prüfsumme; Angebote ohne die neuen Felder behalten "
   "ihre bisherige Prüfsumme (kein unnötiger Mengenlauf nach dem Update)")

db.schliessen()
print("Alle Prüfungen der Staffel-Prüfsumme bestanden.")
