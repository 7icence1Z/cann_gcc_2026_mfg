# -*- coding: utf-8 -*-
"""生成 ops/radius/v2236-c6-newfam-fix/：v2228 的修版。

修 5 组（每条都 assert 命中次数，防止锚点漂移后静默漏改）：
  F1 查询数组取错：`a.x`（点集）→ `a.y`（查询集），并给 `a.y` 补 32 B 对齐门
  F2 MTE2→S 同步：`MTE2_V` 后做标量 `GetValue` 是脏读 ⇒ `MTE2_S`；反向（S→MTE2 覆写 `qbf`）用已验证的 `PIPE_ALL`
  F3 池尾/空洞未初始化：`s0j`/`p1j` 铺 0（配 `s0x`/`p1x` 的 1e30 哨兵）⇒ 消灭 `Gather` 的野偏移
  F4 写回长度：`Duplicate`/`Cast` 长度圆整到 8 lane（`DataCopyPad` 仍用精确 `gtot*8` 字节）
  F5 内层满排空：纯 V→V 用 `PIPE_V`、`GatherMask→标量` 用 `V_S`、标量→`Cast` 用 `S_V`
  F6 覆盖率：放开门禁 `n % 8 == 0`，支持任意 `n <= 8192`（尾部 `[n, n8)` 标量投毒 ≤7 次/核）
"""
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2228-c6-newfam')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2236-c6-newfam-fix')

P = []          # (名字, old, new, 期望次数)


def add(tag, old, new, cnt=1):
    P.append((tag, old, new, cnt))


# ---------------- F1 查询数组 ----------------
add('F1a',
    '            gq.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x) + g * 2);',
    '            // [v2236] a.x 是点集（装点 L3657 / 采样 L3670 都取自 a.x），查询集在 a.y\n'
    '            gq.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y) + g * 2);')
add('F1b',
    '    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }\n'
    '    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||',
    '    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }\n'
    '    if ((reinterpret_cast<uint64_t>(a.y) & 31u) != 0u) { return false; }\n'
    '    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||')

# ---------------- F6 覆盖任意 n ----------------
add('F6a',
    '    if (n < 2048 || n > 8192 || (n & 7) != 0) { return false; }',
    '    if (n < 2048 || n > 8192) { return false; }')
add('F6b',
    '    const int32_t n32 = (int32_t)n;',
    '    const int32_t n32 = (int32_t)n;\n'
    '    const int32_t n8 = (n32 + 7) & ~7;          // [v2236] 池的 8-lane 对齐上界（尾部投毒到 n8）')
add('F6c',
    '    // ---- 桶界：8 点采样 min/max（只影响平衡）----',
    '    // [v2236] n 不是 8 的倍数时，把 [n, n8) 的尾巴投毒成 (x=1e30, j=0)：\n'
    '    //   1e30 保证 CompareScalar 永不选中它（xs1 < 1e30），j=0 保证任何 Gather 偏移合法。\n'
    '    for (int32_t t = n32; t < n8; ++t) { s0x.SetValue((uint32_t)t, 1.0e30f); s0j.SetValue((uint32_t)t, 0); }\n'
    '    PipeBarrier<PIPE_ALL>();\n'
    '\n'
    '    // ---- 桶界：8 点采样 min/max（只影响平衡）----')
add('F6d', '    CompareScalar(mk, s0x, c1, CMPMODE::LT, n32);',
    '    CompareScalar(mk, s0x, c1, CMPMODE::LT, n8);')
add('F6e', '    CompareScalar(mk, s0x, c1, CMPMODE::GE, n32);',
    '    CompareScalar(mk, s0x, c1, CMPMODE::GE, n8);')
add('F6f', '(uint32_t)n32, {1, 1, 0, 0}, sc);', '(uint32_t)n8, {1, 1, 0, 0}, sc);', 4)

# ---------------- F3 池尾/空洞铺底 ----------------
add('F3a',
    '    { for (int32_t i = 0; i < 8; ++i) { s0j.SetValue((uint32_t)i, i * 4); } }',
    '    Duplicate(s0j, (int32_t)0, (uint32_t)capP);   // [v2236] 先整段清零，洞里的 j 才是合法偏移\n'
    '    PipeBarrier<PIPE_V>();\n'
    '    { for (int32_t i = 0; i < 8; ++i) { s0j.SetValue((uint32_t)i, i * 4); } }')
add('F3b',
    '    Duplicate(p1x, 1.0e30f, (uint32_t)capP);',
    '    Duplicate(p1x, 1.0e30f, (uint32_t)capP);\n'
    '    Duplicate(p1j, (int32_t)0, (uint32_t)capP);   // [v2236] p1 的洞 = (1e30, j=0)')
add('F3c',
    '    Duplicate(s0x, 1.0e30f, (uint32_t)capP);',
    '    Duplicate(s0x, 1.0e30f, (uint32_t)capP);\n'
    '    Duplicate(s0j, (int32_t)0, (uint32_t)capP);   // [v2236] 最终池的洞同样铺 (1e30, j=0)')

# ---------------- F2 MTE2→S ----------------
add('F2a',
    '            DataCopyPad(qbf, gq, {1, (uint32_t)(gn * 8), 0, 0, 0}, {false, 0, 0, 0});\n'
    '            SetFlag<HardEvent::MTE2_V>(0);\n'
    '            WaitFlag<HardEvent::MTE2_V>(0);',
    '            PipeBarrier<PIPE_ALL>();     // [v2236] 上一组的标量读必须先于本次 MTE2 覆写 qbf（S→MTE2 无已验证枚举名）\n'
    '            DataCopyPad(qbf, gq, {1, (uint32_t)(gn * 8), 0, 0, 0}, {false, 0, 0, 0});\n'
    '            SetFlag<HardEvent::MTE2_S>(0);   // [v2236] 紧接着是 qbf.GetValue（S 流水）⇒ 必须等 MTE2→S，不是 MTE2→V\n'
    '            WaitFlag<HardEvent::MTE2_S>(0);')

# ---------------- F4 写回长度圆整 ----------------
add('F4a',
    '        const int32_t gtot = gn * k32;',
    '        const int32_t gtot = gn * k32;\n'
    '        const int32_t gt8 = (gtot + 7) & ~7;   // [v2236] UB 写按 32 B(8 lane) 粒度，Duplicate/Cast 长度要圆整')
add('F4b', '        Duplicate(ri, (int32_t)-1, (uint32_t)gtot);',
    '        Duplicate(ri, (int32_t)-1, (uint32_t)gt8);')
add('F4c', '        Duplicate(rj, (int32_t)-1, (uint32_t)gtot);',
    '        Duplicate(rj, (int32_t)-1, (uint32_t)gt8);')
add('F4d', '        Cast(p64a, ri, RoundMode::CAST_NONE, (int32_t)gtot);',
    '        Cast(p64a, ri, RoundMode::CAST_NONE, (int32_t)gt8);')
add('F4e', '        Cast(p64b, rj, RoundMode::CAST_NONE, (int32_t)gtot);',
    '        Cast(p64b, rj, RoundMode::CAST_NONE, (int32_t)gt8);')

# ---------------- F5 内层同步降级 ----------------
add('F5a',
    '                Gather(t0, sy, s0j[bs].template ReinterpretCast<uint32_t>(), 0u, (uint32_t)al);\n'
    '                PipeBarrier<PIPE_ALL>();',
    '                Gather(t0, sy, s0j[bs].template ReinterpretCast<uint32_t>(), 0u, (uint32_t)al);\n'
    '                PipeBarrier<PIPE_V>();       // [v2236] V→V，不必满排空')
add('F5b',
    '                CompareScalar(mk, t1, r2v, CMPMODE::LE, (int32_t)al);\n'
    '                PipeBarrier<PIPE_ALL>();',
    '                CompareScalar(mk, t1, r2v, CMPMODE::LE, (int32_t)al);\n'
    '                PipeBarrier<PIPE_V>();       // [v2236] V→V')
add('F5c',
    '                GatherMask(pos, s0j[bs], mkw, true, (uint32_t)al, {1, 1, 0, 0}, sel);\n'
    '                PipeBarrier<PIPE_ALL>();',
    '                GatherMask(pos, s0j[bs], mkw, true, (uint32_t)al, {1, 1, 0, 0}, sel);\n'
    '                SetFlag<HardEvent::V_S>(0);   // [v2236] 下面要读 sel / pos（S 流水）\n'
    '                WaitFlag<HardEvent::V_S>(0);')
add('F5d',
    '                    if (h < k32) { ++h; }\n'
    '                }\n'
    '            }',
    '                    if (h < k32) { ++h; }\n'
    '                }\n'
    '                SetFlag<HardEvent::S_V>(0);   // [v2236] 标量写过的 ri/rj/pos 必须先落地再进下一块\n'
    '                WaitFlag<HardEvent::S_V>(0);\n'
    '            }')
add('F5e',
    '        PipeBarrier<PIPE_ALL>();\n'
    '        Cast(p64a, ri, RoundMode::CAST_NONE, (int32_t)gt8);',
    '        SetFlag<HardEvent::S_V>(0);          // [v2236] 组写回：S(最后一笔标量写) → V(Cast)\n'
    '        WaitFlag<HardEvent::S_V>(0);\n'
    '        Cast(p64a, ri, RoundMode::CAST_NONE, (int32_t)gt8);')
# ---- F7：GatherMask 落点/源必须是 int32_t（真机唯一形态 v344:1373；float 会触发静态断言/RE）----
add('F7a',
    '    LocalTensor<uint32_t> mkw = mk.template ReinterpretCast<uint32_t>();\n',
    '    LocalTensor<uint32_t> mkw = mk.template ReinterpretCast<uint32_t>();\n'
    '    // [v2236] GatherMask 在 AICore 上的已验证形态（v344:1373）落点与源都是 int32_t；\n'
    '    //   float 张量按位重解释即可（逐元素位搬，不经过算术）⇒ 语义零变化。\n'
    '    LocalTensor<int32_t> s0xi = s0x.template ReinterpretCast<int32_t>();\n'
    '    LocalTensor<int32_t> p1xi = p1x.template ReinterpretCast<int32_t>();\n')
add('F7b', 'GatherMask(p1x, s0x,', 'GatherMask(p1xi, s0xi,')
add('F7c', 'GatherMask(p1x[hb], s0x,', 'GatherMask(p1xi[hb], s0xi,')
add('F7d', 'GatherMask(s0x[dcur], p1x[sb],', 'GatherMask(s0xi[dcur], p1xi[sb],', 2)
# F8：UB 128 B 别名（capP*4 = 33024 B 而旧偏移只隔 32896 B）⇒ 逐块紧贴、零重叠。
#   实测后果：L3719 Duplicate(s0j, 0, capP) 把 p1x[0..32) 清成 0.0 ⇒ 32 条点误分进高桶 ⇒ 96/4320 查询各丢 1 命中。
add('F8a',
    '    const int32_t uSY = 0, uS0X = 32768, uS0J = 65664, uP1X = 98560, uP1J = 131456;\n'
    '    const int32_t uRAW = 164352, uIXC = 172544, uMK = 176640, uEnd = 177664;\n'
    '    static_assert(uEnd <= 188928, "v2228 UB budget violated");\n'
    '    const int32_t uT0 = uP1X, uT1 = uP1X + 8192, uPOS = uP1J, uQB = uP1J + 8192;\n'
    '    const int32_t uRI = uQB + 1024, uRJ = uRI + 1024, uP64A = uRJ + 1024, uP64B = uP64A + 2048;\n'
    '    static_assert(uP64B + 2048 <= 164352, "v2228 work budget violated");',
    '    // [v2236-F8] 128 B 别名修复：capP*4 = 33024 B 而旧偏移只隔 32896 B ⇒ 每个张量的尾 32 lane\n'
    '    //   与下一个张量的头 32 lane 重叠（uS0X 尾 / uS0J 头、uS0J 尾 / uP1X 头、uP1X 尾 / uP1J 头、\n'
    '    //   uP1J 尾 / uRAW 头）。实测后果：L3719 `Duplicate(s0j, 0, capP)` 把 p1x[0..32) 清成 0.0，\n'
    '    //   level-1 据此把这 32 条误分进高桶 ⇒ 4320 查询里 96 条各丢 1 个命中。现改为逐块紧贴、零重叠。\n'
    '    const int32_t uSY = 0, uS0X = 32768, uS0J = 65792, uP1X = 98816, uP1J = 131840;\n'
    '    const int32_t uRAW = 164864, uIXC = 173056, uMK = 177152, uEnd = 178176;\n'
    '    static_assert(uEnd <= 188928, "v2236 UB budget violated");\n'
    '    const int32_t uT0 = uP1X, uT1 = uP1X + 8192, uPOS = uP1J, uQB = uP1J + 8192;\n'
    '    const int32_t uRI = uQB + 1024, uRJ = uRI + 1024, uP64A = uRJ + 1024, uP64B = uP64A + 2048;\n'
    '    static_assert(uP64B + 2048 <= uRAW, "v2236 work budget violated");')


def main():
    notes = os.path.join(DST, 'NOTES.md')
    saved = io.open(notes, encoding='utf-8', newline='').read() if os.path.isfile(notes) else None
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    if saved is not None:   # 本包 NOTES 是手写交付物，重新生成时不许被血统包覆盖
        io.open(notes, 'w', encoding='utf-8', newline='\n').write(saved)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    # 只在 RadiusC6XWin 函数体内打补丁：老臂里存在逐字相同的门禁行，全局替换会误伤冻结路径。
    i0 = t.index('bool RadiusC6XWin')
    i1 = t.index('// ============ [v2023]')
    head, fn, tail = t[:i0], t[i0:i1], t[i1:]
    bad_anchor = []
    for (tag, old, new, cnt) in P:
        got = fn.count(old)
        if got != cnt:
            bad_anchor.append(tag)
            print('FAIL %s 锚点命中 %d != %d' % (tag, got, cnt))
            for i, ln in enumerate(old.split('\n')[:3]):
                print('   old[%d]: %r' % (i, ln))
            continue
        fn = fn.replace(old, new)
        print('  %-4s ok' % tag)
    if bad_anchor:
        print('中止：锚点失配 ' + ','.join(bad_anchor))
        return 1
    t = head + fn + tail
    # 遗留检查：新臂里不许再出现 a.x 用于查询、满排空必须比原版更少
    bad = []
    _ts = io.open(kp, encoding='utf-8', newline='').read()
    _b = _ts[_ts.index('bool RadiusC6XWin'):_ts.index('// ============ [v2023]')]
    n_base = _b.count('PipeBarrier<PIPE_ALL>()')
    n_new = fn.count('PipeBarrier<PIPE_ALL>()')
    print('PIPE_ALL: 原版 %d → 修版 %d' % (n_base, n_new))
    if n_new > n_base:
        bad.append('满排空变多了 (%d → %d)' % (n_base, n_new))
    if 'reinterpret_cast<__gm__ float *>(a.x) + g * 2' in fn:
        bad.append('查询仍取 a.x')
    if 'HardEvent::MTE2_V>(0);\n            WaitFlag<HardEvent::MTE2_V>(0);\n        }\n        for (int32_t t = 0' in fn:
        bad.append('qbf 仍是 MTE2_V')
    if 'HardEvent::MTE2_S>(0)' not in fn:
        bad.append('缺 MTE2_S')
    if fn.count('Duplicate(p1j, (int32_t)0') < 1 or fn.count('Duplicate(s0j, (int32_t)0') < 2:
        bad.append('池尾铺 0 不全')
    if bad:
        print('FAIL 残留：' + '；'.join(bad))
        return 1
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    raw = io.open(kp, 'rb').read()
    print('CRLF = %d' % raw.count(b'\r\n'))
    tot = 0
    for f in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
              'op_host/radius.cpp', 'op_kernel/radius.cpp'):
        tot += os.path.getsize(os.path.join(DST, f))
    print('四文件合计 = %d B  (限 390000, 余 %d)' % (tot, 390000 - tot))
    return 0 if raw.count(b'\r\n') == 0 and tot < 390000 else 1


if __name__ == '__main__':
    sys.exit(main())
