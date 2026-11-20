# 真机跑测闭环（HARNESS READY）—— 怎么给**任意一个包**量真机时间

> 状态：**已跑通**（2026-11-20 05:33，DevLab 910B3，CANN 9.2.1）。
> 一条链：`上传源码 → msopgen 造工程 → bash build.sh → 私有 install → g++ 编 acl-only driver → aclnn 调用 → numpy 逐元素对 → 30 次取 median/min`。
> **全程不用 torch。判题用的那 4 个文件原样编译**（`op_host/*.cpp`、`op_kernel/*.cpp`、`op_kernel/*_tiling.h`、`op_kernel/tiling_key_*.h`）。

---

## 1. 它能回答什么

| 问题 | 用法 |
|---|---|
| **这个包在真机上会不会崩？** | 跑一次，`RUN rc=…` 就是 rt 错误码（507035 / 507053 / 507057 …） |
| **它的输出对不对？** | `verify=PASS mismatches=0/2mK`，oracle 是独立 numpy |
| **它快多少？** | `TIMING … median=… min=…`，µs，只计一次 launch |
| **某个 shape 上快多少？** | 换 argv 里的 `m K n D r`，或跑形状扫描 |

---

## 2. 目录约定（用户硬规矩，别再共用目录）

```
/workspace/dsh/variants/<变体名>/
    pkg.tar.gz     h60_upload.py 传上去的源码包
    src/           解包后的 4 个文件（原样，md5 与 ops/ 一致）
    proj/          msopgen 生成的工程（build.sh 在这）
    proj/build_out/custom_opp_openEuler_aarch64.run
    install/       私有 opp 安装目录（装包会互相覆盖 ~/Ascend/latest ⇒ 必须私有）
    run/           driver.cpp + driver + *.bin（oracle 产物）
    logs/          gen.log / build.log / build.done / install.log
    MD5.txt        op_kernel/radius.cpp 的 md5 = 读数认账用的那一行
```

**装包会互相覆盖** `~/Ascend/latest/vendors/customize` ⇒ 一次只装一个，或者每次跑前 `source <自己那个 install>/vendors/customize/bin/set_env.bash`。

---

## 3. 照抄就能用：给一个**新包**量一次

假设包名 `v374-vecidx`（在本仓 `ops/radius/v374-vecidx/`）。

```powershell
# ① 上传源码（4 个文件，自动 gzip + 4 KB 分片，绕开 8 KB 上传上限）
C:\Python314\python.exe -B build\devlab\harness\h60_upload.py v374-vecidx

# ② 造工程 + 覆盖 4 个文件 + 后台启动 build.sh（~60 s，超过 proxy 单次 HTTP 上限）
#    h65_build_v374.sh 里只有两行：export VAR_ROOT=... ; bash /workspace/dsh/scripts/h61_build_real.sh
C:\Python314\python.exe -B build\_dlrun.py build\devlab\harness\h65_build_v374.sh 200

# ③ 轮询到 BUILD_RC=0（重复跑到 DONE）
C:\Python314\python.exe -B build\_dlrun.py build\devlab\harness\h63_poll_build.sh 120
```

`h63_poll_build.sh` 默认看 `v373-ntab`；看别的包时把 `V=` 那一行改成新路径（或在本地复制一个 `h63b_*.sh`）。
**判成功的唯一标准**：`BUILD_RC=0` **且** `proj/build_out/custom_opp_openEuler_aarch64.run` 存在（`rc=0` 但没有 `.run` 是伪成功）。

```powershell
# ④ 私有安装（打印 libcust_opapi.so / liboptiling.so / kernel .o 的 md5）
C:\Python314\python.exe -B build\_dlrun.py build\devlab\harness\h64_install.sh 200

# ⑤ 跑一个 shape：<variant> <m> <K> <n> <D> <r> [reps]
#    h62_run_real.sh 里 V 默认 v373-ntab，改第一行即可
C:\Python314\python.exe -B build\_dlrun.py build\devlab\harness\h62_run_real.sh 280
```

输出长这样（第一行是认账行，**没有 MD5 的读数不算**）：

```
VARIANT=v373-ntab MD5=7cb9b829557423c8f0d011d845853aca
shape m=20 K=16 n=2048 D=2 r=2 reps=30 dtype=fp32
RUN rc=0 SUCCESS verify=PASS mismatches=0/640
TIMING n=30 kernel_us median=34.600 min=25.260 mean=31.975 max=54.820
```

---

## 4. 基线读数（**同一时刻同一台机器**，`v373-ntab`）

| shape | dtype | verify | median µs | min µs | mean µs |
|---|---|---|---|---|---|
| `m=20 K=16 n=2048 D=2 r=2` | fp32 | PASS 0/640 | **34.600** | 25.260 | 31.975 |

**读法**：`min` 是干净信号（设备与其他 agent 共享 ⇒ median 会被别人抬起来）；`median` 报账时照写，但**跨包比较请两个包背靠背重测**，不要拿这里的数与几小时后的数比。

---

## 5. 计时口径（写进任何结论里都必须带这句）

- 计时点：`aclrtRecordEvent(e0, stream)` → `aclnnRadius(ws, wsSize, exec, stream)` → `RecordEvent(e1)` → `SynchronizeEvent(e1)` → `aclrtEventElapsedTime`。
  ⇒ **只计 `Radius` 这一个 kernel 的 device 时间**；不含 host 侧建 tensor、H2D、首次 `GetWorkspaceSize`、`aclInit`。
- 预热 5 次丢弃，正式 `reps=30`（可传 argv）。
- `aclSetAclOpExecutorRepeatable(exec)` 让 executor 可重复 launch（否则第二次起会报错或重新建 executor）。
- 报 `median / min / mean / max` 四个数，别只报一个。

---

## 6. 六个已经踩过的坑（都已在脚本里修好，别再踩）

1. **上传上限 ≈8 KB/请求**（超了 `HTTP 500` + HiDevLab 403 页）。→ `h60_upload.py` 自动 4 KB 分片 + 远端 `cat` 拼包并**校验字节数**。98 KB 的 kernel 实测 ~10 片。
2. **`bash build.sh` 要 ~60 s**，超过 port proxy 的单次 HTTP 上限（`HTTP 504`）。→ 一律 `setsid nohup … &` + 轮询 `logs/build.done`。
3. **不 `source <install>/vendors/customize/bin/set_env.bash` 就跑**，`aclnnRadius` 报
   `rc=161001 EZ1009 "SoC version ascend910b verification failed / binary_info_config.json 加载失败"`。
   **那是找不到 opp 包，不是 SoC 名不匹配**（`AddConfig("ascend910b")` 是对的）。→ `h62` 里先 source 再跑，并 export `ASCEND_CUSTOM_OPP_PATH`。
4. **`msopgen compile` 是 legacy 布局，别用**；一律 `bash proj/build.sh`（CMAKE）。
5. **容器是临时的**：每个动作都得是仓里的可重跑脚本；远端只放产物。
6. **中文注释的 `.cpp` 不要用 PowerShell 字符串拼**（反引号/GBK 会毁文件）；一律 `write` 工具或 Python `newline='\n'` 生成，上传前 `h60_upload.py` 会把 `\r\n` 归一成 `\n`。

---

## 7. 已知边界

- 只支持 `dav-c220`（910B3）。`-c ai_core-ascend910b3`。
- `out` 的布局是本算子契约：`int64`，`2·m·K` 个元素，`row0 = out[0 : m·K]`、`row1 = out[m·K : 2·m·K]`，空槽 `(-1,-1)`。
- oracle 只覆盖**单批**（`ptr_x=[0,n]`、`ptr_y=[0,m]`）。多批用例要用 `tools/radius_ref.py` 的对应格。
- 没有 workspace 保护：`GetWorkspaceSize` 返回多少就 malloc 多少（本算子应为 0）。
- `oracle3.py` 的 `margin_all < 1e-5` 时（fp16 稠密填充常见）verify 的 FAIL 不可信，先换 `r` 再判断。
- **`m·K ≤ 1e6` 时 `ref.bin` 可以自建；超过时要用 `tools/radius_ref.py` 另行生成**（`oracle3/4` 的参考是逐查询 numpy 全量算的，
  `m=20000, K=32` ⇒ `m·K = 640 000` 实测可跑；再往上内存和耗时都要重新评估）。
- `npu_fp` 里的 `npu-smi info` **必须带 `timeout`**（已在 `npu.sh` 里修好）：它会遍历进程表，设备上有进程正在起/落时会**永久阻塞**，
  一次就把整个计时脚本卡死（本仓已经踩过一次，`progress` 文件停在两行之间）。

---

## 7.5 ⚠️ 计时前必须拿 NPU 锁（2026-11-20 新增，硬规矩）

这块 910B3 **是所有 agent 共用的**。别人一起跑 sweep 时 `load average ≈ 11`，同一格 `median_us` 能差 30%
（实测同格 `n=1024` 一次 27.080、一次 35.640，**符号都会翻**）。⇒ 所有计时运行**必须先拿锁**：

```bash
source /workspace/dsh/bin/npu.sh      # 锁库（mkdir 原子互斥，不需要额外工具）
npu_acquire my-job                    # 拿不到就一直等；>20 min 判陈旧锁自动回收
npu_fp                                # 打一行指纹：load average + NPU HBM/功耗
... 跑 driver2 ...
npu_release
```

- **A/B 两个臂必须在同一个锁期内背靠背跑**（同一个 shape、同一份 `.bin`、先基线后变体）。
- **每次计时记一行指纹**。两臂 `load` 差得远 ⇒ 这次读数作废重跑。
- 判据要看 `median` **和** `min`：`min` 的比值明显好于 `median` ⇒ 有抖动污染（别人在抢），重跑。
- 宁可等 10 分钟，也不交一个被污染的 `median` —— 一次错的 A/B 会让整个决策翻符号（AGENTS §8.3）。

---

## 8. `DataCopyPad` 到底几个参数（头文件 + 真机双重确认）

CANN 9.2.1 `asc/impl/basic_api/kernel_operator_data_copy_intf_impl.h` 共 11 个重载，**方向决定参数个数**：

| 方向 | 签名 | 参数个数 |
|---|---|---|
| **GM→UB**（读进来） | `DataCopyPad(LocalTensor<T>& dst, const GlobalTensor<T>& src, const DataCopyExtParams&, const DataCopyPadExtParams<T>&)` | **4 参** |
| **UB→GM**（写出去） | `DataCopyPad(const GlobalTensor<T>& dst, const LocalTensor<T>& src, const DataCopyExtParams&)` | **3 参** |
| UB→GM | 同上，第三参可换 `const DataCopyParams&` | 3 参 |

- **往 GM 写没有 pad 参数**——pad 只对"搬进 UB 时需要补齐"有意义。
- 两侧 `T` 必须**相同**（`GlobalTensor<int64_t>` 配 `LocalTensor<int64_t>`），模板不会跨类型推导。
- ⚠️ `DataCopyPad` 放宽的是**长度**（可以不是 32 B 的整数倍），**不放宽基址**：GM 目标基址仍须 **32 B 对齐**，
  否则真机 `ACL error 507035`，而**本地 hostsim 永远全绿**（AGENTS §4.1）。⇒ 写端整段批写时两端各最多 3 个槽退回标量。
- 编译报错长相：`no matching function for call to 'DataCopyPad'` + 候选里一堆
  `could not match 'LocalTensor' against 'GlobalTensor'`（那是 GM→UB 的候选），
  剩下几个 `requires 3 arguments, but 4 were provided`（那就是 UB→GM 的）。
- **判题侧编译成功 = 签名抄对了**（判题的头文件是唯一真源）；但**跑不跑得动要另外真机验**，
  因为 `CheckDataCopyPadTypeSupport<T>` 只在 debug 构建里检查。

---

## 9. `driver2` / `oracle3.py`（2026-11-20 升级，所有变体共用一份二进制）

- `/workspace/dsh/bin/driver2 <m> <K> <n> <D> <r> <reps> <bindir> <fp32|fp16>`
  - **一次编译、全变体共用**，**故意不写 rpath**：库和 opp 树全靠 `LD_LIBRARY_PATH` + `ASCEND_CUSTOM_OPP_PATH` 选
    ⇒ 机制上杜绝"量了 A 其实跑的 B"。
  - 启动打印 **`LIB aclnnRadius from <实际加载的 .so>`**（`dladdr`）——跨变体串味的直接证据。
  - `OUTBIN=<path>` 把 device 侧 `out` 原样落盘；不一致时打印前 10 条 `MM i=<槽下标> slot=<槽> row=<行> got=/want=`。
  - `verify` 比的是**整块 `2·m·K` 个 `int64`**，不是命中数。
- `/workspace/dsh/bin/oracle3.py <m> <K> <n> <D> <r> <outdir> <fp32|fp16>`
  - numpy 造输入 + 参考输出；**fp32 顺序累加**（与 kernel 同序），fp16 输入按 fp16 落盘。
  - **自动挑 `r`**：在 `r±1` 上扫网格选 `min|d2 − r²|` 最大的点，避免"贴边翻转"的假 FAIL；输出 `margin_sampled/margin_all`。
  - 内存 O(n)：逐查询流式，`m=3720` 也跑得动（`n=131072` 单格约 8 s）。
  - **同一 shape 的 `.bin` 只造一次**，两个臂读同一份字节。

---

## 10. 报账格式（`/workspace/dsh/notes/AB_<包名>.md`，用户就看这个）

每次 A/B 完成必须落一个文件，最少这三行：

```
VARIANT=v377-x0cut MD5=708c2cc809a30765deebcf189f8040c2
shape m=75 K=32 n=2048 D=3 dtype=fp32
TIMING n=30 median=35.140 min=31.860 | BASELINE v373-ntab median=41.300 ⇒ 0.851×
```

`notes/` 空着 = 用户眼里机器在闲置 = 零交付。**每小时至少更新一次 `notes/STATUS.md`。**
