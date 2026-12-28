#!/bin/bash
# Holt die offenen Daten für die Hilden-Karte: OpenStreetMap (Overpass) und Gelände (Copernicus GLO-30).
# Die Gebäude (LoD2, Geobasis NRW) stammen aus dem Repo funami-dev/dampf, siehe README.
# Aufruf: bash maps/hilden/fetch.sh <arbeitsordner>
set -euo pipefail
OUT="${1:?Zielordner angeben}"
mkdir -p "$OUT"
BBOX=51.13,6.86,51.21,6.99
# Fester Datenstand, damit immer dieselbe Welt entsteht. Für neuere Daten STAND ändern.
STAND=2026-12-28T15:10:36Z
QUERY="[out:json][date:\"$STAND\"][timeout:180][maxsize:1000000000];
(
  nwr[~\"^(highway|building|building:part|landuse|natural|leisure|amenity|waterway|water|railway|barrier|man_made|power|historic|tourism|entrance|crossing|shop|emergency|advertising|playground|public_transport|bridge|sport|area:highway)\$\"~\".\"]($BBOX);
  rel[boundary=administrative][name=Hilden]($BBOX);
);
out geom qt;"
for try in $(seq 12); do
  if curl -fsS -m 300 -A "funami-map-builder/1.0" -H "Accept: application/json" \
      --data-urlencode "data=$QUERY" -o "$OUT/osm.json" https://overpass-api.de/api/interpreter; then
    break
  fi
  [ "$try" = 12 ] && exit 1
  sleep 60  # der Server ist oft kurz überlastet
done
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(len(d["elements"]), d.get("remark")); assert len(d["elements"]) > 10000' "$OUT/osm.json"
gzip -9 "$OUT/osm.json"
curl -fsS -o "$OUT/copernicus.tif" \
  https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N51_00_E006_00_DEM/Copernicus_DSM_COG_10_N51_00_E006_00_DEM.tif
ls -l "$OUT"
