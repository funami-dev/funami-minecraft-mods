"""Prüfsumme über den Inhalt aller Chunks, unabhängig von der Komprimierung: python3 pruefsumme.py <weltordner>"""
import glob
import hashlib
import os
import struct
import sys
import zlib

h = hashlib.sha256()
for f in sorted(glob.glob(os.path.join(sys.argv[1], "dimensions/minecraft/overworld/region/*.mca"))):
    h.update(os.path.basename(f).encode())
    b = open(f, "rb").read()
    for i in range(1024):
        o = int.from_bytes(b[i * 4 : i * 4 + 3], "big") * 4096
        if o:
            n = struct.unpack_from(">i", b, o)[0]
            h.update(i.to_bytes(2, "big") + zlib.decompress(b[o + 5 : o + 4 + n]))
print(h.hexdigest())
