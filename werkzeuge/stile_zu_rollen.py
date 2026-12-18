"""Einfache Schriftfarben-Stylesheets auf Textrollen umstellen (UI 3.0, Paket U1, 16.12.2026). Nur Entwicklung.

Ersetzt Zeilen der Form
    w.setStyleSheet(f"color: {stil.TEXT_GRAU};")            -> stil.textrolle(w, "neben")
    w.setStyleSheet("color: #B42318; font-weight: bold;")   -> stil.textrolle(w, "fehler", fett=True)
    w.setStyleSheet("font-weight: bold;")                   -> stil.textrolle(w, fett=True)
durch die gemeinsamen Regeln im Stylesheet (stil.py, *[textrolle=…]). Umgestellt wird nur, wenn das Element in der
Datei genau dieses eine setStyleSheet hat (sonst könnte ein späteres setStyleSheet("") die Farbe anders
zurücksetzen als vorher) und der Wert eindeutig eine Rollenfarbe ist.

U10 (16.12.2026): auch Elemente mit mehreren setStyleSheet-Aufrufen, wenn jeder Aufruf eine reine Rollenfarbe, "" oder
eine Bedingung aus beidem ist („X if c else ""“); "" wird zu textrolle(w, None[, fett=False]).

Aufruf: python werkzeuge/stile_zu_rollen.py [--schreiben]
"""
import ast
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


def _wert(knoten, src_zeile):
    """("leer",) | (rolle, fett) | ("wenn", bedingung, a, b) oder None für einen Ausdruck."""
    if isinstance(knoten, ast.Constant) and knoten.value == "":
        return ("leer",)
    if isinstance(knoten, (ast.Constant, ast.JoinedStr)):
        text = ast.get_source_segment(src_zeile, knoten)
        if not text or text[0] not in "f\"'":
            return None
        return deuten(text, _wert.src)
    if isinstance(knoten, ast.IfExp):
        a, b = _wert(knoten.body, src_zeile), _wert(knoten.orelse, src_zeile)
        if a and b and a[0] != "wenn" and b[0] != "wenn":
            return ("wenn", ast.get_source_segment(src_zeile, knoten.test), a, b)
    return None


def _aufruf(zeile):
    """(einzug, element, wert, rest) für eine Zeile „w.setStyleSheet(…)“ oder None."""
    ein = zeile[:len(zeile) - len(zeile.lstrip())]
    rumpf, _, kommentar = zeile.strip().partition("  #")
    try:
        baum = ast.parse(rumpf)
    except SyntaxError:
        return None
    if len(baum.body) != 1 or not isinstance(baum.body[0], ast.Expr):
        return None
    c = baum.body[0].value
    if not (isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr == "setStyleSheet"
            and len(c.args) == 1 and not c.keywords):
        return None
    w = ast.get_source_segment(rumpf, c.func.value)
    if w in ("self", "self.parent()") or "(" in w:
        return None
    return ein, w, _wert(c.args[0], rumpf), ("  #" + kommentar) if kommentar else ""


def _rolle_text(r):
    return "None" if r is None else f'"{r}"'


def _ersatz(w, wert, fett_gesamt):
    def teil(x):
        if x[0] == "leer":
            return None, (False if fett_gesamt else None)
        return x[0], (bool(x[1]) if fett_gesamt else None)
    if wert[0] == "wenn":
        (ra, fa), (rb, fb) = teil(wert[2]), teil(wert[3])
        rolle = _rolle_text(ra) if ra == rb else f"{_rolle_text(ra)} if {wert[1]} else {_rolle_text(rb)}"
        fett = None if fa is None and fb is None else (repr(fa) if fa == fb else f"{fa!r} if {wert[1]} else {fb!r}")
    else:
        r, f = teil(wert)
        rolle, fett = _rolle_text(r), (None if f is None else repr(f))
    args = [w] + ([rolle] if rolle != "None" or fett is not None else []) + ([f"fett={fett}"] if fett else [])
    return f"stil.textrolle({', '.join(args)})"


def umstellen(src):
    _wert.src = src
    zeilen = src.split("\n")
    alle, umstellbar = {}, {}
    for i, z in enumerate(zeilen):
        for m in re.finditer(r"([A-Za-z_][\w.]*(?:\[[^\]]+\])?)\.setStyleSheet\(", z):
            alle.setdefault(m.group(1), []).append(i)
        a = _aufruf(z)
        if a and a[2]:
            umstellbar.setdefault(a[1], []).append((i, a))
    getan = 0
    for w, stellen in umstellbar.items():
        if len(stellen) != len(alle.get(w, ())):
            continue                    # nicht jeder Aufruf dieses Elements ist eine reine Rolle
        werte = [a[2] for _, a in stellen]
        flach = [x for v in werte for x in ((v[2], v[3]) if v[0] == "wenn" else (v,))]
        if all(x[0] == "leer" for x in flach):
            continue
        fett_gesamt = any(x[0] != "leer" and x[1] for x in flach)
        for i, (ein, _w, wert, rest) in stellen:
            zeilen[i] = f"{ein}{_ersatz(w, wert, fett_gesamt)}{rest}"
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
