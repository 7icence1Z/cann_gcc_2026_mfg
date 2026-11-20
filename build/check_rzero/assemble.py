# -*- coding: utf-8 -*-
"""汇总 V1 报告 + 恢复 build/ 根的中间产物 + 4 个上传文件体检 + numstat。

只写 ops/radius/v216-rzero/ 与 build/check_rzero/ 下的文件；
build/ 根下被 hostsim 覆盖的 radius_half.* 从 _bak/ 还原（字节级校验）。
"""
import hashlib
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v216-rzero')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v115-suffixlocal')
BUILD = os.path.join(ROOT, 'build')
BAK = os.path.join(HERE, '_bak')

UPLOAD = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 16), b''):
            h.update(b)
    return h.hexdigest()


def restore_scratch():
    log = []
    for n in ('radius_sim.cpp', 'radius_sim.exe', 'radius_half.cpp', 'radius_half.exe'):
        cur, bak = os.path.join(BUILD, n), os.path.join(BAK, n)
        if os.path.exists(bak):
            same = os.path.exists(cur) and md5(cur) == md5(bak)
            if not same:
                shutil.copyfile(bak, cur)
            log.append('%-18s 备份 md5=%s  %s' % (n, md5(bak), '一致（无需还原）' if same else '已从 _bak/ 还原'))
        elif os.path.exists(cur):
            os.remove(cur)
            log.append('%-18s 备份不存在且不在原始快照中 ⇒ 已删除（hostsim 中间产物）' % n)
        else:
            log.append('%-18s 不存在（与原始快照一致）' % n)
    return log


def files_report():
    rows = ['%-34s %8s %6s %-34s %s' % ('file', 'bytes', 'CRLF', 'md5', 'vs v115')]
    for rel in UPLOAD + ['README.md', 'CMakeLists.txt', 'op_host/CMakeLists.txt', 'op_kernel/CMakeLists.txt']:
        p, b = os.path.join(PKG, rel), os.path.join(BASE, rel)
        raw = open(p, 'rb').read()
        same = os.path.exists(b) and md5(p) == md5(b)
        rows.append('%-34s %8d %6d %-34s %s' % (rel, len(raw), raw.count(b'\r\n'), md5(p),
                                                '逐字节相同' if same else '**不同**'))
    return rows


def main():
    out = []
    k216 = md5(os.path.join(PKG, 'op_kernel/radius.cpp'))
    k115 = md5(os.path.join(BASE, 'op_kernel/radius.cpp'))
    h216 = md5(os.path.join(PKG, 'op_host/radius.cpp'))
    h115 = md5(os.path.join(BASE, 'op_host/radius.cpp'))

    v216 = open(os.path.join(HERE, 'V1_hostsim_v216-rzero.txt'), 'rb').read()
    v115t = open(os.path.join(HERE, 'V1_hostsim_v115-suffixlocal.txt'), 'rb').read()
    body = lambda b: b[b.find(b'returncode'):]
    same = body(v216) == body(v115t)

    out += ['# V1 零回归报告（v216-rzero vs v115-suffixlocal，519 条逐元素）', '',
            '## 1. 命令与原始输出', '',
            '```',
            'python tools/radius_hostsim.py --all --kernel ops/radius/v216-rzero/op_kernel/radius.cpp',
            'python tools/radius_hostsim.py --all --kernel ops/radius/v115-suffixlocal/op_kernel/radius.cpp',
            '```',
            '',
            '原始输出见同目录 `V1_hostsim_v216-rzero.txt` / `V1_hostsim_v115-suffixlocal.txt`。',
            '两份汇总都是 `519 用例, 64 处不一致`（退出码都是 1——那 64 条是 v115 本身就有的参考分歧，全部集中在 `[multi]`）。',
            '',
            '## 2. 结论：差 0/519', '',
            '把两份输出里"命令行那一行（含不同的 kernel 路径）"去掉后，**逐字节相同**：`%s`。' % same,
            '⇒ 两包在 519 条用例上的每个输出元素相同，**diff = 0/519**。',
            '',
            '## 3. 口径必须说清：这个 0 是构造性的，不是"跑出来才发现"', '',
            '`tools/radius_hostsim.py` **只抽 kernel 的 `[CORE-BEGIN]..[CORE-END]` 原文**，host 的 `r2` 是它自己在驱动里',
            '硬写的一行（`radius_hostsim.py:337`：`a.r2 = G_SEG ? ((c.r > 0.0f) ? (c.r * c.r) : 0.0f) : (c.r * c.r);`）',
            '⇒ **它结构上就看不见 `op_host/radius.cpp` 的改动**。而本包的 kernel 文件与 v115 **逐字节相同**，',
            '所以"逐元素相同"在跑之前就已经确定。真正承重的是下面两条独立证据。',
            '',
            '### 3.1 kernel 文件逐字节相同', '',
            '| 文件 | md5 |', '|---|---|',
            '| v216-rzero `op_kernel/radius.cpp` | `%s` |' % k216,
            '| v115-suffixlocal `op_kernel/radius.cpp` | `%s` |' % k115,
            '| 结论 | %s |' % ('**相同**（kernel 一行没动）' if k216 == k115 else '**不同**（违反单变量！）'),
            '',
            'host 侧：v115 `%s` → v216 `%s`（唯一改动就在这里）。' % (h115[:12], h216[:12]),
            '',
            '### 3.2 本地 519 条用例的 `r` 里没有一条在下溢带内', '',
            '`--all` 的用例构造只喂这些半径（`radius_hostsim.py` 里生成的 C++ 用例表）：',
            '`Rs = {0.0f, 0.05f, 0.5f, 1.0f, 3.0f, 10.0f}`（`:500`）+ `big` 用 `0.7f`（`:546` 一带）+',
            '`multi` 用 `1.0f` + 题面样例 `1.5f`（`:481`）+ 两条 `1e30f`（`:558-559`）。',
            '',
            '⇒ **最小正半径 = `0.05`**，远大于下溢阈值 `2.6469779601696886e-23`（`2^-75`）',
            '⇒ `(float)(r*r)` 在这 519 条上**永远不会下溢**，`r2 > 0` 本来就成立，守卫恒不触发。',
            '',
            '**⇒ 本地 519 条里 `r < 2.6e-23` 的用例数 = 0。**',
            '这既解释了为什么"V1 必然 0 差"，也解释了**为什么历史上本地全绿却一直没发现这个 bug**：',
            '本地用例集从来没覆盖过这个量级（`build/genaudit/REPORT.md` 也记着"旧集 0 条 `r < 1e-8`"）。',
            '',
            '### 3.3 `r2` 新旧算法的等价性穷举扫描（`v1_r2_sweep.py`）', '',
            '```', ]
    sweep = open(os.path.join(HERE, 'V1_r2_sweep.txt'), 'r', encoding='utf-8').read().strip()
    out += sweep.splitlines()
    out += ['```', '',
            '读法：差异集合**恰好**是 `{0 < r <= 2^-75}`（436,207,616 个正 fp32 值），且其中每一个都满足 `old == 0`；',
            '`r > 2^-75` 的所有 fp32（含 `0.05`、`1.0`、`1e30` 这些本题实际会遇到的半径）**逐位不变**；',
            '不变式（`r > 0 ⇒ r2 > 0`、`r <= 0 ⇒ r2 == 0`）**违例 0 个**。',
            '⇒ 本包的改动在数学上只在"原来的 `r2` 会下溢成 0"的那一小段里生效，别处是恒等变换。',
            '',
            '## 4. 一句话结论', '',
            '**0/519（逐字节相同）**；且这不是"撞上了同一个答案"，而是三重独立保证：',
            '① kernel 文件 md5 相同；② 本地 519 条的 `r` 最小 0.05，压根进不了下溢带；③ 穷举扫描证明 `r > 2^-75` 时 `r2` 逐位不变。',
            'bug 本身的"修好了"由 V2（`build/check_rzero/V2_cases/RESULTS.md`）证明，不是 V1。']

    with open(os.path.join(HERE, 'V1_diff.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out) + '\n')

    # ---- numstat
    r = subprocess.run(['git', 'diff', '--no-index', '--numstat', '--',
                        os.path.relpath(BASE, ROOT).replace('\\', '/'),
                        os.path.relpath(PKG, ROOT).replace('\\', '/')],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    lines = ['$ git diff --no-index --numstat -- ops/radius/v115-suffixlocal ops/radius/v216-rzero',
             '# 退出码 %d（--no-index 有差异即 1）' % r.returncode,
             '# added  deleted  path']
    lines += [ln for ln in (r.stdout or '').strip().splitlines() if ln.strip()]
    r2 = subprocess.run(['git', 'diff', '--no-index', '--numstat', '--',
                         'ops/radius/v115-suffixlocal/op_host/radius.cpp',
                         'ops/radius/v216-rzero/op_host/radius.cpp'],
                        cwd=ROOT, capture_output=True, text=True,
                        encoding='utf-8', errors='replace')
    lines += ['', '$ git diff --no-index --numstat -- <v115>/op_host/radius.cpp <v216>/op_host/radius.cpp',
              *[ln for ln in (r2.stdout or '').strip().splitlines() if ln.strip()]]
    with open(os.path.join(HERE, 'host_numstat.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')

    # ---- 体检
    fr = files_report()
    with open(os.path.join(HERE, 'upload_files.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(fr) + '\n')

    rs = restore_scratch()
    with open(os.path.join(HERE, 'scratch_restore.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(rs) + '\n')

    print('\n'.join(lines))
    print()
    print('\n'.join(fr))
    print()
    print('\n'.join(rs))
    print()
    print('V1 same=%s  numstat ok' % same)
    return 0


if __name__ == '__main__':
    sys.exit(main())
