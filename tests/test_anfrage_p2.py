"""A-2026-006 P2 (Patrick 03.12.2026, „Plan freigegeben alle Empfehlungen“): Anfragetabellen robuster lesen.
Zweizeilige Tabellenköpfe und Köpfe aus mehreren Textstücken, Revisionsspalte beim Zuordnen von Zeile und Datei, Menge
je Satz/Baugruppe, Anzahl Sätze und Gesamtmenge als eigene Werte (F4: nur je Satz = gelb mit Gesamtmenge als Hinweis,
Gesamtspalte gilt, Widerspruch = gelb). Textstücke mit Lage werden hier direkt erzeugt (erfundene Tabellen).

Aufruf: python tests/test_anfrage_p2.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
from rohrlaser import anfrage_befund as ab, formular, pdf_art  # noqa: E402


def ok(text):
    print("OK    ", text)


def seg(text, x, y, breite=None):
    return dict(text=text, x0=x, x1=x + (breite or 5.5 * len(text)), y0=y, y1=y + 10)


def tab(*zeilen):
    """zeilen: [(y, [(Text, x), …])]"""
    return [seg(t, x, y) for y, stuecke in zeilen for t, x in stuecke]


# --- zweizeiliger Kopf: „Menge“ über „je BG“, „Anzahl“ über „BG“, „Menge“ über „gesamt“
T = tab((100, [("Pos.", 50), ("Artikel-Nr.", 90), ("Rev.", 190), ("Menge", 260), ("Anzahl", 330), ("Menge", 400)]),
        (112, [("je BG", 260), ("BG", 330), ("gesamt", 400)]),
        (130, [("1", 50), ("MG-01", 90), ("B", 190), ("2", 260), ("5", 330), ("10", 400)]),
        (145, [("2", 50), ("MG-02", 90), ("A", 190), ("4", 260), ("5", 330), ("", 400)]),
        (160, [("3", 50), ("MG-03", 90), ("A", 190), ("3", 260), ("5", 330), ("16", 400)]))
z = formular.tabelle(T)
assert len(z) == 3, z
assert z[0]["menge_je"] == "2" and z[0]["anzahl_saetze"] == "5" and z[0]["menge_gesamt"] == "10", z[0]
assert z[0]["revision"] == "B" and z[0]["artikel"] == "MG-01", z[0]
ok("Zweizeiliger Kopf: Menge je BG, Anzahl BG, Menge gesamt und Revision als eigene Spalten")

# --- Kopf aus mehreren Stücken: „Artikel“ „Nr.“ getrennt gesetzt
T2 = tab((100, [("Pos", 50), ("Artikel", 90), ("Nr.", 128), ("Werkstoff", 200), ("Stückzahl", 300)]),
         (120, [("1", 50), ("RR-40", 90), ("1.4301", 200), ("25", 300)]))
z2 = formular.tabelle(T2)
assert z2 and z2[0]["artikel"] == "RR-40" and z2[0]["menge"] == "25" and z2[0]["werkstoff"] == "1.4301", z2
ok("Kopf „Artikel“ + „Nr.“ als zwei Textstücke wird eine Spalte")

# --- Mengen: Gesamt gilt; nur je BG = gelb mit Hinweis; Widerspruch je × Anzahl ≠ gesamt = gelb
info = {}
st = formular.stueck_tabelle(z, ["MG-01 Rev. B.stp", "MG-02.stp", "MG-03.stp"], info)
assert st["MG-01 Rev. B.stp"] == (10, True), st
assert st["MG-02.stp"] == (4, False) and "4 je Satz/BG × 5 = 20 gesamt?" in info["MG-02.stp"]["hinweis"], info
assert st["MG-03.stp"] == (16, False) and "passt nicht" in info["MG-03.stp"]["hinweis"], info
assert info["MG-01 Rev. B.stp"]["bezug"] == dict(je=2, anzahl=5, gesamt=10, berechnet=False)
ok("Gesamtmenge gilt sicher; nur je Satz/BG: gelb mit „× 5 = 20 gesamt?“; 3 × 5 ≠ 16: gelb")

# --- Revision: gleiche Artikel-Nr. in zwei Revisionen, jede Zeile zur passenden Datei
T3 = tab((100, [("Pos.", 50), ("Artikel-Nr.", 90), ("Index", 190), ("Menge", 260)]),
         (120, [("1", 50), ("4711", 90), ("02", 190), ("8", 260)]),
         (135, [("2", 50), ("4711", 90), ("03", 190), ("12", 260)]))
z3 = formular.tabelle(T3)
info = {}
st = formular.stueck_tabelle(z3, ["4711_REV02.stp", "4711_REV03.stp"], info)
assert st == {"4711_REV02.stp": (8, True), "4711_REV03.stp": (12, True)}, st
ok("Zwei Revisionen derselben Artikel-Nr.: Zeile und Datei über die Revisionsspalte zugeordnet (sicher)")
info = {}
st = formular.stueck_tabelle(z3[:1], ["4711_REV03.stp"], info)
assert st == {"4711_REV03.stp": (8, False)} and "Revision laut Tabelle 02, Datei 03" in info["4711_REV03.stp"]["hinweis"]
ok("Revision der Tabelle passt nicht zur Datei: Menge gelb mit Hinweis")

# --- durch die ganze Kette: Formular → Messwerte → Befund
m = dict(datei="MG-02.stp", artikel="MG-02", profilform="Rechteckrohr")
pdf_art.anwenden([m], [dict(datei="Anfrage.pdf", text="Anfrage", tabelle=z)], None)
assert m["_stueck"] == 4 and m["_stueck_formular"] is False and m["_stueck_bezug"]["je"] == 4, m
b = ab.aus_messwerte(m)
assert b.gilt("menge").bezug == "satz" and b.stufe("menge") == ab.PRUEFEN, b.werte
assert b.gilt("menge_je").wert == 4 and b.gilt("anzahl_saetze").wert == 5, b.werte
g = b.gilt("menge_gesamt")
assert g.wert == 20 and g.stufe == ab.PRUEFEN and "berechnet" in g.grund, g
m2 = dict(datei="MG-01 Rev. B.stp", artikel="MG-01", profilform="Rechteckrohr")
pdf_art.anwenden([m2], [dict(datei="Anfrage.pdf", text="Anfrage", tabelle=z)], None)
b2 = ab.aus_messwerte(m2)
assert m2["_stueck"] == 10 and m2["_stueck_formular"] is True and b2.gilt("menge_gesamt").stufe == ab.SICHER
assert [w.weg for w in b2.werte["revision"]] == ["dateiname", "tabelle"] and b2.stufe("revision") == ab.SICHER, b2.werte
ok("Prüfdialog-Befund: je Satz/BG, Anzahl und Gesamtmenge als eigene Felder; Revision aus Tabelle bestätigt Datei")

# --- unverändert: einfacher Kopf, kein Bezug
T4 = tab((100, [("Pos.", 50), ("Artikel-Nr.", 90), ("Menge", 260)]), (120, [("1", 50), ("AB-12", 90), ("7", 260)]))
info = {}
assert formular.stueck_tabelle(formular.tabelle(T4), ["AB-12.stp"], info) == {"AB-12.stp": (7, True)}
assert info["AB-12.stp"] == dict(hinweis="", revision="")
ok("Einfache Tabelle wie bisher")
print("\nAlle Prüfungen bestanden.")
