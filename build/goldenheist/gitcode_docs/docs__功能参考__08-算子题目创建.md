# 算子题目创建

本文档介绍如何在 CANNJudge 平台上创建算子题目，包括配置参数、编写 JSON 定义文件、编写 Python 参考实现、编写 Markdown 说明文档、上传至平台的完整流程，以及各模板生成的文件详解和完整示例。

> **适用人群**：需要在平台上出题的管理员（练习平台管理员、小组管理员、赛事管理员）。

---

## 一、概述

在 CANNJudge 平台上创建算子题目，完整流程如下（缺任何一步都无法成功建题）：

| 步骤 | 操作位置 | 做什么 | 说明 |
|------|---------|--------|------|
| 1 | 赛事/题单详情 → **题目管理** → **创建题目** | 填写网站信息（标题、链接、描述等） | 打开右侧"创建题目"表单 |
| 2 | 同上表单 | 选择**算子工程类型**与**评测配置**（CANN 版本、SOC、迭代次数、baseline、计分方式等） | 见 1.1 的 B 部分 |
| 3 | 同上表单 | 上传**附件**（普通算子 `.py` + `.json`；HCCL 为 `.json` + 模板 `.zip`） | 见 1.1 的 C 部分 |
| 4 | 点击**确定** | 平台把题目下发到评测机建工程、跑基线 | 评测机由平台按 CANN 版本自动绑定；失败会返回具体原因 |
| 5 | 结果回写 | 建题成功，题目出现在题目列表 | 失败按提示修正文件或配置后重试 |

> 前置条件：当前账号需是**练习平台管理员 / 小组管理员 / 赛事管理员**（对目标赛事有管理权限）；评测机由平台按所选 CANN 版本自动绑定（若提示无可用评测机，请联系练习平台管理员）。

### 1.1 配置项说明

创建题目时要填的字段分三类：**A. 网站基本信息**、**B. 评测配置**、**C. 附件**。逐字段说明如下。

#### A. 网站基本信息（只管展示与编排，影响能否找到/展示题目）

| 表单标签 | 字段名 | 含义 | 必填 | 取值 / 默认 | 怎么配置与注意 |
|---------|--------|------|------|-----------|----------------|
| 题目标题 | `title` | 题目的显示名称，出现在列表/详情/榜单 | 是 | 任意文本 | 建议写清算子名与考察点，如"Add 逐元素加法" |
| 题目链接 | `name` | 题目的 URL 路径标识 | 是 | 小写英文/数字/`_`/`-`，首字符须字母或数字，≤32 位；不能是系统保留字（`problems`/`ranking`/`status`/`scoring-rules`） | 同一赛事内唯一；创建后可改但会改变分享链接，建议不要再改 |
| 题目描述 | `desc` | 题面说明，支持 Markdown（含数学公式） | 是 | Markdown 文本 | 通常即"算子说明文档"内容（见第四节），建议包含功能、输入输出规格、示例、要求。数学公式用 LaTeX 行内 `$...$` 或块级 `$$...$$` 书写 |
| 难度 | `difficulty` | 题目难度等级，用于展示与"难度加权"计分 | 否（默认 1） | 1–5 整数，默认 1 | 与赛事"计分规则=难度加权"配合时直接影响得分 |
| 题目标签 | `tags` | 分类/检索标签 | 否 | 逗号分隔，如 `基础,向量` | 仅用于筛选展示，不影响判题 |
| 启用题目时间 / 开始、结束时间 | `start_time` / `end_time` | 单独限定本题可用时间（不启用则跟随赛事时间） | 否（启用后必填） | 日期时间；两者须同时设置 | 仅非"进行中(题单)"赛事可设；须与同题其他版本时间不重叠 |

#### B. 评测配置（决定如何编译/运行/计分，创建后多数不可改）

| 表单标签 | 字段名 | 含义 | 必填 | 取值 / 默认 | 怎么配置与注意 |
|---------|--------|------|------|-----------|----------------|
| 算子工程类型 | `code_template` | 参赛者使用的代码工程模板 | 是 | `custom_template` / `gitcode_template_noopapi` / `gitcode_template_opapi` / `npu_kernel_dev` / `npu_kirin_op` / `hccl` | 决定交付给选手的工程结构与编译方式，详见 1.2 |
| CANN 版本 | `cann_version` | 编译运行的 CANN 版本 | 是 | `9.0.0` / `9.1.0`（麒麟为 `6.1.1.0`；`8.5.0` 仅历史存量题编辑时并入） | 须与模板匹配：`gitcode_template_opapi` 需 ≥9.0；`npu_kernel_dev` 仅 9.0/9.1；`hccl` 固定 9.1.0（API 直调若省略 `cann_version`，后端默认回退 `8.5.0`，请显式传 `9.0.0`/`9.1.0`） |
| SOC 版本 | `soc_version` | 目标芯片/平台版本 | 仅麒麟 | 默认 `kirin9030` | 仅 `npu_kirin_op` 出现 |
| DDK 版本（麒麟 CANN） | `cann_version`（承载） | 麒麟平台的 DDK 版本 | 仅麒麟 | 默认 `6.1.1.0` | 麒麟模板下 CANN 版本即 DDK 版本，由同一字段承载 |
| 循环次数 | `iterations` | 评测时重复运行算子取平均耗时 | 条件 | 1–20 整数，默认 5 | 仅 CANN ≥9.0 且非 HCCL/麒麟时出现；次数越多耗时越久、性能数据越稳 |
| 是否启用 baseline 时间 | `use_baseline` | 是否在排行榜展示基线耗时对比 | 否（默认否） | 是/否，默认否 | 否：不展示；是：需在 `npu_cases` 每个测试点填写 `baseline`(μs)，排行榜额外显示 Baseline 时间行。**注意：计分基准为 TBest（本赛事该题历史最快用时），`baseline` 仅用于展示对比，不改变计分公式**（见 1.1 末尾说明） |
| kernel_pattern | `kernel_pattern` | 核函数开发模式（仅 `npu_kernel_dev`） | 条件 | `vector` / `cube` / `fused` / `elementwise` / `minimal` / `matrix` | 决定核函数工程的骨架与调用方式 |
| mix_ratio | `mix_ratio` | 融合算子的 cube/vector 配比（仅 `npu_kernel_dev` 且 `kernel_pattern=fused`） | 条件 | `1,0` / `0,1` / `1,1` / `1,2` | 只有 fused 模式出现 |
| 排行榜代表提交 | `ranking_submission_mode` | 排行榜按"最新提交"还是"最优提交"取分 | 是 | `latest`（默认）/ `best` | **创建后不可修改**，创建时想清楚 |
| 排行榜计入前 N 个测试点 | `ranking_testcase_count` | 仅前 N 个测试点计入排行榜，其余为私有额外测试点（对选手隐藏、仅做完整性校验） | 否 | 非负整数；**留空=全部计入，0=全部不计入** | 按测试点 ID 升序取前 N；调整会触发历史成绩重算（见 2.9） |
| 计分方式 | `score_mode` | 单题内测试点得分方式 | 是 | `0` 按部分测试点（默认）/ `1` 按全部测试点 | 0：各测试点得分取平均（未通过记 0）；1：全部通过才按平均得分，否则 0 |
| 是否开启 CANNLab | `enable_cannlab` | 是否为本题开放 CANNLab 云上开发环境（beta） | 否 | 是/否，默认否 | 逐步按题目放开，非必开 |
| 运行环境（评测机） | — | 本题运行所在的评测机 | 自动 | 由平台按所选 CANN 版本自动绑定可用评测机 | 出题人无需（也不能）手动选择；如需特定环境请联系练习平台管理员 |

> **普通算子题创建后不可改的评测配置**：算子工程类型、CANN/SOC 版本、迭代次数、baseline、kernel_pattern、mix_ratio、排行榜代表提交（普通算子题编辑仅可改网站字段）。**HCCL / 麒麟题**在同时上传规定文件（HCCL 的 `.json`+`.zip`、麒麟的 `.py`+`.json`）时，可修改工程类型/CANN/SOC 版本。如需更换普通题的题目文件或测试点，请用「追加测试点」或「创建新版本」。

#### C. 附件

| 表单标签 | 字段名 | 含义 | 必填 | 格式 |
|---------|--------|------|------|------|
| 附件：题目程序 | `pyFile` | CPU 参考实现（生成 ground truth） | 普通算子必填 | `.py`；HCCL 不需要 |
| 附件：测试数据 | `jsonFile` | 算子定义与测试用例 | 必填 | `.json` |
| 附件：HCCL 模板工程 | `templateZip` | HCCL 模板工程包 | 仅 HCCL 必填 | `.zip`（与 `.json` 同时上传） |

> 题目"说明文档"不是单独上传文件，而是填在**题目描述**里（Markdown），会展示在详情页。

**配置约束：**

- `gitcode_template_opapi` 需要 CANN ≥ 9.0（当前可选版本 9.0.0 / 9.1.0 均满足）
- `gitcode_template_opapi` 以外的模板不支持 JSON 中定义 `op_api` 字段
- HCCL 模板的 CANN 版本固定为 `9.1.0`
- 理论题不支持排行榜测试点范围
- SOC 版本（默认 `kirin9030`）与 CANN 版本（麒麟模板中即 DDK 版本，默认 `6.1.1.0`）仅 `npu_kirin_op` 模板需要配置

**性能基线（baseline）说明：**

- **作用**：`baseline` 是一条"参考耗时"，用于在排行榜额外展示一行 **Baseline 时间**，方便直观对比选手算子相对参考实现的快慢。
- **计分与 baseline 的关系**：**计分公式的分母是 TBest（本赛事该题所有提交的历史最快用时，动态值），不是 baseline**；开启 baseline 只影响排行榜的展示对比，不改变计分。
- **`use_baseline = 否`（默认）**：不展示 Baseline 行。
- **`use_baseline = 是`**：需在 `npu_cases` 每个测试点填写 `baseline`（μs），排行榜会显示 Baseline 时间供对比。
- **怎么选**：需要有"参考实现耗时"作对比展示时选"是"并逐点填 `baseline`；否则保持"否"。

### 1.2 算子模板选择

| 模板名称 | 适用 CANN 版本 | 是否含 op_api | 特点 |
|----------|---------------|--------------|------|
| `custom_template` | 9.0 / 9.1 | 否 | 精简模板，手动编写 tiling.h / host.cpp / kernel.cpp |
| `gitcode_template_noopapi` | ≥ 9.0 | 否 | 完整工程模板，自动生成 op_host/op_kernel 全套代码 |
| `gitcode_template_opapi` | ≥ 9.0 | 是 | 完整工程模板，支持自定义 aclnn 接口（op_api），op_api_name 可与 op_name 不一致 |
| `npu_kernel_dev` | 9.0 / 9.1 | 否 | 算子核函数工程（beta），直接编写核函数，支持 kernel_pattern 和 mix_ratio |
| `npu_kirin_op` | — | 否 | 麒麟算子工程，支持 SOC 版本（Kirin 9030）与 CANN 版本（即 DDK 版本，6.1.1.0）配置 |
| `hccl` | 仅 9.1.0 | 否 | HCCL 集合通信算子模板，需上传模板工程 ZIP |

**选择建议：**

- **简单算子/快速验证**：选择 `custom_template`，文件少，上手快
- **匹配开源仓算子工程**：选择 `gitcode_template_noopapi`，自动生成完整工程，与 CANN 开源仓结构一致
- **需要自定义 aclnn 接口**：选择 `gitcode_template_opapi`，可在 JSON 中定义 `op_api` 字段自定义参数顺序
- **核函数开发**：选择 `npu_kernel_dev`，直接编写 `.asc` 核函数代码，支持底层控制
- **麒麟平台算子**：选择 `npu_kirin_op`
- **HCCL 集合通信算子**：选择 `hccl`（CANN 9.1.0）

### 1.3 出题建议：难度梯度设计

| 难度 | 推荐模板 | 算子类型示例 |
|------|---------|------------|
| 入门 | `custom_template` | Add、Mul 等 element-wise 算子 |
| 中等 | `custom_template` | ReduceSum、Softmax 等 reduction 算子 |
| 进阶 | `gitcode_template_noopapi` | MatMul、Attention 等复杂算子 |
| 挑战 | `gitcode_template_opapi` | 多输出、自定义接口的算子 |

### 1.4 配置示例（照着填）

下面是三种常见场景的完整填法，可直接对照表单逐项填写（未列出的项保持默认）。

**示例 A：入门 element-wise 题（custom_template，考正确性）**

| 表单项 | 填写值 | 说明 |
|--------|--------|------|
| 题目标题 / 链接 | `Add 逐元素加法` / `add` | 链接小写、赛事内唯一 |
| 题目描述 | 见 4.1 的 Markdown 推荐结构 | 功能、输入输出规格、示例、要求 |
| 难度 / 标签 | `1` / `基础,向量` | 入门题 |
| 题目时间 | 不启用（跟随赛事） | 由赛事统一控制 |
| 算子工程类型 | `custom_template` | 文件少、上手快 |
| CANN 版本 | `9.0.0` | 当前平台可选 9.0.0 / 9.1.0 |
| 循环次数 iterations | `5` | 默认 |
| 是否启用 baseline | `否` | 不展示 Baseline 行（计分基准为 TBest） |
| 排行榜代表提交 | `最新提交` | 常规取最新 |
| 排行榜计入前 N 个测试点 | 留空（全部计入） | 入门题不做防二分 |
| 计分方式 | `按部分测试点` | 各测试点按加速比得分取平均（未通过记 0），非通过比例×100 |
| 是否开启 CANNLab | `否` | — |
| 附件 | `add.py` + `Add.json` | 普通算子两份文件 |

**示例 B：进阶核函数题（npu_kernel_dev，用于竞赛、需要性能分）**

| 表单项 | 填写值 | 说明 |
|--------|--------|------|
| 题目标题 / 链接 | `VectorAdd 核函数` / `vector-add` | — |
| 难度 / 标签 | `4` / `核函数,进阶` | — |
| 算子工程类型 | `npu_kernel_dev` | 选手写 `.asc` 核函数 |
| CANN 版本 | `9.0.0`（或 9.1.0） | npu_kernel_dev 仅支持 9.0/9.1 |
| kernel_pattern | `vector` | 按算子类型选 vector/cube/… |
| 循环次数 iterations | `10` | 次数多、性能数据更稳 |
| 是否启用 baseline | `是` | 需在 JSON 每个 `npu_cases` 填 `baseline`（μs） |
| 排行榜代表提交 | `最优提交` | 性能题取最快 |
| 排行榜计入前 N 个测试点 | `8`（假设共 10 个点） | 后 2 个作为私有额外点、对选手隐藏，防二分 |
| 计分方式 | `按部分测试点` | 或"按全部测试点"看赛制要求 |
| 附件 | `.py`（参考实现）+ `.json`（含 10 个 npu_cases） | — |

> 若该题用于**正式竞赛**，还要在**赛事**上开启"竞赛模式"并设公开测试点数（见 07 文档 2.4），二者作用不同：单题"排行榜前 N 个"管计分范围，赛事"竞赛模式"管对选手公开多少点。

**示例 C：HCCL 集合通信题（hccl）**

| 表单项 | 填写值 | 说明 |
|--------|--------|------|
| 题目标题 / 链接 | `AllReduce` / `allreduce` | — |
| 算子工程类型 | `hccl` | — |
| CANN 版本 | `9.1.0` | HCCL 固定 9.1.0 |
| 迭代次数 / baseline | 不出现（隐藏） | HCCL 无迭代与 baseline 配置 |
| 附件 | `allreduce.json` + `template.zip` | **不接受 .py**；.json 与 .zip 必须同时上传 |

> 示例 A（`custom_template`）的完整文件见 §7.1（Add）；`npu_kernel_dev`、`hccl`、`npu_kirin_op` 三种模板的最小示例见 §7.4。7.2/7.3 为 `gitcode_template_noopapi`/`gitcode_template_opapi` 的示例。

## 二、算子 JSON 定义文件

JSON 文件是算子的核心定义，描述了算子的输入输出规格、属性参数和测试用例。

### 2.1 JSON 结构

```json
{
    "op": {
        "name": "OpName",
        "impl": "FileName:impl",
        "input_desc": [...],
        "output_desc": [...],
        "attr_desc": [...]
    },
    "op_api": {
        "name": "OpName",
        "file_name": "op_name",
        "param_desc": [
            {"name": "x", "param_type": "input", ...},
            {"name": "attr", "param_type": "attr", ...},
            {"name": "y", "param_type": "output", ...}
        ]
    },
    "cpu_cases": [],
    "npu_cases": [...]
}
```

### 2.2 op 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| `name` | string | 算子名称，PascalCase 格式（如 `ChunkScaledDotKkt`） |
| `impl` | string | 参考实现，格式为 `Python文件名:函数名`（如 `chunk_scaled_dot_kkt:impl`） |
| `input_desc` | array | 输入张量描述列表 |
| `output_desc` | array | 输出张量描述列表 |
| `attr_desc` | array | 属性参数描述列表 |

### 2.3 input_desc / output_desc 字段

```json
{
    "name": "x",
    "type": "required",
    "datatype": ["float32", "float16"]
}
```

| 字段 | 类型 | 必填 | 含义 / 取值 |
|------|------|------|------------|
| `name` | string | 是 | 张量名称（与 impl/核函数参数对应，如 `x`、`y`） |
| `type` | string | 是 | `required`（必选）、`optional`（可选）、`dynamic`（动态 shape） |
| `datatype` | array | 是 | 支持的数据类型列表，如 `["float32","float16"]`；测试用例里的 datatype 必须取自这里 |
| `is_scalar` | bool | 否 | 是否为标量输入；声明后该输入的测试用例用单个数值填写（见 2.5） |

### 2.4 attr_desc 字段

```json
{
    "name": "num_classes",
    "type": "optional",
    "datatype": "int",
    "default_value": -1
}
```

| 字段 | 类型 | 必填 | 含义 / 取值 |
|------|------|------|------------|
| `name` | string | 是 | 属性名称（与核函数中的 attr 参数对应） |
| `type` | string | 是 | `required` 或 `optional` |
| `datatype` | string | 是 | `int`、`float`、`string`、`list_int`、`list_float` 等 |
| `default_value` | any | 否 | 默认值（`optional` 属性建议给默认值） |

### 2.5 npu_cases 字段

> 适用范围：普通模板（custom_template / gitcode_* / npu_kernel_dev / npu_kirin_op）的测试用例写在 `npu_cases`；**HCCL 模板写在 `cpu_cases`**（见 2.7，字段格式相同）。

每个测试用例包含 `input`、`output`、`attr`：

```json
{
    "input": [
        {"datatype": "float32", "shape": [128], "range": [0, 1]},
        {"datatype": "int32", "value": [1, 2, 3], "shape": [3]},
        []
    ],
    "output": [
        {"datatype": "float32", "shape": [128]}
    ],
    "attr": [
        {"name": "scale", "value": 1.5}
    ]
}
```

**一个 case 的顶层字段：**

| 字段 | 类型 | 必填 | 含义 / 怎么填 |
|------|------|------|--------------|
| `input` | array | 是 | 输入张量列表，按 `input_desc`（或 `op_api.param_desc`）顺序逐项给出；可选输入不提供时用 `[]` 占位 |
| `output` | array | 是 | 输出张量列表，按 `output_desc` 顺序给出；可附精度容限字段（见下） |
| `attr` | array | 否 | 属性参数列表，每项 `{"name": "...", "value": ...}`，需与 `attr_desc` 对应 |
| `baseline` | number | 否 | 该测试点的基线耗时（μs），仅在 `use_baseline=true` 时用于性能对比 |
| `type` | string | 否 | 测试点类型：`functional`（功能）/ `performance`（性能）/ `default`（默认） |
| `url` | string | 否 | 外部 `.bin` 测试数据地址；用于大体积数据，平台会自动下载使用 |

**input 列表中每个张量的字段：**

| 字段 | 类型 | 必填 | 含义 / 怎么填 |
|------|------|------|--------------|
| `datatype` | string | 是 | 该项的数据类型，必须是 `input_desc.datatype` 之一（如 `float32`/`float16`/`int32`） |
| `shape` | array | 是 | 张量形状，如 `[128]`、`[4, 256]` |
| `range` | array | 与 `value` 二选一 | 随机生成范围 `[low, high]`（浮点常用） |
| `value` | array/标量 | 与 `range` 二选一 | 显式指定数据值；标量输入（`is_scalar=true`）必须是单个数字，不能是列表 |
| `is_scalar` | bool | 否 | 是否标量输入；为真时 `value` 用单个数字 |
| `url` | string | 否 | 该输入改用外部 `.bin` 文件提供 |

**output 列表中每个张量的字段：**

| 字段 | 类型 | 必填 | 含义 / 怎么填 |
|------|------|------|--------------|
| `datatype` | string | 是 | 输出数据类型，须与算子原型一致（如 int64 输入不能配 int32 输出） |
| `shape` | array | 是 | 输出形状 |
| `rtol` / `atol` | number | 否 | 相对/绝对误差容限；不填用按 dtype 的默认值（见 2.6） |
| `tol` | number | 否 | 错误率容限；错误数 > 总数×tol 判错 |

**关键规则：**

- `datatype`、`shape`、`range`、`value` 建议在同一行写完，保持格式紧凑易读
- **int32/int64 输入如果有语义约束**，必须用 `value` 显式指定合法值，不能用 `range` 随机生成。常见场景：
  - 索引类输入（如类别索引必须在 `[0, num_classes)` 范围内）
  - 有序类输入（如递增序列 `cu_seqlens`）
  - 有特定含义的输入（如 TopK 的 k 值必须 > 0 且 <= shape[dim]）
- **标量输入（is_scalar=true）的 `value` 必须是单个数字**，不能是列表（如 `"value": 5` 而非 `"value": [5]`）
- 可选输入未提供时用 `[]` 表示
- 输入和输出的 dtype 组合必须与算子原型定义一致（如 int64 输入不能配 int32 输出）
- 每个测试点可带 `baseline` 字段（基线耗时，单位 μs），仅在开启性能基线时生效；可带 `type` 字段标记测试点类型（`functional` 功能点 / `performance` 性能点 / `default` 默认）

**测试用例设计建议：**

| 设计原则 | 说明 |
|---------|------|
| **覆盖不同数据类型** | 至少覆盖 float32 和 float16，进阶可加 bfloat16 |
| **覆盖不同 shape** | 从小维度（如 [128]）到大维度（如 [4, 256]） |
| **边界条件** | 包含边界值和极端情况 |
| **int32/int64 用 value** | 有语义约束的整数输入必须用 `value` 显式指定，不能用 `range` 随机生成 |
| **可选输入** | 部分 case 提供可选输入，部分 case 传 `[]` 不提供 |
| **URL bin 文件** | 可在 case 中添加 `url` 字段指向外部 `.bin` 文件，平台会自动下载使用。适用于大体积测试数据 |

### 2.6 精度字段

| 字段 | 含义 | 判定逻辑 |
|------|------|---------|
| `rtol` | 相对误差容限 | `np.isclose(output, gt, rtol, atol)` |
| `atol` | 绝对误差容限 | 同上 |
| `tol` | 错误率容限 | 若 `error_count > total_count * tol` 则判 Wrong Answer |

**各数据类型默认精度：**

| 数据类型 | 默认 rtol | 默认 atol | 默认 tol |
|---------|----------|----------|---------|
| float32 | 1e-4 | 1e-4 | 1e-4 |
| float16 | 1e-3 | 1e-3 | 1e-3 |
| bfloat16 | 1e-3 | 1e-3 | 1e-3 |
| int32/int64 | 0 | 0 | 0（精确匹配） |

> output 中不指定 `rtol`/`atol`/`tol` 时使用上述默认值。当默认精度不满足需求时（如 bf16 算子精度较差），需在 output 中显式指定更大的容限。

### 2.7 cpu_cases 字段（HCCL 模板必填）

**普通模板**（custom_template / gitcode_* / npu_kernel_dev / npu_kirin_op）把测试用例写在 `npu_cases`，`cpu_cases` 通常留空 `[]`。

**HCCL 模板例外**：平台对 HCCL 题目读取的是 **`cpu_cases`**，所以 HCCL 的 JSON 必须把测试用例写在 `cpu_cases`（`npu_cases` 可留空）。若 HCCL 把用例只写进 `npu_cases`，会报 `cpu cases missing` 导致建题失败。

`cpu_cases` 与 `npu_cases` 格式完全相同（input / output / attr / baseline / type / url 等字段一致）：

```json
"cpu_cases": [
    {
        "input": [{"datatype": "float32", "shape": [128], "range": [0, 1]}],
        "output": [{"datatype": "float32", "shape": [128]}],
        "attr": []
    }
]
```

> 字段含义与 2.5 `npu_cases` 完全一致，只是字段名不同；HCCL 题目请对照 2.5 的字段表填写 `cpu_cases`。

### 2.8 op_api 字段（仅 gitcode_template_opapi）

当使用 `gitcode_template_opapi` 模板时，需要定义 `op_api` 字段来自定义 aclnn 接口。

**核心概念：**

- `op_api` 定义了 aclnn 接口的参数列表，其输入/属性/输出的**名称、类型、顺序都可以与 `op` 不一致**
- `op_api` 的 `param_desc` 数组按顺序定义了 aclnn 函数的每个参数，每个参数通过 `param_type` 标记是 `input`、`attr` 还是 `output`
- **如果定义了 `op_api`，则 `npu_cases` 的 input/output/attr 必须按 `op_api` 的定义书写**（而非 `op`），因为系统校验时优先使用 `op_api`

**op_api 结构：**

```json
{
    "op_api": {
        "name": "OpName",
        "file_name": "op_name",
        "param_desc": [
            {"name": "x", "param_type": "input", "type": "required", "datatype": ["float32"]},
            {"name": "k", "param_type": "input", "type": "required", "datatype": ["int32"], "is_scalar": true},
            {"name": "dim", "param_type": "attr", "type": "optional", "datatype": "int", "default_value": -1},
            {"name": "values", "param_type": "output", "type": "required", "datatype": ["float32"]},
            {"name": "indices", "param_type": "output", "type": "required", "datatype": ["int32"]}
        ]
    }
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `name` | string | aclnn 接口标识，PascalCase，不含 `aclnn` 前缀（如 `TopK`），**决定生成的函数命名**：`aclnnTopK`、`aclnnTopKGetWorkspaceSize` |
| `file_name` | string | 接口文件名，snake_case（如 `top_k`），**决定生成的文件命名**：L0 接口 `top_k.h`/`top_k.cpp`，L2 aclnn 接口 `aclnn_top_k.h`/`aclnn_top_k.cpp` |
| `param_desc` | array | 参数描述列表，**按 aclnn 函数的参数顺序排列** |

**param_desc 每项字段：**

| 字段 | 类型 | 说明 |
|------|------|------|
| `name` | string | 参数名称 |
| `param_type` | string | `input`、`attr` 或 `output` |
| `type` | string | `required`、`optional` 等（input/output 适用） |
| `datatype` | string/array | 数据类型（input/output 为数组，attr 为字符串） |
| `default_value` | any | 默认值（可选，attr 适用） |
| `is_scalar` | bool | 是否为标量（可选，input/output 适用） |

> **注意**：`op_api` 没有 `param_types` 字段，参数类型由 `param_desc` 中每项的 `param_type` 字段决定。

### 2.9 排行榜测试点范围（可选）

创建题目时可设置**排行榜测试点范围**：仅前 N 个测试点计入排行榜成绩，其余测试点作为**私有额外测试点**，仅用于题目完整性校验，对选手隐藏（选手在题目详情、提交详情与排行中看不到这些测试点）。

- 留空（不设置）表示全部测试点计入排行榜；设为 `0` 表示全部不计入（等价于不按测试点计分展示，需谨慎）
- 设置后，选手侧只展示计入排行的前 N 个测试点；管理员仍可查看全部测试点及其计入排行的情况
- 调整范围会触发历史成绩重算
- 与赛事"竞赛模式"的区别：排行榜测试点范围作用于**单道题目**；竞赛模式作用于**整场赛事**（前 N 个测试点对选手公开，其余仅管理员可见）

---

## 三、参考实现 Python 文件

Python 文件提供算子的 CPU 参考实现，用于生成测试数据的 ground truth。

### 3.1 工作机制

- **输入**：系统根据 JSON 中 `npu_cases` 的 `range` 或 `value` 生成 numpy 数组，再以 **numpy ndarray** 作为参数传入 `impl` 函数
- **输出**：`impl` 函数返回 numpy ndarray，系统据此得到 ground truth
- **整个数据流都是 numpy**，Python 文件只需处理 numpy 输入输出即可

### 3.2 基本格式

```python
import numpy as np

def impl(x, y, scale=1.0):
    """算子参考实现
    
    参数名和顺序必须与 JSON 的 input_desc + attr_desc 一致
    可选输入传 None，可选属性使用默认值
    """
    return (x + y) * scale
```

### 3.3 bf16 处理

PyTorch 的 bfloat16 不能直接与 numpy 互转，需通过 float32 中转：

```python
# numpy bf16 → torch bf16
torch.from_numpy(arr.astype(np.float32)).to(torch.bfloat16)

# torch bf16 → numpy
tensor.to(torch.float32).numpy()
```

### 3.4 可选输入处理

```python
def impl(x, weights=None, num_classes=3):
    if weights is not None and isinstance(weights, (list, np.ndarray)) and len(weights) == 0:
        weights = None
    # ... 计算逻辑
```

---

## 四、算子说明文档（Markdown）

Markdown 文件描述算子的功能、规格和使用方式，会展示在题目详情页。

### 4.1 推荐结构

```markdown
## 算子说明

### 算子功能
描述算子的数学含义和用途

### 输入输出规格

| 张量 | 形状 | 数据类型 | 含义 |
|------|------|---------|------|
| x | [N] | float32/float16 | 输入张量 |
| y | [N] | float32/float16 | 输出张量 |

### 属性参数

| 参数 | 类型 | 默认值 | 含义 |
|------|------|--------|------|
| scale | float | 1.0 | 缩放系数 |

### 功能示例
提供具体的计算示例

### 任务要求
针对不同 Data type 和不同 shape 维度，设计算子逻辑，保证算子精度正确
充分发挥系统带宽能力和并行计算能力，算子性能更优
```

---

## 五、op.name 命名约束

`op.name` 必须满足以下 round-trip 测试：

```
camel2snake(op.name) → to_camel_case(结果) → 必须等于 op.name
```

即经过 `PascalCase → snake_case → PascalCase` 转换后不能丢失信息。**连续大写字母**（如 `KKT`）会被转为 `k_k_t`，再转回时变为 `KKt`，信息丢失。

**安全示例：** `ChunkScaledDotKkt`（每个大写字母后跟小写字母）
**不安全示例：** `OpABC`（连续大写 ABC 会丢失信息）

---

## 六、上传文件清单

创建算子题目时，需要上传以下文件：

| 文件 | 格式 | 必需 | 说明 |
|------|------|------|------|
| 算子 JSON 定义 | `.json` | 是 | 算子输入输出规格、属性、测试用例 |
| 参考实现 | `.py` | 是 | CPU 参考实现，生成 ground truth（HCCL 模板不需要） |
| 模板工程 | `.zip` | 仅 HCCL | HCCL 模板工程包，与 .json 一起上传 |
| 算子说明 | —（随表单填写） | 是 | 即"题目描述"（Markdown），展示在详情页，无需单独上传文件 |

**文件命名规则：**

- JSON 文件名与 `op.name` 对应（如 `ChunkScaledDotKkt.json`）
- Python 文件名与 `op.impl` 中的文件名部分一致（如 `chunk_scaled_dot_kkt.py`）
- 题目描述（Markdown）无需独立文件，直接填在表单"题目描述"框即可

**编辑已有题目的规则：**

- **普通算子工程题**（`npu_kernel_dev` 等，HCCL、麒麟除外）：编辑**只能修改网站字段**（标题、链接、描述、难度、标签、评分方式、排行榜测试点范围、题目时间等）；**不能通过"编辑"上传 `.py` / `.json`，也不能修改工程类型、CANN/SOC 版本、迭代次数、baseline 等评测配置**（创建后即固定）。新增或更新测试点请使用「追加测试点」。
- **HCCL 题目**：编辑时不接受 `.py`；上传 `.json` 与模板 `.zip` 必须同时上传或都不上传；切换为 HCCL 或修改 CANN 版本时，必须同时上传 `.json` 与 `.zip`。
- **麒麟（`npu_kirin_op`）题目**：`.py` 与 `.json` 必须同时上传或都不上传；修改工程类型、CANN/SOC 版本时必须同时上传两份文件；首次启用 baseline 时必须同时上传两份文件。

**创建新版本：**

- 入口：题目管理 → "创建新版本"，版本号默认 `v{当前最大版本号+1}`（可自定义版本标签）
- **必须上传题目文件**（普通算子为 `.py` + `.json`，HCCL 为 `.json` + `.zip`）；**非题单赛事必须设置题目开始/结束时间，且不能与已有版本时间重叠**
- 新版本创建后，题目排行榜会出现版本下拉框，可分别查看各版本的排名
- 用于替换有问题的题目同时保留历史版本数据

**追加测试点（新增 Case）：**

- 入口：题目管理 → "追加测试点"，上传包含**完整测试点集**的 JSON（在原 JSON 的 `npu_cases` 末尾追加新的 case）
- 仅支持算子工程类题目（`npu_kernel_dev` 等）；**HCCL、麒麟、理论题不支持追加测试点**；题目需已绑定可用评测机，且正在执行其他更新时不能追加
- **只能在原测试点末尾追加**，不能修改、删除或重排已有测试点，否则会被拒绝
- 追加成功后，该题**历史提交会被标记为「未评测 / 待重新评测」**，系统按新测试点集重建排行榜；这些提交重新评测后才计入新排行（排行榜测试点范围设置继续生效）
- 赛事结束或封榜（含关闭排行榜）期间不可追加；追加发布与重算期间，该赛事的题目、榜单和提交会暂时不可用

---

## 七、完整示例

### 7.1 custom_template 示例 — Add 算子

逐元素加法：`z = x + y`，最简单的算子，适合快速验证。

**Add.json：**

```json
{
    "op": {
        "name": "Add",
        "impl": "add:impl",
        "input_desc": [
            {"name": "x", "type": "required", "datatype": ["float32", "float16"]},
            {"name": "y", "type": "required", "datatype": ["float32", "float16"]}
        ],
        "output_desc": [
            {"name": "z", "type": "required", "datatype": ["float32", "float16"]}
        ],
        "attr_desc": []
    },
    "cpu_cases": [],
    "npu_cases": [
        {
            "input": [
                {"datatype": "float32", "shape": [128], "range": [-1, 1]},
                {"datatype": "float32", "shape": [128], "range": [-1, 1]}
            ],
            "output": [
                {"datatype": "float32", "shape": [128]}
            ],
            "attr": [],
            "baseline": 15.2
        },
        {
            "input": [
                {"datatype": "float16", "shape": [1024], "range": [-1, 1]},
                {"datatype": "float16", "shape": [1024], "range": [-1, 1]}
            ],
            "output": [
                {"datatype": "float16", "shape": [1024]}
            ],
            "attr": [],
            "baseline": 18.7
        },
        {
            "input": [
                {"datatype": "float32", "shape": [4, 256], "range": [0, 10]},
                {"datatype": "float32", "shape": [4, 256], "range": [0, 10]}
            ],
            "output": [
                {"datatype": "float32", "shape": [4, 256]}
            ],
            "attr": [],
            "baseline": 42.3
        }
    ]
}
```

**add.py：**

```python
import numpy as np

def impl(x, y):
    return x + y
```

**要点：**
- 两个 required 输入，无属性，结构最简
- 浮点输入用 `range` 随机生成
- 示例中的 `baseline` 仅在开启性能基线时生效，未开启时忽略
- output 未指定 `rtol`/`atol`/`tol`，使用默认值（float32: rtol=1e-4, atol=1e-4, tol=1e-4; float16: rtol=1e-3, atol=1e-3, tol=1e-3）

---

### 7.2 gitcode_template_noopapi 示例 — WeightedSoftmax 算子

带权重的 Softmax：`y = weights * softmax(x, dim)`，覆盖可选输入、多种数据类型、属性参数、显式指定精度。

**WeightedSoftmax.json：**

```json
{
    "op": {
        "name": "WeightedSoftmax",
        "impl": "weighted_softmax:impl",
        "input_desc": [
            {"name": "x", "type": "required", "datatype": ["float32", "float16", "bfloat16"]},
            {"name": "weights", "type": "optional", "datatype": ["float32", "float16", "bfloat16"]}
        ],
        "output_desc": [
            {"name": "y", "type": "required", "datatype": ["float32", "float16", "bfloat16"]}
        ],
        "attr_desc": [
            {"name": "dim", "type": "optional", "datatype": "int", "default_value": -1}
        ]
    },
    "cpu_cases": [],
    "npu_cases": [
        {
            "input": [
                {"datatype": "float32", "shape": [4, 128], "range": [-5, 5]},
                []
            ],
            "output": [
                {"datatype": "float32", "shape": [4, 128]}
            ],
            "attr": [
                {"name": "dim", "value": -1}
            ]
        },
        {
            "input": [
                {"datatype": "float32", "shape": [2, 64], "range": [-5, 5]},
                {"datatype": "float32", "shape": [2, 64], "range": [0.5, 2.0]}
            ],
            "output": [
                {"datatype": "float32", "shape": [2, 64]}
            ],
            "attr": [
                {"name": "dim", "value": -1}
            ]
        },
        {
            "input": [
                {"datatype": "float16", "shape": [8, 256], "range": [-3, 3]},
                []
            ],
            "output": [
                {"datatype": "float16", "shape": [8, 256], "rtol": 2e-3, "atol": 2e-3}
            ],
            "attr": [
                {"name": "dim", "value": 1}
            ]
        },
        {
            "input": [
                {"datatype": "bfloat16", "shape": [2, 4, 32], "range": [-3, 3]},
                {"datatype": "bfloat16", "shape": [2, 4, 32], "range": [0.5, 1.5]}
            ],
            "output": [
                {"datatype": "bfloat16", "shape": [2, 4, 32], "rtol": 1e-2, "atol": 1e-2, "tol": 1e-2}
            ],
            "attr": [
                {"name": "dim", "value": -1}
            ]
        }
    ]
}
```

**weighted_softmax.py：**

```python
import numpy as np

def np_to_bfloat16(arr):
    f32 = arr.astype(np.float32)
    u32 = f32.view(np.uint32)
    rounding_bias = np.uint32(0x7FFF) + ((u32 >> np.uint32(16)) & np.uint32(1))
    bf16_bits = ((u32 + rounding_bias) >> np.uint32(16)).astype(np.uint16)
    return (bf16_bits.astype(np.uint32) << 16).view(np.float32)

def impl(x, weights=None, dim=-1):
    # 保存原始 dtype，bf16/fp16 需先转 float32 计算，最后转回原 dtype
    orig_dtype = x.dtype
    is_bf16 = (x.dtype.name == 'bfloat16' or 'bf16' in str(x.dtype))

    if is_bf16 or x.dtype == np.float16:
        x = x.astype(np.float32)

    # 计算 softmax
    x_max = np.max(x, axis=dim, keepdims=True)
    exp_x = np.exp(x - x_max)
    sum_exp = np.sum(exp_x, axis=dim, keepdims=True)
    result = exp_x / sum_exp

    # 乘以权重（可选）
    if weights is not None and isinstance(weights, (list, np.ndarray)) and len(weights) > 0:
        if 'bf16' in str(weights.dtype):
            weights = weights.astype(np.float32)
        elif weights.dtype == np.float16:
            weights = weights.astype(np.float32)
        result = result * weights

    # 转回原始 dtype（gen_data 校验要求输出 dtype 与 JSON output_desc 一致）
    if is_bf16:
        from ml_dtypes import bfloat16
        result = result.astype(bfloat16)
    elif orig_dtype == np.float16:
        result = result.astype(np.float16)

    return result
```

**要点：**
- **可选输入** `weights`：case 1 和 case 3 传 `[]` 表示不提供，case 2 和 case 4 提供权重
- **三种浮点类型**：float32、float16、bfloat16
- **属性参数** `dim`：int 类型，默认值 -1
- **显式指定精度**：case 3 的 output 设置 `rtol=2e-3, atol=2e-3`；case 4 设置 `rtol=1e-2, atol=1e-2, tol=1e-2`
- **bf16 处理**：Python 中 bfloat16 需通过 float32 中转计算
- 可选输入在 Python 中需判断 `None` 和空数组

---

### 7.3 gitcode_template_opapi 示例 — TopK 算子

TopK 算子返回最大的 k 个值和索引，**输出有两个 tensor（values + indices）且参数顺序与默认不同**，需要自定义 `op_api`。

**TopK.json：**

```json
{
    "op": {
        "name": "TopK",
        "impl": "topk:impl",
        "input_desc": [
            {"name": "x", "type": "required", "datatype": ["float32", "float16"]},
            {"name": "k", "type": "required", "datatype": ["int32","int16"], "is_scalar": true}
        ],
        "output_desc": [
            {"name": "values", "type": "required", "datatype": ["float32", "float16"]},
            {"name": "indices", "type": "required", "datatype": ["int32","int16"]}
        ],
        "attr_desc": [
            {"name": "dim", "type": "optional", "datatype": "int", "default_value": -1},
            {"name": "largest", "type": "optional", "datatype": "bool", "default_value": true},
            {"name": "sorted", "type": "optional", "datatype": "bool", "default_value": true}
        ]
    },
    "op_api": {
        "name": "TopK",
        "file_name": "top_k",
        "param_desc": [
            {"name": "x", "param_type": "input", "type": "required", "datatype": ["float32", "float16"]},
            {"name": "k", "param_type": "input", "type": "required", "datatype": ["int32","int16"], "is_scalar": true},
            {"name": "dim", "param_type": "attr", "type": "optional", "datatype": "int", "default_value": -1},
            {"name": "largest", "param_type": "attr", "type": "optional", "datatype": "bool", "default_value": true},
            {"name": "sorted", "param_type": "attr", "type": "optional", "datatype": "bool", "default_value": true},
            {"name": "values", "param_type": "output", "type": "required", "datatype": ["float32", "float16"]},
            {"name": "indices", "param_type": "output", "type": "required", "datatype": ["int32","int16"]}
        ]
    },
    "cpu_cases": [],
    "npu_cases": [
        {
            "input": [
                {"datatype": "float32", "shape": [128], "range": [-10, 10]},
                {"datatype": "int32", "value": 5, "shape": []}
            ],
            "output": [
                {"datatype": "float32", "shape": [5]},
                {"datatype": "int32", "shape": [5]}
            ],
            "attr": [
                {"name": "dim", "value": -1},
                {"name": "largest", "value": true},
                {"name": "sorted", "value": true}
            ]
        },
        {
            "input": [
                {"datatype": "float16", "shape": [4, 64], "range": [-5, 5]},
                {"datatype": "int16", "value": 10, "shape": []}
            ],
            "output": [
                {"datatype": "float16", "shape": [4, 10]},
                {"datatype": "int16", "shape": [4, 10]}
            ],
            "attr": [
                {"name": "dim", "value": -1},
                {"name": "largest", "value": true},
                {"name": "sorted", "value": false}
            ]
        },
        {
            "input": [
                {"datatype": "float32", "shape": [2, 3, 50], "range": [0, 100]},
                {"datatype": "int32", "value": 3, "shape": []}
            ],
            "output": [
                {"datatype": "float32", "shape": [2, 3, 3]},
                {"datatype": "int32", "shape": [2, 3, 3]}
            ],
            "attr": [
                {"name": "dim", "value": -1},
                {"name": "largest", "value": false},
                {"name": "sorted", "value": true}
            ]
        }
    ]
}
```

**topk.py：**

```python
import numpy as np

def impl(x, k, dim=-1, largest=True, sorted=True):
    idx_dtype = np.int32
    if isinstance(k, np.ndarray):
        idx_dtype = k.dtype
        k = int(k.flat[0])
    elif isinstance(k, list):
        k = int(np.array(k).flat[0])
    else:
        k = int(k)

    neg = -x if largest else x

    part_indices = np.argpartition(neg, kth=k-1, axis=dim)
    part_values = np.take_along_axis(neg, part_indices, axis=dim)

    topk_values = np.take(part_values, indices=range(k), axis=dim)
    topk_indices = np.take(part_indices, indices=range(k), axis=dim)

    if sorted:
        sort_order = np.argsort(topk_values, axis=dim)
        topk_values = np.take_along_axis(topk_values, sort_order, axis=dim)
        topk_indices = np.take_along_axis(topk_indices, sort_order, axis=dim)

    if largest:
        topk_values = -topk_values

    return topk_values, topk_indices.astype(idx_dtype)
```

**要点：**
- **op_api 自定义参数顺序**：`param_desc` 按顺序定义了 aclnn 函数的每个参数，参数顺序为 `(x, k, dim, largest, sorted, values, indices)`，而非默认的 `(inputs..., attrs..., outputs...)`
- **标量输入** `k`：`is_scalar: true`，在 JSON 中用 `"value": 5, "shape": []` 表示（标量的 `value` 必须是单个数字，不能是列表）
- **两个输出**：`values`（浮点）和 `indices`（int32），Python 参考实现返回 tuple
- **bool 属性**：`largest` 和 `sorted`，类型为 `"bool"`，值为 `true`/`false`
- **int32 输入用 value**：k 是标量且有语义约束（必须 > 0 且 <= shape[dim]），必须用 `value` 显式指定
- **indices 输出为 int32**：精确匹配（rtol=0, atol=0），无需额外指定精度

---

### 7.4 其他模板最小示例

前 7.1–7.3 是 custom_template / gitcode_template_noopapi / gitcode_template_opapi 的完整示例。下面给出其余三类的最小写法（只列关键差异，字段含义同 2.2–2.8）。

**（1）npu_kernel_dev（核函数题）**：选手编写 `.asc` 核函数，出题人上传参考实现 `.py` + `.json`。JSON 需在表单里选 `kernel_pattern`（如 vector），`npu_cases` 逐点写 baseline（性能题）：

```json
{
  "op": {"name": "VectorAdd", "impl": "vector_add:impl",
         "input_desc": [{"name":"x","type":"required","datatype":["float32"]},
                        {"name":"y","type":"required","datatype":["float32"]}],
         "output_desc": [{"name":"z","type":"required","datatype":["float32"]}],
         "attr_desc": []},
  "cpu_cases": [],
  "npu_cases": [
    {"input": [{"datatype":"float32","shape":[1024],"range":[-1,1]},
               {"datatype":"float32","shape":[1024],"range":[-1,1]}],
     "output": [{"datatype":"float32","shape":[1024]}],
     "attr": [], "baseline": 12.5, "type": "performance"}
  ]
}
```

**（2）hccl（集合通信题）**：**测试用例写在 `cpu_cases`**（见 2.7），表单选 CANN 9.1.0；上传 `.json` + 模板 `.zip`（不接受 `.py`）：

```json
{
  "op": {"name": "AllReduce", "impl": "all_reduce:impl",
         "input_desc": [{"name":"x","type":"required","datatype":["float32"]}],
         "output_desc": [{"name":"y","type":"required","datatype":["float32"]}],
         "attr_desc": []},
  "cpu_cases": [
    {"input": [{"datatype":"float32","shape":[256],"range":[0,1]}],
     "output": [{"datatype":"float32","shape":[256]}], "attr": []}
  ],
  "npu_cases": []
}
```

> HCCL 说明：HCCL 模板不单独上传 `.py`，JSON 中 `impl` 指向的参考实现由模板提供，ground truth 由模板/平台按集合通信语义生成；若包内 README 允许 `impl` 留空，以 README 为准。

**（3）npu_kirin_op（麒麟平台题）**：表单选 CANN 版本=DDK 版本 `6.1.1.0`、SOC 版本 `kirin9030`；上传 `.py` + `.json`。JSON 结构与普通模板相同（用例写 `npu_cases`）。最小示例：

```json
{
  "op": {"name": "Add", "impl": "add:impl",
         "input_desc": [{"name":"x","type":"required","datatype":["float16"]},
                        {"name":"y","type":"required","datatype":["float16"]}],
         "output_desc": [{"name":"z","type":"required","datatype":["float16"]}],
         "attr_desc": []},
  "cpu_cases": [],
  "npu_cases": [
    {"input": [{"datatype":"float16","shape":[1,256],"range":[0,1]},
               {"datatype":"float16","shape":[1,256],"range":[0,1]}],
     "output": [{"datatype":"float16","shape":[1,256]}], "attr": []}
  ]
}
```

表单对照：算子工程类型=`npu_kirin_op`、CANN(DDK)=`6.1.1.0`、SOC=`kirin9030`；附件上传 `add.py` + `add.json`。

> 通用建议：先照 7.1 的 Add 跑通一次完整流程，再按上面对应模板替换即可。

## 相关文档

- [03-答题与开发](03-答题与开发.md) — 答题界面、工程目录结构
- [07-赛事与题单管理](07-赛事与题单管理.md) — 创建赛事/题单、创建题目
- [场景化指南 - 组织者指南](../场景化指南/CANNJudge组织者指南.md) — 赛事组织全流程
- [场景化指南 - 高校教师指南](../场景化指南/CANNJudge高校教师指南.md) — 高校场景完整指南

