"""Daten laden: OpenStreetMap, LoD2-Gebäude (Kacheln aus dampf) und Gelände.

Blockkoordinaten: 1 Block = 1 m, Block (0, 0) = UTM32 355500 / 5670500, x = Ost, z = Süd.
"""
import glob
import gzip
import json
import math
import os
import struct

import numpy as np
import rasterio
import rasterio.features
import shapely
from affine import Affine
from pyproj import Transformer
from scipy import ndimage as ndi
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.ops import polygonize, unary_union

CX, CY = 355500.0, 5670500.0
X0, Z0 = -3584, -3584
W, D = 7680, 7168
HILDEN_REL = 66555
Y_OFF = 24  # y = Höhe über NN + 24

_T = Transformer.from_crs(4326, 25832, always_xy=True)
_TI = Transformer.from_crs(25832, 4326, always_xy=True)


def proj(lon, lat):
    e, n = _T.transform(np.asarray(lon, float), np.asarray(lat, float))
    return e - CX, CY - n


def burn(shapes, dtype="uint8", fill=0, all_touched=False, window=None):
    """Zeichnet (Fläche, Wert)-Paare in ein Raster; window = (x0, z0, breite, tiefe) in Blöcken."""
    x0, z0, w, d = window or (X0, Z0, W, D)
    out = np.full((d, w), fill, dtype)
    shapes = [(g, v) for g, v in shapes if g is not None and not g.is_empty]
    if shapes:
        rasterio.features.rasterize(
            shapes, out=out, transform=Affine(1, 0, x0, 0, 1, z0), all_touched=all_touched
        )
    return out


class Osm:
    def __init__(self, path):
        self.nodes, self.ways, self.areas = [], [], []
        for e in json.load(gzip.open(path))["elements"]:
            t = e.get("tags") or {}
            if e["type"] == "node":
                x, z = proj(e["lon"], e["lat"])
                self.nodes.append((float(x), float(z), t))
            elif e["type"] == "way" and e.get("geometry"):
                x, z = proj([p["lon"] for p in e["geometry"]], [p["lat"] for p in e["geometry"]])
                c = np.column_stack([x, z])
                closed = e["nodes"][0] == e["nodes"][-1] and len(c) > 3
                self.ways.append({"t": t, "c": c, "n": e["nodes"], "closed": closed, "id": e["id"]})
            elif e["type"] == "relation":
                lines = {"outer": [], "inner": []}
                for m in e["members"]:
                    if m["type"] != "way" or not m.get("geometry"):
                        continue
                    g = [p for p in m["geometry"] if p]
                    if len(g) > 1:
                        x, z = proj([p["lon"] for p in g], [p["lat"] for p in g])
                        role = "inner" if m["role"] == "inner" else "outer"
                        lines[role].append(LineString(np.column_stack([x, z])))
                if t.get("type") not in ("multipolygon", "boundary"):
                    continue
                outer = unary_union(list(polygonize(unary_union(lines["outer"])))) if lines["outer"] else None
                if outer is None or outer.is_empty:
                    continue
                if e["id"] == HILDEN_REL:
                    self.border = outer
                    continue
                if lines["inner"]:
                    outer = outer.difference(unary_union(list(polygonize(unary_union(lines["inner"])))))
                self.areas.append((outer, t))
        for w in self.ways:
            if w["closed"]:
                g = Polygon(w["c"])
                self.areas.append((g if g.is_valid else g.buffer(0), w["t"]))


def load_lod2(folder):
    """Gebäude aus den Kacheln von „Mein Hilden“ (Format HLT2, siehe dampf: src/logic/tile.ts)."""
    out = []
    for f in sorted(glob.glob(os.path.join(folder, "t_*.bin"))):
        i, j = (int(v) for v in os.path.basename(f)[2:-4].split("_"))
        b = open(f, "rb").read()
        assert b[:4] == b"HLT2", f
        n = struct.unpack_from("<H", b, 4)[0]
        o = 8
        ox, oy = -3500 + 500 * i, -3500 + 500 * j
        for _ in range(n):
            kind, height, nv = struct.unpack_from("<BBH", b, o)
            o += 4
            v = np.frombuffer(b, "<i2", nv * 3, o).reshape(-1, 3) / 10.0
            o += nv * 6
            v = np.column_stack([ox + v[:, 0], -(oy + v[:, 1]), v[:, 2]])
            polys = []
            np_ = b[o]
            o += 1
            for _ in range(np_):
                nr = b[o]
                o += 1
                rings = []
                for _ in range(nr):
                    ln = struct.unpack_from("<H", b, o)[0]
                    rings.append(v[np.frombuffer(b, "<u2", ln, o + 2)])
                    o += 2 + 2 * ln
                polys.append(rings)
            out.append((kind, height, polys))
    return out


def terrain(tif, forest, built, points=()):
    """Gelände in Metern über NN auf dem 1-m-Raster.

    Copernicus GLO-30 misst die Oberfläche, also auch Kronen und Dächer. Freie Flächen gelten direkt,
    im Wald wird die mittlere Kronenhöhe abgezogen, unter Gebäuden wird aus der Umgebung ergänzt.
    """
    s = 8
    gw, gd = W // s, D // s
    xs = X0 + (np.arange(gw) + 0.5) * s
    zs = Z0 + (np.arange(gd) + 0.5) * s
    gx, gz = np.meshgrid(xs, zs)
    lon, lat = _TI.transform(gx + CX, CY - gz)
    with rasterio.open(tif) as r:
        inv = ~r.transform
        col, row = inv * (lon, lat)
        c0, c1, r0, r1 = int(col.min()) - 4, int(col.max()) + 5, int(row.min()) - 4, int(row.max()) + 5
        c1 = min(c1, r.width)
        a = r.read(1, window=((r0, r1), (c0, c1))).astype(float)
    dsm = ndi.map_coordinates(a, [row - r0 - 0.5, col - c0 - 0.5], order=1, mode="nearest")
    frac = lambda m: m.reshape(gd, s, gw, s).mean((1, 3))
    fo = ndi.gaussian_filter(frac(forest), 1.5)
    bu = ndi.gaussian_filter(frac(built), 1.5)

    def fill(v, w, sig):
        num = ndi.gaussian_filter(v * w, sig)
        den = ndi.gaussian_filter(w, sig)
        return num / np.maximum(den, 1e-6), den

    w_open = np.clip(1 - fo * 6, 0, 1) * np.clip(1 - bu * 4, 0.02, 1)
    g0, den = fill(dsm, w_open, 6)
    deep = (fo > 0.9) & (den > 0.05)
    canopy = float(np.median((dsm - g0)[deep]))
    v = dsm - np.clip(fo, 0, 1) * canopy - np.clip(bu, 0, 1) * 5
    w = np.where(fo > 0.5, 0.35, w_open + 0.05)
    g, _ = fill(v, w, 3.5)
    g = ndi.gaussian_filter(g, 1.5)
    # dicht bebaute Gegenden stärker glätten, dort stecken Reste der Dächer im Modell
    town = np.clip(ndi.gaussian_filter(bu, 8) * 6, 0, 1)
    g = g * (1 - town) + ndi.gaussian_filter(g, 9) * town
    # an Punkten mit bekannter Höhe ausrichten
    pts = [(x, z, e) for x, z, e in points if X0 < x < X0 + W and Z0 < z < Z0 + D]
    if pts:
        res = np.array([e - g[int((z - Z0) / s), int((x - X0) / s)] for x, z, e in pts])
        ok = np.abs(res) < 20
        shift = float(np.median(res[ok]))
        num, den = np.zeros_like(g), np.full_like(g, 0.4)
        for (x, z, e), r, good in zip(pts, res, ok):
            if good:
                k = np.exp(-((gx - x) ** 2 + (gz - z) ** 2) / (2 * 220.0**2))
                num += k * (r - shift)
                den += k
        g = g + shift + num / den
    zi = (np.arange(D) + 0.5) / s - 0.5
    xi = (np.arange(W) + 0.5) / s - 0.5
    # getrennt in beide Richtungen, spart Speicher
    t = ndi.map_coordinates(g, np.meshgrid(zi, np.arange(gw), indexing="ij"), order=1, mode="nearest")
    out = np.empty((D, W), "f4")
    k = np.clip(np.floor(xi).astype(int), 0, gw - 2)
    f = np.clip(xi - k, 0, 1).astype("f4")
    out[:] = t[:, k] * (1 - f) + t[:, k + 1] * f
    return out, canopy
