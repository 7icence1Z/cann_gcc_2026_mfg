# -*- coding: utf-8 -*-
# =====================================================================
# [fp16gate] `tt` 跨查询过滤器缺陷的**构造性证明**（不改 v327、不改本包）
#
# 背景：v327 早期版本（以及我第一次从 v327 复制时的快照）的 fp32 向量函数里，标量臂有一行
#     if (tt.GetValue((uint32_t)jj) <= 0.0f) { continue; }
# `tt` 是**每条查询**在向量臂里被整体覆盖的临时平面 ⇒ 退出向量臂后它只剩
# **最后一条未满查询**的指示向量。于是"用 tt 当逐点过滤器"对其它查询是错的：
#   · 若某点 jj 对查询 q 是命中、但对最后那条查询 q_last 的指示为 0 ⇒ 该命中被丢掉 ⇒ WA。
# lead 已在 v327 上打了 `[v327-fix2]`（把这行换成注释块）、本包同步同一份 fp32 段。
#
# 本脚本：把 `[v327-fix2]` 注释块**替换回那一行**，只编这一份 TU，重跑同一批 fp32 用例。
#   · 还原后与基线不同 ⇒ 缺陷归因唯一（就这一行）；
#   · 当前包（不含该行）与基线逐字节相同 ⇒ 该缺陷已不在本包里。
#
# 用法：python -B build/research/fp16gate/fp32_probe.py
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

GXX = r'C:\mingw64\bin\g++.exe'
BASE_PKG = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')
NEW_PKG = os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16', 'op_kernel', 'radius.cpp')
SHIM = os.path.join(HERE, 'shim_fp16.h')
DRV = os.path.join(HERE, 'sim_driver.cpp')
CASE = os.path.join(HERE, '_probe_case.txt')
OUTD = os.path.join(HERE, '_out')

FILTER = 'if (tt.GetValue((uint32_t)jj) <= 0.0f) { continue; }'
FIX2_HEAD = '// [v327-fix2]'
FIX2_LAST = '//   这一层细过滤最多省 2×，不值得为它冒 WA。'


def compose(kernel_core, define_vec, tag):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/research/fp16gate/fp32_probe.py）  tag=%s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if define_vec else '// 基线',
        kernel_core, drv,
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def mk(name, n, m, d, k, r, ign, dtype, px, py, seed):
    rng = np.random.default_rng(seed)
    gx = (rng.integers(-8, 9, size=(n, d)) * 0.5).astype(np.float32)
    gy = (rng.integers(-8, 9, size=(m, d)) * 0.5).astype(np.float32)
    return (name, REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype))


def run(exe, case, out, bn, qblk, probe, bhead):
    REF.dump_case(case, CASE)
    p = subprocess.run([exe, CASE, out, '0', str(bn), str(qblk), str(probe), str(bhead)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, (p.stderr or p.stdout or '').strip()
    with io.open(out, 'rb') as f:
        return f.read(), ''


def main():
    os.makedirs(OUTD, exist_ok=True)
    core_new = SIM.extract_core(NEW_PKG)
    if FILTER in core_new:
        raise SystemExit('本包的 fp32 段里还有 tt 过滤器（应已同步 v327-fix2）')
    lines = core_new.split('\n')
    i0 = next((i for i, l in enumerate(lines) if FIX2_HEAD in l), -1)
    i1 = next((i for i, l in enumerate(lines) if FIX2_LAST in l), -1)
    if i0 < 0 or i1 < 0 or i1 < i0:
        raise SystemExit('找不到 [v327-fix2] 注释块（v327 又变了，重核）')
    buggy = lines[:i0] + ['                        ' + FILTER] + lines[i1 + 1:]
    core_buggy = '\n'.join(buggy)
    exes = {
        'base': compose(SIM.extract_core(BASE_PKG), False, 'probe_base'),
        'v328': compose(core_new, True, 'probe_v328'),
        'v328bug': compose(core_buggy, True, 'probe_v328bug'),
    }
    cases = [
        mk('f32-d3-k4', 2000, 12, 3, 4, 2.0, False, 'f32', [0, 2000], [0, 12], 201),
        mk('f32-d3-k8-ign1', 3000, 20, 3, 8, 2.5, True, 'f32', [0, 3000], [0, 20], 202),
        mk('f32-d2-k16', 2500, 16, 2, 16, 2.0, False, 'f32', [0, 2500], [0, 16], 203),
        mk('f32-d3-k32-m40', 4096, 40, 3, 32, 3.0, True, 'f32', [0, 4096], [0, 40], 204),
    ]
    lines = []
    lines.append('=' * 78)
    lines.append('[fp32probe] `tt` 跨查询过滤器缺陷的构造性证明')
    lines.append('=' * 78)
    lines.append('%-20s %6s %5s %4s  %-24s %s' % ('case', 'n', 'm', 'D',
                                                 'v328（现状·无该行）', '还原该行（=旧 v327）'))
    bad0 = 0
    bad1 = 0
    for name, case in cases:
        msg = {}
        for tag in ('v328', 'v328bug'):
            o1 = os.path.join(OUTD, '%s.%s.txt' % (name, tag))
            ob = os.path.join(OUTD, '%s.base.txt' % name)
            data, err = run(exes['base'], case, ob, 1, 0, 0, 0)
            d2, err2 = run(exes[tag], case, o1, 1, 0, 0, 0)
            if data is None or d2 is None:
                msg[tag] = 'run err %s%s' % (err, err2)
                continue
            nb = sum(1 for a, b in zip(data.split(), d2.split()) if a != b)
            msg[tag] = 'OK' if nb == 0 else 'DIFF %d token' % nb
            if tag == 'v328' and nb:
                bad0 += 1
            if tag == 'v328bug' and nb:
                bad1 += 1
        lines.append('%-20s %6d %5d %4d  %-24s %s' % (
            name, case.x.shape[0], case.y.shape[0], case.x.shape[1], msg.get('v328'), msg.get('v328bug')))
    lines.append('')
    lines.append('结论：现状 v328（fp32 段与 v327-fix2 逐字节相同）在这 %d 条 fp32 !seg 用例上'
                 ' %d 条与基线不同；' % (len(cases), bad0))
    lines.append('      只把那一行 tt 过滤器还原回去，立刻变成 %d 条不同 ⇒ 缺陷归因唯一（就这一行）。'
                 % bad1)
    lines.append('      （本包的 fp16 函数本来就没有这一行：只保留 64 点块级门 ⇒ ab.py 68/68 全 OK。）')
    txt = '\n'.join(lines)
    print(txt)
    with io.open(os.path.join(HERE, 'fp32_probe_report.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt + '\n')
    return 0 if (bad0 == 0 and bad1 == len(cases)) else 1


if __name__ == '__main__':
    sys.exit(main())
