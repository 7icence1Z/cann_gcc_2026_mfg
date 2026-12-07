# -*- coding: utf-8 -*-
# 由 build/v1978_all8/drv1978.cpp 逐字派生 **一个** 新驱动 `drv_tb4.cpp`：
#   只加"GM 基址对齐"这一件事 —— 因为 `RadiusUbDirect` 的两道 fail-closed 闸
#   （`a.x & 31 == 0`、`a.o0/a.o1 & 63 == 0`）在真机上由 host 保证，而宿主机的
#   `std::vector` 只有 16 B 对齐 ⇒ **原驱动下 c6 臂一次都进不去**（gate_dbg 实测
#   `enter=41 / L3_xal=0` 或 `L4_oal=0`）⇒ 所有本地"六门全绿"其实都是"旧路自比旧路"。
#   本文件把 x/y 和 out 都搬到 `alignas(64)` 的静态缓冲上，其余**逐字不动**。
import io, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(ROOT, 'build', 'v1978_all8', 'drv1978.cpp')
dst = os.path.join(OUTD, 'drv_tb4.cpp')
with io.open(src, 'rb') as f:
    t = f.read().decode('utf-8', 'surrogateescape')

PATCH = []

# (1) 64 B 对齐的输出缓冲（替掉 std::vector 的 16 B 对齐）
PATCH.append((
    b'    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);',
    b'    static Aligned64 big;\n'
    b'    big.assign((size_t)(2 * E + 2 * PAD + 8), 424242);'))

# (2) x / y 也搬到 32 B（这里给 64 B）对齐的静态缓冲
PATCH.append((
    b'    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
    b'    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());',
    b'    alignas(64) static uint8_t g_xa[1u << 23];\n'
    b'    alignas(64) static uint8_t g_ya[1u << 23];\n'
    b'    memcpy(g_xa, c.xbuf.data(), c.xbuf.size());\n'
    b'    memcpy(g_ya, c.ybuf.data(), c.ybuf.size());\n'
    b'    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(g_xa);\n'
    b'    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(g_ya);'))

# (3) 定义 Aligned64（替身 vector，只实现 driver 用到的那 3 个成员）
PATCH.append((
    b'int main(int argc, char **argv) {',
    b'struct Aligned64 {\n'
    b'    static const size_t CAP = 1u << 21;   // 16 MiB / int64\n'
    b'    alignas(64) int64_t buf[CAP];\n'
    b'    void assign(size_t n, int64_t v) { for (size_t i = 0; i < n; ++i) { buf[i] = v; } }\n'
    b'    int64_t &operator[](size_t i) { return buf[i]; }\n'
    b'    const int64_t &operator[](size_t i) const { return buf[i]; }\n'
    b'    int64_t *data() { return buf; }\n'
    b'};\n'
    b'\n'
    b'int main(int argc, char **argv) {'))

for old, new in PATCH:
    c = t.encode('utf-8', 'surrogateescape').count(old)
    assert c == 1, ('anchor count=%d for %r' % (c, old[:60]))
    t = t.replace(old.decode('utf-8', 'surrogateescape'), new.decode('utf-8', 'surrogateescape'))

out = t
with io.open(dst, 'w', encoding='utf-8', newline='\n', errors='surrogateescape') as f:
    f.write(out)
print('WROTE', dst, len(out))
