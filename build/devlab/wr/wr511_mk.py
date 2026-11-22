# -*- coding: utf-8 -*-
"""WR511 —— 把「写端诊断孪生」的靶子从 `v373-ntab` 换成今晚最好的 `v511-f2cast`。

为什么要有这个（`PORTAL_STATE.md` §4 的唯一还值钱方向）：今晚四条结论（遍历段贴 roofline 0.11 vs 0.156
cycle/元素、块壳上限 +0.40、饱和快路 = 0、造表向量化上限 +0.40）全部指向「写端 + cube 是最后两个杠杆」。
但在**再花一发判题额度去赌写端**之前，必须先量出一个**天花板**：在 `v511` 这个内核里，写端到底值多少时间？
做法与 `wr/wr_mk.py` 同一套：加一个 NEW 4th attr `diag`，运行时在位跳过写流量，**同一二进制、同一形状、
同一 UB 布局** 做 A/B ⇒ 直接读出「写端占 c4/c5 的百分之多少」。

    diag bit0 (1) = 跳过命中写 `RadiusPut2`（两处：网格扫描 L1280、逐查询 L1782）
    diag bit1 (2) = 跳过空槽 (-1,-1) 填充（两处：L1297、L1791）

⚠️ 只用 bit0/bit1（比 v373 那版少 6 个 bit）：本包要回答的**只有一个问题**——写端的天花板。
⚠️ **绝不提交判题**：`diag != 0` 时输出是垃圾。它是 devlab 专用仪器。
⚠️ `diag == 0` 时**语义与 v511 逐位相同**（条件前缀 `(a.diag & 1u) == 0u` 在 diag=0 时恒真；
空槽循环把起点换成 `kk` 即不执行）—— 这一条由 `_suite_vec.py` 离线验证，见 NOTES。

用法：`python -B build/devlab/wr/wr511_mk.py [outdir]`
"""
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
BASE = ROOT / "ops" / "radius" / (sys.argv[2] if len(sys.argv) > 2 else "v511-f2cast")
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else (
    ROOT / "build" / "devlab" / "wr" / "_pkg511")

FILES = [
    "CMakeLists.txt",
    "op_host/CMakeLists.txt",
    "op_host/radius.cpp",
    "op_kernel/CMakeLists.txt",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
]

# (rel, old, new, label) —— 每条 old 必须在该文件里**恰好出现一次**，否则整次生成失败（不猜）
PATCHES = [
    # ---- 1. tiling 结构体：末尾追加（该文件开头就写明「加字段一律追加在末尾」）----
    ("op_kernel/radius_tiling.h",
     "    uint32_t qblk;\n};",
     "    uint32_t qblk;\n"
     "    // [WR511] 写端诊断位图（0 = 正常）：bit0 = 跳过命中写，bit1 = 跳过空槽填充。\n"
     "    //   devlab 专用仪器，**永不提交判题**。追加在末尾 ⇒ 前缀 ABI 与 v511 逐字节一致。\n"
     "    uint32_t diag;\n};",
     "tiling.h +diag"),

    # ---- 2. kernel 侧 ARGS：加一个字段（紧挨 ignSame，便于人读）----
    ("op_kernel/radius.cpp",
     "    bool ignSame;     // 是否剔除自身配对",
     "    bool ignSame;     // 是否剔除自身配对\n"
     "    uint32_t diag;    // [WR511] 写端诊断位图：0 = 正常；bit0 跳命中写，bit1 跳空槽填充",
     "args +diag"),

    # ---- 3. SetTiling：把 tiling 里的 diag 带进 ARGS ----
    ("op_kernel/radius.cpp",
     "        args_.ignSame = (td.ignoreSame != 0u);",
     "        args_.diag = td.diag;   // [WR511]\n"
     "        args_.ignSame = (td.ignoreSame != 0u);",
     "SetTiling diag"),

    # ---- 4. 命中写（网格扫描路径 L1279）：往既有条件上加一个前缀，不新增语句块 ----
    ("op_kernel/radius.cpp",
     "                    if (!(a.ignSame && g == qbase + q)) {",
     "                    if ((a.diag & 1u) == 0u && !(a.ignSame && g == qbase + q)) {   // [WR511] bit0",
     "hit-gate grid"),

    # ---- 5. 命中写（逐查询路径 L1781）----
    ("op_kernel/radius.cpp",
     "                if (!(a.ignSame && jv == i)) {             // 与基线同口径：取出时逐槽跳过",
     "                if ((a.diag & 1u) == 0u && !(a.ignSame && jv == i)) {   // [WR511] bit0",
     "hit-gate query"),

    # ---- 6. 空槽填充（L1296）：把循环起点推到 kk = 整段不执行，零新增语句块 ----
    ("op_kernel/radius.cpp",
     "            for (int64_t c = cs; c < kk; ++c) {",
     "            for (int64_t c = ((a.diag & 2u) != 0u) ? kk : cs; c < kk; ++c) {   // [WR511] bit1",
     "empty-gate grid"),

    # ---- 7. 空槽填充（L1790）----
    ("op_kernel/radius.cpp",
     "            for (int64_t c = cntq; c < kk; ++c) {",
     "            for (int64_t c = ((a.diag & 2u) != 0u) ? kk : cntq; c < kk; ++c) {   // [WR511] bit1",
     "empty-gate query"),

    # ---- 8. host：读第 4 个 attr ----
    ("op_host/radius.cpp",
     "        const bool *attr_ign = (attrs != nullptr) ? attrs->GetBool(2) : nullptr;",
     "        const bool *attr_ign = (attrs != nullptr) ? attrs->GetBool(2) : nullptr;\n"
     "        const int64_t *attr_diag = (attrs != nullptr) ? attrs->GetInt(3) : nullptr;   // [WR511]",
     "host read diag"),

    # ---- 9. host：写进 tiling ----
    ("op_host/radius.cpp",
     "    tiling->ignoreSame = ignore_same ? 1u : 0u;",
     "    tiling->diag = (attr_diag != nullptr && *attr_diag > 0)\n"
     "        ? static_cast<uint32_t>(*attr_diag) : 0u;   // [WR511]\n"
     "    tiling->ignoreSame = ignore_same ? 1u : 0u;",
     "host set diag"),

    # ---- 10. OpDef：注册第 4 个 attr（顺序必须与 GetInt(3) 的下标一致）----
    ("op_host/radius.cpp",
     '        this->Attr("ignore_same_index").AttrType(OPTIONAL).Bool();',
     '        this->Attr("ignore_same_index").AttrType(OPTIONAL).Bool();\n'
     '        this->Attr("diag").AttrType(OPTIONAL).Int(0);   // [WR511] devlab only, never submit',
     "opdef +diag"),

    # ---- 11. 入口天花板（bit2）：Process 一进门就返回 ----
    #   量的是「launch + tiling GM→UB DMA + Init + Process 入口守卫」这一整段固定开销。
    #   这是全项目最大的一笔钱（c1/c2/c7/c8 的 tbest 全 ≤ 7.1 µs，比我们空核地板还低），
    #   但 ENTRY_DECOMP 只能把它三分，**这一位把它直接读成一个数**。
    ("op_kernel/radius.cpp",
     "    if (bn <= 0 || bid < 0 || bid >= bn) {\n        return;\n    }",
     "    if (bn <= 0 || bid < 0 || bid >= bn) {\n        return;\n    }\n"
     "    if ((td_.diag & 4u) != 0u) {   // [WR511] bit2 入口天花板：读 tiling 后立即返回\n"
     "        return;\n    }",
     "entry-return bit2"),

    # ---- 12. 核数臂（bit3 = 8）：把 block_dim 压到 4 ----
    #   为什么要问这个：入口那 12 µs 里唯一还可能是**我们自己的**旋钮就是核数。
    #   框架 fork 出来的核越多、每个核都要各自做一次 tiling GM→UB 读 + 唤醒；c1/c2/c8 的 m 都只有 20
    #   ⇒ 20 个核每个只摊到 1 条查询，若"每核唤醒/读 tiling"是常数，压核数就能直接省下入口。
    #   语义不变：内核本来就按 `q0 = m*bid/bn` 分查询（核数 < m 是正常路径）。
    ("op_host/radius.cpp",
     "        int32_t block_dim = num_cores_aiv;\n"
     "        if (m > 0 && m < static_cast<int64_t>(block_dim)) {\n"
     "            block_dim = static_cast<int32_t>(m);\n"
     "        }",
     "        int32_t block_dim = num_cores_aiv;\n"
     "        if (m > 0 && m < static_cast<int64_t>(block_dim)) {\n"
     "            block_dim = static_cast<int32_t>(m);\n"
     "        }\n"
     "        if ((tiling->diag & 8u) != 0u) { block_dim = 4; }   // [WR511] bit3 核数臂",
     "blocks arm bit3"),

    # ---- 13. 单核臂（bit4 = 16）：block_dim 压到 1 ----
    #   用户问「小 case 会不会放单核反而更快」。20→4 已经慢 3.31 µs，这里把曲线补到 1，
    #   直接量「每核唤醒/读 tiling」的常数到底存不存在。
    ("op_host/radius.cpp",
     "        if ((tiling->diag & 8u) != 0u) { block_dim = 4; }   // [WR511] bit3 核数臂",
     "        if ((tiling->diag & 8u) != 0u) { block_dim = 4; }   // [WR511] bit3 核数臂\n"
     "        if ((tiling->diag & 16u) != 0u) { block_dim = 1; }  // [WR511] bit4 单核臂",
     "onecore arm bit4"),

    # ---- 14. 2^n 核臂（bit5 = 32 → 16 核，bit6 = 64 → 8 核）----
    #   用户补的常识：2^n 核通常比邻近的非 2^n 核快。本仓 `block_dim = min(m, num_cores)` 在 m=20 时给出
    #   **20 核（非 2^n）**、m=40 时 **40 核**、m=75 时 40 核 ⇒ 若这条常识成立，改成 16 / 32 就是**纯赚**
    #   （host-only 改动，内核一字不动，语义完全不变 ⇒ 没有体积税、没有入口税）。
    ("op_host/radius.cpp",
     "        if ((tiling->diag & 16u) != 0u) { block_dim = 1; }  // [WR511] bit4 单核臂",
     "        if ((tiling->diag & 16u) != 0u) { block_dim = 1; }  // [WR511] bit4 单核臂\n"
     "        if ((tiling->diag & 32u) != 0u && block_dim > 16) { block_dim = 16; }  // [WR511] bit5 =16 核\n"
     "        if ((tiling->diag & 64u) != 0u && block_dim > 8)  { block_dim = 8;  }  // [WR511] bit6 =8 核",
     "pow2 arms bit5/bit6"),

    # ---- 15. 计时尺臂（bit7 = 128 → spin=8；bit8 = 256 → spin = n>>8）----
    #   v511 里 [v319] 的计时尺还在（`if (td_.spin != 0u)` 那段 64 位乘加链，1 权重 = 30000 次），
    #   只是 host 把它置 0 了。这里把 spin 接到 diag 上 ⇒ **纯 host 改动**，量出 1 权重的 µs，
    #   再用「spin = n>>8」做**解码正控**（devlab 的 n 是已知的）。
    ("op_host/radius.cpp",
     "    tiling->spin = spin;",
     "    tiling->spin = spin;\n"
     "    if ((tiling->diag & 128u) != 0u) { tiling->spin = 8u; }                    // [WR511] bit7 尺子标定\n"
     "    if ((tiling->diag & 256u) != 0u) {                                          // [WR511] bit8 n 档位正控\n"
     "        tiling->spin = (static_cast<uint32_t>(n) >> 8);\n"
     "    }",
     "ruler arms bit7/bit8"),

    # ---- 16. 烧时间助手（"哪条臂跑了"的信号发生器）----
    #   只在本 devlab 孪生包里存在；判题包（v511 血统）没有这段 ⇒ 永不进判题。
    ("op_kernel/radius.cpp",
     "template <int DD, bool FP16>\n__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,",
     "// [WR511] 烧时间助手：1 权重 = 30000 次 64 位串行乘加（同 [v319] 尺子口径，平台实测 70 us/权重）。\n"
     "//   把「这条臂跑没跑」编码进耗时（跑了才烧）⇒ 一发读出路由 + 各臂实测代价。\n"
     "__aicore__ inline void Wr511Burn(const RadiusCoreArgs &a, uint32_t w) {\n"
     "    if (w == 0u) { return; }\n"
     "    const int64_t iters = static_cast<int64_t>(w) * 30000LL;\n"
     "    uint64_t acc = 0;\n"
     "    for (int64_t t = 0; t < iters; ++t) { acc = acc * 6364136223846793005ULL + static_cast<uint64_t>(t); }\n"
     "    if (acc == 0x5DEECE66DULL) { a.o0[0] = -777777LL; }\n"
     "}\n"
     "\n"
     "template <int DD, bool FP16>\n"
     "__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,",
     "burn helper"),

    # ---- 17. 强制臂（bit9=512 门控 / bit10=1024 网格 / bit11=2048 桶 / bit12=4096 倒扫）----
    #   每条强制臂带**专属烧量** ⇒ Δ 直接解出"跑了哪条、成没成"；臂真实代价 = Δ − 已知烧量（70 us/权重）。
    ("op_kernel/radius.cpp",
     "#ifdef RADIUS_HAVE_VEC\n    // [v368 · 第 158 炮] **本发唯一变量**：进臂门从 `!a.seg` 松成 `(!a.seg || a.bx == 1)`。",
     "#ifdef RADIUS_HAVE_VEC\n"
     "    // ---- [WR511] 强制臂：diag bit=0 时一字不执行（判题路径不受影响）----\n"
     "    if ((a.diag & 512u) != 0u) {                                               // bit9 门控臂 +8\n"
     "        if (FP16) { RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1); }\n"
     "        else      { RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1); }\n"
     "        Wr511Burn(a, 8u);\n"
     "        return;\n"
     "    }\n"
     "    if ((a.diag & 1024u) != 0u) {                                              // bit10 网格臂: 成+2 / 败+16\n"
     "        if (RadiusGridScan<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { Wr511Burn(a, 2u); return; }\n"
     "        Wr511Burn(a, 16u);\n"
     "    }\n"
     "    if ((a.diag & 2048u) != 0u) {                                              // bit11 桶臂: 成+4 / 败+32\n"
     "        if (!FP16 && RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { Wr511Burn(a, 4u); return; }\n"
     "        Wr511Burn(a, 32u);\n"
     "        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n"
     "        return;\n"
     "    }\n"
     "    if ((a.diag & 4096u) != 0u) {                                              // bit12 倒扫臂 +16\n"
     "        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n"
     "        Wr511Burn(a, 16u);\n"
     "        return;\n"
     "    }\n"
     "    // [v368 · 第 158 炮] **本发唯一变量**：进臂门从 `!a.seg` 松成 `(!a.seg || a.bx == 1)`。",
     "force arms with burns"),

    # ---- 18. 桶建成本微基准（bit13 = 8192）----
    #   c4/c5 的 13× 只能靠"跳过对子"补，而跳过必须先建空间格（每核 O(n) 一次）。
    #   每核查询数 = m/40（c4 约 102、c5 约 26）⇒ 建格必须显著便宜于 n×0.5 cycle/对才划算。
    #   这里直接量"每点一次 UB 随机读改写"（scatter 的主导项）：建格总成本 ≈ n × 这个数。
    ("op_kernel/radius.cpp",
     "template <int DD, bool FP16>\n__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,",
     "// [WR511] 桶建成本微基准：每点 1 次 xorshift + 1 次 UB 随机读改写（= 计数排序 scatter 的主导项）。\n"
     "//   返回后调用方立刻 return ⇒ 输出不写（只在本仪器里用，判题包没有这段）。\n"
     "__aicore__ inline void Wr511BucketCost(const RadiusCoreArgs &a) {\n"
     "    enum { WGC = 4096 };\n"
     "    AscendC::LocalTensor<int32_t> cnt(AscendC::TPosition::VECCALC, 160u * 1024u, (uint32_t)WGC);\n"
     "    for (int64_t i = 0; i < (int64_t)WGC; ++i) { cnt.SetValue(i, 0); }\n"
     "    uint32_t h = 2463534242u;\n"
     "    int64_t acc = 0;\n"
     "    const int64_t np = static_cast<int64_t>(a.n);\n"
     "    for (int64_t i = 0; i < np; ++i) {\n"
     "        h ^= h << 13; h ^= h >> 17; h ^= h << 5;\n"
     "        const int32_t id = static_cast<int32_t>(h & 4095u);\n"
     "        const int32_t v = cnt.GetValue(id);\n"
     "        cnt.SetValue(id, v + 1);\n"
     "        acc += v;\n"
     "    }\n"
     "    if (acc == 0x7fffffffLL) { a.o0[0] = -777777LL; }\n"
     "}\n"
     "\n"
     "template <int DD, bool FP16>\n"
     "__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,",
     "bucket cost helper"),

    # ---- 19. 微基准臂（bit13 = 8192）----
    ("op_kernel/radius.cpp",
     "    if ((a.diag & 4096u) != 0u) {                                              // bit12 倒扫臂 +16",
     "    if ((a.diag & 8192u) != 0u) {                                              // bit13 只建桶 +1\n"
     "        Wr511BucketCost(a);\n"
     "        Wr511Burn(a, 1u);\n"
     "        return;\n"
     "    }\n"
     "    if ((a.diag & 4096u) != 0u) {                                              // bit12 倒扫臂 +16",
     "bucket cost arm bit13"),

    # ---- 20. 屏障臂（bit14 = 16384 ⇒ 用 V_S 事件替代 PIPE_ALL 全冲刷）----
    #   依 4.9(b)：网格臂 0.53 cycle/对 vs 同族理想 0.156 ⇒ 差异全在**每 (查询,块) 的固定开销**里，
    #   而这里每 (查询,块) 有一次 `PipeBarrier<PIPE_ALL>()`（全流水冲刷）。语义只需要
    #   「向量写完 → 标量读」，正是 V_S 事件对 ⇒ 用最小的同步替代全冲刷（**替换，不是新增**）。
    ("op_kernel/radius.cpp",
     "                PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）",
     "                if ((a.diag & 16384u) != 0u) {   // [WR511] bit14：最小同步 V_S 取代全冲刷\n"
     "                    SetFlag<HardEvent::V_S>(6);\n"
     "                    WaitFlag<HardEvent::V_S>(6);\n"
     "                } else {\n"
     "                    PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）\n"
     "                }",
     "barrier arm bit14"),

    # ---- 21. 抽取臂（bit15 = 32768 ⇒ 只做向量 ALU + CompareScalar，跳过压实与逐命中写）----
    #   4.9(b) 说网格臂 0.53 cycle/对，而每对子的 ALU 只有 9 条向量指令（8 算术 + 1 比较）
    #   = 9 × 32 = 288 cycle / 2048 对 = 0.14 cycle/对 ⇒ **每 (查询,块) 有约 777 cycle 的固定开销**。
    #   本臂把「压实(GatherMask) + 逐命中标量写」整段跳过 ⇒ 差值就是那 777 的开销在哪一半。
    #   输出当然不对（只有本仪器用，判题包没有这段）。
    ("op_kernel/radius.cpp",
     "                PipeBarrier<PIPE_V>();     // CompareScalar 写掩码 → GatherMask 读掩码",
     "                if ((a.diag & 32768u) != 0u) { continue; }   // [WR511] bit15：只量 ALU+比较\n"
     "                PipeBarrier<PIPE_V>();     // CompareScalar 写掩码 → GatherMask 读掩码",
     "extract-skip arm bit15"),

    # ---- 22. 真·地板臂（bit16 = 65536 ⇒ 进 `RadiusRunRange` 即返回；`a.diag` 已可见）----
    #   4.10 的教训：`bit2` 用的是 `td_.diag`，在大格上**没真提前返回**（hash 与 d0 相同）。
    #   这里把返回点挪到函数入口，位置在 `#ifdef RADIUS_HAVE_VEC` **之前** ⇒ 无条件编译、
    #   且此时 `args_.diag = td.diag` 已经赋值过（Process 里 L2131 早于调用）。
    ("op_kernel/radius.cpp",
     "template <int DD, bool FP16>\n"
     "__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n"
     "                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {",
     "template <int DD, bool FP16>\n"
     "__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n"
     "                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n"
     "    if ((a.diag & 65536u) != 0u) { a.o0[0] = -888888LL; return; }   // [WR511] bit16 MARKER",
     "true floor arm bit16"),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for rel in FILES:
        raw = (BASE / rel).read_bytes().replace(b"\r\n", b"\n")
        (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
        (OUT / rel).write_bytes(raw)
    for rel, old, new, label in PATCHES:
        p = OUT / rel
        text = p.read_text(encoding="utf-8")
        n = text.count(old)
        if n != 1:
            print("PATCH FAIL %-18s count=%d  file=%s" % (label, n, rel))
            print("  anchor: %s" % old.split("\n")[0])
            return 2
        p.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
        print("patched %-18s %s" % (label, rel))
    print()
    for rel in FILES:
        raw = (OUT / rel).read_bytes()
        assert b"\r\n" not in raw, rel
        print("  %-34s %8d B  %s" % (rel, len(raw), hashlib.md5(raw).hexdigest()))
    k = (OUT / "op_kernel/radius.cpp").read_bytes()
    h = (OUT / "op_host/radius.cpp").read_bytes()
    print("\nKERNEL_MD5=%s" % hashlib.md5(k).hexdigest())
    print("HOST_MD5=%s" % hashlib.md5(h).hexdigest())
    print("PKG=%s" % OUT)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
