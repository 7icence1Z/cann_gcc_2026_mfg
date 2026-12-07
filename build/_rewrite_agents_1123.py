# -*- coding: utf-8 -*-
"""全面重写 AGENTS.md：新现状块 + 把 11-20 及以前的历史块逐字归档 + 更新 §3/§7/§9 的过期事实。"""
import io, os, sys

SRC = "AGENTS.md"
ARC = "build/overnight/ARCHIVE_AGENTS_1120.md"

raw = open(SRC, "rb").read()
crlf = raw.count(b"\r\n")
nl = "\r\n" if crlf > 0 else "\n"
text = raw.decode("utf-8")
lines = text.splitlines()
print("src: %d lines, %d B, crlf=%d, nl=%r" % (len(lines), len(raw), crlf, nl))
assert len(lines) == 847, len(lines)

# ---------- 0) 前置：链接的目标必须真存在 ----------
must = [
    "build/devlab/notes/CLOSED_LINES_1122.md",
    "build/research/specialize/REPORT.md",
    "build/refhunt/_driving/kernels__op_kernel__radius.cpp",
    "build/_read_shot.py", "build/_fire_due.py", "build/_suite_vec.py",
    "build/research/2dtile/shim2dt.h",
    "tools/cannjudge.py", "tools/shots_verify.py",
    "docs/research/vector_api.md",
    "refs/eigh-project/AGENTS-旧项目交接全文.md",
    "ops/radius/v639-duptail/NOTES.md",
]
miss = [p for p in must if not os.path.exists(p)]
assert not miss, "缺文件: %r" % miss
print("links ok: %d" % len(must))

# ---------- 1) 归档：1-based 45..656（11-20 / 11-19 / 11-18 / 11-17 全部截面块）----------
body_arc = lines[44:656]
assert body_arc[0].startswith("## 🔵 第 173 炮"), body_arc[0][:60]
_a = "\n".join(body_arc)
assert "### 0.4 历史决定树" in _a
assert "## 1. 开工顺序" not in _a
assert "## 10. 上届 28 条纪律" not in _a
arc_head = [
    "# ARCHIVE_AGENTS_1120.md —— `AGENTS.md` 的 11-20 及以前历史截面（逐字，只读）",
    "",
    "> **移入原因（2026-11-23 17:4x）**：`AGENTS.md` 已到 84 266 B，超出工作区注入预算 65 536 B，",
    "> 尾部被**静默截断** → 连 §1–§10 的跨赛事纪律都读不到。本次全量重写把 1-based 45–656 行",
    "> （第 173 炮 v385 / 11-20 14:23 截面 / 11-20 09:58 截面 0′ / 11-18 与 11-17 各块）**逐字搬到这里**，",
    "> `AGENTS.md` 只保留仍然有效的结论。",
    ">",
    "> **⚠️ 本文件内的一切数字（均分 25.05 / 24.22 / 22.01、`tbest` 50.449 / 223.071 / 125.519 / 112.717、",
    "> 额度、在飞队列）都是当时的快照，一律不得当现状引用。** 现状只看 `AGENTS.md` §0。",
    "",
    "---",
    "",
]
arc = nl.join(arc_head + body_arc) + nl
io.open(ARC, "w", encoding="utf-8", newline="").write(arc.replace("\n", nl) if nl != "\n" else arc)
print("archive: %d B -> %s" % (os.path.getsize(ARC), ARC))

# ---------- 2) 保留区：1-based 657..847（§1–§10），取出后做外科手术 ----------
keep = nl.join(lines[656:847])
assert keep.lstrip().startswith("## 1. 开工顺序")
def sub1(old, new, s):
    assert s.count(old) == 1, (s.count(old), old[:50])
    return s.replace(old, new)

# §2：tbest 口径加一条硬提醒
keep = sub1(
    "   - **不要抄文档里的旧时间/旧分数**（包括 `docs/00` 里的，它是 14:20 的快照）。",
    "   - **不要抄文档里的旧时间/旧分数**（包括 `docs/00` 里的，它是 14:20 的快照）。\n"
    "   - **本仓唯一的 `tbest` 真源 = `python -B build\\_read_shot.py` 当场打印的那一套**。\n"
    "     旧文档里的 `50.449 / 223.071 / 125.519 / 112.717` 已过期；2026-11-23 用的是\n"
    "     `[5.130, 4.563, 34.610, 94.263, 67.681, 38.860, 5.197, 4.660]`。用错一套会虚高 2 分以上。",
    keep)

# §3：算子名那行改成 radius 的实况
keep = sub1(
    "| **算子名必须与平台模板一致** | 上届模板给的算子名是 `linalg_eigh`（文件名、tiling 结构体名、tiling_key 全同） | "
    "名字对不上 ⇒ 判题框架调不到 aclnn 接口。**开工第一件事：从平台取 `custom_template` 核对名字** |",
    "| **算子名必须与平台模板一致** | 上届是 `linalg_eigh`，本届是 **`radius`**（文件名、tiling 结构体名、`ASCENDC_TPL_*` key 全同） | "
    "名字对不上 ⇒ 判题框架调不到 aclnn 接口。**开工第一件事：从平台取 `custom_template` 核对名字** |",
    keep)

# §7：工具表整体换成 2026-11-23 的真实仪器
old7 = """| 工具 | 用途 |
|---|---|
| `python tools/fetch_contest.py` | 拉全量榜单/题面，印 16 题画像，**现场核验计分公式** |
| `python tools/fetch_contest.py --report-only` | 不联网出报表 |
| `python tools/fetch_tbest_hist.py` | **拉官方 tbest 真值的时间序列 + 每队逐用例耗时**，出 gap / 合并前沿 / 活跃度 / 稳定性四张表。定题与"窗口还在不在"只看它的输出（源：第三方站 `cann.aw4w.com`，2 分钟一采样） |
| `python tools/fetch_tbest_hist.py --report-only` | 不联网，用 `data/hist/official_tbest.json` 重出四张表 |
| `tools/legacy-eigh/static_check.py` | 上届的提交前静态体检（UB 预算 / 保护 return / 高危词扫描 / md5 快照）。**里面的 UB 常量是 eigh 专用的，用前改** |
| `tools/legacy-eigh/pack_upload.py` + `analyze_result.py` | 上机闭环：装配 → 门禁 → `tar.gz` → 上云编译 → 回传分析。脚本强制 LF，避免远端 `bash: $'\\r'` |
| `refs/ascendc-example-celu/` | 一个规范算子全套：`op_host` 三段式（def / infershape / tiling）+ `op_kernel` + UT + aclnn 例程 |"""
new7 = """> **本节 2026-11-23 按实测重写**：上一版列的 `fetch_contest.py` / `fetch_tbest_hist.py` / `legacy-eigh/*`
> 在本仓已不是主路径（选型早已结束，只剩 radius 一道题），别再照它排工作。

| 工具 | 状态 | 用途 |
|---|---|---|
| `python -B build\\_suite_vec.py <包名>` | ✅ 常设门禁 | 同一份内核编两列（A 不定义 `RADIUS_HAVE_VEC`＝逐查询标量链、B 定义＝向量臂）**逐字节对拍**；29 个用例覆盖 n=256…16385 × D=2/3 × fp32/fp16 × k=4…128 × `r=0`/稀疏/稠密/顶满K × `ign` 开/关 × 多批/打包。**只证语义**，不证 API 名、不证 UB 对齐、不证性能 |
| `python tools\\cannjudge.py submit --problem radius --dir ops\\radius\\<包>` | ✅ | 发炮，输出 `sid=`。**`latest` / `me` 两个子命令已坏（404 / 400），只有 `submit` / `query` 可用** |
| `python tools\\cannjudge.py query --sid <sid>` | ✅ | 逐格 µs / status / precision |
| `python -B build\\_read_shot.py` | ✅ | 按官方 `tbest` 算逐格分 + 衍生均分（**每次报账都跑它，别手算**） |
| `python tools\\shots_verify.py` | ✅ | 台账三要素对账（现 `298 / 298`） |
| `build\\_fire_due.py` | ⚠️ | 发炮间隔门（`GAP_MIN=20.4`，读 `build/shotlog.tsv` 末行时刻）。**到期判断曾失准 ⇒ 发炮一律直接 `submit`，再手写台账行** |
| `build\\_devlab.py ping` | ⛔ 不可用 | 本机**没有 NPU 也没有 CANN**（`C:\\Program Files\\Huawei` 空、`ASCEND_HOME_PATH` 未设）⇒ 恒 `ERROR: 'data'`。设备侧验证（编译/OUTBIN 对拍/median A-B）**全部做不了** |
| `build/research/2dtile/shim2dt.h` | ⚠️ 自写 shim | `Gather / GatherMask / CompareScalar / Cast / Muls / Duplicate / DataCopyPad` 都是真语义实现，但**没有排序模型** ⇒ 门禁 PASS 对同步/流水零信息 |
| `refs/ascendc-example-celu/` | ✅ | 一个规范算子全套：`op_host` 三段式（def / infershape / tiling）+ `op_kernel` + UT + aclnn 例程 |"""
keep = sub1(old7, new7, keep)

# §9：补三条新红线
keep = sub1(
    "⑭ 引用题目一律写\"编号 + 算子名\"；三套编号并存，只写数字必出事",
    "⑭ 引用题目一律写\"编号 + 算子名\"；三套编号并存，只写数字必出事\n"
    "⑮ 引用 `tbest`/均分只用 `build\\_read_shot.py` 当场打印的那套；旧文档数字一律不抄\n"
    "⑯ 相邻两发 ≥ 20 min，按上一发**真实时刻**算；只有用户说「立即发/插队」才越\n"
    "⑰ 造表向量化、blockDim、屏障、依赖深度、写端攒批、FMA、fp16 打包、块 AABB 预筛 —— `AGENTS.md` §0.5 已闭，**不许再发**",
    keep)

# ---------- 3) 新文档头部 ----------
def blk(s):
    return s.strip("\n") + "\n"

TOP = """
# AGENTS.md —— 制造行业算子专场（预赛）交接纪律

> **接手第一份要读的东西。** 它不讲题目（题在 `data/statements.md`，本仓主攻 **04 点云计算：Radius**），
> 只讲"这个项目里什么东西会咬人"。
> 素材：上届（电力专场 `eigh`）一个多月、800+ 个变体、约 200 元 token 换来的教训，全文在
> [`refs/eigh-project/AGENTS-旧项目交接全文.md`](refs/eigh-project/AGENTS-旧项目交接全文.md)（635 行、28 条纪律）。
> 本文件只保留**跨赛事可迁移**的部分，并补上本届真机换来的事实。

> ## ⚠️ 2026-11-23 17:4x 全量重写（本版体例说明）
> 上一版 `AGENTS.md` 膨胀到 **84 266 B**，超出工作区注入预算 **65 536 B** ⇒ 尾部被**静默截断**，
> §1–§10 的纪律**根本读不到**。本次把 1-based 45–656 行（第 173 炮 / 11-20 两个截面 / 11-19 / 11-18 / 11-17 各块）
> **逐字搬进** [`build/overnight/ARCHIVE_AGENTS_1120.md`](build/overnight/ARCHIVE_AGENTS_1120.md)，
> 本文件只剩四块：**§0 现状 → 远端规则 → 仪器 → 下一步 → §1–§10 跨赛事纪律**。
> 更早的两份归档：[`ARCHIVE_AGENTS_1119.md`](build/overnight/ARCHIVE_AGENTS_1119.md)、
> [`ARCHIVE_AGENTS_1118.md`](build/overnight/ARCHIVE_AGENTS_1118.md)。

---

## 🟢 0. 现状（**2026-11-23 17:4x，取代 11-20 及以前所有截面块**）

**纪录 = 第 297 炮 `v639-duptail`**（[`NOTES.md`](ops/radius/v639-duptail/NOTES.md)）：
sid `6b03febb85ad43bbe038ce18`（16:52:18），**8/8 Pass、precision 全 1**，内核 md5 `148948B55F0B883E26BCDBD7E89A7F83`，
**衍生均分 31.47**（上一版 `v626-vecfill` 30.67，再上 `v636-chain` 30.66 / `v616-bdmix` 30.47 / `v633-fillk64` 30.34）。
台账 **298 炮**（`python tools\\shots_verify.py` ⇒ `OK 台账三要素: 298 / 298`）。

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| µs（v639） | **9.127** | **6.893** | 72.389 | 1348.224 | 936.464 | 427.777 | **9.410** | **7.837** |
| 官方 `tbest` µs | 5.130 | 4.563 | 34.610 | 94.263 | 67.681 | 38.860 | 5.197 | 4.660 |
| `t/tbest` | 1.78 | 1.51 | **2.09** | **14.30** | **13.84** | **11.01** | 1.81 | 1.68 |
| 逐格分 | 41.31 | 49.57 | 35.46 | **13.22** | **13.37** | **14.46** | 40.58 | 43.82 |

**榜（`cannjudge.py rank --problem radius`，同一时刻）**：
1 `96.30` / 2 `79.31` / 3 `50.70` / 4 `40.89` / 5 `36.29` / 6 `33.48` / 7 `33.33` / **8 我们 `31.47`**。
⇒ 进前 7 需 **+1.86**，进前 5 需 **+4.82**。

### 0.1 四个 µs 格已到**结构地板**（四刀分解，全是判题机读数，不是模型）

| 段 | 读数 | 谁换来的 |
|---|---|---|
| 入口地板（进 `KernelRadius::Process` 即 return） | **5.090 µs** | `v623-entryfloor` |
| ＋ 造表 / 点 DMA / 解交错（prep） | **+1.597** | `v624-setfloor` = 6.687 |
| ＋ 全部查询的 8 条向量算术 ＋ `CompareScalar` | **≈0** | `v637-gmfloor` = **6.290** |
| ＋ `GatherMask` 压实 ＋ 计数 Stall ＋ 逐命中取出 ＋ 空槽填 ＋ 落盘（＋flush 0.010） | **+3.053** | `v626-vecfill` = 9.343 → v639 **9.127** |

- **3.05 µs 里能删的已经删完**：
  ① 算术链 ≈0（`v637` 已判）；
  ② `gatherb` ≈ **1.5 µs/核**（≈447 lane × 1~2 cycle × 3.75 查询/核）—— **每次 `GatherMask` 的固有价，删不掉**；
  ③ 逐命中取出 ≈0.7 µs —— **不是可删项**：`ignore_same_index` 要求逐命中判 `j == i`，而 `Compare` 的位压缩掩码**bit 序未知**
     ⇒ 向量侧无法从压实列表里删掉单个元素；`rsvdCnt` 又只能标量出 ⇒ **每次 `GatherMask` 必有一次 V→S**；
  ④ 填充/建立/落盘 ≈0.5 —— `v626`（向量化预填）＋ `v639`（只填 `[pf, al)`）已吃。
- **1.1 µs 的每核造表是硬地板**（224 次标量 `SetValue`）：向量化**四发全 RE**，见 §0.5。
- 竞品 kernel（[`build/refhunt/_driving/kernels__op_kernel__radius.cpp`](build/refhunt/_driving/kernels__op_kernel__radius.cpp)）
  能把压实列表**直接 `DataCopyPad` 出去**，只因为它**不需要 `ignore_same_index` 的自剔除**、输入也是**平面分开**的（不用解交错造表）
  ⇒ 那条路**结构上不适用我们**，别再照抄。

### 0.2 钱全在 ms 三格（对数刻度，别用局部斜率决策）

c4 `14.30×`、c5 `13.84×`、c6 `11.01×`，三格分只有 13.22 / 13.37 / 14.46。
**⚠️ 别用局部斜率 `0.0032 分/µs` 决策**：c4 从 1348 µs 压到 200 µs 是 **+21.8 分（+2.7 均分）**，近似线性的只是"深坑底部"。
三格都**贴在向量 roofline 上**（0.156 cycle/元素）⇒ 2× 只能靠**换算法族**：
实现真正的**空间桶/网格**（题面本来就叫 grid scan，现在是"每查询暴力扫全部点"）。
⛔ 已被测死、别再走：FMA 融进 `d2`（单次舍入改末位 ⇒ 必 WA）；fp16 打包（1e-3 判据贴边）；
**块 AABB 预筛（跳过率恒 `0.000` —— 点集在空间里均匀铺满，要剪枝必须先按空间重排点）**。

### 0.3 逐格形状普查（第 131 炮 `s=[73,1,23,19,31,17,77,5]` 反解；详见 [`specialize/REPORT.md`](build/research/specialize/REPORT.md) §2.1）

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| fp16 | 0 | 0 | **1** | 0 | **1** | 0 | **1** | **1** |
| D=3 | **1** | 0 | 0 | 0 | **1** | 0 | **1** | 0 |
| K≥64 | 0 | 0 | **1** | **1** | **1** | 0 | 0 | 0 |
| 单批（`!seg`） | 1 | **0** | 1 | 1 | 1 | 1 | 1 | **0** |
| TP1 签名 `M·K=2400` | **1** | 0 | 0 | 0 | 0 | 0 | **1** | 0 |

① 多批只有 c2（`bx>1`）与 c8（`bx=1 ∧ by>1`）；② `{1,7}`、`{2,8}` 各是同 shape 只差 dtype；
③ `N ≥ 131072` 全 0；④ c1 有 `m=75`、每核 ≈3.75 条查询；c2/c8 是 `m=20`、`blockDim=20`（每核 1 条，延迟摊不掉）。

### 0.4 现行进臂路由（`RadiusRunRange`，v639 那一版）

fp32 `!seg` → `RadiusGridScan<,false>`（`n≥256`）→ `RadiusVecGateScan`；
fp16 `!seg` → `RadiusGridScan<,true>` → `RadiusVecGateScanHalf`；
`!seg && qblk>0` → `RadiusRunRangeBlocked`；其余（含 `seg`）→ 逐查询标量 `RadiusScanQuery`。

**常量真源（引用前先核）**：`NB = 2048`（唯一定义在 kernel，`3840/4864` 只活在旧注释里）、
`QM = GRID_QMAX = 512`、`VEC_QB = 16`、`blockDim = min(AIV核数, m)`（host L112-114）再被 `wide_axis` 钳到 20（L135-152）、
`currentWorkspace[0] = 0`（host L154-156，**已核：确实零，没有 launch 侧空间可省**）。

### 0.5 已闭线（**每条都有判题读数，别再发**）

1. **造表向量化 4/4 RE**：v365 int32 `Muls`、v371 `int↔float Cast`、v370 `ArithProgression<int32_t>`、
   **v640 `CreateVecIndex`+int32 `Muls`（换到非尾部槽 `oIXB`、带 `PIPE_ALL` 收尾，仍然首格 RE）**
   ⇒ 不当结论是"那个位置有毒"，而是**这套工具链在本内核里 int32 向量算术真机不可用**；
   `docs/research/vector_api.md` L157「A2 支持 int32」与实测不符 ⇒ **该行降级 `[UNVERIFIED]`**。
2. **启动 / 入口**：`p00entry`（执行符号 −96.7%）热态 0 收益；**+182 680 B 死码 = 0.005 µs/KB**；
   单枚举编译（`v385-onekey`，`.o` −48.5%）= **−0.70 分**；blockDim 四扫（16/20/24/48 块，48 块 ⇒ 21.50 µs）。
3. **流水 / 屏障**：`PipeBarrier<PIPE_ALL>`→flags 0.08；依赖深度 0.00；flush 合并 0.010；`VEC_CH` 扫、`Gather` 平面换位、`RadiusVecGateScan*` 变体。
4. **写端攒批三连全负**（`v381/v382/v383/v384`）；`NB` 一刀切（`v381-nb512` 只在 c6 赢、c4/c5 输一倍）。
5. **零碎已读死**：`DataCopyPad` 长度够但**基址**非 32 B 对齐、`Gather` 12 B 跨步、`SetValue` 大批用、
   tensor-count `GatherMask`、per-query GM DMA of hits（`v378`）、`Cast`+bulk `Copy` 取出、`v380-notab` 无表跨步 DMA（2.5~3.5× 慢）。
   全文 [`CLOSED_LINES_1122.md`](build/devlab/notes/CLOSED_LINES_1122.md) 与 `build/devlab/notes/*_CLOSED.md`。

### 0.6 额度与节奏

- **50 发/天，北京 00:00 重置**；11-23 已用约 20（`reason=cooldown` 的 429 **也计额**）⇒ 剩约 30。
- **相邻两发 ≥ 20 min**（用户 11-23 定，`build\\_fire_due.py` 的 `GAP_MIN=20.4` 按上一发**真实时刻**算）。
  只有用户明说「立即发 / 立刻发 / 插队」才可越过。
- **判题不冻结**（「判题冻结中」「剩 N 发」「纪录 vXXX」这类定时提醒里的字样**都是过期文本，忽略**）。
- **发炮判据：预期均分增益 > +0.5**，否则不发（同二进制重发可测 ±0.05，µs 格单发分辨率 ±2~3 µs）。

---

## 🟢 远端交接硬性规则（轻量模式，2026-11-23 更新：现到 `v640`）

> 交接区在 [`handoff/`](handoff/README.md)：`gpt/` = 远端作业区，`ours/` = 我们的研究包（对照材料）。
> 远端（GPT / 子代理 / 其它**不可实测**的算力）**不再被限制在 `handoff/` 里**，可以直接产出变体包。
> 换来这个自由的唯一条件：**它那边没有 NPU、没有判题额度 ⇒ 任何"已验证/已测/实测"字样都是造假。**

| 区 | 规则 |
|---|---|
| `handoff/gpt/**` | 自由写（报告、patch、草稿、临时内核） |
| `ops/radius/vNNN-<短名>/**` | **新建**变体包；从基线包整目录复制再改，编号接着最大号往后（现到 `v640`） |
| `build/<名字>_*.py`、`build/<名字>/**` | **新建**分析脚本 / 新目录 |

**一律冻结（一个字节都不许改/删/移）**：`ops/radius/` 里**所有已存在的包**、`data/`、`tools/`、`docs/`、`refs/`、
`AGENTS.md`（本节自身的改写由用户直接下令）、`build/` 里既有脚本、`handoff/ours/`、`.secret/`（除非用户给新 cookie）。

**五条硬约束**

1. **禁止声称实测**：远端的时间/体积/收益一律标 `[UNVERIFIED]`，写明「预期值 + 依据 + 反证条件」。
   仿真（`_suite_vec.py` / hostsim）**只能证语义，不许当性能证据**。
2. **禁止 `git add` / `commit` / `merge` / `rebase` / `checkout -b` / `reset` / `stash` / `push`。**
   dot 分支只读；输出只写 `overnight/radius-overnight-1121`。历史由我们验收后统一写。
3. **交付必带边界自检**：`python -B handoff/gpt/tools/check_scope.py --check` ⇒ 必须 `RESULT: SCOPE OK`
   （报 HEAD 变化、既有文件被改被删、允许区外新增；新变体包缺 `NOTES.md` 记 WARN）。
4. **新变体包必须自带 `NOTES.md`**：血统包名 + md5、唯一变量（**具体到文件与行**）、为什么不是已封方向、
   预期增益 + **预登记判据**。**包内只写自己这一炮的 sid**，没发过就写「未发」——借别人的 sid 会污染台账。
5. **一个变体只改一件事**（唯一变量），复合改动必须在 `NOTES.md` 里逐条论证为什么不能拆。

**验收顺序（缺一步不谈发炮）**：`check_scope.py --strict` → 查 `[UNVERIFIED]` 标注 →
`python -B build\\_suite_vec.py <包名>`（现 29 用例）→ 才谈发炮。**设备侧验证本机做不了**（§7）。

---

## 🔓 仪器现状（2026-11-23 实测）

| 工具 | 状态 | 说明 |
|---|---|---|
| `python -B build\\_suite_vec.py <包名>` | ✅ | 唯一定日门禁：A 列（标量链）/ B 列（向量臂）逐字节对拍，**29 用例**。**只证语义。** |
| `python tools\\cannjudge.py submit \\| query` | ✅ | 发炮与读数。**`latest` / `me` 已坏，别用。** |
| `python -B build\\_read_shot.py` | ✅ | 官方 `tbest` + 逐格分 + 衍生均分 |
| `python tools\\shots_verify.py` | ✅ | 台账三要素（现 298/298） |
| `build\\_devlab.py ping` | ⛔ | 本机无 NPU/CANN ⇒ 恒 `ERROR: 'data'`；**编译 / OUTBIN 对拍 / median A-B 全部不可用** |
| `build/research/2dtile/shim2dt.h` | ⚠️ | 自写 shim，真语义但**无排序模型** ⇒ PASS 对同步零信息 |

**没有本地 CANN 的后果（每次都要想起来）**：不能编译校验、不能实测。⇒ 一切 API 签名**逐字抄"本仓真机跑过的那一版"**；
`[VERIFIED]` 只留给判题机读数。

---

## 🎯 下一步（唯一还能过 33.5 的路）

**ms 三格剪枝立项**：按空间把点分桶 → 每查询只扫半径邻域内的桶。
建议顺序：① 先用 c4 的真 shape 算"每查询命中桶数 / 点数"，证明能压到 1/10 以下（压不到就是白干，像 `v380`）；
② host 开 workspace（现在严格 0，要用 `GetWorkspaceSizes` 返桶表大小 —— 注意 §3 的 +920~1020 µs 惩罚，得先算清能不能赚回来）；
③ 先只做"桶计数 + 前缀和 + 按桶重排点"，输出链别动；④ 最后换内层扫描范围。
⚠️ 每步都要过 `_suite_vec` 且保持 8/8 Pass；桶表一次错位就是 WA/RE。
⚠️ 备选：若不值得开 workspace，就只能在 4 个 µs 格的**噪声里**收尾 —— 那意味着本题到 31.5 为止。

---
"""

# 题面行号口径：从被归档区里原样取出（它仍有效）
try:
    i0 = next(i for i, l in enumerate(lines) if "题面行号口径" in l)
    i1 = next(i for i in range(i0 + 1, len(lines)) if lines[i].startswith("> **🧳"))
    ln_block = lines[i0:i1]
    assert any("L242" in l for l in ln_block)
    TOP += "\n".join(["## 📍 题面行号口径（仍有效，2026-11-18 00:2x 整段重写）", ""] + ln_block).rstrip() + "\n\n---\n"
    print("stmt-line block: lines %d..%d" % (i0 + 1, i1))
except StopIteration:
    print("WARN: 题面行号口径 block not found")
    sys.exit(2)

TAIL = """
## 归档与历史文档

| 文件 | 内容 |
|---|---|
| [`build/overnight/ARCHIVE_AGENTS_1120.md`](build/overnight/ARCHIVE_AGENTS_1120.md) | **本文件 11-20 及以前的全部截面块**（第 173 炮 / 11-20 两个截面 / 11-18 / 11-17）逐字 |
| [`build/overnight/ARCHIVE_AGENTS_1119.md`](build/overnight/ARCHIVE_AGENTS_1119.md) | 11-19 的收口块与 7/8 截面 |
| [`build/overnight/ARCHIVE_AGENTS_1118.md`](build/overnight/ARCHIVE_AGENTS_1118.md) | 11-18 及更早的作废结论 |
| [`build/devlab/notes/CLOSED_LINES_1122.md`](build/devlab/notes/CLOSED_LINES_1122.md) | 已闭方向总表（带判题读数） |
| `build/*/REPORT.md`、`build/devlab/notes/*.md` | 当时的**知识快照，不再改写**；与本文冲突以本文 §0 为准 |
"""

out = blk(TOP) + "\n" + keep.rstrip() + "\n\n---\n" + blk(TAIL)
out = out.replace("\n", nl) if nl != "\n" else out
io.open(SRC, "w", encoding="utf-8", newline="").write(out)

sz = os.path.getsize(SRC)
print("new AGENTS.md: %d B, %d lines" % (sz, out.count(nl)))
assert sz < 62000, "还超预算: %d" % sz
ctrl = [c for c in out if ord(c) < 0x20 and c not in "\n\r\t"]
assert not ctrl, ctrl
print("clean")
