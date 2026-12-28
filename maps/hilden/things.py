"""Dinge am Straßenrand und Bäume: sammeln (ganze Stadt) und setzen (je Region)."""
import math

import numpy as np
from shapely.geometry import LineString, Point

import layers as L
from geo import D, W, X0, Z0

POST = "polished_deepslate_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]"
PALE = "andesite_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]"
STUB = "stone_brick_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]"
OAKPOST = "oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]"
BAR = "iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]"


def facing(dx, dz):
    return ("east" if dx > 0 else "west") if abs(dx) >= abs(dz) else ("south" if dz > 0 else "north")


OPP = {"east": "west", "west": "east", "south": "north", "north": "south"}
LEFT = {"north": "west", "west": "south", "south": "east", "east": "north"}
VEC = {"east": (1, 0), "west": (-1, 0), "south": (0, 1), "north": (0, -1)}

NODE = {
    ("highway", "street_lamp"): "lamp", ("amenity", "bench"): "bench", ("amenity", "waste_basket"): "bin", ("amenity", "post_box"): "post",
    ("barrier", "bollard"): "bollard", ("barrier", "block"): "block", ("man_made", "street_cabinet"): "cabinet", ("amenity", "recycling"): "recycling",
    ("man_made", "flagpole"): "flag", ("man_made", "mast"): "mast", ("man_made", "planter"): "planter", ("amenity", "fountain"): "fountain",
    ("historic", "memorial"): "memorial", ("historic", "wayside_cross"): "cross", ("tourism", "artwork"): "memorial", ("natural", "stone"): "rock",
    ("amenity", "clock"): "clock", ("emergency", "fire_hydrant"): None, ("highway", "traffic_signals"): "signal", ("power", "tower"): "pylon",
    ("leisure", "picnic_table"): "table", ("amenity", "bicycle_parking"): "bike", ("amenity", "vending_machine"): "cabinet", ("amenity", "telephone"): "phone",
    ("advertising", "column"): "column", ("highway", "bus_stop"): "bus", ("amenity", "charging_station"): "cabinet", ("man_made", "water_tap"): None,
    ("playground", "swing"): "swing", ("playground", "slide"): "slide", ("playground", "structure"): "climb", ("playground", "climbingframe"): "climb",
    ("playground", "seesaw"): "seesaw", ("playground", "springy"): "springy", ("playground", "playhouse"): "house", ("playground", "roundabout"): "round",
    ("power", "catenary_mast"): "mast", ("leisure", "fitness_station"): "climb", ("amenity", "shelter"): "shelter", ("tourism", "information"): "board",
}


def collect(s, osm, objs, S, H, SL, kind, BID, water, LN, walk, decks, nodes_dir, near, B):
    from shapely.strtree import STRtree

    lines = [LineString(w["c"]) for w in osm.ways if L.way_kind(w["t"]) in ("car", "foot") and not w["t"].get("tunnel")]
    lt = STRtree(lines)
    border = s["border"].buffer(5)
    import shapely

    shapely.prepare(border)

    def toward(x, z):
        """Richtung vom Punkt zum nächsten Weg"""
        l = lines[lt.nearest(Point(x, z))]
        p = l.interpolate(l.project(Point(x, z)))
        return p.x - x, p.y - z

    def free(x, z, roads=False):
        i, j = int(math.floor(z)) - Z0, int(math.floor(x)) - X0
        return 20 < i < D - 20 and 20 < j < W - 20 and not BID[i, j] and not water[i, j] and not LN[i, j] and (roads or kind[i, j] < 2)

    pts = list(osm.nodes)
    for w in osm.ways:  # auch als Fläche oder Linie erfasste Dinge
        t = w["t"]
        if any((k, t.get(k)) in NODE for k in ("amenity", "playground", "leisure", "man_made", "historic")) and "building" not in t and len(w["c"]) < 30:
            c = w["c"][:-1].mean(0) if w["closed"] else w["c"].mean(0)
            if np.ptp(w["c"], axis=0).max() < 12:
                pts.append((float(c[0]), float(c[1]), t))
    taken = set()
    for x, z, t in pts:
        art = None
        for k in ("highway", "amenity", "barrier", "man_made", "historic", "tourism", "natural", "power", "leisure", "advertising", "playground"):
            if (k, t.get(k)) in NODE:
                art = NODE[(k, t[k])]
                break
        if not art or not shapely.contains_xy(border, x, z):
            continue
        ok = free(x, z, art in ("bollard", "block"))
        dx, dz = toward(x, z)
        if not ok and art in ("lamp", "signal", "bus", "bin", "bench", "post"):
            # auf der Fahrbahn erfasst: an den Rand rücken
            for r in range(1, 9):
                q = [(x + r * math.cos(a), z + r * math.sin(a)) for a in np.arange(0, 6.28, 0.6)]
                q = [v for v in q if free(*v)]
                if q:
                    x, z = q[0]
                    ok = True
                    dx, dz = toward(x, z)
                    break
        if not ok:
            continue
        cell = (int(math.floor(x)), int(math.floor(z)))
        if cell in taken:
            continue
        taken.add(cell)
        info = {"f": facing(dx, dz)}
        if art == "bus":
            info["name"] = t.get("name", "")
            info["shelter"] = t.get("shelter") == "yes"
        if art == "pylon":
            info["h"] = int(L.num(t.get("height"), 32) or 32)
        if art == "mast":
            info["h"] = int(min(35, L.num(t.get("height"), 7) or 7))
        if art == "bike":
            info["n"] = int(min(6, max(2, (L.num(t.get("capacity"), 6) or 6) / 3)))
        objs.append((art, cell[0], cell[1], info))
    for a, u in s.get("goals", []):
        objs.append(("goal", int(a[0]), int(a[1]), {"f": facing(*u)}))
    # Straßenschilder an Kreuzungen
    at = {}
    for w in osm.ways:
        t = w["t"]
        if t.get("name") and t.get("highway") in L.CAR | {"pedestrian": 4} and t["highway"] not in ("motorway", "motorway_link"):
            c = w["c"]
            for i, n in enumerate(w["n"]):
                q = c[min(i + 1, len(c) - 1)] - c[max(i - 1, 0)]
                at.setdefault(n, [c[i], {}])[1].setdefault(t["name"], q)
    seen = []
    n = 0
    for c, names in at.values():
        if len(names) < 2 or not shapely.contains_xy(border, *c):
            continue
        for name, q in names.items():
            if any(a == name and abs(x - c[0]) + abs(z - c[1]) < 60 for a, x, z in seen):
                continue
            best = None
            for r in np.arange(4, 13, 1.0):
                for a in np.arange(0, 6.28, 0.35):
                    x, z = c[0] + r * math.cos(a), c[1] + r * math.sin(a)
                    cell = (int(math.floor(x)), int(math.floor(z)))
                    if free(x, z) and kind[cell[1] - Z0, cell[0] - X0] == 0 and cell not in taken:
                        best = cell
                        break
                if best:
                    break
            if best:
                taken.add(best)
                seen.append((name, c[0], c[1]))
                # Schild steht längs der Straße, lesbar von beiden Seiten
                rot = int(round(math.degrees(math.atan2(q[1], q[0])) / 22.5)) % 16
                objs.append(("sign", best[0], best[1], {"name": name, "rot": rot}))
                n += 1
    print("         %d Straßenschilder" % n)


def lines_of(text, width=15):
    out = [""]
    for w in text.replace("-", "- ").split():
        if out[-1] and len(out[-1]) + len(w) + 1 > width:
            out.append(w)
        else:
            out[-1] = (out[-1] + ("" if out[-1].endswith("-") or not out[-1] else " ") + w)
    return (out + [""] * 4)[:4]


def sign_entity(x, y, z, text):
    side = lambda: {"color": "black", "has_glowing_text": ("b", 0), "messages": lines_of(text)}
    return {"id": "minecraft:sign", "x": x, "y": y, "z": z, "is_waxed": ("b", 1), "keepPacked": ("b", 0), "front_text": side(), "back_text": side()}


def emit_thing(o, put1, ground, S_at, ents, B):
    """put1(x, y, z, Name) setzt einen Block; y0 = erster freier Block über dem Boden"""
    art, x, z, a = o
    y = ground(x, z) + 1
    f = a.get("f", "south")
    fx, fz = VEC[f]
    sx, sz = VEC[LEFT[f]]
    st = lambda n, fc: "%s[facing=%s,half=bottom,shape=straight,waterlogged=false]" % (n, fc)
    P = lambda i, j, k, n: put1(x + sx * i + fx * k, y + j, z + sz * i + fz * k, n)  # i = seitlich, j = hoch, k = nach vorn
    if art == "lamp":
        for j in range(4):
            P(0, j, 0, POST)
        P(0, 4, 0, "lantern[hanging=false,waterlogged=false]")
    elif art == "bench":
        P(0, 0, 0, st("spruce_stairs", OPP[f]))
        P(1, 0, 0, st("spruce_stairs", OPP[f]))
    elif art == "bin":
        P(0, 0, 0, "cauldron")
    elif art == "post":
        P(0, 0, 0, STUB)
        P(0, 1, 0, "yellow_concrete")
    elif art == "bollard":
        P(0, 0, 0, STUB)
    elif art in ("block", "rock"):
        P(0, 0, 0, "stone" if art == "rock" else "smooth_stone")
    elif art == "cabinet":
        P(0, 0, 0, "light_gray_concrete")
        P(0, 1, 0, "light_gray_concrete_slab[type=bottom,waterlogged=false]")
    elif art == "recycling":
        for i, c in enumerate(("green_concrete", "blue_concrete", "white_concrete")):
            P(i, 0, 0, c)
            P(i, 1, 0, c.replace("concrete", "concrete_slab") + "[type=bottom,waterlogged=false]")
    elif art in ("flag", "mast"):
        h = a.get("h", 7)
        for j in range(h):
            P(0, j, 0, PALE if art == "mast" else BAR)
        if art == "flag":
            for i in (1, 2):
                P(i, h - 1, 0, "red_wool")
                P(i, h - 2, 0, "white_wool")
    elif art == "planter":
        P(0, 0, 0, "moss_block")
        P(0, 1, 0, "azalea")
    elif art == "fountain":
        for i in range(-2, 3):
            for k in range(-2, 3):
                rim = max(abs(i), abs(k)) == 2
                P(i, 0, k, "stone_bricks" if rim else "water[level=0]")
        for j in range(3):
            P(0, j, 0, "chiseled_stone_bricks" if j < 2 else "sea_lantern")
    elif art == "memorial":
        P(0, 0, 0, "polished_andesite")
        P(0, 1, 0, "chiseled_stone_bricks")
    elif art == "cross":
        for j in range(3):
            P(0, j, 0, "oak_log[axis=y]")
        ax = "x" if sx else "z"
        P(1, 2, 0, "oak_log[axis=%s]" % ax)
        P(-1, 2, 0, "oak_log[axis=%s]" % ax)
        P(0, 3, 0, "oak_log[axis=y]")
    elif art == "clock":
        for j in range(3):
            P(0, j, 0, POST)
        P(0, 3, 0, "white_concrete")
    elif art == "signal":
        P(0, 0, 0, POST)
        P(0, 1, 0, POST)
        for j, c in enumerate(("lime_concrete", "yellow_concrete", "red_concrete")):
            P(0, 2 + j, 0, c)
    elif art == "table":
        P(0, 0, 0, OAKPOST)
        P(0, 1, 0, "oak_pressure_plate[powered=false]")
        P(0, 0, 1, st("oak_stairs", f))
        P(0, 0, -1, st("oak_stairs", OPP[f]))
    elif art == "bike":
        for i in range(a["n"]):
            P(i, 0, 0, "iron_bars[east=%s,north=%s,south=%s,waterlogged=false,west=%s]" % (("true", "false", "false", "true") if fx else ("false", "true", "true", "false")))
    elif art == "phone":
        for j in range(2):
            P(0, j, 0, "magenta_concrete" if j else "light_gray_concrete")
    elif art == "column":
        for j in range(3):
            P(0, j, 0, ["white_concrete", "cyan_concrete", "yellow_concrete"][j])
        P(0, 3, 0, "polished_andesite_slab[type=bottom,waterlogged=false]")
    elif art == "board":
        P(0, 0, 0, OAKPOST)
        P(0, 1, 0, "oak_planks")
    elif art in ("bus", "shelter"):
        if art == "bus":
            for j in range(2):
                P(0, j, 0, POST)
            P(0, 2, 0, "yellow_concrete")
            rot = {"south": 0, "west": 4, "north": 8, "east": 12}[f]
            P(0, 3, 0, "oak_sign[rotation=%d,waterlogged=false]" % rot)
            if a["name"]:
                ents.append(sign_entity(x, y + 3, z, a["name"]))
        if art == "shelter" or a["shelter"]:
            for i in range(1, 5):
                for j in range(3):
                    if i in (1, 4) or j < 2:
                        P(i, j, -1, "glass" if 1 < i < 4 else POST)
                    if i in (1, 4) and art == "shelter":
                        P(i, j, 1, POST)
                for k in (-1, 0, 1) if art == "shelter" else (-1, 0):
                    P(i, 3, k, "smooth_stone_slab[type=bottom,waterlogged=false]")
            for i in (2, 3):
                P(i, 0, -1, "glass")
                P(i, 0, 0, st("spruce_stairs", OPP[f]))
    elif art == "swing":
        for j in range(3):
            P(-2, j, 0, "spruce_log[axis=y]")
            P(2, j, 0, "spruce_log[axis=y]")
        for i in range(-2, 3):
            P(i, 3, 0, "spruce_log[axis=%s]" % ("x" if sx else "z"))
        for i in (-1, 1):
            P(i, 2, 0, "iron_chain[axis=y,waterlogged=false]")
            P(i, 1, 0, "iron_chain[axis=y,waterlogged=false]")
            P(i, 0, 0, "spruce_slab[type=top,waterlogged=false]")
    elif art == "slide":
        for j in range(3):
            P(0, j, -1, "oak_planks")
            P(0, j, -2, "ladder[facing=%s,waterlogged=false]" % OPP[f])
        for q in range(3):
            P(0, 2 - q, q, st("smooth_quartz_stairs", OPP[f]))
            for j in range(2 - q):
                P(0, j, q, "red_concrete")
    elif art == "climb":
        for i in (0, 3):
            for k in (0, 3):
                for j in range(3):
                    P(i, j, k, "spruce_log[axis=y]")
        for i in range(4):
            for k in range(4):
                if (i, k) != (1, 0):
                    P(i, 3, k, "spruce_planks")
        for j in range(4):
            P(1, j, 0, "scaffolding[bottom=false,distance=0,waterlogged=false]")
    elif art == "seesaw":
        P(0, 0, 0, OAKPOST)
        for i in range(-2, 3):
            P(i, 1, 0, "oak_slab[type=bottom,waterlogged=false]")
    elif art == "springy":
        P(0, 0, 0, OAKPOST)
        P(0, 1, 0, ["red_wool", "yellow_wool", "lime_wool"][(x + z) % 3])
    elif art == "house":
        for i in range(3):
            for k in range(3):
                for j in range(2):
                    if (i, k) not in ((1, 1), (1, 2)):
                        P(i, j, k, "spruce_planks")
                P(i, 2, k, "red_wool")
    elif art == "round":
        for i in range(-1, 2):
            for k in range(-1, 2):
                P(i, 0, k, "oak_slab[type=bottom,waterlogged=false]" if (i, k) != (0, 0) else OAKPOST)
    elif art == "goal":
        for i in (-4, 4):
            for j in range(2):
                P(i, j, 0, "white_concrete")
        for i in range(-4, 5):
            P(i, 2, 0, "white_concrete")
            for j in range(3):
                P(i, j, -1, "cobweb") if False else None
    elif art == "sign":
        P(0, 0, 0, POST)
        P(0, 1, 0, POST)
        P(0, 2, 0, "oak_sign[rotation=%d,waterlogged=false]" % a["rot"])
        ents.append(sign_entity(x, y + 2, z, a["name"]))
    elif art == "pylon":
        h = min(60, max(18, a["h"]))
        for j in range(h):
            r = max(0, round(3 * (1 - j / (h * 0.7))))
            for i, k in {(-r, -r), (-r, r), (r, -r), (r, r)}:
                P(i, j, k, "light_gray_concrete" if r else PALE)
            if j % 6 == 5 and r:
                for q in range(-r + 1, r):
                    for i, k in ((q, -r), (q, r), (-r, q), (r, q)):
                        P(i, j, k, "light_gray_concrete_slab[type=bottom,waterlogged=false]")
        for j, r in ((h - 9, 7), (h - 5, 5), (h - 1, 3)):
            for i in range(-r, r + 1):
                P(i, j, 0, "light_gray_concrete")


def tree_shapes(B):
    """Baumvorlagen: {(Art, Größe): [Liste von (dx, dy, dz, Block)-Feldern]}"""
    rng = np.random.default_rng(3)
    out = {}

    def pack(d):
        k = np.array([(x, y, z, v) for (x, y, z), v in d.items()], "i4")
        return k[:, 0], k[:, 1], k[:, 2], k[:, 3]

    for sp in ("oak", "birch", "dark_oak", "cherry", "spruce"):
        log = B[sp + "_log[axis=y]"]
        leaf = B[sp + "_leaves[distance=1,persistent=true,waterlogged=false]"]
        for size in range(5):
            v = []
            for _ in range(4):
                d = {}
                if sp == "spruce":
                    h = [7, 10, 14, 18, 22][size] + int(rng.integers(3))
                    rmax = [1.6, 2.2, 2.8, 3.2, 3.6][size]
                    for y in range(2, h + 1):
                        f = 1 - (y - 2) / (h - 1)
                        r = rmax * f + (0.7 if (h - y) % 3 == 0 else -0.4)
                        for x in range(-5, 6):
                            for z in range(-5, 6):
                                if x * x + z * z <= max(0.2, r) ** 2 * 1.05:
                                    d[x, y, z] = leaf
                    d[0, h + 1, 0] = leaf
                    top = h
                else:
                    h = [4, 6, 9, 13, 16][size] + int(rng.integers(3))
                    r = [1.7, 2.4, 3.1, 3.7, 4.3][size] * (0.8 if sp == "birch" else 1)
                    ry = r * (1.35 if sp == "birch" else 1.05)
                    blobs = [(0, h, 0, r, ry)]
                    if size >= 2:
                        for _ in range(3 + size):
                            a = rng.random() * 6.28
                            blobs.append((r * 0.6 * math.cos(a), h - rng.random() * ry * 1.1, r * 0.6 * math.sin(a), r * 0.65, ry * 0.6))
                    R = 8
                    for bx, by, bz, br, bry in blobs:
                        for x in range(-R, R + 1):
                            for y in range(max(2, int(by - bry - 1)), int(by + bry + 2)):
                                for z in range(-R, R + 1):
                                    q = ((x - bx) / br) ** 2 + ((y - by) / bry) ** 2 + ((z - bz) / br) ** 2
                                    if q <= 1 and not (q > 0.7 and rng.random() < 0.3):
                                        d[x, y, z] = leaf
                    top = h
                for y in range(top + 1):
                    d[0, y, 0] = log
                v.append(pack(d))
            out[sp, size] = v
    leaves = [B[n + "_leaves[distance=1,persistent=true,waterlogged=false]"] for n in ("oak", "azalea", "flowering_azalea")]
    for size in range(3):
        v = []
        for q in range(4):
            d = {(0, 0, 0): leaves[q % 3]}
            if size:
                for x, z in ((1, 0), (0, 1), (-1, 0), (0, -1))[: 1 + size]:
                    d[x, 0, z] = leaves[q % 3]
                if size == 2:
                    d[0, 1, 0] = leaves[q % 3]
            v.append(pack(d))
        out["bush", size] = v
    return out
