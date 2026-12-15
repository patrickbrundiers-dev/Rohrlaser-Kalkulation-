"""Aufbewahrung von Kopien und Zwischenständen (Patrick 15.12.2026, Datenhaltung Phase B).

Patrick: „Speichernutzung reduzieren, doppelte Absicherungen und Datenspeicherungen sind unzulässig. Angebotsdaten
nach 30 Tagen entfernen wenn welche vorhanden sind“, auf Rückfrage: „Nur Kopien und Zwischenstände“.

Nach TAGE Tagen fallen weg (einmal am Tag im Hintergrund, jede Löschung steht im Protokoll):
    * ältere Fassungen der Angebotsakte (Angebotsakte/PDF/Versionen) der Arten Gesamt, Intern und Technik und alte
      Schnittschemata (Angebotsakte/Schnittschemata/*_V<n>_*), aber nur, wenn die aktuelle Datei derselben Art noch
      in der Akte liegt (das Original ist da);
    * ältere Fassungen im Austausch (_Versionen) der gemeinsamen Dateien, des eigenen Ordners, der Anfragen und der
      Angebotsablage, nur wenn die aktuelle Datei noch da ist.

Nie gelöscht werden: Angebote in der Datenbank, die aktuelle Datei jeder Art, Fassungen an den Kunden
(…_Kunde_V…, können versendet sein), alles in der PPEASE-Ablage, Sicherungen (eigene Aufbewahrung). Ohne Qt."""
import datetime
import json
import re
import time
from pathlib import Path

TAGE = 30
MARKER = "aufbewahrung.json"        # im Datenordner: letzter Lauf (einmal am Tag)
NIE_ZUSATZ = ("Kunde",)             # Fassungen an den Kunden bleiben immer (versendet)

# Angebot_<Nr>_<Zusatz>_V<n>_<JJJJ-MM-TT_hhmm>[_i].pdf (akte_ablage._wegsichern)
_AKTE = re.compile(r"^(?P<stem>.+)_V\d+_\d{4}-\d{2}-\d{2}_\d{4}(?:_\d+)?(?P<endung>\.[^.]+)$")


def _alt(p, grenze):
    try:
        return p.stat().st_mtime < grenze
    except OSError:
        return False


def _innerhalb(p, sperre):
    try:
        rp = Path(p).resolve()
    except OSError:
        return True
    for s in sperre:
        try:
            rp.relative_to(s)
            return True
        except ValueError:
            continue
    return False


def akte_kandidaten(wurzel, grenze, sperre=()):
    """Alte Fassungen in allen Angebotsakten unter `wurzel`: Liste von (Fassung, Original)."""
    from . import akte_ablage
    out = []
    wurzel = Path(wurzel)
    if not wurzel.is_dir():
        return out
    for akte in wurzel.rglob(akte_ablage.ORDNER):
        if not akte.is_dir() or _innerhalb(akte, sperre):
            continue
        for ordner, aktuell in ((akte / akte_ablage.PDF / akte_ablage.VERSIONEN, akte / akte_ablage.PDF),
                                (akte / akte_ablage.SCHNITT, akte / akte_ablage.SCHNITT)):
            if not ordner.is_dir():
                continue
            for f in ordner.iterdir():
                m = _AKTE.match(f.name)
                if not m or not f.is_file():
                    continue
                if any(m.group("stem").endswith("_" + z) for z in NIE_ZUSATZ):
                    continue
                original = aktuell / (m.group("stem") + m.group("endung"))
                if original.is_file() and original != f and _alt(f, grenze):
                    out.append((f, original))
    return out


def austausch_wurzeln(db):
    """Ordner des Austauschs ({Bereich: Ordner}); im Hauptfaden lesen (liest Einstellungen aus der Datenbank)."""
    from . import austausch_dateien as ad
    return ad.wurzeln(db)


def austausch_kandidaten(w, grenze):
    """Alte Fassungen im Austausch (_Versionen), ohne PPEASE: Liste von (Fassung, Original). w = austausch_wurzeln."""
    from . import austausch_dateien as ad
    out = []
    for bereich in (ad.DATEIEN, ad.PERSOENLICH, ad.ANFRAGEN, ad.ANGEBOTE):
        wurzel = w.get(bereich)
        if wurzel is None or not Path(wurzel).is_dir():
            continue
        for vo in Path(wurzel).rglob(ad.VERSIONEN):
            if not vo.is_dir() or (bereich == ad.DATEIEN and ad.PERSOENLICH_ORDNER in vo.parts):
                continue                    # persönliche Ordner nur über den eigenen Bereich
            for f in vo.iterdir():
                m = ad._VERSION.match(f.name)
                if not m or not f.is_file():
                    continue
                original = vo.parent / (m.group("stem") + (m.group("endung") or ""))
                if original.is_file() and _alt(f, grenze):
                    out.append((f, original))
    return out


def planen(austausch=None, wurzeln=(), tage=TAGE, sperre=(), jetzt=None):
    """Was wegfiele (ändert nichts): Liste von (Fassung, Original)."""
    grenze = (jetzt or time.time()) - tage * 86400
    sperre = [Path(s).resolve() for s in sperre if s]
    out, gesehen = [], set()
    for w in wurzeln:
        if w and not _innerhalb(w, sperre):
            for k in akte_kandidaten(w, grenze, sperre):
                if k[0] not in gesehen:
                    gesehen.add(k[0])
                    out.append(k)
    if austausch:
        for k in austausch_kandidaten(austausch, grenze):
            if k[0] not in gesehen and not _innerhalb(k[0], sperre):
                gesehen.add(k[0])
                out.append(k)
    return out


def ausfuehren(plan):
    """Fassungen löschen, jede erst nach erneuter Prüfung, dass das Original noch da ist. Ergebnis:
    dict(geloescht, frei, fehler)."""
    from . import protokoll
    n, frei, fehler = 0, 0, []
    for fassung, original in plan:
        try:
            if not Path(original).is_file() or Path(original).stat().st_size <= 0:
                continue                    # Original fehlt inzwischen: Fassung bleibt
            g = fassung.stat().st_size
            fassung.unlink()
            n += 1
            frei += g
        except FileNotFoundError:
            continue
        except OSError as e:
            fehler.append(f"{fassung.name}: {e}")
            protokoll.warnung(f"Aufbewahrung: {fassung} nicht gelöscht ({e})")
    if n:
        protokoll.info(f"Aufbewahrung: {n} Kopien/Zwischenstände älter als {TAGE} Tage entfernt "
                       f"({frei / 1024 ** 2:.1f} MB frei)")
    return dict(geloescht=n, frei=frei, fehler=fehler)


def faellig(daten_ordner, heute=None):
    """True, wenn heute noch nicht aufgeräumt wurde."""
    heute = (heute or datetime.date.today()).isoformat()
    try:
        d = json.loads((Path(daten_ordner) / MARKER).read_text(encoding="utf-8"))
        return d.get("tag") != heute
    except (OSError, ValueError, AttributeError):
        return True


def merken(daten_ordner, erg, heute=None):
    from . import protokoll
    d = dict(tag=(heute or datetime.date.today()).isoformat(), geloescht=erg.get("geloescht", 0),
             frei=erg.get("frei", 0))
    try:
        (Path(daten_ordner) / MARKER).write_text(json.dumps(d), encoding="utf-8")
    except OSError as e:
        protokoll.warnung(f"Aufbewahrung: Merker nicht geschrieben ({e})")


def taeglich(daten, wurzeln, austausch=None, sperre=(), heute=None):
    """Einmal am Tag: planen und ausführen (darf im Hintergrund laufen, liest die Datenbank nicht). daten =
    Datenordner (Merker). Ergebnis wie ausfuehren oder None (heute schon gelaufen)."""
    if not faellig(daten, heute):
        return None
    erg = ausfuehren(planen(austausch, wurzeln, sperre=sperre))
    merken(daten, erg, heute)
    return erg
