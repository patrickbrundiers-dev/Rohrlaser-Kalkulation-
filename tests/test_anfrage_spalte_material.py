"""A-2026-006 Befund 3.1 (Patrick 03.12.2026): Tabellenkopf „Material“ = Werkstoff, „Material-Nr.“ = Artikelnummer.

Das Audit vermutete, „Material“ allein könne wegen der Reihenfolge in formular.SPALTEN als Artikelspalte gelten. Der
Test belegt die Entwarnung auf dem geprüften Stand: der Artikel-Ausdruck verlangt hinter „material“ eine Nummer
(nr/nummer/no/number), „Material“ allein fällt deshalb in die Werkstoffspalte; dazu die ganze Kette Tabelle ->
Werkstoff je Teil. Ohne Qt, ohne Datenbank.

Aufruf: python tests/test_anfrage_spalte_material.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
from rohrlaser import formular  # noqa: E402

WS = [dict(werkstoff_id="S235JR", werkstoff="S235JR", werkstoff_nr="1.0038"),
      dict(werkstoff_id="S355J2H", werkstoff="S355J2H", werkstoff_nr="1.0576")]


def ok(text):
    print("OK    ", text)


def seg(text, x, y):
    return dict(text=text, x0=x, x1=x + 6 * len(text), y0=y, y1=y + 10)


def zeile(y, *zellen):
    return [seg(t, x, y) for t, x in zip(zellen, (50, 100, 250, 350))]


for kopf, soll in (("Material", "werkstoff"), ("material:", "werkstoff"), ("MATERIAL", "werkstoff"),
                   ("Werkstoff", "werkstoff"), ("Güte", "werkstoff"), ("Grade", "werkstoff"),
                   ("Material-Nr.", "artikel"), ("Material Nr", "artikel"), ("Materialnummer", "artikel"),
                   ("Material No.", "artikel"), ("Material number", "artikel"), ("Artikel-Nr.", "artikel"),
                   ("Art.-Nr.", "artikel"), ("Sachnummer", "artikel"), ("Zeichnungs-Nr.", "artikel"),
                   ("Part No.", "artikel"), ("Artikel", "artikel")):
    assert formular._spalte(kopf) == soll, (kopf, formular._spalte(kopf), soll)
ok("Spaltenköpfe: Material/Werkstoff/Güte/Grade = Werkstoff, Material-Nr./Artikel-Nr./Sachnummer = Artikel")

# Beide Spalten in einer Tabelle: jede bekommt ihren Wert
tab = formular.tabelle(zeile(100, "Pos.", "Material-Nr.", "Material", "Menge")
                       + zeile(120, "1", "MG-01", "S355J2H", "10") + zeile(140, "2", "MG-02", "S235JR", "4"))
assert [(z["artikel"], z["werkstoff"], z["menge"]) for z in tab] == [("MG-01", "S355J2H", "10"),
                                                                     ("MG-02", "S235JR", "4")], tab
ok("Tabelle mit „Material-Nr.“ und „Material“: Artikel und Werkstoff getrennt")

# Ganze Kette: Werkstoff je Teil aus der Spalte „Material“
f = [dict(datei="Anfrage.pdf", text="x", tabelle=tab)]
je = formular.werkstoff_je_teil(f, ["MG-01.stp", "MG-02.stp"], WS)
assert je == {"MG-01.stp": ("S355J2H", "Anfrageformular Anfrage.pdf Pos. 1"),
              "MG-02.stp": ("S235JR", "Anfrageformular Anfrage.pdf Pos. 2")}, je
assert formular.stueck_tabelle(tab, ["MG-01.stp", "MG-02.stp"]) == {"MG-01.stp": (10, True), "MG-02.stp": (4, True)}
ok("Werkstoff und Stückzahl je Teil aus der Tabelle (Spalte „Material“ = Werkstoff)")
print("\nAlle Prüfungen bestanden.")
