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
BASE = ROOT / "ops" / "radius" / "v511-f2cast"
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
