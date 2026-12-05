# Repository privat stellen – Checkliste für Patrick (C-2026-006 P3 und P5)

Alles hier klickt Patrick; die KI darf Tarif, Abrechnung, Sichtbarkeit, Variablen und Runner nicht ändern.
Reihenfolge einhalten. Jeder Schritt lässt sich zurücknehmen.

## P3 Tarif und Budget

1. Settings (Konto) → Billing and licensing → Plans: Tarif ablesen. Ist es **Free**, auf **GitHub Pro**
   wechseln (Rulesets wie „main schützen“ wirken in privaten Repos erst ab Pro).
2. Billing and licensing → Payment information: Zahlungsmittel hinterlegen (ohne Zahlungsmittel stoppt Actions,
   sobald das Guthaben von 18 USD im Monat verbraucht ist).
3. Billing and licensing → Budgets and alerts → New budget: Produkt **Actions**, 30 USD/Monat, „Stop usage when
   budget limit is reached“ an, Warnung bei 75 % und 90 % an.
4. Tarif und Budget in `A-2026-009` Abschnitt Tarif nachtragen lassen (Claude ergänzt nach deiner Nachricht).

## P4 Runner (vor P5 oder direkt danach)

Nach [RUNNER_ANLEITUNG.md](RUNNER_ANLEITUNG.md). Ohne Runner kostet privat geschätzt 216 USD/Monat (Variante B),
mit Runner etwa 14 USD.

## P5 Privat stellen

Vorher prüfen (alles muss Ja sein):

- [ ] Ein Sammel-Release lief über den zweiten Freigabeweg (`freigabe_lauf`) und ist in `aktuell` angekommen.
- [ ] Pro aktiv, Budget gesetzt (P3).
- [ ] Kein Release-Lauf wartet gerade auf „Review deployments“.

Umstellen: Repository → Settings → General → ganz unten *Danger Zone* → **Change visibility** → Private.
(Das Updates-Repository `Rohrlaser-Updates` bleibt öffentlich, darüber laden die PCs die `.rlupdate`.)

Danach am selben Tag prüfen:

- [ ] Ein PR von Claude: `tests` läuft (mit Runner: Job-Protokoll zeigt `rl-ci-…`).
- [ ] Copilot: einen kleinen Auftrag als Issue zuweisen, Copilot öffnet einen PR.
- [ ] Codex: eine Review-Anfrage an einem PR wird beantwortet.
- [ ] Dependabot: Insights → Dependency graph → Dependabot zeigt keinen Fehler.
- [ ] Settings → Rules → Rulesets: „main schützen“ ist **Active**.
- [ ] Nach einer Woche: Billing → Usage, Actions ≤ 18 USD (bzw. im Budget).

Rückweg: dieselbe Stelle, **Change visibility** → Public. Der automatische Release-Weg mit Environment-Reviewer
funktioniert dann wieder.

Hinweis: Klone und Forks aus der öffentlichen Zeit bleiben bei den Leuten, die sie gemacht haben.
