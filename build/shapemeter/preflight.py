# -*- coding: utf-8 -*-
"""发射前静态体检：对 4 个新包核对 checklist 的 6 项（只读，不修改任何文件）。"""
import hashlib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKGS = ['v202-faithful', 'v207-jmeter', 'v208-jmeter-local', 'v204-emeter-faithful',
        'v209-row0probe', 'v205-row1local', 'v206-localboth',
        'v203-equalbatch',
        'v198-localj', 'v200-pystart', 'v199-localboth', 'v196b-emeter-end']
BASE = 'v115-suffixlocal'
UPLOAD = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
ALL_TOP = ['CMakeLists.txt', 'op_host/CMakeLists.txt', 'op_kernel/CMakeLists.txt',
           'op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
           'op_kernel/tiling_key_radius.h']


def md5(p):
    with open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


for pkg in PKGS:
    d = os.path.join(ROOT, 'ops', 'radius', pkg)
    print('=' * 78)
    print('包: ops/radius/%s' % pkg)
    # 1) LF/CRLF —— **只对上传的 4 个文件阻断**（远端 `bash: $'\r'` 只吃这 4 个）。
    #    非上传文件（CMakeLists/README/NOTES）的 CRLF 只报数、不阻断；它们的值来自基线拷贝。
    crlf_up = 0
    for rel in UPLOAD:
        with open(os.path.join(d, rel), 'rb') as f:
            n = f.read().count(b'\r\n')
        if n:
            crlf_up += n
            print('  !! CRLF %d 处（上传文件）: %s' % (n, rel))
    crlf_other = 0
    for root, _, files in os.walk(d):
        for fn in files:
            if fn.endswith(('.cpp', '.h', '.txt', '.md')):
                p = os.path.join(root, fn)
                rel = os.path.relpath(p, d).replace('\\', '/')
                if rel in [r.replace('\\', '/') for r in UPLOAD]:
                    continue
                with open(p, 'rb') as f:
                    crlf_other += f.read().count(b'\r\n')
    print('  [1] 上传文件 CRLF = %d  %s   （非上传文件 CRLF = %d，不阻断）'
          % (crlf_up, 'OK' if crlf_up == 0 else 'FAIL', crlf_other))

    # 2) 字节数
    tot = 0
    for rel in UPLOAD:
        p = os.path.join(d, rel)
        assert os.path.exists(p), '缺文件 %s' % rel
        tot += os.path.getsize(p)
    print('  [2] 上传 4 文件合计 = %d B（悬崖 390*1024=399360）  md5(radius.cpp)=%s'
          % (tot, md5(os.path.join(d, 'op_kernel', 'radius.cpp'))))
    # 3) 相对基线的 numstat（只看上传文件）
    for rel in UPLOAD:
        r = subprocess.run(['git', 'diff', '--no-index', '--numstat',
                            os.path.join(ROOT, 'ops', 'radius', BASE, rel),
                            os.path.join(d, rel)],
                           capture_output=True, text=True)
        out = r.stdout.strip() or '0\t0\t(相同)'
        if r.stdout.strip():
            out = '\t'.join(r.stdout.split('\t')[:2])
        else:
            out = '0/0 完全相同'
        print('  [3] %-34s %s' % (rel, out))
    # 4) 8 文件齐备（门禁 S2 口径：7 个 + NOTES）
    missing = [rel for rel in ALL_TOP if not os.path.exists(os.path.join(d, rel))]
    print('  [4] 顶层文件齐备: %s%s' % ('OK' if not missing else 'FAIL ',
                                      '' if not missing else missing))
    # 5) workspace_bytes
    with open(os.path.join(d, 'op_host', 'radius.cpp'), 'r', encoding='utf-8') as f:
        host = f.read()
    nospace = ''.join(host.split())
    ok_ws = 'GetWorkspaceSizes(1)' in host and 'currentWorkspace[0]=0;' in nospace
    idx = [i for i, l in enumerate(host.splitlines()) if 'GetWorkspaceSizes' in l]
    ctx = ''
    if idx:
        lines = host.splitlines()
        ctx = ' | '.join(l.strip() for l in lines[idx[0]:idx[0] + 2])
    print('  [5] workspace: %s   %s' % ('OK（严格 0）' if ok_ws else 'FAIL', ctx))
    # 6) 禁用词
    bad = []
    for rel in UPLOAD:
        with open(os.path.join(d, rel), 'r', encoding='utf-8') as f:
            t = f.read()
        for kw in ('PRINTF', 'getenv', 'printf('):
            if kw in t:
                bad.append('%s:%s' % (rel, kw))
    print('  [6] 禁用词(PRINTF/getenv/printf): %s' % ('OK 无' if not bad else 'FAIL ' + str(bad)))
    # 7) S6 语义格判定（半阻断项）：一行给出 PASS / FAIL(最近=xxx, 距离=N 元素)。
    #    口径 = tools/cell_diff.py 默认排序表的第一行（错元素最少的格）。
    #    10 秒内可判：PASS ⇒ 可直接发；FAIL ⇒ 必须已在 NOTES 写明最近格 + 距离 +
    #    「差距由单一语义差异解释」+ 501 条 B==1 逐位同一，三项缺一不发。
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'cell_diff.py'),
                        '--kernel', os.path.join(d, 'op_kernel', 'radius.cpp')],
                       capture_output=True, text=True, encoding='utf-8',
                       errors='replace', cwd=ROOT)
    txt = (r.stdout or '') + (r.stderr or '')
    rows = [(m.group(1), int(m.group(2)))
            for m in re.finditer(r'(?m)^\s+(\S+)\s+(\d+)\s*$', txt)]
    if not rows:
        print('  [7] S6: ERROR(无法解析 cell_diff 输出，见下)\n%s' % txt[-600:])
    else:
        cell, dist = rows[0]
        if dist == 0:
            print('  [7] S6: PASS   (最近格=%s, 0 个元素不同)' % cell)
        else:
            second = ('；次近=%s(%d)' % rows[1]) if len(rows) > 1 else ''
            print('  [7] S6: FAIL(最近=%s, 距离=%d 元素)%s' % (cell, dist, second))

