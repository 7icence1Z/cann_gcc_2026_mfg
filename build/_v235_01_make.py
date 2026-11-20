# -*- coding: utf-8 -*-
"""[v235] 生成 ops/radius/v235-bxfallback/（底座 = ops/radius/v218-wrapscan）。

唯一语义改动：kernel 里 `if (b < a.bx) {...} else { xb=0; xe=0; }` 的 else 分支
改成 `xb=0; xe=a.n;`（b >= bx 时不再整批清空，退回全量环绕、起点 0）。
其余 7 个上传文件逐字节照抄 v218（op_host/CMakeLists.txt 的 24 处 CRLF 原样保留）。

纪律：所有新写文件 LF-only；不碰共享 build/radius_io.exe（那是门禁的）。
日志：build/_v235_build.log、build/_v235_01_kernel.diff。
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v235-bxfallback')
LOG = os.path.join(ROOT, 'build', '_v235_build.log')
DIFF = os.path.join(ROOT, 'build', '_v235_01_kernel.diff')

FILES = [
    'CMakeLists.txt',
    'README.md',
    os.path.join('op_host', 'CMakeLists.txt'),
    os.path.join('op_host', 'radius.cpp'),
    os.path.join('op_kernel', 'CMakeLists.txt'),
    os.path.join('op_kernel', 'radius_tiling.h'),
    os.path.join('op_kernel', 'tiling_key_radius.h'),
]

# ---- 锚点（逐字节，含缩进与注释）
OLD_ELSE = '''            } else {
                xb = 0;
                xe = 0;
            }
'''

NEW_ELSE = '''            } else {
                // [v235] b >= bx（只可能来自 by > bx 的违约输入）：不再整批清空，
                //   退回全量环绕（起点 0）。此处**不读 a.px[b]**（b 已越界）。
                xb = 0;
                xe = a.n;
            }
'''

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5b(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    assert os.path.isdir(SRC), SRC
    os.makedirs(DST, exist_ok=True)
    say('=' * 92)
    say('[v235] 生成 ops/radius/v235-bxfallback（底座 v218-wrapscan，单变量 = b>=bx 的空池改兜底全量）')
    say('=' * 92)

    tbl = []
    for rel in FILES:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with open(s, 'rb') as fh:
            b = fh.read()
        with open(d, 'wb') as fh:
            fh.write(b)
        tbl.append((rel, len(b), md5b(b), b.count(b'\r\n'), '同 v218'))

    # ---- kernel：唯一改动
    ksrc = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    kdst = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with open(ksrc, 'rb') as fh:
        raw = fh.read()
    say('')
    say('[底座] op_kernel/radius.cpp %d B  md5=%s  行数=%d  CRLF=%d'
        % (len(raw), md5b(raw), raw.count(b'\n'), raw.count(b'\r\n')))
    assert md5b(raw) == 'B2B1D4F8AA337BFDFD45E0F6627F824A', '底座 md5 不符！'
    assert len(raw) == 15040
    assert b'\r' not in raw, 'v218 kernel 里有 CR'
    text = raw.decode('utf-8')
    assert text.count(OLD_ELSE) == 1, '锚点出现 %d 次' % text.count(OLD_ELSE)
    text = text.replace(OLD_ELSE, NEW_ELSE)
    out = text.encode('utf-8')
    with open(kdst, 'wb') as fh:
        fh.write(out)
    assert b'\r' not in out, 'CRLF!'
    tbl.append((os.path.join('op_kernel', 'radius.cpp'), len(out), md5b(out),
                out.count(b'\r\n'), '改 1 处'))

    say('')
    say('%-34s %8s  %-34s %5s %s' % ('文件', '字节', 'md5', 'CRLF', '对 v218'))
    for rel, size, md, crlf, tag in tbl:
        say('%-34s %8d  %s %5d %s' % (rel.replace(os.sep, '/'), size, md, crlf, tag))
    say('')
    say('8 个上传文件合计 %d B（不含 NOTES.md）' % sum(t[1] for t in tbl))
    say('全部 8 个文件 CRLF 合计 = %d（v218 的 op_host/CMakeLists.txt 24 处原样保留）'
        % sum(t[3] for t in tbl))
    maxb = max(t[1] for t in tbl) if tbl else 0
    say('单文件最大 %d B（编译悬崖参考值 390 KB）' % maxb)
    nlines = out.count(b'\n')
    say('[v235] op_kernel/radius.cpp = %d B，%d 行，md5 %s'
        % (len(out), nlines, md5b(out)))
    say('改动净增 %+d B / %+d 行' % (len(out) - len(raw), nlines - raw.count(b'\n')))

    # ---- 统一 diff
    p = subprocess.run(['git', 'diff', '--no-index', '--unified=6', '--',
                        os.path.join('ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp'),
                        os.path.join('ops', 'radius', 'v235-bxfallback', 'op_kernel', 'radius.cpp')],
                       cwd=ROOT, capture_output=True)
    dtxt = (p.stdout or b'').decode('utf-8', 'replace')
    with io.open(DIFF, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(dtxt)
    plus = sum(1 for ln in dtxt.splitlines() if ln.startswith('+') and not ln.startswith('+++'))
    minus = sum(1 for ln in dtxt.splitlines() if ln.startswith('-') and not ln.startswith('---'))
    say('diff: +%d / -%d（build/_v235_01_kernel.diff）' % (plus, minus))

    # ---- 静态自证：else 分支里没有 a.px[ / px[ 读
    seg = text[text.index('if (a.seg) {'):]
    seg = seg[:seg.index('\n        }') + 12]
    say('')
    say('[自证] if (a.seg) 块原文 ↓（缩进原样）')
    for ln in seg.splitlines():
        say('  |' + ln)
    else_part = seg[seg.index('} else {'):]
    # 注释里提到 `a.px[b]` 是允许的（那是说明"不读"），这里只查**代码**：
    code_only = '\n'.join(ln.split('//')[0] for ln in else_part.splitlines())
    assert 'px[' not in code_only, 'else 分支里仍在读 px！'
    say('[自证] else 分支代码（去注释）里 `px[` 出现次数 = %d -> b>=bx 不读 a.px[b]'
        % code_only.count('px['))
    assert 'xe = a.n;' in code_only

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] build/_v235_build.log')
    return 0


if __name__ == '__main__':
    sys.exit(main())
