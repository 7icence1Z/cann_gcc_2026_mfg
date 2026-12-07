# -*- coding: utf-8 -*-
"""entry-split 实验包生成器 —— 只新建，不改任何既有包。

三个单变量探针（血统全部 = ops/radius/v551-segwide）：
  v552-entry-ret  d4：取 tiling 之前就 return（纯发射/框架 prologue 天花板）
  v553-til-macro  A ：现状取法 GET_TILING_DATA_WITH_STRUCT（= std::memcpy from __gm__）+ return
  v554-til-dma    B ：一次 DataCopy 64 B 到 UB，再从 UB 标量读 + return

三臂共用同一段「12 字段指纹 → out[0..4)」尾段 ⇒
  * A vs B 的 OUTBIN 必须逐字节相同（证明 UB 解码正确）；
  * 计时差 A−B 只反映 tiling 取得方式。

    python -X utf8 -B build/_entrysplit/mkpkgs.py
"""
import hashlib
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE = ROOT / "ops/radius/v551-segwide"
OUTD = ROOT / "ops/radius"
ANCHOR = "    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);"

TAIL = r"""
    // ---- [entry-split] 三臂共用的尾段：把 12 个 tiling 字段折成 4×int64 指纹写进 out[0..4) ----
    //   三臂都执行同一段 ⇒ 计时差只反映「tiling 如何取得」；A vs B 的 OUTBIN 必须逐字节相同。
    uint64_t h0 = 1469598103934665603ull;
    uint64_t h1 = 0x9E3779B97F4A7C15ull;
    uint32_t h2 = 0x811C9DC5u;
    uint32_t h3 = 0x27D4EB2Fu;
    #pragma unroll
    for (int i = 0; i < 12; ++i) {
        h0 = (h0 ^ (uint64_t)w[i]) * 1099511628211ull;
        h1 = (h1 + (uint64_t)w[i] * (uint64_t)(i + 1)) ^ (h1 >> 29);
        h2 = (h2 ^ w[i]) * 16777619u;
        h3 = h3 + w[i] * 2654435761u;
    }
    __gm__ int64_t *o = reinterpret_cast<__gm__ int64_t *>(out);
    o[0] = (int64_t)h0;
    o[1] = (int64_t)h1;
    o[2] = (int64_t)(((uint64_t)h2 << 32) | (uint64_t)h3);
    o[3] = (int64_t)0x5EEDull;
    return;
}
"""

BODY = {}

BODY["v552-entry-ret"] = r"""    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
    (void)workspace;
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    // [entry-split P0 / v552] 唯一变量：**完全不取 tiling**，在取 tiling 之前 return。
    //   这是「发射一次」的天花板臂。与 v553 的差 = 一次 tiling 取得（memcpy/DataCopy）。
    (void)tiling;
    uint32_t w[12];
    #pragma unroll
    for (int i = 0; i < 12; ++i) { w[i] = 0xA5A5A5A5u ^ (uint32_t)i; }
""" + TAIL

BODY["v553-til-macro"] = r"""    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
    (void)workspace;
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    // [entry-split P1 / v553] 唯一变量：**现状取法**。
    //   `GET_TILING_DATA_WITH_STRUCT` 在 CANN 里就是一次
    //   `std::memcpy(&dst, (const void*)tiling_arg, 48)`，源是 __gm__ 指针
    //   ⇒ bisheng 生成标量 GM 读（CANN 9.2.1 的 bn_infer_tiling_def.h 是逐字先例）。
    //   取完即 return。
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
    RadiusTilingData td = tiling_data;   // 与 KernelRadius::SetTiling 的 `td_ = td;` 同形
    uint32_t w[12];
    union { float f; uint32_t u; } cv;
    w[0] = td.n; w[1] = td.m; w[2] = td.d; w[3] = td.k;
    w[4] = td.bx; w[5] = td.by; w[6] = td.isFp16; w[7] = td.ignoreSame;
    cv.f = td.r2; w[8] = cv.u;
    cv.f = td.r;  w[9] = cv.u;
    w[10] = td.spin; w[11] = td.qblk;
""" + TAIL

BODY["v554-til-dma"] = r"""    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
    (void)workspace;
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    // [entry-split P2 / v554] 唯一变量：**一次 DataCopy 把 64 B tiling 搬进 UB，再从 UB 标量读**。
    //   真机逐字先例：v110-vec/op_kernel/radius.cpp:284-286
    //       DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);
    //       SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
    //   同址多类型 UB 视图先例：本内核 `ix` / `ix64`（TPosition::VECCALC + 字节偏移，len 按元素计）。
    //   UB 偏移 0 只在「取完即 return」的探针里用；真发货版必须换到布局外的高位偏移。
    GlobalTensor<uint8_t> gt;
    gt.SetGlobalBuffer(reinterpret_cast<__gm__ uint8_t *>(tiling), 64u);
    LocalTensor<uint8_t>  tl8 (TPosition::VECCALC, 0u, 64u);
    LocalTensor<uint32_t> tl32(TPosition::VECCALC, 0u, 16u);
    DataCopy(tl8, gt[(uint32_t)0], 64u);
    SetFlag<HardEvent::MTE2_V>(0);
    WaitFlag<HardEvent::MTE2_V>(0);
    uint32_t w[12];
    #pragma unroll
    for (int i = 0; i < 12; ++i) { w[i] = tl32.GetValue((uint32_t)i); }
""" + TAIL

NOTES = """# {name} —— entry-split 探针（{arm}）

> 零判题额度实验包，**不发炮**。唯一用途 = 在 devlab 真机上把「µs 级固定入口成本」拆开。
> 包内 sid：**未发**。

## 1. 血统

整目录复制自 [`ops/radius/v551-segwide`](../v551-segwide/)，只改 `op_kernel/radius.cpp` 末尾的
`radius()` 函数体（`{anchor}` 之后到文件末尾）。

| 文件 | 源 md5（CRLF→LF 归一） |
|---|---|
{md5table}

## 2. 唯一变量

{unique}

**未改**：`op_host/`、`radius_tiling.h`、`tiling_key_radius.h`、`CMakeLists.txt` 全部逐字节。
**三臂共用尾段**：把 12 个 tiling 字段折成 4×int64 写进 `out[0..4)`（三臂同一段代码）
⇒ ① 计时差只反映 tiling 取得方式；② A 与 B 的 OUTBIN 必须逐字节相同（证明 UB 解码正确）。

## 3. 判据

- 语义：本包**故意不写正确输出**（`verify=FAIL` 是预期，不是 bug）。A/B 的 `OUTBIN` 必须
  逐字节相同；不同 ⇒ UB 解码错，B 臂无效。
- 计时：同一 fixture（`n=4096 m=20 K=32 D=2 bx=by=2 fp32`），配对中位数，每臂 ≥10 轮 × 30 reps。
  - `v553 − v552` = 现状 tiling 取得（`memcpy` from `__gm__`）的价格；
  - `v554 − v552` = 一次 `DataCopy` 64 B 的价格；
  - `v554 < v553` 且差 ≥ 1 µs ⇒ H1 命中，第一刀成立。
- 反证条件：`|v553 − v552| < 1 µs` ⇒ 15 µs 里 tiling 读不是主项，H1 死，转 H3。

## 4. 复现

```
$env:WR_PKG='D:\\cann_gcc_2026_mfg\\ops\\radius\\{name}'
python -X utf8 -B build\\devlab\\wr\\wr511_stage.py up
python -X utf8 -B build\\devlab\\wr\\wr511_stage.py build
python -X utf8 -B build\\_entrysplit\\ship.py compile4
python -X utf8 -B build\\_entrysplit\\ship.py run4 <pk> c2n4096 30 2
```
"""


def md5(b):
    return hashlib.md5(b.replace(b"\r\n", b"\n")).hexdigest()


def main():
    base_files = ["CMakeLists.txt", "op_host/CMakeLists.txt", "op_host/radius.cpp",
                  "op_kernel/CMakeLists.txt", "op_kernel/radius.cpp",
                  "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]
    src_md5 = {f: md5((BASE / f).read_bytes()) for f in base_files}
    table = "\n".join("| `%s` | `%s` |" % (f, src_md5[f]) for f in base_files)

    ker = (BASE / "op_kernel/radius.cpp").read_text(encoding="utf-8")
    idx = ker.rindex(ANCHOR)

    arms = {"v552-entry-ret": "d4（取 tiling 前 return，天花板）",
            "v553-til-macro": "A（现状：macro = memcpy from __gm__）",
            "v554-til-dma": "B（DataCopy 64 B → UB，从 UB 读）"}
    uniq = {
        "v552-entry-ret": "在 `GET_TILING_DATA_WITH_STRUCT` **之前** `return`（不取 tiling；"
                          "只留 `KERNEL_TASK_TYPE_DEFAULT` / `REGISTER_TILING_DEFAULT`），"
                          "尾段用常量 `w[i]=0xA5A5A5A5^i` 走同一段指纹+落盘。",
        "v553-til-macro": "保留 `GET_TILING_DATA_WITH_STRUCT`（现状取法）后立即 `return`；"
                          "把结构体整体拷成 `td`（同 `SetTiling` 的 `td_ = td`）再折指纹。",
        "v554-til-dma": "把 `GET_TILING_DATA_WITH_STRUCT` 换成一次 `DataCopy`（64 B，GM→UB）"
                        "+ `SetFlag/WaitFlag<HardEvent::MTE2_V>`，12 个字段从 UB 的 `uint32` 视图"
                        "逐字读，再折同一指纹。",
    }

    for name in ("v552-entry-ret", "v553-til-macro", "v554-til-dma"):
        dst = OUTD / name
        if dst.exists():
            print("已存在，跳过（只新建）：%s" % dst)
            continue
        dst.mkdir(parents=True)
        for f in base_files:
            (dst / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(BASE / f, dst / f)
        (dst / "op_kernel/radius.cpp").write_text(ker[:idx] + BODY[name], encoding="utf-8")
        (dst / "NOTES.md").write_text(
            NOTES.format(name=name, arm=arms[name], anchor=ANCHOR.strip(),
                         md5table=table, unique=uniq[name]), encoding="utf-8")
        print("created %s  kernel md5=%s" % (
            dst, md5((dst / "op_kernel/radius.cpp").read_bytes())))


if __name__ == "__main__":
    main()
