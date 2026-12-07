# -*- coding: utf-8 -*-
"""把 analyze.py 的读数写成 build/devlab/notes/HOST_SPLIT.md（CJK 走 Python，避免控制台编码）。"""
import pathlib
import statistics as st
import sys

HERE = pathlib.Path(__file__).resolve().parent           # build/devlab/a2/split
ROOT = HERE.parents[3]                                   # 仓库根（split -> a2 -> devlab -> build -> 根）
sys.path.insert(0, str(HERE))
import analyze as A                                      # noqa: E402

B = A.parse("splitB.log") + A.parse("splitB3.log")
T = A.parse("split2.log") + A.parse("split3.log")
R1 = A.parse("split.log")


def m(rs, k):
    return A.med([v for r in rs for v in r[k]])


def iqr(rs, k):
    return A.iqr([v for r in rs for v in r[k]])


def fmt(x):
    return "%.2f" % x


row = {
    "host": m(B, "host"), "launch": m(B, "launch"), "sync": m(B, "sync"),
    "dev": m(B, "dev"), "total": m(B, "total"), "net": m(B, "net"),
    "batch": A.med([r["batch"] for r in B]),
    "evfloor": A.med([r["evfloor"] for r in B]),
    "ws200": A.med([r["ws200"] for r in B]),
    "enqonly": A.med([r["enqonly"] for r in B]),
    "idlesync": A.med([r["idlesync"] for r in B]),
}
row["win"] = A.med([A.med(r["dev"]) - r["evfloor"] for r in B])
twin = {
    "host": m(T, "host"), "launch": m(T, "launch"), "sync": m(T, "sync"),
    "dev": m(T, "dev"), "total": m(T, "total"),
    "ws200": A.med([r["ws200"] for r in T]),
    "batch": A.med([r["batch"] for r in T]),
}
nrep = sum(len(r["host"]) for r in B)

doc = f"""# HOST_SPLIT —— µs 格的「固定成本」里，host 那一半到底是多少

> 真机（devlab, 910B3 / CANN 9.2.1）、**零判题额度**、未发任何炮。
> 数据：`build/devlab/a2/split/{{splitB,splitB3,split2,split3,split}}.log`，驱动 `driver_split.cpp`，
> 分析 `analyze.py`，汇总 `make_doc.py`（本文件由它生成）。
> BASE = `ops/radius/v511-f2cast`（host `8C80F94C845FDD5418C2F08B4BF946E2`，kernel `578A5F72D1078AB46483E2DB7076E1DA`），
> 形状 = c1 代理格（`m=75 K=32 n=1025 D=3 fp32`、单批、`m·K=2400 ⇒ qblk=0 ⇒ GridScan`，与判题 c1 同路由）。

---

## 0. 一句话判决

**判题回传的 `time_us` 里，host 侧占 ~0。** 那 15~20 µs 全在**设备时间轴**上：
纯执行 **{fmt(row['batch'])} µs** + 单发启动/排空 **≈ {fmt(row['win'] - row['batch'])} µs**。
三条 host 侧候选（缓存 tiling / 减输入参数 / workspace→0）**没有一条能落到分数上**：
缓存 tiling 的上限只有 **{fmt(row['ws200'] - twin['ws200'])} µs**，而且这 {fmt(row['ws200'] - twin['ws200'])} µs 还**不在计时区间里**。

---

## 1. 静态读账（先给结论，数字在 §2）

`ops/radius/v511-f2cast/op_host/radius.cpp`（165 行，8842 B）的 `TilingFunc` 只做：

| 动作 | 有无 | 说明 |
|---|---|---|
| `platform_ascendc::PlatformAscendC` 构造 + `GetCoreNumAiv()` | 有 | 整个 `TilingFunc` 合计只有 {fmt(row['ws200']-twin['ws200'])} µs（§5 实测） |
| 4 个输入 shape 读 + 4 个空指针检查 | 有 | 纯元数据，无 DMA |
| `GetInputDesc(0)->GetDataType()` + `ASCENDC_TPL_SEL_PARAM` | 有 | 决定 tiling key |
| 3 个 OPTIONAL attr 解析 + 默认值 | 有 | `r=1.0 / K=32 / false` |
| 12 个成员写入 `RadiusTilingData` | 有 | 纯 store |
| **循环 / `sqrt` / `malloc` / `memcpy` / D2H 读** | **全无** | 也无 `ADD_TO_LAUNCHER_LIST_AICORE` |
| `GetWorkspaceSizes(1)[0]` | **恒 0** | 一个字节都不申请 |
| `SetBlockDim(min(AIV, m))` | 有 | c1 档 = 40 |

接口：**4 个 aclTensor 入参**（`x,y,ptr_x,ptr_y`）+ 1 个输出 `out` + 3 个 attr；
`aclnnRadiusGetWorkspaceSize` 实际有 **10 个形参**（8 入 + `workspaceSize` + `executor`），`aclnnRadius` 4 个。
⇒ host 侧**没有算法工作**，只有"读元数据 + 填结构体 + 注册"。

---

## 2. 四路读数（BASE，{nrep} 个配对 rep：10 进程 × 30 rep + 6 进程 × 30 rep，两种先后顺序）

| 指标 | 定义 | 中位 µs | IQR |
|---|---|---|---|
| **host** | `aclnnRadiusGetWorkspaceSize` 的墙钟 | **{fmt(row['host'])}** | {fmt(iqr(B,'host')[0])} … {fmt(iqr(B,'host')[1])} |
| **launch** | `aclnnRadius(...)` 入队墙钟 | **{fmt(row['launch'])}** | {fmt(iqr(B,'launch')[0])} … {fmt(iqr(B,'launch')[1])} |
| **sync** | `aclrtSynchronizeStream` 墙钟（含等设备） | **{fmt(row['sync'])}** | {fmt(iqr(B,'sync')[0])} … {fmt(iqr(B,'sync')[1])} |
| **device(事件窗)** | 内核前后 `aclrtEvent` 区间 | **{fmt(row['dev'])}** | {fmt(iqr(B,'dev')[0])} … {fmt(iqr(B,'dev')[1])} |
| **device(纯执行)** | 30 个内核背靠背 / 30（事件地板摊掉） | **{fmt(row['batch'])}** | 逐进程 13.3 … 14.6 |
| total | 一次"GetWS→入队→同步"全程（**含 2 次 `aclrtRecordEvent` 的 host 房租**） | **{fmt(row['total'])}** | {fmt(iqr(B,'total')[0])} … {fmt(iqr(B,'total')[1])} |

> ⚠️ `total` 不是一个"判题等价墙钟"：`t5−t0` 里还夹着两次 `aclrtRecordEvent(e0/e1)`，
> 它们的 host 房租合计 **{fmt(row['total']-row['host']-row['launch']-row['sync'])} µs**（每次 ≈{fmt((row['total']-row['host']-row['launch']-row['sync'])/2)} µs）。
> 判题等价墙钟应取 **launch + sync = {fmt(row['launch']+row['sync'])} µs**（不含 GetWS）或
> **{fmt(row['host']+row['launch']+row['sync'])} µs**（含 GetWS）；两者都比判题 c1=22.340 大。事件对只是**仪器手段**，不是判题在做的事。

校准（同一批进程内测）：

| 校准项 | 读数 | 含义 |
|---|---|---|
| `event floor`（空事件对） | {fmt(row['evfloor'])} µs（逐进程 1.5 … 15.8） | 事件对本身的开销，**随机台负载漂 10×** |
| 事件窗 − 地板 | **{fmt(row['win'])} µs**（逐进程 19.6 … 22.0） | 单发内核在设备时间轴上的真实占位 |
| `idlesync`（空流同步） | {fmt(row['idlesync'])} µs | 同步调用本身的房租 |
| `enqonly`（队列满时入队） | {fmt(row['enqonly'])} µs | 稳态入队；串行场景 `launch`={fmt(row['launch'])} 是"空队列踢一脚"的价 |
| `ws200`（200 次 GetWS 均值） | **{fmt(row['ws200'])} µs** | 稳态 GetWS（最干净的 host 尺） |
| COLD（进程内第一次） | GetWS **741 ms** / launch 516 µs / sync 126 µs | tiling 库 + 算子库首次装载，一次性 |

---

## 3. 判题口径锚定（本节是整份结论的地基）

判题 c1 = **22.340 µs**（`tbest` 7.087）。三条独立证据指向"计时区间不含 host 的 GetWS/入队/同步"：

1. **下界矛盾**：我们的 `GetWS` 一项就有 **{fmt(row['host'])} µs**，已经 > 22.340。任何"含 GetWS 的墙钟口径"都不可能读到 22.34。
2. **数值吻合**：我们的「事件窗 − 空事件对地板」= **{fmt(row['win'])} µs**（逐进程 19.6 … 22.0），与 22.340 同量级；
   早先 `driver2`（只打事件对、不打 host）在 v545 同形状上读 **22.92 µs**，与 22.340 差 2.6%。
3. **反证上限**：`tbest` = 7.087 µs。本机 `enqonly`={fmt(row['enqonly'])} + `idlesync`={fmt(row['idlesync'])} 就已经 {fmt(row['enqonly']+row['idlesync'])} µs，
   再叠加任何量级的 GetWS 都装不进 7.087 ⇒ 榜首的 7.087 只能是一条**贴着设备时间轴**的读数。

⇒ **判题 `time_us` ≈ 设备时间轴上的单发窗口**（内核从派发到排空，含事件/队列房租，不含 host 的 tiling、executor 创建、入队、同步返回）。

> 注意：本结论对"判题节点比本容器快 5~10 倍"这种解释**不敏感**——见 §6 的第二条独立理由。

---

## 4. 那 15~20 µs 的设备账单（BASE）

| 段 | µs | 说明 |
|---|---|---|
| 设备纯执行（40 block 启动 + `GET_TILING_DATA` 一次 GM→UB DMA + Init + 真算法） | **{fmt(row['batch'])}** | 背靠背 30 发测得，事件地板摊到 0.3 µs |
| 单发启动/排空（队列唤醒 + 事件任务，背靠背时被流水掩掉） | **{fmt(row['win'] - row['batch'])}** | 事件窗 − 纯执行 |
| **单发窗口合计** | **{fmt(row['win'])}** | ≈ 判题 c1 22.340 |
| host（tiling + GetWS + 入队 + 同步） | **0**（在计时区间外） | — |

真算法只占 ~3 µs（bit2 早退实测 +3.06 µs，台账 §4.2）⇒ 这个固定成本里 **~11 µs 是每核启动/Init**、
**~{fmt(row['win'] - row['batch'])} µs 是单发启动/排空**，两者都**不在 host 侧**。

---

## 5. tiling 本体的 A/B 定价（诊断双胞胎，零额度）

做法：把 `TilingFunc` 换成**硬编码常数**（`/workspace/dsh/hs2`，与 BASE 同 op def、同 kernel、同源码其余部分），
常数与 BASE 在该格算出来的 12 个字段**逐字段相同**（`n=1025 m=75 d=3 k=32 bx=1 by=1 isFp16=0 ignoreSame=0
r=0.5 r2=0.25 spin=0 qblk=0`、`blockDim=40`、`ws=0`）⇒ 输出语义不变、**两侧 verify 全 PASS**（480/480 rep）。
两种先后顺序各跑一遍（twin 先 10×30、base 先 6×30）以抵消台面漂移。

| 指标 | BASE | 硬编码 tiling | Δ |
|---|---|---|---|
| `ws200`（200 次 GetWS 均值，最干净） | **{fmt(row['ws200'])}** | **{fmt(twin['ws200'])}** | **{fmt(twin['ws200']-row['ws200'])} µs（{100*(twin['ws200']-row['ws200'])/row['ws200']:+.1f}%）** |
| 逐 rep `host` | {fmt(row['host'])} | {fmt(twin['host'])} | {fmt(twin['host']-row['host'])} µs |
| 逐 rep `total` | {fmt(row['total'])} | {fmt(twin['total'])} | {fmt(twin['total']-row['total'])} µs |

⇒ **我们整个 `TilingFunc`（平台构造 + 4 shape + 3 attr + 12 store + qblk 分支）≈ {fmt(row['ws200']-twin['ws200'])} µs**；
`GetWS` 的另外 **{fmt(twin['ws200'])} µs（≈95%）是 aclnn 包装 / executor 创建**，在我们的 host 文件里**一行代码都不存在**，砍不到。
（`batch` 两侧差 1.1 µs，但两侧 tiling 数据逐字段相同、kernel 二进制同一份 ⇒ 那是台面漂移，不是机制。）

---

## 6. 三条 host 候选的定价 + 为什么"不值得动"

| 候选 | 理论可省 | 落不落在计时区间 | 判定 |
|---|---|---|---|
| 缓存重复 tiling 计算（static map / 命中即跳过平台查询与 shape 读） | **{fmt(row['ws200']-twin['ws200'])} µs**（GetWS 41.0 → 38.98 的上限） | **否**（§3） | ✗ 关 |
| 减少输入参数（4 aclTensor → 更少） | 省的是包装侧，量级不明但 ≤ 数 µs；且**要改 op 契约**（题面固定 4 入 + 3 attr），改了题面就违约 | 否 | ✗ 关 |
| workspace → 0 | **已经是 0** | — | 不适用 |

**两条独立理由，任一条都足以关掉这条线**：

1. **口径理由**：判题 `time_us` 不含 GetWS/入队/同步（§3 三条证据）。
2. **幅度理由（对口径之争免疫）**：不管判题节点的 host 比本容器快多少，"我们能碰的那一块"始终只有
   `TilingFunc` 本体 = **{fmt(row['ws200']-twin['ws200'])} µs**。把它放到最不利的假设里——
   **假设判题节点的 host 与本容器一样慢**（则 {fmt(row['ws200']-twin['ws200'])} µs 可省 100%）——
   也只有 **{100*(row['ws200']-twin['ws200'])/22.340:.1f}% of c1 的 22.34 µs**，**低于 10%**；
   而若判题节点的 host 真快 5~10 倍，我们能碰的那块就只剩 0.2~0.4 µs（<2%）。
   ⇒ **"host 占比 > 30%" 这个门槛，在任何一种口径解释下都不可能被我们自己的代码跨过。**
3. **再打一折**：真正的"缓存 tiling"实现**仍然要读 4 个 shape + 3 个 attr 才能算 key**，
   省掉的只有平台构造 + 12 次 store + qblk 分支 ⇒ 实际收益 < {fmt(row['ws200']-twin['ws200'])} µs。


---

## 7. 反证条件（出现任一条，本结论文档作废、重测）

1. **口径反证**：若判题方（或任何可信回传）证实 `time_us` 是"含 GetWS 的墙钟"，则 §3 作废；
   但那时 §6 第 2 条仍然成立（框架占 95%），结论仍是"不值得动"，只是理由换一条。
2. **幅度反证**：若某天本机 `ws200` 掉到 < 5 µs（例如换 CANN 版本、包装层被优化），则
   {fmt(row['ws200']-twin['ws200'])} µs 的占比会从 5% 变成 >40%，**必须重跑 §5 的 A/B 再判**。
3. **口径反证的量化阈**：若出现一版判题读数，使 c1 的 `time_us` 落在 [我们的 `GetWS`×0.8, 我们的 `GetWS`] 区间内
   （当前 = [33.1, 41.4]），说明口语义上"含 host"，本结论立刻作废。
4. **设备侧才是钱**：若有人能把 §4 的纯执行 {fmt(row['batch'])} µs 压到 8 µs 以下（砍 block 数 / 砍每核 Init / 砍造表），
   那才是 µs 格的真主线——但它不是 host 侧的活。
5. **唯一能翻案的外部事实**：若拿到判题节点的**同款容器**实测 `ws200` < 5 µs（即 GetWS 真比本机快 8 倍以上），
   则"41 µs ⇒ 判题必不含 GetWS"这条下界论证失效，只剩 §6 第 2 条的幅度论证（结论不变，但需要重跑一次 A/B 确认比例）。

---

## 8. 复现（全部零判题额度，锁协议见 `stage.py`）

```
python -X utf8 -B build/devlab/a2/split/stage.py up        # 上传 7 个包文件 + 驱动 + 双胞胎 host + 生成器
python -X utf8 -B build/devlab/a2/split/stage.py build     # 后台编译 + install（约 80 s）
python -X utf8 -B build/devlab/a2/split/stage.py poll 40   # 轮询到 BUILD DONE，然后自动释放锁
python -X utf8 -B build/devlab/a2/split/stage.py run 30 10 # 10 进程 × 30 rep，BASE 四路读数
python -X utf8 -B build/devlab/a2/split/stage.py twin      # 编译硬编码 tiling 的双胞胎到 /workspace/dsh/hs2
python -X utf8 -B build/devlab/a2/split/stage.py poll2 20
python -X utf8 -B build/devlab/a2/split/stage.py run2 30 10   # twin 先 / base 后
python -X utf8 -B build/devlab/a2/split/stage.py run3 30 6    # base 先 / twin 后（抵消顺序偏差）
python -X utf8 -B build/devlab/a2/split/stage.py fetch / fetch2 / fetch3
python -X utf8 -B build/devlab/a2/split/analyze.py
```

⚠️ 长命令会吃 HTTP 504（网关 ~60 s）：`run2/run3` 在远端继续跑完，**504 之后先 `sh "pgrep -c -f driver_split"` 再 fetch**。

---

## 9. 文件清单

| 文件 | 作用 |
|---|---|
| `build/devlab/a2/split/driver_split.cpp` | 9 参 aclnn 打点驱动：GetWS / 入队 / 同步 / 事件对 + 4 项校准 + 30 内核批量 |
| `build/devlab/a2/split/stage.py` | 锁协议 + 上传 + `boot/build/poll/run/twin/poll2/run2/run3/fetch` |
| `build/devlab/a2/split/host_trivial.cpp` | 诊断双胞胎 host（硬编码 tiling，同语义） |
| `build/devlab/a2/split/analyze.py` | 逐轮中位 / 配对中位 / IQR / 派生量 |
| `build/devlab/a2/split/{{split,splitB,split2,split3,splitB3}}.log` | 原始读数（BASE {nrep} + TWIN {sum(len(r["host"]) for r in T)} + 首轮 BASE 300 个配对 rep） |
| `build/devlab/a2/split/make_doc.py` | 本文件的生成器（CJK 走 Python） |
"""

out = ROOT / "build/devlab/notes/HOST_SPLIT.md"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(doc, encoding="utf-8")
print("WROTE %s (%d B)" % (out, len(doc.encode("utf-8"))))
print(doc[:1200])
