#!/bin/bash
# Tägliche Sicherung der Leihliste-Demo auf der HTW-VM (#227).
set -euo pipefail
umask 077
export LC_ALL=C

basis=/srv/leihliste
ziel="$basis/backups/automatisch"
db=leihliste-demo-datenbank-1
backend=leihliste-demo-backend-1
phase=Vorbereitung
trap 'echo "Fehler bei $phase (Zeile $LINENO)." >&2' ERR

mkdir -p -m 700 "$ziel"
cd "$ziel"
exec 9<.
flock -n 9 || { echo "Eine Sicherung läuft bereits." >&2; exit 1; }

# Erst das vollständige, geprüfte Verzeichnis wird als Sicherung sichtbar.
temp=$(mktemp -d ".lauf-$(date -u +%Y%m%d-%H%M%S)-XXXXXX")
trap 'if [[ -n "$temp" ]]; then rm -rf -- "$temp"; fi' EXIT
trap 'exit 1' HUP INT TERM
fertig="auto-${temp#.lauf-}"
install -m 600 "$basis/config/demo.env" "$temp/demo.env"
git -C "$basis/app" rev-parse --verify HEAD > "$temp/commit.txt"

phase=Datenbankexport
echo "Sichere die Demo-Datenbank."
timeout -k 10s 180s docker exec "$db" sh -ec '
  test "$MARIADB_DATABASE" = leihliste_demo
  umask 077
  cfg=$(mktemp /dev/shm/leihliste.XXXXXX)
  trap "rm -f -- $cfg" EXIT
  printf "[client]\nuser=%s\npassword=%s\n" "$MARIADB_USER" "$MARIADB_PASSWORD" > "$cfg"
  mariadb-dump --defaults-file="$cfg" --single-transaction --quick "$MARIADB_DATABASE"
' </dev/null | gzip > "$temp/datenbank.sql.gz"

phase=Medienarchiv
echo "Sichere die hochgeladenen Dateien."
timeout -k 10s 300s docker exec "$backend" tar -C /app/media -czf - . \
  </dev/null > "$temp/medien.tar.gz"

phase=Integritaetspruefung
(
  cd "$temp"
  gzip -t datenbank.sql.gz
  # Kein grep -q in dieser Pipeline, damit gzip die gesamte Datei liest.
  tabellen=$(gzip -dc datenbank.sql.gz | grep -c '^CREATE TABLE ')
  echo "Exportierte Tabellen: $tabellen"
  gzip -t medien.tar.gz
  tar -tzf medien.tar.gz >/dev/null
  test -s demo.env
  sha256sum datenbank.sql.gz medien.tar.gz demo.env commit.txt > SHA256SUMS
  sha256sum -c SHA256SUMS
)
mv -T -- "$temp" "$fertig"
temp=""
echo "Sicherung abgeschlossen: $ziel/$fertig"

# Erst nach erfolgreicher Sicherung alte automatische Stände entfernen.
# Manuelle Sicherungen im übergeordneten Ordner bleiben unangetastet.
phase=Aufbewahrung
grenze=$(date -u -d '7 days ago' +%Y%m%d-%H%M%S)
for alt in auto-*; do
  [[ "$alt" =~ ^auto-([0-9]{8}-[0-9]{6})-[A-Za-z0-9]{6}$ ]] || continue
  [[ "${BASH_REMATCH[1]}" < "$grenze" ]] || continue
  [[ -d "$alt" && ! -L "$alt" && -f "$alt/SHA256SUMS" ]] || continue
  echo "Entferne abgelaufenen automatischen Stand: $alt"
  rm -f -- "$alt"/{datenbank.sql.gz,medien.tar.gz,commit.txt,demo.env,SHA256SUMS}
  rmdir -- "$alt"
done
