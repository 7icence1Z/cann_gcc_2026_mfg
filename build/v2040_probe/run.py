# -*- coding: utf-8 -*-
"""[v2040] 定向对拍 + 机制触发计数（**本地探针，不是常设门禁**）。

用法：python -X utf8 -B build/v2040_probe/run.py

做三件事：
  1. 用 `build/v2035_us4_body/suite_us4_sort.py` 的 compose() 造 REF / B / T 三列 exe
     （T = SMALL_US == true，判题机上 µs 四格跑的就是它）；
  2. 跑一组**手写 px/py** 的定向用例（含 seg 多批、n=2032/2048 边界、k%8/k%4 三档），
     判据 REF == B == T 逐字节；
  3. 用同一份内核的**插桩副本**再编一次 T 列，读 stderr 里的 `[SEG]` / `[SMD]` 计数，
     给出「`RadiusSmallDirectSeg` 到底跑没跑 / 走了①②③哪个落盘支」的覆盖表。

⚠️ 插桩只改本地副本（`build/v2040_probe/`），交付包 `ops/radius/v2040-us4-slim/`
   一个字节都不动（本脚本跑完会核对 md5 不变）。
"""
import hashlib
import io
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PKG = 'v2040-us4-slim'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
sys.stdout.reconfigure(encoding='utf-8')

# ---- 1. 载入（不执行 main 的）suite_us4_sort.py ----
sys.argv = ['run.py', PKG]
src = io.open(os.path.join(ROOT, 'build', 'v2035_us4_body', 'suite_us4_sort.py'),
              encoding='utf-8').read()
src = src.replace('sys.exit(main())', 'pass')
su = types.ModuleType('su_us4')
su.__dict__['__name__'] = 'su_us4'
su.__dict__['__file__'] = os.path.join(ROOT, 'build', 'v2035_us4_body', 'suite_us4_sort.py')
exec(compile(src, 'suite_us4_sort.py', 'exec'), su.__dict__)
ab = su.ab

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
su.OUTD = OUTD
su.ab.CASE = os.path.join(OUTD, '_case_probe.txt')

MD5 = hashlib.md5(open(KERNEL, 'rb').read()).hexdigest()

# ---- 2. 定向用例矩阵（全部显式 px/py；r/half 两档密度）----
#    px/py 端点按题面 L267/L268 钉死：px[0]=0, px[bx]=n, py[0]=0, py[by]=m
def px_of(n, bx):
    return [int(round(n * i / bx)) for i in range(bx + 1)]


def py_of(m, by):
    return [int(round(m * i / by)) for i in range(by + 1)]


CASES = []


def add(name, n, m, d, k, r, dt, ign, half, bx, by, bns):
    CASES.append((name, n, m, d, k, r, dt, ign, half,
                  px_of(n, bx), py_of(m, by), bns))


# --- seg（bx>1 / by>1）档：专门喂 `RadiusSmallDirectSeg` 的三档 k ---
add('seg-d2-k16-bx2-dense', 512, 40, 2, 16, 100.0, 'f32', False, 4, 2, 1, (1, 20))
add('seg-d2-k16-bx2-sparse', 512, 40, 2, 16, 2.0, 'f32', False, 400, 2, 1, (20,))
add('seg-d2-k20-bx2-dense', 512, 40, 2, 20, 100.0, 'f32', False, 4, 2, 1, (20,))
add('seg-d2-k25-bx2-dense', 512, 40, 2, 25, 100.0, 'f32', False, 4, 2, 1, (20,))
add('seg-d2-k16-bx3-by2', 1024, 40, 2, 16, 100.0, 'f32', False, 4, 3, 2, (20,))
add('seg-d2-k16-ign', 512, 512, 2, 16, 100.0, 'f32', True, 4, 2, 2, (20,))
add('seg-d2-k16-n2032', 2032, 40, 2, 16, 100.0, 'f32', False, 4, 2, 1, (20,))
add('seg-d2-k16-n2048', 2048, 40, 2, 16, 100.0, 'f32', False, 4, 2, 1, (20,))
add('seg-d2-k17-n448', 448, 40, 2, 17, 100.0, 'f32', False, 4, 2, 1, (20,))
add('seg-f16-k16-bx2', 512, 40, 2, 16, 100.0, 'f16', False, 4, 2, 1, (20,))
add('seg-d3-k16-bx2', 512, 40, 3, 16, 100.0, 'f32', False, 4, 2, 1, (20,))
add('seg-r0-k16-bx2', 512, 40, 2, 16, 0.0, 'f32', False, 4, 2, 1, (20,))
# --- 单批（bx=by=1）档：c1/c7/c8 的判题 profile ---
add('c1prof-d3-n448-m75-k32', 448, 75, 3, 32, 100.0, 'f32', False, 4, 1, 1, (20,))
add('c1prof-d3-n448-m75-k32-ign', 448, 448, 3, 32, 100.0, 'f32', True, 4, 1, 1, (20,))
add('c7prof-f16-d3-n2048-k32', 2048, 75, 3, 32, 100.0, 'f16', False, 4, 1, 1, (20,))
add('c8prof-f16-d2-by3-k17', 1024, 40, 2, 17, 100.0, 'f16', False, 4, 1, 3, (20,))
add('c8prof-f16-d2-by3-k19', 1024, 40, 2, 19, 100.0, 'f16', False, 4, 1, 3, (20,))

print('== [1/3] 编三列（内核 md5 = %s）==' % MD5)
ex = {'REF': su.compose('REF'), 'B': su.compose('B'), 'T': su.compose('T')}

print('')
print('== [2/3] 定向对拍 %d 用例 × 各自 bn ==' % len(CASES))
bad, jobs = 0, 0
for (name, n, m, d, k, r, dt, ign, half, px, py, bns) in CASES:
    c = su.mkcase(n, m, d, k, r, dt, ign, half, px, py, name)
    for bn in bns:
        jobs += 1
        outs = {}
        for col in ('REF', 'B', 'T'):
            o = os.path.join(OUTD, '%s.%s.%s.txt' % (name, bn, col))
            rr, ee = ab.run(ex[col], c, o, bn)
            if rr is None:
                print('  %-34s bn=%-2d %s 列失败: %s' % (name, bn, col, ee))
                outs = None
                break
            outs[col] = rr
        if not outs:
            bad += 1
            continue
        ok = outs['REF'] == outs['B'] == outs['T']
        note = ''
        if not ok:
            bad += 1
            for a, b in (('REF', 'B'), ('B', 'T')):
                if outs[a] != outs[b]:
                    ta, tb = ab.toks(outs[a]), ab.toks(outs[b])
                    p = next((i for i in range(min(len(ta), len(tb))) if ta[i] != tb[i]),
                             min(len(ta), len(tb)))
                    note += ' %s!=%s@%d' % (a, b, p)
        print('  %-34s bn=%-2d REF==B==T: %-5s%s' % (name, bn, ok, note))

# ---- 3. 插桩副本：覆盖计数 ----
print('')
print('== [3/3] 插桩覆盖计数（只改本地副本）==')


def instrument(text):
    tag = '    std::fprintf(stderr, "[SEG] F:%s\\n"); '
    reps = [
        ("    if constexpr (DD != 2 || FP16) { return false; }",
         '    std::fprintf(stderr, "[SEGTRY] seg=%d bx=%d by=%d n=%d k=%d qs=%d..%d\\n",'
         ' (int)a.seg, (int)a.bx, (int)a.by, (int)a.n, (int)a.k, (int)qs0, (int)qs1);\n'
         '    if constexpr (DD != 2 || FP16) { std::fprintf(stderr, "[SEG] F:dtype\\n"); return false; }'),
        ("    if (!a.seg || a.bx < 2 || a.bx > 64 || a.by < 1 || qs1 <= qs0) { return false; }",
         '    if (!a.seg || a.bx < 2 || a.bx > 64 || a.by < 1 || qs1 <= qs0)'
         ' { std::fprintf(stderr, "[SEG] F:shape\\n"); return false; }'),
        ("    if (a.n < 64 || a.n > 2032) { return false; }",
         '    if (a.n < 64 || a.n > 2032) { std::fprintf(stderr, "[SEG] F:n\\n"); return false; }'),
        ("    if (kk <= 0 || kk > 64) { return false; }",
         '    if (kk <= 0 || kk > 64) { std::fprintf(stderr, "[SEG] F:k\\n"); return false; }'),
        ("    if (cap < 1) { return false; }",
         '    if (cap < 1) { std::fprintf(stderr, "[SEG] F:cap\\n"); return false; }'),
        ("                return false;                               // 部分行已写也无害：上层回落的臂整行重写",
         '                std::fprintf(stderr, "[SEG] F:inner\\n");'
         '                return false;                               // 部分行已写也无害：上层回落的臂整行重写'),
    ]
    for old, new in reps:
        assert text.count(old) == 1, old[:60]
        text = text.replace(old, new)
    # 成功计数：Seg 的循环末尾
    old = ("        }\n    }\n    return true;\n}\n#endif  // RADIUS_HAVE_VEC")
    assert text.count(old) == 1, 'seg tail'
    text = text.replace(old, '        }\n    }\n    std::fprintf(stderr, "[SEGOK]\\n");\n'
                              '    return true;\n}\n#endif  // RADIUS_HAVE_VEC')
    # RadiusSmallDirect 早退闸逐个打标签
    gates = [
        ('G1', "        return false;\n    }\n    const int64_t sLo = qs0 * kk;"),
        ('G5', "        if (nq > 16) { return false; }"),
        ('G6', "        if (tot8 > 1024) { return false; }"),
        ('G2', "    if (((kk & 7) == 0) && !fastW) {\n        return false;"),
        ('G3', "    if (fastW && ((((uint64_t)(uintptr_t)p0) & 31u) != 0u ||"),
        ('G4', "    if (seamBad && !rowW) { return false; }   //"),
        ('G7', "    if ((rbRot > 0) && !rot) { return false; }"),
        ('G8', "    if (rbR > 0 && n > 2032) { return false; }"),
    ]
    for tag_, old_ in gates:
        assert text.count(old_) == 1, old_
        text = text.replace(old_, '    { std::fprintf(stderr, "[SMD] ' + tag_ +
                          ' qs=%d..%d n=%d bx=%d k=%d ef=%d seg=%d\\n",'
                          ' (int)qs0, (int)qs1, (int)a.n, (int)a.bx, (int)a.k,'
                          ' (int)(entryFull ? 1 : 0), (int)(a.seg ? 1 : 0)); }\n' + old_)
    # RadiusSmallDirect 落盘支
    old = "    const bool rowW = (kk8 != kk) && ((kk & 3u) == 0u) && seamBad;"
    assert text.count(old) == 1
    text = text.replace(old, old + '\n    std::fprintf(stderr, "[SMD] kk=%d kk8=%d rowW=%d seam=%d\\n",'
                                         ' (int)kk, (int)kk8, (int)rowW, (int)seamBad);')
    for tag2, old2 in (
            ('L1', "    if (kk8 == kk) {\n    //   [v2040 · 机身瘦身 S2]"),
            ('L2', "    //   ---- ② `kk8 != kk`：压实落盘 ----"),
            ('L3', "    if (rowW) {\n        //   ---- ③ [v2035]")):
        assert text.count(old2) == 1, old2
        text = text.replace(old2, '    std::fprintf(stderr, "[SMD] %s\\n");\n%s' % (tag2, old2))
    # 需要 <cstdio>
    text = '#include <cstdio>\n' + text
    return text


probe_src = os.path.join(HERE, 'radius_probe.cpp')
with io.open(KERNEL, encoding='utf-8') as f:
    orig = f.read()
with io.open(probe_src, 'w', encoding='utf-8', newline='\n') as f:
    f.write(instrument(orig))

su.KERNEL = probe_src
su.PKG = 'v2040probe'
OUTD2 = os.path.join(HERE, '_out_probe')
os.makedirs(OUTD2, exist_ok=True)
su.OUTD = OUTD2
exe_p = su.compose('T')

COVER = ('seg-d2-k16-bx2-dense', 'seg-d2-k20-bx2-dense', 'seg-d2-k25-bx2-dense',
         'c1prof-d3-n448-m75-k32', 'c7prof-f16-d3-n2048-k32', 'c8prof-f16-d2-by3-k17')
for (name, n, m, d, k, r, dt, ign, half, px, py, bns) in CASES:
    if name not in COVER:
        continue
    c = su.mkcase(n, m, d, k, r, dt, ign, half, px, py, name)
    o = os.path.join(OUTD2, '%s.T.txt' % name)
    rr, ee = ab.run(exe_p, c, o, 20)
    lines = [l for l in ee.split('\n') if l.startswith('[')]
    ntry = sum(1 for l in lines if l.startswith('[SEGTRY]'))
    nok = sum(1 for l in lines if l.startswith('[SEGOK]'))
    why = sorted(set(l for l in lines if l.startswith('[SEG] F')))
    l1 = sum(1 for l in lines if l == '[SMD] L1')
    l2 = sum(1 for l in lines if l == '[SMD] L2')
    l3 = sum(1 for l in lines if l == '[SMD] L3')
    same = (rr == outs.get('T')) if rr else False
    gg = sorted(set(l.split()[1] for l in lines if l.startswith('[SMD] G')))
    print('  %-30s SEGTRY=%-3d SEGOK=%-3d  L1=%-3d L2=%-3d L3=%-3d  %s | gates=%s'
          % (name, ntry, nok, l1, l2, l3, ' '.join(why[:4]), ','.join(gg)))
    for l in lines[:6]:
        print('       ' + l)

print('')
print('内核 md5 复核：%s  %s' % (hashlib.md5(open(KERNEL, 'rb').read()).hexdigest(),
                              'UNCHANGED' if hashlib.md5(open(KERNEL, 'rb').read()).hexdigest() == MD5
                              else 'CHANGED!!'))
print('RESULT: %s   (%d 处不一致 / %d 次对拍)' % ('PASS' if bad == 0 else 'FAIL', bad, jobs))
sys.exit(0 if bad == 0 else 1)
