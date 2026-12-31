#!/usr/bin/env bash
# Systempakete für die Tests in der CI: age und die Bibliotheken der drei Browser (#347).
#
# Der Paketspiegel der GitHub-Rechner liefert zeitweise nur 25 bis 70 kB/s (actions/runner-images#14823). apt bricht dabei
# nie ab, weil seine Zeitgrenze nur bei völliger Stille greift; 140 MB dauern dann länger als die 30 Minuten des Jobs.
# Deshalb: liegen die Pakete im Zwischenspeicher ($1), wird ohne Netz installiert. Sonst wird mit Zeitgrenze geladen und
# nach einem Fehlschlag der erste Spiegel aus der Liste genommen; fertig geladene Pakete bleiben für den nächsten Versuch.
# Wiederholt wird nur das Laden, nie ein Test.
set -euo pipefail

ablage=$1
versuche=${VERSUCHE:-3}
grenze=${GRENZE:-150}
spiegel=${SPIEGEL:-/etc/apt/apt-mirrors.txt}
einstellung=${EINSTELLUNG:-/etc/apt/apt.conf.d/99-nur-laden}
browser=(chromium firefox webkit)

laden() {
  # Als root unter `timeout`, damit am Ende der Frist auch apt selbst endet und seine Sperre freigibt.
  sudo env "LD_LIBRARY_PATH=${LD_LIBRARY_PATH:-}" timeout -k 10 "$grenze" "$(command -v python)" -m playwright install-deps "${browser[@]}" &&
    sudo timeout -k 10 60 apt-get install -y --no-install-recommends age
}

installieren() {
  # Mit leerem Paketverzeichnis kennt apt nur die Dateien der Ablage und greift nie auf das Netz zu; sonst zöge es dieselbe
  # Fassung aus dem Spiegel vor. Fehlt ein Paket, scheitert der Schritt sofort.
  local leer
  leer=$(mktemp -d)
  sudo apt-get install -y --no-install-recommends -o "Dir::State::Lists=$leer" "$ablage"/*.deb
}

if compgen -G "$ablage/*.deb" > /dev/null; then
  echo "Systempakete aus dem Zwischenspeicher, ohne Netz."
  installieren
  exit
fi

mkdir -p "$ablage/partial"
printf 'APT::Get::Download-Only "true";\nDir::Cache::archives "%s";\n' "$ablage" | sudo tee "$einstellung" > /dev/null
geladen=
for ((n = 1; n <= versuche; n++)); do
  if laden; then geladen=1; break; fi
  echo "::warning::Systempakete: Versuch $n von $versuche nicht in $grenze Sekunden geladen oder gescheitert."
  # Nur solange danach noch das Hauptarchiv übrig ist; der letzte Eintrag (security) führt nicht alle Pakete.
  if grep -q 'priority:1$' "$spiegel" 2> /dev/null; then sudo sed -i.alt '/priority:1$/d' "$spiegel"; fi
done
sudo rm -rf "$einstellung" "$ablage/partial" "$ablage/lock"
if [ -z "$geladen" ]; then
  sudo rm -rf "$ablage"
  echo "::error::Systempakete nicht ladbar: Paketspiegel zu langsam oder nicht erreichbar, kein Testfehler."
  exit 1
fi
installieren
