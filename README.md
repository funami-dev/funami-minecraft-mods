# Funami Minecraft Mods

Alle meine Minecraft-Mods an einem Ort, für **Minecraft 26.3** mit **Fabric**.

## Download

| Mod | Was er macht | Wo installieren | Jar |
|---|---|---|---|
| **Funami Harvest** | Rechtsklick auf reife Pflanzen erntet sie und pflanzt sie neu | Server (oder Einzelspieler) | [Download](https://github.com/funami-dev/funami-minecraft-mods/releases/latest/download/funami-harvest.jar) |
| **Funami Tree Feller** | Schleichen + Stamm mit der Axt abbauen fällt den ganzen Baum | Server (oder Einzelspieler) | [Download](https://github.com/funami-dev/funami-minecraft-mods/releases/latest/download/funami-treefeller.jar) |
| **Funami Coffee** | Tasse und Kaffee: Trinken heilt ein halbes Herz, die Tasse bleibt übrig | Client **und** Server | [Download](https://github.com/funami-dev/funami-minecraft-mods/releases/latest/download/funami-coffee.jar) |
| **Funami Drone** | Drohne mit Kamera: mit dem Controller fliegen und durch die Kamera schauen | Client **und** Server | [Download](https://github.com/funami-dev/funami-minecraft-mods/releases/latest/download/funami-drone.jar) |
| **Funami Mole** | Maulwürfe graben 1×1-Tunnel, werfen Hügel auf und kommen vor allem nachts heraus | Client **und** Server | [Download](https://github.com/funami-dev/funami-minecraft-mods/releases/latest/download/funami-mole.jar) |
| **Funami Coords** | Zeigt Koordinaten und Blickrichtung oben links, Taste `H` schaltet um | Client | [Download](https://github.com/funami-dev/funami-minecraft-mods/releases/latest/download/funami-coords.jar) |

**Kaffee-Rezepte:** Tasse = 5 Ziegel in U-Form (oben links und rechts, unten drei). Kaffee = Tasse + Kakaobohnen.

**Drohne:** Hinstellen, Controller in die Hand, Rechtsklick. WASD fliegt, Leertaste steigt, Shift sinkt, Strg ist der Sportmodus, `R` holt sie zurück, Rechtsklick beendet den Flug.
Reichweite 100 Blöcke, der Akku hält 5 Minuten. Rechtsklick mit Redstone auf die Drohne lädt 20 %.

**Drohnen-Rezepte** (Reihen von oben nach unten):

| Drohne | Controller |
|---|---|
| Kupferbarren, leer, Kupferbarren | leer, Blitzableiter, leer |
| Eisenbarren, Redstoneblock, Eisenbarren | Eisenbarren, Glasscheibe, Eisenbarren |
| Kupferbarren, Glasscheibe, Kupferbarren | Eisenbarren, Redstone, Eisenbarren |

Ältere Versionen: [Releases](https://github.com/funami-dev/funami-minecraft-mods/releases)

## Installieren

1. [Fabric Loader](https://fabricmc.net/use/installer/) für Minecraft 26.3 installieren.
2. [Fabric API](https://modrinth.com/mod/fabric-api) für 26.3 herunterladen.
3. Fabric API und die gewünschten Jars in den Ordner `mods` legen (Mac: `~/Library/Application Support/minecraft/mods`).
4. Im Launcher das Fabric-Profil starten.

## Entwickeln

Benötigt Java 25.

```sh
./gradlew build collectJars          # alle Jars nach build/jars/
./gradlew :funami-harvest:runClient  # Minecraft mit einem Mod starten
```

### Neuer Mod

1. Einen Ordner in `mods/` kopieren und umbenennen. Der Ordnername wird der Name der Jar.
2. In `src/main/resources/fabric.mod.json` `id`, `name`, `description` und `entrypoints` anpassen.
3. Java-Paket und Klasse umbenennen.
4. Den Mod oben in die Tabelle eintragen.

Der Build findet neue Ordner automatisch.

### Neues Release

`version` in `gradle.properties` erhöhen und auf `main` pushen. GitHub Actions baut die Jars und legt das Release an.

### Andere Minecraft-Version

`minecraft_version` und `fabric_api_version` in `gradle.properties` ändern. Passende Werte stehen auf [fabricmc.net/develop](https://fabricmc.net/develop).

## Karten

[Hilden](maps/hilden/README.md): die ganze Stadt im Maßstab 1:1 als fertige Welt, berechnet aus offenen Geodaten.
