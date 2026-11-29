"""Serverversion professionell ausbauen, Paket E (Patrick 29.11.2026): Stabilität im Dauerbetrieb.

Mit echtem zentralem Server (nicht als root):
- 12 Plätze arbeiten gleichzeitig (Lastprobe), während der Rechner-Dienst seine Runden dreht und eine Sicherung mit
  Rücksicherungsprobe läuft: keine Fehler, Sicherung gut, Probe gleich;
- Neustart des Servers mitten in der Arbeit: der Arbeitsplatz verbindet sich neu, Speichern geht weiter, nichts fehlt;
- Server bleibt weg: Eingabe wird gemerkt (nicht verloren) und nach der Rückkehr nachgetragen;
- Abbruch beim Heben auf eine neue Version: Server bleibt als alte Version eingetragen (Arbeitsplätze heben nicht
  halb weiter), Protokoll „ABGEBROCHEN“ mit Rückweg; der nächste Start eines Verwalters hebt fertig.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_stabilitaet.py
"""
import datetime
import os
import socket
import sys
import tempfile
import threading
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import VERSION, datenspeicher, pg_lokal, server_betrieb as sb, server_dienst as sd  # noqa: E402
from rohrlaser import server_last, server_sicherung as ss, verbindung_waechter as vw  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK     " + text)


if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen: keine PostgreSQL-Programme")
    sys.exit(0)


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp(prefix="rl_stab_"))
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
merk = tmp / "PC-EINS" / "Daten" / "rohrlaser.db"
offen = []


def oeffnen():
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-EINS"
    sb.anmelden("PB", "Geheim-PB-123")
    db = Datenbank(merk)
    offen.append(db)
    return db


def app():
    c = server.verwalter_verbinden(sb.DATENBANK)
    c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
    return c


try:
    datei = server.einrichten("Testfirma", "PB", "Geheim-PB-123")
    merk.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    db = oeffnen()
    for k in ("Erster Kunde", "Zweiter Kunde"):
        db.angebot_neu(dict(kunde=k))

    # ------------------------------------------------ Last + Dienst + Sicherung gleichzeitig
    w = sd.Waechter(server, app, lambda: server.verwalter_verbinden(sb.DATENBANK), VERSION, lambda t: None)
    halt = threading.Event()
    dienst_fehler = []

    def dienst():
        while not halt.is_set():
            try:
                w.runde()
            except Exception as e:      # noqa: BLE001
                dienst_fehler.append(repr(e))
            halt.wait(0.3)
    sicherung = {}

    def sichern():
        sicherung.update(ss.sichern(server, anlass="Probe", melden=lambda t: None))
    faeden = [threading.Thread(target=dienst, daemon=True), threading.Thread(target=sichern, daemon=True)]
    for f in faeden:
        f.start()
    try:
        b = server_last.lauf(server, plaetze=12, runden=4, melden=lambda t: None, grenze_s=5.0)
    finally:
        faeden[1].join(300)
        halt.set()
        faeden[0].join(10)
    assert not b["fehler"], b["fehler"][:5]
    assert b["bestanden"], b
    assert sicherung.get("gut"), sicherung
    assert not dienst_fehler, dienst_fehler[:3]
    ok(f"12 Plätze × 4 Runden gleichzeitig mit Rechner-Dienst und Sicherung: {b['aktionen']} Aktionen ohne Fehler, "
       f"95 % unter {b['p95_s'] * 1000:.0f} ms, Sicherung mit Probe gut")

    # ------------------------------------------------ Neustart des Servers mitten in der Arbeit
    server.stoppen("fast")
    server.starten()
    assert vw.erreichbar(db), "neu verbinden nach Neustart"
    nr = vw.speichern(db, lambda: db.angebot_neu(dict(kunde="Nach dem Neustart")), "Angebot anlegen")
    assert db.angebot(nr)["kunde"] == "Nach dem Neustart"
    ok("Neustart des Servers: Arbeitsplatz verbindet neu, Speichern geht weiter")

    # ------------------------------------------------ Server bleibt weg: Eingabe gemerkt, später nachgetragen
    server.stoppen("fast")
    try:
        vw.speichern(db, lambda: db.angebot_neu(dict(kunde="Während der Pause")), "Angebot anlegen")
        gemerkt = False
    except vw.SpaeterGespeichert:
        gemerkt = True
    except Exception as e:      # noqa: BLE001 – Server dieses PCs wird evtl. neu gestartet
        raise AssertionError(f"unerwartet: {e!r}") from e
    if gemerkt:
        assert len(vw.ausstehend(db)) == 1
    if not server.laeuft():
        server.starten()
    if gemerkt:
        vw.nachtragen(db)
        assert not vw.ausstehend(db)
    kunden = sorted(a["kunde"] for a in db.angebote())
    assert "Während der Pause" in kunden and "Nach dem Neustart" in kunden and "Erster Kunde" in kunden, kunden
    ok("Server kurz weg: Eingabe " + ("gemerkt und nach der Rückkehr nachgetragen" if gemerkt else
                                       "nach automatischem Neustart gespeichert") + ", nichts verloren")

    # ------------------------------------------------ Abbruch beim Heben
    for d in offen:
        d.con.close()
    offen.clear()
    with server.verwalter_verbinden(sb.DATENBANK) as c:
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        sb.info_setzen(c, programm="0.9.500", sicherung_gut=datetime.datetime.now().isoformat(timespec="seconds"),
                       sicherung_probe="ok")
    alt_anlegen = Datenbank._anlegen

    def kaputt(self):
        alt_anlegen(self)
        self.con.execute("CREATE TABLE stab_halb (x integer)")
        raise RuntimeError("Stromausfall-Probe")
    Datenbank._anlegen = kaputt
    try:
        oeffnen()
        raise AssertionError("Heben trotz Fehler fertig")
    except RuntimeError as e:
        assert "Stromausfall-Probe" in str(e)
    finally:
        Datenbank._anlegen = alt_anlegen
        for d in offen:
            try:
                d.con.close()
            except Exception:       # noqa: BLE001
                pass
        offen.clear()
    with server.verwalter_verbinden(sb.DATENBANK) as c:
        info = sb.info_lesen(c)
        prot = [r[0] for r in c.execute("SELECT text FROM server_protokoll WHERE art='update' ORDER BY id")]
    assert info["programm"] == "0.9.500", info
    assert any("ABGEBROCHEN" in t and "rollback" in t for t in prot), prot
    db = oeffnen()
    assert sb.info_lesen(db.con)["programm"] == VERSION
    assert len(db.angebote()) == 4
    ok("Abbruch beim Heben: Server bleibt auf der alten Version, Protokoll mit Rückweg; nächster Start hebt fertig")
finally:
    for d in offen:
        try:
            d.con.close()
        except Exception:       # noqa: BLE001
            pass
    datenspeicher.alle_stoppen()
    server.stoppen("immediate")
print("alle Prüfungen bestanden")
