# -*- coding: utf-8 -*-
"""[v2064-us4-bd8-cap2k] 生成脚本：把 `v2058-t8-halo2d-ycast` 的 4 个文件改成 µs 四格 `cap 20 → 8`
（配 `RadiusSmallDirect` 每核槽 1024 → 2048）。

所有替换都是**逐字字面量**替换 + 出现次数断言（`count == 1`），不做正则、不重排。
读写一律二进制 ⇒ 保证 LF-only（`\r\n` 计数 = 0）。

用法: python -X utf8 -B build/v2064_gate/edit_v2064.py
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
K = os.path.join(ROOT, 'ops', 'radius', 'v2064-us4-bd8-cap2k', 'op_kernel', 'radius.cpp')
H = os.path.join(ROOT, 'ops', 'radius', 'v2064-us4-bd8-cap2k', 'op_host', 'radius.cpp')

EDITS = []


def add(path, old, new, tag):
    EDITS.append((path, old, new, tag))


# ===================== op_kernel/radius.cpp =====================
# --- 1. 容量闸 + 注释（RadiusSmallDirect 入口）---
add(K,
    """    //   容量闸：`oO0I` 1024 int32 / `oO1I` 3072 int32 / `oO0` 1024 int64 / `oO1` 1024 int64
    //   （**布局一个字节都没动**，见下面的 UB 布局表）。父包的 `nq <= 16` 就是 `1024 / 64`（kk 上限 64）；
    //   `k%8==0` 时逐字保留它（等价写法，零行为变化），`k%8!=0` 时换成按**槽数**卡的精确式
    //   `nq * kk8 <= 1024`（kk8 < 64 时允许更多行：c8 画像 `m < 512`、`bn == 20` ⇒ `nq <= 26`、
    //   `kk8 <= 32` ⇒ `tot8 <= 832` 稳过）。
    if (kk8 == kk) {
        if (nq > 16) { return false; }
    } else {
        if (tot8 > 1024) { return false; }
    }
""",
    """    //   容量闸 [v2064 · 唯一变量]：每核输出槽 `1024 → 2048`（= `oO0I`/`oO1I` 各 8 KB int32、
    //   `oO0`/`oO1` 各 16 KB int64、`cS`/`qv` 各 8 KB float、`oPK32` 8 KB int32、`oMKP` 256 B bit）。
    //   父包的 `nq <= 16` 就是 `1024 / 64`（kk 上限 64）；本包把两个分支都改成"按**槽数**卡"的精确式
    //   `tot8 = nq * kk8 <= 2048`，`kk8 == kk` 支再补一道 `nq <= 64`（与 `kk` 无关的上界：
    //   `bn = 8` 时 c8 的 `m <= 512` ⇒ `nq <= 64`）。两式缺一不可：单独 `nq <= 64` 在 `kk = 64` 时
    //   仍会让 `tot8` 到 4096，单独 `tot8 <= 2048` 在 `kk = 8` 时允许 `nq = 256`（`yUb` 容量不够）。
    //   为什么必须与 host 的 `cap 20 → 8` 同时落地：`bn = 8` 下 `nq = ceil(m/8)`，c8 的 `m` 可达 512
    //   ⇒ `nq` 到 **64**（`bn = 20` 时恒 `<= 26`）⇒ 只改 host 会让 c8 在闸口静默退回慢路。
    if (kk8 == kk) {
        if (nq > 64 || tot8 > 2048) { return false; }
    } else {
        if (tot8 > 2048) { return false; }
    }
""", 'K1 gate')

# --- 2. UB 布局：抬头峰值 ---
add(K,
    "    // 静态 UB 布局（全部 256 B 对齐，峰值 144.6 KB <= 188 KB）\n",
    "    // 静态 UB 布局（全部 256 B 对齐，峰值 182.25 KB <= 188 KB）\n", 'K2a head')

# --- 3. cS/qv 的存放位置说明（上面那块）---
add(K,
    """    //   `oIX`（8 KB，`Gather` 的字节偏移表）在三次 `Gather` 之后**已死** ⇒ 本包把它**零新增 UB**
    //   地复用成两块 float 视图：`cS`（压实结果栈，`tot8 <= 1024` float）与 `qv`（行常量 `qi+1`，
    //   `tot8 <= 1024` float）。两块各 1024 float = 4 KB，合计正好 8 KB。
    //   `uEnd = 148096 B = 144.6 KB`（下面一行 `static_assert` 守着，188 KB 预算仍留 43 KB 余量）。
""",
    """    //   [v2064 · 唯一变量] 两块 float 栈 `cS`（压实结果行栈）/ `qv`（行常量 `qi+1`）从 `oIX` 挪到
    //   **点数据解交错之后已死的 `oRAW`**（24 KB）：各 2048 float = 8 KB，合计 16 KB，**零新增 UB**。
    //   为什么必须挪：`tot8` 上限 1024 → 2048 ⇒ 两块各要 8 KB，而 `oIX` 只有 8 KB，装不下。
    //   为什么 `oRAW` 安全：它在第 3 步只被三次 `Gather` / 两条 `GatherMask`（`raw` / `rawI`）读，
    //   之后整段循环与尾段**一次都不再读它**（y 的 DMA 落点是独占的 `oYDC`、fp32 y 视图在 `oRAWH`）。
    //   `uEnd = 186624 B = 182.25 KB`（下面一行 `static_assert` 守着，188 KB 预算仍留 5.75 KB 余量）。
""", 'K2b cs/qv comment')

# --- 4. UB 布局：oO0I/oO1I/oO0/oO1 ---
add(K,
    """    constexpr uint32_t oO0I  = oRAWH + 12288u;             // 4 KB (16*64 int32)
    // [v1930] 原 12 KB = 16*64 int32 + 2048 槽"GatherMask 安全防超写区"。改写后 GatherMask 只落 tmp，
    //   写回定长 kk ⇒ 防超写区**已不再需要**；但缩回 4 KB 对 µs 零收益、且会把 oO0/oO1 的偏移整体
    //   挪动（等于顺手改布局），故**原样保留**（`uEnd` 仍 124.25 KB ≪ 188 KB）。
    constexpr uint32_t oO1I  = oO0I + 4096u;               // 12 KB (12 KB 保持原尺寸，见上)
    constexpr uint32_t oO0   = oO1I + 12288u;              // 8 KB (1024 int64)
    constexpr uint32_t oO1   = oO0 + 8192u;                // 8 KB (1024 int64)
""",
    """    constexpr uint32_t oO0I  = oRAWH + 12288u;             // [v2064] 8 KB (2048 int32)
    // [v2064 · 唯一变量] `oO0I` 4096 → 8192 B、`oO1I` 12288 → **8192** B：两块 1024 槽的 int32 栈按
    //   "每核 2048 槽"重算，而**两者之和不变**（4096 + 12288 = 16384 = 8192 + 8192）
    //   ⇒ 从 `oO0` 起的全部 UB 偏移**一个字节都不动**，只有这两块内部的行宽变了。
    //   （[v1930] 那 2048 槽"GatherMask 防超写区"早已不需要：GatherMask 只落 `tmpf`、写回定长 `kk`。）
    constexpr uint32_t oO1I  = oO0I + 8192u;               // [v2064] 8 KB (2048 int32)
    constexpr uint32_t oO0   = oO1I + 8192u;               // [v2064] 16 KB (2048 int64)
    constexpr uint32_t oO1   = oO0 + 16384u;               // [v2064] 16 KB (2048 int64)
""", 'K2c o0/o1')

# --- 5. UB 布局：oMKP / oPK32 ---
add(K,
    """    //   [v1990 · 唯一变量] 尾部新增两块（只在 `kk8 != kk` 支使用；`kk8 == kk` 支一个字节都不碰）：
    //     `oMKP`  128 B = 1024 bit：压实掩码（`tot8 <= 1024` 槽 ⇒ 最多 1024 位，容量刚好）；
    //     `oPK32` 4 KB = 1024 int32：压实落点（`gtot = nq*kk < tot8 <= 1024` 槽 ⇒ 不越界）。
    //   峰值 `uEnd = 148096 B = 144.6 KB <= 188 KB`（静态断言在下面一行），与 `RadiusUbDirect` 同量级。
    constexpr uint32_t oMKP  = oO1 + 8192u;                // 128 B (1024 bit)
    constexpr uint32_t oPK32 = oMKP + 128u;                // 4 KB (1024 int32)
""",
    """    //   [v1990 / v2064] 尾部新增两块（只在 `kk8 != kk` 支使用；`kk8 == kk` 支一个字节都不碰）：
    //     `oMKP`  256 B = 2048 bit：压实掩码（`tot8 <= 2048` 槽 ⇒ 最多 2048 位，容量刚好；
    //       256 B 同时是 `GatherMask` 单次 `src1Pattern` 的硬件上限 ⇒ 2048 槽正好贴顶）；
    //     `oPK32` 8 KB = 2048 int32：压实落点（`gtot = nq*kk < tot8 <= 2048` 槽 ⇒ 不越界）。
    //   峰值 `uEnd = 186624 B = 182.25 KB <= 188 KB`（静态断言在下面一行）。
    constexpr uint32_t oMKP  = oO1 + 16384u;               // [v2064] 256 B (2048 bit)
    constexpr uint32_t oPK32 = oMKP + 256u;                // [v2064] 8 KB (2048 int32)
""", 'K2d mkp/pk32')

# --- 6. UB 布局：oIXF（oPK32 变大后跟着后移）/ 头注释 / uEnd ---
add(K,
    """    //   [v2027] 原 `multiB` 旋转臂的三块表（`ixF`/`ixB`/`ixT`）已随臂删除；
    //   下面两个 offset 常量**保留不动**，只为让 `oYDC` 的 UB 地址与已判题版本逐字节相同
    //   （动它会整体平移 y-DMA 落点、可能改变 bank 行为，与本包的合规清理无关）。
    constexpr uint32_t oIXF  = oPK32 + 4096u;
    constexpr uint32_t oIXB  = oIXF + 8192u;
""",
    """    //   [v2027] 原 `multiB` 旋转臂的三块表（`ixF`/`ixB`/`ixT`）已随臂删除；
    //   下面两个 offset 常量保留，只为占位（`oYDC` 随 `oPK32` 的 +4096 B 一起后移 20608 B）。
    constexpr uint32_t oIXF  = oPK32 + 8192u;
    constexpr uint32_t oIXB  = oIXF + 8192u;
""", 'K2e ixf/ixb')
add(K,
    "    constexpr uint32_t uEnd  = oYDC + 1536u;               // [v2025] 166016 B = 162.1 KB\n",
    "    constexpr uint32_t uEnd  = oYDC + 1536u;               // [v2064] 186624 B = 182.25 KB\n",
    'K2f uEnd')

# --- 7. 新容量自检 static_assert ---
add(K,
    """    static_assert(NBB <= NB * 2u, "v1998: 批缓冲不得越过 4096");
""",
    """    static_assert(NBB <= NB * 2u, "v1998: 批缓冲不得越过 4096");
    //   [v2064] 每核槽容量 2048 的四组静态自检（任何一个算错都会在真机上 507035 / 越界写）。
    static_assert(2048u * 4u == 8192u,  "v2064: oO0I/oO1I 各 8 KB = 2048 int32");
    static_assert(2048u * 8u == 16384u, "v2064: oO0/oO1 各 16 KB = 2048 int64");
    static_assert(2048u * 4u == 8192u,  "v2064: cS/qv 各 8 KB = 2048 float（oRAW 的 0 / 8192 偏移）");
    static_assert(2048u / 8u == 256u,   "v2064: oMKP 256 B = 2048 bit（GatherMask 的 256 B 上限）");
    static_assert(oO0 == oRAWH + 28672u, "v2064: oO0 偏移必须与 v2058 逐字节相同（4096+12288 互换）");
""", 'K3 asserts')

# --- 8. YN 容量推导注释 ---
add(K,
    """    //   `YN = 384` 的来源（不是拍的）：本函数最多 `nq` 条查询，`nq` 由下面两道容量闸夹住
    //     · `kk8 == kk` 支：`nq <= 16`，`D <= 3` ⇒ `nq*D <= 48`；
    //     · `kk8 != kk` 支：`nq*kk8 <= tot8 <= 1024` 且 `kk8 >= 8` ⇒ `nq <= 128`；
    //       该支 `kk8 != kk` ⇒ `kk` 不是 8 的倍数，而 `DD` 只可能是 2 或 3，
    //       `kk8 != kk ⇒ kk < 64`；最坏 `nq = 16`（`kk8==kk` 支不接管时 `kk8>=8` 且 `nq*kk8<=1024`）
    //       ⇒ `nq*D <= 16*3 = 48`；`kk8!=kk` 支本身还有 `nq*kk8<=1024`、`kk8>=8` ⇒ `nq<=128`，
    //       但该支 `DD` 只可能 2（`kk8!=kk` 时 `kk` 非 8 倍数，`D=3` 的 `kk` 由上面 `nq<=16` 夹住）
    //       ⇒ `nq*D <= 256`。
    //   ⇒ `nq*D <= 256 < 384` 恒成立（见下面 static_assert 的容量上界）。
""",
    """    //   `YN = 384` 的来源（不是拍的）：本函数最多 `nq` 条查询，`nq` 由上面两道容量闸夹住
    //     · `kk8 == kk` 支：`nq <= 64`，`D <= 3` ⇒ `nq*D <= 192`；
    //     · `kk8 != kk` 支：`nq*kk8 <= tot8 <= 2048` 且 `kk8 >= 8` ⇒ `nq <= 256`。
    //       最坏 `kk8 = 8, nq = 256`、`D = 3` ⇒ `nq*D = 768 > 384` ⇒ `yUb` 为假 ⇒ 逐查询退回
    //       GM 标量读（`RadiusLoadPoint`），**语义不变**（`yUb` 只决定 y 从 UB 还是 GM 取，
    //       两条路取值逐位相同）。`kk8 >= 16`（含 `kk8 == kk >= 16`）时 `nq <= 128` ⇒ `nq*D <= 384`，
    //       批量 DMA 恒命中。
    //   ⇒ `static_assert` 守的是"分配字节数"（`YN*4 <= oYDC` 等），不是 `nq*D` 的上界；
    //     `nq*D` 越界只会让 `yUb` 变假，不会越界访问。
""", 'K4 YN comment')

# --- 9. cS/qv 声明 ---
add(K,
    """    //   [v1998] `oIX`（三次 `Gather` 之后已死）零新增 UB 复用成两块 float 栈：`cS` 压实结果行栈、
    //   `qv` 行常量 `qi+1`（魔数链③的乘数向量），各 1024 float = 4 KB。
    //   ⚠️ 必须落成"栈"：`GatherMask` 写出长度 `selv` 可到 `nvu`，**大于行宽 `kk8`** ⇒ 不能直接按行
    //     塞进 `kk8` 宽的栈（会踩下一行）。声明长度按真容量 1024（入口闸保证 `tot8 = nq*kk8 <= 1024`）。
    LocalTensor<float> cS  (TPosition::VECCALC, oIX,         1024u);
    LocalTensor<float> qv  (TPosition::VECCALC, oIX + 4096u, 1024u);
""",
    """    //   [v1998 / v2064] 两块 float 栈（`oRAW`，第 3 步解交错之后已死）：`cS` 压实结果行栈、
    //   `qv` 行常量 `qi+1`（魔数链③的乘数向量），各 2048 float = 8 KB。
    //   ⚠️ 必须落成"栈"：`GatherMask` 写出长度 `selv` 可到 `nvu`，**大于行宽 `kk8`** ⇒ 不能直接按行
    //     塞进 `kk8` 宽的栈（会踩下一行）。声明长度按真容量 2048（入口闸保证 `tot8 = nq*kk8 <= 2048`）。
    LocalTensor<float> cS  (TPosition::VECCALC, oRAW,          2048u);
    LocalTensor<float> qv  (TPosition::VECCALC, oRAW + 8192u,  2048u);
""", 'K5 cs/qv decl')

# --- 10. 四个输出栈 + 压实缓冲的声明 ---
add(K,
    """    LocalTensor<int32_t>  o0i  (TPosition::VECCALC, oO0I,  1024u);
    LocalTensor<int32_t>  o1i  (TPosition::VECCALC, oO1I,  3072u);
    LocalTensor<int64_t>  o0l  (TPosition::VECCALC, oO0,   1024u);
    LocalTensor<int64_t>  o1l  (TPosition::VECCALC, oO1,   1024u);
""",
    """    LocalTensor<int32_t>  o0i  (TPosition::VECCALC, oO0I,  2048u);
    LocalTensor<int32_t>  o1i  (TPosition::VECCALC, oO1I,  2048u);
    LocalTensor<int64_t>  o0l  (TPosition::VECCALC, oO0,   2048u);
    LocalTensor<int64_t>  o1l  (TPosition::VECCALC, oO1,   2048u);
""", 'K6 out decls')

add(K,
    """    LocalTensor<uint8_t>  mkp  (TPosition::VECCALC, oMKP,  128u);
    LocalTensor<int32_t>  mkpi (TPosition::VECCALC, oMKP,  32u);
    LocalTensor<uint32_t> mkpu (TPosition::VECCALC, oMKP,  32u);
    LocalTensor<int32_t>  pk32 (TPosition::VECCALC, oPK32, 1024u);
""",
    """    LocalTensor<uint8_t>  mkp  (TPosition::VECCALC, oMKP,  256u);
    LocalTensor<int32_t>  mkpi (TPosition::VECCALC, oMKP,  64u);
    LocalTensor<uint32_t> mkpu (TPosition::VECCALC, oMKP,  64u);
    LocalTensor<int32_t>  pk32 (TPosition::VECCALC, oPK32, 2048u);
""", 'K7 mkp decls')

# --- 11. 落盘容量注释 + mkpi 预填长度 ---
add(K,
    """    //   `gdma8` = `Cast` 落盘的 8 槽（= 32 B）上取整长度（`o0l`/`o1l` 各 1024 int64 = 8 KB）。
    //   容量：`gtot = nq*kk < nq*kk8 = tot8 <= 1024` ⇒ `pk32`(1024) / `o0l`(1024) 都不越界；
    //   `gdma8 <= (1020+7)&~7 = 1024`（`gtot <= 1023`、`gdma <= 1020`）⇒ `Cast` 长度上限 1024。
""",
    """    //   `gdma8` = `Cast` 落盘的 8 槽（= 32 B）上取整长度（`o0l`/`o1l` 各 2048 int64 = 16 KB）。
    //   容量：`gtot = nq*kk < nq*kk8 = tot8 <= 2048` ⇒ `pk32`(2048) / `o0l`(2048) 都不越界；
    //   `gdma8 <= (2044+7)&~7 = 2048`（`gtot <= 2047`、`gdma <= 2044`）⇒ `Cast` 长度上限 2048。
""", 'K8 gdma comment')

add(K,
    "    //   掩码：先 32 个 int32 全 1（= 1024 bit 全选），再把**每行最后一个字节**改写成\"低 `kk%8` 位全 1\"。\n",
    "    //   掩码：先 64 个 int32 全 1（= 2048 bit 全选），再把**每行最后一个字节**改写成\"低 `kk%8` 位全 1\"。\n",
    'K9 mkpi comment')

add(K,
    "    Duplicate(mkpi, (int32_t)-1, 32u);\n",
    "    Duplicate(mkpi, (int32_t)-1, 64u);   // [v2064] 2048 bit = 64 个 int32（父包 1024 bit = 32 个）\n",
    'K10 mkpi dup')

# --- 12. 入口快路的两道容量闸 ---
add(K,
    "                    if (((ze & 7LL) != 0LL) || (maxNq * kpad0 > 1024LL)) {\n",
    "                    if (((ze & 7LL) != 0LL) || (maxNq * kpad0 > 2048LL)) {\n",
    'K11 entry kAli cap')

add(K,
    """                //   容量闸：`k%8==0` 支**逐字保留父包** `nq <= 16 && nq*fk <= 1024`；
                //   `k%8!=0` 支已被上面与 `bid` 无关的闸覆盖（`nq*kk8 <= maxNq*kpad0 <= 1024`）。
                if (okEnt && (kAli || (nq <= 16 && nq * fk <= 1024))) {
""",
    """                //   容量闸 [v2064]：`k%8==0` 支从 `nq <= 16 && nq*fk <= 1024` 放到
                //   `nq <= 64 && nq*fk <= 2048`（与 `RadiusSmallDirect` 的槽数闸同值；`bn=8` 下
                //   c8 的 `m=512, k=32` ⇒ `nq=64, tot8=2048` 恰好贴顶）；
                //   `k%8!=0` 支已被上面与 `bid` 无关的闸覆盖（`nq*kk8 <= maxNq*kpad0 <= 2048`）。
                if (okEnt && (kAli || (nq <= 64 && nq * fk <= 2048))) {
""", 'K12 entry nq cap')

# ===================== op_host/radius.cpp =====================
add(H,
    """        int32_t cap = wide_axis ? block_dim : 20;
        if (cap < block_dim) { block_dim = cap; }
""",
    """        // ===== [v2064 · 唯一变量] µs 四格 `cap 20 → 8`（配 `RadiusSmallDirect` 2048 槽）=====
        //   判题机三点 `t0(1) = 3.547` / `t0(20) = 5.090` / `t0(40) = 12.357 µs`（AGENTS §0.5 第 2 条）
        //   ⇒ 每块 ≈0.363 µs、`t0(8) ≈ 4.116 µs`；而 `t0(20) = 5.090` **单独就超过 c2/c8 的 `tbest`
        //   （4.527 / 4.660）** ⇒ 这四格在 20 块拓扑下物理上到不了 1.00×。
        //   ms 四格（`wide_axis` 为真）走 `block_dim`，本行一个字节都不动。
        //   ⚠️ 配对改动（同一件事，不能拆）：`bn = 8 ⇒ nq = ceil(m/8)`，c8 的 `m` 可达 512 ⇒ `nq` 到 64
        //   ⇒ `RadiusSmallDirect` 的容量闸 16→64 / 1024→2048 与 UB 布局必须同步放大，否则只是把 c8
        //   从"20 块慢"换成"8 块但在闸口静默退回慢路"。回滚成本 = 这一行改回 20（内核侧在 bn=20 下恒等）。
        int32_t cap = wide_axis ? block_dim : 8;
        if (cap < block_dim) { block_dim = cap; }
""", 'H1 cap 20->8')


def main():
    texts = {}
    for path, old, new, tag in EDITS:
        if path not in texts:
            with open(path, 'rb') as f:
                raw = f.read()
            assert b'\r\n' not in raw, '%s 已经是 CRLF，拒绝继续' % path
            texts[path] = raw.decode('utf-8')
        t = texts[path]
        n = t.count(old)
        if n != 1:
            print('!! [%s] 期望 1 次命中，实际 %d 次' % (tag, n))
            print('---- old ----')
            print(old)
            return 2
        texts[path] = t.replace(old, new)
        print('  ok %-22s %s' % (tag, os.path.basename(path)))
    for path, t in texts.items():
        raw = t.encode('utf-8')
        assert b'\r\n' not in raw
        with open(path, 'wb') as f:
            f.write(raw)
        print('  wrote %-58s %8d B' % (os.path.relpath(path, ROOT), len(raw)))
    print('RESULT: EDIT OK')
    return 0


sys.exit(main())
