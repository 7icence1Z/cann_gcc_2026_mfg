# -*- coding: utf-8 -*-
"""[v224] 生成物体检：CRLF / 裸 CR / 控制字符 / UTF-8。

刻意**不打印时间戳、也不对 NOTES.md 自己算 md5**（否则把本日志结论嵌进 NOTES 后
两边会互相引用、永远对不上）。只打印逐文件的大小与四类计数。

三条显式例外（都写进白名单，白名单本身在输出里可见）：
  * `op_host/CMakeLists.txt` 是**底座原样**（`v218` 里就是 24 处 CRLF），
    "整包二进制复制"要求它逐字节不变；`pack_gate` 的 A6 只检查**4 个上传源文件**。
  * `build/_v224_io_*/` 是 `tools/radius_hostsim.py` 自己生成的**合并编译单元**（内核 + 驱动），
    不是我写的东西，也不上传。
  * 4 个上传文件必须 CRLF = 0（这一条是硬要求，单独断言）。
"""
import glob
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v224-wrapequal')
OLD = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
LOG = os.path.join(ROOT, 'build', '_v224_11_check.log')
TEXT_EXT = ('.py', '.log', '.patch', '.md', '.cpp', '.txt', '.h', '.cmake')

# 上传的 4 个源文件：A6 要求 LF-only
UPLOAD = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
# 允许保留 CRLF 的包内文件（底座原样继承），期望值 = 从 v218 原样带过来的 24
ALLOW_CRLF = {'ops/radius/v224-wrapequal/op_host/CMakeLists.txt': 24}
# 不算"我写的生成物"：hostsim 自己产出的合并编译单元
SKIP_PREFIX = ('build/_v224_io_',)


def files():
    out = []
    for dirpath, _dn, fn in os.walk(PKG):
        for f in fn:
            p = os.path.join(dirpath, f)
            out.append(p)
    for p in sorted(glob.glob(os.path.join(ROOT, 'build', '_v224_*'))):
        if os.path.isdir(p):
            for dirpath, _dn, fn in os.walk(p):
                for f in fn:
                    if f.lower().endswith(TEXT_EXT):
                        out.append(os.path.join(dirpath, f))
        elif p.lower().endswith(TEXT_EXT):
            out.append(p)
    rel = [(os.path.relpath(p, ROOT).replace('\\', '/'), p) for p in out]
    rel = [r for r in rel if not r[0].startswith(SKIP_PREFIX)]
    return sorted(rel)


def main():
    rows, bad, skipped = [], 0, 0
    for rel, p in files():
        with open(p, 'rb') as fh:
            data = fh.read()
        crlf = data.count(b'\r\n')
        cr = data.count(b'\r')
        ctrl = sorted({c for c in data if c < 0x20 and c not in (0x0A, 0x09)})
        try:
            data.decode('utf-8')
            enc = 'utf-8 OK'
        except UnicodeDecodeError:
            enc = 'NOT UTF-8'
        verdict = 'OK'
        if rel in ALLOW_CRLF:
            if crlf != ALLOW_CRLF[rel] or cr != ALLOW_CRLF[rel]:
                verdict = 'FAIL(白名单值不符)'
                bad += 1
            else:
                skipped += 1
                verdict = 'OK(底座原样 CRLF=%d)' % ALLOW_CRLF[rel]
        elif crlf or cr or ctrl or enc != 'utf-8 OK':
            verdict = 'FAIL'
            bad += 1
        if rel in [x.replace('/', '/') for x in UPLOAD] or rel.endswith(
                tuple('/' + u for u in UPLOAD)):
            if crlf != 0:
                verdict = 'FAIL(上传文件必须 LF)'
                bad += 1
        rows.append((rel, len(data), crlf, cr,
                     ''.join('%02x ' % c for c in ctrl) if ctrl else '0', enc, verdict))

    w = max(len(r[0]) for r in rows) + 1
    buf = ['%s %6s  %4s  %2s  %-4s  %-9s  %s' % ('file'.ljust(w), 'bytes', 'CRLF', 'CR',
                                                 'ctrl', 'enc', 'verdict')]
    for rel, n, crlf, cr, ctrl, enc, v in rows:
        buf.append('%s %6d  %4d  %2d  %-4s  %-9s  %s' % (rel.ljust(w), n, crlf, cr, ctrl,
                                                         enc, v))
    buf.append('')
    buf.append('检查文件数 = %d（其中白名单 %d：底座原样 CRLF）；'
               'CRLF>0 / 裸 CR>0 / 控制字符>0 / 非 UTF-8 的**非白名单**文件数 = %d'
               % (len(rows), skipped, bad))
    buf.append('注意：build/_v224_io_*/ 是 hostsim 生成的合并编译单元，不参与体检（也不上传）')
    buf.append('LF-ONLY RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    text = '\n'.join(buf) + '\n'
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    print(text)
    print('WROTE', LOG)


if __name__ == '__main__':
    main()
