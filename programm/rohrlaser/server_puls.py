"""Puls im Hintergrund (Plan „Serverbetrieb robuster und besser“, Paket S3, Patrick 25.12.2026).

Bis 0.9.826 lief der Puls (alle 15 s: Anwesenheit, Reservierungen verlängern, Bearbeiter-Stand, Änderungsverlauf,
Vorgänge der Kollegen, Wiedervorlagen, Sicherungswarnung, Abmeldung durch den Verwalter) im Faden der Oberfläche über
die Verbindung des Programms. Bei „halbem“ Netz (Server antwortet nicht, Verbindung noch nicht als tot erkannt) stand
die Oberfläche dann bis zu 30 s (tcp_user_timeout).

Jetzt trennt server_dialog den Puls in drei Teile:

1. auftrag(): liest nur den Zustand der Oberfläche (offene Angebote, gerade geänderte Stammdatenzeilen …), ohne Netz;
2. arbeiten(): alles mit dem Server, hier im PulsFaden mit eigener Verbindung (nie die der Oberfläche);
3. anwenden(): das Ergebnis in der Oberfläche zeigen (Meldungen, Liste neu, nur Ansehen …), ohne Netz.

Antwortet der Server nicht, wartet nur der Faden; die Oberfläche bleibt bedienbar und schickt keinen neuen Auftrag,
solange der alte läuft. Tests ohne Fenster (fenster.stumm) rechnen arbeiten() direkt mit der Programmdatenbank, damit
sie wie bisher Schritt für Schritt prüfen können.
"""
import datetime
import queue
import threading
import time

from . import db_verbindung

VERSATZ_S = 60          # Uhrabstand zum Server höchstens so oft messen
AMPEL_S = 60            # Server-Ampel (S5) höchstens so oft neu lesen (zwei kleine Abfragen)


class Huelle:
    """Was die Serverfunktionen von einer Datenbank brauchen (con, server, nur_lesen, einstellung), mit eigener
    Verbindung. Einstellungen kommen aus dem Auftrag (gelesen in der Oberfläche), nie über das Netz."""

    def __init__(self, con, server, nur_lesen, einstellungen=None):
        self.con, self.server, self.nur_lesen = con, server, nur_lesen
        self.einstellungen = dict(einstellungen or {})

    def einstellung(self, schluessel, vorgabe=None):
        return self.einstellungen.get(schluessel, vorgabe)


def arbeiten(db, a, merk):
    """Alles, was der Puls am Server tut. db: Programmdatenbank (Tests) oder Huelle (Faden); a: Auftrag aus der
    Oberfläche; merk: dict, das zwischen den Pulsen bleibt (Änderungszähler, Uhrabstand). Ergebnis: dict mit
    ok (Puls angekommen), halte, stand, vorgaenge, notizen, sicherung, ampel, abmeldung, abmelden_ab, versatz,
    fehler.
    VerbindungWeg/DbFehler beim Melden der Anwesenheit -> ok False (Netz weg), die übrigen Teile einzeln."""
    from . import server_dienst
    from . import server_mehrplatz as sm
    out = dict(ok=False, fehler={})
    if a.get("abmelden_ab") is None:        # nur Abmeldungen nach dem Start dieses Programms zählen
        out["abmelden_ab"] = db.con.execute("SELECT now()::text").fetchone()[0]
    else:
        out["abmeldung"] = server_dienst.abmeldung_pruefen(db, a["abmelden_ab"])
        if out["abmeldung"]:
            out["ok"] = True
            return out
    if time.monotonic() - merk.get("versatz_zeit", -1e9) >= VERSATZ_S:
        from . import teilen
        out["versatz"] = teilen._server_versatz(db)
        merk["versatz_zeit"] = time.monotonic()
    out["offen_gemeldet"] = dict(a.get("offen") or {})
    out["halte"] = sm.puls(db, a.get("offen") or {}, a.get("zeilen") or {})
    if out["halte"] is None:                # eine Änderung lief gerade (nur ohne eigenen Faden möglich)
        return out
    out["ok"] = True

    def teil(name, tun):
        try:
            out[name] = tun()
        except db_verbindung.VerbindungWeg:
            raise
        except Exception as e:      # noqa: BLE001 - ein Teil hält die anderen nicht auf
            out["fehler"][name] = str(e)
    if a.get("verlauf_ids"):
        teil("verlauf", lambda: verlauf_erfassen(db, a["verlauf_ids"],
                                                              merk.setdefault("verlauf", {})))
    teil("stand", lambda: repr(sorted(sm.angebote_in_bearbeitung(db).items())))
    from . import server_zusammenarbeit
    teil("vorgaenge", lambda: server_zusammenarbeit.abholen(db))
    if a.get("wiedervorlage"):
        from . import teilen
        heute = datetime.date.fromisoformat(a.get("heute") or datetime.date.today().isoformat())
        teil("notizen", lambda: teilen.notizen(db, offen_nur=True, heute=heute))
    if a.get("sicherung"):
        from . import server_betrieb, server_sicherung
        teil("sicherung", lambda: server_sicherung.zustand(server_betrieb.info_lesen(db.con)))
    if time.monotonic() - merk.get("ampel_zeit", -1e9) >= AMPEL_S:
        from . import server_ampel, server_betrieb
        teil("ampel", lambda: server_ampel.stufe(server_ampel.lesen(db.con), server_betrieb.info_lesen(db.con)))
        merk["ampel_zeit"] = time.monotonic()
    return out



def verlauf_erfassen(db, angebot_ids, merk=None):
    """Änderungen an den hier bearbeiteten Angeboten mit dem eigenen Kürzel in den Änderungsverlauf. merk:
    {Angebots-ID: Änderungszähler} beim letzten Mal – dann nur Angebote, die sich seitdem geändert haben."""
    from . import aenderungsverlauf
    if not angebot_ids or db.nur_lesen or db.con.in_transaction:
        return 0
    try:
        if merk is not None:
            platz = ", ".join("?" * len(angebot_ids))
            zaehler = dict(db.con.execute(f"SELECT angebot_id, n FROM angebot_aenderungen WHERE angebot_id IN "
                                          f"({platz})", tuple(angebot_ids)).fetchall())
            angebot_ids = [i for i in angebot_ids if merk.get(i, -1) != zaehler.get(i)]
            merk.update({i: zaehler.get(i) for i in angebot_ids})
            if not angebot_ids:
                return 0
        with db.con:
            return aenderungsverlauf.erfassen_angebote(db.con, db.server.kuerzel, angebot_ids)
    except db_verbindung.DbFehler:
        return 0


class PulsFaden(threading.Thread):
    """Führt Pulse mit eigener Verbindung aus. Die Oberfläche gibt mit auftrag() einen Puls ab (nur, wenn keiner
    läuft) und holt mit ergebnis() das Ergebnis ab; beides wartet nie. Bricht die Verbindung, baut der nächste Puls
    sie neu auf."""

    def __init__(self, db):
        super().__init__(name="Server-Puls", daemon=True)
        v = db.con.v
        self._zugang, self._passwort = dict(v.zugang), v._passwort
        self.server, self.nur_lesen = db.server, bool(getattr(db, "nur_lesen", False))
        self._auftraege = queue.SimpleQueue()
        self._ergebnisse = queue.SimpleQueue()
        self._halt = threading.Event()
        self.laeuft_seit = None         # monotonic-Zeit des laufenden Pulses (None: keiner)
        self.merk = {}
        self._con = None
        self.verbindungen = 0           # wie oft neu verbunden (Diagnose, Tests)

    def auftrag(self, a):
        """Puls abgeben. False, wenn noch einer läuft (dann wartet die Oberfläche nicht, sondern lässt ihn aus)."""
        if self.laeuft_seit is not None or self._halt.is_set():
            return False
        self.laeuft_seit = time.monotonic()
        self._auftraege.put(a)
        return True

    def ergebnis(self):
        try:
            return self._ergebnisse.get_nowait()
        except queue.Empty:
            return None

    def haengt_s(self):
        """Sekunden, die der laufende Puls schon wartet (0: keiner läuft)."""
        return 0.0 if self.laeuft_seit is None else time.monotonic() - self.laeuft_seit

    def stoppen(self):
        self._halt.set()
        self._auftraege.put(None)

    def _verbindung(self):
        if self._con is None:
            pg = db_verbindung.PostgresVerbindung(self._zugang, self._passwort, nur_lesen=False)
            self._con = db_verbindung.KompatVerbindung(pg)
            self.verbindungen += 1
        return self._con

    def _schliessen(self):
        if self._con is not None:
            try:
                self._con.v.schliessen()
            except Exception as e:      # noqa: BLE001 - Verbindung ohnehin weg
                from . import protokoll
                protokoll.warnung(f"Puls: Verbindung nicht sauber geschlossen: {e}")
            self._con = None

    def run(self):
        while not self._halt.is_set():
            a = self._auftraege.get()
            if a is None or self._halt.is_set():
                break
            try:
                h = Huelle(self._verbindung(), self.server, self.nur_lesen, a.get("einstellungen"))
                erg = arbeiten(h, a, self.merk)
            except Exception as e:      # noqa: BLE001 - Netz weg oder Server neu gestartet: nächster Puls verbindet neu
                self._schliessen()
                erg = dict(ok=False, fehler={"verbindung": str(e)}, weg=isinstance(e, db_verbindung.DbFehler))
            erg["dauer_s"] = round(time.monotonic() - (self.laeuft_seit or time.monotonic()), 2)
            self.laeuft_seit = None
            self._ergebnisse.put(erg)
        self._schliessen()
