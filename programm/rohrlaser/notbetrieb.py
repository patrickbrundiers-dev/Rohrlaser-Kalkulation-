"""Plan B bei Server- oder Netzausfall (Auftrag Patrick 02.12.2026). Ohne Qt.

Bestandsaufnahme und Soll: docs/notbetrieb/BESTANDSAUFNAHME_0212.md, Konzept: docs/notbetrieb/KONZEPT_0212.md.
Patrick 02.12.2026: „Notbetrieb mit lokalem Spiegel“ und Offline-Anmeldung 14 Tage.

Im Serverbetrieb hängt jeder Arbeitsplatz an der zentralen Datenbank. Damit er bei Ausfall von Server oder Netz
weiterarbeiten kann, ohne eine zweite Datenhaltung daneben zu betreiben, gilt:

1. Spiegel (online, im Hintergrund): in festen Abständen ein Abbild der Serverdatenbank mit pg_dump in
   Daten/Notbetrieb/Spiegel (nur lesend am Server, eigener Login des Mitarbeiters, TLS mit geprüftem Zertifikat).
   Der Spiegel ist eine Sicherungsdatei, keine Datenbank: online arbeitet niemand damit.
   Seit S4 (Serverbetrieb robuster, 25.12.2026, E3): ein Vollspiegel nur einmal am Tag je Platz (ab 6 Uhr versetzt),
   dazwischen alle 2 h nur ein Teilspiegel mit den geänderten Angeboten (je Kennung, Inhalt wie beim Abgleich) und
   geänderten Stammdaten-Tabellen. Der Notbetrieb liest Vollspiegel + Teile der Reihe nach; jeder Teil hat
   Prüfsumme und Verweis auf seinen Vollspiegel, ein beschädigter Teil beendet die Kette.
2. Notbetrieb (offline): aus dem neuesten Spiegel entsteht im eingebetteten PostgreSQL dieses PCs
   (Daten/Notbetrieb/pg, wie die lokale Betriebsart) eine Arbeitsdatenbank. Für jedes Angebot wird dabei der
   Fingerabdruck des Server-Stands gemerkt (Basis). Neue Angebote bekommen vorläufige Nummern (V-<Kürzel>-n).
   Gibt es schon eine Notbetriebs-Datenbank mit nicht übertragenen Änderungen, wird DIESE wieder geöffnet, nie
   durch einen neueren Spiegel ersetzt.
3. Rückübertragung (wieder online): je Angebot (Kennung uid) drei Fingerabdrücke – Basis, Notbetrieb, Server jetzt:
   - Notbetrieb = Basis: offline nicht geändert, nichts zu tun;
   - Server = Notbetrieb: schon übertragen (Wiederholung nach Abbruch: genau einmal, idempotent);
   - Server = Basis: am Server seither unverändert, die Notbetriebs-Fassung ersetzt ihn;
   - sonst KONFLIKT: beide Fassungen werden als Datei abgelegt, entschieden wird von Hand (Notbetrieb übernehmen,
     Server behalten, Notbetriebs-Fassung als neues Angebot). Nie still überschrieben.
   Übertragen gilt erst, wenn der Server-Stand nach dem Schreiben erneut gelesen den Fingerabdruck der
   Notbetriebs-Fassung hat. Offline gelöschte Angebote werden am Server nicht gelöscht (nur gemeldet); Änderungen an
   Stammdaten und Einstellungen im Notbetrieb werden gemeldet, nicht übertragen (die führende Stelle ist der Server).
   Ist alles übertragen, wandert die Notbetriebs-Datenbank nach Daten/Notbetrieb/Erledigt/<Zeit> (nichts gelöscht).
4. Offline-Anmeldung: nach jeder erfolgreichen Anmeldung am Server merkt der PC Kürzel, Recht und einen
   scrypt-Prüfwert des Passworts (nie das Passwort), unter Windows mit DPAPI an diesen PC gebunden. Ohne Server gilt
   die Anmeldung GUELTIG_TAGE Tage seit der letzten Server-Anmeldung; meldet der Server einen Benutzer als gesperrt,
   wird sein Eintrag gelöscht. Die Lizenz ist davon getrennt und ohnehin offline (signierte Datei).

Außerdem: speicher_pruefen (Befund B4: vor vollem Laufwerk warnen).
"""
import base64
import contextlib
import datetime
import decimal
import gzip
import hashlib
import hmac
import json
import os
import secrets
import shutil
import zlib
from pathlib import Path

ORDNER = "Notbetrieb"
SPIEGEL = "Spiegel"
ERLEDIGT = "Erledigt"
KONFLIKTE = "Konflikte"
DATEI = "rohrlaser.db"          # Merkdatei der Notbetriebs-Datenbank (Daten/Notbetrieb/rohrlaser.db, PG in .../pg)
ZUSTAND = "notbetrieb.json"     # Basis, Herkunft, übertragene Angebote
ANMELDUNG = "anmeldung.json"    # Offline-Anmeldung (Prüfwerte, DPAPI)
GUELTIG_TAGE = 14               # Patrick 02.12.2026
SPIEGEL_BEHALTEN = 2
BASIS_ZEILEN = "basis_zeilen.json"  # S7: Prüfwert je Stammdaten-Zeile beim Anlegen (Grundlage der Rückkehr-Liste)
RUECKKEHR = "_Notbetrieb"       # S7: Ordner in der Ablage am Server mit den Rückkehr-Listen (Verwalter entscheidet)
STAND = "spiegel_stand.json"    # S4: Stand am Server beim letzten Spiegel dieses Platzes (Grundlage des Teilspiegels)
TEIL_ENDUNG = ".json.gz"
TEIL_FORMAT = 1
TEIL_GRENZE = 64 * 1024 * 1024  # größer geschätzt: lieber gleich voll
VOLL_AB_MIN = 6 * 60            # täglicher Vollspiegel ab 6:00 …
VOLL_FENSTER_MIN = 240          # … je Platz versetzt bis 10:00 (E3)
VOLL_SPAETESTENS_H = 26
SPIEGEL_STD_VORGABE = 2         # Einstellung notbetrieb_spiegel_std (0 = kein Spiegel, kein Notbetrieb)
SPERRE_NACH = 5                 # Fehlversuche der Offline-Anmeldung, danach 60 s, verdoppelt
SCRYPT = dict(n=2 ** 14, r=8, p=1, dklen=32)

# Tabellen, deren Änderung im Notbetrieb nicht zählt (Puls, Sitzung, Merker dieses Laufs) bzw. die das Angebot sind
_NICHT_MELDEN = {"angebote", "positionen", "staffeln", "staffel_stufen", "netze", "step_protokoll",
                 "angebot_aenderungen", "server_anwesenheit", "server_sperren", "server_protokoll", "server_zustand",
                 "server_vorgaenge", "teilen_aenderungen", "teilen_herkunft", "schema_stand", "einstellungen",
                 "zg_sitzung", "zg_konto_stand", "zg_protokoll", "aenderungsverlauf", "stammdaten_stand"}


_IM_ANGEBOT = {"angebote", "positionen", "netze", "staffeln", "staffel_stufen", "step_protokoll"}
# nie als ganze Tabelle in den Teilspiegel: Merker, Zähler, Verlauf (im Notbetrieb nicht nötig; der Vollspiegel hat ihn)
_NICHT_IM_TEIL = _NICHT_MELDEN | {"angebot_aenderungen", "zeilen_version"}


class NotbetriebFehler(Exception):
    pass


class OfflineAnmeldeFehler(NotbetriebFehler):
    pass


def _jetzt():
    return datetime.datetime.now()


def _zeit_text(t):
    return t.isoformat(timespec="seconds")


def ordner(daten):
    return Path(daten) / ORDNER


def datei(daten):
    return ordner(daten) / DATEI


def _json_schreiben(pfad, inhalt):
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(pfad.name + ".neu")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(inhalt, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, pfad)


def _json_lesen(pfad):
    try:
        d = json.loads(Path(pfad).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------------------------------------ Speicherplatz
KNAPP_GB = 2.0          # darunter: Hinweis (Sicherung, Spiegel und große STEP-Zwischenstände brauchen Platz)
KRITISCH_GB = 1.0       # darunter: Warnung als Fehler (wie systempruefung.MIN_FREI_GB)
OK, KNAPP, KRITISCH, UNBEKANNT = "ok", "knapp", "kritisch", "unbekannt"


def speicher_pruefen(ordner_, belegung=shutil.disk_usage):
    """(Stufe, frei in GB oder None) für den Datenträger von ordner_."""
    try:
        frei = belegung(str(ordner_)).free / 1024 ** 3
    except OSError:
        return UNBEKANNT, None
    if frei < KRITISCH_GB:
        return KRITISCH, frei
    if frei < KNAPP_GB:
        return KNAPP, frei
    return OK, frei


def speicher_text(stufe, frei, ordner_):
    if stufe == KRITISCH:
        return (f"Kaum noch Speicherplatz auf dem Laufwerk der Daten ({frei:.1f} GB frei, {ordner_}). Speichern und die "
                "tägliche Sicherung können scheitern: bitte jetzt Platz schaffen (z. B. alte Sicherungen oder "
                "Downloads verschieben). Es wird nichts automatisch gelöscht.")
    if stufe == KNAPP:
        return (f"Speicherplatz wird knapp ({frei:.1f} GB frei auf dem Laufwerk der Daten, {ordner_}). "
                "Bitte bald Platz schaffen.")
    return ""


class SpeicherMelder:
    """Meldet eine Stufe nur beim Wechsel zum Schlechteren (nicht alle paar Minuten dieselbe Meldung)."""

    def __init__(self, ordner_, belegung=shutil.disk_usage):
        self.ordner = ordner_
        self.belegung = belegung
        self.stufe = OK

    def pruefen(self):
        """(Text, ist_fehler) bei einer neuen, schlechteren Stufe, sonst None."""
        stufe, frei = speicher_pruefen(self.ordner, self.belegung)
        if stufe == UNBEKANNT:
            return None
        rang = {OK: 0, KNAPP: 1, KRITISCH: 2}
        alt, self.stufe = self.stufe, stufe
        if rang[stufe] <= rang[alt]:
            return None
        return speicher_text(stufe, frei, self.ordner), stufe == KRITISCH


# ------------------------------------------------------------------------------------------------ Offline-Anmeldung
def _pruefwert(passwort, salz):
    return hashlib.scrypt(str(passwort).encode("utf-8"), salt=bytes.fromhex(salz), **SCRYPT).hex()


def _anmeldungen_lesen(daten):
    from . import zugangsschutz
    d = _json_lesen(ordner(daten) / ANMELDUNG) or {}
    try:
        inhalt = zugangsschutz.lesen(d.get("inhalt"))
        return json.loads(inhalt) if inhalt else {}
    except (OSError, ValueError, TypeError):
        return {}       # auf einem anderen PC entschlüsselt DPAPI nichts: keine Offline-Anmeldung


def _anmeldungen_schreiben(daten, eintraege):
    from . import zugangsschutz
    _json_schreiben(ordner(daten) / ANMELDUNG,
                    dict(art="rohrlaser-offline-anmeldung", inhalt=zugangsschutz.schuetzen(json.dumps(eintraege))))
    with contextlib.suppress(OSError):
        os.chmod(ordner(daten) / ANMELDUNG, 0o600)


def anmeldung_merken(daten, kuerzel, passwort, recht, server_name="", name="", jetzt=None):
    """Nach erfolgreicher Anmeldung am Server: Prüfwert für die Offline-Anmeldung merken (Fehlversuche zurück)."""
    k = str(kuerzel or "").strip().upper()
    if not k or not passwort:
        return
    e = _anmeldungen_lesen(daten)
    salz = secrets.token_hex(16)
    e[k] = dict(salz=salz, pruefwert=_pruefwert(passwort, salz), recht=recht, name=name, server=server_name,
                zeit=_zeit_text(jetzt or _jetzt()), fehler=0, sperre_bis="")
    _anmeldungen_schreiben(daten, e)


def anmeldung_vergessen(daten, kuerzel):
    """Server meldet den Benutzer als gesperrt (oder Abmelden für immer): Offline-Anmeldung entfällt."""
    e = _anmeldungen_lesen(daten)
    if e.pop(str(kuerzel or "").strip().upper(), None) is not None:
        _anmeldungen_schreiben(daten, e)


def offline_bekannt(daten, jetzt=None):
    """{Kürzel: dict(name, recht, zeit, gueltig_bis)} der noch gültigen Offline-Anmeldungen."""
    jetzt = jetzt or _jetzt()
    out = {}
    for k, w in _anmeldungen_lesen(daten).items():
        try:
            bis = datetime.datetime.fromisoformat(w["zeit"]) + datetime.timedelta(days=GUELTIG_TAGE)
        except (KeyError, ValueError, TypeError):
            continue
        if bis >= jetzt:
            out[k] = dict(name=w.get("name", ""), recht=w.get("recht", ""), zeit=w["zeit"], gueltig_bis=bis)
    return out


def anmeldung_pruefen(daten, kuerzel, passwort, jetzt=None):
    """Offline-Anmeldung prüfen. Ergebnis: dict(kuerzel, recht, name, zeit, gueltig_bis); OfflineAnmeldeFehler sonst."""
    jetzt = jetzt or _jetzt()
    k = str(kuerzel or "").strip().upper()
    e = _anmeldungen_lesen(daten)
    w = e.get(k)
    if w is None:
        raise OfflineAnmeldeFehler(f"{k or 'Dieses Kürzel'} hat sich an diesem PC noch nie am Server angemeldet: ohne "
                                   "Server ist keine Anmeldung möglich.")
    try:
        zeit = datetime.datetime.fromisoformat(w["zeit"])
    except (KeyError, ValueError, TypeError) as ex:
        raise OfflineAnmeldeFehler("Die gemerkte Anmeldung ist beschädigt. Bitte am Server anmelden.") from ex
    bis = zeit + datetime.timedelta(days=GUELTIG_TAGE)
    # Zurückgestellte Uhr verlängert die 14 Tage nicht (Systemaudit SYS-015): es zählt die späteste Zeit, die dieser
    # PC schon gesehen hat (letzte Offline-Anmeldung, spätestes Datum der Lizenz), wenn sie nach der Uhr liegt
    gesehen = _spaetest_gesehen(daten, w)
    if gesehen is not None and gesehen - jetzt > datetime.timedelta(days=1):
        raise OfflineAnmeldeFehler(f"Die Uhr dieses PCs steht zurück (schon gesehen: {gesehen:%d.%m.%Y}). Bitte Datum "
                                   "und Uhrzeit prüfen; ohne Server ist erst dann eine Anmeldung möglich.")
    if jetzt > bis:
        raise OfflineAnmeldeFehler(f"Die Offline-Anmeldung von {k} ist abgelaufen (letzte Anmeldung am Server "
                                   f"{zeit:%d.%m.%Y %H:%M}, gültig {GUELTIG_TAGE} Tage). Ohne Server geht es erst nach "
                                   "einer neuen Anmeldung am Server weiter. Die Daten auf diesem PC bleiben erhalten.")
    if zeit > jetzt + datetime.timedelta(days=1):
        raise OfflineAnmeldeFehler("Die Uhr dieses PCs steht vor der letzten Server-Anmeldung. Bitte Datum und "
                                   "Uhrzeit prüfen.")
    sperre = w.get("sperre_bis") or ""
    if sperre and jetzt < datetime.datetime.fromisoformat(sperre):
        raise OfflineAnmeldeFehler(f"Nach zu vielen Fehlversuchen gesperrt bis {sperre[11:16]} Uhr.")
    if not hmac.compare_digest(_pruefwert(passwort, w["salz"]), w["pruefwert"]):
        w["fehler"] = int(w.get("fehler") or 0) + 1
        if w["fehler"] >= SPERRE_NACH:
            sek = 60 * 2 ** (w["fehler"] - SPERRE_NACH)
            w["sperre_bis"] = _zeit_text(jetzt + datetime.timedelta(seconds=min(sek, 3600)))
        _anmeldungen_schreiben(daten, e)
        from . import protokoll
        protokoll.warnung(f"Offline-Anmeldung {k}: falsches Passwort ({w['fehler']}. Fehlversuch)")
        raise OfflineAnmeldeFehler("Kürzel oder Passwort stimmt nicht.")
    w["fehler"], w["sperre_bis"] = 0, ""
    w["gesehen"] = _zeit_text(max(jetzt, gesehen or jetzt))
    _anmeldungen_schreiben(daten, e)
    return dict(kuerzel=k, recht=w.get("recht", ""), name=w.get("name", ""), zeit=zeit, gueltig_bis=bis)


def _spaetest_gesehen(daten, w):
    """Späteste schon gesehene Zeit: letzte erfolgreiche Offline-Anmeldung dieses Kürzels und spätestes Datum aus der
    Lizenz dieses PCs (Lizenz/zeit.json, lizenz.spaetestes_datum). None, wenn nichts bekannt ist."""
    werte = []
    with contextlib.suppress(KeyError, ValueError, TypeError):
        werte.append(datetime.datetime.fromisoformat(w["gesehen"]))
    with contextlib.suppress(Exception):
        from . import lizenz
        d = lizenz.spaetestes_datum(Path(daten) / lizenz.ORDNER)
        if d is not None:
            werte.append(datetime.datetime.combine(d, datetime.time()))
    return max(werte) if werte else None


# ------------------------------------------------------------------------------------------------ Spiegel
def spiegel_ordner(daten):
    return ordner(daten) / SPIEGEL


def spiegel_liste(daten):
    """[(Pfad, Angaben)] der vollständigen Spiegel, neuester zuerst (nur mit Angaben-Datei = geprüft fertig)."""
    out = []
    for p in sorted(spiegel_ordner(daten).glob("spiegel_*.pgdump"), reverse=True):
        meta = _json_lesen(p.with_suffix(".json"))
        if meta and p.is_file() and p.stat().st_size == meta.get("bytes"):
            out.append((p, meta))
    return out


def spiegel_neuester(daten):
    liste = spiegel_liste(daten)
    return liste[0] if liste else (None, None)


def _sha256(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for stueck in iter(lambda: f.read(1 << 20), b""):
            h.update(stueck)
    return h.hexdigest()


def spiegel_vorbereiten(db):
    """Im Faden der Oberfläche, ohne Netz (Codex-Hinweis #769: ein hängender Server darf die Oberfläche nicht
    aufhalten): Zugang und Angaben. Rolle, unlesbare Tabellen und Tabellenliste holt spiegel_schreiben im Hintergrund
    über eine eigene Verbindung (spiegel_abfragen)."""
    from . import pg_abbild
    v = pg_abbild._v(db.con)
    s = db.server
    return dict(befehl_ziel=pg_abbild._ziel(v), umgebung=pg_abbild._umgebung(v),
                zugang=dict(getattr(v, "zugang", None) or {}), passwort=getattr(v, "_passwort", None),
                angaben=dict(server=getattr(s, "name", "") or getattr(s, "host", ""), host=getattr(s, "host", ""),
                             kuerzel=getattr(s, "kuerzel", ""), platz=getattr(s, "platz", ""),
                             recht="lesen" if getattr(s, "nur_lesen", False) else "bearbeiten"))


def spiegel_abfragen(vorbereitet):
    """Hintergrund: eigene Verbindung zum Server (nie die der Oberfläche), Rolle, unlesbare und alle Tabellen."""
    from . import db_verbindung, pg_abbild
    v = vorbereitet
    if "tabellen" in v:
        return v
    con = db_verbindung.PostgresVerbindung(v["zugang"], v["passwort"], nur_lesen=True)
    try:
        rolle, ohne = pg_abbild._rolle_und_unlesbar(con, con)
        tabellen = [t for t in con.tabellen() if t not in ohne]
    finally:
        con.schliessen()
    return dict(v, rolle=rolle, ohne=ohne, tabellen=tabellen)


def spiegel_schreiben(daten, vorbereitet, programm=None, schema=None, jetzt=None):
    """Hintergrund: pg_dump vom Server nach Daten/Notbetrieb/Spiegel, prüfen, Angaben daneben, ältere aufräumen
    (SPIEGEL_BEHALTEN bleiben). Ergebnis: Pfad. pg_abbild.AbbildFehler/OSError, wenn es nicht geht (der alte Spiegel
    bleibt dann gültig)."""
    from . import VERSION, pg_abbild, pg_lokal
    from .datenbank import SCHEMA_VERSION
    jetzt = jetzt or _jetzt()
    o = spiegel_ordner(daten)
    o.mkdir(parents=True, exist_ok=True)
    stufe, frei = speicher_pruefen(o)
    if stufe == KRITISCH:
        raise OSError(f"Spiegel ausgelassen: nur {frei:.1f} GB frei")
    ziel = o / f"spiegel_{jetzt:%Y-%m-%d_%H%M%S}.pgdump"
    neu = ziel.with_name(ziel.name + ".neu")
    v = spiegel_abfragen(vorbereitet)
    stand = _stand_holen(v)         # S4: Stand VOR dem Dump (was danach geändert wird, kommt in den nächsten Teil)
    r = pg_lokal._lauf([pg_abbild._programm("pg_dump"), *v["befehl_ziel"], "-Fc", "-Z", "6", "--no-owner",
                        "--no-privileges", *([f"--role={v['rolle']}"] if v["rolle"] else []),
                        *[f"--exclude-table=public.{t}" for t in v["ohne"]], "-f", str(neu)],
                       env=v["umgebung"], timeout=1800)
    if r.returncode != 0:
        neu.unlink(missing_ok=True)
        raise pg_abbild.AbbildFehler(f"pg_dump: {r.stderr.strip()[:300]}")
    try:
        enthalten = pg_abbild.tabellen_mit_daten(neu)
        fehlen = {t for t in v["tabellen"] if t not in ("schema_stand",)} - enthalten
        if "angebote" in fehlen or "einstellungen" in fehlen:
            raise pg_abbild.AbbildFehler("Spiegel unvollständig: " + ", ".join(sorted(fehlen)[:5]))
    except BaseException:
        neu.unlink(missing_ok=True)
        raise
    os.replace(neu, ziel)
    angaben = dict(v["angaben"], zeit=_zeit_text(jetzt), programm=programm or VERSION,
                   schema=int(schema or SCHEMA_VERSION), bytes=ziel.stat().st_size, sha256=_sha256(ziel))
    _json_schreiben(ziel.with_suffix(".json"), angaben)
    if stand is not None:
        _json_schreiben(o / STAND, dict(stand, voll=ziel.name, zeit=_zeit_text(jetzt), teile=[]))
    for alt, _m in spiegel_liste(daten)[SPIEGEL_BEHALTEN:]:
        with contextlib.suppress(OSError):
            alt.unlink()
            alt.with_suffix(".json").unlink()
    behalten = {p.name for p, _m in spiegel_liste(daten)}
    for t in o.glob(f"teil_*{TEIL_ENDUNG}"):        # Teile gehören zu einem Vollspiegel; ohne ihn wertlos
        if _json_lesen(_teil_angaben(t)).get("voll") not in behalten:
            with contextlib.suppress(OSError):
                t.unlink()
                _teil_angaben(t).unlink()
    return ziel


# ------------------------------------------------------------------------------------------------ Teilspiegel (S4)
def voll_minute(platz):
    """Minute des Tages, ab der dieser Platz seinen täglichen Vollspiegel schreibt (je Platz versetzt)."""
    return VOLL_AB_MIN + zlib.crc32(str(platz or "").upper().encode("utf-8")) % VOLL_FENSTER_MIN


def voll_faellig(daten, platz, jetzt=None):
    """S4/E3: Grund für einen Vollspiegel (Text) oder None, wenn ein Teilspiegel genügt."""
    from .datenbank import SCHEMA_VERSION
    jetzt = jetzt or _jetzt()
    p, meta = spiegel_neuester(daten)
    if p is None:
        return "noch kein Vollspiegel"
    if int(meta.get("schema") or 0) != int(SCHEMA_VERSION):
        return "anderer Datenbankaufbau"
    st = _json_lesen(spiegel_ordner(daten) / STAND)
    if not st or st.get("voll") != p.name or st.get("format") != TEIL_FORMAT:
        return "kein Stand zum Vollspiegel"
    try:
        zeit = datetime.datetime.fromisoformat(meta.get("zeit"))
    except (TypeError, ValueError):
        return "Zeit des Vollspiegels unlesbar"
    if (jetzt - zeit).total_seconds() > VOLL_SPAETESTENS_H * 3600:
        return f"Vollspiegel älter als {VOLL_SPAETESTENS_H} h"
    if zeit.date() < jetzt.date() and jetzt.hour * 60 + jetzt.minute >= voll_minute(platz):
        return "täglicher Vollspiegel"
    return None


def _teil_angaben(pfad):
    return Path(str(pfad)[:-len(TEIL_ENDUNG)] + ".json")


def _stand_lesen(con):
    """Stand am Server (eigene Verbindung): {angebote: {id: [uid, Zähler, Staffeln, Stufen]}, tabellen: {Tabelle:
    [Änderungen, Seiten]}}. Änderungen je Angebot: Zähler angebot_aenderungen (Kopf und Positionen) und Prüfsumme der
    Staffeln/Stufen; Tabellen: Zähler der Serverstatistik (eingefügt + geändert + gelöscht)."""
    angebote = {str(i): [str(u), int(n or 0), "", ""] for i, u, n in con.execute(
        "SELECT a.id, a.uid, coalesce(z.n, 0) FROM angebote a LEFT JOIN angebot_aenderungen z ON z.angebot_id = a.id "
        "WHERE a.uid IS NOT NULL").fetchall()}
    for stelle, t in ((2, "staffeln"), (3, "staffel_stufen")):
        for i, h in con.execute(f"SELECT angebot_id, md5(string_agg(t::text, '|' ORDER BY t.id)) FROM {t} t "
                                "GROUP BY angebot_id").fetchall():
            if str(i) in angebote:
                angebote[str(i)][stelle] = h
    tabellen = {t: [int(n or 0), int(seiten or 0)] for t, n, seiten in con.execute(
        "SELECT s.relname, s.n_tup_ins + s.n_tup_upd + s.n_tup_del, c.relpages FROM pg_stat_user_tables s "
        "JOIN pg_class c ON c.oid = s.relid WHERE s.schemaname = 'public'").fetchall()}
    return dict(format=TEIL_FORMAT, angebote=angebote, tabellen=tabellen)


def _verbinden(v):
    from . import db_verbindung
    return db_verbindung.KompatVerbindung(db_verbindung.PostgresVerbindung(v["zugang"], v["passwort"], nur_lesen=True))


def _stand_holen(v):
    """Stand für einen Vollspiegel; None, wenn nicht lesbar (dann ist der nächste Spiegel wieder voll)."""
    if not v.get("zugang"):
        return None
    try:
        con = _verbinden(v)
    except Exception as e:      # noqa: BLE001 - Stand fehlt: nächster Spiegel wieder voll
        from . import protokoll
        protokoll.warnung(f"Spiegel: Stand am Server nicht lesbar: {e}")
        return None
    try:
        return _stand_lesen(con)
    except Exception as e:      # noqa: BLE001
        from . import protokoll
        protokoll.warnung(f"Spiegel: Stand am Server nicht lesbar: {e}")
        return None
    finally:
        con.v.schliessen()


def _im_teil(t):
    """Gehört die Tabelle als Ganzes in einen Teilspiegel? (Angebote kommen einzeln; Merker, Verlauf und
    Serverbetrieb nie.)"""
    return not (t in _IM_ANGEBOT or t in _NICHT_IM_TEIL or t.startswith(("server_", "zg_", "teilen_")))


def _wert_aus(w):
    if isinstance(w, memoryview):
        w = bytes(w)
    if isinstance(w, (bytes, bytearray)):
        return {"b64": base64.b64encode(bytes(w)).decode("ascii")}
    if isinstance(w, (dict, list)):
        return {"json": json.dumps(w, ensure_ascii=False, default=str)}
    if isinstance(w, (datetime.datetime, datetime.date, datetime.time)):
        return w.isoformat()
    if isinstance(w, decimal.Decimal):
        return str(w)
    return w


def _wert_ein(w):
    if isinstance(w, dict):
        if "b64" in w:
            return base64.b64decode(w["b64"])
        if "json" in w:
            return w["json"]
    return w


class VollNoetig(NotbetriebFehler):
    """Ein Teilspiegel wäre zu groß oder hat keine Grundlage: lieber gleich einen Vollspiegel schreiben."""


def teil_schreiben(daten, vorbereitet, jetzt=None):
    """S4/E3: nur geänderte Angebote (je Kennung) und geänderte Stammdaten-Tabellen seit dem letzten Spiegel dieses
    Platzes nach Daten/Notbetrieb/Spiegel/teil_<Zeit>.json.gz, mit Prüfsumme und Verweis auf den Vollspiegel.
    Ergebnis: Pfad oder None (nichts geändert). VollNoetig, wenn ein Vollspiegel besser ist."""
    from . import db_verbindung, teilen
    jetzt = jetzt or _jetzt()
    o = spiegel_ordner(daten)
    voll, _meta = spiegel_neuester(daten)
    st = _json_lesen(o / STAND)
    if voll is None or not st or st.get("voll") != voll.name or st.get("format") != TEIL_FORMAT:
        raise VollNoetig("kein Stand zum Vollspiegel")
    stufe, frei = speicher_pruefen(o)
    if stufe == KRITISCH:
        raise OSError(f"Spiegel ausgelassen: nur {frei:.1f} GB frei")
    v = spiegel_abfragen(vorbereitet)
    con = _verbinden(v)
    try:
        neu = _stand_lesen(con)
        alt_a, alt_t = st.get("angebote") or {}, st.get("tabellen") or {}
        geaendert = [i for i, w in neu["angebote"].items() if alt_a.get(i) != w]
        geloescht = sorted(w[0] for i, w in alt_a.items() if i not in neu["angebote"])
        lesbar = set(v["tabellen"])
        tabellen = sorted(t for t, w in neu["tabellen"].items()
                          if t in lesbar and _im_teil(t) and (alt_t.get(t) or [None])[0] != w[0])
        seiten = sum(neu["tabellen"][t][1] for t in tabellen) + len(geaendert) * 4
        if seiten * 8192 > TEIL_GRENZE:
            raise VollNoetig(f"Teilspiegel wäre etwa {seiten * 8192 / 1e6:.0f} MB groß")
        if not geaendert and not geloescht and not tabellen:
            _json_schreiben(o / STAND, dict(st, tabellen=neu["tabellen"], geprueft=_zeit_text(jetzt)))
            return None
        karte = teilen._uid_karte(con, "zukauf_artikel")
        angebote = []
        for i in geaendert:
            inhalt, netze = teilen.angebot_inhalt(con, int(i), karte)
            angebote.append(dict(uid=neu["angebote"][i][0], inhalt=inhalt,
                                 netze={str(k): base64.b64encode(d).decode("ascii") for k, d in netze.items()}))
        daten_t = {}
        for t in tabellen:
            spalten = list(db_verbindung.spalten(con, t))
            zeilen = con.execute(f'SELECT {", ".join(chr(34) + c + chr(34) for c in spalten)} FROM "{t}"').fetchall()
            daten_t[t] = dict(spalten=spalten, zeilen=[[_wert_aus(w) for w in z] for z in zeilen])
    finally:
        con.v.schliessen()
    nr = len(st.get("teile") or []) + 1
    ziel = o / f"teil_{jetzt:%Y-%m-%d_%H%M%S}{TEIL_ENDUNG}"
    inhalt = dict(format=TEIL_FORMAT, voll=voll.name, nr=nr, vorher=(st.get("teile") or [None])[-1],
                  zeit=_zeit_text(jetzt), angebote=angebote, geloescht=geloescht, tabellen=daten_t)
    roh = gzip.compress(json.dumps(inhalt, ensure_ascii=False, default=str).encode("utf-8"), 6)
    neu_pfad = ziel.with_name(ziel.name + ".neu")
    with open(neu_pfad, "wb") as f:
        f.write(roh)
        f.flush()
        os.fsync(f.fileno())
    os.replace(neu_pfad, ziel)
    _json_schreiben(_teil_angaben(ziel), dict(voll=voll.name, nr=nr, zeit=_zeit_text(jetzt), bytes=len(roh),
                                              sha256=hashlib.sha256(roh).hexdigest(), angebote=len(angebote),
                                              geloescht=len(geloescht), tabellen=tabellen))
    _json_schreiben(o / STAND, dict(st, angebote=neu["angebote"], tabellen=neu["tabellen"],
                                    teile=list(st.get("teile") or []) + [ziel.name], zeit=_zeit_text(jetzt)))
    return ziel


def spiegel_auffrischen(daten, vorbereitet, platz=None, jetzt=None):
    """Was der Spiegel-Faden alle 2 h tut: Vollspiegel, wenn fällig (einmal am Tag je Platz versetzt, erster
    Spiegel, neue Version, Teil zu groß), sonst nur die Änderungen. Ergebnis: dict(art voll/teil/nichts, pfad,
    grund)."""
    grund = voll_faellig(daten, platz or (vorbereitet.get("angaben") or {}).get("platz"), jetzt)
    if grund is None:
        try:
            pfad = teil_schreiben(daten, vorbereitet, jetzt)
            return dict(art="teil" if pfad else "nichts", pfad=pfad, grund="")
        except VollNoetig as e:
            grund = str(e)
    return dict(art="voll", pfad=spiegel_schreiben(daten, vorbereitet, jetzt=jetzt), grund=grund)


def teile_liste(daten, voll):
    """[(Pfad, Angaben)] der Teilspiegel zum Vollspiegel voll in ihrer Reihenfolge, nur geprüfte und lückenlose:
    ein fehlender oder beschädigter Teil beendet die Kette (der Notbetrieb hat dann den Stand davor)."""
    st = _json_lesen(spiegel_ordner(daten) / STAND) or {}
    if st.get("voll") != Path(voll).name:
        return []
    out = []
    for name in st.get("teile") or []:
        p = spiegel_ordner(daten) / name
        meta = _json_lesen(_teil_angaben(p))
        if not meta or not p.is_file() or p.stat().st_size != meta.get("bytes") or _sha256(p) != meta.get("sha256") \
                or meta.get("voll") != Path(voll).name:
            from . import protokoll
            protokoll.warnung(f"Notbetrieb: Teilspiegel {name} fehlt oder ist beschädigt – Stand bis zum Teil davor")
            break
        out.append((p, meta))
    return out


def _schluessel(con, t):
    r = con.execute("SELECT a.attname FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = "
                    "ANY(i.indkey) WHERE i.indrelid = ?::regclass AND i.indisprimary", (f'public."{t}"',)).fetchall()
    return [x[0] for x in r]


def _tabelle_einspielen(con, t, d):
    from . import db_verbindung, protokoll
    vorhanden = set(db_verbindung.spalten(con, t))
    idx = [i for i, c in enumerate(d["spalten"]) if c in vorhanden]
    spalten = [d["spalten"][i] for i in idx]
    zeilen = [[_wert_ein(z[i]) for i in idx] for z in d["zeilen"]]
    namen = ", ".join(chr(34) + c + chr(34) for c in spalten)
    marken = ", ".join("?" * len(spalten))
    pk = [c for c in _schluessel(con, t) if c in spalten]
    if not pk:
        con.execute(f'DELETE FROM "{t}"')
        con.executemany(f'INSERT INTO "{t}" ({namen}) VALUES ({marken})', zeilen)
        return
    rest = [c for c in spalten if c not in pk]
    setzen = (" DO UPDATE SET " + ", ".join(f'"{c}" = excluded."{c}"' for c in rest)) if rest else " DO NOTHING"
    con.executemany(f'INSERT INTO "{t}" ({namen}) VALUES ({marken}) ON CONFLICT '
                    f'({", ".join(chr(34) + c + chr(34) for c in pk)}){setzen}', zeilen)
    schluessel = {tuple(z[spalten.index(c)] for c in pk) for z in zeilen}
    for alt in con.execute(f'SELECT {", ".join(chr(34) + c + chr(34) for c in pk)} FROM "{t}"').fetchall():
        if tuple(alt) not in schluessel and tuple(str(x) for x in alt) not in {tuple(str(x) for x in k)
                                                                                for k in schluessel}:
            try:
                con.execute("SAVEPOINT teil_loeschen")
                con.execute(f'DELETE FROM "{t}" WHERE ' + " AND ".join(f'"{c}" = ?' for c in pk), tuple(alt))
                con.execute("RELEASE SAVEPOINT teil_loeschen")
            except db_verbindung.DbFehler as e:     # noch verwiesen: Zeile bleibt, nur melden
                con.execute("ROLLBACK TO SAVEPOINT teil_loeschen")
                protokoll.warnung(f"Notbetrieb: {t} {alt} am Server gelöscht, hier noch verwendet: {e}")
    if "id" in spalten:
        con.execute(f"SELECT setval(pg_get_serial_sequence('public.\"{t}\"', 'id'), "
                    f'greatest((SELECT max(id) FROM "{t}"), 1)) WHERE pg_get_serial_sequence(\'public."{t}"\', '
                    "'id') IS NOT NULL")


def teil_einspielen(db, pfad):
    """Einen Teilspiegel in die Notbetriebs-Datenbank: Tabellen ersetzen, Angebote je Kennung ersetzen oder neu,
    am Server gelöschte Angebote löschen. Ergebnis: dict(angebote, geloescht, tabellen)."""
    from . import teilen
    inhalt = json.loads(gzip.decompress(Path(pfad).read_bytes()).decode("utf-8"))
    con = db.con
    with con:
        for t, d in inhalt["tabellen"].items():
            _tabelle_einspielen(con, t, d)
        for a in inhalt["angebote"]:
            r = con.execute("SELECT id FROM angebote WHERE uid = ?", (a["uid"],)).fetchone()
            netze = {k: base64.b64decode(w) for k, w in a["netze"].items()}
            teilen.angebot_einsetzen(con, a["inhalt"], netze, None, None, r[0] if r else None)
    geloescht = 0
    for uid in inhalt["geloescht"]:
        r = db.con.execute("SELECT id FROM angebote WHERE uid = ?", (uid,)).fetchone()
        if r:
            db.angebot_loeschen(r[0], trotz_schutz=True)
            geloescht += 1
    return dict(angebote=len(inhalt["angebote"]), geloescht=geloescht, tabellen=sorted(inhalt["tabellen"]))


# ------------------------------------------------------------------------------------------------ Fingerabdrücke
def _arten(con):
    from . import db_kopie
    v = con.v if hasattr(con, "v") else con
    return db_kopie._pg_arten(v)


def angebot_abdruck(con, angebot_id, arten=None, karte=None):
    """Fingerabdruck eines Angebots, unabhängig von IDs und Arbeitsplatz (wie beim Vergleich der Übernahme)."""
    from . import server_uebernahme, teilen
    inhalt, _n = teilen.angebot_inhalt(con, angebot_id, karte)
    roh = json.dumps(server_uebernahme._vergleichbar(inhalt, arten if arten is not None else _arten(con)),
                     sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()


def angebote_abdruecke(con):
    """{uid: dict(id, nummer, abdruck)} aller Angebote mit Kennung."""
    from . import teilen
    arten, karte = _arten(con), teilen._uid_karte(con, "zukauf_artikel")
    out = {}
    for i, nummer, uid in con.execute("SELECT id, nummer, uid FROM angebote WHERE uid IS NOT NULL ORDER BY id"):
        out[str(uid)] = dict(id=i, nummer=nummer, abdruck=angebot_abdruck(con, i, arten, karte))
    return out


def tabellen_abdruecke(con):
    """{Tabelle: Fingerabdruck} der übrigen Tabellen (Stammdaten usw.), um Änderungen im Notbetrieb zu melden."""
    from . import db_verbindung
    out = {}
    for t in sorted(db_verbindung.tabellen(con)):
        if t in _NICHT_MELDEN or t.startswith(("server_", "zg_", "teilen_")):
            continue
        try:
            spalten = sorted(c for c in db_verbindung.spalten(con, t) if c != "id")
            if not spalten:
                continue
            zeilen = sorted(json.dumps([r[i] for i in range(len(spalten))], default=str, ensure_ascii=False)
                            for r in con.execute(f'SELECT {", ".join(chr(34) + c + chr(34) for c in spalten)} '
                                                 f'FROM "{t}"'))
        except Exception as e:  # noqa: BLE001 - nicht lesbare Tabelle: nicht melden
            from . import protokoll
            protokoll.warnung(f"Notbetrieb: Tabelle {t} nicht verglichen: {e}")
            continue
        out[t] = hashlib.sha256("\n".join(zeilen).encode("utf-8")).hexdigest()
    return out


# ------------------------------------------------------------------------------------------------ Notbetrieb
def zustand(daten):
    """Angaben der Notbetriebs-Datenbank (notbetrieb.json) oder None, wenn es keine gibt."""
    d = _json_lesen(ordner(daten) / ZUSTAND)
    return d if d and datei(daten).is_file() else None


def _zustand_schreiben(daten, z):
    _json_schreiben(ordner(daten) / ZUSTAND, z)


def moeglich(daten):
    """Kann dieser PC in den Notbetrieb? (Notbetriebs-Datenbank da oder ein Spiegel)"""
    return zustand(daten) is not None or spiegel_neuester(daten)[0] is not None


def anlegen(daten, kuerzel, platz=None, spiegel=None, bin_ordner=None, jetzt=None):
    """Notbetriebs-Datenbank aus dem neuesten Spiegel anlegen (oder die vorhandene behalten). Ergebnis: Zustand."""
    from . import datenspeicher, pg_abbild, pg_lokal, server_betrieb
    vorhanden = zustand(daten)
    if vorhanden is not None:
        return vorhanden
    if spiegel is None:
        spiegel, meta = spiegel_neuester(daten)
    else:
        meta = _json_lesen(Path(spiegel).with_suffix(".json"))
    if spiegel is None or not meta:
        raise NotbetriebFehler("Auf diesem PC liegt noch kein Spiegel der Serverdaten. Der Notbetrieb ist erst möglich, "
                               "nachdem das Programm hier einmal mit dem Server gearbeitet hat.")
    from . import VERSION
    from .datenbank import SCHEMA_VERSION
    if int(meta.get("schema") or 0) != int(SCHEMA_VERSION):
        raise NotbetriebFehler(f"Der Spiegel stammt von einer anderen Programmversion ({meta.get('programm')}, "
                               f"Schema {meta.get('schema')}); dieses Programm ist {VERSION}. Notbetrieb nicht möglich.")
    if _sha256(spiegel) != meta.get("sha256"):
        raise NotbetriebFehler(f"Der Spiegel {Path(spiegel).name} ist beschädigt (Prüfsumme).")
    o = ordner(daten)
    pfad = datei(daten)
    if (o / "pg").exists():         # Rest eines abgebrochenen Anlegens: beiseite, nie löschen
        rest = o / ERLEDIGT / f"abgebrochen_{(jetzt or _jetzt()):%Y-%m-%d_%H%M%S}"
        rest.mkdir(parents=True, exist_ok=True)
        datenspeicher.alle_stoppen()
        os.replace(o / "pg", rest / "pg")
        if pfad.exists():
            os.replace(pfad, rest / DATEI)
    o.mkdir(parents=True, exist_ok=True)
    tmp = o / (DATEI + ".anlegen")
    s = datenspeicher.server(tmp, bin_ordner)       # Server in Daten/Notbetrieb/pg (noch ohne Merkdatei)
    z = s.zugang()
    umg = dict(os.environ, PGPASSWORD=s.passwort() or "", PGCONNECT_TIMEOUT="10")
    # Inhaltsverzeichnis ohne Teile, die nur der Server braucht und nur ein Superuser anlegen darf (Ereignis-Trigger
    # gegen Schemaänderungen am Server): das Programmkonto am PC ist kein Superuser (Schritt 2, 19.11.2026)
    liste = pg_lokal._lauf([pg_abbild._programm("pg_restore"), "--list", str(spiegel)])
    if liste.returncode != 0:
        raise NotbetriebFehler(f"Spiegel nicht lesbar: {liste.stderr.strip()[:300]}")
    toc = o / "spiegel.toc"
    toc.write_text("\n".join(z_ for z_ in liste.stdout.splitlines() if " EVENT TRIGGER " not in z_), encoding="utf-8")
    r = pg_lokal._lauf([pg_abbild._programm("pg_restore"), "-h", "127.0.0.1", "-p", str(z["port"]),
                        "-U", str(z["benutzer"]), "-d", z["datenbank"], "--no-owner", "--no-privileges",
                        "--exit-on-error", "-L", str(toc), str(spiegel)], env=umg, timeout=1800)
    toc.unlink(missing_ok=True)
    if r.returncode != 0:
        raise NotbetriebFehler(f"Spiegel ließ sich nicht einlesen: {r.stderr.strip()[:300]}")
    merk = datenspeicher._merkdatei_schreiben(pfad, dict(art=datenspeicher.POSTGRES, ordner="pg", notbetrieb="1",
                                                         seit=_zeit_text(jetzt or _jetzt())))
    os.replace(merk, pfad)
    from .datenbank import Datenbank
    db = Datenbank(pfad)
    try:
        eingespielt, stand_zeit = [], meta.get("zeit", "")
        for tp, tm in teile_liste(daten, spiegel):       # S4: Änderungen seit dem Vollspiegel, der Reihe nach
            try:
                teil_einspielen(db, tp)
            except Exception as e:      # noqa: BLE001 - Stand bis zum Teil davor bleibt, Notbetrieb geht trotzdem
                from . import protokoll
                protokoll.warnung(f"Notbetrieb: Teilspiegel {tp.name} nicht eingespielt: {e}")
                break
            eingespielt.append(tp.name)
            stand_zeit = tm.get("zeit") or stand_zeit
        _einstellungen_fuer_platz(db, kuerzel, platz or server_betrieb.platz())
        z = dict(art="notbetrieb", kuerzel=str(kuerzel).upper(), platz=platz or server_betrieb.platz(),
                 server=meta.get("server", ""), host=meta.get("host", ""), spiegel=Path(spiegel).name,
                 spiegel_zeit=stand_zeit, voll_zeit=meta.get("zeit", ""), teile=eingespielt,
                 angelegt=_zeit_text(jetzt or _jetzt()), programm=VERSION,
                 basis=angebote_abdruecke(db.con), tabellen=tabellen_abdruecke(db.con), uebertragen={})
        _json_schreiben(o / BASIS_ZEILEN, zeilen_abdruecke(db.con))      # S7: je Zeile, für die Rückkehr-Liste
    finally:
        db.schliessen()
    _zustand_schreiben(daten, z)
    from . import protokoll
    protokoll.info(f"Notbetrieb angelegt aus {Path(spiegel).name} (Stand {meta.get('zeit')}) und "
                   f"{len(z['teile'])} Teilspiegeln (Stand {z['spiegel_zeit']}), {len(z['basis'])} Angebote")
    return z


def _einstellungen_fuer_platz(db, kuerzel, platz):
    """Einstellungen so ablegen, wie dieser Platz/Benutzer sie am Server sah (ohne @platz/@benutzer-Zeilen anderer)."""
    from . import server_betrieb as sb

    class _S:
        pass
    s = _S()
    s.kuerzel, s.platz = str(kuerzel).upper(), platz
    texte = dict(db.con.execute("SELECT name, wert FROM einstellungen").fetchall())
    sicht = sb.sicht(s, texte)
    eigene = {n: w for n, w in sicht.items() if texte.get(n) != w}
    from . import db_verbindung
    with db.con:
        db.con.execute("DELETE FROM einstellungen WHERE name LIKE '@%'")
        for n, w in eigene.items():
            db.con.execute(db_verbindung.EINSTELLUNG_SETZEN, (n, w))
    db._einst_merk = None


def oeffnen(daten):
    """Notbetriebs-Datenbank öffnen; db.notbetrieb = Zustand (Oberfläche: Leiste, vorläufige Nummern)."""
    from .datenbank import Datenbank
    z = zustand(daten)
    if z is None:
        raise NotbetriebFehler("Keine Notbetriebs-Datenbank vorhanden.")
    db = Datenbank(datei(daten))
    db.notbetrieb = z
    return db


def aktiv(db):
    return getattr(db, "notbetrieb", None) is not None


# ------------------------------------------------------------------------------------------------ Rückübertragung
NEU, GEAENDERT, GELOESCHT = "neu", "geändert", "offline gelöscht"


def aenderungen(nb_db, z=None):
    """Was im Notbetrieb anders ist als im Spiegel: dict(angebote=[dict(uid, nummer, art, abdruck)],
    tabellen=[Namen geänderter Stammdaten-Tabellen])."""
    z = z or nb_db.notbetrieb
    basis, uebertragen = z.get("basis", {}), z.get("uebertragen", {})
    jetzt = angebote_abdruecke(nb_db.con)
    out = []
    for uid, w in jetzt.items():
        b = basis.get(uid)
        if b is not None and b["abdruck"] == w["abdruck"]:
            continue
        if uebertragen.get(uid) == w["abdruck"]:
            continue
        out.append(dict(uid=uid, nummer=w["nummer"], art=NEU if b is None else GEAENDERT, abdruck=w["abdruck"],
                        id=w["id"]))
    for uid, b in basis.items():
        if uid not in jetzt:
            out.append(dict(uid=uid, nummer=b["nummer"], art=GELOESCHT, abdruck=None, id=None))
    tab = tabellen_abdruecke(nb_db.con)
    geaendert = sorted(t for t, h in tab.items() if z.get("tabellen", {}).get(t) != h)
    return dict(angebote=out, tabellen=geaendert)


def offen(nb_db, z=None):
    """Anzahl Angebote, die noch zum Server müssen (ohne offline gelöschte)."""
    return sum(1 for a in aenderungen(nb_db, z)["angebote"] if a["art"] != GELOESCHT)


def _ablegen(daten, nummer, art, inhalt):
    o = ordner(daten) / KONFLIKTE
    o.mkdir(parents=True, exist_ok=True)
    p = o / f"{_jetzt():%Y-%m-%d_%H%M%S}_{str(nummer).replace('/', '_')}_{art}.json"
    _json_schreiben(p, inhalt)
    return p


def _geloescht_melden(b, daten, uid, nummer, inhalt):
    """Konflikt: das Angebot wurde am Server gelöscht, während die Übertragung lief (Codex-Befund #806). Die
    Notbetriebs-Fassung liegt als Datei bereit, am Server wird nichts angelegt."""
    b["konflikt"].append(dict(uid=uid, nummer=nummer, am_server_geloescht=True, bearbeiter="",
                              dateien=[str(_ablegen(daten, nummer, "notbetrieb", inhalt))], dazwischen=True))


def uebertragen(daten, nb_db, server_db, entscheidungen=None, melden=None):
    """Änderungen des Notbetriebs zum Server (angemeldet, Schreibrecht). entscheidungen {uid: 'notbetrieb'|'server'|
    'neu'} für Konflikte. Ergebnis: Bericht dict(neu, ersetzt, gleich, konflikt=[dict], uebersprungen, geloescht,
    tabellen, fehler, fertig)."""
    from . import nummern, server_mehrplatz, server_uebernahme, teilen
    melden = melden or (lambda _t: None)
    entscheidungen = entscheidungen or {}
    if server_db.server is None or server_db.server.nur_lesen:
        raise NotbetriebFehler("Übertragen geht nur mit Schreibrecht am Server.")
    z = zustand(daten)
    nb_db.notbetrieb = z
    ae = aenderungen(nb_db, z)
    # Neue Angebote mit vorläufiger Nummer: endgültige Nummern vom Server VOR dem Übertragen, je Familie gemeinsam
    # (V-PB-1 und seine Fassung V-PB-1-2 -> 2026-00042 und 2026-00042-2, Fassungsbezüge mit; Codex-Hinweis #769).
    # Die Notbetriebs-Datenbank trägt dann schon die endgültigen Nummern; ein Abbruch danach schadet nicht.
    vorl = [a["id"] for a in ae["angebote"] if a["art"] == NEU and nummern.vorlaeufig(a["nummer"])
            and server_db.con.execute("SELECT 1 FROM angebote WHERE uid=?", (a["uid"],)).fetchone() is None]
    umbenannt = []
    for aid in vorl:
        if nummern.vorlaeufig(nb_db.con.execute("SELECT nummer FROM angebote WHERE id=?", (aid,)).fetchone()[0]):
            umbenannt += nummern.endgueltig(nb_db, angebot_id=aid, quelle=server_db)
    if umbenannt:
        ae = aenderungen(nb_db, z)
    kuerzel = server_db.server.kuerzel
    arten_s = _arten(server_db.con)
    karte_nb = teilen._uid_karte(nb_db.con, "zukauf_artikel")
    karte_s = {u: i for i, u in teilen._uid_karte(server_db.con, "zukauf_artikel").items()}
    karte_s_uid = teilen._uid_karte(server_db.con, "zukauf_artikel")
    b = dict(neu=[], ersetzt=[], gleich=[], konflikt=[], uebersprungen=[], geloescht=[], fehler=[],
             tabellen=ae["tabellen"], paare=[])        # paare: (Nummer im Notbetrieb, Nummer am Server), S7
    for a in ae["angebote"]:
        uid, nummer = a["uid"], a["nummer"]
        if a["art"] == GELOESCHT:
            b["geloescht"].append(nummer)
            continue
        frueher = (z.get("neu_als") or {}).get(uid)
        if frueher and server_db.con.execute("SELECT 1 FROM angebote WHERE nummer=?", (frueher,)).fetchone():
            # Wiederholung nach Abbruch: als neues Angebot schon am Server (Systemaudit SYS-013), nicht noch einmal
            z["uebertragen"][uid] = a["abdruck"]
            z["neu_als"].pop(uid, None)
            _zustand_schreiben(daten, z)
            b["neu"].append(frueher)
            continue
        r = server_db.con.execute("SELECT id FROM angebote WHERE uid=?", (uid,)).fetchone()
        sid = r[0] if r else None
        server_abdruck = angebot_abdruck(server_db.con, sid, arten_s, karte_s_uid) if sid is not None else None
        basis = (z.get("basis", {}).get(uid) or {}).get("abdruck")
        wahl = entscheidungen.get(uid)
        if server_abdruck == a["abdruck"]:
            b["gleich"].append(nummer)
            z["uebertragen"][uid] = a["abdruck"]
            _zustand_schreiben(daten, z)
            continue
        neu_anlegen = sid is None and a["art"] == NEU
        konflikt = not neu_anlegen and server_abdruck != basis
        if konflikt and wahl == "server":
            inhalt_nb, _n = teilen.angebot_inhalt(nb_db.con, a["id"], karte_nb)
            _ablegen(daten, nummer, "notbetrieb_verworfen", inhalt_nb)
            z["uebertragen"][uid] = a["abdruck"]
            _zustand_schreiben(daten, z)
            b["uebersprungen"].append(nummer)
            continue
        if konflikt and wahl not in ("notbetrieb", "neu"):
            inhalt_nb, _n = teilen.angebot_inhalt(nb_db.con, a["id"], karte_nb)
            dateien = [_ablegen(daten, nummer, "notbetrieb", inhalt_nb)]
            wer = ""
            if sid is not None:
                inhalt_s, _n = teilen.angebot_inhalt(server_db.con, sid)
                dateien.append(_ablegen(daten, nummer, "server", inhalt_s))
                wer = str(inhalt_s["kopf"].get("bearbeiter") or "")
            b["konflikt"].append(dict(uid=uid, nummer=nummer, am_server_geloescht=sid is None, bearbeiter=wer,
                                      dateien=[str(p) for p in dateien]))
            continue
        if sid is not None and wahl != "neu":
            h = server_mehrplatz.inhaber(server_db, server_mehrplatz.objekt_angebot(sid))
            if h is not None and not h["ich"]:
                b["konflikt"].append(dict(uid=uid, nummer=nummer, am_server_geloescht=False, bearbeiter=h["kuerzel"],
                                          dateien=[], reserviert=True))
                continue
        inhalt, netze = teilen.angebot_inhalt(nb_db.con, a["id"], karte_nb)
        geaendert = nb_db.con.execute("SELECT geaendert FROM angebote WHERE id=?", (a["id"],)).fetchone()[0]
        ziel_id = sid
        if sid is None and not konflikt and wahl != "neu" and server_db.con.execute(
                "SELECT 1 FROM angebote WHERE nummer=?", (nummer,)).fetchone() is not None:
            wahl = "neu"                # Nummer am Server schon vergeben (anderes Angebot): neue Nummer, nie ersetzen
        if wahl == "neu" or (konflikt and sid is None):
            inhalt = json.loads(json.dumps(inhalt, default=str))
            inhalt["kopf"]["uid"] = None
            inhalt["kopf"]["nummer"] = nummern.neue_nummer(server_db)
            ziel_id = None
            # Merker VOR dem Schreiben: bricht es nach dem Commit ab, erkennt die Wiederholung das neue Angebot an
            # seiner Nummer und legt es nicht ein zweites Mal an (Systemaudit SYS-013)
            z.setdefault("neu_als", {})[uid] = inhalt["kopf"]["nummer"]
            _zustand_schreiben(daten, z)
        elif sid is not None:
            if server_db.con.execute("SELECT 1 FROM angebote WHERE id=?", (sid,)).fetchone() is None:
                _geloescht_melden(b, daten, uid, nummer, inhalt)        # seit der Entscheidung gelöscht
                continue
            alt, _n = teilen.angebot_inhalt(server_db.con, sid)
            _ablegen(daten, nummer, "server_vorher", alt)          # beide Fassungen bleiben nachvollziehbar
        dazwischen = geloescht = None
        with server_db.con:
            if ziel_id is not None:
                # Zeile sperren und Stand in DIESER Transaktion erneut vergleichen: hat ein Kollege das Angebot seit
                # der Entscheidung geändert, wird nichts ersetzt, sondern es wird ein Konflikt (Systemaudit SYS-014);
                # inzwischen am Server gelöscht ist ebenfalls ein Konflikt (Codex-Befund #806)
                if server_db.con.execute("SELECT id FROM angebote WHERE id=? FOR UPDATE", (ziel_id,)).fetchone() is None:
                    geloescht = ziel_id
                elif angebot_abdruck(server_db.con, ziel_id, arten_s, karte_s_uid) != server_abdruck:
                    dazwischen = ziel_id
            if dazwischen is None and geloescht is None:
                aid = teilen.angebot_einsetzen(server_db.con, inhalt, netze, None, None, angebot_id=ziel_id,
                                               artikel_id=karte_s)
                server_db.con.execute("UPDATE angebote SET bearbeiter=?, geaendert=? WHERE id=?",
                                      (kuerzel, geaendert, aid))
        if geloescht is not None:
            _geloescht_melden(b, daten, uid, nummer, inhalt)
            continue
        if dazwischen is not None:
            inhalt_s, _n = teilen.angebot_inhalt(server_db.con, dazwischen)
            dateien = [_ablegen(daten, nummer, "notbetrieb", inhalt), _ablegen(daten, nummer, "server", inhalt_s)]
            b["konflikt"].append(dict(uid=uid, nummer=nummer, am_server_geloescht=False,
                                      bearbeiter=str(inhalt_s["kopf"].get("bearbeiter") or ""),
                                      dateien=[str(f) for f in dateien], dazwischen=True))
            continue
        if ziel_id is None and wahl != "neu" and not konflikt and nummern.vorlaeufig(nummer):
            neu_nr = nummern.endgueltig(server_db, angebot_id=aid)
            if neu_nr:
                with nb_db.con:         # gleiche Nummer im Notbetrieb, damit der Abdruck wieder passt
                    for alt_nr, nr in neu_nr:
                        nb_db.con.execute("UPDATE angebote SET nummer=? WHERE nummer=?", (nr, alt_nr))
                a["abdruck"] = angebot_abdruck(nb_db.con, a["id"])
        pruef = angebot_abdruck(server_db.con, aid, arten_s, teilen._uid_karte(server_db.con, "zukauf_artikel"))
        server_nr = server_db.con.execute("SELECT nummer FROM angebote WHERE id=?", (aid,)).fetchone()[0]
        if wahl == "neu" or (konflikt and sid is None):
            z["uebertragen"][uid] = a["abdruck"]
            z.get("neu_als", {}).pop(uid, None)
            b["neu"].append(server_nr)
            b["paare"].append((nummer, server_nr))
        elif pruef != a["abdruck"]:
            b["fehler"].append(nummer)
            continue
        else:
            z["uebertragen"][uid] = a["abdruck"]
            (b["ersetzt"] if sid is not None else b["neu"]).append(server_nr)
            b["paare"].append((nummer, server_nr))
        _zustand_schreiben(daten, z)
    if b["neu"] or b["ersetzt"]:
        server_uebernahme._neu_laden_melden(server_db.con)
        with contextlib.suppress(Exception):
            server_mehrplatz.protokollieren(server_db, "notbetrieb", f"Notbetrieb übertragen: {len(b['neu'])} neu, "
                                            f"{len(b['ersetzt'])} ersetzt, {len(b['konflikt'])} Konflikte")
    b["fertig"] = not b["konflikt"] and not b["fehler"]
    melden(bericht_text(b))
    from . import protokoll
    protokoll.info("Notbetrieb-Übertragung: " + bericht_text(b))
    return b


def bericht_text(b):
    teile = [f"{len(b['neu'])} neu", f"{len(b['ersetzt'])} ersetzt", f"{len(b['gleich'])} schon gleich"]
    if b["uebersprungen"]:
        teile.append(f"{len(b['uebersprungen'])} Server-Fassung behalten")
    if b["konflikt"]:
        teile.append(f"{len(b['konflikt'])} Konflikt(e): " + ", ".join(k["nummer"] for k in b["konflikt"][:8]))
    if b["fehler"]:
        teile.append("ABWEICHUNG nach dem Schreiben: " + ", ".join(b["fehler"][:8]))
    if b["geloescht"]:
        teile.append(f"{len(b['geloescht'])} offline gelöscht (am Server nicht gelöscht; Liste für den Verwalter)")
    if b["tabellen"]:
        teile.append("Stammdaten/Einstellungen im Notbetrieb geändert (nicht automatisch übertragen, der Verwalter "
                     "entscheidet je Zeile in der Serververwaltung → Notbetrieb-Listen …): " + ", ".join(b["tabellen"][:8]))
    if b.get("dateien"):
        teile.append(f"{b['dateien']} Dateien aus Angebotsordnern in die Ablage am Server kopiert")
    return "; ".join(teile)


def abschliessen(daten, jetzt=None):
    """Alles übertragen: Notbetriebs-Datenbank nach Erledigt/<Zeit> (Server dieses Ordners vorher stoppen)."""
    from . import datenspeicher
    o = ordner(daten)
    ziel = o / ERLEDIGT / f"{(jetzt or _jetzt()):%Y-%m-%d_%H%M%S}"
    ziel.mkdir(parents=True, exist_ok=True)
    s = datenspeicher._server.pop(o.resolve(), None)
    if s is not None:
        s.stoppen()
    for p in list(o.iterdir()):         # alles außer Spiegel, Anmeldung und den erledigten Ständen
        if p.name not in (SPIEGEL, ERLEDIGT, ANMELDUNG):
            os.replace(p, ziel / p.name)
    from . import protokoll
    protokoll.info(f"Notbetrieb abgeschlossen, Daten unter {ziel}")
    return ziel


# ------------------------------------------------------------------------------------------------ Rückkehr (S7)
def _melde_tabellen(con):
    from . import db_verbindung
    return [t for t in sorted(db_verbindung.tabellen(con))
            if t not in _NICHT_MELDEN and not t.startswith(("server_", "zg_", "teilen_"))]


def zeilen_lesen(con, t):
    """(Schlüsselspalten, {Schlüssel-JSON: Zeile}) einer Tabelle oder None (ohne Schlüssel: nur als Ganzes gemeldet).
    Schlüssel: Kennung uid, bei Einstellungen der Name, sonst der Primärschlüssel."""
    from . import db_verbindung
    spalten = sorted(db_verbindung.spalten(con, t))
    schl = ["uid"] if "uid" in spalten else ["name"] if t == "einstellungen" else _schluessel(con, t)
    if not schl:
        return None
    out = {}
    for r in con.execute(f'SELECT {", ".join(chr(34) + c + chr(34) for c in spalten)} FROM "{t}"').fetchall():
        d = {c: _wert_aus(w) for c, w in zip(spalten, r)}
        out[json.dumps([d.get(c) for c in schl], default=str, ensure_ascii=False)] = d
    return schl, out


def _zeile_abdruck(d):
    roh = json.dumps({k: w for k, w in d.items() if k != "id"}, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()[:24]


def zeilen_abdruecke(con):
    """{Tabelle: {Schlüssel: Prüfwert}} der Stammdaten und Einstellungen (beim Anlegen des Notbetriebs)."""
    out = {}
    for t in _melde_tabellen(con) + ["einstellungen"]:
        try:
            r = zeilen_lesen(con, t)
        except Exception as e:      # noqa: BLE001 - Tabelle dann nur als Ganzes gemeldet
            from . import protokoll
            protokoll.warnung(f"Notbetrieb: Zeilen von {t} nicht gemerkt: {e}")
            continue
        if r is not None:
            out[t] = {k: _zeile_abdruck(d) for k, d in r[1].items()}
    return out


def _einstellungen_server(server_db, kuerzel, platz):
    """Einstellungen am Server so, wie dieser Platz/Benutzer sie sieht: {Schlüssel-JSON: Zeile}."""
    from . import server_betrieb as sb

    class _S:
        pass
    s_ = _S()
    s_.kuerzel, s_.platz = str(kuerzel).upper(), platz
    texte = dict(server_db.con.execute("SELECT name, wert FROM einstellungen").fetchall())
    return {json.dumps([n], ensure_ascii=False): dict(name=n, wert=w) for n, w in sb.sicht(s_, texte).items()}


def _einstellung_intern(name):
    """Merker des Programms (Stände, Nummern-Merker, Ordner-Umnummerierung): nie in die Rückkehr-Liste."""
    from . import angebotsordner
    from . import server_betrieb as sb
    return (name in ("benutzer_kuerzel", angebotsordner.UMNUMMERIERT) or str(name).endswith(sb.FIRMA_ENDUNGEN)
            or str(name).startswith(("notbetrieb_", "zuletzt_")) or "letzte_" in str(name))


def _einstellung_ziel(name, kuerzel, platz):
    from . import server_betrieb as sb
    b = sb.bereich(name)
    if b == "platz":
        return f"{sb.PLATZ_PRAEFIX}{platz}:{name}"
    if b == "benutzer":
        return f"{sb.BENUTZER_PRAEFIX}{str(kuerzel).upper()}:{name}"
    return name


def rueckkehr_liste(daten, nb_db, server_db, ae=None, z=None, jetzt=None):
    """S7: offline geänderte, neue und gelöschte Stammdaten-Zeilen und Einstellungen sowie offline gelöschte
    Angebote als Liste für den Verwalter (nie automatisch übernommen). Je Zeile: Wert im Notbetrieb und am Server
    jetzt. Zeilen, die am Server schon gleich sind, fehlen. Ergebnis: dict (leer: zeilen [] und angebote [])."""
    z = z or nb_db.notbetrieb
    ae = ae or aenderungen(nb_db, z)
    basis = _json_lesen(ordner(daten) / BASIS_ZEILEN) or {}
    kuerzel, platz = z.get("kuerzel", ""), z.get("platz", "")
    zeilen = []
    for t in list(ae["tabellen"]) + ["einstellungen"]:
        if t not in basis:
            continue
        try:
            r = zeilen_lesen(nb_db.con, t)
            if r is None:
                continue
            schl, nb = r
            if t == "einstellungen":
                srv = _einstellungen_server(server_db, kuerzel, platz)
            else:
                rs = zeilen_lesen(server_db.con, t)
                srv = rs[1] if rs else {}
        except Exception as e:      # noqa: BLE001 - Tabelle bleibt als Ganzes gemeldet (Bericht)
            from . import protokoll
            protokoll.warnung(f"Notbetrieb: Rückkehr-Liste für {t} nicht erstellt: {e}")
            continue
        for k, d in nb.items():
            if t == "einstellungen" and _einstellung_intern(d.get("name")):
                continue
            h = _zeile_abdruck(d)
            if basis[t].get(k) == h:
                continue
            s_ = srv.get(k)
            if s_ is not None and _zeile_abdruck(s_) == h:
                continue
            e = dict(tabelle=t, schluessel=k, spalten=schl, art="neu" if k not in basis[t] else "geaendert",
                     notbetrieb=d, server=s_, felder=[c for c in d if c != "id" and (s_ or {}).get(c) != d[c]])
            if t == "einstellungen":
                e["ziel"] = _einstellung_ziel(d["name"], kuerzel, platz)
            zeilen.append(e)
        for k in basis[t]:
            if k not in nb and k in srv:
                zeilen.append(dict(tabelle=t, schluessel=k, spalten=schl, art="geloescht", notbetrieb=None,
                                   server=srv[k], felder=[]))
    angebote = [dict(uid=a["uid"], nummer=a["nummer"]) for a in ae["angebote"] if a["art"] == GELOESCHT
                and server_db.con.execute("SELECT 1 FROM angebote WHERE uid=?", (a["uid"],)).fetchone()]
    return dict(format=1, kuerzel=kuerzel, platz=platz, zeit=_zeit_text(jetzt or _jetzt()), zeilen=zeilen,
                angebote=angebote, entschieden={})


def rueckkehr_schreiben(liste, daten, server_ablage=None):
    """Liste in die Ablage am Server (_Notbetrieb, dort sieht sie der Verwalter) und als Kopie in den Notbetrieb-
    Ordner. Ergebnis: Pfad am Server oder lokal."""
    name = f"{sauber_name(liste['kuerzel'])}_{liste['zeit'].replace(':', '').replace('-', '')}.json"
    lokal = ordner(daten) / "Rueckkehr" / name
    lokal.parent.mkdir(parents=True, exist_ok=True)
    _json_schreiben(lokal, liste)
    if server_ablage is not None:
        try:
            ziel = Path(server_ablage) / RUECKKEHR / name
            ziel.parent.mkdir(parents=True, exist_ok=True)
            _json_schreiben(ziel, liste)
            return ziel
        except OSError as e:
            from . import protokoll
            protokoll.warnung(f"Notbetrieb: Rückkehr-Liste nicht in der Ablage am Server: {e}")
    return lokal


def sauber_name(text):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in str(text or "PC"))[:40]


def rueckkehr_listen(server_ablage):
    """Offene Rückkehr-Listen in der Ablage am Server: [(Pfad, Liste)]."""
    o = Path(server_ablage) / RUECKKEHR if server_ablage else None
    if o is None or not o.is_dir():
        return []
    out = []
    for p in sorted(o.glob("*.json")):
        liste = _json_lesen(p)
        if liste and liste.get("format") == 1:
            out.append((p, liste))
    return out


def eintraege(liste):
    """Offene Einträge einer Liste: [(Schlüssel, Text)]; Schlüssel 'z<n>' Zeile, 'a<n>' gelöschtes Angebot."""
    out = []
    for i, e in enumerate(liste["zeilen"]):
        k = f"z{i}"
        if k in liste["entschieden"]:
            continue
        name = e.get("ziel") or ", ".join(str(x) for x in json.loads(e["schluessel"]))
        if e["art"] == "geloescht":
            text = f"{e['tabelle']} {name}: offline gelöscht"
        else:
            werte = "; ".join(f"{c}: {_kurz((e['server'] or {}).get(c))} → {_kurz(e['notbetrieb'].get(c))}"
                              for c in e["felder"][:6])
            text = f"{e['tabelle']} {name}: {'neu' if e['art'] == 'neu' else 'geändert'} ({werte})"
        out.append((k, text))
    for i, a in enumerate(liste["angebote"]):
        k = f"a{i}"
        if k not in liste["entschieden"]:
            out.append((k, f"Angebot {a['nummer']}: offline gelöscht"))
    return out


def _kurz(w):
    t = "–" if w in (None, "") else (w if isinstance(w, str) else json.dumps(w, ensure_ascii=False, default=str))
    return t if len(t) <= 40 else t[:37] + "…"


def _zeile_anwenden(con, e):
    if e["tabelle"] == "einstellungen":
        from . import db_verbindung
        con.execute(db_verbindung.EINSTELLUNG_SETZEN, (e["ziel"], _wert_ein(e["notbetrieb"]["wert"])))
        return
    t, schl = e["tabelle"], e["spalten"]
    werte_k = json.loads(e["schluessel"])
    wo = " AND ".join(f'"{c}" = ?' for c in schl)
    if e["art"] == "geloescht":
        con.execute(f'DELETE FROM "{t}" WHERE {wo}', werte_k)
        return
    d = {c: _wert_ein(w) for c, w in e["notbetrieb"].items() if c != "id"}
    if con.execute(f'SELECT 1 FROM "{t}" WHERE {wo}', werte_k).fetchone():
        rest = [c for c in d if c not in schl]
        con.execute(f'UPDATE "{t}" SET {", ".join(chr(34) + c + chr(34) + " = ?" for c in rest)} WHERE {wo}',
                    [d[c] for c in rest] + werte_k)
    else:
        con.execute(f'INSERT INTO "{t}" ({", ".join(chr(34) + c + chr(34) for c in d)}) '
                    f'VALUES ({", ".join("?" * len(d))})', list(d.values()))


def rueckkehr_entscheiden(server_db, pfad, schluessel, uebernehmen, wer=""):
    """Gewählte Einträge einer Rückkehr-Liste übernehmen (an den Server schreiben) oder verwerfen; die Entscheidung
    steht in der Liste. Sind alle entschieden, wandert sie nach _Notbetrieb/Erledigt. Ergebnis: dict(ok, fehler)."""
    from . import db_verbindung
    liste = _json_lesen(pfad)
    out = dict(ok=[], fehler=[])
    for k in schluessel:
        if k in liste["entschieden"]:
            continue
        try:
            if uebernehmen and k.startswith("z"):
                with server_db.con:
                    _zeile_anwenden(server_db.con, liste["zeilen"][int(k[1:])])
                if liste["zeilen"][int(k[1:])]["tabelle"] == "einstellungen":
                    server_db._einst_merk = None
            elif uebernehmen and k.startswith("a"):
                a = liste["angebote"][int(k[1:])]
                r = server_db.con.execute("SELECT id FROM angebote WHERE uid=?", (a["uid"],)).fetchone()
                if r:
                    server_db.angebot_in_papierkorb(r[0])
        except (db_verbindung.DbFehler, ValueError, PermissionError) as e:    # PermissionError: Löschschutz
            out["fehler"].append((k, str(e)[:200]))
            continue
        liste["entschieden"][k] = dict(wahl="übernommen" if uebernehmen else "verworfen", wer=wer,
                                       zeit=_zeit_text(_jetzt()))
        out["ok"].append(k)
    _json_schreiben(Path(pfad), liste)
    if not eintraege(liste):
        ziel = Path(pfad).parent / ERLEDIGT / Path(pfad).name
        ziel.parent.mkdir(parents=True, exist_ok=True)
        os.replace(pfad, ziel)
        out["erledigt"] = str(ziel)
    return out


def dateien_mitnehmen(nb_db, b, lokal, ablage):
    """S7: offline erzeugte Dateien (Angebotsordner mit PDF, CSV, STEP, Fassungen) der übertragenen Angebote aus der
    lokalen Ablage in die Ablage am Server; geänderte Nummern (vorläufig -> endgültig, als neues Angebot) bekommen
    den Ordner unter der neuen Nummer. Nichts wird überschrieben. Ergebnis: Anzahl Dateien."""
    from . import angebotsordner
    if not lokal or not ablage or not Path(lokal).is_dir() or Path(lokal).resolve() == Path(ablage).resolve():
        return 0
    frueher = {neu: alt for alt, neu in (nb_db.einstellung(angebotsordner.UMNUMMERIERT) or [])}
    n = 0
    for offline, server_nr in b.get("paare") or []:
        q = angebotsordner.finden(lokal, offline) or (angebotsordner.finden(lokal, frueher[offline])
                                                      if offline in frueher else None)
        if q is None:
            continue
        ziel = angebotsordner.finden(ablage, server_nr)
        if ziel is None:
            rest = q.name.split(" ", 1)[1] if " " in q.name else ""
            ziel = Path(ablage) / angebotsordner.ordnername(server_nr, rest)
        n += angebotsordner.mitnehmen(q, ablage, ziel)
    return n
