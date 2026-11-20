"""造 v205-row1local 与 v206-localboth（都建在 **v202-faithful** 底座上，零炮）。

v205：5 处 row1 从全局 `j` 改成批内局部 `j - xb`（`xb` 就是函数参数；闭窗下 `xb == px[b]`）。
v206：v205 + 5 处 row0 从全局 `i` 改成批内局部 `i - yb`，并删掉 v202 那句只用于消警告的 `(void)yb;`。

纪律：LF 写入（newline='\\n'）；写完全部数 `\\r\\n` 必须 = 0；打印 md5 / numstat / 与底座逐字节相同的文件。
"""
import hashlib
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OPS = os.path.join(ROOT, 'ops', 'radius')
V202 = os.path.join(OPS, 'v202-faithful')
V115 = os.path.join(OPS, 'v115-suffixlocal')


def read_lf(path):
    with open(path, 'rb') as fh:
        return fh.read().decode('utf-8').replace('\r\n', '\n')


def write_lf(path, text):
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


def crlf(path):
    return open(path, 'rb').read().count(b'\r\n')


def fresh(dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(V202, dst)
    for name in ('NOTES.md', 'README.md'):
        p = os.path.join(dst, name)
        if os.path.exists(p):
            os.remove(p)
    return dst


# ---- v205：row1 = j - xb（5 处）--------------------------------------------
ROW1 = [
    ('                    o1[slot + cnt] = j + 0;\n',
     '                    o1[slot + cnt] = j + 0 - xb;   // [v205] row1 改成批内局部号 j - xb（下面 4 处同）\n'),
    ('                    o1[slot + cnt] = j + 1;\n',
     '                    o1[slot + cnt] = j + 1 - xb;\n'),
    ('                    o1[slot + cnt] = j + 2;\n',
     '                    o1[slot + cnt] = j + 2 - xb;\n'),
    ('                    o1[slot + cnt] = j + 3;\n',
     '                    o1[slot + cnt] = j + 3 - xb;\n'),
    ('                    o1[slot + cnt] = j;\n',
     '                    o1[slot + cnt] = j - xb;\n'),
]

# ---- v206：row0 = i - yb（5 处）+ 删掉 (void)yb; ----------------------------
ROW0_OLD = '                    o0[slot + cnt] = i;\n'
ROW0_NEW = ('                    o0[slot + cnt] = i - yb;   // [v206] row0 改成批内局部号 i - yb'
            '（下面 4 处同）\n')
VOID_YB = '    (void)yb;\n'


def build_v205():
    dst = fresh(os.path.join(OPS, 'v205-row1local'))
    src = read_lf(os.path.join(V202, 'op_kernel', 'radius.cpp'))
    for old, new in ROW1:
        n = src.count(old)
        assert n == 1, 'v205 锚点出现 %d 次（应为 1）: %r' % (n, old)
        src = src.replace(old, new)
    write_lf(os.path.join(dst, 'op_kernel', 'radius.cpp'), src)
    return dst


def build_v206():
    dst = fresh(os.path.join(OPS, 'v206-localboth'))
    src = read_lf(os.path.join(V115 if False else V202, 'op_kernel', 'radius.cpp'))
    for old, new in ROW1:
        assert src.count(old) == 1, 'v206 的 row1 锚点坏了: %r' % old
        src = src.replace(old, new)
    assert src.count(ROW0_OLD) == 5, 'v206 的 row0 锚点应出现 5 次，实际 %d' % src.count(ROW0_OLD)
    src = src.replace(ROW0_OLD, ROW0_NEW)
    assert src.count(VOID_YB) == 1, 'v206 找不到 (void)yb; 行'
    src = src.replace(VOID_YB, '')
    write_lf(os.path.join(dst, 'op_kernel', 'radius.cpp'), src)
    return dst


def numstat(a, b):
    r = subprocess.run(['git', 'diff', '--no-index', '--numstat', a, b],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return (r.stdout or '').strip().split('\t')[:2]


def report(tag, dst, base):
    print('== %s' % tag)
    files = []
    for dp, _, fns in os.walk(dst):
        for fn in fns:
            files.append(os.path.join(dp, fn))
    bad = [(os.path.basename(f), crlf(f)) for f in files if crlf(f)]
    k = os.path.join(dst, 'op_kernel', 'radius.cpp')
    print('  文件数 %d，CRLF 非 0：%s' % (len(files), bad if bad else '无'))
    print('  kernel %d B  md5=%s  CRLF=%d' % (os.path.getsize(k), md5(k), crlf(k)))
    for name in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h',
                 'op_kernel/tiling_key_radius.h'):
        p = os.path.join(dst, *name.split('/'))
        q = os.path.join(base, *name.split('/'))
        print('  %-34s %s' % (name, '与底座逐字节相同' if md5(p) == md5(q) else '不同!'))
    print('  numstat vs v202-faithful : %s' % ' '.join(
        numstat(os.path.join(V202, 'op_kernel', 'radius.cpp'), k)))
    print('  numstat vs v115-suffixlocal: %s' % ' '.join(
        numstat(os.path.join(V115, 'op_kernel', 'radius.cpp'), k)))
    print()


if __name__ == '__main__':
    d5 = build_v205()
    report('v205-row1local（底座 v202）', d5, V202)
    d6 = build_v206()
    report('v206-localboth（底座 v205 = v202 + row1 局部）', d6, V202)
    print('  v206 numstat vs v205-row1local: %s' % ' '.join(
        numstat(os.path.join(OPS, 'v205-row1local', 'op_kernel', 'radius.cpp'),
                os.path.join(d6, 'op_kernel', 'radius.cpp'))))
    sys.exit(0)
