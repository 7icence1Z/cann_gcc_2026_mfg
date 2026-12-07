# ARCHIVE_AGENTS_20261126 —— 2026-11-26 从 `AGENTS.md` 搬出的原文

> **为什么搬**：`AGENTS.md` 冲到 65 452 B ⇒ 工作区注入侧**静默截断**（实测截到 65 244 B），
> 尾部 §9 速查红线和「归档与历史文档」表随时会消失。按 lead 2026-11-26 指令：**搬，不删**，
> 把已被 §0 / §4 / §9 覆盖的段落整段移到这里，`AGENTS.md` 原地只留一行指针。
> **本节全部逐字照搬**（除标题层级），未改一字；引用请回 `AGENTS.md` §0 的口径。

---

## §1 开工顺序（原文，搬出时已进入选型结束期）

1. 本文件（纪律）→ 2. `docs/00`（选题依据）→ 3. `ops/<题目>/CONTRACT.md`（契约卡）→ 4. 题面原文 `data/statements.md`
→ 5. 需要写代码时：`refs/ascendc-example-celu/`（一个规范的自定义算子全套实现）→ 6. 想抄手法时：`docs/01`（上届前三名 24 条手法）。

遇到"这坑我好像见过"的判断，先查 `refs/eigh-project/AGENTS-旧项目交接全文.md` 里有没有登记过。

---

## §3 提交面硬规则（原文表格）

| 规则 | 内容 | 代价 |
|---|---|---|
| **只上传 4 个文件** | `op_kernel/*_tiling.h`(1)、`op_kernel/tiling_key_*.h`(1)、`op_host/*.cpp`(1)、`op_kernel/*.cpp`(1) | **任何自造头文件都不会被上传 ⇒ 编译期 `No such file or directory`**。上届为此专门写了一个 include 检查器 |
| **`workspace_bytes` 必须严格 = 0** | Host tiling 里 `context->GetWorkspaceSizes(1)[0] = 0` | 线上框架把 workspace 的 `aclrtMalloc` 计入算子耗时，实测 **+920~1020 µs 惩罚**；小用例直接归零 |
| **编译时间悬崖** | 上届观测：源码 404 KB ⇒ 编译超时；390 KB ⇒ 正常（限时 600 s） | 超了就是**全 8 格编译超时**。改包先看字节数再看逻辑 |
| **算子名必须与平台模板一致** | 上届是 `linalg_eigh`，本届是 **`radius`**（文件名、tiling 结构体名、`ASCENDC_TPL_*` key 全同） | 名字对不上 ⇒ 判题框架调不到 aclnn 接口。**开工第一件事：从平台取 `custom_template` 核对名字** |
| **不要碰的运行时设施** | `PRINTF`、`getenv`、任何读环境变量的东西 | 队规禁用 / 线上不可读 |

---

## §7 工具与环境表（原文）

| 工具 | 状态 | 用途 |
|---|---|---|
| `python -B build\_suite_vec.py <包名>` | ✅ 常设门禁 | 同一份内核编两列（A 不定义 `RADIUS_HAVE_VEC`＝逐查询标量链、B 定义＝向量臂）**逐字节对拍**；29 个用例覆盖 n=256…16385 × D=2/3 × fp32/fp16 × k=4…128 × `r=0`/稀疏/稠密/顶满K × `ign` 开/关 × 多批/打包。**只证语义**，不证 API 名、不证 UB 对齐、不证性能 |
| `python tools\cannjudge.py submit --problem radius --dir ops\radius\<包>` | ✅ | 发炮，输出 `sid=`。**`latest` / `me` 两个子命令已坏（404 / 400），只有 `submit` / `query` 可用** |
| `python -B build\_read_compile_msg.py <sid> [--grep "error:"]` | ✅ | 🟢 **读判题机的编译日志**（2026-11-25 新增，`v980` 编译失败才打通）。日志在 `GET /api/submissions/<sid>` 的 **`result[i].msg`**（实测 16 396 B 完整编译器输出），而 **`cannjudge.py query` 把该字段整个丢掉** ⇒ 曾因此误判"平台不给日志"。`tools/` 是冻结区，故另建脚本，不原地改 `cannjudge.py` |
| `python tools\cannjudge.py query --sid <sid>` | ✅ | 逐格 µs / status / precision |
| `python -B build\_read_shot.py` | ✅ | 按官方 `tbest` 算逐格分 + 衍生均分（**每次报账都跑它，别手算**） |
| `python tools\shots_verify.py` | ✅ | 台账三要素对账（现 `316 / 316`） |
| `build\_fire_due.py` | ⚠️ | 发炮间隔门（`GAP_MIN=20.4`，读 `build/shotlog.tsv` 末行时刻）。**到期判断曾失准 ⇒ 发炮一律直接 `submit`，再手写台账行** |
| `build\_devlab.py ping` | ⛔ 不可用 | 本机**没有 NPU 也没有 CANN**（`C:\Program Files\Huawei` 空、`ASCEND_HOME_PATH` 未设）⇒ 恒 `ERROR: 'data'`。设备侧验证（编译/OUTBIN 对拍/median A-B）**全部做不了** |
| `build/research/2dtile/shim2dt.h` | ⚠️ 自写 shim | `Gather / GatherMask / CompareScalar / Cast / Muls / Duplicate / DataCopyPad` 都是真语义实现，但**没有排序模型** ⇒ 门禁 PASS 对同步/流水零信息 |
| `refs/ascendc-example-celu/` | ✅ | 一个规范算子全套：`op_host` 三段式（def / infershape / tiling）+ `op_kernel` + UT + aclnn 例程 |

---

## §10 上届 28 条纪律在哪（原文）

`refs/eigh-project/AGENTS-旧项目交接全文.md` §10。里面有一半是 eigh 特征值数学专属（可以跳过），
但 §3 三条硬规则、§4 工具链、§10 纪律全表都值得通读一遍——**每一条都对应一次真机失败或一整夜白干**。

---

## 搬动记录

| 时间 | 从 | 到 | 字节 |
|---|---|---|---|
| 2026-11-26 03:0x | `AGENTS.md` §1 / §3 / §7 表 / §10 | 本文件 | 见 `build/cb01/docsync/NOTES.md` §5.5 |
| 2026-11-26 03:3x | `AGENTS.md` §2.1 全段（含三张读数表） | 本文件 §2.1 | 同上 |
| 2026-11-26 03:4x | `AGENTS.md` 「仪器现状」表 / 「下一步」五步 | 本文件末两节 | 同上 |

⇒ 以后要引用这些细节，**引用本文件**；`AGENTS.md` 只留指针，不再承担这些字节。

---

## §2.1 选题判据（原文全文，含三张读数表）

**不要用"榜单空不空"选题，要用"洞落在哪一档量级"选题。**

> **① 洞必须存在**（榜首耗时 ÷ tbest ≥ 1.15）；
> **② 洞必须落在我们证明过能做的那一档量级上**。

第②条的依据是上届实测能力边界：**小 shape 距世界最快 1.3–1.6×（能做到）；大 shape 差 17–49×（做不到）**。

> 🔴 **2026-11-19 23:55 用户纠偏后，上面这条"只碰 µs 级、不碰 ms 级"的推论已被推翻，不要再照它排期。**
> 「做不到」是**上届的能力缺口**，不是**选题的边界** —— eigh 就是死在大 n 上（见 §5 第 8 条）。
> 正确用法：§2.1 只回答"**这道题的洞在哪一档**"（这是描述题目的），**不回答"我们该打哪一格"**（那是 §5 第 8 条禁止的排序）。
> ⇒ 大 shape 的 ms 级洞要**当成能力项目单独立项**（缺的是算法族/向量化），不是"别碰"。

三条必须一起看的读数（`tools/fetch_tbest_hist.py`；⚠️ 选型期工具，现状只用 `build\_read_shot.py` + `rank`）：

| 读数 | 它否掉什么 |
|---|---|
| **洞的量级** | 否掉"榜单最空但我们吃不下"的题（如 07 SegmentMinCsr：一半的洞在 1.5 ms 上） |
| **合并前沿** | 全榜拼装都上不去的题 ⇒ 墙是真的，别碰 |
| **活跃度** | 24h 内被人反复刷的题 ⇒ 窗口正在关闭，入场即追赶 |

并记住：**"榜单最空" ≠ "我们能吃"，洞的位置才等于。**

---

## 仪器现状表（原文，搬出）

### §仪器现状

| 工具 | 状态 | 说明 |
|---|---|---|
| `python -B build\_suite_vec.py <包名>` | ✅ | 唯一定日门禁：A 列（标量链）/ B 列（向量臂）逐字节对拍，**29 用例**。**只证语义。** |
| `python tools\cannjudge.py submit \| query` | ✅ | 发炮与读数。**`latest` / `me` 已坏，别用。** |
| `python -B build\_read_compile_msg.py <sid>` | ✅ | 🟢 **判题机编译日志**（2026-11-25 打通）。**`query` 不打印 `result[i].msg` ⇒ 编译失败时 `query` 只说"Compile Error"，别据此说平台不给日志。** |
| `python -B build\_read_shot.py` | ✅ | 官方 `tbest` + 逐格分 + 衍生均分 |
| `python tools\shots_verify.py` | ✅ | 台账三要素（现 316/316） |
| `build\_devlab.py ping` | ⛔ | 本机无 NPU/CANN ⇒ 恒 `ERROR: 'data'`；**编译 / OUTBIN 对拍 / median A-B 全部不可用** |
| `build/research/2dtile/shim2dt.h` | ⚠️ | 自写 shim，真语义但**无排序模型** ⇒ PASS 对同步零信息 |

**没有本地 CANN 的后果（每次都要想起来）**：不能编译校验、不能实测。⇒ 一切 API 签名**逐字抄"本仓真机跑过的那一版"**；
`[VERIFIED]` 只留给判题机读数。

---

## 下一步五步（原文，搬出；已被 2026-11-25「当前战线」覆盖）

### §下一步

审计给出的复核顺序（**不提交平台**，先在本机把能证的证掉）：

1. **复测 `v534` 的 `n` 分箱**（同一份输入、跑时间轮），确认 c4/c5/c6 的 `n` 区间在当前内核与当前判题数据上可重复。
   不复测就不许拿 `64–96 KB` / `228–256 KB` 做设计输入。
2. **联合约束**：用 `v438` 的扫描块数/命中数 × `v534` 的 `n` 区间，检查 c4/c5/c6 的候选密度是否自洽。
3. **写 query-tile 向量探针**（只改查询内层，保留现在的 x tile 外层，**先不叠空间索引**）：
   一个 query tile 对同一 x block 同时算多个 y，逐查询计数器维护 first-K，最后按查询写槽。
   必过逐字节对拍：fp32 / fp16 / D=2 / D=3 / `r=0` / 全命中 / 全不中 / `ignore_same_index` 开与关。
4. **三种内层对比**：现状逐查询标量 × query-tile 向量化 × 查询侧 CSR + 向量化候选。
   只有第 2/3 种在**与判题形状一致的 fixture** 上形成**量级**收益，才动判题额度。
5. Cube 只在 1–4 都解释不了 c4/c5/c6 时，才做 **FixPipe 有效带宽探针**（先测后写）。

**判据没变**：预期均分增益 > +0.5 才发；每步都要过 `_suite_vec`（29 用例）且保持 8/8 Pass。
**⚠️ 2026-11-25 撤销旧提醒**：原文写的「四个 µs 格已在结构地板、剩余空间在噪声里、单发读不出，别再指望」
**是错的，已作废**——那个"地板"只在 c1 上量过（§0.1 顶部），而且读数重复性实测 c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05 µs。
**四个 µs 格仍然是我们最落后的地方**（1.6~1.8×，而 ms 格 3~7×），用户明确要求**大格小格一律平等对待**，
所以**小格必须继续派活**：现在的门槛是按"每查询一次 V→S"这个结构算出来的（1240 cycle vs 对手 44 cycle），
**那是实现方式的价格，不是机器的价格**。
