# -*- coding: utf-8 -*-
"""把入口钩插到**函数体第一个语句之前**（按括号配平找签名结束的 `{`）。

第 1 版插在签名行之后 ⇒ 切断多行参数表；第 2 版插在签名行之前 ⇒ 把
`__aicore__ inline` 与 `void Fn(` 拆开（两版都级联出 "not declared in this scope"）。
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
P = os.path.join(ROOT, 'ops', 'radius', 'v2464-c3split', 'op_kernel', 'radius.cpp')

H = '#ifdef RADIUS_SPLIT_PROBE\n'
BE = '#endif\n'

# 体内插桩（行号相对**未插桩**的原文件）
INS = [
    (625, 'for (int64_t bq = qs0; bq < qs1; bq += VEC_QB) {', 'before',
     '        RadiusProbeHook(50, (int)(qs1 - qs0));   // [split] VecGateScan{Half} 入臂查询数\n'
     '        RadiusProbeHook(51, 1);                  // [split] 入臂次数\n'),
    (643, 'for (int64_t it = 0; it < nIter && remain > 0; ++it) {', 'after',
     '            RadiusProbeHook(49, 1);              // [split] 本核实际处理点块数\n'),
    (668, 'if (full[q]) { continue; }', 'after',
     '                RadiusProbeHook(48, 1);          // [split] 查询×块 单位\n'),
    (711, 'if (cnt[q] == kk) { full[q] = true; --remain; break; }', 'before',
     '                    { int _b = (int)it; if (_b > 15) { _b = 15; } RadiusProbeHook(16 + _b, 1); }\n'),
    (824, 'const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);', 'after',
     '    RadiusProbeHook(34, (int)(qs1 - qs0));   // [split] GridScan 入臂查询数\n'
     '    RadiusProbeHook(35, 1);                  // [split] 入臂次数\n'),
    (961, 'for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {', 'after',
     '            RadiusProbeHook(36, 1);          // [split] qbase 段数（QM=512）\n'),
    (1006, 'for (int64_t nbase = lo; nbase < hi && remain > 0; nbase += NB) {', 'after',
     '            RadiusProbeHook(32, 1);          // [split] 本核实际处理（点块×rot）数\n'),
    (1088, 'if (qfl.GetValue((uint32_t)q) != 0u) { continue; }', 'after',
     '                RadiusProbeHook(60, 1);      // [split] 查询×块 单位\n'),
    (1181, 'if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }', 'before',
     '                { int _b = (int)(nbase / NB); if (_b > 15) { _b = 15; } RadiusProbeHook(_b, 1); }\n'),
    (1187, '// [v940] rot 循环闭合', 'before',
     '        RadiusProbeHook(33, (int)remain);    // [split] 扫完 n 仍未满的查询数\n'),
]

# 入口钩：按 (行号, 片段, id) —— 插入点由括号配平自动求出（函数体第一个语句之前）
ARMS = [
    (452,  'void RadiusVecGateScan', 53),
    (587,  'void RadiusVecGateScanHalf', 50),
    (819,  'bool RadiusGridScan', 34),
    (1264, 'bool RadiusTile4Scan', 52),
    (2178, 'bool RadiusQueryCells', 54),
    (2258, 'bool RadiusRunSegVecF32', 58),
    (2302, 'bool RadiusSmallDirect', 56),
    (2922, 'bool RadiusRunSegVec(', 57),
    (2949, 'bool RadiusUbDirect', 55),
    (4198, 'bool RadiusGlobalCSR(', 59),
]


def body_start(L, idx):
    """从签名行 idx（0-based）向后找签名结束的 `{`，返回插入行号（0-based，插在其后）。"""
    depth = 0
    for j in range(idx, min(idx + 12, len(L))):
        line = L[j]
        for ch in line:
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
        if depth == 0 and '{' in line:
            return j + 1
    raise SystemExit('无法确定函数体起点: %r' % L[idx][:80])


def main():
    src = io.open(P, encoding='utf-8').read()
    assert '\r' not in src, 'CRLF'
    L = src.split('\n')
    todo = []
    for ln, frag, where, text in INS:
        assert frag in L[ln - 1], 'line %d mismatch: %r' % (ln, L[ln - 1][:90])
        i = ln if where == 'after' else ln - 1
        todo.append((i, H + text + BE))
    for ln, frag, hid in ARMS:
        assert frag in L[ln - 1], 'arm line %d mismatch: %r' % (ln, L[ln - 1][:90])
        i = body_start(L, ln - 1)
        todo.append((i, H + '    RadiusProbeHook(%d, 1);   // [split] 入臂\n' % hid + BE))
    todo.sort(key=lambda t: -t[0])
    for i, text in todo:
        L.insert(i, text.rstrip('\n'))
    io.open(P, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
    print('inserted %d sites; lines %d -> %d' % (len(todo), len(src.split('\n')), len(L)))


if __name__ == '__main__':
    main()
