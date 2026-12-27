#!/bin/bash
# Auf der VM ausführen, optional mit dem lokalen Testport. Kein Passwort als Argument angeben.
set -euo pipefail
host=iseproject11.informatik.htw-dresden.de
crt=/srv/leihliste/config/demo-tls/demo.crt
url="https://$host"
optionen=(--noproxy '*' --cacert "$crt" --connect-to "$host:443:127.0.0.1:${1:-443}"
  --connect-timeout 5 --max-time 15 --silent --show-error)

for pfad in / /api/inventory/typen/ /static/admin/css/base.css /media/probe.jpg; do
  code=$(curl "${optionen[@]}" --output /dev/null --write-out '%{http_code}' "$url$pfad")
  echo "Ohne Anmeldung $pfad -> $code"
  [[ "$code" == 401 ]] || exit 1
done

echo "Jetzt das Teampasswort nur an der curl-Abfrage eingeben."
curl "${optionen[@]}" --fail --user team "$url/api/inventory/typen/" |
  python3 -c '
import json
import sys
try:
    antwort = json.load(sys.stdin)
except ValueError:
    sys.exit("Keine gültige JSON-Antwort. Die curl-Meldung prüfen.")
if not isinstance(antwort.get("results"), list) or not isinstance(antwort.get("count"), int):
    sys.exit("Unerwartete API-Antwort")
print("Authentifizierter API-Abruf erfolgreich. Gegenstandstypen:", antwort["count"])
'
