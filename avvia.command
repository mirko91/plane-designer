#!/bin/bash
# macOS: double-click to start. The first start installs the libraries, later ones open at once.
cd "$(dirname "$0")" || exit 1
AMB="$HOME/Library/Application Support/Plane Designer/ambiente"
FIRMA="$AMB/requirements.installati"
case "$(defaults read -g AppleLanguages 2>/dev/null | sed -n 2p)" in
  *it*) SERVE="Serve Python tra 3.11 e 3.14. Scaricalo da https://www.python.org/downloads/macos/ e riapri questo file."
        PRIMO="Primo avvio: installo le librerie. Servono internet e qualche minuto."
        NO="Installazione non riuscita: il motivo è nel messaggio qui sopra."; ERRORE="Il programma si è chiuso con un errore."; INVIO="Premi Invio per chiudere." ;;
  *de*) SERVE="Benötigt wird Python 3.11 bis 3.14. Lade es von https://www.python.org/downloads/macos/ und öffne diese Datei erneut."
        PRIMO="Erster Start: Die Bibliotheken werden installiert. Dafür sind Internet und einige Minuten nötig."
        NO="Installation fehlgeschlagen: Der Grund steht in der Meldung oben."; ERRORE="Das Programm wurde mit einem Fehler beendet."; INVIO="Zum Schließen Eingabetaste drücken." ;;
  *)    SERVE="Python 3.11 to 3.14 is needed. Download it from https://www.python.org/downloads/macos/ and open this file again."
        PRIMO="First start: installing the libraries. This needs an internet connection and a few minutes."
        NO="Installation failed: see the message above for the reason."; ERRORE="The program closed with an error."; INVIO="Press Return to close." ;;
esac
fine() { echo "$1"; read -r -p "$INVIO"; exit 1; }

if [ ! -x "$AMB/bin/python" ] || ! cmp -s requirements.txt "$FIRMA"; then
  PY=""
  for v in 3.13 3.12 3.11 3.14; do
    for c in "python$v" "/opt/homebrew/bin/python$v" "/usr/local/bin/python$v" "/Library/Frameworks/Python.framework/Versions/$v/bin/python$v"; do
      if command -v "$c" >/dev/null 2>&1; then PY="$c"; break 2; fi
    done
  done
  [ -n "$PY" ] || fine "$SERVE"
  echo "$PRIMO"
  mkdir -p "$(dirname "$AMB")"
  { "$PY" -m venv --clear "$AMB" && "$AMB/bin/python" -m pip install --upgrade pip -q && "$AMB/bin/python" -m pip install -r requirements.txt; } || fine "$NO"
  cp requirements.txt "$FIRMA"
fi
"$AMB/bin/python" -m planedesigner || fine "$ERRORE"
