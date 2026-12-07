# -*- coding: utf-8 -*-
"""v1961-c4-novs 的**唯一变量专用**门禁：`bn=40` 判题拓扑 + 机制插桩。

## 为什么要单独一个脚本（`AGENTS.md` §9 第 ⑳ 条）

`build/_suite_vec.py`(29) / `_suite_cells.py`(8) / `_suite_seg.py`(13) / `v1032_pc.py`(40) 全部跑 `bn=1`：
`bn=1` 时一个进程只相当于**一个核**，`a.q0 == 0`、`a.q1 == m`。本包两处改动都是**每核/每分组**触发的：

* 机制 A（`ignSame == 1` 的零 V→S 自身剔除）只在 `ignSame == 1` **且** `fastOk` 的组里跑；
* 机制 B（批写宽度 `qb = 512/kk`）是**每核每分组的批数**，`bn=1` 下批数减半也看不出来"40 个核都吃到了"。

所以本脚本：

1. 跑 **`bn=40`**（判题机 ms 四格真实拓扑，`blockDim = min(AIV, m) = 40`）；
2. 插桩记 `a.q0` 去重集合 ⇒ 打印 `cores=`，要求 **== 40**；
3. 插桩记 `Σnq` ⇒ **每条查询恰好属于一个空间格** ⇒ 快路收到的 `nq` 之和必须**逐位等于 `m`**；
4. 插桩记 `ign`（机制 A 的逐查询执行次数）⇒ `ignSame == 1` 时必须 **`== m`**、`== 0` 时必须 **`== 0`**；
5. 插桩记 `batch`（机制 B 的批迭代次数）⇒ 必须落在 `qb = 512/kk` 推出来的区间里，且**远小于**父包
   `qb = 8` 时的批数（每个用例的日志行里把父亲那个数并排打出来）。

## 三列 + 一列负向对照

| 列 | 定义 | 期望 |
|---|---|---|
| `REF` | 同一份 kernel，**不给** `RADIUS_HAVE_VEC` ⇒ 出厂逐查询标量链 `RadiusScanQuery` | 金标准 |
| `B`   | 给 `RADIUS_HAVE_VEC` ⇒ cells 臂（含本包机制 A + B） | **与 REF 逐字节相同** |
| `NEG` | 同 `B`，但把三处常量改坏（`i+1→i+2`、预填 `-1→-2`、剔除链 `-1.0f→0.0f`） | 走快路的用例**必须**与 REF 不同；回落用例**必须**与 REF 相同 |

`NEG` 列同时证明三件事：① 对拍器有分辨力；② 机制 A 那段**真的被执行**（改了它的常量必现差异）；
③ 回落路径（中途 flush 的组）**没有**被本包碰到。

## 用例（判题 c4 / c5 形状 × 三密度 × `ignore_same_index`）

判题机分箱（`v534-nruler`，`[REAL PLATFORM]`）：**c4 `n ∈ [16384,24576)`、c5 `n ∈ [57344,65536)`**；
c5 `m ≈ 5.1e3`（`v438-pchunk`）。c4/c5 都是单批（`bx == by == 1`）、`D = 2/3`、`fp32/fp16`。

### ⚠️ 关于 `ignSame == 1` 的形状（本包的靶子）

c4 的判题格**带 `ignore_same_index = 1`**（这正是父包 `v1942` 拿不到 c4 的唯一原因：它的 `fastOk` 门
把 `ignSame != 0` 一律关掉）。但契约要求 `j == i` **只在 x 与 y 是同一个点集时才成立**
（`data/statements.md` L279），而判题 c4 的 `m`（≈1.6e4）**不等于** `n`（≈2.0e4）⇒ 用 `same=True`
（`n == m`）造用例会偏离靶形状。本脚本因此**自己拼 case**：`y = x[:m]`（取前 `m` 个点当查询点），
于是 `j == i` 恰好是"查询点自己"，`d2 = 0` 一定命中 ⇒ 剔除对不对**直接由输出逐字节暴露**，
而 `n != m` 与判题 c4 的形状一致。`ab.case_of` 在 `same=True` 时硬断言 `n == m`，所以这里绕开它。

用法: python -X utf8 -B build/v1961_c4novs/test_v1961.py
"""
import importlib.util
import io
import math
import os
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1961-c4-novs'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
#   对照组：`$env:V1961_KERNEL = "ops\radius\v1942-cells-novs\op_kernel\radius.cpp"` 可以拿**父包**
#   的同一份 kernel 跑同一批用例（只用来比分组数 / Σnq 这类与门无关的量，父包 `fast` 必为 0）。
if os.environ.get('V1961_KERNEL'):
    KERNEL = os.path.join(ROOT, os.environ['V1961_KERNEL'])
    PKG = 'parent-v1942'
BN = 40

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case.txt')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def qb_of(k):
    """本包 `RadiusCellExactFast` 里的 `qb` 公式（机制 B）。"""
    qb = (512 // k) if 0 < k <= 32 else 8
    return max(1, min(32, qb))


# name            n      m     D  k   r     dtype  ign  half  want      备注
CASES = [
    # ===== 靶子：c4 形状 + ignSame == 1（y = x[:m]，n != m）· k ∈ {8,16,32} × 三密度 =====
    ('c4i-k8-rsparse',   20000, 16384, 2,  8,  0.1,  'f32', True,  400, 'fast-ign'),
    ('c4i-k8-rmed',      20000, 16384, 2,  8,  5.0,  'f32', True,  400, 'fast-ign'),
    ('c4i-k8-rdense',    20000, 16384, 2,  8, 20.0,  'f32', True,  400, 'fast-ign'),
    ('c4i-k16-rsparse',  20000, 16384, 2, 16,  0.1,  'f32', True,  400, 'fast-ign'),
    ('c4i-k16-rmed',     20000, 16384, 2, 16,  5.0,  'f32', True,  400, 'fast-ign'),
    ('c4i-k16-rdense',   20000, 16384, 2, 16, 20.0,  'f32', True,  400, 'fast-ign'),
    ('c4i-k32-rsparse',  20000, 16384, 2, 32,  0.1,  'f32', True,  400, 'fast-ign'),
    ('c4i-k32-rmed',     20000, 16384, 2, 32,  5.0,  'f32', True,  400, 'fast-ign'),
    ('c4i-k32-rdense',   20000, 16384, 2, 32, 20.0,  'f32', True,  400, 'fast-ign'),
    # 契约原样（n == m == 16384，k=64）⇒ 与上面互补：`kk` 落在「qb 不变」的那一支
    ('c4i-same-k64',     16384, 16384, 2, 64,  6.0,  'f32', True,  400, 'fast-ign'),
    # ===== 回归：c5 形状 + ignSame == 0（父包已覆盖的格，本包不许动坏） =====
    ('c5-sparse',        60000,  4000, 3, 64,  0.1,  'f16', False, 400, 'fast'),
    ('c5-medium',        60000,  4000, 3, 64, 21.0,  'f16', False, 400, 'fast'),
    ('c5-med-m5100',     60000,  5100, 3, 64,  6.0,  'f16', False, 400, 'fast'),
    # ===== 回落：超稠密档（候选提前顶满 4096 ⇒ 中途 flush ⇒ 整组回父包原路） =====
    ('c4-dense',         20000,  4000, 2, 64,  2.0,  'f32', False,   4, 'dense'),
]

# =====================================================================
# 1. 拼 TU（三列 + 插桩）
# =====================================================================
INSERT = '''
// [v1961] 本脚本私有插桩：只数机制触发次数，不改任何语义。
static long long v1961_fast   = 0;   // 快路被调用的次数（= 覆盖到的组数）
static long long v1961_grp    = 0;   // 收尾 flush 的组数总数
static long long v1961_fastok = 0;   // 其中 fastOk 为真的组数
static long long v1961_clean  = 0;   // 其中 cleanSinglePass 为真的组数
static long long v1961_orig   = 0;   // 走父包原路（isLast）的组数
static long long v1961_rows   = 0;   // Σnq（必须 == m）
static long long v1961_used   = 0;   // Σused（仅诊断）
static long long v1961_mid    = 0;   // 中途 flush 次数（>0 ⇒ 本组 cleanSinglePass == false）
static long long v1961_ign    = 0;   // 机制 A：`ignSame` 剔除段执行的**查询**次数（必须 == m 或 == 0）
static long long v1961_batch  = 0;   // 机制 B：快路内层批迭代次数（∝ 1/qb）
static long long v1961_nqmin  = 1 << 30;   // 每组 nq 的最小值（诊断分组粒度）
static long long v1961_nqmax  = 0;         // 每组 nq 的最大值（> 512 ⇒ 该格被 512 切成两组）
static long long v1961_q0[256];
static int       v1961_nq0    = 0;
static void v1961_rec(long long q0) {
    for (int i = 0; i < v1961_nq0; ++i) { if (v1961_q0[i] == q0) { return; } }
    if (v1961_nq0 < 256) { v1961_q0[v1961_nq0++] = q0; }
}
#include <cstdlib>
#include <malloc.h>
#include <new>
template <class T> struct V1961Al64 {
    typedef T value_type;
    V1961Al64() = default;
    template <class U> V1961Al64(const V1961Al64<U> &) {}
    T *allocate(std::size_t n) {
        void *p = _aligned_malloc(n * sizeof(T) + 64, 64);
        if (!p) { throw std::bad_alloc(); }
        return (T *)p;
    }
    void deallocate(T *p, std::size_t) { _aligned_free(p); }
};
template <class A, class B> bool operator==(const V1961Al64<A> &, const V1961Al64<B> &) { return true; }
template <class A, class B> bool operator!=(const V1961Al64<A> &, const V1961Al64<B> &) { return false; }
'''

# --- 快路调用点（插桩） ---
CALL_FAST = '                RadiusCellExactFast<DD>(a,u,epoch,first,nq,used);'
CALL_FAST_X = (CALL_FAST +
               '\n                { ++v1961_fast; v1961_rows += nq; v1961_used += used; v1961_rec(a.q0);'
               ' if (nq < v1961_nqmin) { v1961_nqmin = nq; } if (nq > v1961_nqmax) { v1961_nqmax = nq; } }')
# --- 门统计（每个收尾 flush 的组都记一次） ---
GATE = '            if (fastOk && cleanSinglePass) {'
GATE_X = ('            { ++v1961_grp; if (fastOk) { ++v1961_fastok; }'
          ' if (cleanSinglePass) { ++v1961_clean; } }\n' + GATE)  # noqa: E501
# --- 回落路径调用点（插桩） ---
CALL_ORIG = '                if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,true)) { break; }'
CALL_ORIG_X = '                ++v1961_orig; ' + CALL_ORIG
# --- 中途 flush 点（插桩）：这是 `cleanSinglePass` 变 false 的唯一现场 ---
MID = '                cleanSinglePass = false;'
MID_X = '                ++v1961_mid; cleanSinglePass = false;'
# --- 机制 A 的执行点（插桩）：剔除段的第一条 op ---
IGN = '                Adds(u.work, u.packed(3), -(float)(int32_t)i, al);'
IGN_X = '                { ++v1961_ign; }\n' + IGN
# --- 机制 B 的执行点（插桩）：批迭代体第一条 ---
BATCH = '        const int rem = (nq - q0 < qb) ? (nq - q0) : qb;'
BATCH_X = '        ++v1961_batch;\n' + BATCH

# --- NEG 列的三处破坏（各须恰好 1 处） ---
NEG_A = 'Muls(u.idtie[qq*kk], u.idtie[qq*kk], (float)(int32_t)(i+1), kk)'
NEG_A_X = 'Muls(u.idtie[qq*kk], u.idtie[qq*kk], (float)(int32_t)(i+2), kk)'
NEG_B = 'Duplicate(u.work, -1.0f, (uint32_t)kk)'
NEG_B_X = 'Duplicate(u.work, -2.0f, (uint32_t)kk)'
NEG_C = 'Adds(u.work, u.work, -1.0f, al);'
NEG_C_X = 'Adds(u.work, u.work, 0.0f, al);'

DRV_ALLOC = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_ALLOC_X = '    std::vector<int64_t, V1961Al64<int64_t> > big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_ST3 = ('    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\\n",\n'
           '            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);')
DRV_ST3_X = DRV_ST3 + (
    '\n    fprintf(stderr, "V1961 fast=%lld grp=%lld fastok=%lld clean=%lld orig=%lld'
    ' rows=%lld used=%lld mid=%lld ign=%lld batch=%lld cores=%d nqmin=%lld nqmax=%lld\\n",\n'
    '            v1961_fast, v1961_grp, v1961_fastok, v1961_clean, v1961_orig,'
    ' v1961_rows, v1961_used, v1961_mid, v1961_ign, v1961_batch, v1961_nq0,'
    ' v1961_nqmin, v1961_nqmax);')


def _one(s, a, b, what, opt=False):
    if s.count(a) == 0 and opt:
        log('  [跳过] 锚点「%s」不在（父包对照跑，机制点本就不存在）' % what)
        return s
    if s.count(a) != 1:
        raise SystemExit('锚点「%s」不是恰好 1 处（%d）⇒ 源码结构变了' % (what, s.count(a)))
    return s.replace(a, b)


def compose(col):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)

    core = _one(core, CALL_FAST, CALL_FAST_X, '快路调用点')
    core = _one(core, GATE, GATE_X, '收尾 flush 的门')
    core = _one(core, CALL_ORIG, CALL_ORIG_X, '回落路径调用点')
    core = _one(core, MID, MID_X, '中途 flush 点')
    core = _one(core, IGN, IGN_X, '机制 A 执行点', opt=True)
    core = _one(core, BATCH, BATCH_X, '机制 B 执行点', opt=True)
    if col == 'NEG':
        core = _one(core, NEG_A, NEG_A_X, 'NEG 破坏点 A（o0 魔数 i+1）')
        core = _one(core, NEG_B, NEG_B_X, 'NEG 破坏点 B（-1 预填）')
        core = _one(core, NEG_C, NEG_C_X, 'NEG 破坏点 C（自身剔除 -1.0f）', opt=True)

    drv = _one(drv, DRV_ALLOC, DRV_ALLOC_X, '驱动里 big 的分配行')
    drv = _one(drv, DRV_ST3, DRV_ST3_X, '驱动里 ST3 打印点')

    parts = [
        '// 自动生成，勿手改（build/v1961_c4novs/test_v1961.py）  %s  col=%s' % (PKG, col),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        INSERT,
        shim,
        'using namespace AscendC;',
        '// REF 列：标量链（不定义 RADIUS_HAVE_VEC）' if col == 'REF' else '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, col))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, col))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, col))
    log('  编译 OK: %s_%s.exe' % (PKG, col))
    return exe


# =====================================================================
# 2. 运行 + 解析
# =====================================================================
def run(exe, case, out, bn):
    ab.REF.dump_case(case, ab.CASE)
    p = subprocess.run([exe, ab.CASE, out, '1', str(bn), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = (p.stderr or '').strip()
    raw = None
    if p.returncode == 0:
        with io.open(out, 'rb') as f:
            raw = f.read()
    return p.returncode, raw, err


def parse_v1961(err):
    d = {}
    for ln in err.split('\n'):
        if ln.startswith('V1961 '):
            for it in ln[6:].split():
                k, v = it.split('=')
                d[k] = int(v)
    return d


def first_diff(a, b):
    n = min(len(a), len(b))
    for t in range(n):
        if a[t] != b[t]:
            return t
    return n if len(a) != len(b) else -1


def case_ign(name, n, m, d, k, r, seed, dtype='f32', half=400):
    """`ignSame == 1` 且 `n != m`：`y = x[:m]` ⇒ `j == i` 就是查询点自己（必有一个 d2 = 0 的候选）。

    `ab.case_of` 在 `same=True` 时硬断言 `n == m`（判题 c4 是 `m < n`）⇒ 这里自己拼，
    其余与 `ab.case_of` 逐字同（同一个 `cloud`、同一个 `_mk_case`、同一对 `ptr`）。
    """
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    gy = np.ascontiguousarray(gx[:m], dtype=np.float32)
    c = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=True, dtype=dtype)
    return (name, c)


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    cases = [c for c in CASES if (only is None or only in c[0])]
    log('== v1961 专用门禁：bn=%d（判题拓扑）  %d 个用例 × 3 列%s =='
        % (BN, len(cases), '' if only is None else '（筛 %r）' % only))
    ex = {c: compose(c) for c in ('REF', 'B', 'NEG')}
    log('')

    bad = 0
    for (name, n, m, d, k, r, dt, ign, half, want) in cases:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        if ign:
            _nm, c = case_ign(name, n, m, d, k, r, seed, dtype=dt, half=half)
        else:
            _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed,
                                same=False, half=half)
        res = {}
        for col in ('REF', 'B', 'NEG'):
            out = os.path.join(OUTD, '%s.%s.txt' % (name, col))
            rc, raw, err = run(ex[col], c, out, BN)
            res[col] = (rc, raw, parse_v1961(err))
        rcR, rR, _ = res['REF']
        rcB, rB, sB = res['B']
        rcN, rN, _ = res['NEG']

        log('-- %-17s n=%d m=%d D=%d k=%d r=%g %s ign=%d half=%d want=%s'
            % (name, n, m, d, k, r, dt, 1 if ign else 0, half, want))
        if rcR != 0 or rcB != 0 or rcN != 0:
            log('   FAIL 运行失败 rc REF=%d B=%d NEG=%d' % (rcR, rcB, rcN))
            bad += 1
            continue
        # (1) 逐字节：B == REF
        dB = first_diff(rR, rB)
        log('   B == REF ? %-5s%s' % (dB < 0, '' if dB < 0 else '  首个差异 @ %d' % dB))
        if dB >= 0:
            bad += 1
        # (2) NEG 分辨力
        dN = first_diff(rR, rN)
        if want == 'dense':
            okN, why = (dN < 0), '回落路径不受快路常量影响'
        else:
            okN, why = (dN >= 0), '快路（含机制 A/B）真的被执行（改坏常量必现差异）'
        log('   NEG != REF ? %-5s（%s）%s' % (not (dN < 0), why,
                                            '' if not (dN < 0) else '  首个差异 @ %d' % dN))
        if not okN:
            bad += 1
        # (3) 插桩：机制覆盖
        fast = sB.get('fast', -1)
        grp = sB.get('grp', -1)
        fastok = sB.get('fastok', -1)
        clean = sB.get('clean', -1)
        orig = sB.get('orig', -1)
        rows = sB.get('rows', -1)
        cores = sB.get('cores', -1)
        mid = sB.get('mid', -1)
        ignc = sB.get('ign', -1)
        batch = sB.get('batch', -1)
        log('   插桩 fast=%d grp=%d fastok=%d clean=%d orig=%d mid=%d Σnq=%d cores=%d'
            ' ign=%d batch=%d nq∈[%d,%d]'
            % (fast, grp, fastok, clean, orig, mid, rows, cores, ignc, batch,
               sB.get('nqmin', -1), sB.get('nqmax', -1)))
        if want == 'dense':
            checks = [
                ('mid > 0（超稠密档确实中途 flush 过）', mid > 0),
                ('fast == 0（中途 flush 后必须整组回落）', fast == 0),
                ('ign == 0（回落路径没进机制 A）', ignc == 0),
                ('Σnq == 0（既然没走快路，就不能有快路的 nq 记账）', rows == 0),
            ]
        else:
            qb = qb_of(k)
            par_b = grp * int(math.ceil((-(-m // grp)) / 8.0))     # 父包 qb=8 时的批数（上界估计）
            fill = (rows / float(batch)) if batch > 0 else 0.0
            checks = [
                ('grp > 0（收尾组确实存在）', grp > 0),
                ('mid == 0（判题档密度不该中途 flush）', mid == 0),
                ('fast == grp（每个收尾组都走了快路）', fast == grp),
                ('fastok == grp（门从未 decline）', fastok == grp),
                ('clean == grp（没有中途 flush 过）', clean == grp),
                ('Σnq == m（每条查询恰好被快路写一次）', rows == m),
                ('cores == %d（全部核都进了快路）' % BN, cores == BN),
                ('qb=%d 的每批平均填充 %.2f ∈ [%.1f, %d]' % (qb, fill, 0.75 * qb, qb),
                 0.75 * qb <= fill <= qb),
                ('batch*qb >= Σnq（容量下界）', batch * qb >= rows),
                ('batch %d <= Σnq %d（批确实装了 >1 条查询）' % (batch, rows), batch <= rows),
            ]
            if qb > 8:
                checks.append(('batch %d <= 父包 qb=8 估计 %d 的 0.7 倍' % (batch, par_b),
                               batch <= 0.7 * par_b))
            if ign:
                checks += [
                    ('grp >= 80 >= 40 核 × 2 格（全部核都有活）', grp >= 80),
                    ('fast == 80/grp 全落快路（实测 grp=%d）' % grp, fast == grp),
                    ('ign == m（机制 A 对每一条查询都执行了）', ignc == m),
                ]
            else:
                checks += [('ign == 0（ignSame == 0 不走剔除段）', ignc == 0)]
        for lbl, v in checks:
            log('   %-56s %s' % (lbl, 'OK' if v else 'FAIL'))
        if not all(v for _k, v in checks):
            bad += 1
        log('')

    log('RESULT: %s   (%d 处不合格)' % ('PASS' if bad == 0 else 'FAIL', bad))
    with io.open(os.path.join(HERE, 'test_v1961.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


sys.exit(main())
