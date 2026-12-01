"""Starter resources and Gen V text encoding."""

import struct
from .nds import narc
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.errors import require
from boundless_randomizer.infrastructure.nds import (
    OVERLAY_COMPRESSED,
    OVERLAY_VERIFY_HASH,
    overlay_decode_with_origins,
    u16,
    u32,
)


def starter_cry_patch(m, chosen):
    # The B2W2 starter species table is identified by its original context.
    # Verify the six bytes are independent compressed literals before editing.
    ov, sz = struct.unpack_from("<II", m, 0x50)
    fat, fatsz = struct.unpack_from("<II", m, 0x48)
    require(sz % 32 == 0 and ov + sz <= len(m), "Tabla overlays incompatible")
    matches = [p for p in range(ov, ov + sz, 32) if u32(m, p) == 316]
    require(len(matches) == 1, "Overlay 316 no encontrado")
    entry = matches[0]
    _, _, ram_size, _, _, _, fid, flags = struct.unpack_from("<8I", m, entry)
    require(fid * 8 + 8 <= fatsz, "Overlay fuera de FAT")
    a, b = struct.unpack_from("<II", m, fat + fid * 8)
    data = m[a:b]
    require(
        flags & OVERLAY_COMPRESSED and flags & 0xFFFFFF == len(data),
        "Overlay 316 no coincide con formato comprimido probado",
    )
    dec, orig = overlay_decode_with_origins(data, ram_size)
    signature = bytes.fromhex("080a070000080000ef01f201f501")
    require(dec.count(signature) == 1, "Tabla de gritos original no localizada")
    p = dec.index(signature) + 8
    new = struct.pack("<3H", *chosen)
    modified = bytearray(data)
    for i, val in enumerate(new):
        source = orig[p + i]
        require(
            orig.count(source) == 1,
            "Literal compartido: no es seguro cambiar los gritos",
        )
        modified[source] = val
    check, _ = overlay_decode_with_origins(modified, ram_size)
    require(
        check == dec[:p] + new + dec[p + 6 :], "La descompresion modificada no coincide"
    )
    return a, bytes(modified), entry + 28, flags & ~OVERLAY_VERIFY_HASH


def dark_palette(pal):
    colors = list(struct.unpack("<16H", pal))
    # Preserve transparent color zero; approximate the original dimming.
    for i, c in enumerate(colors[1:], 1):
        colors[i] = sum((((c >> shift) & 31) + 4) // 8 << shift for shift in (0, 5, 10))
    return struct.pack("<16H", *colors)


def text_slot(m, a, b, i):
    require(u16(m, a) == 1 and i < u16(m, a + 2), "Banco de texto no compatible")
    sec = a + u32(m, a + 12)
    p = sec + 4 + 8 * i
    start = sec + u32(m, p)
    n = u16(m, p + 4)
    require(n > 0 and a <= start <= b - 2 * n, "Texto fuera de límites")
    enc = struct.unpack_from("<" + "H" * n, m, start)
    key = enc[-1] ^ 65535
    keys = [0] * n
    for j in range(n - 1, -1, -1):
        keys[j] = key
        key = ((key >> 3) | (key << 13)) & 65535
    return start, [x ^ k for x, k in zip(enc, keys)], keys


def text_replace(m, a, b, i, words):
    p, old, keys = text_slot(m, a, b, i)
    require(len(words) < len(old), "Texto demasiado largo")
    # Keep fixed entry size and trailing terminator; pad with spaces before it.
    w = words + [32] * (len(old) - len(words) - 1) + [65535]
    return p, struct.pack("<" + "H" * len(w), *(v ^ k for v, k in zip(w, keys)))


def text_words(m, arc, bank, index):
    _, w, _ = text_slot(m, *arc[bank], index)
    require(65535 in w and w[0] != 0xF100, "Texto comprimido/no compatible")
    return w[: w.index(65535)]


def read_text_bank(m, arc, i):
    result = []
    for j in range(u16(m, arc[i][0] + 2)):
        try:
            _, words, _ = text_slot(m, *arc[i], j)
            if words[0] == 0xF100:
                bits = nb = 0
                decoded = []
                end = False
                for x in words[1:]:
                    bits |= x << nb
                    nb += 16
                    while nb >= 9:
                        c = bits & 511
                        bits >>= 9
                        nb -= 9
                        if c & 255 == 255:
                            end = True
                            break
                        if c not in (0, 1):
                            decoded.append(c)
                    if end:
                        break
                words = decoded
            text = "".join(chr(c) for c in words if 32 <= c < 0xD800).strip()
            result.append(text)
        except (ValueError, IndexError, struct.error):
            result.append("")
    return result


def item_labels(rom):
    archive = narc(rom, *profile.MESSAGE_TEXT)
    names = read_text_bank(rom, archive, 64)
    return {
        i: name
        for i, name in enumerate(names)
        if name not in ("", "???", "None", "-----", "--", "-")
    }
