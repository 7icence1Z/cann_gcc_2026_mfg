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

### 4.1 ✅ 仪器已经做好了（2026-11-22 07:2x，**零额度、离线可验**）——粘完 cookie 只剩三条命令

**包**：[`ops/radius/v532-probe-wr511`](../../../ops/radius/v532-probe-wr511/NOTES.md)（devlab 专用孪生，**永不提交判题**）。

**它解决的问题**：`WRITEEND_CLOSED.md` 的三连负只证明「攒批这个机制不行」，**没量过写端的天花板**。
在花判题额度赌写端之前，先在 `v511` 上把写流量整体跳过，读出「写端占多少」：
- **< 3%** ⇒ 写端永久关闭（连 cube 之外的最后一条也关），`WRITEEND_CLOSED` 从「三连负」升级为「上限已量」；
- **> 10%** ⇒ 值得一次真机 A/B 走到发炮；
- **3–10%** ⇒ 只记录，不单独开线。

**怎么做的**：`build/devlab/wr/wr511_mk.py` 给 `v511-f2cast` 加第 4 个 attr `diag`（tiling 末尾追加 `uint32_t diag`），
**10 条 patch 每条断言 `count == 1`**：`bit0` 跳过命中写（两处 `RadiusPut2` 调用点，加条件前缀，不新增语句块）、
`bit1` 跳过空槽 `(-1,-1)` 填充（两个收尾循环起点推到 `kk`，整段不执行）。**其余一字未改。**

**离线上已经验过的（这一步不用 cookie）**：
- `_suite_vec.py v532-probe-wr511` ⇒ **PASS 29/29**（孪生自己 A 列标量链 / B 列向量臂逐字节相同）；
- **更强的一步**：`build/devlab/wr/wr511_diff.py` 把孪生与 `v511` 的 29 个用例落盘逐个 `cmp`
  ⇒ **29/29 逐字节相同** ⇒ **`diag == 0` 时这具孪生就是 `v511` 本身**，仪器合格。
  （`_suite_vec` 只证「自己内部一致」，这一步才证「就是 `v511`」。）

**粘完 cookie 之后只跑三条**（远端目录与 `wr_stage.py` 共用，会覆盖 v373 那具孪生，需要时重新 `up`）：

```
python -B build/devlab/wr/wr511_stage.py up
python -B build/devlab/wr/wr511_stage.py build
python -B build/devlab/wr/wr511_stage.py run 30 0,1,2,3
```

`run` 的四臂 = `0` 基 / `1` 无命中写 / `2` 无空槽填充 / `3` 全跳过；driver 每个形状打 median。

**三条判据（缺一条读数就作废）**：
1. **`0` 臂 OUTBIN 必须与 `v511` 真机 OUTBIN 逐字节相同** —— 离线那 29/29 是 shim，**不是真机**；
2. **median ≥10 轮 × 30 reps**，四臂都跑；
3. **`1 + 2 ≠ 3`** 说明两段写有耦合（例如空槽填充给命中写让出了 UB 槽位），**先解释再采信**。

**还没验的（诚实标注）**：host 侧第 4 个 attr 的管线（`GetInt(3)` / OpDef 注册 / tiling 赋值）**只过了生成器的 `count == 1` 断言，
没有过任何编译器** —— `_suite_vec` 只编内核 TU，不编 host。所以 `build` 那一步是第一次真编译，**失败是正常结果之一**，
失败就先修 host 三条 patch 再谈 A/B。

### 4.2 真机读数（2026-11-22 08:5x）—— 写端 4.5% 关闭；入口占 80%，是唯一的钱

**仪器口径（先读这条）**：驱动 `dN-d0 med` = **配对中位差**，`dv[k] = cur[0] - cur[k]` ⇒ **正 = 该臂更快**。
`CELL` 行里的数是每臂 `min()`、跨发会漂（同二进制同格 9.14 → 16.96 → 18.16 µs）⇒ **cell 级读数不许引用**。
空跑校准 `run 20 "0,0"`（同臂两遍）：配对中位差 +0.00~+0.28 µs、p10/p90 ∓1.5 µs ⇒ **分辨率 ±0.3 µs（中位）**。

**写端（32 格，n=256…1792 / m=20…75 / K=32…120）**：跳命中写 **+0.09 µs（+0.4%，11 快 20 噪声）**、
跳空槽填充 **+0.50 µs（+4.0%，27 快 0 慢）**、两个都跳 **+0.65 µs（+4.5%，29 快 0 慢）**
⇒ **写端整段 ≈4.5%，命中写≈免费，钱全在空槽填充** ⇒ 与三连负一致 ⇒ **写端从「三连负」升级为「上限已量，关闭」**。

**入口（bit2 = Process 一进门就返回）**：配对中位 **+3.06 µs（+14.8%）**，**32/32 格全快**（+0.82 ~ +6.00）
⇒ 这些格里**真算法只值 3 µs，其余 ~12 µs 是 launch + tiling 读 + Init** ⇒ 与 `ENTRY_DECOMP.md` 独立吻合
⇒ **计算路径 / 写端两条线全关，剩下唯一一笔钱是入口。**

⚠️ 提前返回那一臂的**指纹无效**（驱动复用 `dout` 不 memset，读到的是上一臂残留）⇒ 该臂只读时间。
⚠️ 下一步拆入口继续用同一位图（`bit3` 造表后返、`bit4` 首次 GM 读后返），不必改基线。
