# -*- coding: utf-8 -*-
"""v1942-cells-novs 的**唯一变量专用**门禁：`bn=40` 判题拓扑 + 机制插桩。

## 为什么要单独一个脚本（`AGENTS.md` §9 第 ⑳ 条）

`build/_suite_vec.py`(29) / `_suite_cells.py`(8) / `_suite_seg.py`(13) / `v1032_pc.py`(40) 全部跑 `bn=1`：
`bn=1` 时一个进程只相当于**一个核**，`a.q0 == 0`、`a.q1 == m`。本包的新分支按 `cleanSinglePass`
分组级触发，**"40 个核里每个核都进了快路"这件事 `bn=1` 根本测不到**。所以：

1. **`bn=40`**（判题机 ms 四格的真实拓扑，`blockDim = min(AIV, m) = 40`），
2. 插桩记 `a.q0` 的去重集合 ⇒ 打印 `cores=`，要求 **== 40**，
3. 插桩记 `Σnq` ⇒ 因为**每条查询恰好属于一个空间格**，所有快路调用收到的 `nq` 之和
   **必须逐位等于 `m`**（这是"40 个核一条不落地覆盖全部查询"的硬校验），
4. 断言门从未 decline（`fastok == grp`、`clean == grp`）。

## 三列 + 一列负向对照

| 列 | 定义 | 期望 |
|---|---|---|
| `REF` | 同一份 kernel，**不给** `RADIUS_HAVE_VEC` ⇒ 出厂逐查询标量链 `RadiusScanQuery` | 金标准 |
| `B`   | 给 `RADIUS_HAVE_VEC` ⇒ cells 臂（含本包快路） | **与 REF 逐字节相同** |
| `NEG` | 同 `B`，但把快路的两处常量改坏（`i+1→i+2`、预填 `-1→-2`） | `ignSame==0` 的 6 例**必须**与 REF 不同；`ignSame==1` 的 2 例**必须**与 REF 相同 |

`NEG` 列同时证明三件事：① 对拍器有分辨力；② 快路**真的被执行**（不是死码）；
③ `ignSame != 0` 的回落路径**没有**被本包碰到（改坏快路常量对它毫无影响）。

## 用例（判题 c4 / c5 形状 × 三密度 × `ignore_same_index`）

判题机分箱（`v534-nruler`，`[REAL PLATFORM]`）：**c4 `n ∈ [16384,24576)`、c5 `n ∈ [57344,65536)`**；
c5 `m ≈ 5.1e3`（`v438-pchunk`）。`c4/c5` 都是单批（`bx == by == 1`）、`D = 2/3`、`fp32/fp16`、`K ≥ 64`。

三种密度按判题口径 **`h`（每查询命中数）** 分：
`sparse`（`h ≈ 0`）/ `medium`（判题档 `r=6.0` 口径）/ `ultra-dense`（`h ≫ k`，`half=4` 把 2 万点塞进
0.005 格点）。⚠️ `build/v1032_pc.py` 里那个叫 `cells-c4like-dense64` 的用例其实属于**第三种**
（`half=4`），**不是**判题 c4 的 `h=37` 档 —— 本脚本把两档分开列，别再把它们混为一谈。

`ignore_same_index == 1` 的契约前提是 **`x` 与 `y` 是同一个点集**（`data/statements.md` L279 的
`j == i` 只在同一 batch 内同一批点时才有意义）⇒ 用例必须 `n == m`，而判题 c4/c5 的
`m ≪ n`（c5 `m≈5.1e3` vs `n≥57344`）⇒ c4/c5 的 `ignSame` **几乎必然是 0**；
两个 `ignSame==1` 用例用 `n == m == 16384` 单独覆盖**回落路径**。

用法: python -X utf8 -B build/v1942_cellsnovs/test_v1942.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1942-cells-novs'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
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


# name                  n      m      d  k   r     dtype  ign   same  half
CASES = [
    #   名字            n     m    D  k   r      dtype  ign  same  half  want
    #   `want`（v1942 新增的预期列，见 NOTES「覆盖与不覆盖」）：
    #     'fast'  = 判题档密度（h ≪ k / 候选 << 2048）⇒ 必须**每一个收尾组都走快路**
    #     'dense' = 超稠密档（h ≫ k / 候选提前顶满 4096）⇒ 必须**中途 flush 一次然后整组回落**
    #               （`cleanSinglePass` 门的第一现场；回落后面上仍须逐字节等于 REF）
    #     'ign'   = ignSame == 1 ⇒ 必须整组回父包原路
    # ---- c4 形状（D=2 / fp32 / 单批 / k=64），三密度 ----
    ('c4-sparse',       20000, 16000, 2, 64, 0.1,  'f32', False, False, 400, 'fast'),
    ('c4-medium',       20000, 16000, 2, 64, 5.0,  'f32', False, False, 400, 'fast'),
    ('c4-dense',        20000, 16000, 2, 64, 2.0,  'f32', False, False,   4, 'dense'),
    # ---- c5 形状（D=3 / fp16 / 单批 / k=64），三密度 ----
    ('c5-sparse',       60000,  4000, 3, 64, 0.1,  'f16', False, False, 400, 'fast'),
    ('c5-medium',       60000,  4000, 3, 64, 21.0, 'f16', False, False, 400, 'fast'),
    ('c5-dense',        60000,  4000, 3, 64, 2.0,  'f16', False, False,   4, 'dense'),
    # ---- ignore_same_index == 1（契约要求 n == m）⇒ 必须回落父包原路 ----
    ('c4-ignsame',      16384, 16384, 2, 64, 6.0,  'f32', True,  True,  400, 'ign'),
    ('c5-ignsame',      16384, 16384, 3, 64, 6.0,  'f16', True,  True,  400, 'ign'),
]

# =====================================================================
# 1. 拼 TU（三列 + 插桩）
# =====================================================================
INSERT = '''
// [v1942] 本脚本私有插桩：只数快路进入次数与每核 q0，不改任何语义。
static long long v1942_fast   = 0;   // 快路被调用的次数（= 覆盖到的组数）
static long long v1942_grp    = 0;   // 收尾 flush 的组数总数
static long long v1942_fastok = 0;   // 其中 fastOk 为真的组数
static long long v1942_clean  = 0;   // 其中 cleanSinglePass 为真的组数
static long long v1942_orig   = 0;   // 走父包原路（isLast）的组数
static long long v1942_rows   = 0;   // Σnq（必须 == m）
static long long v1942_used   = 0;   // Σused（仅诊断）
static long long v1942_mid    = 0;   // 中途 flush 次数（>0 ⇒ 本组 cleanSinglePass == false）
static long long v1942_q0[256];
static int       v1942_nq0    = 0;
static void v1942_rec(long long q0) {
    for (int i = 0; i < v1942_nq0; ++i) { if (v1942_q0[i] == q0) { return; } }
    if (v1942_nq0 < 256) { v1942_q0[v1942_nq0++] = q0; }
}
#include <cstdlib>
#include <malloc.h>
#include <new>
template <class T> struct V1942Al64 {
    typedef T value_type;
    V1942Al64() = default;
    template <class U> V1942Al64(const V1942Al64<U> &) {}
    T *allocate(std::size_t n) {
        void *p = _aligned_malloc(n * sizeof(T) + 64, 64);
        if (!p) { throw std::bad_alloc(); }
        return (T *)p;
    }
    void deallocate(T *p, std::size_t) { _aligned_free(p); }
};
template <class A, class B> bool operator==(const V1942Al64<A> &, const V1942Al64<B> &) { return true; }
template <class A, class B> bool operator!=(const V1942Al64<A> &, const V1942Al64<B> &) { return false; }
'''

# --- 快路调用点（插桩） ---
CALL_FAST = '                RadiusCellExactFast<DD>(a,u,epoch,first,nq,used);'
CALL_FAST_X = (CALL_FAST +
               '\n                { ++v1942_fast; v1942_rows += nq; v1942_used += used; v1942_rec(a.q0); }')
# --- 门统计（每个收尾 flush 的组都记一次） ---
GATE = '            if (fastOk && cleanSinglePass) {'
GATE_X = ('            { ++v1942_grp; if (fastOk) { ++v1942_fastok; }'
          ' if (cleanSinglePass) { ++v1942_clean; } }\n' + GATE)  # noqa: E501
# --- 回落路径调用点（插桩） ---
CALL_ORIG = '                if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,true)) { break; }'
CALL_ORIG_X = '                ++v1942_orig; ' + CALL_ORIG
# --- 中途 flush 点（插桩）：这是 `cleanSinglePass` 变 false 的唯一现场 ---
MID = '                cleanSinglePass = false;'
MID_X = '                ++v1942_mid; cleanSinglePass = false;'

# --- NEG 列的两处破坏（各须恰好 1 处） ---
NEG_A = 'Muls(u.idtie[qq*kk], u.idtie[qq*kk], (float)(int32_t)(i+1), kk)'
NEG_A_X = 'Muls(u.idtie[qq*kk], u.idtie[qq*kk], (float)(int32_t)(i+2), kk)'
NEG_B = 'Duplicate(u.work, -1.0f, (uint32_t)kk)'
NEG_B_X = 'Duplicate(u.work, -2.0f, (uint32_t)kk)'

DRV_ALLOC = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_ALLOC_X = '    std::vector<int64_t, V1942Al64<int64_t> > big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_ST3 = ('    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\\n",\n'
           '            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);')
DRV_ST3_X = DRV_ST3 + (
    '\n    fprintf(stderr, "V1942 fast=%lld grp=%lld fastok=%lld clean=%lld orig=%lld'
    ' rows=%lld used=%lld mid=%lld cores=%d\\n",\n'
    '            v1942_fast, v1942_grp, v1942_fastok, v1942_clean, v1942_orig,'
    ' v1942_rows, v1942_used, v1942_mid, v1942_nq0);')


def _one(s, a, b, what):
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
    if col == 'NEG':
        core = _one(core, NEG_A, NEG_A_X, 'NEG 破坏点 A（o0 魔数 i+1）')
        core = _one(core, NEG_B, NEG_B_X, 'NEG 破坏点 B（-1 预填）')

    drv = _one(drv, DRV_ALLOC, DRV_ALLOC_X, '驱动里 big 的分配行')
    drv = _one(drv, DRV_ST3, DRV_ST3_X, '驱动里 ST3 打印点')

    parts = [
        '// 自动生成，勿手改（build/v1942_cellsnovs/test_v1942.py）  %s  col=%s' % (PKG, col),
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


def parse_v1942(err):
    d = {}
    for ln in err.split('\n'):
        if ln.startswith('V1942 '):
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


def main():
    log('== v1942 专用门禁：bn=%d（判题拓扑）  8 个用例 × 3 列 ==' % BN)
    ex = {c: compose(c) for c in ('REF', 'B', 'NEG')}
    log('')

    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half, want) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        res = {}
        for col in ('REF', 'B', 'NEG'):
            out = os.path.join(OUTD, '%s.%s.txt' % (name, col))
            rc, raw, err = run(ex[col], c, out, BN)
            res[col] = (rc, raw, parse_v1942(err))
        rcR, rR, _ = res['REF']
        rcB, rB, sB = res['B']
        rcN, rN, _ = res['NEG']

        log('-- %-12s n=%d m=%d D=%d k=%d r=%g %s ign=%d half=%d'
            % (name, n, m, d, k, r, dt, 1 if ign else 0, half))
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
        if ign or want == 'dense':
            # `ignSame == 1` 与超稠密档都**不该**进快路 ⇒ 改坏快路常量输出必不变。
            okN, why = (dN < 0), '回落路径不受快路常量影响'
        else:
            okN, why = (dN >= 0), '快路真的被执行（改坏常量必现差异）'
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
        log('   插桩 fast=%d grp=%d fastok=%d clean=%d orig=%d mid=%d Σnq=%d cores=%d'
            % (fast, grp, fastok, clean, orig, mid, rows, cores))
        if want == 'ign':
            okI = (fast == 0 and orig > 0 and grp > 0)
            checks = [
                ('fast == 0（快路一次没进）', fast == 0),
                ('orig > 0（父包原路真的在跑）', orig > 0),
                ('grp > 0（收尾组确实存在，否则上面两条是空断言）', grp > 0),
            ]
        elif want == 'dense':
            okI = None
            checks = [
                ('mid > 0（超稠密档确实中途 flush 过）', mid > 0),
                ('fast == 0（中途 flush 后必须整组回落）', fast == 0),
                ('Σnq == 0（既然没走快路，就不能有快路的 nq 记账）', rows == 0),
            ]
        else:
            okI = None
            checks = [
                ('grp > 0', grp > 0),
                ('mid == 0（判题档密度不该中途 flush）', mid == 0),
                ('fast == grp（每个收尾组都走了快路）', fast == grp),
                ('fastok == grp（门从未被 ignSame/形状 decline）', fastok == grp),
                ('clean == grp（门从未因中途 flush decline）', clean == grp),
                ('Σnq == m（每一条查询恰好被快路写一次）', rows == m),
                ('cores == %d（全部核都进了快路）' % BN, cores == BN),
            ]
        if okI is None:
            okI = all(v for _k, v in checks)
        for lbl, v in checks:
            log('   %-56s %s' % (lbl, 'OK' if v else 'FAIL'))
        if not okI:
            bad += 1
        log('')

    log('RESULT: %s   (%d 处不合格)' % ('PASS' if bad == 0 else 'FAIL', bad))
    with io.open(os.path.join(HERE, 'test_v1942.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


sys.exit(main())
