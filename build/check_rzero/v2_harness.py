# -*- coding: utf-8 -*-
"""V2 修复生效：真编译入口 + **host 侧 r2 原文注入**。

为什么需要这个脚本（而不是只跑 tools/radius_hostsim.py / build/covermatrix/run_matrix.py）：
    这两条入口都**只抽 kernel 的 [CORE-BEGIN]..[CORE-END]**，host 侧的 r2 一行硬写在
    驱动里（`radius_hostsim.py:337`、`contract_oracle.py:485`、`radius_ref.py:250` 全是
    `a.r2 = (c.r > 0) ? (c.r * c.r) : 0`）⇒ **op_host/radius.cpp 改了什么它们都看不见**。
    所以这里把两条都"绕"过去，用的是它们自己的机制：
      * kernel  = 真源文件里 [CORE-BEGIN]..[CORE-END] 的原文（radius_hostsim.extract_core，
                  与 --kernel 完全同一条路）；
      * host r2 = 从包内 op_host/radius.cpp **原文抽出来的那几行**（不是重打的一遍）：
                  `tiling->r2 = <expr>;` 改写成 `return <expr>;` 塞进 `host_r2(float r)`，
                  并断言这段文字在源文件里逐字节存在；
      * 驱动    = radius_hostsim 的 DRIVER 原文，**只替换 r2 那一行**为 `a.r2 = host_r2(c.r);`，
                  其余（seg/ignSame/区间划分/哨兵）全部原样；
      * 参考    = (1) 同 exe 内的 ref_run（工具链自带的独立参考，入口判据是 `c.r > 0`）；
                  (2) build/check_rzero/v2_ref.py（题面字面实现，r*r 用 double）。
      * 编译    = g++ -O1 -std=c++17 -DRADIUS_IOMODE，与 hostsim 的 IO 入口同一套开关。
    唯一与线上不同的是"gert 那 12 行 tiling 只能等价转写"——这是全仓所有本地工具的
    共同限制（contract_oracle.py:38 自己写着），本脚本把"转写"降到极限：只有 r2 这几行，
    而且是从源文件里抽出来的原文。

只写 build/check_rzero/ 下的文件。
"""
import importlib.util
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TOOLS = os.path.join(ROOT, 'tools')
CASES = os.path.join(HERE, 'V2_cases')
WORK = os.path.join(HERE, 'work')

P216 = os.path.join(ROOT, 'ops', 'radius', 'v216-rzero')
P115 = os.path.join(ROOT, 'ops', 'radius', 'v115-suffixlocal')

R2_LINE_HS = ('        a.r2 = G_SEG ? ((c.r > 0.0f) ? (c.r * c.r) : 0.0f) : (c.r * c.r);')


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def host_r2_body(host_path):
    """从 op_host/radius.cpp 抽出 r2 那几行原文，改成 return 形式。"""
    src = open(host_path, 'r', encoding='utf-8').read()
    lines = src.split('\n')
    if '[v216-rzero]' in src:
        i0 = next(i for i, l in enumerate(lines) if '[v216-rzero]' in l)
        i1 = next(i for i, l in enumerate(lines) if l.strip() == 'tiling->r2 = r2f;')
        block = lines[i0:i1 + 1]
    else:
        i1 = next(i for i, l in enumerate(lines)
                  if l.strip().startswith('tiling->r2 ='))
        j0 = i1
        # 连上紧邻的 [v01-fix2] 两行注释（同一段）
        while j0 - 1 >= 0 and lines[j0 - 1].lstrip().startswith('//'):
            j0 -= 1
        block = lines[j0:i1 + 1]
    text = '\n'.join(block)
    assert text in src, '抽出来的 r2 段在源文件里找不到（逐字节断言失败）'
    # 只做一件事：赋值语句 -> return 语句（其余逐字节保留）
    out, done = [], False
    for l in block:
        s = l.strip()
        m = re.match(r'^tiling->r2\s*=\s*(.+);$', s)
        if m:
            indent = l[:len(l) - len(l.lstrip())]
            out.append(indent + 'return ' + m.group(1) + ';')
            done = True
        else:
            out.append(l)
    assert done, '没有找到 tiling->r2 赋值语句'
    return '\n'.join(out), len(block), i1 + 1


def build_exe(hs, pkg, tag):
    kernel = os.path.join(pkg, 'op_kernel', 'radius.cpp')
    host = os.path.join(pkg, 'op_host', 'radius.cpp')
    core = hs.extract_core(kernel)
    r2body, nlines, lineno = host_r2_body(host)
    driver = hs.DRIVER
    assert driver.count(R2_LINE_HS) == 1, 'hostsim DRIVER 里的 r2 行变了（工具被改过？）'
    driver = driver.replace(R2_LINE_HS, '        a.r2 = host_r2(c.r);')
    driver = (driver.replace('__G_SEG__', '1')
                    .replace('__G_POLICY__', '0')
                    .replace('__G_CAPR__', '456')
                    .replace('__SEG_ASSIGN__', ';'))
    head = driver[:driver.index('int main(')]
    io = hs.IO_MAIN
    load = io[:io.index('    int64_t bn = ')]
    tail = r'''
    // ---- 被测：kernel 核心 + 包内 host 的 r2 原文 ----
    std::vector<int64_t> want = ref_run(c);
    std::vector<int64_t> got1, got3;
    if (c.D == 3) {
        if (c.fp16) { run_kernel<3, true>(c, got1, 1); run_kernel<3, true>(c, got3, 3); }
        else        { run_kernel<3, false>(c, got1, 1); run_kernel<3, false>(c, got3, 3); }
    } else {
        if (c.fp16) { run_kernel<2, true>(c, got1, 1); run_kernel<2, true>(c, got3, 3); }
        else        { run_kernel<2, false>(c, got1, 1); run_kernel<2, false>(c, got3, 3); }
    }
    printf("CASE %s E=%lld\n", argv[1], (long long)c.M * c.K);
    printf("R2 %a\n", (double)((c.r > 0.0f) ? (c.r * c.r) : 0.0f));
    printf("HOSTR2 %a\n", (double)host_r2(c.r));
    printf("WANT");
    for (size_t t = 0; t < want.size(); ++t) printf(" %lld", (long long)want[t]);
    printf("\nGOT1");
    for (size_t t = 0; t < got1.size(); ++t) printf(" %lld", (long long)got1[t]);
    printf("\nGOT3");
    for (size_t t = 0; t < got3.size(); ++t) printf(" %lld", (long long)got3[t]);
    printf("\n");
    return (g_fail == 0) ? 0 : 1;
}
'''
    src = (hs.PRELUDE + '#include <string>\n' + hs.HELPER + hs.HALF_REF + core + '\n'
           + 'static float host_r2(float r) {\n' + r2body + '\n}\n'
           + head + load + tail)
    wd = os.path.join(WORK, tag)
    os.makedirs(wd, exist_ok=True)
    cpp = os.path.join(wd, 'h_rzero.cpp')
    exe = os.path.join(wd, 'h_rzero.exe')
    with open(cpp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-DRADIUS_IOMODE', '-o', exe, cpp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败 %s:\n%s' % (tag, (p.stderr or '')[:5000]))
        raise SystemExit(3)
    return exe, cpp, r2body, nlines, lineno


def run_case(exe, case):
    p = subprocess.run([exe, case], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    d = {}
    for ln in out.splitlines():
        if ln.startswith('R2 '):
            d['r2'] = ln[3:].strip()
        elif ln.startswith('HOSTR2 '):
            d['hostr2'] = ln[7:].strip()
        elif ln.startswith('WANT'):
            d['want'] = [int(v) for v in ln.split()[1:]]
        elif ln.startswith('GOT1'):
            d['got1'] = [int(v) for v in ln.split()[1:]]
        elif ln.startswith('GOT3'):
            d['got3'] = [int(v) for v in ln.split()[1:]]
    if 'want' not in d:
        d['err'] = out[-800:]
    d['rc'] = p.returncode
    return d


def main():
    hs = load_module('hs', os.path.join(TOOLS, 'radius_hostsim.py'))
    cases = sorted(f for f in os.listdir(CASES) if f.endswith('.txt'))
    report = []
    exes = {}
    for tag, pkg in (('v216-rzero', P216), ('v115-suffixlocal', P115)):
        exe, cpp, body, n, lineno = build_exe(hs, pkg, tag)
        exes[tag] = exe
        report.append('===== %s : op_host/radius.cpp L%d 起共 %d 行原文 -> host_r2() =====' % (tag, lineno - n + 1, n))
        for ln in body.split('\n'):
            report.append('    ' + ln)
        report.append('    cpp -> %s' % os.path.relpath(cpp, ROOT).replace('\\', '/'))
    report.append('')
    hdr = '%-26s %-10s %-10s | %-28s %-28s' % ('case', 'v216', 'v115', 'r2(v115符)', 'r2(v216 int)')
    results = {}
    for c in cases:
        results[c] = {}
        for tag in ('v216-rzero', 'v115-suffixlocal'):
            results[c][tag] = run_case(exes[tag], os.path.join(CASES, c))
        a, b = results[c]['v216-rzero'], results[c]['v115-suffixlocal']
        report.append('%s' % c)
        for tag in ('v216-rzero', 'v115-suffixlocal'):
            d = results[c][tag]
            report.append('   %-16s rc=%d r2_fp32=%s host_r2=%s' %
                          (tag, d.get('rc', -1), d.get('r2'), d.get('hostr2')))
            report.append('        want = %s' % d.get('want'))
            report.append('        got1 = %s' % d.get('got1'))
            report.append('        got3 = %s' % d.get('got3'))
            if 'err' in d:
                report.append('        ERR = %s' % d['err'].replace('\n', ' | '))
    txt = '\n'.join(report) + '\n'
    with open(os.path.join(HERE, 'V2_runlog.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print(txt)
    return 0


if __name__ == '__main__':
    sys.exit(main())
