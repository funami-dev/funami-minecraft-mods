"""Vergleicht eine Welt je Chunk mit der im Spiel getesteten Fassung (getestet.bin, CRC32 je Chunk).

python3 vergleich.py <weltordner>               prüfen
python3 vergleich.py <weltordner> --schreiben   diese Welt als getestet festhalten

Verschiedene Prozessoren runden verschieden, dadurch rutschen einzelne Markierungen um einen Block.
Deshalb dürfen bis zu 0,2 % der Chunks abweichen.
"""
import glob
import os
import re
import struct
import sys
import zlib

REF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "getestet.bin")
now = {}
for f in sorted(glob.glob(os.path.join(sys.argv[1], "dimensions/minecraft/overworld/region/*.mca"))):
    rx, rz = (int(v) for v in re.findall(r"-?\d+", os.path.basename(f))[:2])
    b = open(f, "rb").read()
    for i in range(1024):
        o = int.from_bytes(b[i * 4 : i * 4 + 3], "big") * 4096
        if o:
            n = struct.unpack_from(">i", b, o)[0]
            now[rx * 32 + i % 32, rz * 32 + i // 32] = zlib.crc32(zlib.decompress(b[o + 5 : o + 4 + n]))
if "--schreiben" in sys.argv:
    with open(REF, "wb") as f:
        f.write(b"".join(struct.pack(">hhI", x, z, c) for (x, z), c in sorted(now.items())))
else:
    ref = {(x, z): c for x, z, c in struct.iter_unpack(">hhI", open(REF, "rb").read())}
    bad = sum(now.get(k) != ref.get(k) for k in now.keys() | ref.keys())
    print(len(now), "Chunks,", bad, "anders als getestet")
    sys.exit(bad > 0.002 * len(ref))
