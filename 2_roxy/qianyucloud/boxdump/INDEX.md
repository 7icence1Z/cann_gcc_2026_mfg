# 千域云 910B2 快照（`boxdump/dump1124.tgz`，2026-11-24 22:2x 拉取）

> 云端**不保留数据**，所以这里存的是「**只存在于云上、且不可从本仓重建**」的那一层：
> 测量台的驱动源码、A/B 脚本、以及全部跑出来的原始日志。
> 二进制产物与 fixture 的 `.bin` **故意没拉**——它们能从这里的源码 + `oracle_x.py` 逐位重建（见下）。

## 1. 里面有什么

| 目录 | 内容 | 为什么必须存 |
|---|---|---|
| `unpacked/rb/bin/*.cpp`（7 份） | `driver2/24/25/26/27/3.cpp` | **箱上量测驱动的源码**。本仓 `build/devlab/harness/h70_shared_driver.sh` 只生成 `driver2.cpp`，`driver3.cpp` 及其余几份是**在箱上改出来的**（`patch3.py`），本地原本没有 |
| `unpacked/rb/bin/*.py`（11 份） | `patch3.py`、`mkfix24{,b,c}.py`、`oracle3.py`、`oracle_x.py`、`contract2{4,6}.py`、`batch24.py`、`cluster24.py` | 造 fixture / 对拍 / 拼输入的工具。`oracle_x.py` 是**精确 `r`** 版（`oracle3.py` 会改写 `r` ⇒ 造不出稀疏 fixture，见 AGENTS §0.0） |
| `unpacked/rb/*.sh`（45 份） | `ab2_*` / `ab3_*` | 每一次箱上 A/B 的**确切命令行**（哪个 fixture、多少 reps、A/B/A 顺序）。复盘"当时到底怎么测的"只能靠它 |
| `unpacked/rb/reports/`（156 份） | `boot.progress`、`*.log`、`*.done` | **全部原始读数**（median/verify/mismatches）。本仓文档里只摘了结论，原始数字在这里 |
| `unpacked/diag799.py` | 落盘对拍脚本（箱上版） | 逐槽比 `got.bin` vs `ref.bin` 的那份；本地 `build/_diag799.py` 是它的远控版 |

## 2. 没拉的东西（**都可重建，不必存**）

| 项 | 体积 | 重建方式 |
|---|---|---|
| CANN 9.0.0 安装树 | 数 GB | `QIANYU.md` §从零重建：`step2_install.sh` |
| `/root/rb/inst/<包名>/{proj,build_out,install}` | 每包 ~50 MB | `python -X utf8 -B build/cloud24_deploy.py cp put build install`（`PKG=<包名>`） |
| fixture 的 `x.bin/y.bin/ref.bin` | 每套 ~10 MB | `oracle_x.py` + `mkfix24c.py`，参数写在 `ab*_*.sh` 里 |
| `driver3` 等二进制 | 25 KB/个 | `g++ driver3.cpp -o driver3`（箱上编译，见 `ab*_*.sh` 头部） |

⚠️ 重建的前提是 **`r` 用精确值**：`$(cat <fixture>/r.txt)`。任何"稀疏 fixture"读数如果 `r` 被 `oracle3.py` 改写过，
那就是顶满 K 的假稀疏（这条踩过整晚，见 AGENTS §0.0 第 4 条）。

## 3. 复现一次 A/B 的最小步骤

```bash
# 本地
python -X utf8 -B 2_roxy/qianyucloud/setup.py <包名>            # 上传 + 装箱编译
python -X utf8 -B build/cloud24_deploy.py cp put build install   # PKG=<包名>
# 箱上（命令模板就在 unpacked/rb/ab3_*.sh 里）
bash /root/rb/ab3_v735_qcells_ncby_n_v814_rowfull.sh
```

## 4. 这份快照的边界

- 它**不是**判题机读数：箱是 48 AIV 的 910B2、判题机是 40 块 ⇒ 核数敏感的旋钮（格数、`blockDim`）**不可照搬**。
- 2026-11-24 22:1x 用户决定**停用真机、闭门推进**（今晚箱上三次"大赢"到判题机全为零：`v741` / `v794` / `v799-dry`）。
  这份快照的作用因此改成**证据保全 + 下次开机不用重建**，不再是每晚的必经环节。
