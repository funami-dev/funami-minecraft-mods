"""Aus den Geodaten Raster und Objektlisten machen (alles in Blockkoordinaten)."""
import heapq
import math
import re

import numpy as np
import shapely
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point, Polygon
from shapely.strtree import STRtree

from geo import D, W, X0, Z0, burn

CAR = {
    "motorway": 11.5, "motorway_link": 5.5, "trunk": 8, "trunk_link": 5.5, "primary": 9, "primary_link": 5,
    "secondary": 8, "secondary_link": 5, "tertiary": 7, "tertiary_link": 5, "residential": 5.6,
    "unclassified": 5.5, "living_street": 5, "service": 3.4, "road": 5, "busway": 4, "construction": 5,
}
FOOT = {"footway": 2, "path": 1.8, "cycleway": 2.2, "track": 3, "bridleway": 2, "steps": 2, "pedestrian": 4, "platform": 3}
RAILS = {"rail", "light_rail", "miniature", "narrow_gauge"}
SURF = {
    "asphalt": "gray_concrete", "concrete": "light_gray_concrete", "concrete:plates": "light_gray_concrete",
    "paving_stones": "polished_andesite", "paved": "polished_andesite", "sett": "stone_bricks",
    "cobblestone": "cobblestone", "unhewn_cobblestone": "cobblestone", "bricks": "bricks",
    "compacted": "dirt_path", "fine_gravel": "dirt_path", "gravel": "gravel", "pebblestone": "gravel",
    "unpaved": "coarse_dirt", "ground": "coarse_dirt", "dirt": "coarse_dirt", "earth": "coarse_dirt",
    "mud": "mud", "grass": "grass_block", "grass_paver": "mossy_cobblestone", "sand": "sand",
    "wood": "spruce_planks", "metal": "iron_block", "woodchips": "podzol", "tartan": "red_concrete",
    "artificial_turf": "green_concrete", "clay": "orange_terracotta", "rubber": "red_concrete",
}
SLAB = {
    "gray_concrete": "gray_concrete_slab", "light_gray_concrete": "light_gray_concrete_slab",
    "polished_andesite": "polished_andesite_slab", "stone_bricks": "stone_brick_slab", "bricks": "brick_slab",
    "cobblestone": "cobblestone_slab", "smooth_stone": "smooth_stone_slab", "white_concrete": "white_concrete_slab",
    "polished_granite": "polished_granite_slab", "spruce_planks": "spruce_slab", "mossy_cobblestone": "mossy_cobblestone_slab",
    "red_concrete": "red_concrete_slab", "andesite": "andesite_slab",
}


def num(v, default=None):
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)", str(v or ""))
    return float(m.group(1).replace(",", ".")) if m else default


def way_kind(t):
    if t.get("railway") in RAILS:
        return "rail"
    h = t.get("highway")
    if h in CAR:
        return "car"
    if h in FOOT and h != "platform":
        return "foot"
    return None


def width(t):
    if t.get("railway"):
        return 1.6 if t["railway"] == "miniature" else 3.4
    h = t.get("highway")
    w = num(t.get("width"))
    if w and 0.8 <= w <= 25:
        return max(w, 1.6)
    lanes = num(t.get("lanes"))
    if h in CAR:
        if lanes and h != "service":
            return max(CAR[h], lanes * 3.3 + (3 if h == "motorway" else 0.6))
        if t.get("oneway") == "yes" and h in ("secondary", "tertiary", "primary", "residential", "trunk"):
            return max(CAR[h] * 0.65, 4)
        return CAR[h]
    return FOOT.get(h, 2)


def surface(t):
    h = t.get("highway")
    if h == "cycleway" and t.get("surface", "asphalt") in ("asphalt", "paving_stones", "paved"):
        return "polished_granite"
    if h == "steps":
        return "stone_bricks"
    if t.get("surface") in SURF:
        s = SURF[t["surface"]]
        return "stone_bricks" if s == "polished_andesite" and h in CAR and h != "service" else s
    if h in ("track", "path", "bridleway"):
        return "dirt_path" if h != "bridleway" else "sand"
    if h in ("footway", "pedestrian", "living_street"):
        return "polished_andesite"
    return "gray_concrete"


def slope(t):
    r = t.get("railway")
    if r:
        return 0.025
    return {"motorway": 0.035, "trunk": 0.04, "motorway_link": 0.05, "trunk_link": 0.05, "primary": 0.05,
            "secondary": 0.05, "tertiary": 0.06, "residential": 0.07, "unclassified": 0.07, "service": 0.1,
            "steps": 0.6}.get(t.get("highway"), 0.12)


def is_tunnel(t):
    return t.get("tunnel") in ("yes", "passage") or t.get("covered") == "yes" and num(t.get("layer"), 0) == -1


def network(osm, ground):
    """Höhenverlauf des Wegenetzes: Brücken bekommen Durchfahrtshöhe, Unterführungen tauchen ab.

    ground(x, z) → Geländehöhe (Oberkante). Rückgabe: Liste der Wege mit dicht gesetzten Punkten und Höhen.
    """
    pos, index, adj, ways = [], {}, [], []

    def node(key, p):
        if key not in index:
            index[key] = len(pos)
            pos.append(p)
            adj.append([])
        return index[key]

    for w in osm.ways:
        t = w["t"]
        k = way_kind(t)
        if not k or t.get("area") == "yes":
            continue
        ids, pts = [], []
        c = w["c"]
        for i, p in enumerate(c):
            if i:
                d = math.dist(c[i - 1], p)
                n = int(d // 8)
                for q in range(1, n + 1):
                    f = q / (n + 1)
                    pq = (c[i - 1][0] * (1 - f) + p[0] * f, c[i - 1][1] * (1 - f) + p[1] * f)
                    ids.append(node((w["id"], i, q), pq))
                    pts.append(pq)
            ids.append(node(w["n"][i], tuple(p)))
            pts.append(tuple(p))
        layer = num(t.get("layer"), 0) if "-" not in str(t.get("layer", "")) else -1
        bridge = t.get("bridge") not in (None, "no")
        tunnel = is_tunnel(t)
        if bridge:
            layer = max(1, layer)
        s = slope(t)
        for a, b in zip(ids, ids[1:]):
            d = math.dist(pos[a], pos[b])
            adj[a].append((b, d * s))
            adj[b].append((a, d * s))
        ways.append({"t": t, "k": k, "ids": ids, "line": LineString(pts), "bridge": bridge, "tunnel": tunnel,
                     "layer": int(layer), "w": width(t), "id": w["id"], "skip": False})
    P = np.array(pos)
    g = ground(P[:, 0], P[:, 1]).astype(float)
    h = g.copy()
    tree = STRtree([w["line"] for w in ways])

    def at(w, p, r=0.0):
        """Höhe des Weges am Punkt p, mit r der höchste Wert im Umkreis"""
        d = np.hypot(P[w["ids"], 0] - p.x, P[w["ids"], 1] - p.y)
        return h[w["ids"]][d <= max(r, d.min() + 0.01)].max()

    def crossings(w, want):
        own = set(w["ids"])
        for j in tree.query(w["line"], predicate="intersects"):
            o = ways[j]
            if o is w or not want(o):
                continue
            p = w["line"].intersection(o["line"])
            p = p.centroid
            near = [i for i in o["ids"] if i in own and math.dist(pos[i], (p.x, p.y)) < 1.5]
            if not near:
                yield o, p

    def spread(start, sign):
        q = [(-sign * h[i], i) for i in start]
        heapq.heapify(q)
        while q:
            v, i = heapq.heappop(q)
            if -sign * h[i] < v - 1e-9:
                continue
            for j, dh in adj[i]:
                c = h[i] - sign * dh
                if sign * c > sign * h[j] + 1e-6:
                    h[j] = c
                    heapq.heappush(q, (-sign * c, j))

    # Als Tunnel erfasste Wege, die in Wahrheit unter einer Brücke liegen, sind normale Wege
    big = lambda o: not o["tunnel"] and o["k"] != "foot"
    for w in ways:
        if w["tunnel"] and not any(True for _ in crossings(w, lambda o: big(o) and not o["bridge"])) and any(True for _ in crossings(w, lambda o: big(o) and o["bridge"])):
            w["tunnel"] = False

    for lay in (1, 2, 3):
        start = []
        for w in ways:
            if w["bridge"] and w["layer"] == lay:
                need = max(h[w["ids"][0]], h[w["ids"][-1]])
                for o, p in crossings(w, lambda o: not o["tunnel"] and (o["layer"] if o["bridge"] else 0) < lay):
                    need = max(need, at(o, p, w["w"] / 2 + 6) + {"rail": 6.5, "car": 6.0, "foot": 5.0}[o["k"]])
                for i in w["ids"]:
                    if h[i] < need:
                        h[i] = need
                start += w["ids"]
        spread(start, 1)
    # Nebeneinander liegende Gleise auf eine Höhe bringen und glätten
    ri = np.unique([i for w in ways if w["t"].get("railway") in ("rail", "light_rail") and not w["tunnel"] for i in w["ids"]])
    if len(ri):
        kt = cKDTree(P[ri])
        near = kt.query_ball_point(P[ri], 16)
        far = kt.query_ball_point(P[ri], 45)
        for _ in range(2):
            top = np.array([h[ri[n]].max() for n in near])
            h[ri] = np.array([top[n].mean() for n in far])
        for w in ways:  # Brücken bleiben mindestens so hoch wie nötig
            if w["bridge"] and w["k"] == "rail":
                for o, p in crossings(w, lambda o: not o["tunnel"] and not o["bridge"]):
                    need = at(o, p, w["w"] / 2 + 6) + {"rail": 6.5, "car": 6.0, "foot": 5.0}[o["k"]]
                    for i in w["ids"]:
                        h[i] = max(h[i], need)
        spread(ri.tolist(), 1)
    start = []
    for w in ways:
        if w["tunnel"]:
            need = None
            for o, p in crossings(w, lambda o: not o["tunnel"] and not o["bridge"] and (o["k"] != "foot")):
                c = at(o, p) - (4.5 if w["k"] == "foot" else 5.5)
                need = c if need is None else min(need, c)
            if need is None or w["line"].length > 200:
                w["skip"] = True
                continue
            for i in w["ids"]:
                h[i] = min(h[i], need)
            start += w["ids"]
    spread(start, -1)
    # Wege unter Brücken: Umkreis jeder Querung merken, dort darf kein Damm den Weg verschütten
    for w in ways:
        w["under"] = []
    for w in ways:
        if w["bridge"]:
            for o, p in crossings(w, lambda o: not o["tunnel"] and not o["bridge"]):
                o["under"].append(p.buffer(w["w"] / 2 + 14))
    for w in ways:
        w["h"] = h[w["ids"]]
        w["g"] = g[w["ids"]]
    return ways


def seg_shapes(w, extra=0.0, cap=0.8):
    """Rechtecke je Teilstück mit mittlerer Höhe"""
    c = np.asarray(w["line"].coords)
    a, b = c[:-1], c[1:]
    d = b - a
    ln = np.hypot(d[:, 0], d[:, 1])
    ok = ln > 1e-6
    a, b, d, ln = a[ok], b[ok], d[ok], ln[ok]
    u = d / ln[:, None]
    n = np.column_stack([-u[:, 1], u[:, 0]]) * (w["w"] / 2 + extra)
    a, b = a - u * cap, b + u * cap
    hm = ((w["h"][:-1] + w["h"][1:]) / 2)[ok]
    rings = np.stack([a + n, b + n, b - n, a - n, a + n], 1)
    return list(zip(shapely.polygons(rings), hm.tolist()))


def cells(coords, step=0.25, corners=True):
    """Zellfolge entlang einer Linie → Array (n, 2) in Blockkoordinaten; mit corners nur über Kanten verbunden"""
    c = np.asarray(coords, float)
    d = np.hypot(*np.diff(c, axis=0).T)
    s = np.concatenate([[0], np.cumsum(d)])
    if s[-1] < 0.5:
        return np.floor(c[:1]).astype(int)
    q = np.linspace(0, s[-1], max(2, int(s[-1] / step)))
    p = np.floor(np.column_stack([np.interp(q, s, c[:, 0]), np.interp(q, s, c[:, 1])])).astype(int)
    p = p[np.concatenate([[True], (np.diff(p, axis=0) != 0).any(1)])]
    if not corners:
        # Eckzellen einer Treppe weglassen, damit Striche einen Block breit bleiben
        keep, i = [0], 1
        while i < len(p):
            if i + 1 < len(p) and (np.abs(p[i + 1] - p[keep[-1]]) == 1).all():
                i += 1
            keep.append(i)
            i += 1
        return p[keep]
    out = [p[0]]
    for v in p[1:]:
        l = out[-1]
        if v[0] != l[0] and v[1] != l[1]:
            out.append(np.array([v[0], l[1]]))
        out.append(v)
    return np.array(out)


def clip(p):
    return p[(p[:, 0] >= X0 + 2) & (p[:, 0] < X0 + W - 2) & (p[:, 1] >= Z0 + 2) & (p[:, 1] < Z0 + D - 2)]


RAIL_SHAPE = {
    frozenset("ns"): "north_south", frozenset("ew"): "east_west", frozenset("se"): "south_east",
    frozenset("sw"): "south_west", frozenset("nw"): "north_west", frozenset("ne"): "north_east",
    frozenset("n"): "north_south", frozenset("s"): "north_south", frozenset("e"): "east_west", frozenset("w"): "east_west",
}
FULL = {"n": "north", "s": "south", "e": "east", "w": "west"}


def rail_blocks(p, y):
    """Schienenform je Zelle: gerade, Kurve oder ansteigend"""
    name = lambda a, b: {(1, 0): "e", (-1, 0): "w", (0, 1): "s", (0, -1): "n"}[(int(b[0] - a[0]), int(b[1] - a[1]))]
    for i in range(len(p)):
        ds = [name(p[i], p[j]) for j in (i - 1, i + 1) if 0 <= j < len(p)]
        up = [name(p[i], p[j]) for j in (i - 1, i + 1) if 0 <= j < len(p) and y[j] == y[i] + 1]
        shape = "ascending_" + FULL[up[0]] if up else RAIL_SHAPE[frozenset(ds)] if ds else "north_south"
        yield int(p[i][0]), int(y[i]), int(p[i][1]), "rail[shape=%s,waterlogged=false]" % shape
