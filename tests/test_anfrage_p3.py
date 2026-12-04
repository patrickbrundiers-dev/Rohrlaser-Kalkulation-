"""A-2026-006 P3 (Patrick 03.12.2026, „Plan freigegeben alle Empfehlungen“): Zusatzarbeiten als Anforderungen
(anforderungen.py). Gefordert/optional/nicht gefordert/Zustand, Umfang (Positionen, Artikel, innen/außen), Parameter
(RAL, Schichtdicke, Gewinde, Anzahl), unbekannte Verfahren sichtbar statt still einer anderen Zusatzarbeit
zugeschlagen („lackiert“ ist kein Pulverbeschichten), Geometrie-Vorschläge als „nicht vom Kunden gefordert“.
Ohne Qt, ohne Datenbank, ohne Netz.

Aufruf: python tests/test_anfrage_p3.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
from rohrlaser import anforderungen as af, zusatz_erkennung as ze  # noqa: E402
from rohrlaser.stammdaten import beispieldaten  # noqa: E402

K = [dict(z, aktiv="ja") for z in beispieldaten()["zusatzarbeiten"]]


def ok(text):
    print("OK    ", text)


def kurz(text):
    return [(x["name"], x["art"], af.umfang_text(x["umfang"]), x["unbekannt"]) for x in af.lesen(text, K)]


# --- Art der Nennung
assert kurz("Bitte feuerverzinken") == [("Feuerverzinken", af.FORDERUNG, "", False)]
assert kurz("Feuerverzinken ist nicht erforderlich") == [("Feuerverzinken", af.VERNEINT, "", False)]
assert kurz("Rohre sind bereits verzinkt (Sendzimir)") == [("Feuerverzinken", af.ZUSTAND, "", False)]
assert kurz("Optional: Teile zusätzlich gestrahlt anbieten") == [("Strahlen", af.OPTIONAL, "", False)]
assert kurz("Bitte richten Sie Ihr Angebot an Frau Muster") == []
assert ze.treffer("Feuerverzinken ist nicht erforderlich", K) == [] and ze.treffer("bereits verzinkt", K) == []
assert ze.treffer("Optional pulverbeschichtet", K) == [("Pulverbeschichten", "pulverbeschichtet")]
ok("gefordert, optional, nicht gefordert, Zustand; Floskel „richten Sie Ihr Angebot“ zählt nicht")

# --- Umfang und Parameter
assert kurz("Bitte nur Pos. 2 feuerverzinken") == [("Feuerverzinken", af.FORDERUNG, "nur Pos. 2", False)]
x = af.lesen("Pos. 1 und 3 verzinkt, Pos. 2 pulverbeschichtet RAL 9010", K)
assert [(y["name"], y["umfang"].get("pos"), y["parameter"].get("ral")) for y in x] == [
    ("Feuerverzinken", [1, 3], None), ("Pulverbeschichten", [2], "RAL 9010")], x
x = af.lesen("pulverbeschichtet RAL 7016, 80 µm, innen nicht", K)[0]
assert x["parameter"] == dict(ral="RAL 7016", dicke_um=80.0) and "seite" not in x["umfang"], x
assert af.lesen("Rohr innen strahlen", K)[0]["umfang"] == dict(seite="innen")
assert af.lesen("4x M8 Einnietmuttern setzen", K)[0]["parameter"] == dict(gewinde="M8", anzahl=4)
assert af.lesen("Pos. 2-4 entgraten", K)[0]["umfang"]["pos"] == [2, 3, 4]
ok("Umfang (Pos. 2, Pos. 1 und 3, Pos. 2-4, innen; „innen nicht“ kein Umfang), RAL, µm, Gewinde, Anzahl je Satzteil")

# --- unbekannte Verfahren (Z4)
x = af.lesen("lackiert RAL 9005", K)
assert [(y["name"], y["unbekannt"], y["kandidat"]) for y in x] == [("Lackieren", True, "Pulverbeschichten")], x
assert ze.treffer("lackiert RAL 9005", K) == []
assert "keine Zusatzarbeit im Katalog, ähnlich: Pulverbeschichten" in af.text(x[0]) and "RAL 9005" in af.text(x[0])
assert [y["name"] for y in af.unbekannte("Optional eloxiert anbieten", K)] == ["Eloxieren"]
assert af.unbekannte("Bitte nicht lackieren", K) == []
assert ze.treffer("pulverlackiert RAL 7016", K) == [("Pulverbeschichten", "pulver")]
assert ze.treffer("RAL 7016", K) == [("Pulverbeschichten", "RAL")]
mit_lack = K + [dict(name="Nasslackieren", erkennung="lackiert; Nasslack", aktiv="ja")]
assert ze.treffer("lackiert RAL 9005", mit_lack) == [("Nasslackieren", "lackiert")]
x = af.lesen("Alle Teile entgraten und verzinken.", K)
assert [(y["name"], y["unbekannt"]) for y in x] == [("Entgraten", False), ("Verzinken", True)], x
assert x[1]["kandidaten"] == ["Feuerverzinken", "Galvanisch verzinken"] and "mehrdeutig" in af.text(x[1])
ok("„lackiert RAL 9005“: unbekannte Anforderung Lackieren (nicht Pulverbeschichten); mit Nasslackieren im Katalog "
   "dieses")

# --- gemerkt beim Import: Umfang/optional am Vorschlag, „nur MG-02“ nur für MG-02, Unbekanntes unter 'unbekannt'
ag = ze.text_merken(None, "Bitte nur Pos. 2 feuerverzinken. Optional gestrahlt. Rahmen lackiert RAL 9005.", K,
                    "E-Mail", ziel=dict(artikel="MG-01"))
d = json.loads(ag)
assert [(e["name"], e.get("umfang"), e.get("optional")) for e in d["erkannt"]] == [
    ("Feuerverzinken", "nur Pos. 2", None), ("Strahlen", None, True)], d
assert [u["name"] for u in d["unbekannt"]] == ["Lackieren"] and d["unbekannt"][0]["quelle"] == "E-Mail"
p = dict(arbeitsgaenge=ag, bezeichnung="Rohr")
assert [u["name"] for u in ze.unbekannt(p)] == ["Lackieren"]
v = ze.offen(p, {}, None, dict(zusatzarbeiten=K))
assert ze.kurz(v) == "＋ Feuerverzinken (nur Pos. 2) ?; ＋ Strahlen (optional) ?", ze.kurz(v)
assert json.loads(ze.text_merken(None, "nur MG-02 gestrahlt", K, "E-Mail", ziel=dict(artikel="MG-02")))["erkannt"]
assert ze.text_merken(None, "nur MG-02 gestrahlt", K, "E-Mail", ziel=dict(artikel="MG-01")) is None
# Codex #818: gleiche Zusatzarbeit für zwei Artikel bleibt zweimal; Unbekanntes nur beim genannten Artikel
t2 = "Bitte nur MG-01 feuerverzinken, nur MG-02 feuerverzinken."
for a in ("MG-01", "MG-02"):
    assert [e["name"] for e in json.loads(ze.text_merken(None, t2, K, "E-Mail", ziel=dict(artikel=a)))["erkannt"]] \
        == ["Feuerverzinken"], a
assert json.loads(ze.text_merken(None, "nur MG-02 lackiert RAL 9005", K, "E-Mail", ziel=dict(artikel="MG-02")))[
    "unbekannt"]
assert ze.text_merken(None, "nur MG-02 lackiert RAL 9005", K, "E-Mail", ziel=dict(artikel="MG-01")) is None
ok("Import: „＋ Feuerverzinken (nur Pos. 2) ?“, „＋ Strahlen (optional) ?“, „nur MG-02“ nur bei MG-02, "
   "Lackieren als unbekannt gemerkt")

# --- im Befund (Wege E14–E16): Vorschläge „bitte prüfen“, Unbekanntes „mehrdeutig“ mit Kandidaten
from rohrlaser import anfrage_befund as ab  # noqa: E402
b = ab.zusatz_befund(p, K)
assert [(w.wert, w.weg, w.stufe, w.grund) for w in b.werte["zusatz"]] == [
    ("Feuerverzinken", "mail", ab.PRUEFEN, "nur Pos. 2"), ("Strahlen", "mail", ab.PRUEFEN, "optional"),
    ("Lackieren", "mail", ab.MEHRDEUTIG, d["unbekannt"][0]["text"])], b.werte
assert b.werte["zusatz"][2].kandidaten == ("Pulverbeschichten",)
ok("Befund: Zusatzarbeiten als Funde mit Umfang/optional, unbekannte Anforderung als „mehrdeutig“")

# --- Geometrie: Herkunft sagt, dass der Kunde es nicht verlangt hat
assert ze.herkunft(dict(quelle="Geometrie", wort="4 Sechskantlöcher")).endswith("(nicht vom Kunden gefordert)")
ok("Geometrie-Vorschlag: „nicht vom Kunden gefordert“")
print("\nAlle Prüfungen bestanden.")
