"""Fenster-Inventar der Oberfläche (UI-Masterplan 11.12.2026, Paket P1). Nur Entwicklung, ohne Qt.

Liest den Quelltext (ohne ihn auszuführen) und findet jedes Fenster, das das Programm öffnen kann:
  Klasse   jede Klasse, die (auch über Zwischenklassen) von QDialog, QMainWindow, QWizard oder einem Qt-Standarddialog erbt
  Adhoc    jedes direkt erzeugte QDialog(...), QMainWindow(...), QWizard(...), QProgressDialog(...) (Schlüssel: Datei:Funktion)
  Menü     jedes erzeugte QMenu(...) (Kontext-, Knopf- und Untermenüs; Schlüssel: Datei:Funktion)
  Standard Aufrufe von QMessageBox.*, QFileDialog.*, QInputDialog.*, QColorDialog.* (nur gezählt)
Zu jedem Fenster die Stellen, an denen es erzeugt wird, und – soweit im Quelltext erkennbar – der Knopf- oder
Menütext, der die erzeugende Funktion auslöst.

tests/test_ui_fensterregister.py vergleicht `schluessel()` mit tests/ui_fensterregister.json: ein neues Fenster ohne
Eintrag im Register macht den Testlauf rot. So wird bei der UI-Modernisierung kein Fenster vergessen.

Aufruf: python werkzeuge/fenster_inventar.py [--json DATEI] [--markdown DATEI] [--register-ergaenzen]
"""
import argparse
import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path

HIER = Path(__file__).resolve().parent
PROGRAMM = HIER.parent / "programm"
ORDNER = ("rohrlaser", "rl_auslastung")
REGISTER = HIER.parent / "tests" / "ui_fensterregister.json"
BASIS = {"QDialog", "QMainWindow", "QWizard", "QMessageBox", "QFileDialog", "QInputDialog", "QProgressDialog",
         "QColorDialog", "QFontDialog"}
ADHOC = ("QDialog", "QMainWindow", "QWizard", "QProgressDialog")
STANDARD = ("QMessageBox", "QFileDialog", "QInputDialog", "QColorDialog")
_TEXT = re.compile(r"""["']([^"'\n]{2,70})["']""")
_AUSLOESER = re.compile(r"connect|addAction|klick|aktion|eintrag|knopf|menue|Aktion|lambda")


def _dateien():
    for o in ORDNER:
        for d in sorted((PROGRAMM / o).glob("*.py")):
            yield f"{o}/{d.name}", d


def _name(f):
    return f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)


def lesen():
    """Alle Dateien einmal parsen. Ergebnis: {datei: (baum, zeilen)}."""
    erg = {}
    for n, d in _dateien():
        text = d.read_text(encoding="utf-8")
        erg[n] = (ast.parse(text), text.splitlines())
    return erg


def inventar(quellen=None):
    """Fensterklassen, Adhoc-Fenster, Menüs und Standarddialoge mit ihren Erzeugungsstellen (ohne Auslöser)."""
    quellen = quellen or lesen()
    basen, klasse_datei, aufrufe, bereiche = {}, {}, [], {}
    for n, (baum, _z) in quellen.items():
        fl = []
        for k in ast.walk(baum):
            if isinstance(k, ast.ClassDef):
                basen.setdefault(k.name, [_name(b) for b in k.bases])
                klasse_datei.setdefault(k.name, n)
                fl.append((k.lineno, k.end_lineno, "K", k.name))
            elif isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fl.append((k.lineno, k.end_lineno, "F", k.name))
            elif isinstance(k, ast.Call):
                aufrufe.append((n, k))
        bereiche[n] = fl

    def fenster(c, weg=()):
        if c in BASIS:
            return True
        return c in basen and c not in weg and any(fenster(b, weg + (c,)) for b in basen[c] if b)

    def umgebend(n, zeile):
        fn = kl = None
        for a, e, art, name in bereiche[n]:
            if a <= zeile <= e:
                if art == "F" and (fn is None or a > fn[0]):
                    fn = (a, name)
                if art == "K" and (kl is None or a > kl[0]):
                    kl = (a, name)
        return (kl[1] if kl else None), (fn[1] if fn else "<modul>")

    klassen = {c: {"datei": klasse_datei[c], "basis": basen[c], "stellen": []}
               for c in basen if c not in BASIS and fenster(c)}
    adhoc, menues, standard = {}, {}, Counter()
    for n, k in aufrufe:
        f = k.func
        name = _name(f)
        if name in klassen and not (isinstance(f, ast.Attribute) and _name(f.value) == "super"):
            kl, fn = umgebend(n, k.lineno)
            klassen[name]["stellen"].append({"ort": f"{n}:{k.lineno}", "klasse": kl, "funktion": fn})
        elif isinstance(f, ast.Name) and f.id in ADHOC:
            kl, fn = umgebend(n, k.lineno)
            adhoc.setdefault(f"{n}:{fn}", {"art": f.id, "stellen": []})["stellen"].append(f"{n}:{k.lineno}")
        elif isinstance(f, ast.Name) and f.id == "QMenu":
            kl, fn = umgebend(n, k.lineno)
            menues.setdefault(f"{n}:{fn}", []).append(f"{n}:{k.lineno}")
        elif (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in STANDARD
              and f.attr[:1].islower()):
            standard[f"{f.value.id}.{f.attr}"] += 1
    return {"klassen": klassen, "adhoc": adhoc, "menues": menues, "standard": dict(standard)}


def schluessel(inv=None):
    """Die Registerschlüssel aller Fenster und Menüs, z. B. 'Klasse:AngebotsCheckDialog', 'Adhoc:rohrlaser/x.py:f'."""
    inv = inv or inventar()
    return ({f"Klasse:{c}" for c in inv["klassen"]} | {f"Adhoc:{a}" for a in inv["adhoc"]}
            | {f"Menü:{m}" for m in inv["menues"]})


def ausloeser(quellen, funktionen):
    """Je Funktionsname die Stellen, an denen sie als Klick, Menü- oder Aktionseintrag verbunden ist (mit Text)."""
    kand = [(n, i, z) for n, (_b, zz) in quellen.items() for i, z in enumerate(zz)
            if (_AUSLOESER.search(z) or _TEXT.search(z)) and "def " not in z]
    erg = {}
    for fn in funktionen:
        if not fn or fn.startswith("__") or fn == "<modul>":
            continue
        pat = re.compile(r"\b" + re.escape(fn) + r"\b(?!\s*\()")
        treffer = []
        for n, i, z in kand:
            if fn in z and (pat.search(z) or (_AUSLOESER.search(z) and re.search(r"\b" + re.escape(fn) + r"\b", z))):
                zz = quellen[n][1]
                t = _TEXT.findall(z) or (_TEXT.findall(zz[i - 1]) if i else [])
                treffer.append(f"{n}:{i + 1}" + (f" „{t[0]}“" if t else ""))
        erg[fn] = treffer[:5]
    return erg


# Zuordnung zum Paket des UI-Masterplans nach Datei (erste passende Regel gewinnt); Rest: P8 Dialoge und Meldungen
PAKETE = [
    (r"^rl_auslastung/", "P6"),
    (r"staffel", "Staffeln 2.0"), (r"nachkalk", "Nachkalkulation 2.0"), (r"rahmen_?generator|konstrukt", "Rahmengenerator 2.0"),
    (r"(kopfleiste|navigation|hauptreiter|startseite|kacheln|befehlspalette|werkzeugleiste)", "P3"),
    (r"(angebot_|kalk_kopf|positions_detail|angebot\.py|stangen_ansicht|schnittplan|ausgabe)", "P4"),
    (r"(auftr|versand|fertigung|materialanfrage|rahmenauftrag|abruf|kunden|produktion|lager|anfrage)", "P5"),
    (r"(fracht|pack|zukauf|austausch|auswertung|step|baugruppe|teile_editor|blech|ansicht3d|schneidweg|dxf|"
     r"nesting|editor|bg_|drehfraes|satz|3d)", "P6"),
    (r"(einstellung|material|stammdaten|maschinen|_seite\.py)", "P7"),
]


def paket(datei):
    for muster, p in PAKETE:
        if re.search(muster, datei):
            return p
    return "P8"


def register_schreiben(reg):
    """Eine Zeile je Fenster, sortiert: gut lesbar im Diff."""
    z = [f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(reg.items())]
    REGISTER.write_text("{\n" + ",\n".join(z) + "\n}\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json")
    ap.add_argument("--markdown")
    ap.add_argument("--register-ergaenzen", action="store_true",
                    help="fehlende Schlüssel mit Paketvorschlag und Stand 'offen' ins Register schreiben")
    a = ap.parse_args()
    quellen = lesen()
    inv = inventar(quellen)
    fn = {s["funktion"] for c in inv["klassen"].values() for s in c["stellen"]}
    fn |= {k.split(":")[-1] for k in inv["adhoc"]}
    aus = ausloeser(quellen, fn)
    for c in inv["klassen"].values():
        for s in c["stellen"]:
            s["ausloeser"] = aus.get(s["funktion"], [])
    print(f"Fensterklassen {len(inv['klassen'])}, Adhoc-Fenster {len(inv['adhoc'])}, Menüs {len(inv['menues'])}, "
          f"Standarddialoge {sum(inv['standard'].values())}")
    ohne = sorted(c for c, v in inv["klassen"].items() if not v["stellen"])
    print("Fensterklassen ohne Erzeugungsstelle im Programm:", ", ".join(ohne) or "keine")
    if a.json:
        Path(a.json).write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.markdown:
        reg = json.loads(REGISTER.read_text(encoding="utf-8")) if REGISTER.exists() else {}
        z = ["| Schlüssel | Paket | Stand | Erzeugt in | Ausgelöst durch |", "|---|---|---|---|---|"]
        for c, v in sorted(inv["klassen"].items()):
            r = reg.get(f"Klasse:{c}", {})
            orte = "<br>".join(f"{s['ort']} ({s['funktion']})" for s in v["stellen"][:4]) or "—"
            al = "<br>".join(x for s in v["stellen"][:4] for x in s["ausloeser"][:2]) or "—"
            z.append(f"| Klasse:{c} ({v['datei']}) | {r.get('paket', '?')} | {r.get('stand', '?')} | {orte} | {al} |")
        for k, v in sorted(inv["adhoc"].items()):
            r = reg.get(f"Adhoc:{k}", {})
            al = "<br>".join(aus.get(k.split(":")[-1], [])[:2]) or "—"
            z.append(f"| Adhoc:{k} ({v['art']}) | {r.get('paket', '?')} | {r.get('stand', '?')} | "
                     f"{', '.join(v['stellen'][:3])} | {al} |")
        for k, v in sorted(inv["menues"].items()):
            r = reg.get(f"Menü:{k}", {})
            z.append(f"| Menü:{k} | {r.get('paket', '?')} | {r.get('stand', '?')} | {', '.join(v[:3])} | — |")
        z += ["", "Standarddialoge (Anzahl Aufrufe): " + ", ".join(f"{k} {v}" for k, v in sorted(inv["standard"].items()))]
        Path(a.markdown).write_text("\n".join(z) + "\n", encoding="utf-8")
    if a.register_ergaenzen:
        reg = json.loads(REGISTER.read_text(encoding="utf-8")) if REGISTER.exists() else {}
        for s in sorted(schluessel(inv)):
            if s not in reg:
                datei = inv["klassen"][s[7:]]["datei"] if s.startswith("Klasse:") else s.split(":", 1)[1]
                reg[s] = {"paket": paket(datei), "stand": "offen"}
        register_schreiben(reg)
        print("Register:", len(reg), "Einträge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
