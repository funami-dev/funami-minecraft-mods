#!/bin/bash
# Erkundet, welche Datensätze erreichbar sind.
set -uo pipefail
OUT="${1:?Zielordner angeben}"; mkdir -p "$OUT"; cd "$OUT"
B=https://www.opengeodata.nrw.de/produkte/geobasis
for p in "" hm hm/dgm1_tiff hm/dgm1_tiff/dgm1_tiff hm/ndom50_tiff hm/ndom50_tiff/ndom50_tiff hm/dom1_tiff hm/dom1_tiff/dom1_tiff hm/3dm_l_las lusat lusat/akt lusat/akt/dop lusat/akt/dop/dop_jp2_f10 lusat/dop lk lk/akt; do
  for f in index.json index.xml ""; do
    n="$(echo "$p" | tr / _)__${f:-dir}"
    curl -sL -m 60 -w "$p/$f %{http_code} %{size_download} %{content_type}\n" -o "$n" "$B/$p/$f" >> status.txt
  done
done
curl -sIL -m 60 https://download.geofabrik.de/europe/germany/nordrhein-westfalen/duesseldorf-regbez-latest.osm.pbf >> status.txt
curl -s -m 60 https://overpass-api.de/api/status >> status.txt
find . -size +300k -exec sh -c 'grep -oE "[^\"<> ]*32_35[0-9]_56(6|7)[0-9][^\"<> ]*" "$1" | sort -u > "$1.hilden"; head -c 3000 "$1" > "$1.head"; rm "$1"' _ {} \;
cat status.txt
