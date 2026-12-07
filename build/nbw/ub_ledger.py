# -*- coding: utf-8 -*-
r"""UB 预算账本：**直接执行**某个包里 `RadiusGridScan` 的真实偏移累加段（不手抄公式）。

做法：从 `op_kernel/radius.cpp` 里切出 `uint32_t cur = 0u;` 到 `const bool wOK = ...` 这一段，
把 C++ 算术翻成 Python（去注释、去 `u` 后缀、拆同一行的两条语句、跳过 `if`/`(void)`），
再用 (DD, FP16, NB, QM, NRC_GM_PLANE) 当真值 exec ⇒ **偏移与包里的逐字一致**。

用法：
    python -X utf8 -B build/nbw/ub_ledger.py <包名> [<包名> ...]
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BUDGET = 188 * 1024          # 包里那道闸口
PHYS = 192 * 1024            # 910B 每 AIV 物理 UB
NB_LIST = (512, 2048, 4096)
SHAPES = ((2, False), (2, True), (3, False), (3, True))

# C++ 三元 / 逻辑运算 -> Python（只列本段实际出现的形态；漏了就 assert）
TERNARY = [
    ('(uint32_t)', ''),
    ('(DD == 3 ? NB : 1)', '(NB if DD == 3 else 1)'),
    ('(DD == 3 ? QM : 1)', '(QM if DD == 3 else 1)'),
    ('(NRC_GM_PLANE ? 0 : (NB * 4))', '(0 if NRC_GM_PLANE else (NB * 4))'),
    ('(NRC_GM_PLANE ? 0 : (NB * DD * 4))', '(0 if NRC_GM_PLANE else (NB * DD * 4))'),
    ('((FP16 && !NRC_GM_PLANE) ? (NB * DD * 2) : 0)',
     '((NB * DD * 2) if (FP16 and not NRC_GM_PLANE) else 0)'),
]


def extract_block(pkg):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    src = io.open(p, encoding='utf-8', newline='').read().split('\n')
    # 锚点：先定位 RadiusGridScan 的 NB 声明，再找它**之后**的 `uint32_t cur` 与 `const bool wOK`
    #   （本文件里 `uint32_t cur = 0u;` 出现三次，前两次属于别的函数）
    anchor = None
    for i, ln in enumerate(src):
        if 'inline bool RadiusGridScan' in ln:
            anchor = i
            break
    assert anchor is not None, '找不到 RadiusGridScan：' + pkg
    i0 = i1 = None
    for i in range(anchor, len(src)):
        ln = src[i]
        if i0 is None and 'uint32_t cur = 0u;' in ln:
            i0 = i
        if i0 is not None and 'const bool wOK' in ln:
            i1 = i
            break
    assert i0 is not None and i1 is not None, '切不出偏移段：' + pkg
    return src[i0:i1 + 1], i0 + 1


def to_py(lines):
    out = []
    for ln in lines:
        code = ln.split('//')[0].strip()
        if not code or code.startswith('if ') or code.startswith('(void)'):
            continue
        for st in code.split(';'):
            st = st.strip()
            if not st:
                continue
            st = re.sub(r'^const\s+(uint32_t|int32_t|bool|int64_t)\s+', '', st)
            st = re.sub(r'^uint32_t\s+', '', st)
            st = re.sub(r'^enum\s*\{\s*(\w+)\s*=\s*(-?\d+)\s*\}$', r'\1 = \2', st)
            st = re.sub(r'(\d+)u\b', r'\1', st)
            if st.startswith('enum'):
                raise SystemExit('未消化的 enum: ' + st)
            if '=' not in st:
                raise SystemExit('未消化的语句: ' + st)
            # C++ -> Python 的定点翻译（只覆盖本段实际出现的形态；出现新形态就 assert 掉，不静默）
            st = st.replace(' / ', ' // ')   # C++ 整数除法 -> Python 地板除
            for a, b in TERNARY:
                st = st.replace(a, b)
            assert '?' not in st, '未消化的三元: ' + st
            assert '&&' not in st and '!' not in st, '未消化的逻辑运算: ' + st
            out.append(st)
    return out


def layout(pkg, DD, FP16, NB, py):
    env = {'DD': DD, 'FP16': FP16, 'NB': NB, 'QM': 512, 'NRC_GM_PLANE': 0}
    exec('\n'.join(py), env)
    return env


def main(pkgs):
    for pkg in pkgs:
        lines, ln0 = extract_block(pkg)
        py = to_py(lines)
        print('=' * 88)
        print('%s   偏移段自 L%d 起（%d 条语句，直接执行）' % (pkg, ln0, len(py)))
        print('%-14s %8s %8s %8s %8s %8s %6s %s'
              % ('shape', 'ubEnd', 'wEnd', 'peak', 'peak%', 'slack', 'wOK', 'WSLOT'))
        for DD, FP16 in SHAPES:
            for NB in NB_LIST:
                if DD == 2 and not FP16 and NB == 512:
                    tag = 'c6 档(512)'
                elif NB == 4096:
                    tag = 'ms 档(4096)'
                else:
                    tag = '默认(%d)' % NB
                e = layout(pkg, DD, FP16, NB, py)
                ub, we = e['ubEnd'], e['wEnd']
                peak = max(ub, we)
                wok = we <= BUDGET
                print('DD=%d %s NB=%-4d %9d %8d %8d %5.1f%% %8d %6s %6d  %s'
                      % (DD, 'fp16' if FP16 else 'fp32', NB, ub, we, peak,
                         100.0 * peak / BUDGET, BUDGET - peak, str(wok), e['WSLOT'], tag))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:] or ['v870-slim-mech', 'v900-nbw']))
