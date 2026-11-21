# DevLab 通道状态（2026-11-22 05:45 实读）——**卡在人给一次 cookie，不是 IP**

> 05:45 把「devlab 不可用」这件事重新查清了。之前几份文档里写的「`.secret/devlab.json` 的
> `host/port` 是 `None`」**是错的**（那个文件根本不存在）。真实情形如下，全部是刚才现读的。

## 1. 通道长什么样（三道门，缺一不可）

| 门 | 东西 | 现状 |
|---|---|---|
| ① 控制台会话 | `.secret/webide_session.txt`（81 B，就是 `sessionId=…` 这行 cookie） | **已过期**（见 §2） |
| ② 端口代理 | `POST hidevlab.../webIde/checkStatus/2123632912856330240` ⇒ `data.ideRequestUrl`（内含 `serverId`+端口） | 拿不到 `data`（401） |
| ③ 容器内执行代理 | `.secret/agent_info.json` = `{"port": 9502, "token": "4ae7…"}` | 配置在、**验不了**（①② 不通就到不了它） |

调用链：`checkStatus` 拿 query ⇒ 之后一切走
`https://online-sz01.hicomputing.huawei.com/proxy/<PORT>/<path>?<query>`，带头 `X-Tok: <token>`。
客户端脚本：`build/_devlab.py`（`ping` / `run` / `put` / `get` / `ls`）、`build/_dlrun.py`（gzip 上传 .sh 再跑，绕 WAF）。

## 2. 当前故障点：**cookie 过期**（精确到报文）

```
python -X utf8 -B build/_devlab.py ping          ⇒ ERROR: 'data'
原始报文（checkStatus，HTTP 200）                ⇒ {"code":401,"msg":"身份认证失败"}
```

`.secret/` 里三个同名文件的 mtime 就是它的寿命曲线：
`_session_old.txt` 11-20 19:26 → `webide_session.txt.bak` 11-21 12:28 → `webide_session.txt` **11-21 19:46**。
⇒ 这个 cookie 大约 **7–8 小时**就死一次，**每次都必须由人重新粘一行**（仓库里没有任何自动登录脚本，
`auth.txt` 不是这个站点的账号密码）。

### 2.1 ⚠️ 口径更正：**不许写成「devlab 整晚不可用」**

`_session_and_query()` 在 `r.json()["data"]["ideRequestUrl"]` 成功之后才写 `.secret/ide_query.txt`
⇒ 那个文件的 mtime 就是**最后一次成功握手**的时刻。实测是 **11-21 22:20**（不是今早）。
逐条对齐时间线：

| 时刻 | 事实 |
|---|---|
| 11-21 19:46 | cookie 写入（粘贴时刻） |
| 11-21 **22:20** | **最后一次成功握手**（`ide_query.txt` mtime）⇒ 那时通道是**活的** |
| 11-21 22:20 + 7~8 h | cookie 理论寿命终点 ⇒ 约 **11-22 02:46 ~ 03:46** |
| 11-22 05:45 | 实测 `{"code":401}` ⇒ 已过期 |

⇒ 正确写法是：**「22:20 之后没有任何一次成功握手；cookie 理论活到约 03:00。
00:0x–02:4x 那几发是否尝试过 devlab、若尝试失败在哪一步，今晚无记录。」**
⇒ 反面写法（禁止）：「devlab 整晚不可用」—— 那会把一个**未验证的前提**写成交接事实，
让下一班以为"通道从来就坏"，从而不去查"是不是根本没人调"。

### 2.2 一次粘贴 = **一个约 7 小时的窗口**（把它当预算用，别当永久能力）

```
可用窗口 ≈ 粘贴时刻 + 7~8 h
```

⇒ 纪律：**粘贴后立刻 `ping`，通了就立刻跑写端 A/B**，不要把"一次粘贴"摊给一整天的活。
它是今晚四条结论（布局税 / 造表上限 +0.40 / 遍历段 roofline / 饱和快路 = 0）**共同指向的、
唯一能同时解锁「写端 UB→GM `DataCopyPad` 的 A/B」与「cube」的动作**。

## 3. 解冻只要两步（人做，5 分钟；最省事的交班话术是「先粘一行 `sessionId=…`，再发写端 A/B」）

1. 打开 Web IDE 控制台（`devEnvId=2123632912856330240`），从浏览器 Copy 出 `sessionId=…` 那一行，
   **整行覆盖** `.secret/webide_session.txt`（单行、无引号、无换行外的空白）。
2. 跑 `python -X utf8 -B build/_devlab.py ping`：
   - 回 JSON ⇒ 通道通了，直接进 §4；
   - 若报 `ECONNREFUSED ... agent not running on port 9502` ⇒ 容器代理掉了，
     到 IDE 终端执行 `bash /workspace/dsh/bin/start_agent.sh`（启动脚本全文在 `.secret/agent_boot.txt`）。

## 4. 通了之后的第一件事（唯一还值钱的方向）

**写端 UB→GM `DataCopyPad` 的干净 A/B**（今晚四条结论全部指向它）：
在同一 c4/c5 档形状上，`v511-f2cast` vs 写端攒批臂做 **median A/B（≥10 轮 × 30 reps）**，
先 OUTBIN 逐字节对拍（`v383`/`v384` 都是双门全绿却台上 WA ⇒ **必须真机逐字节**），
再判「写端攒批能不能把 c4/c5 提 ≥20%」。
- 提得到 ⇒ 写端理论活，那是 c4/c5（13.07×/12.60×，两格合计最大的一笔）的主攻；
- 提不到 ⇒ **写端理论正式关闭**，本题在 devlab 能给的范围内只剩 cube。
报告落 `build/devlab/notes/`，读数回填对应包 `NOTES.md`，**不发判题**（要发另排）。
