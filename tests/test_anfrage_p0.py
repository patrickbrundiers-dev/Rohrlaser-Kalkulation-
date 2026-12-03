"""A-2026-006 P0 (Patrick 03.12.2026, „Plan freigegeben alle Empfehlungen“): Erkennungsfehler aus dem Audit
(werkzeuge/audit_anfrageerkennung.py) als Regressionstests. Nie eine falsche Menge als sicher, keine Staffel aus einer
Abmessung, Verneinung und beschriebener Zustand bei Zusatzarbeiten (Position und Mail gleich), kein stilles Kürzen.
Ohne Qt, ohne Datenbank, ohne Netz.

Aufruf: python tests/test_anfrage_p0.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
from rohrlaser import formular, ki_auslesen, mail, zusatz_erkennung  # noqa: E402
from rohrlaser.stammdaten import beispieldaten  # noqa: E402

B = beispieldaten()
KATALOG = [dict(z, aktiv="ja") for z in B["zusatzarbeiten"]]
NAMEN = [z["name"] for z in KATALOG]
T = ["MG-01.stp"]


def ok(text):
    print("OK    ", text)


def menge(zeile, info=None):
    return formular.stueckzahlen(zeile, T, info=info).get(T[0])


# --- P0-1 Mengen
assert menge("MG-01 Rohr 40x40x3 S235 25 Stk") == (25, True)
assert menge("MG-01 Angebot für 10/25/50 Stück") == (10, False)
assert menge("MG-01 Rohr 40x40x3 1250 mm, 4 x M8") is None
assert menge("MG-01 4x M8 10 Stk") == (10, True)
assert menge("MG-01 Rohr 40x40x3 4 Bohrungen 12") == (12, False)
assert menge("MG-01 50x benötigt") == (50, True)
assert menge("MG-01 Rohr 2x Ø10 Bohrung 8") == (8, False)
ok("Menge: Staffel nie sicher, „4 x M8“ ist keine Stückzahl, „50x benötigt“ bleibt")
info = {}
assert menge("MG-01 10 Stk je Satz, 4 Sätze", info) == (10, False)
assert "10 je Satz/BG × 4 = 40" in info[T[0]]["hinweis"], info
assert menge("MG-01 je 2 Stück pro Baugruppe, 15 Baugruppen") == (2, False)
assert menge("MG-01 Satz 1 10 Stk") == (10, True)
fund = {}
st = formular.stueck_aus([dict(datei="A.pdf", text="MG-01 10 Stk je Satz, 4 Sätze")], T, fund)
assert st[T[0]] == (10, False) and "Satz" in fund[T[0]]["hinweis"], (st, fund)
m = dict(datei="MG-01.stp", artikel="MG-01")
formular.stueck_setzen([m], st, fund)
assert m["_stueck_formular"] is False and "40 gesamt" in m["_stueck_hinweis"], m
ok("Menge mit Bezug Satz/Baugruppe: unsicher, Hinweis mit Gesamtmenge bis in den Prüfdialog")
assert menge("MG-01 Rohr Ø48,3x2,6 600 10") == (10, False)
assert menge("MG-01 Rohr 60x40x3 2500 20") == (20, False)
assert menge("MG-01 Rohr 40x40x2 25") == (25, False)
assert menge("MG-01 Rohr 40 x 40 x 2 L=1250 12") == (12, False)
ok("Länge direkt nach der Abmessung ist nie die Menge")

# --- P0-2 Mail-Staffel
assert mail.staffel_mengen("Pos. 1: Rohr 40x40x2, 25 Stk\nPos. 2: Rohr 30x30x2, 10 Stk") == []
assert mail.staffel_mengen("Rohr 40 x 40 x 2, 25 Stk") == []
assert mail.staffel_mengen("Bitte Preise für 10, 25, 50 Stk") == [10, 25, 50]
assert mail.staffel_mengen("Rohr 40x40x2 bitte 10, 20, 50 Stk") == [10, 20, 50]
ok("Mail-Staffel: keine Wandstärke aus „40x40x2, 25 Stk“, echte Staffeln bleiben")

# --- P0-5 Zusatzarbeiten


def zus(text):
    return [n for n, _ in zusatz_erkennung.treffer(text, KATALOG)]


assert zus("nicht verzinkt") == []
assert zus("Feuerverzinken ist nicht erforderlich") == []
assert zus("Rohre sind bereits verzinkt (Sendzimir)") == []
assert zus("Bitte richten Sie Ihr Angebot an Frau Muster") == []
assert zus("Teile bitte feuerverzinken. Nicht erforderlich: Entgraten") == ["Feuerverzinken"]
assert zus("pulverbeschichtet RAL 7016, Entgraten entfällt") == ["Pulverbeschichten"]
assert zus("Bitte entgraten Sie die Teile") == ["Entgraten"]
assert zus("Rohre nicht feuerverzinkt sondern pulverbeschichtet") == ["Pulverbeschichten"]
assert "Richten" in zus("Rohre bitte richten")
ok("Zusatz (Position): Verneinung davor/danach, Zustand „bereits“, Floskel „richten Sie … an“")
assert mail.zusatz_erwaehnt("Bitte NICHT verzinken", NAMEN) == []
assert mail.zusatz_erwaehnt("Pulverbeschichtung entfällt", NAMEN) == []
assert [n for n, _ in mail.zusatz_erwaehnt("Bitte pulverbeschichten, nicht verzinken", NAMEN)] == ["Pulverbeschichten"]
ok("Zusatz (Mail): dieselbe Verneinung wie bei den Positionen")


# --- P0-6 kein stilles Kürzen
class Db:
    def zeilen(self, name):
        return dict(werkstoffe=B["werkstoffe"], profile=B.get("profile") or [], zusatzarbeiten=KATALOG)[name]


erg = ki_auslesen.anfrage(Db(), "Text " * 3300 + "\nRohr 40x40x3 S235 L=1000 10 Stk", mit_modell=False)
assert len(erg["positionen"]) == 1 and not erg["gekuerzt"], erg["positionen"]
erg = ki_auslesen.anfrage(Db(), "x" * (ki_auslesen.REGEL_MAX + 10), mit_modell=False)
assert erg["gekuerzt"] and "nur die ersten" in erg["fehler"][0], erg["fehler"]
ok("Regeln lesen den ganzen Text; Kürzen nur mit Hinweis")
print("\nAlle Prüfungen bestanden.")


# --- P0-4 Spaltenköpfe und mehrere Tabellen je Seite
def seg(text, x, y):
    return dict(text=text, x0=x, x1=x + 6 * len(text), y0=y, y1=y + 10)


def zeile(y, *zellen):
    return [seg(t, x, y) for t, x in zip(zellen, (50, 100, 250, 350))]


for kopf, soll in (("Mat.-Nr.", "artikel"), ("Ihre Artikel-Nr.", "artikel"), ("Werkstoff-Nr.", "werkstoff"),
                   ("Material grade", "werkstoff"), ("Werkstoff/Güte", "werkstoff"), ("Qty.", "menge"),
                   ("Menge (Stk)", "menge"), ("Menge [Stk.]", "menge"), ("Rev.", "revision"), ("Index", "revision"),
                   ("Länge", "laenge"), ("Länge [mm]", "laenge"), ("Material", "werkstoff"),
                   ("Material-Nr.", "artikel"), ("Nr.", "pos")):
    assert formular._spalte(kopf) == soll, (kopf, formular._spalte(kopf), soll)
ok("Spaltenköpfe: Mat.-Nr., Werkstoff-Nr., Qty., Einheit in Klammern, Revision, Länge")
tab = formular.tabelle(zeile(100, "Pos.", "Artikel-Nr.", "Material", "Menge") + zeile(120, "1", "MG-01", "S235JR", "10")
                       + zeile(140, "2", "MG-02", "S355J2H", "20") + [seg("Baugruppe B", 50, 180)]
                       + zeile(200, "Pos.", "Artikel-Nr.", "Material", "Menge") + zeile(220, "3", "MG-03", "S235JR", "5"))
assert [(z.get("artikel"), z.get("menge")) for z in tab] == [("MG-01", "10"), ("MG-02", "20"), ("MG-03", "5")], tab
tab = formular.tabelle(zeile(100, "Pos.", "Mat.-Nr.", "Werkstoff", "Qty.") + zeile(120, "1", "MG-01", "S235JR", "10"))
assert [(z.get("artikel"), z.get("werkstoff"), z.get("menge")) for z in tab] == [("MG-01", "S235JR", "10")], tab
tab = formular.tabelle(zeile(100, "Pos.", "Artikel-Nr.", "Länge [mm]", "Menge (Stk)") + zeile(120, "1", "MG-01", "1250", "8")
                       + zeile(140, "Summe", "", "", "8") + zeile(170, "Pos.", "Artikel-Nr.", "Länge", "Menge")
                       + zeile(190, "1", "MG-04", "600", "2"))
assert [(z.get("artikel"), z.get("laenge"), z.get("menge")) for z in tab] == [("MG-01", "1250", "8"),
                                                                             ("MG-04", "600", "2")], tab
ok("Mehrere Tabellen je Seite, Zwischenüberschrift keine Position, Länge eigene Spalte")
print("\nAlle Prüfungen bestanden (P0-4).")
