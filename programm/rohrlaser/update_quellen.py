"""Woher das Update kommt: nur noch aus Dateien im eigenen Haus (Patrick 01.12.2026, „Updates nur noch über
.rlupdate“). Zwei Quellen, beide ohne Internet:

- Update-Datei (.rlupdate): vom Benutzer gewählt (USB-Stick, Netzlaufwerk, Download auf einem anderen PC).
- Update-Ordner im Firmennetz: dieselbe Update-Datei, vom Admin ausgepackt bereitgestellt (update_verteilen).

Keine zweite Update-Logik: jede Quelle liefert nur den Pfad einer Dateiliste, alles Weitere (Signatur, Produkt,
Komponente, Prüfsummen, Laden, Austauschen, Zurückstellen) macht update.py. Adressen (http/https) lehnt
update.quelle_pruefen ab; es gibt keine Internetquelle und keinen Rückfall ins Internet mehr.

Einstellungen (nur dieser Arbeitsplatz, Update-Center → Einstellungen):
- update_ordner: Update-Ordner; leer = Unterordner „Updates“ im gemeinsamen Ordner (falls eingerichtet).
- update_beim_start: „nein“ (Vorgabe seit 01.12.2026). „ja“ sieht beim Start nur im Update-Ordner nach (Dateizugriff
  im Firmennetz), nie im Internet.
- update_quelle, update_proxy, update_zertifikat: früher (Internet, Proxy, Firmenzertifikat); werden nicht mehr
  gelesen, migrieren() setzt sie einmalig zurück.

Verlauf: jede Suche mit Ergebnis, jedes Laden und jedes Einspielen steht in Daten/Protokoll/update_verlauf.json
(höchstens VERLAUF_MAX Einträge) und – wenn ein Update-Ordner da ist – als Rückmeldung dieses Platzes dort.

Ohne Qt.
"""
import datetime
import json
import os
import re
import shutil
from pathlib import Path

from . import update, update_verteilen

ORDNER = "ordner"
MODI = ((ORDNER, "Update-Ordner im Firmennetz bzw. Update-Datei (kein Internet)"),)
MIGRIERT = "update_offline"           # Merker: Einstellungen einmal auf den Offline-Betrieb umgestellt (migrieren)
UPDATES = "Updates"                 # Unterordner im gemeinsamen Ordner (Vorgabe für den Update-Ordner)
VERLAUF = "update_verlauf.json"
VERLAUF_MAX = 200


class Quelle:
    """Eine Quelle: art (ordner, datei), name für die Anzeige, ort (Pfad). Adressen lehnt der Konstruktor ab."""
    art = "ordner"

    def __init__(self, ort, name=None):
        self.ort = update.quelle_pruefen(ort)
        self.name = name or self.ort

    def adresse(self):
        """Pfad der Dateiliste (für update.online_liste und update.laden)."""
        return self.ort

    def liste(self):
        """Dateiliste lesen und prüfen (Signatur, Aufbau, Produkt, Komponente) – update.online_liste."""
        return update.online_liste(self.adresse())

    def vorbereiten(self, online, plan):
        """Vor update.laden: was die Quelle braucht, damit die Pakete neben adresse() liegen (Update-Datei)."""

    def paket_holen(self, online, paket, ziel, weiter=None, melden=None):
        """Ein Paket nach ziel (für update_verteilen.bereitstellen)."""
        info = (online.get("pakete") or {}).get(paket) or {}
        update.holen(update.paket_adresse(self.adresse(), online, paket), ziel, weiter,
                     grenze=info.get("groesse", update.PAKET_GROESSE_MAX))

    def sperrliste(self):
        return update.sperrliste_lesen(self.adresse())

    def text(self):
        return {"ordner": "Update-Ordner", "datei": "Update-Datei"}.get(self.art, "Quelle") + f": {self.name}"

    def __repr__(self):
        return f"<Quelle {self.art} {self.ort}>"


class OrdnerQuelle(Quelle):
    art = "ordner"

    def adresse(self):
        p = update_verteilen.liste_im_ordner(self.ort)
        if p is None:
            raise update.UpdateFehler(f"Im Update-Ordner {self.ort} liegt kein Update (Datei {update.DATEILISTE} "
                                      "fehlt oder der Ordner ist nicht erreichbar).")
        return str(p)

    def freigabe(self):
        """Vorgaben des Admins in diesem Ordner (update_verteilen.freigabe_lesen)."""
        return update_verteilen.freigabe_lesen(self.ort)


class DateiQuelle(Quelle):
    """Update-Datei (.rlupdate): Dateiliste und Signatur werden nach arbeit ausgepackt, die gebrauchten Pakete
    erst vor dem Laden (vorbereiten)."""
    art = "datei"

    def __init__(self, ort, arbeit):
        super().__init__(ort, Path(ort).name)
        self.arbeit = Path(arbeit)
        self._liste = None

    def adresse(self):
        if self._liste is None:
            shutil.rmtree(self.arbeit, ignore_errors=True)
            self._liste = str(update_verteilen.datei_auspacken(self.ort, self.arbeit, namen=()))
        return self._liste

    def vorbereiten(self, online, plan):
        update_verteilen.datei_auspacken(self.ort, self.arbeit, namen=plan["pakete"])

    def paket_holen(self, online, paket, ziel, weiter=None, melden=None):
        update_verteilen.datei_auspacken(self.ort, self.arbeit, namen=[paket])
        os.replace(self.arbeit / paket, ziel)
        if weiter:
            weiter(((online.get("pakete") or {}).get(paket) or {}).get("groesse", 0))


# ------------------------------------------------------------------ Einstellungen
def einstellungen(db):
    """Update-Einstellungen dieses Arbeitsplatzes (mit Vorgaben). quelle ist immer „ordner“."""
    def e(name, vorgabe=""):
        try:
            w = db.einstellung(name) if db is not None else None
        except Exception:       # noqa: BLE001 – Datenbank nicht offen
            w = None
        return vorgabe if w in (None, "") else w
    return dict(quelle=ORDNER, ordner=str(e("update_ordner")).strip(), beim_start=e("update_beim_start", "nein") == "ja")


def speichern(db, ordner=None, beim_start=None, quelle=None):
    """Einstellungen speichern. quelle: nur noch „ordner“ (andere Werte -> ValueError)."""
    if quelle is not None and quelle != ORDNER:
        raise ValueError(f"Unbekannte Update-Quelle {quelle} (nur Update-Ordner bzw. Update-Datei)")
    if ordner is not None:
        o = str(ordner).strip()
        if o:
            update.quelle_pruefen(o)        # keine Adresse als Update-Ordner
        db.einstellung_setzen("update_ordner", o)
    if beim_start is not None:
        db.einstellung_setzen("update_beim_start", "ja" if beim_start else "nein")


def migrieren(db):
    """Einmalig (Merker update_offline): alte Internet-Einstellungen auf den Offline-Betrieb umstellen –
    update_beim_start „nein“, update_quelle „ordner“, Proxy/Zertifikat leer, ein als Adresse eingetragener
    Update-Ordner leer. Danach ändert ein weiterer Start nichts mehr (ein später wieder eingeschaltetes
    „beim Start“ bleibt). Ergebnis: Liste der geänderten Einstellungen (leer, wenn nichts zu tun war)."""
    if db is None:
        return []
    try:
        if db.einstellung(MIGRIERT) == "1":
            return []
        geaendert = []
        for name, wert in (("update_beim_start", "nein"), ("update_quelle", ORDNER), ("update_proxy", ""),
                           ("update_zertifikat", "")):
            alt = db.einstellung(name)
            if alt not in (None, "", wert):
                db.einstellung_setzen(name, wert)
                geaendert.append(name)
            elif name == "update_beim_start" and alt in (None, ""):
                db.einstellung_setzen(name, wert)
        if update.ist_adresse(db.einstellung("update_ordner") or ""):
            db.einstellung_setzen("update_ordner", "")
            geaendert.append("update_ordner")
        db.einstellung_setzen(MIGRIERT, "1")
        return geaendert
    except Exception:       # noqa: BLE001 – ohne Datenbank (Lesemodus) beim nächsten Start
        return []


def update_ordner(db):
    """Eingestellter Update-Ordner oder Vorgabe <gemeinsamer Ordner>\\Updates (Serverbetrieb: <Ablage am
    Server>\\Updates); None ohne beides."""
    e = einstellungen(db)
    if e["ordner"]:
        return Path(e["ordner"])
    try:
        from . import teilen
        o = teilen.dateiordner(db)
    except Exception:       # noqa: BLE001
        o = None
    return Path(o) / UPDATES if o else None


def quellen(db):
    """Quellen für „Nach Updates suchen“: nur der Update-Ordner (wenn eingerichtet), sonst keine."""
    o = update_ordner(db)
    if not o:
        return []
    try:
        return [OrdnerQuelle(o)]
    except update.UpdateFehler:
        return []


# ------------------------------------------------------------------ Suche über alle Quellen
def suchen(quellen_liste):
    """Jede Quelle fragen. Ergebnis: dict(beste=(Quelle, Dateiliste) oder None, ergebnisse=[(Quelle, Liste, Fehler)]).
    Beste = höchster Stand mit gültiger Signatur; bei gleichem Stand die erste Quelle."""
    ergebnisse, beste = [], None
    for q in quellen_liste:
        try:
            liste = q.liste()
            ergebnisse.append((q, liste, None))
            if beste is None or int(liste.get("stand") or 0) > int(beste[1].get("stand") or 0):
                beste = (q, liste)
        except update.UpdateFehler as e:
            ergebnisse.append((q, None, str(e)))
    return dict(beste=beste, ergebnisse=ergebnisse)


# ------------------------------------------------------------------ Verlauf
def verlauf_pfad(db):
    try:
        return Path(db.pfad).parent / "Protokoll" / VERLAUF
    except (AttributeError, TypeError):
        return None


def verlauf_lesen(pfad):
    try:
        d = json.loads(Path(pfad).read_text(encoding="utf-8")) if pfad else []
    except (OSError, ValueError):
        return []
    return [e for e in d if isinstance(e, dict)] if isinstance(d, list) else []


def verlauf_schreiben(pfad, **eintrag):
    """Eintrag vorn anfügen (zeit, art, von, nach, quelle, ergebnis, fehler …). Fehler zählen nicht."""
    if not pfad:
        return None
    e = dict(zeit=datetime.datetime.now().isoformat(timespec="seconds"), **eintrag)
    if e.get("fehler"):
        e["fehler"] = re.sub(r"//[^/@\s]*@", "//", str(e["fehler"]))[:1000]     # nie Zugangsdaten im Verlauf
    try:
        alt = verlauf_lesen(pfad)
        Path(pfad).parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(pfad).with_name(Path(pfad).name + ".neu")
        tmp.write_text(json.dumps([e] + alt[:VERLAUF_MAX - 1], ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, pfad)
    except OSError:
        return None
    return e


def letzte_erfolgreiche(pfad):
    """Letzter Eintrag mit ergebnis „ok“ (eingespielt) oder None."""
    return next((e for e in verlauf_lesen(pfad) if e.get("art") == "eingespielt" and e.get("ergebnis") == "ok"), None)
