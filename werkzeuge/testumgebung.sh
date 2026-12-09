#!/usr/bin/env bash
# Reproduzierbare Testumgebung unter Linux (Auftrag C-2026-001, Paket 0, 03.12.2026).
#
# Baut dieselbe Umgebung wie der Workflow paket.yml (Python 3.12, feste Paketversionen aus den requirements-Dateien,
# PostgreSQL 16, Qt-Systembibliotheken für offscreen) in einem eigenen venv und startet Tests über werkzeuge/mit_pg.py.
# Als root (Cloud-Container) laufen die Tests als Benutzer nobody, denn initdb verweigert root.
#
#   werkzeuge/testumgebung.sh einrichten            # venv anlegen bzw. auffrischen, Systempakete prüfen/installieren
#   werkzeuge/testumgebung.sh pruefen               # nur prüfen, was fehlt (ändert nichts)
#   werkzeuge/testumgebung.sh test tests/test_x.py  # eine Testdatei direkt (mit eigenem PostgreSQL-Prüfserver)
#   werkzeuge/testumgebung.sh alle --nur muster     # tests/alle.py mit beliebigen Argumenten
#
# Umgebungsvariablen: RL_VENV (Vorgabe /opt/rl-venv; muss für nobody lesbar sein, also nicht unter /root oder dem
# Scratchpad), RL_PYTHON (Vorgabe python3.12), ROHRLASER_PG_BIN (Vorgabe /usr/lib/postgresql/16/bin).
# Häufige Umgebungsfehler, die das Skript abfängt (Analyse A-2026-001, T1-T4): fehlendes olefile (.msg nicht lesbar),
# fehlendes PySide6 bzw. libEGL (Qt startet nicht), fehlendes cadquery-ocp (STEP-Messung; ohne sie bleibt z. B.
# tests/test_mail.py an einer Meldung „STEP-Import.exe wurde nicht gefunden“ hängen), Lauf als root (initdb).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${RL_VENV:-/opt/rl-venv}"
PY="${RL_PYTHON:-python3.12}"
export ROHRLASER_PG_BIN="${ROHRLASER_PG_BIN:-/usr/lib/postgresql/16/bin}"
# wie paket.yml (Jobs teil/pruefen), ohne Tesseract/Xvfb: die braucht nur ein Teil der Tests
# xvfb, Mesa und libxcb-*: OpenGL-Teile von test_ansicht_gl/test_schnittkoerper (Qt-Plattform xcb), wie in der CI
APT_PAKETE=(libegl1 libxkbcommon0 libgl1 libfontconfig1 poppler-utils postgresql-16 xvfb libgl1-mesa-dri libglx-mesa0
            libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxkbcommon-x11-0)
MODULE=(olefile PySide6 reportlab psycopg cryptography pypdfium2 OCP)

fehlt_apt() {
  local f=()
  for p in "${APT_PAKETE[@]}"; do dpkg -s "$p" >/dev/null 2>&1 || f+=("$p"); done
  echo "${f[@]:-}"
}

pruefen() {
  local gut=0
  command -v "$PY" >/dev/null || { echo "FEHLT  $PY (Python 3.12 wie im Workflow)"; gut=1; }
  [ -x "$ROHRLASER_PG_BIN/initdb" ] || { echo "FEHLT  PostgreSQL 16 ($ROHRLASER_PG_BIN/initdb)"; gut=1; }
  local a; a="$(fehlt_apt)"
  [ -z "$a" ] || { echo "FEHLT  Systempakete: $a"; gut=1; }
  if [ -x "$VENV/bin/python" ]; then
    "$VENV/bin/python" - "${MODULE[@]}" <<'EOF' || gut=1
import importlib.util, sys
fehlt = [m for m in sys.argv[1:] if importlib.util.find_spec(m) is None]
print("FEHLT  Python-Pakete im venv: " + ", ".join(fehlt) if fehlt else "OK     Python-Pakete im venv")
sys.exit(1 if fehlt else 0)
EOF
    # falsche Python-Version im venv ist ein Fehler, keine Warnung (Codex #774): sonst liefen die Tests still mit
    # einem anderen Interpreter als im Workflow; Abhilfe: venv löschen und „einrichten“ neu aufrufen
    "$VENV/bin/python" -c 'import sys; v = sys.version_info[:2]; print("OK     Python %d.%d" % v if v == (3, 12) else "FEHLT  Python 3.12 im venv (gefunden %d.%d): venv löschen und neu einrichten" % v); sys.exit(v != (3, 12))' || gut=1
  else
    echo "FEHLT  venv $VENV"; gut=1
  fi
  [ "$gut" = 0 ] && echo "Testumgebung vollständig."
  return "$gut"
}

einrichten() {
  local a; a="$(fehlt_apt)"
  if [ -n "$a" ]; then
    if [ "$(id -u)" = 0 ]; then
      apt-get install -y --no-install-recommends $a || { apt-get update && apt-get install -y --no-install-recommends $a; }
    else
      echo "Bitte installieren: sudo apt-get install -y --no-install-recommends $a"; exit 1
    fi
  fi
  [ -x "$VENV/bin/python" ] || "$PY" -m venv "$VENV"
  "$VENV/bin/python" -m pip install -q --upgrade pip
  "$VENV/bin/python" -m pip install -q -r "$REPO/requirements.txt" -r "$REPO/programm/requirements.txt" \
    -r "$REPO/requirements-dev.txt"
  chmod -R a+rX "$VENV"
  pruefen
}

starten() {     # als nobody, wenn root (initdb verweigert root)
  local umg=(env HOME=/tmp QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 ROHRLASER_PG_BIN="$ROHRLASER_PG_BIN")
  cd "$REPO"
  if [ "$(id -u)" = 0 ]; then
    runuser -u nobody -- "${umg[@]}" "$VENV/bin/python" werkzeuge/mit_pg.py -- "$VENV/bin/python" "$@"
  else
    "${umg[@]}" "$VENV/bin/python" werkzeuge/mit_pg.py -- "$VENV/bin/python" "$@"
  fi
}

case "${1:-pruefen}" in
  einrichten) einrichten ;;
  pruefen) pruefen ;;
  test) shift; starten "$@" ;;
  alle) shift; starten tests/alle.py "$@" ;;
  *) echo "Aufruf: $0 einrichten|pruefen|test DATEI|alle [ARGUMENTE]"; exit 2 ;;
esac
