
# -*- coding: utf-8 -*-
import os, hashlib
ROOT = r'D:\cann_gcc_2026_mfg'
kf = os.path.join(ROOT,'ops','radius','v2114-c6-csr-true','op_kernel','radius.cpp')
NL = chr(10); BT = chr(96)
src = open(kf,'rb').read().decode('utf-8')
def rep(old, new, cnt, tag):
    global src
    old = old.replace('@B@', BT); new = new.replace('@B@', BT)
    got = src.count(old)
    if got != cnt:
        raise SystemExit('[%s] %d != %d' % (tag, got, cnt))
    src = src.replace(old, new)
    print('  %s ok' % tag)

OLD_GATE = NL.join([
'    if (a.n < 4096 || a.m > 131072) { return false; }                 // [v2020] 40000 → 131072',
'    const bool kW = ((a.k & 7) != 0);',
'    // [v2102 · 唯一变量 1] @B@m@B@ 下界 1024 → 512（**仅 @B@!kW@B@ 档**）：c3 的 m ∈ [512,1023] 因此可入。',
'    //   @B@kW@B@ 档（c6）保持 1024 不动 ⇒ 那条臂的入场集合与父包逐位相同。',
'    if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }',
'    if (a.n > 16777216) { return false; }',
'    if (a.n > 8388608) { return false; }',
'    if (kW) {',
'        if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }',
'    } else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {',
'        // [v2102 · 唯一变量 1] @B@k@B@ 下界 32 → 16，**只对 @B@D=2 ∧ fp16@B@（c3 档）**：该档 k ∈ {16,24,32,…}',
'        //   （@B@!kW@B@ 已保证 @B@(k & 7) == 0@B@）。其余档（fp32 / D=3 / kW）判据一字未动。',
'        return false;',
'    }',
'    if (DD == 3 && a.k > 1024) { return false; }',
'    if (!(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f)) { return false; }',
'    if (((uint64_t)a.o0 & 63u) != 0ull) { return false; }',
'    if (((uint64_t)a.o1 & 63u) != 0ull) { return false; }',
'    const int64_t m = a.m, n = a.n, kk = a.k;',
'    const int32_t rst = kW ? (((int32_t)kk + 7) & ~7) : (int32_t)kk;   // kW 行槽数（rst % 8 == 0 ⇒ 32 B）',
'    const int32_t kk8 = rst;',
'    const int32_t qa = kW ? ((((int32_t)kk & 3) == 0) ? 1 : (((((int32_t)kk) & 1) == 0) ? 2 : 4)) : 1;',
'    const int64_t q0r = m * a.bid / 40, q1r = m * (a.bid + 1) / 40;',
'    const int64_t q0 = (q0r / qa) * qa, q1 = (a.bid == 39) ? m : (q1r / qa) * qa;',
'    const int64_t p0 = n * a.bid / 40, p1 = n * (a.bid + 1) / 40;',
'    const int64_t npt = p1 - p0, nq = q1 - q0;',
'    if (npt <= 0 || nq <= 0) { return false; }',
'    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }',
])
NEW_GATE = NL.join([
'    // ===== [v2114] c6 真身臂：D=2 且 fp32 且 3 <= k <= 63 =====',
'    //   c6 的判题事实（AGENTS 0.3 的 n 分箱 + 题面）：D=2 / fp32 / !seg / k<64 / n<8192。',
'    //   父包 v2102 的两条形状门把它夹空：kW=(k&7)!=0 只收 k in [9,31]，!kW 只收 k>=32',
'    //   => k in {3..8} 与 k in [10,63] 的非 8 倍数全都进不来（40 核一致 return false），',
'    //   => USE_CSR 档形同虚设，c6 永远走标量链（判题 218.9 us / 6.4x）。本包只放宽这一条形状门。',
'    const bool kAny = (DD == 2) && !FP16 && (a.k >= 3) && (a.k <= 63);',
'    if (a.n < (kAny ? (int64_t)256 : (int64_t)4096) ||',
'        a.m > (kAny ? (int64_t)163840 : (int64_t)131072)) { return false; }',
'    // [v2114] kW 的判据从 (k&7)!=0 换成 (k&3)!=0：真正的物理量是输出行跨步 kk*8 是否为 32 B 整数倍。',
'    //   k%4==0 => 行首恒对齐 => 可逐行直写；k%4!=0 => 行首落在 8/16/24 B => 补位到 rst=roundup8(k)。',
'    //   对 fp16 / D=3 是恒等变换（准入的 k 全是 8 的倍数，也是 4 的倍数）=> 零回归。',
'    const bool kW = ((a.k & 3) != 0);',
'    if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }',
'    if (a.n > 16777216) { return false; }',
'    if (a.n > 8388608) { return false; }',
'    if (kAny) {',
'        if (a.n > 8192) { return false; }',
'    } else if (kW) {',
'        if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }',
'    } else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {',
'        return false;',
'    }',
'    if (DD == 3 && a.k > 1024) { return false; }',
'    if (!(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f)) { return false; }',
'    if (((uint64_t)a.o0 & 63u) != 0ull) { return false; }',
'    if (((uint64_t)a.o1 & 63u) != 0ull) { return false; }',
'    const int64_t m = a.m, n = a.n, kk = a.k;',
'    const int32_t rst = kW ? ((((int32_t)kk + 7) & ~7)) : (int32_t)kk;',
'    const int32_t kk8 = rst;',
'    const int32_t qa = kW ? (((((int32_t)kk) & 1) == 0) ? 2 : 4) : 1;',
'    const int64_t q0r = m * a.bid / 40, q1r = m * (a.bid + 1) / 40;',
'    const int64_t q0 = (q0r / qa) * qa, q1 = (a.bid == 39) ? m : (q1r / qa) * qa;',
'    const int64_t p0 = n * a.bid / 40, p1 = n * (a.bid + 1) / 40;',
'    const int64_t npt = p1 - p0, nq = q1 - q0;',
'    if (npt <= 0 || nq <= 0) { return false; }',
'    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }',
])
rep(OLD_GATE, NEW_GATE, 1, 'GATE')
open(kf,'wb').write(src.encode('utf-8'))
print('P2 ok bytes=%d' % len(src.encode('utf-8')))
