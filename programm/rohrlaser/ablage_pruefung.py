"""Ablage prüfen (Plan „Serverbetrieb robuster und besser“, Paket S7, Patrick 25.12.2026). Ohne Qt.

Bis 0.9.833 merkte niemand, wenn in der Ablage am Server eine Datei fehlte (von Hand gelöscht, Kopie abgebrochen),
eine Datei nicht mehr zu ihrer Prüfsumme passte oder Ordner ohne Angebot herumlagen. Der Prüflauf liest nur:

* Anfrage-Akten: jede Datei, die eine Akte nennt, muss da sein (genau: mit SHA-256, sonst Größe); Dateien im
  Dateien-Ordner einer Akte, die keine Akte nennt, sind „ohne Verweis“;
* Angebotsordner (<Ablage>/Angebote): Ordner, deren Nummer es in der Datenbank nicht (mehr) gibt;
* Reste abgebrochener Schreibvorgänge (*.neu, *.tmp älter als eine Stunde).

Aufräumen nur per Bestätigung und nie löschend: gewählte Reste und Ordner wandern nach <Ablage>/_Aussortiert/<Zeit>/
mit gleichem relativen Pfad (zurücklegen geht von Hand).
"""
import datetime
import os
import shutil
import time
from pathlib import Path

AUSSORTIERT = "_Aussortiert"
REST_ENDUNGEN = (".neu", ".tmp")
REST_ALTER_S = 3600


def _reste(wurzel, jetzt):
    out = []
    for w, ordner, dateien in os.walk(wurzel):
        ordner[:] = [o for o in ordner if o != AUSSORTIERT]
        for f in dateien:
            if f.endswith(REST_ENDUNGEN):
                p = Path(w) / f
                try:
                    if jetzt - p.stat().st_mtime >= REST_ALTER_S:
                        out.append(p)
                except OSError:
                    continue
    return out


def _akten(db, genau):
    """(fehlend [(Akte, Datei, Grund)], ohne Verweis [Pfad], Anzahl Akten, Anzahl Dateien)."""
    from . import anfragen_akten as ak
    fehlend, ohne, n_dateien = [], [], 0
    akten = ak.ablage(db).alle()
    for a in akten:
        genannt = set()
        for d in a.dateien(mit_weg=True):
            if d.get("gesperrt") and not d.get("datei"):
                continue            # ausführbarer Anhang: nur genannt, nie gespeichert
            p = Path(d["pfad"])
            genannt.add(p.name)
            n_dateien += 1
            try:
                if not p.is_file():
                    fehlend.append((a.nr, p.name, "fehlt"))
                elif genau and d.get("sha256") and ak.pruefsumme(p) != d["sha256"]:
                    fehlend.append((a.nr, p.name, "Prüfsumme weicht ab"))
                elif not genau and d.get("groesse") is not None and p.stat().st_size != d["groesse"]:
                    fehlend.append((a.nr, p.name, "Größe weicht ab"))
            except OSError as e:
                fehlend.append((a.nr, p.name, f"nicht lesbar: {e}"))
        o = Path(a.pfad) / ak.DATEIEN
        if o.is_dir():
            for p in sorted(o.iterdir()):
                if p.is_file() and p.name not in genannt and not p.name.endswith(REST_ENDUNGEN):
                    ohne.append(p)
    return fehlend, ohne, len(akten), n_dateien


def _angebotsordner(db, wurzel):
    """Ordner in <Ablage>/Angebote ohne Angebot in der Datenbank."""
    from . import angebotsordner
    if wurzel is None or not Path(wurzel).is_dir():
        return []
    nummern = {str(n) for (n,) in db.con.execute("SELECT nummer FROM angebote").fetchall() if n}
    nummern |= {str(b) for (b,) in db.con.execute("SELECT fassung_basis FROM angebote WHERE fassung_basis IS NOT NULL "
                                                  "AND fassung_basis <> ''").fetchall()}
    sauber = {angebotsordner.sauber(n) for n in nummern}
    out = []
    for p in sorted(Path(wurzel).iterdir()):
        if not p.is_dir() or p.name.startswith(("_", ".")):
            continue
        nr = p.name.split(" ", 1)[0]
        if nr not in sauber:
            out.append(p)
    return out


def pruefen(db, genau=False, jetzt=None):
    """Prüflauf (nur lesen). Ergebnis: dict(ablage, akten, dateien, fehlend, ohne_verweis, ordner_ohne_angebot,
    reste, dauer_s, zeit)."""
    from . import teilen
    t0 = time.monotonic()
    ablage = teilen.dateiordner(db)
    if ablage is None or not Path(ablage).is_dir():
        raise OSError("Keine erreichbare Ablage (Serverbetrieb: Ablage am Server eintragen und erreichbar machen).")
    fehlend, ohne, n_akten, n_dateien = _akten(db, genau)
    angebote = teilen.unterordner(db, teilen.ANGEBOTE, "teilen_ablage")
    return dict(ablage=str(ablage), genau=genau, akten=n_akten, dateien=n_dateien, fehlend=fehlend,
                ohne_verweis=[str(p) for p in ohne],
                ordner_ohne_angebot=[str(p) for p in _angebotsordner(db, angebote)],
                reste=[str(p) for p in _reste(Path(ablage), jetzt or time.time())],
                dauer_s=round(time.monotonic() - t0, 2), zeit=datetime.datetime.now().isoformat(timespec="seconds"))


def text(e):
    z = [f"Ablage {e['ablage']}: {e['akten']} Anfrage-Akten mit {e['dateien']} Dateien geprüft"
         + (" (mit Prüfsummen)" if e["genau"] else " (Größe; „genau“ prüft Prüfsummen)") + f" in {e['dauer_s']} s."]
    z.append(f"Fehlende oder abweichende Dateien: {len(e['fehlend'])}")
    z += [f"  Akte {nr}: {name} – {grund}" for nr, name, grund in e["fehlend"][:200]]
    z.append(f"Dateien ohne Verweis in Akten-Ordnern: {len(e['ohne_verweis'])}")
    z += [f"  {p}" for p in e["ohne_verweis"][:200]]
    z.append(f"Angebotsordner ohne Angebot in der Datenbank: {len(e['ordner_ohne_angebot'])}")
    z += [f"  {p}" for p in e["ordner_ohne_angebot"][:200]]
    z.append(f"Reste abgebrochener Schreibvorgänge (.neu/.tmp, älter als 1 h): {len(e['reste'])}")
    z += [f"  {p}" for p in e["reste"][:200]]
    if not (e["fehlend"] or e["ohne_verweis"] or e["ordner_ohne_angebot"] or e["reste"]):
        z.append("Alles in Ordnung.")
    else:
        z.append("Es wurde nichts verändert. Aufräumen verschiebt nur (nach _Aussortiert), es löscht nichts.")
    return "\n".join(z)


def aussortieren(ablage, pfade, jetzt=None):
    """Gewählte Pfade (Reste, Dateien ohne Verweis, Ordner ohne Angebot) nach <Ablage>/_Aussortiert/<Zeit>/<relativ>
    verschieben (nie löschen). Ergebnis: Ziel-Ordner, Anzahl."""
    ablage = Path(ablage).resolve()
    ziel = ablage / AUSSORTIERT / f"{(jetzt or datetime.datetime.now()):%Y-%m-%d_%H%M%S}"
    n = 0
    for p in pfade:
        p = Path(p).resolve()
        if ablage not in p.parents:         # nur innerhalb der Ablage
            raise ValueError(f"{p} liegt nicht in der Ablage {ablage}")
        if not p.exists():
            continue
        z = ziel / p.relative_to(ablage)
        z.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(z))
        n += 1
    return ziel, n
