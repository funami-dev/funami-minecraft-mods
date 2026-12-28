# Karte: Hilden (NRW)

Die ganze Stadt innerhalb der Stadtgrenze (25,9 km²) im Maßstab 1:1 als fertige Welt für Minecraft 26.3.
Die Welt braucht keine Mod: den Ordner `Hilden` in den Ordner `saves` legen und starten.

## Woher die Daten kommen

| Was | Quelle | Lizenz |
|---|---|---|
| Straßen, Wege, Bahn, Gewässer, Flächen, Laternen, Bänke, Schilder, Bäume | OpenStreetMap | ODbL, „© OpenStreetMap-Mitwirkende“ |
| Gebäude mit echten Umrissen, Höhen und Dachformen | Geobasis NRW, LoD2 (Kacheln aus `funami-dev/dampf`) | Datenlizenz Deutschland Zero 2.0 |
| Gelände | Copernicus DEM GLO-30, an Höhenpunkten aus OSM ausgerichtet | Copernicus, siehe `LIESMICH.txt` in der Welt |

Erfunden sind Innenräume, Fensteraufteilung, die meisten Farben sowie die einzelnen Bäume in Wald, Parks und Gärten.
Hausnummern sowie Namen von Personen und Firmen kommen nicht vor.

## Neu bauen

```bash
pip install -r maps/hilden/requirements.txt
bash maps/hilden/fetch.sh daten
python3 maps/hilden/build.py --data daten --lod2 ../dampf/games/hilden/public/data --out Hilden
python3 maps/hilden/karte.py Hilden_karte karte.png   # Draufsicht
```

Der Bau dauert auf 4 Kernen etwa 4 Minuten. `--around x,z,radius` baut nur einen Ausschnitt,
`--cache datei` merkt sich die Vorbereitung.

| Datei | Aufgabe |
|---|---|
| `geo.py` | Daten laden, Gelände berechnen |
| `layers.py` | Wegenetz mit Brücken und Unterführungen, Schienen |
| `prepare.py` | Raster für die ganze Stadt: Boden, Wasser, Markierungen, Bewuchs |
| `houses.py` | Gebäude: Dach, Wände, Fenster, Geschosse, Türen |
| `things.py` | Laternen, Bänke, Haltestellen, Spielgeräte, Straßenschilder, Bäume |
| `build.py`, `mc.py` | Welt im Format von Minecraft 26.3 schreiben |

## Veröffentlichen

Der Workflow `hilden.yml` baut die Welt bei jeder Änderung in diesem Ordner und vergleicht sie mit `getestet.bin`
(Prüfsummen der im Spiel getesteten Welt). Auf `main` legt er das Release `hilden-v<VERSION>` an, falls es fehlt.
`VERSION` folgt SemVer: Patch für Korrekturen, Minor für neue Inhalte, Major für eine neue Minecraft-Version oder verschobene Koordinaten.
`hilden-v1` entspricht 1.0.0.
Für eine neue Fassung: Welt bauen und testen, mit `vergleich.py … --schreiben` festhalten, `VERSION` erhöhen.
Das Release wird nicht als „latest“ markiert, weil die Mod-Downloads darauf zeigen.
