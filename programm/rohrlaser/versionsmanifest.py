"""Versionsmanifest für Kalkulation und Rohrlaser Auslastung (A-2026-005 Paket 3, Entscheidung E-14). Ohne Qt.

Beide Programme enthalten denselben Auslastungskern (programm/rl_auslastung). Damit sich jederzeit nachweisen lässt,
dass beide aus demselben Quellstand stammen, schreibt der Build (rohrlaser.spec und auslastung.spec) eine Datei
versionsmanifest.json neben dieses Modul ins Programm. Die Werte kommen immer aus dem Quellstand und der
Build-Umgebung, nie von Hand:

- produkt              Version der Kalkulation (rohrlaser/__init__.py VERSION)
- auslastung           Auslastungsmodul-Version (rl_auslastung/__init__.py VERSION), gilt für beide Programme
- commit               Git-Commit (RL_COMMIT im Build-Lauf, sonst git rev-parse HEAD, sonst „Quelltext“)
- build                Build-ID (RL_BUILD im Build-Lauf, sonst „lokal“)
- schema_kalkulation   SCHEMA_VERSION der Datenbank der Kalkulation (rohrlaser/datenbank.py)
- schema_auslastung    Anzahl der Schema-Schritte der Auslastung (rl_auslastung/daten.py SCHRITTE)
- auslastung_db_bis    höchster Datenbankstand der Auslastung, den dieses Programm öffnet (= schema_auslastung;
                       ältere Stände hebt es an, neuere lehnt es ab, rl_auslastung/daten.py)

Gelesen wird nur über lesen(): im fertigen Programm die Datei, aus dem Quelltext dieselben Werte frisch erzeugt
(Commit „Quelltext“). vergleichen() ist die Prüfung im Release-Lauf: gleiche Auslastungsversion, gleicher Commit,
gleiches Auslastungsschema in beiden Paketen.

Aufruf im Workflow: python programm/rohrlaser/versionsmanifest.py vergleichen A.json B.json
"""
import ast
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

DATEI = "versionsmanifest.json"
FORMAT = 1
HIER = Path(__file__).resolve().parent              # programm/rohrlaser
PROGRAMM = HIER.parent                              # programm
QUELLTEXT = "Quelltext"
GLEICH = ("auslastung", "commit", "schema_auslastung", "auslastung_db_bis")     # müssen in beiden Paketen gleich sein


def _version(datei):
    m = re.search(r'^VERSION = "([^"]+)"', Path(datei).read_text(encoding="utf-8"), re.M)
    if not m:
        raise ValueError(f"keine VERSION in {datei}")
    return m.group(1)


def _schema_kalkulation(datei):
    m = re.search(r"^SCHEMA_VERSION = (\d+)", Path(datei).read_text(encoding="utf-8"), re.M)
    if not m:
        raise ValueError(f"kein SCHEMA_VERSION in {datei}")
    return int(m.group(1))


def _schema_auslastung(datei):
    """Anzahl der Einträge im Tupel SCHRITTE (ohne die Auslastung zu importieren)."""
    baum = ast.parse(Path(datei).read_text(encoding="utf-8"))
    for knoten in baum.body:
        if isinstance(knoten, ast.Assign) and any(getattr(z, "id", None) == "SCHRITTE" for z in knoten.targets):
            if isinstance(knoten.value, ast.Tuple):
                return len(knoten.value.elts)
    raise ValueError(f"kein SCHRITTE in {datei}")


def _commit(umgebung):
    sha = (umgebung.get("RL_COMMIT") or "").strip()
    if sha:
        return sha
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=PROGRAMM, capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", r.stdout.strip()):
            return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return QUELLTEXT


def erzeugen(programm=None, umgebung=None, commit=None, jetzt=None):
    """Manifest als dict aus dem Quellstand unter programm (Vorgabe: dieser Quellbaum) und der Build-Umgebung."""
    p = Path(programm) if programm else PROGRAMM
    u = os.environ if umgebung is None else umgebung
    schema_a = _schema_auslastung(p / "rl_auslastung" / "daten.py")
    return {
        "format": FORMAT,
        "produkt": _version(p / "rohrlaser" / "__init__.py"),
        "auslastung": _version(p / "rl_auslastung" / "__init__.py"),
        "commit": commit if commit is not None else _commit(u),
        "build": (u.get("RL_BUILD") or "").strip() or "lokal",
        "datum": (jetzt or datetime.datetime.now(datetime.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "schema_kalkulation": _schema_kalkulation(p / "rohrlaser" / "datenbank.py"),
        "schema_auslastung": schema_a,
        "auslastung_db_bis": schema_a,
    }


def schreiben(ziel, manifest=None):
    """Manifest als JSON-Datei schreiben (Build); Pfad zurück."""
    ziel = Path(ziel)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(json.dumps(manifest or erzeugen(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return ziel


def lesen(datei=None):
    """Manifest dieses Programms: die mitgelieferte Datei, sonst (Quelltext) frisch aus dem Quellstand mit Commit
    „Quelltext“. Nie ein Fehler: fehlt beides, ein dict mit leeren Werten."""
    d = Path(datei) if datei else HIER / DATEI
    try:
        return json.loads(d.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    try:
        return erzeugen(umgebung={}, commit=QUELLTEXT)
    except (OSError, ValueError):
        return {"format": FORMAT, "produkt": "", "auslastung": "", "commit": "", "build": ""}


def kurz(manifest=None):
    """Anzeige „Auslastung 3.16.0 · Commit 1a2b3c4 · Build 123-45“ (Über-Fenster, Hilfe der Auslastung)."""
    m = manifest if manifest is not None else lesen()
    commit = str(m.get("commit") or "")
    teile = [f"Auslastung {m.get('auslastung') or '?'}",
             f"Commit {commit[:7] if re.fullmatch(r'[0-9a-f]{40}', commit) else commit or '?'}"]
    if m.get("build") and m.get("build") != "lokal":
        teile.append(f"Build {m['build']}")
    return " · ".join(teile)


def vergleichen(a, b):
    """Abweichungen zweier Manifeste in den Feldern, die in beiden Paketen gleich sein müssen ([] = passt)."""
    return [f"{feld}: {a.get(feld)!r} ≠ {b.get(feld)!r}" for feld in GLEICH if a.get(feld) != b.get(feld)]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) == 2 and argv[0] == "schreiben":
        print(json.dumps(json.loads(schreiben(argv[1]).read_text(encoding="utf-8")), ensure_ascii=False))
        return 0
    if len(argv) == 3 and argv[0] == "vergleichen":
        a, b = (json.loads(Path(x).read_text(encoding="utf-8")) for x in argv[1:])
        fehler = vergleichen(a, b)
        for f in fehler:
            print("Versionsmanifest weicht ab:", f)
        if not fehler:
            print("Versionsmanifest gleich:", kurz(a))
        return 1 if fehler else 0
    print("Aufruf: versionsmanifest.py schreiben ZIEL | vergleichen A.json B.json")
    return 2


if __name__ == "__main__":
    sys.exit(main())
