"""UI 3.0, Paket U3 Meldungen (16.12.2026).

M1 Kein eigenständiges QMessageBox.information/warning/critical und keine Ja/Nein-Rückfrage mehr, die
   werkzeuge/meldungen_umstellen.py umstellen würde (neue Stellen: bausteine.einblenden/mitteilen/warnen/entscheiden)
M2 Jede Rückfrage, deren Text nach Löschen/Entfernen/Verwerfen/Zurücksetzen fragt, ist als gefährlich markiert
   (Nein vorgewählt) und hat ein klares Verb statt „Ja“
M3 mitteilen/warnen: Text markierbar, Meldung im Meldungsverlauf, Fehler als kritisch; ersetzte QMessageBox-Funktionen
   (Tests, Selbsttest) werden weiter benutzt
M4 entscheiden mit ersetztem QMessageBox.question: Ja/Nein-Knöpfe, gefährlich = Nein vorgewählt, Ergebnis bool
M5 meldungen_umstellen: Verben aus dem Fragetext, Layout der Argumente bleibt, Import wird ergänzt

Aufruf: python tests/test_meldungen_u3.py
"""
import ast
import contextlib
import io
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
WURZEL = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(WURZEL / "programm"), str(WURZEL / "werkzeuge")]

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget  # noqa: E402

import meldungen_umstellen  # noqa: E402
from rohrlaser import bausteine, einblendung  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv[:1])

# M1
puffer = io.StringIO()
with contextlib.redirect_stdout(puffer):
    meldungen_umstellen.main([])
assert puffer.getvalue().strip().endswith("gesamt 0"), puffer.getvalue()[-2000:]
print("OK     M1 keine umstellbaren Meldungsfenster mehr")

# M2
GEFAHR = re.compile(r"\b(löschen|entfernen|verwerfen|zurücksetzen)\?", re.I)
fehlt = []
for d in sorted((WURZEL / "programm" / "rohrlaser").glob("*.py")):
    if d.name == "bausteine.py":
        continue
    for n in ast.walk(ast.parse(d.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Call) and ast.unparse(n.func) == "bausteine.entscheiden" and len(n.args) >= 3:
            text = meldungen_umstellen.statisch(n.args[2]) or ""
            kw = {k.arg: ast.unparse(k.value) for k in n.keywords}
            if GEFAHR.search(text) and (kw.get("gefaehrlich") != "True" or kw.get("ja") in (None, "'Ja'")):
                fehlt.append(f"{d.name}:{n.lineno}")
assert not fehlt, fehlt
print("OK     M2 gefährliche Rückfragen mit Verb und Nein vorgewählt")

# M3
haupt = QWidget()
haupt.verlauf = einblendung.Verlauf(haupt)
gesehen = []
_exec = QMessageBox.exec


def _box_ansehen(box):
    gesehen.append((box.icon(), box.text(), bool(box.textInteractionFlags() & Qt.TextSelectableByMouse)))
    return QMessageBox.Ok


try:
    QMessageBox.exec = _box_ansehen
    bausteine.mitteilen(haupt, "Hinweis", "Bitte das Programm neu starten.")
    bausteine.warnen(haupt, "Speichern", "Datei gesperrt")
    bausteine.warnen(haupt, "Optimieren", "Kontrolle angeschlagen", fehler=True)
finally:
    QMessageBox.exec = _exec
assert [g[0] for g in gesehen] == [QMessageBox.Information, QMessageBox.Warning, QMessageBox.Critical], gesehen
assert all(g[2] for g in gesehen), "Text markierbar"
texte = [e[1] for e in haupt.verlauf.eintraege]
assert texte == ["Kontrolle angeschlagen", "Datei gesperrt", "Bitte das Programm neu starten."], texte
assert [e[2] for e in haupt.verlauf.eintraege] == [True, True, False]
ersetzt = []
_warn = QMessageBox.warning
try:
    QMessageBox.warning = staticmethod(lambda *a, **k: ersetzt.append(a[2]))
    bausteine.warnen(None, "x", "über den Stellvertreter")
finally:
    QMessageBox.warning = _warn
assert ersetzt == ["über den Stellvertreter"], ersetzt
# Fund 16.12.: ein Angebot hat unter .verlauf seinen Rückgängig-Verlauf (verlauf.Verlauf, merken() ohne Text);
# warnen darf nur den Meldungsverlauf (einblendung.Verlauf) benutzen
seite = QWidget()
seite.verlauf = type("RueckgaengigVerlauf", (), {"merken": lambda self: (_ for _ in ()).throw(AssertionError)})()
try:
    QMessageBox.exec = _box_ansehen
    bausteine.warnen(seite, "DXF importieren", "Datei unlesbar")
finally:
    QMessageBox.exec = _exec
print("OK     M3 mitteilen/warnen markierbar, im Verlauf, Stellvertreter greifen, Rückgängig-Verlauf unberührt")

# M4
fragen = []
_frage = QMessageBox.question
try:
    QMessageBox.question = staticmethod(lambda *a, **k: fragen.append(a[3:]) or QMessageBox.Yes)
    assert bausteine.entscheiden(None, "Löschen?", "Position löschen?", ja="Löschen", nein="Behalten",
                                 gefaehrlich=True) is True
    QMessageBox.question = staticmethod(lambda *a, **k: fragen.append(a[3:]) or QMessageBox.No)
    assert bausteine.entscheiden(None, "Übernehmen?", "Preis übernehmen?", ja="Übernehmen") is False
finally:
    QMessageBox.question = _frage
assert fragen[0][1] == QMessageBox.No and fragen[1][1] == QMessageBox.Yes, fragen
print("OK     M4 entscheiden über ersetztes QMessageBox.question")

# M5
assert meldungen_umstellen.verb("Alternative 3 löschen?", "Alternative") == "Löschen"
assert meldungen_umstellen.verb("{} ist gesperrt. Trotzdem zuordnen?", "Kunde gesperrt") == "Zuordnen"
assert meldungen_umstellen.verb(None, "Positionen löschen") == "Löschen"
assert meldungen_umstellen.verb("Wirklich?", "Hinweis") is None
alt = ('from PySide6.QtWidgets import QMessageBox, QWidget\n\n\nclass A(QWidget):\n    def f(self, n):\n'
       '        if QMessageBox.question(self, "Profil löschen", f"Profil {n} löschen?",\n'
       '                                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:\n'
       '            return\n        QMessageBox.information(self, "Fertig", "Gelöscht.")\n')
neu = alt
for a, e, t, _art in meldungen_umstellen.stellen(alt):
    neu = neu[:a] + t + neu[e:]
neu = meldungen_umstellen.ausrichten(meldungen_umstellen.qmessagebox_import_aufraeumen(
    meldungen_umstellen.import_sicherstellen(neu)))
compile(neu, "probe", "exec")
assert "QMessageBox" not in neu and "from . import bausteine" in neu, neu
assert "if not bausteine.entscheiden(self," in neu and 'ja="Löschen", nein="Behalten", gefaehrlich=True' in neu, neu
assert 'bausteine.mitteilen(self, "Fertig", "Gelöscht.")' in neu, neu
print("OK     M5 Umstellwerkzeug: Verben, Layout, Import")

# M6 Fund 16.12. (Gesamtlauf): Qt-freie Module, die auch Auslastung/Hauptadmin laden, importierten nach der Umstellung
# bausteine (auslastung.spec zog die Kalkulation mit, Hauptadmin-Anmeldung verbotener Import). Sie bleiben ausgelassen
# und dürfen bausteine nicht importieren, auch nicht verzögert in einer Funktion.
for name in meldungen_umstellen.QT_FREI:
    assert meldungen_umstellen.AUSLASSEN.search(name + ".py"), name
    baum = ast.parse((WURZEL / "programm" / "rohrlaser" / f"{name}.py").read_text(encoding="utf-8"))
    importe = [a.name for k in ast.walk(baum) if isinstance(k, ast.ImportFrom) and k.module is None and k.level == 1
               for a in k.names]
    assert "bausteine" not in importe, f"{name}.py importiert bausteine"
print("OK     M6 Qt-freie Module ohne bausteine (Auslastung, Hauptadmin, Kern)")

print("Alle Meldungs-Prüfungen bestanden.")
