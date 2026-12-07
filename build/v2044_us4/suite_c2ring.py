# =====================================================================
# [v2044] 冻结 µs 三列套件（build/v2035_us4_body/suite_us4_sort.py）的**逐字副本**，
#   只做两件事：追加 14 条"真能进环序臂"的用例 ＋ 允许传目录路径；判据一字不改。
#   生成器 build/v2044_us4/make_align_suite.py，勿手改。
# =====================================================================
"""[us4_break5] µs 四格（`SMALL_US == true`）三列对拍 —— **本任务唯一能证 µs 档语义的本地门**。

## 为什么非它不可（这是本脚本存在的唯一理由）

冻结的五道门（`_suite_vec` / `_suite_cells` / `_suite_seg` / `_golden_cmp` / `v1032_pc`）全部通过
**1 参/2 参包装**、以 `SMALL_US = false` 的默认实参调进内核（`RadiusRunRange` 的模板默认值，
`op_kernel/radius.cpp` L4156 `template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>`）
⇒ 它们只覆盖 **ms 实例**。而判题机上跑的是 `SMALL_US == true` 的那个实例（host 的
`SMALL_US = wide_axis ? 0 : 1`）。`build/v1770_splitkey_smallus.py` 早就把这条写死了；
本包把它的三列法搬过来，换成 v2033 自己的用例矩阵。

  REF = 不定义 `RADIUS_HAVE_VEC`            ⇒ 逐查询标量链（v940/v2031 已被判题机 8/8 钉住的语义参照）
  B   = 定义，`SMALL_US = false`            ⇒ 父包行为（ms 实例）
  T   = 定义，`SMALL_US = true`             ⇒ **µs 档真身**（本发唯一改动的那个实例）

判据：每个用例 **REF == B == T** 逐字节。
  * `REF == T` ⇒ µs 实例（含本发裁掉 `RadiusTile4Scan` 之后的选臂顺序）与标量链逐位同；
  * `REF == B` ⇒ 该用例在父包里本来就是对的 ⇒ 若 T 与 REF 不同，责任一定在本发，不在用例。

## 用例矩阵（三段，全部逐字取或**显式**给 px/py）

1. **VEC 段**：从冻结门禁 `build/_suite_vec.py` 的 `CASES` 正则抽取（29 条，全部 `bx=by=1`）。
   用途：`SMALL_US = true` 在单批形状上的**首次**覆盖（c1/c7 的探针就长这样）。
2. **SEG 段**：从冻结门禁 `build/_suite_seg.py` 的 `CASES` 用 `ast.literal_eval` 抽取（13 条，含
   `px/py`、空批、`by>bx` 钳末批、`bx>by`、`r=0`、顶满 K、`ign+same`）。用途：多批语义参照。
   ⚠️ 该文件顶上的自述仍然成立：**当前 seg 分支（v2031）是 `RadiusRunSegVec` ⇒ GridScan**，
   所以 SEG 段对"向量化 seg"的判别力来自 REF 那一列，不是 A/B 对比。
3. **US4 段**：本脚本自造，专按判题 8 格的形状普查（§0.3）复刻 c1/c2/c7/c8 的**边界**：
   * `m ∈ {25,30}`（由 `v1702` 的 `cap=10` 反解：`⌈m/20⌉=2`、`⌈m/10⌉=3`、且 `m>24` ⇒ `m ∈ [25,30]`）；
   * `k ∈ {17,25}`（`k<=32 ∧ k%8!=0`）、`d=2`、fp32（c2 档）；`bx>1 ∧ by>1`（c2 档）、`bx=1 ∧ by>1`（c8 档）；
   * **稠密**（`half=4, r=100`，命中数 ≫ K）才有 first-K 顺序判别力；稀疏（`r=6`）配一条做对照；
   * `nq*kk8` 容量边界：`m=40, k=17 ⇒ kk8=24 ⇒ 40*24=960 ≤ 1024`（bn=1，恰好贴顶）；
   * `bn ∈ {1, 20, 40}`：**AGENTS §20** —— 任何依赖"每核工作量"的分支必须跑判题拓扑（40 核）
     并给逐核 `ok` 计数；`bn=1` 下 `nq=m`、`bn=40` 下 `nq=1` 是两种完全不同的机身铺法。

## 已知边界（不许当证据用）

* 只证**语义**，不证性能。任何 µs 一律 `[UNVERIFIED]`。
* `size` 读数（B vs T 两份 exe 的 `.text`）只是**本机 x86 g++ -O2 的量级参照**：真机 AICore 的
  二进制由 CANN 工具链生成，不保证同比例（`v1770` 已踩过这条）。
* 驱动 `drv.cpp` 直接调 `RadiusRunRange`，**不经过**入口快路 `radius()`（L5366+ 那条）⇒
  入口侧的裁剪（本发未动）不在本门覆盖面内。

用法:
    python -X utf8 -B build/us4_break5/_suite_us4.py [包名，默认 v2033-us4-break5] [-v]
"""
import ast
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BUILD = os.path.join(ROOT, 'build')
AB = os.path.join(BUILD, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
PKG = argv[0] if argv else 'v2033-us4-break5'
# [v2044] 允许传**目录**（毒化探针不进 ops/radius/）；文件名用 basename 派生，判据不变
PKGDIR = os.path.abspath(PKG) if os.path.isdir(PKG) else os.path.join(ROOT, 'ops', 'radius', PKG)
TAG = re.sub(r'[^0-9A-Za-z_.-]', '_', os.path.basename(PKGDIR.rstrip('/\\')))
KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(BUILD, 'v2035_us4_body', '_out')
os.makedirs(OUTD, exist_ok=True)
# ab2dt 的用例文件是单一共享路径 ⇒ 并行跑会串味（AGENTS §8.3）⇒ 按 PID 分文件
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

ROW = re.compile(
    r"\(\s*'([^']+)'\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([0-9.]+)\s*,"
    r"\s*'(\w+)'\s*,\s*(True|False)\s*,\s*(True|False)\s*,\s*(\d+)\s*\)")


def load_vec_cases():
    """`build/_suite_vec.py` 的 10 字段 CASES（逐字用，不复制常量）。"""
    txt = io.open(os.path.join(BUILD, '_suite_vec.py'), encoding='utf-8').read()
    m = re.search(r'^CASES = \[\n(.*?)^\]', txt, re.S | re.M)
    if not m:
        raise SystemExit('抽不到 CASES: _suite_vec.py')
    rows = ROW.findall(m.group(1))
    if not rows:
        raise SystemExit('_suite_vec.py 的 CASES 里没有 10 字段行')
    return [(r[0], int(r[1]), int(r[2]), int(r[3]), int(r[4]), float(r[5]),
             r[6], r[7] == 'True', r[8] == 'True', int(r[9])) for r in rows]


def load_seg_cases():
    """`build/_suite_seg.py` 的 12 字段 CASES（含 px/py 列表）⇒ 剥注释后 literal_eval。"""
    txt = io.open(os.path.join(BUILD, '_suite_seg.py'), encoding='utf-8').read()
    m = re.search(r'^CASES = \[\n(.*?)^\]', txt, re.S | re.M)
    if not m:
        raise SystemExit('抽不到 CASES: _suite_seg.py')
    body = '\n'.join(l.split('#')[0] for l in m.group(1).split('\n'))
    rows = ast.literal_eval('[' + body + ']')
    if not rows or len(rows[0]) != 12:
        raise SystemExit('_suite_seg.py 的 CASES 行字段数不是 12')
    return rows


# ---- US4 段：本脚本自造。字段 = (name, n, m, d, k, r, dt, ign, half, px, py, bns) ----
US4 = [
    # c2 档：fp32 · D2 · bx>1 ∧ by>1 · k<=32 ∧ k%8!=0 · m∈[25,30] · 稠密（命中≫K ⇒ first-K 顺序有判别力）
    ('us4-c2prof-dense-b2-n448-k17', 448, 30, 2, 17, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 15, 30], (1, 20, 40)),
    ('us4-c2prof-dense-b3-n1024-k25', 1024, 25, 2, 25, 100.0, 'f32', False, 4,
     [0, 300, 700, 1024], [0, 8, 17, 25], (1, 20, 40)),
    # 同一形状但**稀疏**：命中数 ≪ K ⇒ 后缀就够 k 个 ⇒ 只有"窗口/环序"写错才会被抓（对照）
    ('us4-c2prof-sparse-b2-n2048-k17', 2048, 30, 2, 17, 6.0, 'f32', False, 400,
     [0, 1024, 2048], [0, 15, 30], (1, 40)),
    # ign + same：`j == i` 是**全局号**（题面 L279），多批下旋转/解交错都要保持
    ('us4-c2prof-ign-same-b2-n512-k25', 512, 512, 2, 25, 100.0, 'f32', True, 4,
     [0, 256, 512], [0, 256, 512], (1, 20, 40)),
    # 容量边界：m=40 · k=17 ⇒ kk8=24 ⇒ 40*24=960 ≤ 1024（bn=1 时 nq=40，恰好贴顶不溢出）
    ('us4-capedge-d2-n448-m40-k17', 448, 40, 2, 17, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 20, 40], (1, 20, 40)),
    # r=0：整段 (-1,-1)（SmallDirect 的 `a.r > 0` 闸会 decline ⇒ 落回父包路，T 必须仍等于 REF）
    ('us4-r0-multibatch-b2-n448-k17', 448, 30, 2, 17, 0.0, 'f32', False, 4,
     [0, 224, 448], [0, 15, 30], (1, 40)),
    # c8 档：fp16 · D2 · bx==1 ∧ by>1 · k<=32 ∧ k%8!=0
    ('us4-c8prof-f16-by3-n1024-k17', 1024, 30, 2, 17, 100.0, 'f16', False, 4,
     [0, 1024], [0, 10, 20, 30], (1, 20, 40)),
    # c7 档：fp16 · D3 · 单批 · n 贴 2048 上界（SmallDirect<3,true> 的容量/毒尾）
    ('us4-c7prof-f16-d3-n2048-k25', 2048, 30, 3, 25, 100.0, 'f16', False, 4,
     [0, 2048], [0, 15, 30], (1, 20, 40)),
    # c1 档：fp32 · D3 · 单批 · m=75（⌈75/20⌉=4，与判题 c1 同）
    ('us4-c1prof-f32-d3-n448-m75-k17', 448, 75, 3, 17, 100.0, 'f32', False, 4,
     [0, 448], [0, 38, 75], (1, 20, 40)),
    # 极端：n=64（SmallDirect 的下界）· 多批 · 只剩 1 个点/批 也要按环序扫全 n
    ('us4-tiny-b2-n64-k17', 64, 25, 2, 17, 100.0, 'f32', False, 4,
     [0, 32, 64], [0, 12, 25], (1, 20)),
]

# ===== [v2044] 追加：**真能进环序臂**的用例（kk%4==0 才可能落盘；见 build/v2044_us4/NOTES.md §5）=====
US4 = US4 + [
    # ③ 逐查询裁剪写（rowW）：k=12 ⇒ kk8=16 ≠ kk、kk%4==0；q0=15 ⇒ p0=15*96=1440 非 64 B 倍数 ⇒ seamBad
    ('c2ring-k12-rowW-b2-n448', 448, 32, 2, 12, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 15, 32], (1, 20, 40)),
    # ② 压实落盘（64 B 接缝成立）：同 k=12，q0=16 ⇒ p0=16*96=1536 = 64*24 ⇒ 不走 rowW
    ('c2ring-k12-compact-b2-n448', 448, 32, 2, 12, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 16, 32], (1, 20, 40)),
    # ① 整块快路（kk8==kk）：k=16 ⇒ tot8*8 恒 32 B
    ('c2ring-k16-fastW-b2-n448', 448, 32, 2, 16, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 16, 32], (1, 20, 40)),
    # k=8 / k=4：kk8==kk 与 kk8≠kk 的最小形态
    ('c2ring-k8-fastW-b2-n512', 512, 32, 2, 8, 100.0, 'f32', False, 4,
     [0, 256, 512], [0, 16, 32], (1, 20, 40)),
    ('c2ring-k4-rowW-b2-n512', 512, 32, 2, 4, 100.0, 'f32', False, 4,
     [0, 256, 512], [0, 15, 32], (1, 20, 40)),
    # n 上界 2032（环序最多多 3 lane ⇒ al ≤ 2048）
    ('c2ring-k32-n2032-b2', 2032, 40, 2, 32, 100.0, 'f32', False, 4,
     [0, 1016, 2032], [0, 20, 40], (1, 20, 40)),
    # n 下界 64 + rb=32
    ('c2ring-k16-n64-b2', 64, 16, 2, 16, 100.0, 'f32', False, 4,
     [0, 32, 64], [0, 8, 16], (1, 20, 40)),
    # 三批（bx=3）：rb=300 / rb=700 都 ≡ 0 (mod 4) ⇒ 批批进臂
    ('c2ring-k12-b3-n1024-ign', 1024, 24, 2, 12, 100.0, 'f32', True, 4,
     [0, 300, 700, 1024], [0, 11, 24], (1, 20, 40)),
    # 稀疏（命中 ≪ K）：只有"环序/窗口"写错才抓得住
    ('c2ring-k12-sparse-b2-n448', 448, 32, 2, 12, 6.0, 'f32', False, 400,
     [0, 224, 448], [0, 15, 32], (1, 20, 40)),
    # ---- 反例：**必须 decline、输出仍逐字节等于 REF** ----
    # rbR % 4 != 0（Bug #1 的闸）：465? 不，取 rb=225 / 226
    ('c2ring-rb225-decline-b2-n449', 449, 32, 2, 16, 100.0, 'f32', False, 4,
     [0, 225, 449], [0, 16, 32], (1, 20, 40)),
    ('c2ring-rb226-decline-b2-n450', 450, 32, 2, 16, 100.0, 'f32', False, 4,
     [0, 226, 450], [0, 16, 32], (1, 20, 40)),
    # kk % 4 != 0 且 64 B 接缝不成立 ⇒ decline（c2 真身 k=17 就在这一类）
    ('c2ring-k17-seamdecl-b2-n448', 448, 32, 2, 17, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 15, 32], (1, 20, 40)),
    # kk % 4 != 0 但接缝成立 ⇒ 走 ②（合法：gdma 是 4 的倍数 ⇒ 32 B）
    ('c2ring-k17-compact-b2-n448', 448, 32, 2, 17, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 16, 32], (1, 20, 40)),
    # n > 2032 ⇒ decline（容量闸）
    ('c2ring-n2048-decline-b2', 2048, 32, 2, 16, 100.0, 'f32', False, 4,
     [0, 1024, 2048], [0, 16, 32], (1, 20, 40)),
]



# ===== [v2035] 排序族补桩（拼法逐字抄 build/v2032_csr_sortpool/test_csr40.py L239-263）=====
_S32 = os.path.join(ROOT, 'build', 'v1997_sort32', 'shim1997.h')
with io.open(_S32, encoding='utf-8', newline='') as _f:
    _s32 = _f.read()
_i = _s32.index('// [v1932] 排序族桩')
_j = _s32.index('Cast 三族补充')          # 尾部 Cast 重载 shim2dt 已有，不能重复引入
_CAST2 = '\n'.join([
    '// [v2035] 补一条 `Cast(float<-int32)`（shim2dt 只有 half<->float；逐字抄 v1932 尾段）',
    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {',
    '    ++g_n_vec; (void)rm;',
    '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }',
    '}',
]) + '\n'
_sb = _CAST2 + _s32[_i:_j]
for _pat in ('static long long g_n_sort32 = 0;', 'static long long g_n_sort32_cal = 0;',
             'static long long g_n_mrgsort = 0;', 'static long long g_viol = 0;'):
    _sb = _sb.replace(_pat, _pat.replace('static ', 'static thread_local '))
#   v1932 的桩只有 **`MrgSort4Info` 三参版**，而 v2032 血统的内核调的是**官方六参版**
#   `MrgSort<T,false>(dst, srcList, elementCountList[4], sortedNum[4], validBit, repeatTimes)`
#   ⇒ 这里按官方六参口径补一条转发重载（语义 = 三参版，`sortedNum` 输出各源"已取用"数）。
#   ⚠️ 它**不是** v1932 的原文，是本包为"让父包血统能编译"而补的；本包 69 条用例里 CSR 臂
#   由 `if constexpr (!SMALL_US && USE_CSR)` 关着（三列都 USE_CSR=false）⇒ 运行期调用数恒 0。
_MRG6 = """
template <typename T, bool isSetMask = true>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const uint16_t elementCountList[4], uint32_t sortedNum[4],
                    uint16_t validBit, uint8_t repeatTimes) {
    MrgSort4Info p;
    for (int32_t k = 0; k < 4; ++k) { p.elementLengths[k] = elementCountList[k]; }
    p.validBit = validBit;
    p.repeatTimes = repeatTimes;
    p.ifExhaustedSuspension = false;
    MrgSort<T>(dst, srcList, p);
    for (int32_t k = 0; k < 4; ++k) { sortedNum[k] = elementCountList[k]; }
}
"""
_sb = _sb + _MRG6
SORT_STUB = (
    '\n// ---- [v2035] 排序族桩（逐字摘自 build/v1932_sort32/shim_sort32.h）'
    ' + 它依赖的 UB 偏移 helper ----\n'
    'namespace AscendC {\n'
    'template <typename T>\n'
    'inline long long ShimUbOff(const LocalTensor<T> &t) {\n'
    '    return (long long)(reinterpret_cast<const char *>(t.p)'
    ' - reinterpret_cast<const char *>(g_vec_ub));\n'
    '}\n' + _sb + '\n}\n')
with io.open(ab.SHIM, encoding='utf-8') as _f:
    SORT_SHIM = _f.read() + SORT_STUB


def compose(col):
    """col: 'REF' | 'B' | 'T'。T 列只把驱动里的 1 参调用改成 3 参（不动内核、不动冻结脚本）。"""
    shim = SORT_SHIM     # [v2035] = ab.SHIM + 排序族桩（见文件头说明）
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if col == 'T':
        old = '        RadiusRunRange<DD, FP16>(a);'
        if drv.count(old) != 1:
            raise SystemExit('驱动里 1 参调用不是恰好 1 处（%d）⇒ 冻结驱动改过了' % drv.count(old))
        drv = drv.replace(old, '        RadiusRunRange<DD, FP16, true>(a);')
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/us4_break5/_suite_us4.py）  %s  col=%s' % (TAG, col),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if col != 'REF' else '// REF 列：不定义 ⇒ 逐查询标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (TAG, col))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (TAG, col))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (TAG, col))
    print('  编译 OK: %s_%s.exe' % (TAG, col))
    return exe


def text_bytes(exe):
    """exe 的 `.text` 字节数（x86 量级参照，不是真机口径）。"""
    p = subprocess.run([ab.GXX, '-dumpversion'], capture_output=True, text=True)
    try:
        s = subprocess.run(['size', exe], capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        for ln in s.stdout.splitlines()[1:]:
            f = ln.split()
            if len(f) >= 2 and f[0].isdigit():
                return int(f[0])
    except Exception:
        pass
    return None


def mkcase(n, m, d, k, r, dt, ign, half, px, py, name):
    assert px[0] == 0 and px[-1] == n, (name, 'px[0]=0 ∧ px[-1]=n（题面 L267）')
    assert py[0] == 0 and py[-1] == m, (name, 'py[0]=0 ∧ py[-1]=m（题面 L268）')
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = ab.np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    gy = gx.copy() if (ign and n == m) else ab.cloud(rng, m, d, half)
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dt)


def main():
    vec = load_vec_cases()
    seg = load_seg_cases()
    print('== µs 档三列对拍：%s ==' % PKG)
    print('   用例来源: _suite_vec %d 条 + _suite_seg %d 条 + 本脚本 US4 %d 条'
          % (len(vec), len(seg), len(US4)))
    print('   内核 md5: %s' % hashlib.md5(open(KERNEL, 'rb').read()).hexdigest())
    ex = {'REF': compose('REF'), 'B': compose('B'), 'T': compose('T')}

    jobs = []   # (name, case, bn)
    for (name, n, m, d, k, r, dt, ign, same, half) in vec:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _n, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                           same=same, half=half)
        jobs.append(('vec:' + name, c, 1))
    for (name, n, m, d, k, r, dt, ign, half, px, py, bn) in seg:
        jobs.append(('seg:' + name, mkcase(n, m, d, k, r, dt, ign, half, px, py, name), bn))
    for (name, n, m, d, k, r, dt, ign, half, px, py, bns) in US4:
        c = mkcase(n, m, d, k, r, dt, ign, half, px, py, name)
        for bn in bns:
            jobs.append((name + ('' if bn == 1 else '.bn%d' % bn), c, bn))

    bad = 0
    cnt = {'REF': 0, 'B': 0, 'T': 0}
    for (name, c, bn) in jobs:
        outs = {}
        for col in ('REF', 'B', 'T'):
            o = os.path.join(OUTD, '%s.%s.%s.txt' % (TAG, name, col))
            r, e = ab.run(ex[col], c, o, bn)
            if r is None:
                print('  %-40s %s 列运行失败: %s' % (name, col, e))
                bad += 1
                outs = None
                break
            outs[col] = r
            cnt[col] += 1
        if not outs:
            continue
        r0, rb, rt = outs['REF'], outs['B'], outs['T']
        ok = (r0 == rb == rt)
        note = ''
        if not ok:
            bad += 1
            for a, b in (('REF', 'B'), ('B', 'T'), ('REF', 'T')):
                if outs[a] != outs[b]:
                    ta, tb = ab.toks(outs[a]), ab.toks(outs[b])
                    p = next((i for i in range(min(len(ta), len(tb))) if ta[i] != tb[i]),
                             min(len(ta), len(tb)))
                    note += ' %s!=%s@%d' % (a, b, p)
        elif VERBOSE:
            note = '  字节=%d' % len(outs['T'])
        print('  %-40s bn=%-2d REF==B==T: %-5s%s' % (name, bn, ok, note))

    print('')
    print('== `.text` 读数（x86 g++ -O2，**只作量级参照，不是时间**）==')
    nB, nT = text_bytes(ex['B']), text_bytes(ex['T'])
    if nB and nT:
        print('  SMALL_US=false exe .text = %8d B' % nB)
        print('  SMALL_US=true  exe .text = %8d B' % nT)
        print('  ⇒ µs 实例比 ms 实例小 %d B (%.1f%%)  ← 含本发裁掉的 Tile4Scan 整族'
              % (nB - nT, 100.0 * (nB - nT) / nB))
    else:
        print('  size 不可用（缺 binutils）⇒ 跳过')
    print('')
    print('RESULT: %s   (%d 处不一致 / 共 %d 次对拍 = %d 用例 × 各自 bn)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(jobs), len(jobs)))
    return 0 if bad == 0 else 1


sys.exit(main())
