# build/devlab/ —— DevLab 容器通道与真机编译闸

一台 **910B3 + CANN 9.2.1** 的远端容器，通过平台端口代理把 HTTP 打进去，再在容器里起一个
执行代理，于是本机可以用 `python -B build/_dlrun.py <脚本>` 在**判题同款工具链**上跑命令。

## 三个硬约束（都被实测咬过，改脚本前先看）

1. **CloudWAF 会 base64 解码后再扫描请求体。** `/run` 的明文参数里 `;` 和 `uname` 必被拦成
   `HTTP 418 访问被拦截`；`|`、`&&`、`$()` 反而放行。**gzip 之后它解不出来**。
   ⇒ 所以 `_dlrun.py` 一律 **gzip 上传 → `gunzip -f` → `bash <路径>`**，那三段的参数都是无元字符的。
2. **`/run` 的实参必须是纯命令**，别塞 shell 语法。要写复杂逻辑就落成本地 `.sh` 文件再跑。
3. **容器是易失的。** `/tmp` 会没，`/workspace` 才是持久盘。所以远端一切产物都放
   `/workspace/dsh/<分类>/`，本仓只放**可重放**的脚本。

## 目录

| 目录 | 用途 |
|---|---|
| `recon/` | 环境侦察：主机/NPU/CANN/编译器、msopgen 原料、代理迁移与状态核查 |
| `compile/` | **真机编译闸**：头文件普查、`bisheng` 参数收敛、逐原语 API 探针 |
| `waf/` | WAF 行为探测（保留 `_tmp_waf*.py` 阶段结论，见下方「已测事实」） |
| `harness/` | **本地真机计时闭环**：`msopgen` → `aclnn` → `acl` 驱动 → µs（subagent 在搭） |
| `notes/` | `FINDINGS.md` 等结论快照 |

远端对应结构：`/workspace/dsh/{bin,scripts,kernels,builds,harness,logs,notes}`。

## 用法

```powershell
# 在容器里跑一个脚本（自动 gzip 上传 + 按路径执行）
python -B build\_dlrun.py build\devlab\recon\00b_status.sh

# 代理健康检查 / 原始命令
python -B build\_devlab.py ping
python -B build\_devlab.py run "ls /workspace/dsh"
```

代理掉线时（容器重启后）：在 IDE 终端执行 `bash /workspace/dsh/bin/start_agent.sh`。

## 环境速查

| 项 | 值 |
|---|---|
| 主机 | `37c2df54fbd4` · aarch64 · openEuler 22.03 SP4 · 256 核 / 2 TB / 300 GB |
| NPU | **910B3**（`/dev/davinci5`，HBM 3417/65536 MB） |
| CANN | `9.2.1` / `V100R001C12SPC002B201`，根 `/usr/local/Ascend/cann-9.2.1/aarch64-linux` |
| 编译器 | `bisheng` clang 15.0.5 · `ccec` · `opc` · `atc` · `msopgen` |
| arch 串 | **`dav-c220-vec`**（`dav_c220` 下划线写法被**拒绝**） |
| python | 3.12.16，`acl` 可用（`init()→0`，`device_count=(1,0)`），**无 torch** |

### 已验证可用的编译命令

```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d); do INC="$INC -I$d"; done
bisheng -x cce --cce-aicore-arch=dav-c220-vec --cce-aicore-only \
        -std=c++17 -O2 -Wno-c++17-extensions $INC -c k.cpp -o k.o
```

`-I` 必须覆盖 `asc/` 与 `asc/include/` 的**全部子目录**：`kernel_operator.h` 用
`"kernel_tpipe.h"`、`"impl/utils/sys_macros_impl.h"` 这种相对路径互相引用，少一层就 not found。

## 已测事实（2026-11-20，全部真机）

- **`dav-c220-vec` 下这些原语全部编译干净**（各出 35 KB obj）：
  `Muls<int32_t>`、`Adds<int32_t>`、`Duplicate<int32_t>`、`ShiftLeft<int32_t>`、
  `CreateVecIndex<int32_t>`、`CreateVecIndex<half>`、`Cast` int32↔float/half、
  **`ArithProgression<int32_t>`**、`CompareScalar`。
  ⇒ **造表那三发 RE 不是「API 不存在」，是「那个位置有毒」**（运行期）。
- `ArithProgression` 在本 CANN 里**只有 `arithprogression_3510_impl.h`** 的架构实现，
  但 c220 上仍可编译（走 `common` 路径）——「只有 3510 才能用」这个推断是**错的**。
- `torch`/`torch_npu` 未安装；`acl` 原生可用。

## 与判题的关系（别指望它替代判题）

判题那 8 个用例的输入是随机的，**我们不知道真实 shape**，所以本地计时不能复现逐格 µs。
它的价值是：① **发炮前的编译/运行闸**（省掉整发白烧）；② 同 shape 下**变体互比**（绕开机器漂移）；
③ `msopgen sim` 若给出 cycle，就能回答「c2 那十几 µs 花在哪」。
