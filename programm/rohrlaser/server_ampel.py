"""Server-Ampel und Windows-Ereignisprotokoll (Plan „Serverbetrieb robuster und besser“, Paket S5, Patrick 25.12.2026).

Bis 0.9.830 standen Warnungen zum Server (Sicherung alt, Platte voll, Zertifikat läuft ab, WAL-Archiv hängt) nur in
der Serververwaltung: wer sie nicht öffnete, sah nichts. Jetzt:

* Jeder Platz zeigt rechts in der Statusleiste eine Ampel. Mitarbeiter sehen Farbe und einen Satz, Verwalter
  zusätzlich die Einzelheiten und den Weg zur Lösung (Klick auf die Ampel).
* Der Server-Dienst schreibt jede Warnung einmal ins Windows-Ereignisprotokoll des Server-Rechners (Anwendung,
  Quelle „Rohrlaser-Server“, eigene Ereignis-Nummern), und einen Eintrag „behoben“, wenn sie wieder weg ist. So sieht
  die IT sie mit ihrem vorhandenen Monitoring. Keine Verbindung nach außen, keine Mails vom Server.
* Wird die Platte knapp, nennt die Ampel, was dort Platz belegt (Sicherungen, WAL-Archiv, Ablage, Protokolle).
  Gelöscht wird nichts automatisch.

Stufen (Plan S5): rot = Server weg, Platte unter 5 %, letzte gute Sicherung älter als 48 h; gelb = Sicherung älter
als 26 h, Platte unter 10 %, Zertifikat läuft in unter 90 Tagen ab oder ist fehlerhaft, WAL-Archiv hängt, Server-Dienst
meldet sich nicht. Alles hier ist ohne Netz und ohne Qt: die Werte kommen aus dem Lebenszeichen des Dienstes
(server_zustand) und der Serverinfo, die der Puls im Hintergrund liest.
"""
import datetime
import json
import os
from pathlib import Path

GRUEN, GELB, ROT = "gruen", "gelb", "rot"
_RANG = {GRUEN: 0, GELB: 1, ROT: 2}
SICHERUNG_GELB_H = 26
SICHERUNG_ROT_H = 48
PLATTE_GELB = 0.10
PLATTE_ROT = 0.05
ZERTIFIKAT_GELB_TAGE = 90
DIENST_STILL_S = 3 * 30             # 3 Lebenszeichen (server_dienst.LEBENSZEICHEN_S) ohne Meldung
BELEGT_S = 3600                     # Ordnergrößen höchstens stündlich messen (nur bei knapper Platte)

# Windows-Ereignisprotokoll: eventcreate erlaubt Nummern 1 bis 1000. 200/201 nutzt die Sicherung schon.
EREIGNIS_BEHOBEN = 400
EREIGNIS = {"platte": 410, "sicherung": 420, "zertifikat": 430, "wal": 440}
EREIGNIS_ROT = 1                    # rot: Nummer + 1 (z. B. 411 Platte unter 5 %)

SATZ = {GRUEN: "Server: alles in Ordnung.",
        GELB: "Server: Hinweis für den Verwalter – Sie können normal weiterarbeiten.",
        ROT: "Server: Störung – bitte den Verwalter informieren."}
SATZ_WEG = "Server nicht erreichbar – Eingaben werden gemerkt und nachgetragen."


def _punkt(art, farbe, text, loesung):
    return dict(art=art, farbe=farbe, text=text, loesung=loesung)


def _alter_h(wert, jetzt):
    try:
        return (jetzt - datetime.datetime.fromisoformat(str(wert))).total_seconds() / 3600 if wert else None
    except ValueError:
        return None


def groesse(n):
    for einheit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or einheit == "TB":
            return f"{n:.0f} {einheit}" if einheit == "B" else f"{n:.1f} {einheit}".replace(".", ",")
        n /= 1024


def punkte(dienst, info, jetzt=None):
    """Alle Befunde aus Lebenszeichen (dict mit alter_s oder None) und Serverinfo: [dict(art, farbe, text, loesung)].
    Nur gelbe und rote Punkte; leer = grün."""
    jetzt = jetzt or datetime.datetime.now()
    out = []
    info = info or {}
    if dienst is None:
        out.append(_punkt("dienst", GELB, "Der Server-Dienst hat sich noch nie gemeldet.",
                          "Am Server-Rechner die Aufgabe „Rohrlaser-Server Dienst“ prüfen (--server status)."))
    elif (dienst.get("alter_s") or 0) > DIENST_STILL_S:
        out.append(_punkt("dienst", GELB, f"Der Server-Dienst meldet sich seit {int(dienst['alter_s'] // 60)} min "
                          "nicht; Sicherung, Platte und Zertifikate sind deshalb nicht aktuell geprüft.",
                          "Am Server-Rechner den Dienst „Rohrlaser-Datenbank“ und die Aufgabe „Rohrlaser-Server "
                          "Dienst“ prüfen."))
    d = dienst or {}
    # Platte
    frei, gesamt = d.get("platte_frei"), d.get("platte_gesamt")
    if gesamt and frei is not None and frei < PLATTE_GELB * gesamt:
        farbe = ROT if frei < PLATTE_ROT * gesamt else GELB
        belegt = d.get("belegt") or {}
        was = ", ".join(f"{k} {groesse(v)}" for k, v in sorted(belegt.items(), key=lambda kv: -kv[1]) if v)
        out.append(_punkt("platte", farbe, f"Am Server sind nur noch {groesse(frei)} von {groesse(gesamt)} frei "
                          f"({100 * frei / gesamt:.0f} %)." + (f" Belegt: {was}." if was else ""),
                          "Platz schaffen oder Platte vergrößern. Das Programm löscht nichts von selbst; alte "
                          "Sicherungen nur löschen, wenn eine neuere gute Sicherung und das zweite Ziel stimmen."))
    # Sicherung
    if not info.get("sicherung_zeit"):
        out.append(_punkt("sicherung", ROT, "Es gibt noch keine Serversicherung.",
                          "Am Server-Rechner „--server aufgaben“ einrichten (täglich 22:30) und einmal "
                          "„--server sichern“ ausführen."))
    else:
        h = _alter_h(info.get("sicherung_gut"), jetzt)
        if h is None or h > SICHERUNG_ROT_H:
            out.append(_punkt("sicherung", ROT, "Keine gute Serversicherung in den letzten 48 Stunden"
                              + (f" (letzte gute vor {h / 24:.1f} Tagen)." if h is not None else "."),
                              "In der Serververwaltung „Jetzt sichern“ und danach die Aufgabe „Rohrlaser-Server "
                              "Sicherung“ am Server-Rechner prüfen."))
        elif h > SICHERUNG_GELB_H:
            out.append(_punkt("sicherung", GELB, f"Die letzte gute Serversicherung ist {h:.0f} Stunden alt.",
                              "Die Aufgabe „Rohrlaser-Server Sicherung“ am Server-Rechner prüfen (täglich 22:30)."))
        elif (info.get("sicherung_probe") or "ok") != "ok":
            out.append(_punkt("sicherung", GELB, "Die Rücksicherungsprobe der letzten Sicherung ist misslungen.",
                              "Serververwaltung → Sicherungen: Bericht der letzten Sicherung lesen."))
    # Zertifikate
    z = d.get("zertifikate") or {}
    for t in (z.get("fehler") or []):
        out.append(_punkt("zertifikat", GELB, "Zertifikat: " + t, "Serververwaltung → Zertifikate prüfen."))
    for name, tage in (("Serverzertifikat", z.get("server_tage")), ("Zertifizierungsstelle", z.get("ca_tage"))):
        if isinstance(tage, (int, float)) and tage < ZERTIFIKAT_GELB_TAGE:
            out.append(_punkt("zertifikat", GELB, f"{name} läuft in {int(tage)} Tagen ab.",
                              "Serververwaltung → Zertifikate → erneuern (Arbeitsplätze brauchen dann keinen neuen "
                              "Server-Code, solange die Zertifizierungsstelle bleibt)."))
    # WAL-Archiv (S1)
    w = d.get("wal") or {}
    if w.get("warnen") or w.get("fehler_text"):
        out.append(_punkt("wal", GELB, "WAL-Archiv: " + str(w.get("text") or w.get("fehler_text") or "hängt"),
                          "Am Server-Rechner „--server wal“ ausführen; Platz und Rechte im Ordner WAL-Archiv und "
                          "am zweiten Ziel prüfen."))
    return out


def stufe(dienst, info, verbunden=True, jetzt=None):
    """Ampel: dict(farbe, satz, punkte). verbunden False = Server von diesem Platz aus weg (immer rot)."""
    if not verbunden:
        return dict(farbe=ROT, satz=SATZ_WEG, punkte=[_punkt("verbindung", ROT, SATZ_WEG,
                    "Netz und Server-Rechner prüfen. Nach 2 Minuten bietet das Programm den Notbetrieb an.")])
    p = punkte(dienst, info, jetzt)
    farbe = max((x["farbe"] for x in p), key=_RANG.get, default=GRUEN)
    return dict(farbe=farbe, satz=SATZ[farbe], punkte=p)


def einzelheiten(ampel):
    """Text für Verwalter: je Punkt Befund und Weg zur Lösung."""
    if not ampel["punkte"]:
        return "Alles in Ordnung: Sicherung, Platte, Zertifikate und WAL-Archiv ohne Befund."
    zeilen = []
    for x in sorted(ampel["punkte"], key=lambda x: -_RANG[x["farbe"]]):
        zeilen.append(("● ROT: " if x["farbe"] == ROT else "● GELB: ") + x["text"] + "\n   Lösung: " + x["loesung"])
    return "\n\n".join(zeilen)


def lesen(con):
    """Neuestes Lebenszeichen (mit alter_s) oder None: eine kleine Abfrage für den Puls (Mitarbeiter dürfen lesen)."""
    from . import server_dienst as sd
    r = con.execute(f"SELECT werte, EXTRACT(EPOCH FROM now() - zeit) FROM {sd.ZUSTAND} "
                    "ORDER BY zeit DESC LIMIT 1").fetchone()
    if r is None:
        return None
    try:
        return dict(json.loads(r[0]), alter_s=float(r[1]))
    except (ValueError, TypeError):
        return None


# ------------------------------------------------------------------------------------------------ Server-Dienst
def _ordner_groesse(pfad):
    n = 0
    for wurzel, _, dateien in os.walk(pfad):
        for f in dateien:
            try:
                n += os.stat(os.path.join(wurzel, f)).st_size
            except OSError:
                pass
    return n


def belegt(server):
    """Was am Server Platz belegt (nur messen, nie löschen): {Name: Bytes}."""
    from . import server_dienst as sd
    from . import server_sicherung as ss
    from . import server_wal
    daten = Path(server.daten)
    out = {}
    for name, pfad in (("Sicherungen", ss.ordner(server)), ("WAL-Archiv", server_wal.ordner(server)),
                       ("Ablage", daten / "Ablage"), ("Protokolle", Path(server.pg) / sd.LOG_ORDNER),
                       ("Datenbank", Path(server.pg) / "base")):
        if pfad.is_dir():
            out[name] = _ordner_groesse(pfad)
    log = daten / "pg_server.log"
    if log.is_file():
        out["Protokolle"] = out.get("Protokolle", 0) + log.stat().st_size
    return out


class Melder:
    """Im Server-Dienst: Befunde einmal ins Windows-Ereignisprotokoll schreiben (und „behoben“, wenn weg).
    schreiben(text, typ, nummer) ist austauschbar (Tests); Vorgabe server_sicherung.ereignis. typ: ERROR (rot),
    WARNING (gelb), INFORMATION (behoben)."""

    def __init__(self, schreiben=None):
        self.schreiben = schreiben
        self.stand = {}             # art -> farbe des zuletzt gemeldeten Befunds

    def _schreiben(self, text, typ, nummer):
        if self.schreiben is not None:
            return self.schreiben(text, typ, nummer)
        from . import server_sicherung as ss
        return ss.ereignis(text, nummer=nummer, typ=typ)

    def melden(self, liste):
        """liste: punkte(); Ergebnis: Liste der geschriebenen (nummer, text)."""
        jetzt = {}
        for x in liste:
            if x["art"] in EREIGNIS and _RANG[x["farbe"]] > _RANG[jetzt.get(x["art"], {}).get("farbe", GRUEN)]:
                jetzt[x["art"]] = x
        out = []
        for art, x in jetzt.items():
            if self.stand.get(art) != x["farbe"]:
                nummer = EREIGNIS[art] + (EREIGNIS_ROT if x["farbe"] == ROT else 0)
                text = f"Rohrlaser-Server ({x['farbe'].upper()}): {x['text']} Lösung: {x['loesung']}"
                self._schreiben(text, "ERROR" if x["farbe"] == ROT else "WARNING", nummer)
                out.append((nummer, text))
        for art in [a for a in self.stand if a not in jetzt]:
            text = f"Rohrlaser-Server: behoben – {art} wieder in Ordnung."
            self._schreiben(text, "INFORMATION", EREIGNIS_BEHOBEN)
            out.append((EREIGNIS_BEHOBEN, text))
        self.stand = {a: x["farbe"] for a, x in jetzt.items()}
        return out
