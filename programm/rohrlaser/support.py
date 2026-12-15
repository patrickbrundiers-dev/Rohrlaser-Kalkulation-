"""Support-Paket (Vorschlag S2, Patrick 02.11.2026 „S2a“: ZIP erstellen und Ordner öffnen, den Versand macht der Nutzer).

Hilfe → „Support-Paket erstellen …“ (und der Knopf „Support-Paket“ in der Fehlermeldung) legt im Ordner
Daten/Support eine Datei „Support_JJJJ-MM-TT_HHMM.zip“ an mit:
- fehler.log (+ fehler.log.1/.2, das Fehlerprotokoll aus Daten/Protokoll),
- tempo.log (+ Vorgänger) und tempo.txt: langsame Schritte des Zeitwächters (Optimierungsplan A3), falls vorhanden,
- info.txt: Programmversion, Datenschema, Lizenzstand, Betriebssystem, Datenort,
- systempruefung.txt: dieser Rechner gegen die Systemvoraussetzungen,
- verweise.json: Anzahl der Zeilen, deren Verweis auf Angebot/Position ins Leere zeigt (db_verweise, keine Inhalte),
- einstellungen.json: die Einstellungen OHNE Passwörter, Bilder (Logo) und Kundendaten (es stehen keine Kunden,
  Angebote oder Preise darin),
- optional (Haken, Vorgabe aus) das gerade offene Angebot als angebot.json (Kopf ohne Kundenname + Positionen, ohne 3D-Netze),
- pruefsammlung/: im STEP-Prüfdialog von Hand geänderte Arten (art_korrekturen: Kennwerte und Vorschaubild, keine
  STEP-Dateien und keine Datei-/Artikelnamen; Vorschlag N5).
Ohne Qt, damit Tests es nutzen können."""
import datetime
import json
import platform
import zipfile
from pathlib import Path

from . import protokoll, tempo

ORDNER = "Support"
# Einstellungen, die nie ins Paket gehören (zusätzlich zu art passwort/bild)
GEHEIM = ("passwort", "kennwort", "schluessel", "token", "hash", "geheim")


def einstellungen_sauber(db):
    """Einstellungen ohne Passwörter, Schlüssel und Bilder: {name: wert}."""
    from .stammdaten import EINSTELLUNGEN
    arten = {e.name: e.art for e in EINSTELLUNGEN}
    out = {}
    for name, wert in db.einstellungen().items():
        if arten.get(name) in ("passwort", "bild") or any(g in name.lower() for g in GEHEIM):
            out[name] = "(entfernt)" if wert not in (None, "") else ""
            continue
        out[name] = wert
    return out


def protokolldateien(ordner):
    """fehler.log und die rotierten Vorgänger im Protokollordner, dazu absturz.log (harte Abstürze, 16.11.2026)."""
    ordner = Path(ordner)
    return [p for p in (ordner / protokoll.DATEI, ordner / f"{protokoll.DATEI}.1", ordner / f"{protokoll.DATEI}.2",
                        ordner / protokoll.ABSTURZ) if p.is_file() and p.stat().st_size]


def info_text(db, lizenz_text=None, version=None):
    from . import VERSION
    from .datenbank import SCHEMA_VERSION
    zeilen = [f"Programmversion: {version or VERSION}", f"Datenschema: {SCHEMA_VERSION}",
              f"Lizenz: {lizenz_text or 'nicht geprüft'}",
              f"Betriebssystem: {platform.platform()}", f"Python: {platform.python_version()}",
              f"Datendatei: {getattr(db, 'pfad', '')}",
              f"Nur lesen: {'ja' if getattr(db, 'nur_lesen', False) else 'nein'}",
              f"Erstellt: {datetime.datetime.now().isoformat(timespec='seconds')}"]
    return "\n".join(zeilen) + "\n"


def system_text(zeilen):
    return "\n".join(f"{b}: {g} (mindestens {m}, empfohlen {e}) – {s}" for b, g, m, e, s in zeilen) + "\n"


def angebot_daten(db, angebot_id):
    """Kopf und Positionen des offenen Angebots (ohne Netze) für das Paket, Kundenname und Ansprechpartner ersetzt
    wie in der Rechenprobe (Codex-Befund zu PR 915: der Haken verspricht „ohne Kundenname“)."""
    from .rechenprobe import kopf_ohne_kunde
    kopf = kopf_ohne_kunde(db.angebot(angebot_id) or {})
    kopf.pop("ergebnis", None)
    return dict(kopf=kopf, positionen=[dict(p) for p in db.positionen(angebot_id, mit_alternativen=True)])


def erstellen(db, ziel_ordner=None, protokoll_ordner=None, lizenz_text=None, system=None, angebot_id=None,
              jetzt=None, mit_step=False, rechenprobe=None):
    """ZIP schreiben. ziel_ordner: Vorgabe Daten/Support neben der Datendatei; protokoll_ordner: Vorgabe
    Daten/Protokoll; system = Zeilen von systempruefung.pruefen (None = jetzt prüfen); angebot_id = offenes Angebot
    beilegen (None = nicht); mit_step = STEP-Dateien der Problemteile aus der Prüfsammlung beilegen (Patrick
    01.12.2026, Kundendaten: nur mit Haken); rechenprobe = Rechenprobe des beigelegten Angebots (rechenprobe.py,
    Performance-Plan P0) als rechenprobe.json. Ergebnis: dict(pfad, dateien=[Namen im ZIP], groesse [Byte])."""
    daten = Path(db.pfad).parent
    ziel_ordner = Path(ziel_ordner or daten / ORDNER)
    protokoll_ordner = Path(protokoll_ordner or daten / "Protokoll")
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    jetzt = jetzt or datetime.datetime.now()
    pfad = ziel_ordner / f"Support_{jetzt:%Y-%m-%d_%H%M}.zip"
    if system is None:
        from . import systempruefung
        try:
            system = systempruefung.pruefen(daten)
        except Exception as f:          # Systemprüfung darf das Paket nie verhindern
            system = [("Systemprüfung", f"nicht möglich ({type(f).__name__})", "", "", "?")]
    dateien = []
    with zipfile.ZipFile(pfad, "w", zipfile.ZIP_DEFLATED) as z:
        for p in protokolldateien(protokoll_ordner) + tempo.dateien(protokoll_ordner):
            z.write(p, p.name)
            dateien.append(p.name)
        if tempo.dateien(protokoll_ordner):     # Zeitwächter (A3): Zusammenfassung der langsamen Schritte
            z.writestr("tempo.txt", tempo.auswerten(protokoll_ordner))
            dateien.append("tempo.txt")
        try:                                    # Diagnose: Rechenzähler, Merker, Datenbank seit Programmstart
            from . import diagnose
            z.writestr("diagnose.txt", diagnose.bericht())
            dateien.append("diagnose.txt")
        except Exception as e:      # noqa: BLE001 – Support-Paket entsteht auch ohne Diagnose
            from . import protokoll
            protokoll.warnung(f"Diagnose für das Support-Paket: {type(e).__name__}: {e}")
        try:                                    # Fenster und Menüs, die gerade offen sind (27.11.2026)
            from . import geister
            z.writestr("fenster.txt", geister.fenster_bericht())
            dateien.append("fenster.txt")
        except Exception as e:      # noqa: BLE001 – Support-Paket entsteht auch ohne fenster.txt
            from . import protokoll
            protokoll.warnung(f"Fensterliste für das Support-Paket: {type(e).__name__}: {e}")
        for name, inhalt in (("info.txt", info_text(db, lizenz_text)), ("systempruefung.txt", system_text(system)),
                             ("einstellungen.json", json.dumps(einstellungen_sauber(db), ensure_ascii=False,
                                                               indent=1, default=str))):
            z.writestr(name, inhalt)
            dateien.append(name)
        from . import lizenz as _lizenz     # Lizenz 2.0 L2-4: Lizenzprotokoll dieses Rechners (ohne Schlüssel)
        zeilen = _lizenz.protokoll_lesen(_lizenz.ordner(Path(db.pfad).parent), _lizenz.PROTOKOLL_ZEILEN)
        if zeilen:
            z.writestr("lizenz_protokoll.txt", "\n".join(zeilen) + "\n")
            dateien.append("lizenz_protokoll.txt")
        from . import db_verweise           # Systemprüfung DB-01: Zeilen, die ins Leere zeigen (nur Anzahlen)
        z.writestr("verweise.json", json.dumps(db_verweise.zaehlen(db), ensure_ascii=False, indent=1))
        dateien.append("verweise.json")
        from . import art_korrekturen       # N5: von Hand geänderte Arten (Kennwerte und Bilder, keine STEP-Dateien)
        for p in art_korrekturen.dateien(art_korrekturen.ordner(db.pfad)):
            z.write(p, f"pruefsammlung/{p.name}")
            dateien.append(f"pruefsammlung/{p.name}")
        if mit_step:
            for p in art_korrekturen.step_dateien(art_korrekturen.ordner(db.pfad)):
                z.write(p, f"pruefsammlung/step/{p.name}")
                dateien.append(f"pruefsammlung/step/{p.name}")
        if angebot_id is not None:
            z.writestr("angebot.json", json.dumps(angebot_daten(db, angebot_id), ensure_ascii=False, indent=1,
                                                  default=str))
            dateien.append("angebot.json")
        if rechenprobe is not None:
            from . import rechenprobe as rp
            z.writestr(rp.DATEI, rp.text(rechenprobe))
            dateien.append(rp.DATEI)
    return dict(pfad=str(pfad), dateien=dateien, groesse=pfad.stat().st_size)


def text(e):
    from .stammdaten import zahl_als_text
    namen = [("Rechenprobe des Angebots" if d == "rechenprobe.json" else d) for d in e["dateien"]
             if not d.startswith("pruefsammlung/")]
    steps = [d for d in e["dateien"] if d.startswith("pruefsammlung/step/") and not d.endswith(".jsonl")]
    if len(namen) + len(steps) < len(e["dateien"]):
        namen.append("Prüfsammlung (von Hand geänderte Arten)")
    if steps:
        namen.append(f"{len(steps)} STEP-Datei(en) der Problemteile")
    return (f"Support-Paket erstellt: {Path(e['pfad']).name} ({zahl_als_text(e['groesse'] / 1024, 0)} KB) mit "
            f"{', '.join(namen)}.\n\nBitte die Datei per Mail an den Support schicken. Es sind keine Kunden, "
            "Preise oder Passwörter enthalten" + (
                " (außer dem beigelegten Angebot und den STEP-Dateien)." if "angebot.json" in e["dateien"] and steps
                else " (außer dem beigelegten Angebot)." if "angebot.json" in e["dateien"]
                else " (außer den STEP-Dateien der Problemteile)." if steps else ".") + (
                "\n\nDie Rechenprobe enthält das Angebot mit den Preisen und Stammdaten, die zum Nachrechnen nötig "
                "sind (Kundenname ersetzt, keine Passwörter)." if "rechenprobe.json" in e["dateien"] else ""))
