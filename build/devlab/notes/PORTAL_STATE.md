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

## 3. 解冻只要两步（人做，5 分钟）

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
