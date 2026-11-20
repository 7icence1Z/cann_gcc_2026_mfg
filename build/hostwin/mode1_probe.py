#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""[v170-hostwin] 策略证明探针（不在上传集里，纯本地证据）。

要证三件事：
  P1. v170 kernel 的**代码**（去掉注释后）里不再出现 `a.seg` —— 窗决策真的搬走了；
      而 v115 里还在。⇒ "决策已从批循环内提升出去"是结构事实，不是注释宣称。
  P2. `winMode` 真的被读、且真的改变行为：把 CORE 里的默认值从 0 改成 1
      （**只改本地探针副本，不动包**），在"bx>1 且 by>bx"的分歧域上输出必须变。
  P3. 在"无分歧域"（bx<=1 或 by<=bx）上，mode 0 与 mode 1 必须逐字节相同
      ⇒ 默认值 0 与"等价语义"的绑定不是巧合。
  P4. mode 1 的窗口位置与手算预期逐位一致（证明改的是"窗"，不是别的）。
"""
import json
import os
import shutil
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PROBE = os.path.join(HERE, 'probe')
BIN = os.path.join(HERE, 'bin')
GEN = os.path.join(HERE, 'gen')
OUTS = os.path.join(HERE, 'outs')
K_V170 = os.path.join(ROOT, 'ops/radius/v170-hostwin/op_kernel/radius.cpp')
K_V115 = os.path.join(ROOT, 'ops/radius/v115-suffixlocal/op_kernel/radius.cpp')
ENV = dict(os.environ, RADIUS_SEG='1', RADIUS_BXMODE='1', RADIUS_POLICY='suffixlocal')


def strip_comments(text):
    out = []
    for line in text.splitlines():
        i = line.find('//')
        out.append(line if i < 0 else line[:i])
    return '\n'.join(out)


def compile_exe(kernel, tag, case_path):
    smoke = os.path.join(HERE, 'smoke_%s.txt' % tag)
    p = subprocess.run([sys.executable, 'tools/radius_hostsim.py', '--kernel', kernel,
                        '--io-case', case_path, '--io-out', smoke, '--io-bn', '1', '--keep'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=ENV)
    if p.returncode != 0:
        raise SystemExit('[%s] 编译失败\n%s\n%s' % (tag, p.stdout[-2000:], p.stderr[-2000:]))
    exe = os.path.join(ROOT, 'build', 'radius_io.exe')
    src = os.path.join(ROOT, 'build', 'radius_io.cpp')
    dst = os.path.join(BIN, tag + '.exe')
    shutil.copy(exe, dst)
    shutil.copy(src, os.path.join(GEN, tag + '.cpp'))
    for f in (exe, src):
        try:
            os.remove(f)
        except OSError:
            pass
    return dst


def write_case(path, N, M, D, K, ign, fp16, r, px, py, xa, ya):
    dtype = 'f16' if fp16 else 'f32'
    np_dt = np.float16 if fp16 else np.float32
    lines = [
        '%d %d %d %d %d %s' % (N, M, D, K, ign, dtype),
        float(np.float32(r)).hex(),
        '%d %d' % (len(px) - 1, len(py) - 1),
        ' '.join(str(v) for v in px),
        ' '.join(str(v) for v in py),
        np.asarray(xa, dtype=np_dt).tobytes().hex(),
        np.asarray(ya, dtype=np_dt).tobytes().hex(),
    ]
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def run(exe, case_path, out_path, bn='1'):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, bn], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('跑用例失败 rc=%d %s' % (p.returncode, p.stderr[-500:]))
    with open(out_path, 'r', encoding='utf-8') as f:
        toks = f.read().split()
    e = int(toks[0])
    return e, [int(v) for v in toks[1:1 + e]], [int(v) for v in toks[1 + e:1 + 2 * e]]


def main():
    for d in (PROBE, BIN, GEN, OUTS):
        os.makedirs(d, exist_ok=True)
    ok = True

    # ---------- P1：去掉注释后，v170 的代码里没有 a.seg ----------
    with open(K_V170, 'r', encoding='utf-8') as f:
        src170 = f.read()
    with open(K_V115, 'r', encoding='utf-8') as f:
        src115 = f.read()
    n115 = strip_comments(src115).count('a.seg')
    n170 = strip_comments(src170).count('a.seg')
    print('[P1] 去注释后 `a.seg` 出现次数：v115=%d  v170=%d' % (n115, n170))
    print('     结论：%s' % ('OK —— v170 的窗决策已不在代码路径上（只在结构体里为了让 sim DRIVER 编译通过）'
                            if n170 == 0 and n115 > 0 else 'FAIL'))

    # ---------- 造 P2/P4 的分歧域用例：bx=2, by=5, r 极大, K=3, ign=0 ----------
    rng = np.random.RandomState(7)
    N, M, D, K = 20, 20, 2, 3
    px = [0, 10, 20]
    py = [0, 4, 8, 12, 16, 20]
    xa = rng.uniform(-1, 1, size=(N, D))
    ya = rng.uniform(-1, 1, size=(M, D))
    case_div = os.path.join(PROBE, 'case_div.txt')
    write_case(case_div, N, M, D, K, 0, False, 1e30, px, py, xa, ya)

    # ---------- 造无分歧域用例：bx=3, by=3 ----------
    N2, M2 = 15, 12
    px2 = [0, 5, 10, 15]
    py2 = [0, 4, 8, 12]
    xa2 = rng.uniform(-1, 1, size=(N2, D))
    ya2 = rng.uniform(-1, 1, size=(M2, D))
    case_same = os.path.join(PROBE, 'case_same.txt')
    write_case(case_same, N2, M2, D, K, 0, False, 1e30, px2, py2, xa2, ya2)

    # ---------- 编三个 exe：v170(mode0)、v170-探针(mode1)、v115 ----------
    probe_src = os.path.join(PROBE, 'win1_kernel.cpp')
    marker = 'uint32_t winMode = 0;'
    if marker not in src170:
        raise SystemExit('探针找不到锚点 %r —— 包里的默认值写法变了' % marker)
    with open(probe_src, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src170.replace(marker, 'uint32_t winMode = 1u;'))
    exe0 = compile_exe(K_V170, 'probe_mode0', case_div)
    exe1 = compile_exe(probe_src, 'probe_mode1', case_div)
    exeV = compile_exe(K_V115, 'probe_v115', case_div)

    # ---------- P2：分歧域上 mode0 与 mode1 必须不同 ----------
    _, q0, j0 = run(exe0, case_div, os.path.join(OUTS, 'probe_div_mode0.out'))
    _, q1, j1 = run(exe1, case_div, os.path.join(OUTS, 'probe_div_mode1.out'))
    _, qv, jv = run(exeV, case_div, os.path.join(OUTS, 'probe_div_v115.out'))
    diff_slots = [s for s in range(len(j0)) if j0[s] != j1[s]]
    print('[P2] 分歧域（bx=2,by=5,M=20,K=3）mode0 vs mode1 不同槽位 %d 个' % len(diff_slots))
    print('     mode0 影响槽位样例：', [(s, q0[s], j0[s]) for s in diff_slots[:6]])
    print('     mode1 影响槽位样例：', [(s, q1[s], j1[s]) for s in diff_slots[:6]])
    same_as_v115 = (q0 == qv and j0 == jv)
    print('     mode0 与 v115 逐位相同：%s' % same_as_v115)
    p2 = len(diff_slots) > 0 and same_as_v115
    print('     结论：%s' % ('OK —— winMode 被读，且默认 0 = v115 语义'
                            if p2 else 'FAIL'))
    ok = ok and p2

    # ---------- P4：mode1 的窗位置与手算预期一致 ----------
    # 每条查询 b = i//4；mode1 ⇒ b<2 用 px[b]，b>=2 用 px[1]=10，窗右端 n=20，K=3、r 极大
    # ⇒ 命中就是窗内前 3 个点，row1 = start, start+1, start+2；row0 = i
    bad = []
    for i in range(M):
        b = i // 4
        start = px[b] if b < len(px) - 1 else px[-2]
        exp = [start, start + 1, start + 2]
        got = j1[i * K:(i + 1) * K]
        if got != exp or q1[i * K:(i + 1) * K] != [i] * K:
            bad.append((i, b, exp, got))
    print('[P4] mode1 手算预期比对：%d/%d 条查询逐位一致' % (M - len(bad), M))
    for t in bad[:4]:
        print('     反例 i=%d b=%d 预期 %s 实际 %s' % t)
    ok = ok and not bad
    print('     结论：%s' % ('OK —— mode 1 只把"无主批"的窗起点改到 px[bx-1]'
                            if not bad else 'FAIL'))

    # ---------- P3：无分歧域上 mode0 与 mode1 逐字节相同 ----------
    o0 = os.path.join(OUTS, 'probe_same_mode0.out')
    o1 = os.path.join(OUTS, 'probe_same_mode1.out')
    run(exe0, case_same, o0)
    run(exe1, case_same, o1)
    with open(o0, 'rb') as f:
        b0 = f.read()
    with open(o1, 'rb') as f:
        b1 = f.read()
    print('[P3] 无分歧域（bx=3,by=3）mode0 vs mode1 逐字节相同：%s' % (b0 == b1))
    ok = ok and (b0 == b1)
    print('     结论：%s' % ('OK —— 两策略仅在 by>bx 时有分歧，与 host 判据一致'
                            if b0 == b1 else 'FAIL'))

    with open(os.path.join(HERE, 'probe_result.json'), 'w', encoding='utf-8') as f:
        json.dump({'p1_seg_refs': [n115, n170],
                   'p2_diff_slots': len(diff_slots),
                   'p3_identical': b0 == b1,
                   'p4_bad': len(bad),
                   'all_ok': ok}, f, ensure_ascii=False, indent=1)
    print('\n总体：%s' % ('PROBE PASS' if ok else 'PROBE FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
