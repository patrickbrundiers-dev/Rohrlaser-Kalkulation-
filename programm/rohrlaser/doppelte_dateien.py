"""Jede Datei nur einmal auf der Platte (Patrick 15.12.2026: „doppelte … Datenspeicherungen sind unzulässig“). Ohne Qt.

Dieselbe Kundendatei (STEP, Mail, Anhang, PDF) lag bis 0.9.722 oft mehrfach in der Ablage: in der Anfrage-Akte, im
Angebotsordner (Anfrage\\, STEP\\) und ausgepackt aus der Mail. Inhaltlich gleiche Dateien auf demselben Laufwerk
werden hier zu einer Datei mit mehreren Namen (fester Verweis, „Hardlink“): jeder Ordner sieht seine Datei wie bisher,
der Platz zählt aber nur einmal. Es geht kein Inhalt verloren.

Ablauf (nie ohne Vorschau, Arbeitsauftrag Datenhaltung):
- planen(wurzeln): sucht gleich große Dateien, vergleicht SHA-256 und liefert Gruppen mit dem Platz, der frei würde.
  Ändert nichts.
- zusammenlegen(plan): legt je Gruppe neben jeder Doppelung einen Verweis auf die erste Datei an, prüft, dass er auf
  dieselbe Datei zeigt und den gleichen Inhalt hat, und ersetzt erst dann die Doppelung (os.replace). Die erste Datei
  (das Original) bleibt unberührt; vor dem Ersetzen wird geprüft, dass sie noch da ist und sich nicht geändert hat.
- verknuepfen_oder_kopieren(quelle, ziel): für neue Kopien (Anfrage → Angebot) gleich ein Verweis statt einer Kopie;
  wo das Laufwerk keine Verweise kann (z. B. FAT-USB-Stick, manche Netzlaufwerke), eine normale Kopie.

Sicherungen und Spiegel (Daten\\Sicherung) werden NIE verknüpft: eine Sicherung muss eine eigene Datei bleiben, sonst
änderte eine Änderung im Original die Sicherung mit.
"""
import collections
import hashlib
import os
import shutil
from pathlib import Path

MIN_GROESSE = 4096                  # kleinere Dateien lohnen den Aufwand nicht
NIE = {"sicherung", "sicherungen", "_vor_wiederherstellung", "notbetrieb", "pg", "rechenmerker", "step-cache"}


def _sha(p, block=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(block)
            if not b:
                return h.hexdigest()
            h.update(b)


def _kennung(st):
    return (st.st_dev, st.st_ino) if st.st_ino else None


def dateien(wurzeln, min_groesse=MIN_GROESSE):
    """Dateien unter den Wurzeln (ohne Sicherungen, Spiegel, Datenbank und Zwischenspeicher, ohne Verweise auf
    Ordner): [(Pfad, os.stat_result)]. Unlesbares wird übersprungen."""
    out, gesehen = [], set()
    for w in wurzeln:
        if not w or not Path(w).is_dir():
            continue
        for ordner, unter, namen in os.walk(w):
            unter[:] = [u for u in unter if u.lower() not in NIE and not os.path.islink(os.path.join(ordner, u))]
            for n in namen:
                p = os.path.join(ordner, n)
                norm = os.path.normcase(os.path.abspath(p))
                if norm in gesehen:
                    continue
                gesehen.add(norm)
                try:
                    st = os.stat(p, follow_symlinks=False)
                except OSError:
                    continue
                if st.st_size >= min_groesse and not os.path.islink(p):
                    out.append((Path(p), st))
    return out


def planen(wurzeln, min_groesse=MIN_GROESSE):
    """Gruppen inhaltsgleicher Dateien je Laufwerk mit gleicher Änderungszeit (Sekunde), die noch nicht dieselbe
    Datei sind. Nur gleiche Zeit: ein Verweis teilt die Zeit mit dem Original, sonst würde z. B. eine Anfrage, deren
    Zeit aus den Dateien kommt, älter erscheinen (Codex-Review #913); Kopien des Programms (copy2) behalten die Zeit
    ohnehin. Ergebnis:
    dict(gruppen=[[Pfad, …]], frei=Bytes, dateien=Anzahl ersetzbarer Doppelungen, fehler=[…])."""
    je = collections.defaultdict(list)
    for p, st in dateien(wurzeln, min_groesse):
        je[(st.st_dev, st.st_size)].append((p, st))
    gruppen, frei, n, fehler = [], 0, 0, []
    for (_, groesse), liste in je.items():
        if len(liste) < 2:
            continue
        nach_inhalt = collections.defaultdict(list)
        for p, st in liste:
            try:
                nach_inhalt[(_sha(p), int(st.st_mtime))].append((p, st))     # nur gleiche Änderungszeit
            except OSError as e:
                fehler.append(f"{p}: {e}")
        for gleich in nach_inhalt.values():
            schon = {}
            for p, st in gleich:            # bereits verknüpfte Namen zählen als eine Datei
                schon.setdefault(_kennung(st) or p, []).append(p)
            if len(schon) < 2:
                continue
            reihe = sorted(gleich, key=lambda x: (x[1].st_mtime, str(x[0])))     # ältestes = Original
            gruppen.append([p for p, _ in reihe])
            frei += groesse * (len(schon) - 1)
            n += len(schon) - 1
    return dict(gruppen=gruppen, frei=frei, dateien=n, fehler=fehler)


def _verweis(original, ziel):
    """Verweis auf original neben ziel anlegen, prüfen und ziel damit ersetzen. True = ersetzt."""
    tmp = ziel.with_name(f".{ziel.name}.{os.getpid()}.verweis")
    tmp.unlink(missing_ok=True)
    os.link(original, tmp)
    try:
        a, b = os.stat(original), os.stat(tmp)
        if (a.st_ino and (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino)) or a.st_size != b.st_size:
            raise OSError("Verweis zeigt nicht auf das Original")
        os.replace(tmp, ziel)
    finally:
        tmp.unlink(missing_ok=True)
    return True


def zusammenlegen(plan):
    """Doppelungen aus planen() durch Verweise auf das Original ersetzen. Jede Datei wird vorher erneut mit dem
    Original verglichen (SHA-256); geändert oder verschwunden = bleibt. Ergebnis: dict(ersetzt, frei, fehler)."""
    from . import protokoll
    erg = dict(ersetzt=0, frei=0, fehler=[])
    for gruppe in plan["gruppen"]:
        original = Path(gruppe[0])
        try:
            st0 = os.stat(original)
            soll = _sha(original)
        except OSError as e:
            erg["fehler"].append(f"{original}: Original nicht lesbar ({e})")
            continue
        for p in map(Path, gruppe[1:]):
            try:
                st = os.stat(p)
                if _kennung(st) and _kennung(st) == _kennung(st0):
                    continue                # schon dieselbe Datei
                if st.st_size != st0.st_size or int(st.st_mtime) != int(st0.st_mtime) or _sha(p) != soll:
                    erg["fehler"].append(f"{p}: inzwischen geändert, bleibt")
                    continue
                if not original.is_file() or _sha(original) != soll:
                    erg["fehler"].append(f"{original}: Original geändert, Gruppe übersprungen")
                    break
                _verweis(original, p)
                erg["ersetzt"] += 1
                erg["frei"] += st.st_size
            except OSError as e:
                erg["fehler"].append(f"{p}: {e}")
    if erg["fehler"]:
        protokoll.warnung(f"Doppelte Dateien: {len(erg['fehler'])} nicht zusammengelegt, z. B. {erg['fehler'][0]}")
    return erg


def verknuepfen_oder_kopieren(quelle, ziel):
    """Neue Kopie als Verweis auf quelle (gleiches Laufwerk), sonst als normale Kopie. Ergebnis: 'verweis'/'kopie'."""
    try:
        os.link(quelle, ziel)
        return "verweis"
    except OSError:
        shutil.copy2(quelle, ziel)
        return "kopie"
