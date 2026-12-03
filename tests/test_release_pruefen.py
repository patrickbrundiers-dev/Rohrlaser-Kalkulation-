"""Release-Lieferkette (Absicherungsplan Phase 6, R3): Prüfung des Programmordners vor dem Veröffentlichen und
Release-Zusammenfassung (programm/release_pruefen.py).

Aufruf: python tests/test_release_pruefen.py
"""
import base64
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
import release_pruefen as rp  # noqa: E402
from rohrlaser import update  # noqa: E402


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp(prefix="release_pruefen_"))
KOPF = b"PRIVATE " + b"KEY"      # nie als ein Wort im Repository (test_lizenz.py S7)


def ordner(name, dateien):
    o = tmp / name
    for rel, inhalt in dateien.items():
        (o / rel).parent.mkdir(parents=True, exist_ok=True)
        (o / rel).write_bytes(inhalt)
    return o


sauber = {"Rohrlaser-Angebotskalkulation.exe": b"MZ" * 500,
          "_internal/libcrypto-3.dll": b"\0-----BEGIN " + KOPF + b"-----\0-----END " + KOPF + b"-----\0",
          "_internal/rp_profile.json": b"{}",
          "STEP-Import/_internal/OCP/AIS/__init__.py": b"# Typangaben",
          "Bedienungsanleitung.pdf": b"%PDF"}
gut = ordner("gut", sauber)
assert rp.pruefen(gut, {}) == [], rp.pruefen(gut, {})
ok("sauberer Programmordner (auch PEM-Kopf ohne Schlüssel in einer DLL) in Ordnung")

for rel in ("Daten/rohrlaser.db", "_internal/x.db", "angebote/A.pdf", "Portabel.ini", "_update/x", "tests/t.py",
            "privat.pem", "U1.KEY", "kunde.lizenz", "fehler.log", "signatur.pfx", "Lizenz-Werkzeug.exe",
            "_internal/rohrlaser/rechnen.py", "Update.json.sig", "Sperrliste.json"):
    o = ordner("schlecht_" + rel.replace("/", "_"), {**sauber, rel: b"x"})
    befunde = rp.pruefen(o, {})
    assert befunde and rel.split("/")[0] in befunde[0] or rel in befunde[0], (rel, befunde)
ok("Daten, Angebote, Portabel.ini, Update-Ordner, Tests, Schlüssel, Lizenzen, Logs, Quelltext, Werkzeug abgelehnt")

o = ordner("pem", {**sauber, "_internal/x.bin": b"-----BEGIN OPENSSH " + KOPF + b"-----\n" + b"A" * 70})
assert any("privater Schlüssel" in b for b in rp.pruefen(o, {}))
ok("echter privater Schlüssel (PEM mit Inhalt) in einer Datei gefunden")

geheim = os.urandom(32)
wert = base64.b64encode(geheim).decode()
o = ordner("secret_text", {**sauber, "_internal/a.json": b'{"x": "' + wert.encode() + b'"}'})
assert any("UPDATE_SIGNATUR" in b for b in rp.pruefen(o, {"UPDATE_SIGNATUR": wert}))
o = ordner("secret_roh", {**sauber, "_internal/a.dll": b"\0" * (rp.STUECK - 5) + geheim + b"\0" * 10})
assert any("UPDATE_SIGNATUR (Bytes)" in b for b in rp.pruefen(o, {"UPDATE_SIGNATUR": wert}))
assert rp.pruefen(gut, {"UPDATE_SIGNATUR": wert, "SIGNATUR_PFX_PASSWORT": "kurz"}) == []
ok("Secret-Wert als Text und als rohe Bytes (auch über eine Stückgrenze) gefunden")

for inhalt in (b"https://github.com/" + b"patrickbrundiers" + b"-dev/x", b"Release Rohrlaser" + b"-Updates"):
    o = ordner("herkunft_" + str(len(inhalt)), {**sauber, "_internal/rohrlaser/update.pyd": b"\0" + inhalt + b"\0"})
    assert any("Quellcode-Ablage" in b for b in rp.pruefen(o, {})), inhalt
ok("Hinweis auf die Quellcode-Ablage (Konto, Update-Repository) im Programmordner abgelehnt")

if hasattr(os, "symlink"):
    o = ordner("link", sauber)
    try:
        os.symlink(tmp, o / "raus")
        assert any("Symlink" in b for b in rp.pruefen(o, {}))
        ok("Verknüpfung (Symlink) im Programmordner abgelehnt")
    except OSError:
        pass

assert rp.main(["pruefen", str(gut)]) == 0
assert rp.main(["pruefen", str(tmp / "fehlt")]) == 1

# Zusammenfassung aus der Dateiliste des Builds
liste = update.erstellen(gut, tmp / "pakete", 42)
setup = tmp / "Setup.exe"
setup.write_bytes(b"setup")
md = tmp / "summary.md"
assert rp.main(["zusammenfassung", "--liste", str(tmp / "pakete" / update.DATEILISTE), "--kanal", "test",
                "--commit", "abc", "--lauf", "7", "--datei", str(setup), "--ausgabe", str(tmp / "RZ"),
                "--markdown", str(md)]) == 0
z = json.loads((tmp / "RZ.json").read_text(encoding="utf-8"))
assert z["stand"] == 42 and z["kanal"] == "test" and z["anzahl"] == len(liste["dateien"]) == 5
assert z["dateien"]["Bedienungsanleitung.pdf"]["sha256"] == update.pruefsumme(gut / "Bedienungsanleitung.pdf")
assert z["zusatz"]["Setup.exe"]["sha256"] == update.pruefsumme(setup)
assert z["endungen"][".py"]["anzahl"] == 1
text = md.read_text(encoding="utf-8")
assert "Release-Zusammenfassung" in text and "Setup.exe" in text and (tmp / "RZ.md").read_text(encoding="utf-8") == text
ok("Release-Zusammenfassung: Version, Stand, Kanal, Commit, Dateien je Endung, Prüfsummen")

# Workflow: Vorgabe nur lesen, Actions auf Commit-SHAs, kein PFX-Kennwort und kein Secret-Wert im Klartext
import re  # noqa: E402

wf = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "paket.yml").read_text(encoding="utf-8")
assert re.search(r"^permissions:\n  contents: read\b", wf, re.M), "Vorgabe-Rechte nicht nur lesen"
uses = re.findall(r"uses:\s*(\S+)(.*)", wf)
assert uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", u) and "# v" in rest for u, rest in uses), uses
assert "/p rohrlaser-signatur" not in wf and '"rohrlaser-signatur")' not in wf
assert "release_pruefen.py pruefen" in wf and "release_pruefen.py zusammenfassung" in wf
ok("Workflow: Rechte nur lesen als Vorgabe, alle Actions auf Commit-SHA gepinnt, Paketprüfung im Build")

# Systemaudit A-2026-008 (Paket G): main nach dem Merge prüfen, kein Ersatzkennwort, Auslastung nur nach Freigabe,
# Server-Befehle am fertigen Programm (Textprüfung, ohne YAML-Paket)
wf_dir = Path(__file__).resolve().parent.parent / ".github" / "workflows"
aus = (wf_dir / "auslastung.yml").read_text(encoding="utf-8")
for name, text in (("paket.yml", wf), ("auslastung.yml", aus)):
    assert "rohrlaser-signatur" not in text and "SIGNATUR_PFX_PASSWORT ||" not in text, name
    assert "Secret SIGNATUR_PFX_PASSWORT fehlt" in text, name
assert re.search(r"^  push:\n    branches: \[main\]", wf, re.M), "kein Lauf bei Push auf main"
assert "'main-push'" in wf
for job in ("windows", "produktiv"):
    kopf = wf.split(f"\n  {job}:\n", 1)[1].split("\n    steps:", 1)[0]
    assert "if: github.event_name == 'workflow_dispatch'" in kopf, job
assert "server_befehle_probe.py" in wf
assert re.search(r"^permissions:\n  contents: read\b", aus, re.M), "Auslastung: Vorgabe-Rechte nicht nur lesen"
win, ver = aus.split("\n  veroeffentlichen:\n", 1)
assert "gh release" not in win and "softprops" not in win and "contents: write" not in win
kopf = ver.split("\n    steps:", 1)[0]
assert "environment: produktiv" in kopf and "needs: [windows]" in kopf and "contents: write" in kopf, kopf
pruef = (wf_dir / "pruefung.yml").read_text(encoding="utf-8")
assert "issues: write" in pruef.split("\n  abdeckung:\n", 1)[1].split("\n    steps:", 1)[0]
ok("Workflow: main nach Merge geprüft, PFX-Kennwort nur aus dem Secret, Auslastung nur nach Freigabe (produktiv), "
   "Server-Befehle am fertigen Programm, roter Wochenlauf meldet sich (SYS-010/011/012/021/023)")
print("Alle Release-Prüfungen bestanden.")
