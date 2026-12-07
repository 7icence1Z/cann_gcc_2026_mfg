# -*- coding: utf-8 -*-
# =====================================================================
# [v1997 私有门禁]  只为一件事存在：**证明 `RadiusGrid2DSort32` 在判题拓扑（`bn=40`）
#   下 40/40 核真的进去、真的跑完、逐槽与 golden 相同**，而且**不是空炮**。
#
#  为什么必须有这一道（AGENTS §9 ⑳）：
#    `_suite_vec` / `_suite_cells` / `_suite_seg` / `v1032_pc` 全部用 `bn=1` 跑 ⇒
#    任何「按 `bid/bn` 分区 / 每核工作量 / 核数」的分支在里面**一次都跑不到**，
#    8/8 全绿只等于「旧路自比旧路」。更糟的是那四道门的 B 列用 `shim2dt.h`，
#    里面**没有 `Sort32`/`MrgSort`** ⇒ 排序臂的包在 B 列根本编不过（结构性，不是 bug）。
#
#  三道锚点（写在臂里，纯 ASCII 注释，本包独有）+ 插桩计数：
#     ① `// [v1997] MARK_ENTER` → `g_v1997_per[bid][0]`：**进臂的核数**（全部闸门之后）
#     ② `// [v1997] MARK_QUERY` → `g_v1997_per[bid][1]`：**真正处理的查询数**（Σ 必须 == m）
#     ③ `// [v1997] MARK_DONE`  → `g_v1997_per[bid][2]`：**跑完整个分区的核数**
#  判据（硬）：
#    · 每个用例 `diff == 0`；
#    · 主力用例 `enter == 40 ∧ done == 40 ∧ Σq == m`（mode B 是 `2m`）；
#    · `g_n_sort32 > 0 ∧ g_n_mrgsort > 0`（排序指令真跑过，不是空炮）；
#    · 覆盖：至少一个用例既有 `h > k`（截断）又有 `h < k`（`(-1)` 补尾）的查询；
#    · 反证用例（`g15`：`h` 远超窗容量）要求 `enter == 40 ∧ done == 0 ∧ Σq < m ∧ diff == 0`
#      ⇒ 证明 in-loop fail-closed 之后**回落到 `RadiusUbDirect` 仍然逐槽正确**。
#
# 用法: python -B build/v1997_sort32/test_v1997.py [pkg]
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1997-c6-sort32-anyk'
GXX = r'C:\mingw64\bin\g++.exe'
BN = 40                                   # 判题拓扑（ms 三格）

spec = importlib.util.spec_from_file_location('ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF
SIM = ab.SIM

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

# (name, n, m, k, target_hits, mode, seedname)
#   `target_hits` = 每查询命中数 h 的**中位数**目标（由 `pick_r` 在真实点云上反解 r）。
#   h 的量级按 AGENTS「判题数据稀疏」定：主力档 h≈10~20（窗 40~80 lane，远低于 G15 的 512）
#   ⇒ 40 核都能跑完；`g15` 档故意顶爆（h≈600 ⇒ 窗 ≈2400 lane > 512）⇒ 只验证回落正确性。
CASES = [
    # k=7（判题 c6 的 `k` 一档）：h 中位数 14 ⇒ 大量查询要截断，同时仍有 h<7 的补尾查询
    ('v1997-n8192-k7',  8192, 3200, 7,  14, 'A', 'seedA'),
    # k=15：h 中位数 18 ⇒ 截断与补尾都常见
    ('v1997-n8192-k15', 8192, 3200, 15, 18, 'A', 'seedB'),
    # k=10 且 n 取小档（512，`RadiusUbDirect` 的下界）：格数少、每格点数少 ⇒ 走 NS 很小的分支
    ('v1997-n512-k10',   512, 2048, 10, 6,  'A', 'seedC'),
    # k=20（`k%8!=0` 且 `k%4==0` 的交叉档：`qa` 退化成 2 ⇒ 批宽 2，写回仍是 32 B 对齐）
    ('v1997-n2048-k20', 2048, 2048, 20, 24, 'A', 'seedD'),
    # 结构模式：40 核 ×2 轮，查「无洞 / 无跨核撕裂」（`[q0,q1)` 上取整溢出的那几行是重点）
    ('v1997-n1024-k15B', 1024, 1000, 15, 12, 'B', 'seedE'),
    # 反证：h≈600 ⇒ 头一条查询就撞 G15 ⇒ 整核 fail-closed 回退
    ('v1997-g15-k15',   8192, 3200, 15, 600, 'A', 'seedF'),
]


def pick_r(gx, gy, target, lo=0.5, hi=400.0, samples=128):
    """在真实点云上反解 r：使抽样查询的命中数**中位数**≈ target。"""
    idx = np.linspace(0, len(gy) - 1, min(samples, len(gy))).astype(np.int64)
    q = gy[idx]
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        r2 = np.float32(mid) * np.float32(mid)
        h = []
        for p in q:
            dx = gx[:, 0] - p[0]
            dy = gx[:, 1] - p[1]
            h.append(int(np.count_nonzero(dx * dx + dy * dy <= r2)))
        med = float(np.median(h))
        if med < target:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-3 * hi:
            break
    return float(0.5 * (lo + hi))


def hits_all(gx, gy, r):
    r2 = np.float32(r) * np.float32(r)
    out = np.empty(len(gy), dtype=np.int32)
    for i in range(len(gy)):
        dx = gx[:, 0] - gy[i, 0]
        dy = gx[:, 1] - gy[i, 1]
        out[i] = int(np.count_nonzero(dx * dx + dy * dy <= r2))
    return out


# ------------------------------------------------------------------ 编译
with io.open(os.path.join(ROOT, 'build', 'v1997_sort32', 'shim1997.h'), encoding='utf-8') as f:
    shim = f.read()
assert 'LocalTensor<T> src4;' in shim, 'shim1997.h 没生成（先跑 mk_shim.py）'
with io.open(KERNEL, encoding='utf-8', newline='') as f:
    ksrc = f.read()
assert 'RADIUS_V1997' in ksrc, '这个包没有 v1997 开关，不是本炮的包'
ksrc2 = ksrc.replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')
print('[inj] HardEvent::MTE2_S→MTE2_V: %d 处（shim 兼容，与 v1994 同一处补丁）'
      % (ksrc.count('HardEvent::MTE2_S')))
ksrc = ksrc2

INJ = [
    ('    // [v1997] MARK_ENTER',
     '    // [v1997] MARK_ENTER\n    ++g_v1997_per[(int)a.bid][0];'),
    ('            // [v1997] MARK_QUERY',
     '            // [v1997] MARK_QUERY\n            ++g_v1997_per[(int)a.bid][1];'),
    ('    // [v1997] MARK_DONE',
     '    // [v1997] MARK_DONE\n    ++g_v1997_per[(int)a.bid][2];'),
]
for old, new in INJ:
    assert ksrc.count(old) == 1, ('锚点不唯一/未找到: %r -> %d' % (old.strip(), ksrc.count(old)))
    ksrc = ksrc.replace(old, new)

kpath = os.path.join(OUTD, '_k_probe.cpp')
with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ksrc)

COUNTERS = r'''
struct V1997Dump {
    ~V1997Dump() {
        fprintf(stderr, "[V1997] per-core: bid enter queries done\n");
        long long se = 0, sq = 0, sd = 0;
        int ne = 0, nd = 0;
        for (int i = 0; i < 128; ++i) {
            const long long e = g_v1997_per[i][0], q = g_v1997_per[i][1], d = g_v1997_per[i][2];
            if (e == 0 && q == 0 && d == 0) { continue; }
            fprintf(stderr, "[V1997] %3d %5lld %7lld %5lld\n", i, e, q, d);
            se += e; sq += q; sd += d;
            ne += (e > 0) ? 1 : 0;
            nd += (d > 0) ? 1 : 0;
        }
        fprintf(stderr, "[V1997] SUM enter=%lld cores_enter=%d cores_done=%d queries=%lld done=%lld "
                        "sort32=%lld mrgsort=%lld gmsk=%lld\n",
                se, ne, nd, sq, sd, (long long)g_n_sort32, (long long)g_n_mrgsort,
                (long long)g_n_gmsk);
    }
};
static V1997Dump g_v1997_dump;
'''

drv = os.path.join(OUTD, 'drv1997.cpp')
tu = os.path.join(OUTD, '_tu_probe.cpp')
parts = [SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
         '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
         shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n',
         'static long long g_v1997_per[128][3];\n',
         f'#include "{kpath.replace(chr(92), "/")}"\n',
         f'#include "{drv.replace(chr(92), "/")}"\n',
         COUNTERS]
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(OUTD, '_probe_v1997.exe')
cmd = [GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu,
       '-I', os.path.join(ROOT, 'build', 'v1978_all8', 'inc'),
       '-I', os.path.join(ROOT, 'tools'),
       '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
       '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')]
p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print(p.stdout)
    print(p.stderr[:12000])
    raise SystemExit('编译失败')
print('COMPILE OK  (%s)' % os.path.basename(exe))

# ------------------------------------------------------------------ 跑用例
bad = 0
saw_trunc = False
saw_pad = False
for (name, n, m, k, tgt, mode, seedname) in CASES:
    seed = (zlib.crc32(seedname.encode('utf-8')) & 0xFFFF) + 17
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, 2)
    gy = ab.cloud(rng, m, 2)
    r = pick_r(gx, gy, tgt)
    hh = hits_all(gx, gy, r)
    c = REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype='f32')
    cpath = os.path.join(OUTD, '_c_%s.txt' % name)
    opath = os.path.join(OUTD, '_o_%s.txt' % name)
    REF.dump_case(c, cpath)
    p = subprocess.run([exe, cpath, opath, str(BN), '0', mode, '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    got = REF.load_out(opath) if p.returncode == 0 else None
    exp = REF.golden(c, {'excl': 'attr'})
    diff = int((got != exp).sum()) if got is not None else -1
    line = ''
    for ln in p.stderr.splitlines():
        if '[V1997] SUM ' in ln:
            line = ln.strip()
    kv = {}
    for tok in line.replace('[V1997] SUM ', '').split():
        if '=' in tok:
            a, b = tok.split('=', 1)
            kv[a] = int(b)
    rounds = 2 if mode == 'B' else 1
    ok = (p.returncode == 0 and diff == 0)
    if name.startswith('v1997-g15'):
        # 反证档：窗口车道数超 4×128 ⇒ 每核都该在查询前返回 false（sort32/mrgsort 一次都不该跑）
        want = (kv.get('cores_enter', -1) == BN and kv.get('cores_done', -1) == 0
                and kv.get('queries', 1 << 60) < m and kv.get('done', -1) == 0)
        novsort = (kv.get('sort32', -1) == 0 and kv.get('mrgsort', -1) == 0)
    else:
        # mode B 跑两遍（结构遍 + 对拍遍）⇒ `enter/queries/done` 都是 2 倍的累计量
        want = (kv.get('cores_enter', -1) == BN and kv.get('cores_done', -1) == BN
                and kv.get('queries', -1) == rounds * m and kv.get('done', -1) == rounds * BN)
        novsort = (kv.get('sort32', 0) > 0 and kv.get('mrgsort', 0) > 0)
    ok = ok and want and novsort
    print('  %-18s mode=%s k=%-3d r=%7.3f h[p50=%d max=%d] diff=%-3d rc=%d  %s'
          % (name, mode, k, r, int(np.median(hh)), int(hh.max()), diff, p.returncode,
             'PASS' if ok else 'FAIL'))
    print('     %s' % line)
    if not ok:
        bad += 1
        if kv.get('cores_enter', -1) != BN:
            print('     !! 进臂核数 %d != %d（有空核 ⇒ G10 摊销门把它们拒了？）'
                  % (kv.get('cores_enter', -1), BN))
        if name.startswith('v1997-g15'):
            if kv.get('done', -1) != 0:
                print('     !! g15 反证档本应整核回退，却有核跑完')
        else:
            if kv.get('cores_done', -1) != BN:
                print('     !! 跑完的核数 %d != %d ⇒ 有核被 in-loop G15 拒（h 太大，调小 target）'
                      % (kv.get('cores_done', -1), BN))
            if kv.get('queries', -1) != rounds * m:
                print('     !! Σ查询 %d != %d ⇒ 分区有洞/重叠' % (kv.get('queries', -1), rounds * m))
    if mode == 'B':
        for ln in p.stderr.splitlines():
            if ln.startswith('STRUCT '):
                print('     ' + ln.strip())
        if '洞o0=0 洞o1=0' not in p.stderr or '值冲突=0' not in p.stderr:
            print('     !! 结构检查未全绿')
            bad += 1
    if not name.startswith('v1997-g15'):
        if int(hh.max()) > k:
            saw_trunc = True
        if int(hh.min()) < k:
            saw_pad = True

print('覆盖: 截断(h>k)=%s  补尾(h<k)=%s' % ('YES' if saw_trunc else 'NO', 'YES' if saw_pad else 'NO'))
if not (saw_trunc and saw_pad):
    bad += 1
print('RESULT(v1997 bn=%d): %s (%d failed / %d)' % (BN, 'PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
sys.exit(0 if bad == 0 else 1)
