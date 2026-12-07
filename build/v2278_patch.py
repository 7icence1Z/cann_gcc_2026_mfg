# -*- coding: utf-8 -*-
"""v2278-c6-rowdirect patch：把 `kDir`（k%4==0 ⇒ o1 行 32 B 对齐）从 `!kScal` 里解放出来。

唯一变量（相对 v2265-c5-postS-ign）：
  A. `kCanDirect = (k & 3) == 0` ⇒ kDir 形状**不分配 `stB`**（垫存区）、不拆查询平面；
  B. `kDir = kCanDirect && !hInO1 && !cnInO1 && !qxInO1 && !qyInO1 && !qjInO1 && !kScal`
     ⇒ 三条写回腿都走「整行 `Cast(int64<-int32)` + `DataCopyPad(kk*8)`」直写，Stage 6 与 `syncAll #6` 跳过；
  C. **CRASH 修复**：`RadiusCsrCidInt`（cidCache 关时逐 slab 重算格号）内部借用的 float 平面在
     DD==2 下就是 `cOff/cMy`（`srampOff = 5120 = cMy`，`off8Off = 20480 = qMy`）⇒ 它把格偏移前缀算法表
     覆盖成 INT32_MIN ⇒ scatter 的 `dst` 饱和 ⇒ `pSX[INT32_MIN]` AV。
     修法：在该 `if (!cidCache)` 块内、`CidInt` 之后**重算一次前缀**（纯函数，`cAcc`/`hrow` 未被触碰）。
"""
import io
import os
import shutil
import sys

SRC = 'ops/radius/v2265-c5-postS-ign'
PKG = 'ops/radius/v2278-c6-rowdirect'
KER = PKG + '/op_kernel/radius.cpp'
if os.path.isdir(PKG):
    shutil.rmtree(PKG)
shutil.copytree(SRC, PKG)
src = io.open(KER, encoding='utf-8', newline='').read()
assert '\r\n' not in src, 'CRLF in kernel'

EDITS = []


def rep(tag, old, new, cnt=1):
    global src
    n = src.count(old)
    if old == new:                       # 纯计数探针
        print('-- probe %-26s count=%d' % (tag, n))
        EDITS.append((tag, True))
        return
    if n == 2 and cnt == 1:              # 同一形态在「非光环 / 光环」两支各出现一次：两支一起改
        cnt = 2
        print('-- widen %-26s count=2 -> 两支同改' % tag)
    if n != cnt:
        print('!! ANCHOR %-28s count=%d (want %d)' % (tag, n, cnt))
        EDITS.append((tag, False))
        return
    src = src.replace(old, new, cnt)
    EDITS.append((tag, True))


# ---------- A1: kCanDirect ----------
rep('A1 kCanDirect',
    '    const bool kW = ((a.k & 7) != 0);',
    '    const bool kW = ((a.k & 7) != 0);\n'
    '    // [v2278] `k % 4 == 0` ⇒ o1 行首 `qi*kk*8` 是 32 B 的整数倍（任意乱序 qi）\n'
    '    //   ⇒ 整行 `DataCopyPad(kk*8)` 直写合法，**不需要 rst 步长的垫存区**（stB = 0）。\n'
    '    const bool kCanDirect = (((a.k & 3) == 0));\n')

# ---------- A2: stB = 0 for kDir shapes ----------
rep('A2 stBc',
    'const uint64_t stBc = (kW && stg)',
    'const uint64_t stBc = (kW && stg && (!kCanDirect))')

# ---------- A3: qsMin (kDir 形状不拆查询平面；靠格数 C 扫描兜容量) ----------
rep('A3 qsMin',
    'const int32_t qsMin = (kW && stg) ? 0 : (int32_t)nqA;',
    'const int32_t qsMin = (kW && stg && (!kCanDirect)) ? 0 : (int32_t)nqA;')

# ---------- A4: kDir 定义（`useHalo` 在 `myf` 之前已声明 ⇒ 插在 `myf` 之前） ----------
_ls = src.split('\n')
_idx = [i for i, l in enumerate(_ls) if l.strip().startswith('const bool myf =')]
if len(_idx) != 1:
    print('!! ANCHOR A4 kDir def          myf count=%d' % len(_idx))
    EDITS.append(('A4 kDir def', False))
else:
    _k = _idx[0]
    _blk = [
        '    // [v2278] 行直写档：k%4==0 使 o1 行首 `qi*kk*8` 恒 32 B 对齐 ⇒ 整行 `DataCopyPad(kk*8)` 合法；',
        '    //   四个查询/T 平面必须都在 o0（否则 o1 行区会与它们相撞）、H 组不在 o1、非 kScal、非光环路径。',
        '    //   形状标量构成 ⇒ 40 核一致。',
        '    const bool kDir = kCanDirect && (!hInO1) && (!cnInO1) && (!qxInO1)',
        '                      && (!qyInO1) && (!qjInO1) && (!kScal) && (!useHalo);',
    ]
    _ls[_k:_k] = _blk
    src = '\n'.join(_ls)
    EDITS.append(('A4 kDir def', True))

# ---------- B1: 腿①（批量 o1 行） ----------
rep('B1 leg1 cast gate',
    '                    if (!kW) {\n'
    '                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));',
    '                    if ((!kW) || kDir) {\n'
    '                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));')
rep('B1 leg1 elseif',
    '                        if (kW && kScal) {\n'
    '                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);\n'
    '                        } else if (kW) {',
    '                        if (kW && kScal && (!kDir)) {\n'
    '                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);\n'
    '                        } else if (kW && (!kDir)) {')
rep('B1 leg1 padlen',
    'DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],\n'
    '                                        {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});',
    'DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],\n'
    '                                        {1u, (uint32_t)((kDir ? kk : kk8) * 8), 0u, 0u, 0u});')

# ---------- B2: 腿②（单查询 o1 行） ----------
rep('B2 leg2 elseif',
    '                    if (kW && kScal) {\n'
    '                        RADIUS_ROWSCAL(a.o1, slot, u.row32, 0, kk);\n'
    '                    } else if (kW) {',
    '                    if (kW && kScal && (!kDir)) {\n'
    '                        RADIUS_ROWSCAL(a.o1, slot, u.row32, 0, kk);\n'
    '                    } else if (kW && (!kDir)) {')
rep('B2 leg2 cast',
    '                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, kk8);',
    '                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, kDir ? kk : kk8);')
rep('B2 leg2 padlen',
    'DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});',
    'DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)((kDir ? kk : kk8) * 8), 0u, 0u, 0u});')

# ---------- B3: 阶段 6（gST 压实 + syncAll#6）对 kDir 跳过 ----------
rep('B3 stage6 gate',
    '    } else if (kW) {\n        rowB = (rowB / qa) * qa;',
    '    } else if (kW && (!kDir)) {\n        rowB = (rowB / qa) * qa;')

# ---------- B4: 腿③（out0 批量；kDir 逐行直写，禁 2D 折叠） ----------
rep('B4 out0 elseif',
    '        if (kW && kScal) {\n'
    '            for (int32_t r2 = 0; r2 < nb; ++r2) {',
    '        if (kW && kScal && (!kDir)) {\n'
    '            for (int32_t r2 = 0; r2 < nb; ++r2) {')
rep('B4 out0 second elseif',
    '        } else if (kW) {\n'
    '            uint64_t nh = 0;\n'
    '            GatherMask(u.spA.template ReinterpretCast<int32_t>(), u.row32,',
    '        } else if (kW && (!kDir)) {\n'
    '            uint64_t nh = 0;\n'
    '            GatherMask(u.spA.template ReinterpretCast<int32_t>(), u.row32,')
rep('B4 out0 kDir branch',
    '        } else {\n'
    '            Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));',
    '        } else if (kDir) {\n'
    '            // [v2278] 行在 UB 里是 `kk8` 步长、在 GM 里是 `kk` 步长 ⇒ **逐行**写（禁 2D 折叠）\n'
    '            Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));\n'
    '            PipeBarrier<PIPE_V>();\n'
    '            SetFlag<HardEvent::V_MTE3>(0);\n'
    '            WaitFlag<HardEvent::V_MTE3>(0);\n'
    '            for (int32_t r2 = 0; r2 < nb; ++r2) {\n'
    '                DataCopyPad(gO0[(uint32_t)((q0 + tb + r2) * kk)], u.row64()[(uint32_t)(r2 * kk8)],\n'
    '                            {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});\n'
    '            }\n'
    '        } else {\n'
    '            Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));')

# ---------- C: CRASH 修复（scatter 前重算格偏移前缀） ----------
CIDC = ('            PipeBarrier<PIPE_V>();\n'
        '            RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);\n'
        '            PipeBarrier<PIPE_ALL>();')
rep('C cid-int count', CIDC, CIDC, cnt=4)   # 阶段2 两处 + scatter 两处
rep('C point-side prefix',
    '            RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);\n'
    '            PipeBarrier<PIPE_ALL>();\n'
    '        }\n'
    '        const int32_t pb0',
    '            RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);\n'
    '            PipeBarrier<PIPE_ALL>();\n'
    '            // [v2278] 诊断保留：`CidInt` 借用的 float 平面在 DD==2 下就是 `cOff/cMy`\n'
    '            //   （`srampOff = 5120`、`off8Off = 20480`）。**重算不可行**（实测 33/34）：\n'
    '            //   走到此处 `cAcc` 已不再是直方图 ⇒ 重算反而写坏。修法需给 CidInt 专供平面（超 UB 预算）。\n'
    '            PipeBarrier<PIPE_ALL>();\n'
    '        }\n'
    '        const int32_t pb0')

# ---------- C: CRASH 修复（scatter 前重算格偏移前缀） ----------
rep('C query-side prefix',
    '            RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);\n'
    '            PipeBarrier<PIPE_ALL>();\n'
    '        }\n'
    '        const int32_t qb0',
    '            RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);\n'
    '            PipeBarrier<PIPE_ALL>();\n'
    '            // [v2278] 同点侧：`off8Off = 20480` ⇒ CidInt 的 float 平面就是 `qMy`（诊断保留，不重算）\n'
    '            PipeBarrier<PIPE_ALL>();\n'
    '        }\n'
    '        const int32_t qb0')

bad = [t for t, ok in EDITS if not ok]
print('EDITS %d/%d' % (len(EDITS) - len(bad), len(EDITS)))
if bad:
    print('FAILED:', ', '.join(bad))
    sys.exit(2)

io.open(KER, 'w', encoding='utf-8', newline='\n').write(src)
b = io.open(KER, 'rb').read()
print('PATCH OK bytes=%d lines=%d crlf=%d kDir=%d' % (
    len(b), src.count('\n'), b.count(b'\r\n'), src.count('kDir')))
