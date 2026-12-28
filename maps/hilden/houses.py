"""Gebäude: aus LoD2-Dachflächen werden hohle Häuser mit Dach, Fenstern, Geschossen, Türen und Licht."""
import collections
import math

import numpy as np
from scipy import ndimage as ndi
from shapely.geometry import LineString, Polygon

import layers as L
from geo import D, W, X0, Z0, burn

FULL, SLABTOP, STAIR = 0, 1, 2
FACE = ["east", "west", "south", "north"]  # +x, -x, +z, -z
DIRS = [(0, 1), (0, -1), (1, 0), (-1, 0)]  # (dz, dx) passend zu FACE
CHURCH = {"church", "chapel", "cathedral", "mosque", "synagogue"}
PUBLIC = {"school", "kindergarten", "hospital", "public", "civic", "university", "college", "office", "government", "townhall", "hotel", "fire_station", "train_station"}
HALL = {"industrial", "warehouse", "hangar", "sports_hall", "sports_centre", "supermarket", "manufacture", "stable", "barn", "farm_auxiliary", "greenhouse", "grandstand", "storage_tank"}
SMALL = {"garage", "garages", "shed", "carport", "hut", "cabin", "service", "transformer_tower", "bunker", "allotment_house", "toilets", "kiosk", "roof", "container", "substation"}

# Dach: Treppe, Stufe, voller Block
ROOF = {
    "dark": ("deepslate_tile_stairs", "deepslate_tile_slab", "deepslate_tiles"),
    "red": ("brick_stairs", "brick_slab", "bricks"),
    "brown": ("dark_oak_stairs", "dark_oak_slab", "dark_oak_planks"),
    "maroon": ("nether_brick_stairs", "nether_brick_slab", "nether_bricks"),
    "slate": ("polished_blackstone_brick_stairs", "polished_blackstone_brick_slab", "polished_blackstone_bricks"),
    "copper": ("waxed_oxidized_cut_copper_stairs", "waxed_oxidized_cut_copper_slab", "waxed_oxidized_cut_copper"),
    "gray": ("andesite_stairs", "smooth_stone_slab", "smooth_stone"),
    "light": ("quartz_stairs", "light_gray_concrete_slab", "light_gray_concrete"),
    "tar": ("deepslate_tile_stairs", "gray_concrete_slab", "gray_concrete"),
    "gravel": ("andesite_stairs", "andesite_slab", "andesite"),
    "green": ("mossy_cobblestone_stairs", "mossy_cobblestone_slab", "moss_block"),
}
WALLS = ["white_concrete", "white_concrete", "white_concrete", "quartz_block", "smooth_sandstone", "bricks", "bricks", "bricks",
         "white_terracotta", "light_gray_concrete", "calcite", "polished_diorite"]


def rgb(c):
    names = {"black": (20, 20, 20), "brown": (110, 70, 40), "red": (170, 50, 40), "white": (240, 240, 240), "grey": (128, 128, 128),
             "gray": (128, 128, 128), "beige": (230, 220, 190), "green": (80, 130, 80), "yellow": (230, 210, 90), "lightyellow": (250, 245, 200), "orange": (220, 140, 60), "blue": (70, 90, 170)}
    c = (c or "").strip().lower()
    if c in names:
        return names[c]
    if len(c) == 7 and c[0] == "#":
        try:
            return tuple(int(c[i : i + 2], 16) for i in (1, 3, 5))
        except ValueError:
            return None
    return None


WALL_RGB = {"white_concrete": (225, 228, 230), "smooth_sandstone": (223, 214, 170), "bricks": (150, 97, 83), "light_gray_concrete": (140, 140, 132),
            "white_terracotta": (210, 178, 161), "yellow_terracotta": (186, 133, 35), "gray_concrete": (70, 73, 77), "brown_terracotta": (85, 60, 45),
            "red_concrete": (142, 33, 33), "green_terracotta": (76, 83, 42), "cut_sandstone": (218, 206, 160), "stone_bricks": (122, 122, 122)}
ROOF_RGB = {"dark": (55, 55, 58), "red": (165, 85, 70), "brown": (75, 50, 25), "gray": (130, 130, 130), "light": (190, 190, 190), "copper": (90, 165, 140), "green": (90, 120, 60), "maroon": (110, 40, 40)}


def nearest(table, c):
    return min(table, key=lambda k: sum((a - b) ** 2 for a, b in zip(table[k], c)))


def rasterize(polys):
    """Dachflächen → (x0, z0, Maske, Höhe, steil?, Steigungsrichtung)"""
    pts = np.vstack([r[0] for r in polys])
    x0, z0 = int(math.floor(pts[:, 0].min())) - 1, int(math.floor(pts[:, 1].min())) - 1
    w, d = int(math.ceil(pts[:, 0].max())) + 1 - x0, int(math.ceil(pts[:, 1].max())) + 1 - z0
    m = np.zeros((d, w), bool)
    Z = np.zeros((d, w), "f4")
    G = np.full((d, w), -1, "i1")
    zz, xx = np.mgrid[0:d, 0:w]
    for rings in polys:
        r = rings[0]
        a = np.column_stack([r[:, 0] - x0, r[:, 1] - z0, np.ones(len(r))])
        coef = np.linalg.lstsq(a, r[:, 2], rcond=None)[0]
        c = burn([(Polygon(r[:, :2], [q[:, :2] for q in rings[1:] if len(q) > 2]), 1)], window=(x0, z0, w, d)).astype(bool)
        if not c.any():
            continue
        z = np.clip(coef[0] * (xx + 0.5) + coef[1] * (zz + 0.5) + coef[2], r[:, 2].min(), r[:, 2].max())
        c &= ~m | (z > Z)
        Z[c], m[c] = z[c], True
        gx, gz = coef[0], coef[1]
        s = max(abs(gx), abs(gz))
        G[c] = -1 if not 0.5 < s < 1.7 else (0 if gx > 0 else 1) if abs(gx) >= abs(gz) else (2 if gz > 0 else 3)
    return x0, z0, m, Z, G


def plan_buildings(s, raw, osmb, osm, H, S, C, SL, WL, kind, lawn, B, log, deck):
    O = burn([(g, i + 1) for i, (g, _) in enumerate(osmb)], "i4")
    grid = burn([(s["border"], 1)]).astype(bool)
    BID = np.zeros((D, W), "i4")
    BTOP = np.full((D, W), -999, "i2")
    extra = np.zeros((D, W), bool)
    PASS = burn([(LineString(w["c"]).buffer(max(1.5, L.width(w["t"]) / 2)), 1) for w in osm.ways if w["t"].get("tunnel") == "building_passage"])
    plans = []

    def register(p):
        x0, z0, m = p["x0"], p["z0"], p["m"]
        d, w = m.shape
        if x0 < X0 + 16 or z0 < Z0 + 16 or x0 + w > X0 + W - 16 or z0 + d > Z0 + D - 16:
            return
        sl = (slice(z0 - Z0, z0 - Z0 + d), slice(x0 - X0, x0 - X0 + w))
        # LoD2 führt auch Brücken als Bauwerk; die entstehen schon aus dem Wegenetz
        if m.any() and deck[sl][m].mean() > 0.35:
            return
        m &= (BID[sl] == 0) & ~deck[sl]
        lab, n = ndi.label(m)
        if n > 1:  # Splitter weglassen
            cnt = np.bincount(lab.ravel())
            m &= cnt[lab] >= 4
        if m.sum() < 4:
            return
        cx, cz = np.argwhere(m).mean(0)[::-1]
        if not grid[sl][min(d - 1, int(cz)), min(w - 1, int(cx))]:
            return
        p["sl"] = sl
        p["id"] = len(plans) + 1
        BID[sl][m] = p["id"]
        extra[sl] |= ndi.binary_dilation(m)
        plans.append(p)

    for knd, height, polys in raw:
        polys = [p for p in polys if len(p[0]) > 2]
        if not polys:
            continue
        x0, z0, m, Z, G = rasterize(polys)
        register({"x0": x0, "z0": z0, "m": m, "Z": Z, "G": G, "kind": knd})
    n_lod = len(plans)
    # Gebäude, die nur OSM kennt (neuere Häuser, Schuppen, Dächer)
    for i, (g, t) in enumerate(osmb, 1):
        if g.area < 5 or t.get("location") == "underground":
            continue
        x0, z0, x1, z1 = (int(math.floor(v)) for v in g.bounds)
        x0, z0 = x0 - 1, z0 - 1
        win = (x0, z0, x1 - x0 + 3, z1 - z0 + 3)
        if win[0] < X0 or win[1] < Z0 or x0 + win[2] > X0 + W or z0 + win[3] > Z0 + D:
            continue
        m = burn([(g, 1)], window=win).astype(bool)
        sl = (slice(z0 - Z0, z0 - Z0 + win[3]), slice(x0 - X0, x0 - X0 + win[2]))
        if not m.any() or (BID[sl][m] > 0).mean() > 0.35:
            continue
        lv = L.num(t.get("building:levels"))
        hh = L.num(t.get("height")) or (lv * 3 + 0.5 if lv else 2.5 if t["building"] in SMALL or g.area < 40 else 6.5)
        register({"x0": x0, "z0": z0, "m": m, "Z": np.full(m.shape, min(hh, 60), "f4"), "G": np.full(m.shape, -1, "i1"), "kind": 3 if t["building"] in SMALL else 0})
    log("Gebäude: %d aus LoD2, %d nur aus OSM" % (n_lod, len(plans) - n_lod))

    # Eigenschaften, Sockelhöhe, Dachhöhen
    for p in plans:
        sl, m = p["sl"], p["m"]
        ids = O[sl][m]
        ids = ids[ids > 0]
        oid = int(np.bincount(ids).argmax()) if len(ids) else 0
        t = osmb[oid - 1][1] if oid else {}
        p["seed"] = oid or (p["x0"] & 0xFFFF) * 65537 + (p["z0"] & 0xFFFF)
        ty = t.get("building", "yes")
        am = t.get("amenity")
        area = int(m.sum())
        hmax = float(np.percentile(p["Z"][m], 90))
        if ty in CHURCH or am == "place_of_worship":
            c = "church"
        elif ty in ("roof", "carport"):
            c = "roof"
        elif ty in SMALL or p["kind"] == 3 or area < 28 and hmax < 4:
            c = "garage" if ty in ("garage", "garages") or ty == "yes" and p["kind"] == 3 else "shed"
        elif ty in HALL or t.get("leisure") in ("sports_hall", "sports_centre", "swimming_pool") or t.get("shop") in ("supermarket", "doityourself", "car", "furniture") or p["kind"] == 1 and area > 500 and not L.num(t.get("building:levels"), 0) > 2:
            c = "hall"
        elif ty in ("retail", "commercial") or t.get("shop") or am in ("restaurant", "cafe", "bank", "pharmacy", "fast_food", "pub", "bar"):
            c = "shop"
        elif ty in PUBLIC or am in ("school", "kindergarten", "townhall", "hospital", "library", "community_centre") or p["kind"] == 2:
            c = "public"
        else:
            c = "home"
        p["c"], p["t"] = c, t
        b = int(np.median(H[sl][m]))
        p["b"] = b
        Z = np.maximum(p["Z"], 2.5 if c in ("garage", "shed", "roof") else 3.0)
        G = p["G"]
        full = np.floor(Z * 2 + 0.5).astype(int)
        top = np.where(G >= 0, STAIR, np.where(full % 2 == 1, SLABTOP, FULL)).astype("i1")
        R = np.where(G >= 0, np.floor(Z + 0.75).astype(int), (full + 1) // 2)
        R = np.maximum(R, 3)
        p["R"], p["top"] = R.astype("i2"), top
        BTOP[sl][m] = b + R[m]
        style(p, area, hmax)
    # Boden erst jetzt einebnen, damit Nachbarhäuser sich nicht beeinflussen
    for p in plans:
        sl, m = p["sl"], p["m"]
        H[sl][m] = p["b"]
        S[sl][m] = B["smooth_stone"]
        C[sl][m] = 0
        SL[sl][m] = False
        WL[sl][m] = -999
        del p["Z"]
    doors(plans, osm, H, S, SL, C, BID, BTOP, kind, PASS, B, log)
    s["BID"], s["BTOP"], s["PASS"], s["extra"], s["plans"] = BID, BTOP, PASS, extra, plans


def style(p, area, hmax):
    t, c = p["t"], p["c"]
    r = np.random.default_rng(p["seed"])
    hood = np.random.default_rng(((p["x0"] // 70) & 0xFFF) * 4099 + ((p["z0"] // 70) & 0xFFF))
    favourite = WALLS[hood.integers(len(WALLS))]
    wall = favourite if r.random() < 0.55 else WALLS[r.integers(len(WALLS))]
    if c == "church":
        wall = "stone_bricks"
    elif c == "hall":
        wall = ["light_gray_concrete", "white_concrete", "light_gray_concrete", "bricks", "smooth_stone"][r.integers(5)]
    elif c == "public":
        wall = ["bricks", "white_concrete", "light_gray_concrete", "smooth_sandstone"][r.integers(4)]
    elif c in ("garage",):
        wall = ["white_concrete", "light_gray_concrete", "smooth_stone"][r.integers(3)]
    elif c == "shed":
        wall = ["spruce_planks", "oak_planks", "light_gray_concrete"][r.integers(3)]
    if t.get("building:material") in ("brick", "bricks"):
        wall = "bricks"
    elif t.get("building:material") == "wood":
        wall = "spruce_planks"
    if rgb(t.get("building:colour")):
        wall = nearest(WALL_RGB, rgb(t["building:colour"]))
    steep = (p["G"][p["m"]] >= 0).mean() > 0.3
    if steep and c != "church":
        roof = ["dark", "dark", "dark", "red", "red", "slate", "brown", "maroon"][hood.integers(8) if r.random() < 0.6 else r.integers(8)]
        if wall == "bricks" and roof in ("red", "maroon"):
            roof = "dark"
    elif c == "church":
        roof = "dark"
    else:
        roof = ["gray", "tar", "gravel", "tar", "light"][r.integers(5)]
    mat = {"copper": "copper", "slate": "slate", "grass": "green", "gras": "green", "gravel": "gravel", "tar_paper": "tar", "metal": "light" if not steep else "dark"}.get(t.get("roof:material"))
    if mat:
        roof = mat
    if rgb(t.get("roof:colour")):
        roof = nearest(ROOF_RGB, rgb(t["roof:colour"]))
    if roof == "green" and steep:
        roof = "copper" if t.get("roof:material") == "copper" else "dark"
    p["wall"], p["roof"] = wall, roof
    p["door"] = ["oak", "spruce", "dark_oak", "birch", "acacia"][r.integers(5)]
    p["floor"] = "smooth_stone" if c in ("hall", "public", "shop", "church") else ["oak_planks", "spruce_planks", "birch_planks"][r.integers(3)]
    p["glass"] = "gray_stained_glass" if c in ("public", "hall") and r.random() < 0.5 else "glass"
    p["phase"] = int(r.integers(4))
    lv = L.num(t.get("building:levels"))
    p["floors"] = c not in ("church", "hall", "garage", "shed", "roof") or c == "hall" and (lv or 0) > 1
    p["doors"] = []


def outward(m):
    """je Richtung (FACE): liegt der Nachbar außerhalb des Gebäudes?"""
    q = np.pad(m, 1)
    d, w = m.shape
    return [m & ~q[1 + dz : 1 + dz + d, 1 + dx : 1 + dx + w] for dz, dx in DIRS]


def doors(plans, osm, H, S, SL, C, BID, BTOP, kind, PASS, B, log):
    ent = collections.defaultdict(list)
    for x, z, t in osm.nodes:
        e = t.get("entrance")
        if e and e != "garage" and X0 + 9 < x < X0 + W - 9 and Z0 + 9 < z < Z0 + D - 9:
            i, j = int(z - Z0), int(x - X0)
            w = BID[i - 2 : i + 3, j - 2 : j + 3]
            for k in np.unique(w[w > 0]):
                ent[int(k)].append((x, z))
    near = ndi.distance_transform_edt(kind == 0).astype("f4")
    n = 0
    for p in plans:
        c = p["c"]
        if c == "roof":
            continue
        m, sl, b = p["m"], p["sl"], p["b"]
        out = outward(m)
        cnt = sum(o.astype(int) for o in out)
        inner = m & (cnt == 0)
        cand = []
        for k, (dz, dx) in enumerate(DIRS):
            for i, j in np.argwhere(out[k] & (cnt == 1)):
                gi, gj = i + p["z0"] - Z0, j + p["x0"] - X0
                oi, oj = gi + dz, gj + dx
                if BID[oi, oj] or PASS[gi, gj] or abs(int(H[oi, oj]) - b) > 2 or p["R"][i, j] < 3 or not inner[i - dz, j - dx]:
                    continue
                cand.append((float(near[oi, oj]) + abs(int(H[oi, oj]) - b) * 2, i, j, k, gi, gj, oi, oj))
        if not cand:
            continue
        chosen = []
        for x, z in ent.get(p["id"], [])[:8]:
            q = min(cand, key=lambda q: (q[5] + X0 + 0.5 - x) ** 2 + (q[4] + Z0 + 0.5 - z) ** 2)
            if (q[5] + X0 + 0.5 - x) ** 2 + (q[4] + Z0 + 0.5 - z) ** 2 < 9:
                chosen.append(q)
        if not chosen:
            best = min(q[0] for q in cand)
            pool = [q for q in cand if q[0] <= best + 1.5 and q[3] == min(cand, key=lambda q: q[0])[3]]
            chosen = [pool[len(pool) // 2 if c in ("church", "garage") else len(pool) // 3]]
        seen = set()
        for q in chosen:
            if (q[1], q[2]) in seen or (q[1] - 1, q[2]) in seen or (q[1] + 1, q[2]) in seen or (q[1], q[2] - 1) in seen or (q[1], q[2] + 1) in seen:
                continue
            seen.add((q[1], q[2]))
            p["doors"].append((q[1], q[2], q[3]))
            oi, oj = q[6], q[7]
            if H[oi, oj] != b or SL[oi, oj]:
                H[oi, oj] = b
                SL[oi, oj] = False
            C[oi, oj] = 0
            if S[oi, oj] == B["grass_block"]:
                S[oi, oj] = B["polished_andesite"]
            n += 1
    log("Türen:", n)


def emit(p, put, H, BTOP, PASS, B):
    """Blöcke eines Gebäudes: put(x, y, z, Block) mit Feldern"""
    m, R, top, G, b, c = p["m"], p["R"].astype(int), p["top"], p["G"], p["b"], p["c"]
    d, w = m.shape
    sl = p["sl"]
    zz, xx = np.mgrid[0:d, 0:w]
    ax, az = xx + p["x0"], zz + p["z0"]
    wall, glass = B[p["wall"]], B[p["glass"]]
    st, sb, fl = ROOF[p["roof"]]
    out = outward(m)
    edge = out[0] | out[1] | out[2] | out[3]
    pas = m & (PASS[sl] > 0)

    def fill(mask, lo, hi, block):
        """Spalten lo..hi (einschließlich, Felder relativ zu b)"""
        k = mask & (hi >= lo)
        if not k.any():
            return
        lo_, n = np.broadcast_to(lo, m.shape)[k], (np.broadcast_to(hi, m.shape) - lo + 1)[k]
        rep = np.repeat(np.arange(len(n)), n)
        off = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        put(ax[k][rep], b + lo_[rep] + off, az[k][rep], block)

    # Dach
    q = np.pad(np.where(m, R, 999), 1, constant_values=999)
    rn = np.minimum.reduce([q[1 + dz : 1 + dz + d, 1 + dx : 1 + dx + w] for dz, dx in DIRS])
    if c == "roof":
        post = edge & ((ax + az) % 5 == 0)
        fill(post, 1, R - 1, B["oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]"])
    else:
        fill(m & ~edge, np.maximum(1, rn), R - 1, B[fl] if (G >= 0).any() else wall)
        fill(edge, np.ones_like(R) * -1, R - 1, wall)
    k = m & (top == FULL)
    put(ax[k], b + R[k], az[k], B[fl])
    k = m & (top == SLABTOP)
    put(ax[k], b + R[k], az[k], B[sb + "[type=bottom,waterlogged=false]"])
    for f in range(4):
        k = m & (top == STAIR) & (G == f)
        if k.any():
            put(ax[k], b + R[k], az[k], B["%s[facing=%s,half=bottom,shape=straight,waterlogged=false]" % (st, FACE[f])])
    if c == "roof":
        return
    inner = m & ~edge
    lamp = B["ochre_froglight[axis=y]"]
    # Geschosse
    put(ax[inner], np.full(inner.sum(), b), az[inner], B[p["floor"]])
    spot = inner & (ax % 7 == 3) & (az % 7 == 3)
    if inner.any() and not spot.any():
        i, j = np.argwhere(inner)[int(inner.sum()) // 2]
        spot = np.zeros_like(inner)
        spot[i, j] = True
    ks = [0]
    if p["floors"]:
        for f in range(1, int(R[m].max()) // 3):
            k = inner & (R >= 3 * f + 3) & (rn > 3 * f)
            if k.sum() < 6:
                break
            put(ax[k], np.full(k.sum(), b + 3 * f), az[k], B[p["floor"]])
            put(ax[k & spot], np.full((k & spot).sum(), b + 3 * f), az[k & spot], lamp)
            ks.append(f)
    put(ax[spot], np.full(spot.sum(), b), az[spot], lamp)
    # Fenster
    HN, TN = [], []
    for dz, dx in DIRS:
        o = (slice(sl[0].start + dz, sl[0].stop + dz), slice(sl[1].start + dx, sl[1].stop + dx))
        HN.append(H[o])
        TN.append(BTOP[o])
    single = sum(o.astype(int) for o in out) == 1
    # Wandrichtung aus der geglätteten Form: so bekommen auch schräge Wände Fenster, Ecken aber nicht
    soft = np.pad(m, 4).astype("f4")
    soft = ndi.gaussian_filter(soft, 1.4)
    tz, tx = np.gradient(soft)
    soft, tz, tx = (v[4:-4, 4:-4] for v in (soft, tz, tx))
    ang = np.round(np.arctan2(tz, tx) / (math.pi / 8)) * (math.pi / 8)
    along = np.floor(-np.sin(ang) * (xx - w / 2) + np.cos(ang) * (zz - d / 2) + 1000.01).astype(int) + p["phase"]
    blockedcol = np.zeros_like(m)
    ladder = None
    if len(ks) > 1:
        # Leiter an einer Wand ohne Fenster, dort wo es am höchsten ist
        best = None
        for f, (dz, dx) in enumerate(DIRS):
            q = np.pad(edge, 1)[1 + dz : 1 + dz + d, 1 + dx : 1 + dx + w]
            for i, j in np.argwhere(inner & q)[:: max(1, int((inner & q).sum()) // 40)]:
                if any(abs(i + dz - a) + abs(j + dx - e) < 2 for a, e, _ in p["doors"]):
                    continue
                v = min(int(R[i, j]), int(R[i + dz, j + dx]) + 1)
                if best is None or v > best[0]:
                    best = (v, i, j, f, i + dz, j + dx)
        if best:
            ladder = best
            blockedcol[best[4], best[5]] = True
    side = edge & (soft > 0.44) & ~blockedcol
    freeside = np.full(m.shape, -999)
    for f in range(4):
        freeside = np.where(out[f], np.maximum(freeside, np.maximum(HN[f], TN[f]) - b), freeside)
    if side.any():
        u = along

        def win(sel, lvl, g=glass):
            k = side & sel & (lvl <= R - 2) & (freeside < lvl)
            if k.any():
                put(ax[k], np.full(k.sum(), b + lvl), az[k], g)

        hm = int(R[m].max())
        if c in ("home", "public", "shop"):
            pat = (u % 4 == 1) | (u % 4 == 2) if c == "home" else u % 4 != 0
            for l in range(0, hm // 3 + 1):
                win(pat, 3 * l + 2)
                if c == "public" or c == "shop" and l == 0:
                    win(pat, 3 * l + 1)
        elif c == "church":
            cols = [B[g + "_stained_glass"] for g in ("blue", "red", "yellow", "light_blue")]
            k = side & (u % 5 == 2) & (R >= 7)
            for lvl in range(3, hm - 2):
                kk = k & (lvl <= np.minimum(R - 3, 12)) & (freeside < lvl)
                if kk.any():
                    put(ax[kk], np.full(kk.sum(), b + lvl), az[kk], cols[lvl % 4])
        elif c == "hall":
            for lvl in range(4, min(hm, 12)):
                win((u % 6 != 0) & (lvl == np.maximum(R - 2, 4)), lvl)
            win(u % 9 == 4, 2)
        elif c == "shed":
            win(u % 4 == 2, 2)
    # Leiter
    if ladder:
        v, i, j, f, wi, wj = ladder
        kt = max(k for k in ks if 3 * k + 3 <= R[i, j] and rn[i, j] > 3 * k)
        if kt:
            y = np.arange(1, 3 * kt + 2)
            back = {"east": "west", "west": "east", "south": "north", "north": "south"}[FACE[f]]
            put(np.full(len(y), ax[i, j]), b + y, np.full(len(y), az[i, j]), B["ladder[facing=%s,waterlogged=false]" % back])
    # Durchfahrten
    if pas.any():
        ring = ndi.binary_dilation(pas, np.ones((3, 3))) & m & ~pas
        ceil = np.minimum(R - 1, 5)
        fill(ring, 1, ceil, wall)
        fill(pas, 1, ceil - 1, 0)
        fill(pas, ceil, ceil, wall)
        put(ax[pas], np.full(pas.sum(), b), az[pas], B["polished_andesite"])
    # Türen
    for i, j, f in p["doors"]:
        x, z = p["x0"] + j, p["z0"] + i
        dz, dx = DIRS[f]
        face = {"east": "west", "west": "east", "south": "north", "north": "south"}[FACE[f]]
        if c == "garage":
            # Garagentor: weißes Tor neben der Tür
            for q in (1, 2):
                a, e = (i + q, j) if dx else (i, j + q)
                if 0 <= a < d and 0 <= e < w and out[f][a, e] and single[a, e]:
                    put(np.full(2, p["x0"] + e), b + np.array([1, 2]), np.full(2, p["z0"] + a), B["smooth_quartz"])
        for y, half in ((1, "lower"), (2, "upper")):
            put([x], [b + y], [z], B["%s_door[facing=%s,half=%s,hinge=left,open=false,powered=false]" % (p["door"], face, half)])
        ii, jj = i - dz, j - dx
        if 0 <= ii < d and 0 <= jj < w and inner[ii, jj] and not (ladder and (ii, jj) == ladder[1:3]):
            put([x - dx, x - dx], [b + 1, b + 2], [z - dz, z - dz], 0)
        put([x], [b], [z], B["smooth_stone"])
