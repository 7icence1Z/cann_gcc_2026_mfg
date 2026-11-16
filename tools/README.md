# tools/

自研工具，只依赖 Python 标准库（`urllib` + `json`），不需要装任何东西。

| 工具 | 打哪个源 | 产出 | 干什么 |
|---|---|---|---|
| `fetch_contest.py` | `cannjudge.cn` 公开 API | `data/contest.json`、`data/prob_*.json`、`data/rank_*.json` | 拉赛制/题面/榜单，印 16 题画像，**现场核验计分公式** |
| `fetch_tbest_hist.py` | `cann.aw4w.com` 观测站 | `data/hist/official_tbest.json` | 拉**官方 tbest 的时间序列**与每队逐用例耗时，印 gap / 合并前沿 / 活跃度 / 稳定性四张表 |
| `pack_gate.py` | 本地文件 | 终端报告 | **提交前门禁**：上传集/include 可解析/390 KB/workspace=0/敏感串/禁用设施/LF/算子名，7 项 |
| `pack_gate_selftest.py` | 本地（合成假包） | `build/gate_selftest/` | 门禁自己的自测：13 个假包断言 77 条，证明门禁该报错时真的报错 |

---

## fetch_contest.py —— 赛制、题面、榜单

```bash
python tools/fetch_contest.py                # 联网：拉 16 题 + 全榜，覆盖 data/，再出两张报表
python tools/fetch_contest.py --report-only  # 不联网，只用手上的 JSON 出报表
python tools/fetch_contest.py --contest gcc_2026_mfg --out data
```

**落盘：**

| 文件 | 内容 |
|---|---|
| `data/contest.json` | 赛事元信息（赛期、报名、`ranking_mode`、`problems` 列表） |
| `data/prob_<id>.json` | 单题完整对象；**题面正文在 `desc` 字段**（Markdown） |
| `data/rank_<id>.json` | 该题榜单，**已合并全部分页**：`rows[].result[]` 有逐用例 `time`/`precision_ratio`/`testcase_status`；`testcases[].tbest` 是逐用例历史最快 |
| `data/problems_of_contest.json` | 16 题简表（含每题 8 个 tbest、`ranking_submission_mode`、`iterations`） |

**印：**

1. **16 题画像**：队数 / Pass 数 / 榜首 / 第2 / 第3 / 第3-4 分差 / ≥80 人数 / ≥60 人数 / 榜首离 tbest 最坏倍数。
2. **计分公式核验**：用每队逐用例时间代入 `100/(1+ln(t/tbest)/ln1.5)` 算平均，与平台 `score` 对账。

**已知限制：** 判题**不公开用例 shape**（`testcases` 里只有 id 和 tbest），任何 roofline 反推只能是量级假设。
中文输出在 Windows 控制台会乱码：先 `chcp 65001`，或重定向到文件用编辑器看。

---

## fetch_tbest_hist.py —— 官方 tbest 真值与历史

```bash
python tools/fetch_tbest_hist.py                 # 每题抓最近 10 页快照（约 5 分钟）
python tools/fetch_tbest_hist.py --pages 24      # 抓深一点，24h 对比才有数
python tools/fetch_tbest_hist.py --report-only   # 不联网，用已存的 JSON 出表
```

**为什么需要第二个源：** 平台 API 只给"当下这一帧"，而 `tbest` 是跑步机。
观测站每 2 分钟采一次样、把每次榜单状态存成 snapshot（含 `testcases[].tbest` 与 `rows[].times`），
于是能回答平台 API 答不了的四个问题：

| 表 | 回答什么 | 怎么用来定题 |
|---|---|---|
| ① 真值 gap | 榜首每格离 tbest 多远（≥1.15 才算洞） | **洞落在 µs 还是 ms** 决定要不要碰 |
| ② 合并前沿 | 把全榜每格最快拼起来能得多少分 | 拼装也上不去 ⇒ 墙是真的，别碰 |
| ③ 活跃度 | 窗口内单用例最快被刷新几次 | 高 = 强队正在猛攻，窗口在关 |
| ④ 稳定性 | 同一组耗时换更早的 tbest 重算 | 跌幅大 = 这题被别人推着走 |

⚠️ **窗口是动态的**：③④ 的对比窗口 = `min(24h, 手上历史实际覆盖)`，默认 10 页只覆盖几小时，
报表第一行会打印实际覆盖多久。要看真正的 24h/48h，用 `--pages 24`/`--pages 48`（耗时线性增加）。

⚠️ 该站是**第三方**，随时可能停；`data/hist/` 里因此保留了 2026-11-16 的静态快照作为兜底。

---

## pack_gate.py —— 提交前门禁（pack 前必跑）

```bash
python tools/pack_gate.py ops/radius/v07          # 检查一个变体目录
python tools/pack_gate.py ops/radius/v01 ops/radius/v07
python tools/pack_gate.py --all                   # 扫 ops/*/v*
python tools/pack_gate.py --all --strict-warn     # WARN 也当 FAIL（CI 模式）
python tools/pack_gate.py ops/radius/v07 --quiet-ok   # 只打 WARN/FAIL 行
```

**只读**：不改任何被检查的文件（自测里用 sha1+mtime 逐个断言过）。
退出码 `0` = PASS，`1` = 有 FAIL 行。

### 上传集不是「4 个文件」，是 8 个（有两次独立证据）

判题 API 提交对象的 `files` 字段 + `ops/<算子>/template/_template.json` 的 `files[].path / editable`
给出同一份清单：

| 路径 | editable | 角色 |
|---|---|---|
| `CMakeLists.txt` / `op_host/CMakeLists.txt` / `op_kernel/CMakeLists.txt` / `README.md` | `False` | 平台固定件 |
| `op_host/<算子>.cpp` / `op_kernel/<算子>.cpp` / `op_kernel/<算子>_tiling.h` / `op_kernel/tiling_key_<算子>.h` | `True` | 你写的，会被编译 |

⇒ `NOTES.md` 之类的本地文档**不在**上传集里，忽略即可；
而两份 CMakeLists 用 `file(GLOB ./*.cpp)` 扫目录 ⇒ **多出来的 .cpp 只要没被上传就不参与编译**，
所以真正的致命项不是「多一个 .cpp」，而是**上传的 4 个源文件里的 `#include "x"` 解析到了不被上传的本地文件**
（自造头文件）——那才是线上 `No such file or directory` 的成因。A1i 就是查这个。

### 7 项检查

| # | 检查 | FAIL 判据 |
|---|---|---|
| A1 | 上传集 | 4 个逻辑文件缺任何一个（多出来的只 WARN） |
| A1i | include 可解析 | `#include "x"` 解析到包内**不在 8 文件上传集**里的文件，或既不在包里也不是已知 CANN/系统头（`--allow-header` 可补白名单） |
| A2 | 编译面字节 | 4 个上传文件合计 **≥ 390 KB**（上届 404 KB 编译超时 ⇒ 全 8 格 0） |
| A3 | workspace = 0 | `op_host/*.cpp` 里找不到 `GetWorkspaceSizes(...)`，或找不到 `[0] = 0` / 被赋非 0 |
| A4 | 敏感串 | `eyJ1c` / `cannjudge_auth=` / `gho_` / `PRIVATE KEY` / cookie 键值串 / `auth.txt` 之类的文件名 |
| A5 | 禁用设施 | 上传文件里出现 `PRINTF` / `getenv` / `printf(` / `std::cout`（注释里出现只 WARN） |
| A6 | 行尾 | 上传文件里有 CRLF 或裸 CR（远端 `bash: $'\r'`） |
| A7 | 算子名一致 | **仅 WARN**：`op_host` 的 `OP_ADD(X)` 与文件名前缀 / `XxxTilingData` / `ASCENDC_TPL_*_DECL` 对不上 |

A4 只扫被提交目录，**不扫 `tools/`**（`tools/cannjudge.py` 里出现 header 名字是正常的）。

### 自测

```bash
python tools/pack_gate_selftest.py        # 13 个假包 / 77 条断言，打印每项的期望与实际
python tools/pack_gate_selftest.py -v     # 连门禁原始输出一起打
```

假包留在 `build/gate_selftest/<case>/`，可当场手工复查。

**建议在每次上传前固定跑：**

```bash
python tools/pack_gate.py ops/radius/v07 && python tools/pack_gate_selftest.py
```

---

## legacy-eigh/ —— 上一届的自建工具（留着当模板，别直接跑）

见 [`legacy-eigh/NOTE.md`](legacy-eigh/NOTE.md)。里面的路径与常量都是上一届（eigh 算子）专用的，
**直接用会给出错误结论**；要改成本届的 shape/UB 预算之后再跑。
