"""Zeichnet aus den Vorschaudaten von build.py eine Draufsicht: python3 karte.py <ordner>_karte ziel.png [x0 z0 breite tiefe]"""
import glob
import os
import sys

import numpy as np
from PIL import Image

COL = {"grass_block": (110, 150, 70), "podzol": (95, 70, 40), "coarse_dirt": (115, 85, 60), "gray_concrete": (75, 77, 82), "gray_concrete_slab": (75, 77, 82),
       "polished_andesite": (150, 152, 152), "polished_andesite_slab": (150, 152, 152), "stone_bricks": (125, 125, 125), "stone_brick_slab": (125, 125, 125),
       "dirt_path": (170, 145, 90), "gravel": (135, 130, 128), "andesite": (138, 138, 140), "water": (60, 100, 200), "sand": (220, 208, 160), "farmland": (100, 65, 35),
       "wheat": (200, 170, 70), "potatoes": (80, 140, 50), "carrots": (90, 150, 50), "beetroots": (100, 110, 60), "white_concrete": (235, 235, 235),
       "deepslate_tile": (58, 58, 62), "brick": (155, 95, 80), "dark_oak": (70, 45, 22), "nether_brick": (75, 28, 32), "polished_blackstone": (50, 46, 55),
       "smooth_stone": (165, 165, 165), "light_gray_concrete": (175, 175, 170), "red_concrete": (150, 45, 40), "orange_terracotta": (165, 88, 40), "rail": (110, 90, 80),
       "short_grass": (105, 155, 65), "fern": (85, 130, 60), "leaf_litter": (130, 100, 60), "polished_granite": (165, 115, 95), "spruce_planks": (115, 85, 50), "light_blue_concrete": (60, 150, 210)}


def color(n):
    b = n.split("[")[0]
    if b.endswith("_leaves"):
        return {"spruce": (55, 85, 55), "birch": (105, 140, 65), "cherry": (230, 170, 195), "dark_oak": (55, 105, 35)}.get(b[:-7], (70, 120, 40))
    if b in COL:
        return COL[b]
    for k, v in COL.items():
        if b.startswith(k):
            return v
    return (190, 120, 150)


src, dst = sys.argv[1:3]
f = {tuple(int(v) for v in os.path.basename(p)[:-4].split("_")): p for p in glob.glob(src + "/*_*.npz")}
xs, zs = [k[0] for k in f], [k[1] for k in f]
ax, az = min(xs), min(zs)
img = np.full(((max(zs) - az + 1) * 512, (max(xs) - ax + 1) * 512, 3), 25, "u1")
for (rx, rz), p in f.items():
    d = np.load(p)
    tab = np.array([color(n) for n in d["names"].tolist()], "f4")
    y = d["y"].astype("f4")
    sh = np.clip(1 + 0.12 * (y - np.roll(np.roll(y, 1, 0), 1, 1)), 0.6, 1.35)
    c = np.clip(tab[d["top"]] * sh[..., None], 0, 255)
    c[d["y"] == 0] = 25
    img[(rz - az) * 512 : (rz - az + 1) * 512, (rx - ax) * 512 : (rx - ax + 1) * 512] = c
if len(sys.argv) > 3:
    x, z, w, h = (int(v) for v in sys.argv[3:7])
    img = img[z - az * 512 : z - az * 512 + h, x - ax * 512 : x - ax * 512 + w]
Image.fromarray(img).save(dst)
print(img.shape)
