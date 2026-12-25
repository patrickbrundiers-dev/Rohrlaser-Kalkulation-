# Schreibstellen an `angebote` und `positionen` (Stufe A, 25.12.2026)

Teil von Paket S0 des Plans „Serverbetrieb robuster und besser“ (Patrick 25.12.2026) und Stufe A aus
[KONZEPT_SCHREIBEN_UEBER_SERVERFUNKTIONEN.md](KONZEPT_SCHREIBEN_UEBER_SERVERFUNKTIONEN.md). Nach dem Update-Plan
vom 24.12.2026 (E4) werden die Server-Rechte **nur gemessen**; es wurde nichts umgebaut.

Messung mit `python werkzeuge/schreibstellen.py` (sucht INSERT/UPDATE/DELETE auf die beiden Tabellen, auch mit
Tabellennamen aus Konstanten, und ordnet jede Stelle der Funktion zu). Stand main 0.9.825.

92 Stellen in 11 Dateien.

| Datei | Stellen | INSERT | UPDATE | DELETE | Funktionen |
|---|---|---|---|---|---|
| `datenbank.py` | 63 | 3 | 57 | 3 | `Datenbank._angebot_entfernen`, `Datenbank._anlegen`, `Datenbank._maschine_umbenannt`, `Datenbank._maschinen_anpassen`, `Datenbank.alternative_anlegen`, `Datenbank.alternative_tauschen`, `Datenbank.angebot_aendern`, `Datenbank.angebot_fassung`, `Datenbank.angebot_neu`, `Datenbank.angebot_stand_setzen`, `Datenbank.auftrag_setzen`, `Datenbank.ergebnis_speichern`, `Datenbank.kennzahlen_merken`, `Datenbank.laengenwahl_speichern`, `Datenbank.nachkalkulation_speichern`, `Datenbank.naht_stangen_speichern`, `Datenbank.nesting_speichern`, `Datenbank.palettenschein_speichern`, `Datenbank.position_aendern`, `Datenbank.position_felder`, `Datenbank.position_neu`, `Datenbank.positionen_loeschen`, `Datenbank.positionen_ordnen`, `Datenbank.preisbasis_speichern`, `Datenbank.radien_speichern`, `Datenbank.rohrarten_speichern`, `Datenbank.satz_daten_speichern`, `Datenbank.staffel_beauftragt_merken`, `Datenbank.staffel_einzelangebot_anlegen`, `Datenbank.staffel_kennung_vergeben`, `Datenbank.staffelpreise_speichern`, `Datenbank.stangen_vorgabe_speichern`, `Datenbank.versand_merken`, `Datenbank.versand_setzen`, `Datenbank.vorgang_setzen`, `Datenbank.zeichnungen_entfernen`, `Datenbank.zeitbasis_speichern`, `Datenbank.zusatz_aendern`, `Datenbank.zusatz_aus_angebot`, `Datenbank.zusatz_speichern` |
| `teilen.py` | 13 | 1 | 8 | 4 | `_vorgaenge_lesen`, `angebot_einsetzen`, `ausgeschieden`, `bearbeiter_nachtragen`, `lesen`, `schreiben`, `uebergeben`, `zuruecknehmen` |
| `archiv.py` | 3 | 0 | 1 | 2 | `_archivieren_pg`, `_freigabe_umschreiben`, `_zurueckholen_pg` |
| `server_uebernahme.py` | 3 | 0 | 3 | 0 | `dazunehmen`, `uebernehmen` |
| `aenderungsverlauf.py` | 2 | 0 | 2 | 0 | `zurueckholen` |
| `notbetrieb.py` | 2 | 0 | 2 | 0 | `uebertragen` |
| `nummern.py` | 2 | 0 | 2 | 0 | `endgueltig` |
| `erp_preise.py` | 1 | 0 | 1 | 0 | `angebot_speichern` |
| `fertigung.py` | 1 | 0 | 1 | 0 | `setzen` |
| `server_last.py` | 1 | 0 | 0 | 1 | `_probe_aufraeumen` |
| `server_zusammenarbeit.py` | 1 | 0 | 1 | 0 | `uebergeben` |


## Bewertung

- **Zwei Drittel der Stellen liegen in der Klasse `Datenbank`** (63 von 92, 40 Methoden). Das Programm schreibt also
  fast nur über eine Schicht; ein späterer Umbau auf Serverfunktionen (Stufe B) müsste nicht quer durch das ganze
  Programm, sondern vor allem dort ansetzen.
- **Die meisten Stellen sind einzelne UPDATEs** (57 in `datenbank.py`): je Ergebnis ein eigenes Feld oder JSON
  (`ergebnis_speichern`, `nesting_speichern`, `staffelpreise_speichern` …). Eine Serverfunktion je Methode wären
  rund 40 Funktionen. Günstiger wäre eine allgemeine Funktion „Felder eines Angebots speichern“ (Angebot, Felder,
  Stand) plus eigene Funktionen nur für Anlegen, Löschen und Positionen ordnen.
- **Abgleich und Mehrplatz** (`teilen.py` 13, `notbetrieb.py`, `server_uebernahme.py`, `archiv.py`, `nummern.py`)
  schreiben ganze Angebote zurück. Sie brauchen bei Stufe B eine Funktion „Angebot als Ganzes einsetzen“ mit
  Stand-Prüfung, die es mit dem Konfliktweg des Notbetriebs schon im Programm gibt.
- `server_last.py` räumt nur eigene Probedaten des Lasttests auf.

## Folgerung

Der Umbau ist machbar, aber groß (Stufe B/C im Konzept: mittel bis hoch). Es bleibt bei der Entscheidung vom
24.12.2026: nur messen. Eine Freigabe für Stufe B müsste Patrick eigens geben; Grundlage wäre diese Liste.
