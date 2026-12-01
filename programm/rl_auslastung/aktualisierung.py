"""Update für Rohrlaser Auslastung (ohne Qt) – nur aus einer Update-Datei (.rlupdate), nie aus dem Internet.

Seit 01.12.2026 (Patrick: „Updates nur noch über .rlupdate“, „Programm darf nicht mit dem Internet kommunizieren“)
gibt es keine Online-Suche und keinen GitHub-Download mehr. Die Update-Datei der Auslastung
(Rohrlaser-Auslastung-Update.rlupdate) hat denselben Container wie die der Kalkulation (update_verteilen: ZIP mit
Update.json, Update.json.sig, Paketen), gekennzeichnet als Komponente „auslastung“. Laden, Prüfen und Austauschen
(mit Journal und Zurückstellen bei einem Fehler) übernimmt rohrlaser.update unverändert; hier steht nur, was für
dieses Programm anders ist:

- die Dateiliste gilt nur mit gültiger Signatur (Update.json.sig, derselbe Update-Schlüssel wie die Kalkulation).
  Vor die signierten Bytes kommt zusätzlich KONTEXT: eine Dateiliste der Kalkulation gilt deshalb hier nie und eine
  Liste dieses Programms nie in der Kalkulation,
- die Dateiliste muss für dieses Programm ausgestellt sein (Feld „programm“, Komponente „auslastung“).
- RLA_UPDATE_QUELLE (Tests, Build-Prüfung): Pfad einer Update.json; Adressen werden abgelehnt.

Der Bau (programm/auslastung_update_paket.py, Workflow Auslastung) benutzt erstellen() und signieren().
"""
import datetime
import json
import os
import sys
import time
from pathlib import Path

from rohrlaser import update

from . import NAME, PROGRAMM_ID, VERSION

KOMPONENTE = "auslastung"
DATEINAME = "Rohrlaser-Auslastung-Update.rlupdate"     # Update-Datei, die der Bau neben das ZIP legt
KONTEXT = b"Rohrlaser-Auslastung/1\n"
UpdateFehler, Abbruch, DateiGesperrt = update.UpdateFehler, update.Abbruch, update.DateiGesperrt


def quelle():
    """Feste Quelle aus RLA_UPDATE_QUELLE (Pfad einer Update.json) oder None. Adressen zählen nicht."""
    q = os.environ.get("RLA_UPDATE_QUELLE") or ""
    return q if q and not update.ist_adresse(q) else None


def programmordner():
    """Ordner des fertigen Programms (neben Rohrlaser-Auslastung.exe) oder None beim Start aus dem Quelltext."""
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None


def lokale_liste(ordner):
    return update.lokale_liste(ordner) if ordner else None


def stand_text(liste):
    """„1.7.0 (Stand 12 vom 11.11.2026)“; ohne Dateiliste nur die Version des laufenden Programms."""
    if not liste:
        return VERSION
    datum = liste.get("datum") or ""
    try:
        datum = datetime.date.fromisoformat(datum).strftime("%d.%m.%Y")
    except ValueError:
        pass
    return f"{liste.get('version') or VERSION} (Stand {liste.get('stand')}{' vom ' + datum if datum else ''})"


def signieren(daten, privat, schluessel_id):
    """Inhalt von Update.json.sig zu den exakten Bytes daten (nur im Bau)."""
    return update.signatur_erstellen(KONTEXT + bytes(daten), privat, schluessel_id)


def signatur_pruefen(daten, signatur, schluessel=None):
    schluessel = update.update_schluessel() if schluessel is None else schluessel
    if not schluessel:
        raise UpdateFehler("Im Programm ist kein Update-Schlüssel hinterlegt, Updates sind nicht möglich.")
    update.signatur_pruefen(KONTEXT + bytes(daten), signatur, schluessel)


def online_liste(adresse=None, timeout=15, schluessel=None):
    """Dateiliste aus einem Pfad lesen (ausgepackte Update-Datei); sie gilt nur mit gültiger Signatur und nur für
    dieses Programm. Adressen lehnt update.holen ab."""
    adresse = adresse or quelle()
    if not adresse:
        raise UpdateFehler("Keine Update-Datei gewählt.")
    for versuch in range(2):
        daten = update.holen(adresse, timeout=timeout, grenze=update.LISTE_MAX)
        signatur = update.holen(update.daneben(adresse, update.SIGNATUR), timeout=timeout, grenze=update.SIGNATUR_MAX)
        try:
            signatur_pruefen(daten, signatur, schluessel)
            break
        except UpdateFehler:
            if versuch:
                raise
            time.sleep(0.5)
    try:
        liste = update.Dateiliste(json.loads(daten))
    except (ValueError, TypeError) as e:
        raise UpdateFehler(f"Die Dateiliste {adresse} ist beschädigt: {e}") from e
    update.liste_pruefen(liste, adresse)
    if liste.get("programm") != PROGRAMM_ID:
        raise UpdateFehler(f"Die Dateiliste {adresse} gehört nicht zu {NAME}.")
    update.ziel_pruefen(liste, KOMPONENTE, PROGRAMM_ID, adresse)
    liste.roh, liste.signatur = bytes(daten), bytes(signatur)
    return liste


def datei_liste(datei, arbeit, schluessel=None):
    """Update-Datei (.rlupdate) prüfen: Aufbau (update_verteilen.datei_pruefen), dann nur Dateiliste und Signatur
    nach arbeit auspacken und prüfen – Pakete erst, wenn das Update eingespielt wird (datei_vorbereiten).
    Ergebnis: (Dateiliste, Pfad der Dateiliste)."""
    import shutil

    from rohrlaser import update_verteilen
    shutil.rmtree(arbeit, ignore_errors=True)
    try:
        pfad = update_verteilen.datei_auspacken(datei, arbeit, namen=())
    except update_verteilen.VerteilFehler as e:
        raise UpdateFehler(str(e)) from e
    return online_liste(str(pfad), schluessel=schluessel), str(pfad)


def datei_vorbereiten(datei, arbeit, plan):
    """Die Pakete des Plans aus der Update-Datei auspacken (neben die Dateiliste)."""
    from rohrlaser import update_verteilen
    update_verteilen.datei_auspacken(datei, arbeit, namen=plan["pakete"])


def neuer(online, lokal):
    return update.neuer(online, lokal)


def erstellen(programm, ziel, stand, aenderung="", adresse=""):
    """Bau: Dateiliste und Pakete für den Programmordner schreiben (wie die Kalkulation), mit Namen und Version
    dieses Programms. Ergebnis: Dateiliste (dict)."""
    liste = update.erstellen(programm, ziel, stand, "", aenderung, adresse, komponente=KOMPONENTE)
    liste.update(programm=PROGRAMM_ID, version=VERSION)
    (Path(ziel) / update.DATEILISTE).write_text(json.dumps(liste, indent=1, ensure_ascii=False), encoding="utf-8")
    return liste


def beim_start(ordner):
    """Vor allem anderen: einen unterbrochenen Austausch zurückstellen, Reste des letzten Updates löschen (die alten
    Dateien sind jetzt frei). Fehler stören den Start nicht."""
    if not ordner:
        return
    try:
        update.nach_absturz(ordner)
        update.aufraeumen(ordner)
    except Exception:       # noqa: BLE001 – Aufräumen darf den Start nie verhindern
        pass


def laden(ordner, online, lokal=None, adresse=None, pruefen=None, geladen=None, melden=None, alle=False,
          vorbereiten=None):
    """Prüfen, was sich geändert hat, und nur das auspacken. adresse: Pfad der Dateiliste (ausgepackte Update-Datei).
    vorbereiten(plan) packt vorher die Pakete aus der Update-Datei aus. Ergebnis: dict(online, plan, neu_ordner) für
    austauschen()."""
    adresse = adresse or quelle()
    plan = update.planen(ordner, online, lokal, alle=alle, fortschritt=pruefen)
    if vorbereiten is not None:
        vorbereiten(plan)
    try:
        neu_ordner = update.laden(ordner, adresse, online, plan, geladen, melden=melden)
    except Abbruch:
        raise
    except UpdateFehler:
        update.verwerfen(ordner, download_behalten=True)
        raise
    return dict(online=online, plan=plan, neu_ordner=neu_ordner)


def austauschen(ordner, ausstehend, melden=None):
    """Nach dem Beenden des Programms: warten, bis keine Datei mehr gesperrt ist, dann austauschen. Ergebnis: Liste
    der noch gesperrten Dateien ([] = ausgetauscht). Bei einem Fehler ist alles zurückgestellt (UpdateFehler)."""
    plan = ausstehend["plan"]
    gesperrt = update.warten_bis_frei(ordner, plan, melden=melden)
    if gesperrt:
        return gesperrt
    try:
        update.einspielen(ordner, ausstehend["online"], plan, ausstehend["neu_ordner"])
    except DateiGesperrt as e:
        return list(e.dateien)
    return []


def verwerfen(ordner):
    update.verwerfen(ordner)
