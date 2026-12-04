"""海戰棋 QR Code 產生器（Python 版，和 web/qr.js 同一套演算法，只用標準函式庫）

依 ISO/IEC 18004：位元組模式、錯誤更正等級 M、版本 1～10。
用法：qr.matrix("http://192.168.1.5:8080/") → 二維 list，True = 黑格
"""

ECC_PER_BLOCK = [0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26]
NUM_BLOCKS = [0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5]
ECL_BITS = 0   # M


def _raw_modules(ver):
    r = (16 * ver + 128) * ver + 64
    if ver >= 2:
        n = ver // 7 + 2
        r -= (25 * n - 10) * n - 55
        if ver >= 7:
            r -= 36
    return r


def _data_codewords(ver):
    return _raw_modules(ver) // 8 - ECC_PER_BLOCK[ver] * NUM_BLOCKS[ver]


def _gf_mul(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z & 0xFF


def _rs_divisor(deg):
    r = [0] * deg
    r[-1] = 1
    root = 1
    for _ in range(deg):
        for j in range(deg):
            r[j] = _gf_mul(r[j], root)
            if j + 1 < deg:
                r[j] ^= r[j + 1]
        root = _gf_mul(root, 0x02)
    return r


def _rs_remainder(data, div):
    r = [0] * len(div)
    for b in data:
        f = b ^ r.pop(0)
        r.append(0)
        for i, c in enumerate(div):
            r[i] ^= _gf_mul(c, f)
    return r


def _encode(data_bytes):
    for ver in range(1, 11):
        cc = 8 if ver < 10 else 16
        if 4 + cc + len(data_bytes) * 8 <= _data_codewords(ver) * 8:
            break
    else:
        raise ValueError("網址太長，無法產生 QR Code")
    bits = []

    def put(v, n):
        bits.extend((v >> i) & 1 for i in range(n - 1, -1, -1))
    put(0b0100, 4)
    put(len(data_bytes), 8 if ver < 10 else 16)
    for b in data_bytes:
        put(b, 8)
    cap = _data_codewords(ver) * 8
    put(0, min(4, cap - len(bits)))
    put(0, (8 - len(bits) % 8) % 8)
    data = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(data) < cap // 8:
        data.append(pad)
        pad ^= 0xEC ^ 0x11
    nb, el, raw = NUM_BLOCKS[ver], ECC_PER_BLOCK[ver], _raw_modules(ver) // 8
    n_short, short_len, div = nb - raw % nb, raw // nb, _rs_divisor(el)
    blocks, k = [], 0
    for i in range(nb):
        dat = data[k:k + short_len - el + (0 if i < n_short else 1)]
        k += len(dat)
        ecc = _rs_remainder(dat, div)
        if i < n_short:
            dat = dat + [0]
        blocks.append(dat + ecc)
    out = []
    for i in range(len(blocks[0])):
        for j, b in enumerate(blocks):
            if i != short_len - el or j >= n_short:
                out.append(b[i])
    return ver, out


MASKS = [lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
         lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
         lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
         lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0]


def matrix(text):
    ver, codewords = _encode(text.encode("utf-8"))
    size = ver * 4 + 17
    mod = [[False] * size for _ in range(size)]
    fn = [[False] * size for _ in range(size)]

    def setf(x, y, d):
        mod[y][x] = d
        fn[y][x] = True

    def bit(v, i):
        return (v >> i) & 1 == 1

    for i in range(size):
        setf(6, i, i % 2 == 0)
        setf(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y, d = cx + dx, cy + dy, max(abs(dx), abs(dy))
                if 0 <= x < size and 0 <= y < size:
                    setf(x, y, d not in (2, 4))
    if ver > 1:
        n = ver // 7 + 2
        step = -(-(ver * 4 + 4) // (n * 2 - 2)) * 2
        pos = [6]
        p = size - 7
        while len(pos) < n:
            pos.insert(1, p)
            p -= step
        for i in range(n):
            for j in range(n):
                if (i, j) in ((0, 0), (0, n - 1), (n - 1, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        setf(pos[i] + dx, pos[j] + dy, max(abs(dx), abs(dy)) != 1)

    def draw_format(mask):
        d = ECL_BITS << 3 | mask
        r = d
        for _ in range(10):
            r = (r << 1) ^ ((r >> 9) * 0x537)
        b = ((d << 10) | r) ^ 0x5412
        for i in range(6):
            setf(8, i, bit(b, i))
        setf(8, 7, bit(b, 6))
        setf(8, 8, bit(b, 7))
        setf(7, 8, bit(b, 8))
        for i in range(9, 15):
            setf(14 - i, 8, bit(b, i))
        for i in range(8):
            setf(size - 1 - i, 8, bit(b, i))
        for i in range(8, 15):
            setf(8, size - 15 + i, bit(b, i))
        setf(8, size - 8, True)

    draw_format(0)
    if ver >= 7:
        r = ver
        for _ in range(12):
            r = (r << 1) ^ ((r >> 11) * 0x1F25)
        b = ver << 12 | r
        for i in range(18):
            a, c = size - 11 + i % 3, i // 3
            setf(a, c, bit(b, i))
            setf(c, a, bit(b, i))
    k = 0
    right = size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for v in range(size):
            for j in range(2):
                x = right - j
                up = ((right + 1) & 2) == 0
                y = size - 1 - v if up else v
                if not fn[y][x] and k < len(codewords) * 8:
                    mod[y][x] = bit(codewords[k >> 3], 7 - (k & 7))
                    k += 1
        right -= 2

    def apply_mask(m):
        f = MASKS[m]
        for y in range(size):
            for x in range(size):
                if not fn[y][x] and f(x, y):
                    mod[y][x] = not mod[y][x]

    def penalty():
        p = 0

        def line(get):
            nonlocal p
            run, s = 1, []
            for i in range(size):
                c = get(i)
                s.append("1" if c else "0")
                if i > 0 and c == get(i - 1):
                    run += 1
                    p += 3 if run == 5 else (1 if run > 5 else 0)
                else:
                    run = 1
            s = "".join(s)
            for pat in ("10111010000", "00001011101"):
                i = s.find(pat)
                while i >= 0:
                    p += 40
                    i = s.find(pat, i + 1)
        for y in range(size):
            line(lambda i: mod[y][i])
        for x in range(size):
            line(lambda i: mod[i][x])
        for y in range(size - 1):
            for x in range(size - 1):
                c = mod[y][x]
                if c == mod[y][x + 1] == mod[y + 1][x] == mod[y + 1][x + 1]:
                    p += 3
        dark = sum(sum(r) for r in mod)
        p += abs(dark * 20 - size * size * 10) // (size * size) * 10
        return p

    best, best_p = 0, None
    for m in range(8):
        apply_mask(m)
        draw_format(m)
        pv = penalty()
        if best_p is None or pv < best_p:
            best, best_p = m, pv
        apply_mask(m)
    apply_mask(best)
    draw_format(best)
    return mod
