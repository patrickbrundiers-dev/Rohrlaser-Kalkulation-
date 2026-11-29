"""Befunde aus dem Laptop-Test des Serverbetriebs (29.11.2026, Server 0.9.571).

- Befund 10: Ausgaben eines aus der lokalen Datenbank übernommenen Angebots landeten im alten lokalen Angebotsordner.
  Im Serverbetrieb geht jetzt alles in die Ablage am Server; der lokale Ordner kommt einmal mit (nichts
  überschrieben), der Übertragen-Knopf nimmt die Ordner der übertragenen Angebote mit.
- Befund 11: Update 0.9.570 → 0.9.571 erst nach Neustart des Rechner-Dienstes (Sicherung vor dem Update nicht
  angenommen, 10 min Wartezeit, Lesemodus). Die Runde des Dienstes macht die Aufträge auch, wenn ein anderer Teil
  scheitert; nimmt der Dienst die Sicherung nach START_S nicht an, sichert der Arbeitsplatz selbst (pg_dump, geprüft).
- S-01: Schlüssel und Zugangsdaten im Server-Ordner für alle Benutzer lesbar. Der Assistent setzt die Rechte ohne
  Vererbung und prüft sie im Funktionstest.
Teil mit PostgreSQL nicht als root (initdb verweigert root) und nur mit PostgreSQL-Programmen.

Aufruf: python tests/test_server_befunde_2911.py
"""
import os
import socket
import sys
import tempfile
import time
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import angebotsordner, pg_lokal, server_assistent as sa, server_betrieb as sb  # noqa: E402
from rohrlaser import server_dienst as sd, server_update as su, teilen  # noqa: E402


def ok(text):
    print("OK     " + text)


tmp = Path(tempfile.mkdtemp(prefix="rl_bef_"))

# ---------------------------------------------------------------- Befund 10: Angebotsordner mitnehmen
lokal, server_ablage = tmp / "lokal", tmp / "server"
(lokal / "PB-2026-0005 Kunde A" / "Fassung 2").mkdir(parents=True)
(lokal / "PB-2026-0005 Kunde A" / "Kalkulation.pdf").write_text("alt-lokal")
(lokal / "PB-2026-0005 Kunde A" / "Fassung 2" / "Teil.step").write_text("step")
(lokal / "PB-2026-0006 Kunde B").mkdir()
(lokal / "PB-2026-0006 Kunde B" / "Angebot.pdf").write_text("b")
(lokal / "PB-2026-0007 Kunde C").mkdir()
(lokal / "PB-2026-0007 Kunde C" / "Angebot.pdf").write_text("c")
server_ablage.mkdir()
(server_ablage / "PB-2026-0006 Kunde B neu").mkdir()
(server_ablage / "PB-2026-0006 Kunde B neu" / "Angebot.pdf").write_text("server")

o, d = angebotsordner.alle_mitnehmen(lokal, server_ablage, ["PB-2026-0005-2", "PB-2026-0006"])
assert (o, d) == (1, 2), (o, d)          # 0006: Angebot.pdf am Server schon da -> nichts kopiert
assert (server_ablage / "PB-2026-0005 Kunde A" / "Fassung 2" / "Teil.step").read_text() == "step"
assert (server_ablage / "PB-2026-0006 Kunde B neu" / "Angebot.pdf").read_text() == "server", "nie überschrieben"
assert not (server_ablage / "PB-2026-0006 Kunde B").exists(), "vorhandener Ordner (anderer Name) wird benutzt"
assert not (server_ablage / "PB-2026-0007 Kunde C").exists(), "nur die übertragenen Nummern"
assert (lokal / "PB-2026-0005 Kunde A" / "Kalkulation.pdf").read_text() == "alt-lokal", "lokal bleibt"
assert not list(server_ablage.rglob("*.neu"))
assert angebotsordner.alle_mitnehmen(lokal, server_ablage) == (1, 1)    # ohne Nummern: alle (0007 neu)
assert angebotsordner.alle_mitnehmen(lokal, lokal) == (0, 0)
ok("Angebotsordner in die Ablage am Server: Fassungen dabei, nichts überschrieben, vorhandener Ordner, lokal bleibt")

from rohrlaser.fenster import Hauptfenster  # noqa: E402

ablage2 = tmp / "server2"
ablage2.mkdir()
fake = types.SimpleNamespace(db=object(), ablage=lambda: ablage2, ablage_lokal=lambda: lokal)
alt_server, alt_umn = teilen.server, angebotsordner.umnummerieren_offen
angebotsordner.umnummerieren_offen = lambda db, ablage: None
try:
    teilen.server = lambda db: True
    ordner = Hauptfenster.angebot_ordner(fake, dict(nummer="PB-2026-0005", kunde="Kunde A"))
    assert ordner.parent == ablage2, ordner
    assert (ordner / "Kalkulation.pdf").read_text() == "alt-lokal"
    (ordner / "Kalkulation.pdf").write_text("neu-server")
    assert (lokal / "PB-2026-0005 Kunde A" / "Kalkulation.pdf").read_text() == "alt-lokal", "lokal nie überschrieben"
    teilen.server = lambda db: False            # gemeinsamer Ordner ohne Server: wie bisher lokal
    ordner = Hauptfenster.angebot_ordner(fake, dict(nummer="PB-2026-0007", kunde="Kunde C"))
    assert ordner.parent == lokal, ordner
finally:
    teilen.server, angebotsordner.umnummerieren_offen = alt_server, alt_umn
ok("Serverbetrieb: Angebot aus der lokalen Zeit schreibt in die Ablage am Server (Ordner kommt mit), sonst wie bisher")

# ---------------------------------------------------------------- Befund 11: Runde des Dienstes robust
w = sd.Waechter.__new__(sd.Waechter)
gemacht = []


def kaputt(con=None):
    raise RuntimeError("Teil der Runde kaputt")


w._runde_teil = kaputt
w.auftraege_bearbeiten = lambda: gemacht.append(1)
try:
    w.runde()
    raise AssertionError("Fehler verschluckt")
except RuntimeError as e:
    assert "kaputt" in str(e)
assert gemacht == [1], "Aufträge trotz Fehler in der Runde"
w.auftraege_bearbeiten = lambda: (_ for _ in ()).throw(OSError("zweiter"))
try:
    w.runde()
except RuntimeError as e:
    assert "kaputt" in str(e), "der erste Fehler zählt"
ok("Dienst-Runde: Aufträge (Sicherung vor dem Update) laufen auch, wenn ein anderer Teil scheitert")

# ---------------------------------------------------------------- B5-02: Server weg ist kein „Unerwarteter Fehler“
import threading  # noqa: E402

from rohrlaser import db_verbindung, protokoll  # noqa: E402

generisch, gefuehrt = [], []
alt_zeigen, alt_verb = protokoll._zeigen, protokoll.VERBINDUNG
protokoll._zeigen = lambda t, d: generisch.append(t)
protokoll.VERBINDUNG = gefuehrt.append
try:
    anzahl = protokoll.fehler_anzahl

    def werfen(e):
        try:
            raise e
        except BaseException as x:          # noqa: BLE001
            return type(x), x, x.__traceback__
    protokoll._verbindung_zuletzt = 0.0
    protokoll._haken(*werfen(db_verbindung.VerbindungWeg("Verbindung zur Datenbank unterbrochen")))
    assert len(gefuehrt) == 1 and not generisch and protokoll.fehler_anzahl == anzahl
    protokoll._haken(*werfen(db_verbindung.VerbindungWeg("gleich nochmal")))
    assert len(gefuehrt) == 1, "höchstens alle 30 s"
    protokoll._verbindung_zuletzt = 0.0
    try:
        try:
            raise db_verbindung.VerbindungWeg("weg")
        except db_verbindung.VerbindungWeg as e:
            raise RuntimeError("Folgefehler") from e
    except RuntimeError as e:
        protokoll._haken(type(e), e, e.__traceback__)
    assert len(gefuehrt) == 2 and not generisch, "auch als Ursache"
    protokoll._verbindung_zuletzt = 0.0
    t = threading.Thread(target=lambda: protokoll._haken(*werfen(db_verbindung.VerbindungWeg("Cache"))))
    t.start()
    t.join()
    assert len(gefuehrt) == 2 and not generisch, "Hintergrund-Faden: nur Protokoll"
    protokoll._haken(*werfen(ZeroDivisionError("echt")))
    assert len(generisch) == 1 and protokoll.fehler_anzahl == anzahl + 1
finally:
    protokoll._zeigen, protokoll.VERBINDUNG = alt_zeigen, alt_verb
ok("B5-02: Verbindung weg -> geführte Meldung (auch als Ursache, höchstens alle 30 s), Hintergrund nur Protokoll")

# ---------------------------------------------------------------- S-01: Rechte des Server-Ordners
a = sa.Angaben(ordner=r"C:\RohrlaserServer", konto=r"FIRMA\pb")
dateien = sa.geheime_dateien(a)
assert r"C:\RohrlaserServer\ca.key" in dateien and r"C:\RohrlaserServer\pg\server.key" in dateien
assert r"C:\RohrlaserServer\pg_zugang.json" in dateien and any(x.endswith(sb.ZUGANG_DATEI) for x in dateien)
b = sa.rechte_befehl(a)
assert "/inheritance:r" in b and "*S-1-5-18" in b and "*S-1-5-32-544" in b and "*S-1-5-20" in b
assert "FIRMA\\pb" in b and "S-1-5-32-545" in b and "AreAccessRulesProtected" in b
assert "Everyone" not in b and "Users" not in b, "nur SIDs (jede Windows-Sprache)"
for variante in ("standard", "update"):
    a.variante = variante
    titel = [x.titel for x in sa.schritte(a)]
    assert any("absichern" in t for t in titel), (variante, titel)
    sch = next(x for x in sa.schritte(a) if "absichern" in x.titel)
    assert sch.art == "windows" and not sch.pflicht
    assert titel.index(sch.titel) < next(i for i, t in enumerate(titel) if t.startswith("Funktionstest"))
ok("S-01: Assistent setzt Rechte ohne Vererbung (SYSTEM, Administratoren, Dienst, Aufgaben-Konto), auch beim Update")

if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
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


PW = "Geheim-PB-123"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
offen = []
try:
    datei = server.einrichten("Testfirma", "PB", PW)

    # Funktionstest mit (nachgestellter) PowerShell: Prüfung der Rechte läuft mit, Fund wird Warnung
    aufrufe = []

    def ps_gut(befehl):
        aufrufe.append(befehl)
        return "Rechte gut: 6 Ordner/Dateien"

    def ps_offen(befehl):
        raise sa.AssistentFehler("Für alle lesbar: C:\\RohrlaserServer\\ca.key: VORDEFINIERT\\Benutzer")
    fa = sa.Angaben(ordner=str(server.daten), port=server.port, suche=False)
    assert sa.funktionstest(fa, lambda t: None, ps_gut) == [] and "AreAccessRulesProtected" in aufrufe[0]
    w_ = sa.funktionstest(fa, lambda t: None, ps_offen)
    assert len(w_) == 1 and "nicht abgesichert" in w_[0] and "Benutzer" in w_[0], w_
    assert sa.funktionstest(fa, lambda t: None) == []           # ohne Windows: keine Prüfung
    ok("S-01: Funktionstest prüft die Rechte und meldet offene Dateien als Warnung")

    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-EINS"
    merk = tmp / "PC-EINS" / "Daten" / "rohrlaser.db"
    merk.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    sb.anmelden("PB", PW)
    db = Datenbank(merk)
    offen.append(db)
    db.angebot_neu(dict(kunde="Vor der Notsicherung GmbH"))
    with server.verwalter_verbinden(sb.DATENBANK) as c:
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        sb.info_setzen(c, sicherung_gut="2020-01-01T00:00:00")
        sd.einrichten(c)

    # kein Dienst nimmt den Auftrag an: nach START_S sichert der Arbeitsplatz selbst
    su.START_S, su.WARTEN_S = 1, 60
    meldungen = []
    t0 = time.monotonic()
    text = su.vor_heben_sichern(db, "9.9.9", melden=meldungen.append, schlafen=lambda s: time.sleep(0.2))
    assert time.monotonic() - t0 < 20, "nicht 10 min gewartet"
    abbilder = list((merk.parent / "Sicherung").glob("server_*_vor-update*"))
    assert len(abbilder) == 1 and abbilder[0].stat().st_size > 0, abbilder
    assert "Sicherung am Arbeitsplatz" in text and "vollständig" in text, text
    assert any("nimmt die Sicherung nicht an" in m for m in meldungen), meldungen
    a_ = [x for x in sd.auftraege(db, 50) if x["art"] == sd.A_SICHERN][0]
    assert a_["zustand"] == "fehler" and "nicht angenommen" in a_["ergebnis"], a_
    with server.verwalter_verbinden(sb.DATENBANK) as c:
        prot = [r[0] for r in c.execute("SELECT text FROM server_protokoll WHERE art = 'update' ORDER BY id")]
    assert any("Sicherung am Arbeitsplatz" in t for t in prot), prot
    ok("Befund 11: Dienst nimmt die Sicherung nicht an -> Notsicherung am Arbeitsplatz (geprüft), Auftrag "
       "zurückgenommen, Protokoll; kein 10-min-Warten")

    # START_S nicht kleiner als die Wartezeit: wie bisher nur warten (kein Heben ohne Sicherung)
    su.START_S, su.WARTEN_S = 120, 2
    try:
        su.vor_heben_sichern(db, "9.9.9", schlafen=lambda s: time.sleep(0.2))
        raise AssertionError("ohne Sicherung weiter")
    except su.UpdateFehler as e:
        assert "nicht innerhalb" in str(e), e
    ok("kurze Wartezeit ohne Dienst: weiterhin klare Meldung, kein Heben ohne Sicherung")
finally:
    for d_ in offen:
        try:
            d_.con.close()
        except Exception:       # noqa: BLE001
            pass
    try:
        server.stoppen()
    except Exception as e:      # noqa: BLE001
        print("Stoppen:", e)

print("\nAlle Befunde 10/11/S-01 gut.")
