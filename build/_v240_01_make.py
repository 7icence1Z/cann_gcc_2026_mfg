# -*- coding: utf-8 -*-
"""[v240] 从 ops/radius/v218-wrapscan 生成 ops/radius/v240-rnoquad。

唯一改动（**host 一行**，`op_host/radius.cpp:68`）：

    -        tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;
    +        tiling->r2 = (r > 0.0f) ? r : 0.0f;

⇒ kernel 里的判据 `d2 <= r2` 实际变成 **`d2 <= r`**（半径没平方）。
**kernel 一个字节都不改** ⇒ kernel md5 仍必须 = `B2B1D4F8AA337BFDFD45E0F6627F824A`（脚本内断言）。

两个细节：
  ① `r > 0` 的门控**必须保留**（v01-fix2 的教训：r 为负时 `r*r > 0` 会误入扫描分支被当成合法半径）。
     改成 `r2 = r` 之后门控更不能丢：否则 r < 0 时 `r2 > 0` 为假 ⇒ 仍然不扫，值恰好也对；
     但若把门控改成别的写法就可能写出非 `(-1,-1)` 的槽。保持原样最安全。
  ② 为了保持"唯一变量 = 一行"，**不加任何注释行**（`+1 / -1`，总行数不变）。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v240-rnoquad')
LOG = os.path.join(ROOT, 'build', '_v240_01_make.log')
DIFF = os.path.join(ROOT, 'build', '_v240_01_host.diff')

COPY = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
        'op_kernel/CMakeLists.txt', 'op_kernel/radius_tiling.h',
        'op_kernel/tiling_key_radius.h']
HOST = 'op_host/radius.cpp'
KERNEL = 'op_kernel/radius.cpp'
KERNEL_MD5_218 = 'B2B1D4F8AA337BFDFD45E0F6627F824A'

OLD = 'tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;'
NEW = 'tiling->r2 = (r > 0.0f) ? r : 0.0f;'

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    say('=' * 94)
    say('[v240] 生成 ops/radius/v240-rnoquad（底座 v218-wrapscan，唯一变量 = host 的 r2 少平方）')
    say('=' * 94)

    kb = open(os.path.join(SRC, KERNEL), 'rb').read()
    hb = open(os.path.join(SRC, HOST), 'rb').read()
    say('底座 kernel : %d B  md5=%s' % (len(kb), md5(kb)))
    assert md5(kb) == KERNEL_MD5_218, 'v218 kernel md5 变了（%s）' % md5(kb)
    say('底座 host   : %d B  md5=%s' % (len(hb), md5(hb)))
    assert b'\r' not in hb and b'\r' not in kb

    ht = hb.decode('utf-8')
    assert ht.count(OLD) == 1, 'r2 锚点 %d 处（应 1）' % ht.count(OLD)
    ht2 = ht.replace(OLD, NEW)
    assert ht2.count(NEW) == 1
    assert '(r * r)' not in ht2, '改完还残留 (r * r)'
    assert ht2.count('\n') == ht.count('\n'), '总行数变了（应保持 +1/-1）'

    # ---- 生成包 ----
    keep = {}
    notes = os.path.join(DST, 'NOTES.md')
    if os.path.isfile(notes):
        keep['NOTES.md'] = open(notes, 'rb').read()
        with open(os.path.join(ROOT, 'build', '_v240_NOTES_backup.md'), 'wb') as fh:
            fh.write(keep['NOTES.md'])
    if os.path.isdir(DST):
        shutil.rmtree(DST)
        if keep:
            say('NOTES.md 已备份（%d B），写完 8 个文件后放回' % len(keep['NOTES.md']))
    for rel in COPY:
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(os.path.join(SRC, rel), d)
    os.makedirs(os.path.join(DST, 'op_kernel'), exist_ok=True)

    with open(os.path.join(DST, HOST), 'wb') as fh:
        fh.write(ht2.encode('utf-8'))
    with open(os.path.join(DST, KERNEL), 'wb') as fh:
        fh.write(kb)                      # 逐字节照抄，一个字节都不动

    say('')
    tot = 0
    for rel in COPY + [KERNEL]:
        p = os.path.join(DST, rel)
        b = open(p, 'rb').read()
        tot += len(b)
        same = '逐字节相同' if b == open(os.path.join(SRC, rel), 'rb').read() else '**已改动**'
        say('  %-32s %7d B  %s  %s' % (rel, len(b), md5(b), same))
    say('8 个上传/构建文件合计 : %d B' % tot)

    hnew = open(os.path.join(DST, HOST), 'rb').read()
    say('')
    say('host  %d B -> %d B  (%+d)   md5 %s -> %s'
        % (len(hb), len(hnew), len(hnew) - len(hb), md5(hb), md5(hnew)))
    say('kernel md5 = %s  %s' % (md5(open(os.path.join(DST, KERNEL), 'rb').read()),
                                '（= v218，未改动 ✅）'
                                if md5(open(os.path.join(DST, KERNEL), 'rb').read()) == KERNEL_MD5_218
                                else '（❌ 与 v218 不同）'))

    # ---- 逐行 diff ----
    import difflib
    a = ht.split('\n')
    b = ht2.split('\n')
    d = list(difflib.unified_diff(a, b, fromfile='v218-wrapscan/' + HOST,
                                  tofile='v240-rnoquad/' + HOST, lineterm='', n=3))
    with io.open(DIFF, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(d) + '\n')
    say('')
    say('diff（%s）：' % os.path.basename(DIFF))
    for l in d:
        say('   ' + l)
    add = sum(1 for l in d if l.startswith('+') and not l.startswith('+++'))
    rem = sum(1 for l in d if l.startswith('-') and not l.startswith('---'))
    say('')
    say('改动行数 : +%d / -%d    hunk 数 = %d（应 1）'
        % (add, rem, sum(1 for l in d if l.startswith('@@'))))
    hl = [l for l in b if OLD in l or NEW in l]
    for n, l in enumerate(b, 1):
        if NEW in l:
            say('改动位置 : %s:%d  （新值）  %s' % (HOST, n, l.strip()))
    for n, l in enumerate(a, 1):
        if OLD in l:
            say('             原来 :%d  （旧值）  %s' % (n, l.strip()))

    crlf = {rel: open(os.path.join(DST, rel), 'rb').read().count(b'\r\n') for rel in COPY + [KERNEL]}
    say('CRLF 计数 : %s' % {k: v for k, v in crlf.items() if v})
    say('           （只有 op_host/CMakeLists.txt 带 24 处 CRLF，与 v218 逐字节相同，'
        '门禁 A6 只查 .cpp/.h）')

    for rel, blob in keep.items():
        with open(os.path.join(DST, rel), 'wb') as fh:
            fh.write(blob)

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n(log -> %s)' % os.path.relpath(LOG, ROOT))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
