"""Baut die Minecraft-Welt „Hilden“ (26.3).

Aufruf: python3 build.py --data <ordner mit osm.json.gz, copernicus.tif> --lod2 <dampf>/games/hilden/public/data
                         --out <weltordner> [--around x,z,radius] [--cache datei]
"""
import argparse
import gzip
import math
import multiprocessing as mp
import os
import pickle
import shutil
import sys
import time

import numpy as np

import houses
import mc
import prepare as P
import things
from geo import D, W, X0, Z0

Y0, YS = 32, 192  # Schichten, die je Region dicht berechnet werden (y 32 … 223)
B = P.B
G = {}


def connected(name, wall=False):
    """16 Varianten nach Nachbarn (Bit 0 Ost, 1 West, 2 Süd, 3 Nord)"""
    out = []
    for k in range(16):
        e, w, s, n = (bool(k >> i & 1) for i in range(4))
        if wall:
            v = lambda q: "low" if q else "none"
            up = k not in (3, 12)
            out.append(B["%s[east=%s,north=%s,south=%s,up=%s,waterlogged=false,west=%s]" % (name, v(e), v(n), v(s), str(up).lower(), v(w))])
        else:
            v = lambda q: str(q).lower()
            out.append(B["%s[east=%s,north=%s,south=%s,waterlogged=false,west=%s]" % (name, v(e), v(n), v(s), v(w))])
    return np.array(out, "u2")


def region(r):
    rx, rz = r
    s = G
    N = 512
    x0, z0 = rx * N, rz * N
    M = 12  # Rand für Dinge, die herüberragen
    wx0, wz0 = max(x0 - M, X0), max(z0 - M, Z0)
    wx1, wz1 = min(x0 + N + M, X0 + W), min(z0 + N + M, Z0 + D)
    sl = (slice(z0 - Z0, z0 - Z0 + N), slice(x0 - X0, x0 - X0 + N))
    ins = s["inside"][sl]
    if not ins.any():
        return None
    H, S, C, WL = (s[k][sl] for k in ("H", "S", "C", "WL"))
    y = np.arange(Y0, Y0 + YS, dtype="i2")[:, None, None]
    V = np.zeros((YS, N, N), "u2")
    dirt, stone = B["dirt"], B["stone"]
    V[:] = np.where(y <= H - 4, stone, np.where(y <= H, dirt, 0))
    water = B["water[level=0]"]
    V[(y > H) & (y <= WL)] = water
    jj, ii = np.meshgrid(np.arange(N), np.arange(N))
    V[H - Y0, ii, jj] = S
    # Aufsatz: Stufen, Pflanzen
    up = np.where(s["SL"][sl], G["slab_of"][S], C)
    k = up > 0
    V[H[k] + 1 - Y0, ii[k], jj[k]] = up[k]
    k = s["plat"][sl]
    V[H[k] + 1 - Y0, ii[k], jj[k]] = B["smooth_stone"]

    def put(x, yy, z, b):
        x, yy, z = np.asarray(x) - x0, np.asarray(yy) - Y0, np.asarray(z) - z0
        k = (x >= 0) & (x < N) & (z >= 0) & (z < N) & (yy >= 0) & (yy < YS)
        V[yy[k], z[k], x[k]] = b if np.ndim(b) == 0 else np.asarray(b)[k]

    def soft(x, yy, z, b, trunk):
        x, yy, z = x - x0, yy - Y0, z - z0
        k = (x >= 0) & (x < N) & (z >= 0) & (z < N) & (yy >= 0) & (yy < YS)
        x, yy, z, b = x[k], yy[k], z[k], b[k]
        old = V[yy, z, x]
        ok = (old == 0) | G["weak"][old] | (G["leafy"][old] & ~G["leafy"][b])
        V[yy[ok], z[ok], x[ok]] = b[ok]

    # Gebäude
    ids = np.unique(s["BID"][wz0 - Z0 : wz1 - Z0, wx0 - X0 : wx1 - X0])
    for i in ids[ids > 0]:
        houses.emit(s["plans"][i - 1], put, s["H"], s["BTOP"], s["PASS"], B)

    # Unterführungen
    gz, gx = np.mgrid[wz0:wz1, wx0:wx1]
    big = (slice(wz0 - Z0, wz1 - Z0), slice(wx0 - X0, wx1 - X0))
    Hb = s["H"][big].astype(int)
    TH = s["TH"][big]
    tm = TH > -900
    if tm.any():
        t = np.floor(np.where(tm, TH, 0) + 0.5).astype(int) - 1
        from scipy import ndimage as ndi
        lvl = ndi.maximum_filter(np.where(tm, t, -999), 3)
        ring = (lvl > -900) & ~tm
        for q in range(0, 5):
            k = ring & (lvl + q < Hb)
            put(gx[k], lvl[k] + q, gz[k], B["stone_bricks"])
        for q in range(1, 4):
            k = tm & (t + q <= Hb)
            put(gx[k], t[k] + q, gz[k], 0)
        k = tm & (t + 4 < Hb)
        put(gx[k], t[k] + 4, gz[k], np.where((gx[k] % 5 == 0) & (gz[k] % 5 == 0), B["sea_lantern"], B["stone_bricks"]))
        put(gx[tm], t[tm], gz[tm], B["polished_andesite"])

    # Brücken
    dm_all = []
    for n, (DH, DS) in enumerate(s["decks"]):
        d, ds = DH[big], DS[big]
        dm = (d > -900) & (ds > 0)
        dm_all.append((dm, d, ds))
        if not dm.any():
            continue
        h2 = np.round(np.where(dm, d, 0) * 2).astype(int)
        top = h2 // 2 - 1
        odd = (h2 % 2 == 1) & (G["slab_of"][ds] > 0)
        top = np.where(~odd & (h2 % 2 == 1), top + 1, top)
        k = dm & (top - 1 > Hb)
        put(gx[k], top[k] - 1, gz[k], B["smooth_stone"])
        put(gx[dm], top[dm], gz[dm], ds[dm])
        for q in range(1, 4):  # Weg über dem Deck frei halten (Dammkronen, Pflanzen)
            k = dm & (top + q <= Hb + 1)
            put(gx[k], top[k] + q, gz[k], 0)
        k = dm & odd
        put(gx[k], top[k] + 1, gz[k], G["slab_of"][ds][k])
        # Pfeiler
        k = dm & (gx % 9 == 0) & (gz % 9 == 0) & (top - Hb > 4) & (s["kind"][big] == 0) & (s["WL"][big] < -900) & (s["BID"][big] == 0)
        for a, b, lo, hi in zip(gx[k], gz[k], Hb[k] + 1, top[k] - 1):
            put(np.full(hi - lo, a), np.arange(lo, hi), np.full(hi - lo, b), B["smooth_stone"])
        # Geländer an offenen Kanten
        pad = np.pad(np.where(dm, top, -999), 1, constant_values=-999)
        gr = np.pad(Hb, 1, mode="edge")
        near = [(1, 2), (1, 0), (2, 1), (0, 1)]
        h, w = dm.shape
        edge = np.zeros_like(dm)
        for a, b in near:
            nb, ng = pad[a : a + h, b : b + w], gr[a : a + h, b : b + w]
            edge |= dm & (nb < top - 1) & (ng < top)
        e = np.pad(edge, 1)
        mask = sum((e[a : a + h, b : b + w].astype(int) << i) for i, (a, b) in enumerate(near))
        put(gx[edge], top[edge] + 1, gz[edge], G["railing"][mask[edge]])
        k = edge & odd
        put(gx[k], top[k] + 1, gz[k], ds[k])
        put(gx[k], top[k] + 2, gz[k], G["railing"][mask[k]])

    # Zäune
    LN, LH = s["LN"][big], s["LH"][big]
    if LN.any():
        conn = LN > 0
        q = np.pad(conn, 1) | (np.pad(s["BID"][big], 1) > 0)
        h, w = conn.shape
        mask = sum((q[a : a + h, b : b + w].astype(int) << i) for i, (a, b) in enumerate([(1, 2), (1, 0), (2, 1), (0, 1)]))
        for lvl in range(1, 6):
            for kind, table in ((P.FENCE, G["fence"]), (P.BARS, G["bars"]), (P.WALL, G["wall"])):
                k = (LN == kind) & (LH >= lvl)
                put(gx[k], Hb[k] + lvl, gz[k], table[mask[k]])
            k = (LN == P.HEDGE) & (LH >= lvl)
            put(gx[k], Hb[k] + lvl, gz[k], B["oak_leaves[distance=1,persistent=true,waterlogged=false]"])
            k = (LN == P.TALL) & (LH >= lvl)
            put(gx[k], Hb[k] + lvl, gz[k], B["stone_bricks"] if lvl == 1 else B["light_gray_concrete"])
        for a, b in np.argwhere(LN == P.GATE):
            ew = (mask[a, b] & 3) > 0
            put([gx[a, b]], [Hb[a, b] + 1], [gz[a, b]], B["oak_fence_gate[facing=%s,in_wall=false,open=true,powered=false]" % ("north" if ew else "east")])

    # Schienen
    q = s["rails"]
    k = (q[:, 0] >= x0) & (q[:, 0] < x0 + N) & (q[:, 2] >= z0) & (q[:, 2] < z0 + N)
    q = q[k]
    put(q[:, 0], q[:, 1], q[:, 2], q[:, 3])
    put(q[:, 0], q[:, 1] + 1, q[:, 2], 0)

    # Dinge
    ents = []
    fullH, fullS, fullSL = s["H"], s["S"], s["SL"]
    ground = lambda x, z: int(fullH[z - Z0, x - X0])

    def put1(x, yy, z, name):
        if x0 <= x < x0 + N and z0 <= z < z0 + N and Y0 <= yy < Y0 + YS:
            V[yy - Y0, z - z0, x - x0] = B[name]

    for o in s["objs"]:
        if wx0 <= o[1] < wx1 and wz0 <= o[2] < wz1:
            if fullSL[o[2] - Z0, o[1] - X0]:
                put1(o[1], ground(o[1], o[2]) + 1, o[2], "smooth_stone") if o[0] in ("sign", "lamp", "signal", "bus") else None
                g2 = lambda x, z: ground(x, z) + 1
                things.emit_thing(o, put1, g2 if o[0] in ("sign", "lamp", "signal", "bus") else ground, None, ents, B)
            else:
                things.emit_thing(o, put1, ground, None, ents, B)
    ents = [e for e in ents if x0 <= e["x"] < x0 + N and z0 <= e["z"] < z0 + N and B.names[V[e["y"] - Y0, e["z"] - z0, e["x"] - x0]].startswith("oak_sign")]

    # Bäume
    for i, (x, z, sp, size) in enumerate(s["trees"]):
        if not (wx0 <= x < wx1 and wz0 <= z < wz1):
            continue
        v = G["shapes"][sp, min(size, 2) if sp == "bush" else size]
        dx, dy, dz, b = v[(x * 7 + z * 13) % 4]
        g = ground(x, z)
        if fullSL[z - Z0, x - X0]:
            put([x], [g + 1], [z], 0)
        if sp != "bush":
            put([x], [g], [z], dirt)
        soft(x + dx, g + 1 + dy, z + dz, b, None)

    # Nur die Stadt, am Rand eine unsichtbare Mauer
    V[:, ~ins] = 0
    full = np.pad(s["inside"], 1)[z0 - Z0 : z0 - Z0 + N + 2, x0 - X0 : x0 - X0 + N + 2]
    from scipy import ndimage as ndi
    rim = ndi.binary_dilation(full, np.ones((3, 3)))[1:-1, 1:-1] & ~ins
    hi = ndi.maximum_filter(np.where(np.pad(ins, 1), np.pad(np.maximum(H, WL), 1, mode="edge"), -999), 3)[1:-1, 1:-1]
    k = rim & (hi > -900) & (y >= hi - 6) & (y <= hi + 40)
    V[k] = B["barrier"]

    # Doppelt hohe oder falsch stehende Pflanzen über Nicht-Erde entfernen
    plant = G["plant"][V]
    under = np.zeros_like(plant)
    under[1:] = G["soil"][V[:-1]]
    V[plant & ~under] = 0

    out = {}
    biomes = {0: "plains", 1: "forest"}
    solid = np.full(4096, stone, "u2")
    bed = solid.copy()
    bed[:256] = B["bedrock"]
    cache = {b: [mc.section(-4, bed, B, b)] + [mc.section(q, solid, B, b) for q in range(-3, Y0 // 16)] for b in biomes.values()}
    air = {b: [mc.section(q, np.zeros(4096, "u2"), B, b) for q in range((Y0 + YS) // 16, 20)] for b in biomes.values()}
    by = {}
    for e in ents:
        by.setdefault((e["x"] >> 4, e["z"] >> 4), []).append(e)
    fo = s["forest"][sl]
    for cz in range(32):
        for cx in range(32):
            q = (slice(cz * 16, cz * 16 + 16), slice(cx * 16, cx * 16 + 16))
            i2 = ins[q]
            if not i2.any() and not V[:, q[0], q[1]].any():
                continue
            biome = biomes[int(fo[q].mean() > 0.5)]
            if i2.all():
                secs = list(cache[biome])
            else:
                col = np.broadcast_to(i2, (16, 16, 16)).ravel()
                a, b = np.where(col, bed, 0).astype("u2"), np.where(col, solid, 0).astype("u2")
                secs = [mc.section(-4, a, B, biome)] + [mc.section(n, b, B, biome) for n in range(-3, Y0 // 16)]
            v = V[:, q[0], q[1]]
            for n in range(YS // 16):
                secs.append(mc.section(Y0 // 16 + n, v[n * 16 : n * 16 + 16].ravel(), B, biome))
            secs += air[biome]
            gx_, gz_ = rx * 32 + cx, rz * 32 + cz
            out[cx, cz] = mc.chunk(gx_, gz_, secs, by.get((gx_, gz_), []))
    mc.write_region(os.path.join(G["out"], "dimensions/minecraft/overworld/region", "r.%d.%d.mca" % (rx, rz)), out)
    # Kartenbild: oberster Block je Spalte
    nz = V[::-1] != 0
    nz &= V[::-1] != B["barrier"]
    t = YS - 1 - nz.argmax(0)
    np.savez_compressed(os.path.join(G["prev"], "%d_%d.npz" % (rx, rz)), top=V[t, ii, jj], y=(t + Y0) * nz.any(0), names=np.array(B.names))
    return len(out)


def level_files(out, spawn, yaw):
    d = os.path.join(out, "data/minecraft")
    os.makedirs(d, exist_ok=True)
    b = lambda v: ("b", v)
    w = lambda p, v: open(os.path.join(out, p), "wb").write(gzip.compress(mc.root(v)))
    w("level.dat", {"Data": {
        "DataPacks": {"Disabled": ["minecart_improvements", "redstone_experiments", "trade_rebalance"], "Enabled": ["vanilla"]},
        "DataVersion": mc.DATA_VERSION, "GameType": 1, "LastPlayed": ("l", int(time.time() * 1000)), "LevelName": "Hilden",
        "Time": ("l", 0), "Version": {"Id": mc.DATA_VERSION, "Name": "26.3", "Series": "main", "Snapshot": b(0)}, "WasModded": b(0),
        "allowCommands": b(1), "difficulty_settings": {"difficulty": "peaceful", "hardcore": b(0), "locked": b(0)}, "initialized": b(1),
        "spawn": {"dimension": "minecraft:overworld", "pitch": ("f", 0.0), "pos": ("I", spawn), "yaw": ("f", yaw)}, "version": 19133}})
    nether = {"generator": {"biome_source": {"preset": "minecraft:nether", "type": "minecraft:multi_noise"}, "settings": "minecraft:nether", "type": "minecraft:noise"}, "type": "minecraft:the_nether"}
    end = {"generator": {"biome_source": {"type": "minecraft:the_end"}, "settings": "minecraft:end", "type": "minecraft:noise"}, "type": "minecraft:the_end"}
    void = {"generator": {"settings": {"biome": "minecraft:the_void", "features": b(0), "lakes": b(0), "layers": [{"block": "minecraft:air", "height": 1}], "structure_overrides": []}, "type": "minecraft:flat"}, "type": "minecraft:overworld"}
    w("data/minecraft/world_gen_settings.dat", {"DataVersion": mc.DATA_VERSION, "data": {"bonus_chest": b(0), "dimensions": {"minecraft:overworld": void, "minecraft:the_end": end, "minecraft:the_nether": nether}, "generate_structures": b(0), "seed": ("l", 40721)}})
    # immer genau am Startpunkt erscheinen, nicht zufällig im Umkreis
    w("data/minecraft/game_rules.dat", {"DataVersion": mc.DATA_VERSION, "data": {"minecraft:respawn_radius": 0}})
    w("data/minecraft/world_clocks.dat", {"DataVersion": mc.DATA_VERSION, "data": {"minecraft:overworld": {"total_ticks": ("l", 1000)}, "minecraft:the_end": {"total_ticks": ("l", 0)}}})


INFO = """Hilden in Minecraft, Maßstab 1:1 (1 Block = 1 Meter), für Minecraft 26.3

Installieren: den Ordner „Hilden“ in den Ordner „saves“ von Minecraft legen. Es wird keine Mod gebraucht.
Start ist am Alten Markt, im Kreativmodus und friedlich. x = Ost, z = Süd.

Datenquellen
- Karte: © OpenStreetMap-Mitwirkende, Open Database License (openstreetmap.org/copyright)
- Gebäude: Geobasis NRW, 3D-Gebäudemodell LoD2, Datenlizenz Deutschland Zero 2.0
- Gelände: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018,
  provided under COPERNICUS by the European Union and ESA; all rights reserved
Die Welt ist aus diesen Daten berechnet und verändert. Erfunden sind Innenräume, die meisten Farben,
Fensteraufteilung sowie die einzelnen Bäume in Wald, Parks und Gärten.
"""


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--data", required=True)
    a.add_argument("--lod2", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--around", help="nur Regionen im Umkreis bauen: x,z,radius")
    a.add_argument("--cache", help="Zwischenstand der Vorbereitung")
    a.add_argument("--jobs", type=int, default=mp.cpu_count())
    a = a.parse_args()
    if a.cache and os.path.exists(a.cache):
        s = pickle.load(open(a.cache, "rb"))
        B.names, B.ids = s["names"], {n: i for i, n in enumerate(s["names"])}
    else:
        s = P.prepare(os.path.join(a.data, "osm.json.gz"), os.path.join(a.data, "copernicus.tif"), a.lod2)
        s.pop("nodes")
        s["names"] = B.names
        if a.cache:
            pickle.dump(s, open(a.cache, "wb"), 4)
    G.update(s)
    G["shapes"] = things.tree_shapes(B)
    G.update(fence=connected("oak_fence"), bars=connected("iron_bars"), wall=connected("cobblestone_wall", True), railing=connected("iron_bars"))
    G["slab_of"] = np.zeros(65536, "u2")
    for full, slab in P.PAVED_SLAB.items():
        G["slab_of"][full] = slab
    for name in ("lantern[hanging=false,waterlogged=false]",):
        B[name]
    flags = lambda f: np.array([f(n) for n in B.names] + [False] * (65536 - len(B.names)))
    base = lambda n: n.split("[")[0]
    flowers = {"short_grass", "fern", "leaf_litter", "dandelion", "poppy", "oxeye_daisy", "cornflower", "azure_bluet", "red_tulip", "pink_tulip",
               "white_tulip", "orange_tulip", "allium", "pink_petals"}
    crops = {"wheat", "potatoes", "carrots", "beetroots"}
    G["weak"] = flags(lambda n: base(n) in flowers | crops)
    G["plant"] = G["weak"]
    G["leafy"] = flags(lambda n: base(n).endswith("_leaves"))
    G["soil"] = flags(lambda n: base(n) in {"grass_block", "dirt", "podzol", "coarse_dirt", "farmland", "mud", "moss_block"})
    G["out"], G["prev"] = a.out, a.out.rstrip("/") + "_karte"
    for p in (os.path.join(a.out, "dimensions/minecraft/overworld/region"), G["prev"]):
        shutil.rmtree(p, ignore_errors=True)
        os.makedirs(p)
    # Startpunkt: Alter Markt
    sx, sz = -10, -90
    i, j = sz - Z0, sx - X0
    from scipy import ndimage as ndi
    busy = s["BID"][i - 40 : i + 40, j - 40 : j + 40] > 0
    for x, z in [t[:2] for t in s["trees"]] + [o[1:3] for o in s["objs"]]:
        if abs(x - sx) < 40 and abs(z - sz) < 40:
            busy[z - sz + 40, x - sx + 40] = True
    ok = np.argwhere(ndi.binary_erosion(~busy, np.ones((9, 9))))
    c = ok[np.argmin(((ok - 40) ** 2).sum(1))]
    sz, sx = sz - 40 + int(c[0]), sx - 40 + int(c[1])
    level_files(a.out, (sx, int(s["H"][sz - Z0, sx - X0]) + 2, sz), 0.0)
    open(os.path.join(a.out, "LIESMICH.txt"), "w").write(INFO)
    todo = [(rx, rz) for rx in range(X0 // 512, (X0 + W) // 512) for rz in range(Z0 // 512, (Z0 + D) // 512)]
    if a.around:
        x, z, r = (float(v) for v in a.around.split(","))
        todo = [(p, q) for p, q in todo if p * 512 - r < x < p * 512 + 512 + r and q * 512 - r < z < q * 512 + 512 + r]
    P.log("baue", len(todo), "Regionen")
    # je Region ein frischer Prozess, damit die Dateien bei jedem Bau gleich sind
    with mp.get_context("fork").Pool(a.jobs, maxtasksperchild=1) as pool:
        n = [v for v in pool.imap_unordered(region, todo, 1) if v]
    P.log("fertig:", len(n), "Regionen,", sum(n), "Chunks")


if __name__ == "__main__":
    main()
