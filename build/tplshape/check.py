# -*- coding: utf-8 -*-
"""v2516-tplshape 交付自检（不写仓库任何既有文件）。

跑法：python -B build/tplshape/check.py
输出：① 四个源文件的 bytes/lines/md5 + 换行/控制字符体检 ② tiling key 轴与键数
      ③ 与父包 v2474-t4tab 的 kernel 逐行 diff（新增行必须落在 SPH 门内）
"""
import difflib
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2516-tplshape'
PAR = 'v2474-t4tab'
FILES = ['NOTES.md', 'op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def fitness(path):
    t = read(path)
    b = t.encode('utf-8')
    crlf = t.count('\r\n')
    lf = t.count('\n')
    bare_cr = t.count('\r') - crlf
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    bad = t.count('\ufffd')
    md5 = hashlib.md5(b).hexdigest()
    return dict(bytes=len(b), lf=lf, crlf=crlf, bare_cr=bare_cr,
                ctrl=len(ctrl), ufffd=bad, md5=md5)


def main():
    print('=' * 100)
    print('① 文件体检（算子侧 5 个文件；提交只上传 4 个源码，NOTES.md 不上传）')
    print('=' * 100)
    print('%-34s %8s %6s %5s %5s %5s %5s  %s'
          % ('file', 'bytes', 'lines', 'CRLF', 'bCR', 'ctrl', 'U+FFFD', 'md5'))
    tot = 0
    for rel in FILES:
        p = os.path.join(ROOT, 'ops', 'radius', PKG, rel)
        f = fitness(p)
        if rel.endswith('.cpp') or rel.endswith('.h'):
            tot += f['bytes']
        print('%-34s %8d %6d %5d %5d %5d %5d  %s'
              % (rel, f['bytes'], f['lf'], f['crlf'], f['bare_cr'],
                 f['ctrl'], f['ufffd'], f['md5']))
    print('-' * 100)
    print('四个源码合计 = %d B（%.1f KB）；红线 390 KB = %d B ⇒ 余量 %d B'
          % (tot, tot / 1024.0, 390 * 1024, 390 * 1024 - tot))
    par_tot = sum(os.path.getsize(os.path.join(ROOT, 'ops', 'radius', PAR, r))
                  for r in FILES[1:])
    print('父包同名四个源码合计 = %d B ⇒ 本包净增 %d B（+%.2f%%）'
          % (par_tot, tot - par_tot, 100.0 * (tot - par_tot) / par_tot))

    print()
    print('=' * 100)
    print('② tiling key 轴与键数（AST 层面的静态核对，不代表编译通过）')
    print('=' * 100)
    tk = read(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'tiling_key_radius.h'))
    decl = re.search(r'ASCENDC_TPL_ARGS_DECL\((.*?)\);', tk, re.S).group(1)
    print('ARGS_DECL 轴序列：')
    for i, m in enumerate(re.finditer(r'ASCENDC_TPL_(\w+)_DECL\(([^)]*)\)', decl), 1):
        print('   轴%d  %-9s %s' % (i, m.group(1), m.group(2)))
    sels = re.findall(r'ASCENDC_TPL_ARGS_SEL\((.*?)\n    \),', tk, re.S)
    nkeys = 0
    print('SEL 块 %d 个：' % len(sels))
    for i, s in enumerate(sels, 1):
        n = 1
        vals = []
        for m in re.finditer(r'ASCENDC_TPL_(\w+)_SEL\((.*?)\)', s, re.S):
            v = [x.strip() for x in m.group(2).split(',')]
            vals.append('%s=%s' % (v[0], '/'.join(v[1:])))
            if m.group(1) in ('DATATYPE', 'BOOL'):
                n *= max(1, len(v) - 1)
            elif m.group(1) in ('UINT', 'INT'):
                # 形如 `NAME, ASCENDC_TPL_UI_LIST, v0, v1, ...` ⇒ 值个数 = len - 2
                nv = len(v) - 2 if 'ASCENDC_TPL_UI_LIST' in v else len(v) - 1
                n *= max(1, nv)
        nkeys += n
        print('   (%d) %-58s ⇒ %d 键' % (i, '  '.join(vals), n))
    print('-' * 100)
    print('合计 %d 键（期望 10）  %s' % (nkeys, 'OK' if nkeys == 10 else '**MISMATCH**'))
    illegal = ('SMALL_US=1' in tk) and bool(re.search(
        r'BOOL_SEL\(SMALL_US, 1\),\s*ASCENDC_TPL_BOOL_SEL\(USE_CSR, 1\)', tk))
    print('SMALL_US=1 ∧ USE_CSR=1 是否被误生成：%s（必须 False）' % illegal)

    print()
    print('=' * 100)
    print('③ 与父包 kernel 的 diff：新增行必须全部落在 SPH 门/预载块内')
    print('=' * 100)
    a = read(os.path.join(ROOT, 'ops', 'radius', PAR, 'op_kernel', 'radius.cpp'))
    b = read(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    al, bl = a.split('\n'), b.split('\n')
    add = dele = chg = 0
    hunks = []
    sm = difflib.SequenceMatcher(None, al, bl, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        if tag == 'insert':
            add += j2 - j1
        elif tag == 'delete':
            dele += i2 - i1
        else:
            chg += max(i2 - i1, j2 - j1)
        hunks.append((tag, i1 + 1, i2, j1 + 1, j2, bl[j1:j2]))
    print('插入 %d 行 / 删除 %d 行 / 替换涉及的 max %d 行 / 变更块 %d 个'
          % (add, dele, chg, len(hunks)))
    for tag, i1, i2, j1, j2, body in hunks:
        print('-' * 100)
        print('[%s] 父包 L%d-%d ⇒ 本包 L%d-%d（%d 行）'
              % (tag, i1, i2, j1, j2, len(body)))
        for ln, s in enumerate(body, j1):
            if ln - j1 < 6 or len(body) <= 8:
                print('   %5d| %s' % (ln, s))
        if len(body) > 8:
            print('   ...（中略 %d 行，全文见 build/tplshape/kernel.diff）' % (len(body) - 6))

    out = os.path.join(ROOT, 'build', 'tplshape')
    with io.open(os.path.join(out, 'kernel.diff'), 'w', encoding='utf-8', newline='\n') as f:
        for s in difflib.unified_diff(al, bl, fromfile='v2474-t4tab/op_kernel/radius.cpp',
                                      tofile='v2516-tplshape/op_kernel/radius.cpp',
                                      lineterm='', n=6):
            f.write(s + '\n')
        for h in ('op_host/radius.cpp', 'op_kernel/tiling_key_radius.h'):
            aa = read(os.path.join(ROOT, 'ops', 'radius', PAR, h))
            bb = read(os.path.join(ROOT, 'ops', 'radius', PKG, h))
            f.write('\n')
            for s in difflib.unified_diff(aa.split('\n'), bb.split('\n'),
                                          fromfile='v2474-t4tab/' + h,
                                          tofile='v2516-tplshape/' + h, lineterm='', n=6):
                f.write(s + '\n')
    print('=' * 100)
    print('diff 全文已写 build/tplshape/kernel.diff')


if __name__ == '__main__':
    main()
