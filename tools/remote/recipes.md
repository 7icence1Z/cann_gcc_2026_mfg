# recipes.md —— CANNLab 远程操作配方（复制即用）

每条的四个字段：**目的 / 完整命令 / 怎么确认成功 / 失败怎么查**。
宿主机命令是 PowerShell 7，远端命令是 bash，路径写全；变量先按 §0 设好。

> 原理、四个坑的「症状 → 根因 → 怎么恢复」、计费纪律 → [../../docs/real-machine/CANNLab-AUTOMATION.md](../../docs/real-machine/CANNLab-AUTOMATION.md)。
> 命令语义 → [README.md](README.md)。

---

## 0. 每轮开工先设这三个变量

```powershell
$CDP  = "D:\cann_gcc_2026_mfg\tools\remote\cdp.mjs"
$WORK = "D:\cann_gcc_2026_mfg\build\remote"          # 本地暂存目录
$tid  = (curl.exe -s --noproxy '*' http://127.0.0.1:9222/json/list | ConvertFrom-Json |
         Where-Object { $_.url -match 'devdesktop/webide' } | Select-Object -First 1).id
if (-not $tid) { "没拿到 tid —— 先跑配方 ①" }
$tid
```

`$tid` 只在当前 PowerShell 会话有效；换窗口要重取。

---

## ① 拉起专用浏览器并连上 CDP

**目的**：把「没有 ssh 的远端实例」变成一条可脚本化的通道；同时确认 CDN 没解析到死节点。

**完整命令**

```powershell
# 1) 先看 CDN 探测表（约 10 秒；全 dead 就别往下走）
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\cann_gcc_2026_mfg\tools\remote\launch_cannlab.ps1" -Diagnose

# 2) 正式拉起（独立 profile + 钉好 IP + 开 9222）
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\cann_gcc_2026_mfg\tools\remote\launch_cannlab.ps1"

# 3) 确认调试端口活着
curl.exe -s --noproxy '*' http://127.0.0.1:9222/json/version

# 4) 页面里：登录 → 启动实例（两次确认）→ 连接 → Web IDE（等终端出现）

# 5) 取 tid + 看 target 列表 + 截图确认
$CDP = "D:\cann_gcc_2026_mfg\tools\remote\cdp.mjs"
$tid = (curl.exe -s --noproxy '*' http://127.0.0.1:9222/json/list | ConvertFrom-Json |
        Where-Object { $_.url -match 'devdesktop/webide' } | Select-Object -First 1).id
node $CDP list
node $CDP shot $tid "D:\cann_gcc_2026_mfg\build\remote\shots\ide.png"
```

**怎么确认成功**

- 第 3 步返回 JSON，含 `"Browser": "Chrome/…"` 与 `"webSocketDebuggerUrl"`；
- `$tid` 是 32 位十六进制、非空；`list` 里那一行 url 含 `devdesktop/webide`；
- `ide.png` 能看到文件树 + 终端，**不是白屏 / 空骨架 / 登录页**。

**失败怎么查**

| 症状 | 原因 | 处置 |
|---|---|---|
| `-Diagnose` 全 `dead` | 网络/DNS 真不可达，或代理还开着 | 关代理；删 `%LOCALAPPDATA%\CANNLab\cdn-edge-cache.txt` 后重跑；换网络 |
| `curl :9222` 连不上 | Chrome 不是启动器拉的，或 9222 被日常 Chrome 占了 | 关掉所有日常 Chrome，重跑启动器 |
| `list` 里没有 `devdesktop/webide` | WebIDE 还没开，或开在了日常浏览器里 | 在**专用 Chrome**（新 profile）里开 |
| 页面白屏 /「网络不稳定」 | 代理没关，或 CDN 又解析到死节点 | 关代理 → `-Diagnose` → 重跑启动器 |
| 截图是登录页 | profile 登录态丢了 | 在这个窗口登一次（存进 `%USERPROFILE%\cannlab-chrome`） |

---

## ② 在远端跑一段 shell，并把日志拉回本地

**目的**：远端执行 + 结构化回读。**这是唯一可靠的「看输出」方式**（终端文本读不出来）。

**完整命令**

```powershell
# 1) 本地写一个「heredoc 脚本」，UTF-8 + LF（用 write 工具，别用 PowerShell 重定向）
#    存成 $WORK\cmd\demo.txt，内容见下面「远端脚本范式」
# 2) 用 raw 粘上去（raw = 保留换行；heredoc 必须 raw，paste 会把换行压成空格）
node $CDP raw $tid "$WORK\cmd\demo.txt"

# 3) 等它跑完（小脚本 2–5 秒；编译按分钟算，见配方 ⑤）
Start-Sleep -Seconds 6

# 4) 把日志读回本地
node $CDP fetch $tid "/tmp/demo.log" > "$WORK\demo.log"
Get-Content "$WORK\demo.log" -TotalCount 20
```

远端脚本范式（`demo.txt` 的全部内容；**所有输出重定向到文件，终端不留证据**）：

```bash
cat > /tmp/demo.sh <<'EOF'
set -u
source /home/developer/Ascend/ascend-toolkit/set_env.sh
echo "== ASCEND_HOME_PATH =="; echo "${ASCEND_HOME_PATH:-<unset>}"
echo "== nproc =="; nproc
echo "== DONE =="
EOF
bash /tmp/demo.sh > /tmp/demo.log 2>&1; echo "RC=$?" >> /tmp/demo.log
```

**怎么确认成功**

- `raw` 打印 `PASTED <len>`，`len` 与文件字节数同量级；
- 日志里**最后有 `== DONE ==`**（有哨兵才说明跑到最后一行；中途崩会缺）；
- `RC=0`；本地文件字节数 > 0。

**失败怎么查**

| 症状 | 原因 | 处置 |
|---|---|---|
| `NO_XTERM` | 终端没开 / 面板被折叠 | 页面里 Terminal → New Terminal，再 `shot` 确认 |
| 日志缺 `DONE`、只有前半段 | 用了 `paste`（换行被压成空格） | 多行一律 `raw`（配方 ⑥） |
| `fetch` 报 `HTTP 404` | 路径不存在（脚本没执行到）或 shim 过期 | 先 `fetch /tmp/demo.log` 重试（每次重取 shim）；再 `shot` 看终端 |
| 日志空但 `fetch` 200 | 还没跑完 | 多等几秒再 fetch（**不要重复粘贴**，会重复执行） |
| `bash: $'\r': command not found` | 本地文件是 CRLF | 用 `write` 工具重写成 LF |
| 中文乱码 | 本地不是 UTF-8 | 同上；bash 侧不需要 `chcp` |

---

## ③ 把本地文件推到远端（推荐 `pushb64`，必须对 md5）

**目的**：把算子包/脚本送上去。本机没有 `scp`/`ssh`，这是唯一的自动化上行通道。

**完整命令**

```powershell
# 1) 先拿一个几百字节的小文件冒烟
node $CDP pushb64 $tid "D:\cann_gcc_2026_mfg\templates\custom_op\NOTES.md" "/tmp/notes.md"

# 2) 通了再推真文件
node $CDP pushb64 $tid "D:\cann_gcc_2026_mfg\ops\radius\v218-wrapscan\op_kernel\radius.cpp" "/mnt/workspace/radius_ut/radius.cpp"

# 3) 对账：远端 md5 打在终端里看不见 ⇒ 写进文件再 fetch（这是必做的一步）
#    md5.txt 的内容（单行）：md5sum /mnt/workspace/radius_ut/radius.cpp > /tmp/md5.log 2>&1
node $CDP paste $tid "$WORK\cmd\md5.txt"
node $CDP fetch $tid "/tmp/md5.log"
Get-FileHash "D:\cann_gcc_2026_mfg\ops\radius\v218-wrapscan\op_kernel\radius.cpp" -Algorithm MD5
```

它做的事：本地文件 → base64 → 每 **1200 字符**一块，每块一条 `echo -n <chunk> >> /tmp/up.b64`（**不用 heredoc**）→ `base64 -d /tmp/up.b64 > <目标>` → 远端 `md5sum <目标>`。**`pushb64` 自己不校验**，而 `md5sum` 的打印在终端里读不出来 ⇒ 上面第 3 步（落文件再 `fetch`）是**必做**的。
实测：6.9 KB 源码分 **8 块**，远端 `md5sum` 与本地**逐字节相等**，中文注释完好。

**怎么确认成功**

- 本地打印 `pushb64 <本地> -> <远端> <N> B in <k> chunk(s)`，且 `<N>` 等于本地字节数 `(Get-Item <本地>).Length`；
- **第 3 步 fetch 回来的 32 位 hex 与 `(Get-FileHash <本地> -Algorithm MD5).Hash.ToLower()` 相等**（这一步不能省）；
- 远端 `wc -c <目标>` 等于本地字节数。

**失败怎么查**

| 症状 | 原因 | 处置 |
|---|---|---|
| md5 不相等 | 有块被终端吞掉（粘太快/终端忙） | 重跑；块间别并发粘贴；目标先 `rm -f` |
| `base64: invalid input` | `/tmp/up.b64` 缺块或残留 | `rm -f /tmp/up.b64` 后重跑（`pushb64` 开头会自己删） |
| 目标目录不存在 | `>` 不建目录 | 先 `mkdir -p`（写成单行文件 `paste` 上去） |
| 大文件很慢 / 不稳 | 每块一次往返，约 30 KB/s 量级 | > 若干 MB 用 WebIDE 文件树拖拽，别硬推 |
| `NO_XTERM` | 终端没开 | 同配方 ② |

> `push`（分块 heredoc，每块 ≤1.4 KB）是**备用**通道：它依赖「终止符独占一行」，一旦某块尾巴丢了就卡 PS2（配方 ⑥）。能用 `pushb64` 就别用 `push`。

---

## ④ 把一个远端文件拉回本地（注意 ≈4 KB 截断）

**目的**：取日志、取生成的头文件、取结果。

**完整命令**

```powershell
$OUT = "D:\cann_gcc_2026_mfg\build\remote\pulled"
New-Item -ItemType Directory -Force -Path $OUT | Out-Null

# 1) 文本文件：直接重定向到本地（stderr 会打 HTTP 状态码）
node $CDP fetch $tid "/tmp/demo.log" > "$OUT\demo.log"
node $CDP fetch $tid "/mnt/workspace/radius_env1/build-v218/autogen/aclnn_radius.h" > "$OUT\aclnn_radius.h"

# 2) 大文件：远端先切片（单文件 < 4 KB 时最可靠）
#    part.txt（单行）：split -b 3500 /tmp/big.log /tmp/bigpart_ ; ls -l /tmp/bigpart_* > /tmp/parts.log 2>&1
node $CDP paste $tid "$WORK\cmd\part.txt"
node $CDP fetch $tid "/tmp/parts.log"
node $CDP fetch $tid "/tmp/bigpart_aa" > "$OUT\bigpart_aa"
node $CDP fetch $tid "/tmp/bigpart_ab" > "$OUT\bigpart_ab"

# 3) 先看清单再取（清单本身通常 < 4 KB）
#    ls.txt（单行）：ls -l /mnt/workspace/build-v218 | tail -40 > /tmp/ls.log 2>&1
node $CDP paste $tid "$WORK\cmd\ls.txt"
node $CDP fetch $tid "/tmp/ls.log"
```

**怎么确认成功**

- 本地文件字节数 > 0，末尾有预期内容（例如 `aclnn_radius.h` 末尾是 `#endif`）；
- 远端 `wc -c <文件>` 与本地 `(Get-Item …).Length` 相等 —— **不等就是被 4 KB 截断了**；
- 清单里有你要的文件名与大小。

**失败怎么查**

| 症状 | 原因 | 处置 |
|---|---|---|
| `HTTP 404` | 路径不存在 / shim 过期 / 页面 reload 过 | 换个已知存在的文件（`/tmp/demo.log`）验通道；仍 404 就 `shot` |
| 读到的还是旧内容 | 浏览器缓存了 shim 响应 | `cdp.mjs fetch` 已带 `no-store` + 唯一 query；自己写 JS 时别漏 |
| 文件正好 ~4000 字符 | 单次 `Runtime.evaluate` 体积上限 | 远端切片（上面第 2 步）；或只取 `tail -c 3500` |
| 二进制是乱码 | `fetch` 只读文本 | 走 WebIDE 文件树右键 Download；或远端 `base64 -w0` 后逐片读 |
| 中文/emoji 断在字节中间 | 切片按字节切 | 切完本地按二进制拼回（`Get-Content -AsByteStream`） |

---

## ⑤ 编我们自己的算子包，并确认真的出了 `.run`

**目的**：在远端把 `ops/radius/<变体>` 编成可安装包，并**确认 kernel 真的被编译过**（不是伪成功）。

**完整命令**

```powershell
# 0) 推包（7 个文件；用配方 ③ 的 pushb64，逐个推 + 逐个对 md5）
#    CMakeLists.txt / op_host/{CMakeLists.txt,radius.cpp} / op_kernel/{CMakeLists.txt,radius.cpp,radius_tiling.h,tiling_key_radius.h}
node $CDP pushb64 $tid "D:\cann_gcc_2026_mfg\ops\radius\v218-wrapscan\CMakeLists.txt" "/mnt/workspace/pkg/CMakeLists.txt"
# …其余同理

# 1) 远端编译（build.txt 的全部内容见下，用 raw 发）
node $CDP raw $tid "$WORK\cmd\build.txt"
Start-Sleep -Seconds 180            # 16 vCPU 编一个算子包是分钟级，别急着判死

# 2) 取日志与产物清单
node $CDP fetch $tid "/tmp/build.log" > "$WORK\build.log"
Select-String -Path "$WORK\build.log" -Pattern 'Generating Radius|error:|Error' | Select-Object -First 20
```

`build.txt` 的全部内容：

```bash
cat > /tmp/build.sh <<'EOF'
set -eu
source /home/developer/Ascend/ascend-toolkit/set_env.sh
PKG=/mnt/workspace/pkg
BUILD=/mnt/workspace/build-pkg
rm -rf "$BUILD"
cmake -S "$PKG" -B "$BUILD" -DASCEND_COMPUTE_UNIT=ascend910b > /tmp/cmake.log 2>&1
cmake --build "$BUILD" --parallel 16 --target binary package > /tmp/build.log 2>&1
echo "== run 包 =="; ls -l "$BUILD"/custom_opp_*.run 2>&1 | tee -a /tmp/build.log
echo "== 自动生成头 =="; ls -l "$BUILD"/autogen/aclnn_*.h 2>&1 | tee -a /tmp/build.log
echo "== DONE ==" | tee -a /tmp/build.log
EOF
bash /tmp/build.sh
```

**怎么确认成功**（三条都要）

1. `ls -l` 打出 `custom_opp_ubuntu_aarch64.run`（实测量级 1,348,136 B）；
2. `/tmp/build.log` 里有 `[ascend910b] Generating Radius_<hash> ... Done`（kernel 真被 `ccec` 编过）；
3. `autogen/aclnn_radius.h` 存在。

**失败怎么查**

| 症状 | 原因 | 处置 |
|---|---|---|
| `rc=0` 但没有 `.run` | 只 build 了默认 target（host 目标），kernel 没编 | **必须** `--target binary package`（主文档 §5.3） |
| 日志里一次 `ccec` 都没有 | 同上 | 同上 |
| `find_package(ASC)` 失败 | 没 `source set_env.sh`，或按大写 `ASCConfig.cmake` 找 | 小写 `asc-config.cmake` 在 `$ASCEND_HOME_PATH/lib64/cmake/` |
| 编译错一片 | 源码问题 | `Select-String -Pattern 'error:'` 取前 20 条（**别靠终端滚屏**） |
| 换 `-DASCEND_COMPUTE_UNIT` 没效果 | 包内 `CMakeLists.txt` 第 9 行的 `set(...)` 遮蔽 | 改包内文件（主文档 §5.4） |

---

## ⑥ 恢复卡死的终端（PS2 续行：命令被静默吞掉）

**目的**：`paste` 误送多行 / `push` 丢了终止符之后，把 shell 从 `>` 续行里救出来。

**怎么先判断**（任一条成立就按本配方恢复）：

- 粘贴后远端「没反应」，`fetch` 读同一路径还是旧内容；
- 新命令不再产生任何文件；`term` 不可用，所以要**用行为判断**：`alive.txt` 发出去 5 秒后 `/tmp/alive.txt` 的时间戳不变。

**完整命令（顺序别换）**

```powershell
# ① 补一个「只有终止符一行」的文件（内容就是 RADEOF；raw 保留换行）
node $CDP raw  $tid "$WORK\cmd\recover1.txt"
# ② 再发真正的 Ctrl-C（合成 paste 送不了控制键）
node $CDP ctrl $tid c
# ③ 验证 shell 回到 PS1：能执行新命令并写文件
node $CDP paste $tid "$WORK\cmd\alive.txt"
Start-Sleep -Seconds 2
node $CDP fetch $tid "/tmp/alive.txt"
```

`recover1.txt` 就 7 字节（`RADEOF` + LF）——当轮救场原件在 `build/remote/cmd/recover1.txt`。

**怎么确认成功**

- 第 ③ 步 `fetch` 出 `ALIVE HH:MM:SS`，**时间与本地同分钟**；
- 再发一条 `echo X > /tmp/y.log` 并读回，内容变成新值。

**失败怎么查**

| 症状 | 原因 | 处置 |
|---|---|---|
| 补了 `RADEOF` 还在 `>` | 终止符不是独占一行，或 shell 在别的嵌套里 | 重复 ①+②；仍不行就**在页面里手工点终端按 Ctrl-C** |
| `ctrl` 打印 `ctrl-c sent` 但没用 | 焦点不在主终端 | 先 `shot` 找主终端；`cdp.mjs` 的 `ctrl` 会按面积选，但你手动点过小面板就会抢焦点 |
| 换了终端还是没反应 | 命令其实在执行（长任务） | 等；用 `alive.txt` 的时间戳判断，不要重复粘贴 |
| 彻底乱了 | 状态不可恢复 | 页面里关掉该终端重开一个（`Terminal → Kill`），历史输出本来也读不出来 |

**预防**：多行/含 `<<` 一律 `raw`；`paste` 已加守卫，看到 `paste 只能送单行命令` 就换 `raw`。

---

## ⑦ 查 `shimHash` / 终端尺寸（一条 eval 看清页面状态）

**目的**：`fetch` 404 时确认「shim 前缀还在不在」「终端有几个、多大」。

**完整命令**

```powershell
# prompt.js 存成 $WORK\js\prompt.js，内容见下（用 write 工具，UTF-8）
node $CDP eval $tid "$WORK\js\prompt.js"
```

```js
(() => {
  const res = performance.getEntriesByType('resource').map(e => e.name);
  const oss = res.filter(n => /\/oss-[0-9a-f]{20,}\//.test(n));
  const xs = [...document.querySelectorAll('.xterm')].map(x => x.offsetWidth + 'x' + x.offsetHeight);
  const m = (oss[0] || '').match(/oss-[0-9a-f]+/);
  return {
    href: location.href, ready: document.readyState,
    oss_count: oss.length,
    shim_prefix: m ? m[0].slice(0, 10) + '…' : null,   // 只露前缀；完整值别抄进文档
    xterm_sizes: xs,
    biggest: xs.length ? xs.map(s => s.split('x').map(Number)).reduce((a, b) =>
      (a[0] * a[1] >= b[0] * b[1] ? a : b)).join('x') : null
  };
})()
```

**怎么确认成功**

- `oss_count >= 1` 且 `shim_prefix` 非空 ⇒ shim 前缀在，`fetch` 不该 404（还 404 就是路径本身不存在）；
- `xterm_sizes` 里 `biggest` 是主终端；`997x85` 这种扁条是小面板；
- `ready === 'complete'`。

**失败怎么查**

| 症状 | 原因 | 处置 |
|---|---|---|
| `oss_count: 0` | 页面还没加载完 / 已经掉线 / 不是 WebIDE 页 | 等 5 秒重跑；`shot` 看；必要时重连 WebIDE |
| `xterm_sizes: []` | 终端没开 | Terminal → New Terminal |
| `eval` 报 `JS:` | 文件不是 IIFE 或语法错 | 用 IIFE 包住；`node --check` 只查 cdp.mjs，不查这个文件 |
| `eval` 报 `timeout Runtime.evaluate` | 页面卡死 | `shot` 看；刷新页面后重取 `$tid` |

---

## ⑧ 判实例是否还活着 / 是否还在计费

**目的**：别在「以为关机了」的状态下烧核时；也别把「实例没了」误判成「终端卡住」。

**完整命令**

```powershell
# 1) 行为探针（唯一可信的存活证据）
node $CDP paste $tid "$WORK\cmd\alive.txt"
Start-Sleep -Seconds 3
node $CDP fetch $tid "/tmp/alive.txt"        # 打印 ALIVE HH:MM:SS

# 2) 通道探针（不看实例，只看浏览器）
curl.exe -s --noproxy '*' http://127.0.0.1:9222/json/list |
  ConvertFrom-Json | Where-Object { $_.type -eq 'page' } |
  Select-Object id, url | Format-Table -AutoSize

# 3) 页面总览（手工）：卡片状态 + running_instance_count + used/remaining
```

**怎么确认成功**

- 第 1 步时间戳是**刚刚**（同分钟）⇒ 实例活着、shell 活着、通道通；
- 第 3 步 `running_instance_count = 0` 且卡片「已关机」，**刷新两次仍成立** ⇒ 真的关机了；
- 只有卡片「运行中」且 `running_instance_count > 0` 才在计费。

**失败怎么查**

| 症状 | 原因 | 处置 |
|---|---|---|
| `fetch` 404 且 `/tmp/alive.txt` 以前存在 | 实例关机 / 重建 / shim 换了 | 看页面状态；实例重建后 `/tmp` 会清空（`/mnt/workspace`、`/home` 保留） |
| `list` 里 WebIDE target 没了 | 页面被关/崩 | 重新「连接 → Web IDE」 |
| 卡片「运行中」但 API `PROCESSING` | API `status` 滞后 | 以页面为准（主文档 §2） |
| 关不掉、一直 `PROCESSING` | 状态同步；**可能仍计费** | 等 1–2 分钟刷新；记下开始时间，事后核对核时；**别急着删实例** |

---

## ⑨ 拉产物清单 / 大产物（`tar` + `base64` 也会被 4 KB 截断）

**目的**：把一批产物（UT 输出、日志目录）取回本地。**注意**：`tar czf` + `base64 -w 200` 再 `fetch` 会在 ~4 KB 处断，别指望一条命令拉整个目录。

**完整命令**

```powershell
# 1) 远端打包（只是为了让产物集中；取的时候仍按文件来）
#    pack.txt（单行）：
#    cd /mnt/workspace/radius_ut && tar czf /tmp/ut.tgz out && wc -c /tmp/ut.tgz > /tmp/ut.size 2>&1
node $CDP paste $tid "$WORK\cmd\pack.txt"
node $CDP fetch $tid "/tmp/ut.size"          # 先知道总量

# 2) 列清单（每个文件一行：大小 + 路径）
#    list.txt（单行）：
#    find /mnt/workspace/radius_ut/out -type f -printf '%s %p\n' | sort -n > /tmp/out.list 2>&1
node $CDP paste $tid "$WORK\cmd\list.txt"
node $CDP fetch $tid "/tmp/out.list"

# 3) 逐个文件取（每个都应 < 4 KB；超了先 split）
node $CDP fetch $tid "/mnt/workspace/radius_ut/out/case1.txt" > "$WORK\out\case1.txt"
```

**怎么确认成功**

- `/tmp/out.list` 里每个文件都能在本地找到同大小副本；
- `wc -c`（远端）× 本地 `Length` 逐项相等。

**失败怎么查**

| 症状 | 原因 | 处置 |
|---|---|---|
| 清单本身被截断 | 文件数太多，清单 > 4 KB | `split -b 3500 /tmp/out.list /tmp/listpart_` 后逐片读 |
| `.tgz`/`.b64` 读回只有 4 KB | 单次 `fetch` 上限 | 放弃整包拉取；按文件取，或用 WebIDE 右键 Download |
| 文件名含中文/空格 | URL 编码后仍可能出问题 | `encodeURIComponent` 已做；仍失败就 `mv` 成 ASCII 名再取 |
| `tar` 报错 | 目录不存在 | 先 `ls -d` 确认路径（远端 shell 已能跑） |

---

## ⑩ 收工：确认真的关机了（省钱）

**目的**：`running_instance_count` 必须回到 0，否则一直烧核时。

**完整命令**

```powershell
# 1) 页面：实例卡片「关机」→ 弹窗再点一次「关机」（两次确认）
# 2) 等 1–2 分钟，刷新页面，核对总览：running_instance_count == 0、卡片「已关机」
# 3) 顺手记录本轮 used / remaining（核时）
```

**怎么确认成功**

- 刷新两次仍「已关机」；
- 总览 `running_instance_count = 0`；
- 记下 `used_duration` 由页面给的 used/remaining 差（别信 API 的占位字段）。

**失败怎么查**

| 症状 | 原因 | 处置 |
|---|---|---|
| 点了关机但还在跑 | 只点了一次、弹窗没确认 | 再点一次 → 弹窗「关机」 |
| 一直 `PROCESSING` | 状态同步慢，**可能仍在计费** | 等 1–2 分钟刷新；不要删实例；记时间事后核对 |
| 想彻底释放 | 删实例会同时毁掉 `/mnt/workspace` 与 `/home` | 删前先把产物 `fetch` 回来或 `git push` |

> 关机**手工点**。旧脚本 `cannlab-stop2.cjs` 用 DOM 选择器点关机（`button.connection-method-modal__close` / `.table-row` 文本 `关机`），依赖 WSL 版 `ws` 跑不起来且选择器未复核 ⇒ 不要自动化关机。
