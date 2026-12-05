# ANALYSEBERICHT A-2026-009: GitHub-Sicherheit, Repository-Sichtbarkeit und Actions-Betriebsmodell

| Feld | Inhalt |
|---|---|
| Auftragsnummer | A-2026-009 (Auftrag Patrick 04.12.2026, Datei „C-2026-002_GitHub_Sicherheit_und_Actions_Betriebsmodell.md“) |
| Nummernwahl | Die Auftragsdatei heißt C-2026-002, diese Nummer ist aber schon für „STEP-Import härten“ vergeben. Bericht unter der im Auftrag vorgesehenen Nummer **A-2026-009** (frei, auf `main` und allen 312 Zweigen geprüft). Der Umsetzungsplan heißt **C-2026-006**, weil C-2026-003 (Anfrageverwaltung), C-2026-004 (Fracht, PR #821) und C-2026-005 (Staffeln, PR #820) vergeben sind. |
| Bereich / Risikostufe | GitHub-Einstellungen, Actions, Release-Kette / **hoch** (Sicherheits- und Kostenentscheidung) |
| Analysiert von / am | Claude / 04.12.2026 13:40 UTC bis 05.12.2026 17:00 UTC |
| Stand des Codes | `main` `d4ad1d6a` (Merge #819), Version **0.9.652** (Laufdaten bis `fc59a322`, 0.9.647, 04.12.2026 13:30 UTC) |

**Nur Analyse.** Nichts an Sichtbarkeit, Name, Secrets, Environments, Rulesets, Workflows, Abrechnung oder Runnern
geändert. Neu sind nur dieser Bericht, [A-2026-009_actions_laufdaten.csv](A-2026-009_actions_laufdaten.csv),
[A-2026-009_auswertung.py](A-2026-009_auswertung.py), [A-2026-009_audit_abgleich.md](A-2026-009_audit_abgleich.md) und
der freigabepflichtige Plan [C-2026-006](../../KI_AUFTRAEGE/CLAUDE/C-2026-006_github_sicherheit_actions_umsetzung.md).

## 0. Ergebnis in Kürze

1. **Öffentlich heißt heute: der gesamte Quellcode samt Lizenzprüfung, Sicherheitsarchitektur, Server-Einrichtung,
   822 PR-Beschreibungen, alle Actions-Protokolle und 44,7 GB Build-Artefakte sind für jeden lesbar** (Artefakte für
   jeden angemeldeten GitHub-Nutzer). Echte Schlüssel, Tokens oder Kundendaten wurden in der gesamten Historie **nicht**
   gefunden.
2. **Ein neutraler Name schützt nichts** (GitHub leitet alte Adressen weiter, Klone und Caches bleiben). Echte
   Vertraulichkeit gibt es nur mit `Private`.
3. **Actions-Verbrauch ist hoch:** in den letzten 30 Tagen **63.904 Linux- und 3.198 Windows-Minuten** (1.129
   PR-Läufe für 409 gemergte PRs). Privat und unverändert wären das **rund 445 USD im Monat**; enthalten sind je nach
   Tarif nur 12 USD (Free) bzw. 18 USD (Pro). **Ohne Zahlungsmittel wäre das Guthaben nach etwa einem Tag
   verbraucht, danach läuft kein Pflicht-Check `tests` mehr und kein PR lässt sich mergen.**
4. **Zwei harte Stolpersteine beim Privatstellen (belegt in der GitHub-Doku):** Mit Free oder Pro gibt es in privaten
   Repositories **keine „Required reviewers“ am Environment `produktiv`** – der Job `produktiv` würde dann ohne
   Patricks Freigabe veröffentlichen. Mit Free gibt es privat **keine Rulesets** – „main schützen“ fiele weg.
5. **Empfehlung: Variante C, in Schritten.** Erst Actions sparen und die Release-Freigabe unabhängig vom
   Environment machen (Plan C-2026-006, Pakete 1–2, Repo bleibt dabei öffentlich), dann einen isolierten
   selbst gehosteten Linux-Runner für die Tests einrichten, Windows-Bau und Signatur bleiben auf GitHub-Runnern,
   dann privat stellen (GitHub Pro nötig). Erwartete Kosten danach **rund 15 USD im Monat**, also im Pro-Guthaben.
   Will Patrick keinen Rechner betreiben: Variante B mit Optimierung, **rund 200 USD im Monat**.

## 1. Prüfstand (Abschnitt 3 des Auftrags)

| Punkt | Befund | Beleg |
|---|---|---|
| Prüfzeit | 04.12.2026 13:40 UTC bis 05.12.2026 17:00 UTC | – |
| `main` / Version | `d4ad1d6a3d83` (05.12.2026 17:00 MEZ), 0.9.652; Laufdaten bis 0.9.647 | `git rev-parse origin/main`, `programm/rohrlaser/__init__.py` |
| Sichtbarkeit | **public**, 0 Forks, 0 Sterne, Thema `kalkulation`, Beschreibung „Rohrlaser Kalkulation“ | `GET repos/…` |
| Aktivierte Flächen | Issues an (0 Issues), Projects an, Wiki aus, Pages aus, Discussions aus | `GET repos/…` |
| Secret Scanning | an, Push Protection an; Gültigkeitsprüfung und Nicht-Anbieter-Muster aus; Dependabot-Sicherheitsupdates und -Warnungen aus | `security_and_analysis`; `dependabot/alerts` → „disabled“ |
| Tarif / Abrechnungskonto | **nicht einsehbar** (API `user.plan` leer, Billing-Endpunkte für diese Sitzung gesperrt). Patrick prüft unter github.com → Settings → Billing and plans → Plans and usage | – |
| Usage-Bericht | **nicht einsehbar**; stattdessen alle Läufe und Jobs einzeln ausgewertet (Abschnitt 5) | – |
| Actions-Einstellungen | **nicht einsehbar** (`actions/permissions` und `cache/usage` vom Proxy gesperrt). Patrick: Settings → Actions → General | – |
| Ruleset | „main schützen“ aktiv, Ziel Standardzweig: PR Pflicht (0 Reviews, Diskussionen auflösen), Pflicht-Check `tests` (GitHub Actions, nicht strict), kein Löschen, kein Force-Push, Bypass leer | `GET rulesets/25799841` |
| Environments | **nicht einsehbar** per API; laut Projektgedächtnis und `paket.yml`: `produktiv` mit Reviewer Patrick, nur `main` | `paket.yml` Z. 774–779 |
| Secrets (nur Namen) | `SIGNATUR_PFX`, `SIGNATUR_PFX_PASSWORT`, `UPDATE_SIGNATUR`, `UPDATES_TOKEN` (aus den Workflows) | `grep secrets. .github/workflows` |
| Registrierte Workflows | aktiv: Paket, Pruefung, Fenster Windows, Auslastung; ohne Datei noch gelistet: Planung, PFX-Kennwort prüfen; dynamisch: Copilot cloud agent, Copilot code review, Dependabot Updates | `GET actions/workflows` |
| Selbst gehostete Runner | keine im Einsatz: alle 11.939 Jobs seit 17.10. liefen auf GitHub-Runnern (`ubuntu-24.04`, `windows-latest`); die frühere Variable `RUNNER=pc` wird von `paket.yml` nicht mehr gelesen | Joblabels |

Offene PRs (05.12.2026 Start der Prüfung; seither #818 gemergt):

| PR | Titel (gekürzt) | Quelle → Ziel | Status | Letzte Aktivität |
|---|---|---|---|---|
| #818 | A-2026-006 P2–P5 Anfrageerkennung | `claude/project-thread-j1pmwt` → main | bereit, inzwischen gemergt | 04.12. 13:21 |
| #799 | Systemaudit A-2026-008 (nur Doku) | `claude/project-thread-k6jtve` → main | Entwurf | 03.12. 20:45 |
| #777 | Actions: Bump actions group (7 Updates) | `dependabot/github_actions/…` → main | bereit | 04.12. 08:09 |
| #773 | Q2 zu A-2026-001/C-2026-001 | `copilot/anfrageverwaltung-analyse-q2` → main | Entwurf | 03.12. 05:15 |
| #772 | A-2026-001 Tiefenanalyse Anfrageverwaltung | `copilot/anfrageverwaltung-analyse` → main | Entwurf | 03.12. 04:57 |
| #751 | Sicherheitsaudit Desktop/Server offline | `codex/netzwerk-sicherheits-audit` → main | Entwurf | 01.12. 15:59 |

Keiner dieser PRs ändert Workflows außer #777 (nur gepinnte Action-Versionen). Ein Privatstellen berührt keinen davon.

## 2. Öffentlich sichtbare Inhalte (Abschnitt 4.1)

| Fläche | Sichtbar für | Fundort | Mögliche Auswirkung | Empfehlung |
|---|---|---|---|---|
| Quellcode, 4.292 Commits, 312 Zweige, 822 PR-Refs | alle | `github.com/…/Rohrlaser-Kalkulation-` | vollständige Logik inkl. Kalkulation, Lizenzprüfung (`lizenz.py`, `echtheit.py`), Netzschutz, Server-Rechte, Update-Signaturprüfung; Cython-Übersetzung der Auslieferung wird damit wirkungslos | privat stellen (Variante B/C) |
| PR-Texte, Reviews, Kommentare (822 PRs) | alle | Pull requests | Arbeitsweise, Supportfälle, interne Abläufe (PPEASE, Outlook, ERP), Versionsplanung | mit privat erledigt |
| Actions-Läufe und Protokolle (3.886 Läufe) | alle | Actions | Testausgaben, Pfade, Laufzeiten; keine Secret-Werte (GitHub maskiert) | mit privat erledigt |
| Artefakte, 6.671 Stück, **44,7 GB** aktiv | jeder angemeldete GitHub-Nutzer | Actions → Lauf → Artifacts | `Freigabe-Paket` (21,2 GB: fertige, signierte Windows-Programme), `Bedienungsanleitung` (23,2 GB), `Lizenz-Werkzeug` (0,18 GB, bis 29.12.; ohne privaten Schlüssel nicht nutzbar, aber zerlegbar) | Retention kürzen (C-2026-006 P1), privat |
| Releases in diesem Repo (`aktuell`, `v0.9.571`…`v0.9.638`) | alle | Releases | Setup.exe, ZIP, Server-Setup, Anleitungen, Release-Zusammenfassung; das Programm lädt hier nichts (seit 01.12. keine GitHub-Adresse im Programmcode, `grep` ohne Treffer) | unkritisch für den Betrieb; nach privat nur für Patrick sichtbar |
| Workflows, Build-/Installer-Skripte | alle | `.github/workflows`, `programm/*.spec`, `werkzeuge/*.ps1`, `*.iss` | Aufbau der Release-Kette, Namen der Secrets und des Update-Repos | privat; Secrets selbst bleiben geschützt |
| Architektur-/IT-Doku | alle | `docs/`, `anleitung/erzeuge_it_handbuch.py` | Server-Ports, Rollenmodell, Notbetrieb; nur Beispiel-Adressen (s. 3) | privat |
| Testdaten | alle | `tests/step*` (189 STEP, alle synthetisch aus Open CASCADE), `tests/rp/*.mac` (6 MegaCAD-Profildateien), `tests/dxf` | gering; Profildateien sind Fremdformate ohne Kundenbezug | belassen |
| README, Beschreibung, Topics, Badges | alle | Repo-Startseite | keine Badges, keine externen Links | – |
| Wiki, Pages, Discussions | – | aus | – | – |
| Zugriffsstatistik (14 Tage) | nur Besitzer | Insights → Traffic | 296 Aufrufe von 16 verschiedenen Besuchern; 21.721 Klone von 1.632 Quellen (überwiegend CI-Checkouts und KI-Sitzungen, nicht trennbar) | Hinweis: ob Fremde Kopien haben, ist **nicht feststellbar** |

## 3. Geheimnisse und interne Informationen (Abschnitt 4.2)

Geprüft wurden **alle Blobs aller 4.292 Commits** (inkl. gelöschter Zweige, solange als PR-Ref erreichbar) mit
festen Mustern; Werte wurden nicht in den Bericht übernommen. GitHub Secret Scanning ist an, seine Treffer sind über
diese Sitzung nicht lesbar (Patrick: Security → Secret scanning).

| Muster | Treffer | Bewertung |
|---|---|---|
| Private Schlüssel (PEM/OpenSSH) | 1 Datei, nur Historie (`tests/test_release_pruefen.py`, 24.10.) | Testtext für die Release-Prüfung (Kopfzeile ohne Schlüsselmaterial), seit `92e4cd41` nicht mehr als ein Wort im Repo. **Kein Geheimnis.** |
| Zertifikate, `.pfx/.p12/.pem/.key`-Dateien | 0 | – |
| GitHub-, AWS-, Slack-, OpenAI-/Anthropic-Tokens | 0 | – |
| Passwort-Literale | 17 Dateien, 30 Werte | Testpasswörter in Tests und ein Platzhalter im Workflow; keine echten Zugangsdaten erkennbar |
| Private IP-Adressen | 19 Dateien | Beispiel- und Testadressen (Netzschutz, Server-Assistent, Anleitung) |
| UNC-Pfade | 19 Dateien | Beispielpfade in Code und Anleitung |
| Benutzerpfad `C:\Users\…` | 1 | Platzhalter `NAME~1` in den Neuerungen |
| E-Mail-Adressen | 38 Dateien | überwiegend erfundene Testdomänen; **Patricks Name und Kontaktadresse** stehen gewollt in `Lizenzbedingungen.txt`/`lizenz.py` (gehen mit jedem Programm hinaus). Einzelne Testdomänen sind nicht sicher als erfunden erkennbar (`tests/test_mail.py`, `tests/test_anfrage_kunde.py`) – Patrick sollte kurz gegenlesen |
| Kunden-/Angebotsdaten, Datenbanken, `.msg/.eml` | 0 Dateien dieser Art; 4 STEP-Messprotokolle `programm/Angebote/A-2026-000x …json` (19.10., nur Messwerte) | gering |

Ergebnis: **keine Historienbereinigung nötig.** Ein Scan ohne Treffer beweist keine Sauberkeit gegen jedes Muster;
nicht geprüft wurden Binärinhalte großer Dateien (> 20 MB) und der Inhalt der Artefakte und Release-Dateien
(diese prüft `programm/release_pruefen.py` beim Bau).

## 4. Name und Auffindbarkeit (Abschnitt 4.3)

| Maßnahme | Auffindbarkeit erschweren | Zugriff verhindern |
|---|---|---|
| Umbenennen (neutraler Name) | gering: GitHub leitet die alte Adresse dauerhaft weiter (bis ein neues Repo den alten Namen nutzt); Suchmaschinen und Code-Suche finden Inhalte, nicht Namen; Klone, KI-Sitzungen und Caches behalten die alte URL | **nein** |
| Privat stellen | vollständig für Nicht-Mitglieder | **ja** für alles Künftige; bereits erstellte Klone/Kopien bleiben bestehen |

Ein Umbenennen ist **keine Sicherheitsmaßnahme**. Es bricht zudem Verweise (`release_pruefen.py` prüft auf
„Rohrlaser-Kalkulation-/“, Hinweise in `lizenz_werkzeug_fenster.py`, Remote-Adressen auf allen PCs, Projekt-Einstellung
der KI-Sitzungen). Empfehlung: Namen lassen.

## 5. GitHub Actions: tatsächlicher Verbrauch (Abschnitt 5)

### 5.1 Workflow-Inventar

| Workflow / Job | Auslöser, Filter | Runner | Grenzen, Abbruch | Cache / Artefakte | Rechte, Secrets |
|---|---|---|---|---|---|
| `paket.yml` `teil` (Matrix 3), `pruefen`, `tests` | PR (opened, synchronize, reopened, ready_for_review; Entwürfe übersprungen), Push `main`, von Hand | `ubuntu-24.04` | 30/30/5 min; je PR bzw. `main-push` bricht ein neuer Lauf den alten ab | pip-Cache; Laufzeiten 14 Tage, Anleitung 7 Tage (PR) bzw. 30 Tage, weitere 90 Tage | `contents: read`, keine Secrets |
| `paket.yml` `windows` | nur von Hand | `windows-latest` | 90 min | Freigabe-Paket 14 Tage | read + Attestierung; `SIGNATUR_PFX(_PASSWORT)`, `UPDATE_SIGNATUR`, `UPDATES_TOKEN` |
| `paket.yml` `auslastung` | nur von Hand | `windows-latest` | 30 min | – | read |
| `paket.yml` `produktiv` | von Hand, `main`, Kanal produktiv, **Environment `produktiv`** | `ubuntu-24.04` | 60 min | lädt Freigabe-Paket | `contents: write`, `UPDATES_TOKEN`, `UPDATE_SIGNATUR` |
| `pruefung.yml` `aenderungen`, `postgres`, `abhaengigkeiten` | PR mit Pfadfilter (Datenschicht, Paketlisten), wöchentlich Mo 03:17 UTC, von Hand | `ubuntu-24.04` | 5/90/15 min | pip-Cache, Ergebnisse 30 Tage | read |
| `pruefung.yml` `abdeckung` | wöchentlich, von Hand | `ubuntu-24.04` | 120 min | Abdeckung 30 Tage | read, `issues: write` (Meldung) |
| `fenster-windows.yml` `probe` | PR mit Pfadfilter (Fensterverwaltung), von Hand | `windows-latest` | 15 min | 7 Tage | read |
| `auslastung.yml` `windows`, `veroeffentlichen` | nur von Hand | `windows-latest` / Environment `produktiv` | 30 min | Artefakt | Signatur-Secrets, `UPDATES_TOKEN` |
| Dependabot (Actions, monatlich) | dynamisch | GitHub | – | – | – |
| Copilot cloud agent / Code Review | dynamisch | GitHub (`ubuntu-latest`) | – | – | – |

`docs/entwicklung/README.md` (Tabelle „Prüfungen auf GitHub“) stimmt mit den Dateien überein. Nicht erwähnt sind
dort die Linux-Testjobs und der Job `auslastung` im von Hand gestarteten Paket-Lauf; das ist eine Lücke in der Doku,
kein Fehler im Ablauf.

### 5.2 Gemessene Laufzeiten

Quelle: alle 3.886 Läufe und 11.939 Jobs (inkl. Wiederholungen) über die API, Minuten **je Job auf ganze Minuten
aufgerundet** (exakte Summe zum Vergleich 63.164 min). Vollständige Tabelle mit Median, P95 und Kosten:
[A-2026-009_actions_laufdaten.csv](A-2026-009_actions_laufdaten.csv). 90 Tage sind nicht möglich, der erste Lauf war
am 17.10.2026; „gesamt“ sind 48 Tage.

| Bereich | Läufe/Jobs (30 Tage) | Median je Job | P95 | Minuten 30 Tage | Minuten gesamt (48 T.) | privat (USD, 30 T.) |
|---|---|---|---|---|---|---|
| PR-Prüfung `paket.yml` | 1.129 Läufe (3.444 `teil`, 1.148 `pruefen`, 1.164 `tests`) | `teil` 12,0 / `pruefen` 5,0 | 22,3 / 8,5 | **51.507** | 65.032 + 851 Win | 309,04 |
| PR-Prüfung `pruefung.yml` (PostgreSQL) | 269 `postgres`-Jobs | 24,2 | 41,6 | 6.104 | 6.104 | 36,62 |
| Push-Prüfung `main` | 4 Läufe (erst seit 04.12. wieder) | `teil` 15,9 | 27,0 | 197 | 1.638 + 473 Win | 1,18 |
| Sammel-Release Linux-Jobs | 118 Läufe | `teil` 12,1 | 22,5 | 5.754 | 6.784 | 34,52 |
| Windows-Builds (`windows`, `auslastung`) | 107 + 1 Jobs | 27,7 | 40,6 | 3.000 Win | 3.872 Win | 30,00 |
| Wöchentliche Prüfung | 2 Läufe | `abdeckung` 76 | 93 | 226 | 226 | 1,36 |
| Fenster-Windows-Tests | 20 Jobs | 0,8 | 6,6 | 47 Win | 47 Win | 0,47 |
| Auslastungsbuilds (`auslastung.yml`) | 41 Läufe | 3,1 | 5,0 | 151 Win | 151 Win | 1,51 |
| Copilot (Agent, Review) | 21 Jobs | 1,6 | 12,1 | 108 | 108 | 0,65 |
| Dependabot | 4 Jobs | 1,1 | 1,3 | 7 | 7 | 0,04 |
| **Summe** | | | | **63.904 Linux + 3.198 Win** | **79.927 + 5.396** | **415,40** |

Was die Menge treibt (30 Tage):

- **409 gemergte PRs**, 1.129 PR-Läufe = **2,8 Läufe je PR**, je Lauf im Mittel 46 abgerechnete Minuten (drei Teile
  zu je ~12 min + Prüfjob). Die Releases (11 produktive in 30 Tagen) sind nur ein kleiner Teil.
- **383 PR-Läufe (34 %) wurden abgebrochen** und kosteten trotzdem 13.384 min (26 %); 126 rote Läufe 6.488 min.
- Wochenwerte der PR-Prüfung: 12.711 (KW 47), 16.620 (KW 48), 14.159 min (KW 49) – Tendenz steigend.
- 118 von Hand gestartete Paket-Läufe für 11 produktive Releases: Test-Kanal-Läufe und Wiederholungen.
- Typische Fehlerursachen: rote Tests während der Entwicklung (gewollt), Zeitüberschreitung des Teils 1 nahe 30 min
  (Systemaudit-Notiz), im Wochenlauf Zeitgrenzen unter coverage (s. Audit-Abgleich SYS-011).

Speicher: 44,7 GB aktive Artefakte (Bedienungsanleitung 23,2 GB, Freigabe-Paket 21,2 GB). Cache-Belegung ist über
diese Sitzung **nicht einsehbar** (Settings → Actions → Caches).

### 5.3 Abrechnung laut GitHub-Dokumentation (Stand 05.12.2026)

Quellen: [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions),
[Billing and usage](https://docs.github.com/en/actions/concepts/billing-and-usage),
[Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments),
[About rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets).

- Öffentlich: Standard-GitHub-Runner und selbst gehostete Runner sind **kostenlos** und zählen nicht gegen das Guthaben.
- Privat: Guthaben je Monat als **Geldbetrag**: Free 12 USD, Pro 18 USD, Team 18 USD, Enterprise Cloud 300 USD.
  Linux 2 Kerne **0,006 USD/min**, Windows 2 Kerne **0,010 USD/min**. Artefakt-Speicher inklusive Free 0,5 GB,
  Pro 1 GB, darüber 0,25 USD je GB und Monat; Actions-Cache 0,07 USD je GB und Monat.
- Selbst gehostete Runner: kostenlos (die Seite nennt keine Plattformgebühr).
- Ohne gültiges Zahlungsmittel wird die Nutzung nach Verbrauch des Guthabens **blockiert**; mit Zahlungsmittel
  begrenzen Budgets die Ausgaben.
- Rundung der Minuten nennt die Seite nicht mehr; der Bericht rechnet vorsichtig mit Aufrunden je Job (exakte Werte
  liegen 6 % darunter).
- **Environments in privaten Repos:** Required reviewers und Wartezeiten nur in öffentlichen Repos (Free, Pro, Team);
  Environment-Secrets privat erst ab Pro. **Rulesets in privaten Repos erst ab Pro.**
- Der genaue Tarif von Patricks Konto ist **nicht einsehbar**; gerechnet wird darum mit Free und Pro.

### 5.4 Szenarien für „privat“ (je Monat, Basis: gemessene 30 Tage)

| | 1 Unverändert | 2 Optimiert (GitHub-Runner) | 3 Hybrid (Tests auf eigenem Runner) |
|---|---|---|---|
| Annahmen | wie heute; Push-Prüfung `main` hochgerechnet: 6 Läufe in 32 h → ~110 Läufe × 46 min ≈ 5.000 min | 1,5 statt 2,8 Läufe je PR (fertig im Entwurf, ein Lauf bei „bereit“), PostgreSQL-Tests nicht mehr je PR sondern wöchentlich, ~20 statt 118 Paket-Läufe von Hand, Artefakt-Laufzeiten gekürzt | wie 2, zusätzlich `teil`, `pruefen`, `postgres`, `abdeckung` und Push-Prüfung auf selbst gehostetem Linux-Runner; GitHub-Runner nur für `tests` (Sammeljob), Copilot, Dependabot, Windows-Bau/Signatur, `produktiv` |
| Linux-Minuten | ≈ 68.900 | ≈ 35.000 (PR 28.200, main 5.060, Release 1.180, Rest 560) | ≈ 1.150 |
| Windows-Minuten | ≈ 3.200 | ≈ 650 | ≈ 650 |
| Compute | **≈ 445 USD** | **≈ 216 USD** | **≈ 13,5 USD** |
| Artefakte | 44,7 GB ≈ 11 USD | ≈ 5 GB ≈ 1,25 USD | ≈ 5 GB ≈ 1,25 USD |
| abzüglich Guthaben | Free 12 / Pro 18 USD | Free 12 / Pro 18 USD | Free 12 / Pro 18 USD |
| **Mehrkosten / Monat** | **≈ 438–444 USD** | **≈ 199–205 USD** | **Pro: 0 USD**, Free: ≈ 3 USD |
| Sicherheit / Wartung | unverändert | unverändert | Runner muss isoliert betrieben und gepflegt werden (5.5) |
| PR-Durchlauf | ~15 min | ~15 min | ~15 min bei 3 parallelen Runner-Instanzen; Stau bei weniger; nur wenn der Rechner läuft |
| Verfügbarkeit | GitHub | GitHub | Rechner + Netz von Patrick; Rückfall auf GitHub-Runner per Variable möglich (kostet dann wie 2) |

Grenzen: Szenario 2 und 3 sind Hochrechnungen aus den gemessenen Läufen; die Zahl der PRs je Monat (409) dominiert
alles. Ein Pfadfilter für reine Doku-PRs würde weiter sparen, braucht aber einen Ersatz-Check `tests`; die Ersparnis
ist ungemessen. Unter Szenario 1 wäre das Guthaben (Free 2.000 bzw. Pro 3.000 Linux-Minuten) bei heutigem Tempo nach
**etwa einem Tag** verbraucht.

### 5.5 Runner-Sicherheit (Konzept, nichts installiert)

- Eigener Rechner oder VM **außerhalb des Firmennetzes** (eigenes VLAN/Gastnetz), ausgehend nur zu GitHub; kein
  Zugriff auf Produktiv-PCs, Server, Netzlaufwerke, PPEASE/ERP.
- **Kurzlebig:** Runner mit `--ephemeral`, je Job frische VM bzw. zurückgesetzter Snapshot; kein Wiederverwenden von
  Arbeitsordnern.
- **Keine Secrets auf dem Runner:** nur Jobs ohne Secrets (`teil`, `pruefen`, `postgres`, `abdeckung`). Signatur,
  `UPDATES_TOKEN` und `produktiv` bleiben auf GitHub-Runnern.
- **Wer Code auf den Runner bringt:** nach dem Privatstellen nur Konten mit Schreibrecht (Patrick und seine Apps:
  Claude, Copilot, Codex, Dependabot). Fork-PRs gibt es privat nicht. KI-erzeugter Code läuft dort trotzdem aus – darum
  Isolation und Kurzlebigkeit Pflicht.
- Eigenes Runner-Label (z. B. `rohrlaser-ci`), Zuordnung nur zu diesem Repo; Rückfall auf `ubuntu-24.04` per
  Repository-Variable.
- Windows-Bau nicht auf dem Produktiv-PC und nicht auf dem Runner, solange Signatur-Secrets im Job stehen.

## 6. Entwicklungszugriffe bei `Private` (Abschnitt 6)

| Wer | Zugriffsweg heute | Bei `Private` | Zu tun |
|---|---|---|---|
| Patrick | Besitzer | unverändert | Tarif prüfen (Pro nötig, s. 5.3), Budget setzen |
| Claude (Projekt-Sitzungen) | Claude GitHub App + Projekt-Repo; Zweige `claude/*`, PRs, Lesen von Läufen/Jobs | weiter möglich, wenn die App für das Repo freigegeben ist (bei „Only select repositories“ ausdrücklich) | Patrick: Settings → Applications → Claude → Repository access prüfen |
| Copilot (Agent, Review) | Copilot-Abo, App „copilot-swe-agent“ | weiter möglich; Agent-Läufe verbrauchen privat Actions-Minuten (30 Tage: 108 min) | – |
| Codex | ChatGPT/Codex-Connector (Zweige `codex/*`) | nur mit Repo-Zugriff im Connector | Patrick: Codex-Connector-Freigabe prüfen |
| Dependabot | GitHub-intern | weiter möglich | – |
| Actions-Secrets | Repository-Secrets | unverändert (Repository-Secrets gibt es in allen Tarifen) | – |
| Environment `produktiv` | Required reviewer Patrick | **Free/Pro/Team: Reviewer-Pflicht entfällt** | Release-Freigabe umbauen (C-2026-006 P2) **vor** dem Umstellen |
| Ruleset „main schützen“ | aktiv | **Free: entfällt**, Pro: bleibt | Pro sicherstellen |
| Fork-PRs / Externe | 0 Forks, keine Externen | Forks nur für Berechtigte | – |

Keine Rechte pauschal erweitern: alles bleibt wie heute, nur die zwei Lücken (Environment, Ruleset) brauchen eine
Lösung, bevor die Sichtbarkeit wechselt.

## 7. Release- und Updatekette (Abschnitt 7)

- Kunden-PCs brauchen **keine** GitHub-Verbindung: Im Programmcode gibt es seit 01.12.2026 keine GitHub-Adresse mehr
  (`grep github programm/rohrlaser` ohne Treffer); Updates nur per signierter `.rlupdate`.
- Die Veröffentlichung schreibt in das **separate öffentliche Repo `Rohrlaser-Updates`** (Secret `UPDATES_TOKEN`).
  Das ändert sich durch ein privates Quell-Repo nicht. Die Bauwerkzeuge kommen aus dessen Release `werkzeuge`
  (öffentlich, ohne Anmeldung) – ebenfalls unverändert.
- Die Releases `aktuell` und `v0.9.x` **in diesem Repo** wären danach nur für Patrick sichtbar. Das Programm nutzt sie
  nicht; Download für Kunden liegt in `Rohrlaser-Updates`.
- **Einziger echter Bruch:** die Freigabe im Environment `produktiv` (s. 6). Ohne Umbau würde ein von Hand
  gestarteter Lauf in einem privaten Repo (Free/Pro) ohne Halt veröffentlichen.
- `GITHUB_TOKEN`-Rechte, Attestierung (`id-token`, `attestations`) und gepinnte Actions funktionieren privat gleich.

## 8. Entscheidungsvarianten (Abschnitt 8)

| | A Öffentlich, Name neutral | B Privat, GitHub-Runner | C Privat, Tests auf eigenem Runner | D Öffentliche Oberfläche + privates internes Repo |
|---|---|---|---|---|
| Vertraulichkeit | **keine** | voll | voll | voll für das interne Repo, aber Synchronisierung ist ein Leck-Risiko |
| Kosten / Monat | 0 | ≈ 440 USD unverändert, ≈ 200 USD optimiert | ≈ 0–3 USD + Rechner/Strom | 0–200 USD je nach Aufteilung |
| Sicherheit Betrieb | unverändert | unverändert, sofern Release-Freigabe umgebaut | Runner-Isolation nötig | zwei Release-Wege, Fehlerquelle |
| Bedienbarkeit | unverändert | unverändert | PRs warten, wenn der Runner aus ist | doppelte PRs, unklar wo gearbeitet wird |
| Wartung | keine | gering | mittel (Updates des Runners, VM-Vorlage) | hoch |
| Migrationsrisiko | Verweise brechen | gering, wenn Pakete 1–2 vorher | gering bis mittel | hoch |
| Rückweg | zurückbenennen | jederzeit wieder öffentlich | Variable auf GitHub-Runner zurück, Kosten wie B | aufwendig |

## 9. Empfehlung und Entscheidungsvorlage

**Empfehlung: Variante C, in dieser Reihenfolge** (Details, Rückweg und Abnahme in
[C-2026-006](../../KI_AUFTRAEGE/CLAUDE/C-2026-006_github_sicherheit_actions_umsetzung.md)):

1. **P1 Actions sparen** (Repo bleibt öffentlich, sofort nutzbar): PostgreSQL-PR-Tests in den Wochenlauf, kürzere
   Artefakt-Laufzeiten, Regel „ein CI-Lauf je PR“; Ziel −45 % Minuten.
2. **P2 Release-Freigabe unabhängig vom Environment-Reviewer**: Veröffentlichen als eigener, nur von Patrick
   gestarteter Schritt mit Prüfsummenabgleich. Ohne P2 **kein** Privatstellen.
3. **P3 Patrick**: Tarif prüfen (Pro nötig), Zahlungsmittel/Budget festlegen.
4. **P4 Runner**: isolierte, kurzlebige Linux-VM mit 3 Runner-Instanzen außerhalb des Firmennetzes, Rückfall-Variable.
5. **P5 Umstellen auf privat** (Patrick klickt), Checkliste aus Abschnitt 6, danach eine Woche Verbrauch messen.

Begründung: Öffentlich sind Quellcode und Lizenzlogik frei lesbar, das widerspricht dem Verkauf von Lizenzen und der
Cython-Übersetzung. Variante B wäre selbst optimiert rund 200 USD im Monat, weil die Zahl der PRs (≈ 400/Monat) die
Kosten treibt, nicht die Releases. Variante C bringt die Kosten ins Pro-Guthaben, ohne Signatur oder Secrets auf
eigene Hardware zu legen.

**Entscheidungsfragen an Patrick:**

| Nr. | Frage | Empfehlung |
|---|---|---|
| E1 | Repo privat stellen? | ja, nach P1+P2 (Variante C); bis dahin bleibt es wie am 03.12. entschieden öffentlich |
| E2 | Eigener Runner oder bezahlen? | eigener isolierter Runner (C); sonst B optimiert mit Budget ~220 USD |
| E3 | Tarif | GitHub Pro (Rulesets privat); Enterprise nur nötig, wenn Required reviewers zwingend bleiben sollen |
| E4 | Name | nicht ändern |
| E5 | Pakete P1 und P2 jetzt bauen lassen? | ja, beide wirken auch im öffentlichen Repo |

## 10. Abnahmekriterien des Auftrags

- [x] `main`-SHA und Version dokumentiert (Abschnitt 1)
- [x] alle aktiven Workflows und Runner erfasst (5.1, 1)
- [x] Laufdaten 30 Tage und gesamte Lebensdauer (48 Tage) ausgewertet; 90 Tage gibt es nicht
- [x] Tarif als **nicht einsehbar** markiert, Guthaben je Tarif aus der Doku belegt (5.3)
- [x] drei Kostenszenarien gerechnet (5.4)
- [x] öffentliche Flächen systematisch geprüft (2)
- [x] Geheimnisprüfung ohne Werte dokumentiert (3)
- [x] Claude-/Copilot-Zugriffe und Release-Umgebung berücksichtigt (6, 7)
- [x] Audit-Befunde abgeglichen ([A-2026-009_audit_abgleich.md](A-2026-009_audit_abgleich.md))
- [x] Empfehlung mit Entscheidungsvorlage (9)
- [x] keine Einstellung, Sichtbarkeit, Berechtigung, Workflow-Datei oder Release-Konfiguration geändert
