# IF-4 Notbetrieb/Offline ↔ Server – Version 1.0

Ist (`notbetrieb.py`, Konzept `docs/notbetrieb/KONZEPT_0212.md`):

- Spiegel: `pg_dump -Fc` vom Server mit dem Login des Mitarbeiters, alle 2 h, SHA-256 + Angaben, 2 behalten.
- Notbetrieb: Arbeitsdatenbank im eingebetteten PostgreSQL aus dem Spiegel; vorläufige Nummern `V-<Kürzel>-n`.
- Rückübertragung je Angebot (`uid`) über drei Fingerabdrücke (Basis, Notbetrieb, Server): unverändert / schon
  übertragen / ersetzen / Konflikt (beide Fassungen als JSON in `Daten/Notbetrieb/Konflikte`).
- Offline-Anmeldung 14 Tage (scrypt-Prüfwert, DPAPI).

Geplant (M3, auf Basis Serverbetrieb-Plan S2/S4): Vorgang je Änderung mit UUID, Zeit, Benutzer, Objekt, Basis-Version,
Inhalt; genau einmal anwenden (UUID als Schlüssel); Start ohne Server mit Teilspiegel. Das Format der Vorgänge wird aus
S2 übernommen und hier als Version 2.0 beschrieben.
