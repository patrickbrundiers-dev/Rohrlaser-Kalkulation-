"""Prüft, dass keine Zugangsdaten im Repository stehen (Patrick-Auftrag 02.12.2026, AGENTS.md Abschnitt 6):

- keine Dateien mit Schlüssel- oder Lizenzendung (.pem, .key, .p12, .pfx, .lizenz, .ausweis, .env, id_rsa …),
- keine privaten Schlüssel (PEM-Kopf) und keine bekannten Token-Formen (GitHub, Anthropic, OpenAI, AWS, Slack)
  in irgendeiner eingecheckten Textdatei.

Ergänzt die Prüfung S7 in tests/test_lizenz.py (Endungen .pem/.lizenz/.key und Schlüsseltext) um weitere Endungen und
Token-Formen. Wie dort stehen die Suchmuster in Teilen, damit diese Datei sich nicht selbst findet.

Geprüft werden die Dateien, die git kennt (eingecheckt oder vorgemerkt). Ohne git: alle Dateien unter dem Repository
außer .git. Aufruf: python tests/test_keine_geheimnisse.py
"""
import re
import subprocess
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
VERBOTENE_ENDUNG = re.compile(r"\.(pem|key|p12|pfx|lizenz|ausweis|env)$|(^|/)id_(rsa|ed25519|ecdsa)$", re.I)
# Muster in Teilen, damit diese Datei sich nicht selbst findet
MUSTER = {
    "privater Schlüssel": re.compile("-----BEGIN " + r"(RSA |EC |DSA |OPENSSH |ENCRYPTED )?" + "PRIVATE " + "KEY-----"),
    "GitHub-Token": re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})"),
    "Anthropic-Schlüssel": re.compile(r"\bsk-" + r"ant-[A-Za-z0-9_-]{20,}"),
    # sk-…, sk-proj-…, sk-svcacct-…, sk-admin-…; Schlüsselteil mit Buchstaben, Ziffern, - und _
    "OpenAI-Schlüssel": re.compile(r"\bsk-" + r"(?:proj-|svcacct-|admin-)?[A-Za-z0-9][A-Za-z0-9_-]{39,}"),
    "AWS-Schlüssel": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Slack-Token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}"),
}


def dateien():
    try:
        aus = subprocess.run(["git", "ls-files", "-z"], cwd=WURZEL, check=True, capture_output=True).stdout
        return [WURZEL / n for n in aus.decode("utf-8").split("\0") if n]
    except (OSError, subprocess.CalledProcessError):
        return [p for p in WURZEL.rglob("*") if p.is_file() and ".git" not in p.parts]


def selbsttest():
    """Synthetische Beispiele (zur Laufzeit zusammengesetzt) müssen erkannt werden, harmlose Texte nicht."""
    x = "Ab1_-" * 10
    treffer = {
        "OpenAI-Schlüssel": ["sk-" + x, "sk-" + "proj-" + x, "sk-" + "svcacct-" + x, "sk-" + "admin-" + x],
        "Anthropic-Schlüssel": ["sk-" + "ant-api03-" + x],
        "GitHub-Token": ["gh" + "p_" + "A" * 36, "github_" + "pat_" + "B" * 60],
        "AWS-Schlüssel": ["AK" + "IA" + "ABCDEFGHIJKLMNOP"],
        "privater Schlüssel": ["-----BEGIN " + "OPENSSH " + "PRIVATE " + "KEY-----"],
    }
    fehlt = [f"{art}: Beispiel {i + 1}" for art, bsp in treffer.items() for i, b in enumerate(bsp)
             if not MUSTER[art].search(b)]
    harmlos = ["task-runner", "sk-kurz", "disk-" + "a" * 50 + " ", "risk-bewertung"]
    falsch = [h.strip() for h in harmlos for m in MUSTER.values() if m.search(h)]
    for f in fehlt:
        print("FEHLER Selbsttest: nicht erkannt –", f)
    for f in falsch:
        print("FEHLER Selbsttest: Fehlalarm bei", f[:20])
    if not fehlt and not falsch:
        print("OK     Selbsttest: alle synthetischen Schlüssel erkannt, keine Fehlalarme")
    return not fehlt and not falsch


def main():
    if not selbsttest():
        return 1
    fehler = []
    liste = dateien()
    for p in liste:
        rel = p.relative_to(WURZEL).as_posix()
        if VERBOTENE_ENDUNG.search(rel):
            fehler.append(f"{rel}: Datei mit Schlüssel-/Lizenzendung eingecheckt")
            continue
        try:
            if p.stat().st_size > 5_000_000:
                continue
            text = p.read_bytes().decode("utf-8", errors="ignore")
        except OSError:
            continue
        for art, muster in MUSTER.items():
            m = muster.search(text)
            if m:
                zeile = text.count("\n", 0, m.start()) + 1
                fehler.append(f"{rel}:{zeile}: {art}")
    for f in fehler:
        print("FEHLER", f)
    if fehler:
        print(f"\n{len(fehler)} mögliche Zugangsdaten gefunden. Entfernen und den Schlüssel als verbraucht ansehen.")
        return 1
    print(f"OK     {len(liste)} Dateien ohne Zugangsdaten")
    return 0


if __name__ == "__main__":
    sys.exit(main())
