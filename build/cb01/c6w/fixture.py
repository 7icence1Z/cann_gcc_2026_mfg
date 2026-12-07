# -*- coding: utf-8 -*-
"""[v1360-c6w] 自建 fixture + 插桩计数（父包 vs 本包，同一份 shim 计数器）。

为什么自建：七门全绿 ≠ 机制被验证（AGENTS §9 红线 ⑳）。门禁全是 bn=1，且这套 shim 里
  `DataCopy*` / `SetValue` / `GetValue` 都带真计数器 ⇒ **不用改内核一个字节**就能读到
  「每查询真的执行了多少次向量 op / GatherMask / 屏障 / GM 标量存」。

用法:
  python -B build/cb01/c6w/fixture.py                 # 全部档
  python -B build/cb01/c6w/fixture.py --only=k16d2    # 单档

档位（判题 c6 形状：fp32 / D=2 / n<8192 / k<=18 / !seg / !fp16）：
  k16d2-n4097-r6    稀疏（几乎不填满 k）            n=4097  m=520
  k16d2-n4097-r40   中密（够填满 k=16）             n=4097  m=520
  k16d2-n8191-r175  稠密（判题 10~20% 命中率档）    n=8191  m=520
  k8d2-n4097-r40    k=8（本包 W 门的另一侧）        n=4097  m=520
  k16d2-n1025-r40   n 小于 4 个块                    n=1025  m=520
  k16d2-n4097-r0    r=0（整段空槽，陷阱③）          n=4097  m=520
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(ROOT, 'build', 'research', '2dtile', '_c6wfix')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKGS = [('parent', 'v940-c2vec', None),
        ('c6w', 'v1360-c6w', None),
        # 负对照：把 W 门整条关掉（只改内存里的源码串，不动 ops/ 任何文件）
        ('negctl', 'v1360-c6w', ('(kk & 7) == 0)', 'false)'))]

CASES = [
    ('k16d2-n4097-r6',   4097, 520, 2, 16,   6.0, 400),
    ('k16d2-n4097-r40',  4097, 520, 2, 16,  40.0, 400),
    ('k16d2-n8191-r175', 8191, 520, 2, 16, 175.0, 400),
    ('k8d2-n4097-r40',   4097, 520, 2,  8,  40.0, 400),
    ('k16d2-n1025-r40',  1025, 520, 2, 16,  40.0, 400),
    ('k16d2-n4097-r0',   4097, 520, 2, 16,   0.0, 400),
]


def compose(pkg, tag, patch=None):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    if patch:
        assert patch[0] in core, '负对照锚点没找到: %r' % (patch[0],)
        core = core.replace(patch[0], patch[1])
    parts = [
        '// 自动生成，勿手改（build/cb01/c6w/fixture.py）  %s %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    if os.path.exists(exe) and os.path.getmtime(exe) > os.path.getmtime(tu) - 2:
        return exe
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def destructive(ex_p):
    """破坏性对照：故意拆掉 W 的静默-WA 保障，fixture 必须报 DIFF，否则说明 fixture 是瞎的。
    注意：稠密档（每行都填满 16 槽、且在第一块就填满 ⇒ nbase 恒 0）让 BAD1/BAD2/BAD3 **全部隐形**，
    所以必须补测"留尾槽 / 空行 / nbase>0"的档 —— 这本身就是一条读数。"""
    PATCHES = [
        ('BAD1 尾槽不补 -1（陷阱② 部分命中 0<nh<k）',
         ('                if (cs < kk) {', '                if (false && cs < kk) {')),
        ('BAD2 全空行不补 -1（陷阱③ nh=0）',
         ('                if (cs == 0) {', '                if (false && cs == 0) {')),
        ('BAD3 不做 nbase 还原（点号错）',
         ('                Adds(sel, sel, (int32_t)nbase, (int32_t)nh);',
          '                (void)0;')),
    ]
    dcase = [('n8191-r60', 8191, 60.0), ('n8191-r12', 8191, 12.0), ('n8191-r1', 8191, 1.0)]
    base = {}
    for cn, n, r in dcase:
        seed = (zlib.crc32(cn.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(cn, n, 520, 2, 16, r, ign=False, dtype='f32', seed=seed,
                            same=False, half=400)
        o = os.path.join(OUTD, 'parent.%s.txt' % cn)
        rv_p, _e = ab.run(ex_p, c, o, 40)
        base[cn] = (rv_p.split() if rv_p else [], c)
    bad = []
    for label, patch in PATCHES:
        ex = compose('v1360-c6w', 'bad_' + label.split()[0], patch)
        caught = []
        for cn, n, r in dcase:
            bt, c = base[cn]
            o = os.path.join(OUTD, 'bad.%s.%s.txt' % (label.split()[0], cn))
            rv, err = ab.run(ex, c, o, 40)
            if rv is None:
                caught.append(cn + '(运行失败)')
                continue
            t = rv.split()
            diff = sum(1 for a, b in zip(bt, t) if a != b) + abs(len(bt) - len(t))
            if diff:
                caught.append('%s:%d' % (cn, diff))
        print('  %-46s 被抓住于 %s  ⇒ %s' % (label, (', '.join(caught) if caught else '无'),
                                          'DIFF ✓' if caught else 'SAME ✗ fixture 瞎了'))
        if not caught:
            bad.append(label)
    return bad


def main():
    only = None
    for a in sys.argv[1:]:
        if a.startswith('--only='):
            only = a.split('=', 1)[1]
    ex = {}
    # 父包内核 md5 用来钉死"计数出自哪一份源码"
    for tag, pkg, patch in PKGS:
        ex[tag] = compose(pkg, tag, patch)
        print('  编译 OK: %s (%s)' % (tag, pkg))
    print('')
    hdr = ('%-18s %-7s %9s %9s %9s %9s %9s %9s %9s' %
           ('case', 'col', 'vec/查询', 'cmp/查询', 'gmsk/查', 'bar/查询', 'get/查询', 'set/查询', 'dc/查询'))
    print(hdr)
    print('-' * len(hdr))
    rows = {}
    bad = []
    for (name, n, m, d, k, r, half) in CASES:
        if only and only not in name:
            continue
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32', seed=seed,
                            same=False, half=half)
        tok = {}
        for tag, _pkg, _p in PKGS:
            o = os.path.join(OUTD, '%s.%s.txt' % (tag, name))
            rv, err = ab.run(ex[tag], c, o, 40)
            if rv is None:
                print('  %-18s %-7s 运行失败 %s' % (name, tag, (err or '')[:80]))
                continue
            tok[tag] = rv.split()
            cnt = {}
            for line in (err or '').split('\n'):
                for w in line.split():
                    if '=' in w:
                        kk, vv = w.split('=', 1)
                        try:
                            cnt[kk] = int(vv)
                        except ValueError:
                            pass
            rows[(name, tag)] = cnt

            def q(key):
                return cnt.get(key, 0) / float(m)
            print('  %-18s %-7s %9.2f %9.2f %9.2f %9.2f %9.2f %9.2f %9.2f' %
                  (name, tag, q('vec'), q('cmp'), q('gmsk'), q('bar'),
                   q('get'), q('set'), q('dc')))
        # 负对照必须与父包逐 token 相同（W 门关掉 ⇒ 行为与父包逐字节一致）
        if 'parent' in tok and 'negctl' in tok:
            same = tok['parent'] == tok['negctl']
            if not same:
                bad.append(name)
            print('  %-18s %-7s 逐字节与父包相同: %s' % (name, 'negctl', same))
    print('')
    print('== 负对照结论: %s ==' % ('PASS 全部与父包逐 token 相同' if not bad
                                    else 'FAIL %r' % (bad,)))
    if not only or only in 'k16d2-n8191-r175':
        print('')
        print('== 破坏性对照（故意拆掉 W 的静默-WA 保障；fixture 必须 DIFF）==')
        dbad = destructive(ex['parent'])
        print('  ⇒ %s' % ('全部被抓住 PASS' if not dbad else 'FAIL %r' % (dbad,)))
    print('')
    print('== 每查询增量（c6w − parent），负数 = 本包少做 ==')
    for (name, _n, _m, _d, _k, _r, _h) in CASES:
        if only and only not in name:
            continue
        a = rows.get((name, 'parent'))
        b = rows.get((name, 'c6w'))
        if not a or not b:
            continue
        m = _m
        diffs = []
        for key in ('vec', 'cmp', 'gmsk', 'bar', 'get', 'set', 'dc', 'sf', 'wait'):
            diffs.append('%s %+0.2f' % (key, (b.get(key, 0) - a.get(key, 0)) / float(m)))
        print('  %-18s %s' % (name, '  '.join(diffs)))


main()
