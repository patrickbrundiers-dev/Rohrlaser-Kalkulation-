"""Gewindeerkennung G4 (Plan „Gewindeerkennung deutlich verbessern“, Patrick 18.12.2026): Zeichnung und Anfrage.
- „M8“ aus der Zeichnung hängt sich nur an die am besten passenden Bohrungen (Kernloch vor Kern-Ø D1 vor ± 0,3 mm);
  ohne Anzahl nur an den besten Rang, mit Anzahl so weit, bis sie erreicht ist. Angebot 2026-00260: „M8“ hing auch
  an Ø6,6 (Durchgang M6) und bestätigte so den falschen Vorschlag scheinbar.
- Gewinde, Flowdrill und Einnietmuttern aus dem Mailtext, wenn die Anfrage nur ein Teil hat und die Mail es nicht beim
  Namen nennt.

Aufruf: python tests/test_gewinde_zeichnung.py
"""
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import bohrbild, formular, zeichnung_hinweise as zh  # noqa: E402

KERN = list(bohrbild.step_kernloch())


def ok(t):
    print("OK    ", t)


def bild_alt():
    """Bohrbild wie vor 0.9.787 eingelesen: Ø6,6 als M8 (Kern-Ø D1 ± 0,05)."""
    return [dict(art="Bohrung", d=6.8, anzahl=8, gewinde="M8", status=bohrbild.OFFEN),
            dict(art="Bohrung", d=6.6, anzahl=6, gewinde="M8", status=bohrbild.OFFEN),
            dict(art="Bohrung", d=5.0, anzahl=4, gewinde="M6", status=bohrbild.OFFEN)]


M = dict(bohrungen="6.8:8|6.6:6|5.0:4")

# ohne Anzahl: nur Ø6,8 (Kernloch), Meldung nennt Ø6,6
assert zh._rang(6.8, "M8", KERN) == 0 and zh._rang(6.65, "M8", KERN) == 1 and zh._rang(6.6, "M8", KERN) == 2
b = bild_alt()
mel = zh.bohrbild_abgleich(b, zh.lesen("Gewinde M8"), M, KERN)
assert [z["d"] for z in b if z.get("zeichnung")] == [6.8], b
assert mel == ["Zeichnung nennt M8: an Ø6,8 gehängt, nicht an Ø6,6 (kein Kernloch M8; Ø6,6 = Durchgangsloch M6)"], mel
ok("„M8“ ohne Anzahl nur an Ø6,8, Hinweis „nicht an Ø6,6“")

# mit Anzahl, die nur der Kernloch-Rang erfüllt: nur Ø6,8, sonst nichts zu melden
b = bild_alt()
mel = zh.bohrbild_abgleich(b, zh.lesen("8x M8"), M, KERN)
assert [z["d"] for z in b if z.get("zeichnung")] == [6.8] and mel[0].startswith("Zeichnung nennt 8× M8: an Ø6,8"), mel
ok("„8x M8“: Ø6,8 reicht, Ø6,6 bleibt ohne Zeichnungshinweis")

# mit Anzahl, die beide braucht: beide Zeilen, Anzahl stimmt
b = bild_alt()
mel = zh.bohrbild_abgleich(b, zh.lesen("14x M8"), M, KERN)
assert sorted(z["d"] for z in b if z.get("zeichnung")) == [6.6, 6.8] and mel == [], mel
ok("„14x M8“: Ø6,8 und Ø6,6 (Anzahl erst mit beiden erreicht)")

# Anzahl passt nicht: wie bisher gemeldet
b = bild_alt()
mel = zh.bohrbild_abgleich(b, zh.lesen("20x M8"), M, KERN)
assert "im STEP 14 passende Bohrungen" in mel[-1], mel
ok("„20x M8“: Abweichung der Anzahl gemeldet")

# keine Zeile mit M8 (neuer Import ab 0.9.787): neue Zeile nur für das Kernloch
b = [z for z in bohrbild.aus_messung(M, KERN) if z.get("gewinde") != "M8"]
mel = zh.bohrbild_abgleich(b, zh.lesen("M8"), M, KERN)
neu = [z for z in b if z.get("gewinde") == "M8"]
assert [(z["d"], z["anzahl"]) for z in neu] == [(6.8, 8)] and all(z.get("zeichnung") for z in neu), neu
assert mel == ["Zeichnung nennt M8: an Ø6,8 gehängt, nicht an Ø6,6 (kein Kernloch M8; Ø6,6 = Durchgangsloch M6)"], mel
ok("ohne M8-Zeile: neue Zeile nur für Ø6,8")

# M6 eindeutig: nichts zu melden
b = bild_alt()
assert zh.bohrbild_abgleich(b, zh.lesen("M6"), M, KERN) == [] and b[2].get("zeichnung")
# dargestelltes Gewinde (G3) zählt wie Kernloch
b = [dict(art="Bohrung", d=6.65, anzahl=2, gewinde="M8", status=bohrbild.OFFEN, sicher="Gewinde M8 im STEP"),
     dict(art="Bohrung", d=6.6, anzahl=2, gewinde="M8", status=bohrbild.OFFEN)]
zh.bohrbild_abgleich(b, zh.lesen("M8"), dict(bohrungen="6.65:2|6.6:2"), KERN)
assert [z["d"] for z in b if z.get("zeichnung")] == [6.65], b
ok("eindeutige Größe unverändert; im STEP dargestelltes Gewinde geht vor")

# Mailtext ohne Teilnennung, Anfrage mit einem Teil
mail = dict(mail=True, quelle="E-Mail", text="Hallo Herr Muster,\nbitte 6x M8 Gewinde schneiden\ndazu 2x Einnietmutter "
            "M6\nMenge 25 Stk\nMit freundlichen Grüßen\n\n-----Ursprüngliche Nachricht-----\nM10 bitte")
je = formular.hinweise_je_teil([mail], ["Rahmen-01"])
assert list(je) == ["Rahmen-01"] and je["Rahmen-01"][1] == "E-Mail (ohne Teilnennung)", je
h = zh.lesen(je["Rahmen-01"][0])
assert sorted((x["art"], x["gewinde"], x["anzahl"]) for x in h) == \
    [("Einnietmutter", "M6", 2), ("Gewinde", "M8", 6)], h
assert formular.hinweise_je_teil([mail], ["Rahmen-01", "Rahmen-02"]) == {}
assert formular.hinweise_je_teil([dict(mail, text="Bitte Angebot für 25 Stk.")], ["Rahmen-01"]) == {}
ok("Mail „6x M8 Gewinde, 2 Einnietmuttern M6“ beim einzigen Teil; ältere Nachricht und mehrere Teile nicht")
print("Alle Tests bestanden.")
