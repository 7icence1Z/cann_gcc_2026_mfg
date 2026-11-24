# 千域云（qianyucloud）910B2 测量台 —— 连接 · 自检 · 从零重建

> **仓内正式副本 = `2_roxy/qianyucloud/`**（`build/` 在 `.gitignore` 第 9 行，不入库）；
> 本机工作副本同内容在 `build/cloud/`，命令里的路径按所在目录替换即可。

> **一句话**：这是本项目**第二个真机**（第一台是 HiDevLab，已被关闭）。它和 HiDevLab **同一颗芯片**
> （`IT21HMDC_Bin5` / 910B2 / 48 AIV），但**同一 fixture 上快 1.3~1.4 倍**，且**没有 WAF、没有端口代理、有 root**
> ⇒ 从 2026-11-24 起，它就是**主测量台**。
> ⚠️ **它不是判题机拓扑**：判题机 `blockDim = 40`（910B3，20 AIC），这台 48 AIV（24 AIC）。
> cells 臂的格数旋钮对核数敏感 ⇒ **在此台上扫出的格数最优点不能直接照搬到判题机**（要么在 host 里把
> `blockDim` 硬钳到 40 做模拟，要么回判题机单发验证）。
> ⚠️ **云端数据不保存**：每次开机都是干净容器，**上传和下载都要自己做**（见 §5）。

---

## 1. 连接

```bash
ssh -p 40026 root@223.92.35.239        # 密码不入仓，见 .secret/cloud_910b.txt
```

本机（Windows）**不用** OpenSSH 交互口令，统一走 paramiko：

```powershell
python -X utf8 -B build\cloud\np.py run "<命令>" [超时秒]   # 跑一条命令，打印 stdout/stderr/rc
python -X utf8 -B build\cloud\np.py sh  <本地脚本.sh>       # 把脚本整体喂给远端 bash -s（绕开 PowerShell 引号地狱）
python -X utf8 -B build\cloud\np.py put <本地> <远端路径>   # SFTP 上传
python -X utf8 -B build\cloud\np.py get <远端> <本地路径>   # SFTP 下载（结果回收就靠它）
```

- 依赖：`python -m pip install paramiko`（本机已装 5.1.0）。
- 凭据文件 `.secret/cloud_910b.txt`（`host/port/user/password` 四行，已在 `.gitignore` 里）。
- **PowerShell 里绝不要拼带引号的远端命令**：`$`、`;`、`\n` 会被 PowerShell 先吃掉 ⇒ 一律 `np.py sh <脚本>`。

---

## 2. 开箱自检（新实例第一件事，4 条命令）

```bash
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver:$LD_LIBRARY_PATH
npu-smi info                    # 芯片名 / HBM / 温度；不设上面这行会报 libc_sec.so 找不到
npu-smi info -t board -i 0      # Product Name / SN / 固件
ls /usr/local/Ascend/ && cat /usr/local/Ascend/driver/version.info
```

**2026-11-24 实测**（SN `102446370323`，实例 `49dc89bd8b28`）：

| 项 | 值 |
|---|---|
| 芯片 | **910B2**，`Product Name: IT21HMDC_Bin5`，`Chip Count: 1`，HBM 65536 MB |
| 主机 | aarch64，21 vCPU（Kunpeng920），2011 GB 内存，`/` 50 GB（**overlay，重启即失**）、`/model` 7 TB |
| 驱动 / 固件 | npu-smi 25.2.1 / 固件 7.7.0.9.220 |
| CANN | **9.0.0**（`/usr/local/Ascend/cann-9.0.0`，`ascend-toolkit/latest` 指向它） |
| 工具链 | gcc 11.4.0、cmake、python 3.11.15 + numpy 2.4.6、`msopgen`（在 `cann-9.0.0/aarch64-linux/bin`） |
| platform_config | 有 `Ascend910B2.ini`（`SoC_version=Ascend910B2`、`dav-c220-vec/cube`） |
| 计费 | ¥3.58/小时 ⇒ ¥300 ≈ **83 小时**；**用完必须停机** |

> 和 HiDevLab 的差别是 CANN 版本（9.0.0 vs 9.2.1）与**绝对时间**。HiDevLab 已在 11-24 11:3x 被关闭，
> **同 fixture 的跨机对照没来得及做** ⇒ 「HiDevLab 有环境税」只是观察（今晚同一批 cells 臂形状在那边读到
> 900~1200 µs 量级，这边 629 µs），**不作结论**。
> **规矩：从这台开始的读数才是新的绝对基准；跨机器的绝对时间不许直接比，只许比同机器内的 A/B。**

---

## 3. 从零重建测量台（干净实例 → 能跑，两条命令 + 一次编译）

> 所有中间态都在 `/root/rb/`：`bin/`（driver2 + oracle）、`inst/<包名>/`（源码 + proj + install）、
> `bins/<tag>/`（fixture）、`reports/`（进度与结果）。

### 3.1 上传包并编译安装（约 80 s，自分离跑）

```powershell
python -X utf8 -B build\cloud\setup.py v735-qcells-ncby-n
#   → 传 op_kernel/{radius.cpp,radius_tiling.h,tiling_key_radius.h} + op_host/radius.cpp 到
#     /root/rb/inst/<包名>/src/，并拉起 /root/rb/boot.sh（msopgen gen → build.sh → 装 run 包）
python -X utf8 -B build\cloud\np.py run "cat /root/rb/reports/boot.progress"
```

`boot.progress` 正常长这样：

```
=== boot start 03:32:28 ===
gen rc=0 (proj=/root/rb/inst/v735-qcells-ncby-n/proj)
build 1 ok / BUILD_RC=0
=== boot done 03:33:39 ===
```

### 3.2 装 run 包 + 编测速驱动

```powershell
python -X utf8 -B build\cloud\np.py sh build\cloud\step2_install.sh
```

它做三件事：装 `proj/build_out/*.run` 到 `inst/<包>/install/`（**包名是 `custom_opp_ubuntu_aarch64.run`**，
不是换欧拉那套）、从 `build/devlab/harness/h70_shared_driver.sh` 生成并编译 **driver2**（24 560 B，
`/root/rb/bin/driver2`，只链 `libcust_opapi`，**不带 rpath**，靠环境变量选变体）、装 `oracle3.py`。

### 3.3 造 fixture + 测

```powershell
python -X utf8 -B build\cloud\np.py put build\cloud\oracle_x.py /root/rb/bin/oracle_x.py
python -X utf8 -B build\cloud\np.py put build\cloud\m.sh /root/rb/m.sh
python -X utf8 -B build\cloud\np.py run "bash /root/rb/m.sh"        # 自分离
python -X utf8 -B build\cloud\np.py run "cat /root/rb/reports/m.progress"
```

跑一个形状的手工版本（可任意改 shape）：

```bash
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh
V=/root/rb/inst/v735-qcells-ncby-n; I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64:$LD_LIBRARY_PATH
B=/root/rb/bins/x1; mkdir -p $B
python3 /root/rb/bin/oracle_x.py 6000 64 20000 2 0.126 $B fp32   # m K n D r outdir dtype
/root/rb/bin/driver2 6000 64 20000 2 $(cat $B/r.txt) 40 $B fp32    # m K n D r reps bindir dtype
```

驱动输出一行：`... rc=0 verify=PASS mismatches=0/768000 TIMING n=40 kernel_us median=629.020`。

---

## 4. 首批基线读数（2026-11-24 03:39，v735 = 判题榜最高分那个内核）

| tag | D | dtype | k | n | m | r | 命中率 | median µs |
|---|---|---|---|---|---|---|---|---|
| `pipe_dense` | 2 | fp32 | 64 | 20000 | 6000 | 2.0 | 100%（顶满 K） | **629.02** |
| `pipe_sparse` | 2 | fp32 | 64 | 20000 | 6000 | 0.126 | **15.3%** | **378.68** |
| `c5_sparse` | 3 | fp16 | 64 | 61440 | 5100 | 0.1 | 0.4% | **399.28** |
| `c5_dense` | 3 | fp16 | 64 | 61440 | 5100 | 0.5 | 47.4% | **576.98** |

**四条全部 `rc=0` / `verify=PASS` / `mismatches=0`（fp16 也是 0）** ⇒ 两件事被钉死：
1. 此前 fp16 一片 `MM`（c5m13 mm=4478、c5m51 mm=18402）**不是内核 bug**，是 `oracle3.py` 会改写 r
   并把新 r 写进 `r.txt`、而我的脚本仍传旧 r ⇒ **半径不一致**。fp16 语义一直是好的。
2. 密度是**真变量**：同一份输入，cells 臂 dense/sparse = **1.66×（D=2）/ 1.44×（D=3）**，
   所以「在 r=2.0 的 fixture 上快」与「在判题机上快」是两件事（v741 就是死在这上面：真机 k8k 快 2.35×、判题机反而 −1.58 分）。

判题机对照（同日 `tbest` 口径，v735 实发读数）：c4 **636.3** µs、c5 **312.7** µs。
本台 c5 形状在 0.4% 命中时 399.28 ⇒ 判题机的 c5 比本台**再快 1.28×**（更少命中或更小 m），
⇒ 判题机 c5 的 m 很可能在 **4000~4500**、而不是我一直用的 5100；c4 的 m 同样应下调。

---

## 5. 数据不持久 —— 每次开机都要做的四件事

1. **上传**：`setup.py <包>`（每个要测的包一次）+ `oracle_x.py` / `m.sh`（一次）。
2. **重编**：`boot.sh` 已在 `setup.py` 里自动跑；但**驱动**要重编（`step2_install.sh`，约 20 s）。
3. **回收**：跑完立刻把结果拿回来，否则停机即丢：
   ```powershell
   python -X utf8 -B build\cloud\np.py get /root/rb/reports/m.progress build\cloud\out\m_<日期>.progress
   ```
4. **停机**：¥3.58/h，挂着就是烧钱；¥300 ≈ 83 h。

---

## 6. 坑（都踩过）

| 症状 | 原因 | 处置 |
|---|---|---|
| `npu-smi: libc_sec.so: cannot open shared object file` | 没设 `LD_LIBRARY_PATH` 指向 `driver/lib64` | 见 §2 第一行 |
| `NO RUN PACKAGE` / 装不上 | 包名是 `custom_opp_ubuntu_aarch64.run` | `glob build_out/*.run`，别写死 openEuler |
| `driver2` 报 `libcust_opapi.so: cannot open` | 没设 `ASCEND_CUSTOM_OPP_PATH` / `LD_LIBRARY_PATH` | 见 §3.3 三行 export |
| `verify=FAIL` 且 MM 成千上万 | oracle 半径 ≠ 驱动半径；或 fp16 用了 oracle3 | 一律用 `oracle_x.py`，并用 `$(cat $B/r.txt)` 传 r |
| 「稀疏」fixture 其实顶满 K | `oracle3.py` 的 r 网格下限是 **0.5**，造不出稀疏 | 用 `oracle_x.py`（精确 r） |
| 后台任务日志 `Permission denied` | `setsid nohup` 之前目录还没建 | 自分离分支里先 `mkdir -p` |
| PowerShell 报 `参数列表中缺少参数` | 远端命令里的引号被 PS 吃了 | `np.py sh <脚本>` |

---

## 7. 这台台子能回答 / 不能回答的问题

**能**：任何"两个变体谁快、快多少"的 A/B（同机器、同 fixture、同驱动）；语义回归（`verify`）；
`soc=910b2` 的真实编译与 `507035` 类崩溃复现；密度敏感性、格数、NB、门槛阈值的扫描。

**不能**：判题机的绝对时间（拓扑不同 + 数据不同）；`blockDim=40` 下的最优点（除非在 host 里硬钳 40 再测）；
判题机的真实 fixture（我们只能造形状）。

**当前用途（2026-11-24 起）**：① 把 cells 臂的 per-query 成本在 15% 命中率下拆开（关取出 / 关写回探针）；
② query-tile 向量化的 A/B（两个臂在三种密度下都比）；③ 所有候选在**发炮前**都必须在这里过一遍
`r ∈ {0.1, 0.126, 2.0}` 三点，避免再出 v741 那种「真机赢、判题机输」。
