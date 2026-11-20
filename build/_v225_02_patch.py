# -*- coding: utf-8 -*-
"""v225-wraplt 第 2 步：把 op_kernel/radius.cpp 里**所有**半径判据 `<= r2` 改成严格 `< r2`。

唯一变量 = 半径判据的边界带。r2 算法、r<=0 门控、环绕顺序、剔除、row0/row1、
预填 (-1,-1)、seg 门控一律不动（脚本末尾用"行级差异集合"证明只有这 6 行变了）。

产出：build/_v225_02_patch.log（LF-only）。
"""
import difflib
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K = os.path.join(ROOT, 'ops', 'radius', 'v225-wraplt', 'op_kernel', 'radius.cpp')
LOG = os.path.join(ROOT, 'build', '_v225_02_patch.log')
OUT = []

# (1-based 行号, 改前整行, 改后整行)
PATCH = [
    (8,
     '//   C3 命中条件 `d2 <= r*r`；r <= 0 时按题面无命中（整段 -1）',
     '//   C3 [v225] 命中条件 `d2 < r*r`（严格小于；v218 是 `<=`，本包唯一变量）；r <= 0 时按题面无命中（整段 -1）'),
    (141, '            if (q0 <= r2) {', '            if (q0 < r2) {'),
    (149, '            if (q1 <= r2) {', '            if (q1 < r2) {'),
    (157, '            if (q2 <= r2) {', '            if (q2 < r2) {'),
    (165, '            if (q3 <= r2) {', '            if (q3 < r2) {'),
    (176, '            if (d2 <= r2) {', '            if (d2 < r2) {'),
]


def say(s=''):
    print(s)
    OUT.append(s)


def md5b(data):
    return hashlib.md5(data).hexdigest().upper()


def main():
    say('== v225-wraplt / 02 patch：`<= r2` -> `< r2`（仅半径判据）==')
    raw = open(K, 'rb').read()
    assert b'\r\n' not in raw, '源文件含 CRLF'
    text = raw.decode('utf-8')
    lines = text.split('\n')
    say('改前：%d 行 / %d B / md5=%s' % (len(lines) - 1, len(raw), md5b(raw)))
    base_lines = open(BASE, 'rb').read().decode('utf-8').split('\n')
    assert lines == base_lines, 'v225 的 kernel 与 v218 还不一样？复制步骤有问题'
    say('')

    # ---- 改前普查：把每一处与半径判据有关的比较点都列出来
    say('[普查] 含 r2 的行（改前）：')
    for no, ln in enumerate(lines, 1):
        if 'r2' in ln:
            say('  L%-4d %s' % (no, ln))
    say('')
    say('[普查] 含 `<=` 的行（改前，共 %d 处；只有 5 处是半径判据）：'
        % sum(1 for ln in lines if '<=' in ln))
    for no, ln in enumerate(lines, 1):
        if '<=' in ln:
            say('  L%-4d %s' % (no, ln))
    say('')

    # ---- 逐行替换（先断言"改前原文逐字命中"）
    for no, old, new in PATCH:
        idx = no - 1
        assert lines[idx] == old, 'L%d 原文不符：%r' % (no, lines[idx])
        lines[idx] = new
        say('  L%-4d - %s' % (no, old))
        say('        + %s' % new)
    say('')

    new_text = '\n'.join(lines)
    with io.open(K, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new_text)
    raw2 = open(K, 'rb').read()
    assert b'\r\n' not in raw2, '写出后含 CRLF'
    say('改后：%d B / md5=%s（行数不变：%d）'
        % (len(raw2), md5b(raw2), len(raw2.decode('utf-8').split('\n')) - 1))
    say('')

    # ---- 后置断言
    nt = raw2.decode('utf-8')
    n_le = nt.count('<= r2')
    n_lt = nt.count('< r2')
    n_gate = nt.count('r2 > 0.0f')
    say('[断言] 剩余 `<= r2` 处数 = %d（必须 0）' % n_le)
    assert n_le == 0
    say('[断言] `< r2` 处数 = %d（必须 5：4 路展开 + 尾循环）' % n_lt)
    assert n_lt == 5
    say('[断言] r<=0 门控 `r2 > 0.0f` 处数 = %d（必须 1，未动）' % n_gate)
    assert n_gate == 1
    # 不允许出现 eps / 近似写法
    for bad in ('eps', '1e-', 'epsilon', 'nextafter'):
        assert bad not in nt, '出现了近似写法：%s' % bad
    say('[断言] 无 eps / nextafter / 1e- 近似写法')
    # r2 的定义/赋值链未动
    assert 'args_.r2 = td.r2;' in nt
    assert 'a.r2, a.k, a.ignSame' in nt
    say('[断言] r2 算法与传参链未动（td.r2 -> args_.r2 -> a.r2 -> 比较点）')
    say('')

    # ---- 行级差异集合：必须恰好是这 6 行
    diff = [d for d in difflib.unified_diff(base_lines, lines, lineterm='', n=0)]
    changed = []
    for d in difflib.ndiff(base_lines, lines):
        pass
    sm = difflib.SequenceMatcher(None, base_lines, lines)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != 'equal':
            changed.append((tag, i1 + 1, i2, j1 + 1, j2))
    say('[断言] 与 v218 的非 equal 块（1-based 起始行）：')
    for tag, i1, i2, j1, j2 in changed:
        say('  %-8s base L%d..%d  ->  new L%d..%d' % (tag, i1, i2, j1, j2))
    expect = sorted(p[0] for p in PATCH)
    got = []
    for tag, i1, i2, j1, j2 in changed:
        got.extend(range(i1, i2 + 1))
    assert sorted(got) == expect, '改动行集合不符：%s vs %s' % (sorted(got), expect)
    say('[断言] 改动行集合 == %s（恰好 6 行，全部是半径判据/其契约注释）' % expect)
    say('')
    say('RESULT: PATCH OK（5 处半径判据 + 1 行契约注释；行数不变）')
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(OUT) + '\n')
    print('\n[log] %s' % os.path.relpath(LOG, ROOT))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
