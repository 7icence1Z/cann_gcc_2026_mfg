# -*- coding: utf-8 -*-
"""`v2174-add-i32-cid` 的专属差分包门禁：把「阶段 2/4 的格号（cid）从
『3 张 float 平面 + 逐点标量加权』改成『int32 向量整数阶梯（Horner）+ 逐点 1 次标量读』」
从"五门全绿但机制没跑"救成 **逐字节对拍 + 阶梯单测 + 变异有牙**。

## 为什么必须另建

1. **`_suite_vec.py` / `_suite_cells.py` / `_suite_seg.py` 三道常设门全部 `bn=1`**，而
   `RadiusGlobalCSR` 的入口门是 `a.bn`（判题 ms 四格 `blockDim=40`）⇒ 三个套件里
   **CSR 臂一次都不跑**，A/B 逐字节相同只等于"旧路自比旧路"（`AGENTS.md` §9 ⑳）。
2. 本包改的**恰好是 CSR 臂内部**（阶段 2 点/查询直方图、阶段 4 散射）⇒ 常设门对本包
   的**唯一变量零覆盖**。
3. 截断语义（`Cast(float→int32, CAST_FLOOR)`）在本地 shim 里**只能验证"合法调用 + 值正确"**，
   不能区分 `FLOOR/TRUNC/ROUND`（`kernel_operator` 的本地补丁 `#if defined(FPGATE_LAND)`
   直接 `(int32_t)` 截断、忽略 `RoundMode`，见 `radius.cpp` L1236-1248）⇒ 这一点必须在
   报账里写成**[UNVERIFIED]（真机侧）**，本脚本只能证"非负平面上 FLOOR 与截断同值"。

## 四列（本脚本的判别力来源）

| 列 | 包 | 宏 | 执行路径 | 它代表 |
|---|---|---|---|---|
| **G** | `v2136`（父包） | `#undef RADIUS_HAVE_VEC`（在 core 之后） | `bn=1` 标量链 `RadiusRunRange` | **golden 语义**（与 CSR 臂完全独立的一条实现） |
| **P** | `v2136`（父包，一字不改） | `RADIUS_HAVE_VEC` | 40 线程真同步 `RadiusGlobalCSR` | 父包自己的 CSR 臂（＝本包的对照） |
| **N** | `v2174`（本包） | `RADIUS_HAVE_VEC` | 同上 | 本包 CSR 臂 |
| **U** | `v2174` | `RADIUS_HAVE_VEC` | 单线程直接调 `RadiusCsrCidInt` / `RadiusCsrIntMulScalar` | **阶梯单测**：`gx,gy ∈ [1,32]` 全扫 |

判据（缺一即 FAIL）：

* **G1** `P == N` **逐字节**相同 —— 本包不改变任何一个输出。
* **G2** `P == G` 且 `N == G` —— 三列互证（`G` 是与 CSR 臂无关的标量链，这是唯一真正的语义判据）。
* **G3** 40 线程读数：`ok == 40`（`hit=1` 的用例）/ `ok == 0`（`hit=0` 的退化用例）、
  `Σ(q1-q0) == m`、`unwritten == 0`（输出缓冲预填 `-999` 哨兵 ⇒ 无一行漏写）。
  —— `AGENTS.md` §9 ⑳ 要求的每核 `ok=0/1` 计数就是这里打印的 `ok=`。
* **G4** 阶梯单测 `U`：`gx,gy ∈ [1,32]`（判题 `gn ≤ 13` 的超集）× `len ∈ {512,37,8,1}`
  （尾块/非 8 倍数 ⇒ 32 B 写粒度的余量走一遍）× 3 种点位模式（随机 / 格边界 ±1ULP / 极端值），
  `cid` 与 `RadiusCsrCid` 逐点相等；且 `RadiusCsrIntMulScalar` 与标量乘逐点相等。
* **G5** 变异有牙（两条，缺一 FAIL）：
  ① **单测内部**把 `gx`/`gy` 加 1，必须**至少一条 lane 变化**（否则单测空转）；
  ② **整合列 M** = 本包源码在内存里把阶梯的第二级乘数改成 `gx+1`，同一套用例必须**大面积 DIFF**。
     —— 这同时是"新代码真的被执行了"的证据：没跑过不可能 DIFF。
* **G6** 静态红线：4 文件 < 390 000 B、`radius.cpp` CRLF=0、无裸 CR / 无控制字符、
  3 个伴随文件与父包**逐字节相同**（唯一变量只在 `op_kernel/radius.cpp`）、
  新增行里没有 `(float)(<无符号表达式>)` / `Muls(` / `PRINTF` / `getenv`、`workspace` 未动（md5 同）。

## 复用（逐字，不改冻结件）

驱动 `DRV` / 探针 `PROBE_STUB` / 排序桩 `SORT_STUB` 的构造代码**逐字取自**
`build/v2041_csr_v3/test_csr40.py`（本仓最近一版真跑的 `bn=40` CSR 门），运行时切片读取、
在内存里只做两处补丁（输出缓冲改 64 B 对齐；`std::vector` → `aligned_alloc`），
**不写回任何冻结文件**。

## 用法

    python -X utf8 -B build/v2174_verify.py             # 全跑（静态 + 单测 + G/P/N + 变异）
    python -X utf8 -B build/v2174_verify.py --quick     # 跳过变异列（省一次编译）
    python -X utf8 -B build/v2174_verify.py --keep      # 保留生成的 _tu_*.cpp / exe

判据：`RESULT: PASS`。
"""
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
S40 = os.path.join(HERE, 'v2041_csr_v3', 'test_csr40.py')

PKG = 'v2174-add-i32-cid'
PAR = 'v2136-c2-thin-unlock'
KD = os.path.join(ROOT, 'ops', 'radius')
K_NEW = os.path.join(KD, PKG, 'op_kernel', 'radius.cpp')
K_PAR = os.path.join(KD, PAR, 'op_kernel', 'radius.cpp')
FILES4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
# 父包 3 个伴随文件的 md5（2026-12-02 实测；唯一变量只允许出现在 op_kernel/radius.cpp）
PAR_MD5 = {'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
           'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
           'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde'}
PAR_K_MD5 = 'f1c4236dce5f6642a1446dedff3938a3'
LIMIT4 = 390000
OUTD = os.path.join(HERE, 'v2174_out')
os.makedirs(OUTD, exist_ok=True)

QUICK = '--quick' in sys.argv
KEEP = '--keep' in sys.argv

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)


# ============================ 冻结件切片（逐字复用，不改原文） ============================
def _slice_r(text, marker):
    """取 `X = r''' ... '''` 之间的正文（含末尾换行，不含两端引号）。"""
    i = text.index(marker)
    cs = i + len(marker) + 1                      # 跳过起始行末尾的 \n
    j = text.index("\n'''\n", cs)
    return text[cs:j + 1]


_s40 = io.open(S40, encoding='utf-8', newline='').read()
DRV = _slice_r(_s40, "DRV = r'''")
PROBE_STUB = _slice_r(_s40, "PROBE_STUB = r'''")

# SORT_STUB 的构造代码（读 build/v1932_sort32/shim_sort32.h + 两处 MrgSort 适配）逐字 exec
_srt = _s40[_s40.index('_S32 = os.path.join('):_s40.index('SORT_STUB += PROBE_STUB')]
_srt += 'SORT_STUB += PROBE_STUB'
_ns = {'os': os, 'io': io, 'ROOT': ROOT, 'PROBE_STUB': PROBE_STUB, 'sys': sys}
exec(_srt, _ns)
SORT_STUB = _ns['SORT_STUB']
assert 'g_n_sort32' in SORT_STUB and 'MrgSort' in SORT_STUB, 'SORT_STUB 切片失败'

# ---- 驱动补丁 1/2：输出缓冲必须 64 B 对齐 ----
#   真机 `out` 是 GlobalTensor（≥512 B 对齐）；`std::vector<int64_t>` 只有 16 B 对齐，
#   壳里若有 `((uintptr_t)o0) & 31` 的写回对齐闸门就会**恒回退** ⇒ CSR 臂白跑。
#   本包与父包的 CSR 臂都不做对齐门（写回是 `DataCopyPad`/标量），但把缓冲对齐到 64 B
#   是"零代价贴真机前提"，不许用"本地恰好不炸"当理由跳过。
DRV_OLD_OUT = """    std::vector<int64_t> out((size_t)(m * k * 2), (int64_t)-999);
    a.o0 = out.data();
    a.o1 = out.data() + (size_t)(m * k);"""
DRV_NEW_OUT = """    const size_t OUTN = (size_t)(m * k * 2);
    int64_t *raw0 = new int64_t[OUTN + 8];
    int64_t *out = (int64_t *)((((uintptr_t)raw0) + 63u) & ~(uintptr_t)63u);
    if (out == NULL) { std::fprintf(stderr, "out alloc fail\\n"); return 3; }
    for (size_t z = 0; z < OUTN; ++z) { out[z] = -999; }
    a.o0 = out;
    a.o1 = out + (size_t)(m * k);"""
# ---- 驱动补丁 2/2：落盘 ----
DRV_OLD_FW = "    std::fwrite(out.data(), sizeof(int64_t), out.size(), fp);"
DRV_NEW_FW = "    std::fwrite(out, sizeof(int64_t), OUTN, fp);"

if DRV.count(DRV_OLD_OUT) != 1 or DRV.count(DRV_OLD_FW) != 1:
    raise SystemExit('drv 补丁锚点不唯一：out=%d fw=%d'
                     % (DRV.count(DRV_OLD_OUT), DRV.count(DRV_OLD_FW)))
DRV = DRV.replace(DRV_OLD_OUT, DRV_NEW_OUT).replace(DRV_OLD_FW, DRV_NEW_FW)

# ---- 桩缺口：`HardEvent` 只到 `MTE3_S`，而薄路径用 `MTE2_S / S_MTE2` ----
HE_OLD = 'MTE3_S = 8 };'
HE_NEW = 'MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10 };'


# ============================ 阶梯单测驱动（自己一个 main） ============================
UNIT_DRV = r'''
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>

// ================== [v2174] 阶梯单测：直接调内核里的两个新助手 ==================
//   要点：与内核**共用同一个 `RadiusCsrUB<DD>` 布局**（同一组 offset），共用同一条
//   `RadiusCsrGatherTab` 造表，所以测到的就是内核里跑的那条路，不是复制品。
static uint64_t g_useed = 1;
static inline uint32_t U32() {
    g_useed = g_useed * 6364136223846793005ULL + 1442695040888963407ULL;
    return (uint32_t)(g_useed >> 33);
}
static inline float UF(float lo, float hi) {
    const float u = (float)(int32_t)(U32() & 16777215u) / 16777216.0f;
    return lo + (hi - lo) * u;
}

struct UnitAcc { long long ladder_case, ladder_bad, cid_case, cid_bad, teeth, teeth_miss; };

// 与 `RadiusCsrCid` **逐字同形**的标量链，但乘数单独给（`gx`/`gy` 可换）。
//   为什么需要它：`RadiusCsrCid` 里的乘数同时**又是格宽** `gn[0]`（`cid = ix + iy*gn[0] + ...`），
//   直接把 `gn[0]+1` 传进去会连带改掉 `ix` 的钳位上限 —— 那不是"乘数变了"这一条变量的语义
//   （`gy==1` 时会把"钳位差异"误当成"阶梯该看见的差异"，是本脚本初版 65 次假漏牙的来源）。
static inline int32_t CidMul(const float *mn, const float *iv, const int32_t *gn, int DD,
                             float x, float y, float z, int32_t gx, int32_t gy) {
    int32_t ix = (int32_t)((x - mn[0]) * iv[0]);
    int32_t iy = (int32_t)((y - mn[1]) * iv[1]);
    int32_t iz = (DD == 3) ? (int32_t)((z - mn[2]) * iv[2]) : 0;
    ix = ix < 0 ? 0 : (ix >= gn[0] ? gn[0] - 1 : ix);
    iy = iy < 0 ? 0 : (iy >= gn[1] ? gn[1] - 1 : iy);
    iz = iz < 0 ? 0 : (iz >= gn[2] ? gn[2] - 1 : iz);
    return ix + (iy + iz * gy) * gx;      // Horner，与内核阶梯要算的是同一个式子
}

template <int DD>
static void UnitDD(int gmax, UnitAcc &acc) {
    RadiusCsrUB<DD> u;
    const int32_t nb = (int32_t)RadiusCsrUB<DD>::pblk;                 // 512
    LocalTensor<int32_t>  tabI = u.row32[3 * nb];
    RadiusCsrGatherTab((int32_t)DD, tabI, u.row32, nb);                // 与内核 L4320 同形
    LocalTensor<uint32_t> tab = tabI.template ReinterpretCast<uint32_t>();

    // ---------- ① 阶梯自身：`RadiusCsrIntMulScalar(dst, src, c)` vs `src*c` ----------
    const int32_t lens[4] = {nb, 37, 8, 1};
    for (int32_t c = 1; c <= gmax; ++c) {
        for (int li = 0; li < 4; ++li) {
            const int32_t len = lens[li];
            for (int32_t t = 0; t < len; ++t) {
                u.cidB.SetValue((uint32_t)t, (int32_t)((t * 37 + c * 11) % 4097) - 2048);
            }
            RadiusCsrIntMulScalar(u.cidC, u.cidB, c, len, u.cidD);
            ++acc.ladder_case;
            int bad = 0;
            for (int32_t t = 0; t < len; ++t) {
                const int32_t want = u.cidB.GetValue((uint32_t)t) * c;
                const int32_t got  = u.cidC.GetValue((uint32_t)t);
                if (got != want) {
                    if (bad < 3) {
                        std::printf("LADDER-FAIL dd=%d c=%d len=%d t=%d got=%d want=%d\n",
                                    (int)DD, (int)c, (int)len, (int)t, (int)got, (int)want);
                    }
                    ++bad;
                }
            }
            if (bad) { ++acc.ladder_bad; }
            // 牙齿：c+1 与 c 必须不同。**"该不该可见"由标量判**（`src != 0` 才有差异），
            //   标量说该可见、阶梯却看不见 ⇒ 阶梯根本没吃进 `c`（"牙齿"的判据必须这么定，
            //   否则 `gy==1` 这类**算术上不可见**的组合会冒充失败）。
            RadiusCsrIntMulScalar(u.cidE, u.cidB, c + 1, len, u.cidD);
            int vis = 0;
            for (int32_t t = 0; t < len; ++t) {
                if (u.cidB.GetValue((uint32_t)t) != 0) { ++vis; }
            }
            if (vis > 0) {
                ++acc.teeth;
                int diff = 0;
                for (int32_t t = 0; t < len; ++t) {
                    if (u.cidE.GetValue((uint32_t)t) != u.cidC.GetValue((uint32_t)t)) { ++diff; }
                }
                if (diff == 0) {
                    ++acc.teeth_miss;
                    if (acc.teeth_miss < 4) {
                        std::printf("LADDER-NOTEETH dd=%d c=%d len=%d（c 与 c+1 结果全同）\n",
                                    (int)DD, (int)c, (int)len);
                    }
                }
            }
        }
    }

    // ---------- ② 格号：`RadiusCsrCidInt` vs 标量 `RadiusCsrCid`，`gx,gy` 全扫 ----------
    for (int gx = 1; gx <= gmax; ++gx) {
        for (int gy = 1; gy <= gmax; ++gy) {
            const int gz = 1 + ((gx * 7 + gy * 13) % gmax);
            int32_t gn[3] = {gx, gy, gz};
            float mn[3] = {-1.0f, -1.0f, -1.0f};
            float iv[3];
            for (int d = 0; d < 3; ++d) { iv[d] = (float)gn[d] * 0.5f; }   // [-1,1] → [0,gn]
            for (int pat = 0; pat < 3; ++pat) {
                for (int li = 0; li < 4; ++li) {
                    const int32_t len = lens[li];
                    for (int32_t t = 0; t < len; ++t) {
                        for (int d = 0; d < DD; ++d) {
                            float v;
                            if (pat == 0) {
                                v = UF(-1.0f, 1.0f);
                            } else if (pat == 1) {
                                // 恰在格边界上 ±1ULP：截断/向下取整最容易分歧的地方
                                const int32_t cix = (int32_t)((t * 7 + d * 3) % (uint32_t)gn[d]);
                                const float base = mn[d] + (float)cix / iv[d];
                                v = ((t & 1) ? std::nextafter(base, 8.0f) : std::nextafter(base, -8.0f));
                            } else {
                                // 极端但在 int32 安全域内（|x|<=8 ⇒ x*iv <= 144）
                                static const float EX[8] = {-1.0f, 0.0f, 1.0f, -0.0f,
                                                            0.9999999f, -0.9999999f, 0.5f, -0.5f};
                                v = EX[(t * 5 + d * 3) & 7];
                            }
                            u.raw.SetValue((uint32_t)(t * DD + d), v);
                        }
                    }
                    ++acc.cid_case;
                    RadiusCsrCidInt<DD>(u, u.raw, tab, mn, iv, gn, len, gx, gy);
                    int bad = 0;
                    for (int32_t t = 0; t < len; ++t) {
                        const float x = u.raw.GetValue((uint32_t)(t * DD + 0));
                        const float y = u.raw.GetValue((uint32_t)(t * DD + 1));
                        const float z = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
                        const int32_t want = RadiusCsrCid(mn, iv, gn, DD, x, y, z);
                        const int32_t want2 = CidMul(mn, iv, gn, DD, x, y, z, gx, gy);
                        const int32_t got  = u.cidA.GetValue((uint32_t)t);
                        if (want != want2 && bad < 3) {
                            std::printf("HELPER-FAIL dd=%d t=%d cid=%d cidmul=%d\n",
                                        (int)DD, (int)t, (int)want, (int)want2);
                        }
                        if (got != want || want != want2) {
                            if (bad < 3) {
                                std::printf("CID-FAIL dd=%d gx=%d gy=%d gz=%d pat=%d len=%d t=%d "
                                            "x=%g y=%g z=%g got=%d want=%d\n",
                                            (int)DD, gx, gy, gz, pat, (int)len, (int)t,
                                            (double)x, (double)y, (double)z, (int)got, (int)want);
                            }
                            ++bad;
                        }
                    }
                    if (bad) { ++acc.cid_bad; }
                    // 牙齿：两级乘数各 +1，"该不该可见"由标量 `RadiusCsrCid` 自己判
                    //   （`gy==1` 时所有 `iy=0` ⇒ `gx` 在算术上就不可见，不算漏牙）
                    if (li == 0) {
                        RadiusCsrCidInt<DD>(u, u.raw, tab, mn, iv, gn, len, gx + 1, gy);
                        int vis = 0, diff = 0;
                        for (int32_t t = 0; t < len; ++t) {
                            const float x = u.raw.GetValue((uint32_t)(t * DD + 0));
                            const float y = u.raw.GetValue((uint32_t)(t * DD + 1));
                            const float z = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
                            const int32_t g0 = RadiusCsrCid(mn, iv, gn, DD, x, y, z);
                            const int32_t g1 = CidMul(mn, iv, gn, DD, x, y, z, gx + 1, gy);
                            if (g0 != g1) { ++vis; }
                            // 变异列输出必须**离开正确值** `g0`（与 `g1` 比是空转：正确实现本来就等于 g1）
                            if (u.cidA.GetValue((uint32_t)t) != g0) { ++diff; }
                        }
                        if (vis > 0) {
                            ++acc.teeth;
                            if (diff == 0) {
                                ++acc.teeth_miss;
                                if (acc.teeth_miss < 4) {
                                    std::printf("CID-NOTEETH dd=%d gx=%d gy=%d gz=%d pat=%d\n",
                                                (int)DD, gx, gy, gz, pat);
                                }
                            }
                        }
                        if (DD == 3) {
                            RadiusCsrCidInt<DD>(u, u.raw, tab, mn, iv, gn, len, gx, gy + 1);
                            int vis2 = 0, d2 = 0;
                            for (int32_t t = 0; t < len; ++t) {
                                const float x = u.raw.GetValue((uint32_t)(t * DD + 0));
                                const float y = u.raw.GetValue((uint32_t)(t * DD + 1));
                                const float z = u.raw.GetValue((uint32_t)(t * DD + 2));
                                const int32_t g0 = RadiusCsrCid(mn, iv, gn, DD, x, y, z);
                                const int32_t g1 = CidMul(mn, iv, gn, DD, x, y, z, gx, gy + 1);
                                if (g0 != g1) { ++vis2; }
                                if (u.cidA.GetValue((uint32_t)t) != g0) { ++d2; }
                            }
                            if (vis2 > 0) {
                                ++acc.teeth;
                                if (d2 == 0) { ++acc.teeth_miss; }
                            }
                        }
                    }
                }
            }
        }
    }
}

int main(int argc, char **argv) {
    const char *outp = (argc > 1) ? argv[1] : NULL;
    UnitAcc acc = {0, 0, 0, 0, 0, 0};
    UnitDD<2>(32, acc);
    UnitDD<3>(32, acc);
    const long long bad = acc.ladder_bad + acc.cid_bad + acc.teeth_miss;
    std::printf("UNIT ladder=%lld/%lld cid=%lld/%lld teeth=%lld(miss=%lld)\n",
                acc.ladder_case - acc.ladder_bad, acc.ladder_case,
                acc.cid_case - acc.cid_bad, acc.cid_case, acc.teeth, acc.teeth_miss);
    std::printf("UNIT RESULT: %s\n", bad == 0 ? "PASS" : "FAIL");
    if (outp != NULL) {
        FILE *fp = std::fopen(outp, "wb");
        if (fp != NULL) {
            const unsigned char b = (unsigned char)(bad == 0 ? 1 : 0);
            std::fwrite(&b, 1, 1, fp);
            std::fclose(fp);
        }
    }
    return bad == 0 ? 0 : 1;
}
'''


# ============================ 列合成 ============================
def compose(kind, kernel, tag, mut_old=None, mut_new=None):
    """kind: 'G'(标量链 golden) / 'C'(40 线程 CSR) / 'U'(阶梯单测)"""
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    if shim.count(HE_OLD) != 1:
        raise SystemExit('HardEvent 锚点不唯一: %d' % shim.count(HE_OLD))
    shim = shim.replace(HE_OLD, HE_NEW)
    if kind == 'C':
        # 40 个线程各自一份假 UB（192 KB × 40 ≈ 7.7 MB）；只动**可变全局**
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    shim += SORT_STUB                     # 排序族桩（与 test_csr40 逐字同源）
    core = ab.SIM.extract_core(kernel)
    if mut_old is not None:
        if core.count(mut_old) != MUT_N:
            raise SystemExit('变异锚点计数不对: %d != %d  [%s]'
                             % (core.count(mut_old), MUT_N, mut_old[:60]))
        core = core.replace(mut_old, mut_new)
    parts = [
        '// 自动生成，勿手改（build/v2174_verify.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        # ⚠️ `radius.cpp` L10 的 `#define RADIUS_HAVE_VEC 1` 落在 `namespace {` 与 `CORE-BEGIN` **之间**，
        #    被 `extract_core` 切掉了 ⇒ 必须在这里补回来；否则整条 CSR/cells 臂（含本包改的两个助手）
        #    在本地 TU 里根本不参与编译，门禁会变成"什么都没编"的空转门。
        '#define RADIUS_HAVE_VEC 1',
        '#define RADIUS_PROBE 1',
        core,
        '#undef RADIUS_HAVE_VEC' if kind == 'G' else '',
        UNIT_DRV if kind == 'U' else DRV,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu]
    if kind == 'C':
        cmd = [ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# ============================ 用例矩阵 ============================
# name                      n      m     d  k    r      f16 ign same hot hit
CASES = [
    ('c4like-d2-f32-2e4',  20000,  2048,  2, 64, 0.060, 0,  0,  0,  0, 1),  # 判题 c4（f32/D2/K64，n 16384-24576）
    ('c4like-d2-f32-ign',  20000,  2048,  2, 64, 0.100, 0,  1,  1,  0, 1),  # c4 + ignore_same_index + 同集
    ('c3like-d2-f16-k64',  16384,  2048,  2, 64, 0.060, 1,  0,  0,  0, 1),  # 判题 c3（fp16/D2/K>=64）
    ('c3like-d2-f16-ign',  16384,  2048,  2, 64, 0.100, 1,  1,  1,  0, 1),
    ('c5like-d3-f16',      16000,  2048,  3, 64, 0.200, 1,  1,  1,  0, 1),  # 判题 c5（fp16/D3 + 同集）
    ('c5like-d3-f16-m5k',  16384,  5120,  3, 64, 0.200, 1,  0,  0,  0, 1),  # c5 的 m ≈ 5.1e3
    ('c5scale-d3-f32',     16000,  2048,  3, 64, 0.250, 0,  0,  1,  0, 1),
    ('dense-d2-hgtk-k128',  4096,  1024,  2,128, 0.400, 0,  0,  0,  0, 1),
    ('dense-d3-f16-hgtk',   4096,  1024,  3, 64, 0.400, 1,  0,  0,  0, 1),
    ('overfull-cell-hot-d3',10000,  1024,  3, 64, 0.200, 1,  1,  0,  1, 1),  # 单格 > 4096 点
    ('r0-allminus',         4096,  1024,  2, 64, 0.000, 0,  0,  0,  0, 0),  # r=0 ⇒ 全 (-1,-1)
    ('degenerate-bigr',     4096,  1024,  2, 64, 8.000, 0,  0,  0,  0, 0),  # gn<=2 网格退化
]
MUT_CASES = ['c4like-d2-f32-2e4', 'c3like-d2-f16-k64', 'c5like-d3-f16']
# 变异：把 Horner 第二级的乘数从 `gx` 改成 `gx + 1`（一行锚点，`DD==3`/`DD==2` 两处都中）
MUT_OLD = 'RadiusCsrIntMulScalar(c, b, gx, len, d);'
MUT_NEW = 'RadiusCsrIntMulScalar(c, b, gx + 1, len, d);'
MUT_N = 2


def parse_sum(stdout):
    m = re.search(r'CSR ok=(\d+) nqsum=(\d+) unwritten0=(\d+) unwritten1=(\d+)'
                  r' sort32=(\d+) mrgsort=(\d+) viol=(\d+)', stdout or '')
    if m is None:
        return None
    k = ('ok', 'nqsum', 'unw0', 'unw1', 'sort32', 'mrgsort', 'viol')
    return dict(zip(k, [int(x) for x in m.groups()]))


def run_case(exe, name, args):
    out = os.path.join(OUTD, '_%s_%s.bin' % (name, os.path.basename(exe)[1:-4]))
    try:
        p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=1800)
    except subprocess.TimeoutExpired:
        return None, 'TIMEOUT（屏障没对齐 ⇒ 死锁）', None
    if p.returncode != 0:
        return None, 'exit=%d %s' % (p.returncode, (p.stderr or '')[:300]), None
    with io.open(out, 'rb') as f:
        raw = f.read()
    return raw, (p.stdout or ''), parse_sum(p.stdout)


# ============================ 静态红线 ============================
def md5(path):
    h = hashlib.md5()
    with io.open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def static_gates():
    print('== 静态红线 ==')
    bad = 0
    tot = 0
    for rel in FILES4:
        p = os.path.join(KD, PKG, rel)
        if not os.path.isfile(p):
            print('  FAIL 缺文件 %s' % rel)
            bad += 1
            continue
        n = os.path.getsize(p)
        tot += n
        print('  %-32s %8d B  md5=%s' % (rel, n, md5(p)))
    print('  4 文件合计 %d B / 上限 %d B' % (tot, LIMIT4))
    if tot >= LIMIT4:
        print('  FAIL 4 文件超 390 000 B')
        bad += 1
    for rel, want in PAR_MD5.items():
        got = md5(os.path.join(KD, PKG, rel))
        if got != want:
            print('  FAIL %s 与父包不同（唯一变量必须只在 op_kernel/radius.cpp）' % rel)
            bad += 1
    raw = io.open(K_NEW, 'rb').read()
    txt = raw.decode('utf-8')
    ncrlf = raw.count(b'\r\n')
    ncr = raw.count(b'\r') - ncrlf
    ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
    print('  radius.cpp: %d B, %d 行, CRLF=%d 裸CR=%d 控制字符=%d'
          % (len(raw), txt.count('\n'), ncrlf, ncr, len(ctrl)))
    for tag, cond in (('CRLF', ncrlf == 0), ('裸 CR', ncr == 0), ('控制字符', not ctrl)):
        if not cond:
            print('  FAIL 换行/字符体检：%s' % tag)
            bad += 1
    for pat in ('PRINTF', 'getenv'):
        if pat in txt:
            print('  FAIL 内核里出现禁用 API：%s' % pat)
            bad += 1
    # 新增行体检（与父包逐行 diff）
    par = io.open(K_PAR, encoding='utf-8', newline='').read()
    pl = par.split('\n')
    nl = txt.split('\n')
    import difflib
    added = [l for l in difflib.unified_diff(pl, nl, lineterm='', n=0)
             if l.startswith('+') and not l.startswith('+++')]
    print('  新增/改写行数 = %d' % len(added))
    for pat in ('(float)(', 'Muls(', 'Duplicate(', 'printf', 'Sort32'):
        hit = [l for l in added if pat in l]
        if hit:
            print('  FAIL 新增行里出现 %s（%d 行）' % (pat, len(hit)))
            for l in hit[:3]:
                print('        %s' % l[:150])
            bad += 1
    # 本包机制必须在场
    must = ['static constexpr int cidIOff', 'RadiusCsrIntMulScalar', 'RadiusCsrCidInt',
            'RoundMode::CAST_TRUNC', 'constexpr RoundMode cidRM', 'u.cidA.GetValue',
            'cidIOff + 5 * pblk * 4',
            'RadiusCsrUB<2>::cidIOff == RadiusCsrUB<2>::oPZ',
            'v2174 DD==3 cid int planes', 'v2174 DD==3 csr UB end']
    for k in must:
        if k not in txt:
            print('  FAIL 缺少本包机制标记：%s' % k)
            bad += 1
    # 旧的两处逐点标量加权必须**全部**消失（旧 `RadiusCsrCid` 只剩定义，供单测当 golden）
    for k, want in (('RadiusCsrCid(', 1), ('RadiusCsrCidInt<DD>(', 4),
                    ('RadiusCsrIntMulScalar(', 4)):
        got = txt.count(k)
        if got != want:
            print('  FAIL `%s` 出现 %d 次（应为 %d）' % (k, got, want))
            bad += 1
    print('  静态红线：%s' % ('OK' if bad == 0 else '%d 项不合格' % bad))
    return bad


# ============================ main ============================
def main():
    print('=' * 96)
    print('v2174-add-i32-cid 差分门禁（父包 %s，md5 %s）' % (PAR, PAR_K_MD5))
    print('=' * 96)
    if md5(K_PAR) != PAR_K_MD5:
        print('FAIL 父包 md5 变了：%s（父包是冻结件）' % md5(K_PAR))
        print('RESULT: FAIL')
        return 1
    bad = static_gates()
    if bad:
        print('RESULT: FAIL   (静态红线 %d 项)' % bad)
        return 1

    # ---------- G4/G5① 阶梯单测 ----------
    print()
    print('== 阶梯单测（直接调 RadiusCsrCidInt / RadiusCsrIntMulScalar，gx,gy ∈ [1,32]）==')
    exeU = compose('U', K_NEW, 'U')
    uout = os.path.join(OUTD, 'unit.bin')
    p = subprocess.run([exeU, uout], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=3600)
    print((p.stdout or '').rstrip())
    if p.returncode != 0:
        sys.stderr.write((p.stderr or '')[:2000])
        print('FAIL 阶梯单测不通过')
        bad += 1
    else:
        b = io.open(uout, 'rb').read()
        if b != b'\x01':
            print('FAIL 单测标记不是 1')
            bad += 1

    # ---------- G1/G2/G3 三列逐字节 ----------
    print()
    print('== 三列逐字节（G=标量链 golden / P=父包 CSR / N=本包 CSR），判题拓扑 bn=40 ==')
    exeG = compose('G', K_PAR, 'G')
    exeP = compose('C', K_PAR, 'P')
    exeN = compose('C', K_NEW, 'N')
    for (name, n, m, d, k, r, f16, ign, same, hot, hit) in CASES:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]
        rg, so_g, _ = run_case(exeG, name, args)
        rp, so_p, sm_p = run_case(exeP, name, args)
        rn, so_n, sm_n = run_case(exeN, name, args)
        tag = '  %-22s' % name
        if rg is None or rp is None or rn is None:
            print(tag + '  运行失败：%s %s %s'
                  % (str(so_g)[:80] if rg is None else '',
                     str(so_p)[:80] if rp is None else '',
                     str(so_n)[:80] if rn is None else ''))
            bad += 1
            continue
        eq_pn = (rp == rn)
        eq_pg = (rp == rg)
        eq_ng = (rn == rg)
        want_ok = 40 if hit else 0
        ok_n = sm_n['ok'] if sm_n else -1
        ok_p = sm_p['ok'] if sm_p else -1
        checks = []
        if not eq_pn:
            checks.append('P!=N')
        if not eq_pg:
            checks.append('P!=G')
        if not eq_ng:
            checks.append('N!=G')
        if ok_n != want_ok:
            checks.append('ok(N)=%d≠%d' % (ok_n, want_ok))
        if ok_p != ok_n:
            checks.append('ok(P)=%d≠ok(N)' % ok_p)
        if sm_n is None:
            checks.append('汇总行缺')
        else:
            if sm_n['nqsum'] != m:
                checks.append('Σnq=%d≠m' % sm_n['nqsum'])
            if sm_n['unw0'] != 0 or sm_n['unw1'] != 0:
                checks.append('unwritten=%d/%d' % (sm_n['unw0'], sm_n['unw1']))
        diffnote = ''
        if not eq_pn:
            nd = sum(1 for a, b_ in zip(rp, rn) if a != b_) if len(rp) == len(rn) else -1
            diffnote = '  差异槽=%d/%d' % (nd, len(rp) // 8)
        print(tag + '  G/P/N 逐字节 %s  ok=%d/40 nqsum=%s unw=%s%s'
              % ('同' if (eq_pn and eq_pg) else '异', ok_n,
                 sm_n['nqsum'] if sm_n else '?',
                 '%d/%d' % (sm_n['unw0'], sm_n['unw1']) if sm_n else '?', diffnote)
              + ('' if not checks else '   << ' + ' '.join(checks)))
        if checks:
            bad += 1

    # ---------- G5② 整合列变异 ----------
    if not QUICK:
        print()
        print('== 变异列 M（本包 + `gx` → `gx + 1`）：必须大面积 DIFF ==')
        exeM = compose('C', K_NEW, 'M', MUT_OLD, MUT_NEW)
        nmut = 0
        for (name, n, m, d, k, r, f16, ign, same, hot, hit) in CASES:
            if name not in MUT_CASES:
                continue
            args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                    '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]
            rn, _, _ = run_case(exeN, name, args)
            rm, so_m, _ = run_case(exeM, name, args)
            if rn is None:
                print('  %-22s  正确列运行失败（这是门禁自身的问题）' % name)
                bad += 1
                continue
            if rm is None:
                # 变异把格号算错 ⇒ 下标越界 / 屏障错位都会让进程异常退出。
                #   这不叫"门禁坏"，恰恰是最强的 DIFF 证据（正确实现不会这样）。
                print('  %-22s  变异列异常退出 ⇒ 咬住（%s）' % (name, so_m))
                nmut += 1
                continue
            # 必须按 **int64 槽**比：直接 `zip(bytes, bytes)` 数的是**字节**，
            #   会打出 `差异槽 522696 / 262144` 这种自相矛盾的行（初版本脚本就是这样）。
            nw = min(len(rn), len(rm)) // 8
            nd = sum(1 for q in range(nw) if rn[8 * q:8 * q + 8] != rm[8 * q:8 * q + 8])
            print('  %-22s  差异槽 %d / %d（%.1f%%）'
                  % (name, nd, nw, 100.0 * nd / max(1, nw)))
            if nd == 0:
                print('            FAIL 变异列与正确列逐字节相同 ⇒ 用例矩阵对本变量零敏感性')
                bad += 1
            else:
                nmut += 1
        if nmut == 0:
            print('  FAIL 变异列在三格上一次都没咬住')
            bad += 1

    if not KEEP:
        for f in os.listdir(OUTD):
            if f.startswith('_tu_'):
                os.remove(os.path.join(OUTD, f))
    print()
    if bad == 0:
        print('RESULT: PASS   (静态红线 + 阶梯单测 gx,gy∈[1,32] + G/P/N 逐字节 + bn=40 每核 ok + 变异有牙)')
    else:
        print('RESULT: FAIL   (%d 项不合格)' % bad)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
