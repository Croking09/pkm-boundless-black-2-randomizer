"""Nintendo DS binary formats and compression."""

import struct
from boundless_randomizer.core.errors import require


def u16(b, p):
    return struct.unpack_from("<H", b, p)[0]


def u32(b, p):
    return struct.unpack_from("<I", b, p)[0]


def narc(m, fid, n):
    fat, size = struct.unpack_from("<II", m, 0x48)
    require(fid * 8 + 8 <= size, "FAT incompatible")
    a, b = struct.unpack_from("<II", m, fat + fid * 8)
    require(
        0 <= a < b <= len(m) and m[a : a + 4] == b"NARC",
        "NARC incompatible: " + str(fid),
    )
    pos = a + 16
    offsets = None
    base = None
    while pos + 8 <= b:
        tag = m[pos : pos + 4]
        sz = u32(m, pos + 4)
        require(8 <= sz <= b - pos, "Bloque NARC incorrecto")
        if tag == b"BTAF":
            count = u16(m, pos + 8)
            require(
                count == n and 12 + count * 8 <= sz, "Numero de registros incompatible"
            )
            offsets = [
                struct.unpack_from("<II", m, pos + 12 + j * 8) for j in range(count)
            ]
        elif tag == b"GMIF":
            base = pos + 8
            limit = pos + sz
        pos += sz
    require(offsets is not None and base is not None, "NARC incompleto")
    require(
        all(0 <= x <= y <= limit - base for x, y in offsets), "Rangos NARC incorrectos"
    )
    return [(base + x, base + y) for x, y in offsets]


OVERLAY_COMPRESSED = 1 << 24
OVERLAY_VERIFY_HASH = 1 << 25


def lz11(data):
    require(data[0] == 0x11, "Sprite sin LZ11")
    size = int.from_bytes(data[1:4], "little")
    i = 4
    out = bytearray()
    require(0 < size <= 65536, "Sprite demasiado grande")
    while len(out) < size:
        flags = data[i]
        i += 1
        for bit in range(7, -1, -1):
            if len(out) >= size:
                break
            if not flags & (1 << bit):
                out.append(data[i])
                i += 1
                continue
            a, b = data[i : i + 2]
            i += 2
            n = a >> 4
            if n == 0:
                c = data[i]
                i += 1
                length = ((a & 15) << 4 | b >> 4) + 17
                disp = ((b & 15) << 8 | c) + 1
            elif n == 1:
                c, d = data[i : i + 2]
                i += 2
                length = ((a & 15) << 12 | b << 4 | c >> 4) + 273
                disp = ((c & 15) << 8 | d) + 1
            else:
                length = n + 1
                disp = ((a & 15) << 8 | b) + 1
            require(disp <= len(out), "Referencia LZ11 incorrecta")
            for _ in range(min(length, size - len(out))):
                out.append(out[-disp])
    return bytes(out)


def overlay_decode_with_origins(data, expected_size):
    # Nintendo DS backwards compression. Track which compressed literal
    # supplies each output byte so that fixed-size edits remain possible.
    require(len(data) >= 8, "Overlay truncado")
    footer, extra = struct.unpack_from("<II", data, len(data) - 8)
    header = footer >> 24
    compressed = footer & 0xFFFFFF
    # The footer stores the header length, including padding, in one byte.
    # Overlay 36 in Boundless 1.0.6 uses a 14-byte header.
    require(8 <= header <= compressed <= len(data), "Compresion overlay no validada")
    require(
        len(data) + extra == expected_size and expected_size <= 1000000,
        "Tamano overlay incompatible",
    )
    start = len(data) - compressed
    p = len(data) - header
    q = expected_size
    out = bytearray(expected_size)
    out[:start] = data[:start]
    orig = list(range(expected_size))
    while q > start:
        require(p > start, "Flags BLZ fuera de limites")
        p -= 1
        flags = data[p]
        for bit in range(7, -1, -1):
            if q == start:
                break
            if flags & (1 << bit):
                require(p - 2 >= start, "Referencia BLZ truncada")
                p -= 2
                x, y = data[p + 1], data[p]
                n = (x >> 4) + 3
                dist = ((x & 15) << 8 | y) + 3
                require(
                    q - n >= start and q - 1 + dist < expected_size,
                    "Referencia BLZ invalida",
                )
                require(
                    q - n >= p, "BLZ sobrescribe datos comprimidos pendientes de leer"
                )
                for _ in range(n):
                    q -= 1
                    out[q] = out[q + dist]
                    orig[q] = orig[q + dist]
            else:
                require(p > start, "Literal BLZ truncado")
                p -= 1
                q -= 1
                out[q] = data[p]
                orig[q] = p
                require(q >= p, "BLZ sobrescribe datos comprimidos pendientes de leer")
    return bytes(out), orig


def blz_encode(data, prefix, limit=32):
    rev = data[::-1]
    end = len(data) - prefix
    out = bytearray()
    index = {}
    i = 0
    best_saving = 0
    best_end = 0
    best_size = 0
    best_flag_pos = 0
    best_flags = 0

    def remember(p):
        if p + 3 <= len(rev):
            key = rev[p : p + 3]
            lst = index.get(key)
            if lst is None:
                index[key] = [p]
            else:
                lst.append(p)
                if len(lst) > limit * 2:
                    del lst[:limit]

    while i < end:
        f = len(out)
        out.append(0)
        flag = 0
        for bit in range(7, -1, -1):
            if i >= end:
                break
            best = 0
            dist = 0
            key = rev[i : i + 3]
            if i + 3 <= end:
                for p in reversed(index.get(key, [])):
                    dd = i - p
                    if dd < 3:
                        continue
                    if dd > 4098:
                        break
                    n = 3
                    maxn = min(18, end - i)
                    while n < maxn and rev[i + n] == rev[p + n]:
                        n += 1
                    if n > best:
                        best = n
                        dist = dd
                    if n == maxn:
                        break
            if best >= 3:
                flag |= 1 << bit
                d = dist - 3
                out.extend((((best - 3) << 4) | (d >> 8), d & 255))
                n = best
            else:
                out.append(rev[i])
                n = 1
            for p in range(i, i + n):
                remember(p)
            i += n
            # The loader reads and writes backwards in the same buffer. End
            # the compressed stream where its cumulative saving is greatest,
            # so no earlier write can overtake the unread compressed bytes.
            saving = i - len(out)
            if saving >= best_saving:
                best_saving = saving
                best_end = i
                best_size = len(out)
                best_flag_pos = f
                best_flags = flag
        out[f] = flag
    require(best_end > 0, "No se pudo comprimir el bloque BLZ")
    del out[best_size:]
    out[best_flag_pos] = best_flags
    prefix = len(data) - best_end
    stream = bytes(reversed(out))
    header = 8 + (-(prefix + len(stream) + 8) % 4)
    size = prefix + len(stream) + header
    require(size < len(data), "La compresión BLZ no reduce el tamaño del bloque")
    return (
        data[:prefix]
        + stream
        + b"\xff" * (header - 8)
        + struct.pack("<II", header << 24 | len(stream) + header, len(data) - size)
    )


def crc16(data):
    crc = 0xFFFF
    for x in data:
        crc ^= x
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


def overlay_info(m, oid):
    ov, sz = struct.unpack_from("<II", m, 0x50)
    fat, fatsz = struct.unpack_from("<II", m, 0x48)
    matches = [p for p in range(ov, ov + sz, 32) if u32(m, p) == oid]
    require(len(matches) == 1, "Overlay no encontrado: " + str(oid))
    p = matches[0]
    v = struct.unpack_from("<8I", m, p)
    fid = v[6]
    require(fid * 8 + 8 <= fatsz, "Overlay fuera de FAT")
    a, b = struct.unpack_from("<II", m, fat + fid * 8)
    data = m[a:b]
    require(
        v[7] & OVERLAY_COMPRESSED and v[7] & 0xFFFFFF == len(data),
        "Overlay no comprimido o incompatible",
    )
    dec, _ = overlay_decode_with_origins(data, v[2])
    prefix = len(data) - (u32(data, len(data) - 8) & 0xFFFFFF)
    return p, fat + fid * 8, a, b, v[7], dec, prefix
