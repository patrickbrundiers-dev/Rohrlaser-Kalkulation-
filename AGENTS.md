# NexTube / Rohrlaser Angebotskalkulation – Regeln für KI-Entwicklung

Gilt für jede KI, die in diesem Repository arbeitet (Claude, GitHub Copilot, Codex und künftige Werkzeuge), und für
Menschen genauso. Copilot liest zusätzlich `.github/copilot-instructions.md`, Claude `CLAUDE.md`; beide verweisen
hierher, diese Datei hat Vorrang.
Inhaber und einzige Freigabestelle: Patrick (`patrickbrundiers-dev`). Sprache in Code, Commits, PRs und Doku: Deutsch.

Diese Datei fasst die Arbeitsregeln zusammen, die bisher nur im Projektgedächtnis standen. Was Patrick in einer
Aufgabe ausdrücklich anders sagt, gilt vor dieser Datei. Hintergrund der Grundentscheidungen:
[docs/entscheidungen/README.md](docs/entscheidungen/README.md). Einrichten, Tests, Release:
[docs/entwicklung/README.md](docs/entwicklung/README.md).

## 1. Ablauf einer Änderung

1. Eigener Zweig je Aufgabe, nie direkt auf `main` schreiben. Präfix je Entwickler:

   | Entwickler | Präfix |
   |---|---|
   | Claude | `claude/…` |
   | GitHub Copilot | `copilot/…` |
   | Codex | `codex/…` |
   | Patrick | `patrick/…` |

   Keinen fremden offenen Zweig ändern oder überschreiben (auch nicht den einer anderen KI), nie force-push auf
   `main` oder auf fremde Zweige. Soll ein fremder PR geändert werden: im PR kommentieren oder eigenen Zweig/PR.
2. Vor dem Ändern die betroffenen Module lesen; vorhandene Funktionen nutzen statt neu bauen.
3. Große oder riskante Vorhaben (Rechenkern, STEP/Geometrie, Nesting, Datenbankschema, Server, Lizenz, Update,
   Installer, großer UI-Umbau) zuerst als Plan vorlegen und auf Patricks Freigabe warten.
4. Änderung klein halten, Tests ergänzen, Bedienungsanleitung anpassen (Abschnitt 4).
5. Pull Request als Entwurf öffnen, Vorlage `.github/PULL_REQUEST_TEMPLATE.md` ausfüllen.
6. Wenn fertig: „Ready for review“. Erst dann laufen die Prüfungen (Entwürfe werden nicht geprüft). Ein PR soll mit
   **einem** Prüflauf auskommen: erst auf „Ready“ stellen, wenn alles fertig und lokal geprüft ist; danach nur noch
   Pushes für Korrekturen (Review-Befunde, roter Check), keine Zwischenstände (C-2026-006 P1: je Lauf rund 46
   Actions-Minuten, im Schnitt waren es 2,8 Läufe je PR).
7. Gemergt wird nur mit grünem Check `tests` (auf `main` per Ruleset erzwungen). Merge-Freigabe siehe Abschnitt 6.
8. Online geht eine Version erst über das Sammel-Release mit Testkanal und Patricks Freigabe (Abschnitt 7).

Parallele Arbeit: Mehrere KI-Sitzungen arbeiten gleichzeitig. Keine fremde, noch offene Arbeit überschreiben.
Droht ein Konflikt mit einem offenen PR (gleiche Dateien), erst dessen Merge abwarten. Merge-Konflikte mit `main`
selbst lösen (`main` hineinmergen), nie fremde Zweige umschreiben oder force-pushen.

## 2. Versionen und Schema

- Programmversion: `programm/rohrlaser/__init__.py` `VERSION = "0.9.x"`. Jede PR, die das Programm ändert,
  zählt hoch: **direkt vor dem Merge `main` holen, dann main + 1** (nie ein Rückschritt, nie dieselbe Nummer
  zweimal). Neue Version oben in `programm/rohrlaser/neuerungen.py` eintragen (`tests/test_anleitung.py` prüft das).
- Reine Doku- oder Workflow-Änderungen brauchen keine neue Version.
- Datenbankschema: `SCHEMA_VERSION` in `programm/rohrlaser/datenbank.py` genauso eindeutig hochzählen; Hebung in
  `datenbank.py`, vorhandene Daten bleiben erhalten. `SCHEMA` in `zugang_daten.py` **nicht** mitzählen: es ist die
  feste Schema-Version, ab der die Zugangsdaten-Migration einmal läuft (`datenbank.py`:
  `if version < zugang_daten.SCHEMA`); hochgezählt liefe sie erneut (C-2026-008, C8-11).
- 1.0.0 wird ein bewusster Meilenstein, nicht automatisch erreicht (Entscheidung E-03).

## 3. Tests und Prüfungen

- Alle Tests: `python werkzeuge/mit_pg.py -- python tests/alle.py` (nicht als root, `initdb` verweigert root;
  im Cloud-Container `runuser -u nobody -- env HOME=/tmp QT_QPA_PLATFORM=offscreen python3 …`).
- Einzelne Tests: `tests/alle.py --nur MUSTER` oder die Datei direkt starten.
- Jede neue Testdatei `tests/test_*.py` muss in `tests/alle.py` stehen (`TESTS`, `LANGSAM` oder `EIGEN`),
  sonst wird der Lauf rot.
- Lint: `ruff check programm tests werkzeuge anleitung` (Version fest in `requirements-dev.txt`).
- Im Pflichtlauf prüfen `tests/test_keine_geheimnisse.py` (keine Schlüssel, Tokens, Lizenzdateien) und
  `tests/test_ki_regeln.py` (Regeldateien, keine KI-API in Workflows, Actions auf Commit-SHA gepinnt).
- Nach einem roten Lauf nur die roten Tests wiederholen, bis sie grün sind.
- Nie behaupten, ein Test sei grün, der nicht gelaufen ist. Übersprungene und nicht ausgeführte Tests nennen.
- Referenzwerte (Kalkulation, STEP-Messung, Abnahme) nur mit fachlicher Begründung ändern, nie damit ein Fehler grün wird.
- Solldateien der Referenzsätze tragen einen Versionsstempel (`tests/daten/referenz_stempel.json`, Test
  `test_referenz_stempel.py`): nach einer begründeten Änderung `python tests/test_referenz_stempel.py --neu "Grund"`.
  Toleranzen (Konstanten mit TOL/TOLERANZ/FUZZY/EPS im Namen) stehen im erzeugten Register
  `docs/calculation/TOLERANZEN.md`; wer eine ändert oder anlegt, schreibt es neu (`python werkzeuge/toleranzregister.py
  --schreiben`) und kommentiert Einheit und Bedeutung an der Konstante (Desktop Next Generation M1, 25.12.2026).
- Laufzeit zählt: Optimierungen müssen bitgleiche Ergebnisse liefern, sonst Patrick fragen.
- Zeitgrenzen in Tests immer über `zeitgrenzen.unter(dauer, grenze)` prüfen, nie nackt `assert dauer < 30`: unter
  coverage (wöchentlicher Lauf) gelten sie nicht, sonst wird der Lauf ohne echten Rückschritt rot
  (`tests/test_zeitgrenzen_regel.py`, Lückenplan 17.12.2026). Qt-Tests, die mit `os._exit` enden, rufen stattdessen
  `qt_beenden.beenden()` auf (speichert vorher die coverage-Daten).
- Keine neuen verschluckten Ausnahmen (`except Exception: pass`, `suppress(Exception)`): bewusst abgefangene Fehler
  mindestens mit `protokoll.warnung(...)` festhalten. `tests/test_ausnahmen_zaehler.py` zählt beide Muster; sinkt die
  Zahl, die Grenze im selben PR senken (C-2026-008, C8-10).

- Oberfläche (UI-Masterplan, Patrick 11.12.2026): Jedes Fenster (Dialogklasse, direkt erzeugter Dialog, Menü) steht
  in `tests/ui_fensterregister.json` mit Paket und Stand; ein neues Fenster ohne Eintrag macht den Lauf rot
  (`python werkzeuge/fenster_inventar.py --register-ergaenzen`). Feste Farben, eigene Stylesheets und
  QMessageBox-Aufrufe dürfen nicht mehr werden (`tests/test_ui_obergrenzen.py`): Bausteine aus `bausteine.py`
  und Werte aus `design.py` benutzen. Plan: [docs/entwicklung/UI_MASTERPLAN.md](docs/entwicklung/UI_MASTERPLAN.md).

## 4. Doku-Pflichten

- Jede Programmänderung passt die Bedienungsanleitung an (`anleitung/erzeuge_anleitung.py`), sonst eine
  Commit-Zeile `Anleitung: unverändert, weil …` (`tests/pruefe_anleitung_geaendert.py`). Die PDF nie einchecken.
- Änderungen an Server-Teilen passen das IT-Handbuch an (`anleitung/erzeuge_it_handbuch.py`) oder begründen
  mit `IT-Handbuch: unverändert, weil …`.
- Sichtbare Änderungen bekommen Vorher-Nachher-Bilder (Vergleichsseite), bevor sie als fertig gelten.
- Offene Punkte des ganzen Programms stehen im [Lückenregister](docs/system-audit/LUECKENREGISTER.md): wer eine
  Lücke schließt oder findet, trägt das im selben PR dort ein (Patrick 17.12.2026, Lückenplan).

## 5. Fachliche Grundregeln (nie ohne Patrick ändern)

- Konturen müssen **immer zu 100 % mit der STEP** übereinstimmen (Lage und Form). Bauteile im Export nie verschieben.
- Rohre mit Gravuren immer als Rohr erkennen, nie automatisch als Frästeil.
- Halfenschienen (Ankerschienen, C mit dicken schrägen Lippen) als Halfenschiene erkennen, nie als Rechteckrohr
  (Patrick 03.12.2026, `normprofile.halfenschiene`).
- STEP mit mehreren Teilen nie automatisch als Satz.
- Stecknasen nie in die Außenwand; Rohre mit Konturen, Gehrung oder Nahtvorgabe nie drehen.
- Schnitt: zwei benachbarte gerade Enden teilen einen Schnitt; Gehrungen mit Teileabstand.
- Kein Restelager: Verschnitt nur melden.
- Sicher erkannte Normteile (bekannte Norm oder eindeutige Lagerbezeichnung im Bauteilnamen) werden im STEP-Import nicht
  gemessen: nur Art, Hüllmaße, Volumen und 3D-Ansicht (Patrick 01.12.2026).
- Packen: nie Rohr in Rohr (nur U in U, Winkel ineinander).
- Packen: Teile länger als die Europalette bleiben mit Überstand darauf, aber immer mit deutlichem Hinweis „Überlänge, Langgut prüfen“ (Patrick 03.12.2026, D-1). Packung von Hand nur als Packplan (geprüft, kein Teil geht verloren), nie als Rezept.
- Gewinde, Senken, Flowdrill, Bohren nur in €/Stück. Kein Gewinn auf Zukauf und Bleche, nur Aufschlag.
- Abfall zerschneiden: jeder Trennschnitt und jeder Mikrosteg hat einen eigenen Einstich, der gezählt und eingerechnet
  wird; die Kontur behält ihren eigenen Einstich. Langer Schlitz bis zum Ende: Trennschnitt in der Mitte und an der
  Außenkante. Schneidfolge: so wenig Drehungen wie nötig, innerhalb der bestehenden Regeln (Patrick 30.11.2026).
- Staffeln nur anlegen, wenn sie in Anfrage oder Formular sicher erkannt sind; unsichere nur als Hinweis.
- Kundennummer bei Neukunden immer von Hand.
- Materialanfrage Rohr nie mit Dateien, ohne Staffel-Stückzahlen, ohne 6.000-mm-Angabe, ohne Gewicht, nie mit
  der Artikelnummer des Kundenartikels (nur EK-Artikelnummer aus dem ERP-Import). Genau eine Anrede; keine
  Grußformel, wenn Outlook seine Signatur setzt.
- Schritte aus einem Editor gelten in allen Editoren (Rohr, Blech, Baugruppe, Satz in 3D).
- Suchen ohne Groß-/Kleinschreibung (`suchtext()`).
- Im Programm heißt das ERP-System allgemein **„ERP“**, nie fest „PPEASE“: Anzeigetexte über `erp.t()`/`erp_t()`
  (Einstellung `erp_name`, z. B. PPEASE); interne Namen `ppease_*` bleiben (Patrick 30.11.2026).
- PostgreSQL ist die einzige Datenbank für Hauptdaten (je PC eingebettet oder zentraler Server);
  SQLite nur als Austausch- und Sicherungsformat. **Ausnahme Rohrlaser Auslastung** (Patrick 03.12.2026, Systemaudit
  SYS-019): sie bleibt bei ihrem eigenen Datenspeicher, SQLite als Standard (auch im gemeinsamen Ordner für mehrere
  Plätze), wahlweise eingebettetes PostgreSQL je PC. Liste aller SQLite-Stellen:
  [docs/datenbank/sqlite-verwendung.md](docs/datenbank/sqlite-verwendung.md).
- KI-Funktionen im Programm: **nie ins Internet**, alles lokal (keine Cloud-APIs, Modelle nur per Datei/Netzwerkordner).
- Das Programm (Kalkulation, Server, Server-Dienst, Auslastung) **kommuniziert nie mit dem Internet und baut keine
  Verbindung nach außen auf** (Patrick 01.12.2026): nur dieser PC und das Firmennetz. `netzschutz.aktivieren()` sperrt
  Python-Sockets zu öffentlichen Zielen; keine neuen Internet-Codepfade (kein urllib/requests/Browser-Link nach außen).
- Notbetrieb im Serverbetrieb (Patrick 02.12.2026): bei Server-/Netzausfall arbeitet der Platz mit einem lokalen
  Spiegel im eingebetteten PostgreSQL (`notbetrieb.py`), Offline-Anmeldung **14 Tage**; Rückübertragung nie still
  überschreibend (Konflikt mit beiden Fassungen). Kein Start-Rückfall auf die alte lokale Datenbank.
- Wird ein eigenes Modul in `programm/rohrlaser` oder `programm/step_messung` gelöscht, seinen Namen in
  `update.FRUEHERE_MODULE` eintragen: sonst gilt eine liegengebliebene alte Datei als fremd und das Programm startet
  im Lesemodus (Supportpaket 02.12.2026, `update_netz`).
- **Eine Auslastung, ein Kern** (E-14, Patrick 03.12.2026): Die Rohrlaser Auslastung ist in Kalkulation und
  eigenständiger `Rohrlaser-Auslastung.exe` derselbe Kern `programm/rl_auslastung`. Fachliche Änderungen nur dort,
  nie eine zweite Auslastungslogik in `rohrlaser`; die Kalkulation importiert den Kern nur über ihren einen Einstieg
  (`tests/test_auslastung_kern.py`). Jede Änderung am Kern zählt `rl_auslastung.VERSION` hoch; beide Programme
  kommen aus demselben Commit (Versionsmanifest).
- **Der Server rechnet nie** (Patrick 02.12.2026, #767): STEP/IGES-Messung, Geometrie, Abwicklung, Vorschauen und
  Kalkulation nur am Arbeitsplatz. Der Server-Dienst (`server_auftraege`) kennt nur Infrastruktur-Aufträge
  (`uebernahme`, `server_update`, CHECK in der DB); Server-Setup/-Update ohne `STEP-Import/`. Keine Rechenaufträge,
  keine STEP-Caches am Server wieder einführen.
- **Desktop Next Generation** (Patrick 25.12.2026, E-15 bis E-17): Das Programm bleibt Windows-EXE mit Python, Qt und
  OpenCascade. Neuer Code nach Schichten im Paket `programm/nextube/` (Zuordnung
  `docs/architecture/MODULE_ARCHITECTURE.md`); alte Module wandern einzeln mit Weiterleitung, kein Massenumzug.
  Regeln (Test `test_architektur_nextube.py`): Paketköpfe `__init__.py` nur Beschreibungstext; Abhängigkeit nur nach
  unten, Qt nur in `nextube.oberflaeche`, kein OCP, kein Import aus `rohrlaser`; ein umgezogenes Modul bleibt als
  Weiterleitung (nur `from nextube.… import …` + `__all__`) stehen und kommt in `WEITERLEITUNGEN` des Tests.
  Rechte im Serverbetrieb in der PostgreSQL erzwingen, nicht nur im Programm. Neue Mehrplatz-/Offlinefunktionen nur
  im Serverbetrieb; der Ordnerabgleich bekommt nur Fehlerbehebungen. Meilensteine: `docs/project/MILESTONES.md`;
  Codex prüft jeden Meilenstein (`docs/entwicklung/KI_AUFTRAEGE/CODEX/`).
- **Ausgeschaltete Module sind unsichtbar** (Patrick 03.12.2026, A-2026-004 Ergänzung A): ist eine Funktion bzw. ein
  Modul aus (Einstellung oder Lizenz), erscheint es nirgends: kein Reiter, Seitenleisten-Eintrag, Menüpunkt, Knopf,
  Befehlssuche-Treffer, Kachel, Kontextmenü, Einstellungsseite; „ausgegraut“ oder eine Meldung „ausgeschaltet“ genügt
  nicht. Eine Quelle: `funktionen.an()`; jeder neue Einstieg trägt seine Funktion. Direkte Aufrufe prüfen ebenfalls,
  Rechte gelten zusätzlich, Daten bleiben. Prüfwerkzeug: `werkzeuge/modul_rundgang.py`.
- Updates (Desktop, Server, Auslastung) **nur aus signierten `.rlupdate`-Dateien** (lokal, USB oder Firmennetz-Ordner);
  keine Suche im Internet, kein GitHub-Download, keine Online-Lizenzprüfung, keine Option „Signatur ignorieren“.

## 6. Rechte der KI

Erlaubt (alle KI): Repository lesen, planen, auf eigenen Zweigen ändern, Tests schreiben und laufen lassen, Doku
aktualisieren, PRs öffnen, Fehler ehrlich melden.

| Recht | Claude | Copilot | Codex |
|---|---|---|---|
| Freigegebene Entwicklungsaufträge umsetzen, eigene PRs öffnen | ja | ja | ja |
| Tests, Benchmarks, Prüfberichte erstellen | ja | ja | ja |
| Unabhängiges Code-Review fremder PRs (nur kommentieren) | ja | ja | ja |
| Review-Befunde am eigenen PR bearbeiten | ja | ja | ja |
| Hochrisiko-Bereiche (Abschnitt 1, Punkt 3) ändern | nur nach Plan + Freigabe | nur nach Plan + Freigabe | nur nach Plan + Freigabe |
| PR mergen | siehe „Merge“ unten | nein | nein |
| Release, Environment `produktiv`, Rulesets, Rechte | nein | nein | nein |

Zusammenarbeit von Claude und Copilot (Rollen, Labels, Auftrags- und Prüfablauf):
[docs/entwicklung/PROZESSE/KI_ZUSAMMENARBEIT.md](docs/entwicklung/PROZESSE/KI_ZUSAMMENARBEIT.md). Ein KI-Review
ersetzt nie Patricks Freigabe. Die Zusammenarbeit läuft nur über GitHub (Issues, PRs, Markdown-Dateien) und die
vorhandenen Zugänge: keine zusätzlichen KI-API-Aufrufe, keine KI-Aufrufe in GitHub Actions, keine KI-Server.

Nicht erlaubt:

- direkt auf `main` schreiben, Rulesets oder Schutzregeln ändern oder umgehen, force-push auf `main`;
- Releases oder die Freigabe im Environment `produktiv` auslösen (das macht nur Patrick);
- Produktivdaten oder Produktivdatenbanken für Tests nutzen;
- Schlüssel, Passwörter, Tokens, Lizenzen, `.pem`/`.lizenz`-Dateien einchecken oder in Prompts geben;
- bestehende Funktionen ohne nachvollziehbaren Grund entfernen.

Merge (Entscheidung E-13, gilt ab dem Merge dieser Regel): **Gemergt wird nur nach ausdrücklicher Freigabe durch
Patrick** für genau diesen PR (Wort „Merge“/„freigegeben“ im Projekt-Thread, am PR oder Patrick mergt selbst).
Voraussetzung: `tests` grün, kein Konflikt, Review-Befunde erledigt oder begründet. Mit Freigabe mergt Claude den PR
selbst (Versionsregel Abschnitt 2). **Copilot und Codex mergen nie**, auch nicht mit grünem `tests`. Die bisherige
Dauerfreigabe (E-01) ist damit ersetzt; eine neue Dauerfreigabe gilt nur, wenn Patrick sie ausdrücklich erteilt
und sie hier eingetragen ist. Freigabeverfahren: [docs/entwicklung/PROZESSE/FREIGABEVERFAHREN.md](docs/entwicklung/PROZESSE/FREIGABEVERFAHREN.md).

## 7. Release

- Windows-Build nur als Sammel-Release von Hand (Actions → Paket → Run workflow, Zweig `main`).
- Ablauf (Entscheidung E-04, `paket.yml`): Job `windows` baut, prüft und legt den Stand in den Testkanal
  `update-test` (eigene signierte Dateiliste, Pakete bytegleich) → Patrick prüft am Staging-PC → Freigabe im
  Environment `produktiv` (Actions → Lauf → Review deployments) → Job `produktiv` veröffentlicht genau diese Dateien:
  Release `aktuell`, fester Release-Tag `v0.9.x` (nie überschrieben), Update-Datei `.rlupdate` und Update-Dateien
  `update-dateien`, Download. Die Programme laden selbst nichts herunter (nur `.rlupdate` aus Datei/Firmennetz).
- Zweiter Freigabeweg (C-2026-006 P2, nötig sobald das Repository privat ist, weil es dort mit Free/Pro/Team keine
  Required reviewers gibt): Patrick startet Actions → Paket → Run workflow (Zweig `main`) mit `freigabe_lauf` = ID
  des geprüften Sammel-Release-Laufs; dieser Lauf baut nichts und veröffentlicht genau dessen `Freigabe-Paket`. Der
  Start durch Patrick ist die Freigabe, ein anderes Konto wird abgewiesen. Privat läuft der automatische Weg nach
  dem Job `windows` nicht mehr. Für die Auslastung gilt dasselbe in `auslastung.yml`.
- Eigener Test-Runner (C-2026-006 P4): nur im privaten Repository und nur für Jobs ohne Secrets (`teil`, `pruefen`,
  `postgres`, `abdeckung`), umgeschaltet über die Variable `CI_RUNNER`; Anleitung
  [docs/entwicklung/PROZESSE/RUNNER_ANLEITUNG.md](docs/entwicklung/PROZESSE/RUNNER_ANLEITUNG.md). KI-Sitzungen legen
  keinen Runner an, setzen keine Variable und ändern weder Tarif noch Sichtbarkeit
  ([Checkliste für Patrick](docs/entwicklung/PROZESSE/PRIVAT_STELLEN_CHECKLISTE.md)).
- KI-Sitzungen starten kein Sammel-Release, keinen Veröffentlichen-Lauf und geben `produktiv` nie frei; das macht nur
  Patrick.
- Ein Sammel-Update nur mit grünem Geometrie-Katalog (Patrick 16.12.2026, K4): `tests/test_katalog_wache.py` läuft in
  `LANGSAM` (beim Sammel-Release) und hält das Release an, wenn der Katalog unerwartet abweicht, ein Eintrag schlechter
  steht als `tests/daten/katalog_wache_basis.json` oder die Rundreise Editor → STEP → Messung einen Befund hat.
  Verbesserungen erst nach Prüfung mit `python tests/test_katalog_wache.py --basis` in den festen Stand übernehmen.
- Ein bereits vorhandener Tag `v0.9.x` bleibt unverändert (Warnung im Lauf): vor dem Release die Version hochzählen.
- Veröffentlichte Tags und Dateien nie stillschweigend ersetzen.

## 8. Pull Request

Jeder PR nennt: Ziel, Ausgangslage, Umsetzung, betroffene Module, Tests mit echtem Ergebnis, Laufzeit,
Risiko, Rückweg, Entwickler, Issue (falls vorhanden) und den Stand des KI-Reviews. Die Vorlage liegt in
`.github/PULL_REQUEST_TEMPLATE.md`. Befunde in Reviews immer mit Fundstelle (Datei:Zeile) oder reproduzierbarem Test;
Vermutungen als Vermutung kennzeichnen.
