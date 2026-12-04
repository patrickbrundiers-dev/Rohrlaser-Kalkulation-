"""Lizenz: signierte Lizenzdatei prüfen, Rechner-ID, Zustand (Admin, gültig, läuft bald ab, Kulanz, Lesemodus).

Offline: Eine Lizenzdatei (.lizenz) ist JSON {"format": 1, "inhalt": {…}, "signatur": "Base64"}. Signiert ist der
Inhalt in fester Form (kanonisch(): sortierte Schlüssel, ohne Leerzeichen, UTF-8) mit Ed25519. Der private Schlüssel
liegt nur bei Patrick im Lizenz-Werkzeug (werkzeuge/lizenz_werkzeug.py), die öffentlichen Schlüssel stehen in
lizenz_schluessel.py. Wer am Inhalt etwas ändert (z. B. das Ablaufdatum), macht die Signatur ungültig.

Lizenzarten: admin (unbefristet, Rechner Pflicht), benutzer und test (Ablaufdatum Pflicht). Zustände siehe
ermitteln(). Eine Admin-Lizenz kann das Admin-Passwort als Hash enthalten (Feld admin_passwort, passwort.py): Dann gilt
nur dieses (ändern = neue Admin-Lizenz), sonst wie bisher das Passwort der Einstellungen. Passwort vergessen: ein
Notfallcode aus dem Lizenz-Werkzeug (signiert, nur für einen Rechner, Ausstelltag und Folgetag) schaltet einmal frei. Eine abgelaufene oder fehlende Lizenz sperrt nie die Daten, sondern schaltet in den Lesemodus –
und das auch erst ab DURCHSETZUNG_AB (Einführung in zwei Stufen, Plan Abschnitt 13). Sind eigene Programmdateien
verändert (echtheit.py), gilt dasselbe wie ohne Lizenz.

Gegen eine zurückgestellte Uhr merkt sich das Programm das späteste gesehene Datum (Lizenz/zeit.json und die
Einstellung lizenz_zuletzt in der Datendatei, es zählt der größere Wert). Die Sperrliste (Widerruf) kommt signiert
mit der Update-Datei bzw. aus dem Update-Ordner (kein Internet, 01.12.2026) und wird in Lizenz/sperrliste.json
gespeichert.

Ohne Qt; alle Prüfungen sind reine Funktionen mit den Parametern jetzt/heute und schluessel, damit sie testbar sind.
"""
import base64
import datetime
import hashlib
import json
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .passwort import ist_hash
from .passwort import pruefen as pruefen_passwort

FORMAT = 1
ARTEN = ("admin", "benutzer", "test")
WARNUNG_TAGE = 30          # so viele Tage vor Ablauf: gelber Hinweis in der Statusleiste
WARNUNG_START_TAGE = 7     # so viele Tage vor Ablauf: zusätzlich Hinweis beim Start
KULANZ_TAGE = 14           # so lange nach Ablauf: noch voller Zugriff, roter Hinweis
UHR_TOLERANZ_TAGE = 2      # Uhr darf so weit hinter dem spätesten gesehenen Datum liegen
STANDARD_MONATE = 3        # Vorgabe-Laufzeit einer Benutzerlizenz im Lizenz-Werkzeug (E2: 6, Patrick 23.10.: kürzer)
TEST_TAGE = 30             # Vorgabe-Laufzeit einer Testlizenz
ADMIN_RECHNER_MAX = 3      # Admin-Lizenz: bis zu 3 Rechner (Entscheidung E6)

# Einführung in zwei Stufen: vor DURCHSETZUNG_AB Stufe 1 (nur Hinweis, keine Sperre), ab diesem Tag Stufe 2
# (Lesemodus ohne gültige Lizenz; Patrick 30.10.2026 „b“, Termin aus E10: frühestens 4 Wochen nach Stufe 1). Es zählt
# das späteste je gesehene Datum, eine zurückgestellte Uhr verschiebt den Tag nicht. DURCHSETZUNG = False schaltet
# die Stufe 2 ganz ab, falls etwas schiefgeht (per Update).
DURCHSETZUNG = True
DURCHSETZUNG_AB = datetime.date(2026, 11, 20)
STICHTAG = DURCHSETZUNG_AB.strftime("%d.%m.%Y")   # Text im Hinweis der Stufe 1

ORDNER = "Lizenz"
AKTIV = "aktiv.lizenz"
SPERRLISTE = "sperrliste.json"
ZEIT = "zeit.json"
ERSETZT = "ersetzt.json"   # Lizenz-IDs, die eine geladene Lizenz ersetzt hat (Feld ersetzt): nie wieder laden
ALT = "alt"
EINSTELLUNG_ZULETZT = "lizenz_zuletzt"
NOTFALL = "NF"            # Notfallcode NF-<Schlüssel>-<JJJJMMTT>-<Signatur>, gilt am Ausstelltag und am Folgetag
EMAIL = "patrick.brundiers@gmail.com"    # Empfänger der E-Mail „Lizenz anfragen“ im Lizenzdialog


class LizenzFehler(ValueError):
    """Lizenzdatei ungültig (Text für den Benutzer)."""


# ------------------------------------------------------------------ Signatur
def kanonisch(inhalt):
    """Feste Form des Inhalts, die signiert wird: Leerzeichen und Reihenfolge in der Datei ändern nichts."""
    return json.dumps(inhalt, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _oeffentlich(text):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(text))


def oeffentlich_text(privat):
    """Öffentlicher Schlüssel (Base64 der 32 Byte) zu einem privaten Ed25519-Schlüssel."""
    from cryptography.hazmat.primitives import serialization
    return base64.b64encode(privat.public_key().public_bytes(serialization.Encoding.Raw,
                                                             serialization.PublicFormat.Raw)).decode("ascii")


def signieren(inhalt, privat):
    """Signatur (Base64) zum Inhalt; privat: Ed25519PrivateKey (nur im Lizenz-Werkzeug und in den Tests)."""
    return base64.b64encode(privat.sign(kanonisch(inhalt))).decode("ascii")


def signatur_gueltig(inhalt, signatur, schluessel_id, schluessel):
    """True, wenn die Signatur mit dem öffentlichen Schlüssel schluessel_id aus schluessel passt."""
    from cryptography.exceptions import InvalidSignature
    text = (schluessel or {}).get(schluessel_id)
    if not text or not isinstance(signatur, str):
        return False
    try:
        _oeffentlich(text).verify(base64.b64decode(signatur, validate=True), kanonisch(inhalt))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def standard_schluessel():
    from .lizenz_schluessel import SCHLUESSEL
    return SCHLUESSEL


# ------------------------------------------------------------------ Rechner-ID
def _machine_guid():
    if sys.platform == "win32":
        import winreg
        for zugriff in (winreg.KEY_READ | winreg.KEY_WOW64_64KEY, winreg.KEY_READ):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                                    zugriff) as k:
                    return str(winreg.QueryValueEx(k, "MachineGuid")[0])
            except OSError:
                continue
        return ""
    for pfad in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            return Path(pfad).read_text(encoding="ascii").strip()
        except OSError:
            continue
    return ""


def rechner_id(roh=None):
    """Rechner-ID RL-XXXX-XXXX-XXXX-XXXX: SHA-256 von 'rohrlaser|' + MachineGuid (Windows) bzw. /etc/machine-id,
    davon 16 Hexzeichen. Die echte Kennung wird nicht preisgegeben. Leer, wenn sie sich nicht lesen lässt."""
    roh = _machine_guid() if roh is None else roh
    if not roh:
        return ""
    h = hashlib.sha256(("rohrlaser|" + roh.strip().lower()).encode("utf-8")).hexdigest()[:16].upper()
    return "RL-" + "-".join(h[i:i + 4] for i in range(0, 16, 4))


def id_normal(text):
    """Rechner-ID in der Schreibweise RL-XXXX-… (Groß, ohne Leerzeichen), für den Vergleich."""
    return "".join(str(text or "").split()).upper()


# ------------------------------------------------------------------ Lizenzdatei
def _datum(wert, name):
    try:
        return datetime.date.fromisoformat(str(wert))
    except ValueError:
        raise LizenzFehler(f"Feld {name} ist kein Datum ({wert!r}).") from None


def lesen(quelle):
    """Lizenzdatei (Pfad, Text oder dict) als dict; LizenzFehler, wenn es kein JSON-Objekt ist."""
    if isinstance(quelle, dict):
        return quelle
    try:
        text = Path(quelle).read_text(encoding="utf-8-sig") if isinstance(quelle, Path) else str(quelle)
        daten = json.loads(text)
    except OSError as e:
        raise LizenzFehler(f"Lizenzdatei lässt sich nicht lesen: {e}") from None
    except ValueError:
        raise LizenzFehler("Das ist keine Lizenzdatei (kein gültiges JSON).") from None
    if not isinstance(daten, dict):
        raise LizenzFehler("Das ist keine Lizenzdatei.")
    return daten


def pruefen(quelle, schluessel=None):
    """Prüft Aufbau und Signatur einer Lizenzdatei, unabhängig von Datum und Rechner. Ergebnis: Inhalt (dict);
    LizenzFehler mit Begründung, wenn sie ungültig ist."""
    daten = lesen(quelle)
    if "format" not in daten or "inhalt" not in daten:
        raise LizenzFehler("Das ist keine Lizenzdatei (Format oder Inhalt fehlt).")
    if daten.get("format") != FORMAT:
        raise LizenzFehler("Lizenz für eine neuere Programmversion – bitte das Programm aktualisieren.")
    inhalt = daten["inhalt"]
    if not isinstance(inhalt, dict):
        raise LizenzFehler("Lizenzinhalt fehlt.")
    schluessel = standard_schluessel() if schluessel is None else schluessel
    sid = inhalt.get("schluessel_id")
    if sid not in schluessel:
        raise LizenzFehler(f"Lizenz mit unbekanntem Schlüssel {sid!r} – bitte das Programm aktualisieren.")
    if not signatur_gueltig(inhalt, daten.get("signatur"), sid, schluessel):
        raise LizenzFehler("Signatur ungültig: Die Lizenzdatei wurde verändert oder stammt nicht von Patrick.")
    art = inhalt.get("art")
    if art not in ARTEN:
        raise LizenzFehler(f"Unbekannte Lizenzart {art!r}.")
    if not inhalt.get("lizenz_id"):
        raise LizenzFehler("Lizenz-ID fehlt.")
    rechner = inhalt.get("rechner")
    if not isinstance(rechner, list):
        raise LizenzFehler("Feld rechner muss eine Liste sein.")
    if inhalt.get("gueltig_ab"):
        _datum(inhalt["gueltig_ab"], "gueltig_ab")
    bis = inhalt.get("gueltig_bis")
    if art == "admin":
        if not rechner:
            raise LizenzFehler("Eine Admin-Lizenz muss an Rechner gebunden sein.")
        if len(rechner) > ADMIN_RECHNER_MAX:
            raise LizenzFehler(f"Eine Admin-Lizenz gilt für höchstens {ADMIN_RECHNER_MAX} Rechner.")
        if bis:
            _datum(bis, "gueltig_bis")
        if inhalt.get("admin_passwort") and not ist_hash(inhalt["admin_passwort"]):
            raise LizenzFehler("Admin-Passwort in der Lizenz ist kein gültiger Hash.")
    else:
        if inhalt.get("admin_passwort"):
            raise LizenzFehler("Nur eine Admin-Lizenz darf ein Admin-Passwort enthalten.")
        if not bis:
            raise LizenzFehler("Eine Benutzer- oder Testlizenz braucht ein Ablaufdatum.")
        _datum(bis, "gueltig_bis")
    return inhalt


def ist_test(inhalt):
    return bool(inhalt) and (inhalt.get("art") == "test" or bool(inhalt.get("test")))


# ------------------------------------------------------------------ Notfallcode
def _notfall_inhalt(rechner, datum, sid):
    return dict(art="notfall", rechner=id_normal(rechner), datum=datum.isoformat(), schluessel_id=sid)


def notfallcode(rechner, datum, privat, sid):
    """Notfallcode (Lizenz-Werkzeug): Admin-Passwort vergessen. Signatur über Rechner-ID und Datum, Base64url."""
    sig = privat.sign(kanonisch(_notfall_inhalt(rechner, datum, sid)))
    return f"{NOTFALL}-{sid}-{datum:%Y%m%d}-" + base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")


def notfallcode_gueltig(text, rechner, heute=None, schluessel=None, spaetestes=None):
    """True, wenn text ein gültiger Notfallcode für diesen Rechner ist (Ausstelltag oder Folgetag). spaetestes =
    spätestes bisher gesehenes Datum (spaetestes_datum): gilt statt heute, wenn es später ist – eine zurückgestellte
    Uhr macht einen alten Code nicht wieder gültig (Fehlersuche 25.10.2026)."""
    teile = "".join(str(text or "").split()).split("-", 3)
    if len(teile) != 4 or teile[0].upper() != NOTFALL or not rechner:
        return False
    _, sid, tag, sig = teile
    try:
        datum = datetime.datetime.strptime(tag, "%Y%m%d").date()
        roh = base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4))
    except ValueError:
        return False
    heute = heute or datetime.date.today()
    if spaetestes is not None and spaetestes > heute:
        heute = spaetestes
    if not 0 <= (heute - datum).days <= 1:
        return False
    schluessel = standard_schluessel() if schluessel is None else schluessel
    return signatur_gueltig(_notfall_inhalt(rechner, datum, sid), base64.b64encode(roh).decode("ascii"), sid,
                            schluessel)


# ------------------------------------------------------------------ Sperrliste
def sperrliste_pruefen(quelle, schluessel=None):
    """Signierte Sperrliste {"stand": n, "gesperrt": [...], "schluessel_id": "K1", "signatur": "…"}. Ergebnis: dict
    ohne Signatur oder None, wenn sie fehlt oder ungültig ist (eine ungültige Liste zählt nicht)."""
    try:
        daten = lesen(quelle)
    except LizenzFehler:
        return None
    inhalt = {k: v for k, v in daten.items() if k != "signatur"}
    if not isinstance(inhalt.get("stand"), int) or not isinstance(inhalt.get("gesperrt"), list):
        return None
    schluessel = standard_schluessel() if schluessel is None else schluessel
    if not signatur_gueltig(inhalt, daten.get("signatur"), inhalt.get("schluessel_id"), schluessel):
        return None
    return inhalt


def sperrliste_signieren(stand, gesperrt, privat, schluessel_id):
    inhalt = dict(stand=int(stand), gesperrt=sorted(set(gesperrt)), schluessel_id=schluessel_id)
    return dict(inhalt, signatur=signieren(inhalt, privat))


def sperrliste_uebernehmen(ordner, quelle, schluessel=None):
    """Neue Sperrliste speichern, wenn sie gültig ist und einen größeren Stand hat als die vorhandene. Ergebnis:
    True, wenn übernommen. Eine ältere Liste ersetzt nie eine neuere."""
    neu = sperrliste_pruefen(quelle, schluessel)
    if neu is None:
        return False
    alt = sperrliste_pruefen(Path(ordner) / SPERRLISTE, schluessel)
    if alt is not None and alt["stand"] >= neu["stand"]:
        return False
    daten = lesen(quelle)
    _schreiben(Path(ordner) / SPERRLISTE, json.dumps(daten, indent=1, ensure_ascii=False))
    return True


# ------------------------------------------------------------------ Zeit
def spaetestes_datum(ordner, db_wert=None):
    """Spätestes bisher gesehenes Datum aus Lizenz/zeit.json und der Einstellung lizenz_zuletzt (größerer Wert)."""
    werte = []
    try:
        werte.append(datetime.date.fromisoformat(json.loads(
            (Path(ordner) / ZEIT).read_text(encoding="utf-8"))["zuletzt"]))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        if db_wert:
            werte.append(datetime.date.fromisoformat(str(db_wert)))
    except ValueError:
        pass
    return max(werte) if werte else None


def uhr_zurueck(heute, spaetestes):
    """True, wenn heute mehr als UHR_TOLERANZ_TAGE vor dem spätesten gesehenen Datum liegt."""
    return spaetestes is not None and (spaetestes - heute).days > UHR_TOLERANZ_TAGE


def zeit_merken(ordner, heute, spaetestes=None):
    """Spätestes Datum fortschreiben (nie zurück). Ergebnis: das neue späteste Datum (ISO-Text)."""
    neu = max(d for d in (heute, spaetestes) if d is not None)
    try:
        _schreiben(Path(ordner) / ZEIT, json.dumps(dict(zuletzt=neu.isoformat())))
    except OSError:
        pass
    return neu.isoformat()


# ------------------------------------------------------------------ Zustand
@dataclass
class Zustand:
    """Ergebnis von ermitteln(). stufe: admin, gueltig, bald, kulanz, lesemodus. nur_lesen: Grund (Text) oder
    leer. hinweis: Text für Statusleiste/Lizenzdialog, farbe: '', 'gelb', 'rot'."""
    stufe: str
    rechner_id: str = ""
    inhalt: dict = field(default_factory=dict)
    grund: str = ""          # warum keine gültige Lizenz (auch in Stufe 1 ohne Sperre)
    hinweis: str = ""
    farbe: str = ""
    tage_rest: int = None    # bis Ablauf (negativ: abgelaufen seit)
    start_hinweis: bool = False
    durchsetzung: bool = False
    admin_aus: bool = False  # Admin-Lizenz, aber Passwort beim Start nicht eingegeben: wie eine Benutzerlizenz
    hauptadmin: bool = False  # angemeldet mit der Hauptadmin-Lizenz (hauptadmin.py): ohne Rechner-ID, alle Rechte
    entwickler: bool = False  # Sitzung mit Entwickler-Ausweis (zugang_anmeldung): Lizenz der Installation gilt nicht

    @property
    def admin(self):
        return self.stufe == "admin" and not self.admin_aus

    @property
    def test(self):
        return ist_test(self.inhalt) and self.stufe != "lesemodus"

    @property
    def nur_lesen(self):
        """Grund des Lesemodus oder '' (voller Zugriff)."""
        return self.grund if (self.stufe == "lesemodus" and self.durchsetzung) else ""

    def darf(self, funktion="alle"):
        """True, wenn die Funktion freigeschaltet ist (Lesemodus: nichts Schreibendes). Feld funktionen ist für
        spätere Zusatzmodule vorbereitet; heute gilt immer ['alle']."""
        if self.hauptadmin or self.entwickler:  # Hauptadmin/Entwickler: alle Funktionen, auch künftige Module
            return True
        if self.nur_lesen:
            return False
        if self.stufe == "lesemodus":     # Stufe 1: ohne Lizenz trotzdem alles
            return True
        f = self.inhalt.get("funktionen") or ["alle"]
        return "alle" in f or funktion in f


def _datum_text(d):
    return d.strftime("%d.%m.%Y")


def durchsetzung_aktiv(heute=None, spaetestes=None):
    """True ab Stufe 2: DURCHSETZUNG an und das heutige bzw. späteste gesehene Datum ab DURCHSETZUNG_AB."""
    tage = [d for d in (heute or datetime.date.today(), spaetestes) if d is not None]
    return bool(DURCHSETZUNG) and max(tage) >= DURCHSETZUNG_AB


def kulanz_tage(inhalt):
    """Kulanz nach Ablauf: aus dem Zertifikat (kulanz_tage, Lizenz 2.0), sonst KULANZ_TAGE."""
    k = (inhalt or {}).get("kulanz_tage")
    return k if isinstance(k, int) and k >= 0 else KULANZ_TAGE


def ermitteln(quelle, heute=None, rechner=None, schluessel=None, sperrliste=None, spaetestes=None,
              durchsetzung=None, veraendert="", geprueft=None, fehler2="", umgebung=None):
    """Lizenzzustand. quelle: Lizenzdatei (Pfad/Text/dict) oder None (keine Lizenz). heute: datetime.date.
    rechner: Rechner-ID dieses Rechners. sperrliste: geprüfte Sperrliste (dict) oder None. spaetestes: spätestes
    gesehenes Datum (Uhr-Prüfung). durchsetzung: Vorgabe durchsetzung_aktiv() (Stufe 2). veraendert: Befund der
    Prüfung der eigenen Programmdateien (echtheit.pruefen), dann Lesemodus wie ohne Lizenz, auch für Admin.
    geprueft: Inhalt einer schon vollständig geprüften Aktivierung (Lizenz 2.0, aktivierung.pruefen), statt quelle.
    fehler2: Grund, warum eine vorhandene Aktivierung nicht gilt (wenn auch keine alte Lizenzdatei gilt).
    umgebung: 'produktiv'/'test' dieser Installation (zg_installation) oder None (nicht prüfen)."""
    heute = heute or datetime.date.today()
    rechner = rechner_id() if rechner is None else rechner
    durch = durchsetzung_aktiv(heute, spaetestes) if durchsetzung is None else durchsetzung

    def lesemodus(grund, inhalt=None):
        if durch:
            hinweis = f"Lesemodus: {grund}"
        else:
            ab = f"Ab {STICHTAG}" if STICHTAG else "Demnächst"
            hinweis = (f"{ab} braucht das Programm eine Lizenz ({grund}). Bitte die Rechner-ID {rechner or '?'} "
                       "an Patrick senden (Hilfe → Lizenz …).")
        return Zustand("lesemodus", rechner, inhalt or {}, grund, hinweis, "rot" if durch else "gelb",
                       start_hinweis=durch, durchsetzung=durch)

    if veraendert:
        return lesemodus(f"Programmdateien verändert ({veraendert}) – bitte das Programm neu installieren")
    if geprueft is not None:
        inhalt = geprueft
    elif quelle is None:
        if fehler2:
            return lesemodus(fehler2.rstrip("."))
        return lesemodus(f"keine Lizenz geladen, Rechner-ID {rechner or 'unbekannt'}")
    else:
        try:
            inhalt = pruefen(quelle, schluessel)
        except LizenzFehler as e:
            return lesemodus(str(e).rstrip("."))
    lid = inhalt["lizenz_id"]
    gesperrt = set((sperrliste or {}).get("gesperrt") or [])
    if lid in gesperrt:
        return lesemodus(f"Lizenz {lid} ist gesperrt", inhalt)
    if inhalt.get("aktivierung_id") and inhalt["aktivierung_id"] in gesperrt:
        return lesemodus(f"Dieser Platz ({inhalt['aktivierung_id']}) wurde deaktiviert", inhalt)
    ids = [id_normal(r) for r in inhalt["rechner"]]
    if ids and id_normal(rechner) not in ids:
        return lesemodus(f"Lizenz gilt für eine andere Rechner-ID (dieser Rechner: {rechner or 'unbekannt'})", inhalt)
    if inhalt["art"] == "admin":
        return Zustand("admin", rechner, inhalt, durchsetzung=durch)
    soll = inhalt.get("umgebung") or ""
    if soll and umgebung and soll != umgebung:
        return lesemodus("Lizenz gilt nur an einer Testinstallation" if soll == "test" else
                         "Lizenz gilt nur an einer produktiven Installation, diese ist als Test eingerichtet", inhalt)
    if uhr_zurueck(heute, spaetestes):
        return lesemodus(f"Systemzeit prüfen – das Datum {_datum_text(heute)} liegt vor dem zuletzt gesehenen "
                         f"{_datum_text(spaetestes)}", inhalt)
    ab = inhalt.get("gueltig_ab")
    if ab and heute < datetime.date.fromisoformat(ab):
        return lesemodus(f"Lizenz gilt erst ab {_datum_text(datetime.date.fromisoformat(ab))}", inhalt)
    if not inhalt.get("gueltig_bis"):          # Lizenz 2.0 als Kauflizenz: unbefristet
        return Zustand("gueltig", rechner, inhalt, durchsetzung=durch)
    bis = datetime.date.fromisoformat(inhalt["gueltig_bis"])
    rest = (bis - heute).days
    art = "Testlizenz" if ist_test(inhalt) else "Lizenz"
    if rest > WARNUNG_TAGE:
        return Zustand("gueltig", rechner, inhalt, tage_rest=rest, durchsetzung=durch)
    if rest >= 0:
        return Zustand("bald", rechner, inhalt, hinweis=f"{art} läuft am {_datum_text(bis)} ab (noch {rest} "
                                                          f"Tag{'' if rest == 1 else 'e'}) – bitte verlängern.",
                       farbe="gelb", tage_rest=rest, start_hinweis=rest <= WARNUNG_START_TAGE, durchsetzung=durch)
    kulanz = kulanz_tage(inhalt)
    lese_ab = bis + datetime.timedelta(days=kulanz + 1)
    if -rest <= kulanz:
        return Zustand("kulanz", rechner, inhalt, hinweis=f"{art} abgelaufen am {_datum_text(bis)}, Lesemodus ab "
                                                            f"{_datum_text(lese_ab)} – bitte verlängern.",
                       farbe="rot", tage_rest=rest, start_hinweis=True, durchsetzung=durch)
    z = lesemodus(f"{art} abgelaufen am {_datum_text(bis)}", inhalt)
    z.tage_rest = rest
    return z


# ------------------------------------------------------------------ Lizenzordner
def ordner(daten):
    """Ordner Lizenz im Datenordner (neben rohrlaser.db, nicht darin: Sicherung und Import nehmen sie nicht mit)."""
    return Path(daten) / ORDNER


def _schreiben(pfad, text):
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(pfad.name + ".neu")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, pfad)


PROTOKOLL = "lizenz_protokoll.txt"      # Lizenz 2.0 L2-4: Ereignisse dieses Rechners (Support, Nachvollziehen)
PROTOKOLL_STAND = "lizenz_protokoll.stand"
PROTOKOLL_ZEILEN = 1000


def protokoll_schreiben(ordner_, text, jetzt=None):
    """Eine Zeile ins Lizenzprotokoll (älteste fallen nach PROTOKOLL_ZEILEN weg). Fehler beim Schreiben stören nie."""
    jetzt = jetzt or datetime.datetime.now()
    p = Path(ordner_) / PROTOKOLL
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        alt = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
        zeilen = (alt + [f"{jetzt:%Y-%m-%d %H:%M:%S}  {' '.join(str(text).split())}"])[-PROTOKOLL_ZEILEN:]
        p.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    except OSError:
        return False
    return True


def protokoll_lesen(ordner_, letzte=200):
    p = Path(ordner_) / PROTOKOLL
    try:
        return p.read_text(encoding="utf-8").splitlines()[-letzte:] if p.exists() else []
    except OSError:
        return []


def ersetzte(ordner_):
    """Lizenz-IDs, die an diesem Rechner durch eine neuere Lizenz ersetzt wurden (Menge)."""
    try:
        return set(json.loads((Path(ordner_) / ERSETZT).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return set()


def aktive_lizenz(ordner_):
    """Pfad der geladenen Lizenz oder None."""
    p = Path(ordner_) / AKTIV
    return p if p.is_file() else None


def lizenz_laden(ordner_, quelle, heute=None, rechner=None, schluessel=None):
    """Lizenzdatei übernehmen: erst prüfen (Aufbau, Signatur, Rechner), dann als aktiv.lizenz speichern; die bisherige
    kommt nach alt/. Eine ungültige Datei ersetzt nie eine gültige (LizenzFehler, nichts geändert). Ergebnis: Inhalt."""
    if isinstance(quelle, str) and not quelle.lstrip().startswith("{"):
        quelle = Path(quelle)
    daten = lesen(quelle)
    inhalt = pruefen(daten, schluessel)
    rechner = rechner_id() if rechner is None else rechner
    ids = [id_normal(r) for r in inhalt["rechner"]]
    if ids and id_normal(rechner) not in ids:
        raise LizenzFehler(f"Diese Lizenz gilt für eine andere Rechner-ID (dieser Rechner: {rechner or 'unbekannt'}).")
    if inhalt["art"] != "admin":
        bis = datetime.date.fromisoformat(inhalt["gueltig_bis"])
        if (heute or datetime.date.today()) > bis + datetime.timedelta(days=KULANZ_TAGE):
            raise LizenzFehler(f"Diese Lizenz ist schon am {_datum_text(bis)} abgelaufen.")
    o = Path(ordner_)
    ersetzt = ersetzte(o)
    if inhalt["lizenz_id"] in ersetzt:
        raise LizenzFehler(f"Lizenz {inhalt['lizenz_id']} wurde durch eine neuere ersetzt (z. B. neues "
                           "Admin-Passwort) und lässt sich nicht mehr laden.")
    if inhalt.get("ersetzt") and inhalt["ersetzt"] not in ersetzt:
        _schreiben(o / ERSETZT, json.dumps(sorted(ersetzt | {inhalt["ersetzt"]})))
    vorher = aktive_lizenz(o)
    if vorher:
        (o / ALT).mkdir(parents=True, exist_ok=True)
        stempel = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
        shutil.copy2(vorher, o / ALT / f"{stempel}.lizenz")
    _schreiben(o / AKTIV, json.dumps(daten, indent=1, ensure_ascii=False))
    return inhalt


def _zustand_mit_aktivierung(o, aktiv, heute, rechner, schluessel, sperr, spaet, durchsetzung, veraendert,
                             umgebung=None):
    """Lizenz 2.0 (aktivierung.py) zuerst: gilt die Aktivierung dieses Rechners, zählt sie. Sonst die bisherige
    Lizenzdatei (alte Lizenzen gelten weiter); gilt auch die nicht, nennt der Lesemodus den Grund der Aktivierung."""
    from . import aktivierung
    if not aktivierung.vorhanden(o):
        return ermitteln(aktiv, heute, rechner, schluessel, sperr, spaet, durchsetzung, veraendert)
    try:
        inhalt = aktivierung.pruefen(o, schluessel)
    except LizenzFehler as e:
        z = ermitteln(aktiv, heute, rechner, schluessel, sperr, spaet, durchsetzung, veraendert,
                      fehler2=f"Aktivierung ungültig: {e}")
        if z.stufe == "lesemodus" and aktiv is not None:
            z.grund = f"Aktivierung ungültig: {str(e).rstrip('.')}; {z.grund}"
            z.hinweis = (f"Lesemodus: {z.grund}" if z.durchsetzung else z.hinweis)
        return z
    z = ermitteln(None, heute, rechner, schluessel, sperr, spaet, durchsetzung, veraendert, geprueft=inhalt,
                  umgebung=umgebung)
    if z.stufe == "lesemodus" and aktiv is not None:
        alt = ermitteln(aktiv, heute, rechner, schluessel, sperr, spaet, durchsetzung, veraendert)
        if alt.stufe != "lesemodus":
            return alt
    return z


def zustand_im_ordner(ordner_, heute=None, rechner=None, schluessel=None, db_zuletzt=None, durchsetzung=None,
                      merken=True, veraendert="", umgebung=None):
    """Zustand für einen Datenordner: aktive Lizenz, gespeicherte Sperrliste, Uhr-Prüfung. merken: spätestes Datum
    fortschreiben (nur befristete Lizenzen werten es aus). Ergebnis: (Zustand, neues spätestes Datum als Text)."""
    heute = heute or datetime.date.today()
    o = Path(ordner_)
    spaet = spaetestes_datum(o, db_zuletzt)
    aktiv = aktive_lizenz(o)
    sperr = sperrliste_pruefen(o / SPERRLISTE, schluessel)
    ers = ersetzte(o)
    if ers:                         # ersetzte Lizenzen (neues Admin-Passwort) gelten wie gesperrt
        sperr = dict(sperr or {}, gesperrt=sorted(set((sperr or {}).get("gesperrt") or []) | ers))
    z = _zustand_mit_aktivierung(o, aktiv, heute, rechner, schluessel, sperr, spaet, durchsetzung, veraendert,
                                 umgebung)
    neu = None
    if merken and not uhr_zurueck(heute, spaet):
        neu = zeit_merken(o, heute, spaet)
    return z, neu


class LizenzStelle:
    """Lizenz eines laufenden Programms: Ordner Lizenz im Datenordner und die Datendatei (Einstellung
    lizenz_zuletzt, Lesemodus). pruefen() ermittelt den Zustand und schaltet den Lesemodus der Datenbank."""

    def __init__(self, ordner_, db=None, schluessel=None, rechner=None, durchsetzung=None, veraendert=""):
        self.ordner = Path(ordner_)
        self.veraendert = veraendert    # Befund echtheit.pruefen beim Start ('' = Programmdateien unverändert)
        self.db = db
        self.schluessel = schluessel
        self.rechner = rechner_id() if rechner is None else rechner
        self.durchsetzung = durchsetzung
        self.zustand = None
        self.admin_ok = False           # Admin-Passwort in dieser Sitzung eingegeben (ohne: keine Admin-Rechte)
        self.notfall = False            # mit Notfallcode freigeschaltet (Hinweis: neue Admin-Lizenz ausstellen)
        self.hauptadmin_ok = False      # in dieser Sitzung als Hauptadmin angemeldet (hauptadmin.py)
        self.hauptadmin_notfall = False  # … mit Notfallcode statt Passwort (dann kein Passwort ändern)
        self.hauptadmin_seed = None     # privater Admin-Schlüssel aus dem Tresor (signiert die Admin-Vorgaben), nur im
        #                                 Speicher und nur nach Anmeldung mit Passwort (nicht mit Notfallcode)
        self.sperre_orte = None         # Orte des Fehlversuch-Zählers (None: Lizenzordner + Benutzerprofil)
        self.entwickler_ok = False      # Sitzung mit Entwickler-Ausweis: Lizenz der Installation blockiert nichts

    def umgebung(self):
        """'produktiv'/'test' der Installation dieser Datenbank (zg_installation), None ohne Datenbank."""
        if self.db is None or getattr(self.db, "con", None) is None:
            return None
        try:
            from . import zugang_daten
            return zugang_daten.installation(self.db)["umgebung"]
        except Exception as e:      # noqa: BLE001 – ohne Tabelle (alte Datenbank): nicht prüfen
            from . import protokoll as fehlerprotokoll
            fehlerprotokoll.warnung(f"Lizenz: Umgebung der Installation nicht lesbar ({e})")
            return None

    def sitzungen_max(self):
        """Gleichzeitige Benutzer laut Lizenz (Feld benutzer des Zertifikats), 0 = ohne Grenze."""
        z = self.zustand
        if z is None or z.hauptadmin or z.entwickler or z.stufe in ("admin", "lesemodus"):
            return 0
        n = (z.inhalt or {}).get("benutzer") or 0
        return n if isinstance(n, int) and n > 0 else 0

    ADMIN_HINWEIS = "Ohne Admin-Rechte gestartet (Admin-Passwort nicht eingegeben) – Hilfe → Lizenz …"

    def pruefen(self, heute=None):
        db_wert = self.db.einstellung(EINSTELLUNG_ZULETZT) if self.db is not None else None
        z, neu = zustand_im_ordner(self.ordner, heute, self.rechner, self.schluessel, db_wert, self.durchsetzung,
                                   veraendert=self.veraendert, umgebung=self.umgebung())
        z = self._entwickler_zustand(self._hauptadmin_zustand(z))
        if self.db is not None:
            if self.db.nur_lesen:
                self.db.lesemodus("")
            if neu and neu != db_wert:
                self.db.einstellung_setzen(EINSTELLUNG_ZULETZT, neu)
            self.db.lesemodus(z.nur_lesen)
        if z.stufe == "admin" and not z.hauptadmin and not self.admin_ok and self.admin_passwort(z):
            z.admin_aus, z.hinweis, z.farbe = True, self.ADMIN_HINWEIS, "gelb"
        from . import module
        module.setzen(module.aus_zustand(z))      # Lizenz-Module (L2-4): funktionen.an() fragt sie
        self._protokoll_zustand(z)
        self.zustand = z
        return z

    # -------------------------------------------------------------- Hauptadmin (hauptadmin.py)
    def hauptadmin_ordner(self):
        """Ordner mit hauptadmin.lizenz (Rohrlaser Auslastung: auch der Lizenzordner der Kalkulation)."""
        return self.ordner

    def hauptadmin_pfad(self):
        from .hauptadmin import DATEI
        return Path(self.hauptadmin_ordner()) / DATEI

    def sperre(self):
        from . import hauptadmin as H
        return H.Sperre(self.sperre_orte if self.sperre_orte is not None
                        else [Path(self.ordner) / H.ANMELDUNG, H.zweiter_ort()])

    def hauptadmin_lesen(self):
        """(daten, inhalt, '') der Hauptadmin-Datei dieses Rechners, wenn sie gültig ist, sonst (None, None, Grund);
        Grund '' = keine Datei. Ungültig: Signatur, Sperrliste, durch eine neuere ersetzt, ältere Kopie (Passwort
        inzwischen geändert), veränderte Programmdateien."""
        from . import hauptadmin as H
        p = self.hauptadmin_pfad()
        if not p.is_file():
            return None, None, ""
        try:
            daten, inhalt = H.pruefen(p, self.schluessel)
        except LizenzFehler as e:
            return None, None, str(e)
        lid = inhalt["lizenz_id"]
        sperr = sperrliste_pruefen(Path(self.ordner) / SPERRLISTE, self.schluessel) or {}
        if lid in (sperr.get("gesperrt") or []) or lid in ersetzte(self.ordner):
            return None, None, f"Hauptadmin-Lizenz {lid} ist gesperrt oder ersetzt"
        if H.stand(daten) < self.sperre().stand(lid):
            return None, None, ("Ältere Kopie der Hauptadmin-Lizenz (das Passwort wurde inzwischen geändert) – bitte "
                                "die aktuelle Datei laden")
        if self.veraendert:
            return None, None, f"Programmdateien verändert ({self.veraendert})"
        return daten, inhalt, ""

    def hauptadmin_noetig(self):
        """True, wenn auf diesem Rechner eine gültige Hauptadmin-Lizenz liegt und noch niemand angemeldet ist: dann
        öffnet das Programm erst nach der Anmeldung (Passwort oder Notfallcode)."""
        if self.hauptadmin_ok:
            return False
        daten, _, _ = self.hauptadmin_lesen()
        return daten is not None

    def _entwickler_zustand(self, z):
        """Sitzung mit Entwickler-Ausweis (Auftrag 2.1/Test 4): weder Lesemodus noch fehlende Module der Kunden-
        lizenz blockieren. Der Grund bleibt als Hinweis sichtbar; nach dem Abmelden gilt wieder die Lizenz."""
        if not self.entwickler_ok or z.hauptadmin:
            return z
        hinweis = "Entwickler-Sitzung: voller Zugriff" + (f" (Lizenz dieser Installation: {z.grund})"
                                                          if z.stufe == "lesemodus" and z.grund else "")
        return Zustand("gueltig" if z.stufe == "lesemodus" else z.stufe, z.rechner_id, dict(z.inhalt),
                       grund=z.grund, hinweis=hinweis, farbe="gelb" if z.stufe == "lesemodus" else z.farbe,
                       tage_rest=z.tage_rest, durchsetzung=z.durchsetzung, entwickler=True)

    def _hauptadmin_zustand(self, z):
        """Zustand nach der Anmeldung als Hauptadmin: unabhängig von der Kundenlizenz voller Zugriff."""
        if not self.hauptadmin_ok:
            _, _, grund = self.hauptadmin_lesen()
            if grund:                     # Datei da, aber nicht angenommen: es gilt die Kundenlizenz, mit Hinweis
                z.hinweis = f"Hauptadmin-Lizenz nicht angenommen: {grund}." + (f" {z.hinweis}" if z.hinweis else "")
                z.farbe = z.farbe or "gelb"
            return z
        daten, inhalt, grund = self.hauptadmin_lesen()
        if daten is None:                 # inzwischen gesperrt oder entfernt: wieder die normale Lizenz
            self.hauptadmin_ok = False
            if grund:
                z.hinweis = f"Hauptadmin abgemeldet: {grund}. " + (z.hinweis or "")
            return z
        return Zustand("admin", self.rechner, dict(inhalt, stand=daten["tresor"].get("stand"),
                                                   passwort_geaendert=daten["tresor"].get("geaendert")),
                       durchsetzung=z.durchsetzung, hauptadmin=True,
                       hinweis="Mit Notfallcode angemeldet – bitte eine neue Hauptadmin-Lizenz ausstellen."
                       if self.hauptadmin_notfall else "", farbe="gelb" if self.hauptadmin_notfall else "")

    def hauptadmin_anmelden(self, passwort, heute=None):
        """Anmelden als Hauptadmin mit dem Passwort oder einem Notfallcode (Lizenz-Werkzeug, für diese Rechner-ID).
        Sperre nach mehreren Fehlversuchen. Ergebnis: hauptadmin.Ergebnis."""
        from . import hauptadmin as H
        daten, inhalt, grund = self.hauptadmin_lesen()
        if daten is None:
            return H.Ergebnis(False, grund or "Auf diesem Rechner liegt keine Hauptadmin-Lizenz.")
        sperre = self.sperre()
        notfall = notfallcode_gueltig(passwort, self.rechner, heute, self.schluessel, self._spaetestes())
        if not notfall:
            warten = sperre.wartezeit()
            if warten:
                return H.Ergebnis(False, f"Zu viele Fehlversuche – bitte {H.warte_text(warten)} warten.", warten)
            seed = H.tresor_oeffnen(daten, passwort)
            if seed is None:
                warten = sperre.fehlschlag()
                rest = max(0, H.FEHL_FREI - sperre.fehlversuche())
                text = ("Passwort falsch." + (f" Noch {rest} Versuch{'e' if rest != 1 else ''} bis zur Sperre."
                                               if rest else ""))
                if warten:
                    text = f"Passwort falsch. Gesperrt für {H.warte_text(warten)}."
                return H.Ergebnis(False, text, warten, rest=rest)
        sperre.erfolg()
        sperre.stand_merken(inhalt["lizenz_id"], H.stand(daten))
        self.hauptadmin_ok, self.hauptadmin_notfall = True, bool(notfall)
        self.hauptadmin_seed = None if notfall else seed
        self.admin_ok = True
        self.pruefen(heute)
        if not notfall:
            self._einstellungs_passwort(passwort)
        return H.Ergebnis(True, notfall=bool(notfall))

    def _einstellungs_passwort(self, passwort):
        """Hauptadmin-Passwort gilt auch für den Admin-Schutz der Einstellungen an allen Plätzen (wie das Passwort der
        Admin-Lizenz, Frage 3a vom 30.10.2026): nur als PBKDF2-Hash in die Einstellung 'passwort'."""
        from .passwort import hash_bilden
        if self.db is None or self.db.nur_lesen:
            return
        try:
            if not pruefen_passwort(passwort, self.db.einstellung("passwort") or "") or not self.db.einstellung(
                    "passwort"):
                self.db.einstellung_setzen("passwort", hash_bilden(passwort))
        except Exception:       # noqa: BLE001 – Datendatei gesperrt o. Ä.: die Anmeldung gilt trotzdem
            pass

    def hauptadmin_abmelden(self, heute=None):
        self.hauptadmin_ok = self.hauptadmin_notfall = False
        self.hauptadmin_seed = None
        self.admin_ok = False
        return self.pruefen(heute)

    def hauptadmin_laden(self, quelle, passwort, heute=None):
        """Hauptadmin-Datei übernehmen (Lizenzdialog, auch per Drag & Drop): nur gültig signiert und mit dem richtigen
        Passwort; danach angemeldet. Die bisherige Datei kommt nach alt/. Ergebnis: hauptadmin.Ergebnis."""
        from . import hauptadmin as H
        if isinstance(quelle, str) and not quelle.lstrip().startswith("{"):
            quelle = Path(quelle)
        daten, inhalt = H.pruefen(quelle, self.schluessel)
        lid = inhalt["lizenz_id"]
        sperr = sperrliste_pruefen(Path(self.ordner) / SPERRLISTE, self.schluessel) or {}
        if lid in (sperr.get("gesperrt") or []) or lid in ersetzte(self.ordner):
            raise H.HauptadminFehler(f"Hauptadmin-Lizenz {lid} ist gesperrt oder durch eine neuere ersetzt.")
        sperre = self.sperre()
        if H.stand(daten) < sperre.stand(lid):
            raise H.HauptadminFehler("Das ist eine ältere Kopie der Hauptadmin-Lizenz (das Passwort wurde "
                                     "inzwischen geändert).")
        warten = sperre.wartezeit()
        if warten:
            return H.Ergebnis(False, f"Zu viele Fehlversuche – bitte {H.warte_text(warten)} warten.", warten)
        if H.tresor_oeffnen(daten, passwort) is None:
            warten = sperre.fehlschlag()
            return H.Ergebnis(False, "Passwort falsch." + (f" Gesperrt für {H.warte_text(warten)}." if warten
                                                             else ""), warten)
        ziel = self.hauptadmin_pfad()
        if ziel.is_file():
            (ziel.parent / ALT).mkdir(parents=True, exist_ok=True)
            shutil.copy2(ziel, ziel.parent / ALT / f"{datetime.datetime.now():%Y-%m-%d_%H%M%S}_{H.DATEI}")
        if inhalt.get("ersetzt") and inhalt["ersetzt"] not in ersetzte(self.ordner):
            _schreiben(Path(self.ordner) / ERSETZT, json.dumps(sorted(ersetzte(self.ordner) | {inhalt["ersetzt"]})))
        _schreiben(ziel, json.dumps(daten, indent=1, ensure_ascii=False))
        return self.hauptadmin_anmelden(passwort, heute)

    def hauptadmin_passwort_aendern(self, alt, neu, heute=None):
        """Passwort der Hauptadmin-Lizenz ändern (nur angemeldet). Schreibt die Datei mit neuem Tresor; ältere Kopien
        nimmt dieser Rechner danach nicht mehr an. Fehlversuche zählen wie bei der Anmeldung. HauptadminFehler."""
        from . import hauptadmin as H
        if not self.hauptadmin_ok:
            raise H.HauptadminFehler("Erst als Hauptadmin anmelden.")
        daten, inhalt, grund = self.hauptadmin_lesen()
        if daten is None:
            raise H.HauptadminFehler(grund or "Keine Hauptadmin-Lizenz auf diesem Rechner.")
        sperre = self.sperre()
        warten = sperre.wartezeit()
        if warten:
            raise H.HauptadminFehler(f"Zu viele Fehlversuche – bitte {H.warte_text(warten)} warten.")
        seed = H.tresor_oeffnen(daten, alt)
        if seed is None:
            sperre.fehlschlag()
            raise H.HauptadminFehler("Das bisherige Passwort ist falsch.")
        neu_daten = H.passwort_aendern(daten, alt, neu, heute)
        self.hauptadmin_seed = seed         # gleicher Schlüssel, nur neu verschlüsselt (auch nach Notfallcode)
        _schreiben(self.hauptadmin_pfad(), json.dumps(neu_daten, indent=1, ensure_ascii=False))
        sperre.erfolg()
        sperre.stand_merken(inhalt["lizenz_id"], H.stand(neu_daten))
        self.hauptadmin_notfall = False
        self.pruefen(heute)
        self._einstellungs_passwort(neu)
        return neu_daten

    def hauptadmin_exportieren(self, ziel):
        """Aktuelle Hauptadmin-Datei (neuestes Passwort) für weitere eigene Rechner speichern (nur angemeldet)."""
        from . import hauptadmin as H
        if not self.hauptadmin_ok:
            raise H.HauptadminFehler("Erst als Hauptadmin anmelden.")
        shutil.copy2(self.hauptadmin_pfad(), ziel)
        return Path(ziel)

    def hauptadmin_entfernen(self):
        """Hauptadmin-Lizenz von diesem Rechner nehmen (nach alt/, nur angemeldet). Danach gilt die Kundenlizenz."""
        from . import hauptadmin as H
        if not self.hauptadmin_ok:
            raise H.HauptadminFehler("Erst als Hauptadmin anmelden.")
        p = self.hauptadmin_pfad()
        if p.is_file():
            (p.parent / ALT).mkdir(parents=True, exist_ok=True)
            os.replace(p, p.parent / ALT / f"{datetime.datetime.now():%Y-%m-%d_%H%M%S}_{H.DATEI}")
        return self.hauptadmin_abmelden()

    def admin_passwort(self, z=None):
        """Admin-Passwort (Hash): aus der Admin-Lizenz (Feld admin_passwort), sonst – ältere Admin-Lizenz ohne
        Passwort – das Passwort der Einstellungen (Einstellung 'passwort', passwort.py); leer: keine Abfrage beim
        Start. Prüfen nur mit passwort.pruefen (Hash oder alter Klartext)."""
        z = z or self.zustand
        if z is not None and z.stufe == "admin" and z.inhalt.get("admin_passwort"):
            return z.inhalt["admin_passwort"]
        return (self.db.einstellung("passwort") or "") if self.db is not None else ""

    def admin_passwort_in_lizenz(self):
        """True, wenn die geladene Admin-Lizenz das Admin-Passwort enthält (dann nicht in den Einstellungen)."""
        z = self.zustand or self.pruefen()
        return z.stufe == "admin" and bool(z.inhalt.get("admin_passwort"))

    def admin_passwort_noetig(self):
        """True, wenn eine Admin-Lizenz geladen ist und beim Start das Admin-Passwort abgefragt werden muss."""
        z = self.zustand or self.pruefen()
        return z.admin_aus

    def passwort_gilt(self, passwort, heute=None):
        """Admin-Schutz der Einstellungen (admin_schutz.py): True, wenn passwort das Admin-Passwort (Admin-Lizenz oder
        Einstellung 'passwort') oder ein gültiger Notfallcode ist. Ändert die Admin-Rechte der Lizenz nicht."""
        if pruefen_passwort(passwort, self.admin_passwort()):
            return True
        if self.db is not None and self.db.einstellung("passwort") and pruefen_passwort(passwort,
                                                                                          self.db.einstellung("passwort")):
            return True
        return notfallcode_gueltig(passwort, getattr(self, "rechner", ""), heute, getattr(self, "schluessel", None),
                                   self._spaetestes())

    def admin_freigeben(self, passwort, heute=None):
        """Admin-Rechte mit dem Passwort (oder einem Notfallcode) freischalten. Ergebnis: True = Admin-Rechte an."""
        if pruefen_passwort(passwort, self.admin_passwort()):
            self.notfall = False
        elif notfallcode_gueltig(passwort, getattr(self, "rechner", ""), heute, getattr(self, "schluessel", None),
                                 self._spaetestes()):
            self.notfall = True
        else:
            return False
        self.admin_ok = True
        self.pruefen()
        return True

    def _spaetestes(self):
        """Spätestes gesehenes Datum (Lizenz/zeit.json und Einstellung lizenz_zuletzt) oder None."""
        try:
            return spaetestes_datum(self.ordner, self.db.einstellung(EINSTELLUNG_ZULETZT) if self.db is not None
                                    else None)
        except Exception:       # noqa: BLE001 – Datendatei geschlossen o. Ä.: nur die Uhr des Rechners
            return None

    def admin_sperren(self):
        """Ohne Admin-Rechte weiter (Passwort abgebrochen oder falsch): Einstellungen wieder mit Passwort."""
        self.admin_ok = False
        return self.pruefen()

    def laden(self, quelle, heute=None):
        """Lizenzdatei übernehmen (LizenzFehler, wenn ungültig; dann bleibt alles, wie es war) und neu prüfen."""
        lizenz_laden(self.ordner, quelle, heute, self.rechner, self.schluessel)
        return self.pruefen(heute)

    # -------------------------------------------------------------- Lizenz 2.0 (aktivierung.py)
    def aktivierung_anfragen(self, schluessel_text, name=""):
        """Aktivierungsanfrage für diesen Rechner (Datei-Inhalt). LizenzFehler bei falschem Lizenzschlüssel."""
        from . import aktivierung
        anfrage = aktivierung.anfrage_erstellen(self.ordner, schluessel_text, name)
        protokoll_schreiben(self.ordner, "Aktivierungsanfrage erstellt")
        return anfrage

    def _protokoll_zustand(self, z):
        """Zustandswechsel ins Lizenzprotokoll (nur wenn sich Stufe, Lizenz, Platz, Module oder Grund ändern)."""
        from . import module
        i = z.inhalt or {}
        merkmal = "|".join(str(x) for x in (z.stufe, z.hauptadmin, z.entwickler, i.get("lizenz_id", ""), i.get("aktivierung_id", ""),
                                            ",".join(i.get("funktionen") or []), z.grund if z.stufe == "lesemodus"
                                            else ""))
        stand = Path(self.ordner) / PROTOKOLL_STAND
        try:
            if stand.exists() and stand.read_text(encoding="utf-8") == merkmal:
                return
        except OSError:
            return
        if z.hauptadmin:
            text = "Zustand: Hauptadmin angemeldet"
        elif z.entwickler:      # vorher „gueltig, Lizenz ?“ (Supportpaket 02.12.2026)
            text = "Zustand: Entwickler-Sitzung, voller Zugriff" + (f" (Lizenz dieser Installation: {z.grund})"
                                                                    if z.grund else "")
        elif z.stufe == "lesemodus":
            text = f"Zustand: Lesemodus ({z.grund})" if z.durchsetzung else f"Zustand: ohne gültige Lizenz ({z.grund})"
            try:
                if self.hauptadmin_noetig():    # Anmeldung folgt gleich: kein echter Lesemodus (Supportpaket 02.12.)
                    text += " – Hauptadmin-Anmeldung steht aus"
            except Exception as e:      # noqa: BLE001 – nur Protokolltext
                from . import protokoll as fehlerprotokoll
                fehlerprotokoll.warnung(f"Lizenzprotokoll: Hauptadmin-Anmeldung nicht prüfbar ({e})")
        else:
            text = (f"Zustand: {z.stufe}, Lizenz {i.get('lizenz_id', '?')}"
                    + (f", Platz {i['aktivierung_id']}" if i.get("aktivierung_id") else "")
                    + f", {module.text(i.get('funktionen'))}")
        if protokoll_schreiben(self.ordner, text):
            try:
                stand.write_text(merkmal, encoding="utf-8")
            except OSError:
                return

    def protokoll(self, letzte=200):
        """Letzte Zeilen des Lizenzprotokolls dieses Rechners."""
        return protokoll_lesen(self.ordner, letzte)

    def aktivierung_laden(self, quelle, heute=None):
        """Aktivierungsantwort (Datei, Code oder dict) übernehmen. LizenzFehler, wenn sie nicht passt; dann bleibt
        alles, wie es war. Ergebnis: neuer Zustand."""
        from . import aktivierung
        if isinstance(quelle, str) and not quelle.lstrip().startswith(("{", "AKTIVIERUNG")):
            quelle = Path(quelle)
        inhalt = aktivierung.antwort_laden(self.ordner, quelle, self.schluessel, heute=heute)
        protokoll_schreiben(self.ordner, f"Aktivierung übernommen: Lizenz {inhalt.get('lizenz_id', '?')}, Platz "
                                         f"{inhalt.get('aktivierung_id', '?')}")
        return self.pruefen(heute)

    def aktiviert(self):
        """True, wenn auf diesem Rechner eine Aktivierung (Lizenz 2.0) liegt."""
        from . import aktivierung
        return aktivierung.vorhanden(self.ordner)

    def platz_freigeben(self):
        """Platz freigeben: Freigabebeleg (für Patrick) erzeugen, Aktivierung entfernen. Ergebnis: Beleg (dict)."""
        from . import aktivierung
        beleg = aktivierung.freigabe_erstellen(self.ordner, self.schluessel)
        protokoll_schreiben(self.ordner, f"Platz freigegeben: {beleg['inhalt'].get('aktivierung_id', '?')} "
                                         "(Freigabebeleg erstellt)")
        self.pruefen()
        return beleg

    def sperrliste(self, quelle):
        """Sperrliste vom Update-Check übernehmen (nur gültig signiert und neuer). Ergebnis: True = übernommen."""
        if sperrliste_uebernehmen(self.ordner, quelle, self.schluessel):
            protokoll_schreiben(self.ordner, "Sperrliste übernommen")
            self.pruefen()
            return True
        return False

    def zeit_abgleich(self, datum):
        """Datum aus einer signierten Update-Datei (.rlupdate) als zusätzlicher Zeitstempel (nie zurück). Liegt die Rechneruhr danach mehr als
        UHR_TOLERANZ_TAGE davor, meldet die nächste Prüfung „Systemzeit prüfen“. Ergebnis: neuer Zustand."""
        if not datum:
            return self.zustand
        db_wert = self.db.einstellung(EINSTELLUNG_ZULETZT) if self.db is not None else None
        neu = zeit_merken(self.ordner, datum, spaetestes_datum(self.ordner, db_wert))
        if self.db is not None and neu != db_wert and not self.db.nur_lesen:
            self.db.einstellung_setzen(EINSTELLUNG_ZULETZT, neu)
        return self.pruefen()

    def text(self):
        """Kurzbeschreibung für Hilfe → Über … und --info."""
        z = self.zustand or self.pruefen()
        i = z.inhalt
        if z.hauptadmin:
            return (f"Hauptadmin-Lizenz {i.get('lizenz_id')} ({i.get('inhaber')}), ohne Rechner-ID, unbefristet"
                    + (", mit Notfallcode angemeldet" if self.hauptadmin_notfall else ""))
        if z.stufe == "admin":
            return (f"Admin-Lizenz {i.get('lizenz_id')} ({i.get('inhaber')}), unbefristet"
                    + (", ohne Admin-Rechte gestartet" if z.admin_aus else ""))
        if i and z.stufe != "lesemodus" and i.get("version") == 2:
            from .aktivierung import TYP_TEXT
            bis = (f"gültig bis {_datum_text(datetime.date.fromisoformat(i['gueltig_bis']))}" if i.get("gueltig_bis")
                   else "unbefristet")
            wer = ", ".join(x for x in (i.get("inhaber"), i.get("firma")) if x)
            return (f"{TYP_TEXT.get(i.get('typ'), i.get('typ'))}-Lizenz {i.get('lizenz_id')} ({wer}), {bis}, "
                    f"Platz {i.get('aktivierung_id')}")
        if i and z.stufe != "lesemodus":
            art = "Testlizenz" if z.test else "Lizenz"
            wer = ", ".join(x for x in (i.get("inhaber"), i.get("firma")) if x)
            return f"{art} {i.get('lizenz_id')} ({wer}), gültig bis {_datum_text(datetime.date.fromisoformat(i['gueltig_bis']))}"
        return ("Lesemodus: " if z.nur_lesen else "Keine gültige Lizenz: ") + z.grund
