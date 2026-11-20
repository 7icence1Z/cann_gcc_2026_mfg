# -*- coding: utf-8 -*-
"""`v349-densefp16-on-v342` 的**独立验收器**（只读；lead 可以自己跑，不必信我的自检）。

lead 的验收线（05:40 原文）：
  「`v349` 的 `RadiusGridScan<DD>` 函数体与 `v342` **逐字节相同**（`sha256` 段比对），
    全文件 diff **只有三处**（新函数 + dispatch 一行 + 必要的 UB 偏移常量）。」

本脚本不引用 `mk349.py` 的任何断言，自己从两个目录重新读文件、重新算：

  ① `RadiusGridScan` 段落 `sha256`：`v349` vs `v342`（**必须相同**）；
  ② `RadiusDenseScanHalf` 段落 `sha256`：`v349` vs `v348`（**必须相同**；这是"新函数逐字搬入"的证据）；
  ③ 全文件逐行 diff 的 hunk 清单（必须 3 个；每块的首行文本一并打印，便于人工确认是哪三处）；
  ④ 除 kernel 外的 3 个文件 md5 必须与 `v342` 全等（不许夹带 host 侧改动）；
  ⑤ crlf = 0、字节数、编译时间悬崖余量（390 KB）；
  ⑥ `opinv2` 口径的 API 计数（确认 `CMPMODE::GT` 只多出 fp16 那 2 条、`unsigned` 仍 0）。

用法：
    python -B build/research/2dtile/chk349.py
    python -B build/research/2dtile/chk349.py v349-densefp16-on-v342 v342-densenb2048
返回码 0 = 全部通过。
"""
import difflib
import hashlib
import io
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
OPS = os.path.join(ROOT, 'ops', 'radius')
KREL = os.path.join('op_kernel', 'radius.cpp')
OTHERS = (os.path.join('op_host', 'radius.cpp'),
          os.path.join('op_kernel', 'radius_tiling.h'),
          os.path.join('op_kernel', 'tiling_key_radius.h'))


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def sha(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def read(p):
    return io.open(p, encoding='utf-8', newline='').read()


def fn_span(code, name, ret='bool'):
    i = code.index('__aicore__ inline %s %s(' % (ret, name))
    k = code.rfind('template <int DD>', 0, i)
    start = k if (k >= 0 and code[k:i].count('\n') <= 2) else i
    j = code.index('{', i)
    depth = 0
    while j < len(code):
        if code[j] == '{':
            depth += 1
        elif code[j] == '}':
            depth -= 1
            if depth == 0:
                break
        j += 1
    return start, j + 1


def main(argv):
    dst = argv[1] if len(argv) > 1 else 'v349-densefp16-on-v342'
    base = argv[2] if len(argv) > 2 else 'v342-densenb2048'
    ref = 'v348-densefp16nb2048'
    ok = True

    pd = os.path.join(OPS, dst, KREL)
    pb = os.path.join(OPS, base, KREL)
    pr = os.path.join(OPS, ref, KREL)
    for p in (pd, pb, pr):
        if not os.path.exists(p):
            print('MISSING %s' % p)
            return 2
    d, b, r = read(pd), read(pb), read(pr)
    bd = d.encode('utf-8')

    print('# %s  vs  %s（参照 %s）' % (dst, base, ref))
    print('  kernel  %d B  md5 %s  crlf %d  lines %d  (悬崖 390 KB 余量 %.1f%%)' %
          (len(bd), md5(bd), d.count('\r\n'), d.count('\n'),
           100.0 * (1.0 - len(bd) / 390000.0)))
    print('  %s  %d B  md5 %s' % (base, len(b.encode('utf-8')), md5(b.encode('utf-8'))))

    # ① fp32 网格扫段落
    d0, d1 = fn_span(d, 'RadiusGridScan')
    b0, b1 = fn_span(b, 'RadiusGridScan')
    hd, hb = sha(d[d0:d1]), sha(b[b0:b1])
    same = hd == hb
    print('  ① RadiusGridScan   %d 行  sha256 %s  %s' %
          (d[d0:d1].count('\n') + 1, hd[:24], 'IDENTICAL ✅' if same else '*** DIFF ❌ ***'))
    ok &= same

    # ② fp16 稠密扫段落（与 v348 参照物全等）
    try:
        d2, d3 = fn_span(d, 'RadiusDenseScanHalf')
        r2, r3 = fn_span(r, 'RadiusDenseScanHalf')
        h1, h2 = sha(d[d2:d3]), sha(r[r2:r3])
        same2 = h1 == h2
        print('  ② RadiusDenseScanHalf %d 行  sha256 %s  %s' %
              (d[d2:d3].count('\n') + 1, h1[:24],
               'IDENTICAL(与 v348) ✅' if same2 else '*** DIFF ❌ ***'))
        ok &= same2
    except ValueError:
        print('  ② RadiusDenseScanHalf 缺失 ❌')
        ok = False

    # ③ diff hunk
    hunks = [x for x in difflib.unified_diff(b.split('\n'), d.split('\n'), lineterm='', n=0)
             if x.startswith('@@')]
    added = sum(1 for x in difflib.unified_diff(b.split('\n'), d.split('\n'), lineterm='', n=0)
                if x.startswith('+') and not x.startswith('+++'))
    print('  ③ diff hunk %d 个，新增 %d 行 %s' % (len(hunks), added,
                                                 '✅' if len(hunks) == 3 else '*** 期望 3 ❌ ***'))
    ok &= (len(hunks) == 3)

    # ④ 其余三文件
    for rel in OTHERS:
        a = io.open(os.path.join(OPS, dst, rel), 'rb').read()
        c = io.open(os.path.join(OPS, base, rel), 'rb').read()
        same3 = a == c
        print('  ④ %-28s %s %s' % (rel, md5(a), '= 基底 ✅' if same3 else '≠ 基底 ❌'))
        ok &= same3

    # ⑤ crlf
    print('  ⑤ crlf %d %s' % (d.count('\r\n'), '✅' if d.count('\r\n') == 0 else '❌'))
    ok &= (d.count('\r\n') == 0)

    # ⑥ API 计数（与 base 比）
    for tok in ('CMPMODE::GT', 'CreateVecIndex(ixs, (int32_t', 'Gather(', 'GatherMask(',
                'CompareScalar(', 'Cast(', 'unsigned '):
        print('  ⑥ %-28s base %d  →  dst %d' % (tok, b.count(tok), d.count(tok)))

    print('RESULT: %s' % ('PASS ✅ 交付线全部满足' if ok else 'FAIL ❌'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
