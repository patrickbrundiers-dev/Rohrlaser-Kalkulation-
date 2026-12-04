"""A-2026-006 P4 (Patrick 03.12.2026, „Plan freigegeben alle Empfehlungen“): Mailverlauf, Werte prüfen, Kennzahlen.
Ausgeschlossener Werkstoff („nicht 1.4571“, „statt S235“), Werkstoffgruppe allein („Edelstahl“) = mehrdeutig,
Mailverlauf zerlegt mit Änderungsmail, Werte aus Regeln/KI gegen Einheiten und Stammdaten, Kennzahlen je Feld auf den
Referenzfällen (falsch-sicher = 0). Ohne Qt, ohne Datenbank, ohne Netz.

Aufruf: python tests/test_anfrage_p4.py
"""
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
import anfrage_kennzahlen  # noqa: E402
from rohrlaser import ki_auslesen, mail  # noqa: E402
from rohrlaser.stammdaten import beispieldaten  # noqa: E402

WS = beispieldaten()["werkstoffe"]


def ok(text):
    print("OK    ", text)


# --- Werkstoff: ausgeschlossen und Gruppe
assert mail.werkstoff("Werkstoff 1.4301 (nicht 1.4571!)", WS)[0] == "1.4301"
assert mail.werkstoff("bitte statt S235 jetzt 1.4301", WS)[0] == "1.4301"
assert mail.werkstoff("kein V2A, sondern S235", WS)[0] == "S235-10219"
wid, wort, kand = mail.werkstoff("Material: Edelstahl", WS)
assert wid is None and wort == "Edelstahl" and "1.4301" in kand and "S235-10219" not in kand, (wid, wort, kand)
assert mail.werkstoff("Material: Edelstahl 1.4404", WS)[0] == "1.4404"
assert mail.werkstoff("Alu-Rohr 40x40x3", WS)[:2] == (None, "Alu")
assert mail.werkstoff("kein Edelstahl", WS) == (None, "", [])
ok("Werkstoff: „nicht 1.4571“/„statt S235“ zählen nicht; nur „Edelstahl“/„Alu“ = mehrdeutig, nie gewählt")

# --- Mailverlauf und Änderungsmail
T = ("Hallo, bitte statt 10 jetzt 12 Stück von MG-01.\n\n-----Ursprüngliche Nachricht-----\nVon: a@b.de\n"
     "Gesendet: Montag\nBitte Angebot über 10 Stk MG-01 S235.\n\nAm 01.12.2026 schrieb Kunde:\n> alt")
v = mail.verlauf(T)
assert [x["nr"] for x in v] == [1, 2, 3] and v[0]["kopf"] == "" and "Ursprüngliche Nachricht" in v[1]["kopf"], v
assert "Bitte Angebot über 10 Stk" in v[1]["text"] and v[2]["kopf"].startswith("Am 01.12.2026"), v
assert mail.aenderungsmail(T) == "Hallo, bitte statt 10 jetzt 12 Stück von MG-01."
assert mail.aenderungsmail("Bitte Angebot über 10 Stück, Änderungen vorbehalten") == ""     # ohne Verlauf keine
assert mail.verlauf("nur eine Nachricht") == [dict(nr=1, kopf="", text="nur eine Nachricht", aenderung="")]
ok("Mailverlauf: neueste Nachricht, Vorgänger mit Kopf; Änderungsmail („statt 10 jetzt 12 Stück“) erkannt")

# --- Werte prüfen (Regel und KI)
p = dict(laenge=60000.0, menge=2.5, profil=dict(form="Quadratrohr", a=40, b=40, wand=3), profil_id=None,
         quelle="KI")
g = ki_auslesen.werte_pruefen(p)
assert p["laenge"] is None and p["menge"] is None and len(g) == 3, (g, p)
p = dict(laenge=1250.0, menge=40, profil=dict(form="Quadratrohr", a=40, b=40, wand=3), profil_id="QR 40x40x3",
         quelle="KI")
assert ki_auslesen.werte_pruefen(p) == ["Menge 40 ist auch ein Maß der Zeile – bitte prüfen"] and p["menge"] is None
p = dict(p, menge=40, quelle="Regel")       # Regel: „QR 40x40x3 40 Stk“ ist erlaubt (Mengenwort)
assert ki_auslesen.werte_pruefen(p) == [] and p["menge"] == 40
assert ki_auslesen.werte_pruefen(dict(menge=5, werkstoff_kandidaten=["S235-10219", "1.4301"])) == [
    "Werkstoff mehrdeutig: S235-10219, 1.4301"]
ok("Werte prüfen: Länge > 12,5 m, Menge nicht ganzzahlig, KI-Menge = Maß der Zeile werden entfernt; Hinweise bleiben")

# --- Kennzahlen auf den Referenzfällen
zahlen, abw = anfrage_kennzahlen.auswerten(__import__("json").loads(
    anfrage_kennzahlen.STANDARD.read_text(encoding="utf-8"))["faelle"])
assert all(zahlen[f]["falsch_sicher"] == 0 for f in anfrage_kennzahlen.FELDER), (zahlen, abw)
assert zahlen["menge"]["richtig"] >= 13 and zahlen["werkstoff"]["richtig"] == 20, zahlen
assert anfrage_kennzahlen.main([]) == 0
ok("Kennzahlen je Feld: 20 Referenzfälle, falsch-sicher = 0")
print("\nAlle Prüfungen bestanden.")
