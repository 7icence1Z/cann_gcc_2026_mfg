# SCOPE · 你的写权限边界（这是硬约束，不是建议）

你在仓库 `D:\cann_gcc_2026_mfg`（Linux 上路径可能不同，以下都用仓库相对路径）里工作。

**2026-11-20 起改为「轻量交接」**：不再要求你把一切都塞进 `handoff/gpt/`。你可以直接生成新变体包落到
`ops/radius/`，也可以写分析脚本。代价只有一条——**你那边没有真机、没有判题额度，所以任何"已验证/已测/实测"
字样都是造假**，必须写成预期并标 `[UNVERIFIED]`。

## 一、你可以做什么

| 动作 | 允许 |
|---|---|
| 读仓库里的**任何**文件（源码、文档、台账、日志、题目原文） | ✅ |
| 在 **`handoff/gpt/`** 里新建 / 修改 / 删除文件 | ✅ 自由 |
| **新建**变体包 `ops/radius/vNNN-<短名>/`（从基线包整目录复制，再改） | ✅ |
| **新建**分析脚本 `build/<你的名字>_*.py` / `build/<你的名字>/*` | ✅ |
| 跑 `handoff/ours/04_sandbox/suite.py` 之类的**本地只读脚本**（会写 `_out/` 临时文件） | ✅ |

新建变体包的硬要求：
1. 目录名接着当前最大号往后编（现到 `v385`），**不许复用/覆盖**已有目录名；
2. 必须带 `NOTES.md`，写清四件事：**血统包名**（md5）、**唯一变量**（具体到文件与行）、
   **为什么不是已封方向**（查 `AGENTS.md` 的 ⛔ 清单）、**预期增益 + 判据**；缺 `NOTES.md` 会被记 WARN；
3. 包内 `NOTES.md` **只许引用自己这一炮的 sid**；没发过炮就写「未发」，不许借别人的 sid（会污染我们的台账）。

## 二、你**不许**做什么

1. **不许修改、删除、移动任何已存在的文件**（哪怕你认为它过期了）。允许的只有"新增"。
   具体冻结：`ops/radius/v373-ntab`、`ops/radius/` 里所有已存在包、`data/`、`tools/`、`docs/`、`refs/`、
   `AGENTS.md`、`build/` 里既有脚本、`handoff/ours/`。
2. **不许 `git add` / `git commit` / `git commit --amend` / `git merge` / `git rebase` / `git checkout -b` /
   `git reset` / `git stash`。** 不许动 HEAD、不许动分支、不许 push。历史由我们验收后统一写。
3. **不许声称实测**。没有 NPU、没有判题额度 ⇒ 时间/体积/收益一律标 `[UNVERIFIED]`，并给出依据与反证条件。
   仿真脚本（`suite.py` / hostsim）只能证明**语义**，证明不了**性能**——别混。
4. **不许改 `handoff/ours/`**（那是我们的材料，改了证据链就对不上）。
5. **不许读 `.secret/`、`_aclout/`**（凭据与本地权限诊断产物，与任务无关）。
   `build/refs_jsonl/` 有 236 MB 外部语料，只有一个文件，**不要打开**（没有你要的信息）。

## 三、为什么这么定

- 允许你直接产出变体包，是为了省掉「patch → 我们手工套用 → 再验」这一轮往返；
  真正的闸门不是目录，而是**我们的发炮门禁**（本地 `_suite_vec.py` → devlab 真机编译 → OUTBIN 对拍 → 才发炮）。
- 这个仓库是比赛的**唯一真相源**：`tools/cannjudge.py` 能真的提交、`build/shotlog.tsv` 是 173 炮的台账。
  一次误改会让读数对不上历史，**比没有建议更糟**。

## 四、自检（随时跑，交付前必跑）

```bash
python -B handoff/gpt/tools/check_scope.py --check
```

期望输出 `RESULT: SCOPE OK`。它会比对 `handoff/gpt/BASE.json`（交接时拍的快照），报出：
HEAD/分支变化、既有 tracked 文件被改被删、允许区之外的新增。**报 FAIL 就整份退回。**

## 五、交付形态

```
handoff/gpt/report/REPORT.md        报告（格式见 handoff/ours/05_report_format.md）
handoff/gpt/patches/NN_<名字>.patch 可选：小改动给 unified diff（`git apply --check` 能过）
ops/radius/vNNN-<短名>/             新变体包（自带 NOTES.md）
build/<你的名字>_*.py               可选：分析脚本
```

报告里每个动作必须给出：血统 md5、唯一变量、预期增益（标 `[UNVERIFIED]`）、**反证条件**（什么读数出现就说明你错了）。
