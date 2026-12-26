"""Serverbetrieb robuster, Paket S4 (Patrick 25.12.2026, E3): Teilspiegel für den Notbetrieb.

Prüft mit echtem zentralem Server (PB Verwalter, AB bearbeiten):
- erster Spiegel voll, danach ohne Änderung nichts, mit Änderungen nur ein Teil: geänderte und neue Angebote je
  Kennung, gelöschte als Kennung, geänderte Stammdaten-Tabelle; Teil viel kleiner als der Vollspiegel (Messung);
- Vollspiegel einmal am Tag je Platz versetzt (ab 6 Uhr), spätestens nach 26 h, bei neuem Datenbankaufbau;
- Notbetrieb aus Vollspiegel + Teilen: Stand wie am Server (Fingerabdrücke gleich), Rückübertragung ohne Änderung
  findet nichts und keinen Konflikt; Prüfsumme: beschädigter Teil beendet die Kette (Stand bis zum Teil davor);
- neuer Vollspiegel räumt die Teile des alten weg.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_teilspiegel.py
"""
import datetime
import os
import shutil
import socket
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import notbetrieb as nb  # noqa: E402


def ok(text):
    print("OK     " + text)


# ------------------------------------------------------------------ ohne Server: Zeitplan
assert nb.VOLL_AB_MIN <= nb.voll_minute("PC-EINS") < nb.VOLL_AB_MIN + nb.VOLL_FENSTER_MIN
minuten = {nb.voll_minute(f"PC-{i:02d}") for i in range(20)}
assert len(minuten) >= 15, minuten
assert nb.voll_minute("pc-eins") == nb.voll_minute("PC-EINS")
ok(f"Vollspiegel je Platz versetzt zwischen 6 und 10 Uhr ({len(minuten)} verschiedene Minuten bei 20 Plätzen)")

if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
from rohrlaser import nummern, pg_lokal, server_betrieb as sb  # noqa: E402

try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen: keine PostgreSQL-Programme")
    sys.exit(0)
from rohrlaser.datenbank import Datenbank  # noqa: E402


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def warten_statistik(tabelle, s=20):
    """Die Serverstatistik (Grundlage der Tabellen im Teil) schreibt ein Backend erst, wenn es ruht (bis ~10 s);
    eine Änderung, die noch nicht drinsteht, kommt mit dem nächsten Teil (nie verloren)."""
    alt = (nb._json_lesen(o / nb.STAND)["tabellen"].get(tabelle) or [None])[0]
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        db.con.commit()
        if nb._stand_lesen(db.con)["tabellen"][tabelle][0] != alt:
            return
        time.sleep(0.5)
    raise AssertionError(f"Statistik für {tabelle} nach {s} s unverändert")


tmp = Path(tempfile.mkdtemp())
PW_PB, PW_AB = "Geheim-PB-123", "Geheim-AB-456"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
offen = []
try:
    zdatei = server.einrichten("Testfirma", "PB", PW_PB)
    z = sb.zugangsdatei_lesen(zdatei)
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-EINS"         # zuerst richtet der Verwalter ein
    merk1 = tmp / "Platz1" / "Daten" / "rohrlaser.db"
    merk1.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk1, z, adresse="127.0.0.1")
    sb.anmelden("PB", PW_PB)
    offen.append(Datenbank(merk1))
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-ZWEI"
    daten = tmp / "Platz2" / "Daten"
    merk = daten / "rohrlaser.db"
    merk.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk, z, adresse="127.0.0.1")
    sb.anmelden("AB", PW_AB)
    db = Datenbank(merk)
    offen.append(db)
    ids = {}
    for i in range(40):                 # etwas Masse, damit der Vergleich Voll/Teil aussagt
        name = f"A{i}"
        ids[name] = db.angebot_neu(dict(kunde=f"Kunde {name}", nummer=nummern.neue_nummer(db), bearbeiter="AB"))
    kunde = db.neu("kunden", dict(kundennr="K-1", name="Alt GmbH"))
    uid = {n: str(db.con.execute("SELECT uid FROM angebote WHERE id=?", (i,)).fetchone()[0]) for n, i in ids.items()}
    vorb = nb.spiegel_vorbereiten(db)
    o = daten / nb.ORDNER / nb.SPIEGEL

    # ------------------------------------------------------------------ erster Spiegel voll, dann nichts
    jetzt = datetime.datetime(2026, 12, 28, 11, 0)
    t0 = time.perf_counter()
    e = nb.spiegel_auffrischen(daten, vorb, jetzt=jetzt)
    t_voll = time.perf_counter() - t0
    assert e["art"] == "voll" and e["grund"] == "noch kein Vollspiegel", e
    voll1, meta1 = nb.spiegel_neuester(daten)
    st = nb._json_lesen(o / nb.STAND)
    assert st["voll"] == voll1.name and len(st["angebote"]) == 40 and st["teile"] == [], st.keys()
    e = nb.spiegel_auffrischen(daten, vorb, jetzt=jetzt + datetime.timedelta(hours=2))
    assert e["art"] == "nichts", e
    ok(f"erster Spiegel voll ({meta1['bytes'] / 1e3:.0f} KB, {t_voll:.2f} s), ohne Änderung kein Teil")

    # ------------------------------------------------------------------ Änderungen -> Teil
    db.con.execute("UPDATE angebote SET kunde=? WHERE id=?", ("Kunde A1 geändert", ids["A1"]))
    db.con.commit()
    db.angebot_loeschen(ids["A3"], trotz_schutz=True)
    ids["N1"] = db.angebot_neu(dict(kunde="Neu 1", nummer=nummern.neue_nummer(db), bearbeiter="AB"))
    uid["N1"] = str(db.con.execute("SELECT uid FROM angebote WHERE id=?", (ids["N1"],)).fetchone()[0])
    db.aendern("kunden", kunde, "name", "Neu GmbH")
    warten_statistik("kunden")
    t0 = time.perf_counter()
    e = nb.spiegel_auffrischen(daten, vorb, jetzt=jetzt + datetime.timedelta(hours=4))
    t_teil = time.perf_counter() - t0
    assert e["art"] == "teil", e
    m = nb._json_lesen(nb._teil_angaben(e["pfad"]))
    assert m["angebote"] == 2 and m["geloescht"] == 1 and "kunden" in m["tabellen"], m
    assert not any(t.startswith(("server_", "zg_", "teilen_")) for t in m["tabellen"]), m["tabellen"]
    assert m["voll"] == voll1.name and m["sha256"]
    assert m["bytes"] * 5 < meta1["bytes"], (m["bytes"], meta1["bytes"])
    ok(f"Teil: 2 Angebote (geändert, neu), 1 gelöscht, Tabellen {m['tabellen']}; {m['bytes'] / 1e3:.1f} KB statt "
       f"{meta1['bytes'] / 1e3:.0f} KB voll ({t_teil:.2f} s statt {t_voll:.2f} s)")

    db.con.execute("UPDATE angebote SET kunde=? WHERE id=?", ("Kunde A2 geändert", ids["A2"]))
    db.con.commit()
    db.con.execute("INSERT INTO staffel_stufen (angebot_id, nr) VALUES (?, ?)", (ids["A5"], 1))
    db.con.commit()
    e2 = nb.spiegel_auffrischen(daten, vorb, jetzt=jetzt + datetime.timedelta(hours=6))
    assert e2["art"] == "teil", e2
    m2 = nb._json_lesen(nb._teil_angaben(e2["pfad"]))
    assert m2["angebote"] == 2 and m2["nr"] == 2, m2            # A2 und A5 (nur Staffelstufe dazu)
    assert len(nb.teile_liste(daten, voll1)) == 2
    ok("zweiter Teil: Kopfänderung und neue Staffelstufe erkannt, Kette mit 2 Teilen")

    # ------------------------------------------------------------------ Zeitplan Vollspiegel
    slot = nb.voll_minute("PC-ZWEI")
    morgen = (jetzt + datetime.timedelta(days=1)).replace(hour=0, minute=0)
    vor = morgen + datetime.timedelta(minutes=slot - 1)
    nach = morgen + datetime.timedelta(minutes=slot)
    assert nb.voll_faellig(daten, "PC-ZWEI", vor) is None
    assert nb.voll_faellig(daten, "PC-ZWEI", nach) == "täglicher Vollspiegel"
    assert "26 h" in nb.voll_faellig(daten, "PC-ZWEI", jetzt + datetime.timedelta(hours=27))
    ok(f"Vollspiegel fällig ab {slot // 60}:{slot % 60:02d} am Folgetag (davor Teil), spätestens nach 26 h")

    # ------------------------------------------------------------------ Notbetrieb aus Voll + Teilen
    mit_server = nb.angebote_abdruecke(db.con)
    server.stoppen()
    zst = nb.anlegen(daten, "AB")
    assert zst["teile"] == [e["pfad"].name, e2["pfad"].name] and zst["voll_zeit"] == meta1["zeit"], zst
    assert zst["spiegel_zeit"] == m2["zeit"]
    nbdb = Datenbank(nb.datei(daten))
    offen.append(nbdb)
    lokal = nb.angebote_abdruecke(nbdb.con)
    assert set(lokal) == set(mit_server), (set(lokal) ^ set(mit_server))
    assert uid["A3"] not in lokal and uid["N1"] in lokal
    assert {u: w["abdruck"] for u, w in lokal.items()} == {u: w["abdruck"] for u, w in mit_server.items()}
    assert nbdb.con.execute("SELECT name FROM kunden WHERE kundennr='K-1'").fetchone()[0] == "Neu GmbH"
    assert nbdb.con.execute("SELECT kunde FROM angebote WHERE uid=?", (uid["A2"],)).fetchone()[0] == "Kunde A2 geändert"
    ok("Notbetrieb aus Vollspiegel + 2 Teilen: alle Angebote mit Fingerabdruck wie am Server, Stammdaten neu")

    server.starten()
    db.schliessen()
    offen.remove(db)
    sb.anmelden("AB", PW_AB)
    db = Datenbank(merk)
    offen.append(db)
    b = nb.uebertragen(daten, nbdb, db)
    assert not b["konflikt"] and not b["neu"] and not b["ersetzt"] and not b["fehler"] and not b["geloescht"], b
    ok("Rückübertragung ohne Änderung im Notbetrieb: nichts zu übertragen, kein Konflikt")
    nbdb.schliessen()
    offen.remove(nbdb)
    nb.abschliessen(daten)

    # ------------------------------------------------------------------ beschädigter Teil, neuer Vollspiegel
    kaputt = e2["pfad"].read_bytes()
    e2["pfad"].write_bytes(kaputt[:-5] + b"xxxxx")
    assert [p.name for p, _m in nb.teile_liste(daten, voll1)] == [e["pfad"].name]
    e2["pfad"].write_bytes(kaputt)
    ok("beschädigter Teil (Prüfsumme) beendet die Kette: Stand bis zum Teil davor")
    e3 = nb.spiegel_auffrischen(daten, vorb, jetzt=nach)
    assert e3["art"] == "voll" and e3["grund"] == "täglicher Vollspiegel", e3
    assert not list(o.glob("teil_*")) or all(nb._json_lesen(nb._teil_angaben(t)).get("voll") in
                                             {p.name for p, _m in nb.spiegel_liste(daten)} for t in o.glob("teil_*.gz"))
    assert nb._json_lesen(o / nb.STAND)["teile"] == []
    ok("täglicher Vollspiegel: Stand neu, Teile gehören nur zu behaltenen Vollspiegeln")
    print("Alle Prüfungen des Teilspiegels bestanden.")
finally:
    for d in offen:
        try:
            d.schliessen()
        except Exception as e:      # noqa: BLE001
            print("Hinweis beim Schließen:", e)
    try:
        server.stoppen()
    except Exception as e:      # noqa: BLE001
        print("Hinweis beim Stoppen:", e)
    shutil.rmtree(tmp, ignore_errors=True)
