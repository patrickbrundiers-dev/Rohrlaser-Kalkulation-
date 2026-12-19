"""Die Rohrlaser Auslastung als Seite der Kalkulation (A-2026-005 Paket 5, Lückenplan Paket 5 Teil 2, Design
„Eine Auslastung“, Freigabe Patrick 17.12.2026). Ohne Qt: Ort, Öffnen der Datenbank, Rechte.

Einstieg der Kalkulation in den gemeinsamen Auslastungskern programm/rl_auslastung (Entscheidung E-14, Prüfung
tests/test_auslastung_kern.py K3) zusammen mit auslastung_modul_seite.py (Oberfläche, lädt den Arbeitsbereich). Der Kern wird erst geladen, wenn jemand die Seite Fertigung → Auslastung
öffnet und eine Auslastungs-Datenbank verbunden ist (Lazy Load); ein Fehler beim Laden zeigt eine Meldung mit
Diagnose auf der Seite und lässt die übrige Kalkulation unberührt.

Datenbank: dieselbe Datei wie in der eigenständigen Rohrlaser Auslastung (SQLite im gemeinsamen Ordner oder die
Merkdatei des PostgreSQL dieses PCs). Der Ort steht je Arbeitsplatz in der Einstellung 'auslastung_datenbank'
(Serverbetrieb: je Arbeitsplatz eigene Zeile). Ohne Ort zeigt die Seite wie bisher die Prognose der Kalkulation
(auslastung_ansicht.py) mit einem Knopf zum Verbinden. Beide Programme dürfen gleichzeitig auf derselben Datei
arbeiten: Speichern prüft wie zwischen zwei Plätzen der Auslastung auf Änderungen des anderen (Konflikt).

Rechte (Entscheidung D-3): die Rollen der Auslastung für den Windows-Benutzer, wie in der eigenständigen
Auslastung; ist das Zugangssystem der Kalkulation aktiv und kennt es das Einzelrecht (auslastung_planen …), gilt
dessen Antwort. Es werden keine Rechte erweitert.

Ein Schichtplan (Lückenplan Paket 5 Teil 3, Entscheidung D-6 a), Befund 19.12.2026): Ist eine Auslastungs-Datenbank
verbunden, nimmt die Kalkulation die Stunden je Maschine und Tag aus deren Schichtplan (tageskapazitaet, dieselbe
Rechnung wie in der Auslastung: Schichten, Pausen, Wochenwechsel, Samstag, Ausnahmen, Feiertage, Sperrtage,
Nutzungsgrad, Bediener, Wartung). Maschinen, die die Auslastung nicht kennt, und alles ohne Verbindung rechnen wie
bisher mit dem Schichtkalender der Kalkulation. Der Maschinenstundensatz (stundensatz.py) bleibt bei den Stunden je
Arbeitstag der Kalkulation, damit sich kein Preis ändert."""
import datetime
import time
from pathlib import Path

EINSTELLUNG = "auslastung_datenbank"
DATEI = "Auslastung.db"


def ort(db):
    """Pfad der verbundenen Auslastungs-Datenbank oder None."""
    try:
        wert = str(db.einstellung(EINSTELLUNG) or "").strip()
    except Exception:                             # noqa: BLE001 – Einstellungen nicht lesbar: nicht verbunden
        return None
    return Path(wert) if wert else None


def ort_merken(db, pfad):
    """Ort speichern (None oder leer: Verbindung lösen)."""
    db.einstellung_setzen(EINSTELLUNG, str(pfad) if pfad else "")


def pfad_aus_wahl(pfad):
    """Gewählte Datei oder gewählter Ordner -> Pfad der Datenbankdatei. Ein Ordner mit Auslastung.ini nimmt deren
    Eintrag „datenbank“, sonst Daten/Auslastung.db darin bzw. Auslastung.db selbst (wie ort.datenbank)."""
    p = Path(pfad)
    if p.is_dir():
        from rl_auslastung import ort as rla_ort
        if (p / rla_ort.INI).exists():
            return rla_ort.datenbank(p)
        return p / DATEI if (p / DATEI).exists() else p / "Daten" / DATEI
    return p


def rechte_quelle(recht):
    """Zugangssystem der Kalkulation für ein Einzelrecht der Auslastung: True/False, None = Rollen der Auslastung."""
    try:
        from . import zugang_berechtigung as B
        from . import zugang_pruefstelle as Z
    except Exception:                             # noqa: BLE001
        return None
    stelle = getattr(Z, "AKTUELL", None)
    if stelle is None or recht not in B.RECHT:    # Recht der Kalkulation unbekannt: Rollen der Auslastung
        return None
    return bool(stelle.darf(recht))


def oeffnen(pfad, wer=None):
    """Auslastungs-Datenbank öffnen (rl_auslastung.daten.Daten) mit der Rechteprüfung der Kalkulation."""
    from rl_auslastung import daten
    d = daten.Daten(Path(pfad), wer=wer)
    d.rechte_quelle = rechte_quelle
    return d


_MERKER = {}                    # {(Pfad, Tag, Tage): (Zeitpunkt, Ergebnis)}
MERKER_S = 30                   # so lange gilt eine gelesene Tageskapazität (Startseite, Angebot, Seite rechnen oft)


def tageskapazitaet(db, ab, tage):
    """Stunden je Maschine und Tag aus dem Schichtplan der verbundenen Auslastung: dict(stunden={(Maschine, Tag): h},
    maschinen=set, anteil=Nutzungsgrad 0..1, quelle=Text) oder None (nicht verbunden, Datei fehlt, Fehler beim
    Lesen: dann rechnet die Kalkulation wie bisher mit ihrem eigenen Schichtkalender)."""
    p = ort(db)
    if p is None or not p.exists():
        return None
    schluessel = (str(p), ab, int(tage))
    jetzt = time.monotonic()
    alt = _MERKER.get(schluessel)
    if alt is not None and jetzt - alt[0] < MERKER_S:
        return alt[1]
    try:
        from rl_auslastung import rechnung
        adb = oeffnen(p)
        try:
            aus = rechnung.grundlage(adb, ab, 1)
            namen = [m["name"] for m in adb.maschinen()]
            stunden = {}
            for i in range(int(tage)):
                d = ab + datetime.timedelta(days=i)
                for m in namen:
                    stunden[(m, d)] = rechnung.tagesstunden(aus, m, d)
            erg = dict(stunden=stunden, maschinen=set(namen), anteil=aus.get("anteil", 1.0),
                       quelle=f"Schichtplan der Rohrlaser Auslastung ({p.name})")
        finally:
            adb.schliessen()
    except Exception:                             # noqa: BLE001 – Auslastung nicht lesbar: eigener Kalender
        erg = None
    _MERKER.clear()
    _MERKER[schluessel] = (jetzt, erg)
    return erg


def version():
    """Version des Auslastungskerns (für die Anzeige), ohne das Fenster zu laden."""
    try:
        from rl_auslastung import VERSION
        return VERSION
    except Exception:                             # noqa: BLE001
        return ""
