"""Einfache Schriftfarben-Stylesheets auf Textrollen umstellen (UI 3.0, Paket U1, 16.12.2026). Nur Entwicklung.

Ersetzt Zeilen der Form
    w.setStyleSheet(f"color: {stil.TEXT_GRAU};")            -> stil.textrolle(w, "neben")
    w.setStyleSheet("color: #B42318; font-weight: bold;")   -> stil.textrolle(w, "fehler", fett=True)
    w.setStyleSheet("font-weight: bold;")                   -> stil.textrolle(w, fett=True)
durch die gemeinsamen Regeln im Stylesheet (stil.py, *[textrolle=…]). Umgestellt wird nur, wenn das Element in der
Datei genau dieses eine setStyleSheet hat (sonst könnte ein späteres setStyleSheet("") die Farbe anders
zurücksetzen als vorher) und der Wert eindeutig eine Rollenfarbe ist.

Aufruf: python werkzeuge/stile_zu_rollen.py [--schreiben]
"""
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
AUSLASSEN = re.compile(r"^(stil|design|bausteine|angebot_oben|zusatz_dialog|zusatz_wahl|bohrbild_dialog|arbeitsgaenge_dialog)\.py$|^staffel|^nachkalk|^rahmengenerator|_pdf\.py$|^pdf\.py$")
ROLLEN = {"TEXT_GRAU": "neben", "#5F6B7A": "neben", "ROT": "fehler", "#B42318": "fehler", "GELB_TEXT": "warn",
          "#7A5A00": "warn", "GRUEN": "ok", "#1E6B34": "ok", "AKZENT": "akzent", "#1F4E78": "akzent"}
ZEILE = re.compile(r"^(?P<ein>\s*)(?P<w>[A-Za-z_][\w.]*(?:\[[^\]]+\])?)\.setStyleSheet\((?P<arg>f?\"[^\"]*\"|f?'[^']*')\)"
                   r"(?P<rest>\s*(?:#.*)?)$")
FARBE = re.compile(r"""^color:\s*(?:\{\s*(?:stil\.umsetzen\()?(?:(?:stil|design)\.)?(?P<name>[A-Z_]+)\)?\s*\}"""
                   r"""|(?P<hex>#[0-9A-Fa-f]{6}))$""")


def deuten(arg, src):
    """(rolle, fett) oder None, wenn der Wert nicht eindeutig eine Rolle ist."""
    f = arg.startswith("f")
    inhalt = arg[2:-1] if f else arg[1:-1]
    teile = [t.strip() for t in inhalt.split(";") if t.strip()]
    rolle, fett = None, None
    for t in teile:
        t = re.sub(r"\s+", " ", t)
        if t in ("font-weight: bold", "font-weight: 600", "font-weight:bold"):
            fett = True
            continue
        m = FARBE.match(t.replace("color:", "color: ").replace("color:  ", "color: "))
        if not m or (m.group("name") and not f) or (m.group("hex") and f and "{" in t):
            return None
        schluessel = m.group("name") or m.group("hex").upper()
        if schluessel not in ROLLEN:
            return None
        if m.group("name") and "." not in t:
            # nackter Name: nur, wenn er aus design oder stil importiert ist (sonst könnte es eine andere Farbe sein)
            if not re.search(r"^from \.(?:design|stil) import [^\n]*\b" + schluessel + r"\b", src, re.M) and not \
                    re.search(r"^from \.(?:design|stil) import \((?:[^)]*\n)*?[^)]*\b" + schluessel + r"\b", src, re.M):
                return None
        if rolle is not None:
            return None
        rolle = ROLLEN[schluessel]
    if rolle is None and not fett:
        return None
    return rolle, fett


def umstellen(src):
    zeilen = src.split("\n")
    anzahl = {}
    for z in zeilen:
        for m in re.finditer(r"([A-Za-z_][\w.]*(?:\[[^\]]+\])?)\.setStyleSheet\(", z):
            anzahl[m.group(1)] = anzahl.get(m.group(1), 0) + 1
    getan = 0
    for i, z in enumerate(zeilen):
        m = ZEILE.match(z)
        if not m or anzahl.get(m.group("w"), 0) != 1 or m.group("w") in ("self", "self.parent()"):
            continue
        d = deuten(m.group("arg"), src)
        if not d:
            continue
        rolle, fett = d
        args = [m.group("w")] + ([f'"{rolle}"'] if rolle else []) + (["fett=True"] if fett else [])
        zeilen[i] = f"{m.group('ein')}stil.textrolle({', '.join(args)}){m.group('rest')}"
        getan += 1
    if not getan:
        return src, 0
    neu = "\n".join(zeilen)
    if not re.search(r"^\s*from \. import (?:[^\n]*[ ,(])?stil\b|^\s*import stil\b", neu, re.M):
        m = re.search(r"^from \.", neu, re.M) or re.search(r"^(?:from|import) ", neu, re.M)
        neu = neu[:m.start()] + "from . import stil\n" + neu[m.start():]
    compile(neu, "<umgestellt>", "exec")
    return neu, getan


def main():
    schreiben = "--schreiben" in sys.argv
    gesamt = 0
    for p in sorted((WURZEL / "programm" / "rohrlaser").glob("*.py")):
        if AUSLASSEN.search(p.name):
            continue
        src = p.read_text(encoding="utf-8")
        if re.search(r"^\s*stil\s*=|\bas stil\b|\bdef stil\b", src, re.M):
            continue
        neu, n = umstellen(src)
        if n:
            gesamt += n
            print(f"{n:4d}  {p.name}")
            if schreiben:
                p.write_text(neu, encoding="utf-8")
    print("gesamt", gesamt)


if __name__ == "__main__":
    main()
