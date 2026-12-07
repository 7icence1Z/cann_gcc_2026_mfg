# -*- coding: utf-8 -*-
"""v2281 第二版加固：把新分支的门从 `qsArm` 放宽到 `spCal`（并显式排除 `ignSame`），
同时把幽灵键预填的条件一并对齐。再据此重建两个本地探针包的 kernel。

为什么必须放宽（这是 T90 读数后唯一还不确定的一件事）：
  `RadiusSortCalib` 的顺序是 `RadiusSort256` 全量自检 → 96 腿 → 1024 腿。
  ① 256 自检失败 ⇒ `return 0` ⇒ `spCal = false` ⇒ `spOK` 与 `qsArm` 全灭；
  ② 256 自检通过、96 腿失败 ⇒ 返回 256 ⇒ `spCal = true`，但 `spLeg96 = 0` ⇒ **`qsArm = false`** ⇒
     母包在所有 `nhx` 上都走标量插入排序。
  判题机上 c3 只知 `spNmax < 576`（⇒ `spNmax ∈ {0, 256}`），**分不清 ① 与 ②**。
  ⇒ 门写 `qsArm` 的话，落到 ② 就又是 no-op（v2280 的覆辙）；写 `spCal` 则两种世界都覆盖，
    且安全性不变：`spCal == true` 本身就等于"这台机器上 `RadiusSort256` 全量自检通过"。
  `ignSame` 必须显式排除：标量路会跳 `j == qi`，256-lane 排序不会（`qsWant` 里原本含 `!ignSame`）。
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKGS = os.path.join(ROOT, 'ops', 'radius')
K_MAIN = os.path.join(PKGS, 'v2281-c3-runsort', 'op_kernel', 'radius.cpp')

# ---- 主包两处替换 ----
EDITS = [
    ('                    if (qsArm) {\n'
     '                        // [v2281] 96 -> 256：QTAIL 的幽灵键窗口必须盖住 256-lane 排序窗口',
     '                    if (spCal) {\n'
     '                        // [v2281] 96 -> 256，条件 qsArm -> spCal：256 自检通过就够（见脚本头注释）',),
    ('} else if (qsArm && (nhx > 96) && (nhx <= 256) &&',
     '} else if (spCal && (!a.ignSame) && (nhx > 96) && (nhx <= 256) &&',),
]

# ---- 探针包各自的附加改动 ----
PROBE_SPOK = ('                spOK = spCal && (al64 <= spNmax);\n'
              '            }\n'
              '            // [v2281b · 本地探针] 强制走判题机世界 B（spNmax=256 ⇒ spOK 恒 false）的臂，\n'
              '            //   只为让 golden 对拍到 v2281 的 256-lane 分支。**本包不提交**。\n'
              '            spOK = false;\n'
              '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);\n')
PROBE_SPOK_OLD = ('                spOK = spCal && (al64 <= spNmax);\n'
                  '            }\n'
                  '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);\n')
PROBE_ALL_96 = ('if (spCal && (!a.ignSame) && (nhx > 96) && (nhx <= 256) &&',
                'if (spCal && (!a.ignSame) && (nhx > 0) && (nhx <= 256) &&   // [v2281c PROBE] 1..96 也走 256-lane')


def rw(path, txt):
    out = txt.encode('utf-8')
    assert b'\r\n' not in out, path
    with open(path, 'wb') as f:
        f.write(out)
    return out


def main():
    raw = open(K_MAIN, 'rb').read()
    assert b'\r\n' not in raw
    txt = raw.decode('utf-8')
    for old, new in EDITS:
        c = txt.count(old)
        print('[main] %-42s 命中 %d' % (old.strip().split('\n')[0][:40], c))
        if c != 1:
            print('RESULT: FAILED')
            return 1
        txt = txt.replace(old, new)
    # 主包自身的 96-lane 门保持原样
    out = rw(K_MAIN, txt)
    print('主包 kernel %d B md5 %s' % (len(out), hashlib.md5(out).hexdigest()))

    base = txt
    # --- 探针 b：强制 spOK=false ---
    pb = base
    if PROBE_SPOK_OLD in pb:
        pb = pb.replace(PROBE_SPOK_OLD, PROBE_SPOK)
        print('[probe-b] 重新注入 spOK=false')
    elif 'spOK = false;' in pb:
        print('[probe-b] 已含 spOK=false')
    else:
        print('RESULT: probe-b 注入失败')
        return 1
    o = rw(os.path.join(PKGS, 'v2281b-probe-nospok', 'op_kernel', 'radius.cpp'), pb)
    print('probe-b kernel %d B md5 %s' % (len(o), hashlib.md5(o).hexdigest()))

    # --- 探针 c：+96 停用 + 全接 256 ---
    pc = pb.replace('if (spCal && (!a.ignSame) && (nhx > 96) && (nhx <= 256) &&',
                    'if (spCal && (!a.ignSame) && (nhx > 0) && (nhx <= 256) &&   // [v2281c PROBE] 1..96 也走 256-lane', 1)
    pc = pc.replace('if (spCal && (!a.ignSame) && (nhx > 96) && (nhx <= 256) &&',
                    'if (spCal && (!a.ignSame) && (nhx > 0) && (nhx <= 256) &&   // [v2281c PROBE]', 1)
    pc = pc.replace('if (qsArm && (nhx > 0) && (nhx <= 96)) {',
                    'if (qsArm && (nhx > 0) && (nhx <= 0)) {   // [v2281c PROBE] 96-lane 分支停用', 1)
    o = rw(os.path.join(PKGS, 'v2281c-probe-all256', 'op_kernel', 'radius.cpp'), pc)
    print('probe-c kernel %d B md5 %s' % (len(o), hashlib.md5(o).hexdigest()))
    print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
