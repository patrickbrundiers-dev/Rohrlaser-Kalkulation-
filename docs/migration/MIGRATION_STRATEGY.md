# Migrationsstrategie (M0)

## 1. Grundsatz: Strangler im eigenen Haus

Es gibt kein Alt- und Neusystem nebeneinander, sondern **ein Programm, dessen Innenleben schrittweise ersetzt wird**.
Jede Version bleibt ein vollständig nutzbares Produkt (Grundregel 1). Neue Bausteine entstehen in `programm/nextube/`,
alte Module werden erst still gelegt, wenn der Ersatz mit Referenzfällen bewiesen ist.

## 2. Ablauf je Baustein

1. **Analyse**: Funktionen, Aufrufer, Daten, Tests des alten Bausteins aufschreiben.
2. **Referenz sichern**: vorhandene Sollwerte prüfen, fehlende ergänzen (vor jeder Änderung).
3. **Neu bauen** hinter einer Schnittstelle; altes Modul wird Weiterleitung.
4. **Schattenbetrieb** wo Rechenwerte betroffen sind: beide Wege rechnen, Abweichungen ins Protokoll.
5. **Umschalten** per Einstellung, Rückweg bleibt eine Version lang.
6. **Aufräumen**: alter Code entfernt, `update.FRUEHERE_MODULE` gepflegt, Anleitung aktualisiert.
7. **Prüfung** durch Codex (Prüfbericht), Abnahme durch Patrick auf Meilensteinebene.

## 3. Reihenfolge (angepasst an das Desktop-Zielbild)

| Stufe | Inhalt | Meilenstein |
|---|---|---|
| 1 | Bestandsanalyse, Architektur (dieses Paket) | M0 |
| 2 | Fundament: Paket `nextube`, Architekturtests, Schnittstellenbeschreibungen IF-1…IF-9, Golden Master mit Versionsstempel, Toleranztabelle | M1 |
| 3 | Server härten: laufender Plan S0–S10, Rechte serverseitig (SYS-001 Rest), Versionsspalten | M2 |
| 4 | Offline: Start ohne Server, Teilspiegel als Cache, Vorgangs-Warteschlange mit UUID | M3 |
| 5 | Kalkulations-Engine kapseln (Datenklassen, StammdatenStand, Versionsstempel), Längenbilanz A ↔ B | M4 |
| 6 | CAD-Engine: Aufrufprotokoll und Fehlercodes festschreiben, Speichergrenze je Prozess, Speichermessung große Baugruppen | M5 |
| 7 | Zentraler Dateispeicher nach SHA-256, Dokumentversionen, Speicherbereinigung | M6 |
| 8 | Update-Service zentral, Programm-/Schema-Verträglichkeit, Monitoring/zentrale Protokolle | M7 |
| 9 | Stabilisierung: Lasttest 50, Feldtest, Wiederherstellungsübung, Windows-Abnahme | M8 |
| 10 | Einführung Serverbetrieb als Standard, Schulung, Ordnerabgleich eingefroren | M9 |

## 4. Was ausdrücklich nicht passiert

Kein Neuschreiben in anderer Sprache, kein neues Repository, kein Entfernen bewährter Funktionen ohne Ersatz, keine
Datenmigration ohne Probe, keine Rechenänderung ohne Vorher/Nachher und Freigabe, keine Internetverbindung.
