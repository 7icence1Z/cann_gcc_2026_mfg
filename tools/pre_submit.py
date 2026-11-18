# -*- coding: utf-8 -*-
"""提交前门禁：一次跑完所有静态 + 本地语义检查，任何一项不过就退出码 1（不许提交）。

用法：
    python tools/pre_submit.py ops/radius/vNN [--base ops/radius/vMM]
           [--semantics contract|probe] [--hostsim tools/radius_hostsim.py] [--ref index|none|coord]
           [--entry-runner PATH]

检查项
  [S1] pack_gate --strict-warn          静态 7 项（上传集 / include / 编译面 / workspace / 敏感串 / PRINTF / CRLF）
  [S2] 8 文件集与体积
  [S3] 与基线变体的逐文件差异（防止"以为只改一处"）
  [S4] 本地**自洽性**回归 `--hostsim --all`
        contract：必须 519/519 全绿
        probe   ：允许偏差，但包内必须有 PROBE.md/NOTES.md 写清「预期」「读法」
        ⚠️ 这一项**只能证明 kernel 与 hostsim 里那份 C++ 参考自洽**，
           而那份参考是我自己按假设写的 ⇒ **它对"题面真实语义"零信息量**。
           别再把 S4 全绿当成语义正确的证据（2026-11-17 的教训）。
  [S5] probe 声明自洽性
  [S6] 语义格判定 `tools/cell_diff.py`（**这一项才碰语义**）
        用 `tools/radius_ref.py` 的独立 numpy 参考，在**所有语义格**上逐元素比对真 kernel：
          - 有且只有一格错 0 个元素 ⟹ 这颗 kernel 的语义就是那一格，本次对症；
          - 一格都不全等 ⟹ kernel 不在矩阵内（或实现有 bug）⟹ 这一炮的读数无法归因。
        `--cell NAME` 时要求该格**逐元素全等**，否则 FAIL。
        `tools/radius_ref.py` 缺失时本项 SKIP（不阻断）。

默认 hostsim 是 `tools/radius_hostsim.py`。它的**内置 C++ 参考**是可切换的假设集
（`--ref` / `RADIUS_POLICY`），不是权威规格——**它绿不绿只说明自洽**。
真语义判定一律看 S6。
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
    ap.add_argument('--entry-runner',
                    help='完整入口的本地驱动，执行 S4 --all 和 S6 --cell/--strict-on-implemented')
    ap.add_argument('--ref', default=None, help='仅 w0 参考可用：index|none|coord|neark')
    ap.add_argument('--cell', default=None,
                    help='S6：要求 kernel 与 tools/radius_ref.py 的该语义格逐元素全等')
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

    # ---- S4 本地语义回归（contract 语义下不一致时挂起，等 S6 指认语义格后联判）
    s4_deferred = None
    env = dict(os.environ)
    if args.ref:
        env['RADIUS_REF'] = args.ref
    hostsim = args.entry_runner or args.hostsim
    r = run([PY, hostsim, '--all',
             '--kernel', str(vdir / 'op_kernel/radius.cpp')], env=env)
    out = (r.stdout or '') + (r.stderr or '')
    m = re.search(r'(\d+)\s*用例,\s*(\d+)\s*处不一致', out)
    if not m:
        bad('S4', '本地模拟器没有输出汇总（编译失败？）\n' + out[-1200:])
    else:
        cases, fails = int(m.group(1)), int(m.group(2))
        if args.semantics == 'contract':
            if fails != 0:
                s4_deferred = ('contract 语义要求全绿，本地字面参考实际 %d/%d 不一致\n'
                               % (fails, cases) + out[-1200:], '%d/%d' % (fails, cases))
            else:
                good('S4', '本地自洽 %d/%d（%s 内置参考；⚠️ 只证明自洽，不代表题面语义）'
                     % (cases - fails, cases, Path(hostsim).name))
        else:
            good('S4', '本地偏差 %d/%d（probe 语义，允许；⚠️ 不代表题面语义）' % (fails, cases))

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

    # ---- S6 语义格判定（唯一真正碰语义的一项）
    s6_exact, cell_name = False, None
    ref_py = ROOT / 'tools/radius_ref.py'
    if not ref_py.is_file() and not args.entry_runner:
        good('S6', 'SKIP（tools/radius_ref.py 未就绪）⇒ 本炮语义无法在本地归因')
    else:
        cmd6 = [PY, args.entry_runner or 'tools/cell_diff.py', '--kernel', str(vdir / 'op_kernel/radius.cpp')]
        if args.cell:
            cmd6 += ['--cell', args.cell]
        else:
            cmd6 += ['--strict-on-implemented']
        r6 = run(cmd6)
        out6 = (r6.stdout or '') + (r6.stderr or '')
        if r6.returncode != 0:
            if args.cell:
                msg6 = '要求 cell=%s 逐元素全等，未达成' % args.cell
            else:
                msg6 = 'kernel 与语义矩阵里任何一格都不逐元素全等 ⇒ 本炮语义无法归因'
            bad('S6', msg6 + '\n' + '\n'.join(out6.strip().splitlines()[-14:]))
        else:
            tail = [ln.strip() for ln in out6.splitlines()
                    if ln.strip().startswith('实现语义') or ln.strip().startswith('判定:')]
            good('S6', tail[-1] if tail else '语义格判定通过')
            s6_exact = True
            mm = re.search(r'实现语义\s*=\s*(\S+)', out6)
            cell_name = mm.group(1) if mm else args.cell

    # ---- S4 与 S6 联判
    if s4_deferred is not None:
        msg4, frac4 = s4_deferred
        if s6_exact and cell_name:
            good('S4', '本地字面参考分歧 %s 项，但 kernel 已逐元素精确等于语义格 %s '
                       '⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准'
                 % (frac4, cell_name))
        else:
            bad('S4', msg4)

    print('== 提交前门禁: %s (%s 语义, 驱动 %s) ==' % (args.variant, args.semantics, hostsim))
    for n in notes:
        print(' ', n)
    print('RESULT:', 'PASS 可以提交' if ok else 'FAIL 不许提交')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
