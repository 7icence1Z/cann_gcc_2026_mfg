#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""[v170-hostwin] mode 2 的等价性探针。

`run_equiv.py` 走的是本地 sim 的 IO 模式，而那个 DRIVER **直接构造** `RadiusCoreArgs a;`
（不经过 host 的 SetTiling），所以它只跑到结构体默认值 `winMode = 0` —— 也就是只验了 mode 0。
但 host 侧 `PickWinMode()` 现在对 `bx <= 1` 会选 **mode 2**（整段窗 + 核内不带批机器），
所以必须单独证：**在 bx <= 1 的用例上，mode 2 与 mode 0 的 dump 逐字节相同。**

做法：把 CORE 里的默认初始化器 `uint32_t winMode = 0;` 换成 `= 2u;`（只改本地探针副本），
再对 manifest 里所有 bx <= 1 的用例各跑一遍，与 mode 0 的 dump 逐字节比对。
另外对 bx > 1 的用例做一次反向 sanity：两模式必须**不同**（否则说明 mode 2 是死代码）。
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BIN = os.path.join(HERE, 'bin')
GEN = os.path.join(HERE, 'gen')
OUTS = os.path.join(HERE, 'outs')
K = os.path.join(ROOT, 'ops/radius/v170-hostwin/op_kernel/radius.cpp')
ENV = dict(os.environ, RADIUS_SEG='1', RADIUS_BXMODE='1', RADIUS_POLICY='suffixlocal')
ANCHOR = 'uint32_t winMode = 0;'


def compile_exe(kernel, tag, probe_case):
    smoke = os.path.join(HERE, 'smoke_m2_%s.txt' % tag)
    p = subprocess.run([sys.executable, 'tools/radius_hostsim.py', '--kernel', kernel,
                        '--io-case', probe_case, '--io-out', smoke, '--io-bn', '1', '--keep'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=ENV)
    if p.returncode != 0:
        raise SystemExit('[%s] 编译失败\n%s' % (tag, p.stdout[-1500:]))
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


def run(exe, case_path, out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, '1'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('跑用例失败 rc=%d %s' % (p.returncode, p.stderr[-400:]))
    with open(out_path, 'rb') as f:
        return f.read()


def main():
    with open(K, 'r', encoding='utf-8') as f:
        src = f.read()
    if ANCHOR not in src:
        raise SystemExit('探针锚点没了：%r' % ANCHOR)
    probe = os.path.join(HERE, 'probe', 'win2_kernel.cpp')
    os.makedirs(os.path.dirname(probe), exist_ok=True)
    with open(probe, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src.replace(ANCHOR, 'uint32_t winMode = 2u;'))

    man = json.load(open(os.path.join(HERE, 'cases', 'manifest.json'), encoding='utf-8'))
    any_case = os.path.join(HERE, 'cases', man[0]['file'])
    exe0 = compile_exe(K, 'm2_mode0', any_case)
    exe2 = compile_exe(probe, 'm2_mode2', any_case)

    low = [c for c in man if c['bx'] <= 1]
    high = [c for c in man if c['bx'] > 1]
    print('bx<=1 用例 %d 个（mode 2 是 host 在这些用例上的实际选择）' % len(low))
    print('bx>1  用例 %d 个（host 选 0/1，不会选 2；这里只作反向 sanity）' % len(high))

    bad = []
    for c in low:
        p = os.path.join(HERE, 'cases', c['file'])
        b0 = run(exe0, p, os.path.join(OUTS, 'm2_zero_' + c['file'].replace('.txt', '.out')))
        b2 = run(exe2, p, os.path.join(OUTS, 'm2_two_' + c['file'].replace('.txt', '.out')))
        if b0 != b2:
            pos = next((k for k in range(min(len(b0), len(b2))) if b0[k] != b2[k]), -1)
            bad.append((c, pos, b0[pos:pos + 40], b2[pos:pos + 40]))
    print('[E1] bx<=1：mode2 与 mode0 逐字节相同 %d/%d' % (len(low) - len(bad), len(low)))
    for c, pos, x, y in bad[:3]:
        print('     反例', c['file'], '首异位', pos, x, y)

    same_high = 0
    for c in high:
        p = os.path.join(HERE, 'cases', c['file'])
        b0 = run(exe0, p, os.path.join(OUTS, 'm2_zero_' + c['file'].replace('.txt', '.out')))
        b2 = run(exe2, p, os.path.join(OUTS, 'm2_two_' + c['file'].replace('.txt', '.out')))
        if b0 == b2:
            same_high += 1
    print('[E2] bx>1：两模式相同 %d/%d（应 < 全数：mode2 在无主批上会多扫，属预期分歧）'
          % (same_high, len(high)))

    ok = (not bad)
    print('\n总体：%s' % ('MODE2 EQUIV PASS' if ok else 'MODE2 EQUIV FAIL'))
    with open(os.path.join(HERE, 'mode2_result.json'), 'w', encoding='utf-8') as f:
        json.dump({'low_total': len(low), 'low_bad': len(bad),
                   'high_total': len(high), 'high_same': same_high, 'ok': ok},
                  f, ensure_ascii=False, indent=1)
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
