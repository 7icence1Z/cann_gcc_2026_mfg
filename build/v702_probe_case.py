# -*- coding: utf-8 -*-
"""v702 补充用例 + 分支计数（只证语义与**命中**，不证性能）。

为什么需要它：`build/_suite_vec.py` 的 29 例里进 v701 双行分支的只有 5 例
（`n4097-d3-k64` / `n16385-d2-k32` / `fullk8-d2-n4097` / `ign-d2-n1025` / `f16-d3-n4097-k32`），
而 [v702] 把融合宽度 2 -> 3 ⇒ 必须证明：① 三行分支**真的进去**（否则 29 例 PASS 对它零信息）；
② 进去之后与标量链**逐字节相同**（含 D=3 / fp16 / r=0 / ign 开与关 / k=64 / k=128 / NB=512 档）。

做法：把包内 kernel **原文读入**、在三个锚点上注入计数器后写进本目录（不改包），
再用同一套 shim / driver 编 A 列（不定义 RADIUS_HAVE_VEC = 逐查询标量链）与 B 列（向量臂），
逐字节对拍；B 列的计数器由 TU 末尾的静态析构函数在退出时打到 stderr。
注入的三个点（包内行号见 NOTES §唯一变量）：
  anchor1  `// 主扫描。返回 false = ...`             → 文件作用域计数器
  anchor2  `const uint32_t al  = ...`                 → 每个点块 +1（blocks）
  anchor3  `const uint32_t lanes = (uint32_t)(T * ...` → 每次融合决策按 T 计数

用法：python -X utf8 -B build\\v702_probe_case.py
输出：build/v702_probe/（本脚本自建目录，不碰 build/research/2dtile/_suite）
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
PKG = 'v702-q3way'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'v702_probe')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ---------------- 注入计数器（只在本目录的副本里；包内文件一个字节不动） ----------------
# ⚠️ 计数器**必须声明在 CORE 段之前**：包内 L519 是 `#ifdef RADIUS_HAVE_VEC`，整个
#   `RadiusGridScan` 都在那个条件里 ⇒ 在核内声明计数器的话，A 列（不定义那个宏）会把声明
#   一起吃掉，而 TU 末尾的析构函数仍然活着 ⇒ `'g_v702_T' was not declared in this scope`。
PROBE = os.path.join(OUTD, '_kernel_probe.cpp')

PRE = ('static long long g_v702_T[4] = {0, 0, 0, 0};   // [probe] 融合决策次数（下标 = T）\n'
       'static long long g_v702_blk = 0;               // [probe] 点块数')

A2 = '            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐'
A2_NEW = A2 + '\n            ++g_v702_blk;   // [probe]'

A3 = '                    const uint32_t lanes = (uint32_t)(T * (int64_t)al);'
A3_NEW = '                    ++g_v702_T[T];   // [probe]\n' + A3

DUMP = r'''
// [v702 probe] TU 末尾的静态析构：main 返回后把计数器打到 stderr
struct V702ProbeDump {
    ~V702ProbeDump() {
        fprintf(stderr, "V702 T1=%lld T2=%lld T3=%lld blocks=%lld\n",
                g_v702_T[1], g_v702_T[2], g_v702_T[3], g_v702_blk);
    }
};
static V702ProbeDump g_v702_probe_dump;
'''


def make_probe_kernel():
    with io.open(KERNEL, encoding='utf-8') as f:
        src = f.read()
    for anchor in (A2, A3):
        assert src.count(anchor) == 1, '锚点不唯一/缺失: %r' % anchor[:40]
    src = src.replace(A2, A2_NEW, 1).replace(A3, A3_NEW, 1)
    with io.open(PROBE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    return PROBE


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(PROBE)
    parts = [
        '// 自动生成，勿手改（build/v702_probe_case.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        PRE, core, DUMP, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


# name                          n      m     d  k    r      dtype  ign   same  half
CASES = [
    # ---- D=2 / fp32 / k=64 / n=20000：整块 9 个 + 尾块，nslot=64*64=4096 > 1000 ⇒ 三行分支 ----
    ('p-n20000-d2-k64-sparse',  20000, 64,   2, 64,  6.0,   'f32', False, False, 400),
    ('p-n20000-d2-k64-dense',   20000, 64,   2, 64,  2.0,   'f32', False, False, 4),
    ('p-n20000-d2-k64-r100',    20000, 64,   2, 64,  100.0, 'f32', False, False, 4),   # 顶满 K ⇒ 组内早退
    ('p-n20000-d2-k64-r0',      20000, 64,   2, 64,  0.0,   'f32', False, False, 400),
    # ign 开（同一点集 ⇒ 自剔除逐槽生效；n=m=4000 ⇒ 1 整块 + 1 尾块）
    ('p-n4000-d2-k64-ign',      4000,  4000, 2, 64,  6.0,   'f32', True,  True,  400),
    # ---- D=2 / fp32 / k=128 ----
    ('p-n20000-d2-k128-sparse', 20000, 64,   2, 128, 6.0,   'f32', False, False, 400),
    ('p-n20000-d2-k128-r100',   20000, 64,   2, 128, 100.0, 'f32', False, False, 4),
    # ---- D=3 / fp16 ----
    ('p-n20000-d3-f16-sparse',  20000, 64,   3, 32,  6.0,   'f16', False, False, 400),
    ('p-n20000-d3-f16-dense',   20000, 64,   3, 32,  2.0,   'f16', False, False, 4),
    ('p-n20000-d3-f16-r0',      20000, 64,   3, 32,  0.0,   'f16', False, False, 400),
    ('p-n4000-d3-f16-ign',      4000,  4000, 3, 32,  6.0,   'f16', True,  True,  400),
    # ---- NB=512 档（D=2 ∧ fp32 ∧ k<64 ⇒ c6 形态）----
    ('p-n20000-d2-k32-nb512',   20000, 64,   2, 32,  6.0,   'f32', False, False, 400),
    # ---- 组边界：m=35 ⇒ 11 组三行 + 1 组两行（T=2 真的被走到）----
    ('p-n20000-d2-k64-m35',     20000, 35,   2, 64,  6.0,   'f32', False, False, 400),
    # ---- 组内饱和：k=8 + r=100 ⇒ 第一块就把 K 顶满 ⇒ 后续 qfl!=0 打断分组 ----
    ('p-n20000-d2-k8-r100',     20000, 64,   2, 8,   100.0, 'f32', False, False, 4),
    ('p-n4097-d2-k16-ign',      4097,  4097, 2, 16,  6.0,   'f32', True,  True,  400),
    # ---- 复跑套件里那 3 个"其实进了双行分支"的用例（同参数），确认现在走三行 ----
    ('p-suite-n4097-d3-k64',    4097,  40,   3, 64,  6.0,   'f32', False, False, 400),
    ('p-suite-n16385-d2-k32',   16385, 33,   2, 32,  6.0,   'f32', False, False, 400),
    ('p-suite-f16-d3-n4097-k32', 4097, 97,   3, 32,  6.0,   'f16', False, False, 400),
]


def main():
    print('== v702 补充用例（注入计数器的副本）  (%d 个 × 2 列) ==' % len(CASES))
    make_probe_kernel()
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    hit = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, 1)
        rB, eB = ab.run(exB, c, oB, 1)
        st = {}
        mt = re.search(r'V702 T1=(\d+) T2=(\d+) T3=(\d+) blocks=(\d+)', eB or '')
        if mt:
            st = dict(zip(('T1', 'T2', 'T3', 'blocks'), (int(x) for x in mt.groups())))
        cnt = ('T1=%-5d T2=%-5d T3=%-5d blocks=%-3d' % tuple(st[k] for k in ('T1', 'T2', 'T3', 'blocks'))
               if st else '(无计数)')
        if rA is None or rB is None:
            print('  %-26s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        okb = (rA == rB)
        if not okb:
            bad += 1
        if st.get('T3', 0) > 0:
            hit += 1
        print('  %-26s A==B: %-5s 字节=%-8d %s%s'
              % (name, okb, len(rA), cnt, '' if okb else '  <== A/B 不一致'))
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)   三行分支命中 %d/%d'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES), hit, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
