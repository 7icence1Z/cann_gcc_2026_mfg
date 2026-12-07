# -*- coding: utf-8 -*-
"""test_c3_fp16.py 修 2 处：① `x/y/out` 指针手工 32 B 对齐（Tile4Scan 门 2 的真机条件）；
② unwritten 统计与落盘改用对齐后的指针。"""
import io

P = 'build/v2047_c3/test_c3_fp16.py'
t = io.open(P, encoding='utf-8', newline='').read()

A = '''    std::vector<unsigned char> xb((size_t)(n * dd * (fp16 ? 2 : 4)));
    std::vector<unsigned char> yb((size_t)(m * dd * (fp16 ? 2 : 4)));
    for (size_t t = 0; t < (size_t)(n * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fx[t]); std::memcpy(&xb[t * 2], &h, 2); }
        else { std::memcpy(&xb[t * 4], &fx[t], 4); }
    }
    for (size_t t = 0; t < (size_t)(m * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fy[t]); std::memcpy(&yb[t * 2], &h, 2); }
        else { std::memcpy(&yb[t * 4], &fy[t], 4); }
    }'''
B = '''    // [v2047] 三个输入/输出指针必须 32 B 对齐：RadiusTile4Scan 门 2 逐条检查
    //   `(uintptr_t)a.x/y/o0/o1 & 31 == 0`（真机 tensor 天然满足；本地 vector 只保证 16 B）
    //   ⇒ 不对齐会让本臂 100% 静默 decline，测试就变成"旧路自比旧路"（AGENTS §9 ⑳）。
    std::vector<unsigned char> xb((size_t)(n * dd * (fp16 ? 2 : 4)) + 64);
    std::vector<unsigned char> yb((size_t)(m * dd * (fp16 ? 2 : 4)) + 64);
    unsigned char *xp = (unsigned char *)(((uintptr_t)xb.data() + 31u) & ~(uintptr_t)31u);
    unsigned char *yp = (unsigned char *)(((uintptr_t)yb.data() + 31u) & ~(uintptr_t)31u);
    for (size_t t = 0; t < (size_t)(n * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fx[t]); std::memcpy(&xp[t * 2], &h, 2); }
        else { std::memcpy(&xp[t * 4], &fx[t], 4); }
    }
    for (size_t t = 0; t < (size_t)(m * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fy[t]); std::memcpy(&yp[t * 2], &h, 2); }
        else { std::memcpy(&yp[t * 4], &fy[t], 4); }
    }'''

C = '''    a.x = xb.data(); a.y = yb.data(); a.px = segbuf.data(); a.py = segbuf.data();'''
D = '''    a.x = xp; a.y = yp; a.px = segbuf.data(); a.py = segbuf.data();'''

E = '''    std::vector<int64_t> out((size_t)(m * k * 2), (int64_t)-999);
    a.o0 = out.data();
    a.o1 = out.data() + (size_t)(m * k);'''
F = '''    std::vector<int64_t> out((size_t)(m * k * 2) + 8, (int64_t)-999);
    int64_t *op = (int64_t *)(((uintptr_t)out.data() + 31u) & ~(uintptr_t)31u);
    a.o0 = op;
    a.o1 = op + (size_t)(m * k);'''

G = '''        if (out[(size_t)t] == -999) { ++unw0; }
        if (out[(size_t)(m * k + t)] == -999) { ++unw1; }'''
H = '''        if (op[(size_t)t] == -999) { ++unw0; }
        if (op[(size_t)(m * k + t)] == -999) { ++unw1; }'''

I = '''    std::fwrite(out.data(), sizeof(int64_t), out.size(), fp);'''
J = '''    std::fwrite(op, sizeof(int64_t), (size_t)(m * k * 2), fp);'''

for x, y in ((A, B), (C, D), (E, F), (G, H), (I, J)):
    assert t.count(x) == 1, (t.count(x), x[:50])
    t = t.replace(x, y)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched; CRLF =', io.open(P, 'rb').read().count(b'\r\n'))
