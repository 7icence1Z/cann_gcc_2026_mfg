import io, os, sys

P = 'AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
b0 = os.path.getsize(P)
print('before: %d B, lines %d' % (b0, t.count('\n')))
E = []

def rep(old, new, tag):
    global t
    n = t.count(old)
    if n != 1:
        print('FAIL %s count=%d' % (tag, n)); sys.exit(1)
    E.append((tag, len(new.encode('utf-8')) - len(old.encode('utf-8'))))
    t = t.replace(old, new, 1)

# ---- M1: §1 -> 指针
rep("""## 1. 开工顺序

1. 本文件（纪律）→ 2. `docs/00`（选题依据）→ 3. `ops/<题目>/CONTRACT.md`（契约卡）→ 4. 题面原文 `data/statements.md`
→ 5. 需要写代码时：`refs/ascendc-example-celu/`（一个规范的自定义算子全套实现）→ 6. 想抄手法时：`docs/01`（上届前三名 24 条手法）。

遇到"这坑我好像见过"的判断，先查 `refs/eigh-project/AGENTS-旧项目交接全文.md` 里有没有登记过。
""",
"""## 1. 开工顺序

本文件 → 题面 `data/statements.md` → `ops/radius/CONTRACT.md` → `refs/ascendc-example-celu/`；
选型期的六步清单（`docs/00` / `docs/01` / 上届全文检索）已搬进 [`ARCHIVE_AGENTS_20261126.md`](build/overnight/ARCHIVE_AGENTS_20261126.md) §1。
""",
'M1-sec1')

# ---- M2: §3 表 -> 五行摘要
rep("""## 3. 提交面硬规则（违反就编译不过 / 直接 0 分）

| 规则 | 内容 | 代价 |
|---|---|---|
| **只上传 4 个文件** | `op_kernel/*_tiling.h`(1)、`op_kernel/tiling_key_*.h`(1)、`op_host/*.cpp`(1)、`op_kernel/*.cpp`(1) | **任何自造头文件都不会被上传 ⇒ 编译期 `No such file or directory`**。上届为此专门写了一个 include 检查器 |
| **`workspace_bytes` 必须严格 = 0** | Host tiling 里 `context->GetWorkspaceSizes(1)[0] = 0` | 线上框架把 workspace 的 `aclrtMalloc` 计入算子耗时，实测 **+920~1020 µs 惩罚**；小用例直接归零 |
| **编译时间悬崖** | 上届观测：源码 404 KB ⇒ 编译超时；390 KB ⇒ 正常（限时 600 s） | 超了就是**全 8 格编译超时**。改包先看字节数再看逻辑 |
| **算子名必须与平台模板一致** | 上届是 `linalg_eigh`，本届是 **`radius`**（文件名、tiling 结构体名、`ASCENDC_TPL_*` key 全同） | 名字对不上 ⇒ 判题框架调不到 aclnn 接口。**开工第一件事：从平台取 `custom_template` 核对名字** |
| **不要碰的运行时设施** | `PRINTF`、`getenv`、任何读环境变量的东西 | 队规禁用 / 线上不可读 |
""",
"""## 3. 提交面硬规则（违反就编译不过 / 直接 0 分）

① **只上传 4 个文件**（`*_tiling.h` / `tiling_key_*.h` / `op_host/*.cpp` / `op_kernel/*.cpp`），自造头文件不上传 ⇒ `No such file or directory`；
② `workspace_bytes` **严格 = 0**（`GetWorkspaceSizes(1)[0] = 0`，否则实测 **+920~1020 µs** 惩罚）；③ 源码 **< 390 KB**（404 KB ⇒ 全 8 格编译超时）；
④ 算子名必须与平台模板一致（本届 **`radius`**，文件名/结构体名/`ASCENDC_TPL_*` 全同）；⑤ 禁用 `PRINTF` / `getenv` / 任何读环境变量。
完整表格（含上届四次实测代价）已搬进 [`ARCHIVE_AGENTS_20261126.md`](build/overnight/ARCHIVE_AGENTS_20261126.md) §3。
""",
'M2-sec3')

# ---- M3: §7 工具表 -> 摘要
rep("""| 工具 | 状态 | 用途 |
|---|---|---|
| `python -B build\\_suite_vec.py <包名>` | ✅ 常设门禁 | 同一份内核编两列（A 不定义 `RADIUS_HAVE_VEC`＝逐查询标量链、B 定义＝向量臂）**逐字节对拍**；29 个用例覆盖 n=256…16385 × D=2/3 × fp32/fp16 × k=4…128 × `r=0`/稀疏/稠密/顶满K × `ign` 开/关 × 多批/打包。**只证语义**，不证 API 名、不证 UB 对齐、不证性能 |
| `python tools\\cannjudge.py submit --problem radius --dir ops\\radius\\<包>` | ✅ | 发炮，输出 `sid=`。**`latest` / `me` 两个子命令已坏（404 / 400），只有 `submit` / `query` 可用** |
| `python -B build\\_read_compile_msg.py <sid> [--grep "error:"]` | ✅ | 🟢 **读判题机的编译日志**（2026-11-25 新增，`v980` 编译失败才打通）。日志在 `GET /api/submissions/<sid>` 的 **`result[i].msg`**（实测 16 396 B 完整编译器输出），而 **`cannjudge.py query` 把该字段整个丢掉** ⇒ 曾因此误判"平台不给日志"。`tools/` 是冻结区，故另建脚本，不原地改 `cannjudge.py` |
| `python tools\\cannjudge.py query --sid <sid>` | ✅ | 逐格 µs / status / precision |
| `python -B build\\_read_shot.py` | ✅ | 按官方 `tbest` 算逐格分 + 衍生均分（**每次报账都跑它，别手算**） |
| `python tools\\shots_verify.py` | ✅ | 台账三要素对账（现 `316 / 316`） |
| `build\\_fire_due.py` | ⚠️ | 发炮间隔门（`GAP_MIN=20.4`，读 `build/shotlog.tsv` 末行时刻）。**到期判断曾失准 ⇒ 发炮一律直接 `submit`，再手写台账行** |
| `build\\_devlab.py ping` | ⛔ 不可用 | 本机**没有 NPU 也没有 CANN**（`C:\\Program Files\\Huawei` 空、`ASCEND_HOME_PATH` 未设）⇒ 恒 `ERROR: 'data'`。设备侧验证（编译/OUTBIN 对拍/median A-B）**全部做不了** |
| `build/research/2dtile/shim2dt.h` | ⚠️ 自写 shim | `Gather / GatherMask / CompareScalar / Cast / Muls / Duplicate / DataCopyPad` 都是真语义实现，但**没有排序模型** ⇒ 门禁 PASS 对同步/流水零信息 |
| `refs/ascendc-example-celu/` | ✅ | 一个规范算子全套：`op_host` 三段式（def / infershape / tiling）+ `op_kernel` + UT + aclnn 例程 |
""",
"""**主力四件套**（完整 10 行工具表已搬进 [`ARCHIVE_AGENTS_20261126.md`](build/overnight/ARCHIVE_AGENTS_20261126.md) §7）：
`build\\_suite_vec.py <包名>`（29 用例逐字节对拍，**只证语义**）、`tools\\cannjudge.py submit|query`（`latest`/`me` 已坏）、
`build\\_read_shot.py`（唯一 `tbest` 真源）、`build\\_read_compile_msg.py <sid>`（编译日志，见 §4 第 7 条）；
`_devlab.py ping` 恒坏、hostsim/shim 无排序模型 ⇒ 设备侧一切**本机做不了**。
""",
'M3-sec7')

# ---- M4: §10 -> 一行
rep("""## 10. 上届 28 条纪律在哪

`refs/eigh-project/AGENTS-旧项目交接全文.md` §10。里面有一半是 eigh 特征值数学专属（可以跳过），
但 §3 三条硬规则、§4 工具链、§10 纪律全表都值得通读一遍——**每一条都对应一次真机失败或一整夜白干**。
""",
"""## 10. 上届 28 条纪律在哪

见 `refs/eigh-project/AGENTS-旧项目交接全文.md` §10（一半是 eigh 专属可跳过；**每条都对应一次真机失败或一整夜白干**）。
""",
'M4-sec10')

# ---- N1 (i): 覆盖率事实进 §0.4
rep("零覆盖它们的是 cells 臂。\n",
"""零覆盖它们的是 cells 臂。

**🔴 命中行向量写的**实际**覆盖（`plan-a` 插桩，`v1300-us4plana`，判题拓扑 `bn=40`）**：`rowOK` 只在 **c1/c7/c3/c6** 真跑
（c1 3 块/225 查询、c7 2 次、c3 40/40 核、c6 40/40 核×8 次/核）；**c2（L1792）与 c8（L1857）恒 0**（门里有 `!a.seg`）；
**c4/c5 走 cells 臂，根本不进 `RadiusGridScan`** ⇒ 该机制**结构性覆盖不到 c2/c8**，而这两格恰最值钱（0.069 均分/%，c4/c6 的 7~10 倍）。
⚠️ 顺带修正 `qvs` 的 `c2 13032 / c8 13135 cycle/查询`：c2/c8 是 `m=20`、`B=20` ⇒ **每核只 1 条查询**，绝大部分是每核固定开销（c1 的 3.75×4248=15930 与之同量级）。
""",
'N1-cov')

# ---- N2 (ii): blockDim 是机身因变量
rep("⇒ `v1240-bd10` 不值得单发（`FACTS.md` §22.10）。\n",
"""⇒ `v1240-bd10` 不值得单发（`FACTS.md` §22.10）。**但 `B` 不是独立旋钮，是机身的因变量**：`t(B)=t0(B)+prep+⌈m/B⌉·机身`，c1（`m=75`）
机身 1240 cycle ⇒ 最优 **B=20**（9.141 µs / 41.2 分）；机身降到 150 ⇒ 最优 **B=10**（6.243 µs / **67.4 分**）= **+26 分单格 / +3.3 均分**
⇒ **机身改写之后必须重新标定 B**；c2/c8（`m=20`，B=20 已是一核一条）对 B 几乎不敏感（机身 1300 时 `B=10` 只 +0.7 分）⇒ **B 旋钮只属于 c1/c7**。
""",
'N2-bd')

# ---- N3 (iii): 用例名实不符
rep("   **(e) 🟢 撤回我自己 2026-11-25 的一次错误降级",
"""   **(d-2) ⚠️ `build/v1032_pc.py` 的 `cells-c4like-dense64` 用例名实不符**：注释写"reproduce h=37"，实际 `half=4` 把 2 万点塞进
   0.005 格点 ⇒ **`h ≫ k` 超稠密档**（`qtile` 实测批量路径覆盖 97.6%、40/40 核），而判题 c4/c5 是 **`h=37 / k=64`**，落在相反区域
   ⇒ **拿它当"判题密度"会得出反向结论**；脚本在冻结区不改，只在各包 `NOTES.md` 留警告。

   **(e) 🟢 撤回我自己 2026-11-25 的一次错误降级""",
'N3-dense64')

# ---- N4 (iv): 第二例
rep("⇒ 必须报插桩执行计数。\n",
"""⇒ 必须报插桩执行计数。
   ⚠️ **第二例**：`v1290-qtile8` 七门全绿（含 `bn=40` 8/8）但**机制触发次数实测 0**、价值 = 0（继承的批量门 `nh >= a.k` 在判题 `h=37 < k=64` 下永不成立；`qtile` 扫 `r` 得翻越点恰在 `h ≈ k`）。
""",
'N4-qtile8')

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)

b1 = os.path.getsize(P)
print('after : %d B, lines %d, vs 63000 = %+d' % (b1, t.count('\n'), b1 - 63000))
for tag, d in E:
    print('  %-11s %+6d B' % (tag, d))
