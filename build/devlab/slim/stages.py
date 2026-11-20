# -*- coding: utf-8 -*-
"""逐刀 .text 归属（与 sec_census 同口径：`-ffunction-sections` + `size -A` 段长求和）。

口径：integration 快照 = mk379.py 里 `snap()` 存下的**累计**内核原文；
  每个快照按「整份 radius.cpp」装配（STUB + tiling 头 + 原文 + Process 驱动），g++ -O2 编一次。
  基线不是快照 0，而是 `ops/radius/v373-ntab/op_kernel/radius.cpp` 原文（快照 0 已在第一刀之后）。

注意：几个中间快照**编不过**（④ 删了 `RadiusVecGateScan` 定义、⑥ 才删调用点 ⇒ ③④ 之间的状态
  在 C++ 里非法；同理 ⑦ 删了 `spin` 字段而快照仍引用它）。这些格子用「跨过它们的累计差」代替，
  并在表里标 `(合并)`。

用法： python -B build/devlab/slim/stages.py
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
import census as C        # noqa: E402
import full_census as F   # noqa: E402
import sec_census as S    # noqa: E402

ST = os.path.join(HERE, '_stages')
TH = os.path.join(HERE, '_stages_tiling.h')

# 快照标签 -> 该快照**已包含**的刀（mk379.py 的注释编号 ①..⑦）
CUTS = {
    '00_base_v373': '① (仅 v325 臂身)',
    '01_cut_v325_arm': '①+② v325 倒置扫描臂 + 调用点',
    '02_drop_NRC_GM_PLANE': '③ `#if NRC_GM_PLANE`',
    '03_cut_vecgate_arms': '④ VecGate 两臂身（此态编不过）',
    '04_drop_dead_grid_consts': '⑤ 死常量（此态编不过）',
    '05_merge_call_sites': '⑥ 调用点归一',
    '06_cut_spin': '⑦ spin 计时尺',
}


def asm(src_text, lab, tag):
    core = re.sub(r'^\s*#\s*include\s+[<"][^>"]*[>"]\s*$', '', src_text, flags=re.M)
    th = io.open(TH, encoding='utf-8').read()
    th = re.sub(r'^\s*#\s*(include|pragma)[^\n]*\n', '', th, flags=re.M)
    parts = ['// stage :: %s' % lab] + C.HEAD + [F.STUB, th, core, F.DRV, '']
    tu = os.path.join(C.OUT, tag + '.cpp')
    os.makedirs(C.OUT, exist_ok=True)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    return tu, len(src_text.encode('utf-8'))


def measure(src_text, lab, tag):
    tu, cl = asm(src_text, lab, tag)
    obj, p = S.compile_fs(tu, tag)
    if p.returncode != 0:
        return None, cl, (p.stderr or '')
    return sum(s for s, n in S.sections(obj)), cl, ''


def main():
    base = io.open(os.path.join(ROOT, 'ops', 'radius', 'v373-ntab', 'op_kernel',
                                'radius.cpp'), encoding='utf-8', errors='replace').read()
    rows = [('v373-ntab (基线)', ) + measure(base, 'base', 'st_base')[:2]]
    for fn in sorted(os.listdir(ST)):
        if not fn.endswith('.cpp'):
            continue
        lab = fn[:-4]
        txt = io.open(os.path.join(ST, fn), encoding='utf-8').read()
        ts, cl, err = measure(txt, lab, 'st_' + lab)
        if ts is None:
            print('   (编不过，跳过) %-26s %s' % (lab, err.split('\n')[0][:110]))
            rows.append((lab + ' [FAIL]', None, cl))
            continue
        rows.append((lab, ts, cl))
    print('')
    prev = None
    for lab, ts, cl in rows:
        d = ''
        if ts is not None and prev is not None:
            d = '%+7d' % (ts - prev)
        elif ts is not None:
            prev = ts
            d = '      -'
        print('%-42s src=%6d  .text=%s %s'
              % (lab + '  ' + CUTS.get(lab.split(' [')[0], ''),
                 cl, ('%6d' % ts) if ts is not None else '   ----', d))
        if ts is not None:
            prev = ts


main()
