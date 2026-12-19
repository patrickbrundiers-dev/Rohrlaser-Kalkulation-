"""Prüft den CSV-Export Angebotskopf.csv / Angebotspositionen.csv (Format von Patrick, 23.10.2026):
- C1 Kopfzeilen und Spaltenzahl exakt wie vorgegeben, eine Kopfzeile je Angebot
- C2 alle Positionen des Angebots (Beispiel 2613000461 mit Vordach_Rohr-1 und Vordach_Rohr-2), Angebotsnummer je Zeile
- C3 Werte aus der Kalkulation: Stückpreis/Preis wie im Angebots-PDF, HK, Marge, Einkauf, Gewicht, Zeiten HH:MM:SS
- C4 Umlaute, €, °, Semikolon, Anführungszeichen und Zeilenumbruch bleiben erhalten bzw. werden maskiert
- C5 leere Werte verschieben keine Spalten; Dezimalpunkt ohne Tausendertrennzeichen; UTF-8 mit BOM, CRLF
- C6 ZIP mit beiden Dateien, Export ändert die Datenbank nicht, wieder einlesbar
- C7 Formatfunktionen (Zeit, Datum, Zahlen als Text) und großes Angebot (Laufzeit)

Aufruf: python tests/test_csv_export.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import csv
import hashlib
import io
import os
import re
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import export  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen, SYS-011)

KOPF = ("Erstellungsdatum;Datum Kunde:;Kunden Nr.;Kunde:;Nachname;Versandzone:;Kundenanfrage:;Kommentar;"
        "Versandkosten;Feste Versandkosten;Versand inkl.;Lieferzeit;%Kunde Mat;%Kunde Arb.;%Fremdarb.;"
        "Bearbeitungszeit;Gesamtzeit;Restblech min.€;Preis;Kundenkurzbez.;Position;Anrede;%Aufschlag;"
        "Rabatt(Euros);Aufrunden;Angebot erstellt von")
POS = ("Angebot;Art;ArtikelNr.;Pos.;Pos.Nr.;Bestellt;Anzahl Tafeln;Format;Arb.;Anz. Baugruppe;Menge;Stückpr.;"
       "Preis;Preis geändert;Werkstoff;Werkstofftyp;Dicke;Fläche;Gew.;Umfang;Maschine;Schneiden;Date;L.;B.;"
       "Artikeltext;Bearbeitungszeit;Gesamtzeit;zum Schneiden;Gesamt HK(€);Marge Netto%;Kommentar;Preis/Kg;"
       "Einsatzgewicht;HK();Marge Netto();Gesamt Einkauf();Gesamt Einkauf(Kg);Verschnitt;Liste der Arbeitsgänge")


def ok(text):
    print("OK    ", text)


def lesen(daten):
    """CSV-Bytes -> Liste von Zeilen (prüft BOM und CRLF)."""
    assert daten[:3] == b"\xef\xbb\xbf", daten[:10]
    text = daten.decode("utf-8-sig")
    assert text.split("\n", 1)[0].endswith("\r"), text[:200]       # Zeilenende CRLF
    return list(csv.reader(io.StringIO(text, newline=""), delimiter=";"))


def euro(t):
    return float(t) if t else None


def db_stand(pfad):
    return hashlib.sha256(Path(pfad).read_bytes()).hexdigest()


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db_pfad = tmp / "rohrlaser.db"
db = Datenbank(db_pfad)
fenster = Hauptfenster(db, tmp, stumm=True)
db.einstellung_setzen("ablageordner", str(tmp / "Ablage"))

# Testdaten wie im Beispiel von Patrick: Rechteckrohr 120x60x3, Angebot 2613000461
vorlage = next(z for z in db.zeilen("profile") if z["profil_id"] == "RE 120x60x4")
db.neu("profile", {**{n: v for n, v in vorlage.items() if n not in ("id", "uid")}, "profil_id": "RE 120x60x3",
                   "wand": 3.0})
for z in db.zeilen("preise"):
    if z["profil_id"] == "RE 120x60x4":
        db.neu("preise", {**{n: v for n, v in z.items() if n not in ("id", "uid")}, "profil_id": "RE 120x60x3"})
db.neu("kunden", dict(kundennr="10916", name="AP Glas GmbH", ansprechpartner="Jürgen Weiß",
                      lieferbedingung="Ab Werk", plz_ort="33129 Delbrück"))
a = db.angebot_neu(dict(nummer="2613000461", kunde="AP Glas GmbH", kundennr="10916", maschine="T11",
                        kundenreferenz="Bestellung Rohrlaserteile", bemerkung='Text mit ; und "Zitat"\nzweite Zeile',
                        lieferzeit_art="Wochen", lieferzeit_wert="2", fracht=50.0, datum="2026-10-23"))
db.position_neu(a, dict(pos=1, artikel="Vordach_Rohr-1", profil_id="RE 120x60x3", werkstoff_id="S235-10219",
                        laenge=2958, stueck=2, schneidweg=904, einstiche=2))
db.position_neu(a, dict(pos=2, artikel="Vordach_Rohr-2", bezeichnung="Träger 90° geschweißt", profil_id="RE 120x60x3",
                        werkstoff_id="S235-10219", laenge=1400, stueck=4, schneidweg=1155, einstiche=2,
                        gewinde="4xM6"))
s = fenster.angebot_oeffnen(a)
assert s.optimieren()
db.einstellung_setzen(export.CSV_FORMAT, export.BISHER)    # C1-C8: bisheriges Format, C9: PROfirst-Vorlage

# ------------------------------------------------------------------ C1/C2 Kopf, Spalten, Positionen
vorher = db.positionen(a), {k: v for k, v in db.angebot(a).items() if k != "versand"}
assert not s.schritte.fertig[3]
dateien = s.csv_export()
ordner_a = tmp / "Ablage" / "2613000461 AP Glas GmbH"                    # ohne Dialog: Ordner des Angebots
assert [p.name for p in dateien] == ["2613000461 Angebotskopf.csv", "2613000461 Angebotspositionen.csv"], dateien
assert all(p.parent == ordner_a and p.is_file() for p in dateien) and not list(ordner_a.glob("*.zip"))
pfad = dateien[0]
kopf = lesen(dateien[0].read_bytes())
pos = lesen(dateien[1].read_bytes())
assert ";".join(kopf[0]) == KOPF and len(kopf[0]) == 26 and ";".join(export.KOPF_SPALTEN) == KOPF
assert ";".join(pos[0]) == POS and len(pos[0]) == 40 and ";".join(export.POSITION_SPALTEN) == POS
assert len(kopf) == 2, kopf                         # genau eine Zeile je Angebot
assert all(len(z) == 26 for z in kopf) and all(len(z) == 40 for z in pos)
ok("C1 Kopfzeilen exakt, 26 bzw. 40 Spalten, eine Kopfzeile je Angebot")
K = dict(zip(kopf[0], kopf[1]))
P = [dict(zip(pos[0], z)) for z in pos[1:]]
assert [p["ArtikelNr."] for p in P] == ["Vordach_Rohr-1", "Vordach_Rohr-2"]
assert all(p["Angebot"] == "2613000461" for p in P) and [p["Pos."] for p in P] == ["1", "2"]
assert [p["Art"] for p in P] == ["1", "2"]
ok("C2 alle Positionen des Angebots, jede mit der Angebotsnummer verknüpft")

# ------------------------------------------------------------------ C3 Werte aus der Kalkulation
zeilen, summen = s._rechnung()
ang = s.angebot_daten()
assert K["Kunden Nr."] == "10916" and K["Kunde:"] == "AP Glas GmbH" and K["Nachname"] == "Jürgen Weiß"
assert K["Versandzone:"] == "Ab Werk" and K["Kundenanfrage:"] == "Bestellung Rohrlaserteile"
assert K["Datum Kunde:"] == "23.10.2026" and len(K["Erstellungsdatum"]) == 10 and K["Erstellungsdatum"][2] == "."
assert K["Versandkosten"] == "50.00" and K["Feste Versandkosten"] == "True" and K["Versand inkl."] == "False"
assert K["Lieferzeit"] == "2", K["Lieferzeit"]      # Wochen als Zahl (Zielprogramm liest double, 28.10.)
assert euro(K["Preis"]) == ang["netto"], (K["Preis"], ang["netto"])
assert K["Restblech min.€"] == "" or euro(K["Restblech min.€"]) > 0
assert K["Aufrunden"] == "+0.01" and K["Kundenkurzbez."] == K["Anrede"] == K["Rabatt(Euros)"] == ""
for p, z, az in zip(P, [x for x in zeilen if x], [x for x in ang["zeilen"] if x["art"] == "teil"]):
    assert euro(p["Stückpr."]) == az["preis"] and euro(p["Preis"]) == az["gesamt"], (p, az)   # wie Angebots-PDF
    assert abs(euro(p["Gesamt HK(€)"]) - z["herstell_position"]) < 0.005
    assert abs(euro(p["HK()"]) - z["herstell_teil"]) < 0.005
    hk = euro(p["Gesamt HK(€)"])
    assert abs(euro(p["Marge Netto()"]) - (euro(p["Preis"]) - z["herstell_position"])) < 0.006
    assert "%" not in p["Marge Netto%"] and abs(euro(p["Marge Netto%"])
                                                    - 100 * (az["gesamt"] - z["herstell_position"]) / z["herstell_position"]) < 0.06
    assert abs(euro(p["Gesamt Einkauf()"]) - z["material_position"]) < 0.005 and euro(p["Gesamt Einkauf()"]) > 0
    assert p["Werkstoff"] == "Stahl" and p["Werkstofftyp"] == "S235 EN10219" and p["Dicke"] == "3"
    assert p["Maschine"] == "T11" and p["Date"] == "23.10.2026" and p["Menge"] in ("2", "4")
    assert p["Bearbeitungszeit"].count(":") == 2 and len(p["Bearbeitungszeit"]) == 8
    assert p["Gesamtzeit"] > p["Bearbeitungszeit"]
    assert euro(p["Einsatzgewicht"]) >= euro(p["Gew."]) > 0 and re.fullmatch(r"\d+", p["Verschnitt"])
    assert abs(euro(p["Gesamt Einkauf(Kg)"]) - euro(p["Einsatzgewicht"]) * int(p["Menge"])) < 0.01
    assert p["Liste der Arbeitsgänge"].startswith("Profile [Rechteckrohr 120x60x3]")
p1, p2 = P
assert p1["L."] == "2958" and p1["Umfang"] == "904" and p1["Fläche"] == "1.034", p1      # (360 − (8 − 2π) × 6) mm × 2,958 m
# (Umfang mit Außenradius 6 mm nach Norm)
assert "Gewinde [4xM6]" in p2["Liste der Arbeitsgänge"] and "Gewinde 4xM6" in p2["Artikeltext"]
# Zeiten im Kopf = Summe der Positionen
sek = [sum(int(x) * f for x, f in zip(t.split(":"), (3600, 60, 1))) for t in (p1["Bearbeitungszeit"], p2["Bearbeitungszeit"])]
ges = [sum(int(x) * f for x, f in zip(t.split(":"), (3600, 60, 1))) for t in (p1["Gesamtzeit"], p2["Gesamtzeit"])]
kz = lambda t: sum(int(x) * f for x, f in zip(t.split(":"), (3600, 60, 1)))  # noqa: E731
assert abs(kz(K["Bearbeitungszeit"]) - sum(sek)) <= 1 and abs(kz(K["Gesamtzeit"]) - sum(ges)) <= 1, K
ok("C3 Werte aus Kunde, Kopf und Kalkulation; Stückpreis/Preis wie Angebots-PDF, Zeiten HH:MM:SS, Kopfzeiten = Summe")

# ------------------------------------------------------------------ C4 Sonderzeichen und Maskierung
roh = pfad.read_bytes().decode("utf-8-sig")
assert '"Text mit ; und ""Zitat""\nzweite Zeile"' in roh, roh
assert K["Kommentar"] == 'Text mit ; und "Zitat"\nzweite Zeile'
assert "Restblech min.€" in roh and "Jürgen Weiß" in roh
ok("C4 Semikolon, Anführungszeichen, Zeilenumbruch maskiert; Umlaute, ß, € erhalten")

# ------------------------------------------------------------------ C5 leere Werte, Zahlenformat
assert p1["Pos.Nr."] == "" and p1["Anzahl Tafeln"] == "" and p1["B."] == ""
assert all("," not in p[n] for p in P for n in ("Stückpr.", "Preis", "Gesamt HK(€)", "Gew.", "Einsatzgewicht"))
assert all("." in p["Preis"] and len(p["Preis"].split(".")[1]) == 2 for p in P)
assert export.zahl(12345.5, 2) == "12345.50"          # kein Tausendertrennzeichen
ok("C5 leere Felder ohne Verschiebung, Dezimalpunkt ohne Tausendertrennzeichen, Beträge mit 2 Stellen")

# ------------------------------------------------------------------ C6 einzelne Dateien, Datenbank unverändert
anders = tmp / "Import Warenwirtschaft"
anders.mkdir()
pk = s.csv_kopf(anders)
pp = s.csv_positionen(anders)
assert pk == anders / "2613000461 Angebotskopf.csv" and pp == anders / "2613000461 Angebotspositionen.csv"
assert lesen(pk.read_bytes()) == kopf and lesen(pp.read_bytes()) == pos
assert (db.positionen(a), {k: v for k, v in db.angebot(a).items() if k != "versand"}) == vorher, \
    "Export hat das Angebot verändert"
csv_eintraege = [e for e in db.angebot(a)["versand"] if e.get("art") == "csv"]
assert len(csv_eintraege) == 3 and csv_eintraege[-1]["ordner"] == str(anders), csv_eintraege
assert not list((tmp / "Ablage").rglob(".export_*")) and not list(anders.glob(".export_*"))
ok("C6 einzelne Dateien statt ZIP, gewählter Ordner, Angebot unverändert (nur Vermerk im Versandverlauf)")

# Schrittanzeige: „Verschickt“ erst mit Vorgang Verschickt UND CSV-Export (Patrick 24.10.2026)
from rohrlaser import cockpit, schritte  # noqa: E402
assert not schritte.erledigt([1], "aktuell", [], "Verschickt")[3]
assert not schritte.erledigt([1], "aktuell", [], "Entwurf", csv=True)[3]
assert schritte.erledigt([1], "aktuell", [], "Verschickt", csv=True)[3]
db.vorgang_setzen(a, "Verschickt")
s.neu_laden()
assert s.schritte.fertig[3], s.schritte.fertig
z = next(z for z in db.angebote() if z["id"] == a)
assert cockpit.verlauf(z)[0] is None                  # CSV-Export zählt nicht als Versand (Wiedervorlage)
ok("Schrittanzeige: Verschickt grün erst mit CSV-Export; CSV-Export zählt nicht als Versand")

# ------------------------------------------------------------------ C7 Formate, leeres Angebot, großes Angebot
assert export.zeit(83) == "00:01:23" and export.zeit(2697) == "00:44:57" and export.zeit(90000) == "25:00:00"
assert export.zeit(None) == "" and export.zeit("x") == "" and export.zeit(-1) == ""
assert export.datum("2026-10-23T14:05:00") == "23.10.2026" and export.datum("##########") == "" and export.datum(None) == ""
assert export.zahl("12,5") == "12.5" and export.zahl("1234.5", 2) == "1234.50" and export.zahl(2958.0) == "2958"
assert export.zahl(None) == "" and export.zahl("abc") == "" and export.geld(0.005) == "0.01"
leer = db.angebot_neu(dict(kunde="Ohne Positionen", maschine="T11"))
s_leer = fenster.angebot_oeffnen(leer)
assert s_leer.csv_export() is None
try:
    export.csv_bytes(export.KOPF_SPALTEN, [["zu kurz"]])
    raise AssertionError("falsche Spaltenzahl nicht erkannt")
except ValueError:
    pass
gross = db.angebot_neu(dict(nummer="G-1", kunde="Groß", maschine="T11"))
for i in range(200):
    db.position_neu(gross, dict(pos=i + 1, artikel=f"T{i}", profil_id="RE 60x40x3", werkstoff_id="S235-10219",
                                laenge=300 + 50 * (i % 8), stueck=1 + i % 3, schneidweg=400, einstiche=2))
sg = fenster.angebot_oeffnen(gross)
assert sg.optimieren()
t0 = time.time()
pg = sg.csv_export()
dauer = time.time() - t0
assert len(lesen(pg[1].read_bytes())) == 201
assert unter(dauer, 30), dauer
ok(f"C7 Formate HH:MM:SS/TT.MM.JJJJ, Text-Zahlen, leeres Angebot abgewiesen, 200 Positionen in {dauer:.1f} s")

# ------------------------------------------------------------------ C8 Zahlenspalten für das Zielprogramm (28.10.)
def zahlen_ok(werte, spalten):
    """Jede Zahlenspalte leer oder als double lesbar (wie das Zielprogramm, Dezimalpunkt)."""
    for n in spalten:
        if werte[n] != "":
            float(werte[n])           # ValueError = Fehler wie 'double' im Zielprogramm


zahlen_ok(K, export.KOPF_ZAHLEN)
for p in P + [dict(zip(pos[0], z)) for z in lesen(pg[1].read_bytes())[1:]]:
    zahlen_ok(p, export.POSITION_ZAHLEN)
assert set(export.KOPF_ZAHLEN) <= set(export.KOPF_SPALTEN) and set(export.POSITION_ZAHLEN) <= set(export.POSITION_SPALTEN)
assert all(p["Schneiden"] in ("", "N2", "O2", "Luft") or "₂" not in p["Schneiden"] for p in P), P
lw = export.lieferzeit_wochen
assert lw(dict(lieferzeit_art="Wochen", lieferzeit_wert="3")) == 3
assert lw(dict(lieferzeit_art="Arbeitstage", lieferzeit_wert="7")) == 1.4
assert lw(dict(lieferzeit_art="Kalenderwoche", lieferzeit_wert="46/2026", datum="2026-10-28")) == 2      # Mo 9.11.
assert lw(dict(lieferzeit_art="Lieferdatum", lieferzeit_wert="2026-11-15", datum="2026-10-28")) == 3   # 18 Tage
assert lw(dict(lieferzeit_art="Lieferdatum", lieferzeit_wert="2026-10-01", datum="2026-10-28")) == 0
for kaputt in (dict(lieferzeit_art="nur Text", lieferzeit_zusatz="ca. 2 Wochen"), dict(lieferzeit_art="Wochen",
               lieferzeit_wert="ca. 2"), dict(lieferzeit_art="Kalenderwoche", lieferzeit_wert="KW 46"), {}, None):
    assert lw(kaputt) is None, kaputt
    kz = export.kopf_zeile(dict(kaputt or {}, kundennr="1"), [], {}, {}, [], fenster.db.kontext())
    assert kz["Lieferzeit"] == "", kz["Lieferzeit"]
ok("C8 Zahlenspalten nur Zahlen (Lieferzeit in Wochen, Marge/Verschnitt ohne %), Freitext-Lieferzeit leer statt Fehler")


# ------------------------------------------------------------------ C9 PROfirst-Vorlage (Patrick 20.11.2026)
# Nachbau von 2613000479.CSV / 2613000479_HEADER.CSV: Namen, Windows-1252 ohne BOM, ';' am Zeilenende, CRLF,
# Datum mit Uhrzeit, Pos. 1, Format leer, Rabatt 0, Preis im Kopf = Summe der Positionen
db.einstellung_setzen(export.CSV_FORMAT, "")                # Vorgabe = PROfirst
db.con.execute("UPDATE angebote SET angelegt='2026-10-29T11:18:38' WHERE id=?", (a,))
db.con.commit()
s = fenster.angebot_oeffnen(a)
assert s.optimieren()
(tmp / "pf").mkdir()
pf = s.csv_export(ordner=str(tmp / "pf"))
assert [p.name for p in pf] == ["2613000461_HEADER.CSV", "2613000461.CSV"], pf
for p in pf:
    roh = p.read_bytes()
    assert roh[:3] != b"\xef\xbb\xbf" and roh.endswith(b";\r\n") and b";\r\n" in roh.split(b"\r\n", 1)[0] + b"\r\n"
    roh.decode("cp1252")
kz = list(csv.reader(io.StringIO(pf[0].read_bytes().decode("cp1252"), newline=""), delimiter=";"))
pz = list(csv.reader(io.StringIO(pf[1].read_bytes().decode("cp1252"), newline=""), delimiter=";"))
assert kz[0][:-1] == list(export.KOPF_SPALTEN) and kz[0][-1] == "" and pz[0][:-1] == list(export.POSITION_SPALTEN)
K9 = dict(zip(kz[0], kz[1]))
P9 = [dict(zip(pz[0], z)) for z in pz[1:]]
assert K9["Erstellungsdatum"] == "29.10.2026 11:18:38" and K9["Rabatt(Euros)"] == "0", K9
assert K9["Kundenkurzbez."] == "AP GLAS GMBH" and K9["Versandkosten"] == "50", K9
assert abs(float(K9["Preis"]) - sum(float(p["Preis"]) for p in P9)) < 0.005
assert all(p["Pos."] == "1" and p["Format"] == "" and p["Date"] == "29.10.2026 11:18:38" for p in P9), P9
assert [p["Art"] for p in P9] == ["1", "2"] and P9[0]["Liste der Arbeitsgänge"].startswith("Profile [")
zahlen_ok(K9, export.KOPF_ZAHLEN)
for p in P9:
    zahlen_ok(p, export.POSITION_ZAHLEN)
ok("C9 PROfirst-Vorlage: <Nr>.CSV und <Nr>_HEADER.CSV, Windows-1252 ohne BOM, ';' am Zeilenende, Datum mit Uhrzeit")

# ------------------------------------------------------------------ C10 Satz als eine Zeile, Texte für PPEASE (23.11.)
# Supportpaket 23.11.2026: PROfirst gibt einen Satz als eine Zeile aus (2613000575.CSV: ArtikelNr. = Satz, Menge =
# Sätze, Stückpr. = Satzpreis) und schreibt nur ASCII; PPEASE machte aus „Oberfläche“ „Oberfl che“ und aus Ø ein „?“.
rund = next(z["profil_id"] for z in db.zeilen("profile") if z["form"] == "Rundrohr")
b = db.angebot_neu(dict(nummer="2026-00148", kunde="Lico", kundennr="10693", maschine="T11", datum="2026-11-23",
                        lieferzeit_art="Wochen", lieferzeit_wert="2"))
for nr, (art, laenge, je) in enumerate((("10000149170", 100, 1), ("10000149171", 305, 2), ("10000149173", 82, 1)), 1):
    db.position_neu(b, dict(pos=nr, artikel=art, profil_id=rund, werkstoff_id="S235-10219", laenge=laenge,
                            stueck=9 * je, schneidweg=350, einstiche=2, satz="211745882_10000149168_01", je_satz=je,
                            oberflaeche="gestrahlt"))
db.position_neu(b, dict(pos=4, artikel="Einzel", profil_id="RE 120x60x3", werkstoff_id="S235-10219", laenge=500,
                        stueck=3, schneidweg=400, einstiche=2))
s = fenster.angebot_oeffnen(b)
assert s.optimieren()
(tmp / "pf10").mkdir()
pf = s.csv_export(ordner=str(tmp / "pf10"))
kz = list(csv.reader(io.StringIO(pf[0].read_bytes().decode("cp1252"), newline=""), delimiter=";"))
pz = list(csv.reader(io.StringIO(pf[1].read_bytes().decode("cp1252"), newline=""), delimiter=";"))
P10 = [dict(zip(pz[0], z)) for z in pz[1:]]
K10 = dict(zip(kz[0], kz[1]))
assert [p["ArtikelNr."] for p in P10] == ["211745882_10000149168_01", "Einzel"], P10
assert [p["Art"] for p in P10] == ["1", "2"]
S = P10[0]
ang = s.angebot_daten()
sz = next(z for z in ang["zeilen"] if z["art"] == "satz")
assert S["Menge"] == "9" and euro(S["Stückpr."]) == sz["preis"] and euro(S["Preis"]) == sz["gesamt"], (S, sz)
assert S["L."] == S["Artikeltext"] == "" and S["Anz. Baugruppe"] == "1"
zeilen, _ = s._rechnung()
hk = sum(z["herstell_position"] for z, q in zip(zeilen, s.positionen) if z and q.get("satz"))
assert abs(euro(S["Gesamt HK(€)"]) - hk) < 0.01 and abs(euro(S["HK()"]) * 9 - hk) < 0.05
assert abs(euro(S["Gesamt Einkauf(Kg)"]) - euro(S["Einsatzgewicht"]) * 9) < 0.02
assert euro(S["Einsatzgewicht"]) >= euro(S["Gew."]) > 0
assert abs(float(K10["Preis"]) - sum(float(p["Preis"]) for p in P10)) < 0.005
for p in P10:
    zahlen_ok(p, export.POSITION_ZAHLEN)
    roh = ";".join(p.values())
    assert all(ord(c) < 128 for c in p["Liste der Arbeitsgänge"] + p["Artikeltext"]), roh
assert S["Liste der Arbeitsgänge"].startswith("Profile [Rundrohr ") and "Oberflaeche [gestrahlt]" in S[
    "Liste der Arbeitsgänge"] and "Ø" not in S["Liste der Arbeitsgänge"], S["Liste der Arbeitsgänge"]
assert S["Liste der Arbeitsgänge"].count("Profile [") == 1          # gleiche Arbeitsgänge nur einmal
assert export.ppease_text("Rundrohr Ø 54 x 2, Winkel 45°, Stück") == "Rundrohr 54 x 2, Winkel 45 Grad, Stueck"
db.einstellung_setzen(export.CSV_SATZ_ZEILE, "nein")         # wie bisher: Satzteile einzeln
pf = s.csv_export(ordner=str(tmp / "pf10"))
pz = list(csv.reader(io.StringIO(pf[1].read_bytes().decode("cp1252"), newline=""), delimiter=";"))
assert len(pz) == 5, pz
ok("C10 Satz als eine Zeile wie PROfirst (Menge = Sätze, Satzpreis wie im PDF), Texte für PPEASE ohne Ø/Umlaute")

# ------------------------------------------------------------------ C11 kein Semikolon im Feld für PPEASE (25.11.)
# Supportpaket 25.11.2026 (Angebot 2026-00167): „inkl. Gewinde 6xM5; 4xM10“ und „Gewinde [6xM5; 4xM10]“ standen in
# Anführungszeichen in der CSV; PPEASE beachtet sie nicht, trennt am Semikolon, alle folgenden Spalten rutschen und
# der Zusatztext zeigte „181.4301 EN10217-7Länge: 2245mm“ statt „Quadratrohr 100x100x5 …“.
db.position_neu(b, dict(pos=5, artikel="60909-00197", profil_id="RE 120x60x3", werkstoff_id="S235-10219",
                        laenge=2245, stueck=1, schneidweg=400, einstiche=2, gewinde="6xM5, 4xM10",
                        bezeichnung='Halter "oben"; links'))
db.angebot_aendern(b, "bemerkung", 'Hinweis; bitte "eilig"\nzweite Zeile')
s = fenster.angebot_oeffnen(b)
assert s.optimieren()
pf = s.csv_export(ordner=str(tmp / "pf10"))
for p, spalten in ((pf[0], export.KOPF_SPALTEN), (pf[1], export.POSITION_SPALTEN)):
    zeilen = p.read_bytes().decode("cp1252").split("\r\n")
    assert zeilen[-1] == "" and all(z.count(";") == len(spalten) and '"' not in z for z in zeilen[:-1]), zeilen
pz = [z.split(";") for z in pf[1].read_bytes().decode("cp1252").split("\r\n")[:-1]]   # so liest PPEASE
P11 = {z[pz[0].index("ArtikelNr.")]: dict(zip(pz[0], z)) for z in pz[1:]}["60909-00197"]
assert "Gewinde 6xM5, 4xM10" in P11["Artikeltext"], P11["Artikeltext"]
assert P11["Liste der Arbeitsgänge"].startswith("Profile [") and "Gewinde [6xM5 / 4xM10]" in P11[
    "Liste der Arbeitsgänge"], P11["Liste der Arbeitsgänge"]
assert P11["Werkstofftyp"] and P11["L."] == "2245", P11
assert export.ppease_feld('a; b "c"\r\nd') == "a, b 'c', d" and export.ppease_feld(2.5) == 2.5
ok("C11 PPEASE: kein Semikolon, Anführungszeichen oder Zeilenumbruch in einem Feld, Spalten rutschen nicht")

print("OK: CSV-Export Angebotskopf/Angebotspositionen")
