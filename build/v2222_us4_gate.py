# -*- coding: utf-8 -*-
# =====================================================================
# [v2222_us4_gate] **真正覆盖 µs 快路（`RadiusSmallDirect`）的本地门禁**
#
# 为什么必须另建：`build/v2202_suite/run_suite.py` 的 TU 里写的是
#       `RadiusRunRange<DD, FP16>(a);`          ← 只有两个模板实参
# 而 `RadiusRunRange` 的签名是 `<int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>`
#   ⇒ 全部 34 个用例都在 `SMALL_US == false` 下编译，`if constexpr (SMALL_US)` 那一支
#     **从未被实例化** ⇒ `RadiusSmallDirect`（c1/c2/c7/c8 的唯一快路）**零覆盖**。
# 实测证据（`build/v2222_shake.py`，三条变异体全部存活）：
#   把 `RadiusSmallDirect` 里的距离算式改成 `Adds(d2, c0, -yy0[t] - 1.0f, al)`（立刻改错 1.0），
#   34/34 **依然全绿** ⇒ 那个函数在这套门禁里一次都没执行。
# 这正是 `AGENTS.md §4(d)` / 红线 ⑳ 的那个盲点。
#
# 本脚本的作法：**import 冻结的 run_suite，只把注入段里的两处调用改成显式 `SMALL_US=true`**，
#   其余（shim、golden、用例表、对拍逻辑、进程/线程模型）逐字复用 ⇒ 不改任何冻结文件。
#   在 `SMALL_US == true` 下：
#     · µs 形状（n∈[64,2048] ∧ kk≤64 …）进 `RadiusSmallDirect`，返回 true ⇒ 走薄路径；
#     · 其余形状被 L2311 的门 fail-closed 打回 ⇒ 回落厚路径（行为与 `SMALL_US=false` 一致）。
#
# 用法：
#   python -B build/v2222_us4_gate.py                  # 正跑（期望 34/34 PASS）
#   python -B build/v2222_us4_gate.py --shake=h3       # 变异：`!segA` 预填 -1 → -2（应红）
#   python -B build/v2222_us4_gate.py --shake=h4       # 变异：`segA` 的 px 端点 +1（应红）
#   python -B build/v2222_us4_gate.py --shake=h0       # 变异：距离算式 -1.0f（应红 = 探针）
# =====================================================================
import hashlib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite')
PKG = 'v2222-us4-break'
KREL = os.path.join('ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

SHAKES = {
    'h3': ('Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);',
           'Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -2.0f, kk8i);',
           'H3 `!segA` 预填 -1 → -2（空槽哨兵改错）'),
    'h4': ('scXbe = a.px[scB + 1];', 'scXbe = a.px[scB + 1] + 1;',
           'H4 `segA` 的 px 上端点 +1'),
    'h0': ('Adds(d2[t * asw], c0, -yy0[t], al);', 'Adds(d2[t * asw], c0, -yy0[t] - 1.0f, al);',
           'H0 距离算式立刻 -1.0f（进快路探针）'),
}


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def main(argv):
    shake = 'none'
    for a in argv[1:]:
        if a.startswith('--shake='):
            shake = a.split('=', 1)[1]
    sys.path.insert(0, SUITE)
    import run_suite as rs                                    # noqa: E402  冻结脚本，只读复用

    # ---- 把 TU 补丁段（`DRVFIX`）里的 `RadiusRunRange<DD, FP16>(a)` 改成显式 4 实参 ----
    #   注意：`INJ`（L186）是计数器插桩段，形态不同；真正生成那两个调用点的是 `DRVFIX`（L117）。
    nfix = 0
    for i in range(len(rs.DRVFIX)):
        key, val = rs.DRVFIX[i]
        if 'RadiusRunRange<DD, FP16>(' in val:
            nfix += val.count('RadiusRunRange<DD, FP16>(')
            rs.DRVFIX[i] = (key, val.replace('RadiusRunRange<DD, FP16>(',
                                             'RadiusRunRange<DD, FP16, true, false>('))
    if nfix < 2:
        raise SystemExit('[FATAL] 注入段里只找到 %d 处 `RadiusRunRange<DD, FP16>(`，期望 2' % nfix)
    print('[v2222_us4_gate] 注入段改写 %d 处 ⇒ SMALL_US = true（µs 快路进实例化）' % nfix)

    kp = os.path.join(ROOT, KREL)
    orig = rd(kp)
    src_md5 = hashlib.md5(orig.encode('utf-8')).hexdigest()
    if shake != 'none':
        frm, to, desc = SHAKES[shake]
        if orig.count(frm) != 1:
            raise SystemExit('[FATAL] shake %s 锚点命中 %d 次' % (shake, orig.count(frm)))
        wr(kp, orig.replace(frm, to, 1))
        print('[v2222_us4_gate] 变异体 %s：%s' % (shake, desc))
    try:
        rc = rs.main(['run_suite.py', PKG, '--keep'])
    finally:
        if shake != 'none':
            wr(kp, orig)
            assert hashlib.md5(rd(kp).encode('utf-8')).hexdigest() == src_md5
    print('[v2222_us4_gate] kernel md5 复原 = %s' % src_md5)
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv))
