#!/bin/bash
# Erkundet, welche Datensätze erreichbar sind.
set -uo pipefail
OUT="${1:?Zielordner angeben}"; mkdir -p "$OUT"; cd "$OUT"
B=https://www.opengeodata.nrw.de/produkte/geobasis
get() { curl -sL -m 45 --connect-timeout 15 -o "$1" -w "$1 %{http_code} %{size_download} %{time_total}s %{errormsg} $2\n" "$2" >> status.txt; }
get nrw_hm "$B/hm/index.json" &
get nrw_dgm "$B/hm/dgm1_tiff/dgm1_tiff/index.json" &
get nrw_ndom "$B/hm/ndom50_tiff/ndom50_tiff/index.json" &
get nrw_lod2 "$B/3dg/lod2_gml/lod2_gml/LoD2_32_355_5670_1_NW.gml" &
get nrw_dop "$B/lusat/akt/dop/dop_jp2_f10/index.json" &
get wcs_dgm "https://www.wcs.nrw.de/geobasis/wcs_nw_dgm?SERVICE=WCS&REQUEST=GetCapabilities&VERSION=2.0.1" &
get wcs_dom "https://www.wcs.nrw.de/geobasis/wcs_nw_dom?SERVICE=WCS&REQUEST=GetCapabilities&VERSION=2.0.1" &
get wms_dop "https://www.wms.nrw.de/geobasis/wms_nw_dop?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0" &
get geofabrik "https://download.geofabrik.de/europe/germany/nordrhein-westfalen/duesseldorf-regbez-updates/state.txt" &
get overpass "https://overpass-api.de/api/interpreter?data=%5Bout%3Ajson%5D%3Brel%5Bname%3DHilden%5D%5Bboundary%3Dadministrative%5D%3Bout%20ids%3B" &
get overture "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/?list-type=2&delimiter=/&prefix=release/" &
get copdem "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N51_00_E006_00_DEM/Copernicus_DSM_COG_10_N51_00_E006_00_DEM.tif" &
wait
for f in nrw_* wcs_* wms_*; do
  [ -s "$f" ] || continue
  grep -oE '[^"<> /]*32_?35[0-9]_?56(6|7)[0-9][^"<> ]*' "$f" | sort -u > "$f.hilden"
  [ "$(stat -c %s "$f")" -gt 300000 ] && head -c 3000 "$f" > "$f.head" && rm "$f"
done
cat status.txt
