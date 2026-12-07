# -*- coding: utf-8 -*-
"""v2254-c6-bal4 生成器：v2236-c6-newfam-fix -> v2254-c6-bal4（只改 X 切分策略）。

三个 patch（都在 RadiusC6XWin 臂内，全局 count==1 断言）：
  P1 桶界采样：8 点 GM 标量读 + 等宽三等分  ->  64 点 UB 等距采样 + WholeReduceMax 极值 + 25/50/75 分位
  P2 删掉等宽换算 `span/inv`（分位切没有"每单位 x 对应几个桶"的线性关系）
  P3 查询定桶：等宽换算  ->  三次比较（**正确性必需**：b0/b1 定窗口，估错桶会漏命中）

NOTES.md 是手写交付物：重新生成时保留。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2236-c6-newfam-fix')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2254-c6-bal4')

P1_OLD = '''    // ---- 桶界：8 点采样 min/max（只影响平衡）----
    __gm__ float *gpf = reinterpret_cast<__gm__ float *>(a.x);
    float xs0 = gpf[0], xs1 = gpf[0];
    { const int64_t st = (n > 16) ? (n >> 3) : 1;
      for (int32_t t = 1; t < 8; ++t) {
        const float v = gpf[(st * t) * 2];
        if (v < xs0) { xs0 = v; }
        if (v > xs1) { xs1 = v; }
      } }
    const float c1 = 0.5f * (xs0 + xs1);
    const float c2 = 0.5f * (xs0 + c1);
    const float c3 = 0.5f * (c1 + xs1);
'''

P1_NEW = '''    // ---- 桶界 [v2254]：64 点等距采样（全在 UB 内，零 GM 标量读）→ 精确极值 → 25/50/75 分位 ----
    //   [v2236] 8 点 GM 采样的 x 覆盖只有 [-193, 29.5]（真区间 [-200, 200]）⇒ 等宽切后桶
    //   [1310, 1130, 1208, 4544]，最大桶占 55%，尾核每查询最多 3 个 2048 块。
    //   这里改为**分位数**切：与分布形状无关，均匀/偏态都趋向 n/4；采样/压实/规约落点全部
    //   住在**已死的 raw 区**（[uRAW, uRAW+8192)）⇒ 零新增 UB 预算、零 GM、零 SyncAll。
    LocalTensor<int32_t>  stI  = raw.template ReinterpretCast<int32_t>();      // raw[0..64)   偏移表
    LocalTensor<uint32_t> stU  = raw.template ReinterpretCast<uint32_t>();
    LocalTensor<float>    smp  = raw[64];                                      // raw[64..128)  采样向量
    LocalTensor<int32_t>  smpI = smp.template ReinterpretCast<int32_t>();
    LocalTensor<int32_t>  scrI = raw[128].template ReinterpretCast<int32_t>(); // raw[128..192) 压实落点
    LocalTensor<float>    neg  = raw[192];                                     // raw[192..256) −x
    LocalTensor<float>    rdc  = raw[256];                                     // raw[256..264) 规约落点
    {
        // [v2254] 第 t 个采样下标 = floor(t*n32/64) ⇒ 对任意 n32>=1 都 <= n32-1：
        //   既采不到 [n32, n8) 的 1e30 尾投毒道，也不会越出 n32 读到未初始化道
        //   （n32 小时采样点会重复，对 min/max/分位单调无影响）。
        for (int32_t t = 0; t < 64; ++t) {
            stI.SetValue((uint32_t)t, (int32_t)(4 * (int32_t)((t * n32) >> 6)));
        }
    }
    PipeBarrier<PIPE_ALL>();
    Gather(smp, s0x, stU, 0u, (uint32_t)64);
    PipeBarrier<PIPE_V>();
    WholeReduceMax(rdc, smp, uint64_t(64), (uint8_t)1, 1, 1, 8);   // 计数形态：落点 [0] = 值
    PipeBarrier<PIPE_ALL>();
    const float xs1 = rdc.GetValue(0u);
    Muls(neg, smp, -1.0f, (int32_t)64);                            // min = −max(−x)（AICore 无 WholeReduceMin）
    PipeBarrier<PIPE_V>();
    WholeReduceMax(rdc, neg, uint64_t(64), (uint8_t)1, 1, 1, 8);
    PipeBarrier<PIPE_ALL>();
    const float xs0 = -rdc.GetValue(0u);
    // 采样集上的 25/50/75 分位：对计数函数二分，6 步 ⇒ 1/64 分辨率；只用到 CompareScalar + GatherMask 计数。
    float qq[3];
    uint64_t scq = 0;
    for (int32_t ci = 0; ci < 3; ++ci) {
        const int32_t tg = 16 * (ci + 1);        // 16 / 32 / 48（共 64 个采样）
        float lo = xs0, hi = xs1;
        for (int32_t it = 0; it < 6; ++it) {
            const float mid = 0.5f * (lo + hi);
            CompareScalar(mk, smp, mid, CMPMODE::LT, 64);
            PipeBarrier<PIPE_ALL>();
            GatherMask(scrI, smpI, mkw, true, (uint32_t)64, {1, 1, 0, 0}, scq);
            PipeBarrier<PIPE_ALL>();
            if ((int32_t)scq < tg) { lo = mid; } else { hi = mid; }
        }
        qq[ci] = hi;
    }
    const float c2 = qq[0];   // 25% 分位
    const float c1 = qq[1];   // 50% 分位（level-0 用它二分整集）
    const float c3 = qq[2];   // 75% 分位
'''

P2_OLD = '''    const float span = xs1 - xs0;
    float inv = 0.0f;
    if (span > 0.0f) { inv = 4.0f / span; }
'''

P2_NEW = '''    // [v2254] 桶界是分位数（非等宽）⇒ 不再有"每单位 x 换几个桶"的线性换算；定桶走三比较。
'''

P3_OLD = '''            int32_t b0 = 0, b1 = 3;
            if (inv > 0.0f) {
                const float fl = (qx - rv - xs0) * inv;
                const float fh = (qx + rv - xs0) * inv;
                if (fl <= 0.0f) { b0 = 0; } else if (fl >= 3.0f) { b0 = 3; } else { b0 = (int32_t)fl; }
                if (fh <= 0.0f) { b1 = 0; } else if (fh >= 3.0f) { b1 = 3; } else { b1 = (int32_t)fh; }
                if (b1 < b0) { b1 = b0; }
            }
'''

P3_NEW = '''            // [v2254] 分位桶界 ⇒ 用三次比较定桶。`c2 <= c1 <= c3` 单调 ⇒ `b1 >= b0` 自动成立；
            //   这一步是**正确性**相关的：`b0/b1` 决定扫描窗口 [of[b0], of[b1+1])，定错桶会漏命中。
            int32_t b0 = 0, b1 = 3;
            {
                const float vl = qx - rv;
                const float vh = qx + rv;
                b0 = (vl < c2) ? 0 : ((vl < c1) ? 1 : ((vl < c3) ? 2 : 3));
                b1 = (vh < c2) ? 0 : ((vh < c1) ? 1 : ((vh < c3) ? 2 : 3));
                if (b1 < b0) { b1 = b0; }
            }
'''

PATCHES = [('P1', P1_OLD, P1_NEW), ('P2', P2_OLD, P2_NEW), ('P3', P3_OLD, P3_NEW)]

# ---- T83 真机复盘：c6 = 183.070 µs（与基线逐 µs 相同）⇒ 新臂一次没进。以下按嫌疑排序修门。----
# P4a ignSame 不再拒（改在插入循环里逐对跳过 j == i）
P4a = [('P4a', 'if (a.seg || a.bx != 1 || a.by != 1 || a.ignSame || a.probe) { return false; }',
        'if (a.seg || a.bx != 1 || a.by != 1 || a.probe) { return false; }')]
# P4b/c/d/e 形状门放宽：n 8..8192、k 1..32、m >= 8*bn、bn 不钉死 40
P4b = [
    ('P4b', 'if (n < 2048 || n > 8192) { return false; }', 'if (n < 8 || n > 8192) { return false; }'),
    ('P4c', 'if (kk < 9 || kk > 31) { return false; }', 'if (kk < 1 || kk > 32) { return false; }'),
    ('P4d', 'if (mm < 1024 || mm > 32768) { return false; }', 'if (mm < 8 * a.bn) { return false; }'),
    ('P4e', 'if (bnv != 40 || bidv < 0 || bidv >= bnv) { return false; }',
            'if (bnv < 1 || bidv < 0 || bidv >= bnv) { return false; }'),
]
# P4f/g/h 分区改 8 对齐（末核吃余数），删掉 `qa & 3` 脆门
P4f = [
    ('P4f', 'const int64_t qa = mm * bidv / bnv;',
            'const int64_t qa = (mm * bidv / bnv) & ~(int64_t)7;'),
    ('P4g', 'const int64_t qb = mm * (bidv + 1) / bnv;',
            'const int64_t qb = (bidv + 1 == bnv) ? mm : ((mm * (bidv + 1) / bnv) & ~(int64_t)7);'),
    ('P4h', 'if ((qa & 3) != 0 || ((qb - qa) & 3) != 0) { return false; }',
            'if (qa >= qb) { return true; }'),
    # P4i 把 P4h 行尾那句已经作废的注释换掉（原文说的是 "组写回 4 查询对齐"）
    ('P4i', '   // 组写回 4 查询对齐（64 B）',
            '   // [v2254] 8 对齐切点 ⇒ 本核空片合法（旧 qa&3 脆门已删）'),
]
# P5 调用点搬出 USE_CSR 实例（USE_CSR==0 的 TU 里也能试；臂自带全套上界检查）
P5 = [
    ('P5a', '                    if (RadiusC6XWin<2, false>(args_, DevSyncAll{})) { return; }',
            '                    // [v2254] arm call hoisted above (see the kIsFp16b hook)'),
    ('P5b', '    if constexpr (!SMALL_US && USE_CSR) {',
            '    // [v2254] arm hook hoisted out of the USE_CSR instance: host `csr_shaped` and the arm\'s own\n'
            '    //   entry gates are two different predicate sets; any mismatch silently falls back to the old path\n'
            '    //   (T83: c6 = 183.070 us, byte-for-byte the same cell time as the baseline).\n'
            '    if constexpr (!SMALL_US) {\n'
            '        constexpr bool kIsFp16b = (sizeof(DT_X) == 2u);\n'
            '        if (!kIsFp16b && off == 0 && td_.d == 2u) {\n'
            '            if (RadiusC6XWin<2, false>(args_, DevSyncAll{})) { return; }\n'
            '        }\n'
            '    }\n'
            '    if constexpr (!SMALL_US && USE_CSR) {'),
]
# P6 ignore_same_index：插入时跳过 j == i（全局号）
P6 = [
    ('P6a', '                    if (jv < 0 || (int64_t)jv >= n) { continue; }',
            '                    if (jv < 0 || (int64_t)jv >= n) { continue; }\n'
            '                    if (a.ignSame && (int64_t)jv == qi) { continue; }   // [v2254] ignore_same_index'),
]

PATCHES = PATCHES + P4a + P4b + P4f + P5 + P6


def main():
    notes = os.path.join(DST, 'NOTES.md')
    saved = io.open(notes, encoding='utf-8', newline='').read() if os.path.isfile(notes) else None
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    if saved is not None:   # NOTES.md 手写交付物，不许被血统包覆盖
        io.open(notes, 'w', encoding='utf-8', newline='\n').write(saved)

    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    for tag, old, new in PATCHES:
        n = t.count(old)
        assert n == 1, '%s 锚点 %d 次（必须唯一）' % (tag, n)
        t = t.replace(old, new)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)

    t2 = io.open(kp, encoding='utf-8', newline='').read()
    assert t2.count('\r\n') == 0, 'CRLF 非零'
    for bad in ('gpf', '\binv\b', 'span = xs1'):
        pass
    tot = 0
    for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/tiling_key_radius.h'):
        p = os.path.join(DST, rel)
        b = os.path.getsize(p)
        tot += b
        print('%-34s %7d B  md5 %s' % (rel, b, hashlib.md5(open(p, 'rb').read()).hexdigest()))
    print('payload 三文件 = %d B（红线 390000，余 %d）' % (tot, 390000 - tot))
    print('CRLF = %d' % t2.count('\r\n'))
    print('残留 gpf/inv/span 检查: gpf=%d  inv=%d' % (t2.count('gpf'), t2.count('float inv')))


if __name__ == '__main__':
    main()
