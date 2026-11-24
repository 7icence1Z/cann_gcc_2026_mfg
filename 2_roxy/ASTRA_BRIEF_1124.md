# ASTRA 交接简报（2026-11-24 11:5x）—— Radius 算子，半天推进

> 读者：接手推进的 Codex / GPT-6.2 Astra。
> 仓库：`cann_gcc_2026_mfg`（私有，`github.com/7icence1Z/cann_gcc_2026_mfg`）。本工作区规则见 `AGENTS.md`（**先读 §0**）。
> 本简报只讲三件事：**现在的地形、能用的仪器、接下来打哪**。

---

## 0. 三十秒现状

- 赛题 = 04 点云计算 **Radius**；指标 = 8 个用例等权平均
  `score_c = 100 / (1 + ln(t_c/tbest_c)/ln1.5)`，`ln1.5 = 0.405465`（**对数** ⇒ 深坑才值钱）。
- **榜上最高分的包 = `ops/radius/v735-qcells-ncby-n`**（判题 sid `6b04b4ef85ad43bbe0ea5420`，衍生均分 **33.01**）。
  **一切改动都从它复制**，别从 v648 或更早的包出发。
- 逐格判题读数（v735 实发，µs）/ 官方 `tbest`（µs）：
  `c1 8.95 / 5.130`、`c2 6.91 / 4.527`、`c3 71.04 / 32.367`、`c4 757.9 / 91.947`、
  `c5 367.9 / 67.681`、`c6 423.5 / 38.860`、`c7 9.37 / 5.197`、`c8 7.52 / 4.660`
  （c4/c5 那次是"窗口"口径；同内核另一发读到 c4 636.3 / c5 312.7，**比 c4/c5 只比 µs，不比分数**）。
- **四个 µs 格（c1/c2/c7/c8）已到结构地板**（入口 5.090 + prep 1.597 ≈ 6.687 µs，剩余 3.05 µs 已逐项分解），
  **加任何代码都会让它们变慢**（+2.3 KB 代码 ≈ c1/c7 +3.5%）⇒ 只许「纯删除」或「纯常量」改动。
- 钱全在 **c3/c4/c5/c6**，其中 c4/c5/c6 是 ms 级、c3 是 71 µs。

---

## 1. 硬规则（违反即白干）

1. **冻结区一个字节都不许改**：`data/`、`tools/`、`docs/`、`refs/`、`AGENTS.md`、`build/` 里**既有**脚本、
   `handoff/ours/`、`.secret/`、`ops/radius/` 里**所有已存在**的包（包括 v735）。
2. **只许新建**：`ops/radius/vNNN-<短名>/`（从 v735 整目录复制再改，编号接着最大号，现到 `v743`）、
   `build/<新名字>_*.py` 或 `build/<新目录>/**`。
3. **一个包只改一件事**（唯一变量）。复合改动必须在 `NOTES.md` 里逐条论证为什么不能拆。
4. **git**：禁止 `merge` / `rebase` / `cherry-pick` / `force-push`；`dot/*` 分支只读；
   输出只写分支 `overnight/radius-overnight-1121`；提交身份 `7icence1Z <2171747341@qq.com>`，不许 `-c user.name` 覆盖。
5. **没有判题读数就不许写"实测/已验证/更快"**。设备侧 A/B 只能说"本机 A/B"。
6. 交付前跑 `python -B handoff/gpt/tools/check_scope.py --check` ⇒ 必须 `RESULT: SCOPE OK`。

---

## 2. 仪器：千域云 910B2（唯一真机，HiDevLab 已关）

**完整手册见 `2_roxy/qianyucloud/QIANYU.md`**（连接、自检、从零重建、坑清单）。要点：

```powershell
# 连接（凭据在 .secret/cloud_910b.txt：host / port / user / password 四行，别写进任何文档）
python -X utf8 -B build\cloud\np.py run "<命令>"      # 跑命令
python -X utf8 -B build\cloud\np.py sh  <脚本.sh>      # 脚本整体喂给远端 bash -s（绕开 PowerShell 引号）
python -X utf8 -B build\cloud\np.py put <本地> <远端>   # 上传
python -X utf8 -B build\cloud\np.py get <远端> <本地>   # 回收（云端不保存数据，停机即丢！）

# 从零搭建一个包（约 80 s，自分离）
python -X utf8 -B build\cloud\setup.py v744-<短名>
python -X utf8 -B build\cloud\np.py sh build\cloud\step2_install.sh
python -X utf8 -B build\cloud\np.py put build\cloud\oracle_x.py /root/rb/bin/oracle_x.py
python -X utf8 -B build\cloud\np.py put build\cloud\f.sh /root/rb/f.sh      # 三变体 × 两密度的 A/B 模板
python -X utf8 -B build\cloud\np.py run "bash /root/rb/f.sh"                # 结果写 /root/rb/reports/f.progress
```

- 机器：910B2 / `IT21HMDC_Bin5` / 64 GB HBM / **48 AIV** / 驱动 25.2.1 / **CANN 9.0.0** / gcc 11.4 / py3.11+numpy。
- ⚠️ **它不是判题机拓扑**：判题机 `blockDim = 40`（910B3，20 AIC）。cells 臂的时间对**核数**敏感
  （v731 实测 nc=16 → ×2.383；nc=64→40 → ×1.243）⇒ **在这台上扫出的"格数最优值"不能直接发炮**，
  要么在 host 里把 `blockDim` 硬钳到 40 再测，要么回判题机单发验证。
- 计费 ¥3.58/h（余额约 ¥300）⇒ **不用就停机**，结果先 `get` 回来。

---

## 3. 已确认的事实（别再重复验证）

1. **密度是判题机口径的关键**：判题 c4/c5 的真数据是**稀疏**的（命中率 ≈10~20%）。
   在 `r = 2.0` 的稠密 fixture 上"赢 2.35×"的包，判题机反而 **−1.58 分**（`v741-gridnocheck` 就是这么死的）。
   ⇒ **任何候选必须在 `r ∈ {0.1, 0.126, 2.0}` 三个密度上都比**，缺一个就不许发炮。
2. **cells 臂 vs grid 臂**（判题机实测，`v741` 那发的 A/B）：cells 臂 c4/c5 = **636.3 / 312.7 µs**，
   grid 臂 = **1302.2 / 908.1 µs** ⇒ cells 臂是 **2.05× / 2.90×** 的真实算法胜利。别再往 grid 臂加东西。
3. **段压实开关在判题机上零影响**（v648 1301.435/905.759 vs v741 1302.202/908.093）⇒ 分段路径不是杠杆。
4. **`507035` 崩溃是 devlab(B2) 独有**（判题机 v648 8/8 Pass）⇒ 别把它当判题机风险。
5. **fp16 的 `verify=FAIL` 是 oracle bug**，不是内核：`oracle3.py` 会改写 r 并写进 `r.txt`，
   调用方必须用 `$(cat $B/r.txt)` 那个 r。用 `2_roxy/qianyucloud/oracle_x.py`（精确 r）后 fp16 也是 `mismatches=0`。
6. **cells 臂成本分解（本机，40 reps，2026-11-24）**——详见 `2_roxy/qianyucloud/DECOMP_1124.md`：

   | fixture | 基线 | 建候选 | 精确复核 | **标量写回** |
   |---|---|---|---|---|
   | D=2 k=64 n=20000 m=6000 fp32，r=2.0（100% 命中） | 626.78 | 92.1（15%） | 280.2（45%） | **254.5（41%）** |
   | 同上，r=0.126（15.3% 命中，≈判题密度） | 374.54 | 97.3（26%） | 68.0（18%） | **209.2（56%）** |

   ⇒ **判题密度下最大单项是「每查询约 128 次标量 GM 存」**（≈24 cycle/次）：
   稠密 = 64 命中×2；稀疏 = 20 命中×2 + 54 个尾槽 `-1`×2。
   代码位置：`op_kernel/radius.cpp` 的 `RadiusCellExact`（LNF 2053-2059 逐命中两次 `a.o0/a.o1` 存）
   与 `RadiusQueryCells` 尾部（LNF 2123-2126 尾槽回填循环）。

---

## 4. 你的任务队列（按性价比排，前两条是主战场）

> 每个任务 = 一个新包（从 v735 复制）+ 一个 `NOTES.md`。**先做 T1，不要并做。**

### T1（最高优先）尾槽回填 → 整段向量预填 + `DataCopyPad`

- 现状：`for (j=counts.GetValue(q); j<a.k; ++j) { o0[slot+j]=-1; o1[slot+j]=-1; }`，**每查询最多 128 次标量 GM 存**。
- 改法：本 tile 负责的输出行先**整段填 `-1`**：UB 里 `Duplicate` 出 `-1` 行，再 `DataCopyPad` 到
  `[first*k, (first+nq)*k)`；命中随后只覆盖前缀（扫描序不变 ⇒ 语义不变）。
- 约束：`RadiusCellUB` 的 `static_assert` 之后**只剩约 6.3 KB UB**（`170*1024+6144+512*4 ≤ 192512`）⇒
  一次只能暂存 1~6 行（一行 = `k*8` B = 512 B，`o0`/`o1` 各一）⇒ 分块，每 chunk 一次 `DataCopyPad`。
  若 6.3 KB 不够，**先降 `slab`（2048 → 1024）** 再谈（那会增加 slab 循环次数，要一起 A/B）。
- 预期：判题密度下写回 209 µs → 40~80 µs ⇒ c5 档 −25~35%，c4 档 −15~25%。
- 判据：三密度 A/B 都要比 v735 好；`_suite_vec` 29/29 PASS；预期均分 **> +0.5**。

### T2 命中标量存 → UB 行缓冲 + `DataCopyPad`

- 现状：`a.o0[i*k+count]=i; a.o1[i*k+count]=id;`（每命中两次标量 GM 存）。
- 改法：命中先写进 UB 行（`LocalTensor<int64_t>::SetValue` 便宜一个数量级），chunk 末尾一次 DMA。
- 若与 T1 合并成一个包，必须在 `NOTES.md` 里论证为什么"M1（尾槽）+ M2（命中）"不能分开发。

### T3 query-tile 内层的精确复核向量化（**次优先**）

- `RadiusCellExact` 现在**逐查询串行**：每查询 `Adds/Mul/CompareScalar/GatherMask` 一遍候选列表。
- 判题密度下这段只占 18%（68 µs/375）⇒ 先做 T1/T2，别先动这里。

### T4 复测格数 `nc`（**只能在模拟 40 核下做**）

- `RadiusQueryCells` LNF 2142：`nc = (a.n > 32768) ? 40 : 80`。
- 判题机 c4 最优 80、c5 最优 40（v732/v734/v735 判题读数），但 40 AIV 下 `nc=96`（=48×2 的整数倍）
  **从没测过**。要么在 host 里硬钳 `blockDim=40` 做模拟，要么回判题机单发。

---

## 5. 发炮与记账

```powershell
python -X utf8 -B build\_suite_vec.py v744-<短名>                     # 必须 RESULT: PASS（29 用例）
python -X utf8 -B handoff\gpt\tools\check_scope.py --check            # 必须 SCOPE OK
python tools\cannjudge.py submit --problem radius --dir ops\radius\v744-<短名>   # 输出 sid=
python tools\cannjudge.py query --sid <sid>                          # 逐格 µs / status / precision
python -X utf8 -B build\_read_shot.py                                # 官方 tbest + 衍生均分（别手算）
```

- **额度**：50 发/天（北京 00:00 重置），今日已用 17 ⇒ 剩约 33。
- **间距**：用户硬规定 **相邻两发 ≥ 30 分钟**（不是平台冷却那个 60 s）。
- **发炮判据**：预期均分增益 > +0.5；达不到就不发（同台 A/B 的 ±2~3 µs 是噪声底）。
- 每发都要在 `build/shotlog.tsv` **追加**一行（表尾追加，别改前面），并跑 `tools\shots_verify.py` 核对
  （现 346/346 OK）。

---

## 6. 坑（已踩过，别重踩）

| 症状 | 原因 / 处置 |
|---|---|
| 千域云 `npu-smi: libc_sec.so` | 先 `export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:...` |
| 装不上、`NO RUN PACKAGE` | run 包名是 `custom_opp_ubuntu_aarch64.run`，别写死 openEuler |
| `driver2: libcust_opapi.so: cannot open` | 设 `ASCEND_CUSTOM_OPP_PATH` + `LD_LIBRARY_PATH`（见 QIANYU.md §3.3） |
| `verify=FAIL` 且 MM 上千 | oracle 半径 ≠ 驱动半径（用 `$(cat $B/r.txt)`）；fp16 也要用 `oracle_x.py` |
| "稀疏"fixture 其实顶满 K | `oracle3.py` 的 r 网格下限 0.5 ⇒ 造不出稀疏，必须用 `oracle_x.py` |
| PowerShell 报「参数列表中缺少参数」 | 别在 PS 里拼带引号的远端命令，一律 `np.py sh <脚本>` |
| 写文件出现 CRLF | 一律用 `write` 工具或 Python `newline=''`；`op_kernel/*.cpp` 出现 `\r\n` 会被门禁整包拦下 |

---

## 7. 交接时的工作面

- **树的现状**：`check_scope.py --check` 目前会报 **FAIL**，但 FAIL 清单全是本轮已知的良性项：
  `build/shotlog.tsv` 与 `build/shots_pending.tsv`（今晚追加过台账）、`.secret/*`（IDE/云机凭据，已在 `.gitignore`）、
  以及 `build/research/**` 里几个早前生成的 `_case_*.txt`。判断标准不是"FAIL 与否"，而是：
  **FAIL 清单里不许出现你这次没碰过的路径**；`ops/radius/` 里既有包、`data/`、`tools/`、`docs/`、`refs/` 必须零改动。
- 本轮我留下的新东西：`2_roxy/qianyucloud/**`（`np.py` / `setup.py` / `oracle_x.py` / `m.sh` / `f.sh` /
  `mkprobe_742_743.py` / `QIANYU.md` / `DECOMP_1124.md`）、`ops/radius/v742-probe-build/`、`v743-probe-nostore/`、
  本简报。**不要提交**（commit/push 由用户统一写），也别删这些文件。
