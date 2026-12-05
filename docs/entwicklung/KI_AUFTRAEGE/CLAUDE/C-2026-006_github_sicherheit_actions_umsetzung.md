# Entwicklungsauftrag C-2026-006: GitHub-Sicherheit und Actions-Betriebsmodell umsetzen

| Feld | Inhalt |
|---|---|
| Auftragsnummer | C-2026-006 (im Auftrag als C-2026-003 vorgesehen; C-2026-003 bis -005 sind vergeben) |
| GitHub-Issue | – (Auftrag als Datei im Projekt-Thread) |
| Analyse | [A-2026-009](../../KI_BERICHTE/ANALYSEN/A-2026-009_github_sicherheit_actions.md) |
| Erstellt von / am | Claude / 05.12.2026 |
| Verantwortlicher Entwickler | Claude (Workflows, Doku); Patrick (alle Einstellungen auf GitHub, Runner-Rechner) |
| Risikostufe | **hoch** (Release-Kette, Kosten, Sichtbarkeit) |
| Freigabestatus | **P1 und P2 freigegeben von Patrick am 05.12.2026** (Ziel Variante C), umgesetzt im selben PR wie die Analyse (#823); **P3–P6 freigegeben am 05.12.2026** („Weiter“), Claudes Teil umgesetzt, Einstellungen klickt Patrick |

## 1. Ziel

Das Repository kann privat werden, ohne dass Kosten aus dem Ruder laufen, die Release-Freigabe ausgehebelt wird oder
Claude, Copilot, Codex und Dependabot ihre Arbeit verlieren.

## 2. Ausgangssituation und Problemstellung

Siehe A-2026-009: öffentlich, 63.904 Linux- + 3.198 Windows-Minuten in 30 Tagen (privat ≈ 445 USD/Monat), Required
reviewers am Environment `produktiv` und Rulesets gibt es privat nur mit bestimmten Tarifen.

## 3. Fehlerursache

Keine Fehler; nachgewiesene Kostentreiber: 2,8 CI-Läufe je PR, 34 % abgebrochene Läufe, PostgreSQL-Tests je PR,
118 von Hand gestartete Paket-Läufe für 11 Releases, Artefakt-Laufzeiten bis 90 Tage (Zahlen in
[A-2026-009_actions_laufdaten.csv](../../KI_BERICHTE/ANALYSEN/A-2026-009_actions_laufdaten.csv)).

## 4. Gewünschtes Verhalten

- Ein PR erzeugt im Normalfall genau einen vollständigen CI-Lauf.
- Veröffentlichen geht nur nach einer Handlung Patricks, unabhängig vom Tarif.
- Tests laufen privat überwiegend auf einem isolierten eigenen Runner; Signatur und Veröffentlichung nie dort.

## 5. Technische Lösung – Pakete

| Paket | Inhalt | Wer | Rückweg | Abnahme |
|---|---|---|---|---|
| **P1 Actions sparen** (öffentlich nutzbar) | `pruefung.yml`: `postgres` nicht mehr je PR, nur wöchentlich/von Hand (die PG-Tests laufen ohnehin im Pflicht-Check `tests` gegen PostgreSQL). Retention: `Bedienungsanleitung` bei PR 1 Tag, `STEP-Testbericht`/`Abnahmeprotokoll` 30 statt 90 Tage. Roter `main`-Lauf meldet sich wie der Wochenlauf als Issue. AGENTS.md: PR erst „bereit“, wenn fertig; keine Pushes auf bereite PRs außer Fixes. Doku-Lücke in `docs/entwicklung/README.md` (Linux-Jobs und `auslastung` im Paket-Lauf von Hand) schließen | Claude | Revert des PR | 7 Tage messen mit `A-2026-009_auswertung.py`: ≤ 1,7 Läufe je PR, PR-Minuten −40 % gegenüber KW 49; `tests` unverändert Pflicht und grün |
| **P2 Release-Freigabe ohne Environment-Reviewer** | Job `produktiv` (und `veroeffentlichen` in `auslastung.yml`) in einen eigenen Workflow `veroeffentlichen.yml` (nur `workflow_dispatch`, nur `main`, Eingabe = Lauf-ID des Baus). Lädt das Freigabe-Paket dieses Laufs, prüft Prüfsummen, veröffentlicht. Der Start durch Patrick **ist** die Freigabe. Environment `produktiv` bleibt zusätzlich, solange öffentlich. Release-Tags werden nie überschrieben (wie heute) | Claude baut, Patrick testet einmal im Kanal test | alter Ablauf über Environment bleibt bis zur Abnahme parallel | Test-Release: ohne Start von `veroeffentlichen.yml` geht nichts in `aktuell`/`update-dateien`; falsche Lauf-ID oder geänderte Prüfsumme bricht ab; KI kann den Workflow nicht starten (Proxy verbietet Actions-Schreibpfade, AGENTS.md verbietet es) |
| **P3 Tarif, Budget** | Tarif prüfen (Settings → Billing → Plans); **GitHub Pro** für Rulesets privat; Zahlungsmittel und Actions-Budget (Vorschlag 30 USD) festlegen | Patrick | Budget ändern | Ruleset „main schützen“ nach P5 weiter aktiv (`GET rulesets`) |
| **P4 Isolierter Runner** | Linux-VM außerhalb des Firmennetzes, ausgehend nur zu GitHub, 3 Runner-Instanzen `--ephemeral` mit Label `rohrlaser-ci`, frische VM/Snapshot je Job. Workflows: `runs-on: ${{ vars.CI_RUNNER || 'ubuntu-24.04' }}` nur für `teil`, `pruefen`, `postgres`, `abdeckung`; Jobs mit Secrets nie. Runner-Anleitung neu schreiben (die frühere Anleitung aus PR #221 ist nicht mehr im Repo) | Patrick richtet ein, Claude liefert Anleitung + Workflow-PR | Variable `CI_RUNNER` löschen → GitHub-Runner | 10 PR-Läufe grün auf dem Runner, Laufzeit ≤ 20 min; Nachweis: kein Secret im Job-Kontext; Runner-VM ohne Route ins Firmennetz |
| **P5 Privat stellen** | Patrick: Settings → General → Change visibility. Davor Checkliste: P2 abgenommen, Pro aktiv, Claude-App-Zugriff auf das Repo, Codex-Connector, Copilot-Agent. Danach: ein PR je KI, Dependabot-PR, ein Test-Release über P2 | Patrick | wieder „public“ (gleiche Einstellung) | alle Checks der Liste grün; eine Woche Verbrauch ≤ 18 USD |
| **P6 Nacharbeit** | Projektgedächtnis/AGENTS.md (Runner, Freigabeweg), Artefakte und alte Releases in diesem Repo prüfen | Claude | – | Doku aktuell |

## 6. Betroffene Dateien und Module

`.github/workflows/paket.yml`, `pruefung.yml`, `auslastung.yml`, neu `veroeffentlichen.yml`; `AGENTS.md`,
`docs/entwicklung/README.md`, `docs/entwicklung/PROZESSE/*`, neue Runner-Anleitung. Kein Programmcode.

## 7. Änderungsumfang

Dazu gehört: Workflows, Doku, Runner-Anleitung. Nicht dazu: Programmcode, Update-Format `.rlupdate`, Repo
`Rohrlaser-Updates`, Signaturschlüssel, Umbenennen, Historie umschreiben (keine Geheimnisse gefunden).

## 8. Technische Einschränkungen

- Programm und Server bleiben ohne Verbindung nach außen; Updates nur per signierter `.rlupdate`.
- Windows-Sammelbuild und Veröffentlichung nur nach Patricks Handlung; KI startet nie einen Release.
- Actions bleiben auf Commit-SHAs gepinnt; keine KI-API-Aufrufe in Actions.
- Merge nur nach Patricks Freigabe je PR (AGENTS.md Abschnitt 6).

## 9. Testanforderungen

Workflow-Änderungen auf einem Zweig mit `workflow_dispatch` im Kanal `test` erproben (der zweite Freigabeweg läuft nur auf `main`; erste echte Probe beim nächsten Sammel-Release); `tests/test_ki_regeln.py` und
vorhandene Workflow-Tests (`tests/test_keine_geheimnisse.py`, Prüfung typografischer Anführungszeichen) grün.

## 10. Abnahmekriterien

- [ ] P1: Läufe je PR ≤ 1,7, Minuten −40 % (eine Woche gemessen)
- [ ] P2: Veröffentlichen ohne Patricks Start unmöglich, Prüfsummen-Abbruch nachgewiesen
- [ ] P3: Tarif und Budget dokumentiert
- [ ] P4: Runner isoliert, ephemer, ohne Secrets; Rückfall per Variable getestet
- [ ] P5: privat, alle Zugriffe der Checkliste funktionieren, Verbrauch ≤ Guthaben

## 11. Risiken

- Runner aus → PRs warten (Rückfall-Variable, kostet dann wie Variante B).
- Kosten steigen mit der Zahl der PRs (≈ 400/Monat); Budget begrenzt, blockiert aber dann CI.
- Bereits erstellte Klone aus der öffentlichen Zeit bleiben bestehen.

## 12. Rückfallstrategie

Jedes Paket einzeln rücknehmbar (Revert bzw. Einstellung zurück); Sichtbarkeit kann wieder öffentlich werden.

## 13. Dokumentationsanforderungen

`docs/entwicklung/README.md` (Prüfungen, Veröffentlichen), AGENTS.md, Runner-Anleitung; Bedienungsanleitung
unverändert (keine Programmänderung, Begründung im Commit).

## 14. Umsetzung P1 und P2 (05.12.2026)

| Paket | Umgesetzt | Datei |
|---|---|---|
| P1 | Job `postgres` nur noch wöchentlich und von Hand (PR-Pfadfilter nur noch Paketlisten und die Datei selbst) | `pruefung.yml` |
| P1 | Artefakt `Bedienungsanleitung` bei PRs 1 statt 7 Tage, `STEP-Testbericht` und `Abnahmeprotokoll` 30 statt 90 Tage | `paket.yml` |
| P1 | Job `meldung`: roter Lauf nach einem Merge auf `main` legt das Issue „Prüfung auf main rot“ an oder ergänzt es | `paket.yml` |
| P1 | Regel „ein Prüflauf je PR“ | `AGENTS.md` Abschnitt 1, Schritt 6 |
| P1 | Doku-Lücke Linux-Jobs und Job `auslastung` beim Sammel-Release | `docs/entwicklung/README.md` |
| P2 | Eingabe `freigabe_lauf`: baut nichts, prüft den Bau-Lauf (Workflow, von Hand, `main`, Job `windows` grün, Commit auf `main`), lädt dessen Artefakt, veröffentlicht. Nur `github.triggering_actor == github.repository_owner` | `paket.yml` Job `produktiv`, `auslastung.yml` Job `veroeffentlichen` |
| P2 | Automatischer Weg nach `windows` nur, solange das Repository öffentlich ist (`!github.event.repository.private`) | dieselben Jobs |
| P2 | Stand und Commit in Release-Texten aus dem Bau-Lauf (`RL_STAND`/`RL_COMMIT`, `RLA_*`) | dieselben Jobs |
| Tests | `tests/test_release_pruefen.py` prüft beide Pakete (Mutationsprobe: ohne Privat-Sperre bzw. ohne Konto-Prüfung rot) | – |

Offen bis zur Abnahme: P1-Messung über eine Woche; P2 einmal echt beim nächsten Sammel-Release (Weg über
`freigabe_lauf` statt Review deployments), danach Abnahme durch Patrick.

## 15. Umsetzung P3–P6, Claudes Teil (05.12.2026)

| Paket | Umgesetzt | Datei |
|---|---|---|
| P3 | Klick-Anleitung Tarif (Pro), Zahlungsmittel, Actions-Budget 30 USD mit Stopp | `docs/entwicklung/PROZESSE/PRIVAT_STELLEN_CHECKLISTE.md` |
| P4 | `runs-on: ${{ (github.event.repository.private && vars.CI_RUNNER) \|\| 'ubuntu-24.04' }}` für `teil`, `pruefen` (paket.yml), `postgres`, `abdeckung` (pruefung.yml). Öffentlich nie eigener Runner (Fork-PRs); ohne Variable alles wie bisher | `paket.yml`, `pruefung.yml` |
| P4 | Runner-Anleitung neu: eigene VM außerhalb des Firmennetzes, je Job frischer Docker-Container mit `--ephemeral`, Anmelde-Token nur auf dem Host, systemd-Dienste, Abnahme und Rückfall | `docs/entwicklung/PROZESSE/RUNNER_ANLEITUNG.md` |
| P5 | Checkliste vor und nach dem Umstellen, Rückweg | `PRIVAT_STELLEN_CHECKLISTE.md` |
| P6 | AGENTS.md Abschnitt 7 (Runner, KI ändert keine Einstellungen), Entwickler-README Prüfungen | `AGENTS.md`, `docs/entwicklung/README.md` |
| Tests | `tests/test_release_pruefen.py`: nur die vier Jobs nutzen `CI_RUNNER`, keiner davon sieht ein Secret, `auslastung.yml`/`fenster-windows.yml` nie (Mutationsprobe: `CI_RUNNER` im Job `tests` → rot) | – |

Abweichung vom Plan P2: kein eigener `veroeffentlichen.yml`, sondern Eingabe `freigabe_lauf` in den bestehenden Jobs
(siehe Abschnitt 14). Offen bei Patrick: P3 klicken, VM für P4 bereitstellen, P5 nach erstem Release über
`freigabe_lauf`. Nach P5: Tarif/Budget in A-2026-009 nachtragen, Verbrauch eine Woche messen.
