"""Diagnose der Update-Umgebung (Auftrag Patrick 19.11.2026, Punkt 9; seit 01.12.2026 ohne Internet): prüft vor
einem Update, was es braucht, und erklärt jeden Befund so, dass die IT damit arbeiten kann. Exportierbarer Bericht
ohne Passwörter oder Zugangsdaten.

Geprüft wird nur Lokales und das Firmennetz (jede Prüfung einzeln, ein Fehler bricht die anderen nicht ab):
- Programm: installierter Stand, Update-Schlüssel eingebaut, Schreibrecht im Programmordner, freier Speicherplatz.
- Update-Ordner: eingestellt bzw. Vorgabe, erreichbar, Dateiliste vorhanden und gültig signiert, Freigabe.
- Datenbank: Verbindung (SELECT 1) und Schemaversion.
Keine DNS-Abfrage, keine Verbindung ins Internet (Patrick 01.12.2026: „Programm darf nicht mit dem Internet
kommunizieren“).

Ohne Qt.
"""
import datetime
import os
import shutil
import socket
from pathlib import Path

from . import NAME, VERSION, update, update_quellen

OK, WARNUNG, FEHLER, INFO = "ok", "warnung", "fehler", "info"
ZEICHEN = {OK: "OK", WARNUNG: "WARNUNG", FEHLER: "FEHLER", INFO: "INFO"}
PLATZ_MIN = 600 << 20


def _befund(gruppe, name, stufe, text, tipp=""):
    return dict(gruppe=gruppe, name=name, stufe=stufe, text=text, tipp=tipp)


def pruefen(programmordner, db=None, quellen=None, platz=None, **_alt):
    """Alle Prüfungen. Ergebnis: Liste von Befunden dict(gruppe, name, stufe, text, tipp)."""
    b = []
    ordner = Path(programmordner) if programmordner else None
    lokal = update.lokale_liste(ordner) if ordner else None
    b.append(_befund("Programm", "Installierter Stand", INFO, f"{NAME} {update.stand_text(lokal)}"
                     + ("" if lokal else " (ohne Dateiliste: Entwicklung oder sehr alte Version)")))
    b.append(_befund("Programm", "Update-Schlüssel", OK if update.update_schluessel() else FEHLER,
                     "Prüfschlüssel für signierte Updates eingebaut" if update.update_schluessel() else
                     "Kein Prüfschlüssel eingebaut: signierte Updates lassen sich nicht prüfen.",
                     "" if update.update_schluessel() else "Setup bzw. ZIP der aktuellen Version einmal neu einspielen."))
    if ordner:
        try:
            update.schreibrecht_pruefen(ordner)
            b.append(_befund("Programm", "Schreibrecht Programmordner", OK, str(ordner)))
        except update.UpdateFehler as e:
            b.append(_befund("Programm", "Schreibrecht Programmordner", FEHLER, str(e),
                             "Portable Version in einen eigenen Ordner mit Schreibrechten legen (nicht C:\\Programme). "
                             "Das Setup installiert ohnehin ins Benutzerprofil, ohne Administratorrechte."))
        try:
            frei = shutil.disk_usage(ordner).free if platz is None else platz
            b.append(_befund("Programm", "Freier Speicherplatz", OK if frei >= PLATZ_MIN else WARNUNG,
                             f"{frei / 1e9:.1f} GB frei".replace(".", ","),
                             "" if frei >= PLATZ_MIN else "Für ein großes Update werden bis zu 0,6 GB gebraucht."))
        except OSError as e:
            b.append(_befund("Programm", "Freier Speicherplatz", WARNUNG, f"nicht lesbar: {e}"))
    quellen = update_quellen.quellen(db) if quellen is None else quellen
    e = update_quellen.einstellungen(db)
    b.append(_befund("Quellen", "Einstellung", INFO, "Updates nur aus Update-Datei (.rlupdate) oder Update-Ordner, "
                     "kein Internet; Update-Ordner: " + (", ".join(q.ort for q in quellen) or "keiner eingerichtet")
                     + ("; beim Start nachsehen" if e["beim_start"] else "")))
    for q in quellen:
        if q.art == "ordner":
            b.extend(_ordner(q))
    b.append(_netzschutz())
    if db is not None:
        b.extend(_datenbank(db))
    return b


def _netzschutz():
    """Netzschutz (keine Verbindung nach außen): aktiv? abgewiesene Versuche dieses Programmlaufs."""
    from . import netzschutz
    v = netzschutz.versuche()
    if not netzschutz.aktiv():
        return _befund("Netzschutz", "Netzschutz", WARNUNG, "nicht aktiv (nur beim Start aus dem Quelltext)",
                       "Das ausgelieferte Programm setzt den Netzschutz beim Start selbst.")
    if v:
        ziele = ", ".join(sorted({f"{x['ziel']} ({x['ip']})" for x in v})[:5])
        return _befund("Netzschutz", "Netzschutz", WARNUNG, f"aktiv; {len(v)} Verbindung(en) nach außen abgewiesen: {ziele}",
                       "Liegt das Ziel im Firmennetz, das Netz in Netz-intern.txt im Programmordner eintragen.")
    return _befund("Netzschutz", "Netzschutz", OK, "aktiv; keine Verbindung nach außen versucht")


def _ordner(q):
    b = []
    try:
        da = Path(q.ort).is_dir()
    except OSError:
        da = False
    if not da:
        return [_befund("Update-Ordner", q.ort, WARNUNG, "nicht erreichbar oder nicht vorhanden",
                        "Pfad prüfen (Netzlaufwerk verbunden? UNC-Pfad \\\\Server\\Freigabe besser als Laufwerksbuchstabe). "
                        "Der Admin legt das Update dort ab: Update-Center → Verteilen.")]
    try:
        liste = q.liste()
        f = q.freigabe()
        b.append(_befund("Update-Ordner", q.ort, OK, f"{update.stand_text(liste)}, Signatur gültig"
                         + (", Pflicht-Update" if f.get("pflicht") else "")))
    except update.UpdateFehler as e:
        b.append(_befund("Update-Ordner", q.ort, FEHLER if "signiert" in str(e) else WARNUNG, str(e),
                         "Update im Ordner neu bereitstellen (Update-Center → Verteilen)."))
    return b


def _datenbank(db):
    try:
        try:        # Wächter aus dem Datenbank-Umbau (Schritt 5): baut eine abgebrochene Verbindung neu auf
            from . import verbindung_waechter
        except ImportError:
            verbindung_waechter = None
        if verbindung_waechter is not None and hasattr(verbindung_waechter, "erreichbar"):
            if not verbindung_waechter.erreichbar(db):
                raise ConnectionError(getattr(verbindung_waechter, "zustand_text", lambda _d: "nicht erreichbar")(db))
        else:
            db.con.execute("SELECT 1").fetchone()
        from .datenbank import SCHEMA_VERSION
        return [_befund("Datenbank", "Verbindung", OK, f"erreichbar, Schema {SCHEMA_VERSION}")]
    except Exception as e:      # noqa: BLE001
        return [_befund("Datenbank", "Verbindung", FEHLER, f"nicht erreichbar ({type(e).__name__})",
                        "Vor einem Update muss die Datenbank laufen (Sicherung vor dem Update).")]


def zusammenfassung(befunde):
    """'ok', 'warnung' oder 'fehler' (schlechteste Stufe)."""
    stufen = {x["stufe"] for x in befunde}
    return FEHLER if FEHLER in stufen else WARNUNG if WARNUNG in stufen else OK


def bericht(befunde, jetzt=None):
    """Text für die IT (Datei update_diagnose.txt). Enthält keine Passwörter oder Zugangsdaten."""
    jetzt = jetzt or datetime.datetime.now()
    zeilen = [f"Diagnose Update-Umgebung – {NAME} {VERSION}", f"Erstellt: {jetzt:%d.%m.%Y %H:%M}",
              f"Rechner: {os.environ.get('COMPUTERNAME') or socket.gethostname()}",
              f"Gesamt: {ZEICHEN[zusammenfassung(befunde)]}", ""]
    gruppe = None
    for x in befunde:
        if x["gruppe"] != gruppe:
            gruppe = x["gruppe"]
            zeilen += ["", f"== {gruppe} =="]
        zeilen.append(f"[{ZEICHEN[x['stufe']]:7}] {x['name']}: {x['text']}")
        if x.get("tipp"):
            zeilen.append(f"          → {x['tipp']}")
    zeilen += ["", "Updates: nur aus einer Update-Datei (.rlupdate) oder dem Update-Ordner im Firmennetz (SMB, Port 445, "
               "nur intern). Das Programm braucht keine Freigabe ins Internet und baut keine Verbindung nach außen "
               "auf."]
    return "\n".join(zeilen) + "\n"
