# Eigener Test-Runner (C-2026-006 P4)

Gilt erst, wenn das Repository privat ist. Solange es öffentlich ist, nutzen die Workflows den eigenen Runner **nie**:
öffentliche Repos sind auf GitHub-Runnern gratis, und auf einem eigenen Runner könnte fremder Code aus Fork-PRs laufen.

## Was dort läuft und was nie

| Läuft auf dem eigenen Runner | Läuft immer bei GitHub |
|---|---|
| `paket.yml`: `teil` (1–3), `pruefen` | `paket.yml`: `tests` (Zusammenfassung), `meldung`, `windows`, `produktiv`, `auslastung` |
| `pruefung.yml`: `postgres`, `abdeckung` | `pruefung.yml`: `aenderungen`, `abhaengigkeiten`; `auslastung.yml`, `fenster-windows.yml` |

Keiner der Jobs auf dem eigenen Runner bekommt ein Secret (`tests/test_release_pruefen.py` prüft das). Signieren,
Bauen für Windows und Veröffentlichen bleiben bei GitHub.

Umschaltung: In jedem dieser Jobs steht
`runs-on: ${{ (github.event.repository.private && vars.CI_RUNNER) || 'ubuntu-24.04' }}`.
Der eigene Runner wird nur genutzt, wenn das Repository privat ist **und** die Repository-Variable `CI_RUNNER` gesetzt
ist. Ist der Runner aus oder kaputt: Variable löschen, dann läuft alles wieder bei GitHub (kostet Minuten).

## Rechner

- Eigene Linux-VM, **nicht im Firmennetz**: eigener Cloud-Server (z. B. 8 Kerne, 16 GB RAM, 100 GB SSD) oder eigenes
  VLAN ohne Route zu Firmen-PCs, Server, PROfirst/PPEASE und Netzlaufwerken.
- Ubuntu Server 24.04, automatische Sicherheitsupdates an, kein anderer Dienst, kein Konto außer dem Admin.
- Firewall: eingehend nichts außer SSH vom Admin; ausgehend nur HTTPS/HTTP zu `github.com`, `api.github.com` (Anmelde-Code im Skript),
  `*.githubusercontent.com`,
  `*.actions.githubusercontent.com`, `*.blob.core.windows.net` (Artefakte/Cache), Ubuntu-Spiegel und PyPI.
- Docker Engine aus dem Ubuntu-Paket (`sudo apt install docker.io`).

## Frische Umgebung je Job

Jeder Job läuft in einem neuen Container, der danach gelöscht wird (`--ephemeral`: der Runner nimmt genau einen Job an
und meldet sich dann ab). Damit bleibt von einem PR nichts für den nächsten liegen.

1. Ordner `/opt/rl-runner` anlegen, darin `Dockerfile`:

   ```dockerfile
   FROM ubuntu:24.04
   ARG RUNNER_VERSION=2.338.2
   RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl sudo git jq \
         python3 python3-pip libegl1 libxkbcommon0 poppler-utils postgresql-16 fonts-dejavu-core \
         tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng xvfb libgl1-mesa-dri libglx-mesa0 libxcb-cursor0 \
         libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 \
         libxcb-xkb1 libxkbcommon-x11-0 \
    && useradd -m runner && echo 'runner ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/runner \
    && mkdir /home/runner/r && cd /home/runner/r \
    && curl -fsSL -o r.tgz https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz \
    && tar xzf r.tgz && rm r.tgz && ./bin/installdependencies.sh && chown -R runner /home/runner
   USER runner
   WORKDIR /home/runner/r
   ```

   `RUNNER_VERSION` auf die aktuelle Version von <https://github.com/actions/runner/releases> setzen. Die Pakete
   sind vorinstalliert, damit `apt-get install` in den Jobs schnell durchläuft.

2. Bauen: `sudo docker build -t rl-runner /opt/rl-runner` (nach Runner- oder Paket-Updates monatlich neu bauen).

3. Zugang zum Anmelden: auf GitHub ein **fine-grained Token** nur für dieses Repository mit
   Recht *Administration: Read and write* (damit holt das Skript je Job einen Anmelde-Code). Als
   `/opt/rl-runner/token` speichern, `sudo chmod 600`, Besitzer root. Ablaufdatum setzen (max. 1 Jahr) und im
   Kalender vormerken. Das Token kommt **nie** in den Container.

4. `/opt/rl-runner/schleife.sh` (eine Instanz je gewünschtem parallelen Job, empfohlen 3):

   ```bash
   #!/bin/bash
   # Startet immer wieder einen frischen Container, der genau einen Job annimmt.
   REPO=patrickbrundiers-dev/Rohrlaser-Kalkulation-
   NAME=rl-ci-$1
   while true; do
     CODE=$(curl -fsS -X POST -H "Authorization: Bearer $(cat /opt/rl-runner/token)" \
            -H "Accept: application/vnd.github+json" \
            https://api.github.com/repos/$REPO/actions/runners/registration-token | jq -r .token)
     [ -z "$CODE" ] || [ "$CODE" = null ] && { sleep 60; continue; }
     docker run --rm --name "$NAME" --cpus 2.5 --memory 5g rl-runner bash -c \
       "./config.sh --unattended --ephemeral --replace --url https://github.com/$REPO --token $CODE \
          --name $NAME-\$(date +%s) --labels rohrlaser-ci --no-default-labels && ./run.sh"
     sleep 5
   done
   ```

5. Als Dienst: `/etc/systemd/system/rl-runner@.service`

   ```ini
   [Unit]
   Description=Rohrlaser Test-Runner %i
   After=docker.service
   Requires=docker.service
   [Service]
   ExecStart=/bin/bash /opt/rl-runner/schleife.sh %i
   Restart=always
   [Install]
   WantedBy=multi-user.target
   ```

   `sudo systemctl enable --now rl-runner@1 rl-runner@2 rl-runner@3`

6. Auf GitHub: Settings → Actions → Runners zeigt drei Runner mit Label `rohrlaser-ci`.
   Settings → Secrets and variables → Actions → Variables → **New repository variable** `CI_RUNNER` = `rohrlaser-ci`.

## Abnahme (aus C-2026-006)

- 10 PR-Läufe grün auf dem Runner, Teil 1–3 je ≤ 20 min (Laufzeit im Lauf unter „Jobs“).
- Im Job-Protokoll unter „Set up job“ steht der Runner-Name `rl-ci-…`; kein Secret im Job (Workflow-Test).
- Von der VM aus ist kein Firmenrechner erreichbar (`ping`/`nc` auf Server und Netzlaufwerk schlagen fehl).
- Variable `CI_RUNNER` einmal löschen: nächster Lauf läuft bei GitHub (Rückfall geprüft), danach wieder setzen.

## Betrieb

- Runner hängt oder Jobs warten lange in „Queued“: `sudo systemctl restart 'rl-runner@*'`; hilft das nicht,
  Variable `CI_RUNNER` löschen.
- Token läuft ab: neues Token anlegen, Datei ersetzen, Dienste neu starten.
- Nie Secrets, Signaturdateien, Lizenzschlüssel oder Firmendaten auf die VM legen.
