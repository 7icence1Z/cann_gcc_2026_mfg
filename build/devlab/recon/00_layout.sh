#!/bin/bash
# 00_layout.sh —— 把容器里的东西从 /tmp（易失）搬到 /workspace（持久、IDE 可见）
set +e

mkdir -p /workspace/dsh/bin /workspace/dsh/scripts /workspace/dsh/kernels \
         /workspace/dsh/builds /workspace/dsh/harness /workspace/dsh/logs \
         /workspace/dsh/notes
echo "dirs created"

cp -a /tmp/dsh/agent.py /workspace/dsh/bin/agent.py && echo "agent -> /workspace/dsh/bin/agent.py"
cp -a /tmp/dsh/run/. /workspace/dsh/scripts/ 2>/dev/null && echo "scripts -> /workspace/dsh/scripts/"
cp -a /tmp/dsh/t/. /workspace/dsh/kernels/ 2>/dev/null && echo "kernels -> /workspace/dsh/kernels/"

cat > /workspace/dsh/bin/start_agent.sh <<'EOS'
#!/bin/bash
# 起 DevLab 执行代理（端口 9502）。已在跑就直接返回。
if pgrep -f 'dsh/bin/agent.py' >/dev/null 2>&1; then echo "ALREADY_RUNNING"; exit 0; fi
nohup python3 /workspace/dsh/bin/agent.py 9502 > /workspace/dsh/logs/agent.log 2>&1 &
sleep 1.5
if pgrep -f 'dsh/bin/agent.py' >/dev/null 2>&1; then echo "STARTED"; else echo "FAILED"; tail -5 /workspace/dsh/logs/agent.log; fi
EOS
chmod +x /workspace/dsh/bin/start_agent.sh

cat > /workspace/dsh/README.md <<'EOS'
# dsh/ —— DevLab 容器工作区

由本仓 `build/devlab/` 的脚本远程创建与维护。目录含义：

| 目录 | 放什么 |
|---|---|
| `bin/` | `agent.py`（HTTP 执行代理，端口 9502）、`start_agent.sh`（重启它） |
| `scripts/` | 从本仓 `build/devlab/**` 上传来的探针/门禁脚本（gzip+base64 上传，落地即明文） |
| `kernels/` | 直接交给 `bisheng` 编译的小内核、API 探针源 |
| `builds/` | `msopgen` 工程、`.o` / `.so` 产物 |
| `harness/` | 本地真机计时闭环（msopgen → aclnn → acl 驱动） |
| `logs/` | 各类日志（含 agent.log） |
| `notes/` | FINDINGS / 结论快照 |

工具链：CANN 9.2.1 在 `/usr/local/Ascend/cann-9.2.1`，`bisheng` clang 15.0.5，
NPU = 910B3，arch 字符串 `dav-c220-vec`（**下划线写法 `dav_c220` 不被接受**）。

若代理掉线：`bash /workspace/dsh/bin/start_agent.sh`。
EOS

echo
echo "===== 结构 ====="
find /workspace/dsh -maxdepth 2 | sort | head -40

echo
echo "===== 把这些东西搬到持久盘并切换代理 ====="
TOKB=$(grep -oE '"[0-9a-f]{32}"' /workspace/dsh/bin/agent.py | head -1 | tr -d '"')
ping2() { curl -s -m 3 -H "X-Tok: $TOKB" http://127.0.0.1:9502/ping; }

pkill -f '/tmp/dsh/agent.py'
sleep 1
nohup python3 /workspace/dsh/bin/agent.py 9502 > /workspace/dsh/logs/agent.log 2>&1 &
sleep 2
P=$(ping2)
echo "ping_after_migrate: ${P:-<empty>}"
if [ -z "$P" ]; then
  echo "*** MIGRATION FAILED -> rollback to /tmp ***"
  nohup python3 /tmp/dsh/agent.py 9502 > /tmp/dsh/a.log 2>&1 &
  sleep 2
  echo "rollback_ping: $(ping2)"
  tail -8 /workspace/dsh/logs/agent.log
fi
