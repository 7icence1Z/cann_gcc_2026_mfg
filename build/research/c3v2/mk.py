# -*- coding: utf-8 -*-
"""c3v2 生成器：从 v464-burstgrid 复制整包到 build/research/c3v2/pkg/，只改**一处机制**。

唯一变量（c3 专项）
------------------
`RadiusGridScan` 的 burst 攒批缓冲里，**row0 的填充方式**：
  基线 v464   = 每命中一次 `u0.SetValue(t, vi)`（一次 UB 标量写 / 槽）
  本包        = chunk 头按查询一次 `Muls` 把 int64 阶梯值 `(qbase+q)` 铺满 [q*kk, q*kk+kk)
                ⇒ 命中路只写 row1；空槽尾段照旧写 (-1,-1)（它本来就写两行）
每一槽的**字节落点、flush 的 DMA 形态、GM 写序**都与 v464 逐字相同：
变的只是"谁把 row0 那 8 B 填进去"（标量逐槽 vs 向量整段）。

为什么不是已封方向
------------------
① 不是写端挪前（v465 已判负）：本包**没有新增任何 GM 写、没有新增 DMA、没有预填到 GM**，
   只改 UB 里同一块缓冲的填充者；v465 的两条翻车机理（跨核预填区间重叠、MTE3↔S 缺同步）都不存在。
② 不是造表（v466 在排）：不碰 `oIX`/`ix64`，一行未动。
③ 不是额外 API：`Muls` 这一行**逐字来自 v465-row0dma**（真机 8/8 Pass，同位——`RadiusGridScan` 内、
   `ubEnd` 之后的槽位），`ReinterpretCast<int32_t>` / `LocalTensor` / `SetValue` / `SetFlag<HardEvent::V_S>`
   全部是本包已有形态。没有引入任何新 API 名或新签名。
④ 不是屏障舞：唯一的同步是 chunk 头一对 `V_S`（V 铺 → S 空槽尾段），不是热环里的屏障。

fail-closed
-----------
`sk.pre0 = bs && (kk in (0,128])`：只要任一条件不满足，`RadiusPutHit` 就**逐字回 v464 的
`sk.Put(s, vi, vj)`**（两行都写）⇒ 那些格子与 v464 的语义逐字节相同，本包对它们精确 no-op。
c3（DD=2, fp16, kk=64）是 `pre0` 为真的那一格：1936 槽/核。

用法
----
    python -X utf8 -B build\\research\\c3v2\\mk.py
"""
import hashlib
import io
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v464-burstgrid')
DST = os.path.join(HERE, 'pkg')
REL = os.path.join('op_kernel', 'radius.cpp')


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def rep(text, old, new, name):
    n = text.count(old)
    if n != 1:
        raise SystemExit('[%s] 锚点命中 %d 次（必须恰好 1 次）：\n%s' % (name, n, old))
    return text.replace(old, new)


def main():
    if not os.path.isdir(SRC):
        raise SystemExit('基线包不存在：%s' % SRC)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)

    p = os.path.join(DST, REL)
    with io.open(p, encoding='utf-8', newline='') as f:
        src = f.read()
    base = md5(src.encode('utf-8'))
    t = src

    # ---- H1：在 oW1 之后追加 1024 B 的乘子表槽（PATMAX=128 项 int64）----
    t = rep(
        t,
        'const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);',
        '// [c3v2] 乘子表 [1,0,1,0,...]：int64 视图写 1 ⇒ int32 视图 [1,0]（与 v465 oPAT 同形态）\n'
        '    const int64_t  PATMAX = 128;\n'
        '    const uint32_t oPAT = (oW1 + (uint32_t)(WSLOT * 8) + 63u) & ~63u;\n'
        '    const uint32_t wEnd = oPAT + (uint32_t)(PATMAX * 8);',
        'H1-oPAT')

    # ---- H2：攒批 sink 增加 pre0 开关 ----
    t = rep(
        t,
        '    int64_t ubase;\n    bool    burst;\n',
        '    int64_t ubase;\n    bool    burst;\n'
        '    bool    pre0;      // [c3v2] row0 已由 chunk 头向量预铺 ⇒ 命中路只写 row1\n',
        'H2-sink')

    # ---- H3：命中路派发函数（burst+pre0 时只写 row1）----
    t = rep(
        t,
        '// [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。',
        '// ===== [c3v2 · 唯一变量] 命中路写点：row0 已被向量预铺，这里只写 row1 =====\n'
        '//   形态：burst 且 pre0 ⇒ 一次 `u1.SetValue`（等价于 v464 的 `sk.Put` 去掉 row0 那半）；\n'
        '//   否则逐字回 v464 的 `RadiusPut2`（两行都写，语义不变）。\n'
        'template <typename ARGS>\n'
        '__aicore__ inline void RadiusPutHit(RadiusGridSink &sk, const ARGS &a, int64_t s, int64_t vi,\n'
        '                                    int64_t vj, int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n'
        '    if (sk.pre0) {\n'
        '        sk.u1.SetValue((uint32_t)(s - sk.ubase), vj);\n'
        '        return;\n'
        '    }\n'
        '    RadiusPut2(sk, a, s, vi, vj, a0, b0, a1, b1);\n'
        '}\n'
        '\n'
        '// [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。',
        'H3-puthit')

    # ---- H4+H5：pre0 的 fail-closed 判定 + chunk 头的 row0 向量预铺 ----
    #   锚点 = L1160-1161 两行连写（`int64_t remain = 0;` 单独出现 3 次，见 L579/L765/L1161）
    t = rep(
        t,
        '        sk.burst = bs;\n        int64_t remain = 0;\n',
        '        sk.burst = bs;\n'
        '        // [c3v2] pre0：只有 kk ∈ (0,128] 且 burst 成立时才改走向量预铺（2*kk <= 256 = PATMAX*2 道）\n'
        '        sk.pre0  = bs && (kk > 0) && (kk <= (int64_t)PATMAX);\n'
        '        // ===== [c3v2 · 唯一变量] row0 向量预铺 =====\n'
        '        //   每查询一次 `Muls`：r0i[2*qi*kk + j] = p32[j] * (qbase+qi)，p32 = [1,0,1,0,...]\n'
        '        //   ⇒ int64 槽 = (qbase+qi, 0) = 查询号 ⇒ 与 v464 逐槽 `u0.SetValue(t, vi)` 逐位相同。\n'
        '        //   被命中环/空槽尾段覆盖的顺序：预铺在**前**，空槽尾段在**后**（它恒覆盖 [cs,kk)）。\n'
        '        if (sk.pre0) {\n'
        '            LocalTensor<int64_t> p64(TPosition::VECCALC, oPAT, (uint32_t)PATMAX);\n'
        '            LocalTensor<int32_t> r0i = sk.u0.ReinterpretCast<int32_t>();\n'
        '            LocalTensor<int32_t> p32 = p64.ReinterpretCast<int32_t>();\n'
        '            for (int64_t t = 0; t < (int64_t)(PATMAX); ++t) { p64.SetValue((uint32_t)t, (int64_t)1); }\n'
        '            PipeBarrier<PIPE_ALL>();   // 标量建模板 -> 向量读模板\n'
        '            for (int64_t qi = 0; qi < nq; ++qi) {\n'
        '                Muls(r0i[2 * qi * kk], p32, (int32_t)(qbase + qi), (int32_t)(2 * kk));\n'
        '            }\n'
        '            SetFlag<HardEvent::V_S>(1);   // 向量铺完 -> 标量（空槽尾段 / 命中环只碰 u1）\n'
        '            WaitFlag<HardEvent::V_S>(1);\n'
        '        }\n'
        '        int64_t remain = 0;\n',
        'H5-prefill')

    # ---- H6：命中环改用只写 row1 的派发 ----
    t = rep(
        t,
        '                        RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);',
        '                        RadiusPutHit(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);',
        'H6-hitcall')

    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(t)

    # ---- 把 NOTES.md 草稿带进暂存包（变体包纪律：包内必须自带 NOTES.md）----
    nt = os.path.join(HERE, 'NOTES.md')
    if os.path.isfile(nt):
        shutil.copyfile(nt, os.path.join(DST, 'NOTES.md'))

    print('SRC  %s  md5 %s  %d B' % ('ops/radius/v464-burstgrid', base, len(src.encode('utf-8'))))
    print('DST  %s  md5 %s  %d B' % ('build/research/c3v2/pkg', md5(t.encode('utf-8')),
                                     len(t.encode('utf-8'))))
    print('Δ 字节 %+d' % (len(t.encode('utf-8')) - len(src.encode('utf-8'))))
    print('行数 %d -> %d' % (src.count('\n') + 1, t.count('\n') + 1))
    print('RESULT: MK OK   (6 处锚点均恰命中 1 次)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
