# Entwickler-Ausweis (Zugangssystem Paket A)

Der Entwicklerzugang von NexTube beruht auf einem signierten **Entwickler-Ausweis**. Im Programm steht kein Passwort
und kein Prüfwert, nur der öffentliche Lizenzschlüssel (`programm/rohrlaser/lizenz_schluessel.py`). Code:
`programm/rohrlaser/zugang_ausweis.py`, Prüfung in `zugang_pruefstelle.py`, Tests `tests/test_zugang_kern.py`.

## Ausweis ausstellen (nur Patrick, Lizenz-Werkzeug)

**Im Fenster (ab 0.9.564):** Lizenz-Werkzeug starten, oben „Entwickler-Ausweis …“. Name, Laufzeit (12/24/36 Monate),
Umgebungen (Produktiv, Test, Entwicklung) und Zielordner wählen (Knopf „USB-Stick wählen …“, sonst
`Rohrlaser-Lizenz\Entwickler`), zweimal das Entwickler-Passwort eingeben, „Ausweis erstellen …“, danach das
Lizenz-Passwort. Der Einmalcode (Authenticator-App) wird nicht hier eingerichtet, sondern im Programm beim Hinterlegen
an einer Installation.

**Per Befehl:**

```
python werkzeuge/lizenz_werkzeug.py entwickler-ausweis [--name Patrick] [--monate 24]
       [--umgebung produktiv --umgebung test --umgebung entwicklung] [--installation ID]… [--ersetzt EW-…]
```

- Fragt das Lizenz-Passwort und zweimal das neue **Entwickler-Passwort** (mindestens 12 Zeichen). Das Passwort steht
  nirgends, auch nicht als Hash; es verschlüsselt nur den privaten Anmeldeschlüssel (scrypt 128 MB + AES-256-GCM).
- Ergebnis: `Rohrlaser-Lizenz\Entwickler\entwickler.ausweis` und ein Registereintrag `EW-JJJJ-NNNN`.
- Die Datei auf einen USB-Stick kopieren (Wurzel oder Ordner `NexTube\`). Eine zweite Kopie sicher verwahren.
- Ohne `--installation` gilt der Ausweis an allen Installationen; ohne `--umgebung` in Produktiv, Test und
  Entwicklung. Höchstlaufzeit 3 Jahre.

## Im Programm eingebaut (ohne Stick, ab 0.9.564)

Patrick 29.11.2026: „Ohne USB-Stick direkt im Programm hinterlegen“. Im Lizenz-Werkzeug beim Ausstellen den Haken
**Für das Programm** setzen (Befehl: `entwickler-ausweis --fuer-programm`). Das Passwort braucht dann mindestens
16 Zeichen, der Tresor ist absichtlich langsam (scrypt n=2^18, 256 MB, etwa 1 s je Versuch). Die Datei kommt als
`AUSWEIS = {…}` in `programm/rohrlaser/entwickler_eingebaut.py` und mit dem nächsten Update auf jede Installation.

- Anmeldefenster → Mit Entwickler-Ausweis … → nur das Passwort, an jeder Installation, auch nach Neuinstallation.
- Reihenfolge der Suche: USB-Stick, dann hinterlegt, dann eingebaut.
- Kein Passwort und kein Prüfwert im Programm, nur der verschlüsselte Schlüssel. Risiko: Jeder mit dem Programm kann
  offline Passwörter gegen die Datei probieren; dagegen helfen nur Länge und langsame Prüfung. Ein Einmalcode lässt
  sich ohne Server nicht sicher prüfen und entfällt bei diesem Weg.
- Das Programm nimmt einen eingebauten Ausweis mit schnellem Tresor nicht an und lehnt Passwörter unter 16 Zeichen ab.
- Eingebaut seit 0.9.570: EW-2026-0001 (Patrick, ausgestellt 29.11.2026, gültig bis 28.11.2029, alle Umgebungen).
  Ersatz: neuen Ausweis „Für das Programm“ ausstellen, Datei ersetzen, alte Nummer mit `sperren EW-2026-0001` sperren.
- Neues Passwort oder Verdacht: Ausweis sperren (Sperrliste), neuen Ausweis „Für das Programm“ ausstellen, Update.
- Hinterlegen an einer Installation geht weiter nur nach Anmeldung vom Stick.

## Anmelden (ab Paket C im Loginfenster)

- Stick einstecken, im Loginfenster „Entwickler“ wählen, Entwickler-Passwort eingeben. Der Stick ist der zweite Faktor.
- Optional einmal je Installation **hinterlegen** (nur mit dem Stick): danach reicht Passwort plus, wenn eingerichtet,
  Einmalcode aus der Authenticator-App. Ab 0.9.564 ist die Hinterlegung gegen Ändern gesichert (TOTP-Geheimnis mit
  einem Schlüssel aus dem geöffneten Ausweis verschlüsselt, Angabe „mit Einmalcode“ mitgesichert); Hinterlegungen
  aus 0.9.559–0.9.563 gelten nicht mehr und werden einmal neu hinterlegt.
- Vollzugriff auf alles, auch ohne Platzlizenz und im Lesemodus (ab 0.9.564 hebt die Entwickler-Sitzung den Lesemodus
  der Lizenzstelle wirklich auf und schaltet alle Module frei; nach dem Abmelden gilt wieder die Lizenz); Abmeldung nach 15 Minuten ohne Eingabe; jede
  Anmeldung und jeder Zugriff steht im Sicherheitsprotokoll (ohne Passwort).

## Verlust oder Verdacht

1. `lizenz_werkzeug.py sperren EW-JJJJ-NNNN` und die Sperrliste wie gewohnt hochladen.
2. Neuen Ausweis mit `--ersetzt EW-JJJJ-NNNN` ausstellen.

Passwort ändern geht im Programm (neuer Tresor, Stand + 1); jede Installation nimmt danach keine ältere Kopie mit dem
alten Passwort mehr an.

## Was der Ausweis ersetzt

Den Entwicklerzugang mit festem Prüfwert (`entwickler.py`, `VERIFIZIERER`) aus PR #703. Er wurde dort leer (= aus)
gemergt und ist seit 0.9.556 vollständig entfernt (Modul, Haken in Start-Login und Einstellungen,
Werkzeug-Befehl `entwickler-schluessel`). Bis das neue Anmeldefenster (Paket C) den Ausweis einbindet, gibt es
keinen Entwicklerzugang im Programm.
