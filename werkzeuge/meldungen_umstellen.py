"""Meldungsfenster auf die zentralen Meldungsbausteine umstellen (UI 3.0, Paket U3, 16.12.2026). Nur Entwicklung.

Ersetzt im Oberflächen-Code (programm/rohrlaser) eigenständige Aufrufe
    QMessageBox.information(p, titel, text)              -> bausteine.mitteilen(p, titel, text)
    QMessageBox.warning(p, titel, text)                  -> bausteine.warnen(p, titel, text)
    QMessageBox.critical(p, titel, text)                 -> bausteine.warnen(p, titel, text, fehler=True)
    QMessageBox.question(p, titel, text[, Ja|Nein[, vor]]) == QMessageBox.Yes
                                                         -> bausteine.entscheiden(p, titel, text, ja="Löschen", …)
Die Rückfrage bekommt ein klares Verb aus dem Fragetext („Alternative 2 löschen?“ -> „Löschen“ / „Behalten“),
gefährliche Schritte (löschen, entfernen, verwerfen …) haben „nein“ vorgewählt. Nicht umgestellt werden Aufrufe,
deren Ergebnis weiterverwendet wird (außer dem Vergleich mit Ja/Nein), Rückfragen mit drei Knöpfen und die Dateien
in AUSLASSEN (eigene Pläne anderer Threads, Staffeln/Nachkalkulation/Rahmengenerator/PDF).

Aufruf: python werkzeuge/meldungen_umstellen.py [--schreiben]   (ohne --schreiben nur Bericht)
"""
import ast
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
P = WURZEL / "programm" / "rohrlaser"
AUSLASSEN = re.compile(
    r"^(bausteine|einblendung|zusatz_dialog|zusatz_wahl|zusatz_3d|bohrbild_dialog|arbeitsgaenge_dialog|step_dialog"
    r"|importanalyse_dialog|klassifizierung_dialog|schnellimport_dialog|vorschlaege_mixin|angebot_oben"
    r"|anmelde_fenster|lizenz_dialog|__main__|baugruppe_step|flaechen_markieren|protokoll)\.py$"
    r"|^staffel|^nachkalk|^rahmengenerator|pdf")
# Qt-freie Module (auch Auslastung/Hauptadmin laden sie) dürfen bausteine nicht importieren, auch nicht verzögert:
# anmelde_fenster, lizenz_dialog, __main__, baugruppe_step, flaechen_markieren, protokoll
# (test_architektur_2611, test_hauptadmin, test_auslastung_kern). Sie behalten QMessageBox.
QT_FREI = ("anmelde_fenster", "lizenz_dialog", "__main__", "baugruppe_step", "flaechen_markieren", "protokoll")
GEFAEHRLICH = {"Löschen", "Entfernen", "Verwerfen", "Zurücknehmen", "Austragen", "Ersetzen", "Zurücksetzen",
               "Abmelden", "Überschreiben"}
VERBEN_GROSS = {"Löschen", "Entfernen", "Verwerfen", "Übernehmen", "Speichern", "Öffnen", "Ersetzen", "Zurücksetzen",
                "Anlegen", "Archivieren", "Abmelden", "Überschreiben", "Trennen", "Freigeben"}
KEIN_VERB = {"Positionen", "Daten", "Angeboten", "Werten", "Zeilen", "Rechnern", "Dateien", "Stufen", "Teilen",
             "Rohren", "Ordnern", "anderen", "allen", "neuen", "eigenen", "offenen", "gewählten", "markierten"}


def statisch(n):
    """Fester Textanteil eines Text-Ausdrucks (f-String-Lücken als {}), None wenn nicht ermittelbar."""
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        return n.value
    if isinstance(n, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        a = statisch(n.left)
        return a if a is not None else statisch(n.right)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "format":
        return statisch(n.func.value)
    return None


def verb(text, titel):
    """Knopftext für „ja“ aus Fragetext oder Titel: letztes kleingeschriebenes Verb vor dem ersten Fragezeichen."""
    for quelle in (text, titel):
        if not quelle:
            continue
        frage = quelle.split("?")[0] if "?" in quelle else (quelle if quelle is titel else "")
        woerter = re.findall(r"[A-Za-zÄÖÜäöüß]+", frage)
        for w in reversed(woerter[-3:]):
            if w[0].islower() and re.search(r"(en|ern|eln)$", w) and w not in KEIN_VERB and len(w) > 3:
                return w[0].upper() + w[1:]
        if quelle is titel and woerter and woerter[0] in VERBEN_GROSS:
            return woerter[0]
    return None


def ist_qmb(n, art):
    return (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == art
            and isinstance(n.func.value, ast.Name) and n.func.value.id == "QMessageBox")


def ist_knopf(n, name):
    return isinstance(n, ast.Attribute) and n.attr == name and ast.unparse(n.value) in (
        "QMessageBox", "QMessageBox.StandardButton")


def ja_nein(n):
    return (isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr)
            and {ast.unparse(n.left).split(".")[-1], ast.unparse(n.right).split(".")[-1]} == {"Yes", "No"})


def stellen(src):
    """[(start, ende, neu, art)] als Zeichenpositionen im Quelltext."""
    baum = ast.parse(src)
    zeilen_anfang = [0]
    for z in src.split("\n"):
        zeilen_anfang.append(zeilen_anfang[-1] + len(z) + 1)

    def pos(lineno, col):
        return zeilen_anfang[lineno - 1] + len(src.split("\n")[lineno - 1].encode()[:col].decode())

    def text_von(n):
        return src[pos(n.lineno, n.col_offset):pos(n.end_lineno, n.end_col_offset)]

    erg = []
    for n in ast.walk(baum):
        if isinstance(n, ast.Expr):
            c = n.value
            for art, neu, zusatz in (("information", "bausteine.mitteilen", ""), ("warning", "bausteine.warnen", ""),
                                     ("critical", "bausteine.warnen", ", fehler=True")):
                if ist_qmb(c, art) and len(c.args) == 3 and not c.keywords and not any(
                        isinstance(a, ast.Starred) for a in c.args):
                    # nur den Namen tauschen, Argumente mit ihren Zeilenumbrüchen unverändert lassen
                    erg.append((pos(c.lineno, c.col_offset), pos(c.func.end_lineno, c.func.end_col_offset), neu, art))
                    if zusatz:
                        erg.append((pos(c.args[2].end_lineno, c.args[2].end_col_offset),
                                    pos(c.args[2].end_lineno, c.args[2].end_col_offset), zusatz, art + "+"))
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and ist_qmb(n.left, "question"):
            c, op, rechts = n.left, n.ops[0], n.comparators[0]
            if c.keywords or len(c.args) < 3 or len(c.args) > 5 or not isinstance(op, (ast.Eq, ast.NotEq)):
                continue
            if len(c.args) >= 4 and not ja_nein(c.args[3]):
                continue
            ja_vergleich = ist_knopf(rechts, "Yes")
            if not ja_vergleich and not ist_knopf(rechts, "No"):
                continue
            standard = None
            if len(c.args) == 5:
                if ist_knopf(c.args[4], "No"):
                    standard = True
                elif ist_knopf(c.args[4], "Yes"):
                    standard = False
                else:
                    continue
            ja = verb(statisch(c.args[2]), statisch(c.args[1]))
            gef = ja in GEFAEHRLICH
            nein = "Behalten" if gef or ja == "Archivieren" else "Abbrechen"
            teile = [f'ja="{ja}"', f'nein="{nein}"'] if ja else ['ja="Ja"', 'nein="Nein"']
            if gef:
                teile.append("gefaehrlich=True")
            if standard is not None and standard != gef:
                teile.append(f"standard_nein={standard}")
            positiv = isinstance(op, ast.Eq) == ja_vergleich
            # Name tauschen, Argumente 1-3 mit ihren Zeilenumbrüchen behalten, Knöpfe und Vergleich durch Verben ersetzen
            kopf = src[pos(n.lineno, n.col_offset):pos(c.func.end_lineno, c.func.end_col_offset)]
            mitte = src[pos(c.func.end_lineno, c.func.end_col_offset):pos(c.args[2].end_lineno,
                                                                          c.args[2].end_col_offset)]
            aufruf = ("" if positiv else "not ") + "bausteine.entscheiden" + mitte + ", " + ", ".join(teile) + ")"
            assert kopf.startswith("QMessageBox.question")
            erg.append((pos(n.lineno, n.col_offset), pos(n.end_lineno, n.end_col_offset), aufruf,
                        f"question:{ja or 'Ja'}"))
    return sorted(erg, reverse=True)


def import_sicherstellen(src):
    if re.search(r"^from \. import (?:[^\n]*[ ,(])?bausteine\b|^from \. import \((?:[^)]*\n)*?[^)]*\bbausteine\b",
                 src, re.M):
        return src
    baum = ast.parse(src)
    oben = [k for k in baum.body if isinstance(k, (ast.Import, ast.ImportFrom))]
    if oben:
        z = oben[-1].end_lineno
    else:
        z = baum.body[0].end_lineno if baum.body and isinstance(baum.body[0], ast.Expr) else 0
    zeilen = src.split("\n")
    zeilen.insert(z, "from . import bausteine")
    return "\n".join(zeilen)


def qmessagebox_import_aufraeumen(src):
    """QMessageBox aus der Importzeile nehmen, wenn es sonst nicht mehr vorkommt (Layout der Zeile bleibt)."""
    if len(re.findall(r"\bQMessageBox\b", src)) != 1:
        return src
    for alt, neu in ((r"QMessageBox, ", ""), (r", QMessageBox\b", ""), (r"\bQMessageBox,\s*\n(\s*)", r"\n\1")):
        m = re.search(r"^from PySide6\.QtWidgets import [^\n]*\bQMessageBox\b", src, re.M) or re.search(
            r"^from PySide6\.QtWidgets import \((?:[^)]*\n)*?[^)]*\bQMessageBox\b", src, re.M)
        if m is None:
            return src
        stueck = src[m.start():]
        geaendert = re.sub(alt, neu, stueck, count=1)
        if geaendert != stueck:
            src = src[:m.start()] + geaendert
            src = re.sub(r"^from PySide6\.QtWidgets import \(\)\n|^from PySide6\.QtWidgets import \n", "", src,
                         flags=re.M)
            return src
    return src


def ausrichten(src):
    """Folgezeilen umgestellter Aufrufe an die neue Klammer ausrichten; zu lange letzte Zeile: Verben umbrechen."""
    z = src.split("\n")
    baum = ast.parse(src)
    aufrufe = [n for n in ast.walk(baum) if isinstance(n, ast.Call) and ast.unparse(n.func) in
               ("bausteine.entscheiden", "bausteine.warnen", "bausteine.mitteilen")]
    for c in sorted(aufrufe, key=lambda c: -c.lineno):
        spalte = len(z[c.lineno - 1].encode()[:c.func.end_col_offset].decode()) + 1
        letzte = c.end_lineno - 1
        schnitt = None              # Zeichenstelle in der letzten Zeile vor dem ersten Schlüsselwort
        if c.keywords and c.keywords[0].value.lineno == c.end_lineno:
            k = c.keywords[0]
            schnitt = len(z[letzte].encode()[:k.value.col_offset].decode()) - len(k.arg) - 1
        # nur an der Klammer ausgerichtete Folgezeilen verschieben (erstes Argument in der Kopfzeile), hängender
        # Einzug („QMessageBox.question(\n        self, …“) bleibt wie er ist
        folge = [i for i in range(c.lineno, c.end_lineno) if z[i].strip()] if c.args and \
            c.args[0].lineno == c.lineno else []
        d = 0
        if folge:
            d = spalte - min(len(z[i]) - len(z[i].lstrip()) for i in folge)
            for i in folge:
                z[i] = " " * d + z[i] if d > 0 else z[i][-d:]
        if schnitt is not None and len(z[letzte]) > 120:
            schnitt += d if letzte in folge else 0
            vor, nach = z[letzte][:schnitt].rstrip(), z[letzte][schnitt:]
            if vor.endswith(",") and len(vor) <= 120:
                einzug = spalte if c.args and c.args[0].lineno == c.lineno else len(vor) - len(vor.lstrip())
                z[letzte:letzte + 1] = [vor, " " * einzug + nach]
    return "\n".join(z)


def main(argv):
    schreiben = "--schreiben" in argv
    gesamt, arten = 0, {}
    for d in sorted(P.glob("*.py")):
        if AUSLASSEN.search(d.name):
            continue
        src = d.read_text(encoding="utf-8")
        if re.search(r"^\s*bausteine\s*=|\bas bausteine\b|^def bausteine\b", src, re.M):
            print("übersprungen (Name bausteine belegt):", d.name)
            continue
        st = stellen(src)
        if not st:
            continue
        neu = src
        for a, e, t, art in st:
            neu = neu[:a] + t + neu[e:]
            if not art.endswith("+"):
                arten[art.split(":")[0]] = arten.get(art.split(":")[0], 0) + 1
            if art.startswith("question"):
                print(f"  {d.name}: {t[:110]}")
        neu = import_sicherstellen(neu)
        neu = qmessagebox_import_aufraeumen(neu)
        neu = ausrichten(neu)
        compile(neu, str(d), "exec")
        gesamt += sum(not a[3].endswith("+") for a in st)
        print(f"{d.name}: {sum(not a[3].endswith('+') for a in st)}")
        if schreiben:
            d.write_text(neu, encoding="utf-8")
    print("Arten:", arten)
    print(f"gesamt {gesamt}")


if __name__ == "__main__":
    main(sys.argv[1:])
