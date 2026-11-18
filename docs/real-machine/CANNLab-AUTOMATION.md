# CANNLab 真机 / CPU 实例：WebIDE 自动化交接手册

> **写给谁**：三个月后接手的自己（或队友），假设你已经忘掉 CANNLab 的一切。
> **写于**：2026-11-18 深夜。依据两段实测：① 同晚 **CPU 实例 `DevEnvC_cpu90` 真机**（跑 shell、编算子包、拉文件，证据在 `build/env1/`）；② 同晚 **浏览器通道**（paste / raw / ctrl / fetch 的坑，证据在 `build/remote/`）。
> **约定**：`[未核实]` = 没实测、不许当结论；「实测」= 本仓有留档证据。
> **硬纪律**：本文所有命令都**不提交判题**、**不 `git commit`**、**不消耗提交额度**。
> `shimHash` 一律当变量写（形如 `oss-<40hex>`，每个会话都变，写死必 404）。正文不出现任何 cookie / token / 密码。
> 可执行脚手架在 [tools/remote/](../../tools/remote/README.md)：`cdp.mjs`、`launch_cannlab.ps1`、`recipes.md`。

---

## 0. 一句话结论与能力边界

**一句话**：CANNLab 是一台**纯浏览器 WebIDE**（CodeArts 系 VS Code fork）的远端 aarch64 Linux 开发机，**没有 ssh**；但可以全自动驱动（CDP + 三条通道）：跑任意 shell、把日志/文件拉回本地、把本地源码推上去、用真 CANN 9.0.0 编出 `custom_opp_*.run`。

| 想干的事 | 能？ | 硬证据 / 原因 |
|---|:--:|---|
| 跑任意 shell，日志拉回本地 | ✅ | §3 最短路径；`build/remote/cmd/*` 是当轮探针原件 |
| 读远端任意文本文件（绕开终端） | ✅ | §4.5 通道 C（页面内 `fetch` + shim） |
| 本地源码推到远端（逐字节相等） | ✅ | §4.6 `pushb64`；6.9 KB / 8 块，远端 `md5sum` 与本地相等 |
| 真 CANN 编译、出 `custom_opp_*.run` | ✅ | §5.2；`ccec` / `bisheng` / `msopgen` 在 `$ASCEND_HOME_PATH/bin` |
| 拿自动生成 aclnn 接口的真签名 | ✅ | §5.6；本仓副本 [v218-wrapscan.aclnn_radius.h](../../build/env1/result_x/outputs/v218-wrapscan.aclnn_radius.h) |
| CPU 调试跑真 kernel（`tikicpulib`） | ⚠️ | 零件已确认、端到端**没跑通**，见 §7.1 |
| 910B3 功能仿真（`msprof` simulator） | ⚠️ | 目录/库已确认、流程**没跑通**，见 §7.2 |
| 验 32 B 写粒度 / `507035` 崩溃 / 真实 µs | ❌ | 仿真不建模运行时崩溃，**只有 NPU 实例能验**（[AGENTS.md §4.1](../../AGENTS.md)） |
| 读终端里的滚屏文本 | ❌ | `.xterm-rows > div` 子节点恒 0、`.xterm.innerText` 空（§4.4） |
| `ssh` / `scp` / 端口转发 / 拿 golden | ❌ | 只有浏览器入口；判题机那份 golden 拿不到 |

---

## 1. 选哪台实例（什么时候 CPU 够、什么时候非 NPU 不可）

| 实例 | 规格（页面 / 实测） | 用途 |
|---|---|---|
| **CPU** `DevEnvC_cpu90` | aarch64、**16 vCPU**、**30 GiB**、`/mnt/workspace` **196 G**、镜像 `py3.11-a5-arm-20261106`、**按核时计费** | 真 CANN 编译、aclnn 头、任意 shell、`tikicpulib`、`msprof` 仿真 |
| **NPU** `DevEnvC_MKwfh` | **1×910B3**、镜像 `cann_9_0_0-py3.11-a2-arm` | 只有它能回答「真卡上会不会崩 / 真实 µs / 32 B 写粒度」 |

规格来源：[env_dump.log:6-10](../../build/env1/result_x/logs/env_dump.log)（`nproc=16`、`Mem=30`、`/dev/sda 196G`）、[RUN.md §0](../../build/env1/RUN.md)、归档手册 §3。

**选型口诀**：

1. **能用 CPU 回答的，一律不占 NPU**（核时便宜、额度多；NPU 只剩个位数卡时，见 §2）。
2. **非 NPU 不可的只有三类**：① 32 B 写粒度 / `ACL error 507035` / `SyncAll` 这类**运行时行为**；② 真实耗时（仿真不建模启动/同步开销）；③ 910B3 特有指令行为。
3. **A2 / A3（以及任何 NPU 资源类型）不能原地切换**：换机型必须 **关机 → 删除 → 重建**。⇒ **第一次就把机型选对**。
4. **删除实例 = `/mnt/workspace` 和 `/home` 一起没了**（关机保留）⇒ 删之前先 `git push` 或把产物拉回本地。
5. CPU 实例上 `npu-smi` 不存在是**正常现象**，不是故障（别拿它做体检第一条）；远端 `hostname` = 实例 id（`uname -a` 第一行），看它就知道连的是哪台。

WebIDE 地址形态（连接卡片 → 弹窗第一项「Web IDE」）：
`https://dev.gitcode.com/devdesktop/webide/instance/<实例id>?folder=/mnt/workspace`

---

## 2. 计费、额度、关机（最烧钱的一节）

**计费单位是「核时」**。CPU 实例 16 vCPU ⇒ **满载 1 墙钟小时 = 16 核时**；总配额 720 核时 ≈ 45 墙钟小时满载。NPU 按**卡时**计。

1. **开机即扣、关机不扣。** 页面「启动」要点**两次**（卡片 + 弹窗）；API 侧是
   `POST https://web-api.gitcode.com/score-proxy/api/v1/shop/third-party/resources/{key}/start?type=cann`
   （关机把 `start` 换成 `stop`）。
2. **`status` 字段滞后于页面**：API 还报 `PROCESSING(2)` 时页面可能已「运行中」并可连 ⇒ **以页面 UI 为准**。
3. **卡在 `PROCESSING` 也可能在计费**：实测有一次 65 分钟烧掉 **7 核时**。关不掉先刷新/等 1–2 分钟再判断，**不要急着删实例**（`UNKNOWN / devenv.0003` 是瞬时状态同步问题，刷新即恢复）。
4. **`used_duration` / `start_time` / `expire_time` 是占位值**（每次查询都变成查询时刻）⇒ **不要拿它们算钱**，只看总览页 `used / remaining`。
5. **单卡空闲 30 分钟会自动关机**，但**别依赖它**：长跑任务会被它打断。收工自己点「关机」→ 弹窗确认 → 回总览核对 `running_instance_count = 0`。
6. **额度写死的数字三个月后一定是错的**（两个历史来源互相矛盾，见 [归档排障 §3](D:/cann2026/CANNJudge-总库/05-真机与W15-20261019/真机环境/CANNLab-无法使用排障-20261019.md) vs [REPORT.md §1](../../build/env1/REPORT.md)）⇒ **开工先看总览页，收工再看一次**。

> 2026-11-18 23:4x 开工时的纪律：**不启动实例、不占核时**。本文把「怎么启动/关闭」写成步骤，动手前先想清楚这一轮要花多少核时。

---

## 3. 从零到「能跑命令」的最短路径（6 步）

路径：启动器 → 拿 tid → `cdp.mjs list` → `paste` 一条 `echo` → `fetch` 读回。全程 3–5 分钟。

```powershell
# 步骤 0：关掉系统代理（必须；官方手册 §4.2 Q1）
# 步骤 1：拉起专用 Chrome（独立 profile %USERPROFILE%\cannlab-chrome，登录态跨会话保留）
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\cann_gcc_2026_mfg\tools\remote\launch_cannlab.ps1" -Diagnose
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\cann_gcc_2026_mfg\tools\remote\launch_cannlab.ps1"

# 步骤 2：在弹出的 Chrome 里登录 → 启动实例（两次确认）→ 连接 → Web IDE（等终端出现）
$CDP = "D:\cann_gcc_2026_mfg\tools\remote\cdp.mjs"
node $CDP list                     # 应有一行 url 含 devdesktop/webide

# 步骤 3：拿 targetId（$tid 只在当前 PowerShell 会话有效；换窗口重取）
$tid = (curl.exe -s --noproxy '*' http://127.0.0.1:9222/json/list | ConvertFrom-Json |
        Where-Object { $_.url -match 'devdesktop/webide' } | Select-Object -First 1).id
$tid

# 步骤 4：截图确认「页面不是白屏、终端在」
node $CDP shot  $tid "D:\cann_gcc_2026_mfg\build\remote\shots\ide.png"

# 步骤 5：发一条单行命令（alive.txt = `echo ALIVE $(date +%T) > /tmp/alive.txt && echo ALIVE_OK`）
node $CDP paste $tid "D:\cann_gcc_2026_mfg\build\remote\cmd\alive.txt"

# 步骤 6：把结果读回来（终端文本读不出，只能读文件）
node $CDP fetch $tid "/tmp/alive.txt"
```

**每步的通过判据**：步骤 1 探测表有一行 `OK`（否则见 recipes ①）；步骤 2 `list` 出现 WebIDE target；步骤 4 截图里能看到文件树 + 终端（不是登录页/空骨架）；步骤 5 打印 `PASTED <len>`；步骤 6 打印 `ALIVE HH:MM:SS`，**时间与本机同分钟**。

拿不到 `$tid` 时：`node cdp.mjs list` 看全部 target（id / 类型 / 标题 / url），注意别把 `devtools://` 或普通标签当 WebIDE。

---

## 4. 送命令、读文件：通道与 **五个坑**

### 4.0 一页总览

| 坑 | 症状 | 一句话对策 |
|---|---|---|
| ① `paste` 把换行压成空格 | 命令「成功」但没效果；shell 卡在 `>` 续行；**之后所有命令被静默吞掉** | 多行/含 `<<` 一律 `raw`；卡住了补 `RADEOF` + 真 Ctrl-C（§4.2） |
| ② 页面里有两个 `.xterm` | `PASTED` 成功但命令进了看不见的小面板 | 按**面积降序取第一个**（`cdp.mjs` 已内建，§4.3） |
| ③ 终端文本读不出来 | `.xterm` innerText 空、rows 子节点 0 | 一切输出落远端文件，再 `fetch` 读回（§4.4） |
| ④ shim 被 HTTP 缓存 | 改了文件读到的还是旧内容 / 旧 404 ⇒ 误诊「终端卡住」 | `cache:'no-store'` + 每次唯一 `_=` query（`cdp.mjs` 已内建，§4.5） |
| ⑤ 单次 `fetch` ≈ 4 KB 就断 | 大文件读到 ~4000 字符就没了 | 单文件 < 4 KB；大产物远端切片逐片读（§4.5） |

### 4.1 唯一可靠的送命令通道：合成 paste 事件

对 xterm 的 `textarea` 派发**合成 paste 事件**，`clipboardData` 里放 `文本 + '\r'`：

```js
const dt = new DataTransfer();
dt.setData('text/plain', text + '\r');
ta.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
```

**不要**用 `Input.insertText` / 逐字符 `keyDown` / `Input.dispatchKeyEvent('char')`：实测「头几次能用、之后 `Enter` 不提交」。
控制键（Ctrl-C）合成 paste 送不了 ⇒ 用 `Input.dispatchKeyEvent` 带 `modifiers:2`，即 `cdp.mjs ctrl`。

- 单行命令 → `node cdp.mjs paste <tid> <file>`（把换行压成空格）。
- 多行脚本 / heredoc → `node cdp.mjs raw <tid> <file>`（**保留换行**）。

### 4.2 坑 1：`paste` 把换行合并成空格 ⇒ shell 卡在 PS2 ⇒ 之后命令**静默**被吞

**症状**：`cat > /tmp/x.sh <<'EOF'` 这一段用 `paste` 发出去后，shell 显示 `>` 续行提示符；之后每条新命令都没有回显、文件不更新、`fetch` 读到的是旧内容 —— 表现为「**文件写不进去 / 终端没反应 / 命令成功但没效果**」。这个坑极难查，2026-11-18 晚上白烧过二十分钟。

**根因**：合成 paste 走的是 shell 的行编辑器通道，**整段被当成一行插入，`\n` 被折叠成空格**（实测）。于是 heredoc 的终止符 `RADEOF` / `EOF` 永远到不了「自己那一行」，shell 停在 PS2 等续行；此后每一行输入都被当成 heredoc 正文吃掉。

**怎么恢复**（顺序别换）：

```powershell
# ① 补一个「只有终止符一行」的文件（raw = 保留换行；内容就是 RADEOF）
node $CDP raw   $tid "D:\cann_gcc_2026_mfg\build\remote\cmd\recover1.txt"
# ② 再发真正的 Ctrl-C（modifiers=2），把残留状态打掉
node $CDP ctrl  $tid c
# ③ 验证 shell 回到 PS1：写一个文件再读回来
node $CDP paste $tid "D:\cann_gcc_2026_mfg\build\remote\cmd\alive.txt"
node $CDP fetch $tid "/tmp/alive.txt"
```

`recover1.txt` 只有 7 字节（`RADEOF` + LF），就是当时用来救场的原件。

**预防**：① 多行或含 `<<` **一律 `raw`**；② `cdp.mjs` 的 `paste` 已加守卫 —— 文件多行或含 `<<` 时**直接抛错**（`paste 只能送单行命令；…请改用 raw`），看到这个错就去用 `raw`，别绕过。

### 4.3 坑 2：页面里有**两个** `.xterm`，命令会贴到看不见的那个

**症状**：`paste` 打印 `PASTED <len>`（成功），但远端毫无动静；截图看命令不在主终端里。典型是「命令成功但没有效果」。

**根因**：WebIDE 页面同时挂着一个主终端 + 一个小面板（实测小面板 997×85）。按「DOM 里最后一个」取会选中它。

**怎么恢复**：`cdp.mjs` 已按 `offsetWidth * offsetHeight` **降序取第一个**；手工排查时先 `shot` 看光标在哪个面板，把多余终端关掉，再重发。

**自检**（把两个 xterm 的尺寸打出来，本仓探针 `build/remote/js/diag_term.js` 就干这个）：

```powershell
node $CDP eval $tid "D:\cann_gcc_2026_mfg\build\remote\js\diag_term.js"
```

输出里 `sizes` 应有多个值，**最大那个**才是主终端；若最大的是 `997x85` 这种扁条，说明主终端还没起来。

### 4.4 坑 3：终端文本**读不出来**（不要抓 DOM、不要截屏读日志）

**症状**：`.xterm-rows > div` 子节点数恒为 **0**、`.xterm` 的 `innerText` 也是空；`cdp.mjs term` 打印 `EMPTY rows=0 …`；编译日志「看不见」。

**根因**：这个 CodeArts fork 的 xterm 渲染层不把文本暴露在 DOM 里（渲染走 canvas/内部缓冲，DOM 行是空的）。任何「抓 DOM 读日志」或「截屏 OCR」的实现都不可靠。

**怎么恢复 / 正确姿势**：**所有输出重定向到远端文件，再用 `fetch` 读回**——远端文件是唯一可信观测面。

```bash
# 远端脚本固定套路（run.sh 之类）
bash /tmp/x.sh > /tmp/x.log 2>&1; echo "RC=$?" >> /tmp/x.log
```

```powershell
node $CDP fetch $tid "/tmp/x.log"    # 正文写 stdout，可 `>` 重定向到本地文件
```

**判据**：日志末尾要有你自己写的 `== DONE ==` / `RC=0` 之类哨兵，否则说明没跑完。

### 4.5 坑 4+5：shim 被浏览器缓存、单次 `fetch` ≈ 4 KB 截断

**做法**：页面内
`fetch('https://127.0.0.1/<shimHash>/vscode-remote-resource?path=' + encodeURIComponent(abs) + '&tkn=&_=' + Date.now() + Math.random(), { credentials:'include', cache:'no-store' })` → `.text()`。

`shimHash` 形如 `oss-<40 位 hex>`，**每个会话都变**，现场从页面资源里取：

```js
performance.getEntriesByType('resource').map(e => e.name)
  .find(n => /\/oss-[0-9a-f]{20,}\//.test(n)).match(/oss-[0-9a-f]+/)[0]
```

**症状 A（缓存）**：同一路径第二次读拿到**旧内容**（甚至旧的 404），于是误判「终端卡住 / 文件没变」。

**根因 A**：这个 shim 响应会进浏览器 HTTP 缓存，URL 不变就命中缓存。

**怎么恢复 A**：`cache:'no-store'` + 每次加**不同**的 query 串（`cdp.mjs fetch` 已内建；自己写 JS 时漏了就会踩）。

**症状 B（截断）**：单个 `fetch` **约 4 KB 就被截断**（实测 ~4000 字符）；`tar czf` + `base64 -w 200` 之后照样断。

**根因 B**：一次 `Runtime.evaluate` 的返回值受 CDP 消息体限制。

**怎么恢复 B**：① **单文件 < 4 KB 时最可靠**，大产物一个文件一个文件读；② 远端切片：`split -b 3500 big.txt /tmp/part_`、`head -c 3500 f` + `tail -c 3500 f`，逐片 `fetch`；③ 大二进制别走 fetch，走 WebIDE 文件树**右键 Download**。

### 4.6 上行：`pushb64`（已实测逐字节相等）

**纪律**：**不用 heredoc 推文件**（一个终止符没落地就卡 PS2，见 §4.2）。用「本地 base64 → 每行一条 `echo -n <chunk> >> /tmp/up.b64` → 远端 `base64 -d`」：

```powershell
node $CDP pushb64 $tid "D:\cann_gcc_2026_mfg\ops\radius\v218-wrapscan\op_kernel\radius.cpp" "/mnt/workspace/radius_ut/radius.cpp"
```

- chunk ≈ **1200 字符**，`+`/`/`/`=` 都是 base64 安全字符，`echo -n` 不会误解释；
- 实测：6.9 KB 源码分 **8 块**推过去，远端 `md5sum` 与本地**逐字节相等**，**中文注释完好**；
- **必须对账**：远端 `md5sum` 打在终端里是看不见的 ⇒ 把校验写成文件再读回（`pushb64` 本身**不自校验**，这一步是手工必做）：

```powershell
# md5.txt 内容：md5sum /mnt/workspace/radius_ut/radius.cpp > /tmp/md5.log 2>&1
node $CDP paste $tid "<本地 md5.txt 全路径>"
node $CDP fetch $tid "/tmp/md5.log"
Get-FileHash "D:\cann_gcc_2026_mfg\ops\radius\v218-wrapscan\op_kernel\radius.cpp" -Algorithm MD5   # 两个 32 位 hex 必须相等
```

- 备用通道：`node cdp.mjs push <tid> <local> <remote>`（分块 heredoc，每块 ≤1.4 KB，但**仍要走 `raw` 语义**；不如 `pushb64` 稳）。
- 编码纪律：本地一律 **UTF-8 + LF**。Windows PowerShell 5.1 的 `Set-Content -Encoding utf8` 会加 **BOM** ⇒ 用 `-Encoding ascii` 或 `pwsh`（7 的 `utf8` 无 BOM），解析端一律 `lstrip('\ufeff')` 兜底。

### 4.7 `cdp.mjs` 子命令速查表（`$CDP = "D:\cann_gcc_2026_mfg\tools\remote\cdp.mjs"`）

| 子命令 | 参数 | 作用 / 限制 | 真实例子 |
|---|---|---|---|
| `list` | 无 | 列 target（id / 类型 / 标题 / url） | `node $CDP list` |
| `newtab` | `<url>` | 新开标签，打印 tid（`PUT /json/new`） | `node $CDP newtab "https://dev.gitcode.com/devdesktop/webide/instance/<id>?folder=/mnt/workspace"` |
| `nav` | `<tid> <url>` | 当前页导航 | `node $CDP nav $tid "https://dev.gitcode.com/"` |
| `eval` | `<tid> <jsfile>` | 页面里执行 JS 文件（`awaitPromise`），打印返回值；文件里写成 IIFE | `node $CDP eval $tid "build\remote\js\probe_ide.js"` |
| `shot` | `<tid> <out.png>` | `Page.captureScreenshot`，肉眼确认界面 | `node $CDP shot $tid "build\remote\shots\ide.png"` |
| `paste` | `<tid> <textfile>` | **单行**命令；多行或含 `<<` 直接抛错 | `node $CDP paste $tid "build\remote\cmd\alive.txt"` |
| `raw` | `<tid> <textfile>` | **保留换行**；heredoc 必用 | `node $CDP raw $tid "build\remote\cmd\chk.txt"` |
| `ctrl` | `<tid> [c]` | 发真 Ctrl-`<char>`（默认 c，`modifiers:2`） | `node $CDP ctrl $tid c` |
| `push` | `<tid> <local> <remote>` | 分块 heredoc（每块 ≤1.4 KB，备用） | `node $CDP push $tid "templates\custom_op\NOTES.md" "/tmp/notes.md"` |
| `pushb64` | `<tid> <local> <remote>` | base64 分块，**已实测逐字节相等** | `node $CDP pushb64 $tid "ops\radius\v218-wrapscan\op_kernel\radius.cpp" "/mnt/workspace/r.cpp"` |
| `fetch` | `<tid> <远端绝对路径>` | 读远端文本到 stdout；`no-store` + 唯一 query；≈4 KB 截断 | `node $CDP fetch $tid "/tmp/alive.txt"` |
| `term` | `<tid>` | **已知不可用**（§4.4），只用于证明它为空 | `node $CDP term $tid` → `PASTED`/空 |

---

## 5. 我们自己的算子工程怎么编（含「kernel 根本没编」这个大坑）

### 5.1 工程结构与远端坐标

标准 ASC cmake 工程（三层 `CMakeLists.txt`，宏来自 CANN 自带 cmake）：根 `find_package(ASC)` + `npu_op_package(custom TYPE RUN …)`；`op_host` 出 `cust_optiling` / `cust_opapi`；`op_kernel` 出 kernel。本仓样板：[ops/radius/v218-wrapscan/](../../ops/radius/v218-wrapscan/CMakeLists.txt)。

```
set_env.sh        /home/developer/Ascend/ascend-toolkit/set_env.sh   # 用前必须 source
ASCEND_HOME_PATH  /home/developer/Ascend/cann-9.0.0
cmake 3.20.5 / g++ 9.4.0 / python3 3.11.4 / gtest 存在 / npu-smi 不存在（正常）
```

（来源：[env_dump.log:45-70](../../build/env1/result_x/logs/env_dump.log)）

### 5.2 正确命令

```bash
source /home/developer/Ascend/ascend-toolkit/set_env.sh
PKG=/mnt/workspace/radius_env1/code/v218-wrapscan
BUILD=/mnt/workspace/build-v218
cmake -S "$PKG" -B "$BUILD" -DASCEND_COMPUTE_UNIT=ascend910b
cmake --build "$BUILD" --parallel 16 --target binary package   # ← 少了 --target 就是伪成功
ls -l "$BUILD"/custom_opp_*.run
```

### 5.3 坑（实测）：只 build 默认 target ⇒ `rc=0` 但 **kernel 根本没编**

**症状**：两条命令都 `rc=0`，日志全是 host 目标，**一次 `ccec` 都没有、没有 kernel `.o`、没有 `custom_opp_*.run`**。[build.summary:3-5](../../build/env1/result_x/logs/build.summary) 原文 `cmake_rc=0` / `build_rc=0` / `NO custom_opp run package`；[v218-wrapscan.build.log](../../build/env1/result_x/logs/v218-wrapscan.build.log) 里只有 `cust_optiling`、`cust_opapi`、`copy_kernel_src`、`ops_info_gen`、`optiling_compat`。

**修法**：显式 `--target binary package`。之后才会出现 `[ascend910b] Generating Radius_<hash> ... Done`，并产出 `custom_opp_ubuntu_aarch64.run`（实测 **1,348,136 B**）+ `autogen/aclnn_radius.h`。

⇒ **判「编译成功」的唯一硬标准是 `custom_opp_*.run` 存在**，不是 `rc=0`。

### 5.4 坑（实测）：`-DASCEND_COMPUTE_UNIT=<SoC>` 是 no-op

根 `CMakeLists.txt` 第 9 行有 `set(ASCEND_COMPUTE_UNIT ascend910b)`（[源码](../../ops/radius/v218-wrapscan/CMakeLists.txt#L9)），命令行传什么都被遮蔽。910B3 正好是 `ascend910b` ⇒ 无影响；**换 SoC（910C = `ascend910_93`）必须改包内 `CMakeLists.txt`**。

### 5.5 可用 target（`cmake --build <dir> --target help` 实测）

`all package package_source binary custom_npu_supported_ops gen_version_info modify_vendor optiling_compat clean install …` +
`Radius_ascend910b`、`ascendc_kernels_{ascendc_bin_ascend910b_gen_ops_config,copy_kernel_srcs,ops_info_gen_ascend910b}`、`cust_opapi` / `cust_optiling` / `custom_ascendc_cust_opapi` / `custom_ascendc_cust_optiling`。

### 5.6 aclnn 真签名（不用猜）

本仓副本 [aclnn_radius.h](../../build/env1/result_x/outputs/v218-wrapscan.aclnn_radius.h)：

```c
aclnnStatus aclnnRadiusGetWorkspaceSize(
    const aclTensor *x, const aclTensor *y, const aclTensor *ptrX, const aclTensor *ptrY,
    double r, int64_t maxNumNeighbors, bool ignoreSameIndex,
    const aclTensor *out,            /* out 是入参：调用方先建好输出张量 */
    uint64_t *workspaceSize, aclOpExecutor **executor);
aclnnStatus aclnnRadius(void *workspace, uint64_t workspaceSize, aclOpExecutor *executor, aclrtStream stream);
```

---

## 6. 已知坑清单（每条都对应一次白干）

| # | 坑 | 现象 | 处置 |
|---|---|---|---|
| 1 | `asc-config.cmake` 是**小写** | 按 `ASCConfig.cmake` 找永远「包不存在」 | 靠 `$ASCEND_HOME_PATH/lib64/cmake/asc-config.cmake`；查包用 `find -iname` |
| 2 | `-DASCEND_COMPUTE_UNIT` 被遮蔽 | 换了 SoC 产物还是 910b | 改包内 `CMakeLists.txt`（§5.4） |
| 3 | 默认 target 不编 kernel | `rc=0` + 没有 `.run` | `--target binary package`（§5.3） |
| 4 | `shimHash` 每会话变 | 读文件 404 | 现场取（§4.5）；别抄旧值 |
| 5 | 终端文本读不出 | `.xterm` innerText 空 | 落文件 + `fetch`（§4.4） |
| 6 | 旧脚本的 WSL 路径 | `require('/mnt/c/.../ws')` 直接报错 | 本机没有 WSL ⇒ 用 `cdp.mjs`（Node 自带 `WebSocket`） |
| 7 | `npu-smi` 不存在 | `command not found` | CPU 实例的正常现象；不是故障 |
| 8 | `msopprof --version` 不支持 | `unexpected argument` | 正确入口是 `msprof op --help` / `msprof op simulator --help` |
| 9 | 键盘注入不可靠 | 头几次能用、之后 Enter 不提交 | 只用合成 paste（§4.1） |
| 10 | API `status` 滞后 | API 说 PROCESSING、页面可连 | 以 UI 为准；关机也等页面确认（§2） |
| 11 | `paste` 送多行 | 卡 PS2、命令被静默吞掉 | 一律 `raw`；恢复见 §4.2 |
| 12 | 两个 `.xterm` | 命令贴到小面板 | 取面积最大者（§4.3） |

---

## 7. 下一步可以做什么（能力已确认、流程**未跑通**）

> 两条都**没跑通过一次端到端流程**。接手时不必重新勘察零件，但**跑通之前不要把它们的结论写进任何推理**。细节与官方出处见 [HIASCEND-CPU-DEBUG.md](HIASCEND-CPU-DEBUG.md)。

### 7.1 用 `tikicpulib` 在 CPU 上跑真 kernel（推荐先走这条）

零件已确认：`tikicpulib.h`（`$ASCEND_HOME_PATH/tools/tikicpulib/lib/include/`，`[未核实]` 与 `.../toolkit/tools/...` 两处前缀的冲突要现场 `ls -d` 两者）、`tikicpulib-config.cmake`、各 SoC 目录（含 `Ascend910B3`）、`libcpudebug_*.so` / `libtikicpulib_stubreg.so`；`source set_env.sh` 会把 `.../tikicpulib/lib/cmake` 追加进 `CMAKE_PREFIX_PATH`。用法：`find_package(tikicpulib REQUIRED)` + 链接 imported target `tikicpulib::Ascend910B3`。
⇒ 它能跑**我们编译出来的真 kernel 目标码**，把整块 `out` 读回本地对拍（判题机只回一个标量）。

### 7.2 用 `msprof` 仿真器做 910B3 功能仿真（多核）

`$ASCEND_HOME_PATH/tools/simulator/` 下有 100+ SoC 目录（含 `Ascend910B3`、`dav_2201`），每个含 `conf/` + `lib/*.so`。入口是 `msprof op simulator --help`（**不是** `msopprof --version`）；运行参数拼写（如 `-soc Ascend910B3`）`[未核实]`，先读 `--help`。
价值：多核输出归属第一次可测且不烧卡时；边界：**仿真不建模运行时崩溃** ⇒ 32 B / `507035` 仍只有真卡能验。

---

## 8. 来源与未核实清单

### 8.1 本仓文件

| 文件 | 提供了什么 |
|---|---|
| [env_dump.log](../../build/env1/result_x/logs/env_dump.log) | 机器 / 镜像 / toolchain / simulator / gtest 的全部实测输出（§0/§1/§5 的主要证据） |
| [build.summary](../../build/env1/result_x/logs/build.summary) + [v218-wrapscan.build.log](../../build/env1/result_x/logs/v218-wrapscan.build.log) | 「`rc=0` 但没 `.run`」的伪成功现场（§5.3） |
| [v218-wrapscan.aclnn_radius.h](../../build/env1/result_x/outputs/v218-wrapscan.aclnn_radius.h) | aclnn 真签名（§5.6） |
| [RUN.md](../../build/env1/RUN.md) / [REPORT.md](../../build/env1/REPORT.md) | 核时口径、伪成功判据、CPU/NPU 分工、限制 |
| [remote_run.sh](../../build/env1/remote_run.sh) / [harness/env_dump.sh](../../build/env1/harness/env_dump.sh) | 可复用的远端作业单（编译 + 体检 + dump aclnn 头） |
| [build/remote/cmd/](../../build/remote/cmd/) | 通道原件：`alive.txt`、`recover1.txt`（RADEOF 救场）、`chk.txt`（heredoc 范式）、`r3a-d` |
| [build/remote/js/diag_term.js](../../build/remote/js/diag_term.js) / [probe_ide.js](../../build/remote/js/probe_ide.js) | 「终端文本为空」「两个 `.xterm` 尺寸」的探针 |
| [build/remote/shots/](../../build/remote/shots/) | 界面状态截图（`ide.png`…`ide4.png`） |
| [tools/remote/README.md](../../tools/remote/README.md) / [cdp.mjs](../../tools/remote/cdp.mjs) / [recipes.md](../../tools/remote/recipes.md) | 可复用工具与菜谱（`cdp.mjs` 与 `build/remote/cdp.mjs` 逐字节相同，md5 `BC8BDC50…`） |
| [AGENTS.md](../../AGENTS.md) | 真机硬规则（32 B 写粒度、`507035`、`PipeBarrier`） |

### 8.2 外部归档（绝对路径，不在本仓）

[CANNLab-browser-launcher.ps1](D:/cann2026/CANNJudge-总库/05-真机与W15-20261019/真机环境/CANNLab-browser-launcher.ps1)（`tools/remote/launch_cannlab.ps1` 是它 + 说明头，逐字节镜像，4738 B 已核）· [CANNLab-接入操作手册-20261016.md](D:/cann2026/CANNJudge-总库/05-真机与W15-20261019/真机环境/CANNLab-接入操作手册-20261016.md)（规格 / 额度 / A2-A3 不可切换 / 关代理）· [CANNLab-无法使用排障-20261019.md](D:/cann2026/CANNJudge-总库/05-真机与W15-20261019/真机环境/CANNLab-无法使用排障-20261019.md)（CDN 死节点证据链）· [KawitD-上机说明-20261019.md](D:/cann2026/CANNJudge-总库/05-真机与W15-20261019/真机环境/KawitD-上机说明-20261019.md)（两次确认 / status 滞后 / 30 分钟自动关机）· [W15-上机实况与交接.md](D:/cann2026/CANNJudge-总库/05-真机与W15-20261019/真机验证工作流/W15-上机实况与交接.md)（`Enter` 不提交的失败记录）。

### 8.3 我没能核实的条目（接手优先验证）

1. `tikicpulib` 路径前缀到底是 `tools/…` 还是 `toolkit/tools/…`（两处证据冲突）。
2. `tikicpulib` 端到端流程（谁调谁、`ICPU_RUN_KF` 怎么传参、怎么读回 `out`）—— **一次都没跑通**。
3. `msprof op simulator` 的实际参数拼写。
4. 是否有 `root`/`sudo`、能否 `apt install`。
5. 额度现值（两个历史来源冲突）—— 只有总览页能给答案。
6. `ascend910_93`（910C）在 CPU 镜像里是否可编（需改包内 `CMakeLists.txt` 后实测）。
7. 页面「关机」按钮的 DOM 选择器（旧脚本用的选择器未复核）⇒ **关机请手工点**。
8. **本文 §4 的坑全部来自 2026-11-18 当轮实测记录与本仓留档**；重写这份文档时实例已关机，**我没有在在线实例上重跑它们**。

---

## 9. 新手 10 分钟自检清单（每条一条命令，能验真假）

`$CDP` / `$tid` 按 §3 设好（新开 PowerShell 窗口要重取 `$tid`）。**验不过的那一条，就是接下来要查的那一节。**

| # | 检查项 | 一条命令 | 通过判据 |
|---|---|---|---|
| 1 | 调试端口活着 | `curl.exe -s --noproxy '*' http://127.0.0.1:9222/json/version` | 返回 JSON，含 `Browser` 与 `webSocketDebuggerUrl` |
| 2 | WebIDE target 在 | `node $CDP list` | 有一行 url 含 `devdesktop/webide` |
| 3 | 页面不是白屏 | `node $CDP shot $tid "D:\cann_gcc_2026_mfg\build\remote\shots\ide.png"` | 图里有文件树 + 终端，不是登录页/空骨架 |
| 4 | 主终端存在且最大 | `node $CDP eval $tid "build\remote\js\diag_term.js"` | `sizes` 里有明显最大的一个（不是 `997x85` 扁条） |
| 5 | 终端文本确实读不出（预期） | `node $CDP term $tid` | 打印空或 `EMPTY` —— 这是**正常**，不是故障（§4.4） |
| 6 | 命令能送达 | `node $CDP paste $tid "build\remote\cmd\alive.txt"` | 打印 `PASTED <len>`，无异常 |
| 7 | 输出能读回 | `node $CDP fetch $tid "/tmp/alive.txt"` | 打印 `ALIVE HH:MM:SS`，与本地时钟同分钟 |
| 8 | 缓存不咬人 | 改一次 `/tmp/alive.txt` 再 `fetch` 同一个路径 | 读到的是**新**内容（`no-store` + 唯一 query 生效） |
| 9 | 上行通道通 | `node $CDP pushb64 $tid "templates\custom_op\NOTES.md" "/tmp/notes.md"` + 对 md5 | 远端 `md5sum` 与 `Get-FileHash -Algorithm MD5` 相等 |
| 10 | 远端 CANN 环境对 | 用一个单行文件（内容：`echo $ASCEND_HOME_PATH > /tmp/e.log`）→ `node $CDP paste $tid <该文件>` → `node $CDP fetch $tid "/tmp/e.log"` | 打印 `/home/developer/Ascend/cann-9.0.0` |
| 11 | 收工真关机 | 总览页看 `running_instance_count` | `0`；卡片「已关机」（刷新两次仍成立） |

> 第 10 条的命令文件请用 `write` 工具生成（UTF-8 + LF），别用 PowerShell 重定向。
