# 连 hidevlab 真机（910B）手册

> 2026-11-23 代码通读 + 真机实测（证据见 §7）。`build/_devlab.py` = v1（冻结、已废），`build/_devlab2.py` = v2（**当前唯一能用**）。
> 凭据只走环境变量：**任何 cookie / token / accessToken 都不落盘、不进文档**（本文只出现变量名）。

## 0. 一分钟版（今天已验证的执行顺序）

```powershell
$env:WEBIDE_COOKIE='<向用户要的整串 Cookie：sessionId + HWWAFSESTIME + HWWAFSESID>'
$env:WEBIDE_AT='<可选，仅当 ideRequestUrl 里没有 accessToken 时才需要>'
python -X utf8 -B build\_devlab2.py diag      # 要见 code:200 / status:running / ideRequestUrl: 非空
python -X utf8 -B build\_devlab2.py ping      # 要见 {"ok": true, "host": "...", "cwd": "/workspace"}
python -X utf8 -B build\_devlab2.py run "npu-smi info | head -8"                                   # 910B2 / Health OK
python -X utf8 -B build\_devlab2.py run "ps aux | grep -E 'build_priv|cmake|driver3' | grep -v grep | wc -l"  # 必须 0
```
四步全绿再动手（有别人在编就等，§6），然后照 §4 的 ①②③④。**别跑 v1**：它读已过期的 `.secret/webide_session.txt`。

## 1. 凭据从哪来、过期了怎么办

三件套缺一不可（代码就这么拼）：`Cookie`（console 的 sessionId，online-sz01 跨域接受）+ `query`（`checkStatus` 返回的 `ideRequestUrl` 里 `?` 之后整段）+ `X-Tok`（`.secret/agent_info.json` 的 token，客户端自读）。
**401 的指纹**（今天实测两次一致：一次假 cookie、一次读 `.secret/webide_session.txt`）：
```
checkStatus status=200 body={"code":401,"msg":"身份认证失败"}
```
注意是 **HTTP 200**、错在 body 的 `code` ⇒ v1 只会在 `r.json()["data"]` 抛 `KeyError`，屏幕上只有一句 `ERROR: 'data'`（很容易误当成"接口改了"）；v2 会打原始 body。`.secret/webide_session.txt` 现在就是过期的。
**过期 ⇒ 找用户要新 cookie，三步**：
1. 说清要什么：浏览器登录 `https://hidevlab.huawei.com/web-ide-console?devEnvId=<ENV 常量，见 _devlab2.py 顶部>`，F12 → Network → 任一 hidevlab 请求 → 复制完整 `Cookie` 头（要含 `sessionId`、`HWWAFSESTIME`、`HWWAFSESID`）。
2. 贴回来后只 `$env:WEBIDE_COOKIE='<那一串>'`，**不写任何文件、不写进任何 .md/.json**。
3. 重跑 `diag`：`code:200` + `status:running` + 非空 `ideRequestUrl` 才算拿到；仍 401 ⇒ 重问（可能已被别的会话顶掉 / 复制截断）。
`WEBIDE_AT` 只是后备（v2 仅当 query 里没有 `accessToken=` 时才拼）：今天这条 query 自带 ⇒ 实测**不设 AT 也 ping 通**。容器重启后 `ideRequestUrl` 会变，每次先 `diag`/`ping`，别复用 `IDE_QUERY`。

## 2. 客户端 API（`build/_devlab2.py`）

| 子命令 | 实际请求 | 说明 |
|---|---|---|
| `diag` / `ping` | `POST checkStatus` / `GET /ping` | `diag` 只打网关不碰容器，打印 status + 原始 body 前 600 B；`ping` 回 `{"ok": true, "host": ..., "cwd": "/workspace"}` |
| `run "<cmd>" [timeout]` | `POST /run` | 打印 `rc=` + stdout + `--- stderr ---`；默认 900 s |
| `put <local> <remote>` | `POST /put` | base64 原文，**字节精确**；远端父目录自动建（实测 `up/_sub/deep/` 直接成功）|
| `get <remote> <local>` / `ls [dir]` | `GET /get?path=` / `GET /ls?path=` | `get` 打印 `got N B -> 本地路径`；`ls` 一行一个 entry，默认 `/workspace` |

环境变量：`WEBIDE_COOKIE`（整串 cookie 覆盖，不设才读 `.secret`）｜`WEBIDE_AT`（给 accessToken）｜`IDE_QUERY`（直接给整条 query，跳过 `checkStatus`；容器变了必须重新 `diag`）。
`.secret/`（只读区，永不写）：`webide_session.txt` = v1 读的旧 cookie（**已过期**）｜`agent_info.json` = `port` + `token`（`X-Tok` 与 `/proxy/<port>/…` 都从这取）｜`ide_query.txt` = v1 写的缓存（**v2 不读**）｜`agent_boot.txt` = 代理没起时在 IDE 终端整段粘贴的 bootstrap 行。

## 3. 远端目录地图（`/workspace/dsh/wr/ab/`：今天 1.6 GB、372 个目录；`/workspace` 300 G 只用了 2.8 G）

| 路径 | 是什么 | 谁生成 | 能删吗 |
|---|---|---|---|
| `vsrc/<arm>.cpp` | **唯一真源**，每臂一份（今天 17 个：`bx1_host bx1_kernel g1 g2 g3 g4 h1 h1k h2 p1 p2 p3 p4 p4b q1b v605 w1`）| 本机 `put` | **不能**（删了就是丢臂）|
| `proj_qq/` | 共享构建树：`CMakeLists.txt` + `op_host/radius.cpp` + `op_kernel/{radius.cpp,radius_tiling.h,tiling_key_radius.h}` | 从 ops 包复制 | 不能整删；`build/` 每次构建被 `build_priv.sh` 清掉 |
| `pinstall/<arm>/` | 每臂 install 结果：`vendors/custom/op_api/{lib,include}` + **`kernel_md5.txt`** | `build_priv.sh` | 可删（重编 ≈45 s）；`kernel_md5.txt` 是身份证明，别覆盖 |
| `gen/` | 远端夹具生成器：`gen_c3.py`（带真 golden）、`gen_full.py`（满填档）、`radius_ref.py`（97 KB oracle）| 本机 `put` | 不能（夹具全靠它）|
| `fx_<名>/` | 夹具：`meta.txt` + `x y ptrx ptry ref.bin`（+`golden_info.txt`）；`rep_<fx>_<arm>/` 是同一次跑的 `<proc>.bin`+`<proc>.log` | `gen/gen_c3.py`、`gen_full.py` 与批处理脚本 | 可删（一条命令再生；372 个多是扫参残留）|
| `logs_ub/` | 构建日志：`cmake_<n>p.log` / `build_<n>p.log` / `install_<n>p.log` | `build_priv.sh` | 可删，排错先看它 |
| `up/`、`upraw/` | 上传落地区：`up/` 放原文与分块 `<名>.pNNN`，`upraw/` 放二进制安全 gzip 块（`_putraw.py`）| `put` / `put_raw` | 可清（`up/` 今天 932 entry，八成历史分块）|
| `driver3` | 74 744 B 的 aclnn 驱动：`driver3 <fx_dir> <reps>` | 早先编好推上来 | 不能（丢了要重编）|
| `*.sh`、`*.bin` | 批处理配方（`build_priv.sh` 一臂、`build_ub.sh`、`c3g.sh`、`c3w1.sh`、`full_ladder*.sh`、`ab*.sh`）；`out_*/g_*/gf_*.bin` 是 OUTBIN 指纹，名字编码 `<臂>_<夹具>_p<i>` | 各会话推送 / `driver3`+`$OUTBIN` | 脚本留作模板；`*.bin` 可删（对拍证据除外）|

## 4. 标准动作配方

前提：远端 `/run` 的实参必须是**纯命令** —— `|`、`&&` 放行，`;`、`uname` 被 CloudWAF 拦成 HTTP 418（今天都实测过）。多行逻辑一律**落成 `.sh` → `put` 上来 → `run "bash <路径>"`**。下面 `R=/workspace/dsh/wr/ab`。

**① 生成夹具**（远端现算，不上传二进制）
```bash
R=/workspace/dsh/wr/ab; export RADIUS_REF=$R/gen/radius_ref.py
python3 -B $R/gen/gen_c3.py $R/fx_wA 950 64 16384 2 1 1 fp16 0.04 wrap-attrlocal-global-scan --noref
```
`meta.txt` 一行 8 字段：**`m K n D bx by r dtype`**。`--noref` ⇒ `ref.bin` 全 `-1` ⇒ 该夹具**只能取 TIMING/指纹，不能判对错**（`fx_wA/wB/wC/wD` 都这样）。

**② 编译 + 安装一臂**
```bash
R=/workspace/dsh/wr/ab
cp $R/vsrc/<arm>.cpp $R/proj_qq/op_kernel/radius.cpp     # ← 必须自己 cp：build_priv 不认 <arm> 参数
bash $R/build_priv.sh <arm> bg | grep -E 'build rc=|install rc=|BUILD DONE|error:'
cut -c1-16 $R/pinstall/<arm>/kernel_md5.txt              # 必须 == md5sum vsrc/<arm>.cpp 的前 16 位
```
内部就是 `cmake -S proj_qq -B build -DCANNJUDGE_COMPILE_JOBS=8` → `cmake --build build --parallel 8 --target binary package` → 跑 `build_out/*.run --quiet --nox11 --install-path=pinstall/<arm>`。**名字不校验源码**：编的永远是 `proj_qq/op_kernel/radius.cpp` 当前那份 ⇒ `kernel_md5.txt` 与 `vsrc/<arm>.cpp` 不符就是编错了臂（今天 `proj_qq` 里躺着 `g3`）。

**③ 跑一臂取 TIMING**
```bash
R=/workspace/dsh/wr/ab; AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh
export LD_LIBRARY_PATH=$R/pinstall/<arm>/vendors/custom/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
export ASCEND_CUSTOM_OPP_PATH=$R/pinstall/<arm>/vendors/custom
export OUTBIN=$R/g_<arm>_<fx>_p1.bin
timeout 200 $R/driver3 $R/fx_<fx> 10 2>&1 | grep -E '^RUN|^TIMING'
```
`TIMING n=10 kernel_us median=… min=… mean=… max=…`（reps=10，另有 5 次预热，单次几秒）。`RUN rc=0 verify=PASS mismatches=0/N` 才算对；夹具是 `--noref` 时 `verify` 必然 FAIL/大数，**别慌**。

**④ OUTBIN 对拍**（语义漂移的硬证据）：两臂跑同一夹具、各给 `$OUTBIN`，`md5sum A.bin B.bin` **逐字节相同**才算零漂移。今天 `fx_full` 上 `g1/g2/g3/g4/h1` 全是 `4a41c5d9ed5780d1d4bc1832ad803363`，`h1k` 是 `688e57f4…`（不同就是信号）。

**⑤ 大文件/二进制上传**（WAF 限 ~9000 B/次）：单发 `put` 原文 **≤9000 B 安全**（今天 9000 B 成、10 415 B 直接 418）。大文件：`gzip` → 按 9000 B 切片 → `put` 成 `<名>.p000/.p001/…` → 远端 `cat <名>.p* > <名> && gunzip -c <名> > 落地` → `md5sum` 比；今天 10 415 B 切 9000+1415 拼回，md5 `4fcd600c…` 与本地一致（模板见 `build/gridcut/push_gc.py` 的 `put_bytes()`）。**二进制别走 `build/_v549ab/ab2.py` 的 `put()`**（它把 `\r\n` 规整成 `\n`，`ref.bin` 会被削字节）；v2 的 `put` 是 base64 原文：今天传 1024 B 的 0x00–0xFF 全字节表，往返 md5 一致。

## 5. 故障对照表

| 现象 | 真因 | 怎么办 |
|---|---|---|
| `checkStatus status=200 body={"code":401,"msg":"身份认证失败"}` | cookie 过期 | §1 找用户要新 cookie |
| v1 打印 `ERROR: 'data'` | 同上（`r.json()["data"]` KeyError）| 换 v2；或按 §1 换 cookie |
| `HTTP 418` + `CloudWAF 访问被拦截` | body >9000 B，或命令含 `;`、`uname` | 分块 9000 B；改用 `|`、`&&`；多行落成 `.sh` |
| `HTTP 500 … ECONNREFUSED`（指向 agent 端口）| 容器重启，执行代理没起 | IDE 终端贴 `.secret/agent_boot.txt` 那行 bootstrap，再 `ping` |
| 本地 `ValueError: invalid literal for int()` | PowerShell 把远端命令按空格拆成 argv（我踩过）| 远端命令用**单引号包一层**，别在命令里再套引号 |
| `npu-smi` 的 `No running processes found` / 有进程 | 前者=卡空闲（`HBM 3711/65536`、`AICore 0%` 是常态）；后者=**别人在跑**（今天 10:34–10:42 是 `full_ladder2.sh`）| 前者可开跑；后者等，别 `build_priv`（§6）|

## 6. 机时纪律

- **动手前三连**：`ping` → `npu-smi info | head -8` → `ps aux | grep -E 'build_priv|cmake|driver3' | grep -v grep | wc -l`（必须 0）。
- **单臂编译 ≈43–48 s**（8 jobs：`cmake` 配置 ~12 s + `build` ~43 s + install 0–1 s；实测 `cmake_g1p 02:34:12 → build_g1p 02:34:55`）；**一条 6 臂满档阶梯 ≈8 min**（今天 `full_ladder2.sh`：02:34:00→02:42:40 UTC 干完 6 次 build + 30 次 `driver3`）。
- **绝对不能并发跑同一套**：`build_priv.sh` 开头就 `rm -rf proj_qq/build`，两会话同时编=互相拆台（`build_ub.sh` 头部记着 2026-11-22 16:2x 因此跑出 1280/1280 mismatch）。要并行就用 `proj_ub` + `build_ub.sh` 那套私有树。**别重复跑**：`pinstall/<arm>` 只要 `kernel_md5.txt` 对就别重编；同一 `fx_*` 别删了再生成。
- **`RADIUS_RDIM` 现在是死旋钮**：`grep -c RADIUS_RDIM proj_qq/op_host/radius.cpp` = **0**（今天实测；那版 host 是 `v603-bxheadsafe`，md5 `92cb63a6…`）⇒ `c3g.sh`/`full_ladder.sh` 里的 `export RADIUS_RDIM=20` 不起作用。要让它生效得先把能读它的 host 换进 `proj_qq/op_host` 并重编一臂（会改变内核归属，先与 lead 对齐）。
- 这与「判题 10 分钟发包门禁」是**两件不同的事**：判题看额度+间隔，devlab 吃的是机器占有，**不消耗判题额度**。

## 7. 今天的实测记录（2026-11-23 10:33–10:44 北京；远端 `date` 是 UTC，慢 8 h，故日志里是 02:33–02:44）

| 项 | 实测值 |
|---|---|
| `diag` | `code:200` `status:running` `devEnvName=DevEnv_703354` `usableTime=230578515` `ideRequestUrl` 非空 |
| `ping` | `{"ok": true, "host": "ea6482f970d3", "cwd": "/workspace"}`（`build/devlab/README.md` 记的是 `37c2df54fbd4` ⇒ **容器换过**，只有 `/workspace` 持久）；python `3.12.16` + numpy `2.5.4`，`bisheng` = `/usr/local/Ascend/cann-9.2.1/bin/bisheng` |
| NPU | `910B2` · `Health OK` · `Power 96.5–96.7 W` · `43 C` · `AICore 0%` · `HBM 3711/65536` · **No running processes** |
| `proj_qq/op_host/radius.cpp` | md5 `92cb63a6018df79e313c9a682f14256d` = `ops/radius/v603-bxheadsafe/op_host/radius.cpp`（**不含 `RADIUS_RDIM`**）|
| `proj_qq/op_kernel/radius.cpp` | md5 `99ff4a9882e2df8211f434a85dd56c69` = `vsrc/g3.cpp`（共享树里躺着 g3）|
| `vsrc/` | 17 个 `.cpp`：`bx1_host bx1_kernel g1 g2 g3 g4 h1 h1k h2 p1 p2 p3 p4 p4b q1b v605 w1` |
| `fx_wA/meta.txt` | **`950 64 16384 2 1 1 0.04 fp16`** ⇒ m=950 K=64 n=16384 D=2 **bx=1 by=1** r=0.04 dtype=fp16 |
| `fx_wA/golden_info.txt` | `cell=wrap-attrlocal-global-scan seed=20261122 ign=0` **NOREF（只测时间/可重复性）** |
| 满填/半填档 | `fx_full` r=0.054627 填 99.98%；`fx_half` r=0.024934 填 50.8%（`gen_full.py`）|
| `put`/`get` 往返 + 分块 | 5212 B（`build/_devlab2.py`）→ 远端 md5 `338e7cfc…` → `get` 回本地 md5 一致；9000 B 分块成功、10 415 B 单发 418、9000+1415 拼回 md5 `4fcd600c…` 与本地一致 |

**本次验证清单**
1. 实测通过：`diag`、`ping`、`run`（`|` 与 `&&` 都通）、`put`/`get` 往返 md5、`ls`、9000 B 分块拼回、401 与 418 两种失败指纹，以及全部只读核对项（`npu-smi`、`ps`、`date`、`md5sum`、`ls -l`、`du`）。
2. `[UNVERIFIED]`：**② 编译+安装一臂**、**③ `driver3` 取 TIMING**、**④ OUTBIN 对拍** —— 本轮禁止跑编译/driver3，且 10:34–10:42 机器被 `full_ladder2.sh` 占着；这三条是**照 `build_priv.sh`/`c3g.sh`/`full_ladder.sh` 逐行抄的流程**，命令本身未执行。
3. `[UNVERIFIED]`：§4① 的 `gen_c3.py` 未在远端实跑（只核对了用法、`meta.txt` 字段序与 `fx_wA` 的真实内容）。
