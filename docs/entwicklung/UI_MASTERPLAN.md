# UI-Masterplan: gesamte Oberfläche modernisieren

Auftrag Patrick 11.12.2026 („Großer Entwicklungsplan Gesamte UI/UX-Modernisierung“). Ziel: Bedienung wie eine moderne
professionelle Branchenlösung, nicht nur eine schönere Oberfläche. Aufbauend auf Designsystem „Klar“
(`design.py`, `stil.py`, `bausteine.py`), kein zweites Designsystem. Rechenergebnisse bleiben bitgleich.

Bestandsaufnahme mit echten Fotos, Entwürfen und Inventar (Stand 0.9.694, main ad31fe5):
https://claude.ai/artifact/RYMMoLr78xXi4vCDhRj2XF

Freigabe: Patrick 11.12.2026 17:07 UTC – alle Empfehlungen umsetzen, nachdem jedes Fenster im Inventar ist.

## Drei Seitenmuster

1. **Arbeitsplatz** (Angebot): Kopfband + eine Bereichsleiste mit den Aktionen des Bereichs, Liste mit Kernspalten,
   Detailpanel rechts mit Karten; volle Tabelle bleibt als „Datenansicht“.
2. **Startseite als Arbeitsliste**: „Heute zu tun“ mit nächstem Schritt je Vorgang.
3. **Vorgangsliste mit Detailpanel** (Aufträge, Angebote, Materialanfragen, Versand, Fertigung, Rahmenaufträge,
   Kunden): Statusfilter als Chips, kompakte Liste, Detailpanel mit Status, nächstem Schritt, Verlauf.

## Pakete

| Paket | Inhalt |
|---|---|
| P1 | Prüfwerkzeuge: Fensterregister, Obergrenzen, Rundgang-Matrix, Fotos aller Unterreiter und Menüfenster |
| P2 | Bausteine: Detailpanel, Aufklappbereich, Eingabegruppe, Ergebniskarte, moderne Tabelle, Statusfilter, Leerzustand |
| P3 | Startseite, einheitlicher Seitenkopf, Navigation nach Ablauf, Hauptmenü neu geordnet |
| P4 | Angebot: Kopf und Leisten (a), Positionen mit Detailpanel (b), Kalkulation/Schnittplan/Ausgabe (c) |
| P5 | Vorgangsseiten (Muster 3) |
| P6 | Frachtkosten, Zukaufartikel, Austausch, Auswertung, STEP-Import, Schweißbaugruppen, Editoren, Auslastung |
| P7 | Einstellungen und Material |
| P8 | Dialoge, Meldungen, Kontextmenüs |
| P9 | Bereinigung (feste Farben, Stylesheets, ungenutzte Teile) |
| P10 | Gesamtprüfung und Abschlussbericht |

Nicht in diesem Plan (eigene Threads): Staffeln 2.0, Nachkalkulation 2.0, Rahmengenerator 2.0, PDF-Audit,
Angebotsspalten je Arbeitsplatz.

## Werkzeuge

- `werkzeuge/fenster_inventar.py`: findet jedes Fenster im Quelltext (Kalkulation und Auslastung) mit Erzeugungsstelle
  und auslösendem Knopf/Menütext (`--markdown` für die Liste, `--register-ergaenzen` für neue Fenster).
- `tests/ui_fensterregister.json`: je Fenster Paket und Stand (`offen`, `umgebaut`, `geprüft`, `bleibt`). Zum
  Abschluss steht kein Eintrag mehr auf `offen`. Geprüft von `tests/test_ui_fensterregister.py`.
- `tests/test_ui_obergrenzen.py`: feste Farben, Stylesheets und Meldungsfenster dürfen nur weniger werden.
- `tests/test_layout_rundgang.py` mit `RUNDGANG_MATRIX` und `RUNDGANG_BERICHT`: Prüfung in beliebigen Größen
  (Windows-Skalierung = kleinere logische Fläche, 1920 × 1080 bei 150 % = 1280 × 720).
- `werkzeuge/oberflaeche_bilder.py`: Fotos aller Hauptbereiche, Unterreiter (bis drei Ebenen), Einstellungsseiten und
  mit `--dialoge` jedes Fensters aus dem Menü.
