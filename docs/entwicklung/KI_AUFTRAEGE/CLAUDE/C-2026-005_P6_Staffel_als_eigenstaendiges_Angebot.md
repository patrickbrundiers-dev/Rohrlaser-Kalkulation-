# C-2026-005 P6 – Mengenstaffeln als vollständige, eigenständige Einzelangebote

**Projekt:** Rohrlaser Kalkulation
**Auftraggeber:** Patrick Brundiers (06.12.2026, Projekt-Chat)
**Adressat:** Claude (Entwicklung)
**Grundlage:** Staffelentwicklung P1–P5 (C-2026-005)
**Arbeitsmodus:** Controlled Development
**Status:** Phase A (Analyse) erledigt, Bericht
[C-2026-005_P6_PhaseA_Staffel_als_eigenstaendiges_Angebot.md](../../KI_BERICHTE/ANALYSEN/C-2026-005_P6_PhaseA_Staffel_als_eigenstaendiges_Angebot.md).
**Phase B wartet auf Patricks Freigabe** (Entscheidungen E7–E12).

## Kurzfassung des Auftrags

Jede Mengenstaffel verhält sich wie ein vollständig eigenständiges Angebot:

- eigener Kopf, Vererbung mit Herkunft
- eigene Nummer `2026-00042-S1`, parallelzugriffssicher
- eigener Lebenszyklus (Entwurf … In Auftrag übernommen)
- eigenes PDF, eigener E-Mail-Versand mit Protokoll
- eigenständige Auftragsübernahme, nur die gewählte Staffel
- Vergleichsansicht mit Unterschieden in € und %, ohne geschätzte Werte
- moderne Oberfläche

Das Hauptangebot und die anderen Staffeln bleiben dabei immer unverändert. Es entsteht keine zweite
Angebotsarchitektur. Die Kalkulation läuft nur am Arbeitsplatz.

Ablauf:

- **Phase A:** Analyse mit Funktionsvergleich, fehlenden Funktionen, Datenbank-, Architektur-, UI- und Migrationskonzept, Testmatrix, Risiken und Plan. Danach STOPP.
- **Phase B:** Pakete mit Tests, Doku, PR, Vorher-Nachher-Bildern, Performanceprüfung und KI-Review.

Testfälle 1–23 und Abnahmekriterien: siehe Originalauftrag im Projekt-Chat (06.12.2026); vollständig abgebildet in der
Testmatrix des Berichts (Kap. 6).
