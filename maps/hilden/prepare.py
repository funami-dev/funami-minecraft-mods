"""Schritt 1: alle Raster und Objektlisten für die ganze Stadt berechnen."""
import collections
import math
import time

import numpy as np
import shapely
from scipy import ndimage as ndi
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

import layers as L
from geo import D, W, X0, Y_OFF, Z0, Osm, burn, load_lod2, terrain
from mc import Blocks

B = Blocks()
PAVED_SLAB = {}
for full, slab in L.SLAB.items():
    PAVED_SLAB[B[full]] = B[slab + "[type=bottom,waterlogged=false]"]
FENCE, BARS, HEDGE, WALL, TALL, GATE = 1, 2, 3, 4, 5, 6
T0 = time.time()


def log(*a):
    print("%6.1f s" % (time.time() - T0), *a, flush=True)


def ix(x, z):
    return np.clip(np.floor(np.asarray(z) - Z0).astype(int), 0, D - 1), np.clip(np.floor(np.asarray(x) - X0).astype(int), 0, W - 1)


def prepare(osm_file, tif, lod2_dir):
    s = {}
    osm = Osm(osm_file)
    s["border"] = osm.border
    near = osm.border.buffer(60)
    raw = load_lod2(lod2_dir)
    log("geladen:", len(osm.ways), "Wege,", len(raw), "Gebäude")
    A = osm.areas
    val = lambda *kv: [(g, 1) for g, t in A if any(t.get(k) in v for k, v in kv)]
    forest = burn(val(("landuse", {"forest"}), ("natural", {"wood"}))).astype(bool)
    osmb = [(g, t) for g, t in A if ("building" in t and t["building"] != "no") and near.intersects(g)]
    built = burn([(g, 1) for g, _ in osmb]).astype(bool)
    pts = []
    for x, z, t in osm.nodes:
        e = L.num(t.get("ele"), 0)
        if e >= 40:
            pts.append((x, z, e))
    F, canopy = terrain(tif, forest, built, pts)
    F += Y_OFF
    log("Gelände %.0f–%.0f m, Kronenabzug %.1f m" % (F.min() - Y_OFF, F.max() - Y_OFF, canopy))

    # ---------------------------------------------------------------- Wegenetz
    ways = L.network(osm, lambda x, z: F[ix(x, z)])
    ways = [w for w in ways if w["line"].intersects(near)]
    B0 = np.zeros((D, W), "i4")
    raised, blocked = [], []
    for w in ways:
        if w["skip"] or w["bridge"] or w["tunnel"]:
            continue
        diff = np.abs(w["h"] - w["g"]).max()
        if diff > 0.25:
            raised += L.seg_shapes(w, 1.0 if w["k"] != "foot" else 0.3)
        else:
            blocked.append((w["line"].buffer(w["w"] / 2), 1))
    # Gleisbett: Lücken zwischen benachbarten Gleisen gehören dazu
    yard = [(g.buffer(2.2), h) for w in ways if w["t"].get("railway") == "rail" and not w["bridge"] and not w["tunnel"] for g, h in L.seg_shapes(w, 0.6)]
    raised = yard + raised
    raised.sort(key=lambda k: k[1])
    RH = burn(raised, "f4", -999)
    yard = burn(yard).astype(bool)
    bed = ndi.binary_closing(yard, np.ones((13, 13))) & ~built
    deck = burn([(g, 1) for w in ways if w["bridge"] for g, _ in L.seg_shapes(w, 0.9, 1.2)]).astype(bool)
    bed &= ~deck
    gap = bed & (RH < -900)
    RH[gap] = ndi.grey_dilation(RH, size=13)[gap]
    bed = ndi.binary_erosion(bed, np.ones((5, 5)))
    on = RH > -900
    # Durchfahrten unter Brücken bleiben auf der Höhe des unteren Weges, außer wo der obere Weg auf dem Damm liegt
    lane = []
    zones = unary_union([z for w in ways for z in w["under"]])
    shapely.prepare(zones)
    for w in ways:
        if w["skip"] or w["bridge"] or w["tunnel"]:
            continue
        # auch das nächste Teilstück derselben Straße, das selbst keine Brücke mehr quert
        level = w["k"] != "rail" and np.abs(w["h"] - w["g"]).max() <= 0.25 and zones.intersects(w["line"])
        if w["under"] or level:
            zone = zones if level else unary_union(w["under"])
            lane += [(g, h) for g, h in L.seg_shapes(w, 1.5 if w["k"] == "car" else 0.6) if g.intersects(zone)]
    LANE = burn(sorted(lane, key=lambda k: -k[1]), "f4", -999)
    core = burn([(g, 1) for w in ways if not w["bridge"] and not w["tunnel"] and not w["under"] and np.abs(w["h"] - w["g"]).max() > 0.25
                 for g, _ in L.seg_shapes(w)]).astype(bool) & ~deck
    core = ndi.binary_opening(core, np.ones((3, 3)))  # keine dünnen Reste neben der Brücke stehen lassen
    lane = (LANE > -900) & ~core
    F[on] = RH[on]
    F[lane] = LANE[lane]
    bed &= ~lane
    hold = (burn(blocked) > 0) | built | on | lane
    on &= ~lane
    del LANE, core
    # Böschungen 1:1 an Dämmen und Einschnitten
    for _ in range(9):
        F = np.where(hold, F, np.maximum(F, ndi.grey_dilation(np.where(on, F, -999), size=3) - 1).astype("f4"))
        grown = ndi.binary_dilation(on) & ~hold
        on |= grown
    del RH, grown
    low = burn(sorted(((g, h) for w in ways if not w["skip"] and not w["bridge"] and not w["tunnel"]
                      and (w["g"] - w["h"]).max() > 0.25 for g, h in L.seg_shapes(w)), key=lambda k: -k[1]), "f4", 999)
    cut = low < 900
    for _ in range(7):
        F = np.where(hold, F, np.minimum(F, ndi.grey_erosion(np.where(cut, F, 999), size=3) + 1).astype("f4"))
        cut |= ndi.binary_dilation(cut) & ~hold
    del low, cut
    log("Wegenetz:", len(ways), "Wege,", sum(w["bridge"] for w in ways), "Brücken,",
        sum(w["tunnel"] and not w["skip"] for w in ways), "Unterführungen")

    h2 = np.round(F * 2).astype("i4")
    H = (h2 // 2 - 1).astype("i2")  # oberster voller Block
    odd = (h2 % 2).astype(bool)
    Hr = (np.floor(F + 0.5) - 1).astype("i2")
    rnd = np.random.default_rng(1)
    noise = rnd.random((D, W), "f4")
    patch = ndi.zoom(ndi.gaussian_filter(rnd.random((D // 8, W // 8)), 1.2), 8, order=1).astype("f4")
    patch = (patch - patch.mean()) / patch.std()

    # ---------------------------------------------------------------- Oberfläche
    S = np.full((D, W), B["grass_block[snowy=false]"], "u2")
    C = np.zeros((D, W), "u2")
    grass = B["grass_block[snowy=false]"]
    B.ids["grass_block"] = grass

    def area(name, *kv, buf=0):
        sh = [(g.buffer(buf) if buf else g, v) for g, v in val(*kv)]
        return burn(sh).astype(bool) if sh else np.zeros((D, W), bool)

    lawn = np.ones((D, W), bool)
    resid = area("", ("landuse", {"residential"}))
    m = area("", ("landuse", {"industrial", "commercial", "retail", "construction", "railway"}))
    S[m] = np.where(noise[m] < 0.12, B["gravel"], B["andesite"])
    lawn &= ~m
    S[bed], lawn[bed] = B["gravel"], False
    m = area("", ("landuse", {"grass", "village_green", "recreation_ground", "cemetery", "allotments", "orchard", "flowerbed", "farmyard", "meadow"}),
             ("leisure", {"park", "garden", "playground", "golf_course", "nature_reserve"}), ("natural", {"grassland", "scrub", "heath", "shrubbery"}))
    S[m] = grass
    lawn |= m
    meadow = area("", ("landuse", {"meadow", "orchard"}), ("natural", {"grassland"}), ("leisure", {"nature_reserve"}))
    S[forest] = np.where(noise[forest] < 0.22, B["podzol[snowy=false]"], np.where(noise[forest] < 0.3, B["coarse_dirt"], grass))
    lawn |= forest
    # Felder: jede Fläche bekommt eine Frucht
    crops = ["wheat[age=7]", "potatoes[age=7]", "carrots[age=7]", "wheat[age=5]", "beetroots[age=3]", ""]
    fields = [g for g, t in A if t.get("landuse") == "farmland" and near.intersects(g)]
    for g, i in zip(fields, range(len(fields))):
        x0, z0, x1, z1 = (int(v) for v in g.bounds)
        win = (max(x0, X0), max(z0, Z0), min(x1 + 2, X0 + W) - max(x0, X0), min(z1 + 2, Z0 + D) - max(z0, Z0))
        if win[2] < 1 or win[3] < 1:
            continue
        mm = burn([(g, 1)], window=win).astype(bool)
        sl = (slice(win[1] - Z0, win[1] - Z0 + win[3]), slice(win[0] - X0, win[0] - X0 + win[2]))
        crop = crops[i * 7 % 6]
        S[sl][mm] = B["farmland[moisture=7]"] if crop else B["coarse_dirt"]
        C[sl][mm] = B[crop] if crop else 0
        lawn[sl][mm] = False
        meadow[sl][mm] = False
    m = area("", ("natural", {"sand", "beach"}), ("golf", {"bunker"}), ("playground", {"sandpit"}))
    S[m], lawn[m] = B["sand"], False
    m = area("", ("natural", {"wetland"}))
    S[m & (noise < 0.4)] = B["mud"]
    m = area("", ("natural", {"bare_rock", "scree"}))
    S[m], lawn[m] = B["stone"], False
    sport = [(g, t) for g, t in A if t.get("leisure") in ("pitch", "track") and near.intersects(g)]
    for g, t in sport:
        x0, z0, x1, z1 = (int(math.floor(v)) for v in g.bounds)
        win = (x0 - 1, z0 - 1, x1 - x0 + 3, z1 - z0 + 3)
        if win[0] < X0 or win[1] < Z0 or win[0] + win[2] > X0 + W or win[1] + win[3] > Z0 + D:
            continue
        mm = burn([(g, 1)], window=win).astype(bool)
        sl = (slice(win[1] - Z0, win[1] - Z0 + win[3]), slice(win[0] - X0, win[0] - X0 + win[2]))
        sp = t.get("sport", "")
        base = {"tennis": "orange_terracotta", "beachvolleyball": "sand", "equestrian": "sand", "basketball": "light_gray_concrete",
                "athletics": "red_concrete", "running": "red_concrete", "boules": "gravel", "multi": "red_concrete"}.get(sp)
        if t.get("leisure") == "track":
            base = "red_concrete"
        base = B[L.SURF.get(t.get("surface"), base or "grass_block")]
        S[sl][mm] = base
        lawn[sl][mm] = False
        F_med = np.median(H[sl][mm]) if mm.any() else 0
        if mm.any() and np.ptp(H[sl][mm]) <= 2:
            H[sl][mm] = Hr[sl][mm] = F_med
            odd[sl][mm] = False
        if sp in ("soccer", "tennis", "basketball", "multi") and g.area > 180:
            edge = burn([(g.exterior.buffer(0.6), 1)] if g.geom_type == "Polygon" else [], window=win).astype(bool)
            r = g.minimum_rotated_rectangle
            if r.geom_type == "Polygon":
                q = np.asarray(r.exterior.coords)
                if math.dist(q[0], q[1]) > math.dist(q[1], q[2]):
                    q = q[1:]
                mid = LineString([(q[0] + q[1]) / 2, (q[2] + q[3]) / 2])
                a, b = np.asarray(mid.coords)
                c = (a + b) / 2
                u = (b - a) / max(1e-6, np.hypot(*(b - a)))
                half = math.dist(q[0], q[1]) / 2
                n = np.array([-u[1], u[0]]) * half
                extra = [LineString([c - n, c + n]).buffer(0.5)]
                if sp == "soccer" and g.area > 2500:
                    extra.append(Point(c).buffer(9).exterior.buffer(0.5))
                    s.setdefault("goals", []).extend([(a + u * 1.0, u), (b - u * 1.0, -u)])
                edge |= burn([(e, 1) for e in extra], window=win).astype(bool)
            S[sl][edge & mm] = B["white_concrete"]
    m = area("", ("highway", {"pedestrian", "footway", "platform", "service"}), ("place", {"square"}), ("amenity", {"marketplace"}))
    S[m], lawn[m] = B["polished_andesite"], False
    m = area("", ("amenity", {"parking", "bicycle_parking", "fuel"}))
    S[m], lawn[m] = B["gray_concrete"], False
    m = area("", ("amenity", {"parking_space"}))
    S[m], lawn[m] = B["andesite"], False
    m = area("", ("leisure", {"swimming_pool"}))
    pool = m
    s_ped = [(g, B[L.surface(t)]) for g, t in A if t.get("area:highway") or t.get("highway") in ("pedestrian", "footway", "service") and t.get("area") == "yes"]
    if s_ped:
        a = burn(s_ped, "u2")
        S[a > 0], lawn[a > 0] = a[a > 0], False
        del a
    log("Flächen fertig")

    # ---------------------------------------------------------------- Wasser
    wa = [(g, 1) for g, t in A if (t.get("natural") == "water" or t.get("waterway") == "riverbank" or "water" in t and t.get("natural") != "wetland") and t.get("tunnel") is None]
    lake = burn(wa).astype(bool)
    WW = {"river": 5, "stream": 2.2, "canal": 3, "ditch": 1.5, "drain": 1.5}
    streams = [(LineString(w["c"]).buffer(max(0.8, (L.num(w["t"].get("width")) or WW[w["t"]["waterway"]]) / 2)), 1) for w in osm.ways
               if w["t"].get("waterway") in WW and not w["closed"] and w["t"].get("tunnel") in (None, "no") and w["t"].get("intermittent") != "yes"]
    flow = burn(streams).astype(bool)
    WL = np.full((D, W), -999, "i2")
    low5 = ndi.minimum_filter(Hr, 5)
    WL[flow] = low5[flow] - 1
    lab, n = ndi.label(lake)
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        mm = lab[sl] == i
        big = max(mm.shape) > 350 and mm.mean() < 0.35
        WL[sl][mm] = low5[sl][mm] - 1 if big else int(np.percentile(low5[sl][mm], 15)) - 1
    del lab
    pm, _ = ndi.label(pool)
    for i, sl in enumerate(ndi.find_objects(pm), 1):
        mm = pm[sl] == i
        WL[sl][mm] = int(np.median(H[sl][mm]))
    del pm
    water = lake | flow | pool

    # ---------------------------------------------------------------- Straßen
    ground = [w for w in ways if not w["bridge"] and not w["tunnel"]]
    order = {"foot": 0, "car": 2, "rail": 1}
    prio = lambda w: (order[w["k"]], w["w"]) if w["t"].get("highway") != "service" else (0.5, w["w"])
    ground.sort(key=prio)
    walk = []
    for w in ground:
        t, h = w["t"], w["t"].get("highway")
        sw = t.get("sidewalk") or ("both" if t.get("sidewalk:both") == "yes" else None)
        if h in ("residential", "tertiary", "secondary", "primary", "living_street", "unclassified") and sw not in ("no", "none", "separate") and t.get("sidewalk:both") not in ("separate", "no"):
            if sw is None and (h in ("unclassified", "living_street") or not resid[ix(*w["line"].interpolate(0.5, True).coords[0])]):
                continue
            r = w["w"] / 2 + 1.9
            if sw in ("left", "right"):
                # z zeigt nach Süden, dadurch sind die Seiten gegenüber Shapely vertauscht
                walk.append((w["line"].buffer(r if sw == "right" else -r, single_sided=True), 1))
            else:
                walk.append((w["line"].buffer(r), 1))
    walk = burn(walk).astype(bool) & ~water
    S[walk], lawn[walk] = B["polished_andesite"], False
    kind = burn([(w["line"].buffer(w["w"] / 2, cap_style=2 if w["k"] != "car" else 1), {"foot": 1, "car": 3, "rail": 2}[w["k"]]) for w in ground])
    surf = burn([(w["line"].buffer(w["w"] / 2, cap_style=2 if w["k"] != "car" else 1), B["gravel"] if w["k"] == "rail" else B[L.surface(w["t"])]) for w in ground], "u2")
    m = kind > 0
    S[m], lawn[m] = surf[m], False
    S[bed & (kind == 0)], lawn[bed] = B["gravel"], False
    water &= ~(m | walk) | (pool & ~m)
    WL[~water] = -999
    C[m | walk | water] = 0
    log("Straßen gezeichnet")

    asphalt = {B["gray_concrete"], B["light_gray_concrete"], B["stone_bricks"]}
    white = B["white_concrete"]

    # Brückendecks in zwei Ebenen: Höhe (Oberkante) und Belag
    decks = []
    for lay in (1, 2):
        ws = sorted((w for w in ways if w["bridge"] and (w["layer"] == lay or lay == 2 and w["layer"] > 2)), key=prio)
        sh = [(g, h) for w in ws for g, h in L.seg_shapes(w, 0.9 if w["k"] == "car" else 0.5, 1.2)]
        DH = burn(sh, "f4", -999)
        DS = burn([(w["line"].buffer(w["w"] / 2 + 1, cap_style=3), B["stone_bricks"] if w["k"] == "rail" else B["smooth_stone"]) for w in ws]
                  + [(w["line"].buffer(w["w"] / 2, cap_style=3), B["gravel"] if w["k"] == "rail" else
                      B[{"dirt_path": "spruce_planks", "coarse_dirt": "spruce_planks", "sand": "spruce_planks", "gravel": "spruce_planks", "grass_block": "spruce_planks"}.get(L.surface(w["t"]), L.surface(w["t"]))]) for w in ws], "u2")
        decks.append([DH, DS])
    TH = burn([(g, h) for w in ways if w["tunnel"] and not w["skip"] for g, h in L.seg_shapes(w, 0.3, 1.0)], "f4", -999)

    def deck_or_ground(w, p):
        i, j = p[:, 1] - Z0, p[:, 0] - X0
        if w["bridge"]:
            d = decks[0 if w["layer"] == 1 else 1][0][i, j]
            return np.where(d > -900, np.round(d) - 1, H[i, j]).astype(int)
        if w["tunnel"]:
            d = TH[i, j]
            return np.where(d > -900, np.floor(d + 0.5) - 1, H[i, j]).astype(int)
        return Hr[i, j].astype(int)

    def stripe(w, coords, block, dash=None):
        p = L.clip(L.cells(coords, corners=False))
        if not len(p):
            return
        if dash:
            p = p[np.arange(len(p)) % sum(dash) < dash[0]]
        i, j = p[:, 1] - Z0, p[:, 0] - X0
        arr = decks[0 if w["layer"] == 1 else 1][1] if w["bridge"] else S
        ok = np.isin(arr[i, j], list(asphalt))
        arr[i[ok], j[ok]] = block

    nodes_dir = {}
    for w in ways:
        t, h = w["t"], w["t"].get("highway")
        if w["k"] != "car" or w["tunnel"]:
            continue
        for i, k in enumerate(w["ids"]):
            a, b = max(0, i - 1), min(len(w["ids"]) - 1, i + 1)
            c = w["line"].coords
            nodes_dir.setdefault((round(c[i][0], 1), round(c[i][1], 1)), ((c[b][0] - c[a][0], c[b][1] - c[a][1]), w))
        if L.surface(t) != "gray_concrete":
            continue
        lanes = int(L.num(t.get("lanes"), 0) or 0)
        one = t.get("oneway") == "yes" or h == "motorway"
        line = w["line"]
        if h in ("motorway", "trunk", "motorway_link", "trunk_link") or one and lanes > 1:
            n = lanes or 2
            lw = 3.5
            for q in range(n + 1):
                off = (q - n / 2) * lw
                solid = q in (0, n)
                if solid and h not in ("motorway", "trunk", "motorway_link", "trunk_link"):
                    continue
                o = line.offset_curve(off) if abs(off) > 0.01 else line
                for part in getattr(o, "geoms", [o]):
                    if part.length > 2:
                        stripe(w, part.coords, white, None if solid else (4, 6))
        elif not one and h in ("primary", "secondary", "tertiary") or lanes >= 2 and h in ("residential", "unclassified") and not one and w["w"] > 6.2:
            stripe(w, line.coords, white, (3, 4))

    objs = []  # (Art, x, z, Angaben)
    n_zebra = 0
    for x, z, t in osm.nodes:
        if t.get("highway") != "crossing":
            continue
        nd = nodes_dir.get((round(x, 1), round(z, 1)))
        c = t.get("crossing")
        mk = t.get("crossing:markings")
        zebra = c == "zebra" or mk == "zebra" or t.get("crossing_ref") == "zebra" or c in ("uncontrolled", "marked") and mk not in ("no", "surface")
        if nd is None or c not in ("traffic_signals",) and not zebra:
            continue
        (dx, dz), w = nd
        ln = math.hypot(dx, dz) or 1
        u, v = np.array([dx, dz]) / ln, np.array([-dz, dx]) / ln
        r = int(w["w"] / 2 + 3)
        q = np.array([(i, j) for i in range(-r, r + 1) for j in range(-r, r + 1)]) + np.floor([x, z]).astype(int)
        rel = q + 0.5 - [x, z]
        al, ac = rel @ u, rel @ v
        if zebra:
            ok = (np.abs(al) <= 1.6) & (np.abs(ac) <= w["w"] / 2) & (np.floor(ac + 50.5).astype(int) % 2 == 0)
            n_zebra += 1
        else:
            ok = (np.abs(np.abs(al) - 2) <= 0.5) & (np.abs(ac) <= w["w"] / 2)
        q = L.clip(q[ok])
        k = np.isin(S[q[:, 1] - Z0, q[:, 0] - X0], list(asphalt))
        S[q[k, 1] - Z0, q[k, 0] - X0] = white

    # ---------------------------------------------------------------- Schienen
    rails = []
    railcell = np.zeros((D, W), bool)
    for w in ways:
        if w["k"] == "rail" and not w["skip"]:
            p = L.clip(L.cells(w["line"].coords))
            if len(p) < 2:
                continue
            y = deck_or_ground(w, p) + 1
            rails += [(a, b, c, B[d]) for a, b, c, d in L.rail_blocks(p, y)]
            if not w["bridge"]:
                railcell[p[:, 1] - Z0, p[:, 0] - X0] = True
    s["rails"] = np.array(rails, "i4").reshape(-1, 4)
    H[kind == 2] = Hr[kind == 2]
    H[railcell] = Hr[railcell]
    slabable = np.isin(S, list(PAVED_SLAB))
    use_h2 = slabable & ~railcell & (kind != 2) & ~pool
    SL = use_h2 & odd
    H = np.where(use_h2, H, Hr).astype("i2")
    plat = burn([(g, 1) for g, t in A if t.get("railway") == "platform"]
                + [(LineString(w["c"]).buffer(1.6), 1) for w in osm.ways if w["t"].get("railway") == "platform" and not w["closed"]]).astype(bool) & (kind != 2)
    log("Markierungen, %d Zebrastreifen, %d Schienen" % (n_zebra, len(rails)))

    # ---------------------------------------------------------------- Gewässerbett
    dist = np.minimum(ndi.distance_transform_cdt(water, "chessboard"), 12)
    depth = np.where(lake, np.minimum(1 + dist // 2, 5), 1)
    depth[pool] = 2
    ring = ndi.binary_dilation(water, np.ones((3, 3))) & ~water
    lvl = ndi.maximum_filter(np.where(water, WL, -999), 3)
    H[ring] = np.maximum(H[ring], lvl[ring])
    H[water] = WL[water] - depth[water]
    S[water] = np.where(noise[water] < 0.45, B["gravel"], np.where(noise[water] < 0.7, B["sand"], B["dirt"]))
    S[pool & water] = B["light_blue_concrete"]
    SL[water] = False
    lawn[water] = False
    del dist, depth, ring, lvl

    s.update(ways=None, nodes=osm.nodes)
    s["decks"], s["TH"] = decks, TH

    # ---------------------------------------------------------------- Gebäude
    from houses import plan_buildings
    plan_buildings(s, raw, osmb, osm, H, S, C, SL, WL, kind, lawn, B, log, deck)
    BID, BTOP = s["BID"], s["BTOP"]
    lawn &= BID == 0
    # dicht bebaute Innenstadt: Lücken ohne eigene Angabe sind gepflastert, nicht grün
    green = area("", ("landuse", {"grass", "village_green", "cemetery", "allotments", "meadow", "flowerbed", "forest"}), ("leisure", {"park", "garden", "playground"}))
    dense = ndi.zoom(ndi.gaussian_filter((BID > 0).reshape(D // 8, 8, W // 8, 8).mean((1, 3)), 3), 8, order=1) > 0.42
    m = dense & lawn & ~green & (S == grass)
    S[m], lawn[m], C[m] = B["polished_andesite"], False, 0
    del green, dense, m
    plat &= BID == 0

    # ---------------------------------------------------------------- Zäune, Mauern, Hecken
    LN = np.zeros((D, W), "u1")
    LH = np.zeros((D, W), "u1")
    K = {"fence": FENCE, "hedge": HEDGE, "wall": WALL, "retaining_wall": WALL, "chain": BARS, "guard_rail": BARS, "handrail": BARS, "city_wall": WALL}
    for w in osm.ways:
        t = w["t"]
        k = K.get(t.get("barrier"))
        if not k or not near.intersects(LineString(w["c"])):
            continue
        if k == FENCE and t.get("fence_type") in ("metal", "chain_link", "railing", "metal_bars", "wire", "bars"):
            k = BARS
        hh = L.num(t.get("height"))
        hh = int(round(min(5, max(1, hh)))) if hh else {HEDGE: 2 if (w["id"] % 3 == 0) else 1, FENCE: 1, BARS: 2, WALL: 2}[k] if t["barrier"] not in ("chain", "guard_rail", "handrail") else 1
        if k == WALL and (t.get("wall") == "noise_barrier" or hh >= 3):
            k = TALL
            hh = max(hh, 3)
        p = L.clip(L.cells(w["c"]))
        LN[p[:, 1] - Z0, p[:, 0] - X0] = k
        LH[p[:, 1] - Z0, p[:, 0] - X0] = hh
    free = (BID == 0) & (kind == 0) & ~water & (s["PASS"] == 0)
    LN[~free] = 0
    for x, z, t in osm.nodes:
        if t.get("barrier") in ("gate", "swing_gate", "wicket_gate") and X0 + 3 < x < X0 + W - 3 and Z0 + 3 < z < Z0 + D - 3:
            i, j = (int(v) for v in ix(x, z))
            if BID[i, j] == 0 and not water[i, j] and (LN[i - 1 : i + 2, j - 1 : j + 2] > 0).sum() >= 1:
                LN[i, j], LH[i, j] = GATE, 1
    SL[LN > 0] = False
    C[LN > 0] = 0

    # ---------------------------------------------------------------- Bewuchs
    wild = lawn & (LN == 0) & (C == 0) & (S == grass)
    dens = np.where(meadow, 0.42, np.where(forest, 0.12, 0.07)) * np.clip(1 + 0.35 * patch, 0.2, 2)
    m = wild & (noise < dens)
    C[m] = B["short_grass"]
    m = forest & (C == 0) & lawn & (LN == 0)
    C[m & (noise > 0.93)] = B["fern"]
    C[m & (noise > 0.78) & (noise < 0.9)] = B["leaf_litter[facing=north,segment_amount=3]"]
    fl = ["dandelion", "poppy", "oxeye_daisy", "cornflower", "azure_bluet"]
    fm = wild & (C == 0) & (noise > np.where(meadow, 0.965, 0.993)) & ~forest
    pick = (noise * 1e5).astype(int) % len(fl)
    for i, f in enumerate(fl):
        C[fm & (pick == i)] = B[f]
    bed = area("", ("landuse", {"flowerbed"}), ("natural", {"shrubbery"})) & lawn & (LN == 0)
    fl2 = ["red_tulip", "pink_tulip", "white_tulip", "allium", "orange_tulip", "oxeye_daisy"]
    pick = (noise * 1e5).astype(int) % 6
    for i, f in enumerate(fl2):
        C[bed & (pick == i) & (patch + noise > 0.3)] = B[f]
    heath = area("", ("natural", {"heath"})) & lawn & (LN == 0)
    C[heath & (noise < 0.45)] = B["fern"]
    C[heath & (noise > 0.8)] = B["pink_petals[facing=north,flower_amount=4]"]
    C[(H < -100) | SL] = 0

    trees = plant(osm, A, S, C, lawn, forest, resid, BID, kind, walk, water, LN, B, val, near)
    s["trees"] = trees
    from things import collect
    collect(s, osm, objs, S, H, SL, kind, BID, water, LN, walk, decks, nodes_dir, near, B)
    clear = lambda x, z: not deck[z - Z0, x - X0]  # nichts durch Brücken wachsen lassen
    s["trees"] = trees = [t for t in trees if clear(t[0], t[1])]
    objs = [o for o in objs if clear(o[1], o[2])]
    s["objs"] = objs
    inside = burn([(osm.border, 1)]).astype(bool) | s.pop("extra")
    s.update(H=H, S=S, C=C, SL=SL, WL=WL, LN=LN, LH=LH, inside=inside, kind=kind, forest=forest, plat=plat, names=B.names)
    log("Vorbereitung fertig:", len(trees), "Bäume,", len(objs), "Dinge, %.2f km² Stadtfläche" % (inside.sum() / 1e6))
    return s


SPECIES = {"betula": "birch", "picea": "spruce", "pinus": "spruce", "abies": "spruce", "larix": "spruce", "taxus": "spruce", "pseudotsuga": "spruce",
           "prunus": "cherry", "quercus": "oak", "fagus": "dark_oak", "tilia": "oak", "acer": "oak", "platanus": "oak", "aesculus": "dark_oak", "carpinus": "oak"}


def plant(osm, A, S, C, lawn, forest, resid, BID, kind, walk, water, LN, B, val, near):
    """Bäume: aus OSM einzeln, in Reihen, dazu Wald, Gebüsch und Gartenbäume → (x, z, Art, Größe)"""
    out = []
    rng = np.random.default_rng(7)
    used = np.zeros((D, W), bool)

    def add(x, z, sp, size, gap):
        i, j = int(math.floor(z)) - Z0, int(math.floor(x)) - X0
        if not (8 <= i < D - 8 and 8 <= j < W - 8) or BID[i, j] or water[i, j] or kind[i, j] >= 2 or LN[i, j]:
            return
        if used[i - gap : i + gap + 1, j - gap : j + gap + 1].any() or (BID[i - 1 : i + 2, j - 1 : j + 2] > 0).any():
            return
        used[i, j] = True
        out.append((j + X0, i + Z0, sp, size))

    def species(t):
        g = (t.get("genus") or t.get("species") or t.get("genus:de") or "").lower().split(" ")[0]
        if g in SPECIES:
            return SPECIES[g]
        return "spruce" if t.get("leaf_type") == "needleleaved" else ["oak", "oak", "birch", "dark_oak"][rng.integers(4)]

    def size(t):
        h = L.num(t.get("height")) or (L.num(t.get("diameter_crown")) or 0) * 1.4
        return int(np.clip(round((h - 4) / 4), 0, 4)) if h else int(rng.choice([1, 1, 2, 2, 3]))

    for x, z, t in osm.nodes:
        if t.get("natural") == "tree":
            add(x, z, species(t), size(t), 1)
        elif t.get("natural") == "shrub":
            add(x, z, "bush", 0, 0)
    n1 = len(out)
    for w in osm.ways:
        if w["t"].get("natural") == "tree_row":
            l = LineString(w["c"])
            sp = species(w["t"])
            for q in np.arange(2, l.length, 8):
                p = l.interpolate(q)
                add(p.x, p.y, sp, 2, 2)
    n2 = len(out)
    needle = burn([(g, 1) for g, t in A if (t.get("landuse") == "forest" or t.get("natural") == "wood") and t.get("leaf_type") == "needleleaved"]).astype(bool)
    openw = ndi.binary_erosion(kind == 0, np.ones((3, 3))) & (S != B["sand"])
    step = 6
    gi, gj = np.mgrid[8 : D - 8 : step, 8 : W - 8 : step]
    gi = (gi + rng.integers(0, step, gi.shape)).ravel()
    gj = (gj + rng.integers(0, step, gj.shape)).ravel()
    ok = forest[gi, gj] & openw[gi, gj] & lawn[gi, gj]
    r = rng.random(len(gi))
    for i, j, q in zip(gi[ok], gj[ok], r[ok]):
        sp = "spruce" if needle[i, j] and q < 0.85 else "birch" if q < 0.16 else "dark_oak" if q < 0.45 else "spruce" if q > 0.95 else "oak"
        add(j + X0, i + Z0, sp, int(rng.choice([1, 2, 3, 3, 4])), 2)
    n3 = len(out)
    scrub = burn(val(("natural", {"scrub"}))).astype(bool) & lawn & (kind == 0)
    ii, jj = np.nonzero(scrub & (rng.random((D, W), "f4") < 0.09))
    for i, j in zip(ii, jj):
        add(j + X0, i + Z0, "bush", int(rng.integers(3)), 1)
    orch = burn(val(("landuse", {"orchard"}))).astype(bool) & lawn & (kind == 0)
    for i, j in np.argwhere(orch)[::1]:
        if i % 7 == 0 and j % 7 == 0:
            add(j + X0, i + Z0, "cherry", 0, 3)
    # Gärten: OSM kennt hier fast keine Bäume, deshalb sparsam ergänzt
    away = ~ndi.binary_dilation(BID > 0, np.ones((5, 5)))
    gard = resid & lawn & (kind == 0) & away & (S == B["grass_block"])
    park = burn(val(("leisure", {"park"}), ("landuse", {"cemetery"}))).astype(bool) & lawn & (kind == 0) & away & (S == B["grass_block"])
    ii, jj = np.nonzero(park & (rng.random((D, W), "f4") < 0.005))
    for i, j in zip(ii, jj):
        add(j + X0, i + Z0, ["oak", "oak", "dark_oak", "birch", "bush"][rng.integers(5)], int(rng.integers(1, 5)), 4)
    ii, jj = np.nonzero(gard & (rng.random((D, W), "f4") < 0.006))
    for i, j in zip(ii, jj):
        q = rng.random()
        add(j + X0, i + Z0, "bush" if q < 0.72 else "cherry" if q < 0.8 else "birch" if q < 0.88 else "oak", int(rng.integers(2)), 3)
    print("         Bäume: %d aus OSM, %d in Reihen, %d Wald, %d Büsche, Park- und Gartenbäume" % (n1, n2 - n1, n3 - n2, len(out) - n3))
    return out
