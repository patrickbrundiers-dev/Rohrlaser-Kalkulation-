"""Speicheranalyse (programm/rohrlaser/speicheranalyse.py + werkzeuge/speicheranalyse.py, Arbeitsauftrag Datenhaltung Phase A, 14.12.2026): nur lesend,
Einordnung der Speicherorte, Duplikate, Angebote, Sicherungen, Einstellungen aus der Sicherungskopie, anonymer Bericht
und Vergleich zweier Läufe. Baut einen künstlichen Bestand wie eine Installation (keine echten Daten).

Aufruf: python tests/test_speicheranalyse.py
"""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "programm"))
from rohrlaser import speicheranalyse as sa  # noqa: E402


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp(prefix="speicheranalyse_"))
daten, ablage, zweit, gemeinsam, programm = (tmp / n for n in ("Daten", "Angebote", "Sicherung2", "Gemeinsam",
                                                                "Programm"))
STEP = os.urandom(300_000)          # dieselbe Kundendatei an mehreren Orten
PDF_ALT, PDF_NEU = os.urandom(120_000), os.urandom(130_000)


def datei(p, inhalt):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(inhalt if isinstance(inhalt, bytes) else inhalt.encode("utf-8"))


def sicherungskopie(p, einst):
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE einstellungen (name TEXT PRIMARY KEY, wert TEXT)")
    con.executemany("INSERT INTO einstellungen VALUES (?, ?)", [(k, json.dumps(v)) for k, v in einst.items()])
    con.execute("CREATE TABLE angebote (id INTEGER PRIMARY KEY, nummer TEXT, ergebnis BLOB)")
    con.executemany("INSERT INTO angebote (nummer, ergebnis) VALUES (?, ?)",
                    [(f"2026-{i:05d}", os.urandom(2000)) for i in range(50)])
    con.commit()
    con.close()


einst = dict(ablageordner=str(ablage), sicherung_ordner2=str(zweit), teilen_ordner=str(gemeinsam),
             sicherungen_behalten=0, zugang_passwort="geheim")
sicherungskopie(daten / "Sicherung" / "rohrlaser_2026-12-13_beenden.db", einst)
sicherungskopie(daten / "Sicherung" / "rohrlaser_2026-12-12_101010_vor_update.db", einst)
datei(daten / "Sicherung" / "rohrlaser_2026-12-13_beenden.pgdump", os.urandom(40_000))
datei(daten / "Sicherung" / "rohrlaser_2026-12-13_beenden.json", json.dumps(dict(version="0.9.720", schema=114)))
datei(daten / "Sicherung" / "Dokumente" / "aktuell" / "2026-00001 Kunde A" / "STEP" / "teil.stp", STEP)
datei(daten / "Sicherung" / "Dokumente" / "alt" / "2026-12-01" / "2026-00001 Kunde A" / "Angebot.pdf", PDF_ALT)
datei(daten / "pg" / "pg_wal" / "000000010000000000000001", os.urandom(160_000))
datei(daten / "pg" / "base" / "1" / "1259", os.urandom(80_000))
datei(daten / "pg_server.log", "log\n" * 1000)
datei(daten / "Rechenmerker" / "Angebote" / "A1.db", os.urandom(50_000))
datei(daten / "STEP-Cache" / "abc" / "ergebnis.json", "{}")
datei(daten / "Notbetrieb" / "Erledigt" / "2026-12-02_101010" / "PG_VERSION", "17")
datei(daten / "Protokoll" / "rohrlaser.log", "x" * 5000)
datei(daten / "Sicherung" / "rest.db.neu", "halb")
datei(zweit / "rohrlaser_2026-12-13_beenden.db", (daten / "Sicherung" / "rohrlaser_2026-12-13_beenden.db").read_bytes())
datei(zweit / "Dokumente" / "aktuell" / "2026-00001 Kunde A" / "STEP" / "teil.stp", STEP)
# Ablage: drei Angebote
a1 = ablage / "2026-00001 Kunde A"
datei(a1 / "STEP" / "teil.stp", STEP)
datei(a1 / "Anfrage" / "Anfrage.msg", os.urandom(90_000))
datei(a1 / "Angebotsakte" / "PDF" / "Angebot_2026-00001_Gesamt.pdf", PDF_NEU)
datei(a1 / "Angebotsakte" / "PDF" / "Versionen" / "Angebot_2026-00001_Gesamt_V1_2026-12-01_1015.pdf", PDF_ALT)
datei(a1 / "Angebotsakte" / "Technische_Daten" / "pos1.png", os.urandom(70_000))
datei(a1 / "Angebot.pdf", PDF_ALT)
datei(ablage / "2026-00002 Kunde B" / "Angebot.pdf", os.urandom(80_000))
datei(ablage / "2026-00002 Kunde B" / "Fassung 2" / "Angebot.pdf", os.urandom(81_000))
datei(ablage / "2026-00003 Kunde C" / "Kalkulation.pdf", os.urandom(10_000))
datei(ablage / "~$Angebot.docx", "sperre")
# gemeinsamer Ordner: Anfrage-Akte mit Mail und ausgepacktem Anhang
akte = gemeinsam / "Anfragen_Akten" / "2026" / "A-2026-00001"
datei(akte / "kopf.json", "{}")
datei(akte / "Dateien" / "Mail.msg", os.urandom(310_000))
datei(akte / "Dateien" / "Anhaenge" / "teil.stp", STEP)
datei(akte / "_arbeit_20261213_101010" / "teil.stp", STEP)
datei(gemeinsam / "Rohrlaser_PB" / "haupt.sqlite", os.urandom(30_000))
datei(gemeinsam / "Austausch" / "_Papierkorb" / "alt.pdf", os.urandom(20_000))
datei(programm / "_update" / "rest.bin", os.urandom(25_000))
datei(programm / "_vorige" / "alt.exe", os.urandom(25_000))
datei(programm / "Rohrlaser.exe", os.urandom(25_000))
# zuletzt benutzt (wie orte.merken)
lokal = tmp / "LocalAppData"
datei(lokal / sa.PROGRAMM_ORDNER / sa.ZULETZT, json.dumps([dict(daten=str(daten), programm=str(programm),
                                                                ablage=str(tmp / "falsch"), zeit="2026-12-13")]))
os.environ["LOCALAPPDATA"] = str(lokal)


def bestand():
    erg = {}
    for w, _, dd in os.walk(tmp):
        for d in dd:
            p = Path(w) / d
            erg[str(p)] = (p.stat().st_size, p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
    return erg


vorher = bestand()
ausgabe = daten / "analyse"          # absichtlich in einem untersuchten Ordner: wird nicht mitgezählt
assert sa.main(["--auto", "--ausgabe", str(ausgabe), "--csv", "--dup-min", "1000"]) == 0
nachher = {k: v for k, v in bestand().items() if not k.startswith(str(ausgabe))}
assert nachher == vorher, "nichts geändert, nichts angelegt (außer im Ausgabeordner)"
assert not list(daten.rglob("*.db-wal")) and not list(daten.rglob("*.db-shm")), "keine SQLite-Begleitdateien"
ok("nur lesend: alle Dateien unverändert, keine neuen Dateien, keine -wal/-shm")

erg = json.loads((ausgabe / "ergebnis.json").read_text(encoding="utf-8"))
arten = {w["art"] for w in erg["wurzeln"]}
assert arten == {"daten", "ablage", "gemeinsam", "sicherung2", "programm"}, arten
assert erg["einstellungen"]["ablageordner"] == str(ablage) and "zugang_passwort" not in erg["einstellungen"]
assert not any("analyse" in x["rel"] for x in erg["top_dateien"]), "Ausgabeordner nicht gezählt"
ok("--auto: Orte aus zuletzt_benutzt.json und Einstellungen der Sicherungskopie (Ablage überschreibt, kein Passwort)")

bereiche = {k: g for k, g, _ in erg["bereiche"]}
erwartet = ("Sicherung: Datenbank-Kopien (SQLite)", "Sicherung: PostgreSQL-Abbilder (.pgdump)",
            "Sicherung: Spiegel Angebotsdokumente, aktueller Stand",
            "Sicherung: Spiegel Angebotsdokumente, ältere Stände (60 Tage)",
            "Datenbank: Transaktionsprotokoll (pg_wal)", "Datenbank: PostgreSQL-Daten (pg)",
            "Datenbank: Server-Protokoll (pg_server.log)",
            "Zwischenspeicher: Angebots-Cache (Rechenmerker)", "Zwischenspeicher: STEP-Messung (STEP-Cache)",
            "Notbetrieb: erledigte Notbetriebs-Datenbanken (werden nie gelöscht)", "Protokolle (Daten/Protokoll)",
            "Zwischendateien (Reste abgebrochener Vorgänge)", "Zweiter Sicherungsordner: Datenbank-Kopien (SQLite)",
            "Angebot: STEP-Ordner (Kopie der Kundendateien)", "Angebot: Anfrage-Unterlagen (Mail, Formular, PDF)",
            "Angebotsakte: PDF aktuell (Gesamt, Kunde, Intern, Technik)",
            "Angebotsakte: ältere PDF-Fassungen (Versionen)", "Angebotsakte: 3D-Bilder (PNG)",
            "Angebot: PDF-Ausgaben (Angebot, Kalkulation, Schnittschema …)", "Office-Sperrdateien",
            "Anfrage-Akten: Mails mit Anhängen (Original)",
            "Anfrage-Akten: aus Mails ausgepackte Anhänge (Inhalt steckt auch in der Mail)",
            "Anfrage-Akten: Arbeitskopien beim Kalkulieren (_arbeit_*)", "Anfrage-Akten: Kopf und Verlauf",
            "Gemeinsamer Ordner: Abgleichsdaten je Platz (SQLite)", "Austausch: Papierkorb",
            "Update: Arbeitsordner/Reste (_update)", "Update: vorige Programmversion (_vorige)", "Programm: Dateien")
for b in erwartet:
    assert b in bereiche, f"Bereich fehlt: {b}"
assert bereiche["Angebot: STEP-Ordner (Kopie der Kundendateien)"] == len(STEP)
assert erg["gesamt"] == sum(bereiche.values()) == sum(v[0] for k, v in vorher.items()
                                                       if not k.startswith(str(lokal))), "jede Datei genau einmal"
ok(f"Einordnung: {len(erwartet)} Bereiche erkannt, jede Datei genau einmal gezählt")

ang = dict((k, v) for k, v in erg["angebote"]["liste"])
assert erg["angebote"]["anzahl"] == 3
a = ang["2026-00001 Kunde A"]
assert a["step"] == 1 and a["pdf_versionen"] == 1 and a["mails"] == 1 and a["spiegel"] == len(STEP) * 2 + len(PDF_ALT)
assert a["Original"] == len(STEP) + 90_000
assert ang["2026-00002 Kunde B"]["fassungen_bytes"] == 81_000
assert erg["angebote"]["maximum"] == a["gesamt"] and erg["angebote"]["median"] == ang["2026-00002 Kunde B"]["gesamt"]
ok("je Angebot: Original/abgeleitet, PDF-Versionen, STEP, Mails, Fassungen, Spiegel in Sicherungen, Median/Maximum")

dup = erg["duplikate"]
step_gruppe = next(g for g in dup["top"] if g["groesse"] == len(STEP))
assert step_gruppe["anzahl"] == 5, step_gruppe          # Ablage, Spiegel, Anhänge, _arbeit, zweiter Spiegel
assert dup["ueberzaehlig"] >= len(STEP) * 4 + len(PDF_ALT) * 2
assert any("Anfrage-Akten: aus Mails ausgepackte Anhänge" in m[0] and "Angebot: STEP-Ordner" in m[0]
           for m in dup["muster"])
ok("Duplikate per SHA-256: STEP 5-mal (Ablage, Akte, Arbeitskopie, Spiegel, zweiter Ordner), Muster je Bereich")

sich = {s["name"]: s for s in erg["sicherungen"]}
assert sich["rohrlaser_2026-12-12_101010_vor_update.db"]["art"] == "vor_update"
assert sich["rohrlaser_2026-12-13_beenden.db"]["art"] == "beenden"
haupt = [s for s in erg["sicherungen"] if s["name"] == "rohrlaser_2026-12-13_beenden.db" and "Sicherung2" not in s["ordner"]]
assert haupt[0]["pgdump"] == 40_000 and haupt[0]["schema"] == 114
assert any(t[0] == "angebote" and t[1] == 50 for t in erg["tabellen"])
ok("Sicherungen nach Art (beenden, vor_update) mit .pgdump und Schema; Tabellengrößen aus der Sicherungskopie")

text = (ausgabe / "bericht.md").read_text(encoding="utf-8")
assert "Speicherverteilung nach Bereich" in text and "Duplikate" in text and "2026-00001 Kunde A" in text
assert (ausgabe / "dateien.csv").read_text(encoding="utf-8-sig").startswith("Art;Pfad;Bytes")
ok("Bericht (Markdown) und Dateiliste (CSV)")

anonym = tmp / "anonym"
datei(daten / "Sicherung" / "Kunde A Export.db", (daten / "Sicherung" / "rohrlaser_2026-12-13_beenden.db").read_bytes())
assert sa.main(["--daten", str(daten), "--ordner", f"Ablage={ablage}", "--gemeinsam", str(gemeinsam), "--ausgabe",
                str(anonym), "--anonym", "--csv"]) == 0
for n in ("bericht.md", "ergebnis.json", "dateien.csv"):
    t = (anonym / n).read_text(encoding="utf-8-sig")
    assert "Kunde A" not in t and str(tmp) not in t and "teil.stp" not in t, n
assert "2026-00001_n" in (anonym / "bericht.md").read_text(encoding="utf-8"), "Angebotsnummer bleibt erkennbar"
assert json.loads((anonym / "ergebnis.json").read_text(encoding="utf-8"))["angebote"]["anzahl"] == 3, \
    "--ordner Ablage=… wird wie --ablage eingeordnet"
ok("--anonym: keine Kunden-, Datei-, Sicherungs- oder Ordnernamen und keine Pfade; --ordner Ablage=… wie --ablage")

datei(ablage / "2026-00004 Kunde D" / "Angebot.pdf", os.urandom(50_000))
zweiter = tmp / "zweiter"
assert sa.main(["--daten", str(daten), "--ablage", str(ablage), "--ausgabe", str(zweiter), "--ohne-hash"]) == 0
v = sa.vergleich(anonym / "ergebnis.json", zweiter / "ergebnis.json")
assert "Angebotsordner: 3 → 4" in v and "Angebot: PDF-Ausgaben" in v
ok("--vergleich: Wachstum je Bereich zwischen zwei Läufen")
print("Alle Speicheranalyse-Prüfungen bestanden.")
