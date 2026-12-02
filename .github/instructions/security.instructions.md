---
applyTo: "programm/rohrlaser/lizenz*.py,programm/rohrlaser/update*.py,programm/rohrlaser/netzschutz.py,programm/rohrlaser/zugang*.py,programm/rohrlaser/echtheit.py,programm/rohrlaser/admin_signatur.py,programm/rohrlaser/admin_schutz*.py,programm/*.spec,programm/kompilieren.py,programm/update_paket.py,programm/release_pruefen.py,programm/installer/**,werkzeuge/lizenz*.py,.github/workflows/**"
---
# Sicherheit, Lizenz, Update, Release (Hochrisiko)

- Programm, Server, Rechner-Dienst und Auslastung **kommunizieren nie mit dem Internet**. `netzschutz.aktivieren()`
  bleibt; keine neuen Codepfade nach außen.
- Updates nur aus **signierten `.rlupdate`-Dateien** (lokal, USB, Firmennetz-Ordner). Keine Suche im Internet, kein
  GitHub-Download, keine Online-Lizenzprüfung, keine Option „Signatur ignorieren“.
- Keine Umgehung von Lizenz-, Signatur- oder Zugangsprüfungen, auch nicht für Tests im Programmcode.
- Keine Schlüssel, Passwörter, Tokens, `.pem`/`.lizenz`/`.ausweis`-Dateien einchecken oder ausgeben.
- Workflows: Actions auf Commit-SHA gepinnt, nur nötige Rechte, **keine KI-API-Aufrufe**, keine produktiven Secrets
  in Pull-Request-Läufen. Ein PR löst nie ein produktives Release aus; Releases startet nur Patrick.
- Pflichttests: `tests/test_rlupdate_offline.py`, `tests/test_update_signatur.py`, `tests/test_lizenz_sicherheit.py`,
  `tests/test_server_netz_aussen.py`, `tests/test_ki_regeln.py`, `tests/test_keine_geheimnisse.py`.
