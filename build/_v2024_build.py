# -*- coding: utf-8 -*-
"""建包 ops/radius/v2024-c2direct-clean：
   v2022-c2direct 整包复制，唯一变量 = 把 `RadiusUbDirect` 函数体换回 v2014-c3q40-il8 的
   529 行版本（= 回退 v2016-c6-fasttail 的 c6 负优化），其余一个字节不动。

纯字符串级、可复现；输出一律 LF；写完自检 CRLF / 尺寸 / md5 / 4 文件清单。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2022-c2direct')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2024-c2direct-clean')
REF = os.path.join(ROOT, 'ops', 'radius', 'v2014-c3q40-il8', 'op_kernel', 'radius.cpp')

SIG = '__aicore__ inline bool RadiusUbDirect('

HDR_ANCHOR = '#include "kernel_operator.h"\n'
HDR_NEW = '''// ===== [v2024 · 唯一变量] c6 的 `RadiusUbDirect` 回退到 256 µs 版本 =====
//   判题机读数（同一平台，逐格 µs）：v2014-c3q40-il8 c6 = 256.105（历史纪录）；
//     v2016 起（v2018/v2019/v2020/v2022 全部继承）c6 = 287.036 ⇒ **+30.9 µs = +12.1%**。
//   逐字节对拍定位（本包 `build/_v2024_ubmd5.py`）：`RadiusUbDirect` 的 md5 在 v2015→v2016 之间
//     由 `8627b14d…`（529 行）翻成 `e7636a60…`（510 行）并一路继承到 v2022；v2010 == v2014 == v2015
//     逐字节同，v2016 == v2018 == v2019 == v2020 == v2022 逐字节同。
//   c6 的执行路径上**没有别的改动**：`RadiusRunRange`（派发）在 v2014/v2019/v2022 三包里逐字节同，
//     c6 在 `armWorth < 0` ⇒ 不进 cells 臂 ⇒ 进 `RadiusUbDirect` 就 `return`，永不触
//     `RadiusGridScan`/`RadiusC3Tile4`/`RadiusSmallDirect`（后者在本包由 `SMALL_US` 编译期裁掉）。
//   ⇒ 本包只做这一件事：把该函数整段换回 v2014 的 529 行原文（`S = 512 → 2048` 阶梯 + 一次 512 档
//     `GatherMask`），**不保留** v2016 的"继承 512 档掩码 + 全 `alN` 一趟收口"（32 KB `tmpBig` 写）。
//   保留不动：v2018 的 `DD == 3` 32 B 对齐修、v2019 的 c2 `O(log n)` 建表 / `SmallDirect` 清理、
//     v2022 的 c2 `bx > 1` `SmallDirect` 零 V→S 快路（`multiB`）。
'''
FOOT = '// ======== [CORE-BEGIN] ========'


def lines_of(path):
    return io.open(path, encoding='utf-8', newline='').read().split('\n')


def find_sig(lines):
    for i, l in enumerate(lines):
        if l.startswith(SIG):
            return i
    raise SystemExit('找不到函数签名: ' + SIG)


def match_end(lines, start):
    depth = 0
    started = False
    i = start
    while i < len(lines):
        for ch in lines[i]:
            if ch == '{':
                depth += 1
                started = True
            elif ch == '}':
                depth -= 1
        if started and depth == 0:
            return i
        i += 1
    raise SystemExit('大括号不平衡')


def main():
    ref = lines_of(REF)
    ri = find_sig(ref)
    rj = match_end(ref, ri)
    newfun = ref[ri:rj + 1]
    print('v2014 RadiusUbDirect: L%d..L%d  %d 行  md5 %s'
          % (ri + 1, rj + 1, len(newfun),
             hashlib.md5('\n'.join(newfun).encode('utf-8')).hexdigest()))

    if not os.path.isdir(DST):
        shutil.copytree(SRC, DST)
        print('复制目录 %s -> %s' % (SRC, DST))

    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    src = lines_of(kp)
    si = find_sig(src)
    sj = match_end(src, si)
    oldfun = src[si:sj + 1]
    print('v2022 RadiusUbDirect: L%d..L%d  %d 行  md5 %s'
          % (si + 1, sj + 1, len(oldfun),
             hashlib.md5('\n'.join(oldfun).encode('utf-8')).hexdigest()))
    if [l.strip() for l in oldfun] == [l.strip() for l in newfun]:
        raise SystemExit('已经换过（内容相同）')

    out = src[:si] + newfun + src[sj + 1:]

    # 头部注释：在 `#include "kernel_operator.h"` 之前插入本包的变量说明（纯注释）。
    for i, l in enumerate(out):
        if l == HDR_ANCHOR.rstrip('\n'):
            out = out[:i] + HDR_NEW.split('\n')[:-1] + out[i:]
            print('头部注释插在第 %d 行前' % (i + 1))
            break
    else:
        raise SystemExit('头部锚点未找到')

    io.open(kp, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))

    raw = io.open(kp, 'rb').read()
    print('新文件: %d B  md5 %s  CRLF %d  CR %d'
          % (len(raw), hashlib.md5(raw).hexdigest(),
             raw.count(b'\r\n'), raw.count(b'\r')))
    tot = 0
    for dirpath, _dn, fns in os.walk(DST):
        for fn in sorted(fns):
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, DST)
            b = io.open(p, 'rb').read()
            tot += len(b)
            print('  %-28s %8d B  md5 %s' % (rel, len(b), hashlib.md5(b).hexdigest()))
    print('合计 %d B' % tot)
    return 0


if __name__ == '__main__':
    sys.exit(main())
