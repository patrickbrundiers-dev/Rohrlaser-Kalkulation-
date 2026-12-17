"""Feste Farbwerte im Oberflächen-Code auf die Farben aus design.py umstellen (UI 3.0, Paket U1, 16.12.2026).

Nur Entwicklung. Ersetzt in programm/rohrlaser/*.py (ohne Designquellen, PDF, 3D-Zeichnung und die geschützten
Bereiche Staffeln 2.0/Nachkalkulation 2.0/Rahmengenerator 2.0) jeden Farbwert #RRGGBB in einem Text durch die
gleiche oder nächstliegende design-Farbe, wenn sie höchstens GRENZE (Abstand im RGB-Raum) entfernt ist:
  "#B42318"                     -> design.ROT
  "color: #B42318;"             -> f"color: {design.ROT};"          (geschweifte Klammern werden verdoppelt)
  f"color: #B42318; {x}"        -> f"color: {design.ROT}; {x}"
Docstrings und Kommentare bleiben. Der Dunkelmodus setzt design-Farben über stil.UMSETZUNG um; Farbwerte ohne
Eintrag dort blieben im Dunkelmodus hell – nach der Umstellung haben sie eine Dunkel-Entsprechung.

Aufruf: python werkzeuge/farben_vereinheitlichen.py [--schreiben] [--grenze 40] [--bericht DATEI.json]
"""
import argparse
import io
import json
import re
import sys
import tokenize
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "programm"))

from rohrlaser import design  # noqa: E402

AUSLASSEN = re.compile(
    r"^(stil|design|pdf|akte_pdf|neuerungen|ansicht3d|visualisierung|step_viewer|skizze_widget|nesting_abwicklung_bild"
    r"|stangen_ansicht|netz_daten|auswahl3d|pack_ansicht|auslastung_grafik|rohr3d|schnittkoerper|staffel_seite"
    r"|nachkalk_seite|nachkalkulation|explosion_zeichnung|palette_skizze|marke|symbol_katalog|symbole"
    # U1-Nachtrag 16.12. (CI): Auslastung-Grenze (nur lizenz/stil importieren), Farben mit Vertrag in Tests
    r"|anmelde_fenster|hauptadmin|kostenfarben|satzgruppen|anfrage_status)\.py$"
    r"|_pdf\.py$|^rahmengenerator|^staffel")
HEX = re.compile(r"#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b")
GRENZE = 40
# Nur Farben der Oberfläche (keine PDF-Schriftgrößen, keine Preisbalken-Folgen)
NAMEN = ("WEISS", "AKZENT", "AKZENT_DUNKEL", "TEXT", "TEXT_GRAU", "LINIE", "RAHMEN", "FLAECHE", "BLAU_FLAECHE", "ROT",
         "ROT_FLAECHE", "GELB_TEXT", "GELB_FLAECHE", "ORANGE", "GRUEN", "GRUEN_FLAECHE", "ARBEITSFLAECHE", "KARTE",
         "KARTE_RAHMEN", "EINGABE_RAHMEN", "AKZENT_FLAECHE", "AUSWAHL", "NEUTRAL_FLAECHE", "TABELLENKOPF")


def _rgb(h):
    if len(h) == 4:                     # #RGB -> #RRGGBB
        h = "#" + "".join(c * 2 for c in h[1:])
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def ziel(farbe, grenze=GRENZE):
    """Name der design-Farbe für einen Farbwert oder None (zu weit weg)."""
    import colorsys
    r, g, b = _rgb(farbe.upper())
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    best, abstand = None, None
    for n in NAMEN:
        rr, gg, bb = _rgb(getattr(design, n))
        h2, s2, v2 = colorsys.rgb_to_hsv(rr / 255, gg / 255, bb / 255)
        # helle Flächen tragen Bedeutung über einen leichten Farbton (gelb = Eingabe, orange = Abweichung):
        # dort nur fast gleiche Werte zusammenlegen
        g_hier = 16 if v > 0.85 and v2 > 0.85 else grenze
        # gleiche Farbfamilie: Grau bleibt Grau, Buntes bleibt im selben Farbton (höchstens 25° daneben)
        if not (s < 0.04 and s2 < 0.04):
            if s < 0.02 or s2 < 0.02 or min(abs(h - h2), 1 - abs(h - h2)) * 360 > 25:
                continue
        d = ((r - rr) ** 2 + (g - gg) ** 2 + (b - bb) ** 2) ** 0.5
        if d > g_hier:
            continue
        if abstand is None or d < abstand:
            best, abstand = n, d
    return best if abstand is not None and abstand <= grenze else None


def _docstring(toks, i):
    """Steht der Text allein als Anweisung (Docstring)?"""
    j = i - 1
    while j >= 0 and toks[j].type in (tokenize.NL, tokenize.COMMENT):
        j -= 1
    vor = toks[j].type if j >= 0 else tokenize.NEWLINE
    k = i + 1
    while k < len(toks) and toks[k].type in (tokenize.NL, tokenize.COMMENT):
        k += 1
    nach = toks[k].type if k < len(toks) else tokenize.NEWLINE
    return vor in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING) and nach in (
        tokenize.NEWLINE, tokenize.ENDMARKER)


def umstellen(src, grenze=GRENZE):
    """(neuer Quelltext, Liste (Farbe, Name)) – nur Texte mit mindestens einer ersetzbaren Farbe ändern sich."""
    zeilen = src.splitlines(keepends=True)
    anf = [0]
    for z in zeilen:
        anf.append(anf[-1] + len(z))

    def pos(p):
        return anf[p[0] - 1] + p[1]

    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    # Zeilen mit „# farbe fest“ bleiben (Farbe ist Teil eines Vertrags, z. B. in einem Test geprüft)
    fest = {n + 1 for n, z in enumerate(zeilen) if "# farbe fest" in z}
    ersatz, getan = [], []          # (von, bis, neu)
    tiefe = 0                       # Klammertiefe in f-Strings: Text nur auf Ebene 0 umstellen
    for i, t in enumerate(toks):
        if t.type == tokenize.FSTRING_START:
            tiefe = 0
        elif t.type == tokenize.OP and t.string == "{":
            tiefe += 1
        elif t.type == tokenize.OP and t.string == "}":
            tiefe = max(0, tiefe - 1)
        if t.start[0] in fest:
            continue
        if t.type == tokenize.FSTRING_MIDDLE and tiefe == 0:
            a, b = pos(t.start), pos(t.end)
            roh = src[a:b]
            if not HEX.search(roh):
                continue
            def sub(m):
                n = ziel(m.group(0), grenze)
                if not n:
                    return m.group(0)
                getan.append((m.group(0).upper(), n))
                return "{design." + n + "}"
            neu = HEX.sub(sub, roh)
            if neu != roh:
                ersatz.append((a, b, neu))
        elif t.type == tokenize.STRING:
            s = t.string
            m = re.match(r"([A-Za-z]*)(['\"]{3}|['\"])", s)
            praefix, q = m.group(1), m.group(2)
            if "b" in praefix.lower() or "f" in praefix.lower() or not HEX.search(s) or _docstring(toks, i):
                continue
            koerper = s[len(praefix) + len(q):-len(q)]
            if HEX.fullmatch(koerper) and not praefix:
                n = ziel(koerper, grenze)
                if n:
                    getan.append((koerper.upper(), n))
                    ersatz.append((pos(t.start), pos(t.end), "design." + n))
                continue
            treffer = [(mm, ziel(mm.group(0), grenze)) for mm in HEX.finditer(koerper)]
            if not any(n for _, n in treffer):
                continue
            teile, letzt = [], 0
            for mm, n in treffer:
                teile.append(koerper[letzt:mm.start()].replace("{", "{{").replace("}", "}}"))
                if n:
                    teile.append("{design." + n + "}")
                    getan.append((mm.group(0).upper(), n))
                else:
                    teile.append(mm.group(0))
                letzt = mm.end()
            teile.append(koerper[letzt:].replace("{", "{{").replace("}", "}}"))
            ersatz.append((pos(t.start), pos(t.end), praefix + "f" + q + "".join(teile) + q))
    if not ersatz:
        return src, []
    neu = src
    for a, b, text in sorted(ersatz, reverse=True):
        neu = neu[:a] + text + neu[b:]
    if not re.search(r"^\s*from \. import (?:[^\n]*[ ,(])?design\b", neu, re.M) and not re.search(
            r"^\s*from \.design import|^\s*import design\b", neu, re.M):
        m = re.search(r"^from \.", neu, re.M) or re.search(r"^(?:from|import) ", neu, re.M)
        if m:
            neu = neu[:m.start()] + "from . import design\n" + neu[m.start():]
        else:                                   # nur lokale Importe: nach dem Modul-Docstring einfügen
            import ast
            koerper = ast.parse(neu).body
            nach = koerper[0].end_lineno if koerper and isinstance(koerper[0], ast.Expr) else 0
            z = neu.splitlines(keepends=True)
            neu = "".join(z[:nach]) + "from . import design\n" + "".join(z[nach:])
    compile(neu, "<umgestellt>", "exec")       # nie kaputten Code schreiben
    return neu, getan


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--schreiben", action="store_true")
    ap.add_argument("--grenze", type=float, default=GRENZE)
    ap.add_argument("--bericht", default="")
    arg = ap.parse_args(argv)
    bericht, gesamt = {}, 0
    for p in sorted((WURZEL / "programm" / "rohrlaser").glob("*.py")):
        if AUSLASSEN.search(p.name):
            continue
        src = p.read_text(encoding="utf-8")
        if re.search(r"^\s*design\s*=|\bdef design\b|\bas design\b", src, re.M):
            print("übersprungen (Name design belegt):", p.name)
            continue
        neu, getan = umstellen(src, arg.grenze)
        if getan:
            gesamt += len(getan)
            bericht[p.name] = getan
            print(f"{len(getan):4d}  {p.name}")
            if arg.schreiben:
                p.write_text(neu, encoding="utf-8")
    print("gesamt", gesamt)
    if arg.bericht:
        Path(arg.bericht).write_text(json.dumps(bericht, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
