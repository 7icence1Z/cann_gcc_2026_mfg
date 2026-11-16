# -*- coding: utf-8 -*-
"""提交前门禁：一次跑完所有静态 + 本地语义检查，任何一项不过就退出码 1（不许提交）。

用法：
    python tools/pre_submit.py ops/radius/vNN [--base ops/radius/vMM]
           [--semantics contract|probe] [--hostsim tools/radius_hostsim.py] [--ref index|none|coord]

检查项
  [S1] pack_gate --strict-warn          静态 7 项（上传集 / include / 编译面 / workspace / 敏感串 / PRINTF / CRLF）
  [S2] 8 文件集与体积
  [S3] 与基线变体的逐文件差异（防止"以为只改一处"）
  [S4] 本地语义回归 `--hostsim --all`
        contract：**必须 519/519 全绿**
        probe   ：允许偏差，但包内必须有 PROBE.md 写清「预期」「读法」
  [S5] probe 声明自洽性

默认 hostsim 是 `tools/radius_hostsim.py`，它的参考实现 = **批内窗口 [ptr_x[b], ptr_x[b+1]) +
全局序号剔除 j==i**，与权威规格 `data/prob_*.json` 的 desc 逐条对应
（"按 j = x 批内起始序号升序扫描" / "批内按扫描序截断" / "禁止跨 batch 配对" / "跳过 j == i"）。
另一个 `tools/radius_hostsim_w0.py` 是全量窗口 [0,N) 的实验参考，只在探针场景用。
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
UPLOAD_8 = [
    'CMakeLists.txt', 'README.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]


def run(cmd, **kw):
    return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                          encoding='utf-8', errors='replace', **kw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('variant')
    ap.add_argument('--base', default=None, help='对比基线变体目录（默认 v12）')
    ap.add_argument('--semantics', choices=['contract', 'probe'], default='contract')
    ap.add_argument('--hostsim', default='tools/radius_hostsim.py',
                    help='权威参考实现；w0 版（全量窗口）仅探针场景使用')
    ap.add_argument('--ref', default=None, help='仅 w0 参考可用：index|none|coord|neark')
    args = ap.parse_args()

    vdir = (ROOT / args.variant).resolve()
    ok = True
    notes = []

    def bad(tag, msg):
        nonlocal ok
        ok = False
        notes.append('FAIL [%s] %s' % (tag, msg))

    def good(tag, msg):
        notes.append('OK   [%s] %s' % (tag, msg))

    # ---- S1 静态门禁
    r = run([PY, 'tools/pack_gate.py', str(vdir), '--strict-warn'])
    if r.returncode != 0:
        bad('S1', 'pack_gate 未通过\n' + (r.stdout or '')[-1500:] + (r.stderr or '')[-800:])
    else:
        good('S1', 'pack_gate PASS（--strict-warn）')

    # ---- S2 文件集
    missing = [f for f in UPLOAD_8 if not (vdir / f).is_file()]
    if missing:
        bad('S2', '缺上传集文件: ' + ', '.join(missing))
    else:
        total = sum((vdir / f).stat().st_size for f in UPLOAD_8)
        good('S2', '8 文件齐备，合计 %d B' % total)

    # ---- S3 与基线的差异
    base = (ROOT / args.base).resolve() if args.base else (ROOT / 'ops/radius/v12').resolve()
    if base.is_dir() and base != vdir:
        r = run(['git', 'diff', '--no-index', '--stat', str(base), str(vdir)])
        changed = [ln for ln in (r.stdout or '').splitlines() if re.search(r'\|\s+\d+', ln)]
        if changed:
            names = []
            for c in changed:
                nm = c.split('|')[0].strip().replace('\\', '/')
                names.append(nm.split('/')[-2] + '/' + nm.split('/')[-1])
            good('S3', '相对 %s 变化 %d 个文件: %s' % (base.name, len(changed), ', '.join(names)))
        else:
            good('S3', '与基线 %s 逐字节相同（注意：这通常不是你想提交的包）' % base.name)

    # ---- S4 本地语义回归
    env = dict(os.environ)
    if args.ref:
        env['RADIUS_REF'] = args.ref
    r = run([PY, args.hostsim, '--all',
             '--kernel', str(vdir / 'op_kernel/radius.cpp')], env=env)
    out = (r.stdout or '') + (r.stderr or '')
    m = re.search(r'(\d+)\s*用例,\s*(\d+)\s*处不一致', out)
    if not m:
        bad('S4', '本地模拟器没有输出汇总（编译失败？）\n' + out[-1200:])
    else:
        cases, fails = int(m.group(1)), int(m.group(2))
        if args.semantics == 'contract':
            if fails != 0:
                bad('S4', 'contract 语义要求全绿，实际 %d/%d 不一致\n' % (fails, cases) + out[-1200:])
            else:
                good('S4', '本地语义 %d/%d 全绿（%s 参考）' % (cases - fails, cases, Path(args.hostsim).name))
        else:
            good('S4', '本地偏差 %d/%d（probe 语义，允许）' % (fails, cases))

    # ---- S5 probe 声明
    if args.semantics == 'probe':
        cand = [vdir / 'PROBE.md', vdir / 'NOTES.md']
        found = next((c for c in cand if c.is_file()), None)
        if found is None:
            bad('S5', 'probe 语义必须在包内 PROBE.md 或 NOTES.md 写清「预期」+「读法」')
        else:
            txt = found.read_text(encoding='utf-8')
            if '预期' not in txt or '读法' not in txt:
                bad('S5', '%s 缺少「预期」或「读法」小节' % found.name)
            else:
                good('S5', '%s 已声明预期与读法' % found.name)

    print('== 提交前门禁: %s (%s 语义, 参考 %s) ==' % (args.variant, args.semantics, args.hostsim))
    for n in notes:
        print(' ', n)
    print('RESULT:', 'PASS 可以提交' if ok else 'FAIL 不许提交')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
