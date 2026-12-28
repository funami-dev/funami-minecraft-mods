"""Minecraft-Weltformat 26.3 (DataVersion 5023) schreiben: Blockpalette, NBT, Regionsdateien."""
import struct
import zlib

import numpy as np

DATA_VERSION = 5023


class Blocks:
    """Vergibt Nummern für Blockzustände; 0 = Luft."""

    def __init__(self):
        self.ids, self.names = {}, []
        self["air"]

    def __getitem__(self, key):
        if key not in self.ids:
            self.ids[key] = len(self.names)
            self.names.append(key)
        return self.ids[key]

    def nbt(self, i):
        """(einfach?, Name-Bytes, Compound-Bytes ohne Endmarke im Heterogen-Fall)"""
        name, _, rest = self.names[i].partition("[")
        name = "minecraft:" + name
        if not rest:
            return True, name, b"\x08" + s16("") + s16(name) + b"\0"
        props = b"".join(
            b"\x08" + s16(k) + s16(v) for k, v in (p.split("=") for p in rest.rstrip("]").split(","))
        )
        return False, name, b"\x08" + s16("id") + s16(name) + b"\x0a" + s16("properties") + props + b"\0\0"


def s16(s):
    b = s.encode()
    return struct.pack(">H", len(b)) + b


def tag(v):
    """Python-Wert → (Typ, Bytes). int = Int, Tupel ('b', 1) für andere Zahlentypen."""
    if isinstance(v, tuple):
        k, x = v
        t = {"b": (1, ">b"), "s": (2, ">h"), "l": (4, ">q"), "f": (5, ">f"), "d": (6, ">d")}
        if k == "I":
            return 11, struct.pack(">i%di" % len(x), len(x), *x)
        return t[k][0], struct.pack(t[k][1], x)
    if isinstance(v, int):
        return 3, struct.pack(">i", v)
    if isinstance(v, str):
        return 8, s16(v)
    if isinstance(v, list):
        if not v:
            return 9, b"\0" + struct.pack(">i", 0)
        parts = [tag(x) for x in v]
        assert len({t for t, _ in parts}) == 1
        return 9, bytes([parts[0][0]]) + struct.pack(">i", len(v)) + b"".join(b for _, b in parts)
    if isinstance(v, dict):
        out = b""
        for k, x in v.items():
            t, b = tag(x)
            out += bytes([t]) + s16(k) + b
        return 10, out + b"\0"
    raise TypeError(type(v))


def root(d):
    return b"\x0a" + s16("") + tag(d)[1]


def section(y, a, blocks, biome):
    """a: 4096 Blocknummern in Reihenfolge y, z, x"""
    first = a[0]
    if (a == first).all():
        pal, data = [int(first)], b""
    else:
        u, inv = np.unique(a, return_inverse=True)
        pal = u.tolist()
        bits = max(4, int(len(pal) - 1).bit_length())
        n = 64 // bits
        inv = inv.astype("u8")
        if len(inv) % n:
            inv = np.concatenate([inv, np.zeros(n - len(inv) % n, "u8")])
        longs = np.bitwise_or.reduce(inv.reshape(-1, n) << (np.arange(n, dtype="u8") * np.uint64(bits)), 1)
        data = b"\x0c" + s16("data") + struct.pack(">i", len(longs)) + longs.astype(">u8").tobytes()
    ents = [blocks.nbt(i) for i in pal]
    if all(e[0] for e in ents):
        plist = b"\x08" + struct.pack(">i", len(ents)) + b"".join(s16(e[1]) for e in ents)
    else:
        plist = b"\x0a" + struct.pack(">i", len(ents)) + b"".join(e[2] for e in ents)
    return (
        b"\x01" + s16("Y") + struct.pack(">b", y)
        + b"\x0a" + s16("biomes") + b"\x09" + s16("palette") + b"\x08" + struct.pack(">i", 1)
        + s16("minecraft:" + biome) + b"\0"
        + b"\x0a" + s16("block_states") + b"\x09" + s16("palette") + plist + data + b"\0\0"
    )


def chunk(cx, cz, secs, entities):
    """secs: fertige section()-Bytes"""
    ents = tag(entities)[1]
    body = (
        b"\x0a" + s16("")
        + b"\x03" + s16("DataVersion") + struct.pack(">i", DATA_VERSION)
        + b"\x03" + s16("xPos") + struct.pack(">i", cx)
        + b"\x03" + s16("yPos") + struct.pack(">i", -4)
        + b"\x03" + s16("zPos") + struct.pack(">i", cz)
        + b"\x04" + s16("LastUpdate") + struct.pack(">q", 0)
        + b"\x04" + s16("InhabitedTime") + struct.pack(">q", 0)
        + b"\x08" + s16("Status") + s16("minecraft:full")
        + b"\x09" + s16("sections") + b"\x0a" + struct.pack(">i", len(secs)) + b"".join(secs)
        + b"\x09" + s16("block_entities") + ents
        + b"\0"
    )
    return zlib.compress(body, 6)


def write_region(path, chunks):
    """chunks: {(lokal x, lokal z): komprimierte Bytes}"""
    loc, body, pos = bytearray(4096), [], 2
    for (x, z), c in sorted(chunks.items(), key=lambda k: (k[0][1], k[0][0])):
        data = struct.pack(">ib", len(c) + 1, 2) + c
        n = (len(data) + 4095) // 4096
        assert n < 256
        body.append(data.ljust(n * 4096, b"\0"))
        loc[4 * (x + 32 * z) : 4 * (x + 32 * z) + 4] = struct.pack(">I", pos << 8 | n)
        pos += n
    with open(path, "wb") as f:
        f.write(bytes(loc) + bytes(4096) + b"".join(body))
