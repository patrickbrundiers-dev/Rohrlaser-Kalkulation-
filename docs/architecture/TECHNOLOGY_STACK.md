# Technologieauswahl (M0)

Der Auftrag verlangt, die Technik mit der bestehenden Software und ihren CAD-Abhängigkeiten abzugleichen. Ergebnis:
**Die vorhandene Technik passt zum Desktop-Zielbild; ein Sprach- oder Frameworkwechsel bringt keinen fachlichen Gewinn,
aber ein sehr hohes Risiko.**

## 1. Empfehlung je Bereich

| Bereich | Heute | Ziel | Begründung |
|---|---|---|---|
| Sprache | Python 3.12 + Cython | **beibehalten** | ~390.000 Zeilen Fachcode + ~185.000 Zeilen Tests; Cython liefert Maschinencode und Quellschutz |
| Desktop-Oberfläche | Qt 6 (PySide6 6.12) | **beibehalten** | native Windows-Oberfläche, OpenGL-3D, 352 registrierte Fenster, UI 3.0 gerade abgeschlossen |
| CAD-Kern | OpenCascade 8.0.1 (OCP) | **beibehalten** (Entscheidung 24.11.2026) | einziger freier B-Rep-Kern mit STEP AP242; Kern ist C++ |
| Geometrie-Algorithmen | Python/Cython auf OCCT | beibehalten; C++ nur nach Messbefund | siehe `docs/cad/GEOMETRY_ENGINE.md` |
| EXE-Bau | PyInstaller 6 + Cython + Inno Setup 6, Code-Signatur | beibehalten | erprobt, signierte Installer für Platz und Server |
| Datenbank | PostgreSQL 16 (eingebettet je PC / zentral) | **PostgreSQL 16 zentral**, eingebettet als lokaler Cache; PG 17 im Lebenszyklus-Paket S9 | E-07 |
| DB-Zugriff | psycopg 3 (libpq), eigene Schicht `db_verbindung` | beibehalten, Repository-Schicht darüber | kein ORM nötig; ein ORM-Umbau würde 1.475 SQL-Stellen berühren |
| Migrationen | `SCHEMA_VERSION` + Hebung in `datenbank.py` | beibehalten, nach Modulen geordnete Migrationsdateien (M1) | vorhandene Daten bleiben |
| Serverdienst | Windows-Aufgabenplanung `--server …` | Windows-Dienst aus derselben Codebasis | kein zweiter Technologie-Stack am Server |
| Hintergrundjobs | Threads/Prozesse am Platz, `server_auftraege` am Server | beibehalten; Warteschlange in PostgreSQL (LISTEN/NOTIFY) statt Redis | eine Komponente weniger im Betrieb |
| PDF | reportlab | beibehalten | bytegleiche Ausgabe, C-Beschleuniger |
| Benutzerverwaltung | DB-Logins + Konten mit Rollen/Einzelrechten/TOTP | beibehalten, Rechte serverseitig erzwingen | Keycloak/OIDC wäre ein zusätzlicher Webdienst ohne Nutzen im LAN-Desktop; Windows-Anmeldung (Kerberos/SSPI zu PostgreSQL) als spätere Option |
| Update | `.rlupdate` (Ed25519) | beibehalten | Auftrag: weiterverwenden |
| Tests | eigenes Testsystem `tests/alle.py`, echtes PostgreSQL, Qt offscreen | beibehalten | 900 Testdateien, Referenzsätze |
| CI/CD | GitHub Actions (Linux-Tests, Windows-Build, Staging) | beibehalten | E-04 |
| Lokale KI | eigene Module, Modelle per Datei | beibehalten | E-10 |

Aus dem ersten (Web-)Auftrag entfallen damit: Next.js/React, NestJS, Prisma, Redis/BullMQ, Keycloak, Playwright/Vitest,
Docker als Betriebsform am Platz. Docker bleibt nur als Option für Testumgebungen.

## 2. Bewertete Alternative: Neuaufbau in C#/.NET

Patricks Strukturvorschlag (`src/DesktopApp`, `Application`, `Domain`, `Infrastructure` …) entspricht dem typischen
.NET-Schichtenmodell. Die Schichten selbst übernehmen wir (siehe `MODULE_ARCHITECTURE.md`); die Sprache nicht:

| Kriterium | Python/Qt weiterentwickeln | Neuaufbau C#/.NET (WPF/WinUI) |
|---|---|---|
| Fachlogik erhalten | vollständig, bitgleich prüfbar | muss komplett neu geschrieben werden |
| CAD | OCCT läuft schon | OCCT nur über eigene C++/CLI-Hülle oder kommerziellen Kern |
| Zeit bis Nutzen | sofort, je Paket | Jahre bis Funktionsgleichheit, zwei Systeme parallel |
| Risiko | gering, je Schritt rückbaubar | sehr hoch (Grundregeln 3, 8, 9) |
| Leistung | Cython/OCCT; kein belegter Engpass | ähnlich |

Empfehlung: Python/Qt bleibt. Das ist eine Meilenstein-Entscheidung für Patrick (Entscheidung D1 im Abschlussbericht).
