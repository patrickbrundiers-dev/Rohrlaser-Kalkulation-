"""Eine Regeltabelle für Loch- und Steggrenzen (Algorithmus 2.0, Paket 5, Entscheidung E-4 vom 11.12.2026).

Bisher standen dieselben Grenzen an drei Stellen mit eigenen Zahlen (Audit AA-04):
  fertigbarkeit.py   Maschinengrenze Loch/Steg 0,7 × Wand (je Maschine fb_loch_faktor / fb_steg_faktor)
  rechnen.py         Kontur unter 0,7 × Wand prüfen bzw. bohren (KONTUR_MIN_WAND, auch bohrbild.py)
  dfm.py             Fertigungsprüfung Bohrung unter 1,0 × Wand und Steg unter 1,5 × Wand (Tabelle pruefregeln)

Jetzt gilt eine Tabelle mit zwei Stufen:
  unter der Maschinengrenze (Vorgabe 0,7 × Wand, je Maschine einstellbar)  -> Stufe der Regel (Vorgabe WARNUNG)
  zwischen Maschinengrenze und Hinweisgrenze (1,0 bzw. 1,5 × Wand)        -> HINWEIS (geht, aber knapp)
Die Hinweisgrenze bleibt der Grenzwert der Tabelle pruefregeln, die Maschinengrenze kommt aus der Maschinenzeile.
Maschinengrenze 0 = aus: dann ist alles unter der Hinweisgrenze nur ein Hinweis.
Bleche rechnen unverändert (keine Maschinengrenze für Blech)."""

LOCH_MIN = 0.7          # × Wand: kleinstes Loch bzw. schmalster Schlitz, den die Maschine sauber schneidet
STEG_MIN = 0.7          # × Wand: schmalster Steg zwischen zwei Konturen bzw. zum geraden Rohrende
LOCH_HINWEIS = 1.0      # × Wand: darunter Hinweis „knapp“ (Vorgabe der Regel „Bohrung zu klein“)
STEG_HINWEIS = 1.5      # × Wand: darunter Hinweis „knapp“ (Vorgabe der Regel „Steg zu schmal“)

# (ID, Größe, Maschinengrenze, Hinweisgrenze, Quelle der Maschinengrenze, Quelle der Hinweisgrenze)
TABELLE = (
    ("LOCH", "Bohrung/Senkung Ø bzw. Schlitzbreite", LOCH_MIN, LOCH_HINWEIS,
     "Maschine fb_loch_faktor (leer = 0,7)", "pruefregeln „Bohrung zu klein“"),
    ("STEG", "Steg zwischen zwei Konturen", STEG_MIN, STEG_HINWEIS,
     "Maschine fb_steg_faktor (leer = 0,7)", "pruefregeln „Steg zu schmal“"),
)


def maschinengrenzen(maschine):
    """(Loch, Steg) als Faktor × Wand aus der Maschinenzeile; leer = Vorgabe, 0 = aus."""
    from . import fertigbarkeit
    g = fertigbarkeit.grenzen(maschine)
    return float(g["loch"]), float(g["steg"])


def stufe(wert, wand, maschine_faktor, regel_stufe, hinweis):
    """Stufe eines Werts, der schon unter der Hinweisgrenze liegt: unter Maschinengrenze die Regelstufe, sonst
    hinweis. Ohne Wand oder mit Maschinengrenze 0 gilt nur der Hinweis."""
    if wand and maschine_faktor and wert < maschine_faktor * wand - 1e-9:
        return regel_stufe
    return hinweis
