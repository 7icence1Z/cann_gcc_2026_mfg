# tools/remote —— CANNLab 真机/CPU 实例的浏览器自动化工具箱

一句话：**没有 ssh，只有浏览器**。这两个文件把「专用 Chrome + CDP」封成命令行，让远端实例变成「能跑 shell、能读写文件」的普通机器。

> 完整背景、能力边界、计费纪律、四个坑的「症状 → 根因 → 怎么恢复」→ 读主文档
> **[docs/real-machine/CANNLab-AUTOMATION.md](../../docs/real-machine/CANNLab-AUTOMATION.md)**。
> 这篇只讲「怎么在 5 条命令内跑起来」；逐场景配方见 [recipes.md](recipes.md)。

---

## 0. 前置（一次性）

| 项 | 要求 | 说明 |
|---|---|---|
| Node | **>= 22**（自带全局 `WebSocket`） | 本机实测 `v26.7.0`；**不需要** `npm i ws`（旧脚本的 WSL 版 `ws` 路径已死，别修它们） |
| 系统代理 | **必须关掉** | 官方手册要求；不关会一直「网络不稳定，webide 恢复中」 |
| 账号 | GitCode 已登录 | 登录态存在专用 profile `%USERPROFILE%\cannlab-chrome`，跨会话保留 |
| 实例 | 已「启动」（**两次确认**）→「连接」→ Web IDE 已打开，终端可见 | 没终端时 `paste` 会报 `NO_XTERM` |

---

## 1. 五条命令跑起来

```powershell
# ① 拉起专用 Chrome（独立 profile + CDN 钉 IP + 开 9222 调试端口）
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\cann_gcc_2026_mfg\tools\remote\launch_cannlab.ps1"

# ② 在页面里：启动实例（点两次）→ 连接 → Web IDE，等终端出现

# ③ 取 targetId，并核对 target 列表
$CDP = "D:\cann_gcc_2026_mfg\tools\remote\cdp.mjs"
$tid = (curl.exe -s --noproxy '*' http://127.0.0.1:9222/json/list | ConvertFrom-Json |
        Where-Object { $_.url -match 'devdesktop/webide' } | Select-Object -First 1).id
node $CDP list

# ④ 截图确认页面/终端状态（最省事的排障手段）
node $CDP shot $tid "D:\cann_gcc_2026_mfg\build\remote\shots\ide.png"

# ⑤ 在远端跑一条命令，把结果拉回本地（单行命令用 paste；结果一律落文件再 fetch）
node $CDP paste $tid "D:\cann_gcc_2026_mfg\build\remote\cmd\alive.txt"
node $CDP fetch $tid "/tmp/alive.txt"
```

一条失败怎么查 → **[recipes.md](recipes.md)**，每条配方都有「怎么确认成功 / 失败怎么查」。

---

## 2. `cdp.mjs` 命令表

| 命令 | 参数 | 作用 / 限制 |
|---|---|---|
| `list` | 无 | 列所有 target（id / 类型 / 标题 / url），拿 `$tid` 用 |
| `newtab` | `<url>` | 新开标签，打印 targetId（`PUT /json/new?<urlenc>`） |
| `nav` | `<tid> <url>` | 当前页导航 |
| `eval` | `<tid> <jsfile>` | 页面里执行 js 文件（`awaitPromise`），打印返回值；文件写成 IIFE |
| `shot` | `<tid> <out.png>` | 截图（`Page.captureScreenshot`） |
| `paste` | `<tid> <textfile>` | 内容**压成一行**粘进终端并回车；**多行或含 `<<` 直接抛错**（守卫） |
| `raw` | `<tid> <textfile>` | 同上但**保留换行**；heredoc 必须用它 |
| `ctrl` | `<tid> [c]` | 发真 Ctrl-`<char>`（默认 `c`，`modifiers:2`）—— 合成 paste 送不了控制键 |
| `push` | `<tid> <local> <remote>` | 分块 heredoc（每块 ≤1.4 KB），备用通道 |
| `pushb64` | `<tid> <local> <remote>` | **推荐**：base64 分块（1200 字符/块）→ `echo -n <chunk> >> /tmp/up.b64` → `base64 -d`；实测 6.9 KB/8 块逐字节相等。**不自校验**：md5 要按 recipes ③ 手工对 |
| `fetch` | `<tid> <远端绝对路径>` | 页面内 `fetch` 读远端文件，正文写 stdout；`no-store` + 每次唯一 query；**单次 ≈4 KB 截断** |
| `term` | `<tid>` | 打印终端文本 —— **已知不可用**，见 §3 |

**自包含**：只用 `node:fs`，没有任何第三方依赖（不需要 `ws`）。

**与 `build/remote/cdp.mjs` 的关系**：本目录这份是它的**逐字节副本**（2026-11-18，9422 B，md5 `BC8BDC5006455C2C85B9B3A2CF682E47`；`git diff --no-index` 无差异）。两边要一起改（`build/` 是过程留档；若只改这里，记得同步回 `build/remote/cdp.mjs` 或调整这句描述）。

---

## 3. 四个必须知道的限制（都是实测，别当 bug 重踩）

1. **`term` 读不出终端文本**：这个 CodeArts fork 里 `.xterm-rows > div` 子节点恒为 0、`.xterm` 的 `innerText` 也是空。⇒ **看日志一律「远端落文件 → `fetch` 读回」**，不要截屏读字、不要抓 DOM。
2. **`fetch` 只读文本，且单次 ≈4 KB 截断**：二进制会被当文本解码（必坏）；大文件要远端切片（`head -c` / `split -b`）逐片读，或走 WebIDE 文件树**右键 Download**。
3. **`paste` 会把换行合并成空格**：送 heredoc 会让 shell 卡在 PS2 续行，**之后所有命令被静默吞掉**（看起来像「终端没反应 / 文件写不进去」）。脚本已加守卫，多行一律用 `raw`；真卡住了按主文档 §4.2 恢复（`RADEOF` 单行文件 + `ctrl`）。
4. **页面里可能有两个 `.xterm`**（主终端 + 小面板）：脚本按 `offsetWidth*offsetHeight` **降序取第一个**；手工排查用 `shot` 看光标在哪个面板。

---

## 4. 启动器：IP 会变，怎么重新取

- **本目录这份**：[launch_cannlab.ps1](launch_cannlab.ps1)（上游 `CANNLab-browser-launcher.ps1` 的逐字节镜像，4738 B，只加了文件头说明）。
- **上游权威版本**（改逻辑改它）：`D:\cann2026\CANNJudge-总库\05-真机与W15-20261019\真机环境\CANNLab-browser-launcher.ps1`（同目录 `打开CANNLab无代理浏览器.bat` 只是双击入口）。**两份不一致时以上游为准**。
- **为什么需要它**：系统 DNS 把 `cdn-static.gitcode.com` 解析到死节点（历史实测 `58.205.193.77/.78` 的 443 不可达），页面停在空骨架，像「平台挂了」。启动器对候选 IP 做 TLS/SNI 探测，用 `--host-resolver-rules="MAP cdn-static.gitcode.com <好IP>"` 只对专用 Chrome 生效。
- **IP 会变，别抄文档里的**：内置候选池（`119.147.111.76` 等）只是保底；**好 IP 每次用 `-Diagnose` 现取**，探测结果由启动器写进 `%LOCALAPPDATA%\CANNLab\cdn-edge-cache.txt` 并优先复用。缓存也失效时，删掉这个文件重跑即可重新探测。
- 参数：`-Diagnose`（只打印 TLS 探测表）、`-NoProbe`（不探测，走系统 DNS）、`-KeepExisting`（只打印将执行的 chrome 命令行，不启动）。
- 启动器拉起的是**独立 profile**（`%USERPROFILE%\cannlab-chrome`），和日常 Chrome 互不干扰；`--remote-allow-origins=*` 是给 `cdp.mjs` 的 WebSocket 用的。

---

## 5. 目录

```
tools/remote/
├── cdp.mjs              # CDP 驱动器（自包含，Node >= 22；= build/remote/cdp.mjs 逐字节副本）
├── launch_cannlab.ps1   # 专用 Chrome 启动器（上游逐字节镜像 + 说明头）
├── recipes.md           # 10 条可复制配方：目的 / 完整命令 / 怎么确认成功 / 失败怎么查
└── README.md            # 本文
```

> 交付纪律：本目录只做「能跑」的事。**不要在这里实现自动关机 / 自动判题**（选择器未复核、判题接口禁止调用）。
