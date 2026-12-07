# -*- coding: utf-8 -*-
"""v1861-us4-gm12 专用门禁 —— **血统 = `v1791-small-direct-gm`**（现行最高分包 34.58；
`v1860-c2direct` 判题 33.43 已判负、**不继承**）。

继承 `build/v1860_us4/test_us4.py` 的 32 B 颗粒度断言与 `DC_MIS == 0`，再补四块本包独有的盲点：

1. **`GatherMask` 的「内置固定模式」重载在本地 shim 里根本不存在。**
   `build/research/2dtile/shim2dt.h`（冻结文件）只有「用户自定义 Tensor 掩码 + `reduceMode`」那一个重载：
       `GatherMask(dst, src, LocalTensor<uint32_t> mask, bool srcMode, calCount, {…}, selectCnt)`
   而本包 kernel 的 `DD==2` 分支用的是官方**内置固定模式**重载：
       `GatherMask(dst, src, uint8_t src1Pattern, bool reduceMode, uint32_t mask, {…}, rsvdCnt)`
   ⇒ 本脚本在 TU 里**按官方语义精确补一份**（`build/cb01/root/_api_GatherMask.txt` L196–L215 模式表 +
   L378–L450 官方样例题），含 `rsvdCnt` 与「dst 按 repeat 整块写 `[0, rep*32)`」这条**真机行为**。
   ⚠️ 这个桩只活在本脚本拼出的 TU 里，不进提交面、不污染真机编译（内核源码里没有它）。
   计数 `G12` = 该重载的调用次数 ⇒「机制真的跑了」的证据（AGENTS §9 ⑳：五门全绿但机制触发 0 次 = 白干）。

2. **🔴 本包最大的 WA 风险：`GatherMask` 会把 `[nvu, al)` 的尾部覆盖成 `raw` 里的垃圾。**
   血统包靠「先 `Duplicate` 毒化 `[pf, al)`、再 `Gather` 只写 `[0, nvu)`」保住尾部；
   `GatherMask`（Normal 模式）dst 按 repeat **整块写** `[0, rep*32) = [0, al)` ⇒ 预毒区被整块冲掉。
   若 `raw[n*DD, al*DD)` 这段**DMA 从未写过**的 UB 残留值 `<= r2`，就会凭空冒出 `j ∈ [n, al)` 的假命中
   ⇒ 输出越界 + first-K 槽位被垃圾占用 = 真机 WA，而本地五道常设门禁**一条都查不出来**。
   对策三层：
     (a) **脏 UB 陷阱**：drv 每次调核**之前**把整块 `g_vec_ub` `memset` 成 `0x00` ⇒ 未写过的 lane 恒 `0.0f`
         ⇒ 对「查询点在原点」的用例，距离恰为 0 ⇒ 一定命中。这是**最坏情形**，不是运气。
     (b) **非 64 倍数 `n`**：`n = 65 / 449 / 513 / 1001 / 2047` ⇒ `[nvu, al)` 毒化区真的非空
         （`n = 448` 是对照组：`al == nvu`，两段毒化都必须走不到）。
     (c) **两组陷阱存活自检**（都只在本脚本拼的 TU 里改，提交面一字不动）：
         · tag=`X`：**只删**新加的两段尾毒化 ⇒ 期望输出**逐字节不变**。这不是"毒化没用"，而是
           **反过来证明脏尾漏不进输出**：压实时 `GatherMask(..., true, nvu, …)` 的 `calCount = nvu`
           把掩码尾部整段截断（官方 L273–L275 `rsvdCnt` 口径 + shim L396 `for (i < calCount)` 同形）
           ⇒ `j ∈ [n, al)` 的假命中根本不会进 `selv`。**X 列绿 = 这条 hazard 已被既有的截断挡住。**
         · tag=`M`：删毒化 **并且** 把压实 `calCount` 放大到 `al` ⇒ 期望**必须失败**（越界 / 假命中）。
           它证明 X 列的"不变"是**有牙的结论**：陷阱装置本身抓得到脏尾漏出，不是死断言
           （AGENTS「本地绿 ≠ 断言有效」）。真机上仍按血统包的不变量把 `[nvu, al)` 毒成 `GRID_FAR`
           —— 成本只有每核 ≤7 次 `SetValue` + 2 次 `Duplicate`（**不是每查询**），且与血统包逐位等价。

3. **`bn=10` 这个 host 档位（杠杆 2）在五道常设门禁里是零覆盖**（它们全跑 `bn=1`，AGENTS §9 ⑳）。
   ⇒ 本脚本对 `m ∈ {33,40,48,75}` 各跑 `bn=10` 与 `bn=20` 两档，并断言：
     · 每个核 `ok=1`（全部核都进 `RadiusSmallDirect`，一个核回退就整格收益归零）；
     · `Σ nq == m`（drv 逐核上报 `V1861 CORE bid=… ok=… nq=…`）；
     · `max nq <= 16` 且 `max nq * kk <= 1024`（血统包的入核闸，见 v1791 L1895）。
   另有纯算术镜像 `chk_cap_math()` 复核 host 那条新谓词与 `B=10` 的容量账。

4. **`RadiusSmallDirect` 的入口闸变了**（本包血统是 v1791，不是 v1860）：
   `nq <= 16`（v1860 是 128）、且要求 `!seg || bx == 1` ⇒ **c2（bx>1）根本不进这个核**。
   ⇒ 用例矩阵里既有 `bx == 1` 的 hit 类（真跑新机制），也有 `bx > 1` 的回退类
   （只为证明"c2 那条路逐字节没变"，因为 c2 也吃 host 的 `B=10`）。

## 用法

    python -X utf8 -B build/v1861_us4/test_v1861.py [包名，默认 v1861-us4-gm12] [-v]

判据：`RESULT: PASS` =
  · A 列（标量 oracle）与 B 列（`SMALL_US=true` 向量臂）**逐字节相同**（全部用例）；
  · 每条用例 `DC_MIS == 0`、`UB_IN == 0`、`UB_OPS > 0`、`FALLBACK == 0`（hit 类）、`SD_NQ == m`；
  · `G12_bad == 0`；DD==2 的 hit 用例 `G12 >= 2`、DD==3 的 hit 用例 `G12 == 0`、回退类 `G12 == 0`；
  · 输出值域 / 哨兵 / 表头 / body 长度全对；
  · T 类用例在 tag=`X`（删掉尾毒化）上**必须失败**（陷阱存活）；
  · 源码锚点 + `CRLF == 0` + `(float)(无符号)` 零处。
⚠️ 本脚本只证**语义 / 落盘 / 对齐**，**对 µs 零信息**（AGENTS §7：仿真不能当性能证据）。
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
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
PKG = argv[0] if argv else 'v1861-us4-gm12'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
assert os.path.isfile(HOST), HOST

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

import numpy as np  # noqa: E402  （ab2dt 已经 import 过，这里只为本脚本自己建用例）

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ----------------------------------------------------------------------------- TU 注入体
# (1) 计数器 + 退出时打 stderr（放在 shim **之前**，shim 里的 DataCopy / 新重载要引用它们）
PRE = '''
// ===== [v1861_us4 注入 · 只在本 TU 内生效，不改任何既有文件] =====
//   g_dc_gm / g_dc_mis : GM->UB DataCopy 次数 / 基址非 32 B 对齐次数（真机上后者 = vector core exception）
//   g_sd_ok / g_sd_nq   : RadiusSmallDirect 命中次数 / 命中覆盖的查询总数
//   g_gm12 / g_gm12_bad : 内置固定模式 GatherMask 调用次数 / 参数不合官方语义的次数
//   g_ub_bad / g_ub_ops : 向量/搬运 op 的**张量实参**里 UB 字节偏移 % 32 != 0 的个数 / 被检查的总个数
//     （`UB_OPS` 是"检查真的跑了"的分母，不是装饰）
static long long g_dc_gm = 0;
static long long g_dc_mis = 0;
static long long g_sd_ok = 0;
static long long g_sd_nq = 0;
static long long g_gm12 = 0;
static long long g_gm12_bad = 0;
static long long g_ub_bad = 0;
static long long g_ub_ops = 0;
static long long g_ub_in = 0;
static long long g_ub_aux = 0;
static int       g_ub_arm = 0;
// 两级口径（同 v1860_us4）：严格级 = 写粒度 / Gather(.dst) 的 32 B 硬约束；info 级 = 读侧实参，只报不判。
#define V1861_UACHKV(t, op, tier) do { \\
    ++g_ub_ops; \\
    const unsigned long long _uo = (unsigned long long)((uintptr_t)(const void *)((t).p) \\
                                    - (uintptr_t)(const void *)::AscendC::g_vec_ub); \\
    if ((_uo & 31ull) != 0ull) { \\
        ++g_ub_bad; \\
        if ((tier) == 0) { ++g_ub_aux; } else if (g_ub_arm) { ++g_ub_in; } \\
        if (g_ub_bad <= 6) { fprintf(stderr, "V1861 UBALIGN %s off=%llu tier=%d arm=%d\\n", (op), _uo, (tier), g_ub_arm); } \\
    } \\
} while (0)
#define V1861_UACHK(t) V1861_UACHKV(t, #t, 1)
struct V1861Rep {
    ~V1861Rep() {
        fprintf(stderr, "V1861 DC_GM=%lld DC_MIS=%lld SD_OK=%lld SD_NQ=%lld G12=%lld G12_BAD=%lld"
                        " UB_BAD=%lld UB_OPS=%lld UB_IN=%lld UB_AUX=%lld\\n",
                g_dc_gm, g_dc_mis, g_sd_ok, g_sd_nq, g_gm12, g_gm12_bad,
                g_ub_bad, g_ub_ops, g_ub_in, g_ub_aux);
    }
};
static V1861Rep g_v1861_rep;
'''

# (2) shim 里缺的「内置固定模式」GatherMask 重载（官方 L196–L215 / L378–L450 语义）
GMSK_ANCHOR = '    selectCnt = (uint64_t)w;\n}\n'
GMSK_PATCH = r'''    selectCnt = (uint64_t)w;
}

// ===== [v1861 · 本地 TU 补丁] `GatherMask` 的「内置固定模式」重载（官方 L378–L450 形态）=====
//   为什么必须补：`build/research/2dtile/shim2dt.h` 是**冻结文件**，只实现了
//   「用户自定义 Tensor 掩码 + reduceMode」那一个重载；本包 `DD==2` 分支用的
//   `GatherMask(dst, src, uint8_t pattern, bool reduceMode, uint32_t mask, {…}, rsvdCnt)`
//   在本地**缺声明**（真机上它来自 CANN 头，不需要我们补）。
//   语义（官方 _api_GatherMask.txt）：
//     · L196–L215：`src1Pattern` 内置固定模式 1..7；1 = 0101… 取偶数索引、2 = 1010… 取奇数索引；
//     · L221–L239：`reduceMode = false`（Normal）⇒ **每个 repeat 处理 256 Bytes**
//       （T=float ⇒ 64 个元素），`mask` 无效、建议 0；
//     · L226/L277–L290：`src0BlockStride` 单位 DataBlock(32 B)、`src0RepeatStride` 单位 DataBlock；
//     · L273–L275：`rsvdCnt` = 筛选后保留下来的元素计数 = dst 里真正被写的元素个数。
//   位置参数映射（**别被 shim 的成员名骗**）：本 TU 的 `GatherMaskParams` 是 shim 的结构体
//     { uint8_t src1Pattern; uint8_t src0BlockStride; uint16_t src0RepeatStride; uint16_t src1RepeatStride; }
//   而官方结构体四个成员是
//     { uint8_t src0BlockStride; uint8_t repeatTimes; uint16_t src0RepeatStride; uint16_t src1RepeatStride; }
//   ⇒ 内核源码里那个花括号 `{1, greps, 8, 0}` 在两边**按位置**一一对应（名字不同、类型宽度相同）。
template <typename T>
inline void GatherMask(LocalTensor<T> dst, const LocalTensor<T> &src, uint8_t src1Pattern,
                       bool reduceMode, uint32_t mask, GatherMaskParams p, uint64_t &rsvdCnt) {
    ++g_n_vec; ++g_n_gmsk; ++g_gm12;
    const uint8_t  s0Block = p.src1Pattern;       // 官方第 1 成员 src0BlockStride（shim 里名字错位）
    const uint8_t  rep     = p.src0BlockStride;   // 官方第 2 成员 repeatTimes
    const uint16_t s0Rep   = p.src0RepeatStride;  // 官方第 3 成员 src0RepeatStride（单位 DataBlock）
    const uint16_t s1Rep   = p.src1RepeatStride;  // 官方第 4 成员（内置模式不使用）
    if (reduceMode || (mask != 0u) || (src1Pattern < 1u) || (src1Pattern > 7u) ||
        (s0Block != 1u) || (s0Rep == 0u) || (rep == 0u) || (s1Rep != 0u)) {
        ++g_gm12_bad;
        fprintf(stderr, "V1861 G12ARG pat=%u red=%d mask=%u s0b=%u rep=%u s0r=%u s1r=%u\n",
                (unsigned)src1Pattern, (int)reduceMode, mask, (unsigned)s0Block,
                (unsigned)rep, (unsigned)s0Rep, (unsigned)s1Rep);
    }
    V1861_UACHKV(dst, "GatherMask.fix.dst", 1);
    V1861_UACHKV(src, "GatherMask.fix.src", 0);
    // 每个 repeat 吃 256 B = 64 个 float；模式 1/2 各选 32 个，3~6 各选 16 个，7 全选 64 个。
    const uint32_t per = 64u;
    uint32_t w = 0u;
    for (uint32_t r = 0u; r < (uint32_t)rep; ++r) {
        // 相邻迭代在 src 上前进 s0Rep 个 DataBlock（1 DataBlock = 8 个 float）
        const uint32_t base = r * (uint32_t)s0Rep * 8u;
        for (uint32_t i = 0u; i < per; ++i) {
            bool take;
            if (src1Pattern == 1u)      { take = ((i & 1u) == 0u); }
            else if (src1Pattern == 2u) { take = ((i & 1u) == 1u); }
            else if (src1Pattern == 7u) { take = true; }
            else                        { take = ((i & 3u) == (uint32_t)(src1Pattern - 3u)); }
            if (take) { dst.p[w++] = src.p[base + i]; }
        }
    }
    rsvdCnt = (uint64_t)w;
}
'''

# (3) shim 里 DataCopy 的 GM 基址 32 B 陷阱
DC_OLD = ('inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n'
          '    ++g_n_dcc; ++g_n_dc;')
DC_NEW = ('inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n'
          '    ++g_dc_gm;\n'
          '    if ((((uintptr_t)(const void *)src.p) & 31u) != 0u) { ++g_dc_mis; }\n'
          '    V1861_UACHK(dst);\n'
          '    ++g_n_dcc; ++g_n_dc;')

# (4) UB 偏移 32 B 陷阱（锚点逐条取自 shim2dt.h，均在内存里改）
UB_PATCHES = [
    ('inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;',
     'inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;\n'
     '    V1861_UACHKV(dst, "Duplicate.dst", 1);'),
    ('inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     'inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;\n'
     '    V1861_UACHKV(dst, "Adds.dst", 1); V1861_UACHKV(src, "Adds.src", 0);'),
    ('inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     'inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;\n'
     '    V1861_UACHKV(dst, "Muls.dst", 1); V1861_UACHKV(src, "Muls.src", 0);'),
    ('inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;',
     'inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;\n'
     '    V1861_UACHKV(dst, "Add.dst", 1); V1861_UACHKV(a, "Add.a", 0); V1861_UACHKV(b, "Add.b", 0);'),
    ('inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;',
     'inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;\n'
     '    V1861_UACHKV(dst, "Mul.dst", 1); V1861_UACHKV(a, "Mul.a", 0); V1861_UACHKV(b, "Mul.b", 0);'),
    ('inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {\n    (void)rm;',
     'inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {\n    (void)rm;\n'
     '    V1861_UACHKV(dst, "CastH2F.dst", 1); V1861_UACHKV(src, "CastH2F.src", 0);'),
    ('inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {\n    (void)rm;',
     'inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {\n    (void)rm;\n'
     '    V1861_UACHKV(dst, "CastF2H.dst", 1); V1861_UACHKV(src, "CastF2H.src", 0);'),
    ('                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {',
     '                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {\n'
     '    V1861_UACHKV(dst, "Gather.dst", 1); V1861_UACHKV(src, "Gather.src", 0);\n'
     '    V1861_UACHKV(srcOffset, "Gather.off", 0);'),
    ('    (void)srcMode; ++g_n_vec; ++g_n_gmsk;',
     '    (void)srcMode; ++g_n_vec; ++g_n_gmsk;\n'
     '    V1861_UACHKV(dst, "GatherMask.dst", 1); V1861_UACHKV(src, "GatherMask.src", 0);\n'
     '    V1861_UACHKV(mask, "GatherMask.mask", 0);'),
    ('inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n'
     '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);',
     'inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n'
     '    V1861_UACHKV(src, "DataCopyPadOut.src", 1);\n'
     '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);'),
]

# drv：SMALL_US 由默认 false 改成 true + 逐核上报 ok/nq（AGENTS §9 ⑳「每核 ok 计数 + Σnq == m」）
DRV_OLD = '        RadiusRunRange<DD, FP16>(a);'
DRV_NEW = ('        { const long long okb = g_sd_ok; const long long nqb = g_sd_nq;\n'
           '          RadiusRunRange<DD, FP16, true>(a);\n'
           '          fprintf(stderr, "V1861 CORE bid=%lld ok=%d nq=%lld\\n", (long long)bid,\n'
           '                  (g_sd_ok > okb) ? 1 : 0, (long long)(g_sd_nq - nqb));\n'
           '          if (g_sd_ok == okb) { fprintf(stderr, "V1861 FALLBACK bid=%lld\\n", (long long)bid); } }')
# 陷阱存活自检（只给 tag='T' 编）：故意造一个 UB 偏移 = 4 的向量写 ⇒ UB_BAD 必须 >= 1
DRV_BAD = ('\n        { AscendC::LocalTensor<int32_t> bt(AscendC::TPosition::VECCALC, 4u, 64u);\n'
           '          AscendC::Duplicate(bt, (int32_t)-1, 8u); }\n')
# 🔴 脏 UB 陷阱：每次调核之前把整块 UB 清成 0x00 ⇒ float 就是 0.0f。
#   对"查询点在原点"的用例，未毒化的尾 lane 距离恰为 0 ⇒ 必命中 ⇒ 假命中一定可见（最坏情形）。
DRV_UBFILL_OLD = '        RadiusCoreArgs a;'
DRV_UBFILL_NEW = ('        // [v1861] 脏 UB 陷阱：真机 UB 未初始化，本地清零 = 最坏情形（0.0f 恰好命中原点查询）\n'
                  '        memset(AscendC::g_vec_ub, 0, sizeof(AscendC::g_vec_ub));\n'
                  '        RadiusCoreArgs a;')

# drv 夹具保真（同 v1860_us4）：真机 x/y/out 三块 GM 都是框架 512 B 对齐分配的
DRV_XY_OLD = ('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
              '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());')
DRV_XY_NEW = ('    static uint8_t g_xa[262144] __attribute__((aligned(512)));\n'
              '    static uint8_t g_ya[262144] __attribute__((aligned(512)));\n'
              '    memcpy(g_xa, c.xbuf.data(), c.xbuf.size());\n'
              '    memcpy(g_ya, c.ybuf.data(), c.ybuf.size());\n'
              '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(g_xa);\n'
              '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(g_ya);')
DRV_BIG_OLD = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_BIG_NEW = ('    static std::vector<int64_t> bigv;\n'
               '    bigv.assign((size_t)(2 * E + 2 * PAD) + 64, 424242);\n'
               '    int64_t *bigp = bigv.data();\n'
               '    int64_t *big = bigp + (int64_t)(((64u - ((uintptr_t)bigp & 63u)) & 63u) / 8u);')
DRV_O0_OLD = '    __gm__ int64_t *o0 = big.data() + PAD;'
DRV_O0_NEW = '    __gm__ int64_t *o0 = big + PAD;'

# core：记录 SmallDirect 命中（`Σnq == m` 的分子 + "每核 ok" 的判据）
CORE_OLD = '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
CORE_NEW = ('        { g_ub_arm = 1;\n'
            '          const bool ok_ = RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n'
            '          g_ub_arm = 0;\n'
            '          if (ok_) { ++g_sd_ok; g_sd_nq += (qs1 - qs0); }\n'
            '          if (ok_) { return; } }')

# 陷阱存活自检（tag='X'）：把 DD==2 的两段尾毒化删掉（**只在本脚本拼的 TU 里删**）
POISON_A = ('                c0.SetValue(j, GRID_FAR);\n'
            '                c1.SetValue(j, GRID_FAR);\n')
POISON_B = ('            Duplicate(c0[nvu8], GRID_FAR, al - nvu8);\n'
            '            Duplicate(c1[nvu8], GRID_FAR, al - nvu8);\n')
# 陷阱存活自检（tag='M'）：在**删掉毒化**的基础上，把压实那一步的 `calCount` 从 `nvu` 放大到 `al`
#   （= 假设掩码尾部也被读）。这才让"脏尾能漏进输出"这条 hazard 在本地可复现；
#   单独删毒化（tag='X'）不会失败，因为真代码的压实本来就在 `nvu` 处截断（见 docstring §2）。
CMP_OLD = 'GatherMask(o1i[rowOff], ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);'
CMP_NEW = 'GatherMask(o1i[rowOff], ixi, mk8.ReinterpretCast<uint32_t>(), true, al, {1, 1, 0, 0}, selv);'


def compose(vec, tag, bad=False, strip_poison=False, read_tail=False):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    assert shim.count(DC_OLD) == 1, 'DataCopy 注入锚点不唯一'
    shim = shim.replace(DC_OLD, DC_NEW)
    for o, n in UB_PATCHES:
        assert shim.count(o) == 1, 'UB 对齐陷阱锚点不唯一: %r' % o[:52]
        shim = shim.replace(o, n)
    # 补内置固定模式 GatherMask 重载（接在 shim 的掩码重载之后、同一 namespace 里）
    assert shim.count(GMSK_ANCHOR) == 1, 'GatherMask 掩码重载尾锚点不唯一'
    shim = shim.replace(GMSK_ANCHOR, GMSK_PATCH)
    assert drv.count(DRV_OLD) == 1, 'drv 调用点锚点不唯一'
    drv = drv.replace(DRV_OLD, DRV_NEW + (DRV_BAD if bad else ''))
    assert drv.count(DRV_UBFILL_OLD) == 1, 'drv UB 清零锚点不唯一'
    drv = drv.replace(DRV_UBFILL_OLD, DRV_UBFILL_NEW)
    for o, n in ((DRV_XY_OLD, DRV_XY_NEW), (DRV_BIG_OLD, DRV_BIG_NEW), (DRV_O0_OLD, DRV_O0_NEW)):
        assert drv.count(o) == 1, 'drv 对齐补丁锚点不唯一: %r' % o[:40]
        drv = drv.replace(o, n)
    core = ab.SIM.extract_core(KERNEL)
    if vec:
        assert core.count(CORE_OLD) == 1, 'SmallDirect 调用点锚点不唯一'
        core = core.replace(CORE_OLD, CORE_NEW)
    if strip_poison:
        assert core.count(POISON_A) == 1 and core.count(POISON_B) == 1, '尾毒化锚点不唯一（X 列无法生成）'
        core = core.replace(POISON_A, '').replace(POISON_B, '')
    if read_tail:
        assert core.count(CMP_OLD) == 1, '压实调用点锚点不唯一（M 列无法生成）'
        core = core.replace(CMP_OLD, CMP_NEW)
    parts = [
        '// 自动生成，勿手改（build/v1861_us4/test_v1861.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, PRE,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（oracle）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    s = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if s.returncode != 0:
        sys.stderr.write((s.stdout or '') + (s.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


def run_case(exe, case, out, bn):
    ab.REF.dump_case(case, ab.CASE)
    p = subprocess.run([exe, ab.CASE, out, '1', str(bn)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = p.stderr or ''
    if p.returncode != 0:
        return None, err
    with io.open(out, 'rb') as f:
        raw = f.read()
    return raw, err


def trace(err):
    d = {'DC_GM': 0, 'DC_MIS': 0, 'SD_OK': 0, 'SD_NQ': 0, 'G12': 0, 'G12_BAD': 0,
         'UB_BAD': 0, 'UB_OPS': 0, 'UB_IN': 0, 'UB_AUX': 0, 'FALLBACK': 0,
         'CORE_N': 0, 'CORE_OK': 0, 'CORE_NQ': 0, 'CORE_NQMAX': 0}
    for ln in err.split('\n'):
        if ln.startswith('V1861 DC_GM='):
            for it in ln[len('V1861 '):].split():
                k, v = it.split('=')
                d[k] = int(v)
        elif ln.startswith('V1861 FALLBACK'):
            d['FALLBACK'] += 1
        elif ln.startswith('V1861 CORE bid='):
            f = dict(x.split('=') for x in ln[len('V1861 CORE '):].split())
            d['CORE_N'] += 1
            d['CORE_OK'] += int(f['ok'])
            nq = int(f['nq'])
            d['CORE_NQ'] += nq
            d['CORE_NQMAX'] = max(d['CORE_NQMAX'], nq)
    return d


# ----------------------------------------------------------------------------- 用例矩阵
def C(name, n, m, d, k, r, dt='f32', ign=False, half=4, px=None, py=None, bn=20,
      same=False, origin=None, hit=True):
    """origin: None / 'first'（只有第 0 条查询在原点） / 'all'（**全部**查询都在原点）"""
    rng = np.random.default_rng(zlib.crc32(name.encode()) & 0xFFFFFFFF)
    gx = ab.cloud(rng, n, d, half)
    gy = gx[:m].copy() if same else ab.cloud(rng, m, d, half)
    if origin:
        gy = gy.copy()
        if origin == 'all':
            gy[:, :] = np.float32(0.0)
        else:
            gy[0] = np.float32(0.0)
    c = ab.REF._mk_case(gx, gy, r, k,
                        px if px is not None else [0, n],
                        py if py is not None else [0, m],
                        ignore_same=ign, dtype=dt)
    return dict(name=name, case=c, bn=bn, hit=hit, n=n, m=m, d=d, k=k, origin=origin)


CASES = [
    # ================= S 类：真进 RadiusSmallDirect 的 hit 用例（D=2 走新机制 / D=3 走老机制）=======
    #   c8 判题形（bx=1、by>1、D=2、m≈40、k=32、稀疏 r=6.0 ⇒ 命中 << K）
    C('c8like-f32-bx1by2', 448, 40, 2, 32, 6.0, half=400, py=[0, 20, 40]),
    C('c8like-f16-bx1by3', 448, 40, 2, 32, 6.0, dt='f16', half=400, py=[0, 14, 27, 40]),
    C('d2-dense-fills-K', 448, 40, 2, 32, 32.0, half=4),
    C('d2-k8', 1024, 40, 2, 8, 6.0, half=400),
    C('d2-nq16-k64-tot1024', 1024, 320, 2, 64, 6.0, half=400, bn=20),   # nq=16、tot=1024（血统包闸的上界）
    C('d2-n2048-upper', 2048, 40, 2, 32, 6.0, half=400),                # al=2048 ⇒ greps=64（uint8 上界）
    C('d2-ign-same', 320, 320, 2, 32, 6.0, ign=True, same=True),        # 同一点集 + nq=16/tot=1024
    C('c1like-f32-d3', 448, 75, 3, 32, 6.0, half=400),                  # D=3 ⇒ G12 必须 == 0
    C('c7like-f16-d3', 448, 75, 3, 32, 6.0, dt='f16', half=400),
    C('d3-k64-dense', 512, 64, 3, 64, 8.0, half=4),
    # ================= F 类：应当 fail-closed 回退（证明闸没松，且旧路逐字节不变）=================
    C('n63-fallback', 63, 40, 2, 32, 6.0, hit=False),
    C('n2049-fallback', 2049, 40, 2, 32, 6.0, half=400, hit=False),
    C('nq17-over', 1024, 340, 2, 32, 6.0, half=400, bn=20, hit=False),   # nq=17 > 16
    C('r0-fallback', 448, 40, 2, 32, 0.0, hit=False),
    C('k72-not-mult8', 448, 40, 2, 72, 6.0, hit=False),
    C('c2like-bx2by2-c2shape', 448, 60, 2, 32, 6.0, half=400,
      px=[0, 224, 448], py=[0, 30, 60], hit=False),        # c2（bx>1）**不进** SmallDirect
    C('c2like-bx3by2', 512, 64, 2, 32, 6.0, px=[0, 100, 300, 512], py=[0, 32, 64], hit=False),
    C('c2like-empty-xbatch', 448, 60, 2, 32, 6.0, px=[0, 224, 224, 448], py=[0, 30, 60], hit=False),
    # ================= T 类（本包核心）：非 64 倍数 n + 脏 raw 尾 + 原点查询 =================
    #   只要 `[nvu, al)` 没被毒住，行 1 就会冒出 `j >= n` 的假命中（0.0f 距原点恰为 0）。
    C('T65-d2-origin-all', 65, 40, 2, 32, 6.0, half=400, origin='all',
      py=[0, 20, 40], bn=10),                                   # al=128，毒区 [65,128) 最大相对占比
    C('T449-d2-origin-all', 449, 40, 2, 32, 6.0, half=400, origin='all', py=[0, 20, 40], bn=10),
    C('T449-d2-origin-all-bn20', 449, 40, 2, 32, 6.0, half=400, origin='all', py=[0, 20, 40], bn=20),
    C('T513-d2-origin-all-f16', 513, 40, 2, 32, 6.0, dt='f16', half=400, origin='all',
      py=[0, 20, 40], bn=10),
    C('T1001-d2-origin-all', 1001, 48, 2, 32, 6.0, half=400, origin='all', py=[0, 24, 48], bn=10),
    C('T1001-d2-origin-first', 1001, 40, 2, 32, 6.0, half=400, origin='first', py=[0, 40], bn=20),
    C('T2047-d2-origin-all', 2047, 40, 2, 32, 6.0, half=400, origin='all', py=[0, 20, 40], bn=10),
    C('T448-d2-exact-no-tail', 448, 40, 2, 32, 6.0, half=400, origin='all', py=[0, 20, 40],
      bn=10),                                                   # 对照组：al == nvu ⇒ 两段毒化都走不到
    # ================= D 类（杠杆 2）：bn=10 / bn=20 双档覆盖 + 每核 nq =================
    C('B10-m33', 448, 33, 2, 32, 6.0, half=400, bn=10),
    C('B20-m33', 448, 33, 2, 32, 6.0, half=400, bn=20),
    C('B10-m40', 448, 40, 2, 32, 6.0, half=400, bn=10),
    C('B20-m40', 448, 40, 2, 32, 6.0, half=400, bn=20),
    C('B10-m48', 448, 48, 2, 32, 6.0, half=400, bn=10),
    C('B20-m48', 448, 48, 2, 32, 6.0, half=400, bn=20),
    C('B10-m40-f16-by2', 448, 40, 2, 32, 6.0, dt='f16', half=400, py=[0, 20, 40], bn=10),
    C('B10-m75-d3', 448, 75, 3, 32, 6.0, half=400, bn=10),      # c1/c7 形：host 不给 10，但核必须支持
    C('B20-m75-d3', 448, 75, 3, 32, 6.0, half=400, bn=20),
]


# ----------------------------------------------------------------------------- 纯算术镜像
def chk_gm12_math():
    """把内核 DD==2 分支的两条公式在 Python 里对 `n ∈ [64,2048]` 全量重算一遍。"""
    bad = []
    for n in range(64, 2049):
        al = ((n + 63) // 64) * 64
        rep = (al * 2) // 64
        if (al * 2) % 64 != 0:
            bad.append(('al-not-64x', n))
        if rep != al // 32:
            bad.append(('rep-def', n, rep))
        if rep > 255:
            bad.append(('u8-overflow', n, rep))
        if rep * 32 != al:
            bad.append(('cover', n, rep * 32, al))
        if rep * 32 < n:
            bad.append(('short', n))
        nvu8 = ((n + 7) // 8) * 8
        if (nvu8 * 4) % 32 != 0:
            bad.append(('dup-align', n, nvu8))
        if nvu8 > al:
            bad.append(('nvu8>al', n, nvu8, al))
    return bad


def chk_cap_math():
    """host 谓词 + B=10 容量账（杠杆 2 的自证）：逐档核 `perCore nq` 与 `Σnq == m`。"""
    bad = []
    # ① 谓词：与血统包逐档对齐（c1/c7 的 m=75 必须仍是 20）
    for m, exp in ((1, 10), (20, 10), (24, 10), (32, 10), (33, 10), (40, 10), (48, 10),
                   (49, 20), (74, 20), (75, 20), (2560, 20), (0, 20)):
        got = 10 if ((m > 0) and (m <= 48)) else 20
        if got != exp:
            bad.append(('cap', m, got, exp))
    # ② B=10 / B=20 的容量账（血统包闸：nq <= 16 且 nq*kk <= 1024）
    for m in (33, 40, 48, 75):
        for bn in (10, 20):
            nqs = [(m * (b + 1)) // bn - (m * b) // bn for b in range(bn)]
            if sum(nqs) != m:
                bad.append(('sigma', m, bn, sum(nqs)))
            if max(nqs) > 16:
                bad.append(('nq>16', m, bn, max(nqs)))
            for kk in (8, 16, 32, 64):
                if max(nqs) * kk > 1024:
                    bad.append(('tot>1024', m, bn, kk, max(nqs) * kk))
            if bn == 10 and (m <= 48) and max(nqs) > 5:
                bad.append(('nq>5', m, bn, max(nqs)))     # c2/c8 判题形：每核 <= 5
    return bad


def chk_src():
    """源码级锚点：新机制在、旧机制没回潮；另外两条红线（CRLF / 无符号→浮点强转）。"""
    t = io.open(KERNEL, encoding='utf-8', newline='').read()
    h = io.open(HOST, encoding='utf-8', newline='').read()
    need_k = [
        # 两条内置固定模式调用（1 = 偶数索引 = x0；2 = 奇数索引 = x1）
        'GatherMask(c0, raw, (uint8_t)1, false, 0u, {1, greps, 8, 0}, gsel0);',
        'GatherMask(c1, raw, (uint8_t)2, false, 0u, {1, greps, 8, 0}, gsel1);',
        'const uint8_t greps = (uint8_t)((al * 2u) / 64u);',
        # DD==2 不再建 ix 表
        'if constexpr (DD != 2) { ixs.SetValue((uint32_t)j, j * st); }',
        'if constexpr (DD != 2) { Adds(ixs[sp], ixs, (int32_t)sp * st, c8); }',
        # 后置尾毒化（标量段 + 32 B 对齐段）
        'const uint32_t nvu8 = (nvu + 7u) & ~7u;',
        'c0.SetValue(j, GRID_FAR);',
        'Duplicate(c0[nvu8], GRID_FAR, al - nvu8);',
        'Duplicate(c1[nvu8], GRID_FAR, al - nvu8);',
        # D=3 必须保留原位表路线（c1/c7 已创纪录，绝对不许动）
        '        Gather(c0, raw, ix, 0u, nvu);',
        '        Gather(c1, raw, ix, 4u, nvu);',
        '        if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }',
    ]
    need_h = [
        'int32_t cap = wide_axis ? block_dim : (((m > 0) && (m <= 48)) ? cap_b_small : 20);',
        'const int32_t cap_b_small = 10;',
        '#ifndef RADIUS_CAP10_OFF',
    ]
    # 反证锚点：① `Gather` 落在任意 `rowOff + t1` 上（v1860 复审 bug①，已被判负淘汰的写法）；
    #   ② 无条件重建字节恒等表；③ DD==2 还走旧 Gather 解交错（4 空格缩进那两行）；④ 旧 host 谓词
    badk = ['{ Gather(o1i[rowOff + t1]',
            'Adds(ixs[sp], ixs, (int32_t)sp * 4, c8);',
            '\n    Gather(c0, raw, ix, 0u, nvu);\n    Gather(c1, raw, ix, 4u, nvu);']
    badh = ['wide_axis ? block_dim : 20;']
    miss = [s for s in need_k if s not in t] + [('host: ' + s) for s in need_h if s not in h]
    back = [s for s in badk if s in t] + [('host: ' + s) for s in badh if s in h]
    crlf = t.count('\r\n') + h.count('\r\n')
    # AICore 红线（AGENTS §4 第 7 条）：`(float)(无符号表达式)` 是编译错误
    unsafe = []
    for m in re.finditer(r'\(float\)\s*\(', t):
        tail = t[m.end():m.end() + 60]
        if ('uint' in tail) or ('unsigned' in tail):
            unsafe.append(t[max(0, m.start() - 40):m.end() + 40].replace('\n', ' '))
    return miss, back, crlf, unsafe


# ----------------------------------------------------------------------------- 主流程
def main():
    print('=' * 124)
    print('[v1861_us4] %s —— 血统 v1791-small-direct-gm：DD==2 用 GatherMask 内置模式 1/2 解交错'
          ' + 尾部后置毒化 + host bn=10 分档' % PKG)
    print('=' * 124)

    miss, back, crlf, unsafe = chk_src()
    print('  源码锚点: %s' % ('OK' if not miss else ('缺口 %r' % miss)))
    print('  回潮反证: %s' % ('OK' if not back else ('回潮 %r' % back)))
    print('  CRLF (kernel+host): %d  %s' % (crlf, 'OK' if crlf == 0 else '<<< 必须 0'))
    print('  AICore 红线 (float)(无符号): %d 处  %s'
          % (len(unsafe), 'OK' if not unsafe else ('<<< ' + repr(unsafe[:3]))))
    badg = chk_gm12_math()
    print('  GatherMask 公式镜像 (n=64..2048): %s' % ('OK' if not badg else ('BAD %r' % badg[:4])))
    badc = chk_cap_math()
    print('  host cap / B=10 容量账镜像: %s' % ('OK' if not badc else ('BAD %r' % badc[:4])))

    fails = 0
    for cond, label in ((miss, '源码锚点'), (back, '回潮反证'), (crlf, 'CRLF'),
                        (unsafe, 'AICore 强转'), (badg, 'GatherMask 公式'), (badc, 'cap 容量账')):
        if cond:
            fails += 1
            print('  !! 前置检查失败: %s' % label)

    exeA = compose(False, 'A')
    exeB = compose(True, 'B')
    # ① UB 对齐陷阱存活自检：故意造偏移 +4 的 Duplicate ⇒ UB_BAD >= 1
    exeT = compose(True, 'T', bad=True)
    # ② 尾毒化自检两组：
    #   X 列 = **只删** DD==2 的两段尾毒化 ⇒ 期望输出**逐字节不变**（尾 garbage 被压实的 `calCount=nvu`
    #          截断挡住 ⇒ 反过来证明"脏尾不会漏进输出"，本包的这条 hazard 在真机上也不会由 tail 产生）；
    #   M 列 = **删毒化 + 把压实 `calCount` 放大到 `al`** ⇒ 期望**必须失败**（越界 / 假命中）。
    #          它证明 X 列的"不变"是**有牙的结论**（陷阱装置本身能抓到脏尾漏出），不是死断言。
    exeX = compose(True, 'X', strip_poison=True)
    exeM = compose(True, 'M', strip_poison=True, read_tail=True)
    csT = CASES[0]
    _, errT = run_case(exeT, csT['case'], os.path.join(OUTD, '_trap_probe.txt'), csT['bn'])
    tbT = trace(errT)
    live = tbT['UB_BAD'] >= 1
    print('  陷阱存活①(故意 +4 偏移的 Duplicate ⇒ UB_BAD>=1): %s  (UB_BAD=%d)'
          % ('OK' if live else '<<< 死断言', tbT['UB_BAD']))
    if not live:
        fails += 1

    def _why(cs, rawRef, rawX):
        w = 'BYTE ' + ab.cmp_bytes(rawRef, rawX)
        tk = (rawX or b'').split()
        if len(tk) == 1 + 2 * cs['m'] * cs['k']:
            e = cs['m'] * cs['k']
            ob1 = [t for t in tk[1 + e:] if (int(t) >= cs['n'] or int(t) < -1)]
            if ob1:
                w += ' + 越界行1 x%d(如 %s)' % (len(ob1), ob1[:2])
        return w

    TCASES = [c for c in CASES if c['name'].startswith('T')]
    xbad, mcaught = [], []
    for cs in TCASES:
        rawA, _ = run_case(exeA, cs['case'], os.path.join(OUTD, '_%s_%s.A.txt' % (PKG, cs['name'])), cs['bn'])
        rawX, _ = run_case(exeX, cs['case'], os.path.join(OUTD, '_%s_%s.X.txt' % (PKG, cs['name'])), cs['bn'])
        rawM, _ = run_case(exeM, cs['case'], os.path.join(OUTD, '_%s_%s.M.txt' % (PKG, cs['name'])), cs['bn'])
        wx, wm = _why(cs, rawA, rawX), _why(cs, rawA, rawM)
        if wx != 'BYTE OK':
            xbad.append((cs['name'], wx))
        if wm != 'BYTE OK':
            mcaught.append((cs['name'], wm))
    print('  陷阱存活②(X 列=删毒化 ⇒ 输出必须逐字节不变): %d/%d 条保持一致'
          % (len(TCASES) - len(xbad), len(TCASES)))
    for nm, wx in xbad[:4]:
        print('      <<< %-28s 删掉毒化后输出变了 ⇒ 尾毒化**是承重的**，这条要重新论证: %s'
              % (nm, wx[:90]))
    if xbad:
        fails += 1
    mneed = [c for c in TCASES if not c['name'].startswith('T448')]
    print('  陷阱存活③(M 列=删毒化+压实读到 al ⇒ 必须被抓): 抓到 %d/%d'
          % (len([1 for nm, _ in mcaught if not nm.startswith('T448')]), len(mneed)))
    for nm, wm in mcaught[:4]:
        print('      · %-28s %s' % (nm, wm[:110]))
    if len([1 for nm, _ in mcaught if not nm.startswith('T448')]) < len(mneed):
        fails += 1
        print('      <<< M 列没抓全 ⇒ 陷阱装置对脏尾没有牙（T 类用例的绿是假的）')

    print('  %-32s %5s %5s %2s %3s %4s  %-8s %5s %5s %4s %5s %4s %5s  %s'
          % ('case', 'n', 'm', 'd', 'k', 'bn', 'A==B', 'SDOK', 'SDNQ', 'CORE', 'NQMX', 'G12', 'UBIN', 'note'))
    print('  ' + '-' * 120)
    for cs in CASES:
        outA = os.path.join(OUTD, '_%s_%s.A.txt' % (PKG, cs['name']))
        outB = os.path.join(OUTD, '_%s_%s.B.txt' % (PKG, cs['name']))
        rawA, errA = run_case(exeA, cs['case'], outA, cs['bn'])
        rawB, errB = run_case(exeB, cs['case'], outB, cs['bn'])
        ver = ab.cmp_bytes(rawA, rawB)
        tb = trace(errB)
        note = []
        if ver != 'OK':
            note.append('BYTE ' + ver)
        if tb['DC_MIS'] != 0:
            note.append('GM_MISALIGNED %d' % tb['DC_MIS'])
        if tb['UB_IN'] != 0:
            note.append('UB_UBALIGN(in SmallDirect) %d' % tb['UB_IN'])
        if tb['G12_BAD'] != 0:
            note.append('G12 参数不合官方语义 %d' % tb['G12_BAD'])
        if cs['hit'] and tb['UB_OPS'] == 0:
            note.append('UB 对齐检查未跑(UB_OPS=0)')
        # 机制触发计数（AGENTS §9 ⑳）：D=2 的 hit 用例必须真调用新重载；D=3/回退类必须 0 次
        if cs['hit']:
            if cs['d'] == 2 and tb['G12'] < 2:
                note.append('机制未触发(G12=%d)' % tb['G12'])
            if cs['d'] == 3 and tb['G12'] != 0:
                note.append('DD==3 误用内置模式(G12=%d)' % tb['G12'])
        else:
            if tb['G12'] != 0:
                note.append('回退类却触发新机制(G12=%d)' % tb['G12'])
        if cs['hit']:
            if tb['SD_NQ'] != cs['m']:
                note.append('SD_NQ %d != m %d' % (tb['SD_NQ'], cs['m']))
            if tb['FALLBACK'] != 0:
                note.append('FALLBACK x%d' % tb['FALLBACK'])
            if tb['CORE_OK'] != tb['CORE_N']:
                note.append('部分核回退 ok=%d/%d' % (tb['CORE_OK'], tb['CORE_N']))
            if tb['CORE_NQ'] != cs['m']:
                note.append('Σnq %d != m %d' % (tb['CORE_NQ'], cs['m']))
            if tb['CORE_NQMAX'] * cs['k'] > 1024:
                note.append('nqmax*kk %d > 1024' % (tb['CORE_NQMAX'] * cs['k']))
            if tb['CORE_NQMAX'] > 16:
                note.append('nqmax %d > 16' % tb['CORE_NQMAX'])
        else:
            if tb['SD_NQ'] != 0 or tb['FALLBACK'] == 0:
                note.append('应全核 fail-closed 却 SD_NQ=%d FALLBACK=%d' % (tb['SD_NQ'], tb['FALLBACK']))
        # 输出值域 / 表头 / body 长度 / 两个哨兵
        if rawB is not None:
            tk = rawB.split()
            if int(tk[0]) != cs['m'] * cs['k']:
                note.append('表头 %s != m*k %d' % (tk[0].decode(), cs['m'] * cs['k']))
            body = tk[1:]
            if len(body) != 2 * cs['m'] * cs['k']:
                note.append('body %d != 2*m*k %d' % (len(body), 2 * cs['m'] * cs['k']))
            if b'424242' in body:
                note.append('未写哨兵 424242 x%d' % body.count(b'424242'))
            e = cs['m'] * cs['k']
            ob0 = [t for t in body[:e] if (int(t) >= cs['m'] or int(t) < -1)]
            ob1 = [t for t in body[e:] if (int(t) >= cs['n'] or int(t) < -1)]
            if ob0:
                note.append('row0 越界 %r' % ob0[:3])
            if ob1:
                note.append('row1 越界 %r' % ob1[:3])
        else:
            note.append('CRASH')
        ok = not note
        fails += 0 if ok else 1
        print('  %-32s %5d %5d %2d %3d %4d  %-8s %5d %5d %2d/%2d %5d %4d %5d  %s' % (
            cs['name'], cs['n'], cs['m'], cs['d'], cs['k'], cs['bn'], ver,
            tb['SD_OK'], tb['SD_NQ'], tb['CORE_OK'], tb['CORE_N'], tb['CORE_NQMAX'], tb['G12'],
            tb['UB_IN'], 'OK' if ok else ('<<< ' + '; '.join(note))))
        if VERBOSE and not ok:
            print('    A stderr: %s' % errA.strip()[:400])
            print('    B stderr: %s' % errB.strip()[:400])

    print('  ' + '-' * 120)
    print('  %d 条用例，%d 条失败' % (len(CASES), fails))
    print('RESULT: %s' % ('PASS' if fails == 0 else 'FAIL'))
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
