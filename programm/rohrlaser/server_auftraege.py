"""Aufträge an den Server-Dienst: nur Infrastruktur, nie Rechnen (Patrick 02.12.2026). Ohne Qt.

Der Server ist reine Infrastruktur: Datenbank, Benutzer und Rechte, Ablage, Sicherung, Updates, Zertifikate. Jede
fachliche Berechnung (STEP-/IGES-Messung, Geometrie, Abwicklung, 3D-Netze, Schneidfolge, Zeiten, Preise, Angebote)
läuft ausschließlich am Arbeitsplatz. Bis 0.9.612 konnte ein „Rechner am Server“ (server_rechnen, Befehl
„--server rechnen“) STEP-Messungen für die Arbeitsplätze übernehmen; das gibt es nicht mehr.

Geblieben sind die zwei Infrastruktur-Aufträge, die eine Verwalterin oder ein Verwalter am Arbeitsplatz an den
Server-Dienst gibt:

- ART_UEBERNAHME („Lokale Daten auf den Server übertragen …“, server_uebertragen),
- ART_SERVER_UPDATE („Server aktualisieren …“ aus einer .rlupdate, server_fernupdate).

Tabellen (legt der Dienst beim Start selbst an, ebenso die Datenpflege, mehrfach aufrufbar):

- AUFTRAEGE (server_auftraege): Auftrag mit Datei(en) relativ zur Ablage, Angaben, Zustand
  (neu → laeuft → fertig/fehler; abbrechen → abgebrochen), Fortschritt, Text, Meldung. Eine CHECK-Bedingung lässt
  nur die Arten aus ARTEN zu: einen Rechenauftrag kann es in der Datenbank gar nicht geben.
- DIENSTE (server_dienste): Lebenszeichen des Dienstes (Name, Version, laufender Auftrag, Aufruf).

Ältere Installationen (bis 0.9.612) haben noch die Tabellen ALT_AUFTRAEGE/ALT_RECHNER, den Trigger
„rl_rechnen_neu“ und die Ordner <Ablage>/STEP-Cache und <Ablage>/_Rechnen. Beim Update wird davon nichts gelöscht
(Kundendaten schützen). altlasten() zeigt sie, altlasten_entfernen() räumt sie kontrolliert weg: nur am
Server-Rechner, nur auf ausdrücklichen Befehl, nach einer Sicherung mit Rücksicherungsprobe und nur, wenn kein
alter Rechner-Dienst mehr läuft. Einzige Übergangsnutzung der alten Tabelle: ein Arbeitsplatz mit dieser Version
aktualisiert einen Server, dessen Dienst noch die alte Version hat (server_fernupdate, Auftrag „server_update“).
"""
import contextlib
import json
import os
import shutil
import socket
import threading
import time
from pathlib import Path

AUFTRAEGE = "server_auftraege"
DIENSTE = "server_dienste"
KANAL = "rl_auftrag"
ART_UEBERNAHME = "uebernahme"
ART_SERVER_UPDATE = "server_update"
ARTEN = (ART_UEBERNAHME, ART_SERVER_UPDATE)
NEU, LAEUFT, FERTIG, FEHLER, ABBRECHEN, ABGEBROCHEN = "neu", "laeuft", "fertig", "fehler", "abbrechen", "abgebrochen"
OFFEN = (NEU, LAEUFT, ABBRECHEN)
LEBENSZEICHEN_S = 15        # so oft meldet sich der Dienst
NEBENBEI_TAKT_S = 5         # Takt der Dienst-Aufgaben (Lebenszeichen, Anmeldeschutz) neben einem Auftrag
DA_S = 45                   # so lange gilt der Dienst nach seinem letzten Lebenszeichen als da
AUFGABE = "Rohrlaser-Server Dienst"         # Windows-Aufgabenplanung (Befehl „--server dienst-laufen“)
BEFEHL = "dienst-laufen"

# Bis 0.9.612 (nur noch für Übergang und kontrolliertes Aufräumen, nie neu angelegt)
ALT_AUFTRAEGE = "server_rechenauftraege"
ALT_RECHNER = "server_rechner"
ALT_AUFGABE = "Rohrlaser-Server Rechner"
ALT_BEFEHL = "rechnen"
ALT_ORDNER = ("STEP-Cache", "_Rechnen")     # in der Ablage am Server: alter gemeinsamer Zwischenspeicher, Eingang
ALT_FUNKTIONEN = ("rl_rechnen_melden()",)
NICHT_MEHR = ("Rechnen am Server gibt es nicht mehr: STEP-Messung, Abwicklung und Kalkulation laufen nur noch am "
              "Arbeitsplatz. Der Server ist reine Infrastruktur.")


class AuftragUngueltig(ValueError):
    """Auftrag mit Angaben, die der Server-Dienst nicht ausführt."""


def sichere_dateien(ablage, dateien):
    """Dateien eines Auftrags: nur relative Pfade, die in der Ablage liegen (Systemaudit SA-03). Ergebnis: [Path]."""
    if not isinstance(dateien, list) or not dateien:
        raise AuftragUngueltig("keine Dateien im Auftrag")
    basis = Path(ablage).resolve()
    out = []
    for r in dateien:
        if not isinstance(r, str) or not r or Path(r).is_absolute() or Path(r).drive or ".." in Path(r).parts:
            raise AuftragUngueltig(f"Datei {str(r)[:60]!r} liegt nicht in der Ablage")
        d = basis / r
        try:
            d.resolve().relative_to(basis)
        except ValueError:
            raise AuftragUngueltig(f"Datei {r[:60]!r} liegt nicht in der Ablage") from None
        out.append(d)
    return out


# ------------------------------------------------------------------------------------------------ Einrichten
def einrichten(con):
    """Tabellen, Trigger und Rechte (als rohrlaser_app; mehrfach aufrufbar). Aufträge legen nur Verwalter an (sie
    haben das Programmkonto); wer nur ansehen darf, sieht das Lebenszeichen des Dienstes."""
    from . import server_betrieb as sb
    arten = ", ".join(f"'{a}'" for a in ARTEN)
    con.execute(f"CREATE TABLE IF NOT EXISTS {AUFTRAEGE} (id BIGSERIAL PRIMARY KEY, art TEXT NOT NULL "
                f"CONSTRAINT {AUFTRAEGE}_nur_infrastruktur CHECK (art IN ({arten})), "
                "schluessel TEXT NOT NULL, dateien TEXT NOT NULL, args TEXT NOT NULL, version TEXT, "
                "zustand TEXT NOT NULL, fortschritt INTEGER DEFAULT 0, gesamt INTEGER DEFAULT 0, text TEXT, "
                "meldung TEXT, kuerzel TEXT, platz TEXT, rechner TEXT, login TEXT, angelegt TIMESTAMPTZ DEFAULT now(), "
                "begonnen TIMESTAMPTZ, fertig TIMESTAMPTZ, zeit TIMESTAMPTZ DEFAULT now())")
    con.execute(f"CREATE INDEX IF NOT EXISTS {AUFTRAEGE}_offen ON {AUFTRAEGE} (zustand, id)")
    con.execute(f"CREATE TABLE IF NOT EXISTS {DIENSTE} (name TEXT PRIMARY KEY, version TEXT, aufruf TEXT, "
                "seit TIMESTAMPTZ, zeit TIMESTAMPTZ, auftrag BIGINT)")
    con.execute("CREATE OR REPLACE FUNCTION rl_auftrag_melden() RETURNS trigger LANGUAGE plpgsql AS $f$ BEGIN "
                f"PERFORM pg_notify('{KANAL}', NEW.zustand || '|' || NEW.id); RETURN NULL; END $f$")
    con.execute(f"DROP TRIGGER IF EXISTS rl_auftrag_neu ON {AUFTRAEGE}")
    con.execute(f"CREATE TRIGGER rl_auftrag_neu AFTER INSERT OR UPDATE OF zustand ON {AUFTRAEGE} FOR EACH ROW "
                "EXECUTE FUNCTION rl_auftrag_melden()")
    # wer den Auftrag wirklich eingereicht hat (Server-Update, Übernahme: nur Verwalter), vom Platz nicht änderbar
    con.execute("CREATE OR REPLACE FUNCTION rl_auftrag_login() RETURNS trigger LANGUAGE plpgsql AS $f$ BEGIN "
                "IF TG_OP = 'INSERT' THEN NEW.login := session_user; ELSE NEW.login := OLD.login; END IF; "
                "RETURN NEW; END $f$")
    con.execute(f"DROP TRIGGER IF EXISTS rl_auftrag_login ON {AUFTRAEGE}")
    con.execute(f"CREATE TRIGGER rl_auftrag_login BEFORE INSERT OR UPDATE ON {AUFTRAEGE} FOR EACH ROW "
                "EXECUTE FUNCTION rl_auftrag_login()")
    con.execute(f'GRANT SELECT ON {DIENSTE} TO "{sb.ROLLE_LESEN}"')


# ------------------------------------------------------------------------------------------------ Arbeitsplatz
def zugang(db):
    """Was der Arbeitsplatz braucht, um selbst zu verbinden und Dateien abzulegen (ohne Datenbank-Objekt) oder None
    (kein Serverbetrieb, keine erreichbare Ablage)."""
    from . import VERSION, teilen
    if not teilen.server(db):
        return None
    p, ok, _ = teilen.ablage_zustand(db)
    if not ok:
        return None
    v = db.con.v
    return dict(zugang=dict(v.zugang), passwort=v._passwort, ablage=str(p), version=VERSION,
                kuerzel=db.server.kuerzel, platz=db.server.platz)


def _pg(z):
    from . import db_verbindung
    return db_verbindung.PostgresVerbindung(z["zugang"], z["passwort"], zeitlimit_ms=0)


def _da(con, tabelle):
    return con.execute("SELECT to_regclass(%s)", (f"public.{tabelle}",)).fetchone()[0] is not None


def dienst_version(con, alt=True):
    """Version des laufenden Server-Dienstes: (Version, alte Tabelle?) oder (None, False). Erst die neue Tabelle;
    alt=True schaut danach in die alte (Dienst bis 0.9.612 – nur damit ein Arbeitsplatz ihn aktualisieren kann)."""
    for tab, ist_alt in ((DIENSTE, False), (ALT_RECHNER, True)):
        if ist_alt and not alt:
            break
        with contextlib.suppress(Exception):
            if not _da(con, tab):
                continue
            r = con.execute(f"SELECT version FROM {tab} WHERE zeit > now() - interval '{DA_S} seconds' "
                            "ORDER BY zeit DESC LIMIT 1").fetchone()
            if r:
                return r[0], ist_alt
    return None, False


def dienst_da(con, version):
    """Anzahl der Dienste dieser Programmversion, die sich in den letzten DA_S Sekunden gemeldet haben."""
    if not _da(con, DIENSTE):
        return 0
    return int(con.execute(f"SELECT count(*) FROM {DIENSTE} WHERE version = %s AND zeit > now() - "
                           f"interval '{DA_S} seconds'", (version,)).fetchone()[0])


def _tabellen(alt):
    return (ALT_AUFTRAEGE, ALT_RECHNER) if alt else (AUFTRAEGE, DIENSTE)


def einreichen(con, art, dateien_rel, args, version, kuerzel="", platz="", alt=False):
    """Auftrag anlegen (con: PostgresVerbindung des Verwalters). alt=True: in die Tabelle eines Dienstes bis
    0.9.612 (nur für ART_SERVER_UPDATE). Ergebnis: id."""
    import hashlib
    if art not in ARTEN or (alt and art != ART_SERVER_UPDATE):
        raise AuftragUngueltig(f"Auftrag {art!r} nimmt der Server-Dienst nicht an")
    tab = _tabellen(alt)[0]
    schl = hashlib.sha256(json.dumps([art, sorted(dateien_rel), list(args), version]).encode("utf-8")).hexdigest()
    spalten = "art, schluessel, dateien, args, version, zustand, gesamt, kuerzel, platz" + (", netze" if alt else "")
    werte = [art, schl, json.dumps(dateien_rel, ensure_ascii=False), json.dumps(list(args), ensure_ascii=False),
             version, NEU, len(dateien_rel), kuerzel, platz] + ([False] if alt else [])
    return int(con.con.execute(f"INSERT INTO {tab} ({spalten}) VALUES ({', '.join(['%s'] * len(werte))}) "
                               "RETURNING id", werte).fetchone()[0])


def zustand(con, auftrag, alt=False):
    """Stand eines Auftrags; „verwaist“ = laufend, aber der Dienst meldet sich seit DA_S nicht mehr (abgestürzt)."""
    tab, dienste = _tabellen(alt)
    r = con.con.execute(f"SELECT a.zustand, a.fortschritt, a.gesamt, a.text, a.meldung, a.rechner, "
                        f"a.zustand = '{LAEUFT}' AND NOT EXISTS (SELECT 1 FROM {dienste} r WHERE r.name = a.rechner "
                        f"AND r.zeit > now() - interval '{DA_S} seconds') FROM {tab} a WHERE a.id = %s",
                        (auftrag,)).fetchone()
    if r is None:
        return None
    return dict(zip(("zustand", "fortschritt", "gesamt", "text", "meldung", "rechner", "verwaist"), r))


def abbrechen(con, auftrag, alt=False):
    """Abbruch wünschen: ein wartender Auftrag ist sofort abgebrochen, ein laufender beim nächsten Blick des Dienstes."""
    tab = _tabellen(alt)[0]
    con.con.execute(f"UPDATE {tab} SET zustand = CASE WHEN zustand = '{NEU}' THEN '{ABGEBROCHEN}' ELSE "
                    f"'{ABBRECHEN}' END, zeit = now() WHERE id = %s AND zustand IN ('{NEU}', '{LAEUFT}')", (auftrag,))


def offen(con, art, alt=False):
    """Offener Auftrag dieser Art (neu oder laufend) oder None."""
    tab = _tabellen(alt)[0]
    if not _da(con.con, tab):
        return None
    r = con.con.execute(f"SELECT id FROM {tab} WHERE art = %s AND zustand IN ('{NEU}', '{LAEUFT}') ORDER BY id "
                        "LIMIT 1", (art,)).fetchone()
    return int(r[0]) if r else None


def status_text(db):
    """Eine Zeile für Daten und Sicherung → Datenbank und die Serververwaltung: Dienst, offene Aufträge, Hinweis auf die alte
    Aufgabe."""
    from . import VERSION
    try:
        da = db.con.execute(f"SELECT count(*), max(CASE WHEN aufruf = '{ALT_BEFEHL}' THEN 1 ELSE 0 END) FROM {DIENSTE} "
                            f"WHERE version = ? AND zeit > now() - interval '{DA_S} seconds'", (VERSION,)).fetchone()
        wartend = db.con.execute(f"SELECT count(*) FROM {AUFTRAEGE} WHERE zustand IN ('{NEU}', '{LAEUFT}')"
                                 ).fetchone()[0]
    except Exception:       # noqa: BLE001 – Tabellen fehlen noch (Dienst mit dieser Version noch nie gestartet)
        da, wartend = (0, 0), 0
    if not da[0]:
        return f"Server-Dienst {VERSION}: meldet sich nicht (am Server Aufgabe „{AUFGABE}“ prüfen); Rechnen nur am " \
               "Arbeitsplatz"
    t = f"Server-Dienst bereit, {wartend} Auftrag/Aufträge offen; Rechnen nur am Arbeitsplatz"
    if da[1]:
        t += (f". Hinweis: am Server läuft noch die alte Aufgabe „{ALT_AUFGABE}“; bitte im Einrichtungs-Assistenten "
              "die Aufgabenplanung neu einrichten")
    return t


# ------------------------------------------------------------------------------------------------ Dienst (Server)
class Dienst:
    """Führt Infrastruktur-Aufträge am Server-Rechner aus und gibt Lebenszeichen. verbinden() -> psycopg-Verbindung
    (autocommit, Rolle rohrlaser_app); ablage: Ablage-Ordner auf diesem Rechner. Startet nie ein Messprogramm."""

    def __init__(self, verbinden, ablage, version, name=None, ausgabe=print, nebenbei=None, aufruf=BEFEHL):
        self.verbinden = verbinden
        self.nebenbei = nebenbei        # weitere Aufgabe je Runde (Wächter, Entwickler-Anmeldung)
        self.ablage = Path(ablage)
        self.version = version
        self.name = name or f"{socket.gethostname()}-{os.getpid()}"
        self.aufruf = aufruf
        self.ausgabe = ausgabe
        self.con = None
        self._zuletzt = -1e9
        self._eingerichtet = False
        self.server = None              # ZentralerServer: für Übernahmen und Server-Update
        self.beenden = False            # nach einem Server-Update: alter Dienst hört auf, Neustart.cmd startet neu
        self._takt = None               # eigener Faden für nebenbei während laufen (30.11.2026)

    def _verbindung(self):
        if self.con is None or self.con.closed:
            self.con = self.verbinden()
            if not self._eingerichtet:      # eigene Tabellen (auch vor der Datenpflege einer neuen Version)
                einrichten(self.con)
                self._eingerichtet = True
            self.con.execute(f"LISTEN {KANAL}")
        return self.con

    def lebenszeichen(self, auftrag=None, sofort=False):
        if not sofort and time.monotonic() - self._zuletzt < LEBENSZEICHEN_S:
            return
        self._verbindung().execute(
            f"INSERT INTO {DIENSTE} (name, version, aufruf, seit, zeit, auftrag) VALUES (%s, %s, %s, now(), now(), "
            f"%s) ON CONFLICT (name) DO UPDATE SET version = excluded.version, aufruf = excluded.aufruf, "
            "zeit = now(), auftrag = excluded.auftrag", (self.name, self.version, self.aufruf, auftrag))
        self._zuletzt = time.monotonic()

    def abmelden(self):
        with contextlib.suppress(Exception):
            self._verbindung().execute(f"DELETE FROM {DIENSTE} WHERE name = %s", (self.name,))

    def holen(self):
        """Nächsten Auftrag dieser Version übernehmen: dict oder None."""
        c = self._verbindung()
        with c.transaction():
            r = c.execute(f"UPDATE {AUFTRAEGE} SET zustand = '{LAEUFT}', begonnen = now(), zeit = now(), rechner = %s "
                          f"WHERE id = (SELECT id FROM {AUFTRAEGE} WHERE zustand = '{NEU}' AND version = %s "
                          "ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING id, dateien, args, art",
                          (self.name, self.version)).fetchone()
        if r is None:
            return None
        return dict(id=int(r[0]), dateien=json.loads(r[1]), args=json.loads(r[2]), art=r[3])

    def _setzen(self, auftrag, **werte):
        teile = ", ".join(f"{k} = %s" for k in werte)
        self._verbindung().execute(f"UPDATE {AUFTRAEGE} SET {teile}, zeit = now() WHERE id = %s",
                                   (*werte.values(), auftrag))

    def einmal(self):
        """Alle wartenden Aufträge ausführen. Ergebnis: Anzahl."""
        n = 0
        self.lebenszeichen(sofort=True)
        if self.nebenbei is not None and not self.takt_laeuft():
            try:
                self.nebenbei()
            except Exception as e:      # noqa: BLE001 – Aufträge gehen trotzdem weiter
                self.ausgabe(f"Dienst: {e}")
        while True:
            a = self.holen()
            if a is None:
                return n
            if a["art"] == ART_UEBERNAHME:       # lokale Daten eines Arbeitsplatzes (server_uebertragen, 29.11.2026)
                from . import server_uebertragen
                server_uebertragen.ausfuehren(self, a, self.server)
            elif a["art"] == ART_SERVER_UPDATE:  # Server vom Arbeitsplatz aus aktualisieren (29.11.2026)
                from . import server_fernupdate
                server_fernupdate.ausfuehren(self, a, self.server)
                if self.beenden:
                    return n + 1
            else:                               # gibt es dank CHECK nicht; trotzdem nie etwas anderes ausführen
                self._setzen(a["id"], zustand=FEHLER, fertig=_jetzt_sql(), meldung=f"Auftrag {a['art']!r} nimmt der "
                             f"Server-Dienst nicht an. {NICHT_MEHR}")
            n += 1

    def takt_laeuft(self):
        return self._takt is not None and self._takt.is_alive()

    def _nebenbei_takt(self, stop):
        """Dienst-Aufgaben (nebenbei) im eigenen Faden alle NEBENBEI_TAKT_S, auch während ein Auftrag läuft (beim
        Server-Update meldete der Dienst sonst minutenlang nichts, Patrick 30.11.2026)."""
        while not stop.is_set() and not self.beenden:
            try:
                self.nebenbei()
            except Exception as e:      # noqa: BLE001 – Aufträge gehen trotzdem weiter
                self.ausgabe(f"Dienst: {e}")
            stop.wait(NEBENBEI_TAKT_S)

    def laufen(self, stop=None):
        """Dauerbetrieb bis stop gesetzt ist: Aufträge ausführen, sonst warten (NOTIFY, spätestens alle 5 s
        nachsehen); nach einem Verbindungsabbruch neu verbinden. Die Dienst-Aufgaben (nebenbei) laufen daneben im
        eigenen Faden."""
        stop = stop or threading.Event()
        if self.nebenbei is not None and not self.takt_laeuft():
            self._takt = threading.Thread(target=self._nebenbei_takt, args=(stop,), name="Dienst-Takt", daemon=True)
            self._takt.start()
        pause = 1.0
        while not stop.is_set() and not self.beenden:
            try:
                self.einmal()
                if self.beenden:
                    break
                for _ in self._verbindung().notifies(timeout=5.0, stop_after=1):
                    pass
                pause = 1.0
            except Exception as e:      # noqa: BLE001 - Netz/Server weg: warten, neu verbinden
                self.ausgabe(f"Dienst: {e} – neuer Versuch in {pause:.0f} s")
                with contextlib.suppress(Exception):
                    if self.con is not None:
                        self.con.close()
                self.con = None
                stop.wait(pause)
                pause = min(pause * 2, 30.0)
        self.abmelden()


def _jetzt_sql():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc)


# ------------------------------------------------------------------------------------------------ Altlasten
def _ordner_groesse(p):
    n, mb = 0, 0.0
    for d in Path(p).rglob("*"):
        with contextlib.suppress(OSError):
            if d.is_file():
                n += 1
                mb += d.stat().st_size / 1e6
    return n, mb


def altlasten(con, ablage):
    """Reste des früheren Rechnens am Server (con: psycopg als rohrlaser_app). Ergebnis: dict(tabellen [(Name,
    Zeilen)], ordner [(Pfad, Dateien, MB)], rechner_aktiv (alter Dienst meldet sich noch))."""
    out = dict(tabellen=[], ordner=[], rechner_aktiv=False)
    for t in (ALT_AUFTRAEGE, ALT_RECHNER):
        if _da(con, t):
            out["tabellen"].append((t, int(con.execute(f"SELECT count(*) FROM {t}").fetchone()[0])))
    if _da(con, ALT_RECHNER):
        out["rechner_aktiv"] = bool(con.execute(f"SELECT count(*) FROM {ALT_RECHNER} WHERE zeit > now() - "
                                                f"interval '{DA_S} seconds'").fetchone()[0])
    for name in ALT_ORDNER:
        p = Path(ablage) / name
        if p.is_dir():
            out["ordner"].append((p, *_ordner_groesse(p)))
    return out


def altlasten_text(a):
    z = []
    for t, n in a["tabellen"]:
        z.append(f"Tabelle {t}: {n} Zeile(n)")
    for p, n, mb in a["ordner"]:
        z.append(f"Ordner {p}: {n} Datei(en), {mb:.1f} MB")
    if not z:
        return "Keine Reste des früheren Rechnens am Server."
    if a["rechner_aktiv"]:
        z.append(f"ACHTUNG: Ein alter Rechner-Dienst meldet sich noch (Aufgabe „{ALT_AUFGABE}“). Erst die Aufgaben im "
                 "Einrichtungs-Assistenten neu einrichten, dann aufräumen.")
    return "\n".join(z)


def altlasten_entfernen(con, ablage, sichern, melden=print):
    """Kontrolliert aufräumen (Befehl „--server altlasten --loeschen“): erst prüfen, dann sichern (sichern() ->
    Ergebnis der Serversicherung mit Rücksicherungsprobe), dann alte Tabellen, Trigger, Funktion und Ordner löschen.
    Bricht ab, wenn ein alter Rechner-Dienst noch läuft oder die Sicherung misslingt. Ergebnis: altlasten() vorher."""
    a = altlasten(con, ablage)
    melden(altlasten_text(a))
    if not a["tabellen"] and not a["ordner"]:
        return a
    if a["rechner_aktiv"]:
        raise RuntimeError(f"Ein alter Rechner-Dienst läuft noch (Aufgabe „{ALT_AUFGABE}“); nichts gelöscht.")
    e = sichern()
    if not (isinstance(e, dict) and e.get("gut")):
        raise RuntimeError("Sicherung vor dem Aufräumen misslungen; nichts gelöscht.")
    melden(f"Sicherung vorher: {Path(e['datei']).name} (Rücksicherungsprobe gut)")
    with con.transaction():
        for t, _n in a["tabellen"]:
            con.execute(f"DROP TABLE IF EXISTS {t}")
        for f in ALT_FUNKTIONEN:
            con.execute(f"DROP FUNCTION IF EXISTS {f}")
    for p, _n, _mb in a["ordner"]:
        shutil.rmtree(p, ignore_errors=True)
    melden("Reste des früheren Rechnens am Server entfernt.")
    return a
