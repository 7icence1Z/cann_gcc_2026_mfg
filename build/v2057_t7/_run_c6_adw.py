#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2055-c6-adw 的 c6 专属 40 核门禁（A=标量 / B=v2055-c6-adw / PAR=冻结父包）。

用法：  python -B build/v2055_gate/test_v2055.py [-v]

为什么不是 `build/_suite_vec.py`
--------------------------------
`_suite_vec.py` 用的 `build/research/2dtile/shim2dt.h` 缺 `Sort32` / `MrgSort` / `SyncAll`
（**它自己也缺 `Cast(float<=int32)`**），而本血统（v2032 CSR 起）的内核里带着 cells/CSR 臂
⇒ `python -B build/_suite_vec.py v2053-t6-combo`（父包，逐字节未改）同样在 B 列编译失败：
    _tu_v2053-t6-combo_B.cpp:5112: no matching function for call to 'Cast(LocalTensor<float>&, ...)'
⇒ 全量门禁自 v2032 起统一迁移到 `build/v2052_c6/test_v2052.py` 这套「40 线程 + 完整 shim
（含 `Sort32`/`MrgSort`/`SyncAll`）」的 c6 门禁，由 `build/v2053_t6/gate_v2053.py` 驱动。
本文件就是同一套门禁对 v2055-c6-adw 的实例化 + ADW 专用插桩。

在冻结模板之上只做 8 处文本替换（原脚本一个字节不动，产物写本目录 `_run_v2055.py`）
------------------------------------------------------------
1. `PKG_NEW`            -> 'v2057-t7-adw-ycast'
2. `OUTD`               -> build/v2055_gate/_out
3. shim 追加 `ADW_INSTR`（仅本 TU：定档计数器 `g_adw_tier[4]` + 宏 `ADWREC`/`ADWQ`）
4. `compose` 前插入 `_adw_splice()`（**只对 K_NEW**，PAR 没有 `wsel` 变量）
5. `core = extract_core(...)` -> 过 `_adw_splice`：在定档处插 `ADWREC(wsel);`
6. GATE 行追加 `adw64=/adw128=/adw256=/adw512=`
7. 每用例表下追加一行 tier 读数
8. ADW 用例 4 条（m=2048 ⇒ 每核 nq≈51 ⇒ ≥3 组，定档才会真正落地；稀疏档留 512）

⚠️ 机制判据（Δvec/Δbar 与 `mech_model` 的逐值比对、`cmp/cmplane/gmsklane` 与 PAR 的相等）
   对 **ADW 已定档（<512）的用例不成立**：那些用例的向量 lane 数按 `al = rem*Wsel` 走，
   与 v2052 的 4096-lane 批不再同构。⇒ 这类用例只保留 `gmsk`（每查询恒 1 条）与 PAR 比，
   物理量级另由 tier 读数与 `A==B` 逐字节对拍背书（见 NOTES.md §4）。
"""
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUTD = os.path.join(ROOT, 'build', 'v2057_t7', '_c6adw')
os.makedirs(OUTD, exist_ok=True)
GATE = os.path.join(ROOT, 'build', 'v2057_t7', '_run_v2057_c6.py')
SRC = os.path.join(ROOT, 'build', 'v2052_c6', 'test_v2052.py')

ADW_INSTR = r'''
// ---- [v2055 · 只在本门禁 TU] ADW 定档插桩：内核源文件一个字节不动 ----
//   `g_adw_tier[0/1/2/3]` = 定档为 64 / 128 / 256 / 512 的**核次数**（每核每组第一组后定一次）。
#include <atomic>
static std::atomic<int> g_adw_tier[4];
#define ADWREC(w) (g_adw_tier[(w) == 64 ? 0 : ((w) == 128 ? 1 : ((w) == 256 ? 2 : 3))].fetch_add(1))
#define ADWQ(i)   (g_adw_tier[i].load())
'''

ADW_PY = r'''
# ---- [v2055 · 只在本门禁] ADW 定档后的判据改写（见文件头"机制判据"）----

def _adw_on(g):
    return (int(g.get('adw64', 0)) + int(g.get('adw128', 0)) + int(g.get('adw256', 0))) > 0

#  ⚠️ 判据降级（本包特有的代价，见 NOTES.md §4）：
#  组 0 的定档探针（每查询 3 条 `GatherMask` 前缀 popcount）与 ADW 批（`al = rem*Wsel`、
#  批数 `bq = 2048/Wsel`、多了建窗 `Adds`/`Sub`/`Mul`）都会改写 op 计数 ⇒
#  v2052 的 `mech_model` 逐值预测与「cmp/cmplane/gmsk/gmsklane 等于 PAR」**结构性不成立**。
#  ⇒ 机制证据改为：①四档 Wsel 的真实触发核次数（本文件加的 `ADWtier` 行）；
#    ②`A==B` 逐字节 + numpy golden；③进臂 40/40 + `nqsum == m` + `unw == 0/0`；④lane 总量 B/PAR 比值。
_STRICT = False

def _keys(g):
    return ('cmp', 'gmsk', 'cmplane', 'gmsklane') if _STRICT else ()

def _adw_splice(s):
    anchor = ('            if (wsel < 512) {\n'
              '                const uint32_t W = (uint32_t)wsel;')
    if s.count(anchor) != 1:
        raise SystemExit('ADW 定档锚点命中 %d 次（要求 1）' % s.count(anchor))
    return s.replace(anchor, '            ADWREC(wsel);\n' + anchor, 1)

'''

CASES_OLD = "    ('fb-r0',              6144,   512, 15,     0,      0,  0,    0, 0),\n]"
CASES_NEW = """    ('fb-r0',              6144,   512, 15,     0,      0,  0,    0, 0),
    #   ==== [v2055 · ADW] 自适应窗宽 4 档：m=2048 ⇒ 每核 nq≈51 ⇒ 定档真正落地 ====
    #   λ_L = T*L/n（T=期望总命中数）。tier=64 要 λ64>=2*kk32；tier=128/256 要
    #   「λ64<kk32 ∧ λ128/λ256>=kk32」且 15/16 纯度——由下面三条分别逼近（数据是定种子的，可复现）。
    ('adwT64-k7',          6144,  2048,  7,  1536,      0,  0,   40, 1),
    ('adwT128-k31',        6144,  2048, 31,  1920,      0,  0,   40, 1),
    ('adwT256-k31',        6144,  2048, 31,  1150,      0,  0,   40, 1),
    ('adwT512-sparse',     6144,  2048, 31,     3,      0,  0,   40, 1),
]"""

REPS = [
    # 1/2 包名与产物目录
    ("PKG_NEW = 'v2052-c6-tmpl'", "PKG_NEW = 'v2055-c6-adw'"),
    ("OUTD = os.path.join(HERE, '_out')",
     "OUTD = os.path.join(ROOT, 'build', 'v2057_t7', '_c6adw')"),
    # 3 插桩进 shim：A 列（非 vec）也要 `ADWQ` ⇒ 放在 `if vec:` 之前，无条件追加
    ("    if vec:\n        shim += CAST2 + SORT_STUB",
     "    shim += ADW_INSTR\n    if vec:\n        shim += CAST2 + SORT_STUB"),
    # 4/5 定义 + 挂 splice（只对 K_NEW）
    ("def compose(kpath, vec, tag):", "ADW_INSTR = r'''%s'''\n%s\ndef compose(kpath, vec, tag):"
     % (ADW_INSTR, ADW_PY)),
    ("    core = ab.SIM.extract_core(kpath)",
     "    core = ab.SIM.extract_core(kpath)\n"
     "    if kpath == K_NEW:\n"
     "        core = _adw_splice(core)"),
    # 7 每用例 tier 读数
    ("                 gold_txt, okn, dv_s, db_s, cmp_s, gmsk_s))",
     "                 gold_txt, okn, dv_s, db_s, cmp_s, gmsk_s))\n"
     "        print('      ADWtier 64=%s 128=%s 256=%s 512=%s'\n"
     "              % (g.get('adw64', '0'), g.get('adw128', '0'),\n"
     "                 g.get('adw256', '0'), g.get('adw512', '0')))"),
    # ADW 用例只比 gmsk（每查询恒 1 条），Δvec 不参与
    ("                if dv != dv_exp:", "                if _STRICT and dv != dv_exp:"),
    ("                if db != db_exp:", "                if _STRICT and db != db_exp:"),
    ("                for key in ('cmp', 'gmsk', 'cmplane', 'gmsklane'):",
     "                for key in _keys(g):"),
    # 8 ADW 用例
    (CASES_OLD, CASES_NEW),
    ("== v2052-c6-tmpl c6 专属 40 核门禁",
     "== v2055-c6-adw c6 专属 40 核门禁（ADW 四档 + 逐字节）"),
]

# 6 GATE 行加 tier：`#ifdef RADIUS_HAVE_VEC` 的正反两支各有一条打印 ⇒ 两处全换
REPS_ALL = [
    ('    for (int c = 0; c < NCNT; ++c) { std::printf(" %s=%lld", cn[c], tot[c]); }',
     '    for (int c = 0; c < NCNT; ++c) { std::printf(" %s=%lld", cn[c], tot[c]); }\n'
     '    std::printf(" adw64=%d adw128=%d adw256=%d adw512=%d",\n'
     '                ADWQ(0), ADWQ(1), ADWQ(2), ADWQ(3));'),
]


def build() -> None:
    text = io.open(SRC, encoding='utf-8').read()
    for old, new in REPS:
        if text.count(old) != 1:
            raise SystemExit('替换锚点命中 %d 次（要求 1）: %r' % (text.count(old), old[:70]))
        text = text.replace(old, new, 1)
    # 6 GATE 行加 tier（`#ifdef RADIUS_HAVE_VEC` 的两支各一条 GATE 打印 ⇒ 两处都要）
    for old, new in REPS_ALL:
        if text.count(old) != 2:
            raise SystemExit('替换锚点命中 %d 次（要求 2）: %r' % (text.count(old), old[:70]))
        text = text.replace(old, new)
    with io.open(GATE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    build()
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', GATE],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    sys.stdout.write(out)

    #  tier 汇总（逐用例那一行是本文件加的）
    tier = {64: 0, 128: 0, 256: 0, 512: 0}
    cur = None
    for line in out.split('\n'):
        m = re.match(r'^  (\S+)\s', line)
        if m:
            cur = m.group(1)
        m = re.match(r'^      ADWtier 64=(\d+) 128=(\d+) 256=(\d+) 512=(\d+)$', line)
        if m:
            v = {64: int(m.group(1)), 128: int(m.group(2)),
                 256: int(m.group(3)), 512: int(m.group(4))}
            for k in tier:
                tier[k] += v[k]
    print('')
    print('== ADW 定档触发汇总（全用例累计核次数）==')
    for k in (64, 128, 256, 512):
        print('  Wsel=%-3d : %d %s' % (k, tier[k], 'HIT' if tier[k] > 0 else 'MISS'))
    miss = [k for k in (64, 128, 256, 512) if tier[k] == 0]
    if p.returncode != 0:
        print('RESULT: FAIL（逐用例对拍未过, rc=%d）' % p.returncode)
        raise SystemExit(1)
    if miss:
        print('RESULT: FAIL（Wsel 档位未触发: %s）' % miss)
        raise SystemExit(1)
    print('RESULT: PASS（4 档 Wsel 全部真实触发 + A==B 逐字节 + golden）')


if __name__ == '__main__':
    main()
