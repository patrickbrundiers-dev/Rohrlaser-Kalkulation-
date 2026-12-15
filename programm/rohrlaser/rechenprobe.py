"""Rechenprobe eines Angebots (Performance-Plan 15.12.2026, Paket P0).

Warum: Auf Patricks PC brauchte Optimieren im Angebot 2026-00241 (77 Positionen, 2.152 Teile) 74 s, ein erfundenes
Testangebot gleicher Größe im Container 0,47 s. Der Engpass steckt in den echten Daten. Die Rechenprobe enthält alles,
was die Rechnung des Angebots braucht, damit es ohne die Datendatei nachgerechnet und gemessen werden kann
(werkzeuge/rechenprobe.py, gleicher Fingerabdruck vorher/nachher = bitgleich).

Inhalt (JSON): Angebotskopf und Positionen so, wie das offene Angebot sie rechnet; die Stammdatenzeilen, aus denen das
Programm den Rechenkontext baut (db._kontext_bauen), die Rechentabellen (db.tabellen), die Einstellungen, die freien
Reststücke (nur mit Lager und Reststücken) und den Monat des Materialindex.

Nicht enthalten bzw. ersetzt: Kundenname, Ansprechpartner, Anfrage-/Projekttexte und Bemerkung des Kopfs; alle Kunden
außer ihren Kundennummern (nur die Auswahlliste braucht sie); Lieferanten und Mail-Vorlagen nur mit Namen;
Einstellungen mit Passwörtern, Zugängen, Pfaden, Firmen- und Absenderdaten stehen auf ihrer Vorgabe.

Selbstprüfung beim Erstellen: Die Kalkulation des gespeicherten Schnittplans wird mit den Eingaben des offenen
Angebots und mit den aus der Probe wieder aufgebauten Eingaben gerechnet; gleicher Fingerabdruck = die Probe rechnet
genauso wie das Programm („bitgleich“ in der Probe). Ohne Qt.
"""
import base64
import datetime
import hashlib
import json
import re
import time

FORMAT = 1
DATEI = "rechenprobe.json"

KONTEXT_TABELLEN = ("profile", "werkstoffe", "maschinen", "oberflaechen", "stundensaetze", "schneiddaten",
                    "zukauf_kategorien", "zukauf_lieferanten", "schweissverfahren", "materialgruppen", "mail_vorlagen",
                    "qualitaetsstufen")
NUR_NAMEN = ("zukauf_lieferanten", "mail_vorlagen")      # kontext_aus braucht davon nur die Namen

KOPF_PRIVAT = ("kunde", "kundenreferenz", "projekt", "bemerkung")
_KOPF_MUSTER = re.compile(r"mail|telefon|ansprech|anrede|strasse|adresse", re.I)
_EINST_MUSTER = re.compile(r"passw|kennw|hash|schluessel|token|geheim|secret|lizenz|smtp|mail|telefon|bank|iban|"
                           r"\bbic|firma|absender|signatur|adresse|strasse|benutzer|kuerzel|pfad|ordner|server|"
                           r"zugang|anmeld|outlook|ppease", re.I)
KUNDE_ERSATZ = "Kunde (Rechenprobe)"


# ------------------------------------------------------------------------------------------------- JSON
def _json_wert(x):
    if isinstance(x, (bytes, bytearray, memoryview)):
        return {"__bytes__": base64.b64encode(bytes(x)).decode("ascii")}
    if isinstance(x, (datetime.date, datetime.datetime)):
        return x.isoformat()
    if isinstance(x, (set, frozenset, tuple)):
        return list(x)
    try:
        return float(x)                 # Decimal aus PostgreSQL
    except (TypeError, ValueError):
        return str(x)


def _json_zurueck(d):
    if len(d) == 1 and "__bytes__" in d:
        return base64.b64decode(d["__bytes__"])
    return d


def text(probe):
    return json.dumps(probe, ensure_ascii=False, default=_json_wert, separators=(",", ":"))


def laden(daten):
    """Probe aus Text, Bytes oder Pfad (auch aus einem Support-Paket: ZIP mit rechenprobe.json)."""
    from pathlib import Path
    if isinstance(daten, (str, Path)) and not str(daten).lstrip().startswith("{"):
        p = Path(daten)
        if p.suffix.lower() == ".zip":
            import zipfile
            with zipfile.ZipFile(p) as z:
                daten = z.read(DATEI)
        else:
            daten = p.read_bytes()
    if isinstance(daten, bytes):
        daten = daten.decode("utf-8")
    probe = json.loads(daten, object_hook=_json_zurueck)
    if probe.get("format") != FORMAT:
        raise ValueError(f"Rechenprobe im Format {probe.get('format')}, erwartet {FORMAT}")
    return probe


def fingerabdruck(wert):
    """Wie werkzeuge/rechen_benchmark.py: über die ungerundete Darstellung (repr)."""
    return hashlib.blake2b(repr(wert).encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()


# ------------------------------------------------------------------------------------------------- Schutz
def kopf_ohne_kunde(kopf):
    out = dict(kopf)
    for n in list(out):
        if n in KOPF_PRIVAT or _KOPF_MUSTER.search(n):
            if out[n] not in (None, ""):
                out[n] = KUNDE_ERSATZ if n == "kunde" else ""
    return out


def einstellungen_ohne_privates(einst):
    """Einstellungen mit privaten Werten auf der Vorgabe. Ergebnis: (Einstellungen, Namen der ersetzten)."""
    from .stammdaten import EINSTELLUNGEN
    vorgabe = {e.name: e.vorgabe for e in EINSTELLUNGEN}
    out, ersetzt = dict(einst), []
    for n in sorted(out):
        if _EINST_MUSTER.search(n) and out[n] != vorgabe.get(n):
            out[n] = vorgabe.get(n)
            ersetzt.append(n)
    return out, ersetzt


# ------------------------------------------------------------------------------------------------- Erstellen
def erstellen(db, angebot_id, kopf=None, positionen=None, pruefen=True, k_live=None, tab_live=None, einst_live=None):
    """Rechenprobe des Angebots. kopf/positionen: so, wie das offene Angebot sie rechnet (Vorgabe: aus der
    Datendatei); k_live/tab_live/einst_live: dessen Rechenkontext für die Selbstprüfung (Vorgabe: wie
    AngebotSeite.neu_laden aus der Datendatei). Ergebnis: dict (JSON-fähig mit text())."""
    from . import materialindex, rechnen
    from . import VERSION
    t0 = time.perf_counter()
    kopf = dict(db.angebot(angebot_id) if kopf is None else kopf)
    positionen = [dict(p) for p in (db.positionen(angebot_id) if positionen is None else positionen)]
    zeilen = {t: [dict(z) for z in db.zeilen(t)] for t in KONTEXT_TABELLEN}
    for t in NUR_NAMEN:
        zeilen[t] = [{"name": z.get("name")} for z in zeilen[t]]
    einst_db, ersetzt = einstellungen_ohne_privates(db.einstellungen())
    tab = dict(db.tabellen())
    tab["einstellungen"], _ = einstellungen_ohne_privates(tab.get("einstellungen") or {})
    reste = []
    if rechnen.reste_an(rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab, einst_db))):
        try:
            from . import lager
            reste = lager.reste_fuer_nesting(db, angebot_id)
        except Exception:       # noqa: BLE001 – wie AngebotSeite.nesting_tabellen
            reste = []
    probe = dict(
        format=FORMAT, version=VERSION, erstellt=datetime.datetime.now().isoformat(timespec="seconds"),
        nummer=kopf.get("nummer"), positionen_anzahl=len(positionen),
        teile=sum(int(rechnen._n(p.get("stueck"))) for p in positionen if rechnen.position_aktiv(p)),
        kopf=kopf_ohne_kunde(kopf), positionen=positionen, kontext_zeilen=zeilen,
        profilformen=[s.strip() for s in (db.einstellung("profilformen") or "").splitlines() if s.strip()],
        kategorien=[s.strip() for s in (db.einstellung("kategorien") or "").splitlines() if s.strip()],
        fracht=db.fracht_daten(), kundennummern=sorted({z.get("kundennr") for z in db.zeilen("kunden")
                                                       if z.get("kundennr")}),
        material_index=db.zeilen("material_index"), monat=materialindex.monat(),
        tabellen=tab, einstellungen=einst_db, lager_reste=reste, ersetzt=ersetzt)
    probe = laden(text(probe))          # genau das, was in der Datei steht
    if pruefen:
        probe["pruefung"] = selbstpruefung(db, probe, kopf, positionen, k_live, tab_live, einst_live)
    probe["dauer_s"] = round(time.perf_counter() - t0, 2)
    return probe


def eingaben(probe):
    """Eingaben wie im offenen Angebot aus der Probe aufbauen: dict(kopf, positionen, k, tabellen,
    nesting_tabellen, einst, k_aktuell, tabellen_aktuell, einst_db, frueher)."""
    from . import materialindex, rechnen
    from .fracht_daten import listen_aus
    from .stammdaten import kontext_aus
    kopf = rechnen.kopie(probe["kopf"])
    positionen = rechnen.kopie(probe["positionen"])
    k_akt = kontext_aus(rechnen.kopie(probe["kontext_zeilen"]), probe["profilformen"], probe["kategorien"])
    k_akt.listen = listen_aus(rechnen.kopie(probe["fracht"]), [{"kundennr": n} for n in probe["kundennummern"]])
    k_akt.werkstoffe = materialindex.anwenden(k_akt.werkstoffe, rechnen.kopie(probe["material_index"]),
                                              probe["monat"])
    tab_akt = rechnen.kopie(probe["tabellen"])
    k, tab = rechnen.preisbasis_anwenden(kopf, k_akt, tab_akt)
    einst_db = rechnen.kopie(probe["einstellungen"])
    einst = rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab, einst_db))
    reste = rechnen.kopie(probe.get("lager_reste") or [])
    nesting = dict(tab, lager_reste=reste) if reste and rechnen.reste_an(einst) else tab
    frueher = kopf.get("ergebnis") if ((einst or {}).get("stangenplan_stabil") or "ja") == "ja" else None
    return dict(kopf=kopf, positionen=positionen, k=k, tabellen=tab, nesting_tabellen=nesting, einst=einst,
                k_aktuell=k_akt, tabellen_aktuell=tab_akt, einst_db=einst_db, frueher=frueher)


def selbstpruefung(db, probe, kopf, positionen, k_live=None, tab_live=None, einst_live=None):
    """Kalkulation des gespeicherten Schnittplans mit den Eingaben des Programms und mit denen der Probe."""
    from . import rechnen
    ergebnis = kopf.get("ergebnis")
    if not ergebnis:
        return dict(bitgleich=None, grund="nicht optimiert")
    if k_live is None or tab_live is None or einst_live is None:
        k_a, t_a = db.kontext(), db.tabellen()
        k_live, tab_live = rechnen.preisbasis_anwenden(kopf, k_a, t_a)
        einst_live = rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab_live, db.einstellungen()))
    e = eingaben(probe)
    try:
        t = time.perf_counter()
        live = fingerabdruck(rechnen.kalkulation(kopf, positionen, ergebnis, k_live, tab_live, einst_live))
        dauer = time.perf_counter() - t
        nach = fingerabdruck(rechnen.kalkulation(e["kopf"], e["positionen"], e["kopf"].get("ergebnis"), e["k"],
                                                 e["tabellen"], e["einst"]))
    except Exception as f:      # noqa: BLE001 – die Probe ist trotzdem brauchbar, nur ungeprüft
        return dict(bitgleich=None, grund=f"{type(f).__name__}: {f}")
    return dict(bitgleich=live == nach, kalkulation_programm=live, kalkulation_probe=nach,
                kalkulation_s=round(dauer, 2))
