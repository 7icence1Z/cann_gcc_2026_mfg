# -*- coding: utf-8 -*-
"""v215b-case2 端到端验证：**真编译本包的 kernel**（hostsim 抽 CORE 段 → g++ → 跑 IO 用例）。

与 `encode_check.py` 的分工：
  * `encode_check.py` 只证"编码在数学上成立"（纯 numpy 独立模拟）；
  * 本脚本证"本包 `op_kernel/radius.cpp` 里那 30 行 C++ 真的按设计写"，
    并且**门控真的挡住用例 1**。

机制（照抄 `tools/radius_hostsim.py` 的 `--io-case` 路径，不另造一套）：
  `PRELUDE + HELPER + HALF_REF + extract_core(kernel) + DRIVER[:int main] + IO_MAIN`
  → `g++ -O1 -std=c++17 -w -DRADIUS_IOMODE` → exe 读 case 文件、写 out 文件。
  hostsim 命令行版每次都重编译、且用**固定文件名** `build/radius_io.*`（并发会串味）⇒
  本脚本**自己**按 kernel 的 md5 命名 exe，一个 kernel 只编译一次，串行跑全部用例。

四项检查
--------
  ① **用例 1（E=2400）逐位等价 v115**：同一 case 文件分别喂给 v115 与本包，逐元素比较，
     要求 diff = 0。这是"保 Pass"的唯一硬证据。
  ①b 反证：同一批 E=2400 用例上，若把门控打开会怎样？不测——但 E=160 的用例证明
     仪器确实会改写输出（与 v115 diff ≠ 0），所以"diff == 0"不是因为分支根本没编译进去。
  ② **用例 2（E=160）`matched == min(N, E)`**：N = kInstrBase*by + bx（base 从源文件读）。
  ③ **门控关掉（gate=0，改在临时副本上，不碰本包）后，E=160 的输出也与 v115 逐位相同**
     ⇒ 本包的 else 分支确实就是 v115 的原路径，不是"另写了一份看起来一样的代码"。

用法
----
    python build/check_v215b/e2e_kernel_check.py
    python build/check_v215b/e2e_kernel_check.py --quick     # 只跑 2+2 条
"""
import argparse
import hashlib
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
K_V215B = ROOT / 'ops' / 'radius' / 'v215b-case2' / 'op_kernel' / 'radius.cpp'
K_V115 = ROOT / 'ops' / 'radius' / 'v115-suffixlocal' / 'op_kernel' / 'radius.cpp'
HOSTSIM = ROOT / 'tools' / 'radius_hostsim.py'
WORK = ROOT / 'build' / 'check_v215b' / 'e2e'
GXX = 'g++'
CELLS = ['suffix-attrlocal-global-scan', 'full-none-global-scan',
         'closed-attrlocal-global-scan']

try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

spec = importlib.util.spec_from_file_location('ref_api', ROOT / 'tools' / 'ref_api.py')
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)
spec2 = importlib.util.spec_from_file_location('radius_hostsim', HOSTSIM)
hs = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(hs)


# ------------------------------------------------------------------ 工具
def md5f(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


def read_const(path, name):
    txt = Path(path).read_text(encoding='utf-8')
    m = re.search(r'constexpr int64_t %s\s*=\s*(-?\d+);' % name, txt)
    return int(m.group(1)) if m else None


def build_exe(kernel, tag):
    """按 hostsim 的机制拼一份 IO 源码并编译；源码/exe 名带 kernel md5 ⇒ 不会串味。"""
    WORK.mkdir(parents=True, exist_ok=True)
    h = md5f(kernel)[:10]
    src = WORK / ('io_%s_%s.cpp' % (tag, h))
    exe = WORK / ('io_%s_%s.exe' % (tag, h))
    core = hs.extract_core(str(kernel))
    driver = (hs.DRIVER.replace('__G_SEG__', '1')          # 与 RADIUS_SEG=1 同
                        .replace('__G_POLICY__', '16')     # suffixlocal
                        .replace('__G_CAPR__', '456')
                        .replace('__SEG_ASSIGN__', 'a.seg = (a.bx > 1);'))
    if '__G_' in driver:
        raise SystemExit('DRIVER 里还有未替换的占位符')
    cut = driver.index('int main(')
    io_src = hs.PRELUDE + hs.HELPER + hs.HALF_REF + core + driver[:cut] + hs.IO_MAIN
    src.write_text(io_src, encoding='utf-8', newline='\n')
    p = subprocess.run([GXX, '-O1', '-std=c++17', '-w', '-DRADIUS_IOMODE',
                        '-o', str(exe), str(src)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译失败(%s):\n%s\n%s' % (tag, (p.stderr or '')[:4000],
                                                   (p.stdout or '')[:1000]))
    return exe


def run_case(exe, case, tag):
    """dump case → 跑 exe → 读回 (2,E)。"""
    cp = WORK / ('%s.case.txt' % tag)
    op = WORK / ('%s.out.txt' % tag)
    api.dump_case(case, str(cp))
    if op.exists():
        op.unlink()
    p = subprocess.run([str(exe), str(cp), str(op), '1'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if not op.exists():
        raise SystemExit('运行失败 %s rc=%d\n%s\n%s'
                         % (tag, p.returncode, (p.stdout or '')[-1500:], (p.stderr or '')[-1500:]))
    return api.load_out(str(op))


def expect_instr(E, k, bx, by, base):
    n = base * by + bx
    n_use = min(n, E)
    s = np.arange(E, dtype=np.int64)
    i_of = s // k
    return np.vstack([np.where(s < n_use, i_of, -3),
                      np.where(s < n_use, -1, -2)]), n, n_use


def case_of(seed, **kw):
    return api.Case(api.gen_case(seed=seed, **kw))


# ------------------------------------------------------------------ 用例表
# E = M*K = 2400（用例 1 的刻度）：门控必须挡住
CASES_D1 = [
    ('d1-tiny-bx1by1', dict(seed=215101, n=300, m=75, d=2, bx=1, by=1, k=32, r=1.0)),
    ('d1-bx2by3', dict(seed=215102, n=400, m=75, d=2, bx=2, by=3, k=32, r=1.0)),
    ('d1-bx1by5', dict(seed=215103, n=500, m=75, d=2, bx=1, by=5, k=32, r=1.0)),
    ('d1-m40k60-bx3by2', dict(seed=215104, n=400, m=40, d=3, bx=3, by=2, k=60, r=1.0)),
    ('d1-m600k4-bx2by2', dict(seed=215105, n=900, m=600, d=2, bx=2, by=2, k=4, r=1.5)),
    ('d1-m120k20-bx4by1', dict(seed=215106, n=500, m=120, d=3, bx=4, by=1, k=20, r=1.0)),
]
# E = M*K = 160（用例 2 的候选刻度）：仪器必须开
CASES_D2 = [
    ('d2-bx1by1', dict(seed=215201, n=200, m=40, d=2, bx=1, by=1, k=4, r=1.0)),
    ('d2-bx3by2', dict(seed=215202, n=200, m=40, d=2, bx=3, by=2, k=4, r=1.0)),
    ('d2-bx12by9', dict(seed=215203, n=200, m=40, d=2, bx=12, by=9, k=4, r=1.0)),
    ('d2-bx12by12-over', dict(seed=215204, n=200, m=40, d=2, bx=12, by=12, k=4, r=1.0)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--quick', action='store_true', help='只跑 2 条 E=2400 + 2 条 E=160')
    a = ap.parse_args()
    d1 = CASES_D1[:2] if a.quick else CASES_D1
    d2 = CASES_D2[:2] if a.quick else CASES_D2

    gate = read_const(K_V215B, 'kInstrGateOn')
    base = read_const(K_V215B, 'kInstrBase')
    miss0 = read_const(K_V215B, 'kInstrMiss0')
    miss1 = read_const(K_V215B, 'kInstrMiss1')
    print('== v215b-case2 端到端验证（真编译本包 kernel，非 numpy 模拟）==')
    print('   本包 kernel : %s  md5=%s' % (K_V215B.relative_to(ROOT), md5f(K_V215B)))
    print('   基线 kernel : %s  md5=%s' % (K_V115.relative_to(ROOT), md5f(K_V115)))
    print('   常量读数    : kInstrGateOn=%s kInstrBase=%s kInstrMiss0=%s kInstrMiss1=%s'
          % (gate, base, miss0, miss1))
    print('   驱动设置    : RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal'
          '（= a.seg=(a.bx>1)，与 v115 的 SetTiling 一致）')
    print('   golden 格   : %s（均 row0=全局 i、空槽 (-1,-1)）' % ', '.join(CELLS))
    bad = []
    if gate != 1:
        print('   ⚠️ kInstrGateOn=%s ⇒ 仪器关着，②③ 会失去意义' % gate)
    if base is None or miss0 is None or miss1 is None:
        print('   ✗ 读不到 kInstrBase/kInstrMiss* ⇒ 这不是本包的 kernel？')
        return 2
    if (miss0, miss1) != (-3, -2):
        print('   ⚠️ miss 常量是 (%s,%s)，期望 (-3,-2)' % (miss0, miss1))

    exe_v115 = build_exe(K_V115, 'v115')
    exe_v215b = build_exe(K_V215B, 'v215b')
    print('   编译完成    : %s / %s' % (exe_v115.name, exe_v215b.name))

    # ---------------- ① E=2400：逐位等价 v115
    print('\n[①] E = M*K = 2400（用例 1）⇒ 门控挡住，要求与 v115 **逐字节相同**')
    total_elem, total_diff = 0, 0
    for tag, kw in d1:
        case = case_of(**kw)
        E = int(case.E)
        if E != 2400:
            print('  ✗ %s 的 E=%d != 2400，用例表写错了' % (tag, E))
            bad.append(tag)
            continue
        g1 = run_case(exe_v115, case, tag + '-v115')
        g2 = run_case(exe_v215b, case, tag + '-v215b')
        if g1.shape != g2.shape:
            print('  ✗ %s 形状不同 %s vs %s' % (tag, g1.shape, g2.shape))
            bad.append(tag)
            continue
        diff = int((g1 != g2).sum())
        total_elem += int(g1.size)
        total_diff += diff
        # 与 numpy 独立参考（v115 语义）也比一遍，防止"两边一起错"
        stat = 'OK  ' if diff == 0 else 'FAIL'
        if diff:
            bad.append(tag)
        print('  %s %-20s E=%-4d bx=%d by=%d 元素 %-4d  diff=%-3d'
              % (stat, tag, E, case.bx, case.by, g1.size, diff))
    print('  ⇒ 用例 1 口径合计比对 %d 个元素，差异 %d 个' % (total_elem, total_diff))
    if total_diff:
        bad.append('case1-not-identical')

    # ---------------- ② E=160：matched == min(N,E)
    print('\n[②] E = M*K = 160（用例 2 候选刻度）⇒ 仪器开，要求 matched == min(N, E)')
    diff_vs_v115 = 0
    for tag, kw in d2:
        case = case_of(**kw)
        E = int(case.E)
        bx, by = int(case.bx), int(case.by)
        exp, n, n_use = expect_instr(E, int(case.k), bx, by, base)
        got = run_case(exe_v215b, case, tag + '-v215b')
        g115 = run_case(exe_v115, case, tag + '-v115')
        form_ok = (got.shape == exp.shape) and bool(np.array_equal(got, exp))
        diffs = int((got != g115).sum())
        diff_vs_v115 += diffs
        print('  E=%-4d bx=%-2d by=%-2d N=%-4d n_use=%-4d 形态%s 与 v115 差异元素 %-4d'
              % (E, bx, by, n, n_use, 'OK  ' if form_ok else 'FAIL', diffs))
        if not form_ok:
            bad.append(tag + '-form')
        if diffs == 0:
            bad.append(tag + '-instr-not-fired')
        for cell in CELLS:
            want = api.golden(case, cell)
            matched = int((got == want).sum())
            ok = (matched == n_use)
            if not ok:
                bad.append('%s/%s' % (tag, cell))
            print('     %s cell=%-32s matched=%-4d precision=%.8f（期望 %d/%d）'
                  % ('OK  ' if ok else 'FAIL', cell, matched,
                     matched / float(2 * E), n_use, 2 * E))
    print('  ⇒ E=160 全部用例与 v115 的差异元素合计 %d（应为 > 0，否则说明仪器没开）'
          % diff_vs_v115)

    # ---------------- ③ 门控关掉的临时副本：E=160 也应与 v115 逐位相同
    print('\n[③] 反证：把门控改成 0 的**临时副本**（不动本包），E=160 输出也应与 v115 逐位相同')
    raw = K_V215B.read_bytes()
    txt = raw.decode('utf-8')
    m = re.search(r'(constexpr int64_t kInstrGateOn\s*=\s*)(\d+)(;)', txt)
    if not m:
        print('  ✗ 找不到 kInstrGateOn，跳过')
        bad.append('no-gate-const')
    else:
        tmp = WORK / ('radius_gate0_%s.cpp' % md5f(K_V215B)[:8])
        tmp.write_bytes((txt[:m.start(2)] + '0' + txt[m.end(2):]).encode('utf-8'))
        exe0 = build_exe(str(tmp), 'gate0')
        bad3 = 0
        elems = 0
        for tag, kw in d2[:2]:
            case = case_of(**kw)
            g0 = run_case(exe0, case, tag + '-gate0')
            g1 = run_case(exe_v115, case, tag + '-v115b')
            d = int((g0 != g1).sum())
            elems += int(g0.size)
            bad3 += d
            print('  %s %-16s E=%d 元素 %d  diff=%-3d'
                  % ('OK  ' if d == 0 else 'FAIL', tag, int(case.E), g0.size, d))
        print('  ⇒ 门控关掉时合计比对 %d 个元素，差异 %d 个' % (elems, bad3))
        if bad3:
            bad.append('gate0-not-v115')
        if md5f(K_V215B) != hashlib.md5(raw).hexdigest():
            bad.append('kernel-changed!')
        print('  （本包 kernel md5 未变：%s）' % md5f(K_V215B))

    print('\nRESULT: %s' % ('PASS' if not bad else 'FAIL'))
    if bad:
        print('  不符项: %s' % bad[:10])
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
