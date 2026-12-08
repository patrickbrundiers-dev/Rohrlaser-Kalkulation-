"""Reproduzierbare Befunde zur Anfrageerkennung (Auftrag A-2026-006, Patrick 03.12.2026). Nur Entwicklung.

Ruft die vorhandenen Erkennungsfunktionen mit kleinen, erfundenen Beispielen auf (keine Kundendaten) und stellt das
Ist-Ergebnis dem fachlichen Soll gegenüber. Werkstoffe und Zusatzarbeiten kommen aus den mitgelieferten
Beispieldaten (stammdaten.beispieldaten), ohne Datenbank, ohne Qt, ohne Netz, ohne Sprachmodell. Das Skript ändert
nichts und dient als Ausgangsmessung (Baseline): nach jeder Korrektur muss der betroffene Fall auf „ok“ springen und
dann als Regressionstest in tests/ übernommen werden.

Aufruf:  python werkzeuge/audit_anfrageerkennung.py          (Tabelle im Terminal)
         python werkzeuge/audit_anfrageerkennung.py --md     (Markdown-Tabelle für den Bericht)
Bewertung je Fall: ok = Soll erfüllt, FEHLER = falscher Wert bzw. falsche Sicherheit, LUECKE = nichts erkannt, wo
etwas zu erkennen wäre (nicht falsch, aber unvollständig).
Bericht: docs/entwicklung/KI_BERICHTE/ANALYSEN/A-2026-006_anfrageerkennung.md
"""
import argparse
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import anforderungen, formular, ki_auslesen, mail, mail_fundstellen, pdf_art, zusatz_erkennung  # noqa: E402
from rohrlaser.stammdaten import beispieldaten  # noqa: E402

B = beispieldaten()
WS = B["werkstoffe"]
KATALOG = [dict(z, aktiv="ja") for z in B["zusatzarbeiten"]]
KAT_NAMEN = [z["name"] for z in KATALOG if z.get("name")]
TEIL = ["MG-01.stp"]


class _Db:
    """Nur die zwei Abfragen, die ki_auslesen.anfrage ohne Sprachmodell braucht."""

    def zeilen(self, name):
        return dict(werkstoffe=WS, profile=B.get("profile") or [], zusatzarbeiten=KATALOG)[name]


def _seg(text, x, y):
    return dict(text=text, x0=x, x1=x + 6 * len(text), y0=y, y1=y + 10)


def _zeile(y, *zellen):
    return [_seg(t, x, y) for t, x in zip(zellen, (50, 100, 250, 350))]


def _tab(segmente):
    return [(z.get("artikel"), z.get("werkstoff"), z.get("menge")) for z in formular.tabelle(segmente)]


def _werkstoff_konflikt(vorbelegt, formulare, ws_zeichnung):
    m = dict(datei="MG-01.stp", artikel="MG-01", profilform="Rechteckrohr", **vorbelegt)
    pdf_art.anwenden([m], formulare, ws_zeichnung, WS)
    return {k: v for k, v in m.items() if k.startswith("_werkstoff")}


_FORMULAR_14301 = [dict(datei="Anfrage.pdf", text="1 MG-01 1.4301 10 Stk",
                       tabelle=[dict(pos="1", artikel="MG-01", werkstoff="1.4301", menge="10",
                                     text="1 MG-01 1.4301 10")])]
_ZEICHNUNG_14301 = [dict(datei="MG-01.pdf", text="", zeichnungen=[
    dict(datei="MG-01.pdf", seite=1, artikel="MG-01", werkstoff_text="1.4301", text="MG-01 Werkstoff 1.4301")])]
# so belegt step_material.anwenden bzw. erp_anlegen.vorauswahl vor (_werkstoff_auto seit A-2026-006 P0-3)
_STEP_S235 = dict(_werkstoff="S235-10219", _werkstoff_auto="STEP", _werkstoff_step="S235JR",
                  _werkstoff_text="Werkstoff laut STEP: S235JR")

# (ID, Bereich, Beispiel, Aufruf -> Ist, Soll als Text, Art der Abweichung FEHLER/LUECKE bzw. None)
FAELLE = [
    # --- 3.1 Spaltenüberschriften (formular._spalte)
    ("S1", "Spalte", "„Material“", lambda: formular._spalte("Material"), "werkstoff", None),
    ("S2", "Spalte", "„Material-Nr.“", lambda: formular._spalte("Material-Nr."), "artikel", None),
    ("S3", "Spalte", "„Materialnummer“", lambda: formular._spalte("Materialnummer"), "artikel", None),
    ("S4", "Spalte", "„Mat.-Nr.“", lambda: formular._spalte("Mat.-Nr."), "artikel", "LUECKE"),
    ("S5", "Spalte", "„Werkstoff-Nr.“", lambda: formular._spalte("Werkstoff-Nr."), "werkstoff", "LUECKE"),
    ("S6", "Spalte", "„Material grade“", lambda: formular._spalte("Material grade"), "werkstoff", "LUECKE"),
    ("S7", "Spalte", "„Qty.“", lambda: formular._spalte("Qty."), "menge", "LUECKE"),
    ("S8", "Spalte", "„Menge (Stk)“", lambda: formular._spalte("Menge (Stk)"), "menge", "LUECKE"),
    ("S9", "Spalte", "„Rev.“ / „Index“", lambda: (formular._spalte("Rev."), formular._spalte("Index")),
     "revision (Spalte fehlt im Modell)", "LUECKE"),
    ("S10", "Spalte", "„Länge“", lambda: formular._spalte("Länge"), "laenge (Spalte fehlt im Modell)", "LUECKE"),
    # --- 3.2 Tabellen über die Lage (formular.tabelle)
    ("T1", "Tabelle", "zweiter Tabellenkopf auf derselben Seite (Baugruppe B, Pos. 3 MG-03)",
     lambda: _tab(_zeile(100, "Pos.", "Artikel-Nr.", "Material", "Menge") + _zeile(120, "1", "MG-01", "S235JR", "10")
                  + _zeile(140, "2", "MG-02", "S355J2H", "20") + [_seg("Baugruppe B", 50, 180)]
                  + _zeile(200, "Pos.", "Artikel-Nr.", "Material", "Menge") + _zeile(220, "3", "MG-03", "S235JR", "5")),
     "MG-01, MG-02 und MG-03; Zwischenzeile nicht als Position", "FEHLER"),
    ("T2", "Tabelle", "Kopf „Pos. | Mat.-Nr. | Werkstoff | Qty.“",
     lambda: _tab(_zeile(100, "Pos.", "Mat.-Nr.", "Werkstoff", "Qty.") + _zeile(120, "1", "MG-01", "S235JR", "10")),
     "eine Position MG-01, S235JR, 10", "LUECKE"),
    ("T3", "Tabelle", "Kopf „Menge (Stk)“",
     lambda: _tab(_zeile(100, "Pos.", "Artikel-Nr.", "Werkstoff", "Menge (Stk)")
                  + _zeile(120, "1", "MG-01", "S235JR", "10")),
     "Werkstoff S235JR, Menge 10 (getrennt)", "FEHLER"),
    # --- 3.3 Stückzahl in einer Zeile (formular.stueckzahlen) – (Menge, sicher)
    ("M0", "Menge", "„MG-01 Rohr 40x40x3 S235 25 Stk“",
     lambda: formular.stueckzahlen("MG-01 Rohr 40x40x3 S235 25 Stk", TEIL), "25 sicher", None),
    ("M1", "Menge", "„MG-01 Angebot für 10/25/50 Stück“",
     lambda: formular.stueckzahlen("MG-01 Angebot für 10/25/50 Stück", TEIL),
     "Staffel 10/25/50, keine sichere Einzelmenge", "FEHLER"),
    ("M2", "Menge", "„MG-01 Rohr 40x40x3 1250 mm, 4 x M8“ (keine Menge genannt)",
     lambda: formular.stueckzahlen("MG-01 Rohr 40x40x3 1250 mm, 4 x M8", TEIL),
     "keine Menge (4 = Anzahl Gewinde)", "FEHLER"),
    ("M3", "Menge", "„MG-01 10 Stk je Satz, 4 Sätze“",
     lambda: formular.stueckzahlen("MG-01 10 Stk je Satz, 4 Sätze", TEIL),
     "nicht sicher, Hinweis Satzbezug (10 je Satz × 4 = 40)", "FEHLER"),
    ("M4", "Menge", "„MG-01 je 2 Stück pro Baugruppe, 15 Baugruppen“",
     lambda: formular.stueckzahlen("MG-01 je 2 Stück pro Baugruppe, 15 Baugruppen", TEIL),
     "nicht sicher, Hinweis Baugruppenbezug (2 × 15 = 30)", "FEHLER"),
    ("M5", "Menge", "„MG-01 Rohr Ø48,3x2,6 600 10“",
     lambda: formular.stueckzahlen("MG-01 Rohr Ø48,3x2,6 600 10", TEIL), "10 prüfen (600 = Länge)", "FEHLER"),
    # --- Staffel aus der Mail (mail.staffel_mengen) -> wird im neuen Angebot als Stufen ANGELEGT
    ("ST1", "Staffel", "„Bitte Preise für 10, 25, 50 Stk“",
     lambda: mail.staffel_mengen("Bitte Preise für 10, 25, 50 Stk"), "[10, 25, 50]", None),
    ("ST2", "Staffel", "„Pos. 1: Rohr 40x40x2, 25 Stk⏎Pos. 2: Rohr 30x30x2, 10 Stk“",
     lambda: mail.staffel_mengen("Pos. 1: Rohr 40x40x2, 25 Stk\nPos. 2: Rohr 30x30x2, 10 Stk"),
     "[] (keine Staffel, zwei Positionen)", "FEHLER"),
    # --- 3.4 Werkstoff
    ("W1", "Werkstoff", "STEP-Material S235JR vorbelegt, Formular-Tabelle nennt 1.4301",
     lambda: _werkstoff_konflikt(_STEP_S235, _FORMULAR_14301, None),
     "Formularwert sichtbar + Widerspruch STEP ↔ Formular", "FEHLER"),
    ("W2", "Werkstoff", "Werkstoff vorbelegt (STEP bzw. EK-Vorwahl), Zeichnung nennt 1.4301",
     lambda: _werkstoff_konflikt(dict(_werkstoff="S235-10219", _werkstoff_auto="EK-Einkauf"), _ZEICHNUNG_14301, WS),
     "Widerspruch Vorbelegung ↔ Zeichnung sichtbar", "FEHLER"),
    ("W3", "Werkstoff", "Mail: „Werkstoff 1.4301 (nicht 1.4571!)“",
     lambda: mail.werkstoff("Werkstoff 1.4301 (nicht 1.4571!)", WS)[:2], "1.4301, ausgeschlossen 1.4571",
     "LUECKE"),
    ("W4", "Werkstoff", "Mail: „Material: Edelstahl“",
     lambda: mail.werkstoff("Material: Edelstahl", WS)[:2], "Gruppe Edelstahl, mehrdeutig (Rückfrage)", "LUECKE"),
    ("W5", "Werkstoff", "Mail neu „1.4301“, ältere Mail „S235JR“ (mail_fundstellen.zusammen)",
     lambda: [(x["wert"], x["quelle"], x.get("anders")) for x in mail_fundstellen.zusammen(
         [("Mail 03.12.", "Werkstoff 1.4301"), ("Mail 01.12.", "Werkstoff S235JR")], werkstoffe=WS)
         if x["feld"] == "werkstoff"],
     "1.4301 gilt (neueste), S235JR als Widerspruch mit Datum sichtbar", "FEHLER"),
    ("W6", "Werkstoff", "Text ohne STEP: „Rohr 40x40x3 S235 oder 1.4301, 10 Stk“ (ki_auslesen.anfrage)",
     lambda: [p["werkstoff_id"] for p in ki_auslesen.anfrage(_Db(), "Rohr 40x40x3 S235 oder 1.4301, 10 Stk",
                                                             mit_modell=False)["positionen"]],
     "mehrdeutig, kein Werkstoff gewählt", "FEHLER"),
    # --- 3.5 Zusatzarbeiten
    ("Z0", "Zusatz", "Position: „nicht verzinkt“", lambda: zusatz_erkennung.treffer("nicht verzinkt", KATALOG),
     "[]", None),
    ("Z1", "Zusatz", "Position: „Feuerverzinken ist nicht erforderlich“",
     lambda: zusatz_erkennung.treffer("Feuerverzinken ist nicht erforderlich", KATALOG), "[] (nachgestellte Verneinung)",
     "FEHLER"),
    ("Z2", "Zusatz", "Position: „Rohre sind bereits verzinkt (Sendzimir)“",
     lambda: zusatz_erkennung.treffer("Rohre sind bereits verzinkt (Sendzimir)", KATALOG),
     "Zustand, keine Forderung", "FEHLER"),
    ("Z3", "Zusatz", "Mail: „Bitte richten Sie Ihr Angebot an Frau Muster“",
     lambda: zusatz_erkennung.treffer("Bitte richten Sie Ihr Angebot an Frau Muster", KATALOG), "[]", "FEHLER"),
    ("Z4", "Zusatz", "Position: „lackiert RAL 9005“",
     lambda: zusatz_erkennung.treffer("lackiert RAL 9005", KATALOG),
     "unbekannte Anforderung „Lackieren“ (+RAL), nicht Pulverbeschichten", "FEHLER"),
    ("Z5", "Zusatz", "Position: „Bitte nur Pos. 2 feuerverzinken“",
     lambda: [(x["name"], anforderungen.umfang_text(x["umfang"])) for x in anforderungen.lesen(
         "Bitte nur Pos. 2 feuerverzinken", KATALOG)], "Feuerverzinken, Umfang Pos. 2",
     "LUECKE"),
    ("Z6", "Zusatz", "Mail-Hinweis: „Bitte NICHT verzinken“ (mail.zusatz_erwaehnt)",
     lambda: mail.zusatz_erwaehnt("Bitte NICHT verzinken", KAT_NAMEN), "[] (verneint)", "FEHLER"),
    ("Z7", "Zusatz", "Mail-Hinweis: „Pulverbeschichtung entfällt“",
     lambda: mail.zusatz_erwaehnt("Pulverbeschichtung entfällt", KAT_NAMEN), "[] (verneint)", "FEHLER"),
    # --- 3.6/3.7 lange Texte
    ("K1", "Länge", "Position nach 16.000 Zeichen Mailverlauf (Regeln, ohne KI)",
     lambda: len(ki_auslesen.anfrage(_Db(), "Text " * 3300 + "\nRohr 40x40x3 S235 L=1000 10 Stk",
                                     mit_modell=False)["positionen"]),
     "1 Position (oder Hinweis „Text gekürzt“)", "FEHLER"),
]


_STUECK = TEIL[0]
# Soll erfüllt? je Fall eine Prüfung des Ist-Werts (der Text „Soll“ oben ist die Beschreibung dazu)
SOLL_ERFUELLT = {
    "S1": lambda x: x == "werkstoff", "S2": lambda x: x == "artikel", "S3": lambda x: x == "artikel",
    "S4": lambda x: x == "artikel", "S5": lambda x: x == "werkstoff", "S6": lambda x: x == "werkstoff",
    "S7": lambda x: x == "menge", "S8": lambda x: x == "menge", "S9": lambda x: x == ("revision", "revision"),
    "S10": lambda x: x == "laenge",
    "T1": lambda x: [a for a, _, _ in x] == ["MG-01", "MG-02", "MG-03"],
    "T2": lambda x: x == [("MG-01", "S235JR", "10")], "T3": lambda x: x == [("MG-01", "S235JR", "10")],
    "M0": lambda x: x.get(_STUECK) == (25, True),
    "M1": lambda x: not (x.get(_STUECK) or (0, False))[1],
    "M2": lambda x: _STUECK not in x,
    "M3": lambda x: not (x.get(_STUECK) or (0, False))[1], "M4": lambda x: not (x.get(_STUECK) or (0, False))[1],
    "M5": lambda x: x.get(_STUECK) in (None, (10, False)),
    "ST1": lambda x: x == [10, 25, 50], "ST2": lambda x: x == [],
    "W1": lambda x: x.get("_werkstoff") == "1.4301" and "S235" in str(x.get("_werkstoff_widerspruch")),
    "W2": lambda x: x.get("_werkstoff") == "1.4301" and "S235" in str(x.get("_werkstoff_widerspruch")),
    "W3": lambda x: x[0] == "1.4301", "W4": lambda x: bool(x[1]),
    "W5": lambda x: "S235" in repr(x), "W6": lambda x: x == [None],
    "Z0": lambda x: x == [], "Z1": lambda x: x == [], "Z2": lambda x: x == [], "Z3": lambda x: x == [],
    "Z4": lambda x: "Pulverbeschichten" not in repr(x), "Z5": lambda x: "Pos. 2" in repr(x),
    "Z6": lambda x: x == [], "Z7": lambda x: x == [],
    "K1": lambda x: x == 1,
}


def auswerten():
    """[(ID, Bereich, Beispiel, Ist, Soll, Bewertung)]; Bewertung ok, wenn die Prüfung in SOLL_ERFUELLT stimmt, sonst
    die Art der Abweichung aus FAELLE (FEHLER bzw. LUECKE)."""
    zeilen = []
    for fid, bereich, beispiel, aufruf, soll, art in FAELLE:
        try:
            ist = aufruf()
            gut = SOLL_ERFUELLT[fid](ist)
        except Exception as e:         # noqa: BLE001 – ein Absturz ist selbst ein Befund
            ist, gut, art = f"Absturz: {type(e).__name__}: {e}", False, "FEHLER"
        zeilen.append((fid, bereich, beispiel, repr(ist), soll, "ok" if gut else (art or "FEHLER")))
    return zeilen


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--md", action="store_true", help="Markdown-Tabelle ausgeben")
    a = ap.parse_args(argv)
    zeilen = auswerten()
    if a.md:
        print("| ID | Bereich | Beispiel | Ist (heute) | Soll | Bewertung |")
        print("|---|---|---|---|---|---|")
        for z in zeilen:
            print("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in z) + " |")
    else:
        for z in zeilen:
            print(f"{z[0]:<4} {z[5]:<7} {z[1]:<9} {z[2]}\n       Ist:  {z[3]}\n       Soll: {z[4]}")
    n = {b: sum(1 for z in zeilen if z[5] == b) for b in ("ok", "FEHLER", "LUECKE")}
    print(f"\n{len(zeilen)} Fälle: {n['ok']} ok, {n['FEHLER']} FEHLER, {n['LUECKE']} LUECKE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
