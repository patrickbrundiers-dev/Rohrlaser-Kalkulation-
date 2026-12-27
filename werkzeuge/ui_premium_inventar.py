"""UI-Inventar für das Designkonzept „Entwurf 4 – Premium Kalkulation“ (Patrick 27.12.2026). Nur Entwicklung, ohne Qt.

Ordnet jedes Fenster aus werkzeuge/fenster_inventar.py (Klassen, direkt erzeugte Fenster, Menüs) einem
Umsetzungsmeilenstein UI-M1 bis UI-M5 des Konzepts zu (Regel: Datei des Fensters, MEILENSTEIN unten) und schreibt die
Tabelle als Markdown (Anhang von docs/project/UI_PREMIUM_INVENTAR.md). Ein neues Fenster ohne Regel landet in UI-M5.

Aufruf: python werkzeuge/ui_premium_inventar.py [--markdown DATEI]
"""
import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))
import fenster_inventar  # noqa: E402

# (Muster auf den Dateinamen ohne Ordner, Meilenstein). Erste passende Regel gilt.
MEILENSTEIN = (
    (r"^(fenster|navigation|hauptreiter|kopfleiste|startseite_karten|befehlspalette|anmelde_fenster|bausteine|stil|"
     r"design|zugang_fenster|leerhinweis|einblendung|was_ist_neu.*|tastatur.*|heute_dialog|erste_schritte|"
     r"werkzeugleiste.*)\.py$", "UI-M1"),
    (r"^(angebot.*|kalk.*|staffel.*|zukauf_dialog|zukauf_schnell|zukauf_ek|meterpreis_dialog|abmessung_fenster|"
     r"positions.*|preis.*|ausgabe.*|akte.*|alternativen_dialog|abruf_dialog|aehnliche_dialog|nachkalk.*|"
     r"angebotsvergleich_dialog|fracht_angebot.*|blech_uebersicht|normteil_preise|bestellung_dialog|absage_dialog|"
     r"gleitklausel.*|lst_.*|stangen.*|schnitt.*|schnellpreis_dialog|neue_position|position_kopie_dialog|"
     r"mengen_dialog|satz_dialog|nachfassen_dialog|pdf_vorschau|papierkorb_dialog|vorschlaege_mixin|"
     r"nesting_dialog)\.py$", "UI-M2"),
    (r"^(editor_.*|teile_editor|satz3d|sofort3d|ansicht3d.*|baugruppe.*|bg_.*|blech.*|schneidweg.*|zusatz.*|step_.*|"
     r"bibliothek.*|kontur.*|rahmen_generator.*|rahmen_dialog|konstruktion.*|bohrbild.*|arbeitsgaenge_dialog|"
     r"anbau.*|naht.*|steck.*|packplan.*|bauteil.*|messen3d|wand_dialog|profil_.*|importanalyse.*|dreh.*|"
     r"knick.*|gewinde.*|schweiss.*|rohrzug_dialog|umwandeln_dialog|teilefamilie_dialog|mess_.*|nachmessung|"
     r"nachzeichnen_dialog|gegenrohr_dialog|fraesen_nach_dialog|endkontur_dialog|explosion_dialog|normteil_katalog.*|"
     r"klassifizierung_dialog|skizze_widget|schnellimport_dialog|kennwerte_dialog|nesting_abwicklung_bild)\.py$",
     "UI-M3"),
    (r"^(anfrage.*|austausch.*|auftrag.*|auftraege.*|produktion.*|rahmen_seite|rahmen.*|versand.*|fertigung.*|"
     r"lager.*|kunden.*|material.*|zukauf.*|fracht.*|lieferant.*|erp.*|ek_.*|onlinepreise.*|kollegen.*|"
     r"palettenschein.*|verlade.*|mail.*|outlook.*|reklamation_dialog|etiketten_dialog)\.py$", "UI-M4"),
)
ZIEL = {"UI-M1": "Designsystem, Hauptfenster, Navigation, Dashboard",
        "UI-M2": "Angebotsliste, Angebotsfenster, Premium-Kalkulation",
        "UI-M3": "3D-Editor und Bauteilverwaltung",
        "UI-M4": "Anfragen, Aufträge, Produktion, Stammdaten (Material, Zukauf, Kunden)",
        "UI-M5": "Auswertungen, Einstellungen, Dialoge, Feinschliff"}


def meilenstein(datei):
    """Meilenstein eines Fensters aus seiner Datei (rohrlaser/x.py, rl_auslastung/... -> UI-M4)."""
    if datei.startswith("rl_auslastung/"):
        return "UI-M4"
    name = datei.rsplit("/", 1)[-1]
    for muster, m in MEILENSTEIN:
        if re.match(muster, name):
            return m
    return "UI-M5"


def zeilen():
    """[(Meilenstein, Art, Name, Datei)] aller Fenster und Menüs, sortiert."""
    inv = fenster_inventar.inventar()
    out = []
    for name, v in inv["klassen"].items():
        out.append((meilenstein(v["datei"]), "Fenster", name, v["datei"]))
    for schl in inv["adhoc"]:
        datei, _, fn = schl.partition(":")
        out.append((meilenstein(datei), "direkt erzeugt", fn, datei))
    for schl in inv["menues"]:
        datei, _, fn = schl.partition(":")
        out.append((meilenstein(datei), "Menü", fn, datei))
    return sorted(out)


def markdown(z):
    n = Counter(m for m, *_ in z)
    teile = ["| Meilenstein | Umfang | Fenster | direkt erzeugt | Menüs |", "|---|---|---|---|---|"]
    art = defaultdict(Counter)
    for m, a, *_ in z:
        art[m][a] += 1
    for m in sorted(ZIEL):
        teile.append(f"| {m} | {ZIEL[m]} | {art[m]['Fenster']} | {art[m]['direkt erzeugt']} | {art[m]['Menü']} |")
    teile.append(f"| Summe | | {sum(a['Fenster'] for a in art.values())} | "
                 f"{sum(a['direkt erzeugt'] for a in art.values())} | {sum(a['Menü'] for a in art.values())} |")
    for m in sorted(ZIEL):
        teile += ["", f"### {m}: {ZIEL[m]} ({n[m]})", "", "| Art | Name | Datei |", "|---|---|---|"]
        teile += [f"| {a} | {name} | {datei} |" for mm, a, name, datei in z if mm == m]
    return "\n".join(teile) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--markdown")
    arg = ap.parse_args()
    text = markdown(zeilen())
    if arg.markdown:
        Path(arg.markdown).write_text(text, encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
