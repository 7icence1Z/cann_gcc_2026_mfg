#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""[v170-hostwin] TP1 逐位等价性驱动：v115 kernel  vs  v170 kernel（hostsim IO 模式）。

做法（不改 tools/** 一行）：
  1. 用 `tools/radius_hostsim.py --kernel <k> --io-case ... --keep` 各编译一次 CORE 段；
     编译产物 build/radius_io.{cpp,exe} 立刻拷到 build/hostwin/{gen,bin}/，再把
     tools 自己的临时文件删掉（它默认也会删，我们只是先拷走 exe 以便复用，省掉 200 次重编）。
  2. 每个用例用**同一个** exe 跑 `exe case.txt out.txt 1`（--io-bn 1），dump 逐字节比较。
  3. 新鲜度自检：最后重新编译一份 ref2/cand2，抽 12 个用例重跑，确认与首批 dump 逐字节一致
     （排除"并发跑 hostsim 时固定临时文件名串味"那种假读数，见 AGENTS.md §8.3）。
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
CASES = os.path.join(HERE, 'cases')
BIN = os.path.join(HERE, 'bin')
GEN = os.path.join(HERE, 'gen')
OUTS = os.path.join(HERE, 'outs')
REPORT = os.path.join(HERE, 'REPORT.md')

K_REF = 'ops/radius/v115-suffixlocal/op_kernel/radius.cpp'
K_CAND = 'ops/radius/v170-hostwin/op_kernel/radius.cpp'
HOSTSIM = 'tools/radius_hostsim.py'
STAMP = 'V170HOSTWIN-CORE-STAMP'
ENV = dict(os.environ, RADIUS_SEG='1', RADIUS_BXMODE='1', RADIUS_POLICY='suffixlocal')
IO_BN = '1'


def md5_bytes(data):
    return hashlib.md5(data).hexdigest()


def md5_file(path):
    with open(path, 'rb') as f:
        return md5_bytes(f.read())


def run(cmd, **kw):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          encoding='utf-8', errors='replace', **kw)


def compile_exe(kernel, tag, first_case):
    """用 hostsim 的 IO 模式编一次，把 exe/src 拷出来，返回 (exe_path, src_path)。"""
    smoke = os.path.join(HERE, 'smoke_%s.txt' % tag)
    p = run([sys.executable, HOSTSIM, '--kernel', kernel, '--io-case', first_case,
             '--io-out', smoke, '--io-bn', IO_BN, '--keep'], env=ENV)
    if p.returncode != 0:
        raise SystemExit('[%s] hostsim IO 编译/冒烟失败 rc=%d\nSTDOUT:\n%s\nSTDERR:\n%s'
                         % (tag, p.returncode, p.stdout[-3000:], p.stderr[-3000:]))
    src = os.path.join(ROOT, 'build', 'radius_io.cpp')
    exe = os.path.join(ROOT, 'build', 'radius_io.exe')
    for f in (src, exe):
        if not os.path.isfile(f):
            raise SystemExit('[%s] hostsim --keep 没留下 %s' % (tag, f))
    dst_exe = os.path.join(BIN, tag + '.exe')
    dst_src = os.path.join(GEN, tag + '.cpp')
    shutil.copy(exe, dst_exe)
    shutil.copy(src, dst_src)
    for f in (src, exe):
        try:
            os.remove(f)
        except OSError:
            pass
    return dst_exe, dst_src


def run_case(exe, case_path, out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, IO_BN], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    ok = (p.returncode == 0) and os.path.isfile(out_path)
    return ok, p.returncode, (p.stderr or '')[-400:]


def parse_dump(path):
    with open(path, 'r', encoding='utf-8') as f:
        toks = f.read().split()
    e = int(toks[0])
    row0 = [int(v) for v in toks[1:1 + e]]
    row1 = [int(v) for v in toks[1 + e:1 + 2 * e]]
    return e, row0, row1


def sanity(manifest_row, e, row0, row1):
    """独立于"两包一致"的输出形状自检（两包同时错同一处的话，这里能挡住）。"""
    k = manifest_row['K']
    m = manifest_row['M']
    problems = []
    if e != m * k:
        problems.append('E=%d != M*K=%d' % (e, m * k))
        return problems
    for s in range(e):
        q, j = row0[s], row1[s]
        if j == -1:
            if q != -1:
                problems.append('slot %d: row1=-1 但 row0=%d，应同为 -1' % (s, q))
                break
        else:
            if q != s // k:
                problems.append('slot %d: row0=%d != 查询号 %d' % (s, q, s // k))
                break
            if j < 0:
                problems.append('slot %d: row1=%d 非法' % (s, j))
                break
    return problems


def main():
    for d in (BIN, GEN, OUTS):
        os.makedirs(d, exist_ok=True)
    with open(os.path.join(CASES, 'manifest.json'), 'r', encoding='utf-8') as f:
        manifest = json.load(f)
    cases = [os.path.join(CASES, c['file']) for c in manifest]
    first = cases[0]

    print('[1/5] 编译两个 kernel 的 IO 模式可执行文件 ...')
    ref_exe, ref_src = compile_exe(K_REF, 'ref_v115', first)
    cand_exe, cand_src = compile_exe(K_CAND, 'cand_v170', first)

    with open(ref_src, 'r', encoding='utf-8', errors='replace') as f:
        ref_gen = f.read()
    with open(cand_src, 'r', encoding='utf-8', errors='replace') as f:
        cand_gen = f.read()
    if STAMP not in cand_gen:
        raise SystemExit('v170 生成的 sim 源里找不到 CORE 戳 %r —— 编的不是本包' % STAMP)
    if STAMP in ref_gen:
        raise SystemExit('v115 生成的 sim 源里出现了 v170 的 CORE 戳 —— 两个编译串了')

    print('[2/5] 逐用例跑 IO 模式并逐字节比较 ...')
    rows, fails, min_example = [], [], None
    total_hits_ref = 0
    for c, path in zip(manifest, cases):
        o_ref = os.path.join(OUTS, c['file'].replace('.txt', '.ref.out'))
        o_cand = os.path.join(OUTS, c['file'].replace('.txt', '.cand.out'))
        ok_r, rc_r, err_r = run_case(ref_exe, path, o_ref)
        ok_c, rc_c, err_c = run_case(cand_exe, path, o_cand)
        row = dict(c)
        row['ok_ref'] = ok_r
        row['ok_cand'] = ok_c
        if not (ok_r and ok_c):
            row['verdict'] = 'CRASH'
            row['detail'] = 'ref rc=%d %s | cand rc=%d %s' % (rc_r, err_r, rc_c, err_c)
            fails.append(row)
            rows.append(row)
            continue
        with open(o_ref, 'rb') as f:
            b_ref = f.read()
        with open(o_cand, 'rb') as f:
            b_cand = f.read()
        e, r0, r1 = parse_dump(o_ref)
        hits = sum(1 for v in r1 if v != -1)
        total_hits_ref += hits
        row['E'] = e
        row['hits'] = hits
        probs = sanity(c, e, r0, r1)
        if probs:
            row['verdict'] = 'SANITY'
            row['detail'] = '; '.join(probs[:2])
            fails.append(row)
        elif b_ref != b_cand:
            row['verdict'] = 'DIFF'
            # 最小反例：第一个不同的元素位置
            e2, c0, c1 = parse_dump(o_cand)
            pos = next((i for i in range(min(len(r0) + len(r1), len(c0) + len(c1)))
                        if (r0 + r1)[i] != (c0 + c1)[i]), -1)
            row['detail'] = '首差位置 %d: v115=%s v170=%s' % (
                pos, (r0 + r1)[pos] if pos >= 0 else '?',
                (c0 + c1)[pos] if pos >= 0 else '?')
            fails.append(row)
            if min_example is None:
                min_example = row
        else:
            row['verdict'] = 'SAME'
        rows.append(row)

    n = len(rows)
    same = sum(1 for r in rows if r['verdict'] == 'SAME')
    print('      一致 %d/%d，不一致 %d' % (same, n, len(fails)))

    print('[3/5] 新鲜度自检：重新编译一份，抽 12 个用例复核 ...')
    ref2, _ = compile_exe(K_REF, 'ref2_v115', first)
    cand2, _ = compile_exe(K_CAND, 'cand2_v170', first)
    fresh_ok, fresh_bad = 0, []
    sample = cases[::max(1, len(cases) // 12)][:12]
    for path in sample:
        name = os.path.basename(path)
        a = os.path.join(OUTS, name.replace('.txt', '.fresh_ref.out'))
        b = os.path.join(OUTS, name.replace('.txt', '.fresh_cand.out'))
        oa = os.path.join(OUTS, name.replace('.txt', '.ref.out'))
        ob = os.path.join(OUTS, name.replace('.txt', '.cand.out'))
        run_case(ref2, path, a)
        run_case(cand2, path, b)
        with open(a, 'rb') as f:
            ba = f.read()
        with open(b, 'rb') as f:
            bb = f.read()
        with open(oa, 'rb') as f:
            b0 = f.read()
        with open(ob, 'rb') as f:
            b1 = f.read()
        if ba == bb == b0 == b1:
            fresh_ok += 1
        else:
            fresh_bad.append(name)
    print('      复核 %d/%d 通过' % (fresh_ok, len(sample)))

    print('[4/5] 写 REPORT.md ...')
    kb = lambda p: os.path.getsize(p) / 1024.0
    cand_files = ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                  'op_host/radius.cpp', 'op_kernel/radius.cpp']
    cand_bytes = sum(os.path.getsize(os.path.join(ROOT, 'ops/radius/v170-hostwin', f))
                     for f in cand_files)

    L = []
    A = L.append
    A('# v170-hostwin —— TP1（逐位等价性）报告')
    A('')
    A('生成时间：%s（本机 Windows + pwsh + g++ 15.2.0）' % time_now())
    A('')
    A('## 结论')
    A('')
    A('| 项 | 结果 |')
    A('|---|---|')
    A('| 用例总数 | **%d** |' % n)
    A('| v115 vs v170 dump 逐位一致 | **%d / %d** |' % (same, n))
    A('| 不一致 / 崩溃 / 形状自检失败 | **%d** |' % len(fails))
    A('| 新鲜度复核（重编后抽 12 例） | **%d / %d** |' % (fresh_ok, len(sample)))
    A('| 参考 dump 命中总数 | %d |' % total_hits_ref)
    A('')
    A('判定：**%s**' % ('TP1 PASS —— 两包在全部用例上逐位等价'
                        if len(fails) == 0 and fresh_ok == len(sample)
                        else 'TP1 FAIL —— 见下方失败清单与最小反例'))
    A('')
    A('## 被测对象 / 命令 / 环境')
    A('')
    A('```')
    A('$env:RADIUS_SEG=\'1\'; $env:RADIUS_BXMODE=\'1\'; $env:RADIUS_POLICY=\'suffixlocal\'')
    A('python tools/radius_hostsim.py --kernel %s --io-case <case.txt> --io-out <out.txt> --io-bn 1' % K_REF)
    A('python tools/radius_hostsim.py --kernel %s --io-case <case.txt> --io-out <out.txt> --io-bn 1' % K_CAND)
    A('```')
    A('')
    A('| 对象 | 文件 | md5 |')
    A('|---|---|---|')
    A('| v115 kernel | `%s` | `%s` |' % (K_REF, md5_file(os.path.join(ROOT, K_REF))))
    A('| v170 kernel | `%s` | `%s` |' % (K_CAND, md5_file(os.path.join(ROOT, K_CAND))))
    A('| v115 → sim 源 | `build/hostwin/gen/ref_v115.cpp` | `%s` |' % md5_file(ref_src))
    A('| v170 → sim 源 | `build/hostwin/gen/cand_v170.cpp` | `%s` |' % md5_file(cand_src))
    A('')
    A('CORE 戳校验：v170 的 sim 源包含 `%s`，v115 的 sim 源不包含 ⇒ 两个 exe 各来自各自的 kernel。' % STAMP)
    A('')
    A('## 覆盖率（用例由 build/hostwin/gen_cases.py 从零生成，seed=20261117）')
    A('')
    cov = [
        ('D = 2 / D = 3', sum(c['D'] == 2 for c in rows), sum(c['D'] == 3 for c in rows)),
        ('f32 / f16', sum(c['dtype'] == 'f32' for c in rows), sum(c['dtype'] == 'f16' for c in rows)),
        ('bx = 1 / bx > 1', sum(c['bx'] == 1 for c in rows), sum(c['bx'] > 1 for c in rows)),
        ('by > bx / by <= bx', sum(c['by'] > c['bx'] for c in rows),
         sum(c['by'] <= c['bx'] for c in rows)),
        ('含空 batch / 不含', sum(c['empty_batch'] for c in rows),
         sum(not c['empty_batch'] for c in rows)),
        ('ign = 0 / ign = 1', sum(c['ign'] == 0 for c in rows), sum(c['ign'] == 1 for c in rows)),
        ('r = 0 / r > 0', sum(c['r'] == 0.0 for c in rows), sum(c['r'] != 0.0 for c in rows)),
    ]
    A('| 轴 | 计数 A | 计数 B |')
    A('|---|---|---|')
    for name, a, b in cov:
        A('| %s | %d | %d |' % (name, a, b))
    es = sorted(c['E'] for c in rows)
    A('| M*K（最小 / 中位 / 最大） | %d | %d / %d |' % (es[0], es[len(es) // 2], es[-1]))
    A('')
    A('另含定向用例：d2 恰好 == r*r 的等号边界（整数网格 + r=1/1.5/2）、重复点密集命中、')
    A('N=1 单点集 / M=0、r=1e30 / r=1e-8、单点批、批数远大于点数、bx>by、by 远大于 bx。')
    A('')
    A('注：题面 N, M ∈ [1, 1e6]，N=0 不在契约域内；且 IO 格式按空格分 token，')
    A('X_HEX 为空时无法表达（驱动会错位读到 Y_HEX），因此生成器把 N 钳到 ≥1。')
    A('空 batch（ptr 相邻元素相等）仍然照测：%d 个用例含空批。' % sum(c['empty_batch'] for c in rows))
    A('')
    if fails:
        A('## 失败清单')
        A('')
        A('| # | 用例 | tag | 判定 | 详情 |')
        A('|---|---|---|---|---|')
        for i, r in enumerate(fails, 1):
            A('| %d | `%s` | %s | %s | %s |' % (i, r['file'], r['tag'], r['verdict'],
                                                r.get('detail', '').replace('|', '\\|')))
        A('')
        if min_example:
            A('### 最小反例')
            A('')
            A('`%s`（tag=%s）：%s' % (min_example['file'], min_example['tag'],
                                    min_example.get('detail', '')))
            A('')
    A('## 逐用例结果')
    A('')
    A('| # | 用例 | tag | D | K | dtype | ign | r | bx | by | E | 命中 | 判定 |')
    A('|---|---|---|---|---|---|---|---|---|---|---|---|')
    for i, r in enumerate(rows, 1):
        A('| %d | `%s` | %s | %d | %d | %s | %d | %g | %d | %d | %d | %d | %s |'
          % (i, r['file'], r['tag'], r['D'], r['K'], r['dtype'], r['ign'], r['r'],
             r['bx'], r['by'], r.get('E', -1), r.get('hits', -1), r['verdict']))
    A('')
    A('## 生成物')
    A('')
    A('* `build/hostwin/gen_cases.py` —— 用例生成器（seed 20261117，可重放）')
    A('* `build/hostwin/cases/` —— %d 个 IO 用例 + `manifest.json`' % n)
    A('* `build/hostwin/bin/` —— 两份 IO 模式 exe（ref_v115 / cand_v170）')
    A('* `build/hostwin/gen/` —— 两份由 CORE 段生成的 sim 源码（md5 见上，便于复核）')
    A('* `build/hostwin/outs/` —— 每个用例的两份 dump')
    A('')
    A('## C. 上传文件字节数')
    A('')
    A('| 文件 | 字节 |')
    A('|---|---|')
    for f in cand_files:
        A('| `%s` | %d |' % (f, os.path.getsize(os.path.join(ROOT, 'ops/radius/v170-hostwin', f))))
    A('| **合计（4 个上传逻辑文件）** | **%d B（%.1f KB）** |' % (cand_bytes, cand_bytes / 1024.0))
    A('')
    A('上限 390 KB，余量 %.1f KB。`workspace_bytes` = 0（host 里 `GetWorkspaceSizes(1)[0] = 0`）。'
      % (390.0 - cand_bytes / 1024.0))
    A('')
    with open(REPORT, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(L) + '\n')

    with open(os.path.join(HERE, 'equiv.json'), 'w', encoding='utf-8') as f:
        json.dump({'n': n, 'same': same, 'fails': fails,
                   'fresh': [fresh_ok, len(sample), fresh_bad],
                   'total_hits': total_hits_ref}, f, ensure_ascii=False, indent=1)

    print('[5/5] REPORT.md 已写：%s' % REPORT)
    return 0 if (not fails and fresh_ok == len(sample)) else 1


def time_now():
    import datetime
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


if __name__ == '__main__':
    raise SystemExit(main())
