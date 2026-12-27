"""Performance-Audit Laufzeit (Laptop-Test 29.11.2026, 0.9.577): P-01, P-02, P-05, P-06.

- P-02: Der Server-Dienst (Waechter) baute je Runde zwei neue TLS-Verbindungen auf (≈1.400 je Stunde im
  Server-Protokoll). Jetzt eine gehaltene Verbindung, neu nur nach einem Abbruch.
- P-05: Die Messung „Programmstart“ enthielt die Wartezeit auf Anmeldung und Rückfragen. tempo.Warten zählt die
  Zeit mit offenem modalem Fenster und zieht sie ab.
- P-06: Die Zeile „Speicher N MB“ nennt die letzte Bedienung und die laufenden Abschnitte.
- P-01: Die Angebotsliste, der Server-Puls und der Reiterwechsel melden ihre Schritte als Abschnitte im
  Zeitwächter.
Teil mit PostgreSQL nicht als root und nur mit PostgreSQL-Programmen.

Aufruf: python tests/test_performance_2911.py
"""
import os
import socket
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import pg_lokal, server_betrieb as sb, server_dienst as sd, tempo  # noqa: E402


def ok(text):
    print("OK     " + text)


tmp = Path(tempfile.mkdtemp(prefix="rl_perf_"))

# ---------------------------------------------------------------- P-05: Warten auf Eingaben
modal = [False]
w = tempo.Warten(aktiv=lambda: modal[0])
w._zuletzt = 100.0
w.takt(100.1)
modal[0] = True
w.takt(130.1)       # 30 s Anmeldung
w.takt(140.1)       # 10 s Admin-Passwort
modal[0] = False
w.takt(142.1)
assert abs(w.stoppen() - 40.0) < 1e-6, w.sekunden
ok("P-05: Zeit mit offenem modalem Fenster wird gezählt (40 s), sonst nicht")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser.fenster import Hauptfenster  # noqa: E402

gemessen = []
alt = tempo.messung, tempo.prozess_alter
tempo.messung = lambda art, s, d="": gemessen.append((art, s, d))
tempo.prozess_alter = lambda: 65.0
try:
    tempo.start_warten = tempo.Warten(aktiv=lambda: False)
    tempo.start_warten.sekunden = 52.0

    class Db:
        def anzahl(self, t):
            return 13
    Hauptfenster._start_messen(type("F", (), {"db": Db()})())
    assert gemessen == [("Programmstart", 13.0, "13 Angebote, ohne 52 s Warten auf Eingaben (gesamt 65 s)")], gemessen
    assert tempo.start_warten is None
    gemessen.clear()
    Hauptfenster._start_messen(type("F", (), {"db": Db()})())
    assert gemessen == [("Programmstart", 65.0, "13 Angebote")], gemessen
finally:
    tempo.messung, tempo.prozess_alter = alt
ok("P-05: Programmstart ohne Wartezeit gemessen, Gesamtzeit steht dabei")

# ---------------------------------------------------------------- P-06: Speicher mit Bedienung
zeilen = []
tw = tempo.Waechter(tmp / "Protokoll", schreiben=zeilen.append)
tw.letzte_bedienung = "Klick „Nesting“"
tempo._offen[:] = ["Nesting: Stangen belegen"]
try:
    text = tw.speicher_pruefen(mb=1646)
finally:
    tempo._offen.clear()
assert "1646 MB" in text and "zuletzt: Klick „Nesting“" in text and "läuft: Nesting: Stangen belegen" in text, text
(tmp / "Protokoll").mkdir(exist_ok=True)
(tmp / "Protokoll" / tempo.DATEI).write_text("2026-11-29 20:00:00,000 " + text + "\n", encoding="utf-8")
hoch = tempo.speicher_hoechststand(tmp / "Protokoll")
assert hoch and hoch[0] == 1646 and "Nesting" in hoch[2], hoch
ok("P-06: Speicher-Höchststand nennt die Bedienung und den laufenden Abschnitt, Auswertung liest ihn")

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


PW = "Geheim-PB-123"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
offen = []
try:
    datei = server.einrichten("Testfirma", "PB", PW)

    # ------------------------------------------------------------ P-02: eine Verbindung für alle Runden
    neu = []

    def app_verbinden():
        c = server.programm_verbinden()
        neu.append(c)
        return c
    wd = sd.Waechter(server, app_verbinden, lambda: server.verwalter_verbinden(sb.DATENBANK), "0.9.0", lambda t: None)
    for _ in range(12):
        wd.runde()
    assert len(neu) == 1, f"{len(neu)} Verbindungen in 12 Runden"
    with server.verwalter_verbinden(sb.DATENBANK) as v:     # Abbruch von außen (Netz, Neustart)
        v.execute("SELECT pg_terminate_backend(%s)", (neu[0].info.backend_pid,))
    fehler = 0
    for _ in range(3):
        try:
            wd.runde()
        except Exception:       # noqa: BLE001 - die Runde nach dem Abbruch darf scheitern
            fehler += 1
    assert fehler <= 1 and len(neu) == 2, (fehler, len(neu))
    wd.schliessen()
    assert neu[-1].closed
    ok("P-02: Server-Dienst hält eine Verbindung (12 Runden, 1 Anmeldung), nach Abbruch genau eine neue")

    # ------------------------------------------------------------ P-01: Abschnitte der Angebotsliste
    from rohrlaser import angebot_fenster
    from rohrlaser.datenbank import Datenbank
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-EINS"
    merk = tmp / "PC" / "Daten" / "rohrlaser.db"
    merk.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    sb.anmelden("PB", PW)
    db = Datenbank(merk)
    offen.append(db)
    for i in range(3):
        db.angebot_neu(dict(kunde=f"Kunde {i}"))
    f = Hauptfenster(db, stumm=True)
    alt_fein = angebot_fenster.FEIN
    angebot_fenster.FEIN = 0.0
    tempo._abschnitte.clear()
    try:
        f.angebote.neu_laden()
    finally:
        angebot_fenster.FEIN = alt_fein
    namen = {n for n, _ in tempo._abschnitte}
    assert {"Angebotsliste: Angebote lesen", "Angebotsliste: Reservierungen am Server",
            "Angebotsliste: Tabelle füllen"} <= namen, namen
    assert f.angebote.modell.rowCount() == 3
    f.stumm = True
    f.close()
    ok("P-01: Angebotsliste meldet ihre Schritte (Lesen, Reservierungen, Tabelle) an den Zeitwächter")
finally:
    from rohrlaser import datenspeicher
    for d_ in offen:
        try:
            d_.schliessen()
        except Exception:       # noqa: BLE001
            pass
    datenspeicher.alle_stoppen()
    try:
        server.stoppen()
    except Exception as e:      # noqa: BLE001
        print("Stoppen:", e)

print("\nPerformance-Befunde P-01/P-02/P-05/P-06 gut.")
import qt_beenden  # noqa: E402
qt_beenden.beenden(0)       # ohne Qt-Abbau beenden (Regel für Qt-Tests; CI stürzte sonst beim Aufräumen ab)
